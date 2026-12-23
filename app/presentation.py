"""Display helpers shared by templates: readable quantities and status tags."""

from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from markupsafe import Markup

from app import urdu
from app.clock import local_now, to_local

# Tag colours follow physical quality tags: green for done or released, amber for
# waiting or held, red for failed or severe, grey for everything neutral.
GOOD = {
    "accepted",
    "acknowledged",
    "active",
    "approved",
    "clean",
    "completed",
    "delivered",
    "local_written",
    "pass",
    "posted",
    "published",
    "ready",
    "released",
    "resolved",
    "sent",
    "verified",
}
WAITING = {
    "ambiguous",
    "held",
    "hold",
    "issued",
    "maintenance",
    "medium",
    "open",
    "pending",
    "pending_closure",
    "queued",
    "quarantined",
    "submitted",
    "unavailable",
}
BAD = {
    "critical",
    "error",
    "expired",
    "fail",
    "failed",
    "high",
    "infected",
    "decommissioned",
    "rejected",
    "revoked",
}


def quantity_text(value):
    """Decimal quantities without storage padding: 50.000000 -> 50, 2.500 -> 2.5."""
    if isinstance(value, bool) or value is None:
        return value
    try:
        number = Decimal(value) if not isinstance(value, Decimal) else value
    except (InvalidOperation, TypeError, ValueError):
        return value
    if not number.is_finite():
        return value
    normalized = number.normalize()
    if normalized == 0:
        return "0"
    return format(normalized, ",f")


def status_tag(value):
    """A small coloured tag; the text stays the readable status itself."""
    if value is None or value == "":
        return ""
    key = str(value).strip().lower()
    tone = "good" if key in GOOD else "waiting" if key in WAITING else "bad" if key in BAD else ""
    # Keep the stored wording; CSS capitalises the first letter for display.
    text = str(value).strip().replace("_", " ")
    tone_class = f" tag-{tone}" if tone else ""
    # Markup.format escapes every inserted value; the template string is a constant.
    return Markup('<span class="tag{}">{}</span>').format(tone_class, text)


def when_text(value):
    """'5 Nov 2026, 03:06 PKT' instead of '2026-11-04 22:06:37.221724+00:00'."""
    if not isinstance(value, datetime):
        return value
    value = to_local(value)
    return f"{value.day} {value:%b %Y, %H:%M} {value.tzname() or 'UTC'}"


def day_text(value):
    """'4 Nov 2026' for date-only columns (dates or datetimes)."""
    if isinstance(value, datetime):
        value = to_local(value)
    elif not isinstance(value, date):
        return value
    return f"{value.day} {value:%b %Y}"


def clock_text(value):
    """'03:06' (local time) for times shown under a day heading."""
    if not isinstance(value, datetime):
        return value
    return f"{to_local(value):%H:%M}"


def today_text():
    """'Tuesday, 11 November 2026' for the top bar (local date)."""
    today = local_now()
    return f"{today:%A}, {today.day} {today:%B %Y}"


def level_step(part, whole=100, steps=20):
    """How full part is of whole, in steps of 1/steps (0 to steps), for CSS gauge classes.

    A value above zero always shows at least one step, so a small figure is not drawn
    as empty; a value above whole is drawn full (the template marks it over capacity).
    """
    try:
        part, whole = Decimal(str(part)), Decimal(str(whole))
    except (InvalidOperation, TypeError, ValueError):
        return 0
    if whole <= 0 or part <= 0:
        return 0
    step = int((part / whole * steps).to_integral_value(ROUND_HALF_UP))
    return max(1, min(steps, step))


def meter(part, whole=100):
    """A trail meter under a key figure. Decorative: the figure beside it states the value."""
    if part is None or whole is None:
        return ""
    try:
        over = Decimal(str(part)) > Decimal(str(whole))
    except (InvalidOperation, TypeError, ValueError):
        return ""
    state = " is-over" if over else ""
    # Markup.format escapes its arguments, so nothing here is trusted blindly.
    return Markup('<span class="meter m{}{}" aria-hidden="true"></span>').format(
        level_step(part, whole), state
    )


# Where the reader is, for the breadcrumb and the page title: a page's own name first,
# then its blueprint's. Planner pages each have their own sidebar entry, so they are
# named one by one; anything unnamed falls back to "Workspace".
SECTIONS = {
    "overview": "Overview",
    "recall": "Investigations",
    "notices": "Notices",
    "operations": "Operations",
    "factory": "Factory",
    "planning": "Orders",
    "balancing": "Line balancing",
    "shopfloor": "Shop floor",
    "record": "Record",
    "insights": "Factory dashboard",
    "home": "Today",
    "clients": "Clients",
    "maintenance": "Maintenance",
    "quality": "Quality",
    "catalog": "Catalog",
    "master": "Master data",
    "evidence": "Evidence & reports",
    "access": "Company access",
    "security": "Account security",
    "sessions": "Sessions",
    "buyer": "Buyer schedules",
}
PAGES = {
    "insights.map": "Factory map",
    "insights.listing": "Alerts",
    "insights.costs": "What problems cost",
    "overview.search": "Search",
    "security.audit": "Audit history",
    "home.team": "Team and access",
    "demo.page": "Run the demo",
    "evidence.notifications": "Your notifications",
    "planner.attendance_grid": "Attendance & OT",
    "planner.rules_page": "Planning rules",
    "planner.critical_path": "Critical path",
    "shopfloor.follow": "Follow a lot",
    "planner.adherence_week": "Plan vs actual",
    "planner.risk": "Delay risk",
    "planner.changeovers": "Changeovers",
    "planner.optimizer_page": "Optimizer",
    "planner.getting_started": "Getting started",
    "planner.trend_page": "Trends",
}


def section_name(endpoint=None, blueprint=None):
    """The breadcrumb's last stop for a request's endpoint."""
    return PAGES.get(endpoint or "") or SECTIONS.get(blueprint or "", "Workspace")


def door(may_open, href, text, css=""):
    """A link for someone who may open the page behind it, and the same words as text if not."""
    if not may_open:
        return Markup("<span>{}</span>").format(text)
    if css:
        return Markup('<a class="{}" href="{}">{}</a>').format(css, href, text)
    return Markup('<a href="{}">{}</a>').format(href, text)


def register(app):
    app.add_template_filter(quantity_text, "qty")
    app.add_template_filter(status_tag, "tag")
    app.add_template_filter(when_text, "when")
    app.add_template_filter(day_text, "day")
    app.add_template_filter(clock_text, "clock")
    app.add_template_global(today_text, "today_text")
    app.add_template_filter(level_step, "level")
    urdu.register(app)
    app.add_template_global(meter, "meter")
    app.add_template_global(door, "door")
    app.add_template_global(lambda: local_now().tzname(), "local_zone_name")
    app.add_template_global(section_name, "section_for")
