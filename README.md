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
