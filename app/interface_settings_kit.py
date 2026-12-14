"""The parts the interface settings modules share (#164): the kinds of interface a setting can be
set on, and ``row``, which pairs a setting with those kinds.

An interface setting is one line typed inside ``interface <name>`` (or inside a port profile).
The kinds, written as letters, say where the switch's own ``show cli list recurse`` lists it
(cisco-25gb, NX-OS 9.3(16), read 2026-12-13): ``E`` an Ethernet port, ``P`` a port-channel,
``S`` a sub-interface (``Ethernet1/5.100``), ``M`` mgmt0, ``R`` a port profile.
"""

from __future__ import annotations

from collections.abc import Callable

from app.protocols import Field, Setting

ETHERNET = "E"
CHANNEL = "P"
SUB = "S"
MGMT = "M"
PROFILE = "R"
EVERYWHERE = ETHERNET + CHANNEL + SUB + MGMT + PROFILE

Row = tuple[str, Setting]


def row(
    kinds: str,
    key: str,
    label: str,
    line: str,
    *fields: Field,
    no: str | None = None,
    group: str,
    help: str = "",
    warning: str = "",
    check: Callable[[dict[str, str]], None] | None = None,
    settable: bool = True,
    removable: bool = True,
) -> Row:
    """One setting with the kinds of interface it belongs on. ``no`` is its ``no`` line when
    that is not simply ``no`` and the line (a line with a value whose ``no`` form takes none)."""
    if set(kinds) - set(EVERYWHERE):
        raise ValueError(f"setting {key}: unknown interface kind in {kinds!r}")
    setting = Setting(
        key,
        label,
        line,
        fields,
        no_line=no,
        settable=settable,
        removable=removable,
        help=help,
        warning=warning,
        group=group,
        check=check,
    )
    return kinds, setting


def flag(name: str, word: str, label: str = "") -> Field:
    """A tick box whose word is part of the line (``no-hw-flooding``)."""
    return Field(name, label or word, "flag", choices=(word,))


def at_least_one(*names: str, label: str) -> Callable[[dict[str, str]], None]:
    """A check that one of several optional fields is filled in."""

    def check(values: dict[str, str]) -> None:
        if not any(values.get(name) for name in names):
            raise ValueError(f"{label}: fill in at least one")

    return check


def lifetime(value: str, label: str) -> None:
    """A lifetime the switch takes as a number of seconds or the word ``infinite``."""
    if value != "infinite" and not (value.isascii() and value.isdigit()):
        raise ValueError(f"{label} is a number of seconds, or infinite")
