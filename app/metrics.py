"""The figures NXray hands to other programs: the latest sample of each switch, as
Prometheus text (``/metrics``) and as JSON (``/api/v1``).

Nothing here asks a switch for anything. The sampler (``app/history.py``) keeps the
reading it took of each switch in a ``SnapshotStore``, in memory, and a request is
answered from that and from the database (the open alerts), so a scrape every few seconds
costs the switch nothing. A switch whose last sample is older than a few intervals
(it did not answer) gives no figures, rather than old ones that look current;
``nxray_switch_last_sample_timestamp_seconds`` says when the last good one was.
"""

from __future__ import annotations

import sqlite3
import threading
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.alerts import list_open, switch_label
from app.config import Settings
from app.ports import Port
from app.switch import Environment, Resources
from app.switch_connection import list_connections

# The figures are not offered once the newest sample is older than this many sample
# intervals, and never within the first three minutes.
STALE_INTERVALS = 3
STALE_MINIMUM_SECONDS = 180

PROMETHEUS_TYPE = "text/plain; version=0.0.4; charset=utf-8"


@dataclass(frozen=True)
class Snapshot:
    """What one sample read of a switch."""

    taken_at: float
    environment: Environment
    resources: Resources
    ports: tuple[Port, ...]


class SnapshotStore:
    """The newest ``Snapshot`` of each switch, written by the sampler's thread and read by
    requests."""

    def __init__(self) -> None:
        self._items: dict[int, Snapshot] = {}
        self._lock = threading.Lock()

    def put(self, switch_id: int, snapshot: Snapshot) -> None:
        with self._lock:
            self._items[switch_id] = snapshot

    def get(self, switch_id: int, now: float, max_age: float) -> Snapshot | None:
        """The switch's newest snapshot, None when there is none or it is older than ``max_age``."""
        with self._lock:
            found = self._items.get(switch_id)
        return found if found is not None and now - found.taken_at <= max_age else None

    def forget_except(self, switch_ids: Iterable[int]) -> None:
        """Drop the snapshots of switches NXray no longer has."""
        keep = set(switch_ids)
        with self._lock:
            for gone in set(self._items) - keep:
                del self._items[gone]


@dataclass(frozen=True)
class SwitchFigures:
    """One switch's figures: its newest snapshot (None when there is no recent one) and
    how many problems are open on it."""

    switch_id: int
    name: str
    host: str
    snapshot: Snapshot | None
    alerts_open: int


def snapshot_max_age(settings: Settings) -> float:
    """How old a snapshot may be before it is no longer offered."""
    return max(STALE_MINIMUM_SECONDS, STALE_INTERVALS * settings.history_interval)


def collect(
    conn: sqlite3.Connection, store: SnapshotStore, settings: Settings, now: float
) -> list[SwitchFigures]:
    """The figures of every switch, in the order they were added."""
    open_by_switch = Counter(problem.switch_id for problem in list_open(conn))
    max_age = snapshot_max_age(settings)
    return [
        SwitchFigures(
            switch.id,
            switch_label(switch),
            switch.host,
            store.get(switch.id, now, max_age),
            open_by_switch[switch.id],
        )
        for switch in list_connections(conn)
    ]


# ---- Prometheus -----------------------------------------------------------------


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def _number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else repr(float(value))


class _Exposition:
    """The text format: each metric's HELP and TYPE lines once, then its series."""

    def __init__(self) -> None:
        self._order: list[str] = []
        self._meta: dict[str, tuple[str, str]] = {}
        self._series: dict[str, list[str]] = {}

    def add(
        self, name: str, kind: str, help_text: str, labels: Mapping[str, str], value: float
    ) -> None:
        if name not in self._meta:
            self._order.append(name)
            self._meta[name] = (kind, help_text)
            self._series[name] = []
        pairs = ",".join(f'{key}="{_escape(text)}"' for key, text in labels.items())
        self._series[name].append(
            f"{name}{{{pairs}}} {_number(value)}" if pairs else f"{name} {_number(value)}"
        )

    def text(self) -> str:
        lines: list[str] = []
        for name in self._order:
            kind, help_text = self._meta[name]
            lines += [f"# HELP {name} {help_text}", f"# TYPE {name} {kind}", *self._series[name]]
        return "\n".join(lines) + "\n"


def render_prometheus(version: str, figures: Sequence[SwitchFigures]) -> str:
    """The figures in the Prometheus text format."""
    out = _Exposition()
    out.add("nxray_info", "gauge", "The NXray version.", {"version": version}, 1)
    for item in figures:
        switch = {"switch": item.name}
        out.add(
            "nxray_alerts_open",
            "gauge",
            "Problems open now on the switch (the Alerts page).",
            switch,
            item.alerts_open,
        )
        if item.snapshot is None:
            continue
        snap = item.snapshot
        out.add(
            "nxray_switch_last_sample_timestamp_seconds",
            "gauge",
            "When NXray last read the switch, in Unix time.",
            switch,
            snap.taken_at,
        )
        for name, help_text, value in (
            ("nxray_cpu_used_percent", "CPU in use.", snap.resources.cpu_used_percent),
            ("nxray_memory_used_percent", "Memory in use.", snap.resources.memory_used_percent),
            (
                "nxray_power_draw_watts",
                "Power drawn from the mains by every supply together.",
                snap.environment.total_draw_w,
            ),
            (
                "nxray_fan_speed_percent",
                "Fan speed.",
                snap.environment.fan_speed_percent,
            ),
        ):
            if value is not None:
                out.add(name, "gauge", help_text, switch, value)
        for sensor in snap.environment.temperatures:
            if sensor.current_c is not None:
                out.add(
                    "nxray_temperature_celsius",
                    "gauge",
                    "A temperature sensor's reading.",
                    {**switch, "sensor": sensor.name},
                    sensor.current_c,
                )
        for port in snap.ports:
            labels = {**switch, "port": port.name}
            out.add("nxray_port_up", "gauge", "1 when the link is up.", labels, int(port.up))
            out.add(
                "nxray_port_admin_up",
                "gauge",
                "1 when the port is turned on (not shut down).",
                labels,
                int(port.admin_up),
            )
            out.add(
                "nxray_port_receive_bytes_total",
                "counter",
                "Bytes received, as the switch counts them.",
                labels,
                port.in_bytes,
            )
            out.add(
                "nxray_port_transmit_bytes_total",
                "counter",
                "Bytes sent, as the switch counts them.",
                labels,
                port.out_bytes,
            )
            out.add(
                "nxray_port_errors_total",
                "counter",
                "Input and output errors and discards.",
                labels,
                port.errors,
            )
            out.add(
                "nxray_port_link_resets_total",
                "counter",
                "Times the link went down or came up.",
                labels,
                port.link_resets,
            )
    return out.text()


# ---- JSON -----------------------------------------------------------------------


def switches_json(figures: Sequence[SwitchFigures]) -> list[dict[str, Any]]:
    """Each switch's system figures as plain values; null where there is no recent sample."""
    found = []
    for item in figures:
        snap = item.snapshot
        found.append(
            {
                "id": item.switch_id,
                "name": item.name,
                "host": item.host,
                "sampled_at": snap.taken_at if snap else None,
                "cpu_used_percent": snap.resources.cpu_used_percent if snap else None,
                "memory_used_percent": snap.resources.memory_used_percent if snap else None,
                "power_draw_watts": snap.environment.total_draw_w if snap else None,
                "fan_speed_percent": snap.environment.fan_speed_percent if snap else None,
                "temperatures": [
                    {"sensor": sensor.name, "celsius": sensor.current_c}
                    for sensor in (snap.environment.temperatures if snap else [])
                    if sensor.current_c is not None
                ],
                "alerts_open": item.alerts_open,
            }
        )
    return found


def ports_json(snapshot: Snapshot | None) -> dict[str, Any]:
    """A switch's ports as plain values; no ports and a null time without a recent sample."""
    return {
        "sampled_at": snapshot.taken_at if snapshot else None,
        "ports": [
            {
                "name": port.name,
                "description": port.description,
                "up": port.up,
                "admin_up": port.admin_up,
                "speed": port.speed,
                "vlan": port.vlan,
                "mode": port.mode,
                "in_bytes": port.in_bytes,
                "out_bytes": port.out_bytes,
                "in_bits_per_second": port.in_bits_per_second,
                "out_bits_per_second": port.out_bits_per_second,
                "errors": port.errors,
                "link_resets": port.link_resets,
            }
            for port in (snapshot.ports if snapshot else ())
        ],
    }


def alerts_json(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """The problems open now, on every switch, oldest first."""
    names = {switch.id: switch_label(switch) for switch in list_connections(conn)}
    return [
        {
            "switch_id": problem.switch_id,
            "switch": names.get(problem.switch_id, ""),
            "key": problem.key,
            "since": problem.since,
            "message": problem.message,
        }
        for problem in list_open(conn)
    ]
