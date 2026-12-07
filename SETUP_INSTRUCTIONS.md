# SmartRoster Setup Instructions

These instructions explain how to run SmartRoster locally while using the shared Neon PostgreSQL database.

## 1. Prerequisites

Install:
- Python version supported by the backend dependencies.
- Node.js LTS and npm.
- Git.
- Access to the SmartRoster repository.
- Authorized Neon database connection details.
- Calendarific API key if required by the backend.

## 2. Get the Project

Clone the repository:

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd RosterManagement
```

Alternatively, extract the project ZIP and open the extracted folder.

## 3. Configure the Backend

Open a terminal in `Backend`:

```bash
cd Backend
```

Create and activate a virtual environment.

**Windows PowerShell:**

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**macOS / Linux:**

```bash
python3 -m venv venv
source venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Create `Backend/.env`:

```env
DATABASE_URL=your_neon_postgresql_connection_string
CALENDARIFIC_API_KEY=your_calendarific_api_key
```

Use the exact variable names read by the current backend configuration. Keep the real values private.

## 4. Apply Database Migrations

From the `Backend` directory, with the virtual environment active:

```bash
alembic upgrade head
```

This applies the migrations included in the project. Do not run seed scripts against the shared database unless the team has agreed to do so; they may insert duplicate or sample records.

## 5. Start the Backend

From `Backend`:

```bash
uvicorn app.main:app --reload
```

Backend address:

```text
http://127.0.0.1:8000
```

Interactive API documentation:

```text
http://127.0.0.1:8000/docs
```

Keep this terminal running.

## 6. Configure the Frontend

Open a second terminal:

```bash
cd SmartRoster_Frontend
npm install
```

Create `SmartRoster_Frontend/.env`:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

This URL assumes the backend is running locally on port 8000.

## 7. Start the Frontend

From `SmartRoster_Frontend`:

```bash
npm run dev
```

Open the URL printed by Vite, usually:

```text
http://localhost:5173
```

## 8. Verify the Setup

1. Confirm the backend is running.
2. Open `/docs` and check that FastAPI's API documentation loads.
3. Confirm the frontend opens in the browser.
4. Check that frontend requests reach the backend.
5. Confirm the backend connects to Neon.
6. Test roster generation only after confirming master data, working rules, coverage rules, and employee availability.
7. Validate the generated roster and review reported conflicts or coverage gaps.

## 9. Shared Neon Database Rules

All authorized team members should use the same Neon project, branch, and database.

- Prefer a dedicated database role with only the required permissions instead of sharing the Neon owner credentials.
- Share secrets only through an approved secure channel.
- Never commit `.env` files or credentials to GitHub.
- Coordinate schema migrations with the team.
- Do not run destructive SQL or sample-data imports against the shared database without approval.

## 10. Troubleshooting

**Backend cannot connect to Neon**
- Check the `DATABASE_URL` value.
- Confirm the Neon project and branch are active.
- Check SSL settings and database-role permissions.

**`ModuleNotFoundError`**
- Activate the virtual environment.
- Install dependencies using `pip install -r requirements.txt`.
- Run Uvicorn from the `Backend` directory.

**Frontend cannot fetch backend data**
- Confirm FastAPI is running.
- Check `VITE_API_BASE_URL`.
- Confirm backend CORS allows `http://localhost:5173`.
- Restart Vite after changing frontend environment variables.

**Database table or column is missing**
- Run `alembic upgrade head`.
- If migration fails, share the full error with the team before manually changing the shared database.

**Roster generation is infeasible**
Review eligible employees for each required brand-process-shift slot, eligibility mappings, availability, approved leave, weekly offs, comp-offs, working-day rules, and coverage minimums. Do not remove business constraints without manager approval.

## 11. Git Ignore

Add these entries to `.gitignore`:

```gitignore
.env
.venv/
venv/
node_modules/
dist/
__pycache__/
*.pyc
```

Never upload a real `.env` file containing database passwords or API keys to GitHub.
