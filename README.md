# RideConnect

A ride-sharing and coordination platform for UPES students in Dehradun. Students who are already travelling share their spare seats; students looking for a ride ask to join and split the cost.

RideConnect is **not** a taxi-booking app. Students arrange their own transport, and RideConnect helps them find each other. It is an independent student project, not affiliated with or endorsed by UPES.

## Current status

In development, and **not ready for real students**.

| Part | Status |
|---|---|
| Backend API: accounts, student ID approval, rides, search, join requests, contributions, chat, in-app notifications | Working, with known gaps |
| Frontend | Design preview with sample rides; not connected to the backend yet |
| Push notifications | Not built |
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

The backend does not start without `APP_ENV`, which `.env.example` sets to `development`. That mode uses keys printed in this repository, so never use it on a server that others can reach.

### Use PostgreSQL

1. Uncomment `DATABASE_URL` in `.env`.
2. Start the database from the repository root: `docker compose up -d postgres`
3. Run `alembic upgrade head` from `backend/`.

### Accounts and admins

| A student who has | Can |
|---|---|
| Registered | Log in and confirm their email |
| Confirmed their UPES email | Search, view and join rides, and upload a student ID |
| Had their student ID approved by an admin | Also offer rides, and join rides limited to approved or female students |

In development, emails are not sent. The codes appear in the server log instead. To send real email, fill in the `SMTP_` settings and `EMAIL_FROM` in `.env`.

To create the first admin, register in the app, confirm the email, then run this from `backend/`:

```powershell
python -m app.manage make-admin your.name@stu.upes.ac.in
```

`remove-admin` takes the role away again. Student ID photos are encrypted, visible only to admins, and deleted as soon as an admin approves or rejects them.

### Before putting it on a server

- Set `APP_ENV` to `staging` or `production`, and set the three keys and the `SMTP_` settings described in `.env.example`.
- Keep a copy of `LOOKUP_HASH_KEY` and never change it. SAP IDs and vehicle numbers can no longer be looked up without it, so duplicates would go unnoticed.
- Back up the database before running migration 0004. It cannot be undone once there are accounts.
- Run one server process. Rate limits and live chat are kept in memory and are not shared between processes.
- Behind a proxy, start uvicorn with `--proxy-headers` and `--forwarded-allow-ips` set to the proxy's address. Otherwise all visitors share the proxy's rate limit.

### Exact locations

Only a ride's creator and accepted passengers see its exact positions. Everyone else sees listed public places as they are, and any other point rounded to about 1 km. Names are shown as typed, so creators should not put a home address in one.

### Kinds of ride

| `ride_type` | Meaning |
|---|---|
| `PLANNED_TRIP` | Planning to share; nothing is booked yet |
| `EXISTING_CAB` | The creator has booked a cab |
| `PERSONAL_VEHICLE` | The creator is driving their own verified vehicle |

Contributions split a trip's cost, so together they can never exceed it. A passenger can record a cash payment, and the creator confirms receiving it.

Common places are listed in `backend/app/core/places.py`. Any other place, such as a hometown, can be given by name alone.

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

The tests use SQLite. To run them on PostgreSQL as GitHub also does, set `TEST_DATABASE_URL` first; each test uses a temporary schema that is removed afterwards.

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
  app/modules/    one folder per feature: auth, rides, discovery, places, chat, ...
  alembic/        database migrations
  tests/
frontend/src/     React + TypeScript design preview
docs/             design documents; many describe planned features
```

The documents in `docs/` were written before the code and describe a larger system than exists today. Where they disagree with the code, the code is correct.

To report a security problem, see [SECURITY.md](SECURITY.md).
