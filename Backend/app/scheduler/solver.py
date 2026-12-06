
from collections import defaultdict
from ortools.sat.python import cp_model


def solve_monthly_roster(employees, roster_slots, candidates):
    model = cp_model.CpModel()

    employee_map = {
        employee["employee_id"]: employee
        for employee in employees
    }

    assignments = {}
    employee_daily = defaultdict(list)
    employee_weekly = defaultdict(list)
    employee_monthly = defaultdict(list)
    slot_assignments = defaultdict(list)

    # Create decision variables
    for slot_index, slot in enumerate(roster_slots):
        target_date = slot["date"]

        for employee_id in candidates.get(slot_index, []):
            if employee_id not in employee_map:
                continue

            key = (employee_id, slot_index)

            assignments[key] = model.NewBoolVar(
                f"assign_{employee_id}_{slot_index}"
            )

            variable = assignments[key]

            employee_daily[(employee_id, target_date)].append(variable)

            iso_week = target_date.isocalendar()
            employee_weekly[
                (employee_id, iso_week.year, iso_week.week)
            ].append(variable)

            employee_monthly[employee_id].append(variable)
            slot_assignments[slot_index].append(variable)

    # Minimum and required coverage
    for slot_index, slot in enumerate(roster_slots):
        minimum = int(slot["min_employees"])
        required = int(slot["required_employees"])

        if minimum < 0 or required < minimum:
            raise ValueError(
                f"Invalid coverage values for slot {slot_index}"
            )

        variables = slot_assignments[slot_index]

        model.Add(sum(variables) >= minimum)
        model.Add(sum(variables) <= required)

    # One shift per employee per day
    for variables in employee_daily.values():
        model.Add(sum(variables) <= 1)

    # Employee weekly and monthly limits
    for (employee_id, year, week), variables in employee_weekly.items():
        max_weekly = int(
            employee_map[employee_id].get("max_shifts_per_week", 5)
        )
        model.Add(sum(variables) <= max_weekly)

    for employee_id, variables in employee_monthly.items():
        max_monthly = int(
            employee_map[employee_id].get("max_shifts_per_month", 22)
        )
        model.Add(sum(variables) <= max_monthly)

    # Maximize the number of filled positions up to required coverage
    all_assignments = list(assignments.values())
    model.Maximize(sum(all_assignments))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 60
    solver.parameters.num_search_workers = 8

    status = solver.Solve(model)

    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {
            "status": "INFEASIBLE",
            "assignments": [],
            "message": (
                "No roster satisfies all hard constraints. "
                "Check coverage requirements and employee availability."
            )
        }

    results = []

    for (employee_id, slot_index), variable in assignments.items():
        if solver.Value(variable) == 1:
            slot = roster_slots[slot_index]

            results.append({
                "employee_id": employee_id,
                "date": slot["date"],
                "brand_process_id": slot["brand_process_id"],
                "shift_id": slot["shift_id"],
            })

    return {
        "status": "OPTIMAL" if status == cp_model.OPTIMAL else "FEASIBLE",
        "assignments": results,
        "total_assignments": len(results),
        "message": "Roster generated successfully."
    }
