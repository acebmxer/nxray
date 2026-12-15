"""What the Commands page tells an admin about an action before it runs (#169).

An action is a command that does something to the switch (clear a counter or a table, copy
or install a file, restart it) rather than printing something. ``app/show_commands.py``
builds the line from the switch's own list; this module says, in plain words, what the
line will do, how long to wait for it and whether it leaves the saved configuration behind.
Every action asks first, with the lines shown (``confirm_lines``).
"""

from __future__ import annotations

# The line sent first, in the same request, so a command that asks "are you sure" gets
# its answer (the page has already asked). It applies to that one request only.
DONT_ASK = "terminal dont-ask"

# How long NXray waits for the switch's answer, in seconds, and for the slow actions.
ACTION_TIMEOUT = 120.0
LONG_TIMEOUT = 600.0
_LONG_OPENINGS = frozenset(
    {
        "install",
        "copy",
        "tar",
        "gunzip",
        "format",
        "factory-reset",
        "rollback",
        "diagnostic",
        "ethanalyzer",
        "ping",
        "ping6",
        "traceroute",
        "traceroute6",
        "mtrace",
        "guestshell",
    }
)

RESTARTS = (
    "This restarts the switch, at the time the command gives when it gives one. Until it is "
    "back, NXray cannot reach it and everything connected through it is cut off."
)
ERASES_FILES = "This erases files on the switch. A deleted file cannot be brought back."
ERASES_CONFIGURATION = (
    "This erases the saved configuration. The switch goes on running as it is now, and "
    "starts with nothing saved the next time it restarts."
)
ERASES_EVERYTHING = (
    "This puts the switch back as it left the factory: every setting and file is erased, "
    "and the switch restarts. NXray cannot reach it afterwards until it is set up again."
)
CHANGES_RUNNING = (
    "This can change the running configuration. It is not saved: press Save config to keep "
    "what it changed."
)
COPY_REPLACES = (
    "If the file or the saved configuration it copies to is already there, this replaces it: "
    "NXray answers the switch's question yes."
)
CLEARS = "What this clears (counters, tables, logs) is gone; the switch cannot give it back."
SESSION_ONLY = (
    "A terminal setting lasts only for the one session NXray opens to send it, so nothing "
    "stays changed after it."
)
ONE_REQUEST_ONLY = (
    "NXray opens a session of its own for each command, so a change of virtual device context "
    "lasts only for that one request. A Nexus 9000 has only its default VDC and refuses."
)
RESETS_SERVICES = (
    "This stops every virtual service (a guest application the switch runs) and starts it again "
    "by force. What the services hold in memory is lost."
)
NEEDS_ANSWERS = (
    "NXray sends the command and shows what the switch printed. A question the command "
    "asks is answered yes; a command that waits for more typing cannot be finished here, "
    "and the switch says so."
)


def _starts(words: tuple[str, ...], *opening: str) -> bool:
    return tuple(word.lower() for word in words[: len(opening)]) == opening


def restarts(words: tuple[str, ...]) -> bool:
    """True for an action that restarts the switch, so that no answer to it is expected."""
    lowered = tuple(word.lower() for word in words)
    if lowered[:1] == ("reload",):
        return lowered[1:2] != ("cancel",)
    return (
        _starts(words, "factory-reset")
        or _starts(words, "install", "all")
        or _starts(words, "install", "epld")
        or _starts(words, "install", "reset")
        or _starts(words, "system", "switchover")
    )


def changes_configuration(words: tuple[str, ...]) -> bool:
    """True for an action that can change the running configuration, which the switch then
    holds unsaved: a rollback or replace, a switch-profile sync, a copy into running-config."""
    lowered = tuple(word.lower() for word in words)
    if lowered[:1] == ("rollback",):
        return True
    if lowered[:2] in (("configure", "replace"), ("configure", "sync")):
        return lowered[2:3] != ("abort",)
    # ``copy <from> <to> ...``: the second value is where the file goes.
    return lowered[:1] == ("copy",) and lowered[2:3] == ("running-config",)


def warnings(words: tuple[str, ...]) -> tuple[str, ...]:
    """What the action does, in plain words, for the question before it runs."""
    lowered = tuple(word.lower() for word in words)
    found: list[str] = []
    if _starts(words, "factory-reset"):
        found.append(ERASES_EVERYTHING)
    elif restarts(words):
        found.append(RESTARTS)
    if _starts(words, "write", "erase"):
        found.append(ERASES_CONFIGURATION)
    if lowered[:1] in (("format",), ("rmdir",), ("purge",)):
        found.append(ERASES_FILES)
    if lowered[:1] == ("clear",):
        found.append(CLEARS)
    if changes_configuration(words):
        found.append(CHANGES_RUNNING)
    if lowered[:1] == ("copy",):
        found.append(COPY_REPLACES)
    if lowered[:1] == ("terminal",):
        found.append(SESSION_ONLY)
    if lowered[:1] in (("switchto",), ("switchback",), ("vdc-all",)):
        found.append(ONE_REQUEST_ONLY)
    if _starts(words, "virtual-service", "reset"):
        found.append(RESETS_SERVICES)
    return tuple(found)


def confirm_lines(words: tuple[str, ...]) -> tuple[str, str]:
    """The two lines the switch gets, in the order it gets them."""
    return DONT_ASK, " ".join(words)


def timeout(words: tuple[str, ...]) -> float:
    """How many seconds to wait for the switch's answer to the action."""
    return LONG_TIMEOUT if words and words[0].lower() in _LONG_OPENINGS else ACTION_TIMEOUT
