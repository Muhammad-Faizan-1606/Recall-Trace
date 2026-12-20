# ruff: noqa: F811
"""Planning rules (MCM gap G14): dispatch buffer and client-dedicated sewing lines.

Uses the tiny factory from test_planning: two sewing lines L1 and L2.
"""

import pytest
from conftest import csrf, login
from sqlalchemy import select
from test_clients import new_client
from test_factory import grant
from test_planning import MONDAY, factory, order_values  # noqa: F401  (fixture)
from werkzeug.datastructures import MultiDict

from app.extensions import db
from app.models.factory import CapacityBooking, LineClient, PlanningRules
from app.services import adherence, optimizer, planning, planning_rules
from app.services.business import DomainError


def form(buffer=2, client_lines=False, version="", lines=None):
    values = MultiDict({"dispatch_buffer_days": str(buffer), "rules_version": str(version)})
    if client_lines:
        values["client_lines"] = "on"
    for line_id, partners in (lines or {}).items():
        for partner_id in partners:
            values.add(f"line-{line_id}", str(partner_id))
    return values


def client_style(factory, code="NPA"):
    partner = new_client(factory.company_id, code=code, name=f"{code} (test)")
    factory.style.buyer_id = partner.id
    db.session.commit()
    return partner


def sewing_lines_used(company_id, order_id):
    return set(
        db.session.scalars(
            select(CapacityBooking.work_center_id).where(
                CapacityBooking.organization_id == company_id,
                CapacityBooking.production_order_id == order_id,
                CapacityBooking.stage == "sewing",
            )
        )
    )


def test_defaults_apply_until_the_first_save(factory):
    rules = planning_rules.current(factory.company_id)
    assert (rules.dispatch_buffer_days, rules.client_lines, rules.version) == (2, False, None)
    assert db.session.scalar(select(PlanningRules)) is None


def test_dispatch_buffer_changes_delay_risk(factory):
    company_id = factory.company_id
    order = planning.save_order(company_id, order_values(factory, days=30), today=MONDAY)
    before = adherence.risks(company_id, [order], today=MONDAY)[order.id]
    saved = planning_rules.save(company_id, form(buffer=9), today=MONDAY)
    assert saved.dispatch_buffer_days == 9 and saved.version == 1
    after = adherence.risks(company_id, [order], today=MONDAY)[order.id]
    assert after.score == before.score - 7
    assert after.buffer == 9 and "9" in after.explanation


def test_client_lines_restrict_where_an_order_sews(factory):
    company_id = factory.company_id
    client_style(factory)
    other = new_client(company_id, code="OTH", name="Other (test)")
    l1, l2 = factory.centers["L1"].id, factory.centers["L2"].id
    planning_rules.save(company_id, form(client_lines=True, lines={l1: [other.id]}), today=MONDAY)
    order = planning.save_order(company_id, order_values(factory, days=30), today=MONDAY)
    assert order.status == "planned"
    assert sewing_lines_used(company_id, order.id) == {l2}


def test_rule_off_keeps_assignments_but_ignores_them(factory):
    company_id = factory.company_id
    client_style(factory)
    other = new_client(company_id, code="OTH", name="Other (test)")
    l1 = factory.centers["L1"].id
    planning_rules.save(company_id, form(lines={l1: [other.id]}), today=MONDAY)
    assert db.session.scalar(select(LineClient)).work_center_id == l1
    order = planning.save_order(company_id, order_values(factory, days=30), today=MONDAY)
    assert l1 in sewing_lines_used(company_id, order.id)


def test_every_line_kept_for_others_leaves_the_order_unplanned(factory):
    company_id = factory.company_id
    client_style(factory)
    other = new_client(company_id, code="OTH", name="Other (test)")
    l1, l2 = factory.centers["L1"].id, factory.centers["L2"].id
    planning_rules.save(
        company_id,
        form(client_lines=True, lines={l1: [other.id], l2: [other.id]}),
        today=MONDAY,
    )
    order = planning.save_order(company_id, order_values(factory, days=30), today=MONDAY)
    assert order.status == "draft" and order.planned_finish_on is None
    plans = planning.replan(company_id, MONDAY)
    assert any("kept for other clients" in p for p in plans[order.id].problems)


def test_a_line_kept_for_its_own_client_is_used(factory):
    company_id = factory.company_id
    ours = client_style(factory)
    l1, l2 = factory.centers["L1"].id, factory.centers["L2"].id
    planning_rules.save(
        company_id, form(client_lines=True, lines={l1: [ours.id], l2: [ours.id]}), today=MONDAY
    )
    order = planning.save_order(company_id, order_values(factory, days=30), today=MONDAY)
    assert order.status == "planned"
    assert sewing_lines_used(company_id, order.id) <= {l1, l2}


def test_saving_validates_and_refuses_stale_versions(factory):
    company_id = factory.company_id
    ours = client_style(factory)
    l1 = factory.centers["L1"].id
    with pytest.raises(DomainError, match="Dispatch buffer"):
        planning_rules.save(company_id, form(buffer=31), today=MONDAY)
    with pytest.raises(DomainError, match="Dispatch buffer"):
        planning_rules.save(company_id, form(buffer="x"), today=MONDAY)
    with pytest.raises(DomainError, match="active sewing lines"):
        planning_rules.save(company_id, form(lines={factory.site_a.id: [ours.id]}), today=MONDAY)
    with pytest.raises(DomainError, match="Choose clients"):
        planning_rules.save(company_id, form(lines={l1: [factory.site_a.id]}), today=MONDAY)
    with pytest.raises(DomainError, match="Choose clients"):
        planning_rules.save(company_id, form(lines={l1: ["not-a-uuid"]}), today=MONDAY)
    planning_rules.save(company_id, form(buffer=3), today=MONDAY)
    with pytest.raises(DomainError, match="changed the planning rules"):
        planning_rules.save(company_id, form(buffer=4), today=MONDAY)
    with pytest.raises(DomainError, match="changed the planning rules"):
        planning_rules.save(company_id, form(buffer=4, version=7), today=MONDAY)
    assert planning_rules.save(company_id, form(buffer=4, version=1), today=MONDAY).version == 2


def test_rules_change_makes_optimizer_scenarios_stale(factory):
    company_id = factory.company_id
    ours = client_style(factory)
    before = optimizer.fingerprint(company_id)
    planning_rules.save(
        company_id,
        form(client_lines=True, lines={factory.centers["L1"].id: [ours.id]}),
        today=MONDAY,
    )
    assert optimizer.fingerprint(company_id) != before


def test_rules_page_over_http(factory, client):
    company_id = factory.company_id
    ours = client_style(factory)
    l1 = factory.centers["L1"].id
    login(client)
    page = client.get(f"/companies/{company_id}/factory/rules")
    assert page.status_code == 200
    assert "Dispatch buffer" in page.text and f'name="line-{l1}"' in page.text
    response = client.post(
        f"/companies/{company_id}/factory/rules",
        data={
            "csrf_token": csrf(page),
            "version": "1",
            "rules_version": "",
            "dispatch_buffer_days": "5",
            "client_lines": "on",
            f"line-{l1}": str(ours.id),
        },
    )
    assert response.status_code == 303
    rules = planning_rules.current(company_id)
    assert (rules.dispatch_buffer_days, rules.client_lines) == (5, True)
    assert planning_rules.line_clients(company_id) == {l1: frozenset({ours.id})}


def test_rules_need_the_plan_permission(factory, client):
    company_id = factory.company_id
    grant(company_id, codes=("factory.read", "factory.read_all"), role_code="auditor")
    login(client, "auditor@aurora.test")
    page = client.get(f"/companies/{company_id}/factory/rules")
    assert page.status_code == 200 and "Save and re-plan" not in page.text
    response = client.post(
        f"/companies/{company_id}/factory/rules",
        data={"csrf_token": csrf(page), "version": "1", "dispatch_buffer_days": "5"},
    )
    assert response.status_code == 403
    assert db.session.scalar(select(PlanningRules)) is None
