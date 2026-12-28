"""
How queued runs get executed.

inline   - a small thread pool inside the API process (CP-SAT releases the GIL).
external - the API only records QUEUED runs; `python -m app.worker` executes them,
           so heavy solving can scale separately from the web server.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

from app.core.config import settings
from app.repositories.base import Repository
from app.repositories.factory import get_repository
from app.worker.runner import run_one

# A run still RUNNING after this long (maximum time limit plus slack) was abandoned.
STALE_AFTER_SECONDS = 15 * 60


class InlineQueue:
    def __init__(self, repo: Repository, concurrency: int):
        self.repo = repo
        self._pool = ThreadPoolExecutor(max_workers=max(1, concurrency), thread_name_prefix="solver")

    def submit(self, run_id: str) -> None:
        self._pool.submit(run_one, self.repo, run_id, settings.solver_workers)

    def recover(self) -> None:
        """After a restart of this single process nothing can still be running."""
        self.repo.fail_stale_runs(0)
        for run_id in self.repo.queued_run_ids():
            self.submit(run_id)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)


class ExternalQueue:
    def submit(self, run_id: str) -> None:
        pass  # the worker process polls for QUEUED runs

    def recover(self) -> None:
        pass

    def shutdown(self) -> None:
        pass


@lru_cache(maxsize=1)
def get_queue():
    if settings.worker_mode == "external":
        if settings.storage_backend != "postgres":
            raise RuntimeError("WORKER_MODE=external needs STORAGE_BACKEND=postgres (a shared store).")
        return ExternalQueue()
    return InlineQueue(get_repository(), settings.worker_concurrency)
