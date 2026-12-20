from flask import Blueprint, flash, redirect, render_template, session, url_for
from flask_login import login_required, logout_user
from flask_wtf import FlaskForm

from app.services import sessions

bp = Blueprint("sessions", __name__, url_prefix="/account/sessions")


@bp.get("")
@login_required
def listing():
    views = sessions.overview()
    return render_template(
        "sessions.html",
        live=[v for v in views if v.live],
        ended=[v for v in views if not v.live],
        form=FlaskForm(),
    )


@bp.post("/revoke-others")
@login_required
def revoke_others():
    if not FlaskForm().validate_on_submit():
        return "", 400
    count = sessions.revoke_others()
    flash(
        f"Signed out {count} other session{'s' if count != 1 else ''}."
        if count
        else "No other sessions were signed in.",
        "success",
    )
    return redirect(url_for("sessions.listing"), code=303)


@bp.post("/<uuid:session_id>/revoke")
@login_required
def revoke(session_id):
    if not FlaskForm().validate_on_submit():
        return "", 400
    if sessions.revoke(session_id):
        logout_user()
        session.clear()
        flash("This session has been signed out.", "success")
        return redirect(url_for("auth.login"), code=303)
    flash("Session revoked.", "success")
    return redirect(url_for("sessions.listing"), code=303)
