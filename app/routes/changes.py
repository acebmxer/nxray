"""The Changes page: what changed on the switch since anyone last looked (#186).

``GET /changes`` lists what ``app/switch_events.py`` found between reads of the
switch, newest first, filtered by kind, time and text, and marks what is new
since the signed-in account last opened the page. Opening the page costs the
switch nothing: it reads only what the history sampler stored.
"""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response

from app.db import open_db
from app.dependencies import current_account, login_required, stored_switch, templates
from app.switch_events import (
    DEFAULT_RANGE,
    KEEP_DAYS,
    KINDS,
    LIST_LIMIT,
    RANGE_LABELS,
    RANGES,
    SINCE_VISIT,
    last_visit,
    list_events,
    mark_visited,
)

router = APIRouter()


@router.get("/changes", response_class=HTMLResponse)
def changes_page(
    request: Request,
    username: str = Depends(login_required),
    kind: str = "",
    when: str = DEFAULT_RANGE,
    search: str = "",
) -> Response:
    """``GET /changes?kind=&when=&search=``: the switch's changes, newest first.

    ``when`` is one of the ranges, or ``visit`` for what is new since this
    account's last visit. Opening the page counts as a visit.
    """
    connection, _target, _problem = stored_switch(request)
    kind = kind if kind in KINDS else ""
    when = when if when in RANGES or when == SINCE_VISIT else DEFAULT_RANGE
    search = search.strip()[:100]
    now = time.time()
    entries = []
    visited = 0.0
    with open_db(request.app.state.settings.db_path) as conn:
        account = current_account(request)
        if connection is not None:
            visited = last_visit(conn, account.id if account else None, connection.id)
            since = visited if when == SINCE_VISIT else now - RANGES[when]
            entries = list_events(conn, connection.id, kind=kind, since=since, search=search)
            if account is not None:
                mark_visited(conn, account.id, connection.id, now)
    return templates.TemplateResponse(
        request,
        "changes.html",
        {
            "username": username,
            "connection": connection,
            "entries": entries,
            "kinds": KINDS,
            "ranges": RANGE_LABELS,
            "since_visit": SINCE_VISIT,
            "kind": kind,
            "when": when,
            "search": search,
            "visited": visited,
            "limit": LIST_LIMIT,
            "keep_days": KEEP_DAYS,
            "history_on": request.app.state.settings.history_interval > 0,
        },
    )
