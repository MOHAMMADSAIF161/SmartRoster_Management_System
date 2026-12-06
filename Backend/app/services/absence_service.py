
from datetime import date, timedelta, datetime
from uuid import uuid4
import json
from ortools.sat.python import cp_model
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.availability_service import (
    get_employee_availability,
    get_approved_leaves,
    get_weekly_offs,
    get_approved_comp_offs,
)
from app.scheduler.candidate_generator import generate_candidates


def replace_absent_employee(
    db: Session,
    roster_id: str,
    employee_id: str,
    start_date: date,
    end_date: date,
    created_by: str = "Manager",
):
    try:
        if end_date < start_date:
            raise ValueError("End date cannot be before start date.")

        # 1. Validate roster and requested date range.
        roster = db.execute(text("""
            SELECT roster_id, start_date, end_date
            FROM rosters
            WHERE roster_id = :roster_id
        """), {"roster_id": roster_id}).mappings().first()

        if not roster:
            raise ValueError("Roster not found.")

        if (
            start_date < roster["start_date"]
            or end_date > roster["end_date"]
        ):
            raise ValueError("Absence range must be within the roster period.")

        # 2. Fetch only affected assignments.
        affected = db.execute(text("""
            SELECT
                allocation_id,
                employee_id,
                brand_process_id,
                shift_id,
                allocation_date
            FROM roster_allocations
            WHERE roster_id = :roster_id
              AND employee_id = :employee_id
              AND allocation_date BETWEEN :start_date AND :end_date
              AND allocation_status = 'Assigned'
            ORDER BY allocation_date, shift_id, brand_process_id
        """), {
            "roster_id": roster_id,
            "employee_id": employee_id,
            "start_date": start_date,
            "end_date": end_date,
        }).mappings().all()

        if not affected:
            raise ValueError(
                "This employee has no assigned shifts in the selected date range."
            )

        # 3. Load active replacement employees.
        employees = [
            dict(row)
            for row in db.execute(text("""
                SELECT
                    employee_id,
                    max_shifts_per_week,
                    max_shifts_per_month
                FROM employees
                WHERE is_active = TRUE
                  AND employee_id != :employee_id
            """), {
                "employee_id": employee_id
            }).mappings().all()
        ]

        employee_map = {
            emp["employee_id"]: emp for emp in employees
        }

        # 4. Load eligibility.
        eligibility_rows = db.execute(text("""
            SELECT employee_id, brand_process_id
            FROM employee_eligibility
            WHERE is_active = TRUE
        """)).mappings().all()

        eligibility = {
            (row["employee_id"], row["brand_process_id"])
            for row in eligibility_rows
        }

        # 5. Load availability restrictions for the date range.
        availability = get_employee_availability(
            db, start_date, end_date
        )
        approved_leaves = get_approved_leaves(
            db, start_date, end_date
        )
        weekly_offs = get_weekly_offs(db)
        approved_comp_offs = get_approved_comp_offs(
            db, start_date, end_date
        )

        # 6. Create replacement slots.
        slots = [
            {
                "date": row["allocation_date"],
                "brand_process_id": row["brand_process_id"],
                "shift_id": row["shift_id"],
            }
            for row in affected
        ]

        candidates_by_slot = generate_candidates(
            employees=employees,
            roster_slots=slots,
            eligibility=eligibility,
            availability=availability,
            approved_leaves=approved_leaves,
            weekly_offs=weekly_offs,
            approved_comp_offs=approved_comp_offs,
        )

        # 7. Load existing assignments for workload and double-booking checks.
        existing = db.execute(text("""
            SELECT employee_id, allocation_date
            FROM roster_allocations
            WHERE roster_id = :roster_id
              AND allocation_status = 'Assigned'
        """), {
            "roster_id": roster_id
        }).mappings().all()

        weekly_counts = {}
        monthly_counts = {}
        busy_days = set()

        for row in existing:
            emp_id = row["employee_id"]
            assigned_date = row["allocation_date"]

            busy_days.add((emp_id, assigned_date))

            iso_year, iso_week, _ = assigned_date.isocalendar()
            week_key = (emp_id, iso_year, iso_week)
            weekly_counts[week_key] = (
                weekly_counts.get(week_key, 0) + 1
            )

            month_key = (emp_id, assigned_date.year, assigned_date.month)
            monthly_counts[month_key] = (
                monthly_counts.get(month_key, 0) + 1
            )

        # 8. Build candidate variables for all affected assignments.
        model = cp_model.CpModel()
        variables = {}
        slot_candidates = {}

        for index, slot in enumerate(slots):
            target_date = slot["date"]
            candidates = candidates_by_slot.get(index, [])

            valid_candidates = []

            for candidate_id in candidates:
                # Do not assign someone who already works that day.
                if (candidate_id, target_date) in busy_days:
                    continue

                valid_candidates.append(candidate_id)

            if not valid_candidates:
                raise ValueError(
                    f"No eligible replacement available for "
                    f"{slot['brand_process_id']} / {slot['shift_id']} "
                    f"on {target_date}."
                )

            slot_candidates[index] = valid_candidates

            for candidate_id in valid_candidates:
                variables[(index, candidate_id)] = model.NewBoolVar(
                    f"assign_{index}_{candidate_id}"
                )

            # Every affected assignment must get exactly one replacement.
            model.Add(
                sum(
                    variables[(index, emp_id)]
                    for emp_id in valid_candidates
                ) == 1
            )

        # 9. Prevent one employee from receiving multiple shifts on a date.
        employee_dates = {}

        for (index, candidate_id), variable in variables.items():
            target_date = slots[index]["date"]
            key = (candidate_id, target_date)
            employee_dates.setdefault(key, []).append(variable)

        for key, employee_vars in employee_dates.items():
            model.Add(sum(employee_vars) <= 1)

        # 10. Enforce weekly and monthly workload limits.
        employee_weeks = {}
        employee_months = {}

        for (index, candidate_id), variable in variables.items():
            target_date = slots[index]["date"]

            iso_year, iso_week, _ = target_date.isocalendar()
            week_key = (candidate_id, iso_year, iso_week)

            month_key = (
                candidate_id,
                target_date.year,
                target_date.month,
            )

            employee_weeks.setdefault(week_key, []).append(variable)
            employee_months.setdefault(month_key, []).append(variable)

        for key, new_assignments in employee_weeks.items():
            candidate_id = key[0]
            limit = employee_map[candidate_id]["max_shifts_per_week"] or 5
            already_assigned = weekly_counts.get(key, 0)

            model.Add(
                sum(new_assignments) <= max(0, limit - already_assigned)
            )

        for key, new_assignments in employee_months.items():
            candidate_id = key[0]
            limit = employee_map[candidate_id]["max_shifts_per_month"] or 22
            already_assigned = monthly_counts.get(key, 0)

            model.Add(
                sum(new_assignments) <= max(0, limit - already_assigned)
            )

        # 11. Minimize replacement workload.
        objective_terms = []

        for (index, candidate_id), variable in variables.items():
            target_date = slots[index]["date"]

            iso_year, iso_week, _ = target_date.isocalendar()

            current_week_load = weekly_counts.get(
                (candidate_id, iso_year, iso_week), 0
            )

            current_month_load = monthly_counts.get(
                (candidate_id, target_date.year, target_date.month), 0
            )

            cost = current_week_load * 100 + current_month_load

            objective_terms.append(cost * variable)

        model.Minimize(sum(objective_terms))

        # 12. Solve all replacements together.
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 15
        solver.parameters.num_search_workers = 8

        status = solver.Solve(model)

        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            raise ValueError(
                "No valid replacement combination is available "
                "for the selected date range."
            )

        # 13. Collect selected replacements.
        replacements = []

        for (index, candidate_id), variable in variables.items():
            if solver.Value(variable) == 1:
                assignment = affected[index]

                replacements.append({
                    "allocation_id": assignment["allocation_id"],
                    "old_employee_id": employee_id,
                    "new_employee_id": candidate_id,
                    "brand_process_id": assignment["brand_process_id"],
                    "shift_id": assignment["shift_id"],
                    "date": assignment["allocation_date"].isoformat(),
                })

        if len(replacements) != len(affected):
            raise ValueError("Not all assignments received replacements.")

        # 14. Record the approved absence range.
        leave_id = uuid4().hex[:10].upper()

        db.execute(text("""
            INSERT INTO leaves (
                leave_id,
                employee_id,
                start_date,
                end_date,
                leave_type,
                status
            )
            VALUES (
                :leave_id,
                :employee_id,
                :start_date,
                :end_date,
                'Unplanned Absence',
                'Approved'
            )
        """), {
            "leave_id": leave_id,
            "employee_id": employee_id,
            "start_date": start_date,
            "end_date": end_date,
        })

        # 15. Update only affected allocation records.
        for item in replacements:
            db.execute(text("""
                UPDATE roster_allocations
                SET employee_id = :new_employee_id
                WHERE allocation_id = :allocation_id
                  AND roster_id = :roster_id
                  AND allocation_status = 'Assigned'
            """), {
                "new_employee_id": item["new_employee_id"],
                "allocation_id": item["allocation_id"],
                "roster_id": roster_id,
            })

        # 16. Save audit history.
        db.execute(text("""
            INSERT INTO audit_logs (
                audit_id,
                entity_type,
                entity_id,
                action,
                changed_by,
                old_value,
                new_value,
                changed_at,
                remarks
            )
            VALUES (
                :audit_id,
                'roster_allocation',
                :entity_id,
                'ABSENCE_REPLACEMENT',
                :changed_by,
                :old_value,
                :new_value,
                :changed_at,
                :remarks
            )
        """), {
            "audit_id": uuid4().hex[:10].upper(),
            "entity_id": roster_id,
            "changed_by": created_by,
            "old_value": json.dumps({
                "employee_id": employee_id,
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
            }),
            "new_value": json.dumps(replacements),
            "changed_at": datetime.now(),
            "remarks": "Date-range absence replacement",
        })

        db.commit()

        return {
            "status": "SUCCESS",
            "roster_id": roster_id,
            "absent_employee_id": employee_id,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "replacements": replacements,
            "total_replacements": len(replacements),
            "solver_status": (
                "OPTIMAL" if status == cp_model.OPTIMAL else "FEASIBLE"
            ),
            "message": "Date-range absence replacements saved successfully.",
        }

    except Exception:
        db.rollback()
        raise


def get_absence_replacement_history(db: Session):
    """Return one history row for every replacement saved by replace_absent_employee."""
    from app.services.roster_service import add_assignment_details

    audit_rows = db.execute(text("""
        SELECT
            audit_id,
            entity_id AS roster_id,
            old_value,
            new_value,
            changed_at,
            changed_by
        FROM audit_logs
        WHERE action = 'ABSENCE_REPLACEMENT'
        ORDER BY changed_at DESC
    """)).mappings().all()

    history = []
    for audit in audit_rows:
        try:
            old_data = audit["old_value"]
            new_data = audit["new_value"]
            if isinstance(old_data, str):
                old_data = json.loads(old_data)
            if isinstance(new_data, str):
                new_data = json.loads(new_data)
            old_data = old_data or {}
            new_data = new_data or []
        except (TypeError, ValueError):
            continue

        absent_id = old_data.get("employee_id")
        start_date = old_data.get("start_date")
        end_date = old_data.get("end_date")

        replacement_assignments = []
        for item in new_data:
            replacement_assignments.append({
                "allocation_id": item.get("allocation_id"),
                "employee_id": item.get("new_employee_id"),
                "brand_process_id": item.get("brand_process_id"),
                "shift_id": item.get("shift_id"),
                "date": item.get("date"),
            })

        # Reuse the roster enrichment helper for employee, brand, process and shift labels.
        enriched = add_assignment_details(db, replacement_assignments) if replacement_assignments else []

        absent_row = db.execute(text("""
            SELECT employee_name
            FROM employees
            WHERE employee_id = :employee_id
        """), {"employee_id": absent_id}).mappings().first()
        absent_name = absent_row["employee_name"] if absent_row else absent_id

        for item, detail in zip(new_data, enriched):
            replacement_id = item.get("new_employee_id")
            history.append({
                "history_id": f'{audit["audit_id"]}-{item.get("allocation_id", "")}',
                "allocation_id": item.get("allocation_id"),
                "roster_id": audit["roster_id"],
                "absent_employee_id": absent_id,
                "absent_employee_name": absent_name,
                "replacement_employee_id": replacement_id,
                "replacement_employee_name": detail.get("employee_name", replacement_id),
                "start_date": start_date,
                "end_date": end_date,
                "date": item.get("date"),
                "brand_process_id": item.get("brand_process_id"),
                "brand_name": detail.get("brand_name"),
                "process_name": detail.get("process_name"),
                "shift_id": item.get("shift_id"),
                "shift_name": detail.get("shift_name"),
                "recorded_at": audit["changed_at"].isoformat() if audit["changed_at"] else None,
                "changed_by": audit["changed_by"],
            })

    return {
        "status": "SUCCESS",
        "total_records": len(history),
        "history": history,
    }
