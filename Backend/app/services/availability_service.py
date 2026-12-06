
from datetime import date
from sqlalchemy import text
from sqlalchemy.orm import Session


def get_employee_availability(
    db: Session,
    start_date: date,
    end_date: date
):
    query = text("""
        SELECT employee_id, available_date, shift_id, is_available
        FROM availability
        WHERE available_date BETWEEN :start_date AND :end_date
    """)

    rows = db.execute(
        query,
        {"start_date": start_date, "end_date": end_date}
    ).mappings().all()

    availability = {}

    for row in rows:
        key = (row["employee_id"], row["available_date"], row["shift_id"])
        availability[key] = bool(row["is_available"])

    return availability


def is_employee_available(
    availability: dict,
    employee_id: str,
    target_date: date,
    shift_id: str | None = None,
) -> bool:
    # No override means the employee remains available by default.
    if shift_id is not None:
        return availability.get((employee_id, target_date, shift_id),
                                availability.get((employee_id, target_date), True))
    return availability.get((employee_id, target_date), True)


def get_approved_leaves(
    db: Session,
    start_date: date,
    end_date: date
):
    query = text("""
        SELECT employee_id, start_date, end_date
        FROM leaves
        WHERE status = 'Approved'
          AND start_date <= :end_date
          AND end_date >= :start_date
    """)

    rows = db.execute(
        query,
        {"start_date": start_date, "end_date": end_date}
    ).mappings().all()

    return [dict(row) for row in rows]


def get_weekly_offs(db: Session):
    query = text("""
        SELECT employee_id, day_of_week
        FROM weekly_offs
        WHERE is_active = TRUE
    """)

    rows = db.execute(query).mappings().all()

    weekly_offs = {}
    for row in rows:
        weekly_offs.setdefault(row["employee_id"], set()).add(row["day_of_week"])
    return weekly_offs


def get_approved_comp_offs(
    db: Session,
    start_date: date,
    end_date: date
):
    query = text("""
        SELECT employee_id, comp_off_date
        FROM comp_offs
        WHERE status = 'Approved'
          AND comp_off_date BETWEEN :start_date AND :end_date
    """)

    rows = db.execute(
        query,
        {"start_date": start_date, "end_date": end_date}
    ).mappings().all()

    return {
        (row["employee_id"], row["comp_off_date"])
        for row in rows
    }
