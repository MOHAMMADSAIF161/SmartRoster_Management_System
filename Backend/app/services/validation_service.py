from calendar import monthrange
from collections import Counter, defaultdict
from datetime import date, datetime
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.calendar_service import (
    get_operating_calendars,
    get_public_holidays,
    is_process_operating,
)


def _rows(db: Session, query: str, params: dict | None = None):
    return [dict(r) for r in db.execute(text(query), params or {}).mappings().all()]


def validate_roster(db: Session, roster_id: str, persist: bool = True):
    roster = db.execute(text("""
        SELECT roster_id, start_date, end_date, status
        FROM rosters WHERE roster_id=:roster_id
    """), {"roster_id": roster_id}).mappings().first()
    if not roster:
        raise ValueError("Roster not found.")

    start_date, end_date = roster["start_date"], roster["end_date"]
    assignments = _rows(db, """
        SELECT ra.allocation_id, ra.employee_id, e.employee_name,
               e.is_active AS employee_active,
               e.max_shifts_per_week, e.max_shifts_per_month,
               ra.brand_process_id, ra.shift_id, ra.allocation_date,
               ra.allocation_status, bp.is_active AS brand_process_active,
               ee.eligibility_id, s.shift_name
        FROM roster_allocations ra
        JOIN employees e ON e.employee_id=ra.employee_id
        JOIN brand_processes bp ON bp.brand_process_id=ra.brand_process_id
        JOIN shifts s ON s.shift_id=ra.shift_id
        LEFT JOIN employee_eligibility ee
          ON ee.employee_id=ra.employee_id
         AND ee.brand_process_id=ra.brand_process_id
         AND ee.is_active=TRUE
        WHERE ra.roster_id=:roster_id
          AND ra.allocation_status='Assigned'
        ORDER BY ra.allocation_date, ra.employee_id
    """, {"roster_id": roster_id})

    employees = {r["employee_id"]: r for r in _rows(db, """
        SELECT employee_id, employee_name, is_active,
               max_shifts_per_week, max_shifts_per_month
        FROM employees
    """)}
    eligibility = {
        (r["employee_id"], r["brand_process_id"])
        for r in _rows(db, """
            SELECT employee_id, brand_process_id FROM employee_eligibility
            WHERE is_active=TRUE
        """)
    }
    availability_rows = _rows(db, """
        SELECT employee_id, available_date, shift_id, is_available
        FROM availability WHERE available_date BETWEEN :start_date AND :end_date
    """, {"start_date": start_date, "end_date": end_date})
    availability = {(r["employee_id"], r["available_date"], r["shift_id"]): bool(r["is_available"])
                    for r in availability_rows}
    leaves = _rows(db, """
        SELECT employee_id, start_date, end_date FROM leaves
        WHERE status='Approved' AND start_date <= :end_date AND end_date >= :start_date
    """, {"start_date": start_date, "end_date": end_date})
    weekly_off_rows = _rows(db, """
        SELECT employee_id, day_of_week FROM weekly_offs WHERE is_active=TRUE
    """)
    weekly_offs = defaultdict(set)
    for r in weekly_off_rows:
        weekly_offs[r["employee_id"]].add(str(r["day_of_week"]).strip().lower())
    comp_offs = {
        (r["employee_id"], r["comp_off_date"])
        for r in _rows(db, """
            SELECT employee_id, comp_off_date FROM comp_offs
            WHERE status='Approved' AND comp_off_date BETWEEN :start_date AND :end_date
        """, {"start_date": start_date, "end_date": end_date})
    }

    conflicts = []
    def add(kind, severity, description, employee_id=None, allocation_date=None):
        conflicts.append({
            "conflict_type": kind,
            "severity": severity,
            "description": description,
            "employee_id": employee_id,
            "date": allocation_date,
        })

    daily = defaultdict(list)
    weekly = defaultdict(list)
    monthly = defaultdict(list)
    coverage = Counter()
    for a in assignments:
        emp_id, day = a["employee_id"], a["allocation_date"]
        daily[(emp_id, day)].append(a)
        iso = day.isocalendar()
        weekly[(emp_id, iso.year, iso.week)].append(a)
        monthly[emp_id].append(a)
        coverage[(a["brand_process_id"], a["shift_id"], day)] += 1

        if not a["employee_active"]:
            add("INACTIVE_EMPLOYEE", "CRITICAL", f"{a['employee_name']} is inactive but has an assignment on {day}.", emp_id, day)
        if not a["brand_process_active"]:
            add("INACTIVE_BRAND_PROCESS", "HIGH", f"Assignment uses an inactive brand-process mapping on {day}.", emp_id, day)
        if (emp_id, a["brand_process_id"]) not in eligibility:
            add("ELIGIBILITY_VIOLATION", "CRITICAL", f"{a['employee_name']} is not eligible for this brand/process.", emp_id, day)
        if availability.get((emp_id, day, a["shift_id"])) is False:
            add("UNAVAILABLE_EMPLOYEE", "CRITICAL", f"{a['employee_name']} is marked unavailable for {a['shift_name']} on {day}.", emp_id, day)
        if any(l["employee_id"] == emp_id and l["start_date"] <= day <= l["end_date"] for l in leaves):
            add("APPROVED_LEAVE_CONFLICT", "CRITICAL", f"{a['employee_name']} has approved leave on {day}.", emp_id, day)
        weekday = day.strftime("%A").lower()
        if weekday in weekly_offs.get(emp_id, set()):
            add("WEEKLY_OFF_CONFLICT", "HIGH", f"{a['employee_name']} is assigned on their weekly off ({day}).", emp_id, day)
        if (emp_id, day) in comp_offs:
            add("COMP_OFF_CONFLICT", "HIGH", f"{a['employee_name']} has an approved comp-off on {day}.", emp_id, day)

    for (emp_id, day), rows in daily.items():
        if len(rows) > 1:
            add("DOUBLE_BOOKING", "CRITICAL", f"{employees[emp_id]['employee_name']} has {len(rows)} assignments on {day}.", emp_id, day)

    for (emp_id, year, week), rows in weekly.items():
        limit = int(employees[emp_id]["max_shifts_per_week"])
        if len(rows) > limit:
            add("WEEKLY_SHIFT_LIMIT", "HIGH", f"{employees[emp_id]['employee_name']} has {len(rows)} shifts in ISO week {year}-W{week:02d}; limit is {limit}.", emp_id)

    for emp_id, rows in monthly.items():
        limit = int(employees[emp_id]["max_shifts_per_month"])
        if len(rows) > limit:
            add("MONTHLY_SHIFT_LIMIT", "HIGH", f"{employees[emp_id]['employee_name']} has {len(rows)} shifts in this roster month; limit is {limit}.", emp_id)

    # Check minimum coverage only on days/processes that are configured to operate.
    calendars = get_operating_calendars(db)
    holidays = get_public_holidays(db, start_date, end_date)
    bp_rows = _rows(db, "SELECT brand_process_id FROM brand_processes WHERE is_active=TRUE")
    shifts = _rows(db, "SELECT shift_id, shift_name FROM shifts WHERE is_active=TRUE")
    rules = _rows(db, """
        SELECT brand_process_id, shift_id, day_of_week, min_employees, required_employees
        FROM coverage_rules
    """)
    rule_map = {(r["brand_process_id"], r["shift_id"], str(r["day_of_week"]).lower()): r for r in rules}
    for day_num in range(1, (end_date - start_date).days + 2):
        day = start_date.fromordinal(start_date.toordinal() + day_num - 1)
        if day > end_date:
            break
        for bp in bp_rows:
            bp_id = bp["brand_process_id"]
            if not is_process_operating(calendars.get(bp_id), day, day in holidays):
                continue
            for shift in shifts:
                rule = rule_map.get((bp_id, shift["shift_id"], day.strftime("%A").lower()))
                if not rule:
                    continue
                assigned = coverage[(bp_id, shift["shift_id"], day)]
                minimum, required = int(rule["min_employees"]), int(rule["required_employees"])
                if assigned < minimum:
                    add("COVERAGE_GAP", "CRITICAL", f"{bp_id} / {shift['shift_name']} on {day}: {assigned} assigned; minimum required is {minimum}.", allocation_date=day)
                if assigned > required:
                    add("OVER_COVERAGE", "MEDIUM", f"{bp_id} / {shift['shift_name']} on {day}: {assigned} assigned; maximum required is {required}.", allocation_date=day)

    if persist:
        try:
            db.execute(text("DELETE FROM roster_conflicts WHERE roster_id=:roster_id"), {"roster_id": roster_id})
            for c in conflicts:
                db.execute(text("""
                    INSERT INTO roster_conflicts
                      (conflict_id, roster_id, employee_id, conflict_type, severity, description, status, detected_at)
                    VALUES
                      (:id, :roster_id, :employee_id, :kind, :severity, :description, 'OPEN', :detected_at)
                """), {
                    "id": uuid4().hex[:10].upper(), "roster_id": roster_id,
                    "employee_id": c["employee_id"], "kind": c["conflict_type"],
                    "severity": c["severity"], "description": c["description"],
                    "detected_at": datetime.now(),
                })
            db.commit()
        except Exception:
            db.rollback()
            raise

    critical = sum(c["severity"] == "CRITICAL" for c in conflicts)
    high = sum(c["severity"] == "HIGH" for c in conflicts)
    return {
        "roster_id": roster_id,
        "validation_status": "PASS" if not conflicts else "ISSUES_FOUND",
        "total_assignments": len(assignments),
        "total_conflicts": len(conflicts),
        "critical": critical,
        "high": high,
        "medium": len(conflicts) - critical - high,
        "conflicts": conflicts,
    }
