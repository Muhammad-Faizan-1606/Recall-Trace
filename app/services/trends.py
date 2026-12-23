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

from app.clock import local_today, to_local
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
    today = today or local_today()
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
                and to_local(order.completed_at).date() <= order.ex_factory_on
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

    def display(self, value):
        """A value as the page shows it: one decimal for percentages and DHU."""
        if value is None:
            return "—"
        if self.unit == "%" or self.title == "Defects per 100 pieces":
            return f"{Decimal(value):.1f}{self.unit}"
        return f"{value}{self.unit}"

    def plot(self, width=300, height=128):
        """Geometry for the trail chart in viewBox units.

        The y-scale starts at zero and reaches the larger of 100 for percentages, the
        highest value and the target, so the target line is always on the chart. Weeks
        with no data break the trail; nothing is interpolated across a gap.
        """
        left, right, top, base = 10, width - 10, 18, height - 26
        values = [v for _, v, _ in self.bars]
        known = [Decimal(v) for v in values if v is not None]
        ceiling = Decimal(100) if self.unit == "%" else Decimal(0)
        scale_top = max(known + [ceiling, Decimal(self.target or 0), Decimal(1)])
        step = (right - left) / max(len(values) - 1, 1)

        def y_of(value):
            return round(base - float(Decimal(value) / scale_top) * (base - top), 2)

        points, runs, run = [], [], []
        for index, (label, value, _) in enumerate(self.bars):
            x = round(left + index * step, 2)
            if value is None:
                points.append({"x": x, "y": base, "label": label, "value": None, "text": "no data"})
                if run:
                    runs.append(run)
                run = []
                continue
            point = {
                "x": x,
                "y": y_of(value),
                "label": label,
                "value": value,
                "text": self.display(value),
            }
            points.append(point)
            run.append(point)
        if run:
            runs.append(run)
        lines = ["M" + " L".join(f"{p['x']} {p['y']}" for p in r) for r in runs if len(r) > 1]
        areas = [
            f"M{r[0]['x']} {base} L"
            + " L".join(f"{p['x']} {p['y']}" for p in r)
            + f" L{r[-1]['x']} {base} Z"
            for r in runs
            if len(r) > 1
        ]
        last = next((p for p in reversed(points) if p["value"] is not None), None)
        return {
            "width": width,
            "height": height,
            "left": left,
            "right": right,
            "top": top,
            "base": base,
            "scale_top": f"{float(scale_top):g}{self.unit}",
            "points": points,
            "lines": lines,
            "areas": areas,
            "singles": [r[0] for r in runs if len(r) == 1],
            "last": last,
            "target_y": y_of(self.target) if self.target is not None else None,
            "target_text": self.display(self.target) if self.target is not None else None,
        }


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
        _chart("Plan kept", "%", weeks, lambda w: w.adherence, Decimal(100), Decimal(90)),
        _chart("Sewing efficiency", "%", weeks, lambda w: w.efficiency, Decimal(100)),
        _chart(
            "Defects per 100 pieces",
            "",
            weeks,
            lambda w: w.dhu,
            None,
            Decimal("7.5"),
            higher_is_better=False,
        ),
        _chart(
            "Changeovers",
            "",
            weeks,
            lambda w: w.changeovers if w.changeovers else 0,
            higher_is_better=False,
        ),
    ]
