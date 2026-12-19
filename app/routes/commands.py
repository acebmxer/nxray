"""The Commands page: every show command, action and debugging or troubleshooting command
the switch lists, built a word at a time.

``GET /commands`` shows the command being built (``?line=show+ntp``), the words and
values that may come next (``app/show_commands.py``), a search over the commands' openings
(``?q=ntp``) and, once the words make a whole command, a Run button. ``POST
/commands/run`` sends that show command and shows what the switch printed on the same page.

The page has two groups. The show commands (#168) only read, so a run asks first only for
the few that can run for minutes or print a great deal (``is_heavy``). The actions (#169:
``?group=actions``) clear, copy, install, restart and so on: ``POST /commands/act`` always
asks first, with the lines the switch will get shown, and runs with the stored admin login
(``app/action_commands.py`` says what each does). The debugging and troubleshooting commands
(#170: ``?group=troubleshoot``) are run the same way (``app/troubleshooting_commands.py``).

Admins only: the answers include the whole configuration, SNMP communities and password
hashes among them (the Config page is admin-only for the same reason).

A command is never typed whole. It is made of words of the switch's own list and of values
that each passed the check of the slot they fill, and the route builds the line again from
those words on every request, so a hand-made request can only ask for a listed form.
"""

from __future__ import annotations

import dataclasses
from urllib.parse import quote_plus

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, Response

from app import action_commands, troubleshooting_commands
from app.action_commands import NEEDS_ANSWERS
from app.db import open_db
from app.dependencies import admin_required, note_activity, require_csrf, stored_switch, templates
from app.nxapi import NxapiAuthError, NxapiClient, NxapiError, NxapiUnreachable
from app.routes.protocols import NO_ADMIN_LOGIN, admin_login, reading_target
from app.security import csrf_token
from app.show_commands import (
    ACTIONS,
    SHOW,
    TROUBLESHOOT,
    Step,
    clip_output,
    find_commands,
    is_heavy,
    parse_line,
    step,
)
from app.switch_choice import selected_switch_id
from app.switch_connection import set_unsaved_changes
from app.switch_setup import connection_error, read_switch, redact_secrets

router = APIRouter()

# How long a show command may take before NXray stops waiting, and for the heavy ones.
RUN_TIMEOUT = 60.0
HEAVY_TIMEOUT = 300.0
# Where the builder starts: show commands all begin with "show"; an action or a
# troubleshooting command begins with whichever first word is chosen.
STARTS: dict[str, tuple[str, ...]] = {SHOW: ("show",), ACTIONS: (), TROUBLESHOOT: ()}
START = STARTS[SHOW]
# What each group that changes the switch says before it runs: warnings, the lines sent, the
# wait, whether it restarts the switch or leaves the configuration unsaved.
ABOUT = {ACTIONS: action_commands, TROUBLESHOOT: troubleshooting_commands}
# More keywords than this and the page offers a box to narrow them down.
FILTER_FROM = 30
ACTIONS_OFF = (
    "Actions run as the switch's admin: they are commands outside configuration mode, which "
    "the limited and broad roles do not permit. An NXray admin picks Limited role, and "
    "stores the switch admin login, on the Switch page."
)
TROUBLESHOOT_OFF = (
    "Debugging and troubleshooting commands run as the switch's admin: they are commands outside "
    "configuration mode, which the limited and broad roles do not permit. An NXray admin picks "
    "Limited role, and stores the switch admin login, on the Switch page."
)
LOGIN_REFUSED = (
    "the switch refused the stored admin login. An NXray admin types it again on the Switch page."
)


def commands_url(words: tuple[str, ...], **more: str) -> str:
    """The page's address for the command being built (``group=actions`` in ``more`` for
    an action)."""
    parts = [f"line={quote_plus(' '.join(words))}"]
    parts += [f"{name}={quote_plus(value)}" for name, value in more.items() if value]
    return "/commands?" + "&".join(parts)


def _group_of(name: str) -> str:
    """The group named in the address: ``actions``, ``troubleshoot``, or the show commands."""
    return name if name in (ACTIONS, TROUBLESHOOT) else SHOW


def _understand(text: str, group: str = SHOW) -> tuple[tuple[str, ...], Step | None, str | None]:
    """The words of ``text``, the step they reach in ``group``, and what is wrong with them
    (None when nothing is)."""
    start = STARTS[group]
    try:
        words = parse_line(text, group)
    except ValueError as exc:
        return start, step(start, group), str(exc)
    reached = step(words, group)
    if reached is None:
        return (
            start,
            step(start, group),
            f"The switch lists no command that starts: {' '.join(words)}",
        )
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
    group: str = SHOW,
) -> Response:
    """Show the Commands page at ``words`` of ``group``, with a message, the answer of the
    last run and, when asked, the question before a heavy command or an action. It reads
    nothing from the switch."""
    connection, _target, problem = stored_switch(request)
    reached = reached or step(words, group)
    assert reached is not None
    asks = group in ABOUT
    more = {"group": group} if asks else {}
    about = ABOUT.get(group)
    keywords = [word for word in reached.literals if find.lower() in word.lower()]
    found, many = find_commands(query, group=group)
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
            "group": group,
            "asks_first": asks,
            "words": words,
            "line": " ".join(words),
            "crumbs": [
                (word, commands_url(words[: index + 1], **more)) for index, word in enumerate(words)
            ],
            "reached": reached,
            "keywords": [(word, commands_url((*words, word), **more)) for word in keywords],
            "keyword_total": len(reached.literals),
            "filter_from": FILTER_FROM,
            "find": find,
            "query": query,
            "found": [(head, commands_url(tuple(head.split()), **more)) for head in found],
            "more": many,
            "heavy": is_heavy(words) if group == SHOW else False,
            "result": result,
            "confirm": confirm,
            "confirm_lines": about.confirm_lines(words) if about and words else (),
            "warnings": about.warnings(words) if about else (),
            "needs_answers": NEEDS_ANSWERS,
            "can_act": bool(connection and connection.action_changes_enabled),
            "actions_off": TROUBLESHOOT_OFF if group == TROUBLESHOOT else ACTIONS_OFF,
            "show_url": commands_url(STARTS[SHOW]),
            "actions_url": commands_url(STARTS[ACTIONS], group=ACTIONS),
            "troubleshoot_url": commands_url(STARTS[TROUBLESHOOT], group=TROUBLESHOOT),
            "start_url": commands_url(STARTS[group], **more),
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
    group: str = Query(SHOW, max_length=20),
) -> Response:
    """``GET /commands``: the command being built and what may come next. ``value`` is a
    value just typed into a field; it is added to ``line`` when it fits there. ``group`` is
    ``actions`` for the actions, ``troubleshoot`` for the debugging and troubleshooting
    commands, anything else for the show commands."""
    kind = _group_of(group)
    words, reached, error = _understand(line, kind)
    if error is None and value.strip():
        added = _understand(f"{line} {value.strip()}", kind)
        if added[2] is None and added[1] is not None:
            words, reached = added[0], added[1]
        else:
            error = f"“{value.strip()}” does not fit at this point of the command."
    return render_commands_page(
        request, username, words=words, reached=reached, find=find, query=q, error=error, group=kind
    )


@router.post("/commands/run", response_class=HTMLResponse)
def commands_run(
    request: Request,
    username: str = Depends(admin_required),
    csrf: str = Form(""),
    line: str = Form("", max_length=1100),
    confirm: str = Form(""),
) -> Response:
    """Send the show command built on the page and show what the switch printed. A heavy
    command asks first (``confirm=yes`` answers)."""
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
    wait = HEAVY_TIMEOUT if heavy else RUN_TIMEOUT
    status, printed = read_switch(
        reading_target(request, connection, target),
        lambda client: client.show_line(text, wait),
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


@router.post("/commands/act", response_class=HTMLResponse)
def commands_act(
    request: Request,
    username: str = Depends(admin_required),
    csrf: str = Form(""),
    line: str = Form("", max_length=1100),
    confirm: str = Form(""),
    group: str = Form(ACTIONS, max_length=20),
) -> Response:
    """Send the action (or, with ``group=troubleshoot``, the debugging or troubleshooting
    command) built on the page, with the stored admin login, and show what the switch printed.
    Every one asks first (``confirm=yes`` answers), with the lines the switch will get on the
    page."""
    require_csrf(request, csrf)
    kind = TROUBLESHOOT if group == TROUBLESHOOT else ACTIONS
    about = ABOUT[kind]
    words, reached, error = _understand(line, kind)

    def again(
        message: str | None = None,
        *,
        notice: str | None = None,
        result: dict[str, object] | None = None,
        confirm: bool = False,
    ) -> Response:
        return render_commands_page(
            request,
            username,
            words=words,
            reached=reached,
            error=message,
            notice=notice,
            result=result,
            confirm=confirm,
            group=kind,
        )

    if error is not None:
        return again(error)
    assert reached is not None
    text = " ".join(words)
    if not words or not reached.complete:
        return again("That is not a whole command yet: add the words or values it still needs.")
    connection, target, problem = stored_switch(request)
    if connection is None or target is None:
        return again(problem or "No switch is set up yet.")
    if not connection.action_changes_enabled:
        return again(f"Not run: {TROUBLESHOOT_OFF if kind == TROUBLESHOOT else ACTIONS_OFF}")
    login = admin_login(request, connection)
    if login is None:
        return again(f"Not run: {NO_ADMIN_LOGIN}")
    if confirm != "yes":
        return again(confirm=True)
    sender = dataclasses.replace(target, username=login[0], password=login[1])
    restarting = about.restarts(words)
    refused: dict[str, object] = {"line": text, "text": None}
    try:
        with NxapiClient(sender, transport=request.app.state.nxapi_transport) as client:
            printed = client.run_action(words, about.timeout(words), kind)
    except NxapiUnreachable as exc:
        if not restarting:
            return again(
                f"No answer after {text} was sent: the command may still be running on the "
                f"switch. {redact_secrets(connection_error(exc, sender), login[1])}",
                result=refused,
            )
        printed = ""
    except NxapiAuthError:
        return again(f"Not run: {LOGIN_REFUSED}", result=refused)
    except NxapiError as exc:
        return again(redact_secrets(connection_error(exc, sender), login[1]), result=refused)
    note_activity(request, username, "Commands", f"Ran {text}", connection.host)
    if about.changes_configuration(words):
        with open_db(request.app.state.settings.db_path) as conn:
            set_unsaved_changes(conn, selected_switch_id(request), True)
    shown, cut = clip_output(printed)
    sent = (
        "Sent: the switch is restarting, or about to. It answers again in several minutes; "
        "until then NXray cannot reach it."
    )
    return again(
        notice=sent if restarting else None,
        result={"line": text, "text": shown, "cut": cut, "empty": not printed.strip()},
    )
