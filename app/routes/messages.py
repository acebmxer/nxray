"""The Messages page: what the switch told NXray by syslog and SNMP trap (#189).

``GET /messages`` lists what ``app/message_listener.py`` received for the selected switch,
newest first, filtered by where it came from, how urgent it is, its kind, time and text. It
reads only NXray's own database, so opening it costs the switch nothing; the switch's own
log, which it keeps itself, is on the Switch log page next to it.
"""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response

from app.db import open_db
from app.dependencies import login_required, stored_switch, templates
from app.switch_events import RANGE_LABELS, RANGES
from app.switch_messages import (
    CATEGORIES,
    KEEP_DAYS,
    LIST_LIMIT,
    SEVERITIES,
    SOURCES,
    SYSLOG,
    TRAP,
    list_messages,
    load_message_settings,
)

router = APIRouter()

DEFAULT_WHEN = "24h"


@router.get("/messages", response_class=HTMLResponse)
def messages_page(
    request: Request,
    username: str = Depends(login_required),
    source: str = "",
    level: str = "",
    kind: str = "",
    when: str = DEFAULT_WHEN,
    search: str = "",
) -> Response:
    """``GET /messages?source=&level=&kind=&when=&search=``: the switch's messages, newest
    first. ``level`` (0 to 7) keeps those of that severity or more urgent."""
    connection, _target, _problem = stored_switch(request)
    source = source if source in SOURCES else ""
    worst = int(level) if level.isdigit() and int(level) <= 7 else None
    kind = kind if kind in CATEGORIES else ""
    when = when if when in RANGES else DEFAULT_WHEN
    search = search.strip()[:100]
    settings = request.app.state.settings
    listeners = request.app.state.messages
    # What arrived in the last second or two is still waiting to be written.
    listeners.flush()
    entries = []
    with open_db(settings.db_path) as conn:
        saved = load_message_settings(conn)
        if connection is not None:
            entries = list_messages(
                conn,
                connection.id,
                source=source,
                worst=worst,
                category=kind,
                since=time.time() - RANGES[when],
                search=search,
            )
    return templates.TemplateResponse(
        request,
        "messages.html",
        {
            "username": username,
            "connection": connection,
            "entries": entries,
            "sources": SOURCES,
            "severities": SEVERITIES,
            "categories": CATEGORIES,
            "ranges": RANGE_LABELS,
            "source": source,
            "level": "" if worst is None else str(worst),
            "kind": kind,
            "when": when,
            "default_when": DEFAULT_WHEN,
            "search": search,
            "limit": LIST_LIMIT,
            "keep_days": KEEP_DAYS,
            "saved": saved,
            "syslog_listener": listeners.status(SYSLOG),
            "trap_listener": listeners.status(TRAP),
            "unknown_sender": listeners.unknown_sender,
            "last_unknown": listeners.last_unknown,
            "wrong_community": listeners.wrong_community,
            "dropped": listeners.dropped,
            "unreadable": listeners.unreadable,
            "last_unreadable": listeners.last_unreadable,
        },
    )
