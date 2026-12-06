
from datetime import date, datetime
from calendar import monthrange
from uuid import uuid4
import json

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.calendar_service import (
    get_operating_calendars,
    get_public_holidays,
    is_process_operating,
)

from app.services.availability_service import (
    get_employee_availability,
    get_approved_leaves,
    get_weekly_offs,
    get_approved_comp_offs,
)

from app.scheduler.candidate_generator import generate_candidates
from app.scheduler.solver import solve_monthly_roster


# --------------------------------------------------
# ADD EMPLOYEE, BRAND, PROCESS AND SHIFT DETAILS
# --------------------------------------------------

def add_assignment_details(db: Session, assignments: list):
    if not assignments:
        return assignments

    query = text("""
        SELECT
            e.employee_id,
            e.employee_name,
            e.pod_id,
            pod.pod_name,
            pod.pod_lead,
            lead.employee_name AS pod_lead_name,
            bp.brand_process_id,
            b.brand_name,
            p.process_name,
            s.shift_id,
            s.shift_name,
            s.start_time,
            s.end_time
        FROM employees e
        LEFT JOIN pods pod
            ON pod.pod_id = e.pod_id
        LEFT JOIN employees lead
            ON lead.employee_id = pod.pod_lead
        JOIN employee_eligibility ee
            ON ee.employee_id = e.employee_id
        JOIN brand_processes bp
            ON bp.brand_process_id = ee.brand_process_id
        JOIN brands b
            ON b.brand_id = bp.brand_id
        JOIN processes p
            ON p.process_id = bp.process_id
        CROSS JOIN shifts s
        WHERE e.is_active = TRUE
          AND ee.is_active = TRUE
          AND bp.is_active = TRUE
          AND s.is_active = TRUE
    """)

    rows = db.execute(query).mappings().all()

    details = {
        (
            row["employee_id"],
            row["brand_process_id"],
            row["shift_id"],
        ): dict(row)
        for row in rows
    }

    for assignment in assignments:
        key = (
            assignment["employee_id"],
            assignment["brand_process_id"],
            assignment["shift_id"],
        )

        info = details.get(key)

        if not info:
            raise ValueError(f"Assignment details not found for {key}")

        assignment.update({
            "employee_name": info["employee_name"],
            "pod_id": info["pod_id"],
            "pod_name": info["pod_name"],
            "pod_lead": info["pod_lead"],
            "pod_lead_name": info["pod_lead_name"],
            "brand_name": info["brand_name"],
            "process_name": info["process_name"],
            "shift_name": info["shift_name"],
            "start_time": str(info["start_time"]),
            "end_time": str(info["end_time"]),
        })

    return assignments

# --------------------------------------------------
# GENERATE MONTHLY ROSTER
# --------------------------------------------------

def generate_monthly_roster(db: Session, year: int, month: int):

    if month < 1 or month > 12:
        raise ValueError("Month must be between 1 and 12.")

    start_date = date(year, month, 1)
    end_date = date(year, month, monthrange(year, month)[1])

    # Load employees
    employees = [
        dict(row)
        for row in db.execute(text("""
            SELECT
                employee_id,
                max_shifts_per_week,
                max_shifts_per_month
            FROM employees
            WHERE is_active = TRUE
        """)).mappings().all()
    ]

    # Load active brand-process combinations
    brand_processes = [
        dict(row)
        for row in db.execute(text("""
            SELECT brand_process_id
            FROM brand_processes
            WHERE is_active = TRUE
        """)).mappings().all()
    ]

    # Load active shifts
    shifts = [
        dict(row)
        for row in db.execute(text("""
            SELECT shift_id
            FROM shifts
            WHERE is_active = TRUE
        """)).mappings().all()
    ]

    # Load coverage requirements
    coverage_rows = db.execute(text("""
        SELECT
            brand_process_id,
            shift_id,
            day_of_week,
            min_employees,
            required_employees
        FROM coverage_rules
    """)).mappings().all()

    coverage = {}

    for row in coverage_rows:
        key = (
            row["brand_process_id"],
            row["shift_id"],
            row["day_of_week"],
        )

        coverage[key] = {
            "min_employees": int(row["min_employees"]),
            "required_employees": int(row["required_employees"]),
        }

    # Load employee eligibility
    eligibility_rows = db.execute(text("""
        SELECT employee_id, brand_process_id
        FROM employee_eligibility
        WHERE is_active = TRUE
    """)).mappings().all()

    eligibility = {
        (row["employee_id"], row["brand_process_id"])
        for row in eligibility_rows
    }

    # Load availability and operating rules
    calendars = get_operating_calendars(db)
    holidays = get_public_holidays(db, start_date, end_date)
    availability = get_employee_availability(db, start_date, end_date)
    approved_leaves = get_approved_leaves(db, start_date, end_date)
    weekly_offs = get_weekly_offs(db)
    approved_comp_offs = get_approved_comp_offs(
        db, start_date, end_date
    )

    # Build monthly roster slots
    roster_slots = []

    weekday_names = {
        0: "Monday",
        1: "Tuesday",
        2: "Wednesday",
        3: "Thursday",
        4: "Friday",
        5: "Saturday",
        6: "Sunday",
    }

    for day_number in range(1, monthrange(year, month)[1] + 1):

        target_date = date(year, month, day_number)
        is_holiday = target_date in holidays
        weekday = weekday_names[target_date.weekday()]

        for bp in brand_processes:

            bp_id = bp["brand_process_id"]
            calendar = calendars.get(bp_id)

            if not is_process_operating(
                calendar, target_date, is_holiday
            ):
                continue

            for shift in shifts:

                shift_id = shift["shift_id"]

                rule = coverage.get(
                    (bp_id, shift_id, weekday)
                )

                if not rule:
                    continue

                roster_slots.append({
                    "date": target_date,
                    "brand_process_id": bp_id,
                    "shift_id": shift_id,
                    "min_employees": rule["min_employees"],
                    "required_employees": rule["required_employees"],
                })

    # Generate eligible candidates
    candidates = generate_candidates(
        employees=employees,
        roster_slots=roster_slots,
        eligibility=eligibility,
        availability=availability,
        approved_leaves=approved_leaves,
        weekly_offs=weekly_offs,
        approved_comp_offs=approved_comp_offs,
    )

    # Solve roster
    result = solve_monthly_roster(
        employees=employees,
        roster_slots=roster_slots,
        candidates=candidates,
    )

    # Add actual names to assignments
    if result["status"] in ("OPTIMAL", "FEASIBLE"):
        result["assignments"] = add_assignment_details(
            db,
            result["assignments"],
        )

    result["year"] = year
    result["month"] = month
    result["total_slots"] = len(roster_slots)
    result["pods"] = get_pod_details(db)
    return result


# --------------------------------------------------
# SAVE ROSTER VERSION
# --------------------------------------------------

def save_roster_version(
    db: Session,
    result: dict,
    year: int,
    month: int,
    created_by: str = "Manager",
):

    if result["status"] not in ("OPTIMAL", "FEASIBLE"):
        raise ValueError("Cannot save an unsuccessful roster.")

    start_date = date(year, month, 1)
    end_date = date(
        year,
        month,
        monthrange(year, month)[1],
    )

    roster_id = uuid4().hex[:10].upper()
    now = datetime.now()

    try:

        # Save roster
        db.execute(text("""
            INSERT INTO rosters (
                roster_id,
                roster_name,
                start_date,
                end_date,
                status,
                created_by,
                created_at
            )
            VALUES (
                :roster_id,
                :roster_name,
                :start_date,
                :end_date,
                :status,
                :created_by,
                :created_at
            )
        """), {
            "roster_id": roster_id,
            "roster_name": (
                f"Monthly Roster - {start_date.strftime('%B %Y')}"
            ),
            "start_date": start_date,
            "end_date": end_date,
            "status": "Draft",
            "created_by": created_by,
            "created_at": now,
        })

        # Save allocations
        for assignment in result["assignments"]:

            allocation_id = uuid4().hex[:10].upper()

            db.execute(text("""
                INSERT INTO roster_allocations (
                    allocation_id,
                    roster_id,
                    employee_id,
                    brand_process_id,
                    shift_id,
                    allocation_date,
                    allocation_status
                )
                VALUES (
                    :allocation_id,
                    :roster_id,
                    :employee_id,
                    :brand_process_id,
                    :shift_id,
                    :allocation_date,
                    :allocation_status
                )
            """), {
                "allocation_id": allocation_id,
                "roster_id": roster_id,
                "employee_id": assignment["employee_id"],
                "brand_process_id": assignment["brand_process_id"],
                "shift_id": assignment["shift_id"],
                "allocation_date": assignment["date"],
                "allocation_status": "Assigned",
            })

        # Save audit log
        db.execute(text("""
            INSERT INTO audit_logs (
                audit_id,
                entity_type,
                entity_id,
                action,
                changed_by,
                new_value,
                changed_at,
                remarks
            )
            VALUES (
                :audit_id,
                :entity_type,
                :entity_id,
                :action,
                :changed_by,
                :new_value,
                :changed_at,
                :remarks
            )
        """), {
            "audit_id": uuid4().hex[:10].upper(),
            "entity_type": "roster",
            "entity_id": roster_id,
            "action": "CREATED",
            "changed_by": created_by,
            "new_value": json.dumps({
                "year": year,
                "month": month,
                "assignments": len(result["assignments"]),
            }),
            "changed_at": now,
            "remarks": "Monthly roster generated",
        })

        db.commit()

        return {
            "roster_id": roster_id,
            "status": "Draft",
            "total_assignments": len(result["assignments"]),
            "message": "Roster version saved successfully.",
        }

    except Exception:
        db.rollback()
        raise

def get_pod_details(db: Session):
    rows = db.execute(text("""
        SELECT
            p.pod_id,
            p.pod_lead,
            lead.employee_name AS pod_lead_name,
            member.employee_id,
            member.employee_name
        FROM pods p
        LEFT JOIN employees lead
            ON lead.employee_id = p.pod_lead
        LEFT JOIN employees member
            ON member.pod_id = p.pod_id
            AND member.is_active = TRUE
        WHERE p.is_active = TRUE
        ORDER BY p.pod_id, member.employee_name
    """)).mappings().all()

    pods = {}

    for row in rows:
        pod_id = row["pod_id"]

        if pod_id not in pods:
            pods[pod_id] = {
                "pod_id": pod_id,
                "pod_lead_id": row["pod_lead"],
                "pod_lead_name": row["pod_lead_name"],
                "employees": [],
            }

        if row["employee_id"]:
            pods[pod_id]["employees"].append({
                "employee_id": row["employee_id"],
                "employee_name": row["employee_name"],
            })

    return list(pods.values())
