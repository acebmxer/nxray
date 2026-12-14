"""The Dashboard's health tiles: CPU, memory, power draw, the temperature that
matters most and the ports up, each with the last 10 minutes as a small trend line.

The figure on each tile is the dashboard reading just taken. The trend line is
the live cache's trails (``app/live.py``: the dashboard reading's figures and
the port reading, at each refresh) with the stored one-a-minute samples
(``app/history.py``) wherever the trails have no reading, the way the
Dashboard's CPU and memory chart fills its holes. A tile turns amber or red
when its figure needs a look, so the row stays calm while all is well. Nothing
here reads the switch.
"""

from __future__ import annotations

import sqlite3
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from markupsafe import Markup

from app.charts import Point, sparkline
from app.history import (
    CPU,
    MEMORY,
    MIN_BUCKET_SECONDS,
    PORT_IN,
    POWER,
    TEMPERATURE,
    TRAFFIC_IN,
    degrees_text,
    fill_gaps,
    percent_text,
    read_series,
    watts_text,
)
from app.live import TRAIL_CHART_SECONDS, PortFigures, trail_spacing
from app.live_history import health_points, temperature_points
from app.switch import Dashboard, TempSensor

Trail = Sequence[tuple[float, Any]]

# CPU or memory in use at or above these turns its tile amber, then red: the
# same marks as the meters in the CPU and memory card.
PERCENT_WARN = 70
PERCENT_CRIT = 90
# The top of the scale of a trend line whose figure has a fixed range
# (``charts.sparkline``); the others reach a round value above their highest.
_SCALE_TOP = {"cpu": 100.0, "memory": 100.0}
# Worst first: the sensor a tile shows is the first in this order, then the hottest.
_LEVEL_ORDER = {"crit": 0, "warn": 1, "ok": 2, "unknown": 3}
WINDOW_MINUTES = TRAIL_CHART_SECONDS // 60


@dataclass(frozen=True)
class HealthTile:
    """One tile of the row at the top of the Dashboard."""

    key: str  # "cpu", "memory", "power", "temperature" or "ports"
    label: str
    value: str  # the figure now, written out ("10.3%", "126 W"), or "unknown"
    detail: str  # one short line under the figure
    level: str  # "ok", "warn", "crit" or "unknown" (the switch gave no figure)
    svg: Markup | None  # the trend line; None when there is nothing to draw
    summary: str  # the window's lowest and highest, shown on hover; "" without a line


def percent_level(value: float | None) -> str:
    """How a CPU or memory figure in percent reads: ok, warn or crit."""
    if value is None:
        return "unknown"
    if value >= PERCENT_CRIT:
        return "crit"
    if value >= PERCENT_WARN:
        return "warn"
    return "ok"


def shown_sensor(sensors: Sequence[TempSensor]) -> TempSensor | None:
    """The sensor the temperature tile shows: one at or above a limit when there
    is one (the major limit first), otherwise the hottest. None without a reading."""
    read = [sensor for sensor in sensors if sensor.current_c is not None]
    if not read:
        return None
    return min(read, key=lambda s: (_LEVEL_ORDER.get(s.level, 3), -(s.current_c or 0)))


def _ports_up_points(trail: Trail) -> list[Point]:
    """How many ports were up at each reading of the port trail."""
    return [
        (moment, float(sum(1 for port in figures.values() if port.up)))
        for moment, figures in trail
        if isinstance(figures, dict)
        and all(isinstance(port, PortFigures) for port in figures.values())
    ]


def _stored_ports_up(port_in: dict[str, list[Point]], samples: Sequence[Point]) -> list[Point]:
    """How many ports were up in each stored minute: a port's In is stored only
    while it is up (``history.build_rows``), so its rows are counted. Every
    sample stores the traffic through all ports, so a minute in ``samples``
    with no port's In had none up."""
    counts = Counter(moment for points in port_in.values() for moment, _ in points)
    minutes = {moment for moment, _ in samples} | set(counts)
    return sorted((moment, float(counts.get(moment, 0))) for moment in minutes)


def _count_text(value: float) -> str:
    return str(round(value))


def health_tiles(
    conn: sqlite3.Connection,
    switch_id: int,
    data: Dashboard,
    health: Trail,
    ports: Trail,
    *,
    now: float,
    floor: int,
) -> list[HealthTile]:
    """The five tiles for the reading ``data``, with trend lines from the
    ``health`` trail (``HealthFigures``), the ``ports`` trail (``PortFigures``
    by port) and the stored samples of the last ``TRAIL_CHART_SECONDS``."""
    start = now - TRAIL_CHART_SECONDS
    health = [item for item in health if start <= item[0] <= now]
    ports = [item for item in ports if start <= item[0] <= now]

    def stored(metric: str) -> dict[str, list[Point]]:
        return read_series(conn, switch_id, metric, start=start, end=now, bucket=MIN_BUCKET_SECONDS)

    def tile(
        key: str,
        label: str,
        value: float | None,
        fmt: Callable[[float], str],
        detail: str,
        level: str,
        older: Sequence[Point],
        newer: Sequence[Point],
        trail: Trail,
    ) -> HealthTile:
        # A stored sample stands for its whole minute: it fills a hole only
        # where no reading falls within half a minute of it.
        points = fill_gaps(older, newer, MIN_BUCKET_SECONDS / 2)
        if value is not None and (not points or points[-1][0] < now - 1):
            points.append((now, float(value)))
        bucket = trail_spacing(trail, floor)
        if older:
            bucket = max(bucket, MIN_BUCKET_SECONDS)
        svg = sparkline(
            points,
            start=start,
            end=now,
            bucket=bucket,
            fmt=fmt,
            top=_SCALE_TOP.get(key),
            colour=f"spark-{level}",
            label=f"{label}, last {WINDOW_MINUTES} minutes",
        )
        summary = ""
        if points:
            values = [point[1] for point in points]
            summary = (
                f"Last {WINDOW_MINUTES} minutes: lowest {fmt(min(values))}, "
                f"highest {fmt(max(values))}"
            )
        shown = fmt(value) if value is not None else "unknown"
        return HealthTile(key, label, shown, detail, level, svg, summary)

    resources = data.resources
    environment = data.environment
    tiles = [
        tile(
            "cpu",
            "CPU",
            resources.cpu_used_percent,
            percent_text,
            f"Load {resources.load_1min} (1 min)" if resources.load_1min else "In use",
            percent_level(resources.cpu_used_percent),
            stored(CPU).get("", []),
            health_points(health, lambda f: f.cpu),
            health,
        ),
        tile(
            "memory",
            "Memory",
            resources.memory_used_percent,
            percent_text,
            "In use",
            percent_level(resources.memory_used_percent),
            stored(MEMORY).get("", []),
            health_points(health, lambda f: f.memory),
            health,
        ),
    ]

    supplies = environment.power_supplies
    working = sum(1 for supply in supplies if supply.ok)
    # In combined mode a supply unplugged on purpose is no fault (#160).
    unplugged = sum(1 for supply in supplies if environment.unplugged_by_choice(supply))
    if not supplies:
        power_words, power_level = "No supplies reported", "unknown"
    else:
        power_words = f"{working} of {len(supplies)} supplies OK"
        if unplugged:
            power_words = f"{working} of {len(supplies)} supplies in use, combined mode"
        power_level = "crit" if environment.supplies_failing() else "ok"
    tiles.append(
        tile(
            "power",
            "Power draw",
            environment.total_draw_w,
            watts_text,
            power_words,
            power_level,
            stored(POWER).get("", []),
            health_points(health, lambda f: f.power),
            health,
        )
    )

    sensor = shown_sensor(environment.temperatures)
    if sensor is None:
        tiles.append(
            tile(
                "temperature",
                "Temperature",
                None,
                degrees_text,
                "No sensors reported",
                "unknown",
                [],
                [],
                health,
            )
        )
    else:
        if sensor.level == "crit":
            where = f"{sensor.name}, at or above its major limit of {sensor.major_c}°C"
        elif sensor.level == "warn":
            where = f"{sensor.name}, at or above its minor limit of {sensor.minor_c}°C"
        else:
            where = f"{sensor.name}, the hottest sensor"
        tiles.append(
            tile(
                "temperature",
                "Temperature",
                sensor.current_c,
                degrees_text,
                where,
                sensor.level,
                stored(TEMPERATURE).get(sensor.name, []),
                temperature_points(health).get(sensor.name, []),
                health,
            )
        )

    summary = data.ports
    older = _stored_ports_up(stored(PORT_IN), stored(TRAFFIC_IN).get("", []))
    newer = _ports_up_points(ports)
    most = max((value for _, value in [*older, *newer]), default=0.0)
    if not summary.total:
        level, detail = "unknown", "No Ethernet ports reported"
    elif most > summary.up:
        level = "warn"
        detail = f"of {summary.total}, down from {round(most)} in the last {WINDOW_MINUTES} minutes"
    else:
        level, detail = "ok", f"of {summary.total} Ethernet ports"
    tiles.append(
        tile("ports", "Ports up", summary.up, _count_text, detail, level, older, newer, ports)
    )
    return tiles
