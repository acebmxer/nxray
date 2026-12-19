"""The Interface settings page, with the changes its forms make, on the same parts as the
Switch-wide settings page.

``GET /interface-settings`` shows it; ``?scope=<key>&id_<name>=<value>`` draws the forms of one
port, port-channel, sub-interface, port profile, VLAN interface, loopback, tunnel or NVE
interface. Every change goes through ``POST
/interface-settings/change`` with the same form fields as a protocol page (scope, setting,
action, ``id_<name>``, ``v_<name>``) and a confirm page first.
"""

from __future__ import annotations

from collections.abc import Mapping

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response

from app.dependencies import login_required, operator_required
from app.interface_settings import (
    INTERFACE_SETTINGS,
    build_interface_settings_change,
    check_interface_settings_place,
    load_interface_settings_page,
    pick_interface_place,
)
from app.nxapi import NxapiClient
from app.protocols import ProtocolChange
from app.routes.protocols import ProtocolSite, form_fields, render_site_page, site_change
from app.switch_connection import ROLE_STORED, SwitchConnection

router = APIRouter()

INTERFACE_SETTINGS_CHANGES_OFF = (
    "Interface settings changes are off. An NXray admin turns on changes on the Switch page "
    "first, with the broad role or a stored admin login: the limited role has no rules for "
    "them."
)


ADMIN_LOGIN_ONLY = (
    "Not changed: NXray's broad role names only Ethernet ports, port-channels, VLAN interfaces, "
    "nve1 and loopbacks in its port list, so the switch refuses mgmt0, sub-interfaces and "
    "tunnels. An NXray admin picks Limited role, and stores the switch admin login, on the "
    "Switch page."
)

# The places of this page that NXray's role does not name in its port list.
ADMIN_LOGIN_SCOPES = frozenset({"mgmt", "subinterface", "tunnel"})


def interface_settings_needs(connection: SwitchConnection, scope: str, setting: str) -> str:
    """Why a line cannot be sent: mgmt0, sub-interfaces and tunnels are not in the broad role's
    port list, so they need the stored admin login ("" when the change may go ahead)."""
    if connection.role_mode != ROLE_STORED and scope in ADMIN_LOGIN_SCOPES:
        return ADMIN_LOGIN_ONLY
    return ""


def _send(
    client: NxapiClient, change: ProtocolChange, ident: dict[str, str], values: dict[str, str]
) -> None:
    client.configure_interface_settings(change.scope, change.setting, change.action, ident, values)


SITE = ProtocolSite(
    url="/interface-settings",
    back_url="/ports",
    back_label="Ports",
    save_back={"back": "interface-settings"},
    changes_name="Interface settings",
    subject="interface settings",
    off_message=INTERFACE_SETTINGS_CHANGES_OFF,
    enabled=lambda connection: connection.interface_settings_changes_enabled,
    load=load_interface_settings_page,
    check_place=check_interface_settings_place,
    build=build_interface_settings_change,
    send=_send,
    stored_login=True,
    needs=interface_settings_needs,
    pick=pick_interface_place,
)


def render_interface_settings_page(
    request: Request,
    username: str,
    *,
    error: str | None = None,
    notice: str | None = None,
    form: dict[str, str] | None = None,
    place: Mapping[str, str] | None = None,
) -> Response:
    """Read the switch fresh and show the Interface settings page, with a message."""
    return render_site_page(
        request,
        username,
        INTERFACE_SETTINGS,
        SITE,
        error=error,
        notice=notice,
        form=form,
        place=place,
    )


@router.get("/interface-settings", response_class=HTMLResponse)
def interface_settings_page(request: Request, username: str = Depends(login_required)) -> Response:
    """``GET /interface-settings``: read live; every role looks, operators and admins change.
    The place to draw with its forms comes from the address."""
    return render_interface_settings_page(request, username, place=dict(request.query_params))


@router.post("/interface-settings/change", response_class=HTMLResponse)
def interface_settings_change(
    request: Request,
    username: str = Depends(operator_required),
    form: Mapping[str, str] = Depends(form_fields),
) -> Response:
    """One change on the Interface settings page. Without confirm=yes, asks first."""
    return site_change(request, username, form, INTERFACE_SETTINGS, SITE)
