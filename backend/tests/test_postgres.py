"""
Migrations + PostgresRepository against a real server. Skipped unless
TEST_POSTGRES_DSN points at a THROWAWAY server whose role may create databases, e.g.

    TEST_POSTGRES_DSN="host=127.0.0.1 port=55432 user=postgres dbname=postgres"

A scratch database is created and dropped; nothing else on the server is touched.
"""

import os
import uuid
from pathlib import Path

import psycopg2
import pytest
from psycopg2.extensions import make_dsn, parse_dsn

from app.copilot import service as copilot
from app.core.errors import ConflictError
from app.demo.generator import generate
from app.domain.models import Roster, ScheduleMode
from app.ingestion.service import run_import
from app.ingestion.workbook import roster_rows, write_workbook
from app.repositories.postgres import PostgresRepository
from app.services import constraints, roster, runs, slots
from app.worker.runner import run_one

DSN = os.environ.get("TEST_POSTGRES_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_POSTGRES_DSN is not set")

MIGRATIONS = sorted((Path(__file__).resolve().parents[2] / "supabase" / "migrations").glob("*.sql"))
SCHOOL, OTHER = str(uuid.uuid4()), str(uuid.uuid4())

# The parts of Supabase the migrations rely on.
SUPABASE_STUB = """
create schema auth;
create table auth.users (id uuid primary key, raw_user_meta_data jsonb);
create function auth.uid() returns uuid language sql stable as
    $$ select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid $$;
"""


def execute(dsn: str, statement: str, params=None):
    connection = psycopg2.connect(dsn)
    try:
        connection.autocommit = True
        with connection.cursor() as cur:
            cur.execute(statement, params)
            return cur.fetchall() if cur.description else None
    finally:
        connection.close()


@pytest.fixture(scope="module")
def database():
    name = f"phase1_test_{uuid.uuid4().hex[:8]}"
    execute(DSN, f"create database {name}")
    dsn = make_dsn(**{**parse_dsn(DSN), "dbname": name})
    try:
        execute(dsn, SUPABASE_STUB)
        previous = [m for m in MIGRATIONS if m.name < "0004"]
        current = [m for m in MIGRATIONS if m.name >= "0004"]
        for migration in previous:
            execute(dsn, migration.read_text(encoding="utf-8"))
        # Data entered through the previous version of the product.
        execute(dsn, "insert into auth.users values (%s, '{\"school_name\": \"Ancienne\"}')", (OTHER,))
        execute(dsn, """
            insert into professors (id, school_id, name) values
                ('aaaaaaaa-0000-0000-0000-000000000001', %(s)s, 'Old Prof');
            insert into classes (id, school_id, name, level, student_count) values
                ('aaaaaaaa-0000-0000-0000-000000000002', %(s)s, '10A', '10', 28);
            insert into rooms (school_id, name, capacity, is_lab) values (%(s)s, 'Lab', 24, true);
            insert into class_sessions (school_id, class_id, professor_id, subject, duration_minutes, requires_lab)
                values (%(s)s, 'aaaaaaaa-0000-0000-0000-000000000002',
                        'aaaaaaaa-0000-0000-0000-000000000001', 'Chemistry', 90, true);
        """, {"s": OTHER})
        for migration in current * 2:  # the new migrations must be safe to run again
            execute(dsn, migration.read_text(encoding="utf-8"))
        execute(dsn, "insert into auth.users values (%s, '{\"school_name\": \"Pilot\"}')", (SCHOOL,))
        yield dsn
    finally:
        execute(DSN, f"drop database if exists {name} with (force)")


@pytest.fixture(scope="module")
def repo(database):
    return PostgresRepository(dsn=database)


def test_previous_version_data_is_carried_over(repo):
    data = roster.load_roster(repo, OTHER)
    assert [t.full_name for t in data.teachers] == ["Old Prof"]
    assert data.class_groups[0].class_name == "10A"
    assert data.rooms[0].room_type.value == "LAB_PHYSICS"
    lesson = data.requirements[0]
    assert (lesson.subject_name, lesson.duration_slots, lesson.required_room_type.value) == (
        "Chemistry", 2, "LAB_PHYSICS")


def test_import_solve_approve_and_isolation(repo):
    sample = write_workbook(roster_rows(generate(3)))
    report = run_import(repo, SCHOOL, [("s.xlsx", sample)], commit=True)
    assert report.committed, report.issues
    again = run_import(repo, SCHOOL, [("s.xlsx", sample)], commit=True)
    assert all(sum(c.values()) == 0 for c in again.changes.values()), again.changes

    custom = [s.model_dump(mode="json") for s in slots.get_slots(repo, SCHOOL, ScheduleMode.STANDARD)[0]]
    slots.replace_slots(repo, SCHOOL, ScheduleMode.STANDARD, custom)
    slots.replace_slots(repo, SCHOOL, ScheduleMode.STANDARD, custom)
    stored, is_custom = slots.get_slots(repo, SCHOOL, ScheduleMode.STANDARD)
    assert is_custom and len(stored) == 40 and stored[0].start_time == "08:00"

    weights = constraints.get_weights(repo, SCHOOL, ScheduleMode.STANDARD)
    weights.teacher_gap = 7
    constraints.save_weights(repo, SCHOOL, ScheduleMode.STANDARD, weights)
    assert constraints.get_weights(repo, SCHOOL, ScheduleMode.STANDARD).teacher_gap == 7

    teacher = roster.load_roster(repo, SCHOOL).teachers[0]
    proposal = copilot.propose(repo, SCHOOL, f"Block {teacher.code} on Monday", ScheduleMode.STANDARD)
    assert copilot.approve(repo, SCHOOL, proposal.id).state.value == "APPROVED"
    assert copilot.list_proposals(repo, SCHOOL)[0].decided_at

    first = runs.create_run(repo, SCHOOL, ScheduleMode.STANDARD, 10)
    assert run_one(repo, None, 8)
    done = runs.get_run(repo, SCHOOL, first.id)
    assert done.state.value == "SUCCEEDED" and done.status.value in ("OPTIMAL", "FEASIBLE"), done.message
    assert not run_one(repo, None, 8)

    session = runs.result_of(done).assignments[0]
    runs.pin_session(repo, SCHOOL, first.id, session.requirement_id, session.day, session.slot_index)
    second = runs.create_run(repo, SCHOOL, ScheduleMode.STANDARD, 10, base_run_id=first.id)
    assert run_one(repo, second.id, 8)
    assert runs.compare(repo, SCHOOL, second.id, None)["against"] == first.id
    assert [r["id"] for r in repo.list_run_summaries(SCHOOL)] == [second.id, first.id]

    # Another school sees nothing and cannot overwrite by id.
    assert repo.get("runs", OTHER, first.id) is None
    assert not repo.delete("teachers", OTHER, teacher.id)
    with pytest.raises(ConflictError):
        repo.save("teachers", OTHER, teacher.model_dump(mode="json"))

    roster.delete(repo, SCHOOL, "teachers", teacher.id)
    assert not any(r.teacher_id == teacher.id for r in roster.load_roster(repo, SCHOOL).requirements)


def test_failed_transaction_changes_nothing(repo):
    before = roster.load_roster(repo, SCHOOL)
    with pytest.raises(RuntimeError):
        with repo.transaction():
            roster.replace_roster(repo, SCHOOL, before, Roster())
            raise RuntimeError("boom")
    assert roster.load_roster(repo, SCHOOL) == before


def test_stale_runs_are_failed(repo):
    run = runs.create_run(repo, SCHOOL, ScheduleMode.STANDARD, 10)
    assert repo.claim_run(run.id)
    assert repo.fail_stale_runs(0) == 1
    assert runs.get_run(repo, SCHOOL, run.id).state.value == "FAILED"


def test_row_level_security_limits_direct_clients(database):
    execute(database, "create role client_role; grant usage on schema public, auth to client_role; "
                      "grant select on all tables in schema public to client_role")
    try:
        rows = execute(database, "set role client_role; set request.jwt.claim.sub = %s; "
                                 "select distinct school_id::text from teachers", (OTHER,))
        assert rows == [(OTHER,)]
    finally:
        execute(database, "drop owned by client_role; drop role client_role")
