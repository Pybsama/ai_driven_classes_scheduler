import os

# Tests never touch a real database or a language-model API, whatever .env says.
os.environ.update(
    STORAGE_BACKEND="memory",
    MEMORY_STORE_PATH="",
    AUTH_MODE="dev",
    WORKER_MODE="inline",
    COPILOT_PROVIDER="heuristic",
    GEMINI_API_KEY="",
)

import pytest

from app.demo.generator import generate
from app.repositories.memory import MemoryRepository
from app.services import roster as roster_service
from app.domain.models import Roster

SCHOOL = "11111111-1111-4111-8111-111111111111"


@pytest.fixture
def repo() -> MemoryRepository:
    return MemoryRepository()


@pytest.fixture
def seeded(repo):
    roster_service.replace_roster(repo, SCHOOL, Roster(), generate(4))
    return repo
