"""The signed-in person's own account summary for the "Your account" page.

Everything here is read-only and limited to the current user's own rows: their
memberships (one per company), the role names inside each of those companies, their
authenticator state and their sessions. No other person's data is read.
"""

from dataclasses import dataclass

from flask_login import current_user
from sqlalchemy import select

from app.extensions import db
from app.models import Membership, MembershipRole, Organization, Role
from app.services import mfa, sessions


@dataclass(frozen=True)
class Place:
    company: Organization
    membership: Membership
    roles: tuple[str, ...]

    @property
    def partner(self):
        return self.membership.partner_id is not None

    @property
    def active(self):
        return self.membership.status == "active" and self.company.status == "active"


def places():
    """Every company this user belongs to, with their role names there, by company name."""
    rows = db.session.execute(
        select(Membership, Organization)
        .join(Organization, Organization.id == Membership.organization_id)
        .where(
            Membership.user_id == current_user.id,
            Membership.archived_at.is_(None),
            Organization.archived_at.is_(None),
        )
        .order_by(Organization.name)
    ).all()
    if not rows:
        return []
    roles = {}
    # Role and membership-role rows are matched within the same company (composite keys).
    for membership_id, name in db.session.execute(
        select(MembershipRole.membership_id, Role.name)
        .join(
            Role,
            (Role.id == MembershipRole.role_id)
            & (Role.organization_id == MembershipRole.organization_id),
        )
        .where(MembershipRole.membership_id.in_([m.id for m, _ in rows]))
        .order_by(Role.name)
    ):
        roles.setdefault(membership_id, []).append(name)
    return [Place(company, m, tuple(roles.get(m.id, ()))) for m, company in rows]


@dataclass(frozen=True)
class Protection:
    configured: bool
    enrolled: bool
    codes_left: int
    codes_total: int = mfa.RECOVERY_CODES


def protection(configured):
    factor = mfa.factor_for_user(current_user.id)
    enrolled = bool(factor and factor.verified_at)
    left = len(factor.recovery_code_hashes) if enrolled else 0
    return Protection(configured, enrolled, left)


def summary(configured):
    views = sessions.overview()
    return {
        "places": places(),
        "protection": protection(configured),
        "live_sessions": [v for v in views if v.live],
        "current_session": next((v for v in views if v.state == "current"), None),
    }
