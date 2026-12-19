"""What the Commands page tells an admin about a debugging or troubleshooting command before
it runs (#170).

These are the commands the switch lists for finding faults: ``debug`` and ``undebug`` (turn
the switch's own debug messages on and off), ``debug-filter``, ``test`` (internal tests of the
switch's software), the event-history and log-dump commands, and a few more.
``app/show_commands.py`` builds the line from the switch's own list; this module says in plain
words what the line will do, how long to wait for it and whether it leaves the running
configuration changed. It has the same functions as ``app/action_commands.py``
(``confirm_lines``, ``warnings``, ``timeout``, ``restarts``, ``changes_configuration``) so the
page treats both groups alike. Every command asks first, with the lines shown.
"""

from __future__ import annotations

from app.action_commands import (
    ACTION_TIMEOUT,
    CHANGES_RUNNING,
    LONG_TIMEOUT,
    confirm_lines,
)
from app.show_commands import in_configuration_list

__all__ = [
    "changes_configuration",
    "confirm_lines",
    "restarts",
    "timeout",
    "warnings",
]

DEBUGGING = (
    "This turns on debug messages inside the switch. Nothing shows on this page: the switch "
    "records more of what that part does, which makes it work harder and fills its log. A wide "
    "one (debug all, a packet debug) can slow a switch that is carrying traffic. Turn it off "
    "again with undebug all."
)
UNDEBUGGING = "This turns debug messages off. It changes nothing else."
FILTERING = (
    "This narrows what the debug messages record (a packet type, an address, a VRF). It "
    "records nothing by itself."
)
INTERNAL_TEST = (
    "This is an internal test of the switch's own software, made for Cisco's support staff. "
    "It can change what the switch holds in its tables or disturb forwarding, and some of "
    "them make the switch restart or crash."
)
RESTARTS_PROCESS = (
    "This restarts that part of the switch's software. What depends on it stops for a moment "
    "while it comes back."
)
KILLS = "This stops a running job on the switch."
WRITES_FILES = (
    "This writes a file (a log dump, a support file) to the switch's storage, which takes "
    "space there and takes a while."
)
RUNS_A_SCRIPT = "This runs a Python script stored on the switch, with whatever that script does."

# The wait for the slow ones: collecting a support file or dumping logs.
_LONG_OPENINGS = frozenset({"tac-pac", "bloggerd"})
# Commands that write files, by their first word.
_WRITES_FILES = frozenset({"tac-pac", "bloggerd"})


def _lowered(words: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(word.lower() for word in words)


def restarts(words: tuple[str, ...]) -> bool:
    """Always False: none of these commands is one that restarts the whole switch. (A ``test``
    command that does leaves the page without an answer, which it then reports as "may still
    be running".)"""
    return False


def changes_configuration(words: tuple[str, ...]) -> bool:
    """True for a command that only the switch's configuration list has: it can change the
    running configuration, which the switch then holds unsaved."""
    return in_configuration_list(words)


def warnings(words: tuple[str, ...]) -> tuple[str, ...]:
    """What the command does, in plain words, for the question before it runs."""
    lowered = _lowered(words)
    first = lowered[:1]
    found: list[str] = []
    if first == ("debug",):
        found.append(DEBUGGING)
    elif first == ("undebug",):
        found.append(UNDEBUGGING)
    elif first == ("debug-filter",):
        found.append(FILTERING)
    elif first == ("test",):
        found.append(INTERNAL_TEST)
    elif first == ("restart",):
        found.append(RESTARTS_PROCESS)
    elif first == ("kill",):
        found.append(KILLS)
    elif first == ("python",):
        found.append(RUNS_A_SCRIPT)
    if first and first[0] in _WRITES_FILES:
        found.append(WRITES_FILES)
    if changes_configuration(words):
        found.append(CHANGES_RUNNING)
    return tuple(found)


def timeout(words: tuple[str, ...]) -> float:
    """How many seconds to wait for the switch's answer to the command."""
    return LONG_TIMEOUT if words and words[0].lower() in _LONG_OPENINGS else ACTION_TIMEOUT
