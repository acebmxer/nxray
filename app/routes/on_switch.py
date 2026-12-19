"""The "NXray on the switch" page: whether NXray runs on the Nexus switch itself (installed with
``switch/nxray-switch.sh``), and its start, stop, restart, update and remove.

Only an NXray admin sees it: everything goes over SSH with the stored admin login. NXray that
runs on this very switch has no stored login to need: it asks for the switch admin login on
the page, has the switch check it (``app/switch_local.py``), and uses it for that one request.
The actions run as a background job (``app/switch_jobs.py``); the page reloads itself until it
ends.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, Response

from app.dependencies import admin_required, note_activity, require_csrf, stored_switch, templates
from app.on_switch import (
    ACTION_WORDS,
    ACTIONS,
    OnSwitch,
    action_command,
    action_work,
    read_on_switch,
)
from app.port_changes import SSH_TIMEOUT
from app.routes.switch_files import _session_opener
from app.security import csrf_token
from app.switch_connection import SWITCH_TIMEOUT, SwitchConnection
from app.switch_jobs import JobBusy
from app.switch_local import check_admin_login, is_this_switch
from app.switch_setup import redact_secrets
from app.switch_ssh import Session, SshAuthError, SshError

router = APIRouter()
log = logging.getLogger("nxray.on_switch")

ON_SWITCH_OFF = (
    "This page signs in to the switch over SSH as its admin, so the switch admin login has to "
    'be stored: an NXray admin chooses "Limited role, and store the switch admin login" on the '
    "Switch page first."
)
_BUSY = "An action is still running; wait until it ends."
_LOGIN_REASON = (
    "NXray runs on this switch, and this runs the switch's own install tool as its admin. "
    "Type the switch's admin login; the switch checks it."
)

# What each action does, in the words of its confirm page.
_CONFIRM = {
    "start": ("Start NXray on the switch.", []),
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


def _opener(
    request: Request, connection: SwitchConnection, typed: tuple[str, str] | None
) -> tuple[Callable[[], Session] | None, str, bool]:
    """A way to open the sessions this page runs the install tool in, why there is none, and
    whether typing the switch admin login would give one.

    The stored admin login is used when it is set up. NXray running on this very switch has
    no need for it: it uses the switch's own command line, which never looks at a login, so
    ``typed`` (username, password) is checked against the switch here first. Do not open the
    command line for a typed login without this check (``app/switch_local.py``)."""
    opener, why = _session_opener(request, connection, ON_SWITCH_OFF)
    if opener is not None:
        return opener, "", False
    if not (request.app.state.settings.on_switch and is_this_switch(connection.host)):
        return None, why, False
    if typed is None:
        return None, "", True
    user, password = typed
    try:
        check_admin_login(
            connection.host,
            connection.port,
            user,
            password,
            timeout=SWITCH_TIMEOUT,
            transport=request.app.state.nxapi_transport,
        )
    except SshAuthError:
        return None, "The switch refused that admin username or password.", True
    except SshError as exc:
        reason = redact_secrets(str(exc), password)
        return None, f"The switch could not check the login: {reason}", True
    local = request.app.state.ssh_session_opener

    def session() -> Session:
        return local(connection.host, 22, user, password, SSH_TIMEOUT)

    return session, "", False


def _typed(admin_user: str, admin_password: str) -> tuple[str, str] | None:
    user = admin_user.strip()
    return (user, admin_password) if user and admin_password else None


def _render(
    request: Request,
    username: str,
    *,
    error: str | None = None,
    notice: str | None = None,
    typed: tuple[str, str] | None = None,
) -> Response:
    connection, target, problem = stored_switch(request)
    state: OnSwitch | None = None
    tool_missing = False
    why = ""
    opener = None
    needs_login = False
    if connection is not None and target is not None:
        opener, why, needs_login = _opener(request, connection, typed)
    if opener is not None:
        try:
            state = read_on_switch(opener)
            tool_missing = state is None
        except SshError as exc:
            error = error or f"The switch could not be read over SSH: {exc}"
    elif needs_login:
        error = error or why or None
    job = request.app.state.jobs.get(connection.id, "onswitch") if connection else None
    context: dict[str, Any] = {
        "username": username,
        "connection": connection,
        "problem": problem or (why if connection and opener is None and not needs_login else ""),
        "needs_login": needs_login,
        "admin_user": typed[0] if typed else "",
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


@router.post("/on-switch/read", response_class=HTMLResponse)
def on_switch_read(
    request: Request,
    username: str = Depends(admin_required),
    csrf: str = Form(""),
    admin_user: str = Form(""),
    admin_password: str = Form(""),
) -> Response:
    """``POST /on-switch/read``: show the install, read with the admin login typed on the page
    (NXray on this switch with no stored login). The login is used once and never kept."""
    require_csrf(request, csrf)
    typed = _typed(admin_user, admin_password)
    if typed is None:
        return _render(request, username, error="Type the switch's admin username and password.")
    return _render(request, username, typed=typed)


@router.post("/on-switch/{action}", response_class=HTMLResponse)
def on_switch_action(
    request: Request,
    action: str,
    username: str = Depends(admin_required),
    csrf: str = Form(""),
    confirm: str = Form(""),
    version: str = Form(""),
    admin_user: str = Form(""),
    admin_password: str = Form(""),
) -> Response:
    """Start, stop, restart, update or remove NXray on the switch, as a background job.
    Everything but Start asks first; NXray on this switch with no stored login asks for the
    switch admin login on that page too, for every action."""
    require_csrf(request, csrf)
    if action not in ACTIONS:
        return _render(request, username, error=f"Unknown action {action!r}.")
    connection, target, problem = stored_switch(request)
    if connection is None or target is None:
        return _render(request, username, error=problem or "No switch is set up yet.")
    typed = _typed(admin_user, admin_password)
    opener, why, needs_login = _opener(request, connection, typed)
    if opener is None and not needs_login:
        return _render(request, username, error=f"Not done: {why}")
    version = version.strip().removeprefix("v")
    try:
        action_command(action, version)
    except ValueError as exc:
        return _render(request, username, error=f"Not done: {exc}.")
    if opener is None or (action != "start" and confirm != "yes"):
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
                "not_config": action in ("start", "stop", "restart", "update"),
                "login_reason": _LOGIN_REASON if needs_login else "",
                "login_error": why if typed else "",
                "admin_user": typed[0] if typed else admin_user.strip(),
            },
        )
    work = action_work(opener, action, version)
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
