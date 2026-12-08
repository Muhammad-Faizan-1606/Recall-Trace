"""Weekly factory trends with export (MCM gap G12).

For each of the last twelve weeks (Monday to Sunday):

    on-time delivery   orders due that week (ex-factory) that were completed on or before
                       ex-factory ÷ orders due that week that are completed or overdue
    adherence          from the week's latest plan baseline (app/services/adherence.py)
    efficiency         Σ good pieces × SAM ÷ (Σ operators × minutes − off-standard downtime)
    end-line DHU       defects ÷ pieces checked × 100, end-line checks only
    changeovers        changeovers starting that week on the sewing lines

Every figure comes from stored records; a week with nothing to measure shows a dash.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from app.extensions import db
from app.models.factory import (
    DowntimeEvent,
    DowntimeReason,
    LineQualityCheck,
    OutputLog,
    ProductionOrder,
)
from app.services import adherence, changeover
from app.services.capacity import week_start
from app.services.shopfloor import effective

WEEKS = 12


@dataclass
class WeekTrend:
    monday: date
    due: int = 0
    on_time: int = 0
    adherence: Decimal | None = None
    earned: Decimal = Decimal(0)
    available: Decimal = Decimal(0)
    pieces_checked: int = 0
    defects: int = 0
    changeovers: int = 0

    @property
    def otd(self):
        return Decimal(self.on_time) / self.due * 100 if self.due else None

    @property
    def efficiency(self):
        return self.earned / self.available * 100 if self.available > 0 else None

    @property
    def dhu(self):
        return Decimal(self.defects) / self.pieces_checked * 100 if self.pieces_checked else None

    def csv_row(self):
        def fmt(value):
            return "" if value is None else f"{value:.1f}"

        return [
            self.monday.isoformat(),
            self.due,
            self.on_time,
            fmt(self.otd),
            fmt(self.adherence),
            fmt(self.efficiency),
            fmt(self.dhu),
            self.changeovers,
        ]


def weekly(company_id, today=None, weeks=WEEKS):
    today = today or date.today()
    first = week_start(today) - timedelta(weeks=weeks - 1)
    last = first + timedelta(weeks=weeks, days=-1)
    found = {
        first + timedelta(weeks=n): WeekTrend(first + timedelta(weeks=n)) for n in range(weeks)
    }

    def bucket(day):
        return found.get(week_start(day))

    for order in db.session.scalars(
        select(ProductionOrder).where(
            ProductionOrder.organization_id == company_id,
            ProductionOrder.ex_factory_on >= first,
            ProductionOrder.ex_factory_on <= last,
            ProductionOrder.status != "cancelled",
        )
    ):
        week = bucket(order.ex_factory_on)
        completed = order.status == "completed"
        if completed or order.ex_factory_on < today:
            week.due += 1
            if (
                completed
                and order.completed_at
                and order.completed_at.date() <= order.ex_factory_on
            ):
                week.on_time += 1

    for row in effective(
        db.session.scalars(
            select(OutputLog).where(
                OutputLog.organization_id == company_id,
                OutputLog.day >= first,
                OutputLog.day <= last,
            )
        ).all()
    ).values():
        week = bucket(row.day)
        week.earned += Decimal(row.good_pieces) * Decimal(row.sam)
        week.available += Decimal(row.operators * row.minutes)
    off_standard = {
        r.id
        for r in db.session.scalars(
            select(DowntimeReason).where(
                DowntimeReason.organization_id == company_id,
                DowntimeReason.efficiency_rule == "off_standard",
            )
        )
    }
    for event in effective(
        db.session.scalars(
            select(DowntimeEvent).where(
                DowntimeEvent.organization_id == company_id,
                DowntimeEvent.day >= first,
                DowntimeEvent.day <= last,
            )
        ).all()
    ).values():
        if event.reason_id in off_standard:
            bucket(event.day).available -= Decimal(event.minutes * event.operators_affected)

    for check in effective(
        db.session.scalars(
            select(LineQualityCheck).where(
                LineQualityCheck.organization_id == company_id,
                LineQualityCheck.stage == "endline",
                LineQualityCheck.day >= first,
                LineQualityCheck.day <= last,
            )
        ).all()
    ).values():
        week = bucket(check.day)
        week.pieces_checked += check.pieces_checked
        week.defects += check.defects

    for monday, percent, _count in adherence.weekly_adherence(company_id, first, weeks, today):
        found[monday].adherence = percent
    for monday, count in changeover.weekly_counts(company_id, first, weeks):
        found[monday].changeovers = count
    return [found[m] for m in sorted(found)]


@dataclass
class Chart:
    title: str
    unit: str
    bars: list  # [(label, value or None, height 0-100)]
    target: Decimal | None = None
    higher_is_better: bool = True

    @property
    def latest(self):
        values = [v for _, v, _ in self.bars if v is not None]
        return values[-1] if values else None


def _chart(title, unit, weeks, getter, ceiling=None, target=None, higher_is_better=True):
    values = [getter(w) for w in weeks]
    top = ceiling or max([v for v in values if v is not None] + [Decimal(1)])
    bars = [
        (
            w.monday.strftime("%d %b"),
            v,
            0 if v is None else max(2, min(100, int(Decimal(v) / Decimal(top) * 100))),
        )
        for w, v in zip(weeks, values, strict=True)
    ]
    return Chart(title, unit, bars, target, higher_is_better)


def charts(weeks):
    return [
        _chart("On-time delivery", "%", weeks, lambda w: w.otd, Decimal(100), Decimal(95)),
        _chart("Schedule adherence", "%", weeks, lambda w: w.adherence, Decimal(100), Decimal(90)),
        _chart("Sewing efficiency", "%", weeks, lambda w: w.efficiency, Decimal(100)),
        _chart(
            "End-line DHU", "", weeks, lambda w: w.dhu, None, Decimal("7.5"), higher_is_better=False
        ),
        _chart(
            "Changeovers",
            "",
            weeks,
            lambda w: w.changeovers if w.changeovers else 0,
            higher_is_better=False,
        ),
    ]
