"""History: sampling the switches once a minute, and drawing what was recorded.

A background thread asks each switch NXray has, one after the other, for
temperatures, power, fans, CPU, memory and every port's traffic, errors and
link resets, and stores the numbers in the ``history`` table under the switch's id, with
each VLAN's traffic estimated from its access ports (``app/traffic.py``). Rows
older than ``KEEP_DAYS`` are deleted. The pages read only that table;
opening them costs the switch nothing.

The four show commands per sample are the ones the dashboard and the Ports
page already run when they open. Each sample is also what alerts are checked
against (``app/alerts.py``).

After each sample the switch's tables are read once more and compared with the
read before, to find what changed on it (``app/switch_events.py``).
"""

from __future__ import annotations

import bisect
import logging
import math
import sqlite3
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import httpx

from app.alerts import AlertMonitor, dispatch, switch_label
from app.charts import SERIES_COLOURS, Line, Point, line_chart
from app.config import Settings
from app.config_auto import check_running, scheduled_backup
from app.config_tools import load_running
from app.db import open_db
from app.metrics import Snapshot, SnapshotStore
from app.nxapi import NxapiClient, NxapiError, SwitchTarget
from app.port_labels import get_labels
from app.ports import Port, human_rate, parse_ports
from app.sflow_ports import load_port_vlans
from app.switch import Environment, Resources, parse_environment, parse_resources
from app.switch_connection import (
    DecryptionError,
    SwitchConnection,
    get_connection,
    list_connections,
    load_target,
)
from app.switch_events import purge as purge_events
from app.switch_events import read_events, watch
from app.switch_health import (
    admin_accounts,
    load_reading,
    refresh_due,
    run_checks,
    store_summary,
    summarize,
)
from app.switch_setup import KEY_CHANGED_MESSAGE, read_switch
from app.traffic import vlan_traffic
from app.users import list_users

log = logging.getLogger("nxray.history")

KEEP_DAYS = 30
HISTORY_COMMANDS = (
    "show environment",
    "show system resources",
    "show interface",
    # Each access port's VLAN, for the VLAN traffic estimate.
    "show interface status",
)

# What is stored. A row is (metric, item, value); item names the sensor or
# port and is empty for whole-switch numbers.
TEMPERATURE = "temperature"  # item: sensor name, degrees C
CPU = "cpu"  # percent
MEMORY = "memory"  # percent
POWER = "power"  # watts drawn in total
FAN = "fan"  # fan speed, percent
TRAFFIC_IN = "traffic_in"  # bits per second, all ports together
TRAFFIC_OUT = "traffic_out"
PORT_IN = "port_in"  # item: port name, bits per second; only while the port is up
PORT_OUT = "port_out"
PORT_ERRORS = "port_errors"  # item: port name, errors since the previous sample; only when above 0
# item: port name, link resets (the link went down or came up) since the
# previous sample; only when above 0.
PORT_RESETS = "port_resets"
# item: VLAN number, bits per second; its access ports that are up added up
# (app/traffic.py), only for VLANs that have one. An estimate: trunks are left out.
VLAN_IN = "vlan_in"
VLAN_OUT = "vlan_out"

Row = tuple[str, str, float]

# Where ``build_rows`` keeps a port's link-reset total, next to its error total
# kept under its bare name; no port name starts with it.
RESETS_KEY = "resets:"

# Chart ranges, by the name used in ?range=.
RANGES = {"1h": 3600, "6h": 6 * 3600, "24h": 86400, "7d": 7 * 86400, "30d": 30 * 86400}
RANGE_LABELS = {
    "1h": "1 hour",
    "6h": "6 hours",
    "24h": "24 hours",
    "7d": "7 days",
    "30d": "30 days",
}
DEFAULT_RANGE = "24h"
# The Live window of the Traffic and History pages: the last 40 minutes, drawn
# from what NXray keeps in memory (app/live.py, app/sflow.py) and, for the part
# before NXray had it, from the stored samples. It is not a stored range, so it
# is not in RANGES: the port page and the other users of RANGES never offer it.
LIVE = "live"
LIVE_SPAN = 2400
PAGE_RANGE_LABELS = {LIVE: "Live, 40 minutes", **RANGE_LABELS}
# One chart point is never narrower than a sample, and a chart never has more
# than this many, so 30 days of rows are averaged into buckets.
MIN_BUCKET_SECONDS = 60
MAX_POINTS = 500
_PURGE_EVERY_SECONDS = 3600


def _read(client: NxapiClient) -> tuple[Environment, Resources, list[Port]]:
    environment, resources, interfaces, statuses = client.show(*HISTORY_COMMANDS)
    return (
        parse_environment(environment),
        parse_resources(resources),
        parse_ports(interfaces, statuses, {}),
    )


def build_rows(
    environment: Environment,
    resources: Resources,
    ports: Sequence[Port],
    previous_totals: dict[str, int],
) -> tuple[list[Row], dict[str, int]]:
    """The rows one sample stores, and each port's totals for the next sample:
    its errors under its name, its link resets under ``RESETS_KEY`` + its name.

    A port's errors and link resets are stored as the increase since the
    previous sample, and only when there was one. With no earlier total (the
    first sample after NXray starts) or a total that went down (the counters
    were cleared) there is nothing honest to store.
    """
    rows: list[Row] = []
    for sensor in environment.temperatures:
        if sensor.current_c is not None:
            rows.append((TEMPERATURE, sensor.name, float(sensor.current_c)))
    if resources.cpu_used_percent is not None:
        rows.append((CPU, "", resources.cpu_used_percent))
    if resources.memory_used_percent is not None:
        rows.append((MEMORY, "", resources.memory_used_percent))
    if environment.total_draw_w is not None:
        rows.append((POWER, "", float(environment.total_draw_w)))
    if environment.fan_speed_percent is not None:
        rows.append((FAN, "", float(environment.fan_speed_percent)))
    rows.append((TRAFFIC_IN, "", float(sum(port.in_bits_per_second for port in ports))))
    rows.append((TRAFFIC_OUT, "", float(sum(port.out_bits_per_second for port in ports))))

    totals = {port.name: port.errors for port in ports}
    totals.update({RESETS_KEY + port.name: port.link_resets for port in ports})
    for port in ports:
        if port.up:
            rows.append((PORT_IN, port.name, float(port.in_bits_per_second)))
            rows.append((PORT_OUT, port.name, float(port.out_bits_per_second)))
        for metric, key, now in (
            (PORT_ERRORS, port.name, port.errors),
            (PORT_RESETS, RESETS_KEY + port.name, port.link_resets),
        ):
            before = previous_totals.get(key)
            if before is not None and now > before:
                rows.append((metric, port.name, float(now - before)))
    for vlan in vlan_traffic(ports).values():
        rows.append((VLAN_IN, str(vlan.vlan), float(vlan.in_bits)))
        rows.append((VLAN_OUT, str(vlan.vlan), float(vlan.out_bits)))
    return rows, totals


def record(conn: sqlite3.Connection, switch_id: int, moment: float, rows: Sequence[Row]) -> None:
    """Store one sample's rows for a switch."""
    conn.executemany(
        "INSERT INTO history (switch_id, ts, metric, item, value) VALUES (?, ?, ?, ?, ?)",
        [(switch_id, moment, metric, item, value) for metric, item, value in rows],
    )
    conn.commit()


def purge(conn: sqlite3.Connection, now: float, keep_days: int = KEEP_DAYS) -> int:
    """Delete every switch's rows older than ``keep_days``. Returns how many went."""
    cursor = conn.execute("DELETE FROM history WHERE ts < ?", (now - keep_days * 86400,))
    conn.commit()
    purge_events(conn, now)
    return cursor.rowcount


def last_sample_time(conn: sqlite3.Connection, switch_id: int) -> float | None:
    """When the newest row of a switch was stored, or None when nothing has been."""
    row = conn.execute("SELECT MAX(ts) FROM history WHERE switch_id = ?", (switch_id,)).fetchone()
    return row[0]


class RereadQueue:
    """Switches to read now, ahead of the regular sample (#189): a syslog line or a trap
    from the switch asks for one (``app/message_listener.py``); the sampler's thread takes
    them from here (``start_sampler``)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._asked: set[int] = set()
        self._event = threading.Event()

    def request(self, switch_id: int) -> None:
        with self._lock:
            self._asked.add(switch_id)
        self._event.set()

    def wait(self, timeout: float) -> set[int]:
        """The switches asked for, waiting up to ``timeout`` seconds for one; empty when
        none was."""
        if not self._event.wait(timeout):
            return set()
        with self._lock:
            asked, self._asked = self._asked, set()
            self._event.clear()
        return asked


class Sampler:
    """Takes samples of every switch. Remembers, per switch, each port's error
    and link-reset totals between them and what the alerts need
    (``AlertMonitor``)."""

    def __init__(
        self,
        settings: Settings,
        transport: Callable[[], httpx.BaseTransport | None] = lambda: None,
        alert_transport: Callable[[], httpx.BaseTransport | None] = lambda: None,
        *,
        background_alerts: bool = True,
        sflow_collector: Any = None,
        snapshots: SnapshotStore | None = None,
    ) -> None:
        self._settings = settings
        # Where each sample's reading is kept for /metrics and the API (app/metrics.py).
        self._snapshots = snapshots
        # The sFlow collector (app/sflow.py) to tell which VLAN each port's
        # untagged frames belong to; None leaves them out.
        self._sflow_collector = sflow_collector
        self._transport = transport
        self._alert_transport = alert_transport
        self._background_alerts = background_alerts
        # Per switch id.
        self._errors: dict[int, dict[str, int]] = {}
        self._monitors: dict[int, AlertMonitor] = {}
        # Each switch's previous reading of its ports (an ``app.live.PortReading``),
        # to store each port's traffic since then rather than the switch's average.
        self._port_readings: dict[int, Any] = {}
        # Why each switch's running configuration could not be read last time, to log it
        # when it starts and when it ends rather than every minute.
        self._config_problems: dict[int, str] = {}
        # The same for the read of what changed (app/switch_events.py).
        self._event_problems: dict[int, str] = {}

    def _measured_ports(self, switch_id: int, ports: list[Port], moment: float) -> list[Port]:
        """``ports`` with In and Out worked out from how far the byte counters
        moved since the previous sample, so every byte between two samples is
        counted. The switch's own figure (its average over the last 30 seconds
        only) is kept for the first sample after NXray starts, after a gap of
        more than two sample intervals, and for a port that was down or whose
        counters were cleared."""
        # Imported here: app.live imports this module.
        from app.live import MAX_RATE_WINDOW_SECONDS, measure_rates

        longest = max(MAX_RATE_WINDOW_SECONDS, 2 * self._settings.history_interval)
        reading = measure_rates(self._port_readings.get(switch_id), ports, moment, longest=longest)
        self._port_readings[switch_id] = reading
        return reading.live

    def _alert(
        self,
        connection: SwitchConnection,
        moment: float,
        *,
        failure: str = "",
        reading: tuple[Environment, Resources, list[Port]] | None = None,
        rows: Sequence[Row] = (),
        config_change: str | None = None,
        config_known: bool = True,
    ) -> None:
        """Check the alerts against this sample, and send what starts or ends.
        ``config_change`` is the change made outside NXray that the sample found (words),
        ``config_known`` False when the running configuration could not be read.
        A failure here is logged; it never costs the sample."""
        monitor = self._monitors.setdefault(connection.id, AlertMonitor(connection.id))
        try:
            with open_db(self._settings.db_path) as conn:
                if reading is None:
                    events = monitor.failed(conn, moment, failure)
                else:
                    new_errors = {
                        item: value for metric, item, value in rows if metric == PORT_ERRORS
                    }
                    events = monitor.checked(
                        conn,
                        moment,
                        reading,
                        new_errors,
                        get_labels(conn, connection.id),
                        config_change=config_change,
                        config_known=config_known,
                    )
            dispatch(
                self._settings,
                events,
                switch_label(connection),
                self._alert_transport(),
                background=self._background_alerts,
                now=moment,
            )
        except Exception:
            log.exception("checking alerts failed")

    def sample_switch(self, switch_id: int, now: float | None = None) -> str | None:
        """Read one switch and store one sample of it.

        None when it was stored, and also when there was nothing to do (no
        such switch, or NXray is leaving it alone while it applies a new
        role). Otherwise the reason it failed, in words.
        """
        moment = time.time() if now is None else now
        with open_db(self._settings.db_path) as conn:
            connection = get_connection(conn, switch_id)
            if connection is None or connection.paused_seconds(moment):
                return None
            try:
                target = load_target(conn, switch_id, self._settings.secret_key)
            except DecryptionError:
                target = None
        if target is None:
            self._alert(connection, moment, failure=KEY_CHANGED_MESSAGE)
            return KEY_CHANGED_MESSAGE
        # Outside the database block: the switch can take seconds to answer.
        status, data = read_switch(target, _read, self._transport())
        if data is None:
            self._alert(connection, moment, failure=status.message)
            return status.message
        environment, resources, ports = data
        measured = self._measured_ports(switch_id, ports, moment)
        rows, self._errors[switch_id] = build_rows(
            environment, resources, measured, self._errors.get(switch_id, {})
        )
        if self._snapshots is not None:
            self._snapshots.put(
                switch_id, Snapshot(moment, environment, resources, tuple(measured))
            )
        with open_db(self._settings.db_path) as conn:
            record(conn, switch_id, moment, rows)
        change, known = self._watch_config(connection, target, moment, ports)
        self._watch_events(connection, target, data[2], moment)
        self._alert(
            connection,
            moment,
            reading=data,
            rows=rows,
            config_change=change,
            config_known=known,
        )
        self._tell_sflow(switch_id, target)
        return None

    def _watch_config(
        self,
        connection: SwitchConnection,
        target: SwitchTarget,
        moment: float,
        ports: list[Port] | None = None,
    ) -> tuple[str | None, bool]:
        """Read the running configuration: compare it with the one NXray knew and take
        the scheduled backup when one is due (``app/config_auto.py``). (the change made
        outside NXray, in words, or None; whether the configuration could be read).
        A failure here is logged; it never costs the sample."""
        try:
            status, running = read_switch(target, load_running, self._transport())
            problem = "" if running is not None else status.message
            if problem != self._config_problems.get(connection.id, ""):
                if problem:
                    log.warning("cannot read the running configuration: %s", problem)
                else:
                    log.info("the running configuration can be read again")
                self._config_problems[connection.id] = problem
            if running is None:
                return None, False
            with open_db(self._settings.db_path) as conn:
                change = check_running(conn, connection.id, running, moment)
            number = scheduled_backup(
                self._settings.db_path,
                connection.id,
                connection.host,
                running,
                moment,
                target,
                self._transport(),
                checkpoints=connection.security_changes_enabled,
            )
            if number is not None:
                log.info("took scheduled backup %d of %s", number, connection.host)
            self._watch_health(connection, target, running, ports, moment)
            return (change.words if change else None), True
        except Exception:
            log.exception("watching the configuration failed")
            return None, False

    def _watch_health(
        self,
        connection: SwitchConnection,
        target: SwitchTarget,
        running: str,
        ports: list[Port] | None,
        moment: float,
    ) -> None:
        """Run the Health check (``app/switch_health.py``) when it is due and store its totals
        for the Dashboard. It reuses the configuration and ports this sample read and makes
        one more read of the switch at most every ``REFRESH_SECONDS``. A failure is logged;
        it never costs the sample."""
        try:
            with open_db(self._settings.db_path) as conn:
                if not refresh_due(conn, connection.id, moment):
                    return
                admins = admin_accounts(list_users(conn))
            status, reading = read_switch(
                target,
                lambda client: load_reading(client, admins, running, ports),
                self._transport(),
            )
            if reading is None:
                log.warning("cannot run the health check: %s", status.message)
                return
            summary = summarize(run_checks(reading), moment)
            with open_db(self._settings.db_path) as conn:
                store_summary(conn, connection.id, summary)
        except Exception:
            log.exception("running the health check failed")

    def _watch_events(
        self, connection: SwitchConnection, target: SwitchTarget, ports: list[Port], moment: float
    ) -> None:
        """Read what a person would not notice (the address table, neighbors,
        port-channels, features, the last restart) and store what differs from the
        read before (``app/switch_events.py``). ``ports`` is this sample's reading of
        the interfaces. A failure is logged when it starts and when it ends; it never
        costs the sample."""
        try:
            status, reading = read_switch(
                target, lambda client: read_events(client, ports), self._transport()
            )
            problem = "" if reading is not None else status.message
            if problem != self._event_problems.get(connection.id, ""):
                if problem:
                    log.warning("cannot read what changed on the switch: %s", problem)
                else:
                    log.info("what changed on the switch can be read again")
                self._event_problems[connection.id] = problem
            if reading is None:
                return
            with open_db(self._settings.db_path) as conn:
                found = watch(conn, connection.id, reading, get_labels(conn, connection.id), moment)
            if found:
                log.info("found %d change(s) on %s", len(found), connection.host)
        except Exception:
            log.exception("watching what changed on the switch failed")

    def _tell_sflow(self, switch_id: int, target: SwitchTarget) -> None:
        """Give the sFlow collector each port's untagged VLAN, read from the
        switch. Only while the collector listens; a failure is logged and never
        costs the sample."""
        collector = self._sflow_collector
        if collector is None or not collector.listening_port:
            return
        try:
            with NxapiClient(target, transport=self._transport()) as client:
                collector.set_port_vlans(switch_id, load_port_vlans(client))
        except NxapiError as exc:
            log.warning("sFlow: could not read the ports' VLANs: %s", exc)

    def sample_once(self, now: float | None = None) -> str | None:
        """Sample every switch, one after the other.

        None when every sample was stored or there was nothing to do;
        otherwise what failed, in words, each failure after the switch's name
        when NXray has several.
        """
        moment = time.time() if now is None else now
        with open_db(self._settings.db_path) as conn:
            connections = list_connections(conn)
        known = {connection.id for connection in connections}
        for gone in set(self._errors) - known:
            del self._errors[gone]
        if self._snapshots is not None:
            self._snapshots.forget_except(known)
        for gone in set(self._monitors) - known:
            del self._monitors[gone]
        for gone in set(self._config_problems) - known:
            del self._config_problems[gone]
        for gone in set(self._event_problems) - known:
            del self._event_problems[gone]
        failures = []
        for connection in connections:
            failed = self.sample_switch(connection.id, moment)
            if failed:
                failures.append((switch_label(connection), failed))
        if not failures:
            return None
        if len(connections) == 1:
            return failures[0][1]
        return "; ".join(f"{label}: {failed}" for label, failed in failures)


def _wait_for_next(
    stop: threading.Event, rereads: RereadQueue | None, sampler: Sampler, seconds: float
) -> None:
    """Wait ``seconds`` for the next sample, reading at once any switch ``rereads`` asks
    for meanwhile. Wakes within a second of ``stop``."""
    if rereads is None:
        stop.wait(max(0.0, seconds))
        return
    deadline = time.monotonic() + seconds
    while not stop.is_set():
        left = deadline - time.monotonic()
        if left <= 0:
            return
        for switch_id in sorted(rereads.wait(min(left, 1.0))):
            try:
                sampler.sample_switch(switch_id)
            except Exception:
                log.exception("reading switch %d on a message failed", switch_id)


def start_sampler(
    settings: Settings,
    transport: Callable[[], httpx.BaseTransport | None],
    alert_transport: Callable[[], httpx.BaseTransport | None] = lambda: None,
    sflow_collector: Any = None,
    snapshots: SnapshotStore | None = None,
    rereads: RereadQueue | None = None,
) -> threading.Event | None:
    """Sample on its own thread until the returned event is set, checking the
    alerts against each sample. A switch put in ``rereads`` is read at once, besides
    the regular sample.

    None when ``NXRAY_HISTORY_INTERVAL`` is 0 and history is off. A failure is
    logged when it starts and when it ends, not every minute.
    """
    interval = settings.history_interval
    if not interval:
        return None
    stop = threading.Event()
    sampler = Sampler(
        settings,
        transport,
        alert_transport,
        sflow_collector=sflow_collector,
        snapshots=snapshots,
    )

    def _loop() -> None:
        problem: str | None = None
        last_purge = 0.0
        while not stop.is_set():
            began = time.monotonic()
            try:
                failed = sampler.sample_once()
                if time.time() - last_purge >= _PURGE_EVERY_SECONDS:
                    with open_db(settings.db_path) as conn:
                        removed = purge(conn, time.time())
                    last_purge = time.time()
                    if removed:
                        log.info("deleted %d history rows older than %d days", removed, KEEP_DAYS)
            except Exception:
                log.exception("history sample failed")
                failed = "unexpected error, see the log"
            if failed != problem:
                if failed:
                    log.warning("history is not being recorded: %s", failed)
                else:
                    log.info("history is being recorded again")
                problem = failed
            _wait_for_next(stop, rereads, sampler, interval - (time.monotonic() - began))

    threading.Thread(target=_loop, daemon=True, name="history").start()
    return stop


# ---- reading it back ----


def range_key(value: str | None) -> str:
    """A valid ?range= value; the default for anything else."""
    return value if value in RANGES else DEFAULT_RANGE


def page_range_key(value: str | None) -> str:
    """The ?range= of the Traffic and History pages: the Live window when none
    is given, otherwise as ``range_key`` (which never returns the Live window)."""
    if not value or value == LIVE:
        return LIVE
    return range_key(value)


def range_seconds(key: str) -> int:
    """How many seconds back the range named ``key`` reaches (``LIVE`` included)."""
    return LIVE_SPAN if key == LIVE else RANGES[key]


def stitch(older: Sequence[Point], newer: Sequence[Point]) -> list[Point]:
    """``older`` up to where ``newer`` begins, then ``newer``: the Live window's
    part from the stored samples followed by the part kept in memory."""
    if not newer:
        return list(older)
    return [point for point in older if point[0] < newer[0][0]] + list(newer)


def fill_gaps(older: Sequence[Point], newer: Sequence[Point], reach: float) -> list[Point]:
    """``newer`` with the points of ``older`` that have no point of ``newer``
    within ``reach`` seconds, in time order: unlike ``stitch``, the stored
    samples also fill a hole in the middle of the part kept in memory (the
    Dashboard's CPU and memory chart, whose page takes no readings while its
    tab is hidden). Both lists must be in time order."""
    moments = [moment for moment, _ in newer]

    def covered(moment: float) -> bool:
        at = bisect.bisect_left(moments, moment - reach)
        return at < len(moments) and moments[at] <= moment + reach

    return sorted([point for point in older if not covered(point[0])] + list(newer))


def bucket_seconds(span: int) -> int:
    """How wide one chart point is for a chart covering ``span`` seconds."""
    return max(MIN_BUCKET_SECONDS, math.ceil(span / MAX_POINTS))


def read_series(
    conn: sqlite3.Connection,
    switch_id: int,
    metric: str,
    *,
    start: float,
    end: float,
    bucket: int,
    item: str | None = None,
    total: bool = False,
) -> dict[str, list[Point]]:
    """A switch's rows of a metric averaged into buckets, by item: {item: [(time, value)]}.

    ``total`` adds the rows of each bucket up instead (for counts such as
    errors). Each point sits in the middle of its bucket.
    """
    function = "SUM" if total else "AVG"  # chosen here, never from the request
    sql = (
        f"SELECT item, CAST((ts - ?) / ? AS INTEGER) AS slot, {function}(value) AS value "
        "FROM history WHERE switch_id = ? AND metric = ? AND ts >= ? AND ts < ?"
    )
    args: list[object] = [start, bucket, switch_id, metric, start, end]
    if item is not None:
        sql += " AND item = ?"
        args.append(item)
    sql += " GROUP BY item, slot ORDER BY item, slot"
    series: dict[str, list[Point]] = {}
    for row in conn.execute(sql, args):
        series.setdefault(row["item"], []).append(
            (start + (row["slot"] + 0.5) * bucket, row["value"])
        )
    return series


def recent_totals(
    conn: sqlite3.Connection, switch_id: int, metric: str, *, since: float, now: float
) -> dict[str, float]:
    """Each item's rows of a count (errors, link resets) added up from ``since``
    to ``now``: {item: total}. Items with no rows are left out."""
    span = max(int(now - since) + 1, 1)
    found = read_series(conn, switch_id, metric, start=since, end=now + 1, bucket=span, total=True)
    return {item: sum(value for _, value in points) for item, points in found.items()}


def fill_zeros(points: Sequence[Point], start: float, end: float, bucket: int) -> list[Point]:
    """Every bucket of start..end, with 0 where ``points`` has none."""
    present = {int((moment - start) // bucket): value for moment, value in points}
    slots = math.ceil((end - start) / bucket)
    return [(start + (slot + 0.5) * bucket, present.get(slot, 0.0)) for slot in range(slots)]


@dataclass(frozen=True)
class LegendEntry:
    label: str
    colour: int
    summary: str


@dataclass(frozen=True)
class ChartView:
    """What a template needs to show one chart. ``svg`` is None when there is no data."""

    title: str
    svg: object | None
    legend: list[LegendEntry]
    # Shown under a chart that has data / in place of one that has none.
    note: str = ""
    empty: str = "No data in this range yet."
    # The id of the chart's card, for a link to it ("" for none).
    anchor: str = ""


def _latest_and_highest(fmt: Callable[[float], str]) -> Callable[[Sequence[Point]], str]:
    def _summary(points: Sequence[Point]) -> str:
        return f"now {fmt(points[-1][1])}, highest {fmt(max(value for _, value in points))}"

    return _summary


def chart_view(
    title: str,
    lines: list[Line],
    *,
    start: float,
    end: float,
    bucket: float,
    fmt: Callable[[float], str],
    summarize: Callable[[Sequence[Point]], str] | None = None,
    note: str = "",
    empty: str = "No data in this range yet.",
    zero_based: bool = True,
    y_max: float | None = None,
    anchor: str = "",
) -> ChartView:
    """One chart's card: the SVG of ``lines`` over start..end with a legend, or
    the ``empty`` words when no line has a point. Used by the History page's
    charts and by the live charts of the last few minutes (app/live.py)."""
    lines = [line for line in lines if line.points]
    if not lines:
        return ChartView(title, None, [], note, empty, anchor)
    summarize = summarize or _latest_and_highest(fmt)
    svg = line_chart(
        lines,
        start=start,
        end=end,
        bucket=bucket,
        fmt=fmt,
        zero_based=zero_based,
        y_max=y_max,
        label=title,
    )
    legend = [
        LegendEntry(line.label, number % SERIES_COLOURS, summarize(line.points))
        for number, line in enumerate(lines)
    ]
    return ChartView(title, svg, legend, note, empty, anchor)


def _short(value: float) -> str:
    """At most one decimal: 45.5591 -> "45.6", 150.0 -> "150"."""
    return f"{round(value, 1):g}"


def _degrees(value: float) -> str:
    return f"{_short(value)}°C"


def percent_text(value: float) -> str:
    return f"{_short(value)}%"


def _watts(value: float) -> str:
    return f"{_short(value)} W"


# The same formatters under public names, for the Live window's charts (app/live_history.py).
degrees_text = _degrees
watts_text = _watts


def rate_text(value: float) -> str:
    """ "500.0 Mb/s" -> "500 Mb/s"."""
    return human_rate(int(value)).replace(".0 ", " ")


def _count(value: float) -> str:
    return f"{value:g}"


def system_charts(
    conn: sqlite3.Connection, switch_id: int, key: str, now: float
) -> list[ChartView]:
    """The History page's charts of a switch for the range named ``key``."""
    span = range_seconds(key)
    start, end, bucket = now - span, now, bucket_seconds(span)

    def read(metric: str) -> dict[str, list[Point]]:
        return read_series(conn, switch_id, metric, start=start, end=end, bucket=bucket)

    def one(metric: str, label: str) -> Line:
        return Line(label, read(metric).get("", []))

    temperatures = read(TEMPERATURE)
    common = {"start": start, "end": end, "bucket": bucket}
    return [
        chart_view(
            "Temperatures",
            [Line(name, points) for name, points in sorted(temperatures.items())],
            fmt=_degrees,
            zero_based=False,
            **common,
        ),
        chart_view(
            "CPU and memory",
            [one(CPU, "CPU"), one(MEMORY, "Memory")],
            fmt=percent_text,
            y_max=100,
            **common,
        ),
        chart_view("Power draw", [one(POWER, "Total draw")], fmt=_watts, **common),
        chart_view("Fan speed", [one(FAN, "Fans")], fmt=percent_text, y_max=100, **common),
        chart_view(
            "Traffic through all ports",
            [one(TRAFFIC_IN, "In"), one(TRAFFIC_OUT, "Out")],
            fmt=rate_text,
            **common,
        ),
    ]


def port_charts(
    conn: sqlite3.Connection, switch_id: int, port: str, key: str, now: float
) -> list[ChartView]:
    """One port's traffic and errors on a switch for the range named ``key``."""
    span = range_seconds(key)
    start, end, bucket = now - span, now, bucket_seconds(span)
    common = {"start": start, "end": end, "bucket": bucket}

    def read(metric: str, *, total: bool = False) -> list[Point]:
        found = read_series(
            conn, switch_id, metric, start=start, end=end, bucket=bucket, item=port, total=total
        )
        return found.get(port, [])

    errors = read(PORT_ERRORS, total=True)
    seen = bool(errors)
    return [
        chart_view(
            "Traffic over time",
            [Line("In", read(PORT_IN)), Line("Out", read(PORT_OUT))],
            fmt=rate_text,
            note="A gap means the port was down, or NXray could not reach the switch.",
            **common,
        ),
        chart_view(
            "Errors and discards over time",
            [Line("Errors", fill_zeros(errors, start, end, bucket))] if seen else [],
            fmt=_count,
            summarize=lambda points: f"{_count(sum(value for _, value in points))} in this range",
            empty="No errors were recorded for this port in this range.",
            **common,
        ),
    ]


# At most this many VLANs on a chart, one colour each; the busiest are drawn.
MAX_VLAN_LINES = SERIES_COLOURS
VLAN_ESTIMATE_NOTE = (
    "An estimate: each VLAN's access ports added up. Trunks are left out, since "
    "their counters cannot be split by VLAN, so traffic that reaches a VLAN over a "
    "trunk (from another switch or a hypervisor, for example) is missing."
)


def _mean(points: Sequence[Point]) -> float:
    return sum(value for _, value in points) / len(points) if points else 0.0


def _vlan_number(item: str) -> int:
    return int(item) if item.isdigit() else 0


def vlan_charts(conn: sqlite3.Connection, switch_id: int, key: str, now: float) -> list[ChartView]:
    """Each VLAN's estimated traffic on a switch for the range named ``key``,
    in both directions: the busiest ``MAX_VLAN_LINES`` VLANs, in the same
    colours on both charts."""
    span = range_seconds(key)
    start, end, bucket = now - span, now, bucket_seconds(span)
    common = {"start": start, "end": end, "bucket": bucket}
    found = {
        metric: read_series(conn, switch_id, metric, start=start, end=end, bucket=bucket)
        for metric in (VLAN_IN, VLAN_OUT)
    }
    return vlan_chart_views(found, common)


def vlan_chart_views(
    found: dict[str, dict[str, list[Point]]], common: dict[str, Any]
) -> list[ChartView]:
    """The two "Traffic per VLAN" charts from each VLAN's points, ``found``
    by metric (``VLAN_IN``, ``VLAN_OUT``) and VLAN number; ``common`` is the
    start, end and bucket of the charts. Also used by the Live window."""
    items = set(found[VLAN_IN]) | set(found[VLAN_OUT])
    ranked = sorted(
        items,
        key=lambda item: (
            -(_mean(found[VLAN_IN].get(item, [])) + _mean(found[VLAN_OUT].get(item, []))),
            _vlan_number(item),
        ),
    )
    shown = sorted(ranked[:MAX_VLAN_LINES], key=_vlan_number)
    note = VLAN_ESTIMATE_NOTE
    left = len(ranked) - len(shown)
    if left == 1:
        note += " 1 quieter VLAN is not drawn."
    elif left:
        note += f" {left} quieter VLANs are not drawn."
    empty = (
        "No VLAN traffic was recorded in this range. A VLAN is counted once one of "
        "its access ports is up."
    )

    def lines(metric: str) -> list[Line]:
        # Every shown VLAN gets a line on both charts, so its colour is the same on each.
        return [Line(f"VLAN {item}", found[metric].get(item, [])) for item in shown]

    return [
        chart_view(
            "Traffic per VLAN: sent by its devices",
            lines(VLAN_IN),
            fmt=rate_text,
            note=note,
            empty=empty,
            anchor="vlan-traffic",
            **common,
        ),
        chart_view(
            "Traffic per VLAN: sent to its devices",
            lines(VLAN_OUT),
            fmt=rate_text,
            note=note,
            empty=empty,
            **common,
        ),
    ]


def latest_vlan_traffic(
    conn: sqlite3.Connection, switch_id: int, *, now: float, max_age: float
) -> dict[int, tuple[float, float]]:
    """Each VLAN's estimated (in, out) bits per second in a switch's newest sample.

    Empty when nothing has been stored, or the newest sample is more than
    ``max_age`` seconds old: an old figure is not shown as today's.
    """
    newest = last_sample_time(conn, switch_id)
    if newest is None or now - newest > max_age:
        return {}
    found: dict[int, list[float]] = {}
    for row in conn.execute(
        "SELECT metric, item, value FROM history "
        "WHERE switch_id = ? AND ts = ? AND metric IN (?, ?)",
        (switch_id, newest, VLAN_IN, VLAN_OUT),
    ):
        if not row["item"].isdigit():
            continue
        pair = found.setdefault(int(row["item"]), [0.0, 0.0])
        pair[0 if row["metric"] == VLAN_IN else 1] = row["value"]
    return {vlan: (pair[0], pair[1]) for vlan, pair in sorted(found.items())}
