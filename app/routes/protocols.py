"""The Routing protocols pages: an overview with the route table, one page per
protocol (OSPF, BGP, HSRP, PIM, ...) and Routing policy (route-maps,
prefix-lists, key chains), and the changes their forms make.

Every change goes through one route, ``POST /routing/protocols/<key>/change``:
the form names the scope (a process, an interface, a neighbor, ...), the
setting, the action (set, remove, create, delete), the place's identity fields
(``id_<name>``) and the setting's values (``v_<name>``). The lines are built
and checked from the protocol's description (``app/protocols.py``); a confirm
page shows them before anything is sent.
"""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response

from app.db import open_db
from app.dependencies import (
    current_role,
    login_required,
    may_change,
    note_activity,
    operator_required,
    require_csrf,
    stored_switch,
    templates,
)
from app.nxapi import NxapiAuthError, NxapiClient, NxapiError, SwitchTarget
from app.protocols import ACTIONS, Protocol, ProtocolChange
from app.routes.ports import change_refused
from app.routing_protocols import (
    ProtocolPage,
    build_protocol_change,
    feature_command,
    load_overview,
    load_protocol_page,
    protocol,
)
from app.security import csrf_token
from app.switch_choice import selected_switch_id
from app.switch_connection import (
    ROLE_STORED,
    DecryptionError,
    SwitchConnection,
    set_unsaved_changes,
    stored_admin_login,
)
from app.switch_setup import read_switch, redact_secrets

router = APIRouter()
log = logging.getLogger("nxray.protocols")

NOT_SAVED = "Not saved yet: Save config keeps it over a restart of the switch."
PROTOCOL_CHANGES_OFF = (
    "Routing protocol changes are off. An NXray admin turns them on on the Switch page "
    "first: NXray's role on the switch does not allow them yet."
)


async def form_fields(request: Request) -> dict[str, str]:
    """The posted form as plain strings (the protocol forms' field names vary)."""
    form = await request.form()
    return {key: value for key, value in form.items() if isinstance(value, str)}


NO_ADMIN_LOGIN = (
    "the stored admin login is missing or cannot be read. An NXray admin types it again "
    "on the Switch page."
)


def admin_login(request: Request, connection: SwitchConnection) -> tuple[str, str, int] | None:
    """The stored switch admin login (username, password, SSH port), or None when none
    is stored or it cannot be decrypted."""
    try:
        with open_db(request.app.state.settings.db_path) as conn:
            return stored_admin_login(conn, connection.id, request.app.state.settings.secret_key)
    except DecryptionError:
        return None


def reading_target(
    request: Request, connection: SwitchConnection | None, target: SwitchTarget | None
) -> SwitchTarget | None:
    """The login a page reads with: the stored admin login in the stored mode (when it
    can be read), else NXray's own account."""
    if connection is None or target is None or connection.role_mode != ROLE_STORED:
        return target
    login = admin_login(request, connection)
    if login is None:
        return target
    return dataclasses.replace(target, username=login[0], password=login[1])


def _can_change(request: Request, connection: SwitchConnection | None) -> bool:
    return connection is not None and connection.protocol_changes_enabled and may_change(request)


# ---- the overview -------------------------------------------------------------------


def render_protocols_page(
    request: Request, username: str, *, error: str | None = None, notice: str | None = None
) -> Response:
    """Read the switch fresh and show the Routing protocols overview, with a message."""
    connection, target, problem = stored_switch(request)
    status = view = None
    if target is not None:
        status, view = read_switch(
            target, load_overview, transport=request.app.state.nxapi_transport
        )
    return templates.TemplateResponse(
        request,
        "protocols.html",
        {
            "username": username,
            "connection": connection,
            "status": status,
            "problem": problem,
            "view": view,
            "error": error,
            "notice": notice,
            "csrf_token": csrf_token(request),
            "can_change": _can_change(request, connection),
            "feature_command": feature_command,
        },
        status_code=400 if error else 200,
    )


@router.get("/routing/protocols", response_class=HTMLResponse)
def protocols_page(request: Request, username: str = Depends(login_required)) -> Response:
    """``GET /routing/protocols``: every protocol with whether it is on, and the
    switch's route table, read live."""
    return render_protocols_page(request, username)


# ---- one protocol ---------------------------------------------------------------------


def _ident(form: Mapping[str, str]) -> dict[str, str]:
    return {k[3:]: v for k, v in form.items() if k.startswith("id_")}


def _values(form: Mapping[str, str]) -> dict[str, str]:
    return {k[2:]: v for k, v in form.items() if k.startswith("v_")}


@dataclass(frozen=True)
class ProtocolSite:
    """Where a page built from ``app/protocols.py`` lives, what it reads, and how a
    change on it is checked and sent: one routing protocol's page, the Spanning
    tree page or the Switch admin page. ``load`` reads the page (an object with
    ``view``, ``missing`` and ``problem``, plus the lists its field kinds offer);
    ``check_place`` refuses an
    identity value the switch does not have; ``send`` sends a checked change;
    ``after``, when given, runs once the switch took one (with the request, to
    update what NXray stores); ``links`` are related pages shown under the title;
    ``needs``, when given, gets the connection, scope and setting of a change and
    returns why NXray's role may not make it yet ("" when it may), for pages whose
    newer parts need a newer role than the page itself. ``send`` returns what the switch
    printed for a command whose answer is the point (a VXLAN OAM ping), shown on the page
    afterwards, or None."""

    url: str
    back_url: str
    back_label: str
    save_back: dict[str, str]  # the hidden fields Save config sends to come back here
    changes_name: str  # "Routing protocol", "Spanning tree"
    subject: str  # what a viewer may look at: "routing protocols", "spanning tree"
    off_message: str
    enabled: Callable[[SwitchConnection], bool]
    load: Callable[[NxapiClient], Any]
    check_place: Callable[[Any, dict[str, str]], None]
    build: Callable[[str, str, str, dict[str, str], dict[str, str]], ProtocolChange]
    send: Callable[[NxapiClient, ProtocolChange, dict[str, str], dict[str, str]], str | None]
    after: Callable[[Request, ProtocolChange], None] | None = None
    # Reads the change back after it was sent: (what went wrong, "" when nothing did; a note
    # for the page when something other than what was asked was done).
    verify: (
        Callable[[NxapiClient, ProtocolChange, dict[str, str], dict[str, str]], tuple[str, str]]
        | None
    ) = None
    links: tuple[tuple[str, str], ...] = ()  # (url, label) of related pages, under the title
    needs: Callable[[SwitchConnection, str, str], str] | None = None
    # A long table keeps a fixed height and scrolls inside its card.
    scroll_tables: bool = False
    # A page that only shows (Control-plane policing): no line about changes at the
    # bottom, and its route has no change form to post to.
    read_only: bool = False
    # A page whose changes need every configuration command (the broad role or the
    # stored admin login): in the stored mode NXray's own account has only the limited
    # role's rules, so the change is sent with the stored admin login instead (#92).
    stored_login: bool = False
    # A page where a line ``needs`` says the switch's admin account must send, outside the
    # stored mode, is sent with an admin login typed on the confirm page for that one change
    # (never stored), as the restart form does, instead of being refused (#181).
    admin_login_once: bool = False
    # A page only an NXray admin changes (AAA): operators look, as viewers do.
    admin_only: bool = False
    # A template drawn at the bottom of the page, for forms that are not settings (the
    # CA certificate paste on the SSH and certificates page).
    extra_template: str = ""
    # A page whose reads include some NXray's limited account is refused (AAA's RADIUS
    # groups): in the stored mode it reads with the stored admin login too.
    stored_read: bool = False
    # A page of scopes with ``pick`` set: gets the loaded page and the place asked for (``scope``
    # and ``id_<name>`` from the address or the form just posted) and returns the page with
    # that place drawn with its forms.
    pick: Callable[[Any, dict[str, str]], Any] | None = None


def _routing_site(proto: Protocol) -> ProtocolSite:
    def send(
        client: NxapiClient, change: ProtocolChange, ident: dict[str, str], values: dict[str, str]
    ) -> None:
        client.configure_protocol(
            proto.key, change.scope, change.setting, change.action, ident, values
        )

    return ProtocolSite(
        url=f"/routing/protocols/{proto.key}",
        back_url="/routing/protocols",
        back_label="Routing protocols",
        save_back={"back": "protocol", "protocol": proto.key},
        changes_name="Routing protocol",
        subject="routing protocols",
        off_message=PROTOCOL_CHANGES_OFF,
        enabled=lambda connection: connection.protocol_changes_enabled,
        load=lambda client: load_protocol_page(client, proto),
        check_place=_check_place,
        build=lambda scope, setting, action, ident, values: build_protocol_change(
            proto.key, scope, setting, action, ident, values
        ),
        send=send,
    )


def render_site_page(
    request: Request,
    username: str,
    proto: Protocol,
    site: ProtocolSite,
    *,
    error: str | None = None,
    notice: str | None = None,
    form: dict[str, str] | None = None,
    output: str | None = None,
    place: Mapping[str, str] | None = None,
) -> Response:
    """Read the switch fresh and show a page built from ``app/protocols.py``, with a
    message. ``form`` keeps what was typed into the form that was refused; ``output`` is
    what the switch printed for the command just run; ``place`` is the place of a ``pick``
    scope to draw with its forms."""
    connection, target, problem = stored_switch(request)
    status = page = None
    if target is not None:
        reader = reading_target(request, connection, target) if site.stored_read else target
        status, page = read_switch(reader, site.load, transport=request.app.state.nxapi_transport)
        if page is not None and site.pick is not None and place:
            page = site.pick(page, dict(place))
    can_change = (
        connection is not None
        and site.enabled(connection)
        and may_change(request)
        and (not site.admin_only or current_role(request) == "admin")
    )
    return templates.TemplateResponse(
        request,
        "protocol.html",
        {
            "username": username,
            "connection": connection,
            "status": status,
            "problem": problem,
            "proto": proto,
            "site": site,
            "page": page,
            "error": error,
            "notice": notice,
            "form": form or {},
            "place": dict(place) if place else {},
            "csrf_token": csrf_token(request),
            "can_change": can_change,
            "feature_command": feature_command,
            "output": output,
        },
        status_code=400 if error else 200,
    )


def render_protocol_page(
    request: Request,
    username: str,
    key: str,
    *,
    error: str | None = None,
    notice: str | None = None,
    form: dict[str, str] | None = None,
) -> Response:
    """Read the switch fresh and show one protocol's page, with a message.

    ``form`` keeps what was typed into the form that was refused.
    """
    proto = protocol(key)
    if proto is None:
        return templates.TemplateResponse(
            request,
            "protocol.html",
            {"username": username, "unknown": key, "connection": None},
            status_code=404,
        )
    return render_site_page(
        request, username, proto, _routing_site(proto), error=error, notice=notice, form=form
    )


@router.get("/routing/protocols/{key}", response_class=HTMLResponse)
def protocol_page(key: str, request: Request, username: str = Depends(login_required)) -> Response:
    """``GET /routing/protocols/<key>``: one protocol read live; every role looks,
    operators and admins change."""
    return render_protocol_page(request, username, key)


def _secrets(proto: Protocol, scope: str, setting: str, values: dict[str, str]) -> list[str]:
    """The secret values a change carries (passwords, keys), to keep them off the page."""
    place = proto.scope(scope)
    found = place.setting(setting) if place is not None else None
    if found is None:
        return []
    return [values[name].strip() for name in found.secret_fields if values.get(name, "").strip()]


def _check_place(page: ProtocolPage, ident: dict[str, str]) -> None:
    """Refuse an interface or VRF the switch does not have (or NXray may not change)."""
    interface = ident.get("interface", "").strip()
    if interface and interface not in page.interfaces:
        known = ", ".join(page.interfaces) or "none"
        raise ValueError(
            f"{interface} is not a VLAN interface (up to Vlan254), routed port or routed "
            f"port-channel on the switch; those are: {known}"
        )
    vrf = ident.get("vrf", "").strip()
    if vrf and vrf not in page.vrfs:
        raise ValueError(f"the switch has no VRF {vrf}; make it on the Routing page first")


def _confirm(
    request: Request,
    username: str,
    proto: Protocol,
    site: ProtocolSite,
    lines: list[str],
    warnings: list[str],
    fields: dict[str, Any],
    not_config: bool = False,
    login_reason: str = "",
    login_error: str = "",
    admin_user: str = "",
) -> Response:
    """The confirm page. ``login_reason``, when given, says why the change needs the switch's
    admin login and adds the two fields for it; ``login_error`` is what was wrong with the
    login typed last time."""
    return templates.TemplateResponse(
        request,
        "confirm.html",
        {
            "username": username,
            "title": proto.name,
            "back_url": site.url,
            "back_label": proto.name,
            "lines": lines,
            "warnings": warnings,
            "action": f"{site.url}/change",
            "fields": fields,
            "csrf_token": csrf_token(request),
            "not_config": not_config,
            "login_reason": login_reason,
            "login_error": login_error,
            "admin_user": admin_user,
        },
    )


def site_change(
    request: Request,
    username: str,
    form: Mapping[str, str],
    proto: Protocol,
    site: ProtocolSite,
) -> Response:
    """One change on a page built from ``app/protocols.py``. Without confirm=yes,
    asks first, showing the lines."""
    require_csrf(request, form.get("csrf", ""))
    # The admin login typed on the confirm page is never kept in a page or a hidden field.
    kept = {
        k: v
        for k, v in form.items()
        if k not in ("csrf", "confirm", "admin_user", "admin_password")
    }

    def refuse(message: str) -> Response:
        return render_site_page(
            request, username, proto, site, error=message, form=kept, place=kept
        )

    connection, target, problem = stored_switch(request)
    if connection is None:
        return refuse("No switch is set up yet.")
    if target is None:
        return refuse(problem or "The switch could not be read.")
    if not site.enabled(connection):
        return refuse(site.off_message)
    login_reason = ""
    if site.needs is not None:
        if refusal := site.needs(connection, form.get("scope", ""), form.get("setting", "")):
            if not site.admin_login_once:
                return refuse(refusal)
            login_reason = refusal
    action = form.get("action", "")
    if action not in ACTIONS:
        return refuse("Not changed: the form named no action.")
    reader = reading_target(request, connection, target) if site.stored_read else target
    status, page = read_switch(reader, site.load, transport=request.app.state.nxapi_transport)
    if page is None:
        return refuse(status.message if status else "The switch could not be read.")
    if page.missing:
        names = ", ".join(feature_command(n) for n in page.missing)
        return refuse(
            f"Not changed: {names} is off on the switch; turn it on on the Features page."
        )
    ident, values = _ident(form), _values(form)
    try:
        site.check_place(page, ident)
        change = site.build(form.get("scope", ""), form.get("setting", ""), action, ident, values)
    except ValueError as exc:
        return refuse(f"Not changed: {exc}.")
    admin_user = form.get("admin_user", "").strip()
    admin_password = form.get("admin_password", "")
    if form.get("confirm") != "yes" or (login_reason and not (admin_user and admin_password)):
        lines = [change.describe, "The switch gets these lines:", *change.labels]
        return _confirm(
            request,
            username,
            proto,
            site,
            lines,
            [change.warning] if change.warning else [],
            kept,
            not_config=not change.config,
            login_reason=login_reason,
            login_error=(
                "Type the switch admin username and password to make this change."
                if login_reason and form.get("confirm") == "yes"
                else ""
            ),
            admin_user=admin_user,
        )
    sender = target
    if login_reason:
        sender = dataclasses.replace(target, username=admin_user, password=admin_password)
    elif site.stored_login and connection.role_mode == ROLE_STORED:
        login = admin_login(request, connection)
        if login is None:
            return refuse(f"Not changed: {NO_ADMIN_LOGIN}")
        sender = dataclasses.replace(target, username=login[0], password=login[1])
    try:
        with NxapiClient(sender, transport=request.app.state.nxapi_transport) as client:
            output = site.send(client, change, ident, values)
            not_kept, kept_note = (
                site.verify(client, change, ident, values) if site.verify is not None else ("", "")
            )
    except NxapiError as exc:
        if login_reason and isinstance(exc, NxapiAuthError):
            log.warning("%s change refused: the admin login was not accepted", proto.name)
            return _confirm(
                request,
                username,
                proto,
                site,
                [change.describe, "The switch gets these lines:", *change.labels],
                [change.warning] if change.warning else [],
                kept,
                not_config=not change.config,
                login_reason=login_reason,
                login_error="The switch refused that admin username or password.",
                admin_user=admin_user,
            )
        refused = change_refused(exc, target)
        refused = redact_secrets(
            refused, admin_password, *_secrets(proto, change.scope, change.setting, values)
        )
        log.warning("%s change refused: %s", proto.name, refused)
        return refuse(refused)
    if not_kept:
        log.warning("%s on %s not kept: %s", change.describe, connection.host, not_kept)
        return render_site_page(
            request, username, proto, site, error=not_kept, output=output, place=kept
        )
    if change.config:
        with open_db(request.app.state.settings.db_path) as conn:
            set_unsaved_changes(conn, selected_switch_id(request), True)
    if site.after is not None:
        site.after(request, change)
    log.info("%s on %s by %s", change.describe, connection.host, username)
    note_activity(request, username, proto.name, change.describe, connection.host)
    done = (
        f"Done: {change.describe}"
        + (f" {kept_note}" if kept_note else "")
        + (f" {NOT_SAVED}" if change.config else "")
    )
    return render_site_page(request, username, proto, site, notice=done, output=output, place=kept)


@router.post("/routing/protocols/{key}/change", response_class=HTMLResponse)
def protocol_change(
    key: str,
    request: Request,
    username: str = Depends(operator_required),
    form: Mapping[str, str] = Depends(form_fields),
) -> Response:
    """One change on a protocol's page. Without confirm=yes, asks first."""
    require_csrf(request, form.get("csrf", ""))
    proto = protocol(key)
    if proto is None:
        return render_protocol_page(request, username, key)
    return site_change(request, username, form, proto, _routing_site(proto))
