"""The menu: five places named after the question they answer, plus Setup.

Every page belongs to one place. A place shows its few everyday pages as tabs and keeps the
rest under "More"; the command palette (Ctrl K) still lists every page the person may open.
Only what is *shown* is decided here. Each page checks access for itself.
"""

from dataclasses import dataclass, field

from flask import g, request, url_for
from sqlalchemy import select

from app.extensions import db
from app.models import Membership, Organization
from app.models.factory import WorkCenter
from app.policies import allowed
from app.services import demo, jobroles


@dataclass
class Page:
    label: str
    href: str
    icon: str
    prefixes: tuple
    more: bool = False
    quiet: bool = False  # alone, not a reason to show the place in the menu
    current: bool = False


@dataclass
class Place:
    key: str
    label: str
    icon: str
    more_label: str = "More"
    pages: list = field(default_factory=list)
    current: bool = False

    @property
    def href(self):
        return self.pages[0].href

    @property
    def listed(self):
        return any(not page.quiet for page in self.pages)

    @property
    def tabs(self):
        return [page for page in self.pages if not page.more]

    @property
    def rest(self):
        return [page for page in self.pages if page.more]


def has_factory(company_id):
    """Whether the company has set up any work centre (asked once per request)."""
    known = g.setdefault("_has_factory", {})
    if company_id not in known:
        known[company_id] = (
            db.session.scalar(
                select(WorkCenter.id)
                .where(WorkCenter.organization_id == company_id, WorkCenter.archived_at.is_(None))
                .limit(1)
            )
            is not None
        )
    return known[company_id]


def runs_factory(company_id):
    return jobroles.shows(company_id, "factory.read") and has_factory(company_id)


def landing(company_id):
    """The first screen for this person: planners start at Orders, everyone else at Today."""
    if not runs_factory(company_id):
        endpoint = "home.index" if jobroles.simple_mode(company_id) else "overview.overview"
    else:
        codes = jobroles.display_codes(company_id)
        leads = codes & {"factory.manage", "access.manage", jobroles.READ_ALL}
        endpoint = "planning.board" if "factory.plan" in codes and not leads else "home.index"
    return url_for(endpoint, company_id=company_id)


def start(user):
    """Where a person lands after signing in: their company, or the list if they have several."""
    memberships = db.session.scalars(
        select(Membership)
        .join(Organization, Organization.id == Membership.organization_id)
        .where(
            Membership.user_id == user.id,
            Membership.status == "active",
            Membership.archived_at.is_(None),
            Organization.status == "active",
            Organization.archived_at.is_(None),
        )
        .limit(2)
    ).all()
    if len(memberships) == 1 and memberships[0].partner_id is None:
        return landing(memberships[0].organization_id)
    return url_for("catalog.companies")


def menu(company_id):
    """Every place this person has, with the current page marked."""

    def sees(area):
        return jobroles.sees(company_id, area)

    def shows(*codes):
        return jobroles.shows(company_id, *codes)

    base = f"/companies/{company_id}"
    factory = f"{base}/factory/"

    def page(label, icon, endpoint, *under, more=False, quiet=False, **args):
        if endpoint != "security.index":
            args["company_id"] = company_id
        href = url_for(endpoint, **args)
        return Page(label, href, icon, under or (href,), more, quiet)

    def place(key, label, icon, *pages, more_label="More"):
        return Place(key, label, icon, more_label, [p for p in pages if p])

    planning, running = sees("planning"), runs_factory(company_id)
    catalog = shows("catalog.read")
    admin = allowed(company_id, "access.manage") and jobroles.is_admin_view(company_id)
    recall_page = catalog and page(
        "Recall overview", "scan-search", "overview.overview", more=running
    )
    clients_page = sees("dashboard") and page(
        "Clients", "building-2", "clients.listing", factory + "clients", more=not planning
    )
    places = [
        place(
            "today", "Today", "layout-dashboard",
            not running and recall_page,
            page("Today" if running else "Home", "layout-dashboard", "home.index"),
            sees("dashboard") and page(
                "Alerts", "alert-triangle", "insights.listing", factory + "alerts"
            ),
            sees("dashboard") and page(
                "Factory map", "map-pin", "insights.map", factory + "map"
            ),
            sees("dashboard") and jobroles.sees_costs(company_id) and page(
                "What problems cost", "gauge", "insights.costs", factory + "costs", more=True
            ),
            sees("dashboard") and page(
                "Dashboard", "layout-dashboard", "insights.board", factory + "dashboard", more=True
            ),
            sees("dashboard") and page(
                "Trends", "trending-up", "planner.trend_page", factory + "trends", more=True
            ),
            running and recall_page,
            not planning and clients_page,
        ),
        place(
            "orders", "Orders", "clipboard-check",
            *(planning and (
                page("Plan", "calendar", "planning.board", factory + "planning"),
                page("Order list", "clipboard-check", "planning.orders", factory + "orders"),
                clients_page,
                page("Delay risk", "hourglass", "planner.risk", factory + "risk", more=True),
                page("Critical path", "flag", "planner.critical_path",
                     factory + "critical-path", more=True),
                page("Capacity", "layers", "factory.overview", more=True),
                page("Buyer schedules", "truck", "buyer.index",
                     factory + "buyer-schedule", more=True),
                page("Optimizer", "sliders", "planner.optimizer_page",
                     factory + "optimizer", more=True),
                page("Changeovers", "swap", "planner.changeovers",
                     factory + "changeovers", more=True),
                page("Attendance & OT", "user-clock", "planner.attendance_grid",
                     factory + "attendance", more=True),
                page("Plan vs actual", "gauge", "planner.adherence_week",
                     factory + "adherence", more=True),
            ) or ()),
            more_label="More tools",
        ),
        place(
            "floor", "Floor", "activity",
            sees("floor") and page(
                "Shop floor", "monitor-smartphone", "shopfloor.floor", factory + "floor"
            ),
            sees("floor") and shows("factory.record", "quality.inspect") and page(
                "Record", "clipboard-check", "record.lines", factory + "record"
            ),
            sees("floor") and page(
                "Batch cards", "tag", "shopfloor.bundles",
                factory + "rolls", factory + "dye-batches", factory + "bundles",
            ),
            planning and page(
                "Line balancing", "ruler", "balancing.lines", factory + "lines", factory + "balances"
            ),
        ),
        place(
            "machines", "Machines", "wrench",
            sees("maintenance") and page(
                "Maintenance", "wrench", "maintenance.overview", factory + "maintenance"
            ),
            sees("machines") and page(
                "Machine list", "boxes", "factory.listing", resource="machines"
            ),
        ),
        place(
            "trace", "Trace", "scan-search",
            running and sees("lines") and page(
                "Follow a lot", "scan-search", "shopfloor.follow", factory + "follow", quiet=True
            ),
            shows("case.prepare", "trace.run", "case.approve", "case.close", "recovery.record")
            and page("Investigations", "scan-search", "recall.dashboard"),
            shows("quality.inspect", "quality.hold", "quality.release")
            and page("Quality", "shield-check", "quality.dashboard"),
            shows("notice.prepare", "notice.approve")
            and page("Notices", "megaphone", "notices.listing"),
            shows("inventory.receive", "inventory.transfer", "inventory.dispatch")
            and page("Stock operations", "boxes", "operations.dashboard", more=True),
            shows("evidence.read", "reports.export")
            and page("Evidence & reports", "folder-lock", "evidence.listing", more=True),
        ),
        place(
            "setup", "Setup", "sliders",
            sees("setup") and page(
                "Factory setup", "database", "factory.setup",
                *(factory + name for name in (
                    "setup", "machine-classes", "shift-patterns", "calendar", "transit",
                    "downtime-reasons", "maintenance-plans",
                )),
            ),
            sees("engineering") and page(
                "Styles and times", "list-checks", "factory.listing",
                factory + "styles", factory + "fabric-specs", factory + "bulletins",
                resource="styles",
            ),
            catalog and page(
                "Catalog", "tag", "catalog.listing", base + "/catalog", kind="items"
            ),
            admin and page(
                "Team and access", "users", "home.team", base + "/team", base + "/access"
            ),
            admin
            and demo.is_demo(db.session.get(Organization, company_id))
            and page("Run the demo", "monitor-smartphone", "demo.page", more=True, quiet=True),
            sees("machines") and page(
                "Work centres", "layers", "factory.listing", more=True, quiet=True, resource="work-centers"
            ),
            planning and page(
                "Planning rules", "wrench", "planner.rules_page", factory + "rules", more=True
            ),
            catalog and page("Master data", "database", "master.dashboard", more=True),
            shows("audit.read") and page(
                "Audit history", "list-checks", "security.audit", more=True
            ),
            sees("dashboard") and page(
                "Getting started", "compass", "planner.getting_started",
                factory + "getting-started", more=True, quiet=True,
            ),
            page("Your account", "key-round", "security.index", more=True, quiet=True),
        ),
    ]  # fmt: skip
    places = [p for p in places if p.pages]
    _mark_current(places, request.path.rstrip("/"))
    return places


def _mark_current(places, path):
    """The page whose address is the longest match for this one; exact addresses win."""
    best = None
    for place in places:
        for page in place.pages:
            for prefix in {page.href.partition("?")[0], *page.prefixes}:
                exact = path == prefix
                # The capacity page lives at /factory itself, above every other factory page.
                under = path.startswith(prefix + "/") and not prefix.endswith("/factory")
                if (exact or under) and (best is None or len(prefix) > best[0]):
                    best = (len(prefix), place, page)
    if best:
        best[1].current = best[2].current = True
