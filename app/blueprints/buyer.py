"""Buyer shipment schedules: per-client view, CSV, print, and revocable share links."""

from datetime import date

from flask import (
    Blueprint,
    abort,
    flash,
    make_response,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import login_required

from app.clock import local_today
from app.blueprints.factory import context
from app.blueprints.planner import csv_response
from app.extensions import limiter
from app.forms import ActionForm
from app.models import now
from app.policies import require
from app.services import buyer, clients
from app.services.business import DomainError
from app.services.jobroles import permission_codes

bp = Blueprint("buyer", __name__, url_prefix="/companies/<uuid:company_id>/factory")
shared_bp = Blueprint("shared", __name__)


@bp.get("/buyer-schedule")
@login_required
def index(company_id):
    ctx = context(company_id, area="planning")
    rows = []
    for badge in sorted(clients.badges(company_id).values(), key=lambda b: b.name):
        lines = buyer.schedule(company_id, badge.partner_id)
        counts = {}
        for line in lines:
            counts[line.status] = counts.get(line.status, 0) + 1
        rows.append((badge, len(lines), counts))
    return render_template("planner/buyer_index.html", rows=rows, names=buyer.STATUS_NAMES, **ctx)


def _client(company_id, partner_id):
    try:
        return buyer.client(company_id, partner_id)
    except DomainError:
        abort(404)


@bp.get("/buyer-schedule/<uuid:partner_id>")
@login_required
def schedule(company_id, partner_id):
    ctx = context(company_id, area="planning")
    partner = _client(company_id, partner_id)
    can_share = "factory.plan" in permission_codes(company_id)
    return render_template(
        "planner/buyer_schedule.html",
        partner=partner,
        badge=clients.badges(company_id).get(partner.id),
        lines=buyer.schedule(company_id, partner.id),
        links=buyer.links(company_id, partner.id) if can_share else [],
        can_share=can_share,
        new_token=None,
        max_days=buyer.MAX_DAYS,
        today=local_today(),
        now_utc=now(),
        print_view=request.args.get("print") == "1",
        action_form=ActionForm(version="1"),
        **ctx,
    )


@bp.get("/buyer-schedule/<uuid:partner_id>.csv")
@login_required
def schedule_csv(company_id, partner_id):
    context(company_id, area="planning")
    partner = _client(company_id, partner_id)
    return csv_response(
        f"schedule-{partner.code}.csv",
        buyer.CSV_HEADER,
        buyer.csv_rows(buyer.schedule(company_id, partner.id)),
    )


@bp.post("/buyer-schedule/<uuid:partner_id>/links")
@login_required
@limiter.limit("20 per hour", methods=["POST"])
def link_create(company_id, partner_id):
    ctx = context(company_id, area="planning")
    require(company_id, "factory.plan")
    if not ActionForm().validate_on_submit():
        abort(400)
    partner = _client(company_id, partner_id)
    try:
        row, token = buyer.create_link(company_id, partner.id, request.form)
    except DomainError as exc:
        flash(str(exc), "danger")
        return redirect(url_for(".schedule", company_id=company_id, partner_id=partner.id), 303)
    # The token is shown on this response only; it is never stored or shown again.
    return render_template(
        "planner/buyer_schedule.html",
        partner=partner,
        badge=clients.badges(company_id).get(partner.id),
        lines=buyer.schedule(company_id, partner.id),
        links=buyer.links(company_id, partner.id),
        can_share=True,
        new_token=url_for("shared.schedule", t=token, _external=True),
        new_link=row,
        max_days=buyer.MAX_DAYS,
        today=local_today(),
        now_utc=now(),
        print_view=False,
        action_form=ActionForm(version="1"),
        **ctx,
    )


@bp.post("/buyer-schedule/<uuid:partner_id>/links/<uuid:link_id>/revoke")
@login_required
def link_revoke(company_id, partner_id, link_id):
    context(company_id, area="planning")
    require(company_id, "factory.plan")
    form = ActionForm()
    if not form.validate_on_submit():
        abort(400)
    try:
        row = buyer.revoke_link(company_id, link_id, int(form.version.data), partner_id)
    except (DomainError, ValueError) as exc:
        flash(str(exc) if isinstance(exc, DomainError) else "Reload and try again.", "danger")
    else:
        flash(f"Link “{row.label}” revoked; it no longer opens.", "success")
    return redirect(url_for(".schedule", company_id=company_id, partner_id=partner_id), 303)


# ---------- Public: a shared schedule opened with a token ----------


def _private(response):
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["Cache-Control"] = "no-store"
    return response


@shared_bp.get("/shared/schedule", endpoint="schedule")
@limiter.limit("60 per minute")
def shared_schedule():
    """The token is in the query string so server access logs (path only) never record it."""
    token = request.args.get("t", "")
    row = buyer.open_link(token)
    if row is None:
        return _private(make_response(render_template("planner/shared_missing.html"), 404))
    partner, lines = buyer.shared_schedule(row)
    if request.args.get("format") == "csv":
        return _private(
            csv_response(f"schedule-{partner.code}.csv", buyer.CSV_HEADER, buyer.csv_rows(lines))
        )
    return _private(
        make_response(
            render_template(
                "planner/shared_schedule.html",
                partner=partner,
                lines=lines,
                link=row,
                token=token,
                today=local_today(),
            )
        )
    )
