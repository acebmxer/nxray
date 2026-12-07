"""The "NXray on the switch" page: whether NXray runs on the Nexus switch itself (installed with
``switch/nxray-switch.sh``), and its start, stop, restart, update and remove.

Only an NXray admin sees it: everything goes over SSH with the stored admin login. The actions
run as a background job (``app/switch_jobs.py``); the page reloads itself until it ends.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, Response

from app.dependencies import admin_required, note_activity, require_csrf, stored_switch, templates
from app.on_switch import ACTION_WORDS, ACTIONS, OnSwitch, action_work, read_on_switch
from app.routes.switch_files import _session_opener
from app.security import csrf_token
from app.switch_jobs import JobBusy
from app.switch_ssh import SshError

router = APIRouter()
log = logging.getLogger("nxray.on_switch")

ON_SWITCH_OFF = (
    "This page signs in to the switch over SSH as its admin: an NXray admin picks Limited "
    "role, and stores the switch admin login, on the Switch page first."
)
_BUSY = "An action is still running; wait until it ends."

# What each action does, in the words of its confirm page.
_CONFIRM = {
    "stop": (
        "Stop NXray on the switch.",
        ["If you are using NXray on the switch right now, this page stops answering too."],
    ),
    "restart": (
        "Restart NXray on the switch.",
        ["If you are using NXray on the switch now, this page is gone for a minute or two."],
    ),
    "update": (
        "Update NXray on the switch to {version}. NXray's settings and data stay.",
        [
            "NXray restarts. If the new version does not start, the switch puts the old one back.",
            "If you are using NXray on the switch now, this page is gone for a minute or two.",
        ],
    ),
    "remove": (
        "Remove NXray from the switch: stop it, take out the address, route and start rule the "
        "installer added, and delete its files. Its data stays on bootflash.",
        [
            "NX-API goes back to the VRF it used before the install.",
            "If you are using NXray on the switch right now, this page stops answering.",
        ],
    ),
}


def _render(
    request: Request, username: str, *, error: str | None = None, notice: str | None = None
) -> Response:
    connection, target, problem = stored_switch(request)
    state: OnSwitch | None = None
    tool_missing = False
    why = ""
    opener = None
    if connection is not None and target is not None:
        opener, why = _session_opener(request, connection, ON_SWITCH_OFF)
    if opener is not None:
        try:
            state = read_on_switch(opener)
            tool_missing = state is None
        except SshError as exc:
            error = error or f"The switch could not be read over SSH: {exc}"
    job = request.app.state.jobs.get(connection.id, "onswitch") if connection else None
    context: dict[str, Any] = {
        "username": username,
        "connection": connection,
        "problem": problem or (why if connection and opener is None else ""),
        "state": state,
        "tool_missing": tool_missing,
        "job": job,
        "running": job is not None and job.running,
        "actions": ACTION_WORDS,
        "error": error,
        "notice": notice,
        "csrf_token": csrf_token(request),
    }
    return templates.TemplateResponse(
        request, "on_switch.html", context, status_code=400 if error else 200
    )


@router.get("/on-switch", response_class=HTMLResponse)
def on_switch_page(request: Request, username: str = Depends(admin_required)) -> Response:
    """``GET /on-switch``: what the install tool says about NXray on this switch."""
    return _render(request, username)


@router.post("/on-switch/{action}", response_class=HTMLResponse)
def on_switch_action(
    request: Request,
    action: str,
    username: str = Depends(admin_required),
    csrf: str = Form(""),
    confirm: str = Form(""),
    version: str = Form(""),
) -> Response:
    """Start, stop, restart, update or remove NXray on the switch, as a background job.
    Everything but Start asks first."""
    require_csrf(request, csrf)
    if action not in ACTIONS:
        return _render(request, username, error=f"Unknown action {action!r}.")
    connection, target, problem = stored_switch(request)
    if connection is None or target is None:
        return _render(request, username, error=problem or "No switch is set up yet.")
    opener, why = _session_opener(request, connection, ON_SWITCH_OFF)
    if opener is None:
        return _render(request, username, error=f"Not done: {why}")
    version = version.strip().removeprefix("v")
    try:
        work = action_work(opener, action, version)
    except ValueError as exc:
        return _render(request, username, error=f"Not done: {exc}.")
    if action != "start" and confirm != "yes":
        summary, warnings = _CONFIRM[action]
        return templates.TemplateResponse(
            request,
            "confirm.html",
            {
                "username": username,
                "title": "NXray on the switch",
                "back_url": "/on-switch",
                "back_label": "NXray on the switch",
                "lines": [summary.format(version=version or "the newest release")],
                "warnings": warnings,
                "action": f"/on-switch/{action}",
                "fields": {"version": version},
                "csrf_token": csrf_token(request),
                "not_config": action in ("stop", "restart", "update"),
            },
        )
    try:
        request.app.state.jobs.start(connection.id, "onswitch", action, username, work)
    except JobBusy:
        return _render(request, username, error=f"Not done: {_BUSY}")
    note_activity(
        request,
        username,
        "NXray on the switch",
        f"{ACTION_WORDS[action]} NXray on the switch",
        connection.host,
    )
    return _render(request, username, notice=f"{ACTION_WORDS[action]} started.")
