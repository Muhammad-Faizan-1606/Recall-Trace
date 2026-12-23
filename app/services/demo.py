"""Running a demonstration: the people in the story, and putting the demo back to its start.

What people record is append-only, in the database too, so a demo is never "undone". Starting
over builds a second fictional factory beside the first (dated today) and then swaps them:
the people move to the new one and the old one is archived. Building takes under a minute
over many short requests, so nothing changes for the audience until the swap.

Works only in the fictional company (`factory_demo.SLUG`), for the people who administer it.
"""

import uuid

from flask_login import current_user
from sqlalchemy import select

from app.extensions import db
from app.models import (
    Membership,
    MembershipRole,
    Organization,
    Permission,
    Role,
    RolePermission,
    User,
    now,
)
from app.models.factory import PlanBaseline
from app.policies import forget_authorization, require
from app.services import factory_demo, jobroles, navigation
from app.services.audit import record as audit
from app.services.auth import password_hash
from app.services.business import DomainError, company_lock

NEXT = f"{factory_demo.SLUG}-next"
# The factory's owner in the story: sees everything and plans, but cannot manage access.
OWNER_ROLE = (
    "demo-factory-owner",
    "Factory owner",
    (
        "factory.read",
        "factory.read_all",
        "factory.plan",
        "factory.manage",
        "catalog.read",
        "trace.run",
        "case.prepare",
    ),
)
# email, name, role code, what they do in the story. All fictional; `.test` is never a real address.
PEOPLE = [
    ("kamran@lahoreknit.test", "Kamran Sheikh", OWNER_ROLE[0], "Owns the factory. Laptop."),
    ("sana@lahoreknit.test", "Sana Malik", "factory-planner", "Plans the orders. Laptop."),
    ("imran@lahoreknit.test", "Imran Ali", "factory-supervisor", "Supervises a line. Phone."),
    ("nadia@lahoreknit.test", "Nadia Hussain", "factory-quality", "Checks quality. Phone."),
    ("bilal@lahoreknit.test", "Bilal Ahmed", "factory-maintenance", "Repairs machines. Phone."),
]


def is_demo(company):
    return company is not None and company.slug == factory_demo.SLUG


def _steps():
    f = factory_demo

    def roles(organization, member):
        jobroles.install(organization.id)

    def order(index):
        return lambda organization, member: f.trace_order(organization, index)

    return [
        ("Buildings and machines", f.seed),
        ("Job roles", roles),
        ("Styles", f.seed_styles),
        ("Orders", f.seed_orders),
        ("Sewing lines", f.seed_balances),
        ("A week of work", f.seed_floor),
        ("Repairs", f.seed_maintenance),
        ("Quality checks", f.seed_quality),
        ("Alerts", f.seed_alerts),
        ("Yarn and fabric", lambda organization, member: f.trace_yarn(organization)),
        *((f"Shipments, order {i + 1}", order(i)) for i in range(len(f.YARN_USED))),
        ("The yarn complaint", lambda organization, member: f.trace_case(organization)),
        ("Buyers", f.seed_clients),
        ("Plan", f.seed_planner),
    ]


def total_steps():
    return len(_steps())


def _demo_company(company_id):
    """The demo company, for someone who administers it. Locked until the commit."""
    require(company_id, "access.manage")
    company = company_lock(company_id)
    require(company_id, "access.manage")
    if not is_demo(company):
        raise DomainError("Only the fictional demo factory can be started over.")
    return company


def _set_aside(company, moment):
    """Archive a demo factory under a name of its own, so its records stay as they were."""
    company.slug = f"{factory_demo.SLUG}-{moment:%Y%m%d%H%M%S}-{str(company.id)[:4]}"
    company.status, company.archived_at = "archived", moment


def moved(path):
    """Where a screen left open on a demo factory that was started over should go, if anywhere.

    Only for people who belong to the factory that replaced it; everyone else keeps the
    ordinary "not found" page.
    """
    parts = path.split("/")
    if len(parts) < 3 or parts[1] != "companies" or not current_user.is_authenticated:
        return None
    try:
        old = db.session.get(Organization, uuid.UUID(parts[2]))
    except ValueError:
        return None
    if old is None or old.archived_at is None or not old.slug.startswith(f"{factory_demo.SLUG}-"):
        return None
    current = db.session.scalar(
        select(Organization.id)
        .join(Membership, Membership.organization_id == Organization.id)
        .where(
            Organization.slug == factory_demo.SLUG,
            Organization.archived_at.is_(None),
            Membership.user_id == current_user.id,
            Membership.status == "active",
            Membership.archived_at.is_(None),
        )
    )
    return navigation.landing(current) if current else None


def begin(company_id):
    """Start an empty copy; one left over from an attempt that stopped halfway is set aside."""
    from app.core_admin import initialize

    _demo_company(company_id)
    left = db.session.scalar(select(Organization).where(Organization.slug == NEXT))
    if left is not None:
        _set_aside(left, now())
        db.session.flush()
    organization, _, _ = factory_demo.ensure_company(current_user, NEXT)
    initialize(organization)


def run_step(company_id, number):
    """Build one part of the copy; returns the name of the part that comes after it."""
    _demo_company(company_id)
    db.session.commit()
    steps = _steps()
    if not 0 <= number < len(steps):
        raise DomainError("There is no such step.")
    copy = db.session.scalar(select(Organization).where(Organization.slug == NEXT))
    member = copy and db.session.scalar(
        select(Membership).where(
            Membership.organization_id == copy.id, Membership.user_id == current_user.id
        )
    )
    if not member:
        raise DomainError("The new copy is missing. Start again.")
    steps[number][1](copy, member)
    db.session.commit()
    return steps[number + 1][0] if number + 1 < len(steps) else ""


def swap(company_id):
    """Put the finished copy in place of the demo factory. Returns the new company."""
    old = _demo_company(company_id)
    copy = db.session.scalar(select(Organization).where(Organization.slug == NEXT))
    if copy is None:
        raise DomainError("The new copy is missing. Start again.")
    # The plan is locked by the last step, so an unfinished copy never reaches the audience.
    if not db.session.scalar(
        select(PlanBaseline.id).where(PlanBaseline.organization_id == copy.id).limit(1)
    ):
        raise DomainError("The new copy is not finished. Start again.")
    _set_aside(old, now())
    db.session.flush()
    copy.slug = factory_demo.SLUG
    _move_owners(old.id, copy.id)
    _place_people(copy.id)
    audit(copy.id, "demo.started_over", "organizations", copy.id)
    db.session.commit()
    forget_authorization()
    return copy


def _member(company_id, user_id, role):
    member = db.session.scalar(
        select(Membership).where(
            Membership.organization_id == company_id, Membership.user_id == user_id
        )
    )
    if member is not None:
        return
    member = Membership(organization_id=company_id, user_id=user_id, status="active")
    db.session.add(member)
    db.session.flush()
    db.session.add(
        MembershipRole(organization_id=company_id, membership_id=member.id, role_id=role.id)
    )


def _role(company_id, code):
    return db.session.scalar(
        select(Role).where(Role.organization_id == company_id, Role.code == code)
    )


def _move_owners(old_id, new_id):
    """Everyone who owned the old copy owns the new one."""
    owner = _role(new_id, "owner")
    for user_id in db.session.scalars(
        select(Membership.user_id)
        .join(MembershipRole, MembershipRole.membership_id == Membership.id)
        .join(Role, Role.id == MembershipRole.role_id)
        .where(
            Membership.organization_id == old_id,
            Membership.status == "active",
            Membership.archived_at.is_(None),
            Role.code == "owner",
        )
    ).all():
        _member(new_id, user_id, owner)


def _place_people(company_id):
    """The story's people who have an account, each in their job role."""
    accounts = people_accounts()
    if not accounts:
        return
    code, name, codes = OWNER_ROLE
    if _role(company_id, code) is None:
        role = Role(organization_id=company_id, code=code, name=name)
        db.session.add(role)
        db.session.flush()
        for permission in db.session.scalars(select(Permission).where(Permission.code.in_(codes))):
            db.session.add(
                RolePermission(
                    organization_id=company_id, role_id=role.id, permission_id=permission.id
                )
            )
    for email, _, code, _ in PEOPLE:
        if email in accounts:
            _member(company_id, accounts[email].id, _role(company_id, code))


def people_accounts():
    return {
        user.email: user
        for user in db.session.scalars(
            select(User).where(User.email.in_([email for email, *_ in PEOPLE]))
        )
    }


def set_people(company_id, password):
    """Give the five fictional people an account each, all with the password chosen here."""
    _demo_company(company_id)
    if any(_role(company_id, code) is None for code, *_ in jobroles.JOB_ROLES):
        raise DomainError("Add the job roles under Team and access first.")
    try:
        hashed = password_hash(password)
    except ValueError as exc:
        raise DomainError(str(exc)) from exc
    accounts = people_accounts()
    for email, name, _, _ in PEOPLE:
        user = accounts.get(email)
        if user is None:
            db.session.add(User(email=email, display_name=name, password_hash=hashed))
        else:
            user.password_hash = hashed
            user.auth_version += 1  # signs out anyone still using the old password
    db.session.flush()
    _place_people(company_id)
    audit(company_id, "demo.people_set", "memberships", None, {"count": len(PEOPLE)})
    db.session.commit()
