"""Planning rules (MCM gap G14): the dispatch buffer and client-dedicated sewing lines.

MCM keeps a page of planner rules. Two of them change what our plan should do and were
missing here; the others already exist in another form (see the comparison document):

    dispatch buffer   days kept back before ex-factory for finishing, QA and dispatch.
                      Delay risk measures each order's margin after this buffer
                      (app/services/adherence.py). Default 2 days, allowed 0 to 30.

    client lines      a sewing line can be kept for one or more clients. When the rule is
                      on, the scheduler only places a client's order on lines kept for that
                      client or kept for nobody; a line kept for other clients is skipped.
                      When it is off, the assignments are remembered but not used.

The rules live in one row per company, created on the first save; until then the
defaults apply. Saving re-plans every open order, as attendance and frozen weeks do.
"""

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select

from app.clock import local_today
from app.extensions import db
from app.models.factory import LineClient, PlanningRules, Style, WorkCenter
from app.policies import membership_for, require
from app.services.attendance import _commit, _int
from app.services.audit import record as audit
from app.services.business import DomainError, company_lock

PERMISSION = "factory.plan"
DEFAULT_BUFFER_DAYS = 2
MAX_BUFFER_DAYS = 30


@dataclass(frozen=True)
class Rules:
    dispatch_buffer_days: int = DEFAULT_BUFFER_DAYS
    client_lines: bool = False
    version: int | None = None  # None until the company first saves its rules


def current(company_id):
    row = db.session.scalar(
        select(PlanningRules).where(PlanningRules.organization_id == company_id)
    )
    if row is None:
        return Rules()
    return Rules(row.dispatch_buffer_days, row.client_lines, row.version)


def buffer_days(company_id):
    return current(company_id).dispatch_buffer_days


def line_clients(company_id):
    """{sewing line id: frozenset of client partner ids it is kept for}."""
    found = {}
    for line_id, partner_id in db.session.execute(
        select(LineClient.work_center_id, LineClient.partner_id).where(
            LineClient.organization_id == company_id
        )
    ):
        found.setdefault(line_id, set()).add(partner_id)
    return {line_id: frozenset(ids) for line_id, ids in found.items()}


def style_clients(company_id):
    """{style id: client partner id} for styles that have a buyer."""
    return dict(
        db.session.execute(
            select(Style.id, Style.buyer_id).where(
                Style.organization_id == company_id, Style.buyer_id.is_not(None)
            )
        ).all()
    )


def allows(kept_for, client_id):
    """May an order for `client_id` use a line kept for `kept_for` (empty = kept for nobody)?"""
    return not kept_for or client_id in kept_for


def sewing_lines(company_id):
    return db.session.scalars(
        select(WorkCenter)
        .where(
            WorkCenter.organization_id == company_id,
            WorkCenter.department == "sewing",
            WorkCenter.archived_at.is_(None),
        )
        .order_by(WorkCenter.code)
    ).all()


def _uuid(value):
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError, AttributeError) as exc:
        raise DomainError("Choose clients from the list.") from exc


def save(company_id, values, today=None):
    """Save the rules and every line's clients from the rules form, then re-plan.

    `values` is the submitted form: dispatch_buffer_days, client_lines ("on" when ticked),
    rules_version (the rules row version shown, or empty when none existed) and, per sewing
    line, the list `line-<line id>` of client partner ids it is kept for.
    """
    from app.services import clients as client_service
    from app.services import planning

    today = today or local_today()
    require(company_id, PERMISSION)

    def action():
        company_lock(company_id)
        require(company_id, PERMISSION)
        buffer = _int(values.get("dispatch_buffer_days"), "Dispatch buffer", 0, MAX_BUFFER_DAYS)
        client_lines = values.get("client_lines") in ("on", "1", "true")
        row = db.session.scalar(
            select(PlanningRules)
            .where(PlanningRules.organization_id == company_id)
            .with_for_update()
        )
        shown = str(values.get("rules_version") or "")
        if (row is None and shown) or (row is not None and shown != str(row.version)):
            raise DomainError("Someone changed the planning rules; reload and try again.")

        customers = set(client_service.badges(company_id))
        lines = {line.id: line for line in sewing_lines(company_id)}
        wanted = set()
        for key in values:
            if not key.startswith("line-"):
                continue
            line_id = _uuid(key[5:])
            if line_id not in lines:
                raise DomainError("Client lines apply to active sewing lines.")
            for partner in values.getlist(key) if hasattr(values, "getlist") else [values[key]]:
                partner_id = _uuid(partner)
                if partner_id not in customers:
                    raise DomainError("Choose clients from the list.")
                wanted.add((line_id, partner_id))

        existing = {
            (r.work_center_id, r.partner_id): r
            for r in db.session.scalars(
                select(LineClient).where(LineClient.organization_id == company_id).with_for_update()
            )
        }
        # Assignments on archived lines are left alone; the form never shows them.
        removed = [r for key, r in existing.items() if key not in wanted and key[0] in lines]
        added = [key for key in wanted if key not in existing]
        for r in removed:
            db.session.delete(r)
        for line_id, partner_id in sorted(added, key=str):
            db.session.add(
                LineClient(
                    organization_id=company_id, work_center_id=line_id, partner_id=partner_id
                )
            )

        if row is None:
            row = PlanningRules(organization_id=company_id)
            db.session.add(row)
        row.dispatch_buffer_days = buffer
        row.client_lines = client_lines
        row.updated_by_id = membership_for(company_id).id
        db.session.flush()
        audit(
            company_id,
            "factory.planning_rules_saved",
            "planning_rules",
            row.id,
            {"quantity": buffer, "status": "client lines on" if client_lines else "client lines off",
             "count": len(wanted)},
        )  # fmt: skip
        planning.replan(company_id, today)
        return current(company_id)

    return _commit(action)
