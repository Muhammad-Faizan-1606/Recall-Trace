"""Factory Suite step 5: the shop floor (tablet-friendly) and batch cards."""

from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import segno
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import login_required
from sqlalchemy import func, select

from app import urdu
from app.blueprints.factory import context
from app.clock import local_today
from app.extensions import db
from app.forms import ActionForm
from app.models import Organization
from app.models.factory import (
    DEFECT_CODES,
    CutBundle,
    DowntimeEvent,
    DowntimeReason,
    DyeBatch,
    KnitRoll,
    LineCheckDefect,
    LineQualityCheck,
    Machine,
    OutputLog,
    ProductionOrder,
    Style,
    WorkCenter,
)
from app.models.master import Lot, Site
from app.models.recall import CaseSource, RecallCase
from app.policies import allowed, require
from app.services import (
    alerts,
    balancing,
    clients,
    factory_trace,
    factorymap,
    linequality,
    shopfloor,
    visuals,
)
from app.services.business import DomainError, scoped
from app.services.jobroles import require_any

bp = Blueprint("shopfloor", __name__, url_prefix="/companies/<uuid:company_id>/factory")


@bp.app_template_global("day_shift")
def day_shift(day, offset):
    return (day + timedelta(days=offset)).isoformat()


def floor_context(company_id):
    ctx = context(company_id, area="floor")
    ctx["can_record"] = allowed(company_id, shopfloor.PERMISSION)
    ctx["can_check"] = any(allowed(company_id, code) for code in linequality.CHECKERS)
    ctx["action_form"] = ActionForm(version="0")
    return ctx


def chosen_day():
    raw = request.args.get("day")
    if not raw:
        return local_today()
    try:
        return date.fromisoformat(raw)
    except ValueError:
        abort(404)


def _record_guard(company_id, codes=(shopfloor.PERMISSION,)):
    context(company_id, area="floor")
    require_any(company_id, *codes)
    form = ActionForm()
    if not form.validate_on_submit():
        abort(400)
    return form


def styles_by_order(company_id, orders):
    ids = {o.style_id for o in orders}
    if not ids:
        return {}
    return {
        s.id: s
        for s in db.session.scalars(
            select(Style).where(Style.organization_id == company_id, Style.id.in_(ids))
        )
    }


def line_now(company_id, line, day):
    """What the next entry on a line most likely is: its hour, order, people and plan."""
    figures = shopfloor.line_day(company_id, line.id, day)
    balance, style, per_hour, planned, slots = shopfloor.line_targets(company_id, [line])[line.id]
    orders = shopfloor.running_orders(company_id)
    logged = {row.hour for _, row, _ in figures.hours}
    last = figures.hours[-1][1] if figures.hours else None
    stations = None
    if balance is not None:
        stations = balancing.summaries(company_id, [balance]).get(balance.id, (None,))[0]
    return {
        "figures": figures,
        "balance": balance,
        "slots": slots,
        "style": style,
        "per_hour": per_hour,
        "planned": planned,
        "orders": orders,
        "last": last,
        "next_hour": next((h for h in range(1, 25) if h not in logged), None),
        "default_order": last.production_order_id
        if last
        else next((o.id for o in orders if style is not None and o.style_id == style.id), None),
        "default_operators": last.operators if last else (stations or 20),
        "target_so_far": expected(figures, per_hour),
    }


def expected(day_figures, per_hour):
    """Pieces the plan expected for the minutes actually logged."""
    if per_hour is None:
        return None
    minutes = sum(row.minutes for _, row, _ in day_figures.hours)
    return per_hour * minutes / 60


# ---------- Shop floor ----------


@bp.get("/floor")
@login_required
def floor(company_id):
    ctx = floor_context(company_id)
    day = chosen_day()
    fallback = False
    if not request.args.get("day"):
        latest = db.session.scalar(
            select(func.max(OutputLog.day)).where(
                OutputLog.organization_id == company_id, OutputLog.day <= day
            )
        )
        if latest is not None and latest < day:
            day, fallback = latest, True
    lines = balancing.sewing_lines(company_id)
    days = shopfloor.floor(company_id, day, [line.id for line in lines])
    quality = linequality.floor(company_id, day, [line.id for line in lines])
    targets = shopfloor.line_targets(company_id, lines)
    sites = {
        s.id: s for s in db.session.scalars(select(Site).where(Site.organization_id == company_id))
    }
    grouped = {}
    total = shopfloor.Day()
    for line in lines:
        figures = days[line.id]
        target = targets[line.id]
        grouped.setdefault(line.site_id, []).append(
            (line, figures, target, expected(figures, target[2]), quality[line.id])
        )
        total.good += figures.good
        total.rejects += figures.rejects
        total.earned += figures.earned
        total.clock += figures.clock
        total.off_standard += figures.off_standard
        total.downtime.extend(figures.downtime)
    reporting = sum(1 for line in lines if days[line.id].hours)
    return render_template(
        "factory/floor.html",
        sites=factorymap.sites_with_lines(company_id),
        can_move=ctx["can_record"],
        day=day,
        today=local_today(),
        groups=[(sites.get(site_id), items) for site_id, items in grouped.items()],
        total=total,
        reporting=reporting,
        lines=len(lines),
        behind=sum(
            1
            for items in grouped.values()
            for _, figures, target, *_ in items
            if shopfloor.is_behind(figures, target[3])
        ),
        fallback=fallback,
        dhu_limit=linequality.DHU_LIMIT,
        **ctx,
    )


@bp.get("/floor/<uuid:line_id>")
@login_required
def line_day(company_id, line_id):
    ctx = floor_context(company_id)
    line = scoped(WorkCenter, company_id, line_id)
    if line.department != "sewing":
        abort(404)
    day = chosen_day()
    now = line_now(company_id, line, day)
    figures, orders, next_hour = now["figures"], now["orders"], now["next_hour"]
    default_order, balance, slots = now["default_order"], now["balance"], now["slots"]
    styles = styles_by_order(company_id, orders)
    reasons = db.session.scalars(
        select(DowntimeReason)
        .where(DowntimeReason.organization_id == company_id, DowntimeReason.archived_at.is_(None))
        .order_by(DowntimeReason.category, DowntimeReason.code)
    ).all()
    machines = db.session.scalars(
        select(Machine)
        .where(
            Machine.organization_id == company_id,
            Machine.work_center_id == line.id,
            Machine.archived_at.is_(None),
        )
        .order_by(Machine.asset_tag)
    ).all()
    logged = {row.hour for _, row, _ in figures.hours}
    order_names = (
        {
            o.id: o
            for o in db.session.scalars(
                select(ProductionOrder).where(
                    ProductionOrder.organization_id == company_id,
                    ProductionOrder.id.in_(
                        {row.production_order_id for _, row, _ in figures.hours}
                    ),
                )
            )
        }
        if figures.hours
        else {}
    )
    quality = linequality.line_day(company_id, line.id, day)
    operations = linequality.order_operations(company_id, default_order) if default_order else []
    return render_template(
        "factory/line_day.html",
        line=line,
        site=db.session.get(Site, line.site_id),
        day=day,
        today=local_today(),
        figures=figures,
        balance=balance,
        style=now["style"],
        per_hour=now["per_hour"],
        planned=now["planned"],
        slots=range(
            1,
            (
                max(next_hour or 1, max(logged, default=0))
                if day == local_today()
                else max(slots, max(logged, default=0))
            )
            + 1,
        ),
        hours={row.hour: (original, row, corrected) for original, row, corrected in figures.hours},
        orders=orders,
        order_styles=styles,
        order_names=order_names,
        default_order=default_order,
        default_operators=now["default_operators"],
        next_hour=next_hour,
        quality=quality,
        operations=operations,
        operation_names=linequality.operation_names(
            company_id, list(quality.by_operation) + [o.id for o in operations]
        ),
        defect_codes=DEFECT_CODES,
        dhu_limit=linequality.DHU_LIMIT,
        reasons=reasons,
        machines=machines,
        target_so_far=now["target_so_far"],
        hundred=Decimal(100),
        **ctx,
    )


def _from_phone():
    """The phone screens (blueprints/record.py) post here too, and answer in their language."""
    if request.form.get("after") in ("hour", "stop", "check"):
        urdu.offer()


def _back_to_line(company_id, line_id, day, saved=True):
    what = request.form.get("after")
    if what in ("hour", "stop", "check"):
        args = {"company_id": company_id, "line_id": line_id}
        if saved:
            return redirect(url_for("record.line", **args), 303)
        return redirect(url_for("record.screen", what=what, **args), 303)
    return redirect(
        url_for("shopfloor.line_day", company_id=company_id, line_id=line_id, day=day), 303
    )


def _count(values, name):
    try:
        return int(values.get(name) or 0)
    except ValueError:
        return 0  # the service says what is wrong with it


def _doubts(company_id, line, values):
    """Numbers far above what the line can do, as (what, number, the most we would expect).

    A slip on the number pad would move the whole factory's figures, so the person is asked
    once more. It is a question, not a limit: "Yes, save it" records the number as typed.
    """
    if values.get("sure"):
        return []
    per_hour = shopfloor.line_targets(company_id, [line])[line.id][2]
    hour = float(per_hour) if per_hour else 300
    usual = {
        "good_pieces": ("good pieces", max(100, round(hour * 2))),
        "rejects": ("rejects", max(50, round(hour / 2))),
        "pieces_checked": ("pieces checked", max(200, round(hour * 2))),
    }
    return [
        (what, _count(values, name), most)
        for name, (what, most) in usual.items()
        if _count(values, name) > most
    ]


def _ask_if_sure(line, values, doubts, back):
    return render_template(
        "record/sure.html",
        company_id=line.organization_id,
        company=db.session.get(Organization, line.organization_id),
        line=line,
        values=values,
        doubts=doubts,
        back=back,
        action_form=ActionForm(),
    )


def _entry_page(company_id, line, values):
    """Where the numbers were typed: the phone screen, or the line's page."""
    what = values.get("after")
    if what in ("hour", "check"):
        return url_for("record.screen", company_id=company_id, line_id=line.id, what=what)
    return url_for("shopfloor.line_day", company_id=company_id, line_id=line.id)


@bp.post("/floor/<uuid:line_id>/output")
@login_required
def output_new(company_id, line_id):
    _record_guard(company_id)
    _from_phone()
    values = request.form.to_dict()
    line = scoped(WorkCenter, company_id, line_id)
    if doubts := _doubts(company_id, line, values):
        return _ask_if_sure(line, values, doubts, _entry_page(company_id, line, values))
    saved = True
    try:
        row = shopfloor.record_output(company_id, line_id, values)
    except DomainError as exc:
        saved = False
        flash(urdu.answer(str(exc)), "danger")
    else:
        alerts.scan_quietly(company_id)
        flash(
            urdu.tr(
                "Hour {hour} recorded: {good} good, {rejects} rejects.",
                hour=row.hour,
                good=f"{row.good_pieces:,}",
                rejects=row.rejects,
            ),
            "success",
        )
    return _back_to_line(company_id, line_id, values.get("day") or local_today().isoformat(), saved)


@bp.post("/floor/<uuid:line_id>/downtime")
@login_required
def downtime_new(company_id, line_id):
    _record_guard(company_id)
    _from_phone()
    values = request.form.to_dict()
    saved = True
    try:
        row = shopfloor.record_downtime(company_id, line_id, values)
    except DomainError as exc:
        saved = False
        flash(urdu.answer(str(exc)), "danger")
    else:
        alerts.scan_quietly(company_id)
        flash(urdu.tr("{minutes} minutes of downtime recorded.", minutes=row.minutes), "success")
    return _back_to_line(company_id, line_id, values.get("day") or local_today().isoformat(), saved)


@bp.route("/floor/output/<uuid:log_id>", methods=["GET", "POST"])
@login_required
def output_entry(company_id, log_id):
    ctx = floor_context(company_id)
    row = scoped(OutputLog, company_id, log_id)
    original_id = row.corrects_id or row.id
    if request.method == "POST":
        _record_guard(company_id)
        values = request.form.to_dict()
        line = scoped(WorkCenter, company_id, row.work_center_id)
        if doubts := _doubts(company_id, line, values):
            return _ask_if_sure(line, values, doubts, request.path)
        try:
            shopfloor.correct_output(company_id, original_id, values)
        except DomainError as exc:
            flash(str(exc), "danger")
            return redirect(request.url, 303)
        alerts.scan_quietly(company_id)
        flash("Hour corrected. The original entry is kept in its history.", "success")
        return _back_to_line(company_id, row.work_center_id, row.day.isoformat())
    rows = shopfloor.history(company_id, OutputLog, original_id)
    current = shopfloor.effective(rows)[original_id]
    orders = {
        o.id: o
        for o in db.session.scalars(
            select(ProductionOrder).where(
                ProductionOrder.organization_id == company_id,
                ProductionOrder.id.in_({r.production_order_id for r in rows}),
            )
        )
    }
    running = shopfloor.running_orders(company_id)
    return render_template(
        "factory/output_entry.html",
        line=scoped(WorkCenter, company_id, row.work_center_id),
        rows=rows,
        current=current,
        orders=orders,
        running=running,
        **ctx,
    )


@bp.route("/floor/downtime/<uuid:event_id>", methods=["GET", "POST"])
@login_required
def downtime_entry(company_id, event_id):
    ctx = floor_context(company_id)
    row = scoped(DowntimeEvent, company_id, event_id)
    original_id = row.corrects_id or row.id
    if request.method == "POST":
        _record_guard(company_id)
        try:
            shopfloor.correct_downtime(company_id, original_id, request.form.to_dict())
        except DomainError as exc:
            flash(str(exc), "danger")
            return redirect(request.url, 303)
        alerts.scan_quietly(company_id)
        flash("Stop corrected. The original entry is kept in its history.", "success")
        return _back_to_line(company_id, row.work_center_id, row.day.isoformat())
    rows = shopfloor.history(company_id, DowntimeEvent, original_id)
    reasons = db.session.scalars(
        select(DowntimeReason)
        .where(DowntimeReason.organization_id == company_id)
        .order_by(DowntimeReason.category, DowntimeReason.code)
    ).all()
    machines = db.session.scalars(
        select(Machine)
        .where(Machine.organization_id == company_id, Machine.work_center_id == row.work_center_id)
        .order_by(Machine.asset_tag)
    ).all()
    return render_template(
        "factory/downtime_entry.html",
        line=scoped(WorkCenter, company_id, row.work_center_id),
        rows=rows,
        current=shopfloor.effective(rows)[original_id],
        reasons=reasons,
        reason_names={r.id: r for r in reasons},
        machines=machines,
        machine_names={m.id: m.asset_tag for m in machines},
        **ctx,
    )


# ---------- Knit rolls and dye batches ----------


def machines_in(company_id, department):
    return db.session.scalars(
        select(Machine)
        .join(
            WorkCenter,
            (WorkCenter.id == Machine.work_center_id)
            & (WorkCenter.organization_id == Machine.organization_id),
        )
        .where(
            Machine.organization_id == company_id,
            WorkCenter.department == department,
            Machine.archived_at.is_(None),
            Machine.status != "decommissioned",
        )
        .order_by(Machine.asset_tag)
    ).all()


def open_orders(company_id):
    return db.session.scalars(
        select(ProductionOrder)
        .where(
            ProductionOrder.organization_id == company_id,
            ProductionOrder.status.in_(("planned", "released")),
        )
        .order_by(ProductionOrder.reference)
    ).all()


@bp.route("/rolls", methods=["GET", "POST"])
@login_required
def rolls(company_id):
    ctx = floor_context(company_id)
    if request.method == "POST":
        _record_guard(company_id)
        try:
            row = shopfloor.record_roll(company_id, request.form.to_dict())
        except DomainError as exc:
            flash(str(exc), "danger")
        else:
            flash(f"Roll {row.roll_number} recorded ({row.kg.normalize()} kg).", "success")
        return redirect(url_for("shopfloor.rolls", company_id=company_id), 303)
    page = db.paginate(
        select(KnitRoll)
        .where(KnitRoll.organization_id == company_id)
        .order_by(KnitRoll.knitted_on.desc(), KnitRoll.roll_number.desc()),
        per_page=50,
        max_per_page=50,
        error_out=False,
    )
    batches = {
        b.id: b
        for b in db.session.scalars(
            select(DyeBatch).where(
                DyeBatch.organization_id == company_id,
                DyeBatch.id.in_({r.dye_batch_id for r in page.items if r.dye_batch_id}),
            )
        )
    }
    machines = machines_in(company_id, "knitting")
    yarn = factory_trace.yarn_lots(company_id)
    return render_template(
        "factory/rolls.html",
        page=page,
        batches=batches,
        machines=machines,
        machine_names={m.id: m.asset_tag for m in machines},
        orders=open_orders(company_id),
        order_names={o.id: o.reference for o in open_orders(company_id)},
        today=local_today(),
        waiting=len(shopfloor.loadable_rolls(company_id)),
        yarn=yarn,
        yarn_names={lot.id: lot.lot_code for lot in yarn},
        **ctx,
    )


@bp.route("/dye-batches", methods=["GET", "POST"])
@login_required
def batches(company_id):
    ctx = floor_context(company_id)
    if request.method == "POST":
        _record_guard(company_id)
        values = request.form.to_dict()
        values["roll_ids"] = request.form.getlist("roll_ids")
        try:
            batch, total, capacity = shopfloor.load_batch(company_id, values)
        except DomainError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("shopfloor.batches", company_id=company_id), 303)
        flash(f"Batch {batch.batch_number} loaded: {total} kg.", "success")
        if total < capacity / 2:
            flash(
                f"The vessel is under half full ({total} of {capacity.normalize()} kg); "
                "water, dyes and steam are spent on the full machine.",
                "warning",
            )
        return redirect(url_for("shopfloor.batch", company_id=company_id, batch_id=batch.id), 303)
    rows = db.session.scalars(
        select(DyeBatch)
        .where(DyeBatch.organization_id == company_id)
        .order_by(DyeBatch.created_at.desc())
        .limit(100)
    ).all()
    vessels = [m for m in machines_in(company_id, "dyeing") if m.status == "active"]
    all_vessels = {m.id: m for m in machines_in(company_id, "dyeing")}
    return render_template(
        "factory/batches.html",
        dye_house=visuals.dye_vessels(company_id),
        rows=rows,
        kg=shopfloor.batch_kg(company_id, [r.id for r in rows]),
        vessels=vessels,
        vessel_names={m.id: m.asset_tag for m in all_vessels.values()},
        rolls=shopfloor.loadable_rolls(company_id),
        orders=open_orders(company_id),
        **ctx,
    )


@bp.get("/dye-batches/<uuid:batch_id>")
@login_required
def batch(company_id, batch_id):
    ctx = floor_context(company_id)
    row = scoped(DyeBatch, company_id, batch_id)
    rolls_in = db.session.scalars(
        select(KnitRoll)
        .where(KnitRoll.organization_id == company_id, KnitRoll.dye_batch_id == row.id)
        .order_by(KnitRoll.roll_number)
    ).all()
    vessel = scoped(Machine, company_id, row.machine_id)
    order = (
        scoped(ProductionOrder, company_id, row.production_order_id)
        if row.production_order_id
        else None
    )
    bundles = db.session.scalar(
        select(func.count(CutBundle.id)).where(
            CutBundle.organization_id == company_id, CutBundle.dye_batch_id == row.id
        )
    )
    ctx["action_form"] = ActionForm(version=str(row.version))
    ctx["can_post"] = allowed(company_id, "factory.record") and allowed(
        company_id, "production.post"
    )
    yarn_ids = {r.yarn_lot_id for r in rolls_in if r.yarn_lot_id}
    yarn = (
        db.session.scalars(
            select(Lot).where(Lot.organization_id == company_id, Lot.id.in_(yarn_ids))
        ).all()
        if yarn_ids
        else []
    )
    return render_template(
        "factory/batch.html",
        fabric_lot=db.session.get(Lot, row.fabric_lot_id) if row.fabric_lot_id else None,
        yarn=yarn,
        yarn_names={lot.id: lot.lot_code for lot in yarn},
        missing_yarn=sum(1 for r in rolls_in if not r.yarn_lot_id),
        batch=row,
        rolls=rolls_in,
        total=sum((r.kg for r in rolls_in), Decimal(0)),
        vessel=vessel,
        capacity=Decimal(vessel.rated_value),
        order=order,
        bundles=bundles,
        **ctx,
    )


@bp.post("/dye-batches/<uuid:batch_id>/<any(start, passed, re_dye, rejected):step>")
@login_required
def batch_step(company_id, batch_id, step):
    form = _record_guard(company_id)
    try:
        shopfloor.batch_step(company_id, batch_id, step, int(form.version.data))
    except DomainError as exc:
        flash(str(exc), "danger")
    else:
        alerts.scan_quietly(company_id)
        flash(
            {
                "start": "Batch started.",
                "passed": "Batch passed: its fabric can be cut.",
                "re_dye": "Batch needs re-dyeing: its rolls can be loaded into a new batch.",
                "rejected": "Batch rejected.",
            }[step],
            "success",
        )
    return redirect(url_for("shopfloor.batch", company_id=company_id, batch_id=batch_id), 303)


# ---------- Cut bundles ----------


@bp.route("/bundles", methods=["GET", "POST"])
@login_required
def bundles(company_id):
    ctx = floor_context(company_id)
    if request.method == "POST":
        _record_guard(company_id)
        try:
            made = shopfloor.cut_bundles(company_id, request.form.to_dict())
        except DomainError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("shopfloor.bundles", company_id=company_id), 303)
        alerts.scan_quietly(company_id)
        flash(
            f"{len(made)} bundles cut: {made[0].bundle_number} to {made[-1].bundle_number}. "
            "Print their tickets from the list.",
            "success",
        )
        return redirect(
            url_for("shopfloor.bundles", company_id=company_id, order=made[0].production_order_id),
            303,
        )
    number = request.args.get("number")
    if number:
        found = shopfloor.find_bundle(company_id, number)
        if found is None:
            flash(f"No bundle {number.strip()[:40]} in this company.", "warning")
        else:
            return redirect(
                url_for("shopfloor.bundle", company_id=company_id, bundle_id=found.id), 303
            )
    query = select(CutBundle).where(CutBundle.organization_id == company_id)
    order_filter = request.args.get("order")
    selected = None
    if order_filter:
        selected = scoped(ProductionOrder, company_id, order_filter)
        query = query.where(CutBundle.production_order_id == selected.id)
    page = db.paginate(
        query.order_by(CutBundle.created_at.desc(), CutBundle.bundle_number.desc()),
        per_page=60,
        max_per_page=60,
        error_out=False,
    )
    released = shopfloor.running_orders(company_id)
    progress = db.session.execute(
        select(
            CutBundle.production_order_id,
            CutBundle.status,
            func.count(CutBundle.id),
            func.sum(CutBundle.pieces),
        )
        .where(CutBundle.organization_id == company_id)
        .group_by(CutBundle.production_order_id, CutBundle.status)
    ).all()
    by_order = {}
    for order_id, status, count, pieces in progress:
        by_order.setdefault(order_id, {})[status] = (count, pieces)
    order_names = (
        {
            o.id: o
            for o in db.session.scalars(
                select(ProductionOrder).where(
                    ProductionOrder.organization_id == company_id,
                    ProductionOrder.id.in_(
                        set(by_order) | {b.production_order_id for b in page.items}
                    ),
                )
            )
        }
        if by_order or page.items
        else {}
    )
    passed = db.session.scalars(
        select(DyeBatch)
        .where(DyeBatch.organization_id == company_id, DyeBatch.status == "passed")
        .order_by(DyeBatch.finished_at.desc())
        .limit(50)
    ).all()
    lines = {line.id: line for line in balancing.sewing_lines(company_id)}
    return render_template(
        "factory/bundles.html",
        bins=visuals.bundle_bins(company_id),
        page=page,
        selected=selected,
        released=released,
        by_order=by_order,
        order_names=order_names,
        passed=passed,
        lines=lines,
        **ctx,
    )


def ticket_svg(company_id, bundle):
    """QR code for a bundle's page as (size, SVG path data): numbers only, escaped normally.

    Each run of dark modules in a row becomes one rectangle; a 4-module quiet zone surrounds
    the code as the QR standard requires.
    """
    url = url_for("shopfloor.bundle", company_id=company_id, bundle_id=bundle.id, _external=True)
    matrix = segno.make(url, error="m").matrix
    parts = []
    for y, row in enumerate(matrix):
        x = 0
        while x < len(row):
            if row[x]:
                start = x
                while x < len(row) and row[x]:
                    x += 1
                parts.append(f"M{start + 4} {y + 4}h{x - start}v1h-{x - start}z")
            else:
                x += 1
    return SimpleNamespace(size=len(matrix) + 8, path="".join(parts), label=bundle.bundle_number)


@bp.get("/bundles/<uuid:bundle_id>")
@login_required
def bundle(company_id, bundle_id):
    ctx = floor_context(company_id)
    row = scoped(CutBundle, company_id, bundle_id)
    order = scoped(ProductionOrder, company_id, row.production_order_id)
    ctx["action_form"] = ActionForm(version=str(row.version))
    return render_template(
        "factory/bundle.html",
        bundle=row,
        order=order,
        style=scoped(Style, company_id, order.style_id),
        batch=scoped(DyeBatch, company_id, row.dye_batch_id) if row.dye_batch_id else None,
        line=scoped(WorkCenter, company_id, row.issued_line_id) if row.issued_line_id else None,
        lines=balancing.sewing_lines(company_id),
        qr=ticket_svg(company_id, row),
        **ctx,
    )


@bp.get("/bundles/tickets")
@login_required
def tickets(company_id):
    """Printable tickets for one order's bundles that are still at cutting."""
    ctx = floor_context(company_id)
    order = scoped(ProductionOrder, company_id, request.args.get("order"))
    rows = db.session.scalars(
        select(CutBundle)
        .where(
            CutBundle.organization_id == company_id,
            CutBundle.production_order_id == order.id,
            CutBundle.status == "cut",
        )
        .order_by(CutBundle.bundle_number)
        .limit(shopfloor.MAX_BUNDLES)
    ).all()
    style = scoped(Style, company_id, order.style_id)
    return render_template(
        "factory/tickets.html",
        order=order,
        style=style,
        tickets=[(row, ticket_svg(company_id, row)) for row in rows],
        **ctx,
    )


@bp.post("/bundles/<uuid:bundle_id>/<any(issue, sewn):step>")
@login_required
def bundle_step(company_id, bundle_id, step):
    form = _record_guard(company_id)
    try:
        row = shopfloor.bundle_step(
            company_id, bundle_id, step, int(form.version.data), request.form.get("line_id")
        )
    except DomainError as exc:
        flash(str(exc), "danger")
    else:
        alerts.scan_quietly(company_id)
        flash(
            f"Bundle {row.bundle_number} "
            + ("issued to the line." if step == "issue" else "marked sewn."),
            "success",
        )
    return redirect(url_for("shopfloor.bundle", company_id=company_id, bundle_id=bundle_id), 303)


@bp.post("/floor/<uuid:line_id>/quality")
@login_required
def check_new(company_id, line_id):
    _record_guard(company_id, linequality.CHECKERS)
    _from_phone()
    values = request.form.to_dict()
    line = scoped(WorkCenter, company_id, line_id)
    if doubts := _doubts(company_id, line, values):
        return _ask_if_sure(line, values, doubts, _entry_page(company_id, line, values))
    saved = True
    try:
        check = linequality.record_check(company_id, line_id, values)
    except DomainError as exc:
        saved = False
        flash(urdu.answer(str(exc)), "danger")
    else:
        alerts.scan_quietly(company_id)
        dhu = check.defects / check.pieces_checked * 100
        flash(
            urdu.tr(
                f"{check.stage.replace('line', '-line').capitalize()} check saved: "
                "{defects} defects in {pieces} pieces, {rate} per 100.",
                defects=check.defects,
                pieces=check.pieces_checked,
                rate=f"{dhu:.1f}",
            ),
            "success",
        )
    return _back_to_line(company_id, line_id, values.get("day") or local_today().isoformat(), saved)


@bp.route("/floor/quality/<uuid:check_id>", methods=["GET", "POST"])
@login_required
def check_entry(company_id, check_id):
    ctx = floor_context(company_id)
    row = scoped(LineQualityCheck, company_id, check_id)
    original_id = row.corrects_id or row.id
    if request.method == "POST":
        _record_guard(company_id, linequality.CHECKERS)
        try:
            linequality.correct_check(company_id, original_id, request.form.to_dict())
        except DomainError as exc:
            flash(str(exc), "danger")
            return redirect(request.url, 303)
        alerts.scan_quietly(company_id)
        flash("Check corrected. The original is kept in its history.", "success")
        return _back_to_line(company_id, row.work_center_id, row.day.isoformat())
    rows = shopfloor.history(company_id, LineQualityCheck, original_id)
    current = shopfloor.effective(rows)[original_id]
    defects = {}
    for defect in db.session.scalars(
        select(LineCheckDefect).where(
            LineCheckDefect.organization_id == company_id,
            LineCheckDefect.check_id.in_([r.id for r in rows]),
        )
    ):
        defects.setdefault(defect.check_id, []).append(defect)
    operations = linequality.order_operations(company_id, current.production_order_id)
    return render_template(
        "factory/check_entry.html",
        line=scoped(WorkCenter, company_id, row.work_center_id),
        rows=rows,
        current=current,
        defects=defects,
        operations=operations,
        operation_names={o.id: o for o in operations},
        defect_codes=DEFECT_CODES,
        running=shopfloor.running_orders(company_id),
        **ctx,
    )


# ---------- Traceability: posting the yarn-to-carton chain ----------


MAX_LANES = 5  # orders drawn on the 3D route; the list below it shows every one


@bp.get("/follow")
@login_required
def follow(company_id):
    """Follow one yarn lot from the store to the cartons it reached."""
    ctx = context(company_id, area="lines")
    lots = factory_trace.yarn_lots(company_id)
    flagged = {}  # lots named in an investigation that is still open, for people who see them
    ctx["can_trace"] = allowed(company_id, "case.prepare")
    if lots and (ctx["can_trace"] or allowed(company_id, "trace.run")):
        for lot_id, case in db.session.execute(
            select(CaseSource.lot_id, RecallCase)
            .join(
                RecallCase,
                (RecallCase.id == CaseSource.case_id)
                & (RecallCase.organization_id == CaseSource.organization_id),
            )
            .where(
                CaseSource.organization_id == company_id,
                CaseSource.lot_id.in_([lot.id for lot in lots]),
                RecallCase.status.not_in(("closed", "cancelled")),
            )
            .order_by(RecallCase.created_at)
        ):
            flagged[lot_id] = case
    wanted = request.args.get("lot")
    lot = next((x for x in lots if str(x.id) == wanted), None)
    if wanted and lot is None:
        abort(404)
    if lot is None and request.args.get("order"):
        # Coming from an order: a yarn it used, one under investigation if there is one.
        used = factory_trace.yarn_used(
            company_id, scoped(ProductionOrder, company_id, request.args["order"]).id
        )
        mine = [x for x in lots if x.id in used]
        lot = next((x for x in mine if x.id in flagged), mine[0] if mine else None)
    lot = lot or next((x for x in lots if x.id in flagged), lots[0] if lots else None)
    route = factory_trace.yarn_route(company_id, lot) if lot else None
    scene = None
    if route and route.reached:
        known = {badge.name: badge.short for badge in clients.badges(company_id).values()}
        scene = {
            "lot": lot.lot_code,
            "lanes": [
                {
                    "order": row.order.reference,
                    "style": row.style.name,
                    "cut": bool(row.waiting or row.on_lines or row.sewn or row.packed),
                    "packed": row.packed,
                    "shipped": row.shipped,
                    "inside": row.inside,
                    "customer": known.get(row.shipments[0][1], row.shipments[0][1])
                    if row.shipments
                    else "",
                }
                for row in route.reached[:MAX_LANES]
            ],
        }
    return render_template(
        "factory/follow.html",
        lots=lots,
        lot=lot,
        case=flagged.get(lot.id) if lot else None,
        route=route,
        scene=scene,
        **ctx,
    )


@bp.get("/orders/<uuid:order_id>/trace")
@login_required
def order_trace(company_id, order_id):
    ctx = floor_context(company_id)
    order = scoped(ProductionOrder, company_id, order_id)
    ctx["can_post"] = allowed(company_id, "factory.record") and allowed(
        company_id, "production.post"
    )
    return render_template(
        "factory/order_trace.html",
        order=order,
        style=scoped(Style, company_id, order.style_id),
        c=factory_trace.chain(company_id, order.id),
        can_trace=allowed(company_id, "trace.run") and allowed(company_id, "case.prepare"),
        **ctx,
    )


def _trace_back(company_id, order_id):
    return redirect(url_for("shopfloor.order_trace", company_id=company_id, order_id=order_id), 303)


@bp.post("/orders/<uuid:order_id>/trace/<any(lays, packing):stage>")
@login_required
def order_trace_post(company_id, order_id, stage):
    context(company_id, area="floor")
    require(company_id, "factory.record")
    if not ActionForm().validate_on_submit():
        abort(400)
    try:
        if stage == "lays":
            lots = factory_trace.post_lays(company_id, order_id)
            message = f"{len(lots)} cut lay{'s' if len(lots) != 1 else ''} posted: " + ", ".join(
                lot.lot_code for lot in lots
            )
        else:
            lot = factory_trace.post_packing(company_id, order_id)
            message = f"Packed garments posted as lot {lot.lot_code}; ship it from Operations."
    except DomainError as exc:
        flash(str(exc), "danger")
    else:
        flash(message, "success")
    return _trace_back(company_id, order_id)


@bp.post("/dye-batches/<uuid:batch_id>/trace")
@login_required
def batch_trace(company_id, batch_id):
    context(company_id, area="floor")
    require(company_id, "factory.record")
    if not ActionForm().validate_on_submit():
        abort(400)
    try:
        lot = factory_trace.post_batch(company_id, batch_id)
    except DomainError as exc:
        flash(str(exc), "danger")
    else:
        flash(f"Fabric posted as lot {lot.lot_code}, made from the batch's yarn lots.", "success")
    return redirect(url_for("shopfloor.batch", company_id=company_id, batch_id=batch_id), 303)
