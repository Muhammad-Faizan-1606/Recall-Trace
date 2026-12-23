"""Plan baselines, schedule adherence and delay risk (MCM gaps G5 and G6).

Baseline. "Lock week" copies the week's sewing plan into an append-only baseline:

    planned pieces (order, line) = Σ sewing SAM minutes booked that week ÷ garment SAM

Adherence. Actual pieces are the good pieces in the hourly output logs (the newest row
for each hour counts) for that order, on that line, in that week:

    a line meets plan  when actual ≥ 90% of planned
    adherence          = lines meeting plan ÷ lines with any output, in percent

A baseline line whose week has ended with no output at all is shown as missing, so a
line that never started is not hidden by the rule above (MCM's definition skips it).

Delay risk (MCM's formula, with the rate taken from real output):

    remaining   = ordered pieces − good pieces made
    rate        = good pieces over the order's last 5 production days ÷ those days
    days needed = remaining ÷ rate, rounded up
    score       = (days to the ship date − buffer) − days needed
    buffer      = the company's dispatch buffer (planning rules, default 2 days)

    score < 0 critical · < 3 warning · < 7 caution · otherwise on track

Orders with no output yet are judged from their plan: planned finish against ex-factory.
"""

import math
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.clock import local_today
from app.extensions import db
from app.models.factory import (
    BaselineLine,
    CapacityBooking,
    OutputLog,
    PlanBaseline,
    ProductionOrder,
    WorkCenter,
)
from app.policies import membership_for, require
from app.services import engineering
from app.services.audit import record as audit
from app.services.business import DomainError, company_lock
from app.services.capacity import week_start
from app.services.shopfloor import effective

PERMISSION = "factory.plan"
MEETS = Decimal("0.9")
RATE_DAYS = 5
LEVELS = ("critical", "warning", "caution", "on_track")
LEVEL_NAMES = {
    "critical": "Critical",
    "warning": "Warning",
    "caution": "Caution",
    "on_track": "On track",
}


# ---------- Baselines ----------


def planned_pieces(company_id, monday):
    """{(order id, line id): pieces} planned for sewing in the week starting `monday`."""
    end = monday + timedelta(days=6)
    minutes = {}
    for order_id, line_id, quantity in db.session.execute(
        select(
            CapacityBooking.production_order_id,
            CapacityBooking.work_center_id,
            CapacityBooking.quantity,
        ).where(
            CapacityBooking.organization_id == company_id,
            CapacityBooking.stage == "sewing",
            CapacityBooking.day >= monday,
            CapacityBooking.day <= end,
        )
    ):
        key = (order_id, line_id)
        minutes[key] = minutes.get(key, Decimal(0)) + quantity
    if not minutes:
        return {}
    orders = {
        o.id: o
        for o in db.session.scalars(
            select(ProductionOrder).where(
                ProductionOrder.organization_id == company_id,
                ProductionOrder.id.in_({order_id for order_id, _ in minutes}),
            )
        )
    }
    sams = engineering.bulletin_sams(company_id, list({o.bulletin_id for o in orders.values()}))
    pieces = {}
    for (order_id, line_id), total in minutes.items():
        sam = sams.get(orders[order_id].bulletin_id)
        if sam:
            count = int((total / Decimal(sam)).to_integral_value())
            if count > 0:
                pieces[(order_id, line_id)] = count
    return pieces


def lock_week(company_id, monday, note=None, today=None):
    """Store the week's current sewing plan as its baseline (a newer one supersedes)."""
    today = today or local_today()
    require(company_id, PERMISSION)
    if isinstance(monday, str):
        try:
            monday = date.fromisoformat(monday)
        except ValueError as exc:
            raise DomainError("Choose a week.") from exc
    if not isinstance(monday, date) or monday.weekday() != 0:
        raise DomainError("A planning week starts on a Monday.")
    if monday < week_start(today) or monday > week_start(today) + timedelta(weeks=4):
        raise DomainError("Lock this week or one of the next four.")
    text = str(note or "").strip() or None
    if text and (len(text) > 200 or "\x00" in text):
        raise DomainError("Keep the note under 200 characters.")
    try:
        company_lock(company_id)
        require(company_id, PERMISSION)
        pieces = planned_pieces(company_id, monday)
        if not pieces:
            raise DomainError("Nothing is planned for sewing that week, so there is no baseline.")
        baseline = PlanBaseline(
            organization_id=company_id,
            week_start=monday,
            locked_by_id=membership_for(company_id).id,
            note=text,
        )
        db.session.add(baseline)
        db.session.flush()
        for (order_id, line_id), count in sorted(pieces.items(), key=lambda p: str(p[0])):
            db.session.add(
                BaselineLine(
                    organization_id=company_id,
                    baseline_id=baseline.id,
                    production_order_id=order_id,
                    work_center_id=line_id,
                    planned_pieces=count,
                )
            )
        db.session.flush()
        audit(
            company_id,
            "factory.baseline_locked",
            "plan_baselines",
            baseline.id,
            {"count": len(pieces), "step": monday.isoformat()},
        )
        db.session.commit()
        return baseline
    except IntegrityError as exc:
        db.session.rollback()
        raise DomainError("The plan changed while locking; try again.") from exc
    except Exception:
        db.session.rollback()
        raise


def latest_baseline(company_id, monday):
    return db.session.scalar(
        select(PlanBaseline)
        .where(PlanBaseline.organization_id == company_id, PlanBaseline.week_start == monday)
        .order_by(PlanBaseline.created_at.desc(), PlanBaseline.id.desc())
        .limit(1)
    )


def actual_pieces(company_id, start, end, order_ids=None):
    """{(order id, line id): good pieces} from effective output logs between two days."""
    query = select(OutputLog).where(
        OutputLog.organization_id == company_id, OutputLog.day >= start, OutputLog.day <= end
    )
    if order_ids is not None:
        query = query.where(OutputLog.production_order_id.in_(order_ids))
    found = {}
    for row in effective(db.session.scalars(query).all()).values():
        key = (row.production_order_id, row.work_center_id)
        found[key] = found.get(key, 0) + row.good_pieces
    return found


@dataclass
class Row:
    order: ProductionOrder
    line: WorkCenter
    planned: int
    actual: int
    ended: bool

    @property
    def variance(self):
        return self.actual - self.planned

    @property
    def percent(self):
        return Decimal(self.actual) / self.planned * 100 if self.planned else None

    @property
    def state(self):
        if self.actual >= Decimal(self.planned) * MEETS:
            return "met"
        if self.actual == 0:
            return "missing" if self.ended else "waiting"
        return "short"


@dataclass
class Week:
    monday: date
    baseline: PlanBaseline | None
    rows: list

    @property
    def with_output(self):
        return [r for r in self.rows if r.actual > 0]

    @property
    def adherence(self):
        """Percent of baseline lines with output that reached 90% of plan, or None."""
        counted = self.with_output
        if not counted:
            return None
        return Decimal(sum(1 for r in counted if r.state == "met")) / len(counted) * 100

    @property
    def planned(self):
        return sum(r.planned for r in self.rows)

    @property
    def actual(self):
        return sum(r.actual for r in self.rows)


def week(company_id, monday, today=None):
    today = today or local_today()
    baseline = latest_baseline(company_id, monday)
    if baseline is None:
        return Week(monday, None, [])
    lines = db.session.scalars(
        select(BaselineLine).where(
            BaselineLine.organization_id == company_id, BaselineLine.baseline_id == baseline.id
        )
    ).all()
    orders = {
        o.id: o
        for o in db.session.scalars(
            select(ProductionOrder).where(
                ProductionOrder.organization_id == company_id,
                ProductionOrder.id.in_({row.production_order_id for row in lines}),
            )
        )
    }
    centers = {
        c.id: c
        for c in db.session.scalars(
            select(WorkCenter).where(WorkCenter.organization_id == company_id)
        )
    }
    actual = actual_pieces(company_id, monday, monday + timedelta(days=6), list(orders))
    ended = today > monday + timedelta(days=6)
    rows = [
        Row(
            orders[row.production_order_id],
            centers[row.work_center_id],
            row.planned_pieces,
            actual.get((row.production_order_id, row.work_center_id), 0),
            ended,
        )
        for row in lines
    ]
    rows.sort(key=lambda r: (r.line.code, r.order.reference))
    return Week(monday, baseline, rows)


def weekly_adherence(company_id, first_monday, weeks, today=None):
    """[(monday, adherence percent or None, lines counted)] oldest first."""
    found = []
    for n in range(weeks):
        monday = first_monday + timedelta(weeks=n)
        result = week(company_id, monday, today)
        found.append((monday, result.adherence, len(result.with_output)))
    return found


# ---------- Delay risk ----------


@dataclass
class Risk:
    order: ProductionOrder
    level: str
    score: int | None
    made: int
    remaining: int
    rate: Decimal | None
    days_left: int
    days_needed: int | None
    basis: str  # "output" or "plan"
    buffer: int = 2

    @property
    def name(self):
        return LEVEL_NAMES[self.level]

    @property
    def explanation(self):
        if self.basis == "plan":
            if self.order.planned_finish_on is None:
                return "Not planned yet: no finish date to compare with the ship date."
            return (
                f"No output yet. Planned finish {self.order.planned_finish_on:%d %b} leaves "
                f"{self.score} day{'s' if self.score != 1 else ''} before the ship date, "
                f"less {self.buffer} days' buffer."
            )
        return (
            f"{self.remaining:,} pieces left at {self.rate:.0f} a day = {self.days_needed} "
            f"days; {self.days_left} days to the ship date − {self.buffer} buffer → "
            f"{self.score} day{'s' if self.score not in (1, -1) else ''} of margin."
        )


def level_for(score):
    if score < 0:
        return "critical"
    if score < 3:
        return "warning"
    if score < 7:
        return "caution"
    return "on_track"


def risks(company_id, orders, today=None):
    """{order id: Risk} for planned and released orders."""
    from app.services import planning_rules

    today = today or local_today()
    ids = [o.id for o in orders]
    if not ids:
        return {}
    buffer = planning_rules.buffer_days(company_id)
    rows = effective(
        db.session.scalars(
            select(OutputLog).where(
                OutputLog.organization_id == company_id,
                OutputLog.production_order_id.in_(ids),
            )
        ).all()
    ).values()
    made, per_day = {}, {}
    for row in rows:
        made[row.production_order_id] = made.get(row.production_order_id, 0) + row.good_pieces
        days = per_day.setdefault(row.production_order_id, {})
        days[row.day] = days.get(row.day, 0) + row.good_pieces
    found = {}
    for order in orders:
        days_left = (order.ex_factory_on - today).days
        done = made.get(order.id, 0)
        remaining = max(order.quantity - done, 0)
        recent = sorted(per_day.get(order.id, {}).items())[-RATE_DAYS:]
        good_days = [pieces for _, pieces in recent if pieces > 0]
        if good_days:
            rate = Decimal(sum(good_days)) / len(good_days)
            needed = math.ceil(Decimal(remaining) / rate) if remaining else 0
            score = days_left - buffer - needed
            found[order.id] = Risk(
                order,
                level_for(score),
                score,
                done,
                remaining,
                rate,
                days_left,
                needed,
                "output",
                buffer,
            )
        elif order.planned_finish_on is not None:
            score = (order.ex_factory_on - order.planned_finish_on).days - buffer
            found[order.id] = Risk(
                order,
                level_for(score),
                score,
                done,
                remaining,
                None,
                days_left,
                None,
                "plan",
                buffer,
            )
        else:
            found[order.id] = Risk(
                order,
                "critical",
                None,
                done,
                remaining,
                None,
                days_left,
                None,
                "plan",
                buffer,
            )
    return found


def summary(found):
    counts = {level: 0 for level in LEVELS}
    for risk in found.values():
        counts[risk.level] += 1
    return counts
