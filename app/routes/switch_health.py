"""The Health check page: common weak settings, each with the page that fixes it (#190).

``GET /health-check`` reads the switch with NXray's own account, runs the checks of
``app/switch_health.py`` (nothing is changed on the switch) and lists a pass, warning or fail
for each. It also stores the totals the Dashboard's Needs attention box uses.
"""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response

from app.db import open_db
from app.dependencies import login_required, stored_switch, templates
from app.switch_health import (
    FAIL,
    STATUS_LABELS,
    UNKNOWN,
    WARNING,
    admin_accounts,
    load_reading,
    run_checks,
    store_summary,
    summarize,
)
from app.switch_setup import read_switch
from app.users import list_users

router = APIRouter()


@router.get("/health-check", response_class=HTMLResponse)
def health_check_page(request: Request, username: str = Depends(login_required)) -> Response:
    """``GET /health-check``: every check for the selected switch, worst first within the
    order they are written in."""
    connection, target, problem = stored_switch(request)
    checks = []
    summary = None
    if connection is not None and target is not None:
        settings = request.app.state.settings
        with open_db(settings.db_path) as conn:
            admins = admin_accounts(list_users(conn))
        status, reading = read_switch(
            target, lambda client: load_reading(client, admins), request.app.state.nxapi_transport
        )
        if reading is None:
            problem = status.message
        else:
            checks = run_checks(reading)
            summary = summarize(checks, time.time())
            with open_db(settings.db_path) as conn:
                store_summary(conn, connection.id, summary)
    return templates.TemplateResponse(
        request,
        "health_check.html",
        {
            "username": username,
            "connection": connection,
            "problem": problem,
            "checks": checks,
            "summary": summary,
            "labels": STATUS_LABELS,
            "fail": FAIL,
            "warning": WARNING,
            "unknown": UNKNOWN,
        },
    )
