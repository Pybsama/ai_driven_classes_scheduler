"""
Request authentication.

The backend talks to Postgres as a privileged role, which bypasses Row Level
Security. The RLS policies only protect direct client -> Supabase access, so every
backend query MUST be scoped to the caller's school_id - this module recovers that
id from the caller's Supabase Auth access token.

One Supabase Auth user == one school, so the user id IS the school id.
"""

from typing import Optional

from fastapi import Header, HTTPException

from app.core.config import settings

DEV_SCHOOL_ID = "00000000-0000-4000-8000-000000000001"

_client = None


def _get_client():
    global _client
    if _client is None:
        from supabase import create_client

        _client = create_client(settings.supabase_url, settings.supabase_publishable_key)
    return _client


def get_current_school_id(authorization: Optional[str] = Header(default=None)) -> str:
    if settings.auth_mode == "dev":
        return DEV_SCHOOL_ID

    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token.")
    token = authorization.split(" ", 1)[1]

    try:
        response = _get_client().auth.get_user(token)
    except Exception as exc:  # Supabase client raises on invalid/expired tokens.
        raise HTTPException(status_code=401, detail="Invalid or expired token.") from exc

    if not response or not response.user:
        raise HTTPException(status_code=401, detail="Invalid or expired token.")

    return str(response.user.id)
