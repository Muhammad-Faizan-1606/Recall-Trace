"""The language switch: English or Urdu, kept on this device (see app/urdu.py)."""

from flask import Blueprint, abort, current_app, redirect, request, url_for

from app.urdu import COOKIE, LANGUAGES

bp = Blueprint("language", __name__)
YEAR = 365 * 24 * 60 * 60


def _here(path):
    """Only a path on this site; anything else goes to the start page."""
    if path.startswith("/") and not path.startswith("//") and "\\" not in path:
        return path
    return url_for("catalog.companies")


@bp.post("/language")
def choose():
    language = request.form.get("language")
    if language not in LANGUAGES:
        abort(400)
    response = redirect(_here(request.form.get("next", "")), 303)
    response.set_cookie(
        COOKIE,
        language,
        max_age=YEAR,
        secure=current_app.config["SESSION_COOKIE_SECURE"],
        httponly=True,
        samesite="Lax",
    )
    return response
