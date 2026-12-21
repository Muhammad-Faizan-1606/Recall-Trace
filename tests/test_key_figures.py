"""Key figures on the hub dashboards: true counts of one company's own rows."""

import pytest
from conftest import login
from sqlalchemy import func, select
from test_quality import grant, signed
from werkzeug.exceptions import HTTPException

from app.extensions import db
from app.models.master import Lot, Partner
from app.models.operations import StockBalance
from app.models.quality import Inspection, InspectionTemplate, Nonconformance, QualityHold
from app.models.recall import RecallCase
from app.presentation import section_name
from app.services import figures, trace
from app.services.master import MODELS
from app.services.trace_fixture import seed_c10


def count(model, company_id, *conditions, what=None):
    counted = func.count(func.distinct(what)) if what is not None else func.count()
    return db.session.scalar(
        select(counted).select_from(model).where(model.organization_id == company_id, *conditions)
    )


def add_beacon_rows(records):
    """Rows in another company that must never reach Aurora's figures."""
    beacon = records["companies"]["beacon"]
    db.session.add(Partner(organization_id=beacon, code="BEACON-ONLY", name="Beacon only"))
    db.session.add(
        Lot(organization_id=beacon, lot_code="BEACON-LOT", variant_id=records["beacon_variants"])
    )
    db.session.commit()


def test_hub_figures_match_the_companys_own_rows(app, records):
    aurora = records["companies"]["aurora"]
    grant(aurora)
    with signed(app, aurora):
        fixture = seed_c10(aurora)
        trace.compute(aurora, fixture["case_id"])
        before = figures.master_records(aurora)
        add_beacon_rows(records)

        cases = figures.cases(aurora)
        assert cases.open == count(
            RecallCase, aurora, RecallCase.status.not_in(figures.CLOSED_CASE_STATES)
        )
        assert cases.open >= 1
        assert cases.submitted == count(RecallCase, aurora, RecallCase.status == "submitted")
        assert cases.closed == count(RecallCase, aurora, RecallCase.status == "closed")

        quality = figures.quality(aurora)
        held = QualityHold.released_at.is_(None)
        assert quality.open_issues == count(Nonconformance, aurora, Nonconformance.status == "open")
        assert quality.holds == count(QualityHold, aurora, held)
        assert quality.lots_held == count(QualityHold, aurora, held, what=QualityHold.lot_id)
        assert quality.inspecting == count(Inspection, aurora, Inspection.status == "draft")
        assert quality.checklists == count(
            InspectionTemplate, aurora, InspectionTemplate.status == "published"
        )

        stock = figures.stock(aurora)
        assert stock.lots == count(
            StockBalance, aurora, StockBalance.quantity > 0, what=StockBalance.lot_id
        )
        assert stock.lots >= 1
        assert set(stock.documents) == set(stock.drafts)
        assert stock.unposted == sum(stock.drafts[kind] for kind in figures.POSTING_DOCUMENTS)

        # Another company's partner and lot change nothing here.
        master = figures.master_records(aurora)
        assert set(master) == set(MODELS)
        assert master == before
        for name, model in MODELS.items():
            assert master[name] == count(model, aurora)


def test_figures_refuse_a_company_the_reader_does_not_belong_to(app, records):
    aurora, beacon = records["companies"]["aurora"], records["companies"]["beacon"]
    grant(aurora)
    with signed(app, aurora):
        for read in (figures.quality, figures.cases, figures.stock, figures.master_records):
            with pytest.raises(HTTPException):
                read(beacon)


def test_hub_pages_show_their_figures_as_tickets(app, records, client):
    aurora, beacon = records["companies"]["aurora"], records["companies"]["beacon"]
    grant(aurora)
    with signed(app, aurora):
        seed_c10(aurora)
    login(client)
    base = f"/companies/{aurora}"

    cases = client.get(f"{base}/cases").text
    assert '<dl class="facts">' in cases
    # The draft C10 investigation is open, so that ticket carries the alert tone.
    assert '<div class="is-alert"><dt>Open investigations</dt><dd>1</dd></div>' in cases

    quality = client.get(f"{base}/quality").text
    for label, anchor in (
        ("Open quality issues", "#issues"),
        ("Lots on hold", "#holds"),
        ("Inspections in progress", "#inspections"),
        ("Published checklists", "#templates"),
    ):
        assert label in quality and f'href="{anchor}"' in quality

    operations = client.get(f"{base}/operations").text
    assert "Drafts not yet posted" in operations
    # No journal mismatch in seeded data: the journal check carries the good tone.
    assert '<div class="is-good"><dt>Journal check</dt><dd>0' in operations
    assert '<span class="count-pill">' in operations

    master = client.get(f"{base}/master").text
    partners = figures_for_page(app, aurora)
    assert (
        f'<span class="count-pill">{partners}<span class="visually-hidden"> recorded</span>'
        in master
    )
    assert "Master data · Aurora" in master

    for path in ("cases", "quality", "operations", "master"):
        assert client.get(f"/companies/{beacon}/{path}").status_code == 404


def figures_for_page(app, company_id):
    with signed(app, company_id):
        return figures.master_records(company_id)["partners"]


def test_section_names_follow_the_sidebar():
    assert section_name("planner.risk", "planner") == "Delay risk"
    assert section_name("planner.adherence_week", "planner") == "Plan vs actual"
    assert section_name("buyer.index", "buyer") == "Buyer schedules"
    assert section_name("quality.dashboard", "quality") == "Quality"
    assert section_name("overview.search", "overview") == "Search"
    assert section_name("planner.unnamed_page", "planner") == "Workspace"
    assert section_name(None, None) == "Workspace"
