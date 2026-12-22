"""Changeovers between orders on a sewing line (MCM gap G9).

MCM looks changeovers up in a fixed matrix of shade groups. Here they are derived from the
work itself: each style's published operation bulletin says which machine classes it needs.

    none   the same bulletin (same style revision) and the same colour
    flow   the same bulletin in another colour: thread and bobbin change   (default 20 min)
    minor  another style whose machines the line already has: jigs, folders and
           guides are reset                                                (default 60 min)
    major  another style that needs machine classes the line was not set
           up with: machines are plugged out and in, IE prepares            (default 240 min)

The sequence on a line is the order in which orders start sewing there, from the stored
capacity bookings. The planner uses the same ranking to break ties between lines (see
app/services/planning.py); changeover minutes are reported, not deducted from capacity.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select

from app.clock import local_today
from app.extensions import db
from app.models.factory import (
    BulletinOperation,
    CapacityBooking,
    MachineClass,
    ProductionOrder,
    Style,
    WorkCenter,
)

MINUTES = {"none": 0, "flow": 20, "minor": 60, "major": 240}
LABELS = {
    "none": "No changeover",
    "flow": "Flow (thread colour)",
    "minor": "Minor (jigs and folders)",
    "major": "Major (machines change)",
}


def machine_sets(company_id, bulletin_ids):
    """{bulletin id: frozenset of machine class ids its operations use}."""
    ids = [b for b in set(bulletin_ids) if b]
    found = {b: set() for b in ids}
    if ids:
        for bulletin_id, class_id in db.session.execute(
            select(BulletinOperation.bulletin_id, BulletinOperation.machine_class_id).where(
                BulletinOperation.organization_id == company_id,
                BulletinOperation.bulletin_id.in_(ids),
                BulletinOperation.machine_class_id.is_not(None),
            )
        ):
            found[bulletin_id].add(class_id)
    return {b: frozenset(classes) for b, classes in found.items()}


def classify(previous, current, sets):
    """Category for `current` following `previous`; both are (bulletin id, colour)."""
    if previous is None:
        return "none"
    if previous[0] == current[0]:
        return "none" if previous[1].strip().lower() == current[1].strip().lower() else "flow"
    before = sets.get(previous[0], frozenset())
    after = sets.get(current[0], frozenset())
    return "minor" if after <= before else "major"


def _sewing_runs(company_id, order_ids=None, start=None):
    """{line id: [(first day, last day, order id)]} from stored sewing bookings."""
    query = select(
        CapacityBooking.work_center_id,
        CapacityBooking.production_order_id,
        CapacityBooking.day,
    ).where(CapacityBooking.organization_id == company_id, CapacityBooking.stage == "sewing")
    if order_ids is not None:
        query = query.where(CapacityBooking.production_order_id.in_(order_ids))
    spans = {}
    for line_id, order_id, day in db.session.execute(query):
        first, last = spans.get((line_id, order_id), (day, day))
        spans[(line_id, order_id)] = (min(first, day), max(last, day))
    runs = {}
    for (line_id, order_id), (first, last) in spans.items():
        if start is None or last >= start:
            runs.setdefault(line_id, []).append((first, last, order_id))
    for items in runs.values():
        items.sort(key=lambda item: (item[0], item[1], str(item[2])))
    return runs


def last_bulletins(company_id, fixed_orders):
    """{line id: bulletin of the fixed order that sews there last} to seed a plan run."""
    by_id = {o.id: o for o in fixed_orders}
    found = {}
    for line_id, items in _sewing_runs(company_id, list(by_id)).items():
        found[line_id] = by_id[items[-1][2]].bulletin_id
    return found


@dataclass
class Change:
    line: object
    day: date
    before: object  # ProductionOrder or None
    after: object
    category: str
    added_classes: list = field(default_factory=list)
    alternatives: list = field(default_factory=list)

    @property
    def minutes(self):
        return MINUTES[self.category]

    @property
    def label(self):
        return LABELS[self.category]


def report(company_id, today=None, weeks=4):
    """Changeovers starting from today over the next `weeks`, with alternatives for majors."""
    today = today or local_today()
    end = today + timedelta(weeks=weeks)
    runs = _sewing_runs(company_id, start=today - timedelta(days=60))
    order_ids = {order_id for items in runs.values() for *_, order_id in items}
    orders = (
        {
            o.id: o
            for o in db.session.scalars(
                select(ProductionOrder).where(
                    ProductionOrder.organization_id == company_id,
                    ProductionOrder.id.in_(order_ids),
                )
            )
        }
        if order_ids
        else {}
    )
    lines = {
        line.id: line
        for line in db.session.scalars(
            select(WorkCenter).where(
                WorkCenter.organization_id == company_id, WorkCenter.department == "sewing"
            )
        )
    }
    sets = machine_sets(company_id, [o.bulletin_id for o in orders.values()])
    class_names = {
        row.id: row.code
        for row in db.session.scalars(
            select(MachineClass).where(MachineClass.organization_id == company_id)
        )
    }
    # What each line runs just before `end`, to suggest lines already set up for a style.
    setup_at = {}
    changes = []
    for line_id, items in runs.items():
        line = lines.get(line_id)
        if line is None:
            continue
        previous = None
        for first, _last, order_id in items:
            order = orders.get(order_id)
            if order is None:
                continue
            current = (order.bulletin_id, order.colour)
            if first < end:
                setup_at[line_id] = order.bulletin_id
            if today <= first < end:
                category = classify(
                    (previous.bulletin_id, previous.colour) if previous else None, current, sets
                )
                if category != "none":
                    added = sorted(
                        class_names.get(c, "?")
                        for c in sets.get(order.bulletin_id, frozenset())
                        - (sets.get(previous.bulletin_id, frozenset()) if previous else frozenset())
                    )
                    changes.append(Change(line, first, previous, order, category, added))
            previous = order
    for change in changes:
        if change.category != "major":
            continue
        needed = sets.get(change.after.bulletin_id, frozenset())
        change.alternatives = sorted(
            lines[line_id].code
            for line_id, bulletin_id in setup_at.items()
            if line_id != change.line.id
            and line_id in lines
            and needed <= sets.get(bulletin_id, frozenset())
        )[:4]
    changes.sort(key=lambda c: (c.day, c.line.code))
    styles = {
        s.id: s
        for s in db.session.scalars(select(Style).where(Style.organization_id == company_id))
    }
    totals = {key: 0 for key in ("flow", "minor", "major")}
    for change in changes:
        totals[change.category] += 1
    return changes, totals, styles


def weekly_counts(company_id, start, weeks):
    """[(week start, changeovers starting that week)] from stored sewing bookings."""
    runs = _sewing_runs(company_id)
    order_ids = {order_id for items in runs.values() for *_, order_id in items}
    orders = (
        {
            o.id: o
            for o in db.session.scalars(
                select(ProductionOrder).where(
                    ProductionOrder.organization_id == company_id,
                    ProductionOrder.id.in_(order_ids),
                )
            )
        }
        if order_ids
        else {}
    )
    sets = machine_sets(company_id, [o.bulletin_id for o in orders.values()])
    counts = {start + timedelta(weeks=n): 0 for n in range(weeks)}
    for items in runs.values():
        previous = None
        for first, _last, order_id in items:
            order = orders.get(order_id)
            if order is None:
                continue
            current = (order.bulletin_id, order.colour)
            monday = first - timedelta(days=first.weekday())
            if monday in counts and previous is not None:
                if classify((previous.bulletin_id, previous.colour), current, sets) != "none":
                    counts[monday] += 1
            previous = order
    return sorted(counts.items())
