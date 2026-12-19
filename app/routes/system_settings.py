"""The Switch-wide settings page, with the changes its forms make, on the same parts as the
Monitor sessions page.

``GET /system-settings`` shows it; every change goes through ``POST /system-settings/change``
with the same form fields as a protocol page (scope, setting, action, ``id_<name>``,
``v_<name>``) and a confirm page first.
"""

from __future__ import annotations

from collections.abc import Mapping

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response

from app.dependencies import login_required, operator_required
from app.nxapi import NxapiClient
from app.protocols import ProtocolChange
from app.routes.protocols import ProtocolSite, form_fields, render_site_page, site_change
from app.switch_connection import ROLE_STORED, SwitchConnection
from app.system_settings import (
    POWER_KEYS,
    SYSTEM_SETTINGS,
    build_system_settings_change,
    check_system_settings_place,
    load_system_settings_page,
)
from app.system_settings_access import SIGN_IN_KEYS, SIGN_IN_SCOPES
from app.system_settings_features import TACACS_KEYS
from app.system_settings_monitor import EVENT_MANAGER_KEYS
from app.system_settings_more import BOOT_KEYS

router = APIRouter()

SYSTEM_SETTINGS_CHANGES_OFF = (
    "Switch-wide settings changes are off. An NXray admin turns on changes on the Switch "
    "page first, with the broad role or a stored admin login: the limited role has no rules "
    "for them."
)


# Why a line is sent with the switch's admin login. Outside the stored mode the confirm page
# shows the reason and asks for that login for this one change (#181).
BOOT_NEEDS_STORED_LOGIN = (
    "Boot lines need the switch's admin login. NXray's broad role refuses every boot line, so "
    "that no change made through NXray alone can make the switch start another image."
)


POWER_NEEDS_STORED_LOGIN = (
    "The switch lets only its admin account change the power and fan lines, as it does a "
    "restart, so this change needs the switch's admin login."
)


SIGN_IN_NEEDS_STORED_LOGIN = (
    "This line decides who may sign in to the switch (aaa, radius-server, tacacs-server or "
    "role), so NXray's broad role refuses it. It needs the switch's admin login."
)


EVENT_MANAGER_NEEDS_STORED_LOGIN = (
    "Lines starting event manager need the switch's admin login. NXray's broad role refuses "
    "them, because an EEM policy runs commands as the switch's admin."
)


def system_settings_needs(connection: SwitchConnection, scope: str, setting: str) -> str:
    """Why a line needs the switch's admin login: a boot line, one of aaa, radius-server and
    role, an event manager line or a power or fan line, as the broad role or the switch refuses
    them to NXray's own account ("" when it may send). With the stored admin login it never
    does; otherwise the page asks for that login on the confirm page."""
    if connection.role_mode == ROLE_STORED:
        return ""
    if setting in BOOT_KEYS:
        return BOOT_NEEDS_STORED_LOGIN
    if scope == "system" and setting in POWER_KEYS:
        return POWER_NEEDS_STORED_LOGIN
    if setting in SIGN_IN_KEYS or setting in TACACS_KEYS or scope in SIGN_IN_SCOPES:
        return SIGN_IN_NEEDS_STORED_LOGIN
    if setting in EVENT_MANAGER_KEYS:
        return EVENT_MANAGER_NEEDS_STORED_LOGIN
    return ""


def _send(
    client: NxapiClient, change: ProtocolChange, ident: dict[str, str], values: dict[str, str]
) -> None:
    client.configure_system_settings(change.scope, change.setting, change.action, ident, values)


SITE = ProtocolSite(
    url="/system-settings",
    back_url="/switch",
    back_label="Switch",
    save_back={"back": "system-settings"},
    changes_name="Switch-wide settings",
    subject="Switch-wide settings",
    off_message=SYSTEM_SETTINGS_CHANGES_OFF,
    enabled=lambda connection: connection.system_settings_changes_enabled,
    load=load_system_settings_page,
    check_place=check_system_settings_place,
    build=build_system_settings_change,
    send=_send,
    stored_login=True,
    needs=system_settings_needs,
    admin_login_once=True,
)


def render_system_settings_page(
    request: Request,
    username: str,
    *,
    error: str | None = None,
    notice: str | None = None,
    form: dict[str, str] | None = None,
) -> Response:
    """Read the switch fresh and show the Switch-wide settings page, with a message."""
    return render_site_page(
        request, username, SYSTEM_SETTINGS, SITE, error=error, notice=notice, form=form
    )


@router.get("/system-settings", response_class=HTMLResponse)
def system_settings_page(request: Request, username: str = Depends(login_required)) -> Response:
    """``GET /system-settings``: read live; every role looks, operators and admins change."""
    return render_system_settings_page(request, username)


@router.post("/system-settings/change", response_class=HTMLResponse)
def system_settings_change(
    request: Request,
    username: str = Depends(operator_required),
    form: Mapping[str, str] = Depends(form_fields),
) -> Response:
    """One change on the Switch-wide settings page. Without confirm=yes, asks first."""
    return site_change(request, username, form, SYSTEM_SETTINGS, SITE)
