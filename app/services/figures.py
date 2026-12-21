"""Key figures for the hub pages (Quality, Investigations, Operations, Master data, Evidence).

Every function here only reads. Each one checks the caller may read the company,
filters every count by ``organization_id`` and gathers its figures in a single
round trip, so a hub page costs one extra query however many figures it shows.
The numbers are plain counts of recorded rows; nothing is estimated or projected.
"""

from types import SimpleNamespace

from sqlalchemy import func, literal, select, union_all

from app.extensions import db
from app.models import now
from app.models.evidence import Document, ExportJob, ImportJob, Notification
from app.models.operations import StockBalance
from app.models.quality import Inspection, InspectionTemplate, Nonconformance, QualityHold
from app.models.recall import RecallCase
from app.policies import require
from app.services.master import MODELS as MASTER_RECORDS
from app.services.operations import DOCUMENTS

CLOSED_CASE_STATES = ("closed", "cancelled", "rejected")
UNDER_WAY_CASE_STATES = ("approved", "active", "pending_closure")

# Purchase and sales orders never post stock, so only these can be waiting to post.
POSTING_DOCUMENTS = ("receipts", "production", "shipments", "transfers")


def _count(model, company_id, *conditions, what=None):
    """A scalar subquery counting one company's rows of ``model`` (or distinct ``what``)."""
    counted = func.count(func.distinct(what)) if what is not None else func.count()
    return (
        select(counted)
        .select_from(model)
        .where(model.organization_id == company_id, *conditions)
        .scalar_subquery()
    )


def _one(**columns):
    """Run one SELECT of labelled scalar subqueries and return the row as attributes."""
    row = db.session.execute(select(*(column.label(name) for name, column in columns.items())))
    return SimpleNamespace(**row.one()._asdict())


def quality(company_id):
    """Open issues, lots under an unreleased hold, inspections not yet completed, live checklists."""
    require(company_id, "catalog.read")
    held = QualityHold.released_at.is_(None)
    return _one(
        open_issues=_count(Nonconformance, company_id, Nonconformance.status == "open"),
        lots_held=_count(QualityHold, company_id, held, what=QualityHold.lot_id),
        holds=_count(QualityHold, company_id, held),
        inspecting=_count(Inspection, company_id, Inspection.status == "draft"),
        checklists=_count(InspectionTemplate, company_id, InspectionTemplate.status == "published"),
    )


def cases(company_id):
    """Investigations by where they stand: open, waiting for a reviewer, under way, closed."""
    require(company_id, "catalog.read")
    return _one(
        open=_count(RecallCase, company_id, RecallCase.status.not_in(CLOSED_CASE_STATES)),
        submitted=_count(RecallCase, company_id, RecallCase.status == "submitted"),
        under_way=_count(RecallCase, company_id, RecallCase.status.in_(UNDER_WAY_CASE_STATES)),
        closed=_count(RecallCase, company_id, RecallCase.status == "closed"),
    )


def stock(company_id):
    """Lots and locations holding stock, plus every operations document by kind and draft."""
    require(company_id, "catalog.read")
    has_stock = StockBalance.quantity > 0
    columns = {
        "lots": _count(StockBalance, company_id, has_stock, what=StockBalance.lot_id),
        "locations": _count(StockBalance, company_id, has_stock, what=StockBalance.location_id),
    }
    for kind, (model, _action) in DOCUMENTS.items():
        key = kind.replace("-", "_")
        columns[key] = _count(model, company_id)
        columns[f"{key}_draft"] = _count(model, company_id, model.status == "draft")
    figures = _one(**columns)
    figures.documents = {kind: getattr(figures, kind.replace("-", "_")) for kind in DOCUMENTS}
    figures.drafts = {
        kind: getattr(figures, f"{kind.replace('-', '_')}_draft") for kind in DOCUMENTS
    }
    figures.unposted = sum(figures.drafts[kind] for kind in POSTING_DOCUMENTS)
    return figures


def master_records(company_id):
    """How many records each master data list holds, as {url name: count}."""
    require(company_id, "catalog.read")
    counts = union_all(
        *(
            select(literal(name).label("name"), func.count().label("total"))
            .select_from(model)
            .where(model.organization_id == company_id)
            for name, model in MASTER_RECORDS.items()
        )
    )
    return {name: total for name, total in db.session.execute(counts)}


def evidence(company_id, member_id):
    """Files on the evidence list and where they stand, plus this member's own work.

    ``files`` matches what the evidence list shows (active and quarantined documents).
    ``cleared`` counts the files that can be downloaded: scanned clean and active.
    ``reports``, ``imports`` and ``unread`` count only the member's own exports that
    have not expired, imports waiting for a commit and unread notifications.
    """
    require(company_id, "evidence.read")
    own_export = ExportJob.requested_by_id == member_id
    return _one(
        files=_count(Document, company_id, Document.state.in_(("active", "quarantined"))),
        quarantined=_count(Document, company_id, Document.state == "quarantined"),
        cleared=_count(
            Document, company_id, Document.state == "active", Document.scan_status == "clean"
        ),
        reports=_count(
            ExportJob,
            company_id,
            own_export,
            ExportJob.status == "completed",
            ExportJob.expires_at > now(),
        ),
        imports=_count(
            ImportJob,
            company_id,
            ImportJob.requested_by_id == member_id,
            ImportJob.status == "validated",
        ),
        unread=_count(
            Notification,
            company_id,
            Notification.membership_id == member_id,
            Notification.read_at.is_(None),
            Notification.archived_at.is_(None),
        ),
    )
