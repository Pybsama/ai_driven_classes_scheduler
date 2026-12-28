"""
Storage interface. Every method takes school_id: the backend connects with a
privileged database role, so this scoping is what enforces tenant isolation.

Records cross this boundary as plain JSON-compatible dicts.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from contextlib import AbstractContextManager
from typing import Optional

# Delete order respects foreign keys (children first); insert in reverse.
ROSTER_COLLECTIONS = ("requirements", "class_groups", "teachers", "rooms")
COLLECTIONS = ROSTER_COLLECTIONS + ("time_slots", "rules", "proposals", "runs")
RUN_PAYLOAD_FIELDS = ("request_json", "result_json")


class Repository(ABC):
    @abstractmethod
    def transaction(self) -> AbstractContextManager:
        """Writes made inside the block are applied all together or not at all."""

    @abstractmethod
    def get_school(self, school_id: str) -> dict: ...

    @abstractmethod
    def update_school(self, school_id: str, fields: dict) -> dict: ...

    @abstractmethod
    def list(self, collection: str, school_id: str, **filters) -> list[dict]: ...

    @abstractmethod
    def get(self, collection: str, school_id: str, record_id: str) -> Optional[dict]: ...

    @abstractmethod
    def save(self, collection: str, school_id: str, record: dict) -> None:
        """Insert or update by id."""

    @abstractmethod
    def delete(self, collection: str, school_id: str, record_id: str) -> bool: ...

    @abstractmethod
    def get_weights(self, school_id: str, mode: str) -> Optional[dict]: ...

    @abstractmethod
    def save_weights(self, school_id: str, mode: str, weights: dict) -> None: ...

    @abstractmethod
    def list_run_summaries(self, school_id: str, limit: int = 30) -> list[dict]:
        """Newest first, without the large payload columns."""

    @abstractmethod
    def claim_run(self, run_id: Optional[str] = None) -> Optional[tuple[str, dict]]:
        """Atomically move one QUEUED run (a given one, or the oldest) to RUNNING.
        Returns (school_id, run) or None."""

    @abstractmethod
    def fail_stale_runs(self, older_than_seconds: float) -> int:
        """Marks runs left RUNNING by a crashed worker as FAILED."""

    @abstractmethod
    def queued_run_ids(self) -> list[str]: ...
