"""The Settings page (admin only): built-in HTTPS, its certificate, and self-update."""

from __future__ import annotations

import logging
from collections.abc import Mapping

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, Response

from app.alerts import switch_label
from app.db import open_db
from app.dependencies import admin_required, note_activity, require_csrf, templates
from app.display_time import (
    CLOCK_FORMATS,
    DEFAULT_ZONE,
    clock_format,
    local_time,
    save_clock_format,
    save_zone,
    zone_choices,
    zone_name,
)
from app.netbox import (
    FREQUENCIES,
    NetBoxClient,
    NetBoxError,
    NetBoxSettingsError,
    check_connection,
    load_netbox_settings,
    netbox_token,
    save_netbox_settings,
)
from app.netbox_sync import load_results, sync_all
from app.routes.protocols import form_fields
from app.security import csrf_token
from app.switch_connection import list_connections
from app.switch_messages import (
    CATEGORIES,
    DEFAULT_SYSLOG_PORT,
    DEFAULT_TRAP_PORT,
    SYSLOG,
    TRAP,
    MessageSettingsError,
    load_message_settings,
    save_message_settings,
)
from app.tls import MAX_PEM_BYTES, CertificateError, current_certificate, install_certificate
from app.update import (
    UpdateState,
    apply_switch_update,
    apply_update,
    check_for_updates,
    clear_result,
    current_state,
    is_beta,
    reap_stalled_update,
    running_version,
    set_include_beta,
)

router = APIRouter()
log = logging.getLogger("nxray.settings")

# Optional at the form level so a missing file gets NXray's own message
# ("Choose both ...") instead of FastAPI's 422. Module-level, not in the
# signature, so the default is not a call (ruff B008); one object per field,
# since FastAPI keeps each field's name on it.
_CERT_FILE = File(None)
_KEY_FILE = File(None)


def _render(
    request: Request,
    username: str,
    *,
    error: str | None = None,
    notice: str | None = None,
    status_code: int = 200,
) -> Response:
    settings = request.app.state.settings
    update = None
    checked_at = ""
    listeners = request.app.state.messages
    with open_db(settings.db_path) as conn:
        messages = load_message_settings(conn)
        netbox = load_netbox_settings(conn)
        results = load_results(conn)
        switches = list_connections(conn)
    if settings.update_enabled:
        with open_db(settings.db_path) as conn:
            reap_stalled_update(conn, on_switch=settings.on_switch)
            update = current_state(conn)
        if update.latest_checked_at:
            checked_at = local_time(update.latest_checked_at, seconds=False)
    return templates.TemplateResponse(
        request,
        "settings.html",
        {
            "username": username,
            "updates_on": settings.update_enabled,
            "on_switch": settings.on_switch,
            "dev_build": settings.dev_build,
            "update": update,
            "update_checked_at": checked_at,
            "running_beta": is_beta(running_version()),
            "time_zone": zone_name(),
            "time_zone_choices": zone_choices(),
            "clock_choice": clock_format(),
            "netbox": netbox,
            "netbox_frequencies": FREQUENCIES,
            "netbox_results": [
                (switch_label(c), results[c.id]) for c in switches if c.id in results
            ],
            "messages": messages,
            "message_categories": CATEGORIES,
            "syslog_listener": listeners.status(SYSLOG),
            "trap_listener": listeners.status(TRAP),
            "default_syslog_port": DEFAULT_SYSLOG_PORT,
            "default_trap_port": DEFAULT_TRAP_PORT,
            "history_on": settings.history_interval > 0,
            "enable_https": settings.enable_https,
            "https_port": settings.https_port,
            "certificate": current_certificate(settings.tls_dir) if settings.enable_https else None,
            "error": error,
            "notice": notice,
            "csrf_token": csrf_token(request),
        },
        status_code=status_code,
    )


@router.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request, username: str = Depends(admin_required)) -> Response:
    return _render(request, username)


@router.post("/settings/time-zone", response_class=HTMLResponse)
def settings_time_zone(
    request: Request,
    username: str = Depends(admin_required),
    csrf: str = Form(""),
    time_zone: str = Form(DEFAULT_ZONE),
    clock_format_choice: str = Form("", alias="clock_format"),
) -> Response:
    """Choose the time zone and the 12-hour or 24-hour clock every page, graph and alert
    message shows times in."""
    require_csrf(request, csrf)
    settings = request.app.state.settings
    if time_zone not in zone_choices():
        return _render(
            request, username, error="Choose a time zone from the list.", status_code=400
        )
    chosen_format = clock_format_choice or clock_format()
    if chosen_format not in CLOCK_FORMATS:
        return _render(
            request, username, error="Choose a 12-hour or a 24-hour clock.", status_code=400
        )
    changed_format = chosen_format != clock_format()
    with open_db(settings.db_path) as conn:
        save_zone(conn, time_zone)
        save_clock_format(conn, chosen_format)
    words = "a 12-hour clock" if chosen_format == "12" else "a 24-hour clock"
    log.info("%s set the time zone to %s, %s", username, time_zone, words)
    note_activity(request, username, "Settings", f"Set the time zone to {time_zone}")
    if changed_format:
        note_activity(request, username, "Settings", f"Set the clock to {words[2:]}")
    return _render(request, username, notice=f"Times are now shown in {time_zone}, on {words}.")


@router.post("/settings/messages", response_class=HTMLResponse)
def settings_messages(
    request: Request,
    username: str = Depends(admin_required),
    form: Mapping[str, str] = Depends(form_fields),
) -> Response:
    """Turn the syslog and SNMP trap listeners on or off, move their ports, and choose which
    messages raise an alert and a read of the switch (#189)."""
    require_csrf(request, form.get("csrf", ""))
    settings = request.app.state.settings
    try:
        with open_db(settings.db_path) as conn:
            saved = save_message_settings(conn, settings.secret_key, dict(form))
    except MessageSettingsError as exc:
        return _render(request, username, error=str(exc), status_code=400)
    listeners = request.app.state.messages
    listeners.apply()
    words = ", ".join(
        word for word, on in (("syslog", saved.syslog_on), ("SNMP traps", saved.traps_on)) if on
    )
    log.info("%s set the switch messages: listening for %s", username, words or "nothing")
    note_activity(
        request,
        username,
        "Settings",
        f"Set the switch messages: listening for {words or 'nothing'}",
    )
    problems = [
        f"{name}: {status.error}"
        for name, status in (
            ("Syslog", listeners.status(SYSLOG)),
            ("SNMP traps", listeners.status(TRAP)),
        )
        if status.on and status.error
    ]
    if problems:
        return _render(
            request,
            username,
            error="Saved, but NXray cannot listen: " + "; ".join(problems),
            status_code=400,
        )
    return _render(
        request,
        username,
        notice=(
            f"Saved. NXray is listening for {words}." if words else "Saved. NXray is not listening."
        ),
    )


@router.post("/settings/netbox", response_class=HTMLResponse)
def settings_netbox(
    request: Request,
    username: str = Depends(admin_required),
    form: Mapping[str, str] = Depends(form_fields),
) -> Response:
    """Keep NetBox's address, the API token and how the sync runs (#198). An empty address
    turns the sync off and forgets the token."""
    require_csrf(request, form.get("csrf", ""))
    settings = request.app.state.settings
    try:
        with open_db(settings.db_path) as conn:
            saved = save_netbox_settings(conn, settings.secret_key, dict(form))
    except NetBoxSettingsError as exc:
        return _render(request, username, error=str(exc), status_code=400)
    what = f"synced {FREQUENCIES[saved.frequency].lower()}" if saved.configured else "off"
    log.info("%s set the NetBox sync: %s", username, what)
    note_activity(request, username, "Settings", f"Set the NetBox sync: {what}")
    if not saved.configured:
        return _render(request, username, notice="Saved. NXray does not use NetBox.")
    return _render(request, username, notice=f"Saved. NetBox is {saved.url}, {what}.")


@router.post("/settings/netbox/test", response_class=HTMLResponse)
def settings_netbox_test(
    request: Request, username: str = Depends(admin_required), csrf: str = Form("")
) -> Response:
    """Try the saved NetBox address and token: NetBox's version and one read."""
    require_csrf(request, csrf)
    settings = request.app.state.settings
    with open_db(settings.db_path) as conn:
        netbox = load_netbox_settings(conn)
        token = netbox_token(conn, settings.secret_key)
    if not netbox.configured or not token:
        return _render(
            request,
            username,
            error="Save NetBox's address and an API token first.",
            status_code=400,
        )
    try:
        with NetBoxClient(
            netbox.url,
            token,
            verify=netbox.verify_tls,
            transport=request.app.state.netbox_transport,
        ) as nb:
            notice = check_connection(nb)
    except NetBoxError as exc:
        return _render(request, username, error=str(exc), status_code=502)
    return _render(request, username, notice=notice)


@router.post("/settings/netbox/sync", response_class=HTMLResponse)
def settings_netbox_sync(
    request: Request, username: str = Depends(admin_required), csrf: str = Form("")
) -> Response:
    """Copy every switch into NetBox now."""
    require_csrf(request, csrf)
    settings = request.app.state.settings
    with open_db(settings.db_path) as conn:
        netbox = load_netbox_settings(conn)
    if not netbox.configured:
        return _render(
            request,
            username,
            error="Save NetBox's address and an API token first.",
            status_code=400,
        )
    results = sync_all(
        settings,
        nxapi_transport=request.app.state.nxapi_transport,
        netbox_transport=request.app.state.netbox_transport,
    )
    if results is None:
        return _render(
            request,
            username,
            error="A sync is already running. Try again in a minute.",
            status_code=409,
        )
    if not results:
        return _render(request, username, error="No switch is set up to sync.", status_code=400)
    failed = sum(1 for r in results if not r.ok)
    note_activity(
        request,
        username,
        "Settings",
        f"Synced {len(results)} switch(es) into NetBox"
        + (f", {failed} with problems" if failed else ""),
    )
    if failed:
        return _render(
            request,
            username,
            error=f"{failed} of {len(results)} switch(es) did not sync cleanly; see below.",
        )
    return _render(request, username, notice=f"Synced {len(results)} switch(es) into NetBox.")


@router.post("/settings/certificate", response_class=HTMLResponse)
async def settings_certificate(
    request: Request,
    username: str = Depends(admin_required),
    csrf: str = Form(""),
    cert_file: UploadFile | None = _CERT_FILE,
    key_file: UploadFile | None = _KEY_FILE,
) -> Response:
    """Replace the certificate nginx serves with an uploaded one; no restart needed."""
    require_csrf(request, csrf)
    settings = request.app.state.settings
    if not settings.enable_https:
        return _render(
            request,
            username,
            error="Built-in HTTPS is off, so there is no certificate to replace.",
            status_code=400,
        )
    cert_pem = await cert_file.read(MAX_PEM_BYTES + 1) if cert_file else b""
    key_pem = await key_file.read(MAX_PEM_BYTES + 1) if key_file else b""
    try:
        info, loaded = install_certificate(settings.tls_dir, cert_pem, key_pem)
    except CertificateError as exc:
        return _render(request, username, error=str(exc), status_code=400)
    log.info("%s uploaded a new HTTPS certificate (%s)", username, info.subject)
    note_activity(
        request, username, "Settings", f"Uploaded a new HTTPS certificate ({info.subject})"
    )
    if not loaded:
        return _render(
            request,
            username,
            error=(
                f"Certificate saved ({info.subject}, valid until {info.not_after}), but NXray "
                "could not tell nginx to load it, so visitors still get the old one. Restart "
                "the container to start using it."
            ),
        )
    return _render(
        request,
        username,
        notice=(
            f"Certificate saved and in use ({info.subject}, valid until {info.not_after}). "
            "Reload the page if your browser still shows the old one."
        ),
    )


@router.post("/settings/update/check", response_class=HTMLResponse)
def settings_update_check(
    request: Request, username: str = Depends(admin_required), csrf: str = Form("")
) -> Response:
    """Look at GHCR now instead of waiting for the daily check."""
    require_csrf(request, csrf)
    settings = request.app.state.settings
    if not settings.update_enabled:
        return _render(request, username, error="Self-update is off.", status_code=400)
    with open_db(settings.db_path) as conn:
        reap_stalled_update(conn, on_switch=settings.on_switch)
        outcome = check_for_updates(
            conn, dev_build=settings.dev_build, on_switch=settings.on_switch
        )
        state = current_state(conn)
    if outcome in ("available", "current"):
        return _render(request, username, notice=_outcome_notice(outcome, state))
    return _render(request, username, error=outcome)


def _outcome_notice(outcome: str, state: UpdateState) -> str:
    """What a check that worked found, in a sentence."""
    if outcome == "current":
        return "NXray is up to date."
    if state.target_version:
        return f"NXray v{state.target_version} is available."
    return "A newer image is available."


@router.post("/settings/update/beta", response_class=HTMLResponse)
def settings_update_beta(
    request: Request,
    username: str = Depends(admin_required),
    csrf: str = Form(""),
    include_beta: str = Form(""),
) -> Response:
    """Turn Include beta versions on or off, then check again. Installs nothing."""
    require_csrf(request, csrf)
    settings = request.app.state.settings
    if not settings.update_enabled:
        return _render(request, username, error="Self-update is off.", status_code=400)
    include = include_beta == "on"
    with open_db(settings.db_path) as conn:
        reap_stalled_update(conn, on_switch=settings.on_switch)
        if current_state(conn).in_progress:
            return _render(
                request,
                username,
                error="An update is running. Change this once it has finished.",
                status_code=409,
            )
        set_include_beta(conn, include)
        outcome = check_for_updates(
            conn, dev_build=settings.dev_build, on_switch=settings.on_switch
        )
        state = current_state(conn)
    choice = "on" if include else "off"
    log.info("%s turned beta versions %s", username, choice)
    note_activity(request, username, "Settings", f"Turned Include beta versions {choice}")
    saved = f"Beta versions are now {'included' if include else 'left out'}."
    if outcome in ("available", "current"):
        return _render(request, username, notice=f"{saved} {_outcome_notice(outcome, state)}")
    return _render(request, username, notice=saved, error=outcome)


@router.post("/settings/update/apply", response_class=HTMLResponse)
def settings_update_apply(
    request: Request, username: str = Depends(admin_required), csrf: str = Form("")
) -> Response:
    """Pull the new image and have Docker recreate this container, or, on the switch, have the
    install tool replace the package and restart NXray."""
    require_csrf(request, csrf)
    settings = request.app.state.settings
    if not settings.update_enabled:
        return _render(request, username, error="Self-update is off.", status_code=400)
    with open_db(settings.db_path) as conn:
        state = current_state(conn)
    if state.in_progress:
        return _render(request, username, error="An update is already running.", status_code=409)
    if not state.available:
        return _render(request, username, error="No update is available.", status_code=409)
    goal = f"v{state.target_version}" if state.target_version else state.latest_digest[:19]
    log.info("%s started an update to %s", username, goal)
    note_activity(request, username, "Settings", f"Started an update to {goal}")
    start = apply_switch_update if settings.on_switch else apply_update
    error = start(settings.db_path)
    if error:
        return _render(request, username, error=f"Could not start the update: {error}")
    if settings.on_switch:
        notice = (
            "Update started. The switch downloads the new version, then NXray restarts; "
            "this page reloads itself."
        )
    else:
        notice = "Update started. NXray pulls the new image and restarts; this page reloads itself."
    return _render(request, username, notice=notice)


@router.post("/settings/update/dismiss", response_class=HTMLResponse)
def settings_update_dismiss(
    request: Request, username: str = Depends(admin_required), csrf: str = Form("")
) -> Response:
    """Hide the last update result (success or failure)."""
    require_csrf(request, csrf)
    settings = request.app.state.settings
    if settings.update_enabled:
        with open_db(settings.db_path) as conn:
            clear_result(conn)
    return _render(request, username)
