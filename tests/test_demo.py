"""Running a demonstration: live figures on Today, the story's people, and starting over."""

import re
from datetime import date

from conftest import csrf, login
from sqlalchemy import select
from test_balancing import line  # noqa: F401  (fixture: one sewing line with a bulletin)
from test_factory import grant
from test_shopfloor import floor, hour_values, mill  # noqa: F401

from app.extensions import db
from app.models import Membership, Organization, Permission, Role, RolePermission, User
from app.models.factory import FactoryAlert, OutputLog, PlanBaseline, WorkCenter
from app.services import demo, factory_demo, jobroles

PASSWORD = "a-long-demo-password"


def sign_in(client, email, password=PASSWORD):
    token = csrf(client.get("/login"))
    return client.post("/login", data={"csrf_token": token, "email": email, "password": password})


def test_today_hears_what_was_just_recorded(mill, client):  # noqa: F811
    company_id = mill.company_id
    login(client)
    base = f"/companies/{company_id}/factory"
    page = client.get(f"{base}/record/{mill.center.id}/hour")
    before = client.get(f"{base}/pulse.json").json
    values = {
        "csrf_token": csrf(page),
        "version": "0",
        "after": "hour",
        **hour_values(mill.order, day=date.today().isoformat(), good=40, rejects=3),
    }
    client.post(f"{base}/floor/{mill.center.id}/output", data=values)
    after = client.get(f"{base}/pulse.json?seen={before['key']}").json
    assert after["key"] != before["key"] and "40 good, 3 rejected" in after["text"]
    assert after["figures"]["total"] >= 3 * 600  # three garments at the default rate
    assert f"order={mill.order.id}" in after["href"]
    # Nothing new: only the key comes back.
    assert client.get(f"{base}/pulse.json?seen={after['key']}").json == {"key": after["key"]}


def test_a_floor_job_does_not_hear_what_it_costs(mill, client):  # noqa: F811
    grant(mill.company_id, codes=("factory.read", "factory.record"), role_code="auditor")
    login(client, "auditor@aurora.test")
    assert client.get(f"/companies/{mill.company_id}/factory/pulse.json").status_code == 403


def test_the_demo_page_exists_only_in_the_demo_factory(mill, client):  # noqa: F811
    login(client)
    assert client.get(f"/companies/{mill.company_id}/demo").status_code == 404
    token = csrf(client.get(f"/companies/{mill.company_id}/home"))
    for path in ("people", "build", "start-over"):
        answer = client.post(
            f"/companies/{mill.company_id}/demo/{path}",
            data={"csrf_token": token, "password": PASSWORD},
        )
        assert answer.status_code == 404, path


def test_people_and_starting_over(mill, client):  # noqa: F811
    company_id = mill.company_id
    company = db.session.get(Organization, company_id)
    company.slug = factory_demo.SLUG
    db.session.commit()
    held = db.session.scalars(
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(Role, Role.id == RolePermission.role_id)
        .where(Role.organization_id == company_id, Role.code == "catalog-editor")
    ).all()
    needed = {code for *_, codes in jobroles.JOB_ROLES for code in codes} | {"access.manage"}
    grant(company_id, codes=sorted(needed - set(held)))
    login(client)
    base = f"/companies/{company_id}/demo"
    page = client.get(base)
    assert page.status_code == 200 and "Imran Ali" in page.text
    token = {"csrf_token": csrf(page)}
    client.post(f"/companies/{company_id}/team/roles", data=token)
    client.post(f"{base}/people", data={**token, "password": "short"})
    assert not demo.people_accounts()
    client.post(f"{base}/people", data={**token, "password": PASSWORD})
    assert len(demo.people_accounts()) == len(demo.PEOPLE)

    # An unfinished copy cannot replace the factory in use.
    assert client.post(f"{base}/build", data=token).json == {"next": "Buildings and machines"}
    client.post(f"{base}/start-over", data=token)
    assert db.session.get(Organization, company_id).slug == factory_demo.SLUG

    for step in range(demo.total_steps()):
        answer = client.post(f"{base}/build", data={**token, "step": step})
        assert answer.status_code == 200, answer.text
    assert answer.json == {"next": ""}
    done = client.post(f"{base}/start-over", data=token)
    db.session.expire_all()
    fresh = db.session.scalar(select(Organization).where(Organization.slug == factory_demo.SLUG))
    assert fresh.id != company_id and str(fresh.id) in done.headers["Location"]
    # The old factory keeps its records, out of sight.
    old = db.session.get(Organization, company_id)
    assert old.status == "archived" and old.archived_at
    assert db.session.scalar(select(WorkCenter.id).where(WorkCenter.organization_id == company_id))
    assert client.get(f"/companies/{company_id}/home").status_code == 404
    assert db.session.scalar(
        select(PlanBaseline.id).where(PlanBaseline.organization_id == fresh.id)
    )
    assert db.session.scalar(
        select(OutputLog.id).where(
            OutputLog.organization_id == fresh.id, OutputLog.day == date.today()
        )
    )

    # The supervisor signs in straight to a home about their own line.
    client.post("/logout", data={"csrf_token": csrf(client.get(f"/companies/{fresh.id}/home"))})
    landed = sign_in(client, "imran@lahoreknit.test")
    assert landed.headers["Location"].endswith(f"/companies/{fresh.id}/home")
    home = client.get(landed.headers["Location"]).text
    assert "Hello, Imran" in home and "Choose your line" in home and "home-alerts" not in home
    # A sewing line that has a problem now; which lines do depends on the time of day.
    center = db.session.scalar(
        select(WorkCenter)
        .join(FactoryAlert, FactoryAlert.work_center_id == WorkCenter.id)
        .where(
            WorkCenter.organization_id == fresh.id,
            WorkCenter.department == "sewing",
            FactoryAlert.status != "resolved",
        )
        .limit(1)
    )
    client.get(f"/companies/{fresh.id}/factory/record/{center.id}")
    home = client.get(f"/companies/{fresh.id}/home").text
    assert center.name in home and re.search(r"problems? on your line", home)
    client.post("/logout", data={"csrf_token": csrf(client.get(f"/companies/{fresh.id}/home"))})
    # The technician is shown machines only, on the home page and behind its link.
    sign_in(client, "bilal@lahoreknit.test")
    home = client.get(f"/companies/{fresh.id}/home").text
    assert re.search(r"</strong> machine problems?<", home)
    page = client.get(f"/companies/{fresh.id}/factory/alerts?about=machines")
    assert "Alerts about machines" in page.text and "machine down" in page.text
    assert "order late" not in page.text
    assert client.get(f"/companies/{fresh.id}/factory/alerts?about=other").status_code == 404
    # Nobody in the story can manage access or start the demo over.
    assert client.get(f"/companies/{fresh.id}/demo").status_code == 403
    people = {u.id for u in demo.people_accounts().values()}
    assert people <= set(
        db.session.scalars(select(Membership.user_id).where(Membership.organization_id == fresh.id))
    )
    assert db.session.scalar(select(User).where(User.email == "kamran@lahoreknit.test"))
