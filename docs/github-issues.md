# Issues to create

Each section is one GitHub issue: the heading is the title, and the text below **Labels** is the
body. `good first issue`, `help wanted`, `bug`, `enhancement` and `documentation` are GitHub's
default labels. Create `solver`, `backend`, `frontend`, `copilot` and `infra` yourself.

---

## 1. Add continuous integration with GitHub Actions

**Labels:** `infra`, `help wanted`

Nothing checks pull requests automatically. The PostgreSQL tests are also skipped by default, so
the migrations and `PostgresRepository` have not been validated on a real server.

**Done when**
- A workflow runs on pull requests and on pushes to `main`.
- It runs the backend tests on Python 3.13, with the stress tests in a separate or scheduled job.
- It starts a PostgreSQL 16 service and sets `TEST_POSTGRES_DSN`, so `tests/test_postgres.py` runs.
- It runs `npm ci`, `npx tsc --noEmit` and `npm run build` in `frontend/`.

---

## 2. Validate the Docker and Supabase setup end to end

**Labels:** `infra`, `documentation`, `help wanted`

The full setup in the README has not been tested from a clean clone.

**Done when**
- All migrations apply to a new Supabase project.
- `docker compose up --build` starts the web app, the API and the worker.
- Sign-up, import, solve and export work through the interface.
- The README is corrected wherever the steps differ, and bugs found have their own issues.

---

## 3. Add an ESLint configuration

**Labels:** `frontend`, `good first issue`

`npm run lint` opens a setup prompt because ESLint is not installed or configured. It also calls
`next lint`, which is deprecated and will be removed in Next.js 16.

**Done when**
- ESLint and the Next.js rules are installed and configured.
- The `lint` script calls the ESLint CLI, runs without prompts and passes.

---

## 4. Use the lockfile in the frontend Docker image

**Labels:** `infra`, `good first issue`

`frontend/Dockerfile` copies only `package.json` and runs `npm install`, so builds ignore
`package-lock.json` and can pick up different dependency versions.

**Done when**
- The image copies both files and runs `npm ci`.
- The image still builds.

---

## 5. Recognise science and technical labs in the offline parser

**Labels:** `bug`, `copilot`, `good first issue`

The offline parser recognises physics labs, computer labs and gyms, but not the `LAB_SCIENCE` and
`LAB_TECH` room types.

**Steps to reproduce**
1. Set `COPILOT_PROVIDER=heuristic`.
2. Send "Bloquer le labo SVT lundi matin" or "Block the science lab on Monday morning".

**Expected:** a proposal that blocks `LAB_SCIENCE`.
**Actual:** the parser asks who or what should be blocked.

**Done when**
- `find_target` in `backend/app/copilot/providers/heuristic.py` recognises both types in French
  and English.
- `backend/tests/test_copilot.py` covers them.

---

## 6. Extend the offline parser to more real phrasings

**Labels:** `copilot`, `enhancement`, `help wanted`

The offline parser handles common French, English, Arabic and Derja phrasings. It is the only
option for schools that do not want to send data to an external service. Native speakers of
Tunisian Derja can help a lot here, even without writing code: comment with sentences a school
would really use and what each one means.

**Done when**
- A set of example sentences in all four languages is added as tests.
- The parser handles more of them, and still asks a question instead of guessing.

---

## 7. Bundle a font with Arabic glyphs for PDF export

**Labels:** `backend`, `good first issue`

`backend/app/export/pdf.py` looks for fonts at three fixed system paths. If it finds none, it
falls back to Helvetica, which has no Arabic glyphs, so Arabic names do not print. The Docker
image installs DejaVu, but local macOS and Linux setups may not have a matching font.

**Done when**
- An openly licensed font covering Latin and Arabic (regular and bold) is included with its
  licence.
- PDF export uses it on every platform.
- A test checks that an Arabic name uses the bundled font.

---

## 8. Edit an existing rule in the interface

**Labels:** `frontend`, `enhancement`, `good first issue`

On the Rules page, a rule can be switched on, switched off or deleted. To change it, users must
delete it and create it again. The API already supports updates through
`PATCH /constraints/{rule_id}`.

**Done when**
- Each rule except a pinned session has an Edit action that opens `RuleForm` with its values.
- Saving updates the rule, and API validation errors are shown.

---

## 9. Cancel a solve in progress

**Labels:** `solver`, `backend`, `frontend`, `enhancement`

Once a solve starts, users must wait until it finishes, which can take as long as the time limit
of up to 5 minutes. Deleting the run does not stop the solver.

**Done when**
- A queued or running solve can be cancelled from the Timetables page.
- The solver stops shortly after, and the run is shown as cancelled.
- It works with both `WORKER_MODE=inline` and `WORKER_MODE=external`.

---

## 10. Support session lengths other than one or two slots

**Labels:** `solver`, `enhancement`, `help wanted`

One slot is one teaching period, and `duration_slots` accepts only 1 or 2. A 90-minute session
therefore has to reserve two one-hour slots, which wastes 30 minutes.

Please propose a design in this issue before you start. Two options are a finer time grid (for
example 30 minutes) and sessions with real start and end times.

**Done when**
- A 90-minute session occupies exactly 90 minutes.
- Import, database, solver, `verify.py`, the timetable view and exports all support it.
- The stress tests still find a timetable within their limits.

---

## 11. Support general alternating-week lessons

**Labels:** `solver`, `enhancement`

Alternating weeks exist only for labs where half-classes A and B take turns. A full-class lesson
taught every second week still takes its slot every week, so another lesson cannot share it.

**Done when**
- A lesson can be set to every week, week 1 only or week 2 only.
- Two lessons in opposite weeks can share the same class, teacher or room slot.
- `verify.py` checks each week separately, and the view and exports show the week.
- The existing A/B lab pattern still works.

---

## 12. Let the solver choose a teacher from eligible candidates

**Labels:** `solver`, `enhancement`

Every lesson must name one teacher. Schools often know who *can* teach a subject before deciding
who will.

**Done when**
- A lesson can list several eligible teachers, and a single fixed teacher still works.
- The solver picks one teacher per lesson and respects availability and load limits.
- All sessions of a lesson keep the same teacher.
- `verify.py` and the failure explanations cover the new choice.

---

## 13. Improve timetable quality for large schools

**Labels:** `solver`, `enhancement`, `help wanted`

With 24 to 30 classes, the solver uses its full 30 seconds and ends `FEASIBLE`. Users do not
know how much better the result could be.

Baseline for 30 classes, 803 sessions, 30 seconds and 8 threads: 48 teacher gap hours, 21 class
gap hours and 62 heavy-subject slots in the afternoon. The stress tests print these figures:
`pytest -s tests/test_stress.py`.

**Ideas:** a stronger starting solution, symmetry breaking, search strategies, or optimising the
objectives in stages.

**Done when**
- A change measurably improves these figures at the same time limit, compared over several
  random seeds.
- The run report shows the solver's optimality gap.

---

## 14. Confirm Ramadan and exam bell times with schools

**Labels:** `documentation`, `help wanted`

The bell times in `backend/app/timegrid/presets.py` are starting points, not official calendars.
You do not need to write code to help: share the times your school uses, or a link to an official
source. Please leave out personal data.

**Done when**
- The presets are based on a cited source or on several schools' schedules.
- The source is recorded next to the presets.

---

## 15. Translate the interface into French and Arabic

**Labels:** `frontend`, `enhancement`, `help wanted`

The co-pilot understands French and Arabic, but the interface, solver messages and exports are
in English only.

**Done when**
- Interface text is in translation files, and users can switch language.
- French is complete. Arabic can follow in a separate pull request, with a right-to-left layout.
- There is an agreed approach for messages produced by the backend.

---

## 16. Support several users and roles per school

**Labels:** `backend`, `frontend`, `enhancement`

One account equals one school: the user ID is used as the school ID in
`backend/app/core/auth.py` and in the row-level security policies. Staff must share a login.

**Done when**
- A school can have several members, each with a role such as administrator or read-only.
- The API and the row-level security policies enforce membership and roles.
- A migration keeps existing schools and their data.
- Tests show that users cannot reach another school's data.

---

## 17. Add frontend tests

**Labels:** `frontend`, `help wanted`

The frontend has no automated tests.

**Done when**
- One end-to-end test runs in demo mode: import a sample workbook, solve, lock a session,
  re-solve and export.
- `components/schedule/layout.ts` has unit tests.
- The commands are in the README.
