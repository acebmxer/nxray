"""The Switch admin page (hostname, clock and NTP, DNS, logging, SNMP, banner) and
the Switch log page, which shows the switch's own log.

``GET /switch-admin`` shows the settings; every change goes through ``POST
/switch-admin/change`` with the same form fields as a protocol page (scope,
setting, action, ``id_<name>``, ``v_<name>``) and a confirm page first.
``GET /switch-admin/log`` shows the newest lines of the switch's log file.
"""

from __future__ import annotations

import ipaddress
import socket
import time
from collections.abc import Mapping

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response

from app.db import open_db
from app.dependencies import login_required, operator_required, stored_switch, templates
from app.nxapi import DEFAULT_VRF, NxapiClient, NxapiCommandError
from app.port_changes import ROLE_VERSION_CLOCK_SOURCE, ROLE_VERSION_CONTEXT_DNS
from app.protocols import ProtocolChange
from app.routes.protocols import ProtocolSite, form_fields, render_site_page, site_change
from app.switch_admin import (
    LOG_LINES,
    SWITCH_ADMIN,
    SwitchAdminPage,
    build_admin_change,
    load_switch_admin_page,
    load_switch_log,
    ntp_server_kept,
    parse_log,
)
from app.switch_choice import selected_switch_id
from app.switch_connection import ROLE_BROAD, SwitchConnection, set_switch_hostname
from app.switch_setup import read_switch

router = APIRouter()

ADMIN_CHANGES_OFF = (
    "Switch admin changes are off. An NXray admin turns them on on the Switch page "
    "first: NXray's role on the switch does not allow them yet."
)


def check_admin_place(page: SwitchAdminPage, ident: dict[str, str]) -> None:
    """Refuse a VRF the switch does not have."""
    for name in ("vrf", "context"):
        vrf = ident.get(name, "").strip()
        if vrf and vrf not in page.vrfs:
            raise ValueError(f"the switch has no VRF {vrf}")
    if ident.get("context", "").strip() == DEFAULT_VRF:
        raise ValueError("the default VRF has no configuration of its own")


ROLE_WITHOUT = (
    "Not changed: NXray's role on the switch was written before it could {what}. An NXray "
    "admin presses Update on the Switch page, then try again."
)
ROLE_WITHOUT_CLOCK_SOURCE = ROLE_WITHOUT.format(what="choose the clock source")
ROLE_WITHOUT_CONTEXT_DNS = ROLE_WITHOUT.format(what="add a DNS server inside a VRF")

CLOCK_SET_REFUSED = (
    "setting the time by hand is not allowed while the switch's clock follows NTP or PTP. "
    "Choose the Clock source none under Clock first (NTP and PTP then stop setting the "
    "clock), then set the time. The switch said: {said}"
)


def admin_needs(connection: SwitchConnection, scope: str, setting: str) -> str:
    """Why the role may not make a newer change yet: choosing the clock source needs a
    limited role of version 21, adding a DNS server inside a VRF version 22 (the broad
    role allows every configuration line) ("" when it may)."""
    if connection.role_mode == ROLE_BROAD:
        return ""
    if setting == "clock_source" and connection.role_version < ROLE_VERSION_CLOCK_SOURCE:
        return ROLE_WITHOUT_CLOCK_SOURCE
    if (
        scope == "dns_context"
        and setting == "server"
        and connection.role_version < ROLE_VERSION_CONTEXT_DNS
    ):
        return ROLE_WITHOUT_CONTEXT_DNS
    return ""


def _send(
    client: NxapiClient, change: ProtocolChange, ident: dict[str, str], values: dict[str, str]
) -> None:
    try:
        client.configure_switch_admin(change.scope, change.setting, change.action, ident, values)
    except NxapiCommandError as exc:
        if (
            change.setting in ("clock_set", "clock_now")
            and "not allowed in this vdc" in str(exc).lower()
        ):
            raise NxapiCommandError(CLOCK_SET_REFUSED.format(said=exc)) from exc
        raise


# How long to wait before reading an NTP server back: the switch drops one it cannot resolve
# a moment after it took the line.
_KEEP_PAUSE_SECONDS = 1.0

NTP_NOT_KEPT = (
    "The switch took the line but did not keep NTP server {address}, so nothing changed, and "
    "NXray could not find an IPv4 address for the name to add instead. Use the server's IPv4 "
    "address."
)
NTP_KEPT_AS_ADDRESS = (
    "The switch drops an NTP server given by name, so NXray added {address} instead, the "
    "IPv4 address {name} has now. The switch keeps the address, not the name."
)


def _is_address(text: str) -> bool:
    try:
        ipaddress.ip_address(text)
    except ValueError:
        return False
    return True


def _ipv4_of(name: str) -> str | None:
    """An IPv4 address for ``name`` from NXray's own resolver, None when it has none."""
    try:
        found = socket.getaddrinfo(name, None, socket.AF_INET, socket.SOCK_DGRAM)
    except OSError:
        return None
    return str(found[0][4][0]) if found else None


def _verify(
    client: NxapiClient, change: ProtocolChange, ident: dict[str, str], values: dict[str, str]
) -> tuple[str, str]:
    """Read an NTP server back after it was added: the switch says nothing when it drops one
    (#118). The switch drops a name even with DNS set up (checked on a Nexus 9300 running
    NX-OS 9.3(16): the name resolves, the line is taken and then gone), so a dropped name is
    added again as the IPv4 address NXray finds for it. Returns (what went wrong, a note on
    what was done instead); both "" when the server is there, or when NXray's role may not
    read the configuration."""
    if change.scope != "ntp" or change.action != "set":
        return "", ""
    address = ident.get("address", "").strip()
    vrf = values.get("vrf", "").strip() or DEFAULT_VRF
    if not _is_address(address):
        time.sleep(_KEEP_PAUSE_SECONDS)
    if ntp_server_kept(client, address, vrf) is not False:
        return "", ""
    resolved = None if _is_address(address) else _ipv4_of(address)
    if resolved is None:
        return NTP_NOT_KEPT.format(address=address), ""
    client.configure_switch_admin("ntp", "server", "set", {"address": resolved}, values)
    if ntp_server_kept(client, resolved, vrf) is False:
        return NTP_NOT_KEPT.format(address=address), ""
    return "", NTP_KEPT_AS_ADDRESS.format(address=resolved, name=address)


def _after(request: Request, change: ProtocolChange) -> None:
    """A new hostname is stored too, so the Switch page names the switch right."""
    if change.setting == "hostname" and change.action == "set":
        name = change.lines[-1].removeprefix("hostname ").strip()
        with open_db(request.app.state.settings.db_path) as conn:
            set_switch_hostname(conn, selected_switch_id(request), name)


SITE = ProtocolSite(
    url="/switch-admin",
    back_url="/",
    back_label="Dashboard",
    save_back={"back": "switch-admin"},
    changes_name="Switch admin",
    subject="the switch's settings",
    off_message=ADMIN_CHANGES_OFF,
    enabled=lambda connection: connection.admin_changes_enabled,
    load=load_switch_admin_page,
    check_place=check_admin_place,
    build=build_admin_change,
    send=_send,
    after=_after,
    verify=_verify,
    needs=admin_needs,
    links=(("/switch-admin/log", "Switch log: the switch's own messages"),),
)


def render_switch_admin_page(
    request: Request,
    username: str,
    *,
    error: str | None = None,
    notice: str | None = None,
    form: dict[str, str] | None = None,
) -> Response:
    """Read the switch fresh and show the Switch admin page, with a message."""
    return render_site_page(
        request, username, SWITCH_ADMIN, SITE, error=error, notice=notice, form=form
    )


@router.get("/switch-admin", response_class=HTMLResponse)
def switch_admin_page(request: Request, username: str = Depends(login_required)) -> Response:
    """``GET /switch-admin``: the switch's name, clock, NTP, DNS, logging, SNMP and
    banner, read live; every role looks, operators and admins change."""
    return render_switch_admin_page(request, username)


@router.post("/switch-admin/change", response_class=HTMLResponse)
def switch_admin_change(
    request: Request,
    username: str = Depends(operator_required),
    form: Mapping[str, str] = Depends(form_fields),
) -> Response:
    """One change on the Switch admin page. Without confirm=yes, asks first."""
    return site_change(request, username, form, SWITCH_ADMIN, SITE)


@router.get("/switch-admin/log", response_class=HTMLResponse)
def switch_log_page(
    request: Request,
    username: str = Depends(login_required),
    lines: str = "200",
    search: str = "",
    level: str = "",
) -> Response:
    """``GET /switch-admin/log``: the newest lines of the switch's log, newest first.
    ``lines`` is how many to read (one of ``LOG_LINES``); ``search`` keeps the
    lines containing it, ``level`` (0-7) those of that severity or worse."""
    count = int(lines) if lines.isdigit() and int(lines) in LOG_LINES else 200
    worst = int(level) if level.isdigit() and int(level) <= 7 else None
    search = search[:100]
    connection, target, problem = stored_switch(request)
    status = output = None
    if target is not None:
        status, output = read_switch(
            target,
            lambda client: load_switch_log(client, count),
            transport=request.app.state.nxapi_transport,
        )
    return templates.TemplateResponse(
        request,
        "switch_log.html",
        {
            "username": username,
            "connection": connection,
            "status": status,
            "problem": problem,
            "log": parse_log(output, search, worst) if output is not None else None,
            "lines": count,
            "line_choices": LOG_LINES,
            "search": search,
            "level": "" if worst is None else str(worst),
        },
    )
