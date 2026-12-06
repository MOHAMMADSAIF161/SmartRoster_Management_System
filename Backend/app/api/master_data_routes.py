from datetime import date
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db

router = APIRouter(prefix="/master-data", tags=["Master Data"])


def make_id():
    return uuid4().hex[:10].upper()


def fetch_all(db: Session, query: str, params: dict | None = None):
    rows = db.execute(text(query), params or {}).mappings().all()
    return [dict(row) for row in rows]


def fetch_one(db: Session, query: str, params: dict):
    row = db.execute(text(query), params).mappings().first()
    return dict(row) if row else None


# -------------------- Request schemas --------------------

class PodCreate(BaseModel):
    pod_name: str = Field(min_length=1, max_length=100)
    pod_lead: str | None = None
    description: str | None = None


class PodUpdate(BaseModel):
    pod_name: str | None = Field(default=None, min_length=1, max_length=100)
    pod_lead: str | None = None
    description: str | None = None


class EmployeeCreate(BaseModel):
    employee_name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=20)
    pod_id: str
    joining_date: date
    employment_type: str = Field(min_length=1, max_length=30)
    max_shifts_per_week: int = Field(default=5, ge=1)
    max_shifts_per_month: int = Field(default=22, ge=1)


class EmployeeUpdate(BaseModel):
    employee_name: str | None = Field(default=None, min_length=1, max_length=100)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=20)
    pod_id: str | None = None
    joining_date: date | None = None
    employment_type: str | None = Field(default=None, min_length=1, max_length=30)
    max_shifts_per_week: int | None = Field(default=None, ge=1)
    max_shifts_per_month: int | None = Field(default=None, ge=1)


class BrandCreate(BaseModel):
    brand_name: str = Field(min_length=1, max_length=100)
    brand_category: str = Field(min_length=1, max_length=100)
    description: str | None = None


class BrandUpdate(BaseModel):
    brand_name: str | None = Field(default=None, min_length=1, max_length=100)
    brand_category: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = None


class ProcessCreate(BaseModel):
    process_name: str = Field(min_length=1, max_length=100)
    process_code: str = Field(min_length=1, max_length=20)
    description: str | None = None


class ProcessUpdate(BaseModel):
    process_name: str | None = Field(default=None, min_length=1, max_length=100)
    process_code: str | None = Field(default=None, min_length=1, max_length=20)
    description: str | None = None


class BrandProcessCreate(BaseModel):
    brand_id: str
    process_id: str


class EligibilityCreate(BaseModel):
    employee_id: str
    brand_process_id: str
    skill_level: str = Field(default="Intermediate", min_length=1, max_length=30)


class EligibilityUpdate(BaseModel):
    skill_level: str = Field(min_length=1, max_length=30)


# -------------------- Pods --------------------

@router.get("/pods")
def list_pods(db: Session = Depends(get_db)):
    return fetch_all(db, """
        SELECT p.pod_id, p.pod_name, p.pod_lead,
               e.employee_name AS pod_lead_name, p.description, p.is_active
        FROM pods p
        LEFT JOIN employees e ON e.employee_id = p.pod_lead
        ORDER BY p.pod_name
    """)


@router.post("/pods", status_code=201)
def create_pod(payload: PodCreate, db: Session = Depends(get_db)):
    pod_id = make_id()
    if payload.pod_lead and not fetch_one(
        db, "SELECT employee_id FROM employees WHERE employee_id=:id AND is_active=TRUE",
        {"id": payload.pod_lead}
    ):
        raise HTTPException(400, "Selected pod lead does not exist or is inactive.")
    try:
        db.execute(text("""
            INSERT INTO pods (pod_id, pod_name, pod_lead, description, is_active)
            VALUES (:id, :name, :lead, :description, TRUE)
        """), {"id": pod_id, "name": payload.pod_name.strip(),
               "lead": payload.pod_lead, "description": payload.description})
        db.commit()
        return {"message": "Pod created.", "pod_id": pod_id}
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, f"Could not create pod: {exc}")


@router.put("/pods/{pod_id}")
def update_pod(pod_id: str, payload: PodUpdate, db: Session = Depends(get_db)):
    if not fetch_one(db, "SELECT pod_id FROM pods WHERE pod_id=:id", {"id": pod_id}):
        raise HTTPException(404, "Pod not found.")
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(400, "No fields supplied.")
    if changes.get("pod_lead") and not fetch_one(
        db, "SELECT employee_id FROM employees WHERE employee_id=:id AND is_active=TRUE",
        {"id": changes["pod_lead"]}
    ):
        raise HTTPException(400, "Selected pod lead does not exist or is inactive.")
    assignments = []
    params = {"id": pod_id}
    for key, value in changes.items():
        assignments.append(f"{key} = :{key}")
        params[key] = value
    try:
        db.execute(text(f"UPDATE pods SET {', '.join(assignments)} WHERE pod_id=:id"), params)
        db.commit()
        return {"message": "Pod updated.", "pod_id": pod_id}
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, f"Could not update pod: {exc}")


@router.patch("/pods/{pod_id}/deactivate")
def deactivate_pod(pod_id: str, db: Session = Depends(get_db)):
    if not fetch_one(db, "SELECT pod_id FROM pods WHERE pod_id=:id", {"id": pod_id}):
        raise HTTPException(404, "Pod not found.")
    active_employees = db.execute(text("""
        SELECT COUNT(*) FROM employees WHERE pod_id=:id AND is_active=TRUE
    """), {"id": pod_id}).scalar_one()
    if active_employees:
        raise HTTPException(400, "Move or deactivate this pod's active employees first.")
    db.execute(text("UPDATE pods SET is_active=FALSE WHERE pod_id=:id"), {"id": pod_id})
    db.commit()
    return {"message": "Pod deactivated.", "pod_id": pod_id}


# -------------------- Employees --------------------

@router.get("/employees")
def list_employees(include_inactive: bool = False, db: Session = Depends(get_db)):
    return fetch_all(db, """
        SELECT e.employee_id, e.employee_name, e.email, e.phone, e.pod_id,
               p.pod_name, e.joining_date, e.employment_type, e.is_active,
               e.max_shifts_per_week, e.max_shifts_per_month
        FROM employees e
        LEFT JOIN pods p ON p.pod_id=e.pod_id
        WHERE (:include_inactive=TRUE OR e.is_active=TRUE)
        ORDER BY e.employee_name
    """, {"include_inactive": include_inactive})


@router.post("/employees", status_code=201)
def create_employee(payload: EmployeeCreate, db: Session = Depends(get_db)):
    if not fetch_one(db, "SELECT pod_id FROM pods WHERE pod_id=:id AND is_active=TRUE",
                     {"id": payload.pod_id}):
        raise HTTPException(400, "Select an existing active pod.")
    if fetch_one(db, "SELECT employee_id FROM employees WHERE lower(email)=lower(:email)",
                 {"email": str(payload.email)}):
        raise HTTPException(409, "An employee with this email already exists.")
    employee_id = make_id()
    try:
        db.execute(text("""
            INSERT INTO employees (
                employee_id, employee_name, email, phone, pod_id, joining_date,
                employment_type, is_active, max_shifts_per_week, max_shifts_per_month
            ) VALUES (
                :id, :name, :email, :phone, :pod, :joining, :type, TRUE, :weekly, :monthly
            )
        """), {"id": employee_id, "name": payload.employee_name.strip(),
               "email": str(payload.email), "phone": payload.phone,
               "pod": payload.pod_id, "joining": payload.joining_date,
               "type": payload.employment_type, "weekly": payload.max_shifts_per_week,
               "monthly": payload.max_shifts_per_month})
        db.commit()
        return {"message": "Employee created.", "employee_id": employee_id}
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, f"Could not create employee: {exc}")


@router.put("/employees/{employee_id}")
def update_employee(employee_id: str, payload: EmployeeUpdate, db: Session = Depends(get_db)):
    if not fetch_one(db, "SELECT employee_id FROM employees WHERE employee_id=:id",
                     {"id": employee_id}):
        raise HTTPException(404, "Employee not found.")
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(400, "No fields supplied.")
    if changes.get("pod_id") and not fetch_one(
        db, "SELECT pod_id FROM pods WHERE pod_id=:id AND is_active=TRUE",
        {"id": changes["pod_id"]}
    ):
        raise HTTPException(400, "Select an existing active pod.")
    if changes.get("email") and fetch_one(db, """
        SELECT employee_id FROM employees
        WHERE lower(email)=lower(:email) AND employee_id<>:id
    """, {"email": str(changes["email"]), "id": employee_id}):
        raise HTTPException(409, "Another employee already uses this email.")
    assignments, params = [], {"id": employee_id}
    for key, value in changes.items():
        assignments.append(f"{key} = :{key}")
        params[key] = str(value) if key == "email" else value
    try:
        db.execute(text(f"UPDATE employees SET {', '.join(assignments)} WHERE employee_id=:id"), params)
        db.commit()
        return {"message": "Employee updated.", "employee_id": employee_id}
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, f"Could not update employee: {exc}")


@router.patch("/employees/{employee_id}/deactivate")
def deactivate_employee(employee_id: str, db: Session = Depends(get_db)):
    if not fetch_one(db, "SELECT employee_id FROM employees WHERE employee_id=:id",
                     {"id": employee_id}):
        raise HTTPException(404, "Employee not found.")
    db.execute(text("""
        UPDATE employees SET is_active=FALSE WHERE employee_id=:id
    """), {"id": employee_id})
    db.execute(text("""
        UPDATE employee_eligibility SET is_active=FALSE WHERE employee_id=:id
    """), {"id": employee_id})
    db.execute(text("""
        UPDATE resource_allocations SET is_active=FALSE WHERE employee_id=:id
    """), {"id": employee_id})
    db.commit()
    return {"message": "Employee deactivated. Historical roster allocations were preserved.",
            "employee_id": employee_id}


# -------------------- Brands --------------------

@router.get("/brands")
def list_brands(include_inactive: bool = False, db: Session = Depends(get_db)):
    return fetch_all(db, """
        SELECT brand_id, brand_name, brand_category, description, is_active
        FROM brands
        WHERE (:include_inactive=TRUE OR is_active=TRUE)
        ORDER BY brand_name
    """, {"include_inactive": include_inactive})


@router.post("/brands", status_code=201)
def create_brand(payload: BrandCreate, db: Session = Depends(get_db)):
    brand_id = make_id()
    try:
        db.execute(text("""
            INSERT INTO brands (brand_id, brand_name, brand_category, description, is_active)
            VALUES (:id, :name, :category, :description, TRUE)
        """), {"id": brand_id, "name": payload.brand_name.strip(),
               "category": payload.brand_category.strip(), "description": payload.description})
        db.commit()
        return {"message": "Brand created.", "brand_id": brand_id}
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, f"Could not create brand: {exc}")


@router.put("/brands/{brand_id}")
def update_brand(brand_id: str, payload: BrandUpdate, db: Session = Depends(get_db)):
    if not fetch_one(db, "SELECT brand_id FROM brands WHERE brand_id=:id", {"id": brand_id}):
        raise HTTPException(404, "Brand not found.")
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(400, "No fields supplied.")
    assignments, params = [], {"id": brand_id}
    for key, value in changes.items():
        assignments.append(f"{key} = :{key}")
        params[key] = value
    db.execute(text(f"UPDATE brands SET {', '.join(assignments)} WHERE brand_id=:id"), params)
    db.commit()
    return {"message": "Brand updated.", "brand_id": brand_id}


@router.patch("/brands/{brand_id}/deactivate")
def deactivate_brand(brand_id: str, db: Session = Depends(get_db)):
    if not fetch_one(db, "SELECT brand_id FROM brands WHERE brand_id=:id", {"id": brand_id}):
        raise HTTPException(404, "Brand not found.")
    db.execute(text("UPDATE brands SET is_active=FALSE WHERE brand_id=:id"), {"id": brand_id})
    db.execute(text("""
        UPDATE brand_processes SET is_active=FALSE WHERE brand_id=:id
    """), {"id": brand_id})
    db.execute(text("""
        UPDATE resource_allocations SET is_active=FALSE WHERE brand_id=:id
    """), {"id": brand_id})
    db.commit()
    return {"message": "Brand deactivated; historical roster allocations were preserved.",
            "brand_id": brand_id}


# -------------------- Processes --------------------

@router.get("/processes")
def list_processes(include_inactive: bool = False, db: Session = Depends(get_db)):
    return fetch_all(db, """
        SELECT process_id, process_name, process_code, description, is_active
        FROM processes
        WHERE (:include_inactive=TRUE OR is_active=TRUE)
        ORDER BY process_name
    """, {"include_inactive": include_inactive})


@router.post("/processes", status_code=201)
def create_process(payload: ProcessCreate, db: Session = Depends(get_db)):
    if fetch_one(db, "SELECT process_id FROM processes WHERE lower(process_code)=lower(:code)",
                 {"code": payload.process_code}):
        raise HTTPException(409, "Process code already exists.")
    process_id = make_id()
    try:
        db.execute(text("""
            INSERT INTO processes (process_id, process_name, process_code, description, is_active)
            VALUES (:id, :name, :code, :description, TRUE)
        """), {"id": process_id, "name": payload.process_name.strip(),
               "code": payload.process_code.strip(), "description": payload.description})
        db.commit()
        return {"message": "Process created.", "process_id": process_id}
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, f"Could not create process: {exc}")


@router.put("/processes/{process_id}")
def update_process(process_id: str, payload: ProcessUpdate, db: Session = Depends(get_db)):
    if not fetch_one(db, "SELECT process_id FROM processes WHERE process_id=:id",
                     {"id": process_id}):
        raise HTTPException(404, "Process not found.")
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(400, "No fields supplied.")
    assignments, params = [], {"id": process_id}
    for key, value in changes.items():
        assignments.append(f"{key} = :{key}")
        params[key] = value
    db.execute(text(f"UPDATE processes SET {', '.join(assignments)} WHERE process_id=:id"), params)
    db.commit()
    return {"message": "Process updated.", "process_id": process_id}


@router.patch("/processes/{process_id}/deactivate")
def deactivate_process(process_id: str, db: Session = Depends(get_db)):
    if not fetch_one(db, "SELECT process_id FROM processes WHERE process_id=:id",
                     {"id": process_id}):
        raise HTTPException(404, "Process not found.")
    db.execute(text("UPDATE processes SET is_active=FALSE WHERE process_id=:id"), {"id": process_id})
    db.execute(text("""
        UPDATE brand_processes SET is_active=FALSE
        WHERE process_id=:id
    """), {"id": process_id})
    db.commit()
    return {"message": "Process deactivated.", "process_id": process_id}


# -------------------- Brand-process mapping --------------------

@router.get("/brand-processes")
def list_brand_processes(include_inactive: bool = False, db: Session = Depends(get_db)):
    return fetch_all(db, """
        SELECT bp.brand_process_id, bp.brand_id, b.brand_name,
               bp.process_id, p.process_name, bp.is_active
        FROM brand_processes bp
        JOIN brands b ON b.brand_id=bp.brand_id
        JOIN processes p ON p.process_id=bp.process_id
        WHERE (:include_inactive=TRUE OR bp.is_active=TRUE)
        ORDER BY b.brand_name, p.process_name
    """, {"include_inactive": include_inactive})


@router.post("/brand-processes", status_code=201)
def create_brand_process(payload: BrandProcessCreate, db: Session = Depends(get_db)):
    for table, column, value in (
        ("brands", "brand_id", payload.brand_id),
        ("processes", "process_id", payload.process_id),
    ):
        if not fetch_one(db, f"SELECT {column} FROM {table} WHERE {column}=:id AND is_active=TRUE",
                         {"id": value}):
            raise HTTPException(400, f"Active {table[:-1]} not found: {value}")
    existing = fetch_one(db, """
        SELECT brand_process_id FROM brand_processes
        WHERE brand_id=:brand AND process_id=:process
    """, {"brand": payload.brand_id, "process": payload.process_id})
    if existing:
        raise HTTPException(409, "This brand-process mapping already exists.")
    mapping_id = make_id()
    try:
        db.execute(text("""
            INSERT INTO brand_processes (brand_process_id, brand_id, process_id, is_active)
            VALUES (:id, :brand, :process, TRUE)
        """), {"id": mapping_id, "brand": payload.brand_id, "process": payload.process_id})
        db.commit()
        return {
            "message": "Brand-process mapping created.",
            "brand_process_id": mapping_id,
            "note": "Configure its operating calendar and coverage rules before using it in roster generation."
        }
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, f"Could not create mapping: {exc}")


@router.patch("/brand-processes/{brand_process_id}/deactivate")
def deactivate_brand_process(brand_process_id: str, db: Session = Depends(get_db)):
    if not fetch_one(db, "SELECT brand_process_id FROM brand_processes WHERE brand_process_id=:id",
                     {"id": brand_process_id}):
        raise HTTPException(404, "Brand-process mapping not found.")
    db.execute(text("""
        UPDATE brand_processes SET is_active=FALSE WHERE brand_process_id=:id
    """), {"id": brand_process_id})
    db.execute(text("""
        UPDATE employee_eligibility SET is_active=FALSE WHERE brand_process_id=:id
    """), {"id": brand_process_id})
    db.commit()
    return {"message": "Brand-process mapping deactivated.", "brand_process_id": brand_process_id}


# -------------------- Employee eligibility --------------------

@router.get("/employee-eligibility")
def list_employee_eligibility(include_inactive: bool = False, db: Session = Depends(get_db)):
    return fetch_all(db, """
        SELECT ee.eligibility_id, ee.employee_id, e.employee_name,
               ee.brand_process_id, b.brand_name, p.process_name,
               ee.skill_level, ee.is_active
        FROM employee_eligibility ee
        JOIN employees e ON e.employee_id=ee.employee_id
        JOIN brand_processes bp ON bp.brand_process_id=ee.brand_process_id
        JOIN brands b ON b.brand_id=bp.brand_id
        JOIN processes p ON p.process_id=bp.process_id
        WHERE (:include_inactive=TRUE OR ee.is_active=TRUE)
        ORDER BY e.employee_name, b.brand_name, p.process_name
    """, {"include_inactive": include_inactive})


@router.post("/employee-eligibility", status_code=201)
def create_employee_eligibility(payload: EligibilityCreate, db: Session = Depends(get_db)):
    if not fetch_one(db, "SELECT employee_id FROM employees WHERE employee_id=:id AND is_active=TRUE",
                     {"id": payload.employee_id}):
        raise HTTPException(400, "Active employee not found.")
    if not fetch_one(db, """
        SELECT brand_process_id FROM brand_processes
        WHERE brand_process_id=:id AND is_active=TRUE
    """, {"id": payload.brand_process_id}):
        raise HTTPException(400, "Active brand-process mapping not found.")
    existing = fetch_one(db, """
        SELECT eligibility_id FROM employee_eligibility
        WHERE employee_id=:employee AND brand_process_id=:bp
    """, {"employee": payload.employee_id, "bp": payload.brand_process_id})
    if existing:
        raise HTTPException(409, "Eligibility record already exists for this employee and mapping.")
    eligibility_id = make_id()
    try:
        db.execute(text("""
            INSERT INTO employee_eligibility
                (eligibility_id, employee_id, brand_process_id, skill_level, is_active)
            VALUES (:id, :employee, :bp, :skill, TRUE)
        """), {"id": eligibility_id, "employee": payload.employee_id,
               "bp": payload.brand_process_id, "skill": payload.skill_level})
        db.commit()
        return {"message": "Employee eligibility created.", "eligibility_id": eligibility_id}
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, f"Could not create eligibility: {exc}")


@router.put("/employee-eligibility/{eligibility_id}")
def update_employee_eligibility(
    eligibility_id: str, payload: EligibilityUpdate, db: Session = Depends(get_db)
):
    if not fetch_one(db, """
        SELECT eligibility_id FROM employee_eligibility WHERE eligibility_id=:id
    """, {"id": eligibility_id}):
        raise HTTPException(404, "Eligibility record not found.")
    db.execute(text("""
        UPDATE employee_eligibility SET skill_level=:skill WHERE eligibility_id=:id
    """), {"skill": payload.skill_level, "id": eligibility_id})
    db.commit()
    return {"message": "Employee eligibility updated.", "eligibility_id": eligibility_id}


@router.patch("/employee-eligibility/{eligibility_id}/deactivate")
def deactivate_employee_eligibility(eligibility_id: str, db: Session = Depends(get_db)):
    if not fetch_one(db, """
        SELECT eligibility_id FROM employee_eligibility WHERE eligibility_id=:id
    """, {"id": eligibility_id}):
        raise HTTPException(404, "Eligibility record not found.")
    db.execute(text("""
        UPDATE employee_eligibility SET is_active=FALSE WHERE eligibility_id=:id
    """), {"id": eligibility_id})
    db.commit()
    return {"message": "Eligibility deactivated.", "eligibility_id": eligibility_id}

# -------------------- Working Rules / Operating Calendars --------------------

class WorkingRulesUpdate(BaseModel):
    operates_monday: bool
    operates_tuesday: bool
    operates_wednesday: bool
    operates_thursday: bool
    operates_friday: bool
    operates_saturday: bool
    operates_sunday: bool
    public_holiday_policy: str = Field(default="CLOSED", min_length=1, max_length=20)
    description: str | None = Field(default=None, max_length=255)


@router.get("/working-rules")
def list_working_rules(db: Session = Depends(get_db)):
    return fetch_all(db, """
        SELECT
            bp.brand_process_id,
            b.brand_id,
            b.brand_name,
            p.process_id,
            p.process_name,
            c.calendar_id,
            COALESCE(c.operates_monday, FALSE) AS operates_monday,
            COALESCE(c.operates_tuesday, FALSE) AS operates_tuesday,
            COALESCE(c.operates_wednesday, FALSE) AS operates_wednesday,
            COALESCE(c.operates_thursday, FALSE) AS operates_thursday,
            COALESCE(c.operates_friday, FALSE) AS operates_friday,
            COALESCE(c.operates_saturday, FALSE) AS operates_saturday,
            COALESCE(c.operates_sunday, FALSE) AS operates_sunday,
            COALESCE(c.public_holiday_policy, 'CLOSED') AS public_holiday_policy,
            COALESCE(c.is_active, FALSE) AS is_active,
            c.description
        FROM brand_processes bp
        JOIN brands b ON b.brand_id = bp.brand_id
        JOIN processes p ON p.process_id = bp.process_id
        LEFT JOIN brand_process_calendars c
            ON c.brand_process_id = bp.brand_process_id AND c.is_active = TRUE
        WHERE bp.is_active = TRUE AND b.is_active = TRUE AND p.is_active = TRUE
        ORDER BY b.brand_name, p.process_name
    """)


@router.put("/working-rules/{brand_process_id}")
def save_working_rules(
    brand_process_id: str,
    payload: WorkingRulesUpdate,
    db: Session = Depends(get_db)
):
    mapping = fetch_one(db, """
        SELECT brand_process_id FROM brand_processes
        WHERE brand_process_id = :id AND is_active = TRUE
    """, {"id": brand_process_id})
    if not mapping:
        raise HTTPException(404, "Active brand-process mapping not found.")

    values = payload.model_dump()
    existing = fetch_one(db, """
        SELECT calendar_id FROM brand_process_calendars
        WHERE brand_process_id = :id AND is_active = TRUE
        ORDER BY calendar_id
        LIMIT 1
    """, {"id": brand_process_id})

    try:
        if existing:
            db.execute(text("""
                UPDATE brand_process_calendars
                SET operates_monday=:operates_monday,
                    operates_tuesday=:operates_tuesday,
                    operates_wednesday=:operates_wednesday,
                    operates_thursday=:operates_thursday,
                    operates_friday=:operates_friday,
                    operates_saturday=:operates_saturday,
                    operates_sunday=:operates_sunday,
                    public_holiday_policy=:public_holiday_policy,
                    description=:description
                WHERE calendar_id=:calendar_id
            """), {**values, "calendar_id": existing["calendar_id"]})
            calendar_id = existing["calendar_id"]
        else:
            calendar_id = make_id()
            db.execute(text("""
                INSERT INTO brand_process_calendars (
                    calendar_id, brand_process_id,
                    operates_monday, operates_tuesday, operates_wednesday,
                    operates_thursday, operates_friday, operates_saturday,
                    operates_sunday, public_holiday_policy, is_active, description
                ) VALUES (
                    :calendar_id, :brand_process_id,
                    :operates_monday, :operates_tuesday, :operates_wednesday,
                    :operates_thursday, :operates_friday, :operates_saturday,
                    :operates_sunday, :public_holiday_policy, TRUE, :description
                )
            """), {
                **values,
                "calendar_id": calendar_id,
                "brand_process_id": brand_process_id
            })
        db.commit()
        return {
            "message": "Working rules saved successfully.",
            "brand_process_id": brand_process_id,
            "calendar_id": calendar_id
        }
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, f"Could not save working rules: {exc}")



# -------------------- Coverage Management --------------------

class CoverageRulePayload(BaseModel):
    brand_process_id: str = Field(min_length=1, max_length=10)
    shift_id: str = Field(min_length=1, max_length=10)
    day_of_week: str = Field(min_length=1, max_length=15)
    min_employees: int = Field(ge=0)
    required_employees: int = Field(ge=0)

    @classmethod
    def validate_counts(cls, values):
        if values.get("required_employees", 0) < values.get("min_employees", 0):
            raise ValueError("Required employees must be greater than or equal to minimum employees.")
        return values

    @classmethod
    def __get_validators__(cls):
        yield from super().__get_validators__()
        yield cls.validate_counts


class CoverageRuleUpdate(BaseModel):
    brand_process_id: str | None = Field(default=None, min_length=1, max_length=10)
    shift_id: str | None = Field(default=None, min_length=1, max_length=10)
    day_of_week: str | None = Field(default=None, min_length=1, max_length=15)
    min_employees: int | None = Field(default=None, ge=0)
    required_employees: int | None = Field(default=None, ge=0)


def _validate_coverage_refs(db: Session, brand_process_id: str, shift_id: str):
    if not fetch_one(db, "SELECT brand_process_id FROM brand_processes WHERE brand_process_id=:id AND is_active=TRUE", {"id": brand_process_id}):
        raise HTTPException(400, "Select an active brand-process combination.")
    if not fetch_one(db, "SELECT shift_id FROM shifts WHERE shift_id=:id", {"id": shift_id}):
        raise HTTPException(400, "Select a valid shift.")


@router.get("/shifts")
def list_shifts(db: Session = Depends(get_db)):
    return fetch_all(db, "SELECT shift_id, shift_name, start_time, end_time FROM shifts ORDER BY shift_name")


@router.get("/coverage-rules")
def list_coverage_rules(db: Session = Depends(get_db)):
    return fetch_all(db, """
        SELECT cr.coverage_id, cr.brand_process_id, b.brand_name, p.process_name,
               cr.shift_id, s.shift_name, cr.day_of_week,
               cr.min_employees, cr.required_employees
        FROM coverage_rules cr
        JOIN brand_processes bp ON bp.brand_process_id=cr.brand_process_id
        JOIN brands b ON b.brand_id=bp.brand_id
        JOIN processes p ON p.process_id=bp.process_id
        JOIN shifts s ON s.shift_id=cr.shift_id
        ORDER BY b.brand_name, p.process_name, cr.day_of_week, s.shift_name
    """)


@router.post("/coverage-rules", status_code=201)
def create_coverage_rule(payload: CoverageRulePayload, db: Session = Depends(get_db)):
    day = payload.day_of_week.strip().capitalize()
    if day not in {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}:
        raise HTTPException(400, "day_of_week must be a weekday name.")
    if payload.required_employees < payload.min_employees:
        raise HTTPException(400, "Required employees must be greater than or equal to minimum employees.")
    _validate_coverage_refs(db, payload.brand_process_id, payload.shift_id)
    if fetch_one(db, "SELECT coverage_id FROM coverage_rules WHERE brand_process_id=:bp AND shift_id=:shift AND lower(day_of_week)=lower(:day)", {"bp": payload.brand_process_id, "shift": payload.shift_id, "day": day}):
        raise HTTPException(409, "A coverage rule already exists for this brand-process, shift and day. Edit the existing rule.")
    coverage_id = make_id()
    try:
        db.execute(text("""INSERT INTO coverage_rules (coverage_id, brand_process_id, shift_id, day_of_week, min_employees, required_employees)
            VALUES (:id, :bp, :shift, :day, :minimum, :required)"""),
            {"id": coverage_id, "bp": payload.brand_process_id, "shift": payload.shift_id, "day": day, "minimum": payload.min_employees, "required": payload.required_employees})
        db.commit()
        return {"message": "Coverage rule created.", "coverage_id": coverage_id}
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, f"Could not create coverage rule: {exc}")


@router.put("/coverage-rules/{coverage_id}")
def update_coverage_rule(coverage_id: str, payload: CoverageRuleUpdate, db: Session = Depends(get_db)):
    existing = fetch_one(db, "SELECT * FROM coverage_rules WHERE coverage_id=:id", {"id": coverage_id})
    if not existing:
        raise HTTPException(404, "Coverage rule not found.")
    values = {**existing, **payload.model_dump(exclude_unset=True)}
    values["day_of_week"] = str(values["day_of_week"]).strip().capitalize()
    if values["day_of_week"] not in {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}:
        raise HTTPException(400, "day_of_week must be a weekday name.")
    if values["required_employees"] < values["min_employees"]:
        raise HTTPException(400, "Required employees must be greater than or equal to minimum employees.")
    _validate_coverage_refs(db, values["brand_process_id"], values["shift_id"])
    duplicate = fetch_one(db, "SELECT coverage_id FROM coverage_rules WHERE brand_process_id=:bp AND shift_id=:shift AND lower(day_of_week)=lower(:day) AND coverage_id<>:id", {"bp": values["brand_process_id"], "shift": values["shift_id"], "day": values["day_of_week"], "id": coverage_id})
    if duplicate:
        raise HTTPException(409, "Another rule already exists for this brand-process, shift and day.")
    try:
        db.execute(text("""UPDATE coverage_rules SET brand_process_id=:bp, shift_id=:shift, day_of_week=:day,
            min_employees=:minimum, required_employees=:required WHERE coverage_id=:id"""),
            {"id": coverage_id, "bp": values["brand_process_id"], "shift": values["shift_id"], "day": values["day_of_week"], "minimum": values["min_employees"], "required": values["required_employees"]})
        db.commit()
        return {"message": "Coverage rule updated.", "coverage_id": coverage_id}
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, f"Could not update coverage rule: {exc}")


@router.delete("/coverage-rules/{coverage_id}")
def delete_coverage_rule(coverage_id: str, db: Session = Depends(get_db)):
    if not fetch_one(db, "SELECT coverage_id FROM coverage_rules WHERE coverage_id=:id", {"id": coverage_id}):
        raise HTTPException(404, "Coverage rule not found.")
    try:
        db.execute(text("DELETE FROM coverage_rules WHERE coverage_id=:id"), {"id": coverage_id})
        db.commit()
        return {"message": "Coverage rule deleted.", "coverage_id": coverage_id}
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, f"Could not delete coverage rule: {exc}")


# -------------------- Coverage Management --------------------

class CoverageRulePayload(BaseModel):
    brand_process_id: str = Field(min_length=1, max_length=10)
    shift_id: str = Field(min_length=1, max_length=10)
    day_of_week: str = Field(min_length=1, max_length=15)
    min_employees: int = Field(ge=0)
    required_employees: int = Field(ge=0)


class CoverageRuleUpdate(BaseModel):
    brand_process_id: str | None = Field(default=None, min_length=1, max_length=10)
    shift_id: str | None = Field(default=None, min_length=1, max_length=10)
    day_of_week: str | None = Field(default=None, min_length=1, max_length=15)
    min_employees: int | None = Field(default=None, ge=0)
    required_employees: int | None = Field(default=None, ge=0)


def _validate_coverage_refs(db: Session, brand_process_id: str, shift_id: str):
    if not fetch_one(db, "SELECT brand_process_id FROM brand_processes WHERE brand_process_id=:id AND is_active=TRUE", {"id": brand_process_id}):
        raise HTTPException(400, "Select an active brand-process combination.")
    if not fetch_one(db, "SELECT shift_id FROM shifts WHERE shift_id=:id", {"id": shift_id}):
        raise HTTPException(400, "Select a valid shift.")


@router.get("/shifts")
def list_shifts(db: Session = Depends(get_db)):
    return fetch_all(db, "SELECT shift_id, shift_name, start_time, end_time FROM shifts ORDER BY shift_name")


@router.get("/coverage-rules")
def list_coverage_rules(db: Session = Depends(get_db)):
    return fetch_all(db, """
        SELECT cr.coverage_id, cr.brand_process_id, b.brand_name, p.process_name,
               cr.shift_id, s.shift_name, cr.day_of_week, cr.min_employees, cr.required_employees
        FROM coverage_rules cr
        JOIN brand_processes bp ON bp.brand_process_id=cr.brand_process_id
        JOIN brands b ON b.brand_id=bp.brand_id
        JOIN processes p ON p.process_id=bp.process_id
        JOIN shifts s ON s.shift_id=cr.shift_id
        ORDER BY b.brand_name, p.process_name, cr.day_of_week, s.shift_name
    """)


@router.post("/coverage-rules", status_code=201)
def create_coverage_rule(payload: CoverageRulePayload, db: Session = Depends(get_db)):
    day = payload.day_of_week.strip().capitalize()
    if day not in {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}:
        raise HTTPException(400, "day_of_week must be a weekday name.")
    if payload.required_employees < payload.min_employees:
        raise HTTPException(400, "Required employees must be greater than or equal to minimum employees.")
    _validate_coverage_refs(db, payload.brand_process_id, payload.shift_id)
    duplicate = fetch_one(db, "SELECT coverage_id FROM coverage_rules WHERE brand_process_id=:bp AND shift_id=:shift AND lower(day_of_week)=lower(:day)", {"bp": payload.brand_process_id, "shift": payload.shift_id, "day": day})
    if duplicate:
        raise HTTPException(409, "A rule already exists for this brand-process, shift and day. Edit the existing rule.")
    coverage_id = make_id()
    try:
        db.execute(text("""INSERT INTO coverage_rules (coverage_id, brand_process_id, shift_id, day_of_week, min_employees, required_employees) VALUES (:id, :bp, :shift, :day, :minimum, :required)"""), {"id": coverage_id, "bp": payload.brand_process_id, "shift": payload.shift_id, "day": day, "minimum": payload.min_employees, "required": payload.required_employees})
        db.commit()
        return {"message": "Coverage rule created.", "coverage_id": coverage_id}
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, f"Could not create coverage rule: {exc}")


@router.put("/coverage-rules/{coverage_id}")
def update_coverage_rule(coverage_id: str, payload: CoverageRuleUpdate, db: Session = Depends(get_db)):
    existing = fetch_one(db, "SELECT * FROM coverage_rules WHERE coverage_id=:id", {"id": coverage_id})
    if not existing:
        raise HTTPException(404, "Coverage rule not found.")
    values = {**existing, **payload.model_dump(exclude_unset=True)}
    values["day_of_week"] = str(values["day_of_week"]).strip().capitalize()
    if values["day_of_week"] not in {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}:
        raise HTTPException(400, "day_of_week must be a weekday name.")
    if values["required_employees"] < values["min_employees"]:
        raise HTTPException(400, "Required employees must be greater than or equal to minimum employees.")
    _validate_coverage_refs(db, values["brand_process_id"], values["shift_id"])
    duplicate = fetch_one(db, "SELECT coverage_id FROM coverage_rules WHERE brand_process_id=:bp AND shift_id=:shift AND lower(day_of_week)=lower(:day) AND coverage_id<>:id", {"bp": values["brand_process_id"], "shift": values["shift_id"], "day": values["day_of_week"], "id": coverage_id})
    if duplicate:
        raise HTTPException(409, "Another rule already exists for this brand-process, shift and day.")
    try:
        db.execute(text("""UPDATE coverage_rules SET brand_process_id=:bp, shift_id=:shift, day_of_week=:day, min_employees=:minimum, required_employees=:required WHERE coverage_id=:id"""), {"id": coverage_id, "bp": values["brand_process_id"], "shift": values["shift_id"], "day": values["day_of_week"], "minimum": values["min_employees"], "required": values["required_employees"]})
        db.commit()
        return {"message": "Coverage rule updated.", "coverage_id": coverage_id}
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, f"Could not update coverage rule: {exc}")


@router.delete("/coverage-rules/{coverage_id}")
def delete_coverage_rule(coverage_id: str, db: Session = Depends(get_db)):
    if not fetch_one(db, "SELECT coverage_id FROM coverage_rules WHERE coverage_id=:id", {"id": coverage_id}):
        raise HTTPException(404, "Coverage rule not found.")
    try:
        db.execute(text("DELETE FROM coverage_rules WHERE coverage_id=:id"), {"id": coverage_id})
        db.commit()
        return {"message": "Coverage rule deleted.", "coverage_id": coverage_id}
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, f"Could not delete coverage rule: {exc}")

# -------------------- Phase 3: Employee availability, leave, weekly off and comp-off --------------------

class AvailabilityPayload(BaseModel):
    employee_id: str
    available_date: date
    shift_id: str
    is_available: bool = True
    reason: str | None = Field(default=None, max_length=255)


class LeavePayload(BaseModel):
    employee_id: str
    start_date: date
    end_date: date
    leave_type: str = Field(min_length=1, max_length=30)


class WeeklyOffPayload(BaseModel):
    employee_id: str
    day_of_week: str = Field(min_length=1, max_length=15)


class CompOffPayload(BaseModel):
    employee_id: str
    comp_off_date: date
    reason: str | None = Field(default=None, max_length=255)


_VALID_DAYS = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}
_VALID_STATUSES = {"Pending", "Approved", "Rejected"}


def _require_active_employee(db: Session, employee_id: str):
    if not fetch_one(db, "SELECT employee_id FROM employees WHERE employee_id=:id AND is_active=TRUE", {"id": employee_id}):
        raise HTTPException(400, "Select an active employee.")


@router.get("/availability")
def list_availability(db: Session = Depends(get_db)):
    return fetch_all(db, """
        SELECT a.availability_id, a.employee_id, e.employee_name,
               a.available_date, a.shift_id, s.shift_name,
               a.is_available, a.reason
        FROM availability a
        JOIN employees e ON e.employee_id=a.employee_id
        JOIN shifts s ON s.shift_id=a.shift_id
        ORDER BY a.available_date DESC, e.employee_name, s.shift_name
    """)


@router.post("/availability", status_code=201)
def create_availability(payload: AvailabilityPayload, db: Session = Depends(get_db)):
    _require_active_employee(db, payload.employee_id)
    if not fetch_one(db, "SELECT shift_id FROM shifts WHERE shift_id=:id AND is_active=TRUE", {"id": payload.shift_id}):
        raise HTTPException(400, "Select an active shift.")
    duplicate = fetch_one(db, """SELECT availability_id FROM availability
        WHERE employee_id=:employee AND available_date=:day AND shift_id=:shift""",
        {"employee": payload.employee_id, "day": payload.available_date, "shift": payload.shift_id})
    if duplicate:
        raise HTTPException(409, "Availability is already configured for this employee, date and shift. Edit the existing record.")
    record_id = make_id()
    try:
        db.execute(text("""INSERT INTO availability
            (availability_id, employee_id, available_date, shift_id, is_available, reason)
            VALUES (:id, :employee, :day, :shift, :available, :reason)"""),
            {"id": record_id, "employee": payload.employee_id, "day": payload.available_date,
             "shift": payload.shift_id, "available": payload.is_available, "reason": payload.reason})
        db.commit()
        return {"message": "Availability saved.", "availability_id": record_id}
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, f"Could not save availability: {exc}")


@router.put("/availability/{availability_id}")
def update_availability(availability_id: str, payload: AvailabilityPayload, db: Session = Depends(get_db)):
    if not fetch_one(db, "SELECT availability_id FROM availability WHERE availability_id=:id", {"id": availability_id}):
        raise HTTPException(404, "Availability record not found.")
    _require_active_employee(db, payload.employee_id)
    if not fetch_one(db, "SELECT shift_id FROM shifts WHERE shift_id=:id AND is_active=TRUE", {"id": payload.shift_id}):
        raise HTTPException(400, "Select an active shift.")
    try:
        db.execute(text("""UPDATE availability SET employee_id=:employee, available_date=:day,
            shift_id=:shift, is_available=:available, reason=:reason WHERE availability_id=:id"""),
            {"id": availability_id, "employee": payload.employee_id, "day": payload.available_date,
             "shift": payload.shift_id, "available": payload.is_available, "reason": payload.reason})
        db.commit()
        return {"message": "Availability updated.", "availability_id": availability_id}
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, f"Could not update availability: {exc}")


@router.delete("/availability/{availability_id}")
def delete_availability(availability_id: str, db: Session = Depends(get_db)):
    if not fetch_one(db, "SELECT availability_id FROM availability WHERE availability_id=:id", {"id": availability_id}):
        raise HTTPException(404, "Availability record not found.")
    db.execute(text("DELETE FROM availability WHERE availability_id=:id"), {"id": availability_id})
    db.commit()
    return {"message": "Availability record deleted."}


@router.get("/leaves")
def list_leaves(db: Session = Depends(get_db)):
    return fetch_all(db, """SELECT l.leave_id, l.employee_id, e.employee_name,
        l.start_date, l.end_date, l.leave_type, l.status
        FROM leaves l JOIN employees e ON e.employee_id=l.employee_id
        ORDER BY l.start_date DESC, e.employee_name""")


@router.post("/leaves", status_code=201)
def create_leave(payload: LeavePayload, db: Session = Depends(get_db)):
    _require_active_employee(db, payload.employee_id)
    if payload.end_date < payload.start_date:
        raise HTTPException(400, "End date cannot be before start date.")
    overlap = fetch_one(db, """SELECT leave_id FROM leaves WHERE employee_id=:employee
        AND status IN ('Pending','Approved') AND start_date<=:end_date AND end_date>=:start_date""",
        {"employee": payload.employee_id, "start_date": payload.start_date, "end_date": payload.end_date})
    if overlap:
        raise HTTPException(409, "This employee already has a pending or approved leave overlapping those dates.")
    record_id = make_id()
    db.execute(text("""INSERT INTO leaves (leave_id, employee_id, start_date, end_date, leave_type, status)
        VALUES (:id, :employee, :start_date, :end_date, :type, 'Pending')"""),
        {"id": record_id, "employee": payload.employee_id, "start_date": payload.start_date,
         "end_date": payload.end_date, "type": payload.leave_type.strip()})
    db.commit()
    return {"message": "Leave request created with Pending status.", "leave_id": record_id, "status": "Pending"}


@router.patch("/leaves/{leave_id}/status")
def update_leave_status(leave_id: str, status: str, db: Session = Depends(get_db)):
    status = status.strip().capitalize()
    if status not in _VALID_STATUSES:
        raise HTTPException(400, "Status must be Pending, Approved or Rejected.")
    if not fetch_one(db, "SELECT leave_id FROM leaves WHERE leave_id=:id", {"id": leave_id}):
        raise HTTPException(404, "Leave request not found.")
    db.execute(text("UPDATE leaves SET status=:status WHERE leave_id=:id"), {"status": status, "id": leave_id})
    db.commit()
    return {"message": f"Leave request {status.lower()}.", "leave_id": leave_id, "status": status}


@router.get("/weekly-offs")
def list_weekly_offs(db: Session = Depends(get_db)):
    return fetch_all(db, """SELECT w.weekly_off_id, w.employee_id, e.employee_name,
        w.day_of_week, w.is_active FROM weekly_offs w
        JOIN employees e ON e.employee_id=w.employee_id
        ORDER BY e.employee_name, w.day_of_week""")


@router.post("/weekly-offs", status_code=201)
def create_weekly_off(payload: WeeklyOffPayload, db: Session = Depends(get_db)):
    _require_active_employee(db, payload.employee_id)
    day = payload.day_of_week.strip().capitalize()
    if day not in _VALID_DAYS:
        raise HTTPException(400, "day_of_week must be a weekday name.")
    duplicate = fetch_one(db, "SELECT weekly_off_id FROM weekly_offs WHERE employee_id=:employee AND day_of_week=:day AND is_active=TRUE",
                          {"employee": payload.employee_id, "day": day})
    if duplicate:
        raise HTTPException(409, "This weekly off is already configured for the employee.")
    record_id = make_id()
    db.execute(text("INSERT INTO weekly_offs (weekly_off_id, employee_id, day_of_week, is_active) VALUES (:id,:employee,:day,TRUE)"),
               {"id": record_id, "employee": payload.employee_id, "day": day})
    db.commit()
    return {"message": "Weekly off configured.", "weekly_off_id": record_id}


@router.patch("/weekly-offs/{weekly_off_id}/deactivate")
def deactivate_weekly_off(weekly_off_id: str, db: Session = Depends(get_db)):
    if not fetch_one(db, "SELECT weekly_off_id FROM weekly_offs WHERE weekly_off_id=:id", {"id": weekly_off_id}):
        raise HTTPException(404, "Weekly-off record not found.")
    db.execute(text("UPDATE weekly_offs SET is_active=FALSE WHERE weekly_off_id=:id"), {"id": weekly_off_id})
    db.commit()
    return {"message": "Weekly off deactivated."}


@router.get("/comp-offs")
def list_comp_offs(db: Session = Depends(get_db)):
    return fetch_all(db, """SELECT c.comp_off_id, c.employee_id, e.employee_name,
        c.comp_off_date, c.status, c.reason FROM comp_offs c
        JOIN employees e ON e.employee_id=c.employee_id
        ORDER BY c.comp_off_date DESC, e.employee_name""")


@router.post("/comp-offs", status_code=201)
def create_comp_off(payload: CompOffPayload, db: Session = Depends(get_db)):
    _require_active_employee(db, payload.employee_id)
    duplicate = fetch_one(db, "SELECT comp_off_id FROM comp_offs WHERE employee_id=:employee AND comp_off_date=:day AND status IN ('Pending','Approved')",
                          {"employee": payload.employee_id, "day": payload.comp_off_date})
    if duplicate:
        raise HTTPException(409, "A pending or approved comp-off already exists for this employee and date.")
    record_id = make_id()
    db.execute(text("""INSERT INTO comp_offs (comp_off_id, employee_id, comp_off_date, status, reason)
        VALUES (:id,:employee,:day,'Pending',:reason)"""),
        {"id": record_id, "employee": payload.employee_id, "day": payload.comp_off_date, "reason": payload.reason})
    db.commit()
    return {"message": "Comp-off request created with Pending status.", "comp_off_id": record_id, "status": "Pending"}


@router.patch("/comp-offs/{comp_off_id}/status")
def update_comp_off_status(comp_off_id: str, status: str, db: Session = Depends(get_db)):
    status = status.strip().capitalize()
    if status not in _VALID_STATUSES:
        raise HTTPException(400, "Status must be Pending, Approved or Rejected.")
    if not fetch_one(db, "SELECT comp_off_id FROM comp_offs WHERE comp_off_id=:id", {"id": comp_off_id}):
        raise HTTPException(404, "Comp-off request not found.")
    db.execute(text("UPDATE comp_offs SET status=:status WHERE comp_off_id=:id"), {"status": status, "id": comp_off_id})
    db.commit()
    return {"message": f"Comp-off {status.lower()}.", "comp_off_id": comp_off_id, "status": status}
