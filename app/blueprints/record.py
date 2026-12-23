"""Phone screens for recording at the sewing line: one question on each, in English or Urdu.

They post to the same routes as the line page (blueprints/shopfloor.py), so every rule,
permission and correction history is shared. The line a person used last is remembered for
their signed-in session, so the home tiles open straight on the question.
"""

from flask import Blueprint, abort, redirect, render_template, request, session, url_for
from flask_login import login_required
from sqlalchemy import select

from app import urdu
from app.blueprints.shopfloor import floor_context, line_now
from app.clock import local_today
from app.extensions import db
from app.models.factory import DEFECT_CODES, DowntimeReason, WorkCenter
from app.models.master import Site
from app.services import balancing, linequality, shopfloor
from app.services.business import scoped

bp = Blueprint("record", __name__, url_prefix="/companies/<uuid:company_id>/factory/record")
SCREENS = ("hour", "stop", "check")


def _context(company_id, what=None):
    urdu.offer()
    ctx = floor_context(company_id)
    allowed = {
        "hour": ctx["can_record"],
        "stop": ctx["can_record"],
        "check": ctx["can_check"],
    }
    if not any(allowed.values()) or (what and not allowed[what]):
        abort(403)
    return ctx


def last_line(company_id):
    """The sewing line this person recorded at last in this sign-in, if any."""
    line_id = (session.get("record_line") or {}).get(str(company_id))
    if not line_id:
        return None
    return db.session.scalar(
        select(WorkCenter).where(
            WorkCenter.organization_id == company_id,
            WorkCenter.id == line_id,
            WorkCenter.archived_at.is_(None),
        )
    )


def _remember(company_id, line):
    lines = dict(session.get("record_line") or {})
    lines[str(company_id)] = str(line.id)
    session["record_line"] = lines


@bp.get("")
@login_required
def lines(company_id):
    what = request.args.get("what")
    what = what if what in SCREENS else None
    ctx = _context(company_id, what)
    all_lines = balancing.sewing_lines(company_id)
    last = (session.get("record_line") or {}).get(str(company_id))
    if last in {str(line.id) for line in all_lines} and not request.args.get("choose"):
        if what:
            return redirect(
                url_for("record.screen", company_id=company_id, line_id=last, what=what)
            )
        return redirect(url_for("record.line", company_id=company_id, line_id=last))
    sites = {
        s.id: s for s in db.session.scalars(select(Site).where(Site.organization_id == company_id))
    }
    figures = shopfloor.floor(company_id, local_today(), [line.id for line in all_lines])
    grouped = {}
    for line in all_lines:
        grouped.setdefault(line.site_id, []).append((line, len(figures[line.id].hours)))
    return render_template(
        "record/lines.html",
        groups=[(sites.get(site_id), rows) for site_id, rows in grouped.items()],
        what=what,
        **ctx,
    )


def _line(company_id, line_id):
    line = scoped(WorkCenter, company_id, line_id)
    if line.department != "sewing" or line.archived_at is not None:
        abort(404)
    _remember(company_id, line)
    return line


@bp.get("/<uuid:line_id>")
@login_required
def line(company_id, line_id):
    ctx = _context(company_id)
    found = _line(company_id, line_id)
    now = line_now(company_id, found, local_today())
    per_hour = now["per_hour"]
    hours = [
        (row.hour, row.good_pieces, bool(per_hour and row.good_pieces < per_hour * row.minutes / 60 * 9 / 10))
        for _, row, _ in now["figures"].hours
    ]  # fmt: skip
    return render_template("record/line.html", line=found, now=now, hours=hours, **ctx)


@bp.get("/<uuid:line_id>/<any(hour, stop, check):what>")
@login_required
def screen(company_id, line_id, what):
    ctx = _context(company_id, what)
    found = _line(company_id, line_id)
    today = local_today()
    now = line_now(company_id, found, today)
    reasons = []
    if what == "stop":
        reasons = db.session.scalars(
            select(DowntimeReason)
            .where(
                DowntimeReason.organization_id == company_id, DowntimeReason.archived_at.is_(None)
            )
            .order_by(DowntimeReason.created_at, DowntimeReason.code)
        ).all()
    return render_template(
        f"record/{what}.html",
        line=found,
        now=now,
        today=today,
        # A stop or a check belongs to the hour being worked, or the last one recorded.
        hour=now["last"].hour if now["last"] else 1,
        reasons=reasons,
        reason_names=urdu.reason_names(reasons),
        defects=[
            (
                code,
                urdu.tr(code) if urdu.language() == "ur" else code.replace("_", " ").capitalize(),
            )
            for code in DEFECT_CODES
        ],
        most_defects=linequality.MAX_DEFECT_ROWS,
        **ctx,
    )
