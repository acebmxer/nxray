"""What changed on the switch since anyone last looked (#186).

Every history sample (``app/history.py``) also reads what a person would
otherwise have to notice by chance: which links are up, the MAC address table,
the CDP and LLDP neighbors, the members of each port-channel, which features
are on and the last restart. This module compares that with what it saw at the
previous read and stores one line for each difference: a link that went down or
came up, a device seen for the first time or on another port, a neighbor that
appeared, changed or went, a port-channel that gained or lost a member, a
feature turned on or off, a restart. The Changes page lists them, newest first,
with a marker for what is new since the signed-in account last looked
(``events_seen``); the Dashboard shows the latest few.

What it compares with is kept in the database (``events_state``, and
``known_macs`` for the addresses) so a change made while NXray was stopped is
still found. The first read of a switch only records what is there.

A MAC address counts as new only the first time it is seen on a switch, and as
moved when it appears on another port than the one it was last seen on: one
that merely aged out and came back to the same port is not a change.

A change NXray made itself is listed too; the Activity page says who made it.
"""

from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from urllib.parse import quote

from app.features import feature_anchor, feature_states
from app.neighbors import (
    CDP_NEIGHBORS,
    LLDP_NEIGHBORS,
    MacEntry,
    cdp_enabled,
    feature_enabled,
    parse_cdp_neighbors,
    parse_lldp_neighbors,
    parse_mac_table,
    parse_port_channels,
)
from app.nxapi import NxapiClient, NxapiCommandError
from app.oui import format_mac, normalize_mac
from app.ports import Port, port_sort_key
from app.switch import last_reset_reason, last_reset_time

# How long a line is kept.
KEEP_DAYS = 30
# How many lines the Changes page shows at most.
LIST_LIMIT = 500
# How many new or moved addresses one read lists one by one; the rest are one line.
MAC_LINES_PER_READ = 20

# The kinds of change, by the name stored, with the words the page shows.
LINK = "link"
ADDRESS = "address"
NEIGHBOR = "neighbor"
CHANNEL = "channel"
FEATURE = "feature"
RESTART = "restart"
KINDS = {
    LINK: "Link up or down",
    ADDRESS: "New or moved address",
    NEIGHBOR: "Neighbor",
    CHANNEL: "Port-channel member",
    FEATURE: "Feature on or off",
    RESTART: "Restart",
}

# The ranges of the page's "when" box, by name: seconds back, and the words.
RANGES = {"1h": 3600, "24h": 86400, "7d": 7 * 86400, "30d": 30 * 86400}
RANGE_LABELS = {
    "1h": "Last hour",
    "24h": "Last 24 hours",
    "7d": "Last 7 days",
    "30d": "Last 30 days",
}
SINCE_VISIT = "visit"
DEFAULT_RANGE = "30d"

# The commands of one read, in order. The neighbor lists are asked for after
# them, for the protocols that are on (a ``show lldp`` command fails while LLDP is off).
EVENT_COMMANDS = (
    "show feature",
    "show cdp global",
    "show mac address-table",
    "show port-channel summary",
    "show system reset-reason",
)

# A neighbor as the comparison sees it: (protocol, this switch's port, its name, its port).
NeighborKey = tuple[str, str, str, str]


@dataclass(frozen=True)
class Event:
    """One difference found: what to write, where to look into it, and the port
    it is about (for the page's search; "" when none)."""

    kind: str
    words: str
    href: str
    port: str = ""


@dataclass(frozen=True)
class State:
    """What a read found, apart from the MAC address table: what the next read is
    compared with."""

    links: dict[str, bool] = field(default_factory=dict)
    features: dict[str, bool] = field(default_factory=dict)
    channels: dict[str, tuple[str, ...]] = field(default_factory=dict)
    neighbors: tuple[NeighborKey, ...] | None = None  # None: could not be read
    restart: str = ""  # "reason | time" of the newest restart; "" when not listed

    def to_json(self) -> str:
        return json.dumps(
            {
                "links": self.links,
                "features": self.features,
                "channels": {name: list(members) for name, members in self.channels.items()},
                "neighbors": None if self.neighbors is None else [list(n) for n in self.neighbors],
                "restart": self.restart,
            }
        )

    @classmethod
    def from_json(cls, text: str) -> State:
        data = json.loads(text)
        neighbors = data.get("neighbors")
        return cls(
            links={str(k): bool(v) for k, v in data.get("links", {}).items()},
            features={str(k): bool(v) for k, v in data.get("features", {}).items()},
            channels={str(k): tuple(v) for k, v in data.get("channels", {}).items()},
            neighbors=None if neighbors is None else tuple(tuple(n) for n in neighbors),
            restart=str(data.get("restart", "")),
        )


@dataclass(frozen=True)
class Reading:
    """Everything one read of the switch gave."""

    state: State
    macs: list[MacEntry] | None  # None: the table could not be read
    descriptions: dict[str, str] = field(default_factory=dict)


# ---- reading --------------------------------------------------------------------


def read_events(client: NxapiClient, ports: Sequence[Port]) -> Reading:
    """The state of the switch, from two requests: the tables, then the neighbor
    lists of whichever of CDP and LLDP is on. ``ports`` is the reading the sample
    already has of every interface."""
    feature, cdp_global, mac_body, channel_body, reset = client.show(*EVENT_COMMANDS)
    wanted: list[str] = []
    if cdp_enabled(cdp_global):
        wanted.append(CDP_NEIGHBORS)
    if feature_enabled(feature, "lldp"):
        wanted.append(LLDP_NEIGHBORS)
    neighbors: tuple[NeighborKey, ...] | None = ()
    if wanted:
        try:
            answers = dict(zip(wanted, client.show(*wanted), strict=True))
        except NxapiCommandError:
            answers, neighbors = {}, None
        found = parse_cdp_neighbors(answers.get(CDP_NEIGHBORS, {})) + parse_lldp_neighbors(
            answers.get(LLDP_NEIGHBORS, {})
        )
        if neighbors is not None:
            neighbors = tuple(
                sorted({(n.protocol, n.local_port, n.name, n.remote_port) for n in found})
            )
    reason, moment = last_reset_reason(reset), last_reset_time(reset)
    state = State(
        links={port.name: port.up for port in ports},
        features=feature_states(feature),
        channels={pc.name: tuple(sorted(pc.members)) for pc in parse_port_channels(channel_body)},
        neighbors=neighbors,
        restart=f"{reason} | {moment}" if reason or moment else "",
    )
    return Reading(
        state=state,
        macs=parse_mac_table(mac_body),
        descriptions={port.name: port.description for port in ports},
    )


# ---- comparing ------------------------------------------------------------------


def port_title(name: str, description: str, labels: Mapping[str, str]) -> str:
    """ "Ethernet1/5 (NAS)": the port with its NXray label, else its description."""
    what = labels.get(name, "").strip() or description.strip()
    return f"{name} ({what})" if what else name


def port_page(name: str) -> str:
    """A port's own page."""
    return f"/ports/detail?name={quote(name, safe='')}"


def _channel_page() -> str:
    return "/port-channels"


def compare(old: State, new: State, title: Callable[[str], str]) -> list[Event]:
    """The differences between two states, in the order the page lists a read's
    lines: restart, links, port-channels, neighbors, features.

    ``title`` writes a port's name with its label. Only what both states know is
    compared: a port or feature that is new, or a part that could not be read,
    is not a change.
    """
    events: list[Event] = []
    if old.restart and new.restart and old.restart != new.restart:
        reason, _, moment = new.restart.partition(" | ")
        when = f" at {moment} (the switch's clock)" if moment else ""
        events.append(
            Event(
                RESTART,
                f"The switch restarted{when}: {reason or 'no reason listed'}.",
                "/switch-admin/log",
            )
        )
    for name in sorted(new.links.keys() & old.links.keys(), key=port_sort_key):
        if new.links[name] != old.links[name]:
            events.append(
                Event(
                    LINK,
                    f"{title(name)} went {'up' if new.links[name] else 'down'}.",
                    port_page(name),
                    name,
                )
            )
    for name in sorted(new.channels.keys() | old.channels.keys()):
        before, after = old.channels.get(name), new.channels.get(name)
        if before == after:
            continue
        if before is None:
            words = f"{name} was created with {_list(after or ())}."
        elif after is None:
            words = f"{name} was removed (it had {_list(before)})."
        else:
            gained, lost = sorted(set(after) - set(before)), sorted(set(before) - set(after))
            parts = []
            if gained:
                parts.append(f"gained {_list(gained)}")
            if lost:
                parts.append(f"lost {_list(lost)}")
            words = f"{name} {' and '.join(parts)}."
        events.append(Event(CHANNEL, words, _channel_page()))
    if old.neighbors is not None and new.neighbors is not None:
        events.extend(_neighbor_events(old.neighbors, new.neighbors, title))
    for name in sorted(new.features.keys() & old.features.keys()):
        if new.features[name] != old.features[name]:
            events.append(
                Event(
                    FEATURE,
                    f"Feature {name} was turned {'on' if new.features[name] else 'off'}.",
                    f"/features#{feature_anchor(name)}",
                )
            )
    return events


def _list(names: Sequence[str]) -> str:
    return ", ".join(names) if names else "no members"


def _neighbor_events(
    old: tuple[NeighborKey, ...], new: tuple[NeighborKey, ...], title: Callable[[str], str]
) -> list[Event]:
    """Added, changed and lost neighbors. A port that had one neighbor and now has
    a different one, over the same protocol, is a change, not a loss and an addition."""
    added = [n for n in new if n not in old]
    lost = [n for n in old if n not in new]
    events: list[Event] = []
    for protocol, port in sorted(
        {(n[0], n[1]) for n in added + lost}, key=lambda k: (port_sort_key(k[1]), k)
    ):
        here_added = [n for n in added if n[:2] == (protocol, port)]
        here_lost = [n for n in lost if n[:2] == (protocol, port)]
        link = port_page(port)
        if len(here_added) == 1 and len(here_lost) == 1:
            was, now = here_lost[0], here_added[0]
            events.append(
                Event(
                    NEIGHBOR,
                    f"The {protocol} neighbor on {title(port)} changed from {_who(was)} "
                    f"to {_who(now)}.",
                    link,
                    port,
                )
            )
            continue
        events += [
            Event(
                NEIGHBOR, f"A {protocol} neighbor appeared on {title(port)}: {_who(n)}.", link, port
            )
            for n in here_added
        ]
        events += [
            Event(
                NEIGHBOR, f"The {protocol} neighbor {_who(n)} on {title(port)} is gone.", link, port
            )
            for n in here_lost
        ]
    return events


def _who(neighbor: NeighborKey) -> str:
    _, _, name, remote = neighbor
    return f"{name} ({remote})" if remote else name


def address_events(
    known: Mapping[tuple[str, str], str],
    macs: Sequence[MacEntry],
    title: Callable[[str], str],
) -> tuple[list[Event], dict[tuple[str, str], str]]:
    """New and moved addresses, and the table to remember afterwards.

    ``known`` is each (address, VLAN) the switch has had, with the port it was last
    seen on; ``macs`` the table now. At most ``MAC_LINES_PER_READ`` lines are
    written one by one; any more are summed up in one.
    """
    events: list[Event] = []
    seen = dict(known)
    extra = 0
    for entry in macs:
        if entry.switch_own:
            continue
        key = (normalize_mac(entry.mac), entry.vlan)
        before = known.get(key)
        seen[key] = entry.port
        if before == entry.port:
            continue
        if len(events) >= MAC_LINES_PER_READ:
            extra += 1
            continue
        shown = format_mac(entry.mac)
        maker = f" ({entry.maker})" if entry.maker else ""
        vlan = f" in VLAN {entry.vlan}" if entry.vlan else ""
        href = (
            port_page(entry.port)
            if entry.port.startswith("Ethernet")
            else f"/neighbors?q={quote(shown)}"
        )
        if before is None:
            words = f"New device {shown}{maker} seen on {title(entry.port)}{vlan}."
        else:
            words = f"{shown}{maker} moved from {title(before)} to {title(entry.port)}{vlan}."
        events.append(Event(ADDRESS, words, href, entry.port))
    if extra:
        events.append(
            Event(ADDRESS, f"{extra} more addresses were new or on another port.", "/neighbors")
        )
    return events, seen


# ---- storing --------------------------------------------------------------------


def load_state(conn: sqlite3.Connection, switch_id: int) -> State | None:
    """What the last read found; None for a switch not read before."""
    row = conn.execute(
        "SELECT state FROM events_state WHERE switch_id = ?", (switch_id,)
    ).fetchone()
    if row is None:
        return None
    try:
        return State.from_json(row["state"])
    except (ValueError, TypeError, AttributeError):
        return None


def load_known_macs(conn: sqlite3.Connection, switch_id: int) -> dict[tuple[str, str], str]:
    rows = conn.execute("SELECT mac, vlan, port FROM known_macs WHERE switch_id = ?", (switch_id,))
    return {(row["mac"], row["vlan"]): row["port"] for row in rows}


def watch(
    conn: sqlite3.Connection,
    switch_id: int,
    reading: Reading,
    labels: Mapping[str, str],
    now: float,
) -> list[Event]:
    """Compare a read with the one before, store the lines it gives and remember it.
    Returns them. The first read of a switch stores nothing but what is there.

    A part the read could not give (the neighbor lists, the address table) keeps
    what was known of it, so a read that failed halfway is not a change.
    """

    def title(name: str) -> str:
        return port_title(name, reading.descriptions.get(name, ""), labels)

    old = load_state(conn, switch_id)
    state = reading.state
    if old is not None and state.neighbors is None:
        state = State(state.links, state.features, state.channels, old.neighbors, state.restart)
    events: list[Event] = []
    known: dict[tuple[str, str], str] = {}
    if old is not None:
        events = compare(old, state, title)
    if reading.macs is not None:
        known = load_known_macs(conn, switch_id)
        found, seen = address_events(known, reading.macs, title)
        # With no addresses known yet (the table could not be read the first time)
        # every address would be new: that read only records them.
        if old is not None and known:
            events += found
        _remember_macs(conn, switch_id, seen, now)
    conn.execute(
        "INSERT INTO events_state (switch_id, state, at) VALUES (?, ?, ?) "
        "ON CONFLICT(switch_id) DO UPDATE SET state = excluded.state, at = excluded.at",
        (switch_id, state.to_json(), now),
    )
    conn.executemany(
        "INSERT INTO switch_events (switch_id, at, kind, words, href, port) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        [(switch_id, now, e.kind, e.words, e.href, e.port) for e in events],
    )
    conn.commit()
    return events


def _remember_macs(
    conn: sqlite3.Connection,
    switch_id: int,
    after: Mapping[tuple[str, str], str],
    now: float,
) -> None:
    """Store the addresses and ports ``address_events`` gave back."""
    conn.executemany(
        "INSERT INTO known_macs (switch_id, mac, vlan, port, last_seen) VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT(switch_id, mac, vlan) DO UPDATE SET port = excluded.port, "
        "last_seen = excluded.last_seen",
        [(switch_id, mac, vlan, port, now) for (mac, vlan), port in after.items()],
    )


def purge(conn: sqlite3.Connection, now: float, keep_days: int = KEEP_DAYS) -> int:
    """Delete the lines, and the addresses not seen in that long, of every switch."""
    cutoff = now - keep_days * 86400
    removed = conn.execute("DELETE FROM switch_events WHERE at < ?", (cutoff,)).rowcount
    conn.execute("DELETE FROM known_macs WHERE last_seen < ?", (cutoff,))
    conn.commit()
    return removed


# ---- reading it back ------------------------------------------------------------


@dataclass(frozen=True)
class Recorded:
    """One stored line."""

    id: int
    at: float
    kind: str
    words: str
    href: str
    port: str

    @property
    def kind_label(self) -> str:
        return KINDS.get(self.kind, self.kind)


def list_events(
    conn: sqlite3.Connection,
    switch_id: int,
    *,
    kind: str = "",
    since: float = 0.0,
    search: str = "",
    limit: int = LIST_LIMIT,
) -> list[Recorded]:
    """A switch's lines newest first: of one ``kind`` when given, no older than
    ``since``, and containing ``search`` (any case) in the words."""
    sql = (
        "SELECT id, at, kind, words, href, port FROM switch_events WHERE switch_id = ? AND at >= ?"
    )
    params: list[object] = [switch_id, since]
    if kind:
        sql += " AND kind = ?"
        params.append(kind)
    if search:
        sql += " AND words LIKE ? ESCAPE '\\'"
        params.append(
            "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        )
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    return [
        Recorded(r["id"], r["at"], r["kind"], r["words"], r["href"], r["port"])
        for r in conn.execute(sql, params).fetchall()
    ]


def last_visit(conn: sqlite3.Connection, user_id: int | None, switch_id: int) -> float:
    """When this account last opened the Changes page for the switch; 0 when never."""
    if user_id is None:
        return 0.0
    row = conn.execute(
        "SELECT seen_at FROM events_seen WHERE user_id = ? AND switch_id = ?", (user_id, switch_id)
    ).fetchone()
    return float(row["seen_at"]) if row else 0.0


def mark_visited(conn: sqlite3.Connection, user_id: int, switch_id: int, now: float) -> None:
    conn.execute(
        "INSERT INTO events_seen (user_id, switch_id, seen_at) VALUES (?, ?, ?) "
        "ON CONFLICT(user_id, switch_id) DO UPDATE SET seen_at = excluded.seen_at",
        (user_id, switch_id, now),
    )
    conn.commit()


def count_since(conn: sqlite3.Connection, switch_id: int, since: float) -> int:
    """How many lines are newer than ``since``."""
    row = conn.execute(
        "SELECT COUNT(*) FROM switch_events WHERE switch_id = ? AND at > ?", (switch_id, since)
    ).fetchone()
    return int(row[0])


def dashboard_changes(
    conn: sqlite3.Connection, user_id: int | None, switch_id: int, limit: int = 5
) -> tuple[list[Recorded], int]:
    """The Dashboard's list: the newest ``limit`` lines of the last seven days, and
    how many lines are new since this account opened the Changes page (0 when it
    never has: nothing is "since" a visit that did not happen)."""
    now_back = time.time() - 7 * 86400
    recent = list_events(conn, switch_id, since=now_back, limit=limit)
    visited = last_visit(conn, user_id, switch_id)
    return recent, (count_since(conn, switch_id, visited) if visited else 0)
