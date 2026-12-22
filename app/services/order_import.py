"""Import production orders from a CSV export, with a preview first (MCM gap G7).

Columns (headers are matched loosely, so common ERP export names work):

    reference        required   order, po, wo, ro, order no, po number
    style            required   style code as recorded in Styles & SAM
    colour           required   color, colourway
    quantity         required   qty, pieces, balance
    ex_factory       required   ex-factory, exfactory, ship date; YYYY-MM-DD or DD/MM/YYYY
    priority         optional   1-5, default 3
    sewing_lines     optional   1-20, default 2
    prints_per_piece optional   0-10, default 0

Each row is checked with the same rules as the order form. The preview sorts rows into:

    new        valid and not yet known
    update     the reference exists as a draft or planned order (imported only when the
               planner chooses "update"; quantity and date changes are recorded as
               amendments with the reason "CSV import")
    skip       the reference exists but is released, complete or cancelled
    error      the row breaks a rule; the reason is shown and the row is never imported

Importing re-checks every row, writes all valid rows in one transaction and re-plans once.
At most 500 rows and 512 KB per import.
"""

import csv
import io
from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from app.clock import local_today
from app.extensions import db
from app.models.factory import ProductionOrder, Style
from app.policies import require
from app.services import planning
from app.services.audit import record as audit
from app.services.business import DomainError, company_lock

MAX_ROWS = 500
MAX_BYTES = 512 * 1024
ALIASES = {
    "reference": ("reference", "order", "order no", "order number", "po", "po number", "wo", "ro"),
    "style": ("style", "style code", "style no"),
    "colour": ("colour", "color", "colourway", "colorway"),
    "quantity": ("quantity", "qty", "pieces", "pcs", "balance", "order qty"),
    "ex_factory": (
        "ex_factory",
        "ex-factory",
        "exfactory",
        "ex factory",
        "ex-factory date",
        "ship date",
    ),
    "priority": ("priority",),
    "sewing_lines": ("sewing_lines", "sewing lines", "lines"),
    "prints_per_piece": ("prints_per_piece", "prints per piece", "prints"),
}
REQUIRED = ("reference", "style", "colour", "quantity", "ex_factory")
TEMPLATE = (
    "reference,style,colour,quantity,ex_factory,priority,sewing_lines,prints_per_piece\n"
    "PO-30001,LKM-TEE-01,Navy,2400,2027-03-15,3,2,0\n"
    "PO-30002,LKM-HOOD-02,Heather grey,1200,20/03/2027,2,3,1\n"
)


@dataclass
class Row:
    number: int
    raw: dict
    values: dict = field(default_factory=dict)
    kind: str = "new"  # new, update, skip, error
    problem: str = ""
    existing: ProductionOrder | None = None


def _key(header):
    cleaned = " ".join(str(header or "").replace("_", " ").replace(".", " ").lower().split())
    for name, names in ALIASES.items():
        if cleaned in {n.replace("_", " ") for n in names}:
            return name
    return None


def _date(value):
    text = str(value or "").strip()
    for pattern in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    raise DomainError("Write the ex-factory date as YYYY-MM-DD or DD/MM/YYYY.")


def read(text_value):
    """Parse CSV text into (column map, [Row]). Raises DomainError for unusable files."""
    if not isinstance(text_value, str) or not text_value.strip():
        raise DomainError("Choose a CSV file or paste the rows.")
    if len(text_value.encode("utf-8")) > MAX_BYTES:
        raise DomainError("The file is larger than 512 KB; split it into smaller files.")
    if "\x00" in text_value:
        raise DomainError("The file contains binary data; export it again as CSV.")
    reader = csv.reader(io.StringIO(text_value.lstrip("﻿").strip()))
    try:
        header = next(reader)
        records = list(reader)
    except (csv.Error, StopIteration) as exc:
        raise DomainError("The file could not be read as CSV.") from exc
    columns = {}
    for index, name in enumerate(header):
        key = _key(name)
        if key and key not in columns:
            columns[key] = index
    missing = [name for name in REQUIRED if name not in columns]
    if missing:
        raise DomainError(
            "Missing column" + ("s" if len(missing) > 1 else "") + ": " + ", ".join(missing) + "."
        )
    records = [r for r in records if any(cell.strip() for cell in r)]
    if not records:
        raise DomainError("The file has a header but no orders.")
    if len(records) > MAX_ROWS:
        raise DomainError(f"At most {MAX_ROWS} orders per import; this file has {len(records)}.")
    rows = []
    for number, record in enumerate(records, start=2):
        raw = {
            key: (record[index].strip() if index < len(record) else "")
            for key, index in columns.items()
        }
        rows.append(Row(number, raw))
    return columns, rows


def check(company_id, text_value):
    """Validate every row against the order rules. Returns [Row] (nothing is saved)."""
    _, rows = read(text_value)
    styles = {
        s.code.lower(): s
        for s in db.session.scalars(select(Style).where(Style.organization_id == company_id))
    }
    existing = {
        o.reference.lower(): o
        for o in db.session.scalars(
            select(ProductionOrder).where(ProductionOrder.organization_id == company_id)
        )
    }
    seen = set()
    from app.services import attendance

    locked = attendance.frozen_order_ids(company_id)
    for row in rows:
        try:
            style = styles.get(row.raw["style"].lower())
            if style is None:
                raise DomainError(f"Unknown style “{row.raw['style'][:40]}”.")
            values = {
                "reference": row.raw["reference"],
                "colour": row.raw["colour"],
                "quantity": row.raw["quantity"].replace(",", ""),
                "ex_factory_on": _date(row.raw["ex_factory"]),
                "priority": row.raw.get("priority") or 3,
                "sewing_lines": row.raw.get("sewing_lines") or 2,
                "prints_per_piece": row.raw.get("prints_per_piece") or 0,
                "style_id": style.id,
            }
            row.values = planning.clean_order(company_id, values)
            key = row.values["reference"].lower()
            if key in seen:
                raise DomainError("This reference appears twice in the file.")
            seen.add(key)
            found = existing.get(key)
            if found is not None:
                row.existing = found
                if found.id in locked:
                    row.kind = "skip"
                    row.problem = "Has work in a frozen week; left unchanged."
                elif found.status in ("draft", "planned"):
                    row.kind = "update"
                else:
                    row.kind = "skip"
                    row.problem = f"Already {found.status}; left unchanged."
        except DomainError as exc:
            row.kind, row.problem = "error", str(exc)
        except Exception:  # noqa: BLE001 - a hostile cell must never become a server error
            row.kind, row.problem = "error", "This row could not be read."
    return rows


def run(company_id, text_value, update_existing=False, today=None):
    """Import the valid rows in one transaction and re-plan. Returns counts by outcome."""
    require(company_id, "factory.plan")
    try:
        company_lock(company_id)
        require(company_id, "factory.plan")
        rows = check(company_id, text_value)
        counts = {"created": 0, "updated": 0, "skipped": 0, "errors": 0}
        for row in rows:
            if row.kind == "error":
                counts["errors"] += 1
                continue
            if row.kind == "skip" or (row.kind == "update" and not update_existing):
                counts["skipped"] += 1
                continue
            if row.kind == "update":
                order = db.session.scalar(
                    select(ProductionOrder)
                    .where(
                        ProductionOrder.organization_id == company_id,
                        ProductionOrder.id == row.existing.id,
                    )
                    .with_for_update()
                )
                planning.record_amendment(company_id, order, row.values, "CSV import")
                for name, value in row.values.items():
                    setattr(order, name, value)
                counts["updated"] += 1
            else:
                db.session.add(
                    ProductionOrder(organization_id=company_id, status="draft", **row.values)
                )
                counts["created"] += 1
        if not counts["created"] and not counts["updated"]:
            raise DomainError("No rows to import: every row was skipped or had an error.")
        db.session.flush()
        audit(
            company_id,
            "factory.orders_imported",
            "production_orders",
            None,
            {"count": counts["created"], "quantity": counts["updated"]},
        )
        planning.replan(company_id, today or local_today())
        db.session.commit()
        return counts
    except (IntegrityError, StaleDataError) as exc:
        db.session.rollback()
        raise DomainError("Orders changed while importing; check the file again.") from exc
    except Exception:
        db.session.rollback()
        raise
