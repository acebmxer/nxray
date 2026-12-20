"""The Dashboard's traffic cards: In and Out of the busiest ports and port-channels.

One card per port or port-channel, drawn like a network interface card in
TrueNAS: the name and the newest In and Out on the left, and beside them the
last 40 minutes with In as a filled area above the zero line and Out below it.

The newest part of each card is the port reading's trail in the live cache
(``app/live.py``: In and Out measured from the byte counters at each refresh,
every few seconds). The part before the trail begins (NXray was just started,
or nobody had a page open) is the stored samples, one a minute
(``app/history.py``), so a card shows the whole window as soon as the page
opens. A port-channel's card adds up its member ports, which then get no card
of their own. Nothing here reads the switch.

Each live point is the average of the minute up to it (``minute_average``),
the same as a stored sample: the switch renews its byte counters only about
every 2 seconds, so a single reading taken every 2 seconds holds none, one or
two of those renewals and swings between nothing and double the real rate.
Averaged over a minute, the live part runs on from the stored part with no
jump, and still moves at every refresh. Live readings only come while a
Dashboard page is open and refreshing, so every stretch they do not cover,
and the time since the last one, is drawn from the stored samples
(``with_stored_minutes``) rather than left blank.

Each card is drawn on its own scale. Every card is the same size, three to a
row (``card_places``).
"""

from __future__ import annotations

import bisect
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from markupsafe import Markup

from app.charts import Point, in_out_chart
from app.history import LIVE_SPAN, PORT_IN, PORT_OUT, fill_gaps, rate_text, read_series
from app.live import PortFigures
from app.neighbors import PortChannel
from app.ports import port_sort_key

# The most cards the Dashboard shows, the busiest first.
MAX_CARDS = 8
# The stored samples are a minute apart; a card breaks its areas where two
# points are further apart than a few of these.
STORED_BUCKET = 60
# Each live point is the average of this many seconds up to it: as long as a
# stored sample, so the two parts of a card match.
AVERAGE_SECONDS = 60

# One stretch of time and the rate over it: (begins, ends, bits per second).
Piece = tuple[float, float, float]


@dataclass(frozen=True)
class TrafficCard:
    """One port's or port-channel's card."""

    name: str  # "Ethernet1/5" or "port-channel41"
    note: str  # the port's label or description, or a port-channel's member ports
    up: bool | None  # the link, from the newest reading; None before there is one
    now_in: str
    now_out: str
    svg: Markup
    # The link's speed ("25 Gb/s"), "" when the switch did not give it.
    speed: str = ""
    # Where the card sits in the grid: "" for a third of a row, "half" for half
    # of the last row (two cards left over), "full" for the whole last row (one
    # card left over).
    place: str = ""

    @property
    def is_channel(self) -> bool:
        return self.name.startswith("port-channel")


def _short(port: str) -> str:
    return port.replace("Ethernet", "Eth", 1)


def card_items(ports: Sequence[str], channels: Sequence[PortChannel]) -> dict[str, tuple[str, ...]]:
    """Each card's name and the ports it adds up: a port-channel stands for its
    member ports, every other port for itself."""
    items: dict[str, tuple[str, ...]] = {}
    bundled: set[str] = set()
    for channel in channels:
        if channel.members:
            items[channel.name] = channel.members
            bundled.update(channel.members)
    for port in ports:
        if port not in bundled:
            items[port] = (port,)
    return items


def _live_pieces(
    trail: Sequence[tuple[float, Any]], members: tuple[str, ...], start: float
) -> tuple[list[Piece], list[Piece]]:
    """In and Out of ``members`` added up, per reading of the trail that has rates
    measured from the byte counters for at least one of them that is up, each
    over the time since the reading before it (what it was measured over).
    Readings that end before ``start`` less ``AVERAGE_SECONDS`` are left out."""
    ins, outs = [], []
    previous: float | None = None
    for moment, figures in trail:
        begins, previous = previous, moment
        if begins is None or moment < start - AVERAGE_SECONDS or not isinstance(figures, dict):
            continue
        measured: list[PortFigures] = [
            port
            for name in members
            if (port := figures.get(name)) is not None
            and port.up
            and port.in_measured is not None
            and port.out_measured is not None
        ]
        if measured:
            ins.append((begins, moment, float(sum(port.in_measured or 0 for port in measured))))
            outs.append((begins, moment, float(sum(port.out_measured or 0 for port in measured))))
    return ins, outs


def minute_average(
    stored: Sequence[Point],
    live: Sequence[Piece],
    *,
    start: float,
    span: float = AVERAGE_SECONDS,
    bucket: float = STORED_BUCKET,
) -> list[Point]:
    """A point at the end of each live reading from ``start`` on: the average
    rate of the ``span`` seconds up to it, each reading weighted by how long it
    covers. Where the live readings do not reach back that far, the stored
    samples before the first of them fill in (each covering the minute around
    its point), so the first live points carry on from the stored part. Time
    that nothing covers (a gap in the readings) is left out of the average."""
    if not live:
        return []
    first = live[0][0]
    pieces: list[Piece] = [
        (moment - bucket / 2, min(moment + bucket / 2, first), value)
        for moment, value in stored
        if moment - bucket / 2 < first
    ]
    pieces = [piece for piece in pieces if piece[1] > piece[0]] + list(live)
    begins = [piece[0] for piece in pieces]
    area, covered = [0.0], [0.0]
    for piece_begins, piece_ends, value in pieces:
        area.append(area[-1] + value * (piece_ends - piece_begins))
        covered.append(covered[-1] + (piece_ends - piece_begins))

    def up_to(moment: float) -> tuple[float, float]:
        """The rate times time, and the time covered, of every piece before ``moment``."""
        index = bisect.bisect_right(begins, moment) - 1
        if index < 0:
            return 0.0, 0.0
        piece_begins, piece_ends, value = pieces[index]
        inside = max(0.0, min(moment, piece_ends) - piece_begins)
        return area[index] + value * inside, covered[index] + inside

    points = []
    for _, moment, _ in live:
        if moment < start:
            continue
        area_end, covered_end = up_to(moment)
        area_begin, covered_begin = up_to(moment - span)
        if covered_end - covered_begin > 0:
            points.append((moment, (area_end - area_begin) / (covered_end - covered_begin)))
    return points


def with_stored_minutes(stored: Sequence[Point], live: Sequence[Point]) -> list[Point]:
    """``live`` with the stored minutes in every stretch it does not cover: all
    of them before the first live point, and after that those with no live
    point within half a minute, so a card has no hole where no Dashboard page was
    refreshing (a hidden tab takes no readings) and runs on to the present
    after the last reading (#196)."""
    if not live:
        return list(stored)
    first = live[0][0]
    before = [point for point in stored if point[0] < first]
    after = [point for point in stored if point[0] >= first]
    return before + fill_gaps(after, live, STORED_BUCKET / 2)


def _stored_points(series: dict[str, list[Point]], members: tuple[str, ...]) -> list[Point]:
    """The stored minutes of ``members`` added up, minute by minute."""
    sums: dict[float, float] = {}
    for name in members:
        for moment, value in series.get(name, []):
            sums[moment] = sums.get(moment, 0.0) + value
    return sorted(sums.items())


def window_average(points: Sequence[Point]) -> float:
    """The average of a series over the time it covers: each point counts for
    as long as it lasts, so a stored minute weighs as much as the 30 live
    readings of a minute. Ranking by it keeps the cards in place from one
    refresh to the next."""
    if len(points) < 2:
        return points[0][1] if points else 0.0
    area = sum(
        (later[0] - earlier[0]) * (earlier[1] + later[1]) / 2
        for earlier, later in zip(points, points[1:], strict=False)
    )
    span = points[-1][0] - points[0][0]
    return area / span if span > 0 else points[-1][1]


def card_places(count: int) -> list[str]:
    """Where each of ``count`` cards sits in the grid, busiest first.

    Every card is the same size, three to a row. The cards of a last row that
    is not full share it equally, so the grid has no hole: two take half of it
    each, one takes all of it.
    """
    places = [""] * max(count, 0)
    left_over = len(places) % 3
    if left_over == 1:
        places[-1] = "full"
    elif left_over == 2:
        places[-2:] = ["half", "half"]
    return places


def _card_speed(
    members: tuple[str, ...], speeds: dict[str, int], newest: dict[str, PortFigures] | None
) -> int:
    """A card's link speed in bits per second: its port's, or a port-channel's
    member ports that are up added up (all of them while none is); 0 when the
    switch gave none."""
    up = [port for port in members if newest and port in newest and newest[port].up]
    return sum(speeds.get(port, 0) for port in (up or members))


def _link_up(
    name: str,
    members: tuple[str, ...],
    newest: dict[str, PortFigures] | None,
    channels: Sequence[PortChannel],
) -> bool | None:
    channel = next((c for c in channels if c.name == name), None)
    if channel is not None:
        return channel.up
    if newest is None or name not in newest:
        return None
    return any(newest[port].up for port in members if port in newest)


def traffic_cards(
    conn: sqlite3.Connection,
    switch_id: int,
    trail: Sequence[tuple[float, Any]],
    *,
    channels: Sequence[PortChannel],
    notes: dict[str, str],
    now: float,
    speeds: dict[str, int] | None = None,
) -> list[TrafficCard]:
    """A card for each of the busiest ports and port-channels over the last 40
    minutes, busiest first (In and Out added up, ``window_average``).

    ``trail`` is the port reading's trail (``{port: PortFigures}`` per reading),
    ``channels`` the switch's port-channels (empty when unknown: each member
    port then has its own card), ``notes`` each port's label or description,
    ``speeds`` each port's link speed in bits per second. Each card is drawn on
    its own scale. A port or port-channel with no point in the window (down all
    along) gets no card.
    """
    speeds = speeds or {}
    start = now - LIVE_SPAN
    stored_in = read_series(conn, switch_id, PORT_IN, start=start, end=now, bucket=STORED_BUCKET)
    stored_out = read_series(conn, switch_id, PORT_OUT, start=start, end=now, bucket=STORED_BUCKET)
    newest = next((figures for _, figures in reversed(trail) if isinstance(figures, dict)), None)
    names = set(stored_in) | set(stored_out) | set(newest or {})
    items = card_items(sorted(names, key=port_sort_key), channels)

    drawn: list[tuple[float, str, list[Point], list[Point]]] = []
    for name, members in items.items():
        live_in, live_out = _live_pieces(trail, members, start)
        older_in = _stored_points(stored_in, members)
        older_out = _stored_points(stored_out, members)
        ins = with_stored_minutes(older_in, minute_average(older_in, live_in, start=start))
        outs = with_stored_minutes(older_out, minute_average(older_out, live_out, start=start))
        if not ins and not outs:
            continue
        drawn.append((window_average(ins) + window_average(outs), name, ins, outs))
    # Busiest first; equal ones in port order, so the cards do not swap places.
    channel_numbers = {c.name: i for i, c in enumerate(channels)}
    drawn.sort(key=lambda d: (-d[0], channel_numbers.get(d[1], 1_000), port_sort_key(d[1])))
    chosen = drawn[:MAX_CARDS]

    cards = []
    for place, (_average, name, ins, outs) in zip(card_places(len(chosen)), chosen, strict=True):
        members = items[name]
        speed = _card_speed(members, speeds, newest)
        note = (
            ", ".join(_short(port) for port in members)
            if name in channel_numbers
            else notes.get(name, "")
        )
        cards.append(
            TrafficCard(
                name=name,
                note=note,
                up=_link_up(name, members, newest, channels),
                now_in=rate_text(ins[-1][1]) if ins else "unknown",
                now_out=rate_text(outs[-1][1]) if outs else "unknown",
                svg=in_out_chart(
                    ins,
                    outs,
                    start=start,
                    end=now,
                    bucket=STORED_BUCKET,
                    fmt=rate_text,
                    label=f"{name}: In above the line, Out below, over the last 40 minutes",
                    ticks=4,
                ),
                speed=rate_text(speed) if speed > 0 else "",
                place=place,
            )
        )
    return cards
