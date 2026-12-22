"""Branded error pages: right status, no leaked detail, headers kept, JSON clients untouched."""

from conftest import csrf, login


def test_not_found_is_a_branded_page(client, records):
    response = client.get("/no-such-page", headers={"Accept": "text/html"})
    assert response.status_code == 404
    assert "This page is off the trail" in response.text and "Sign in" in response.text
    login(client)
    other = records["companies"]["beacon"]
    response = client.get(f"/companies/{other}/access", headers={"Accept": "text/html"})
    assert response.status_code == 404  # another company reads exactly like a missing page
    assert "Your companies" in response.text and "Beacon" not in response.text


def test_method_not_allowed_keeps_the_allow_header(client, records):
    login(client)
    response = client.get("/account/sessions/revoke-others", headers={"Accept": "text/html"})
    assert response.status_code == 405
    assert "POST" in response.headers["Allow"]
    assert "That action needs its form" in response.text


def test_json_clients_get_the_plain_error(client, records):
    response = client.get("/no-such-page", headers={"Accept": "application/json"})
    assert response.status_code == 404
    assert "off the trail" not in response.text


def test_error_pages_keep_the_security_headers(client, records):
    response = client.get("/no-such-page", headers={"Accept": "text/html"})
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
    assert response.headers["Cache-Control"] == "no-store"


def test_a_step_that_needs_the_authenticator_says_so(client, app, owner, records, monkeypatch):
    login(client, owner)
    path = f"/companies/{records['companies']['aurora']}/access/roles/new"
    page = client.get(path)
    monkeypatch.setitem(app.config, "APP_ENV", "production")
    response = client.post(
        path,
        data={
            "csrf_token": csrf(page),
            "version": "0",
            "code": "restricted",
            "name": "Restricted",
            "permissions": ["catalog.read"],
        },
        headers={"Accept": "text/html"},
    )
    assert response.status_code == 403
    assert "Confirm it is you first" in response.text
    assert "Set up authenticator" in response.text and "/security/enroll" in response.text
