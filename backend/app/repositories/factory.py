from functools import lru_cache

from app.core.config import settings
from app.repositories.base import Repository


@lru_cache(maxsize=1)
def get_repository() -> Repository:
    if settings.storage_backend == "memory":
        from app.repositories.memory import MemoryRepository

        return MemoryRepository(settings.memory_store_path)

    from app.repositories.postgres import PostgresRepository

    return PostgresRepository(
        host=settings.supabase_db_host,
        port=settings.supabase_db_port,
        dbname=settings.supabase_db_name,
        user=settings.supabase_db_user,
        password=settings.supabase_db_password,
        sslmode=settings.supabase_db_sslmode,
    )
