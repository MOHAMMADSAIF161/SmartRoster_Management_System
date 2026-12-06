
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.services.roster_service import (
    generate_monthly_roster,
    save_roster_version,
)
from datetime import date
from pydantic import BaseModel
from sqlalchemy import text

from app.services.roster_service import (
    generate_monthly_roster,
    save_roster_version,
    add_assignment_details,
    get_pod_details,
)
from app.services.absence_service import replace_absent_employee
from app.services.validation_service import validate_roster
router = APIRouter(
    prefix="/roster",
    tags=["Roster Management"]
)


@router.get("/audit-logs")
def get_audit_logs(limit: int = 500, db: Session = Depends(get_db)):
    """Return the latest roster and master-data audit events."""
    try:
        limit = max(1, min(limit, 1000))
        rows = db.execute(
            text("""
                SELECT audit_id, entity_type, entity_id, action, changed_by,
                       old_value, new_value, changed_at, remarks
                FROM audit_logs
                ORDER BY changed_at DESC
                LIMIT :limit
            """),
            {"limit": limit},
        ).mappings().all()
        return {"logs": [dict(row) for row in rows], "count": len(rows)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not load audit logs: {exc}")


@router.post("/generate/{year}/{month}")
def generate_roster(
    year: int,
    month: int,
    db: Session = Depends(get_db)
):
    try:
        result = generate_monthly_roster(
            db=db,
            year=year,
            month=month
        )

        if result["status"] not in ("OPTIMAL", "FEASIBLE"):
            return result

        saved_roster = save_roster_version(
            db=db,
            result=result,
            year=year,
            month=month,
            created_by="Manager"
        )

        result["saved_roster"] = saved_roster

        return result

    except ValueError as e:
        raise HTTPException(
            status_code=400,
            detail=str(e)
        )

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )
class AbsenceRequest(BaseModel):
    roster_id: str
    employee_id: str
    start_date:date
    end_date: date


@router.post("/replace-absence")
def replace_absence(
    request: AbsenceRequest,
    db: Session = Depends(get_db)
):
    try:
        roster_status = db.execute(text("SELECT status FROM rosters WHERE roster_id=:id"), {"id": request.roster_id}).scalar()
        if roster_status is None:
            raise HTTPException(status_code=404, detail="Roster not found.")
        if str(roster_status).lower() == "published":
            raise HTTPException(status_code=409, detail="This roster is published. Create a controlled revision before changing assignments.")
        return replace_absent_employee(
            db=db,
            roster_id=request.roster_id,
            employee_id=request.employee_id,
            start_date=request.start_date,
            end_date=request.end_date,
            created_by="Manager"
        )

    except ValueError as e:
        raise HTTPException(
            status_code=400,
            detail=str(e)
        )

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )
@router.get("/latest")
def get_latest_roster(db: Session = Depends(get_db)):
    roster = db.execute(text("""
        SELECT
            roster_id,
            roster_name,
            start_date,
            end_date,
            status,
            created_by,
            created_at
        FROM rosters
        ORDER BY created_at DESC
        LIMIT 1
    """)).mappings().first()

    if not roster:
        return {
            "status": "NO_ROSTER",
            "assignments": [],
            "pods": [],
            "saved_roster": None
        }

    assignments = [
        dict(row)
        for row in db.execute(text("""
            SELECT
                allocation_id,
                employee_id,
                brand_process_id,
                shift_id,
                allocation_date AS date
            FROM roster_allocations
            WHERE roster_id = :roster_id
              AND allocation_status = 'Assigned'
            ORDER BY allocation_date
        """), {
            "roster_id": roster["roster_id"]
        }).mappings().all()
    ]

    assignments = add_assignment_details(db, assignments)

    return {
        "status": roster["status"],
        "year": roster["start_date"].year,
        "month": roster["start_date"].month,
        "assignments": assignments,
        "pods": get_pod_details(db),
        "saved_roster": {
            "roster_id": roster["roster_id"],
            "status": roster["status"],
            "total_assignments": len(assignments),
            "roster_name": roster["roster_name"]
        }
    }

@router.post("/{roster_id}/validate")
def run_roster_validation(roster_id: str, db: Session = Depends(get_db)):
    try:
        return validate_roster(db=db, roster_id=roster_id, persist=True)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{roster_id}/conflicts")
def get_roster_conflicts(roster_id: str, db: Session = Depends(get_db)):
    exists = db.execute(text("SELECT roster_id FROM rosters WHERE roster_id=:id"), {"id": roster_id}).first()
    if not exists:
        raise HTTPException(status_code=404, detail="Roster not found.")
    rows = db.execute(text("""
        SELECT conflict_id, employee_id, conflict_type, severity, description, status, detected_at
        FROM roster_conflicts WHERE roster_id=:id ORDER BY
          CASE severity WHEN 'CRITICAL' THEN 1 WHEN 'HIGH' THEN 2 ELSE 3 END, detected_at DESC
    """), {"id": roster_id}).mappings().all()
    return {"roster_id": roster_id, "conflicts": [dict(row) for row in rows]}


class ManualAssignmentEdit(BaseModel):
    new_employee_id: str
    changed_by: str = "Manager"
    remarks: str = "Manual roster reassignment"


@router.put("/{roster_id}/allocations/{allocation_id}")
def manually_edit_assignment(
    roster_id: str,
    allocation_id: str,
    request: ManualAssignmentEdit,
    db: Session = Depends(get_db),
):
    """Reassign one roster allocation after checking employee constraints."""
    from datetime import datetime
    from uuid import uuid4
    import json

    try:
        roster = db.execute(text("""
            SELECT roster_id, start_date, end_date
            FROM rosters WHERE roster_id=:roster_id
        """), {"roster_id": roster_id}).mappings().first()
        if not roster:
            raise HTTPException(status_code=404, detail="Roster not found.")
        roster_status = db.execute(text("SELECT status FROM rosters WHERE roster_id=:id"), {"id": roster_id}).scalar()
        if str(roster_status).lower() == "published":
            raise HTTPException(status_code=409, detail="This roster is published. Create a controlled revision before editing assignments.")

        allocation = db.execute(text("""
            SELECT allocation_id, employee_id, brand_process_id, shift_id, allocation_date
            FROM roster_allocations
            WHERE allocation_id=:allocation_id AND roster_id=:roster_id
              AND allocation_status='Assigned'
            FOR UPDATE
        """), {"allocation_id": allocation_id, "roster_id": roster_id}).mappings().first()
        if not allocation:
            raise HTTPException(status_code=404, detail="Assigned allocation not found in this roster.")

        new_id = request.new_employee_id.strip()
        old_id = allocation["employee_id"]
        if not new_id:
            raise HTTPException(status_code=400, detail="Select a replacement employee.")
        if new_id == old_id:
            raise HTTPException(status_code=400, detail="The selected employee is already assigned.")

        employee = db.execute(text("""
            SELECT employee_id, employee_name, is_active, max_shifts_per_week, max_shifts_per_month
            FROM employees WHERE employee_id=:employee_id
        """), {"employee_id": new_id}).mappings().first()
        if not employee or not employee["is_active"]:
            raise HTTPException(status_code=400, detail="Replacement employee does not exist or is inactive.")

        eligible = db.execute(text("""
            SELECT 1 FROM employee_eligibility
            WHERE employee_id=:employee_id AND brand_process_id=:bp_id AND is_active=TRUE
            LIMIT 1
        """), {"employee_id": new_id, "bp_id": allocation["brand_process_id"]}).first()
        if not eligible:
            raise HTTPException(status_code=400, detail="Employee is not eligible for this brand/process.")

        available = db.execute(text("""
            SELECT is_available FROM availability
            WHERE employee_id=:employee_id AND available_date=:target_date AND shift_id=:shift_id
            LIMIT 1
        """), {"employee_id": new_id, "target_date": allocation["allocation_date"], "shift_id": allocation["shift_id"]}).first()
        if available and not bool(available[0]):
            raise HTTPException(status_code=400, detail="Employee is marked unavailable for this date and shift.")

        day = allocation["allocation_date"]
        leave = db.execute(text("""
            SELECT 1 FROM leaves WHERE employee_id=:employee_id AND status='Approved'
              AND start_date <= :target_date AND end_date >= :target_date LIMIT 1
        """), {"employee_id": new_id, "target_date": day}).first()
        if leave:
            raise HTTPException(status_code=400, detail="Employee has approved leave on this date.")

        weekly_off = db.execute(text("""
            SELECT day_of_week FROM weekly_offs WHERE employee_id=:employee_id AND is_active=TRUE
        """), {"employee_id": new_id}).mappings().all()
        weekday = day.strftime("%A").lower()
        if any(str(row["day_of_week"]).strip().lower() == weekday for row in weekly_off):
            raise HTTPException(status_code=400, detail=f"Employee has a weekly off on {weekday.title()}.")

        comp_off = db.execute(text("""
            SELECT 1 FROM comp_offs WHERE employee_id=:employee_id
              AND comp_off_date=:target_date AND status='Approved' LIMIT 1
        """), {"employee_id": new_id, "target_date": day}).first()
        if comp_off:
            raise HTTPException(status_code=400, detail="Employee has an approved comp-off on this date.")

        duplicate = db.execute(text("""
            SELECT 1 FROM roster_allocations
            WHERE roster_id=:roster_id AND employee_id=:employee_id
              AND allocation_date=:target_date AND allocation_status='Assigned'
              AND allocation_id<>:allocation_id LIMIT 1
        """), {"roster_id": roster_id, "employee_id": new_id, "target_date": day, "allocation_id": allocation_id}).first()
        if duplicate:
            raise HTTPException(status_code=400, detail="Employee already has another assignment on this date.")

        week_start = day.fromordinal(day.toordinal() - day.weekday())
        week_end = day.fromordinal(week_start.toordinal() + 6)
        weekly_count = db.execute(text("""
            SELECT COUNT(*) FROM roster_allocations
            WHERE roster_id=:roster_id AND employee_id=:employee_id
              AND allocation_status='Assigned'
              AND allocation_date BETWEEN :week_start AND :week_end
        """), {"roster_id": roster_id, "employee_id": new_id, "week_start": week_start, "week_end": week_end}).scalar() or 0
        monthly_count = db.execute(text("""
            SELECT COUNT(*) FROM roster_allocations
            WHERE roster_id=:roster_id AND employee_id=:employee_id
              AND allocation_status='Assigned' AND allocation_id<>:allocation_id
        """), {"roster_id": roster_id, "employee_id": new_id, "allocation_id": allocation_id}).scalar() or 0
        if weekly_count >= int(employee["max_shifts_per_week"] or 5):
            raise HTTPException(status_code=400, detail="Employee has reached the weekly shift limit.")
        if monthly_count >= int(employee["max_shifts_per_month"] or 22):
            raise HTTPException(status_code=400, detail="Employee has reached the monthly shift limit.")

        db.execute(text("""
            UPDATE roster_allocations SET employee_id=:new_employee_id
            WHERE allocation_id=:allocation_id AND roster_id=:roster_id
        """), {"new_employee_id": new_id, "allocation_id": allocation_id, "roster_id": roster_id})
        db.execute(text("""
            INSERT INTO audit_logs
              (audit_id, entity_type, entity_id, action, changed_by, old_value, new_value, changed_at, remarks)
            VALUES (:audit_id, 'roster_allocation', :entity_id, 'MANUAL_REASSIGNMENT',
                    :changed_by, :old_value, :new_value, :changed_at, :remarks)
        """), {
            "audit_id": uuid4().hex[:10].upper(),
            "entity_id": allocation_id,
            "changed_by": request.changed_by or "Manager",
            "old_value": json.dumps({"employee_id": old_id}),
            "new_value": json.dumps({"employee_id": new_id}),
            "changed_at": datetime.now(),
            "remarks": request.remarks or "Manual roster reassignment",
        })
        db.commit()
        return {
            "status": "UPDATED",
            "roster_id": roster_id,
            "allocation_id": allocation_id,
            "old_employee_id": old_id,
            "new_employee_id": new_id,
            "new_employee_name": employee["employee_name"],
            "date": day,
        }
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/{roster_id}/publish")
def publish_roster(roster_id: str, db: Session = Depends(get_db)):
    """Revalidate a draft roster and publish it only when there are no conflicts."""
    from datetime import datetime
    from uuid import uuid4
    import json

    try:
        roster = db.execute(text("""
            SELECT roster_id, status, roster_name
            FROM rosters WHERE roster_id=:roster_id FOR UPDATE
        """), {"roster_id": roster_id}).mappings().first()
        if not roster:
            raise HTTPException(status_code=404, detail="Roster not found.")
        if str(roster["status"]).lower() == "published":
            return {"status": "PUBLISHED", "roster_id": roster_id, "message": "This roster is already published."}

        # Always validate on the server immediately before publishing.
        validation = validate_roster(db=db, roster_id=roster_id, persist=True)
        if validation.get("validation_status") != "PASS" or validation.get("total_conflicts", 0) > 0:
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "Roster cannot be published until all validation issues are resolved.",
                    "validation": validation,
                },
            )

        db.execute(text("UPDATE rosters SET status='Published' WHERE roster_id=:id"), {"id": roster_id})
        db.execute(text("""
            INSERT INTO audit_logs
              (audit_id, entity_type, entity_id, action, changed_by, old_value, new_value, changed_at, remarks)
            VALUES (:audit_id, 'roster', :entity_id, 'ROSTER_PUBLISHED', :changed_by, :old_value, :new_value, :changed_at, :remarks)
        """), {
            "audit_id": uuid4().hex[:10].upper(),
            "entity_id": roster_id,
            "changed_by": "Manager",
            "old_value": json.dumps({"status": roster["status"]}),
            "new_value": json.dumps({"status": "Published"}),
            "changed_at": datetime.now(),
            "remarks": "Roster published after successful server-side validation.",
        })
        db.commit()
        return {
            "status": "PUBLISHED",
            "roster_id": roster_id,
            "roster_name": roster["roster_name"],
            "message": "Roster successfully published.",
            "validation": validation,
        }
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
