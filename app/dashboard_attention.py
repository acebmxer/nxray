"""The Dashboard's Needs attention box: everything worth a look, in one place.

It gathers, each with a link to where it can be looked into:

- temperatures, fans and power supplies the switch itself reports as not OK
  (``app.switch.health_problem_items``), linked to their card further down
  the Dashboard;
- a last restart that was not a normal one, with when it happened by the
  switch's clock, linked to the switch's log;
- ports whose errors or discards rose in the last ``WINDOW_SECONDS``, and
  ports whose link was reset ``FLAP_RESETS`` times or more in that time
  (flapping), each linked to the port's own page;
- for an admin, a change made to the switch's configuration outside NXray
  (``app/config_auto.py``), linked to the Config page's comparison of the
  configuration NXray knew with the running one;
- the Health check's failing checks, as one line linked to that page
  (``app/switch_health.py``).

The ports' part comes from what history stored (``app/history.py``: the
increase of each port's error and link-reset counters between two samples),
so opening the Dashboard costs the switch nothing more. With history off
(``NXRAY_HISTORY_INTERVAL=0``) nothing is stored and no port is listed.

Each NXray account can dismiss a line once it has read it (#156). What is
dismissed is the problem, not its wording: a sensor's temperature moving, or a
port's count rising, keeps it dismissed, while another restart, another port
or a sensor going from its minor to its major limit is a new problem and
shows. A dismissal is forgotten once its problem is gone, so the same port
failing again later shows again.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.config_auto import KNOWN, outside_change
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
from app.switch_events import port_page, port_title
from app.switch_health import load_summary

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
    """One line of the Needs attention box, and where to look into it.

    ``problem`` names what the line is about, the same from one reading to the
    next while it is the same problem: what a dismissal is kept under.
    """

    words: str
    href: str
    link_text: str
    problem: str


# A temperature in an alarm's words: the reading moves while the problem stays.
_DEGREES = re.compile(r"-?\d+(?:\.\d+)?°C")


def environment_problem(kind: str, words: str) -> str:
    """What an alarm of the switch's is about: its words without the
    temperatures in them, so a sensor whose reading moves stays the same
    problem, and one that goes from its minor to its major limit does not."""
    return f"{kind}:{_DEGREES.sub('°C', words)}"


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
        problem=f"restart:{reason}:{system.last_reset_time}",
    )


def config_attention(conn: sqlite3.Connection, switch_id: int) -> Attention | None:
    """The line for a change made outside NXray to the switch's configuration, or None.
    Kept under the moment it was first seen, so accepting it and a later change shows
    again after a dismissal."""
    change = outside_change(conn, switch_id)
    if change is None:
        return None
    return Attention(
        change.words,
        f"/config?a={KNOWN}&b=running#compare",
        "Config",
        problem=f"config:{int(change.since)}",
    )


def health_attention(conn: sqlite3.Connection, switch_id: int) -> Attention | None:
    """The line for Health check results that fail (#190), or None. Kept under the failing
    checks' titles, so one more failing check shows again after a dismissal."""
    summary = load_summary(conn, switch_id)
    if summary is None or not summary.failing:
        return None
    many = summary.failing != 1
    return Attention(
        f"{summary.failing} health check{'s fail' if many else ' fails'}: "
        f"{'; '.join(summary.failed_titles)}.",
        "/health-check",
        "Health check",
        problem="health:" + "|".join(summary.failed_titles),
    )


def _named(name: str, port: Port | None, labels: Mapping[str, str]) -> str:
    """ "Ethernet1/5 (NAS)": the port with its NXray label, else its description."""
    return port_title(name, port.description if port else "", labels)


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
                    f"flapping:{name}",
                )
            )
        if name in erring:
            kinds = (
                ", ".join(f"{kind} {number:,}" for kind, number in port.error_kinds) if port else ""
            )
            count = _count(errors[name], "new error or discard", "new errors and discards")
            cleared = f". Counted since the counters were last cleared: {kinds}" if kinds else ""
            lines.append(
                Attention(
                    f"{named}: {count} in the last hour{cleared}.",
                    port_page(name),
                    name,
                    f"errors:{name}",
                )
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
    admin: bool = False,
) -> list[Attention]:
    """Every line of the Needs attention box, most urgent first: the
    switch's own alarms, then an abnormal last restart, then (for an ``admin``) a
    change made outside NXray to the configuration, then failing Health checks, then the ports.
    Empty when all is well."""
    lines = [
        Attention(words, *_ENVIRONMENT_LINKS[kind], environment_problem(kind, words))
        for kind, words in health_problem_items(data)
    ]
    restart = restart_attention(data.system)
    if restart is not None:
        lines.append(restart)
    config = config_attention(conn, switch_id) if admin else None
    if config is not None:
        lines.append(config)
    health = health_attention(conn, switch_id)
    if health is not None:
        lines.append(health)
    since = now - WINDOW_SECONDS
    errors = recent_totals(conn, switch_id, PORT_ERRORS, since=since, now=now)
    resets = recent_totals(conn, switch_id, PORT_RESETS, since=since, now=now)
    return lines + port_attention(errors, resets, ports, labels)


def dismissed_problems(conn: sqlite3.Connection, user_id: int, switch_id: int) -> set[str]:
    """The problems an account dismissed on a switch's Dashboard."""
    rows = conn.execute(
        "SELECT problem FROM attention_dismissed WHERE user_id = ? AND switch_id = ?",
        (user_id, switch_id),
    ).fetchall()
    return {row["problem"] for row in rows}


def dismiss(
    conn: sqlite3.Connection, user_id: int, switch_id: int, problems: Sequence[str], *, now: float
) -> None:
    """Hide these problems from an account's Needs attention box on a switch."""
    conn.executemany(
        "INSERT OR REPLACE INTO attention_dismissed (user_id, switch_id, problem, dismissed_at)"
        " VALUES (?, ?, ?, ?)",
        [(user_id, switch_id, problem, now) for problem in problems if problem],
    )
    conn.commit()


def undismiss(conn: sqlite3.Connection, user_id: int, switch_id: int) -> None:
    """Show every problem an account dismissed on a switch again."""
    conn.execute(
        "DELETE FROM attention_dismissed WHERE user_id = ? AND switch_id = ?",
        (user_id, switch_id),
    )
    conn.commit()


def shown_attention(
    conn: sqlite3.Connection, user_id: int | None, switch_id: int, lines: Sequence[Attention]
) -> tuple[list[Attention], int]:
    """The lines of the box an account has not dismissed, and how many it has.

    ``lines`` must be a whole reading (``needs_attention``): a dismissed
    problem missing from it is over, so its dismissal is forgotten here and
    the problem shows again if it comes back. Without an account (signed in
    as one that has since been removed) every line shows.
    """
    if user_id is None:
        return list(lines), 0
    dismissed = dismissed_problems(conn, user_id, switch_id)
    current = {line.problem for line in lines}
    over = dismissed - current
    if over:
        conn.executemany(
            "DELETE FROM attention_dismissed WHERE user_id = ? AND switch_id = ? AND problem = ?",
            [(user_id, switch_id, problem) for problem in over],
        )
        conn.commit()
    shown = [line for line in lines if line.problem not in dismissed]
    return shown, len(lines) - len(shown)
