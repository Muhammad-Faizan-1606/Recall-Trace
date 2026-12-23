"""The live factory map: every department, its machines and the work flowing between them.

Everything here is read from recorded data (machines, bookings, rolls, batches, bundles,
lots and shipments); nothing is simulated. The page refreshes these figures every 30 seconds.
"""

from dataclasses import asdict, dataclass, field
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select

from app.clock import local_today
from app.extensions import db
from app.models import ItemVariant
from app.models.factory import (
    CutBundle,
    DyeBatch,
    FactoryAlert,
    KnitRoll,
    Machine,
    MachineClass,
    OutputLog,
    Style,
    WorkCenter,
)
from app.models.master import Lot, Site
from app.models.operations import Shipment, ShipmentLine, StockBalance
from app.services import clients, planning, shopfloor

# The stations of the map in process order: (key, title, departments).
STATIONS = (
    ("yarn", "Yarn store", ()),
    ("knitting", "Knitting", ("knitting",)),
    ("dyeing", "Dyeing", ("dyeing",)),
    ("finishing", "Finishing", ("finishing", "relaxation")),
    ("cutting", "Cutting", ("cutting", "embellishment")),
    ("sewing", "Sewing", ("sewing",)),
    ("packing", "Packing", ("packing", "washing")),
    ("shipped", "Shipped", ()),
)


# What a pin on the map says, most pressing first: (one, several).
PROBLEM_TEXT = {
    "machine_down": ("1 machine down", "{n} machines down"),
    "relaxation_breach": ("Fabric cut too early", "Fabric cut too early on {n} orders"),
    "order_late": ("1 order will be late", "{n} orders will be late"),
    "efficiency_low": ("{line} is behind", "{n} lines are behind"),
    "line_starving": ("{line} needs bundles", "{n} lines need bundles"),
    "quality_dhu": ("Many defects on {line}", "Many defects on {n} lines"),
}
LINE_PROBLEMS = {"efficiency_low", "line_starving", "quality_dhu"}


@dataclass
class Station:
    key: str
    title: str
    sites: list = field(default_factory=list)
    running: int = 0
    idle: int = 0
    down: int = 0
    load: float | None = None  # booked ÷ capacity today, percent
    figure: str = ""  # the headline number
    unit: str = ""  # one or two words after the number on the 3D label
    note: str = ""  # what the number means
    state: str = "ok"  # ok, busy, alert, quiet
    href: str | None = None


@dataclass
class Flow:
    source: str
    target: str
    amount: str
    label: str
    moving: bool


def _f(value, places=0):
    value = Decimal(value or 0)
    return f"{value:,.{places}f}"


def _sum(query):
    return Decimal(db.session.scalar(query) or 0)


def build(company_id, today=None):
    today = today or local_today()
    stations = {key: Station(key, title) for key, title, _ in STATIONS}
    department_of = {d: key for key, _, departments in STATIONS for d in departments}

    # Machines by department and status, and which sites each station spans.
    rows = db.session.execute(
        select(WorkCenter.department, Machine.status, func.count(Machine.id))
        .join(
            WorkCenter,
            (WorkCenter.id == Machine.work_center_id)
            & (WorkCenter.organization_id == Machine.organization_id),
        )
        .where(Machine.organization_id == company_id, Machine.archived_at.is_(None))
        .group_by(WorkCenter.department, Machine.status)
    ).all()
    for department, status, count in rows:
        station = stations.get(department_of.get(department))
        if station is None:
            continue
        if status == "active":
            station.running += count
        elif status == "idle":
            station.idle += count
        elif status == "maintenance":
            station.down += count
    site_rows = db.session.execute(
        select(WorkCenter.department, Site.name, func.count(WorkCenter.id))
        .join(
            Site,
            (Site.id == WorkCenter.site_id) & (Site.organization_id == WorkCenter.organization_id),
        )
        .where(WorkCenter.organization_id == company_id, WorkCenter.archived_at.is_(None))
        .group_by(WorkCenter.department, Site.name)
        .order_by(Site.name)
    ).all()
    for department, site, count in site_rows:
        station = stations.get(department_of.get(department))
        if station is not None and site not in [s for s, _ in station.sites]:
            station.sites.append((site, count))

    # Today's booked load against capacity.
    _, departments, _ = planning.load_board(company_id, today, 1)
    totals = {}
    for department, cells in departments:
        key = department_of.get(department)
        if key:
            cap, used = totals.get(key, (Decimal(0), Decimal(0)))
            totals[key] = (cap + cells[0][0], used + cells[0][1])
    for key, (cap, used) in totals.items():
        stations[key].load = float(used / cap * 100) if cap > 0 else None

    # Live work at each station.
    yarn_kg = _sum(
        select(func.sum(StockBalance.quantity))
        .join(
            Lot,
            (Lot.id == StockBalance.lot_id) & (Lot.organization_id == StockBalance.organization_id),
        )
        .join(
            ItemVariant,
            (ItemVariant.id == Lot.variant_id)
            & (ItemVariant.organization_id == Lot.organization_id),
        )
        .where(StockBalance.organization_id == company_id, ItemVariant.sku.like("YARN-%"))
    )
    stations["yarn"].figure, stations["yarn"].note = f"{_f(yarn_kg)} kg", "yarn in stock"
    knitted = _sum(
        select(func.sum(KnitRoll.kg)).where(
            KnitRoll.organization_id == company_id, KnitRoll.knitted_on >= today - timedelta(days=1)
        )
    )
    stations["knitting"].figure, stations["knitting"].note = (
        f"{_f(knitted)} kg",
        "knitted since yesterday",
    )
    dyeing = db.session.execute(
        select(func.count(DyeBatch.id)).where(
            DyeBatch.organization_id == company_id, DyeBatch.status == "dyeing"
        )
    ).scalar()
    stations["dyeing"].figure = str(dyeing)
    stations["dyeing"].note = f"{'batch' if dyeing == 1 else 'batches'} in the vessels now"
    stations["finishing"].figure = f"{stations['finishing'].running}"
    stations["finishing"].note = "machines running"
    cut_waiting = _sum(
        select(func.sum(CutBundle.pieces)).where(
            CutBundle.organization_id == company_id, CutBundle.status == "cut"
        )
    )
    stations["cutting"].figure, stations["cutting"].note = (
        _f(cut_waiting),
        "pieces cut, waiting for a line",
    )
    latest = db.session.scalar(
        select(func.max(OutputLog.day)).where(
            OutputLog.organization_id == company_id, OutputLog.day <= today
        )
    )
    lines = db.session.scalars(
        select(WorkCenter.id).where(
            WorkCenter.organization_id == company_id,
            WorkCenter.department == "sewing",
            WorkCenter.archived_at.is_(None),
        )
    ).all()
    good = 0
    reporting = 0
    if latest:
        for figures in shopfloor.floor(company_id, latest, lines).values():
            good += figures.good
            reporting += bool(figures.hours)
    stations["sewing"].figure = _f(good)
    stations["sewing"].note = (
        f"good pieces {'today' if latest == today else latest.strftime('%a %d %b') if latest else ''}"
        f" · {reporting} of {len(lines)} lines reporting"
    )
    sewn_waiting = _sum(
        select(func.sum(CutBundle.pieces)).where(
            CutBundle.organization_id == company_id,
            CutBundle.status == "sewn",
            CutBundle.garment_lot_id.is_(None),
        )
    )
    stations["packing"].figure, stations["packing"].note = (
        _f(sewn_waiting),
        "sewn pieces waiting to pack",
    )
    shipped = _sum(
        select(func.sum(ShipmentLine.quantity))
        .join(
            Shipment,
            (Shipment.id == ShipmentLine.shipment_id)
            & (Shipment.organization_id == ShipmentLine.organization_id),
        )
        .where(
            ShipmentLine.organization_id == company_id,
            Shipment.status == "posted",
            Shipment.updated_at >= func.now() - timedelta(days=7),
        )
    )
    stations["shipped"].figure, stations["shipped"].note = _f(shipped), "pieces shipped this week"

    when = "today" if latest == today else f"on {latest:%a}" if latest else ""
    for key, unit in {
        "yarn": "in stock",
        "knitting": "knitted",
        "dyeing": "batch" if dyeing == 1 else "batches",
        "finishing": "machine on" if stations["finishing"].running == 1 else "machines on",
        "cutting": "cut, waiting",
        "sewing": f"pieces {when}".strip(),
        "packing": "pieces to pack",
        "shipped": "shipped this week",
    }.items():
        stations[key].unit = unit

    # Station state: an alert, a busy department, or quiet.
    alert_departments = set(
        db.session.scalars(
            select(WorkCenter.department)
            .join(
                FactoryAlert,
                (FactoryAlert.work_center_id == WorkCenter.id)
                & (FactoryAlert.organization_id == WorkCenter.organization_id),
            )
            .where(
                FactoryAlert.organization_id == company_id,
                FactoryAlert.status != "resolved",
                FactoryAlert.cleared_at.is_(None),
                FactoryAlert.severity == "critical",
            )
        )
    )
    for key, _, departments in STATIONS:
        station = stations[key]
        if set(departments) & alert_departments:
            station.state = "alert"
        elif station.down or (station.load is not None and station.load > 85):
            station.state = "busy"
        elif departments and not station.running:
            station.state = "quiet"

    # Work waiting between stations.
    waiting_rolls = sum((r.kg for r in shopfloor.loadable_rolls(company_id)), Decimal(0))
    passed_uncut = _sum(
        select(func.sum(KnitRoll.kg))
        .join(
            DyeBatch,
            (DyeBatch.id == KnitRoll.dye_batch_id)
            & (DyeBatch.organization_id == KnitRoll.organization_id),
        )
        .where(
            KnitRoll.organization_id == company_id,
            DyeBatch.status == "passed",
            ~select(CutBundle.id)
            .where(CutBundle.organization_id == company_id, CutBundle.dye_batch_id == DyeBatch.id)
            .exists(),
        )
    )
    on_lines = _sum(
        select(func.sum(CutBundle.pieces)).where(
            CutBundle.organization_id == company_id, CutBundle.status == "issued"
        )
    )
    packed = _sum(
        select(func.sum(StockBalance.quantity))
        .join(
            Lot,
            (Lot.id == StockBalance.lot_id) & (Lot.organization_id == StockBalance.organization_id),
        )
        .join(
            ItemVariant,
            (ItemVariant.id == Lot.variant_id)
            & (ItemVariant.organization_id == Lot.organization_id),
        )
        .where(StockBalance.organization_id == company_id, ItemVariant.sku.like("GMT-%"))
    )
    flows = [
        Flow("yarn", "knitting", f"{_f(yarn_kg)} kg", "yarn available", yarn_kg > 0),
        Flow(
            "knitting",
            "dyeing",
            f"{_f(waiting_rolls)} kg",
            "undyed rolls waiting",
            waiting_rolls > 0,
        ),
        Flow("dyeing", "finishing", f"{dyeing}", "batches dyeing", dyeing > 0),
        Flow(
            "finishing",
            "cutting",
            f"{_f(passed_uncut)} kg",
            "fabric ready to cut",
            passed_uncut > 0,
        ),
        Flow("cutting", "sewing", f"{_f(on_lines)} pcs", "bundles on the lines", on_lines > 0),
        Flow("sewing", "packing", f"{_f(sewn_waiting)} pcs", "sewn, to pack", sewn_waiting > 0),
        Flow("packing", "shipped", f"{_f(packed)} pcs", "packed, ready to ship", packed > 0),
    ]
    return [stations[key] for key, _, _ in STATIONS], flows, latest


def problems(company_id):
    """{station key: [short text, tone, kind]}: the one thing wrong in a building, if anything is.

    Taken from the open alerts (conditions that are still true), so the map never says more
    than the alert list does. Two counts come from the floor itself, so they match the pages
    they lead to: lines behind plan over the whole day (Floor) and stopped machines (Machines).
    """
    rows = db.session.execute(
        select(
            FactoryAlert.kind,
            FactoryAlert.severity,
            WorkCenter.id,
            WorkCenter.name,
            WorkCenter.department,
        )
        .outerjoin(
            WorkCenter,
            (WorkCenter.id == FactoryAlert.work_center_id)
            & (WorkCenter.organization_id == FactoryAlert.organization_id),
        )
        .where(
            FactoryAlert.organization_id == company_id,
            FactoryAlert.status != "resolved",
            FactoryAlert.cleared_at.is_(None),
        )
    ).all()
    department_of = {d: key for key, _, departments in STATIONS for d in departments}
    places = {"order_late": "shipped", "relaxation_breach": "cutting"}
    found, urgent = {}, set()
    for kind, severity, line_id, line, department in rows:
        station = places.get(kind) or department_of.get(department)
        if station is None or kind not in PROBLEM_TEXT or kind == "efficiency_low":
            continue
        if kind == "machine_down":
            if severity == "critical":
                urgent.add(station)
            continue
        found.setdefault((station, kind), []).append((severity, line_id, line))
    # Every stopped machine counts, as on the Machines page, not only those with an alert.
    for department, machine_id in db.session.execute(
        select(WorkCenter.department, Machine.id)
        .join(
            WorkCenter,
            (WorkCenter.id == Machine.work_center_id)
            & (WorkCenter.organization_id == Machine.organization_id),
        )
        .where(
            Machine.organization_id == company_id,
            Machine.status == "maintenance",
            Machine.archived_at.is_(None),
        )
    ):
        station = department_of.get(department)
        if station:
            severity = "critical" if station in urgent else "warning"
            found.setdefault((station, "machine_down"), []).append((severity, machine_id, ""))
    behind = shopfloor.lines_behind(company_id)
    if behind:
        found["sewing", "efficiency_low"] = [("warning", line.id, line.name) for line in behind]
    best = {}
    for (station, kind), alerts in found.items():
        one, many = PROBLEM_TEXT[kind]
        count = len({a[1] for a in alerts}) if kind in LINE_PROBLEMS else len(alerts)
        text = one.format(line=alerts[0][2]) if count == 1 else many.format(n=count)
        critical = any(a[0] == "critical" for a in alerts)
        rank = (not critical, list(PROBLEM_TEXT).index(kind))
        if station not in best or rank < best[station][0]:
            best[station] = (rank, text, "bad" if critical else "wait", kind)
    return {station: found for station, (_, *found) in best.items()}


def as_json(stations, flows):
    return {
        "stations": [
            {
                k: v
                for k, v in asdict(s).items()
                if k
                in ("key", "running", "idle", "down", "load", "figure", "unit", "note", "state")
            }
            for s in stations
        ],
        "flows": [asdict(f) for f in flows],
    }


def department_machines(company_id, departments):
    """[(work centre, [(Machine, class name)])] for a station's departments, for the drill-in."""
    centers = db.session.scalars(
        select(WorkCenter)
        .where(
            WorkCenter.organization_id == company_id,
            WorkCenter.department.in_(departments),
            WorkCenter.archived_at.is_(None),
        )
        .order_by(WorkCenter.code)
    ).all()
    rows = (
        db.session.execute(
            select(Machine, MachineClass.name)
            .join(
                MachineClass,
                (MachineClass.id == Machine.machine_class_id)
                & (MachineClass.organization_id == Machine.organization_id),
            )
            .where(
                Machine.organization_id == company_id,
                Machine.work_center_id.in_([c.id for c in centers]),
                Machine.archived_at.is_(None),
            )
            .order_by(Machine.asset_tag)
        ).all()
        if centers
        else []
    )
    grouped = {}
    for machine, name in rows:
        grouped.setdefault(machine.work_center_id, []).append((machine, name))
    return [(center, grouped.get(center.id, [])) for center in centers]


# ---------- The interactive sewing floor of one site ----------

MAX_BOXES = 40
MAX_BUFFER = 20  # boxes drawn at cutting; the rest are counted
MAX_WAITING = 1000


def _for_these_lines(waiting, orders, targets):
    """The cut bundles these lines can sew, a few of each order, and how many more there are.

    A site sewing none of the waiting styles still sees them, so nothing looks lost.
    """
    styles = {target[1].id for target in targets.values() if target[1]}
    fits = [b for b in waiting if orders[b.production_order_id].style_id in styles] or waiting
    by_order = {}
    for bundle in fits:
        by_order.setdefault(bundle.production_order_id, []).append(bundle)
    share = max(1, MAX_BUFFER // len(by_order)) if by_order else 0
    shown = [bundle for bundles in by_order.values() for bundle in bundles[:share]]
    return shown, len(fits) - len(shown)


def sites_with_lines(company_id):
    return db.session.execute(
        select(Site.id, Site.code, Site.name, func.count(WorkCenter.id))
        .join(
            WorkCenter,
            (WorkCenter.site_id == Site.id) & (WorkCenter.organization_id == Site.organization_id),
        )
        .where(
            Site.organization_id == company_id,
            WorkCenter.department == "sewing",
            WorkCenter.archived_at.is_(None),
        )
        .group_by(Site.id, Site.code, Site.name)
        .order_by(Site.code)
    ).all()


def floor(company_id, site_id, today=None):
    """Lines of one site with the bundles on them, and the cutting buffer waiting to be issued."""
    from app.models.factory import ProductionOrder

    today = today or local_today()
    lines = db.session.scalars(
        select(WorkCenter)
        .where(
            WorkCenter.organization_id == company_id,
            WorkCenter.site_id == site_id,
            WorkCenter.department == "sewing",
            WorkCenter.archived_at.is_(None),
        )
        .order_by(WorkCenter.code)
    ).all()
    ids = [line.id for line in lines]
    status = {}
    for center_id, machine_status, count in db.session.execute(
        select(Machine.work_center_id, Machine.status, func.count(Machine.id))
        .where(
            Machine.organization_id == company_id,
            Machine.work_center_id.in_(ids),
            Machine.archived_at.is_(None),
        )
        .group_by(Machine.work_center_id, Machine.status)
    ):
        status.setdefault(center_id, {})[machine_status] = count
    issued = (
        db.session.scalars(
            select(CutBundle)
            .where(
                CutBundle.organization_id == company_id,
                CutBundle.status == "issued",
                CutBundle.issued_line_id.in_(ids),
            )
            .order_by(CutBundle.issued_at)
        ).all()
        if ids
        else []
    )
    buffer = db.session.scalars(
        select(CutBundle)
        .where(CutBundle.organization_id == company_id, CutBundle.status == "cut")
        .order_by(CutBundle.created_at, CutBundle.bundle_number)
        .limit(MAX_WAITING)
    ).all()
    orders = (
        {
            o.id: o
            for o in db.session.scalars(
                select(ProductionOrder).where(
                    ProductionOrder.organization_id == company_id,
                    ProductionOrder.id.in_({b.production_order_id for b in [*issued, *buffer]}),
                )
            )
        }
        if issued or buffer
        else {}
    )
    latest = db.session.scalar(
        select(func.max(OutputLog.day)).where(
            OutputLog.organization_id == company_id, OutputLog.day <= today
        )
    )
    figures = shopfloor.floor(company_id, latest, ids) if latest and ids else {}
    targets = shopfloor.line_targets(company_id, lines) if lines else {}
    buffer, more = _for_these_lines(buffer, orders, targets)
    badges = clients.order_badges(company_id, orders.values())
    style_codes = dict(
        db.session.execute(
            select(Style.id, Style.code).where(
                Style.organization_id == company_id,
                Style.id.in_({o.style_id for o in orders.values()}),
            )
        ).all()
    )
    client_json = {
        order_id: badge.as_json(company_id) for order_id, badge in badges.items() if badge
    }

    def box(bundle):
        order = orders.get(bundle.production_order_id)
        return {
            "id": str(bundle.id),
            "number": bundle.bundle_number,
            "order": order.reference if order else "",
            "style": style_codes.get(order.style_id, "") if order else "",
            "colour": order.colour if order else "",
            "style_id": str(order.style_id) if order else "",
            "size": bundle.size,
            "pieces": bundle.pieces,
            "version": bundle.version,
            "client": client_json.get(bundle.production_order_id),
        }

    on_line = {}
    for bundle in issued:
        on_line.setdefault(bundle.issued_line_id, []).append(bundle)
    result = []
    for line in lines:
        counts = status.get(line.id, {})
        day = figures.get(line.id)
        _, style, per_hour, planned, _ = targets.get(line.id, (None, None, None, None, None))
        minutes = sum(row.minutes for _, row, _ in day.hours) if day else 0
        waiting = sum(b.pieces for b in on_line.get(line.id, []))
        result.append(
            {
                "id": str(line.id),
                "code": line.code,
                "name": line.name,
                "running": counts.get("active", 0),
                "idle": counts.get("idle", 0),
                "down": counts.get("maintenance", 0),
                "style": style.code if style else "",
                "style_id": str(style.id) if style else "",
                "good": day.good if day else 0,
                # Pieces the plan expected for the hours recorded so far.
                "plan": round(per_hour * minutes / 60) if per_hour and minutes else None,
                "behind": bool(day and shopfloor.is_behind(day, planned)),
                "hours_left": round(float(waiting / per_hour), 1) if per_hour else None,
                "efficiency": round(float(day.efficiency), 1)
                if day and day.efficiency is not None
                else None,
                "pieces_on_line": waiting,
                "bundles": [box(b) for b in on_line.get(line.id, [])[:MAX_BOXES]],
            }
        )
    return {
        "lines": result,
        "buffer": [box(b) for b in buffer],
        "buffer_more": more,
        "day": latest.isoformat() if latest else None,
    }
