"""What problems cost, in rupees: recorded losses priced with the company's own rates.

Pieces, people and minutes come only from recorded entries. The rates do not: they are
assumptions a person can change on the page (kept for their signed-in session), and every
screen that shows money says so.

    stops      minutes stopped × operators affected ÷ 60 × labour cost per hour
    slow       (planned efficiency × running operator-minutes − minutes earned) ÷ 60 × labour
               per line, never below zero; stops are taken out first, so nothing counts twice
    rejects    rejected pieces × cost of one rejected garment
    rework     pieces found with defects × minutes to repair ÷ 60 × labour cost per hour

Late orders are shown beside the loss, never inside it: they have not cost anything yet.
"""

from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from flask import session
from sqlalchemy import func, select

from app.clock import local_today
from app.extensions import db
from app.models.factory import (
    DowntimeEvent,
    DowntimeReason,
    LineQualityCheck,
    OutputLog,
    ProductionOrder,
    WorkCenter,
)
from app.services import balancing, jobroles, shopfloor
from app.services.business import DomainError

ZERO = Decimal(0)

# key, label, unit shown, default, lowest, highest, where the default comes from
RATES = [
    ("labour", "Labour cost for one operator", "Rs an hour", 250, 1, 100000,
     "About Rs 192 an hour at a Rs 40,000 monthly wage, plus overtime and benefits."),
    ("garment", "Cost of one rejected garment", "Rs a piece", 600, 0, 1000000,
     "Fabric, trims and the sewing already done."),
    ("rework", "Time to repair one defective piece", "minutes", 6, 0, 600,
     "Unpicking, sewing again and checking again."),
]  # fmt: skip
CAUSES = [
    ("slow", "Slow lines", "Line balancing shows the station holding the line back."),
    ("stops", "Stopped lines", "Every stop has a reason, so the biggest one gets fixed first."),
    ("rejects", "Rejected garments", "Hourly checks catch a bad operation before it fills a bundle."),
    ("rework", "Repairs", "Defects are counted by operation, so the cause is known."),
]  # fmt: skip


# ---------- Rates ----------


@dataclass(frozen=True)
class Rates:
    labour: Decimal
    garment: Decimal
    rework: Decimal
    own: bool = False  # the person has put in their own figures


def rates(company_id):
    saved = (session.get("cost_rates") or {}).get(str(company_id)) or {}
    return Rates(
        **{key: Decimal(saved.get(key, str(default))) for key, _, _, default, *_ in RATES},
        own=bool(saved),
    )


def save_rates(company_id, values):
    clean = {}
    for key, name, _unit, _default, low, high, _why in RATES:
        try:
            number = Decimal(str(values.get(key) or "").strip().replace(",", ""))
        except InvalidOperation as exc:
            raise DomainError(f"{name}: enter a number.") from exc
        if not number.is_finite() or not low <= number <= high:
            raise DomainError(f"{name}: enter a number from {low:,} to {high:,}.")
        clean[key] = format(number.quantize(Decimal("0.01")), "f")
    everyone = dict(session.get("cost_rates") or {})
    everyone[str(company_id)] = clean
    session["cost_rates"] = everyone


def reset_rates(company_id):
    everyone = dict(session.get("cost_rates") or {})
    everyone.pop(str(company_id), None)
    session["cost_rates"] = everyone


def rupees(value):
    """Rs 84,500 · Rs 12.4 lakh · Rs 2.25 crore: how money is said in a Pakistani factory."""
    value = Decimal(value or 0)
    sign, value = ("-" if value < 0 else ""), abs(value)
    if value >= 9_995_000:
        return f"{sign}Rs {value / 10_000_000:.2f} crore"
    if value >= 99_950:
        return f"{sign}Rs {value / 100_000:.1f} lakh"
    if value >= 1000:
        return f"{sign}Rs {int((value / 100).to_integral_value()) * 100:,}"
    return f"{sign}Rs {int(value.to_integral_value()):,}"


# ---------- Losses ----------


@dataclass
class Period:
    start: object
    end: object
    good: int = 0
    rejects: int = 0
    clock: Decimal = ZERO  # operator-minutes at work
    earned: Decimal = ZERO  # standard minutes of the good pieces
    approved: Decimal = ZERO  # stopped operator-minutes the efficiency rule leaves out
    defective: int = 0
    stopped: Decimal = ZERO  # operator-minutes
    slow: Decimal = ZERO  # operator-minutes short of plan while running
    reasons: dict = field(default_factory=dict)  # reason id -> operator-minutes
    lines: dict = field(default_factory=dict)  # line id -> slow operator-minutes
    rejected: dict = field(default_factory=dict)  # line id -> rejected pieces
    repaired: dict = field(default_factory=dict)  # line id -> pieces found with defects
    rates: Rates | None = None

    @property
    def efficiency(self):
        """The dashboard's rule: earned ÷ (clock − approved off-standard)."""
        available = self.clock - self.approved
        return self.earned / available * 100 if available > 0 else None

    @property
    def costs(self):
        hour = self.rates.labour / 60
        return {
            "slow": self.slow * hour,
            "stops": self.stopped * hour,
            "rejects": self.rejects * self.rates.garment,
            "rework": self.defective * self.rates.rework * hour,
        }

    @property
    def total(self):
        return sum(self.costs.values(), ZERO)

    @property
    def per_piece(self):
        """Loss carried by each good piece; comparable between short and full weeks."""
        return self.total / self.good if self.good else None

    @property
    def shares(self):
        """[(key, label, how it is reduced, rupees, percent of total)], largest first."""
        costs, total = self.costs, self.total
        rows = [
            (key, name, how, costs[key], costs[key] / total * 100 if total else ZERO)
            for key, name, how in CAUSES
        ]
        return sorted(rows, key=lambda row: row[3], reverse=True)


def latest_day(company_id, today=None):
    return db.session.scalar(
        select(func.max(OutputLog.day)).where(
            OutputLog.organization_id == company_id, OutputLog.day <= (today or local_today())
        )
    )


def _rows(company_id, model, columns, start, end, *extra):
    names = ("id", "corrects_id", "recorded_at", "work_center_id", "day", *columns)
    query = select(*(getattr(model, name) for name in names)).where(
        model.organization_id == company_id, model.day >= start, model.day <= end, *extra
    )
    return shopfloor.effective(db.session.execute(query).all()).values()


def periods(company_id, windows, priced):
    """One Period for each (first day, last day), read in one pass over the whole range."""
    start, end = min(w[0] for w in windows), max(w[1] for w in windows)
    found = [Period(a, b, rates=priced) for a, b in windows]
    where = {}
    for period in found:
        day = period.start
        while day <= period.end:
            where[day] = period
            day += timedelta(days=1)

    clock, earned, stopped, approved = {}, {}, {}, {}
    off_standard = set(
        db.session.scalars(
            select(DowntimeReason.id).where(
                DowntimeReason.organization_id == company_id,
                DowntimeReason.efficiency_rule == "off_standard",
            )
        )
    )
    day_clock = {}
    for row in _rows(
        company_id, OutputLog,
        ("good_pieces", "rejects", "operators", "minutes", "sam"), start, end,
    ):  # fmt: skip
        period = where.get(row.day)
        if period is None:
            continue
        period.good += row.good_pieces
        period.rejects += row.rejects
        if row.rejects:
            sofar = period.rejected.get(row.work_center_id, 0)
            period.rejected[row.work_center_id] = sofar + row.rejects
        period.clock += row.operators * row.minutes
        period.earned += row.good_pieces * row.sam
        key = (period.start, row.work_center_id)
        clock[key] = clock.get(key, ZERO) + row.operators * row.minutes
        shift = (row.day, row.work_center_id)
        day_clock[shift] = day_clock.get(shift, ZERO) + row.operators * row.minutes
        earned[key] = earned.get(key, ZERO) + row.good_pieces * row.sam
    for row in _rows(
        company_id, DowntimeEvent, ("reason_id", "minutes", "operators_affected"), start, end
    ):
        period = where.get(row.day)
        if period is None or not row.minutes:
            continue
        lost = Decimal(row.minutes * row.operators_affected)
        period.stopped += lost
        period.reasons[row.reason_id] = period.reasons.get(row.reason_id, ZERO) + lost
        key = (period.start, row.work_center_id)
        stopped[key] = stopped.get(key, ZERO) + lost
        if row.reason_id in off_standard:
            shift = (row.day, row.work_center_id)
            approved[shift] = approved.get(shift, ZERO) + lost
    # As on the dashboard, a line cannot have more approved lost time in a day than it worked.
    for (day, line_id), lost in approved.items():
        where[day].approved += min(lost, day_clock.get((day, line_id), ZERO))
    for row in _rows(
        company_id, LineQualityCheck, ("defective_pieces",), start, end,
    ):  # fmt: skip
        period = where.get(row.day)
        if period is not None and row.defective_pieces:
            period.defective += row.defective_pieces
            sofar = period.repaired.get(row.work_center_id, 0)
            period.repaired[row.work_center_id] = sofar + row.defective_pieces

    lines = balancing.sewing_lines(company_id)
    planned = {k: v[3] for k, v in shopfloor.line_targets(company_id, lines).items()}
    by_start = {period.start: period for period in found}
    for key, minutes in clock.items():
        period, line_id = by_start[key[0]], key[1]
        running = minutes - min(stopped.get(key, ZERO), minutes)
        gap = planned.get(line_id, ZERO) / 100 * running - earned[key]
        if gap > 0:
            period.slow += gap
            period.lines[line_id] = gap
    return found


@dataclass
class Recorded:
    """The newest entry from the floor, said in one sentence."""

    row: object
    text: str
    order_id: object = None
    trouble: bool = False  # rejects, defects or a stop


def last_recorded(company_id):
    newest = [
        db.session.scalar(
            select(model)
            .where(model.organization_id == company_id)
            .order_by(model.recorded_at.desc(), model.id)
            .limit(1)
        )
        for model in (OutputLog, DowntimeEvent, LineQualityCheck)
    ]
    newest = [row for row in newest if row is not None]
    if not newest:
        return None
    row = max(newest, key=lambda found: found.recorded_at)
    line = db.session.get(WorkCenter, row.work_center_id).name
    if isinstance(row, DowntimeEvent):
        reason = db.session.get(DowntimeReason, row.reason_id).name
        return Recorded(row, f"{line} stopped for {row.minutes} minutes: {reason}", trouble=True)
    if isinstance(row, LineQualityCheck):
        text = f"{line}: {row.defects} defects in {row.pieces_checked} pieces checked"
        return Recorded(row, text, row.production_order_id, bool(row.defects))
    text = f"{line} recorded hour {row.hour}: {row.good_pieces:,} good, {row.rejects:,} rejected"
    return Recorded(row, text, row.production_order_id, bool(row.rejects))


def late_orders(company_id):
    """[(order, days late)] for open orders planned to finish after its ship date, worst first."""
    orders = db.session.scalars(
        select(ProductionOrder).where(
            ProductionOrder.organization_id == company_id,
            ProductionOrder.status.in_(("planned", "released")),
            ProductionOrder.planned_finish_on > ProductionOrder.ex_factory_on,
        )
    ).all()
    rows = [(o, (o.planned_finish_on - o.ex_factory_on).days) for o in orders]
    return sorted(rows, key=lambda row: (row[1], row[0].quantity), reverse=True)


def order_counts(company_id):
    """(open orders, those planned to finish by their ship date)."""
    return db.session.execute(
        select(
            func.count(ProductionOrder.id),
            func.count(ProductionOrder.id).filter(
                ProductionOrder.planned_finish_on <= ProductionOrder.ex_factory_on
            ),
        ).where(
            ProductionOrder.organization_id == company_id,
            ProductionOrder.status.in_(("planned", "released")),
        )
    ).one()


@dataclass
class Brief:
    """The owner's screen: orders now, and the last seven days with output."""

    period: Period | None
    before: Period | None
    late: list
    orders: int
    on_time: int
    rates: Rates
    actions: list = field(default_factory=list)

    @property
    def change(self):
        """Percent change of the loss per good piece against the seven days before."""
        if self.period is None:
            return None
        now_, then = self.period.per_piece, self.before.per_piece
        return (now_ - then) / then * 100 if now_ is not None and then else None

    @property
    def headline(self):
        if self.late:
            n = len(self.late)
            return f"{n} order{'s' if n != 1 else ''} need{'s' if n == 1 else ''} you today"
        if not self.orders:
            return "No open orders yet"
        return "Every order is on time"


@dataclass
class Action:
    tone: str  # bad, wait or good
    title: str
    why: str
    money: str
    endpoint: str
    args: dict
    button: str


def brief(company_id, today=None):
    today = today or local_today()
    latest = latest_day(company_id, today)
    priced = rates(company_id)
    period = before = None
    if latest is not None:
        start = latest - timedelta(days=6)
        period, before = periods(
            company_id,
            [(start, latest), (start - timedelta(days=7), start - timedelta(days=1))],
            priced,
        )
    orders, on_time = order_counts(company_id)
    found = Brief(period, before, late_orders(company_id), orders, on_time, priced)
    found.actions = _actions(company_id, found)
    return found


def _actions(company_id, found):
    """What to do first: late orders, then the two causes that cost the most."""
    planning, period = jobroles.sees(company_id, "planning"), found.period
    rows = []
    if found.late:
        order, days = found.late[0]
        n = len(found.late)
        worst = (
            f"{order.reference} will finish {days} day{'s' if days != 1 else ''} late, "
            f"due {order.ex_factory_on.day} {order.ex_factory_on:%b}."
        )
        rows.append(
            Action(
                "bad",
                f"{n} order{'s' if n != 1 else ''} will be late",
                worst if n == 1 else f"The worst: {worst}",
                "",
                "planning.board" if planning else "insights.board",
                {"fix": 1} if planning else {},
                f"Fix {'them' if n != 1 else 'it'}" if planning else "See orders at risk",
            )
        )
    if period:
        for key, _name, _how, money, _share in period.shares[:2]:
            action = money and _cause_action(company_id, period, key, money, planning)
            if action:
                rows.append(action)
    return rows


def _cause_action(company_id, period, key, money, planning):
    """Where to start on one cause of loss: the line or reason behind most of it."""
    if key == "stops":
        reason_id, minutes = max(period.reasons.items(), key=lambda item: item[1])
        reason = db.session.get(DowntimeReason, reason_id)
        return Action(
            "wait",
            f"Lines stopped most for: {reason.name.lower()}",
            f"{minutes / period.stopped * 100:.0f}% of all stopped time.",
            f"Stops cost about {rupees(money)} in 7 days",
            "insights.costs",
            {},
            "See every reason",
        )
    by_line = {"slow": period.lines, "rejects": period.rejected, "rework": period.repaired}[key]
    if not by_line:
        return None
    line_id, amount = max(by_line.items(), key=lambda item: item[1])
    line = db.session.get(WorkCenter, line_id)
    cost = f"about {rupees(period.costs[key] * amount / sum(by_line.values()))} in 7 days"
    if key == "slow":
        return Action(
            "wait",
            f"{line.name} is furthest below its plan",
            "One slow station usually holds back the whole line.",
            f"This line lost {cost}",
            "balancing.visual" if planning else "insights.costs",
            {"line_id": line_id} if planning else {},
            "Find the slow station" if planning else "See the cost",
        )
    floor = jobroles.sees(company_id, "floor")
    what = "rejects the most garments" if key == "rejects" else "repairs the most garments"
    return Action(
        "wait",
        f"{line.name} {what}",
        f"{amount:,} of the {sum(by_line.values()):,} pieces.",
        f"On this line, {cost}",
        "shopfloor.line_day" if floor else "insights.costs",
        {"line_id": line_id, "day": period.end.isoformat()} if floor else {},
        "Open the line" if floor else "See the cost",
    )


# ---------- Detail for the cost page ----------


def top_reasons(company_id, period, limit=5):
    names = dict(
        db.session.execute(
            select(DowntimeReason.id, DowntimeReason.name).where(
                DowntimeReason.organization_id == company_id
            )
        ).all()
    )
    ranked = sorted(period.reasons.items(), key=lambda item: item[1], reverse=True)[:limit]
    return [(names.get(k, "Other"), v, v / 60 * period.rates.labour) for k, v in ranked]


def top_lines(company_id, period, limit=5):
    ranked = sorted(period.lines.items(), key=lambda item: item[1], reverse=True)[:limit]
    lines = {line.id: line for line in balancing.sewing_lines(company_id)}
    return [(lines[k], v, v / 60 * period.rates.labour) for k, v in ranked if k in lines]
