"""Supabase / PostgreSQL storage. Schema: supabase/migrations/0004_phase1.sql."""

from __future__ import annotations

import threading
from contextlib import contextmanager
from datetime import datetime, time

import psycopg2
import psycopg2.extras
from psycopg2 import sql
from psycopg2.pool import ThreadedConnectionPool

from app.core.errors import ConflictError
from app.repositories.base import Repository

POOL_SIZE = 10

# collection -> (table, columns, json columns). Identifiers come only from this map.
TABLES: dict[str, tuple[str, tuple[str, ...], tuple[str, ...]]] = {
    "teachers": ("teachers", (
        "id", "code", "full_name", "employment_type", "max_weekly_slots", "max_daily_slots",
        "max_gaps_per_day"), ()),
    "rooms": ("rooms", ("id", "name", "room_type", "capacity", "max_parallel_classes", "subject"), ()),
    "class_groups": ("classes_and_groups", (
        "id", "grade_level", "track", "class_name", "subgroup", "student_count"), ()),
    "requirements": ("requirements", (
        "id", "class_group_id", "subject_name", "teacher_id", "required_room_type", "sessions_per_week",
        "duration_slots", "heavy_subject", "mode", "fortnightly", "pair_label"), ()),
    "time_slots": ("time_slots", (
        "id", "mode", "day_of_week", "slot_index", "start_time", "end_time", "is_peak_morning"), ()),
    "rules": ("constraint_rules", (
        "id", "type", "mode", "is_hard", "weight", "enabled", "source", "note", "params"), ("params",)),
    "proposals": ("constraint_proposals", (
        "id", "mode", "request_text", "provider", "state", "operations", "diff", "clarification", "warnings",
        "created_at", "decided_at"), ("operations", "diff", "warnings")),
    "runs": ("solver_runs", (
        "id", "mode", "state", "status", "message", "solve_time_ms", "objective_score", "time_limit_seconds",
        "base_run_id", "request_json", "result_json", "pinned_assignments_json", "created_at", "started_at",
        "finished_at"), ("request_json", "result_json", "pinned_assignments_json")),
}
SCHOOL_COLUMNS = ("id", "name", "track_type", "slot_template_id")


def _plain(row: dict) -> dict:
    out = {}
    for key, value in row.items():
        if key == "school_id":
            continue
        if isinstance(value, datetime):
            value = value.isoformat()
        elif isinstance(value, time):
            value = value.strftime("%H:%M")
        out[key] = value
    return out


class PostgresRepository(Repository):
    def __init__(self, **connect_args):
        self._connect_args = connect_args
        self._pool = None
        self._pool_lock = threading.Lock()
        self._slots = threading.BoundedSemaphore(POOL_SIZE)
        self._local = threading.local()

    def _get_pool(self) -> ThreadedConnectionPool:
        with self._pool_lock:
            if self._pool is None:
                self._pool = ThreadedConnectionPool(1, POOL_SIZE, **self._connect_args)
            return self._pool

    @staticmethod
    def _checkout(pool):
        """A connection proven alive. Poolers drop idle connections (a solve can leave
        one idle for a minute), which psycopg2 only notices on the next query."""
        for attempt in range(POOL_SIZE + 1):
            conn = pool.getconn()
            try:
                with conn.cursor() as cur:
                    cur.execute("select 1")
                return conn
            except (psycopg2.OperationalError, psycopg2.InterfaceError):
                pool.putconn(conn, close=True)
                if attempt == POOL_SIZE:
                    raise

    @contextmanager
    def transaction(self):
        if getattr(self._local, "conn", None) is not None:
            yield  # join the surrounding transaction
            return
        with self._slots:
            pool = self._get_pool()
            conn = self._checkout(pool)
            self._local.conn = conn
            try:
                yield
                conn.commit()
            except psycopg2.errors.UniqueViolation as exc:
                conn.rollback()
                raise ConflictError("A record with the same name already exists.") from exc
            except BaseException:
                if not conn.closed:
                    conn.rollback()
                raise
            finally:
                self._local.conn = None
                pool.putconn(conn, close=bool(conn.closed))

    @contextmanager
    def _cursor(self):
        with self.transaction():
            with self._local.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                yield cur

    def get_school(self, school_id):
        columns = sql.SQL(", ").join(map(sql.Identifier, SCHOOL_COLUMNS))
        with self._cursor() as cur:
            cur.execute("insert into schools (id, name) values (%s, 'Unnamed School') on conflict (id) do nothing",
                        (school_id,))
            cur.execute(sql.SQL("select {} from schools where id = %s").format(columns), (school_id,))
            return dict(cur.fetchone())

    def update_school(self, school_id, fields):
        names = [c for c in fields if c in SCHOOL_COLUMNS and c != "id"]
        self.get_school(school_id)
        if names:
            assignments = sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(n)) for n in names)
            with self._cursor() as cur:
                cur.execute(sql.SQL("update schools set {} where id = %s").format(assignments),
                            [fields[n] for n in names] + [school_id])
        return self.get_school(school_id)

    def _select(self, collection, columns=None):
        table, all_columns, _ = TABLES[collection]
        return sql.SQL("select {} from {}").format(
            sql.SQL(", ").join(map(sql.Identifier, columns or all_columns)), sql.Identifier(table))

    def list(self, collection, school_id, **filters):
        _, columns, _ = TABLES[collection]
        query = self._select(collection) + sql.SQL(" where school_id = %s")
        values = [school_id]
        for name, value in filters.items():
            if name not in columns:
                raise ValueError(f"unknown filter {name}")
            # Compared as text so a malformed id matches nothing instead of raising.
            query += sql.SQL(" and {}::text = %s").format(sql.Identifier(name))
            values.append(value)
        with self._cursor() as cur:
            cur.execute(query, values)
            return [_plain(r) for r in cur.fetchall()]

    def get(self, collection, school_id, record_id):
        query = self._select(collection) + sql.SQL(" where school_id = %s and id::text = %s")
        with self._cursor() as cur:
            cur.execute(query, (school_id, record_id))
            row = cur.fetchone()
            return _plain(row) if row else None

    def save(self, collection, school_id, record):
        table, columns, json_columns = TABLES[collection]
        names = [c for c in columns if c in record]
        values = [
            psycopg2.extras.Json(record[c]) if c in json_columns and record[c] is not None else record[c]
            for c in names
        ]
        updates = sql.SQL(", ").join(
            sql.SQL("{0} = excluded.{0}").format(sql.Identifier(c)) for c in names if c != "id")
        # The WHERE clause stops one school from overwriting another school's row by id.
        query = sql.SQL(
            "insert into {table} as t (school_id, {columns}) values (%s, {values}) "
            "on conflict (id) do update set {updates} where t.school_id = excluded.school_id"
        ).format(
            table=sql.Identifier(table),
            columns=sql.SQL(", ").join(map(sql.Identifier, names)),
            values=sql.SQL(", ").join(sql.Placeholder() * len(names)),
            updates=updates,
        )
        with self._cursor() as cur:
            cur.execute(query, [school_id] + values)
            if cur.rowcount == 0:
                raise ConflictError("This record id is already in use.")

    def delete(self, collection, school_id, record_id):
        table = TABLES[collection][0]
        with self._cursor() as cur:
            cur.execute(sql.SQL("delete from {} where school_id = %s and id::text = %s").format(sql.Identifier(table)),
                        (school_id, record_id))
            return cur.rowcount > 0

    def get_weights(self, school_id, mode):
        with self._cursor() as cur:
            cur.execute("select weights from constraint_profiles where school_id = %s and mode = %s",
                        (school_id, mode))
            row = cur.fetchone()
            return row["weights"] if row else None

    def save_weights(self, school_id, mode, weights):
        with self._cursor() as cur:
            cur.execute(
                "insert into constraint_profiles (school_id, mode, weights) values (%s, %s, %s) "
                "on conflict (school_id, mode) do update set weights = excluded.weights, updated_at = now()",
                (school_id, mode, psycopg2.extras.Json(weights)))

    def list_run_summaries(self, school_id, limit=30):
        columns = [c for c in TABLES["runs"][1] if c not in ("request_json", "result_json")]
        query = self._select("runs", columns) + sql.SQL(" where school_id = %s order by created_at desc limit %s")
        with self._cursor() as cur:
            cur.execute(query, (school_id, limit))
            return [_plain(r) for r in cur.fetchall()]

    def claim_run(self, run_id=None):
        with self._cursor() as cur:
            cur.execute(
                """
                update solver_runs set state = 'RUNNING', started_at = now()
                where id = (
                    select id from solver_runs
                    where state = 'QUEUED' and (%s::text is null or id::text = %s)
                    order by created_at
                    for update skip locked
                    limit 1
                )
                returning *
                """,
                (run_id, run_id))
            row = cur.fetchone()
            return (str(row["school_id"]), _plain(row)) if row else None

    def fail_stale_runs(self, older_than_seconds):
        with self._cursor() as cur:
            cur.execute(
                "update solver_runs set state = 'FAILED', finished_at = now(), "
                "message = 'The worker stopped before finishing this run.' "
                "where state = 'RUNNING' and started_at <= now() - make_interval(secs => %s)",
                (older_than_seconds,))
            return cur.rowcount

    def queued_run_ids(self):
        with self._cursor() as cur:
            cur.execute("select id from solver_runs where state = 'QUEUED' order by created_at")
            return [str(r["id"]) for r in cur.fetchall()]
