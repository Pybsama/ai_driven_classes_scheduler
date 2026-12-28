"""In-process storage for demos and tests, optionally mirrored to a JSON file."""

from __future__ import annotations

import copy
import json
import os
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from app.domain.models import School
from app.domain.records import now
from app.repositories.base import COLLECTIONS, RUN_PAYLOAD_FIELDS, Repository


class MemoryRepository(Repository):
    def __init__(self, path: str = ""):
        self._path = Path(path) if path else None
        self._lock = threading.RLock()
        self._depth = 0
        self._data: dict = {}
        if self._path and self._path.is_file():
            self._data = json.loads(self._path.read_text(encoding="utf-8"))

    def _school(self, school_id: str) -> dict:
        if school_id not in self._data:
            self._data[school_id] = {
                "school": School(id=school_id, name="Demo Lycée").model_dump(mode="json"),
                "weights": {},
                **{name: {} for name in COLLECTIONS},
            }
        return self._data[school_id]

    def _flush(self) -> None:
        if not self._path or self._depth:
            return
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self._data, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, self._path)

    @contextmanager
    def transaction(self):
        with self._lock:
            snapshot = copy.deepcopy(self._data)
            self._depth += 1
            try:
                yield
            except BaseException:
                self._data = snapshot
                raise
            finally:
                self._depth -= 1
            self._flush()

    def get_school(self, school_id):
        with self._lock:
            return dict(self._school(school_id)["school"])

    def update_school(self, school_id, fields):
        with self._lock:
            self._school(school_id)["school"].update(fields)
            self._flush()
            return self.get_school(school_id)

    def list(self, collection, school_id, **filters):
        with self._lock:
            rows = self._school(school_id)[collection].values()
            return [copy.deepcopy(r) for r in rows if all(r.get(k) == v for k, v in filters.items())]

    def get(self, collection, school_id, record_id):
        with self._lock:
            return copy.deepcopy(self._school(school_id)[collection].get(record_id))

    def save(self, collection, school_id, record):
        with self._lock:
            self._school(school_id)[collection][record["id"]] = copy.deepcopy(record)
            self._flush()

    def delete(self, collection, school_id, record_id):
        with self._lock:
            removed = self._school(school_id)[collection].pop(record_id, None) is not None
            self._flush()
            return removed

    def get_weights(self, school_id, mode):
        with self._lock:
            return copy.deepcopy(self._school(school_id)["weights"].get(mode))

    def save_weights(self, school_id, mode, weights):
        with self._lock:
            self._school(school_id)["weights"][mode] = copy.deepcopy(weights)
            self._flush()

    def list_run_summaries(self, school_id, limit=30):
        with self._lock:
            runs = sorted(self._school(school_id)["runs"].values(), key=lambda r: r["created_at"], reverse=True)
            return [{k: v for k, v in r.items() if k not in RUN_PAYLOAD_FIELDS} for r in runs[:limit]]

    def _all_runs(self):
        for school_id, data in self._data.items():
            for run in data["runs"].values():
                yield school_id, run

    def claim_run(self, run_id=None) -> Optional[tuple[str, dict]]:
        with self._lock:
            queued = sorted(
                (
                    (s, r) for s, r in self._all_runs()
                    if r["state"] == "QUEUED" and (run_id is None or r["id"] == run_id)
                ),
                key=lambda item: item[1]["created_at"],
            )
            if not queued:
                return None
            school_id, run = queued[0]
            run.update(state="RUNNING", started_at=now())
            self._flush()
            return school_id, copy.deepcopy(run)

    def fail_stale_runs(self, older_than_seconds):
        limit = (datetime.now(timezone.utc) - timedelta(seconds=older_than_seconds)).isoformat()
        with self._lock:
            stale = [r for _, r in self._all_runs() if r["state"] == "RUNNING" and (r["started_at"] or "") <= limit]
            for run in stale:
                run.update(state="FAILED", finished_at=now(), message="The worker stopped before finishing this run.")
            if stale:
                self._flush()
            return len(stale)

    def queued_run_ids(self):
        with self._lock:
            return [r["id"] for _, r in self._all_runs() if r["state"] == "QUEUED"]
