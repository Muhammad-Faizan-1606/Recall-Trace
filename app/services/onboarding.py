"""Getting started: the steps from an empty company to a running plan (MCM gap G11).

MCM's onboarding is a five-step wizard that stores its own progress. Here every step is
worked out from the real records, so the checklist can never claim a step that is not
actually done, and each step links to the screen that does the work. Nothing is stored.
"""

from dataclasses import dataclass

from flask import url_for
from sqlalchemy import func, select

from app.extensions import db
from app.models.factory import (
    ClientBrand,
    Machine,
    MilestoneTemplate,
    OutputLog,
    PlanBaseline,
    ProductionOrder,
    ShiftPattern,
    WorkCenter,
)
from app.models.master import Site
from app.services import engineering


@dataclass
class Step:
    title: str
    detail: str
    count: int
    unit: str
    link: str
    link_text: str

    @property
    def done(self):
        return self.count > 0


def _count(model, company_id, *conditions):
    return db.session.scalar(
        select(func.count())
        .select_from(model)
        .where(model.organization_id == company_id, *conditions)
    )


def steps(company_id):
    sites = _count(Site, company_id, Site.archived_at.is_(None))
    patterns = _count(ShiftPattern, company_id, ShiftPattern.archived_at.is_(None))
    lines = _count(
        WorkCenter, company_id, WorkCenter.department == "sewing", WorkCenter.archived_at.is_(None)
    )
    styles = len(engineering.current_bulletins(company_id))
    orders = _count(ProductionOrder, company_id)
    planned = _count(
        ProductionOrder,
        company_id,
        ProductionOrder.status.in_(("planned", "released", "completed")),
    )
    return [
        Step(
            "Sites and shifts",
            "Record each site and the shift pattern its work centres run.",
            min(sites, patterns),
            "sites with shifts",
            url_for("factory.setup", company_id=company_id),
            "Factory setup",
        ),
        Step(
            "Sewing lines and work centres",
            "Add a work centre per department and one per sewing line.",
            lines,
            "sewing lines",
            url_for("factory.listing", company_id=company_id, resource="work-centers"),
            "Work centres",
        ),
        Step(
            "Machines",
            "Register machines with their ratings; capacity is calculated from them.",
            _count(Machine, company_id, Machine.archived_at.is_(None)),
            "machines",
            url_for("factory.listing", company_id=company_id, resource="machines"),
            "Machines",
        ),
        Step(
            "Clients",
            "Give each client a badge colour and logo so their work is easy to spot.",
            _count(ClientBrand, company_id),
            "clients",
            url_for("clients.listing", company_id=company_id),
            "Clients",
        ),
        Step(
            "Styles and sewing times",
            "Add styles with their fabric and publish an operation bulletin (or import one).",
            styles,
            "styles ready to order",
            url_for("factory.listing", company_id=company_id, resource="styles"),
            "Styles and times",
        ),
        Step(
            "Production orders",
            "Enter orders one by one or import a CSV from your ERP export.",
            orders,
            "orders",
            url_for("planning.order_import", company_id=company_id),
            "Import orders",
        ),
        Step(
            "First plan",
            "Orders are planned automatically; check the board and release what is firm.",
            planned,
            "orders planned",
            url_for("planning.board", company_id=company_id),
            "Planning board",
        ),
        Step(
            "Critical path",
            "Add the milestones every order must pass, such as lab dips and PP samples.",
            _count(MilestoneTemplate, company_id, MilestoneTemplate.archived_at.is_(None)),
            "milestones",
            url_for("planner.critical_path", company_id=company_id),
            "Critical path",
        ),
        Step(
            "Lock the week",
            "Lock this week's sewing plan as what the real output is compared with.",
            _count(PlanBaseline, company_id),
            "baselines",
            url_for("planner.adherence_week", company_id=company_id),
            "Plan vs actual",
        ),
        Step(
            "Record output",
            "Supervisors record hourly output on the shop floor; delay risk and plan against actual follow.",
            _count(OutputLog, company_id),
            "hourly entries",
            url_for("shopfloor.floor", company_id=company_id),
            "Shop floor",
        ),
    ]
