"""Liveness endpoint.

Deliberately unauthenticated: the container healthcheck has no session, and
this reveals nothing beyond the fact that the app is running. It must not
report the version: anyone who can reach the page could then pick out installs
of a version with a known problem. The version is shown only after sign-in.
"""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter()


@router.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}
