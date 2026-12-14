"""The Control-plane policing page: the CoPP policy on the control plane, its classes and
what each passed or dropped, and the changes its forms make (control-plane class-maps and
policy-maps, the policy applied to the control plane and its scale factor), on the same
parts as the QoS page.

``GET /copp`` shows it; every change goes through ``POST /copp/change`` with the same form
fields as a protocol page (scope, setting, action, ``id_<name>``, ``v_<name>``) and a
confirm page first.
"""

from __future__ import annotations

from collections.abc import Mapping

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response

from app.copp import COPP, CoppPage, build_copp_change, is_built_in, load_copp_page
from app.dependencies import login_required, operator_required
from app.nxapi import NxapiClient
from app.protocols import ProtocolChange
from app.routes.protocols import ProtocolSite, form_fields, render_site_page, site_change

router = APIRouter()

COPP_CHANGES_OFF = (
    "Control-plane policing changes are off. An NXray admin turns on changes on the Switch "
    "page first, with the broad role or a stored admin login: the limited role has no room "
    "for them."
)


def check_copp_place(page: CoppPage, ident: dict[str, str]) -> None:
    """Refuse a class-map or policy-map name Cisco's control-plane profiles keep for their
    own (a policy may still name one of their classes)."""
    for key in ("cmap", "policy"):
        if (name := ident.get(key, "").strip()) and is_built_in(name):
            raise ValueError(f"{name} is a name Cisco's control-plane profiles keep for their own")


def _send(
    client: NxapiClient, change: ProtocolChange, ident: dict[str, str], values: dict[str, str]
) -> None:
    client.configure_copp(change.scope, change.setting, change.action, ident, values)


SITE = ProtocolSite(
    url="/copp",
    back_url="/ports",
    back_label="Ports",
    save_back={"back": "copp"},
    changes_name="Control-plane policing",
    subject="control-plane policing",
    off_message=COPP_CHANGES_OFF,
    enabled=lambda connection: connection.copp_changes_enabled,
    load=load_copp_page,
    check_place=check_copp_place,
    build=build_copp_change,
    send=_send,
    scroll_tables=True,
    stored_login=True,
)


def render_copp_page(
    request: Request,
    username: str,
    *,
    error: str | None = None,
    notice: str | None = None,
    form: dict[str, str] | None = None,
) -> Response:
    """Read the switch fresh and show the Control-plane policing page, with a message."""
    return render_site_page(request, username, COPP, SITE, error=error, notice=notice, form=form)


@router.get("/copp", response_class=HTMLResponse)
def copp_page(request: Request, username: str = Depends(login_required)) -> Response:
    """``GET /copp``: the control-plane policy and its counters, read live; every role
    looks, operators and admins change."""
    return render_copp_page(request, username)


@router.post("/copp/change", response_class=HTMLResponse)
def copp_change(
    request: Request,
    username: str = Depends(operator_required),
    form: Mapping[str, str] = Depends(form_fields),
) -> Response:
    """One change on the Control-plane policing page. Without confirm=yes, asks first."""
    return site_change(request, username, form, COPP, SITE)
