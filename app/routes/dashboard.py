"""The landing page after logging in: the switch's health at a glance.

The figures come from one NX-API request made with NXray's own read-only
account each time the page opens; a row of tiles at the top shows the main ones
with the last 10 minutes as trend lines (``app/dashboard_tiles.py``). Every
port is read through the live cache for the strip of ports (a reading the
refresh took a moment ago is used as it is); the traffic cards are drawn from
that reading's trail and the stored minutes, and the list of port-channels is
asked for at most once a minute, so a port-channel's card is there from the
start. The Needs attention box gathers the switch's own alarms, an abnormal
last restart, for an admin a change made to the switch's configuration outside
NXray, and the ports whose errors rose or whose link went up and down in
the last hour (``app/dashboard_attention.py``); each account can dismiss a
line once it has read it. The page then refreshes by itself
(``/live/dashboard``), even for a browser set to Off, so the cards move.
"""

from __future__ import annotations

import time
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, Response

from app.dashboard_attention import (
    Attention,
    dismiss,
    needs_attention,
    shown_attention,
    undismiss,
)
from app.dashboard_tiles import HealthTile, health_tiles
from app.db import open_db
from app.dependencies import (
    current_account,
    login_required,
    redirect,
    require_csrf,
    stored_switch,
    templates,
)
from app.live import HEALTH, health_trail_chart, stored_health
from app.port_labels import get_labels
from app.routes.live import (
    STRIP_MODES,
    dashboard_ports,
    dashboard_query,
    dashboard_traffic,
    live_problem_message,
    read_port_answer,
    read_port_channels,
    strip_mode,
)
from app.routes.ports import ports_link
from app.switch import Dashboard
from app.switch_connection import set_switch_identity
from app.switch_events import Recorded, dashboard_changes
from app.switch_setup import ConnectionStatus, load_dashboard_status

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def dashboard(
    request: Request,
    username: str = Depends(login_required),
    color: str = "state",
) -> Response:
    connection, target, error = stored_switch(request)
    status = ConnectionStatus(False, error) if error else None
    data: Dashboard | None = None
    # Outside any database block: the switch can take seconds to answer.
    if target is not None:
        status, data = load_dashboard_status(target, transport=request.app.state.nxapi_transport)
    if data is not None and connection is not None:
        with open_db(request.app.state.settings.db_path) as conn:
            set_switch_identity(conn, connection, data.system)

    cache = request.app.state.live_cache
    now = time.time()
    trail, stored = (), ((), ())
    if connection is not None:
        trail = cache.trail(connection.id, HEALTH)
        with open_db(request.app.state.settings.db_path) as conn:
            stored = stored_health(conn, connection.id, now)
    trail_chart = health_trail_chart(
        trail, now=now, floor=request.app.state.settings.live_min_interval, stored=stored
    )
    cards = []
    tiles: list[HealthTile] = []
    attention: list[Attention] = []
    dismissed = 0
    recent_changes: list[Recorded] = []
    changes_new = 0
    ports_face = None
    ports_problem = ""
    color = strip_mode(color)
    if connection is not None and target is not None and data is not None:
        # Every port, through the cache the refresh uses: a reading another
        # page took a moment ago is used as it is.
        ports = read_port_answer(
            request, connection.id, target, request.app.state.settings.live_min_interval
        )
        ports_problem = live_problem_message(ports)
        cards = dashboard_traffic(
            request,
            connection.id,
            ports.trail,
            ports.value,
            read_port_channels(request, connection.id, target),
            now,
        )
        ports_face = dashboard_ports(request, connection.id, ports.value, color)
        with open_db(request.app.state.settings.db_path) as conn:
            tiles = health_tiles(
                conn,
                connection.id,
                data,
                trail,
                ports.trail,
                now=now,
                floor=request.app.state.settings.live_min_interval,
            )
            account = current_account(request)
            recent_changes, changes_new = dashboard_changes(
                conn, account.id if account else None, connection.id
            )
            attention, dismissed = shown_attention(
                conn,
                account.id if account else None,
                connection.id,
                needs_attention(
                    conn,
                    connection.id,
                    data,
                    ports.value.ports if ports.value else [],
                    get_labels(conn, connection.id),
                    now=now,
                    admin=bool(account and account.is_admin),
                ),
            )
    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "username": username,
            "connection": connection,
            "status": status,
            "data": data,
            "attention": attention,
            "attention_dismissed": dismissed,
            "recent_changes": recent_changes,
            "changes_new": changes_new,
            "dashboard_back": "/" + dashboard_query(color),
            "history_on": request.app.state.settings.history_interval > 0,
            "live_page": HEALTH,
            "live_url": "/live/dashboard" + dashboard_query(color),
            "live_default": "live",
            "live_at": int(now),
            "live_problem": ports_problem,
            "trail_chart": trail_chart,
            "health_tiles": tiles,
            "traffic_cards": cards,
            "ports_face": ports_face,
            "strip_color": color,
            "strip_modes": STRIP_MODES,
            "dashboard_query": dashboard_query,
            "ports_link": ports_link,
        },
    )


@router.post("/dashboard/attention")
def dashboard_attention(
    request: Request,
    username: str = Depends(login_required),
    csrf: str = Form(""),
    action: str = Form(""),
    problem: Annotated[list[str] | None, Form()] = None,
    back: str = Form("/"),
) -> Response:
    """Dismiss Needs attention lines (``action`` dismiss, each ``problem`` one
    line) or show every dismissed one again (``action`` show), for the signed-in
    account and the switch the Dashboard is for, then go back to it. Changes
    nothing on the switch, so any role may."""
    require_csrf(request, csrf)
    connection, _target, _error = stored_switch(request)
    account = current_account(request)
    if connection is not None and account is not None:
        with open_db(request.app.state.settings.db_path) as conn:
            if action == "dismiss":
                dismiss(conn, account.id, connection.id, problem or [], now=time.time())
            elif action == "show":
                undismiss(conn, account.id, connection.id)
    # Only back to the Dashboard, with its choices.
    return redirect(back if back == "/" or back.startswith("/?") else "/")
