# Scholē

**AI-assisted timetabling for secondary schools.** Import your school's spreadsheets, state
your constraints in a form or in plain language, and get a conflict-checked weekly timetable
you can adjust, re-solve and export.

![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Next.js 15](https://img.shields.io/badge/Next.js-15-000000?logo=nextdotjs&logoColor=white)
![OR-Tools CP-SAT](https://img.shields.io/badge/OR--Tools-CP--SAT-4285F4)

Scholē is built for Tunisian private *lycées* and international schools. A constraint solver
([Google OR-Tools CP-SAT](https://developers.google.com/optimization/cp/cp_solver)) builds the
timetable. The language model only translates requests into typed rules, and a person approves
each change before it is applied.

[Features](#features) ·
[Quick start](#quick-start) ·
[Full setup](#full-setup-with-supabase) ·
[Architecture](#architecture) ·
[Testing](#testing) ·
[Known limits](#known-limits) ·
[Contributing](#contributing) ·
[License](#license)

## Features

- **Spreadsheet import.** Reads Excel and CSV files, recognises common column names, and
  reports data problems before anything is saved.
- **Constraints by form or by sentence.** Block times, limit daily or consecutive hours,
  require free days, and pin sessions. The co-pilot accepts French, English, Arabic and
  Tunisian Derja.
- **Standard, Ramadan and exam weeks.** Each has its own editable bell times and priorities.
- **Rooms and labs.** Room types and capacity, rooms shared by several classes, rooms reserved
  for one subject, and labs that alternate between half-classes every two weeks.
- **Explained failures.** When no timetable exists, the solver reports the shortage or the
  rules that conflict.
- **Lock and re-solve.** Pin the sessions you like, change a rule, and re-solve while moving as
  few sessions as possible.
- **Export.** Excel and PDF timetables by class, teacher or room.

## Quick start

Demo mode needs no database, account or API key. You need **Python 3.13** and **Node.js 22**.

```bash
git clone https://github.com/rayenFathallah/ai_driven_classes_scheduler.git
cd ai_driven_classes_scheduler
```

**1. Start the API** at <http://localhost:8000> (interactive docs at `/docs`).

<details open>
<summary>macOS / Linux</summary>

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
STORAGE_BACKEND=memory AUTH_MODE=dev MEMORY_STORE_PATH=.data/demo.json \
  .venv/bin/uvicorn app.main:app --reload
```

</details>

<details>
<summary>Windows (PowerShell)</summary>

```powershell
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
$env:STORAGE_BACKEND="memory"; $env:AUTH_MODE="dev"; $env:MEMORY_STORE_PATH=".data/demo.json"
.venv\Scripts\uvicorn app.main:app --reload
```

</details>

**2. Start the web app** in a second terminal, from the repository root.

<details open>
<summary>macOS / Linux</summary>

```bash
cd frontend
npm ci
NEXT_PUBLIC_DEMO_MODE=1 npm run dev
```

</details>

<details>
<summary>Windows (PowerShell)</summary>

```powershell
cd frontend
npm ci
$env:NEXT_PUBLIC_DEMO_MODE="1"
npm run dev
```

</details>

**3. Build a timetable.** Open <http://localhost:3000/app/data>, upload
[`samples/demo-lycee-12-classes.xlsx`](samples/demo-lycee-12-classes.xlsx), then go to
**Timetables** and select **New timetable**. To see the importer's checks, upload
[`samples/demo-with-errors.xlsx`](samples/demo-with-errors.xlsx) instead.

> [!WARNING]
> Demo mode turns sign-in off. Use it only on your own machine. The API refuses to start with
> `AUTH_MODE=dev` and a real database.

## Full setup with Supabase

1. Create a [Supabase](https://supabase.com) project and copy `.env.example` to `.env`. Fill in
   your project's values, replacing any project URL or host already there.
2. Apply the migrations in order, using the Supabase SQL editor or `psql`:

   ```bash
   for f in supabase/migrations/*.sql; do
     psql "$SUPABASE_DB_URL" -v ON_ERROR_STOP=1 --single-transaction -f "$f" || break
   done
   ```

   `SUPABASE_DB_URL` is your connection string. The direct `db.<ref>.supabase.co` host is
   IPv6-only, so use the Supavisor session pooler on an IPv4 network.
3. Start the web app, the API and a separate solver worker:

   ```bash
   docker compose up --build
   ```

To run without Docker, use the quick start commands without the demo variables, and put the
`NEXT_PUBLIC_*` values in `frontend/.env.local`.

### Main settings

[`.env.example`](.env.example) lists every setting.

| Variable | Values | Purpose |
|---|---|---|
| `STORAGE_BACKEND` | `postgres`, `memory` | Where data is stored |
| `AUTH_MODE` | `supabase`, `dev` | `dev` disables sign-in and requires `memory` storage |
| `WORKER_MODE` | `inline`, `external` | Solve inside the API, or in `python -m app.worker` |
| `SOLVER_WORKERS` | default `8` | CPU threads per solve |
| `COPILOT_PROVIDER` | `auto`, `gemini`, `heuristic` | `auto` uses Gemini if a key is set, then the offline parser |
| `GEMINI_API_KEY` | | Enables the Gemini co-pilot |

### Privacy

With Gemini enabled, each co-pilot request sends Google the text you typed, along with teacher
names, classes, rooms, subjects and existing rules. Set `COPILOT_PROVIDER=heuristic` to keep
all of it on your own server.

## Architecture

```mermaid
flowchart LR
    Web["Next.js web app"] --> API["FastAPI"]
    API --> DB[("PostgreSQL / Supabase")]
    API -. "constraint requests" .-> LLM["Gemini or offline parser"]
    Worker["Solver worker<br/>OR-Tools CP-SAT"] --> DB
```

The diagram shows the Docker setup. By default (`WORKER_MODE=inline`), the API runs the solver
itself.

```
backend/app/
  api/            HTTP routes
  services/       use cases: roster, slots, constraints, runs
  domain/         core data model (Pydantic)
  ingestion/      Excel/CSV import and data-quality checks
  constraints/    catalogue of rule types, validation, presets
  copilot/        Gemini and offline parsers, propose/approve flow
  engine/         CP-SAT engine, with no database or web dependencies
    modules/      one file per constraint family
    precheck.py   plain-language checks for impossible inputs
    verify.py     independent audit of every timetable
  timegrid/       bell-time presets and week grid
  worker/         solver job queue
  export/         Excel and PDF
  repositories/   PostgreSQL and in-memory storage
frontend/
  app/            pages
  components/     UI by feature
  lib/api.ts      the only code that calls the API
supabase/migrations/
samples/          demo workbooks with invented names
docs/             pilot documents (French)
```

**Tenant isolation.** The API connects to PostgreSQL with a privileged role, so every query must
be scoped by `school_id` in `repositories/`. Row-level security is a second barrier for clients
that connect directly.

### How the solver works

Each possible start time of each lesson is a Boolean variable.

- **Hard constraints** are never broken: weekly sessions, no overlap for teachers, classes or
  groups, room type, capacity and availability, blocked times, pins, and load limits.
- **Soft objectives** have weights you can edit per week type: gaps in teacher and class days,
  heavy subjects late in the day, repeated subjects, uneven days, long runs, stated
  preferences, and sessions moved by a re-solve.

Concrete rooms are assigned in a second step. A separate audit then checks the result, and a
timetable that fails it is discarded.

### Adding a constraint type

1. Define its parameters in `backend/app/constraints/catalog.py`.
2. Write a module in `backend/app/engine/modules/` and register it in `__init__.py`.
3. Add the matching check to `backend/app/engine/verify.py`.
4. Add tests in `backend/tests/`.

### Fortnightly labs

A lesson marked **A/B every 2 weeks** occupies one weekly slot, and half the class attends each
week. Two such lessons with the same **Lab pair** label run side by side, and the halves swap
the following week. Paired lessons need different teachers and the same number and length of
sessions.

If your data lists practicals as full-class lessons, run
`python -m scripts.setup_labs --school <name>` from `backend/` to preview a conversion. Add
`--apply` to save it.

## Testing

Run these from `backend/` with the virtual environment active:

```bash
pytest --deselect tests/test_stress.py   # fast suite
pytest tests/test_stress.py              # full-size solves, about 2 minutes
python -m scripts.benchmark --classes 12 24 30
```

The PostgreSQL tests are skipped unless `TEST_POSTGRES_DSN` points to a **throwaway** server,
because they create and drop a database and a role:

```bash
docker run --rm -d -p 55432:5432 -e POSTGRES_HOST_AUTH_METHOD=trust --name pg-test postgres:16
TEST_POSTGRES_DSN="host=127.0.0.1 port=55432 user=postgres dbname=postgres" pytest tests/test_postgres.py
docker stop pg-test
```

Check the web app from `frontend/`:

```bash
npx tsc --noEmit
npm run build
```

### Benchmarks

Generated school data, default rule presets, a 30-second solver limit and 8 threads, measured
on one development machine:

| Classes | Teachers | Weekly sessions | Week | Result | Total time |
|---:|---:|---:|---|---|---:|
| 24 | 54 | 642 | Standard | Feasible | 33.9 s |
| 30 | 65 | 803 | Standard | Feasible | 34.2 s |
| 24 | 54 | 642 | Ramadan | Feasible | 33.7 s |

*Feasible* means that every hard constraint is met, but the timetable is not proven to be the
best possible.

## Project status

Scholē is at an early stage. The engine, import, co-pilot and API have automated tests that use
in-memory storage. The Supabase deployment, the Docker images and use with a real school's data
have not been validated yet, so check every timetable before you publish it.

## Known limits

These are good places to contribute. Look for the matching
[issue](https://github.com/rayenFathallah/ai_driven_classes_scheduler/issues) before you start.

**Scheduling**
- Sessions last one or two slots, so 90-minute sessions are not modelled exactly.
- Alternating weeks are limited to the A/B lab pattern.
- Each lesson has a fixed teacher. The solver does not choose who teaches it.
- Large schools usually get a feasible timetable, not a proven optimum.
- A solve that has started cannot be cancelled.
- Ramadan and exam bell times are editable starting points, not official calendars.

**Co-pilot**
- The offline parser handles common phrasings only, and asks when it is unsure.

**Product**
- The interface is in English only.
- Each school has a single user account, with no roles.
- Rules can be switched on, switched off or deleted in the interface, but not edited.
- PDF export needs a font with Arabic glyphs installed on the server to print Arabic names.

**Engineering**
- There is no continuous integration, ESLint configuration or frontend test suite yet.

## Contributing

Bug reports, ideas and pull requests are welcome.

1. Pick an [open issue](https://github.com/rayenFathallah/ai_driven_classes_scheduler/issues),
   or open one to discuss a larger change.
2. Fork the repository and create a branch from `main`.
3. Make a focused change, and add tests for any change in behaviour.
4. Run the fast backend suite and the frontend checks above. Run the stress tests too if you
   changed the engine.
5. Open a pull request that explains the change and links the issue.

Never commit `.env` files, API keys or real school data. The workbooks in `samples/` are safe to
use in bug reports.

## License

Copyright (C) 2026 Rayen Ben Fathallah

Scholē is free software, licensed under the
[GNU Affero General Public License v3.0](LICENSE) only. If you distribute a modified version, or
let people use one over a network, you must offer those users its source code under the same
license.
