"""Domain errors. Services raise these; app/main.py maps them to HTTP responses, so
nothing below the API layer needs to know about HTTP."""

from typing import Any


class AppError(Exception):
    status_code = 400

    def __init__(self, message: str, details: Any = None):
        super().__init__(message)
        self.message = message
        self.details = details


class NotFoundError(AppError):
    status_code = 404


class ConflictError(AppError):
    status_code = 409


class ValidationFailed(AppError):
    status_code = 422


class ServiceUnavailable(AppError):
    status_code = 503
