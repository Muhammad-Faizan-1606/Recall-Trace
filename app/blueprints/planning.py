"""Factory Suite step 3: production orders, the planning board and what-if previews."""

import math
from datetime import timedelta
from decimal import Decimal

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import login_required
from sqlalchemy import select
from wtforms import IntegerField, SelectField, StringField
from wtforms.fields import DateField
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, InputRequired, Length, NumberRange, Optional

from app.blueprints.factory import context
from app.clock import local_today
from app.extensions import db
from app.forms import ActionForm, trimmed
from app.models.factory import ProductionOrder, SiteTransitTime, Style, WorkCenter
from app.policies import require
from app.services import (
    adherence,
    alerts,
    attendance,
    clients,
    engineering,
    milestones,
    planning,
    visuals,
)
from app.services import (
    order_import as importer,
)
from app.services.business import DomainError, scoped
from app.services.capacity import q as capacity_round
from app.services.jobroles import permission_codes

bp = Blueprint("planning", __name__, url_prefix="/companies/<uuid:company_id>/factory")

BOARD_DAYS = 28
LANES = [
    (1, "Most urgent"),
    (2, "High"),
    (3, "Normal"),
    (4, "Low"),
    (5, "Fill-in"),
]
# The board groups the five priorities into three lanes. Dropping an order on a lane gives it
# the lane's own priority; the five-level board and the order page still set any of them.
LANE_GROUPS = [
    (1, "Do first", (1, 2)),
    (3, "Next", (3,)),
    (4, "Later", (4, 5)),
]
PRIORITIES = [
    SelectChoice("1", "1 — most urgent"),
    SelectChoice("2", "2 — high"),
    SelectChoice("3", "3 — normal"),
    SelectChoice("4", "4 — low"),
    SelectChoice("5", "5 — fill-in"),
]


def capacity_q(value):
    return capacity_round(value, "0.1").normalize()


STAGE_NAMES = {
    "knitting": "Knitting",
    "dyeing": "Dyeing",
    "finishing": "Finishing",
    "cutting": "Cutting",
    "embellishment": "Printing",
    "sewing": "Sewing",
    "packing": "Packing",
}


class OrderForm(ActionForm):
    reference = StringField(
        "Order reference",
        validators=[DataRequired(), Length(max=40)],
        filters=[lambda value: trimmed(str(value)) if value is not None else value],
        description="The buyer's PO number or your production order number.",
    )
    style_id = SelectField(
        "Style",
        validators=[DataRequired()],
        description="Only styles with fabric and a published bulletin.",
    )
    quantity = IntegerField("Pieces", validators=[InputRequired(), NumberRange(1, 10_000_000)])
    colour = StringField(
        "Colour",
        validators=[DataRequired(), Length(max=60)],
        filters=[lambda value: trimmed(str(value)) if value is not None else value],
    )
    ex_factory_on = DateField(
        "Ex-factory date",
        validators=[DataRequired()],
        description="The day the goods must leave the factory.",
    )
    priority = SelectField(
        "Priority",
        choices=PRIORITIES,
        default="3",
        description="Orders are planned in priority order, then by date.",
    )
    sewing_lines = IntegerField(
        "Sewing lines",
        default=2,
        validators=[InputRequired(), NumberRange(1, 20)],
        description="How many lines share the sewing; more lines finish sooner.",
    )
    prints_per_piece = IntegerField(
        "Prints per piece",
        default=0,
        validators=[InputRequired(), NumberRange(0, 10)],
        description="Screen-print impressions per garment; 0 skips printing.",
    )
    amendment_reason = StringField(
        "Reason for changing quantity or date",
        validators=[Optional(), Length(max=200)],
        filters=[lambda value: trimmed(str(value)) if value is not None else value],
        description="Needed when a planned order's pieces or ex-factory date change; "
        "kept in the order's amendment history.",
    )


def orderable_styles(company_id):
    current = engineering.current_bulletins(company_id)
    rows = db.session.scalars(
        select(Style)
        .where(Style.organization_id == company_id, Style.archived_at.is_(None))
        .order_by(Style.code)
    ).all()
    return [SelectChoice(str(s.id), f"{s.code} — {s.name}") for s in rows if s.id in current]


def center_names(company_id):
    return {
        row.id: row
        for row in db.session.scalars(
            select(WorkCenter).where(WorkCenter.organization_id == company_id)
        )
    }


def heat(cap, used):
    """Utilisation bucket for a heat-map cell."""
    if cap <= 0:
        return "off", None
    percent = used / cap * 100
    bucket = (
        "u0"
        if used <= 0
        else "u1"
        if percent < 50
        else "u2"
        if percent < 85
        else "u3"
        if percent <= 100.5
        else "u4"
    )
    return bucket, percent


def lane_name(priority):
    return next(name for _, name, held in LANE_GROUPS if priority in held)


def slack(order):
    if order.planned_finish_on is None:
        return None
    return (order.ex_factory_on - order.planned_finish_on).days


# ---------- Planning board ----------


@bp.get("/planning")
@login_required
def board(company_id):
    ctx = context(company_id, area="planning")
    try:
        offset = max(0, min(int(request.args.get("week", 0)), 26))
    except ValueError:
        offset = 0
    start = local_today() + timedelta(weeks=offset)
    span, departments, _ = planning.load_board(company_id, start, BOARD_DAYS)
    rows = [
        (
            department,
            planning.DEPARTMENT_UNIT[department],
            [(cap, used, *heat(cap, used)) for cap, used in cells],
        )
        for department, cells in departments
    ]
    orders = planning.open_orders(company_id)
    steps = planning.stored_steps(company_id, [o.id for o in orders])
    styles = {
        s.id: s
        for s in db.session.scalars(select(Style).where(Style.organization_id == company_id))
    }
    end = span[-1]
    gantt = []
    for order in orders:
        bars = []
        for stage, first, last, *_ in steps.get(order.id, []):
            if last < start or first > end:
                continue
            column = (max(first, start) - start).days + 1
            width = (min(last, end) - max(first, start)).days + 1
            bars.append((stage, column, width, first, last))
        marker = (order.ex_factory_on - start).days + 1
        gantt.append(
            (
                order,
                styles.get(order.style_id),
                bars,
                marker if 1 <= marker <= BOARD_DAYS else None,
                slack(order),
            )
        )
    busiest = None
    for department, _unit, cells in rows:
        cap = sum((c for c, *_ in cells[:14]), Decimal(0))
        used = sum((u for _, u, *_ in cells[:14]), Decimal(0))
        if cap and (busiest is None or used / cap > busiest[1]):
            busiest = (department, used / cap * 100)
    late = [o for o in orders if slack(o) is not None and slack(o) < 0]
    badges = clients.order_badges(company_id, orders)
    all_levels = request.args.get("levels") == "5"
    groups = [(p, name, (p,)) for p, name in LANES] if all_levels else LANE_GROUPS
    # Least time to spare first. Late orders get their own column in front of the lanes, and
    # orders already on the floor, whose plan is fixed, are listed below them.
    ranked = sorted(orders, key=lambda o: (slack(o) is None, slack(o) or 0, o.ex_factory_on))
    lanes = []
    for drop, name, priorities in groups:
        inside = [
            (o, styles.get(o.style_id))
            for o in ranked
            if o.priority in priorities and o not in late and o.status != "released"
        ]
        lanes.append((drop, name, priorities, inside))
    late_cards = [
        (o, styles.get(o.style_id), next(name for _, name, held in groups if o.priority in held))
        for o in ranked
        if o in late
    ]
    on_floor = [
        (o, styles.get(o.style_id)) for o in ranked if o.status == "released" and o not in late
    ]
    shown_clients = sorted(
        {b.partner_id: b for b in badges.values() if b}.values(), key=lambda b: b.name
    )
    return render_template(
        "factory/board.html",
        lanes=lanes,
        late_cards=late_cards,
        on_floor=on_floor,
        all_levels=all_levels,
        badges=badges,
        shown_clients=shown_clients,
        can_plan="factory.plan" in permission_codes(company_id),
        span=span,
        rows=rows,
        gantt=gantt,
        offset=offset,
        today=local_today(),
        orders=orders,
        late=late,
        busiest=busiest,
        stage_names=STAGE_NAMES,
        released=sum(1 for o in orders if o.status == "released"),
        unplanned=sum(1 for o in orders if o.status == "draft"),
        action_form=ActionForm(version="1"),
        **ctx,
    )


@bp.get("/planning/<department>")
@login_required
def department(company_id, department):
    ctx = context(company_id, area="planning")
    if department not in planning.DEPARTMENT_UNIT:
        abort(404)
    try:
        offset = max(0, min(int(request.args.get("week", 0)), 26))
    except ValueError:
        offset = 0
    start = local_today() + timedelta(weeks=offset)
    span, departments, centers = planning.load_board(company_id, start, BOARD_DAYS)
    rows = [
        (center, [(cap, used, *heat(cap, used)) for cap, used in cells])
        for center, cells in centers.values()
        if center.department == department
    ]
    return render_template(
        "factory/board_department.html",
        department=department,
        unit=planning.DEPARTMENT_UNIT[department],
        span=span,
        rows=rows,
        offset=offset,
        stage_names=STAGE_NAMES,
        **ctx,
    )


@bp.post("/planning/replan")
@login_required
def replan(company_id):
    context(company_id, area="planning")
    require(company_id, "factory.plan")
    if not ActionForm().validate_on_submit():
        abort(400)
    try:
        plans = planning.replan(company_id)
        db.session.commit()
    except DomainError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
    else:
        alerts.scan_quietly(company_id)
        flash(f"{len(plans)} open orders re-planned against current capacity.", "success")
    return redirect(url_for("planning.board", company_id=company_id), code=303)


# ---------- Production orders ----------


@bp.get("/orders")
@login_required
def orders(company_id):
    ctx = context(company_id, area="planning")
    rows = db.session.scalars(
        select(ProductionOrder)
        .where(ProductionOrder.organization_id == company_id)
        .order_by(
            ProductionOrder.status.in_(("completed", "cancelled")),
            ProductionOrder.priority,
            ProductionOrder.ex_factory_on,
        )
    ).all()
    styles = {
        s.id: s
        for s in db.session.scalars(select(Style).where(Style.organization_id == company_id))
    }
    return render_template(
        "factory/orders.html",
        rows=[(o, styles.get(o.style_id), slack(o)) for o in rows],
        badges=clients.order_badges(company_id, rows),
        pipeline=visuals.order_pipeline(company_id),
        **ctx,
    )


def order_editor(company_id, order_id=None):
    ctx = context(company_id, area="planning")
    require(company_id, "factory.plan")
    order = scoped(ProductionOrder, company_id, order_id) if order_id else None
    if order is not None and order.status not in ("draft", "planned"):
        flash("Released, completed and cancelled orders cannot be edited.", "danger")
        return redirect(url_for("planning.order", company_id=company_id, order_id=order.id))
    form = OrderForm(obj=order)
    if order is None:
        del form.amendment_reason
    form.style_id.choices = orderable_styles(company_id)
    if request.method == "GET":
        form.version.data = str(order.version if order else 0)
        if order is not None:
            form.style_id.data = str(order.style_id)
            form.priority.data = str(order.priority)
        else:
            form.ex_factory_on.data = local_today() + timedelta(days=30)
    status = 200
    if form.validate_on_submit():
        try:
            saved = planning.save_order(
                company_id, form.data, order_id, int(form.version.data) if order_id else None
            )
        except DomainError as exc:
            flash(str(exc), "danger")
            status = 409
        else:
            alerts.scan_quietly(company_id)
            flash("Order saved and every open order re-planned.", "success")
            return redirect(
                url_for("planning.order", company_id=company_id, order_id=saved.id), code=303
            )
    elif request.method == "POST":
        status = 422
    return render_template(
        "factory/form.html",
        title="Edit production order" if order else "New production order",
        form=form,
        submit="Save and plan",
        back=url_for("planning.orders", company_id=company_id),
        **ctx,
    ), status


@bp.route("/orders/new", methods=["GET", "POST"])
@login_required
def order_new(company_id):
    return order_editor(company_id)


@bp.route("/orders/<uuid:order_id>/edit", methods=["GET", "POST"])
@login_required
def order_edit(company_id, order_id):
    return order_editor(company_id, order_id)


def suggest_fix(company_id, order):
    """The smallest change that brings a late order back on time, or the best one found.

    Every option is planned in memory like a drag on the board. The first that puts this
    order on time without making another late wins; options are tried from least disruptive.
    """
    more = order.sewing_lines
    options = [(more, p) for p in (3, 1) if p < order.priority]
    options += [(min(more + 1, 20), order.priority), (min(more + 2, 20), order.priority)]
    options += [(min(more + 1, 20), 1), (min(more + 2, 20), 1)]
    best = None
    for lines, priority in dict.fromkeys(options):
        if (lines, priority) == (order.sewing_lines, order.priority):
            continue
        found = preview_change(company_id, order, lines, priority)
        if found["slack"] is None:
            continue
        rank = (found["slack"] < 0, len(found["newly_late"]), -min(found["slack"], 0))
        if best is None or rank < best[0]:
            best = (rank, found)
        if rank[:2] == (False, 0):
            break
    return best and best[1]


def preview_change(company_id, order, lines, priority):
    """Plan everything in memory with one order changed; nothing is saved."""
    lines = max(1, min(lines, 20))
    priority = max(1, min(priority, 5))
    plans, candidates, _ = planning.simulate(
        company_id, overrides={order.id: {"sewing_lines": lines, "priority": priority}}
    )
    plan = plans.get(order.id)
    newly_late, moved = [], []
    for other in candidates:
        if other.id == order.id:
            continue
        finish = plans[other.id].finish
        before_late = other.planned_finish_on and other.planned_finish_on > other.ex_factory_on
        if finish and finish > other.ex_factory_on and not before_late:
            newly_late.append(other.reference)
        if finish and other.planned_finish_on and finish != other.planned_finish_on:
            moved.append(
                {
                    "reference": other.reference,
                    "was": other.planned_finish_on.strftime("%d %b"),
                    "now": finish.strftime("%d %b"),
                    "slack": (other.ex_factory_on - finish).days,
                }
            )
    moved.sort(key=lambda row: row["slack"])
    return {
        "lines": lines,
        "priority": priority,
        "finish": plan.finish if plan else None,
        "slack": (order.ex_factory_on - plan.finish).days if plan and plan.finish else None,
        "newly_late": newly_late,
        "moved": moved,
    }


def what_if(company_id, order):
    """Preview a change to lines or priority without saving anything."""
    try:
        lines = int(request.args.get("lines", order.sewing_lines))
        priority = int(request.args.get("priority", order.priority))
    except ValueError:
        return None
    if (lines, priority) == (order.sewing_lines, order.priority) or order.status not in (
        "draft",
        "planned",
    ):
        return None
    return preview_change(company_id, order, lines, priority)


def _change_values(order):
    try:
        lines = int(request.values.get("lines", order.sewing_lines))
        priority = int(request.values.get("priority", order.priority))
    except (TypeError, ValueError):
        return None
    return lines, priority


@bp.get("/planning/orders/<uuid:order_id>/preview.json")
@login_required
def board_preview(company_id, order_id):
    """What moving an order to another priority lane, or changing its lines, would do."""
    context(company_id, area="planning")
    require(company_id, "factory.plan")
    order = scoped(ProductionOrder, company_id, order_id)
    if order.status not in ("draft", "planned"):
        return jsonify(error="Released orders keep their plan; it cannot change here."), 409
    change = _change_values(order)
    if change is None:
        return jsonify(error="Lines and priority must be whole numbers."), 400
    return jsonify(_before_after(order, preview_change(company_id, order, *change)))


def _before_after(order, result):
    """One order now and after a change, for the before and after picture on the board."""
    was, finish = order.planned_finish_on, result["finish"]
    return {
        "order": str(order.id),
        "reference": order.reference,
        "lines": result["lines"],
        "was_lines": order.sewing_lines,
        "priority": result["priority"],
        "was_priority": order.priority,
        "finish": finish.isoformat() if finish else None,
        "finish_text": finish.strftime("%a %d %b") if finish else None,
        "was": was.isoformat() if was else None,
        "was_text": was.strftime("%a %d %b") if was else None,
        "was_slack": slack(order),
        "ships": order.ex_factory_on.isoformat(),
        "ships_text": order.ex_factory_on.strftime("%a %d %b"),
        "slack": result["slack"],
        "newly_late": result["newly_late"],
        "moved": result["moved"],
        "version": order.version,
    }


@bp.get("/planning/fix.json")
@login_required
def board_fix(company_id):
    """The app's own suggestion for the most late order. Nothing is saved."""
    context(company_id, area="planning")
    require(company_id, "factory.plan")
    late = [
        o
        for o in planning.open_orders(company_id)
        if o.status == "planned" and slack(o) is not None and slack(o) < 0
    ]
    if not late:
        return jsonify(error="No late order can be moved."), 404
    late.sort(key=lambda o: (slack(o), o.ex_factory_on))
    for order in late:
        found = suggest_fix(company_id, order)
        if found and found["slack"] > slack(order):
            return jsonify(_before_after(order, found))
    return jsonify(
        error="No single move fixes the late orders. Try overtime, or agree a new date with the buyer."
    ), 409


@bp.post("/planning/orders/<uuid:order_id>/change")
@login_required
def board_change(company_id, order_id):
    """Apply a previewed lane move or line change and re-plan every open order."""
    context(company_id, area="planning")
    require(company_id, "factory.plan")
    payload = request.get_json(silent=True) or {}
    order = scoped(ProductionOrder, company_id, order_id)
    try:
        version = int(payload.get("version"))
        lines = int(payload.get("lines", order.sewing_lines))
        priority = int(payload.get("priority", order.priority))
    except (TypeError, ValueError):
        return jsonify(error="Reload the board and try again."), 400
    values = {c.name: getattr(order, c.name) for c in ProductionOrder.__table__.columns}
    values.update(sewing_lines=lines, priority=priority)
    try:
        planning.save_order(company_id, values, order.id, version)
    except DomainError as exc:
        return jsonify(error=str(exc)), 409
    alerts.scan_quietly(company_id)
    message = f"{order.reference} is now in {lane_name(priority)} with {lines} line"
    message += ("s" if lines != 1 else "") + "; every open order re-planned."
    flash(message, "success")
    return jsonify(ok=True, message=message)


@bp.get("/orders/<uuid:order_id>")
@login_required
def order(company_id, order_id):
    ctx = context(company_id, area="planning")
    row = scoped(ProductionOrder, company_id, order_id)
    style = scoped(Style, company_id, row.style_id)
    loads, relaxation, sam = planning.loads_for(company_id, row)
    steps = planning.stored_steps(company_id, [row.id]).get(row.id, [])
    centers = center_names(company_id)
    transit = {
        (t.from_site_id, t.to_site_id): t.hours
        for t in db.session.scalars(
            select(SiteTransitTime).where(SiteTransitTime.organization_id == company_id)
        )
    }
    timeline = []
    previous_end = previous_site = None
    for stage, first, last, quantity, unit, center_ids in steps:
        names = [centers[c] for c in center_ids if c in centers]
        site = names[0].site_id if names else None
        if previous_end is not None and (first - previous_end).days > 0:
            waited = (first - previous_end).days
            hours = Decimal(0)
            if previous_site is not None and site != previous_site:
                hours = Decimal(transit.get((previous_site, site), planning.DEFAULT_TRANSIT_HOURS))
            parts = [f"{capacity_q(hours)} h transit"] if hours else []
            if stage == "cutting" and relaxation:
                parts.append(f"{relaxation} h fabric relaxation")
                hours += relaxation
            needed = math.ceil(hours / 24) if hours else 0
            if waited > needed:
                extra = waited - needed
                parts.append(
                    f"then {extra} day{'s' if extra != 1 else ''} waiting for "
                    f"{STAGE_NAMES[stage].lower()} capacity or a shift"
                )
            timeline.append(("wait", waited, ", ".join(parts) or "the next shift"))
        timeline.append(
            (
                "stage",
                stage,
                first,
                last,
                quantity,
                unit,
                names,
                loads.get(stage).working if loads.get(stage) else "",
            )
        )
        previous_end, previous_site = last, site
    problems = []
    if row.status in ("draft", "planned"):
        plans, _, _ = planning.simulate(company_id)
        if row.id in plans:
            problems = plans[row.id].problems
    fabric_kg = loads["dyeing"].quantity / planning.DYE_FACTOR if "dyeing" in loads else Decimal(0)
    risk = (
        adherence.risks(company_id, [row]).get(row.id)
        if row.status in ("planned", "released")
        else None
    )
    return render_template(
        "factory/order.html",
        milestones=milestones.statuses(company_id, [row]).get(row.id, [])
        if row.status in milestones.OPEN
        else [],
        amendments=planning.amendments(company_id, row.id),
        risk=risk,
        frozen=row.id in attendance.frozen_order_ids(company_id),
        can_plan="factory.plan" in permission_codes(company_id),
        today=local_today(),
        order=row,
        style=style,
        sam=sam,
        loads=loads,
        relaxation=relaxation,
        timeline=timeline,
        slack=slack(row),
        problems=problems,
        fabric_kg=fabric_kg,
        preview=what_if(company_id, row),
        stage_names=STAGE_NAMES,
        priorities=PRIORITIES,
        action_form=ActionForm(version=str(row.version)),
        **ctx,
    )


@bp.post("/orders/<uuid:order_id>/apply")
@login_required
def order_apply(company_id, order_id):
    """Apply a previewed what-if (sewing lines and priority) and re-plan."""
    context(company_id, area="planning")
    require(company_id, "factory.plan")
    form = ActionForm()
    if not form.validate_on_submit():
        abort(400)
    row = scoped(ProductionOrder, company_id, order_id)
    values = {c.name: getattr(row, c.name) for c in ProductionOrder.__table__.columns}
    values.update(sewing_lines=request.form.get("lines"), priority=request.form.get("priority"))
    try:
        planning.save_order(company_id, values, row.id, int(form.version.data))
    except DomainError as exc:
        flash(str(exc), "danger")
    else:
        alerts.scan_quietly(company_id)
        flash("Change applied and every open order re-planned.", "success")
    return redirect(url_for("planning.order", company_id=company_id, order_id=order_id), code=303)


@bp.post("/orders/<uuid:order_id>/<any(release, complete, cancel):action>")
@login_required
def order_action(company_id, order_id, action):
    context(company_id, area="planning")
    require(company_id, "factory.plan")
    form = ActionForm()
    if not form.validate_on_submit():
        abort(400)
    try:
        planning.transition(company_id, order_id, action, int(form.version.data))
    except DomainError as exc:
        flash(str(exc), "danger")
    else:
        alerts.scan_quietly(company_id)
        flash(
            {
                "release": "Order released: its plan is now fixed and later orders plan around it.",
                "complete": "Order marked complete.",
                "cancel": "Order cancelled and its capacity freed.",
            }[action],
            "success",
        )
    return redirect(url_for("planning.order", company_id=company_id, order_id=order_id), code=303)


# ---------- Order import ----------


@bp.route("/orders/import", methods=["GET", "POST"])
@login_required
def order_import(company_id):
    """Upload or paste a CSV, see every row checked, then import the valid ones."""
    ctx = context(company_id, area="planning")
    require(company_id, "factory.plan")
    rows, text_value, status = None, "", 200
    if request.method == "POST":
        form = ActionForm()
        if not form.validate_on_submit():
            abort(400)
        upload = request.files.get("file")
        if upload and upload.filename:
            data = upload.stream.read(importer.MAX_BYTES + 1)
            try:
                text_value = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                text_value = data.decode("cp1252", errors="replace")
        else:
            text_value = request.form.get("rows", "")
        update = request.form.get("existing") == "update"
        try:
            if request.form.get("step") == "import":
                counts = importer.run(company_id, text_value, update_existing=update)
                alerts.scan_quietly(company_id)
                flash(
                    f"{counts['created']} orders imported, {counts['updated']} updated, "
                    f"{counts['skipped']} skipped, {counts['errors']} with errors; "
                    "every open order re-planned.",
                    "success",
                )
                return redirect(url_for("planning.orders", company_id=company_id), code=303)
            rows = importer.check(company_id, text_value)
        except DomainError as exc:
            flash(str(exc), "danger")
            status = 422
    counts = {}
    for row in rows or []:
        counts[row.kind] = counts.get(row.kind, 0) + 1
    return render_template(
        "planner/order_import.html",
        rows=rows,
        counts=counts,
        text_value=text_value,
        action_form=ActionForm(version="1"),
        max_rows=importer.MAX_ROWS,
        **ctx,
    ), status


@bp.get("/orders/import/template.csv")
@login_required
def order_import_template(company_id):
    context(company_id, area="planning")
    return (
        importer.TEMPLATE,
        200,
        {
            "Content-Type": "text/csv; charset=utf-8",
            "Content-Disposition": "attachment; filename=production-orders-template.csv",
        },
    )
