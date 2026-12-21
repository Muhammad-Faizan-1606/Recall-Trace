# ruff: noqa: F811
"""Planner features adapted from the MCM comparison (documentation/docs/15_MCM_Comparison.md).

Uses the tiny factory from test_planning: two sewing lines of 10 stations, each able to
sew 4,800 SAM minutes a day, a 5-minute tee, every day a working day.
"""

import re
from datetime import date, timedelta

import pytest
from conftest import csrf, login
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from test_clients import new_client
from test_factory import grant
from test_planning import MONDAY, factory, order_values  # noqa: F401  (fixture)

from app.extensions import db
from app.models.factory import (
    BaselineLine,
    BuyerShareLink,
    CapacityBooking,
    LineAttendance,
    OrderAmendment,
    OrderMilestone,
    ProductionOrder,
)
from app.services import (
    adherence,
    attendance,
    buyer,
    changeover,
    milestones,
    onboarding,
    optimizer,
    order_import,
    planning,
    trends,
)
from app.services.business import DomainError


def sewing_days(company_id, order_id, line=None):
    query = select(CapacityBooking.day).where(
        CapacityBooking.production_order_id == order_id, CapacityBooking.stage == "sewing"
    )
    if line is not None:
        query = query.where(CapacityBooking.work_center_id == line.id)
    return sorted(set(db.session.scalars(query)))


# ---------- Attendance, overtime and frozen weeks ----------


def test_adjustment_factor_is_present_share_times_hours():
    factor, _ = attendance.Adjustment(absent=5, overtime_minutes=0).factor(10, 8)
    assert factor == pytest.approx(0.5)
    factor, _ = attendance.Adjustment(absent=0, overtime_minutes=120).factor(10, 8)
    assert factor == pytest.approx(1.25)


def set_week(factory, absent, overtime):
    for code in ("L1", "L2"):
        attendance.save_week(
            factory.company_id,
            factory.centers[code].id,
            {
                "week_start": MONDAY.isoformat(),
                "absent_operators": absent,
                "overtime_minutes": overtime,
            },
            today=MONDAY,
        )
    db.session.expire_all()


def test_absence_slows_a_line_and_overtime_speeds_it_up(factory):
    company_id = factory.company_id
    # 1,000 tees × 5 SAM = 5,000 minutes on one line of 4,800 a day: two days of sewing.
    order = planning.save_order(company_id, order_values(factory, lines=1), today=MONDAY)
    base = sewing_days(company_id, order.id)
    assert len(base) == 2
    set_week(factory, absent=5, overtime=0)  # half the crew: 2,400 a day → three days
    assert len(sewing_days(company_id, order.id)) == 3
    set_week(factory, absent=0, overtime=120)  # 10 h instead of 8: 6,000 a day → one day
    assert len(sewing_days(company_id, order.id)) == 1
    with pytest.raises(DomainError, match="at most 10 absent"):
        attendance.save_week(
            company_id,
            factory.centers["L1"].id,
            {"week_start": MONDAY.isoformat(), "absent_operators": 11},
            MONDAY,
        )
    set_week(factory, absent=0, overtime=0)  # zeros remove the entries
    assert db.session.scalar(select(LineAttendance)) is None
    assert sewing_days(company_id, order.id) == base


def test_a_frozen_week_keeps_its_plan_and_takes_no_new_work(factory):
    company_id = factory.company_id
    first = planning.save_order(company_id, order_values(factory, "A", 2000), today=MONDAY)
    attendance.freeze(company_id, MONDAY.isoformat(), today=MONDAY, note="Agreed with buyer")
    assert first.id in attendance.frozen_order_ids(company_id)
    with pytest.raises(DomainError, match="frozen"):
        planning.save_order(
            company_id, order_values(factory, "A", 3000), first.id, first.version, today=MONDAY
        )
    second = planning.save_order(company_id, order_values(factory, "B", 1000), today=MONDAY)
    assert all(d >= MONDAY + timedelta(days=7) for d in sewing_days(company_id, second.id))
    with pytest.raises(DomainError, match="frozen"):
        attendance.save_week(
            company_id,
            factory.centers["L1"].id,
            {"week_start": MONDAY.isoformat(), "overtime_minutes": 60},
            today=MONDAY,
        )
    attendance.unfreeze(company_id, MONDAY.isoformat(), today=MONDAY)
    db.session.expire_all()
    assert sewing_days(company_id, second.id)[0] < MONDAY + timedelta(days=7)


# ---------- Critical path ----------


def test_milestone_due_dates_overdue_state_and_alert(factory):
    company_id = factory.company_id
    order = planning.save_order(company_id, order_values(factory, days=30), today=MONDAY)
    assert milestones.add_standard(company_id) == 6
    assert milestones.add_standard(company_id) == 0  # already there
    rows = milestones.statuses(company_id, [order], today=MONDAY + timedelta(days=40))[order.id]
    assert {r.state for r in rows} == {"overdue"}
    trims = next(r for r in rows if r.template.code == "TRM")
    milestones.complete(
        company_id,
        order.id,
        trims.template.id,
        {"completed_on": MONDAY.isoformat()},
        today=MONDAY,
    )
    with pytest.raises(DomainError):
        milestones.complete(
            company_id,
            order.id,
            trims.template.id,
            {"completed_on": (MONDAY + timedelta(days=1)).isoformat()},
            today=MONDAY,
        )  # in the future
    found = milestones.statuses(company_id, [order], today=MONDAY)[order.id]
    assert next(r for r in found if r.template.code == "TRM").state in ("done", "done_late")
    findings = alerts_findings(company_id, MONDAY + timedelta(days=40))
    assert any(f.kind == "milestone_overdue" for f in findings)
    done = db.session.scalar(select(OrderMilestone))
    milestones.reopen(company_id, order.id, trims.template.id, done.version)
    assert db.session.scalar(select(OrderMilestone)) is None


def alerts_findings(company_id, day):
    from app.services import alerts

    return alerts.milestone_findings(company_id, day)


# ---------- Baselines, adherence and delay risk ----------


def test_locked_baseline_is_immutable_and_measures_adherence(factory):
    company_id = factory.company_id
    order = planning.save_order(company_id, order_values(factory, quantity=1000), today=MONDAY)
    baseline = adherence.lock_week(company_id, MONDAY.isoformat(), today=MONDAY)
    lines = db.session.scalars(select(BaselineLine)).all()
    assert sum(line.planned_pieces for line in lines) == 1000
    with pytest.raises(DomainError):
        adherence.lock_week(company_id, (MONDAY - timedelta(days=7)).isoformat(), today=MONDAY)
    with pytest.raises(DBAPIError):
        db.session.execute(
            text("UPDATE baseline_lines SET planned_pieces = 1 WHERE baseline_id = :id"),
            {"id": baseline.id},
        )
    db.session.rollback()
    result = adherence.week(company_id, MONDAY, today=MONDAY + timedelta(days=8))
    assert result.baseline.id == baseline.id
    assert {r.state for r in result.rows} == {"missing"} and result.adherence is None
    assert order.id in {r.order.id for r in result.rows}


def test_risk_levels_from_plan_margin(factory):
    company_id = factory.company_id
    safe = planning.save_order(company_id, order_values(factory, "SAFE", days=30), today=MONDAY)
    tight = planning.save_order(company_id, order_values(factory, "TIGHT", days=3), today=MONDAY)
    found = adherence.risks(company_id, [safe, tight], today=MONDAY)
    assert found[safe.id].level == "on_track" and found[safe.id].basis == "plan"
    assert found[tight.id].level in ("warning", "critical")
    assert adherence.level_for(-1) == "critical" and adherence.level_for(10) == "on_track"
    assert "buffer" in found[tight.id].explanation


# ---------- Amendments ----------


def test_amendments_need_a_reason_and_are_append_only(factory):
    company_id = factory.company_id
    order = planning.save_order(company_id, order_values(factory, quantity=1000), today=MONDAY)
    values = order_values(factory, quantity=1200)
    with pytest.raises(DomainError, match="Say why"):
        planning.save_order(company_id, values, order.id, order.version, today=MONDAY)
    values["amendment_reason"] = "Buyer added 200 pieces"
    planning.save_order(company_id, values, order.id, order.version, today=MONDAY)
    row = db.session.scalar(select(OrderAmendment))
    assert (row.old_quantity, row.new_quantity, row.reason) == (
        1000,
        1200,
        "Buyer added 200 pieces",
    )
    with pytest.raises(DBAPIError):
        db.session.execute(text("DELETE FROM order_amendments"))
    db.session.rollback()


# ---------- CSV import ----------


def test_csv_import_checks_every_row_then_imports_and_amends(factory):
    company_id = factory.company_id
    existing = planning.save_order(
        company_id, order_values(factory, "PO-9", quantity=1000, days=30), today=MONDAY
    )
    csv_text = (
        "Reference,Style,Colour,Qty,Ex-Factory\n"
        "PO-10,TEE,Navy,500,2027-03-01\n"
        f"PO-9,TEE,Black,1500,{(MONDAY + timedelta(days=30)).isoformat()}\n"
        "PO-11,NOPE,Navy,500,2027-03-01\n"
        "PO-10,TEE,Navy,500,2027-03-01\n"
        "PO-12,TEE,Navy,-4,01/03/2027\n"
    )
    rows = order_import.check(company_id, csv_text)
    assert [r.kind for r in rows] == ["new", "update", "error", "error", "error"]
    counts = order_import.run(company_id, csv_text, update_existing=True, today=MONDAY)
    assert counts == {"created": 1, "updated": 1, "skipped": 0, "errors": 3}
    db.session.expire_all()
    assert db.session.get(ProductionOrder, existing.id).quantity == 1500
    assert db.session.scalar(select(OrderAmendment.reason)) == "CSV import"
    with pytest.raises(DomainError):
        order_import.check(company_id, "nothing,useful\n1,2\n")


# ---------- Changeovers, optimizer, onboarding and trends ----------


def test_changeover_classification():
    sets = {"a": frozenset({1, 2}), "b": frozenset({1, 2, 3}), "c": frozenset({1})}
    assert changeover.classify(None, ("a", "Red"), sets) == "none"
    assert changeover.classify(("a", "Red"), ("a", "Red"), sets) == "none"
    assert changeover.classify(("a", "Red"), ("a", "Blue"), sets) == "flow"
    assert changeover.classify(("a", "Red"), ("c", "Red"), sets) == "minor"
    assert changeover.classify(("a", "Red"), ("b", "Red"), sets) == "major"


def test_optimizer_finds_and_applies_a_better_scenario(factory):
    company_id = factory.company_id
    late = planning.save_order(
        company_id, order_values(factory, "LATE", 30000, days=12, lines=1), today=MONDAY
    )
    assert late.planned_finish_on > late.ex_factory_on
    result = optimizer.run(company_id, today=MONDAY)
    assert result.current.late == 1 and result.best is not None
    assert result.best.late == 0 or result.best.late_days < result.current.late_days
    with pytest.raises(DomainError, match="changed"):
        optimizer.apply(company_id, list(result.best.levers), "stale", today=MONDAY)
    remaining = optimizer.apply(
        company_id, list(result.best.levers), result.fingerprint, today=MONDAY
    )
    assert remaining == result.best.late


def test_onboarding_and_trends_read_real_records(factory):
    company_id = factory.company_id
    steps = onboarding.steps(company_id)
    assert len(steps) == 10 and any(s.done for s in steps) and not all(s.done for s in steps)
    weeks = trends.weekly(company_id, today=MONDAY, weeks=4)
    assert len(weeks) == 4 and all(w.due == 0 for w in weeks)
    assert [c.title for c in trends.charts(weeks)][0] == "On-time delivery"


# ---------- Buyer schedule and share links ----------


def make_client(factory):
    partner = new_client(factory.company_id)
    factory.style.buyer_id = partner.id
    db.session.commit()
    return partner


def test_share_link_stores_only_a_hash_and_can_be_revoked(factory):
    company_id = factory.company_id
    partner = make_client(factory)
    planning.save_order(company_id, order_values(factory, days=30), today=MONDAY)
    assert [line.order.reference for line in buyer.schedule(company_id, partner.id)] == ["PO-1"]
    row, token = buyer.create_link(company_id, partner.id, {"label": "Merchandiser", "days": 7})
    assert token not in (row.token_sha256, row.label) and row.token_sha256 == buyer.digest(token)
    found = buyer.open_link(token)
    assert found.id == row.id and found.view_count == 1
    assert buyer.open_link(token + "x") is None and buyer.open_link("short") is None
    buyer.revoke_link(company_id, row.id, row.version)
    assert buyer.open_link(token) is None
    with pytest.raises(DomainError):
        buyer.create_link(company_id, partner.id, {"label": "Too long", "days": 31})


def test_planner_screens_render_and_share_page_is_public(factory, client, app):
    company_id = factory.company_id
    order = planning.save_order(company_id, order_values(factory, days=30), today=date.today())
    milestones.add_standard(company_id)
    login(client)
    base = f"/companies/{company_id}/factory"
    for path in (
        "attendance",
        "critical-path",
        "adherence",
        "risk",
        "changeovers",
        "optimizer",
        "optimizer?run=1",
        "getting-started",
        "trends",
        "buyer-schedule",
        "orders/import",
        f"orders/{order.id}",
    ):
        response = client.get(f"{base}/{path}")
        assert response.status_code == 200, (path, response.text[:500])
        # The breadcrumb names the page the way the sidebar does, never "Workspace".
        crumb = re.search(r'<span aria-current="location">([^<]+)</span>', response.text)
        assert crumb and crumb.group(1) != "Workspace", path
    crumbs = {
        "attendance": "Attendance &amp; OT",
        "adherence": "Plan vs actual",
        "risk": "Delay risk",
        "trends": "Trends",
        "buyer-schedule": "Buyer schedules",
    }
    for path, name in crumbs.items():
        assert f'<span aria-current="location">{name}</span>' in client.get(f"{base}/{path}").text
    assert client.get(f"{base}/trends.csv").text.startswith("Week,")
    assert client.get(f"{base}/adherence.csv").status_code == 200
    page = client.get(f"{base}/orders/import")
    preview = client.post(
        f"{base}/orders/import",
        data={
            "csrf_token": csrf(page),
            "version": "1",
            "rows": "reference,style,colour,quantity,ex_factory\nPO-77,TEE,Navy,100,2027-06-01\n",
            "step": "check",
        },
    )
    assert preview.status_code == 200 and "PO-77" in preview.text and "Import 1 new" in preview.text
    missing = client.get("/shared/schedule?t=" + "a" * 43)
    assert missing.status_code == 404 and missing.headers["X-Robots-Tag"].startswith("noindex")
    other = client.get(f"/companies/{company_id}/factory/buyer-schedule/{order.id}")
    assert other.status_code == 404  # an order id is not a client


def test_read_only_members_see_no_planner_actions(app, records, client):
    company_id = records["companies"]["aurora"]
    grant(company_id, codes=("factory.read", "factory.read_all"), role_code="auditor")
    login(client, "auditor@aurora.test")
    page = client.get(f"/companies/{company_id}/factory/attendance")
    assert page.status_code == 200 and "Save and re-plan" not in page.text
    response = client.post(
        f"/companies/{company_id}/factory/weeks/freeze",
        data={"csrf_token": csrf(page), "week_start": date.today().isoformat()},
    )
    assert response.status_code == 403
    assert db.session.scalar(select(BuyerShareLink)) is None


def test_share_link_over_http(factory, client, app):
    company_id = factory.company_id
    partner = make_client(factory)
    planning.save_order(company_id, order_values(factory, days=30), today=date.today())
    login(client)
    base = f"/companies/{company_id}/factory/buyer-schedule/{partner.id}"
    page = client.get(base)
    assert page.status_code == 200 and "PO-1" in page.text and "Create link" in page.text
    created = client.post(
        f"{base}/links",
        data={"csrf_token": csrf(page), "version": "1", "label": "Merchandiser", "days": "7"},
    )
    assert created.status_code == 200 and "shown only once" in created.text
    url = re.search(r'value="(http[^"]+/shared/schedule\?t=[^"]+)"', created.text).group(1)
    path = url.split("localhost", 1)[-1]
    row = db.session.scalar(select(BuyerShareLink))
    assert path.split("t=")[1] not in row.token_sha256
    anonymous = app.test_client()  # no session: the link alone opens it
    shared = anonymous.get(path)
    assert shared.status_code == 200 and "PO-1" in shared.text
    assert shared.headers["Cache-Control"].startswith("no-store")
    assert shared.headers["Referrer-Policy"] == "no-referrer"
    assert anonymous.get(path + "&format=csv").text.startswith("Order,")
    page = client.get(base)
    revoked = client.post(
        f"{base}/links/{row.id}/revoke",
        data={"csrf_token": csrf(page), "version": str(row.version)},
    )
    assert revoked.status_code == 303
    assert client.get(path).status_code == 404
