"""Buyer shipment schedule and revocable read-only share links (MCM gap G4).

The schedule lists one client's orders (a client is a customer partner; an order belongs
to the client its style is made for) with sewing dates, the planned finish, ex-factory and
a status:

    shipped    the order is complete
    late       planned to finish after ex-factory (or past ex-factory and not complete)
    at risk    delay risk is critical or warning (app/services/adherence.py)
    on track   otherwise
    not planned yet

A share link gives a merchandiser that one client's schedule without an account:

    - the token is 32 random bytes (URL-safe); only its SHA-256 is stored, so a database
      copy cannot be turned into working links, and the token is shown once;
    - it expires after 1 to 30 days and a planner can revoke it at any time;
    - the shared page shows only that client's orders and no other company data, sends
      no-store, no-referrer and noindex headers, and is rate limited;
    - each view updates a view count and time, and every create and revoke is audited.
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import date, timedelta

from flask import abort
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.clock import local_today
from app.extensions import db
from app.models import Organization, now
from app.models.factory import BuyerShareLink, ProductionOrder, Style
from app.models.master import Partner
from app.policies import membership_for, require
from app.services import adherence, clients, planning
from app.services.audit import record as audit
from app.services.business import DomainError, company_lock, scoped

PERMISSION = "factory.plan"
MAX_DAYS = 30
STATUS_NAMES = {
    "shipped": "Shipped",
    "late": "Late",
    "at_risk": "At risk",
    "on_track": "On track",
    "unplanned": "Not planned yet",
}


def digest(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@dataclass
class Line:
    order: ProductionOrder
    style: Style
    sewing_start: date | None
    sewing_end: date | None
    status: str
    risk: object = None

    @property
    def status_name(self):
        return STATUS_NAMES[self.status]


def client_ids(company_id):
    return set(clients.badges(company_id))


def schedule(company_id, partner_id, today=None):
    """[Line] for one client, by ex-factory date. Cancelled orders are left out."""
    today = today or local_today()
    styles = {
        s.id: s
        for s in db.session.scalars(
            select(Style).where(Style.organization_id == company_id, Style.buyer_id == partner_id)
        )
    }
    if not styles:
        return []
    orders = db.session.scalars(
        select(ProductionOrder)
        .where(
            ProductionOrder.organization_id == company_id,
            ProductionOrder.style_id.in_(list(styles)),
            ProductionOrder.status != "cancelled",
        )
        .order_by(ProductionOrder.ex_factory_on, ProductionOrder.reference)
    ).all()
    steps = planning.stored_steps(company_id, [o.id for o in orders])
    risks = adherence.risks(
        company_id, [o for o in orders if o.status in ("planned", "released")], today
    )
    lines = []
    for order in orders:
        sewing = next((s for s in steps.get(order.id, []) if s[0] == "sewing"), None)
        risk = risks.get(order.id)
        if order.status == "completed":
            status = "shipped"
        elif order.planned_finish_on is None:
            status = "late" if order.ex_factory_on < today else "unplanned"
        elif order.planned_finish_on > order.ex_factory_on or order.ex_factory_on < today:
            status = "late"
        elif risk is not None and risk.level in ("critical", "warning"):
            status = "at_risk"
        else:
            status = "on_track"
        lines.append(
            Line(
                order,
                styles[order.style_id],
                sewing[1] if sewing else None,
                sewing[2] if sewing else None,
                status,
                risk,
            )
        )
    return lines


def csv_rows(lines):
    return [
        (
            line.order.reference,
            line.style.code,
            line.style.name,
            line.order.colour,
            line.order.quantity,
            line.sewing_start.isoformat() if line.sewing_start else "",
            line.sewing_end.isoformat() if line.sewing_end else "",
            line.order.planned_finish_on.isoformat() if line.order.planned_finish_on else "",
            line.order.ex_factory_on.isoformat(),
            line.status_name,
        )
        for line in lines
    ]


CSV_HEADER = [
    "Order",
    "Style",
    "Style name",
    "Colour",
    "Pieces",
    "Sewing start",
    "Sewing end",
    "Planned finish",
    "Ex-factory",
    "Status",
]


def client(company_id, partner_id):
    partner = scoped(Partner, company_id, partner_id)
    if partner.id not in client_ids(company_id):
        raise DomainError("Only clients have a shipment schedule.")
    return partner


def links(company_id, partner_id):
    return db.session.scalars(
        select(BuyerShareLink)
        .where(
            BuyerShareLink.organization_id == company_id,
            BuyerShareLink.partner_id == partner_id,
        )
        .order_by(BuyerShareLink.created_at.desc())
    ).all()


def create_link(company_id, partner_id, values):
    """Create a share link. Returns (row, token); the token is never stored or shown again."""
    require(company_id, PERMISSION)
    label = str(values.get("label") or "").strip()
    if not label or len(label) > 80 or "\x00" in label:
        raise DomainError("Name the link (up to 80 characters), e.g. who it is for.")
    try:
        days = int(values.get("days") or MAX_DAYS)
    except (TypeError, ValueError) as exc:
        raise DomainError("Choose how many days the link works.") from exc
    if not 1 <= days <= MAX_DAYS:
        raise DomainError(f"A link works for 1 to {MAX_DAYS} days.")
    try:
        company_lock(company_id)
        require(company_id, PERMISSION)
        partner = client(company_id, partner_id)
        token = secrets.token_urlsafe(32)
        moment = now()
        row = BuyerShareLink(
            organization_id=company_id,
            partner_id=partner.id,
            token_sha256=digest(token),
            label=label,
            created_at=moment,
            expires_at=moment + timedelta(days=days),
            created_by_id=membership_for(company_id).id,
        )
        db.session.add(row)
        db.session.flush()
        audit(
            company_id, "factory.share_link_created", "buyer_share_links", row.id, {"count": days}
        )
        db.session.commit()
        return row, token
    except IntegrityError as exc:
        db.session.rollback()
        raise DomainError("Could not create the link; try again.") from exc
    except Exception:
        db.session.rollback()
        raise


def revoke_link(company_id, link_id, version, partner_id=None):
    """Revoke a link; with `partner_id`, a link of another client is treated as missing."""
    require(company_id, PERMISSION)
    try:
        company_lock(company_id)
        require(company_id, PERMISSION)
        row = scoped(BuyerShareLink, company_id, link_id, lock=True)
        if partner_id is not None and row.partner_id != partner_id:
            abort(404)
        if row.version != version:
            raise DomainError("This link changed; reload and try again.")
        if row.revoked_at is not None:
            raise DomainError("This link is already revoked.")
        row.revoked_at = now()
        row.revoked_by_id = membership_for(company_id).id
        db.session.flush()
        audit(company_id, "factory.share_link_revoked", "buyer_share_links", row.id)
        db.session.commit()
        return row
    except Exception:
        db.session.rollback()
        raise


def open_link(token):
    """The live link for a presented token, or None. Records the view.

    Runs without a signed-in user: the token alone decides which company and client.
    """
    if not isinstance(token, str) or not 20 <= len(token) <= 100:
        return None
    if not all(c.isalnum() or c in "-_" for c in token):
        return None
    moment = now()
    row = db.session.scalar(
        select(BuyerShareLink).where(BuyerShareLink.token_sha256 == digest(token)).with_for_update()
    )
    if row is None or row.revoked_at is not None or row.expires_at <= moment:
        db.session.rollback()
        return None
    company = db.session.get(Organization, row.organization_id)
    if company is None or company.status != "active" or company.archived_at is not None:
        db.session.rollback()
        return None
    row.view_count += 1
    row.last_viewed_at = moment
    db.session.commit()
    return row


def shared_schedule(row, today=None):
    """The schedule a link shows: computed without a membership, for its company only."""
    partner = db.session.scalar(
        select(Partner).where(
            Partner.organization_id == row.organization_id, Partner.id == row.partner_id
        )
    )
    return partner, schedule(row.organization_id, row.partner_id, today)
