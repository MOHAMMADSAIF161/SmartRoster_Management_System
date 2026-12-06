from fastapi import FastAPI, HTTPException
from sqlalchemy import inspect, text
from fastapi.middleware.cors import CORSMiddleware
from app.core.database import engine
from fastapi import Depends
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.services.roster_service import (
    generate_monthly_roster,
    save_roster_version,
)
from app.api.roster_routes import router as roster_router
from app.api.master_data_routes import router as master_data_router
app = FastAPI(
    title="SmartRoster API",
    description="Automated Monthly Roster Management System",
    version="1.0.0"
)
app.include_router(roster_router)
app.include_router(master_data_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173","https://smartroster-management.onrender.com"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def home():
    return {
        "message": "SmartRoster API is running",
        "status": "success"
    }


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/db-check")
def database_check():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        inspector = inspect(engine)
        tables = inspector.get_table_names()

        return {
            "database": "connected",
            "status": "success",
            "total_tables": len(tables),
            "tables": tables
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Database connection failed: {str(e)}"
        )
@app.get("/db-schema")
def database_schema():
    inspector = inspect(engine)

    result = {}

    for table in inspector.get_table_names():
        result[table] = {
            "columns": [
                {
                    "name": col["name"],
                    "type": str(col["type"]),
                    "nullable": col["nullable"]
                }
                for col in inspector.get_columns(table)
            ],
            "foreign_keys": inspector.get_foreign_keys(table)
        }

    return result
from sqlalchemy import text


@app.get("/scheduler-config-check")
def scheduler_config_check():

    queries = {

        # 1. Employee Details
        "employees": """
            SELECT employee_id, pod_id,
                   max_shifts_per_week,
                   max_shifts_per_month
            FROM employees
            WHERE is_active = TRUE
            ORDER BY employee_id
        """,

        # 2. Holiday Policies
        "holiday_policies": """
            SELECT DISTINCT public_holiday_policy
            FROM brand_process_calendars
            WHERE is_active = TRUE
        """,

        # 3. Public Holidays
        "holidays": """
            SELECT holiday_date, holiday_name, region
            FROM public_holidays
            ORDER BY holiday_date
        """,

        # 4. Leave Statuses
        "leave_statuses": """
            SELECT DISTINCT status, leave_type
            FROM leaves
        """,

        # 5. Approved Comp-Off Details
        "comp_off_details": """
            SELECT employee_id, comp_off_date, status
            FROM comp_offs
            WHERE status = 'Approved'
        """,

        # 6. All Comp-Off Statuses
        "comp_off_statuses": """
            SELECT DISTINCT status
            FROM comp_offs
        """,

        # 7. Employee Weekly Off Details
        "weekly_off_details": """
            SELECT employee_id, day_of_week
            FROM weekly_offs
            WHERE is_active = TRUE
            ORDER BY employee_id
        """,

        # 8. Weekly Off Days
        "weekly_off_days": """
            SELECT DISTINCT day_of_week
            FROM weekly_offs
            WHERE is_active = TRUE
        """,

        # 9. Availability Summary
        "availability_summary": """
            SELECT is_available, COUNT(*) AS total
            FROM availability
            GROUP BY is_available
        """,

        # 10. Coverage Details
        "coverage_details": """
            SELECT
                brand_process_id,
                shift_id,
                day_of_week,
                min_employees,
                required_employees
            FROM coverage_rules
            ORDER BY brand_process_id, shift_id, day_of_week
        """,

        # 11. Shift Details
        "shift_details": """
            SELECT *
            FROM shifts
            WHERE is_active = TRUE
        """,

        # 12. Brand and Process Details
        "brand_process_details": """
            SELECT
                bp.brand_process_id,
                bp.brand_id,
                b.brand_name,
                p.process_name
            FROM brand_processes bp
            JOIN brands b ON bp.brand_id = b.brand_id
            JOIN processes p ON bp.process_id = p.process_id
            WHERE bp.is_active = TRUE
        """,

        # 13. Resource Allocation Details
        "resource_details": """
            SELECT *
            FROM resource_allocations
            WHERE is_active = TRUE
        """,

        # 14. Resource Allocation Types
        "resource_allocation_types": """
            SELECT DISTINCT allocation_type, allocation_scope
            FROM resource_allocations
            WHERE is_active = TRUE
        """,

        # 15. Operating Calendar
        "operating_calendar": """
            SELECT
                brand_process_id,
                operates_monday,
                operates_tuesday,
                operates_wednesday,
                operates_thursday,
                operates_friday,
                operates_saturday,
                operates_sunday,
                public_holiday_policy
            FROM brand_process_calendars
            WHERE is_active = TRUE
            ORDER BY brand_process_id
        """
    }

    result = {}

    try:
        with engine.connect() as connection:

            for name, query in queries.items():

                rows = connection.execute(
                    text(query)
                ).mappings().all()

                result[name] = [
                    dict(row) for row in rows
                ]

        return {
            "status": "success",
            "total_sections": len(result),
            "data": result
        }

    except Exception as e:

        raise HTTPException(
            status_code=500,
            detail=f"Scheduler configuration check failed: {str(e)}"
        )


@app.post("/roster/generate/{year}/{month}")
def generate_roster(
    year: int,
    month: int,
    db: Session = Depends(get_db)
):
    if month < 1 or month > 12:
        raise HTTPException(status_code=400, detail="Invalid month.")

    try:
        result = generate_monthly_roster(db, year, month)

        if result["status"] == "INFEASIBLE":
            raise HTTPException(status_code=422, detail=result)

        saved = save_roster_version(db, result, year, month)

        return {
            **result,
            "saved_roster": saved
        }

    except HTTPException:
        raise
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(error))
