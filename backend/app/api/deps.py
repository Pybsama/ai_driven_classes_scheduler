from fastapi import Depends

from app.core.auth import get_current_school_id
from app.repositories.base import Repository
from app.repositories.factory import get_repository

SchoolId = Depends(get_current_school_id)


def repository() -> Repository:
    return get_repository()


Repo = Depends(repository)
