
from datetime import date


WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}


def normalize_weekday(value):
    if isinstance(value, int):
        return value

    return WEEKDAYS.get(str(value).strip().lower(), -1)


def is_on_leave(employee_id, target_date, approved_leaves):
    for leave in approved_leaves:
        if (
            leave["employee_id"] == employee_id
            and leave["start_date"] <= target_date <= leave["end_date"]
        ):
            return True

    return False


def is_weekly_off(employee_id, target_date, weekly_offs):
    off_days = weekly_offs.get(employee_id, set())
    if isinstance(off_days, str):  # backward compatibility with older data shape
        off_days = {off_days}
    return any(normalize_weekday(day) == target_date.weekday() for day in off_days)


def generate_candidates(
    employees,
    roster_slots,
    eligibility,
    availability,
    approved_leaves,
    weekly_offs,
    approved_comp_offs,
):
    """
    Expected roster slot:
    {
        "date": date_object,
        "brand_process_id": "BP001",
        "shift_id": "SHIFT01"
    }

    eligibility:
        set of (employee_id, brand_process_id) tuples

    Returns:
        Dictionary keyed by slot index, containing eligible employees.
    """

    candidates = {}

    for slot_index, slot in enumerate(roster_slots):
        target_date = slot["date"]
        brand_process_id = slot["brand_process_id"]

        eligible_employees = []

        for employee in employees:
            employee_id = employee["employee_id"]

            if (employee_id, brand_process_id) not in eligibility:
                continue

            # No row means no restriction; an explicit unavailable row blocks this shift.
            shift_availability = availability.get((employee_id, target_date, slot["shift_id"]))
            date_availability = availability.get((employee_id, target_date))
            if shift_availability is False or (shift_availability is None and date_availability is False):
                continue

            if is_on_leave(employee_id, target_date, approved_leaves):
                continue

            if is_weekly_off(employee_id, target_date, weekly_offs):
                continue

            if (employee_id, target_date) in approved_comp_offs:
                continue

            eligible_employees.append(employee_id)

        candidates[slot_index] = eligible_employees

    return candidates
