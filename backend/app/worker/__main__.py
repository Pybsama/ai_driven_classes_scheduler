"""Standalone solver worker:  python -m app.worker"""

import logging
import signal
import threading
import time

from app.core.config import settings
from app.repositories.factory import get_repository
from app.worker.queue import STALE_AFTER_SECONDS
from app.worker.runner import run_one

POLL_SECONDS = 2.0
log = logging.getLogger("app.worker")


def _loop(stop: threading.Event) -> None:
    repo = get_repository()
    last_sweep = 0.0
    while not stop.is_set():
        if time.monotonic() - last_sweep > 60:
            last_sweep = time.monotonic()
            try:
                repo.fail_stale_runs(STALE_AFTER_SECONDS)
            except Exception:
                log.exception("Could not sweep stale runs")
        if not run_one(repo, None, settings.solver_workers):
            stop.wait(POLL_SECONDS)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if settings.storage_backend != "postgres":
        raise SystemExit("The external worker needs STORAGE_BACKEND=postgres.")
    stop = threading.Event()
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: stop.set())
    threads = [threading.Thread(target=_loop, args=(stop,), daemon=True)
               for _ in range(max(1, settings.worker_concurrency))]
    for thread in threads:
        thread.start()
    log.info("Worker started with concurrency %d", len(threads))
    while not stop.wait(1.0):
        pass
    for thread in threads:
        thread.join(timeout=5)


if __name__ == "__main__":
    main()
