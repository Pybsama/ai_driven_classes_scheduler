from __future__ import annotations

import logging
from typing import Optional

from app.repositories.base import Repository
from app.services import runs

log = logging.getLogger(__name__)


def run_one(repo: Repository, run_id: Optional[str], num_workers: int) -> bool:
    """Claims one queued run and solves it. Returns False when there was nothing to do."""
    try:
        claimed = repo.claim_run(run_id)
        if claimed is None:
            return False
        school_id, record = claimed
        log.info("Solving run %s", record["id"])
        runs.execute_claimed(repo, school_id, record, num_workers)
        return True
    except Exception:
        log.exception("Worker could not process a run")
        return False
