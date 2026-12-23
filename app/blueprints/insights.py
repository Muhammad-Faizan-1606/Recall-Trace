"""Factory Suite step 6: alerts and the management dashboard."""

import uuid

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import login_required
from sqlalchemy import func, select

from app.blueprints.factory import context
from app.clock import local_today
from app.extensions import db
from app.forms import ActionForm
from app.models import Membership, User, now
from app.models.factory import (
    DyeBatch,
    FactoryAlert,
    Machine,
    OutputLog,
    ProductionOrder,
    WorkCenter,
)
from app.policies import allowed, require
from app.services import alerts, dashboard, factorymap, jobroles, value
from app.services.business import DomainError, scoped
from app.services.jobroles import ALERT_ACTORS, require_any, require_costs

bp = Blueprint("insights", __name__, url_prefix="/companies/<uuid:company_id>/factory")

SEVERITY_ORDER = {"critical": 0, "warning": 1, "info": 2}


@bp.app_template_global("factory_alert_count")
def factory_alert_count(company_id):
    """Unresolved alerts for the sidebar badge (one indexed count)."""
    if not allowed(company_id, "factory.read"):
        return 0
    return db.session.scalar(
        select(func.count(FactoryAlert.id)).where(
            FactoryAlert.organization_id == company_id, FactoryAlert.status != "resolved"
        )
    )


def names(company_id, model, ids, attribute):
    ids = {value for value in ids if value}
    if not ids:
        return {}
    return {
        row.id: getattr(row, attribute)
        for row in db.session.scalars(
            select(model).where(model.organization_id == company_id, model.id.in_(ids))
        )
    }


def members(company_id):
    return db.session.execute(
        select(Membership.id, User.display_name)
        .join(User, User.id == Membership.user_id)
        .where(
            Membership.organization_id == company_id,
            Membership.status == "active",
            Membership.archived_at.is_(None),
        )
        .order_by(User.display_name)
    ).all()


@bp.get("/alerts")
@login_required
def listing(company_id):
    ctx = context(company_id, area="dashboard")
    show = request.args.get("show", "open")
    if show not in ("open", "resolved"):
        abort(404)
    query = select(FactoryAlert).where(FactoryAlert.organization_id == company_id)
    line = None
    if request.args.get("line"):  # one line's alerts, from the home page of who works there
        line = scoped(WorkCenter, company_id, request.args["line"])
        query = query.where(FactoryAlert.work_center_id == line.id)
    about = request.args.get("about")
    if about:
        if about not in alerts.ABOUT:
            abort(404)
        query = query.where(FactoryAlert.kind.in_(alerts.ABOUT[about]))
    if show == "open":
        rows = db.session.scalars(query.where(FactoryAlert.status != "resolved")).all()
        rows.sort(
            key=lambda a: (
                SEVERITY_ORDER[a.severity],
                a.cleared_at is not None,
                -a.first_seen_at.timestamp(),
            )
        )
    else:
        rows = db.session.scalars(
            query.where(FactoryAlert.status == "resolved")
            .order_by(FactoryAlert.resolved_at.desc())
            .limit(100)
        ).all()
    people = dict(members(company_id))
    last_check = db.session.scalar(
        select(func.max(FactoryAlert.last_seen_at)).where(
            FactoryAlert.organization_id == company_id
        )
    )
    return render_template(
        "factory/alerts.html",
        rows=rows,
        line=line,
        about=about,
        show=show,
        counts=alerts.open_counts(company_id),
        lines=names(company_id, WorkCenter, [a.work_center_id for a in rows], "code"),
        machines=names(company_id, Machine, [a.machine_id for a in rows], "asset_tag"),
        orders=names(
            company_id, ProductionOrder, [a.production_order_id for a in rows], "reference"
        ),
        batches=names(company_id, DyeBatch, [a.dye_batch_id for a in rows], "batch_number"),
        people=people,
        member_choices=list(people.items()),
        can_record=any(allowed(company_id, code) for code in ALERT_ACTORS),
        last_check=last_check,
        age=alerts.age_text,
        moment=now(),
        action_form=ActionForm(version="0"),
        **ctx,
    )


@bp.post("/alerts/check")
@login_required
def check(company_id):
    context(company_id, area="dashboard")
    if not ActionForm().validate_on_submit():
        abort(400)
    try:
        raised, cleared, active = alerts.scan(company_id)
    except DomainError as exc:
        flash(str(exc), "danger")
    else:
        flash(
            f"Checks run: {active} condition{'s' if active != 1 else ''} found, {raised} new, "
            f"{cleared} cleared since the last check.",
            "success",
        )
    return redirect(url_for("insights.listing", company_id=company_id), 303)


@bp.post("/alerts/<uuid:alert_id>/<any(acknowledge, resolve):action>")
@login_required
def act(company_id, alert_id, action):
    context(company_id, area="dashboard")
    require_any(company_id, *ALERT_ACTORS)
    form = ActionForm()
    if not form.validate_on_submit():
        abort(400)
    try:
        if action == "acknowledge":
            alerts.acknowledge(
                company_id, alert_id, int(form.version.data), request.form.get("owner_id") or None
            )
            message = "Alert acknowledged."
        else:
            alerts.resolve(company_id, alert_id, int(form.version.data), request.form.get("note"))
            message = "Alert resolved."
    except DomainError as exc:
        flash(str(exc), "danger")
    else:
        flash(message, "success")
    return redirect(url_for("insights.listing", company_id=company_id), 303)


@bp.get("/dashboard")
@login_required
def board(company_id):
    ctx = context(company_id, area="dashboard")
    today = local_today()
    latest = db.session.scalar(
        select(func.max(OutputLog.day)).where(
            OutputLog.organization_id == company_id, OutputLog.day <= today
        )
    )
    figures = dashboard.build(company_id, today, latest or today)
    open_alerts = db.session.scalars(
        select(FactoryAlert).where(
            FactoryAlert.organization_id == company_id, FactoryAlert.status != "resolved"
        )
    ).all()
    open_alerts.sort(key=lambda a: (SEVERITY_ORDER[a.severity], -a.first_seen_at.timestamp()))
    return render_template(
        "factory/dashboard.html",
        b=figures,
        today=today,
        latest=latest,
        alerts=open_alerts[:6],
        counts=alerts.open_counts(company_id),
        **ctx,
    )


# ---------- The live factory map ----------


@bp.get("/costs")
@login_required
def costs(company_id):
    """How the rupee figure on Today is worked out, and the rates behind it."""
    jobroles.require_costs(company_id)
    ctx = context(company_id, area="dashboard")
    found = value.brief(company_id)
    return render_template(
        "factory/costs.html",
        b=found,
        reasons=value.top_reasons(company_id, found.period) if found.period else [],
        lines=value.top_lines(company_id, found.period) if found.period else [],
        rate_fields=value.RATES,
        rupees=value.rupees,
        action_form=ActionForm(version="0"),
        **ctx,
    )


@bp.post("/costs")
@login_required
def save_costs(company_id):
    jobroles.require_costs(company_id)
    context(company_id, area="dashboard")
    if not ActionForm().validate_on_submit():
        abort(400)
    if request.form.get("reset"):
        value.reset_rates(company_id)
        flash("Back to the starting rates.", "success")
    else:
        try:
            value.save_rates(company_id, request.form)
            flash("Your rates are used until you sign out.", "success")
        except DomainError as exc:
            flash(str(exc), "danger")
    return redirect(url_for("insights.costs", company_id=company_id), 303)


@bp.get("/map")
@login_required
def map(company_id):  # noqa: A001 - the page is the factory map
    ctx = context(company_id, area="dashboard")
    stations, flows, latest = factorymap.build(company_id)
    links = {
        key: url_for("insights.station", company_id=company_id, key=key)
        for key, _, departments in factorymap.STATIONS
        if departments
    }
    sites = factorymap.sites_with_lines(company_id)
    return render_template(
        "factory/map.html",
        sites=sites,
        can_move=allowed(company_id, "factory.record"),
        stations=stations,
        flows={f.source: f for f in flows},
        links=links,
        latest=latest,
        **ctx,
    )


def problem_href(company_id, station, kind):
    """Where a problem in this building is put right, among the screens this person has."""
    if kind == "machine_down" and jobroles.sees(company_id, "maintenance"):
        return url_for("maintenance.overview", company_id=company_id)
    if station == "shipped" and jobroles.sees(company_id, "planning"):
        return url_for("planning.board", company_id=company_id)
    if station == "sewing" and jobroles.sees(company_id, "floor"):
        return url_for("shopfloor.floor", company_id=company_id)
    return url_for("insights.listing", company_id=company_id)


@bp.get("/map.json")
@login_required
def map_data(company_id):
    context(company_id, area="dashboard")
    stations, flows, _ = factorymap.build(company_id)
    data = factorymap.as_json(stations, flows)
    data["problems"] = {
        key: {"text": text, "tone": tone, "href": problem_href(company_id, key, kind)}
        for key, (text, tone, kind) in factorymap.problems(company_id).items()
    }
    response = jsonify(data)
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/pulse.json")
@login_required
def pulse(company_id):
    """What was recorded last, asked often by the open Today page (static/today.js).

    `seen` is the entry the page already knows; nothing more is read until there is a new one.
    """
    require_costs(company_id)
    last = value.last_recorded(company_id)
    data = {"key": str(last.row.id) if last else ""}
    if last and data["key"] != request.args.get("seen"):
        brief = value.brief(company_id)
        data |= {
            "text": last.text,
            "href": "",
            "link": "",
            "figures": {
                "on_time": brief.on_time,
                "orders": brief.orders,
                "total": float(brief.period.total) if brief.period else 0,
                "total_text": value.rupees(brief.period.total) if brief.period else "—",
                "efficiency": round(brief.period.efficiency)
                if brief.period and brief.period.efficiency is not None
                else None,
            },
        }
        if last.trouble and last.order_id and jobroles.sees(company_id, "lines"):
            data["href"] = url_for("shopfloor.follow", company_id=company_id, order=last.order_id)
            data["link"] = "Follow this order's yarn"
    response = jsonify(data)
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/map/<key>")
@login_required
def station(company_id, key):
    ctx = context(company_id, area="dashboard")
    found = next((s for s in factorymap.STATIONS if s[0] == key and s[2]), None)
    if found is None:
        abort(404)
    _, title, departments = found
    centers = factorymap.department_machines(company_id, departments)
    counts = {"active": 0, "idle": 0, "maintenance": 0, "decommissioned": 0}
    for _, machines in centers:
        for machine, _ in machines:
            counts[machine.status] = counts.get(machine.status, 0) + 1
    return render_template(
        "factory/station.html",
        title=title,
        key=key,
        centers=centers,
        counts=counts,
        **ctx,
    )


@bp.get("/map/floor.json")
@login_required
def floor_data(company_id):
    context(company_id, area="dashboard")
    try:
        site_id = uuid.UUID(request.args.get("site", ""))
    except ValueError:
        abort(404)
    data = factorymap.floor(company_id, site_id)
    data["can_move"] = allowed(company_id, "factory.record")
    # Where a tap on a line leads: the recording screen for people who record, else its day.
    records = allowed(company_id, "factory.record")
    if jobroles.sees(company_id, "floor"):
        for line in data["lines"]:
            line["href"] = url_for(
                "record.line" if records else "shopfloor.line_day",
                company_id=company_id,
                line_id=line["id"],
            )
    response = jsonify(data)
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.post("/map/bundles/<uuid:bundle_id>")
@login_required
def move_bundle(company_id, bundle_id):
    """Drag-and-drop on the map: issue, transfer or finish a bundle (same rules as the forms)."""
    from app.services import shopfloor

    context(company_id, area="floor")
    require(company_id, "factory.record")
    payload = request.get_json(silent=True) or {}
    step = payload.get("step")
    if step not in ("issue", "transfer", "sewn"):
        return jsonify(error="Unknown operation."), 400
    try:
        version = int(payload.get("version"))
    except (TypeError, ValueError):
        return jsonify(error="Reload the map and try again."), 400
    try:
        bundle = shopfloor.bundle_step(company_id, bundle_id, step, version, payload.get("line_id"))
    except DomainError as exc:
        return jsonify(error=str(exc)), 409
    alerts.scan_quietly(company_id)
    words = {"issue": "issued to the line", "transfer": "moved to the line", "sewn": "marked sewn"}
    return jsonify(ok=True, message=f"Bundle {bundle.bundle_number} {words[step]}.")
