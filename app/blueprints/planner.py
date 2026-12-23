"""Planner tools carried over from the MCM base project and improved.

Attendance and overtime, frozen weeks, the critical path, plan baselines and adherence,
delay risk, changeovers, the scenario optimizer, the getting-started checklist and
weekly trends. See documentation/docs/15_MCM_Comparison.md.
"""

import csv
import io
from datetime import date, timedelta

from flask import Blueprint, Response, abort, flash, redirect, render_template, request, url_for
from flask_login import login_required
from sqlalchemy import select

from app.blueprints.factory import context
from app.clock import local_today
from app.extensions import db
from app.forms import ActionForm
from app.models.factory import MILESTONE_ANCHORS, ProductionOrder, Style
from app.policies import require
from app.services import (
    adherence,
    alerts,
    attendance,
    changeover,
    clients,
    milestones,
    onboarding,
    optimizer,
    planning,
    planning_rules,
    trends,
)
from app.services.business import DomainError
from app.services.capacity import week_start
from app.services.jobroles import permission_codes

bp = Blueprint("planner", __name__, url_prefix="/companies/<uuid:company_id>/factory")


def can_plan(company_id):
    return "factory.plan" in permission_codes(company_id)


def _guard_post(company_id):
    context(company_id, area="planning")
    require(company_id, "factory.plan")
    if not ActionForm().validate_on_submit():
        abort(400)


def _done(message, endpoint, **values):
    flash(message, "success")
    return redirect(url_for(endpoint, **values), code=303)


def csv_response(filename, header, rows):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    for row in rows:
        # Spreadsheet formula injection: neutralise cells that start like a formula.
        writer.writerow(
            ["'" + str(v) if str(v)[:1] in ("=", "+", "-", "@") and str(v)[1:2] else v for v in row]
        )
    response = Response(buffer.getvalue(), mimetype="text/csv")
    response.headers["Content-Disposition"] = f"attachment; filename={filename}"
    return response


# ---------- Attendance, overtime and frozen weeks ----------


@bp.get("/attendance")
@login_required
def attendance_grid(company_id):
    ctx = context(company_id, area="planning")
    mondays, rows = attendance.grid(company_id)
    frozen = attendance.frozen_weeks(company_id)
    return render_template(
        "planner/attendance.html",
        mondays=mondays,
        rows=rows,
        frozen=frozen,
        can_plan=can_plan(company_id),
        action_form=ActionForm(version="1"),
        **ctx,
    )


@bp.post("/attendance/<uuid:line_id>")
@login_required
def attendance_save(company_id, line_id):
    _guard_post(company_id)
    try:
        line = attendance.save_week(company_id, line_id, request.form)
    except DomainError as exc:
        flash(str(exc), "danger")
        return redirect(url_for(".attendance_grid", company_id=company_id), code=303)
    alerts.scan_quietly(company_id)
    return _done(
        f"{line.code} attendance saved and every open order re-planned.",
        ".attendance_grid",
        company_id=company_id,
    )


@bp.post("/weeks/<any(freeze, unfreeze):action>")
@login_required
def week_lock(company_id, action):
    _guard_post(company_id)
    week = request.form.get("week_start")
    try:
        if action == "freeze":
            monday = attendance.freeze(company_id, week, note=request.form.get("note"))
        else:
            monday = attendance.unfreeze(company_id, week)
    except DomainError as exc:
        flash(str(exc), "danger")
    else:
        alerts.scan_quietly(company_id)
        flash(
            f"Week of {monday:%d %b} {'frozen: its plan is locked' if action == 'freeze' else 'unfrozen'}.",
            "success",
        )
    if request.form.get("back") == "board":
        return redirect(url_for("planning.board", company_id=company_id), code=303)
    return redirect(url_for(".attendance_grid", company_id=company_id), code=303)


# ---------- Planning rules (MCM gap G14) ----------


@bp.get("/rules")
@login_required
def rules_page(company_id):
    ctx = context(company_id, area="planning")
    lines = planning_rules.sewing_lines(company_id)
    return render_template(
        "planner/rules.html",
        rules=planning_rules.current(company_id),
        lines=lines,
        kept=planning_rules.line_clients(company_id),
        badges=sorted(clients.badges(company_id).values(), key=lambda b: b.code),
        stations=planning.sewing_stations(company_id),
        can_plan=can_plan(company_id),
        action_form=ActionForm(version="1"),
        **ctx,
    )


@bp.post("/rules")
@login_required
def rules_save(company_id):
    _guard_post(company_id)
    try:
        planning_rules.save(company_id, request.form)
    except DomainError as exc:
        flash(str(exc), "danger")
        return redirect(url_for(".rules_page", company_id=company_id), code=303)
    alerts.scan_quietly(company_id)
    return _done(
        "Planning rules saved and every open order re-planned.",
        ".rules_page",
        company_id=company_id,
    )


# ---------- Critical path ----------


@bp.get("/critical-path")
@login_required
def critical_path(company_id):
    ctx = context(company_id, area="planning")
    owner = request.args.get("owner") or None
    orders = milestones.open_orders(company_id)
    found = milestones.statuses(company_id, orders)
    rows = milestones.templates(company_id)
    owners = sorted({t.owner for t in rows})
    counts = {"overdue": 0, "soon": 0, "done": 0, "done_late": 0}
    for items in found.values():
        for item in items:
            if item.state in counts and (owner is None or item.template.owner == owner):
                counts[item.state] += 1
    return render_template(
        "planner/critical_path.html",
        orders=orders,
        found=found,
        templates=rows,
        owners=owners,
        owner=owner,
        counts=counts,
        load=milestones.load_list(company_id),
        anchors=milestones.ANCHOR_NAMES,
        anchor_keys=MILESTONE_ANCHORS,
        badges=clients.order_badges(company_id, orders),
        can_plan=can_plan(company_id),
        today=local_today(),
        action_form=ActionForm(version="1"),
        **ctx,
    )


@bp.post("/critical-path/standard")
@login_required
def milestones_standard(company_id):
    _guard_post(company_id)
    try:
        added = milestones.add_standard(company_id)
    except DomainError as exc:
        flash(str(exc), "danger")
        return redirect(url_for(".critical_path", company_id=company_id), code=303)
    alerts.scan_quietly(company_id)
    return _done(
        f"{added} standard milestone{'s' if added != 1 else ''} added.",
        ".critical_path",
        company_id=company_id,
    )


@bp.post("/critical-path/templates")
@bp.post("/critical-path/templates/<uuid:template_id>")
@login_required
def milestone_template(company_id, template_id=None):
    _guard_post(company_id)
    try:
        version = int(request.form.get("version") or 0) if template_id else None
        row = milestones.save_template(company_id, request.form, template_id, version)
    except (DomainError, ValueError) as exc:
        flash(str(exc) if isinstance(exc, DomainError) else "Reload and try again.", "danger")
        return redirect(url_for(".critical_path", company_id=company_id, _anchor="setup"), code=303)
    alerts.scan_quietly(company_id)
    return _done(f"Milestone {row.code} saved.", ".critical_path", company_id=company_id)


@bp.post("/critical-path/templates/<uuid:template_id>/archive")
@login_required
def milestone_archive(company_id, template_id):
    _guard_post(company_id)
    try:
        row = milestones.archive_template(
            company_id, template_id, int(request.form.get("version") or 0)
        )
    except (DomainError, ValueError) as exc:
        flash(str(exc) if isinstance(exc, DomainError) else "Reload and try again.", "danger")
        return redirect(url_for(".critical_path", company_id=company_id), code=303)
    alerts.scan_quietly(company_id)
    return _done(
        f"Milestone {row.code} is no longer used.", ".critical_path", company_id=company_id
    )


@bp.post("/orders/<uuid:order_id>/milestones/<uuid:template_id>/<any(done, reopen):action>")
@login_required
def milestone_record(company_id, order_id, template_id, action):
    _guard_post(company_id)
    back = (
        url_for("planning.order", company_id=company_id, order_id=order_id)
        if request.form.get("back") == "order"
        else url_for(
            ".critical_path", company_id=company_id, owner=request.form.get("owner") or None
        )
    )
    try:
        if action == "done":
            milestones.complete(company_id, order_id, template_id, request.form)
        else:
            milestones.reopen(
                company_id, order_id, template_id, int(request.form.get("version") or 0)
            )
    except (DomainError, ValueError) as exc:
        flash(str(exc) if isinstance(exc, DomainError) else "Reload and try again.", "danger")
    else:
        alerts.scan_quietly(company_id)
        flash("Milestone recorded." if action == "done" else "Milestone reopened.", "success")
    return redirect(back, code=303)


# ---------- Plan baselines and adherence ----------


def _week_arg(today):
    try:
        value = date.fromisoformat(request.args.get("week", ""))
    except ValueError:
        return week_start(today)
    return week_start(value)


@bp.get("/adherence")
@login_required
def adherence_week(company_id):
    ctx = context(company_id, area="planning")
    today = local_today()
    monday = _week_arg(today)
    result = adherence.week(company_id, monday, today)
    history = adherence.weekly_adherence(
        company_id, week_start(today) - timedelta(weeks=7), 8, today
    )
    return render_template(
        "planner/adherence.html",
        result=result,
        monday=monday,
        this_week=week_start(today),
        prev_week=monday - timedelta(weeks=1),
        next_week=monday + timedelta(weeks=1),
        history=history,
        lockable=[week_start(today) + timedelta(weeks=n) for n in range(5)],
        can_plan=can_plan(company_id),
        action_form=ActionForm(version="1"),
        **ctx,
    )


@bp.post("/adherence/lock")
@login_required
def adherence_lock(company_id):
    _guard_post(company_id)
    week = request.form.get("week_start")
    try:
        baseline = adherence.lock_week(company_id, week, request.form.get("note"))
    except DomainError as exc:
        flash(str(exc), "danger")
        return redirect(url_for(".adherence_week", company_id=company_id), code=303)
    return _done(
        f"Week of {baseline.week_start:%d %b} locked as the baseline.",
        ".adherence_week",
        company_id=company_id,
        week=baseline.week_start.isoformat(),
    )


@bp.get("/adherence.csv")
@login_required
def adherence_csv(company_id):
    context(company_id, area="planning")
    monday = _week_arg(local_today())
    result = adherence.week(company_id, monday)
    return csv_response(
        f"adherence-{monday.isoformat()}.csv",
        [
            "Week",
            "Order",
            "Line",
            "Planned pieces",
            "Actual pieces",
            "Variance",
            "Result",
            "Ex-factory",
        ],
        [
            (
                monday.isoformat(),
                r.order.reference,
                r.line.code,
                r.planned,
                r.actual,
                r.variance,
                r.state,
                r.order.ex_factory_on.isoformat(),
            )
            for r in result.rows
        ],
    )


# ---------- Delay risk ----------


@bp.get("/risk")
@login_required
def risk(company_id):
    ctx = context(company_id, area="planning")
    orders = db.session.scalars(
        select(ProductionOrder)
        .where(
            ProductionOrder.organization_id == company_id,
            ProductionOrder.status.in_(("planned", "released")),
        )
        .order_by(ProductionOrder.ex_factory_on)
    ).all()
    found = adherence.risks(company_id, orders)
    rows = sorted(
        found.values(),
        key=lambda r: (adherence.LEVELS.index(r.level), r.score if r.score is not None else -999),
    )
    styles = {
        s.id: s
        for s in db.session.scalars(select(Style).where(Style.organization_id == company_id))
    }
    return render_template(
        "planner/risk.html",
        rows=rows,
        counts=adherence.summary(found),
        names=adherence.LEVEL_NAMES,
        styles=styles,
        badges=clients.order_badges(company_id, orders),
        buffer=planning_rules.buffer_days(company_id),
        **ctx,
    )


# ---------- Changeovers ----------


@bp.get("/changeovers")
@login_required
def changeovers(company_id):
    ctx = context(company_id, area="planning")
    changes, totals, styles = changeover.report(company_id)
    return render_template(
        "planner/changeovers.html",
        changes=changes,
        totals=totals,
        styles=styles,
        minutes=changeover.MINUTES,
        lost=sum(c.minutes for c in changes),
        **ctx,
    )


# ---------- Scenario optimizer ----------


@bp.get("/optimizer")
@login_required
def optimizer_page(company_id):
    ctx = context(company_id, area="planning")
    result = optimizer.run(company_id) if request.args.get("run") else None
    return render_template(
        "planner/optimizer.html",
        result=result,
        levers=optimizer.LEVERS,
        can_plan=can_plan(company_id),
        action_form=ActionForm(version="1"),
        **ctx,
    )


@bp.post("/optimizer/apply")
@login_required
def optimizer_apply(company_id):
    _guard_post(company_id)
    chosen = [key for key in request.form.getlist("lever") if key in optimizer.LEVERS]
    try:
        late = optimizer.apply(company_id, chosen, request.form.get("fingerprint", ""))
    except DomainError as exc:
        flash(str(exc), "danger")
        return redirect(url_for(".optimizer_page", company_id=company_id, run=1), code=303)
    alerts.scan_quietly(company_id)
    return _done(
        f"Scenario applied and every open order re-planned: {late} late order"
        f"{'s' if late != 1 else ''} remain.",
        "planning.board",
        company_id=company_id,
    )


# ---------- Getting started and trends ----------


@bp.get("/getting-started")
@login_required
def getting_started(company_id):
    ctx = context(company_id, area="dashboard")
    steps = onboarding.steps(company_id)
    return render_template(
        "planner/getting_started.html",
        steps=steps,
        done=sum(1 for s in steps if s.done),
        **ctx,
    )


@bp.get("/trends")
@login_required
def trend_page(company_id):
    ctx = context(company_id, area="dashboard")
    weeks = trends.weekly(company_id)
    return render_template("planner/trends.html", weeks=weeks, charts=trends.charts(weeks), **ctx)


@bp.get("/trends.csv")
@login_required
def trend_csv(company_id):
    context(company_id, area="dashboard")
    weeks = trends.weekly(company_id)
    return csv_response(
        "factory-trends.csv",
        [
            "Week",
            "Orders due",
            "Shipped on time",
            "On-time delivery %",
            "Plan kept %",
            "Sewing efficiency %",
            "Defects per 100 pieces",
            "Changeovers",
        ],
        [w.csv_row() for w in weeks],
    )
