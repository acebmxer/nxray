"""The Commands page: every show command the switch lists, built a word at a time.

``GET /commands`` shows the command being built (``?line=show+ntp``), the words and
values that may come next (``app/show_commands.py``), a search over the commands' openings
(``?q=ntp``) and, once the words make a whole command, a Run button. ``POST
/commands/run`` sends that command and shows what the switch printed on the same page.

Admins only: the answers include the whole configuration, SNMP communities and password
hashes among them (the Config page is admin-only for the same reason). Show commands change
nothing on the switch, so a run asks first only for the few that can run for minutes or print
a great deal (``is_heavy``).

A command is never typed whole. It is made of words of the switch's own list and of values
that each passed the check of the slot they fill, and the route builds the line again from
those words on every request, so a hand-made request can only ask for a listed form.
"""

from __future__ import annotations

from urllib.parse import quote_plus

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, Response

from app.dependencies import admin_required, note_activity, require_csrf, stored_switch, templates
from app.routes.protocols import reading_target
from app.security import csrf_token
from app.show_commands import (
    Step,
    clip_output,
    find_commands,
    is_heavy,
    parse_line,
    step,
)
from app.switch_setup import read_switch

router = APIRouter()

# How long a command may take before NXray stops waiting, and for the heavy ones.
RUN_TIMEOUT = 60.0
HEAVY_TIMEOUT = 300.0
START = ("show",)
# More keywords than this and the page offers a box to narrow them down.
FILTER_FROM = 30


def commands_url(words: tuple[str, ...], **more: str) -> str:
    """The page's address for the command being built."""
    parts = [f"line={quote_plus(' '.join(words))}"]
    parts += [f"{name}={quote_plus(value)}" for name, value in more.items() if value]
    return "/commands?" + "&".join(parts)


def _understand(text: str) -> tuple[tuple[str, ...], Step | None, str | None]:
    """The words of ``text``, the step they reach, and what is wrong with them (None when
    nothing is)."""
    try:
        words = parse_line(text)
    except ValueError as exc:
        return START, step(START), str(exc)
    reached = step(words)
    if reached is None:
        return START, step(START), f"The switch lists no command that starts: {' '.join(words)}"
    return reached.words, reached, None


def render_commands_page(
    request: Request,
    username: str,
    *,
    words: tuple[str, ...] = START,
    reached: Step | None = None,
    find: str = "",
    query: str = "",
    error: str | None = None,
    notice: str | None = None,
    result: dict[str, object] | None = None,
    confirm: bool = False,
) -> Response:
    """Show the Commands page at ``words``, with a message, the answer of the last run and,
    when asked, the question before a heavy command. It reads nothing from the switch."""
    connection, _target, problem = stored_switch(request)
    reached = reached or step(words)
    assert reached is not None
    keywords = [word for word in reached.literals if find.lower() in word.lower()]
    found, more = find_commands(query)
    return templates.TemplateResponse(
        request,
        "commands.html",
        {
            "username": username,
            "connection": connection,
            "problem": problem,
            "error": error,
            "notice": notice,
            "csrf_token": csrf_token(request),
            "words": words,
            "line": " ".join(words),
            "crumbs": [
                (word, commands_url(words[: index + 1])) for index, word in enumerate(words)
            ],
            "reached": reached,
            "keywords": [(word, commands_url((*words, word))) for word in keywords],
            "keyword_total": len(reached.literals),
            "filter_from": FILTER_FROM,
            "find": find,
            "query": query,
            "found": [(head, commands_url(tuple(head.split()))) for head in found],
            "more": more,
            "heavy": is_heavy(words),
            "result": result,
            "confirm": confirm,
            "start_url": commands_url(START),
        },
        status_code=400 if error else 200,
    )


@router.get("/commands", response_class=HTMLResponse)
def commands_page(
    request: Request,
    username: str = Depends(admin_required),
    line: str = Query("show", max_length=1100),
    value: str = Query("", max_length=300),
    find: str = Query("", max_length=60),
    q: str = Query("", max_length=60),
) -> Response:
    """``GET /commands``: the command being built and what may come next. ``value`` is a
    value just typed into a field; it is added to ``line`` when it fits there."""
    words, reached, error = _understand(line)
    if error is None and value.strip():
        added = _understand(f"{line} {value.strip()}")
        if added[2] is None and added[1] is not None:
            words, reached = added[0], added[1]
        else:
            error = f"“{value.strip()}” does not fit at this point of the command."
    return render_commands_page(
        request, username, words=words, reached=reached, find=find, query=q, error=error
    )


@router.post("/commands/run", response_class=HTMLResponse)
def commands_run(
    request: Request,
    username: str = Depends(admin_required),
    csrf: str = Form(""),
    line: str = Form("", max_length=1100),
    confirm: str = Form(""),
) -> Response:
    """Send the command built on the page and show what the switch printed. A heavy command
    asks first (``confirm=yes`` answers)."""
    require_csrf(request, csrf)
    words, reached, error = _understand(line)
    if error is not None:
        return render_commands_page(request, username, words=words, reached=reached, error=error)
    assert reached is not None
    text = " ".join(words)
    if not reached.complete:
        return render_commands_page(
            request,
            username,
            words=words,
            reached=reached,
            error="That is not a whole command yet: add the words or values it still needs.",
        )
    connection, target, problem = stored_switch(request)
    if connection is None or target is None:
        return render_commands_page(
            request,
            username,
            words=words,
            reached=reached,
            error=problem or "No switch is set up yet.",
        )
    heavy = is_heavy(words)
    if heavy and confirm != "yes":
        return render_commands_page(request, username, words=words, reached=reached, confirm=True)
    timeout = HEAVY_TIMEOUT if heavy else RUN_TIMEOUT
    status, printed = read_switch(
        reading_target(request, connection, target),
        lambda client: client.show_line(text, timeout),
        transport=request.app.state.nxapi_transport,
    )
    if printed is None:
        return render_commands_page(
            request,
            username,
            words=words,
            reached=reached,
            error=status.message,
            result={"line": text, "text": None},
        )
    note_activity(request, username, "Commands", f"Ran {text}", connection.host)
    shown, cut = clip_output(printed)
    return render_commands_page(
        request,
        username,
        words=words,
        reached=reached,
        result={"line": text, "text": shown, "cut": cut, "empty": not printed.strip()},
    )
