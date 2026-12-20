"""The personal account pages: account summary, sessions and the readable audit history."""

from conftest import csrf, login, post_form, root
from sqlalchemy import select
from test_factory import grant

from app.extensions import db
from app.models import AuthSession, Membership, User
from app.models.security import AuditEvent


def test_account_page_shows_only_my_companies_and_roles(client, records):
    login(client)
    page = client.get("/security")
    assert page.status_code == 200
    assert "Your account" in page.text and "catalog-editor@aurora.test" in page.text
    assert "Aurora Lamps" in page.text and "Beacon Components" not in page.text
    assert "Sign-in protection" in page.text and "No other sessions are signed in." in page.text


def test_sign_out_everywhere_else_keeps_this_session(client, app, records):
    login(client)
    other = app.test_client()
    login(other)
    third = app.test_client()
    login(third)
    page = client.get("/account/sessions")
    assert page.text.count("Another browser or device") == 2
    response = client.post("/account/sessions/revoke-others", data={"csrf_token": csrf(page)})
    assert response.status_code == 303
    assert other.get(root(records)).status_code == 302
    assert third.get(root(records)).status_code == 302
    assert client.get(root(records)).status_code == 200
    live = db.session.scalars(select(AuthSession).where(AuthSession.revoked_at.is_(None))).all()
    assert len(live) == 1
    page = client.get("/account/sessions")
    assert "Ended sessions" in page.text and "Signed out" in page.text


def test_sign_out_others_needs_csrf_and_post(client, records):
    login(client)
    assert client.get("/account/sessions/revoke-others").status_code == 405
    assert client.post("/account/sessions/revoke-others").status_code == 400


def test_sign_out_others_never_touches_another_user(client, app, records):
    login(client)
    stranger = app.test_client()
    login(stranger, "catalog-editor@beacon.test")
    page = client.get("/account/sessions")
    client.post("/account/sessions/revoke-others", data={"csrf_token": csrf(page)})
    assert stranger.get(root(records, company="beacon")).status_code == 200


def test_audit_history_names_people_and_is_scoped(client, records):
    company_id = records["companies"]["aurora"]
    grant(company_id, codes=("audit.read",), role_code="catalog-editor")
    user = db.session.scalar(select(User).where(User.email == "catalog-editor@aurora.test"))
    member = db.session.scalar(
        select(Membership).where(
            Membership.organization_id == company_id, Membership.user_id == user.id
        )
    )
    db.session.add(
        AuditEvent(
            organization_id=company_id,
            action="factory.rules_checked",
            entity_kind="planning_rules",
            actor_id=member.id,
            safe_details={"count": 3},
        )
    )
    db.session.commit()
    login(client)
    page = client.get(f"/companies/{company_id}/audit")
    assert page.status_code == 200
    assert "Rules checked" in page.text and "catalog-editor" in page.text
    assert str(member.id) not in page.text
    assert "Audit history" in client.get(root(records)).text  # the menu now links to it
    beacon = records["companies"]["beacon"]
    assert client.get(f"/companies/{beacon}/audit").status_code == 404


def test_pages_without_their_own_title_name_the_section_and_company(client, records):
    login(client)
    company_id = records["companies"]["aurora"]
    page = client.get(f"/companies/{company_id}/notices")
    assert page.status_code == 200
    assert "<title>Notices · Aurora Lamps</title>" in page.text
    assert "<title>Your account · RecallTrace</title>" in client.get("/security").text


def test_role_editor_groups_permissions_as_labelled_checkboxes(client, owner, records):
    import re

    from test_access import role

    from app.services import access

    login(client, owner)
    company = records["companies"]["aurora"]
    page = client.get(f"/companies/{company}/access/roles/new")
    assert page.status_code == 200
    assert "<select" not in page.text
    boxes = re.findall(r'<input[^>]*name="permissions"[^>]*>', page.text)
    assert boxes and all('type="checkbox"' in box for box in boxes)
    # The field is required as a whole; no single box is (that would demand every box).
    assert not any(" required" in box for box in boxes)
    assert "Records and master data" in page.text and "Maintain master records" in page.text
    # Only permissions the editor holds are offered (this owner holds access and catalog only).
    assert 'value="inventory.receive"' not in page.text
    assert "Back to company access" in page.text
    assert "New role · Aurora Lamps" in page.text
    refused = post_form(
        client,
        f"/companies/{company}/access/roles/new",
        {"code": "empty", "name": "Empty", "version": 0},
    )
    assert refused.status_code == 422 and "Choose at least one permission." in refused.text
    existing = role(records)
    edit = client.get(f"/companies/{company}/access/roles/{existing.id}/edit")
    for code in access.role_permissions(existing):
        assert re.search(rf'checked [^>]*value="{re.escape(code)}"', edit.text), code
