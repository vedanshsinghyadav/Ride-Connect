# RideConnect

A ride-sharing and coordination platform for UPES students in Dehradun. Students who are already travelling share their spare seats; students looking for a ride ask to join and split the cost.

RideConnect is **not** a taxi-booking app. Students arrange their own transport, and RideConnect helps them find each other. It is an independent student project, not affiliated with or endorsed by UPES.

## Current status

In development, and **not ready for real students**.

| Part | Status |
|---|---|
| Backend API: accounts, rides, search, join requests, contributions, chat | Working, with known gaps |
| Frontend | Design preview with sample rides; not connected to the backend yet |
| Verification emails, ID upload, notifications | Not built |
| SOS alerts, trusted contacts, ratings, ride completion | Not built |
| Android app, AI matching | Ideas only |

## Requirements

- Python 3.11 or newer
- Node.js 22.12 or newer (20.19+ also works)
- Docker, only if you want PostgreSQL instead of the default SQLite file

## Run the backend

From the repository root, on Windows (PowerShell):

```powershell
Copy-Item .env.example .env
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```

On macOS or Linux, use `cp .env.example .env` and `source .venv/bin/activate` instead.

The API runs at <http://localhost:8000>, with interactive documentation at <http://localhost:8000/docs>.

`alembic upgrade head` creates the database tables. Run it again whenever you pull new migrations.

### Use PostgreSQL

1. Uncomment `DATABASE_URL` in `.env`.
2. Start the database from the repository root: `docker compose up -d postgres`
3. Run `alembic upgrade head` from `backend/`.

## Run the frontend

```powershell
cd frontend
npm ci
npm run dev
```

Open <http://localhost:5173>.

## Checks

GitHub runs these on every push to `main` or `develop`, and on pull requests to them.

From `backend/`, with the virtual environment active:

```powershell
ruff check app tests alembic
pytest -q
```

From `frontend/`:

```powershell
npm run typecheck
npm run build
```

## Change the database

The models in `backend/app/models/` define the database. After changing one, create a migration, read it, then apply it:

```powershell
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
```

A test fails if the models and migrations disagree.

## Project layout

```
backend/
  app/core/       settings, database, security, rate limiting
  app/models/     database models
  app/modules/    one folder per feature: auth, rides, discovery, chat, ...
  alembic/        database migrations
  tests/
frontend/src/     React + TypeScript design preview
docs/             design documents; many describe planned features
```

The documents in `docs/` were written before the code and describe a larger system than exists today. Where they disagree with the code, the code is correct.

To report a security problem, see [SECURITY.md](SECURITY.md).
