"""Connection recovery, checked with a fake pool (no server needed)."""

import psycopg2
import pytest

from app.repositories.postgres import POOL_SIZE, PostgresRepository


class FakeConnection:
    def __init__(self, alive: bool):
        self.alive = alive

    def cursor(self):
        connection = self

        class Cursor:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            def execute(self, _query):
                if not connection.alive:
                    raise psycopg2.OperationalError("server closed the connection unexpectedly")

        return Cursor()


class FakePool:
    def __init__(self, *alive: bool):
        self.queue = [FakeConnection(a) for a in alive]
        self.discarded = 0

    def getconn(self):
        return self.queue.pop(0) if self.queue else FakeConnection(False)

    def putconn(self, _conn, close=False):
        self.discarded += close


def test_dead_connections_are_discarded_until_a_live_one_is_found():
    pool = FakePool(False, False, True)
    assert PostgresRepository._checkout(pool).alive
    assert pool.discarded == 2


def test_gives_up_when_the_server_is_unreachable():
    pool = FakePool()
    with pytest.raises(psycopg2.OperationalError):
        PostgresRepository._checkout(pool)
    assert pool.discarded == POOL_SIZE + 1
