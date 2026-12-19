"""The top bar's search box: ``GET /search?q=`` lists the pages, settings and (for an admin)
switch commands that hold the words typed (``app/search.py``). Nothing is read from the switch."""

from __future__ import annotations

import sys
from functools import cache
from urllib.parse import quote_plus

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, Response

from app.dependencies import current_role, login_required, templates
from app.protocols import Protocol
from app.routes.protocols import ProtocolSite
from app.routing_protocols import ALL_PROTOCOLS
from app.search import (
    MAX_QUERY,
    PAGE_LIMIT,
    SETTING_LIMIT,
    Entry,
    Hit,
    find,
    page_entries,
    setting_entries,
)
from app.show_commands import ACTIONS, SHOW, TROUBLESHOOT, find_commands

router = APIRouter()

# How many commands of each kind the answer lists; the Commands page has the rest.
COMMAND_LIMIT = 12
_COMMAND_GROUPS = (
    (SHOW, "Show commands"),
    (ACTIONS, "Actions"),
    (TROUBLESHOOT, "Troubleshooting commands"),
)


def settings_pages() -> list[tuple[Protocol, str]]:
    """Every page of settings with its address: the routing protocol pages, and each page
    module of ``app/routes`` that holds a ``Protocol`` and the ``ProtocolSite`` that serves
    it (paired by the last word of the address, or alone in its module). Read from the
    loaded modules, so a page added later is found without a list to keep."""
    pages = [(proto, f"/routing/protocols/{proto.key}") for proto in ALL_PROTOCOLS]
    for name, module in sorted(sys.modules.items()):
        if not name.startswith("app.routes.") or module is None:
            continue
        sites = [v for v in vars(module).values() if isinstance(v, ProtocolSite)]
        protocols = [v for v in vars(module).values() if isinstance(v, Protocol)]
        for proto in protocols:
            if any(proto is known for known, _url in pages):
                continue
            own = [s for s in sites if s.url.rsplit("/", 1)[-1] == proto.key]
            if not own and len(sites) == 1 and len(protocols) == 1:
                own = sites
            if own:
                pages.append((proto, own[0].url))
    return pages


@cache
def _entries() -> tuple[Entry, ...]:
    return tuple(page_entries() + setting_entries(settings_pages()))


def command_hits(query: str) -> list[tuple[str, list[Hit], bool, str]]:
    """For an admin: the switch commands that hold the words, by kind ``(heading, hits,
    more, address of all of them on the Commands page)``. A command opens the Commands page
    with that command begun."""
    found = []
    for group, heading in _COMMAND_GROUPS:
        commands, more = find_commands(query, COMMAND_LIMIT, group)
        if not commands:
            continue
        extra = "" if group == SHOW else f"&group={group}"
        hits = [
            Hit(command, heading, f"/commands?line={quote_plus(command)}{extra}")
            for command in commands
        ]
        found.append((heading, hits, more, f"/commands?q={quote_plus(query)}{extra}"))
    return found


@router.get("/search", response_class=HTMLResponse)
def search_page(
    request: Request,
    username: str = Depends(login_required),
    q: str = Query("", max_length=200),
) -> Response:
    """``GET /search``: what holds the words in ``q``, for every role; the switch commands
    only for an admin, who alone has the Commands page."""
    query = " ".join(q.split())[:MAX_QUERY]
    admin = current_role(request) == "admin"
    entries = [e for e in _entries() if admin or not e.admin_only]
    pages, page_total = find(entries, query, "page", PAGE_LIMIT)
    settings, setting_total = find(entries, query, "setting", SETTING_LIMIT)
    return templates.TemplateResponse(
        request,
        "search.html",
        {
            "username": username,
            "query": query,
            "pages": pages,
            "page_more": page_total - len(pages),
            "settings": settings,
            "setting_more": setting_total - len(settings),
            "commands": command_hits(query) if admin and query else [],
        },
    )
