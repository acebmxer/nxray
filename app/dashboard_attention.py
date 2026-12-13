"""The Dashboard's Needs attention box: everything worth a look, in one place.

It gathers, each with a link to where it can be looked into:

- temperatures, fans and power supplies the switch itself reports as not OK
  (``app.switch.health_problem_items``), linked to their card further down
  the Dashboard;
- a last restart that was not a normal one, with when it happened by the
  switch's clock, linked to the switch's log;
- ports whose errors or discards rose in the last ``WINDOW_SECONDS``, and
  ports whose link was reset ``FLAP_RESETS`` times or more in that time
  (flapping), each linked to the port's own page.

The ports' part comes from what history stored (``app/history.py``: the
increase of each port's error and link-reset counters between two samples),
so opening the Dashboard costs the switch nothing more. With history off
(``NXRAY_HISTORY_INTERVAL=0``) nothing is stored and no port is listed.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from urllib.parse import quote

from app.history import PORT_ERRORS, PORT_RESETS, recent_totals
from app.ports import Port, port_sort_key
from app.switch import (
    FAN_PROBLEM,
    POWER_PROBLEM,
    TEMPERATURE_PROBLEM,
    Dashboard,
    SystemInfo,
    health_problem_items,
)

# How far back the ports are looked at.
WINDOW_SECONDS = 3600
# Link resets within the window from which a port counts as flapping. One
# drop and return can count once or twice (down, and up again), so three
# means it happened more than once.
FLAP_RESETS = 3

# Words in a restart reason that mark a normal restart: one asked for (a
# reload from the command line, or by a software install or upgrade), or the
# power being switched off and on, which the switch cannot tell from a power
# cut and is how a new switch is first started.
NORMAL_RESTART_WORDS = ("reload", "install", "upgrade", "issu", "powercycled")

# Where each kind of environment problem links to: its card on the Dashboard.
_ENVIRONMENT_LINKS = {
    TEMPERATURE_PROBLEM: ("#temperatures", "Temperatures"),
    FAN_PROBLEM: ("#fans", "Fans"),
    POWER_PROBLEM: ("#power", "Power"),
}
_SWITCH_LOG = ("/switch-admin/log", "Switch log")


@dataclass(frozen=True)
class Attention:
    """One line of the Needs attention box, and where to look into it."""

    words: str
    href: str
    link_text: str


def normal_restart(reason: str) -> bool:
    """Whether a restart reason from ``show system reset-reason`` is a normal
    restart (see ``NORMAL_RESTART_WORDS``). An empty reason counts as normal:
    there is nothing to show."""
    squeezed = reason.lower().replace(" ", "")
    return not squeezed or any(word in squeezed for word in NORMAL_RESTART_WORDS)


def restart_attention(system: SystemInfo) -> Attention | None:
    """The line for a last restart that was not a normal one; None otherwise."""
    reason = system.last_reset_reason.strip()
    if normal_restart(reason):
        return None
    when = f" on {system.last_reset_time} (the switch's clock)" if system.last_reset_time else ""
    return Attention(
        f"The switch last restarted because of {reason}{when}, not a normal reload.",
        *_SWITCH_LOG,
    )


def port_page(name: str) -> str:
    """A port's own page."""
    return f"/ports/detail?name={quote(name, safe='')}"


def _named(name: str, port: Port | None, labels: Mapping[str, str]) -> str:
    """ "Ethernet1/5 (NAS)": the port with its NXray label, else its description."""
    what = labels.get(name, "").strip() or (port.description.strip() if port else "")
    return f"{name} ({what})" if what else name


def _count(number: float, one: str, many: str) -> str:
    whole = round(number)
    return f"{whole:,} {one if whole == 1 else many}"


def port_attention(
    errors: Mapping[str, float],
    resets: Mapping[str, float],
    ports: Sequence[Port],
    labels: Mapping[str, str],
) -> list[Attention]:
    """A line for each port with new errors or discards (``errors``: each
    port's increase in the window) and each port whose link was reset
    ``FLAP_RESETS`` times or more (``resets``), in front-panel order: its
    flapping first, then its errors. ``ports``, the newest reading (may be
    empty), gives each port's description, what its errors are made of and
    when its link last changed."""
    by_name = {port.name: port for port in ports}
    lines: list[Attention] = []
    flapping = {name for name, count in resets.items() if count >= FLAP_RESETS}
    erring = {name for name, count in errors.items() if count > 0}
    for name in sorted(flapping | erring, key=port_sort_key):
        port = by_name.get(name)
        named = _named(name, port, labels)
        if name in flapping:
            last = port.last_flap if port and port.last_flap not in ("", "never") else ""
            lines.append(
                Attention(
                    f"{named}: the link is going up and down, "
                    f"{_count(resets[name], 'link reset', 'link resets')} in the last hour"
                    f"{f' (the last {last} ago)' if last else ''}.",
                    port_page(name),
                    name,
                )
            )
        if name in erring:
            kinds = (
                ", ".join(f"{kind} {number:,}" for kind, number in port.error_kinds) if port else ""
            )
            count = _count(errors[name], "new error or discard", "new errors and discards")
            cleared = f". Counted since the counters were last cleared: {kinds}" if kinds else ""
            lines.append(
                Attention(f"{named}: {count} in the last hour{cleared}.", port_page(name), name)
            )
    return lines


def needs_attention(
    conn: sqlite3.Connection,
    switch_id: int,
    data: Dashboard,
    ports: Sequence[Port],
    labels: Mapping[str, str],
    *,
    now: float,
) -> list[Attention]:
    """Every line of the Needs attention box, most urgent first: the
    switch's own alarms, then an abnormal last restart, then the ports.
    Empty when all is well."""
    lines = [
        Attention(words, *_ENVIRONMENT_LINKS[kind]) for kind, words in health_problem_items(data)
    ]
    restart = restart_attention(data.system)
    if restart is not None:
        lines.append(restart)
    since = now - WINDOW_SECONDS
    errors = recent_totals(conn, switch_id, PORT_ERRORS, since=since, now=now)
    resets = recent_totals(conn, switch_id, PORT_RESETS, since=since, now=now)
    return lines + port_attention(errors, resets, ports, labels)
