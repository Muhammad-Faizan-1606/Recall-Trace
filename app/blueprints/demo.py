"""The page a presenter uses before a demonstration (services/demo.py). Fictional company only."""

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import login_required
from flask_wtf import FlaskForm

from app.extensions import db, limiter
from app.models import Organization
from app.policies import membership_for, require
from app.services import demo, navigation
from app.services.business import DomainError

bp = Blueprint("demo", __name__, url_prefix="/companies/<uuid:company_id>/demo")


def _company(company_id):
    membership_for(company_id)
    company = db.session.get(Organization, company_id)
    if not demo.is_demo(company):
        abort(404)
    require(company_id, "access.manage")
    if request.method == "POST" and not FlaskForm().validate_on_submit():
        abort(400)
    return company


@bp.app_template_global("is_demo_factory")
def is_demo_factory(company):
    return demo.is_demo(company)


@bp.get("")
@login_required
def page(company_id):
    company = _company(company_id)
    return render_template(
        "demo.html",
        company_id=company_id,
        company=company,
        people=demo.PEOPLE,
        accounts=demo.people_accounts(),
        steps=demo.total_steps(),
        form=FlaskForm(),
    )


@bp.post("/people")
@login_required
@limiter.limit("20 per hour")
def people(company_id):
    _company(company_id)
    try:
        demo.set_people(company_id, request.form.get("password") or "")
    except DomainError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
    else:
        flash("The five people can sign in with that password.", "success")
    return redirect(url_for("demo.page", company_id=company_id), 303)


@bp.post("/build")
@login_required
@limiter.limit("300 per hour")
def build(company_id):
    """One short part of the new copy; the page asks for them in turn (static/demo.js)."""
    _company(company_id)
    step = request.form.get("step", type=int)
    try:
        if step is None:
            demo.begin(company_id)
            return jsonify(next="Buildings and machines")
        return jsonify(next=demo.run_step(company_id, step))
    except DomainError as exc:
        db.session.rollback()
        return jsonify(error=str(exc)), 409


@bp.post("/start-over")
@login_required
def start_over(company_id):
    _company(company_id)
    try:
        company = demo.swap(company_id)
    except DomainError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
        return redirect(url_for("demo.page", company_id=company_id), 303)
    flash("The demo is back to its start.", "success")
    return redirect(navigation.landing(company.id), 303)
