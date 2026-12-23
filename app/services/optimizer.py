"""Scenario optimizer: try combinations of planning levers and rank the results (MCM gap G10).

MCM's optimizer re-runs its scheduler with constraints relaxed (ignore resource group,
customer, repeat line). Relaxing a real constraint would only produce plans the floor
cannot run, so the levers here are changes a planner can actually make:

    lines     each late order is spread over one more sewing line
    priority  each late order moves to priority 1
    overtime  every sewing line works 120 minutes a day overtime for the next 4 weeks
    defer     orders with 14 or more days to spare drop one priority step

"Late" means a draft or planned order whose plan finishes after ex-factory, or that does
not fit the horizon at all. Every one of the 16 combinations is planned in memory with
the normal scheduler and ranked by:

    1. orders that cannot be planned   2. late orders   3. total days late
    4. fewer levers (simpler change)    5. the earliest last finish

Nothing is saved until the planner applies a scenario. Applying re-checks that nothing
changed since the comparison (a fingerprint of orders, attendance and frozen weeks).
"""

import hashlib
from dataclasses import dataclass, field
from datetime import date, timedelta
from itertools import combinations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from app.clock import local_today
from app.extensions import db
from app.models.factory import LineAttendance, ProductionOrder, WorkCenter
from app.policies import require
from app.services import attendance, planning, planning_rules
from app.services.audit import record as audit
from app.services.business import DomainError, company_lock
from app.services.capacity import week_start

PERMISSION = "factory.plan"
OVERTIME_MINUTES = 120
OVERTIME_WEEKS = 4
DEFER_SLACK_DAYS = 14
LEVERS = {
    "lines": "Spread each late order over one more sewing line",
    "priority": "Move each late order to priority 1",
    "overtime": f"{OVERTIME_MINUTES} min overtime a day on every sewing line for "
    f"{OVERTIME_WEEKS} weeks",
    "defer": f"Drop orders with {DEFER_SLACK_DAYS}+ days to spare one priority step",
}


@dataclass
class Outcome:
    levers: tuple
    unplanned: int
    late: int
    late_days: int
    last_finish: date | None
    late_refs: list = field(default_factory=list)

    @property
    def key(self):
        return (
            self.unplanned,
            self.late,
            self.late_days,
            len(self.levers),
            self.last_finish or date.max,
        )


@dataclass
class Result:
    current: Outcome
    scenarios: list
    fingerprint: str

    @property
    def best(self):
        return self.scenarios[0] if self.scenarios else None


def fingerprint(company_id):
    """A digest of everything a scenario depends on, to refuse applying a stale one."""
    parts = []
    for row in db.session.execute(
        select(ProductionOrder.id, ProductionOrder.version, ProductionOrder.status)
        .where(ProductionOrder.organization_id == company_id)
        .order_by(ProductionOrder.id)
    ):
        parts.append(f"o{row.id}:{row.version}:{row.status}")
    for row in db.session.execute(
        select(LineAttendance.id, LineAttendance.version)
        .where(LineAttendance.organization_id == company_id)
        .order_by(LineAttendance.id)
    ):
        parts.append(f"a{row.id}:{row.version}")
    parts.extend(f"f{w.isoformat()}" for w in sorted(attendance.frozen_weeks(company_id)))
    # Planning rules change where orders may sew, so a rules change also makes it stale.
    rules = planning_rules.current(company_id)
    parts.append(f"r{rules.client_lines}:{rules.version}")
    for line_id, clients in sorted(planning_rules.line_clients(company_id).items(), key=str):
        parts.append(f"c{line_id}:{','.join(sorted(map(str, clients)))}")
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def _late(candidates, plans):
    late, unplanned = [], []
    for order in candidates:
        finish = plans[order.id].finish
        if finish is None:
            unplanned.append(order)
        elif finish > order.ex_factory_on:
            late.append(order)
    return late, unplanned


def _outcome(levers, candidates, plans):
    late, unplanned = _late(candidates, plans)
    finishes = [p.finish for p in plans.values() if p.finish]
    return Outcome(
        levers,
        len(unplanned),
        len(late),
        sum((plans[o.id].finish - o.ex_factory_on).days for o in late),
        max(finishes) if finishes else None,
        sorted(o.reference for o in late + unplanned),
    )


def _changes(levers, late_orders, candidates, plans, line_count):
    """{order id: {field: value}} for the order levers in a scenario."""
    overrides = {}
    late_ids = {o.id for o in late_orders}
    for order in candidates:
        values = {}
        if order.id in late_ids:
            if "lines" in levers and order.sewing_lines < min(20, line_count):
                values["sewing_lines"] = order.sewing_lines + 1
            if "priority" in levers and order.priority != 1:
                values["priority"] = 1
        elif "defer" in levers and order.priority < 5:
            finish = plans[order.id].finish
            if finish and (order.ex_factory_on - finish).days >= DEFER_SLACK_DAYS:
                values["priority"] = order.priority + 1
        if values:
            overrides[order.id] = values
    return overrides


def _overtime(levers, today):
    if "overtime" not in levers:
        return None
    return (OVERTIME_MINUTES, week_start(today) + timedelta(weeks=OVERTIME_WEEKS, days=-1))


def _line_count(company_id):
    return len(
        db.session.scalars(
            select(WorkCenter.id).where(
                WorkCenter.organization_id == company_id,
                WorkCenter.department == "sewing",
                WorkCenter.archived_at.is_(None),
            )
        ).all()
    )


def run(company_id, today=None):
    """Plan the current state and every combination of levers in memory; rank them."""
    today = today or local_today()
    require(company_id, "factory.read")
    plans, candidates, _ = planning.simulate(company_id, today)
    current = _outcome((), candidates, plans)
    late, unplanned = _late(candidates, plans)
    line_count = _line_count(company_id)
    scenarios = []
    names = list(LEVERS)
    for size in range(1, len(names) + 1):
        for levers in combinations(names, size):
            overrides = _changes(levers, late + unplanned, candidates, plans, line_count)
            if not overrides and "overtime" not in levers:
                continue
            trial, trial_candidates, _ = planning.simulate(
                company_id, today, overrides, _overtime(levers, today)
            )
            scenarios.append(_outcome(levers, trial_candidates, trial))
    scenarios.sort(key=lambda outcome: outcome.key)
    return Result(current, scenarios, fingerprint(company_id))


def apply(company_id, levers, expected, today=None):
    """Make a scenario's changes for real and re-plan. Returns the late orders left."""
    today = today or local_today()
    levers = tuple(name for name in LEVERS if name in levers)
    if not levers:
        raise DomainError("Choose a scenario to apply.")
    require(company_id, PERMISSION)
    try:
        company_lock(company_id)
        require(company_id, PERMISSION)
        if fingerprint(company_id) != expected:
            raise DomainError("The plan changed since this comparison; compare again.")
        plans, candidates, _ = planning.simulate(company_id, today)
        late, unplanned = _late(candidates, plans)
        overrides = _changes(levers, late + unplanned, candidates, plans, _line_count(company_id))
        if overrides:
            for order in db.session.scalars(
                select(ProductionOrder)
                .where(
                    ProductionOrder.organization_id == company_id,
                    ProductionOrder.id.in_(list(overrides)),
                )
                .with_for_update()
            ):
                for name, value in overrides[order.id].items():
                    setattr(order, name, value)
        weeks_changed = 0
        if "overtime" in levers:
            frozen = attendance.frozen_weeks(company_id)
            lines = db.session.scalars(
                select(WorkCenter).where(
                    WorkCenter.organization_id == company_id,
                    WorkCenter.department == "sewing",
                    WorkCenter.archived_at.is_(None),
                )
            ).all()
            for n in range(OVERTIME_WEEKS):
                monday = week_start(today) + timedelta(weeks=n)
                if monday in frozen:
                    continue
                for line in lines:
                    row = db.session.scalar(
                        select(LineAttendance)
                        .where(
                            LineAttendance.organization_id == company_id,
                            LineAttendance.work_center_id == line.id,
                            LineAttendance.week_start == monday,
                        )
                        .with_for_update()
                    )
                    if row is None:
                        row = LineAttendance(
                            organization_id=company_id,
                            work_center_id=line.id,
                            week_start=monday,
                            absent_operators=0,
                            overtime_minutes=0,
                            note="Overtime from the scenario optimizer",
                        )
                        db.session.add(row)
                    row.overtime_minutes = min(240, row.overtime_minutes + OVERTIME_MINUTES)
                    weeks_changed += 1
        db.session.flush()
        audit(
            company_id,
            "factory.scenario_applied",
            "production_orders",
            None,
            {"count": len(overrides), "quantity": weeks_changed, "step": ",".join(levers)},
        )
        result = planning.replan(company_id, today)
        db.session.commit()
    except (IntegrityError, StaleDataError) as exc:
        db.session.rollback()
        raise DomainError("The plan changed while applying; compare again.") from exc
    except Exception:
        db.session.rollback()
        raise
    left = 0
    for order in db.session.scalars(
        select(ProductionOrder).where(
            ProductionOrder.organization_id == company_id,
            ProductionOrder.id.in_(list(result)),
        )
    ):
        if order.planned_finish_on is None or order.planned_finish_on > order.ex_factory_on:
            left += 1
    return left
