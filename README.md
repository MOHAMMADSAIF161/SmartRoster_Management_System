# SmartRoster Management System

SmartRoster is a browser-based roster management application for planning, generating, validating, viewing, and managing monthly employee rosters across multiple brands, processes, and operational pods.

## Technology Stack

| Component | Technology | Purpose |
|---|---|---|
| Frontend | React.js + Vite | Manager interface and roster views |
| Backend | Python + FastAPI | REST APIs and application logic |
| Database | PostgreSQL (Neon) | Centralized relational data |
| ORM | SQLAlchemy | Database access |
| Migrations | Alembic | Database schema changes |
| Scheduling | Google OR-Tools CP-SAT | Constraint-based roster generation |
| Public holidays | Calendarific API | External holiday information |
| Version control | Git + GitHub | Source-code management |
| Hosting | Render | Frontend and backend deployment |

## Main Features

- Centralized employee, pod, brand, process, shift, and eligibility data.
- Working-day and coverage-rule configuration.
- Employee availability, leave, weekly-off, and comp-off management.
- Monthly roster generation using OR-Tools CP-SAT.
- Public holiday retrieval through an external calendar API.
- Roster validation and conflict reporting.
- Company-wide, pod-wise, brand-wise, process-wise, and employee-wise views.
- Manual roster changes and absence-replacement workflows.
- Roster history and audit information, where configured.

## Project Structure

```text
RosterManagement/
├── Backend/
│   ├── app/
│   │   ├── api/
│   │   ├── db/
│   │   ├── models/
│   │   ├── scheduler/
│   │   ├── services/
│   │   └── main.py
│   ├── alembic/
│   ├── alembic.ini
│   └── requirements.txt
├── SmartRoster_Frontend/
│   ├── src/
│   ├── public/
│   ├── package.json
│   └── vite.config.js
└── README.md
```

The exact folders may differ slightly in the current repository.

## Quick Start

See [SETUP_INSTRUCTIONS.md](SETUP_INSTRUCTIONS.md) for full setup instructions.

## Environment Variables

Backend `.env` (use the exact names expected by your backend configuration):

```env
DATABASE_URL=your_neon_postgresql_connection_string
CALENDARIFIC_API_KEY=your_calendarific_api_key
```

Frontend `.env`:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

Never commit real credentials or `.env` files to GitHub.

## API Documentation

After starting the backend, open:

```text
http://127.0.0.1:8000/docs
```

## Monthly Roster Generation

```http
POST /roster/generate/{year}/{month}
```

Example:

```http
POST /roster/generate/2027/1
```

The scheduler uses the configured employee data, working rules, coverage requirements, availability, and other constraints. A schedule may be infeasible if no assignment satisfies all hard constraints.

## Shared Database

Authorized team members can connect to the same Neon database by configuring the approved connection string in their local backend `.env` file. Use the same Neon project, branch, and database. Keep credentials private, do not place them in frontend code, and do not commit `.env` files to GitHub.


### 1. How did we model employees, brands, processes, pods, and their relationships?
In my project, I used PostgreSQL to store all the information in separate tables.

For example, I created separate tables for employees, brands, processes, and pods. I connected these tables using IDs and relationships.

I also created tables to manage employee eligibility and resource allocations. This helps the system understand which employee can work on which brand and process.
### 2. How does your system generate a roster and check the constraints?
First, the manager selects the month and year.

Then the system collects employee details, availability, leaves, weekly offs, working rules, and coverage requirements from the database.

It also fetches public holidays from an external calendar API.

After collecting everything, I use Google OR-Tools to generate the roster. It checks the conditions and tries to assign suitable employees to the required shifts.

After generation, the system validates the roster and identifies conflicts or coverage gaps.
### 3. How did we handle single-resource brands and brands with multiple employees?
I handled this using coverage rules.

For example, if a brand requires only one employee, I configure the minimum requirement as one.

If another brand requires three employees, I configure the requirement as three.

The same scheduling algorithm handles both situations based on the configured requirements.
### 4. What happens when an employee manages all processes for a brand but is unavailable?
In that situation, the system first checks whether another eligible employee is available.

It checks their availability, leave details, weekly offs, and existing assignments.

If it finds a suitable employee, it assigns that person as a replacement and records the change in the audit log.

If no suitable employee is available, the system needs manager intervention.
### 5. How does your system handle conflicting requirements or insufficient staffing?
I use two levels of checking.

First, during roster generation, OR-Tools checks whether all the scheduling constraints can be satisfied.

If there are not enough eligible employees, it may return an infeasible result.

Second, after generation, I use a validation process to identify issues like double booking, coverage gaps, leave conflicts, and other rule violations.

The manager can review these issues and take action.
### 6. Which parts did you automate, and which did you leave under human control?
I automated monthly roster generation, employee filtering, availability checking, holiday retrieval, and conflict validation.

I kept employee management, leave approvals, coverage configuration, manual changes, and final publishing under manager control.

I followed this approach because the system can handle repetitive scheduling work, but important operational decisions should remain with the manager.
### 7. If the company doubled its team and brand count, what would you change?
If the company grows, I would first focus on improving performance.

I would optimize database queries, improve the scheduling algorithm, and introduce background processing for larger roster-generation tasks.

I would also add better monitoring and testing to make sure the application works properly with larger datasets.
### 8. If we had one additional week, what would you improve first?
I would first improve roster generation and validation.

I would make the system provide clearer explanations when it cannot generate a valid roster.

I would also improve the absence-replacement workflow, test more real-world scenarios, and improve workload balancing between employees.

My main goal would be to make the application more reliable and easier for managers to use.
