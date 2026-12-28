from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _find_env_file() -> Path:
    """The repo-root .env, resolved independently of the process's cwd. Inside Docker
    there is no such file (variables are injected directly), which is fine."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / ".env").is_file():
            return parent / ".env"
    return here.parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(_find_env_file()), extra="ignore")

    # "memory" keeps everything in-process (optionally mirrored to a JSON file) so the
    # product can be demoed or tested with no database at all.
    storage_backend: Literal["postgres", "memory"] = "postgres"
    memory_store_path: str = ""
    # "dev" skips token verification and signs every request in as one demo school.
    auth_mode: Literal["supabase", "dev"] = "supabase"

    # "inline" solves inside the API process; "external" leaves runs queued for
    # `python -m app.worker`.
    worker_mode: Literal["inline", "external"] = "inline"
    worker_concurrency: int = 1
    solver_workers: int = 8
    solver_default_time_limit: float = 30.0

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    max_upload_mb: int = 10

    # "auto" uses Gemini when a key is configured and falls back to the offline parser.
    copilot_provider: Literal["auto", "gemini", "heuristic"] = "auto"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash"

    supabase_url: str = ""
    supabase_publishable_key: str = ""

    supabase_db_host: str = ""
    supabase_db_port: int = 5432
    supabase_db_name: str = "postgres"
    supabase_db_user: str = "postgres"
    supabase_db_password: str = ""
    supabase_db_sslmode: str = "require"

    @model_validator(mode="after")
    def _dev_auth_never_touches_a_real_database(self) -> "Settings":
        if self.auth_mode == "dev" and self.storage_backend != "memory":
            raise ValueError("AUTH_MODE=dev is only allowed together with STORAGE_BACKEND=memory.")
        return self


settings = Settings()
