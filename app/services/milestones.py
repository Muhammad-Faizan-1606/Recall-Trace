"""Critical-path milestones for every open order (MCM gap G3, its "WFM cascade").

Each milestone template is due a number of days before an anchor date of the order:

    plan_start    the first planned stage (usually knitting)
    sewing_start  the first planned sewing day
    ex_factory    the ex-factory date

    due date = anchor date − days before

Due dates follow the plan, so a re-plan moves them; only completions are stored. MCM
dates milestones from induction alone and calls one "overdue" from the date; here a person
records when it was actually done, and the alert checks raise an overdue milestone until
someone does.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from app.clock import local_today
from app.extensions import db
from app.models.factory import (
    MILESTONE_ANCHORS,
    MilestoneTemplate,
    OrderMilestone,
    ProductionOrder,
)
from app.policies import membership_for, require
from app.services.audit import record as audit
from app.services.business import DomainError, company_lock, scoped

PERMISSION = "factory.plan"
SOON_DAYS = 3
OPEN = ("draft", "planned", "released")
ANCHOR_NAMES = {
    "plan_start": "plan start",
    "sewing_start": "sewing start",
    "ex_factory": "ex-factory",
}
# A knitwear critical path; factories edit the days and owners.
STANDARD = (
    ("LD", "Lab dip approved", "Merchandising", "plan_start", 10),
    ("YRN", "Yarn in-house", "Sourcing", "plan_start", 2),
    ("FIT", "Fit sample approved", "Sampling / IE", "sewing_start", 21),
    ("PP", "PP sample approved", "QA", "sewing_start", 10),
    ("TRM", "Trims and accessories in-house", "Sourcing", "sewing_start", 4),
    ("FRI", "Final inspection booked", "QA", "ex_factory", 5),
)


def templates(company_id, include_archived=False):
    query = select(MilestoneTemplate).where(MilestoneTemplate.organization_id == company_id)
    if not include_archived:
        query = query.where(MilestoneTemplate.archived_at.is_(None))
    return db.session.scalars(
        query.order_by(MilestoneTemplate.sequence, MilestoneTemplate.code)
    ).all()


@dataclass
class Status:
    template: MilestoneTemplate
    due: date | None
    done: OrderMilestone | None
    state: str  # done, done_late, overdue, soon, upcoming, unplanned

    @property
    def days(self):
        """Days until due (negative when past due), or None."""
        return None if self.due is None else (self.due - local_today()).days


def anchors(order, sewing_start):
    return {
        "plan_start": order.planned_start_on,
        "sewing_start": sewing_start,
        "ex_factory": order.ex_factory_on,
    }


def state_for(due, done, today):
    if done is not None:
        return "done_late" if due is not None and done.completed_on > due else "done"
    if due is None:
        return "unplanned"
    if due < today:
        return "overdue"
    if (due - today).days <= SOON_DAYS:
        return "soon"
    return "upcoming"


def sewing_starts(company_id, order_ids):
    from app.services import planning

    return {
        order_id: next((first for stage, first, *_ in steps if stage == "sewing"), None)
        for order_id, steps in planning.stored_steps(company_id, order_ids).items()
    }


def statuses(company_id, orders, today=None):
    """{order id: [Status per template]} for the given orders."""
    today = today or local_today()
    rows = templates(company_id)
    ids = [o.id for o in orders]
    done = {}
    if ids:
        for row in db.session.scalars(
            select(OrderMilestone).where(
                OrderMilestone.organization_id == company_id,
                OrderMilestone.production_order_id.in_(ids),
            )
        ):
            done[(row.production_order_id, row.template_id)] = row
    starts = sewing_starts(company_id, ids)
    found = {}
    for order in orders:
        dates = anchors(order, starts.get(order.id))
        items = []
        for template in rows:
            base = dates.get(template.anchor)
            due = base - timedelta(days=template.days_before) if base else None
            record = done.get((order.id, template.id))
            items.append(Status(template, due, record, state_for(due, record, today)))
        found[order.id] = items
    return found


def open_orders(company_id):
    return db.session.scalars(
        select(ProductionOrder)
        .where(ProductionOrder.organization_id == company_id, ProductionOrder.status.in_(OPEN))
        .order_by(ProductionOrder.ex_factory_on, ProductionOrder.reference)
    ).all()


def load_list(company_id, today=None, weeks=4):
    """{owner: [(due, order, template)]} for milestones not done and due within `weeks`.

    Overdue items are included first so nothing slips off the list.
    """
    today = today or local_today()
    end = today + timedelta(weeks=weeks)
    orders = open_orders(company_id)
    found = statuses(company_id, orders, today)
    grouped = {}
    for order in orders:
        for item in found[order.id]:
            if item.done is None and item.due is not None and item.due <= end:
                grouped.setdefault(item.template.owner, []).append((item.due, order, item))
    for items in grouped.values():
        items.sort(key=lambda entry: (entry[0], entry[1].reference))
    return dict(sorted(grouped.items()))


def overdue(company_id, today=None):
    """[(order, Status)] for milestones past due and not completed, on open orders."""
    today = today or local_today()
    orders = open_orders(company_id)
    found = statuses(company_id, orders, today)
    return [
        (order, item) for order in orders for item in found[order.id] if item.state == "overdue"
    ]


# ---------- Changes ----------


def _commit(action):
    try:
        result = action()
        db.session.commit()
        return result
    except (IntegrityError, StaleDataError) as exc:
        db.session.rollback()
        raise DomainError(
            "That code is already used, or this changed meanwhile; reload and try again."
        ) from exc
    except Exception:
        db.session.rollback()
        raise


def _text(values, name, label, maximum, required=True):
    value = str(values.get(name) or "").strip()
    if "\x00" in value or len(value) > maximum:
        raise DomainError(f"{label} must be at most {maximum} characters.")
    if required and not value:
        raise DomainError(f"Enter the {label.lower()}.")
    return value or None


def _template_values(values):
    code = _text(values, "code", "Code", 12).upper()
    if not all(c.isalnum() or c == "-" for c in code) or not code.isascii():
        raise DomainError("Use letters, digits and dashes for the code.")
    anchor = values.get("anchor")
    if anchor not in MILESTONE_ANCHORS:
        raise DomainError("Choose what the milestone is counted back from.")
    try:
        days = int(values.get("days_before"))
        sequence = int(values.get("sequence") or 10)
    except (TypeError, ValueError) as exc:
        raise DomainError("Days before and order must be whole numbers.") from exc
    if not 0 <= days <= 180 or not 1 <= sequence <= 99:
        raise DomainError("Days before is 0–180 and order is 1–99.")
    return {
        "code": code,
        "name": _text(values, "name", "Name", 80),
        "owner": _text(values, "owner", "Owner", 60),
        "anchor": anchor,
        "days_before": days,
        "sequence": sequence,
    }


def save_template(company_id, values, template_id=None, version=None):
    require(company_id, PERMISSION)

    def action():
        company_lock(company_id)
        require(company_id, PERMISSION)
        clean = _template_values(values)
        if template_id:
            row = scoped(MilestoneTemplate, company_id, template_id, lock=True)
            if version is not None and row.version != version:
                raise DomainError("This milestone changed; reload and try again.")
        else:
            row = MilestoneTemplate(organization_id=company_id)
            db.session.add(row)
        for name, value in clean.items():
            setattr(row, name, value)
        db.session.flush()
        audit(company_id, "factory.milestone_saved", "milestone_templates", row.id)
        return row

    return _commit(action)


def archive_template(company_id, template_id, version):
    require(company_id, PERMISSION)

    def action():
        company_lock(company_id)
        require(company_id, PERMISSION)
        row = scoped(MilestoneTemplate, company_id, template_id, lock=True)
        if row.version != version:
            raise DomainError("This milestone changed; reload and try again.")
        if row.archived_at is None:
            from app.models import now

            row.archived_at = now()
        db.session.flush()
        audit(company_id, "factory.milestone_archived", "milestone_templates", row.id)
        return row

    return _commit(action)


def add_standard(company_id):
    """Create the standard knitwear milestones that do not exist yet."""
    require(company_id, PERMISSION)

    def action():
        company_lock(company_id)
        require(company_id, PERMISSION)
        existing = {
            row.code
            for row in db.session.scalars(
                select(MilestoneTemplate).where(MilestoneTemplate.organization_id == company_id)
            )
        }
        added = 0
        for index, (code, name, owner, anchor, days) in enumerate(STANDARD, start=1):
            if code in existing:
                continue
            db.session.add(
                MilestoneTemplate(
                    organization_id=company_id,
                    code=code,
                    name=name,
                    owner=owner,
                    anchor=anchor,
                    days_before=days,
                    sequence=index * 10 if index * 10 <= 99 else 99,
                )
            )
            added += 1
        db.session.flush()
        audit(company_id, "factory.milestones_added", "milestone_templates", None, {"count": added})
        return added

    return _commit(action)


def complete(company_id, order_id, template_id, values, today=None):
    """Record that an order passed a milestone (on a date not in the future)."""
    today = today or local_today()
    require(company_id, PERMISSION)

    def action():
        company_lock(company_id)
        require(company_id, PERMISSION)
        order = scoped(ProductionOrder, company_id, order_id)
        template = scoped(MilestoneTemplate, company_id, template_id)
        if order.status not in OPEN:
            raise DomainError("Milestones are recorded on open orders.")
        if template.archived_at:
            raise DomainError("That milestone is no longer used.")
        raw = values.get("completed_on") or today
        if isinstance(raw, str):
            try:
                raw = date.fromisoformat(raw)
            except ValueError as exc:
                raise DomainError("Enter the date as YYYY-MM-DD.") from exc
        if raw > today or raw < today - timedelta(days=365):
            raise DomainError("The completion date must be in the last year and not in the future.")
        note = _text(values, "note", "Note", 200, required=False)
        db.session.add(
            OrderMilestone(
                organization_id=company_id,
                production_order_id=order.id,
                template_id=template.id,
                completed_on=raw,
                completed_by_id=membership_for(company_id).id,
                note=note,
            )
        )
        db.session.flush()
        audit(
            company_id,
            "factory.milestone_completed",
            "order_milestones",
            order.id,
            {"step": template.code},
        )
        return order

    return _commit(action)


def reopen(company_id, order_id, template_id, version):
    """Remove a completion recorded by mistake (the audit log keeps the history)."""
    require(company_id, PERMISSION)

    def action():
        company_lock(company_id)
        require(company_id, PERMISSION)
        row = db.session.scalar(
            select(OrderMilestone)
            .where(
                OrderMilestone.organization_id == company_id,
                OrderMilestone.production_order_id == order_id,
                OrderMilestone.template_id == template_id,
            )
            .with_for_update()
        )
        if row is None or row.version != version:
            raise DomainError("This milestone changed; reload and try again.")
        template = scoped(MilestoneTemplate, company_id, template_id)
        db.session.delete(row)
        db.session.flush()
        audit(
            company_id,
            "factory.milestone_reopened",
            "order_milestones",
            order_id,
            {"step": template.code},
        )

    return _commit(action)
