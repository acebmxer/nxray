"""The read-only figures for other programs: ``/metrics`` for Prometheus and a small JSON
API, all answered from the latest sample of each switch (``app/metrics.py``) and opened by
an API token (``app/api_tokens.py``), never by a sign-in. Nothing here changes anything."""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response

from app import __version__
from app.db import open_db
from app.dependencies import token_account
from app.metrics import (
    PROMETHEUS_TYPE,
    alerts_json,
    collect,
    ports_json,
    render_prometheus,
    switches_json,
)

router = APIRouter()

# Figures that were true a moment ago and are not worth keeping in a cache between scrapes.
NO_STORE = {"Cache-Control": "no-store"}


def metrics_enabled(request: Request) -> None:
    """Make ``/metrics`` not exist (404, even for a caller with no token) unless
    ``NXRAY_ENABLE_METRICS`` is set."""
    if not request.app.state.settings.enable_metrics:
        raise HTTPException(status_code=404)


@router.get("/metrics", dependencies=[Depends(metrics_enabled), Depends(token_account)])
def metrics(request: Request) -> Response:
    """``GET /metrics``: the figures in the Prometheus text format."""
    settings = request.app.state.settings
    with open_db(settings.db_path) as conn:
        figures = collect(conn, request.app.state.snapshots, settings, time.time())
    return PlainTextResponse(
        render_prometheus(__version__, figures), media_type=PROMETHEUS_TYPE, headers=NO_STORE
    )


@router.get("/api/v1/switches", dependencies=[Depends(token_account)])
def api_switches(request: Request) -> Response:
    """``GET /api/v1/switches``: each switch with its system figures and open alerts."""
    settings = request.app.state.settings
    with open_db(settings.db_path) as conn:
        figures = collect(conn, request.app.state.snapshots, settings, time.time())
    return JSONResponse({"switches": switches_json(figures)}, headers=NO_STORE)


@router.get("/api/v1/switches/{switch_id}/ports", dependencies=[Depends(token_account)])
def api_ports(request: Request, switch_id: int) -> Response:
    """``GET /api/v1/switches/<id>/ports``: a switch's ports, from its latest sample."""
    settings = request.app.state.settings
    with open_db(settings.db_path) as conn:
        figures = collect(conn, request.app.state.snapshots, settings, time.time())
    found = next((item for item in figures if item.switch_id == switch_id), None)
    if found is None:
        raise HTTPException(status_code=404, detail="No such switch.")
    return JSONResponse(ports_json(found.snapshot), headers=NO_STORE)


@router.get("/api/v1/alerts", dependencies=[Depends(token_account)])
def api_alerts(request: Request) -> Response:
    """``GET /api/v1/alerts``: the problems open now, on every switch."""
    with open_db(request.app.state.settings.db_path) as conn:
        problems = alerts_json(conn)
    return JSONResponse({"alerts": problems}, headers=NO_STORE)
