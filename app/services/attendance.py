"""Weekly line attendance, overtime and frozen weeks (MCM gaps G1 and G2).

Attendance changes what a sewing line can do in one week:

    stations       = available sewing machines on the line (one operator each)
    present        = stations − absent operators (never below zero)
    day capacity   = rate per hour × present ÷ stations × (shift hours + overtime hours)

Overtime is only added on days the line works anyway; a holiday stays a holiday.

A frozen week is an execution lock:

    - re-planning never places new work on a day in a frozen week;
    - an order with any booking in a frozen week keeps its whole plan, like a released order;
    - such an order cannot be edited, and attendance in a frozen week cannot change,
      until the week is unfrozen.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from app.clock import local_today
from app.extensions import db
from app.models.factory import CapacityBooking, FrozenWeek, LineAttendance, WorkCenter
from app.policies import membership_for, require
from app.services.audit import record as audit
from app.services.business import DomainError, company_lock, scoped
from app.services.capacity import week_start

PERMISSION = "factory.plan"
MAX_WEEKS_AHEAD = 26


@dataclass(frozen=True)
class Adjustment:
    absent: int = 0
    overtime_minutes: int = 0

    def factor(self, stations, hours):
        """(multiplier on the shift's capacity, working text) for one working day."""
        if hours <= 0 or (not self.absent and not self.overtime_minutes):
            return Decimal(1), None
        if stations <= 0:
            return Decimal(0), "no available stations"
        present = max(stations - self.absent, 0)
        extra = Decimal(self.overtime_minutes) / 60
        multiplier = Decimal(present) / Decimal(stations) * (hours + extra) / hours
        parts = []
        if self.absent:
            parts.append(f"{present} of {stations} operators present")
        if self.overtime_minutes:
            parts.append(f"+{self.overtime_minutes} min overtime")
        return multiplier, ", ".join(parts)


def adjustments(company_id, start, end):
    """{(work centre id, week start): Adjustment} for weeks overlapping start..end."""
    rows = db.session.scalars(
        select(LineAttendance).where(
            LineAttendance.organization_id == company_id,
            LineAttendance.week_start >= week_start(start),
            LineAttendance.week_start <= end,
        )
    )
    return {
        (row.work_center_id, row.week_start): Adjustment(row.absent_operators, row.overtime_minutes)
        for row in rows
    }


def frozen_weeks(company_id):
    return set(
        db.session.scalars(
            select(FrozenWeek.week_start).where(FrozenWeek.organization_id == company_id)
        )
    )


def is_frozen(day, frozen):
    return week_start(day) in frozen


def frozen_order_ids(company_id, frozen=None):
    """Orders with any capacity booking inside a frozen week: their plan is locked."""
    frozen = frozen_weeks(company_id) if frozen is None else frozen
    if not frozen:
        return set()
    found = set()
    for week in frozen:
        found.update(
            db.session.scalars(
                select(CapacityBooking.production_order_id).where(
                    CapacityBooking.organization_id == company_id,
                    CapacityBooking.day >= week,
                    CapacityBooking.day <= week + timedelta(days=6),
                )
            )
        )
    return found


def _monday(value, today):
    if isinstance(value, str):
        try:
            value = date.fromisoformat(value)
        except ValueError as exc:
            raise DomainError("Choose a week.") from exc
    if not isinstance(value, date) or value.weekday() != 0:
        raise DomainError("A planning week starts on a Monday.")
    if value < week_start(today) or value > week_start(today) + timedelta(weeks=MAX_WEEKS_AHEAD):
        raise DomainError(f"Choose this week or one of the next {MAX_WEEKS_AHEAD} weeks.")
    return value


def _int(value, label, low, high):
    try:
        number = int(str(value if value is not None else "").strip() or 0)
    except (TypeError, ValueError) as exc:
        raise DomainError(f"{label} must be a whole number.") from exc
    if not low <= number <= high:
        raise DomainError(f"{label} must be between {low} and {high}.")
    return number


def _commit(action):
    try:
        result = action()
        db.session.commit()
        return result
    except (IntegrityError, StaleDataError) as exc:
        db.session.rollback()
        raise DomainError("Someone changed this at the same time; reload and try again.") from exc
    except Exception:
        db.session.rollback()
        raise


def save_week(company_id, line_id, values, today=None, replan=True):
    """Set one line's attendance for one week (zeros remove the entry) and re-plan."""
    from app.services import planning

    today = today or local_today()
    require(company_id, PERMISSION)

    def action():
        company_lock(company_id)
        require(company_id, PERMISSION)
        line = scoped(WorkCenter, company_id, line_id)
        if line.department != "sewing" or line.archived_at:
            raise DomainError("Attendance applies to active sewing lines.")
        week = _monday(values.get("week_start"), today)
        if week in frozen_weeks(company_id):
            raise DomainError("This week is frozen; unfreeze it before changing attendance.")
        absent = _int(values.get("absent_operators"), "Absent operators", 0, 500)
        overtime = _int(values.get("overtime_minutes"), "Overtime minutes", 0, 240)
        stations = planning.sewing_stations(company_id).get(line.id, 0)
        if absent > stations:
            raise DomainError(f"{line.code} has {stations} stations; at most {stations} absent.")
        note = str(values.get("note") or "").strip() or None
        if note and (len(note) > 200 or "\x00" in note):
            raise DomainError("Keep the note under 200 characters.")
        row = db.session.scalar(
            select(LineAttendance)
            .where(
                LineAttendance.organization_id == company_id,
                LineAttendance.work_center_id == line.id,
                LineAttendance.week_start == week,
            )
            .with_for_update()
        )
        version = values.get("version")
        if row is not None and version not in (None, "") and str(row.version) != str(version):
            raise DomainError("This week's attendance changed; reload and try again.")
        if not absent and not overtime:
            if row is not None:
                db.session.delete(row)
        else:
            if row is None:
                row = LineAttendance(
                    organization_id=company_id, work_center_id=line.id, week_start=week
                )
                db.session.add(row)
            row.absent_operators, row.overtime_minutes, row.note = absent, overtime, note
        db.session.flush()
        audit(
            company_id,
            "factory.attendance_saved",
            "line_attendance",
            line.id,
            {"count": absent, "quantity": overtime},
        )
        if replan:
            planning.replan(company_id, today)
        return line

    return _commit(action)


def freeze(company_id, week, today=None, note=None):
    from app.services import planning

    today = today or local_today()
    require(company_id, PERMISSION)

    def action():
        company_lock(company_id)
        require(company_id, PERMISSION)
        monday = _monday(week, today)
        if monday in frozen_weeks(company_id):
            raise DomainError("That week is already frozen.")
        text = str(note or "").strip() or None
        if text and (len(text) > 200 or "\x00" in text):
            raise DomainError("Keep the note under 200 characters.")
        db.session.add(
            FrozenWeek(
                organization_id=company_id,
                week_start=monday,
                frozen_by_id=membership_for(company_id).id,
                note=text,
            )
        )
        db.session.flush()
        audit(company_id, "factory.week_frozen", "frozen_weeks", None, {"step": monday.isoformat()})
        planning.replan(company_id, today)
        return monday

    return _commit(action)


def unfreeze(company_id, week, today=None):
    from app.services import planning

    today = today or local_today()
    require(company_id, PERMISSION)

    def action():
        company_lock(company_id)
        require(company_id, PERMISSION)
        if isinstance(week, str):
            try:
                monday = date.fromisoformat(week)
            except ValueError as exc:
                raise DomainError("Choose a week.") from exc
        else:
            monday = week
        row = db.session.scalar(
            select(FrozenWeek)
            .where(FrozenWeek.organization_id == company_id, FrozenWeek.week_start == monday)
            .with_for_update()
        )
        if row is None:
            raise DomainError("That week is not frozen.")
        db.session.delete(row)
        db.session.flush()
        audit(
            company_id, "factory.week_unfrozen", "frozen_weeks", None, {"step": monday.isoformat()}
        )
        planning.replan(company_id, today)
        return monday

    return _commit(action)


def grid(company_id, today=None, weeks=8):
    """Rows for the attendance screen: each sewing line and its next `weeks` weeks."""
    from app.services import planning

    today = today or local_today()
    first = week_start(today)
    mondays = [first + timedelta(weeks=n) for n in range(weeks)]
    lines = db.session.scalars(
        select(WorkCenter)
        .where(
            WorkCenter.organization_id == company_id,
            WorkCenter.department == "sewing",
            WorkCenter.archived_at.is_(None),
        )
        .order_by(WorkCenter.code)
    ).all()
    stored = {
        (row.work_center_id, row.week_start): row
        for row in db.session.scalars(
            select(LineAttendance).where(
                LineAttendance.organization_id == company_id,
                LineAttendance.week_start >= first,
                LineAttendance.week_start <= mondays[-1],
            )
        )
    }
    stations = planning.sewing_stations(company_id)
    return mondays, [
        (line, stations.get(line.id, 0), [stored.get((line.id, monday)) for monday in mondays])
        for line in lines
    ]
