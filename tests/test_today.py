"""The short menu, the Today screen, the loss estimate and the simpler planning board."""

import re
from datetime import timedelta
from decimal import Decimal

import pytest
from test_balancing import line  # noqa: F401
from test_jobroles import give, roles  # noqa: F401
from test_planning import factory, order_values  # noqa: F401
from test_shopfloor import TODAY, floor, hour_values  # noqa: F401

from app.clock import local_today
from app.extensions import db
from app.models.factory import DowntimeReason, ProductionOrder
from app.services import factorymap, planning, shopfloor, value
from tests.conftest import csrf, login


def main_menu(page):
    """Labels of the main menu links, in order (the hidden palette list is not the menu)."""
    links = re.findall(r'<a class="side-link[^>]*title="([^"]+)"', page.text)
    return links


def test_owner_menu_is_five_places_and_setup(factory, roles, client):  # noqa: F811
    login(client, "owner@aurora.test")
    page = client.get(f"/companies/{factory.company_id}/home")
    assert main_menu(page) == ["Today", "Orders", "Floor", "Machines", "Trace", "Setup"]
    # Nothing was deleted: the palette list still reaches every page.
    listed = page.text.split("data-palette-pages")[1].split("</ul>")[0]
    for name in ("Optimizer", "Changeovers", "Plan vs actual", "Audit history", "Notices"):
        assert name in listed
    for href in re.findall(r'href="([^"]+)"', listed):
        assert client.get(href).status_code == 200, href


@pytest.mark.parametrize(
    ("role", "places", "first"),
    [
        ("factory-supervisor", ["Today", "Floor"], "/home"),
        ("factory-maintenance", ["Today", "Machines"], "/home"),
        ("factory-viewer", ["Today"], "/home"),
        ("factory-planner", ["Today", "Orders", "Floor", "Machines", "Setup"], "/factory/planning"),
    ],
)
def test_each_job_sees_only_its_places(factory, roles, client, role, places, first):  # noqa: F811
    give(factory.company_id, "auditor@aurora.test", role)
    login(client, "auditor@aurora.test")
    page = client.get(f"/companies/{factory.company_id}/home")
    assert main_menu(page) == places
    assert f'href="/companies/{factory.company_id}{first}"' in client.get("/").text


def test_current_place_and_tab_are_marked(factory, client):  # noqa: F811
    login(client)
    page = client.get(f"/companies/{factory.company_id}/factory/risk").text
    assert re.search(r'side-link is-current"[^>]*title="Orders"', page)
    assert '<summary class="is-current">Delay risk</summary>' in page


def test_today_leads_with_late_orders_and_the_live_factory(factory, client):  # noqa: F811
    company_id = factory.company_id
    order = planning.save_order(company_id, order_values(factory, days=90), today=local_today())
    login(client)
    page = client.get(f"/companies/{company_id}/home").text
    assert "Every order is on time" in page and "data-iso-scene" in page
    order = db.session.get(ProductionOrder, order.id)
    order.planned_finish_on = order.ex_factory_on + timedelta(days=2)
    db.session.commit()
    page = client.get(f"/companies/{company_id}/home").text
    assert "1 order needs you today" in page and "will finish 2 days late" in page
    assert f"/companies/{company_id}/factory/planning?fix=1" in page


def test_loss_estimate_adds_up_and_matches_the_dashboard(floor, client):  # noqa: F811
    company_id = floor.company_id
    shopfloor.record_output(company_id, floor.center.id, hour_values(floor.order), today=TODAY)
    login(client)
    base = f"/companies/{company_id}/factory"
    with client.application.test_request_context():
        found = value.periods(
            company_id, [(TODAY - timedelta(days=6), TODAY)], value.rates(company_id)
        )[0]
    day = shopfloor.line_day(company_id, floor.center.id, TODAY)
    assert found.good == day.good and found.rejects == day.rejects
    assert found.efficiency == day.efficiency
    assert found.total == sum(found.costs.values())
    assert found.costs["rejects"] == found.rejects * Decimal(600)
    page = client.get(f"{base}/costs")
    assert page.status_code == 200 and "estimate" in page.text
    changed = client.post(
        f"{base}/costs",
        data={"csrf_token": csrf(page), "version": "0", "labour": "300", "garment": "0",
              "rework": "6"},
    )  # fmt: skip
    assert changed.status_code == 303
    assert "These are your figures" in client.get(f"{base}/costs").text
    client.post(
        f"{base}/costs",
        data={"csrf_token": csrf(page), "version": "0", "labour": "-5", "garment": "x"},
    )
    assert 'value="300"' in client.get(f"{base}/costs").text  # a bad entry changes nothing


@pytest.mark.parametrize("role", ["factory-supervisor", "factory-maintenance", "factory-quality"])
def test_floor_jobs_do_not_see_money(factory, roles, client, role):  # noqa: F811
    give(factory.company_id, "auditor@aurora.test", role)
    login(client, "auditor@aurora.test")
    base = f"/companies/{factory.company_id}"
    assert client.get(f"{base}/factory/costs").status_code == 403
    home = client.get(f"{base}/home").text
    assert "estimate" not in home and "What problems cost" not in home


def test_approved_stops_are_left_out_of_efficiency(floor):  # noqa: F811
    company_id = floor.company_id
    shopfloor.record_output(company_id, floor.center.id, hour_values(floor.order), today=TODAY)
    reason = db.session.query(DowntimeReason).filter_by(organization_id=company_id).first()
    if reason is None:
        reason = DowntimeReason(organization_id=company_id, code="PWR", name="Power cut")
        db.session.add(reason)
    reason.efficiency_rule = "off_standard"
    db.session.commit()
    shopfloor.record_downtime(
        company_id,
        floor.center.id,
        {"day": TODAY, "hour": 1, "reason_id": reason.id, "minutes": 10, "operators_affected": 5},
        today=TODAY,
    )
    rates = value.Rates(Decimal(250), Decimal(600), Decimal(6))
    found = value.periods(company_id, [(TODAY, TODAY)], rates)[0]
    day = shopfloor.line_day(company_id, floor.center.id, TODAY)
    assert day.off_standard == 50 and found.efficiency == day.efficiency


def test_map_pins_say_what_is_wrong_and_where_to_fix_it(factory, client):  # noqa: F811
    company_id = factory.company_id
    order = planning.save_order(company_id, order_values(factory, days=90), today=local_today())
    order = db.session.get(ProductionOrder, order.id)
    order.planned_finish_on = order.ex_factory_on + timedelta(days=1)
    db.session.commit()
    login(client)
    from app.services import alerts

    alerts.scan(company_id)
    assert factorymap.problems(company_id)["shipped"][0] == "1 order will be late"
    data = client.get(f"/companies/{company_id}/factory/map.json").get_json()
    assert data["problems"]["shipped"]["href"].endswith("/factory/planning")


def test_board_has_three_lanes_and_still_offers_five(factory, client):  # noqa: F811
    company_id = factory.company_id
    planning.save_order(
        company_id, order_values(factory, "PO-1", days=30, priority=2), today=local_today()
    )
    login(client)
    base = f"/companies/{company_id}/factory/planning"
    assert re.findall(r'data-holds="([^"]+)"', client.get(base).text) == ["1 2", "3", "4 5"]
    five = client.get(f"{base}?levels=5").text
    assert re.findall(r'data-holds="([^"]+)"', five) == ["1", "2", "3", "4", "5"]


def test_preview_lists_every_other_date_that_moves(factory, client):  # noqa: F811
    company_id = factory.company_id
    first = planning.save_order(
        company_id, order_values(factory, "PO-1", days=60, quantity=20000), today=local_today()
    )
    second = planning.save_order(
        company_id,
        order_values(factory, "PO-2", days=61, quantity=20000, priority=4),
        today=local_today(),
    )
    login(client)
    url = f"/companies/{company_id}/factory/planning/orders/{second.id}/preview.json?priority=1"
    moved = client.get(url).get_json()["moved"]
    db.session.expire_all()
    was = db.session.get(ProductionOrder, first.id).planned_finish_on
    assert [m["reference"] for m in moved] == ["PO-1"]
    assert moved[0]["was"] == was.strftime("%d %b") != moved[0]["now"]


def test_late_orders_lead_the_board_and_floor_orders_stay_out_of_the_lanes(factory, client):  # noqa: F811
    company_id = factory.company_id
    late = planning.save_order(
        company_id, order_values(factory, "PO-LATE", days=60, priority=4), today=local_today()
    )
    running = planning.save_order(
        company_id, order_values(factory, "PO-RUN", days=90, priority=1), today=local_today()
    )
    late = db.session.get(ProductionOrder, late.id)
    late.ex_factory_on = late.planned_finish_on - timedelta(days=1)
    db.session.get(ProductionOrder, running.id).status = "released"
    db.session.commit()
    login(client)
    page = client.get(f"/companies/{company_id}/factory/planning").text
    column, lanes = page.split('class="plan-lane drop-zone"', 1)
    assert "PO-LATE" in column.split("late-lane")[1] and "data-plan-fix" in column
    lanes, floor_part = lanes.split("already on the floor")
    assert "PO-LATE" not in lanes and "PO-RUN" not in lanes and "PO-RUN" in floor_part


def test_fix_suggests_a_move_that_works_and_saves_nothing(factory, client):  # noqa: F811
    company_id = factory.company_id
    first = planning.save_order(
        company_id, order_values(factory, "PO-1", days=400, quantity=20000), today=local_today()
    )
    second = planning.save_order(
        company_id,
        order_values(factory, "PO-2", days=401, quantity=20000, priority=4),
        today=local_today(),
    )
    login(client)
    url = f"/companies/{company_id}/factory/planning/fix.json"
    assert client.get(url).status_code == 404  # nothing is late
    alone = db.session.get(ProductionOrder, first.id).planned_finish_on
    order = db.session.get(ProductionOrder, second.id)
    was, version = order.planned_finish_on, order.version
    assert was > alone
    order.ex_factory_on = was - timedelta(days=1)
    db.session.commit()
    found = client.get(url).get_json()
    assert found["reference"] == "PO-2" and found["was_slack"] == -1
    assert found["slack"] >= 0 and found["newly_late"] == []
    db.session.expire_all()
    order = db.session.get(ProductionOrder, second.id)
    assert (order.planned_finish_on, order.priority) == (was, 4)


def test_today_shows_where_the_money_went(floor, client):  # noqa: F811
    company_id = floor.company_id
    shopfloor.record_output(company_id, floor.center.id, hour_values(floor.order), today=TODAY)
    with client.application.test_request_context():
        period = value.periods(
            company_id, [(TODAY - timedelta(days=6), TODAY)], value.rates(company_id)
        )[0]
    assert sum(period.rejected.values()) == period.rejects
    assert sum(period.repaired.values()) == period.defective
    login(client)
    page = client.get(f"/companies/{company_id}/home").text
    if period.total:
        assert "Where the Rs" in page and "mostly" in page
