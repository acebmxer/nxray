"""NXray as a syslog and SNMP trap receiver (#189): the sockets and what a message does.

``MessageListeners`` listens on up to two UDP ports, one for syslog and one for SNMP
traps, each only while the Settings page has it on, and starts, stops or moves them when
that changes (``apply``). A datagram counts only when it was sent from an address of one of
NXray's switches (its NX-API host or the sFlow agent address NXray set, as for sFlow:
``app/sflow.py``), and a trap only when it carries the community the Settings page holds;
neither syslog nor SNMP version 2c has more of a password than that, so keep the ports on a
network you trust. Anything else is counted, never stored.

A message is kept on the thread that received it (written to the database every few
seconds). When it is of a kind the Settings page asked to act on (``CATEGORIES``), it also
raises an alert, at most one a minute for each switch and kind, and asks the history
sampler to read the switch now, at most once every ten seconds for each switch.
"""

from __future__ import annotations

import logging
import socket
import sqlite3
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx

from app.alerts import MESSAGE, AlertEvent, dispatch, switch_label
from app.config import Settings
from app.db import open_db
from app.sflow import _sender_text, sender_addresses
from app.switch_connection import get_connection
from app.switch_messages import (
    CATEGORIES,
    SYSLOG,
    TRAP,
    Message,
    MessageError,
    MessageSettings,
    decode_syslog,
    decode_trap,
    load_message_settings,
    purge_messages,
    store_messages,
    trap_community,
    with_category,
)

log = logging.getLogger("nxray.messages")

# Datagrams read in a second from one switch; more are counted and dropped, so a switch
# gone wrong (or a made-up sender) cannot fill the database.
RATE_LIMIT = 200
ALERT_SECONDS = 60
REREAD_SECONDS = 10
FLUSH_SECONDS = 2.0
# How long a socket waits for a datagram before it looks at whether it was closed (and
# writes what is waiting).
READ_SECONDS = 0.25
SENDERS_SECONDS = 30.0
PURGE_SECONDS = 3600.0
# The most messages waiting to be written; the oldest go first.
BUFFER_MAX = 5000


WORDS = {SYSLOG: "Syslog", TRAP: "SNMP traps"}


@dataclass(frozen=True)
class ListenerStatus:
    """One listener as the Settings and Messages pages show it."""

    on: bool
    port: int
    listening: bool
    error: str = ""


class _Socket:
    """One UDP socket and the thread reading it."""

    def __init__(
        self,
        source: str,
        port: int,
        address: str,
        handler: Callable[[str, bytes, str], None],
        tick: Callable[[], None],
    ) -> None:
        self.source = source
        self.port = port
        self.error = ""
        self._handler = handler
        self._tick = tick
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self._sock.bind((address or "0.0.0.0", port))  # noqa: S104
        except OSError as exc:
            self._sock.close()
            self.error = f"cannot listen on UDP port {port}: {exc.strerror or exc}"
            return
        self._sock.settimeout(READ_SECONDS)
        self._thread = threading.Thread(target=self._run, name=f"nxray-{source}", daemon=True)
        self._thread.start()

    @property
    def listening(self) -> bool:
        return self._thread is not None

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                data, (sender, *_rest) = self._sock.recvfrom(65535)
            except TimeoutError:
                self._tick()
                continue
            except OSError:
                if self._stop.is_set():
                    break
                time.sleep(0.5)
                continue
            try:
                self._handler(self.source, data, sender)
            except Exception:
                log.exception("a %s message could not be handled", self.source)

    def close(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._sock.close()
            self._thread.join(timeout=3)


class MessageListeners:
    """The syslog and trap receivers of one NXray. ``reread(switch_id)`` asks for an
    immediate read of a switch; ``alert_transport`` gives the transport alerts are sent
    over (tests put a mock one there)."""

    def __init__(
        self,
        settings: Settings,
        *,
        reread: Callable[[int], None] | None = None,
        alert_transport: Callable[[], httpx.BaseTransport | None] = lambda: None,
        background_alerts: Callable[[], bool] = lambda: True,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._settings = settings
        self._reread = reread
        self._alert_transport = alert_transport
        self._background_alerts = background_alerts
        self._clock = clock
        self._lock = threading.Lock()
        # One ``apply`` or ``stop`` at a time: two admins pressing Save together.
        self._apply_lock = threading.Lock()
        self._sockets: dict[str, _Socket] = {}
        self._wanted = MessageSettings()
        self._community = ""
        self._senders: dict[str, int] = {}
        self._own_users: dict[int, tuple[str, ...]] = {}
        self._senders_at = 0.0
        self._waiting: list[tuple[int, float, Message]] = []
        self._flushed_at = 0.0
        self._purged_at = 0.0
        self._seconds: dict[int, tuple[int, int]] = {}
        self._alerted: dict[tuple[int, str], float] = {}
        self._reread_at: dict[int, float] = {}
        # What was heard from addresses that are not a switch's, with a wrong community,
        # in a burst or that could not be read, since NXray started.
        self.unknown_sender = 0
        self.last_unknown = ""
        self.wrong_community = 0
        self.dropped = 0
        self.unreadable = 0
        self.last_unreadable = ""

    # ---- starting and stopping ----

    def apply(self) -> None:
        """Read the Settings page's choices and make the listeners match: start what is
        on, stop what is off, move what changed port."""
        with self._apply_lock:
            self._apply()

    def _apply(self) -> None:
        with open_db(self._settings.db_path) as conn:
            wanted = load_message_settings(conn)
            community = trap_community(conn, self._settings.secret_key)
        with self._lock:
            self._wanted = wanted
            self._community = community
            self._senders_at = 0.0
        for source, on, port in (
            (SYSLOG, wanted.syslog_on, wanted.syslog_port),
            (TRAP, wanted.traps_on, wanted.traps_port),
        ):
            have = self._sockets.get(source)
            if have is not None and on and have.port == port:
                continue
            if have is not None:
                have.close()
                del self._sockets[source]
            if not on:
                continue
            opened = _Socket(
                source, port, self._settings.listen_address, self.receive, self._ticked
            )
            if opened.error:
                log.error("%s: %s; it is off", WORDS[source], opened.error)
            else:
                log.info(
                    "%s listening on %s, UDP port %d",
                    WORDS[source],
                    self._settings.listen_address or "all addresses",
                    port,
                )
            self._sockets[source] = opened

    def stop(self) -> None:
        """Close both sockets and write what is waiting."""
        with self._apply_lock:
            for source in list(self._sockets):
                self._sockets.pop(source).close()
        self._flush(self._clock(), everything=True)

    def status(self, source: str) -> ListenerStatus:
        """How one listener stands, for the pages."""
        wanted = self._wanted
        on, port = (
            (wanted.syslog_on, wanted.syslog_port)
            if source == SYSLOG
            else (wanted.traps_on, wanted.traps_port)
        )
        have = self._sockets.get(source)
        return ListenerStatus(
            on, port, have is not None and have.listening, have.error if have else ""
        )

    # ---- receiving ----

    def _refresh_senders(self, now: float) -> None:
        if now - self._senders_at < SENDERS_SECONDS:
            return
        try:
            with open_db(self._settings.db_path) as conn:
                found = conn.execute(
                    "SELECT id, host, sflow_agent, username FROM switch_connection"
                ).fetchall()
        except sqlite3.Error as exc:
            log.warning("messages: could not read NXray's switches: %s", exc)
            return
        self._senders = sender_addresses((r["id"], r["host"], r["sflow_agent"]) for r in found)
        self._own_users = {r["id"]: (r["username"],) for r in found}
        self._senders_at = now

    def receive(self, source: str, data: bytes, sender: str) -> None:
        """One datagram from ``sender``: check it, keep it, and act on it."""
        now = self._clock()
        address = _sender_text(sender)
        with self._lock:
            self._refresh_senders(now)
            switch_id = self._senders.get(address)
            if switch_id is None:
                self.unknown_sender += 1
                self.last_unknown = address
                return
            second, count = self._seconds.get(switch_id, (0, 0))
            if second != int(now):
                second, count = int(now), 0
            count += 1
            self._seconds[switch_id] = (second, count)
            if count > RATE_LIMIT:
                self.dropped += 1
                return
            community = self._community
            own = self._own_users.get(switch_id, ())
        try:
            if source == TRAP:
                trap = decode_trap(data)
                if not community or trap.community != community:
                    with self._lock:
                        self.wrong_community += 1
                    return
                message = trap.message
            else:
                message = decode_syslog(data)
        except MessageError as exc:
            with self._lock:
                self.unreadable += 1
                self.last_unreadable = f"from {address}: {exc}"
            return
        message = with_category(message, own)
        with self._lock:
            self._waiting.append((switch_id, now, message))
            del self._waiting[:-BUFFER_MAX]
        if message.category in self._wanted.acts:
            self._act(switch_id, message, now)
        self._flush(now)

    def _act(self, switch_id: int, message: Message, now: float) -> None:
        """Alert about ``message`` and ask for a read of its switch, within the limits."""
        key = (switch_id, message.category)
        with self._lock:
            alert = now - self._alerted.get(key, 0.0) >= ALERT_SECONDS
            if alert:
                self._alerted[key] = now
            read = now - self._reread_at.get(switch_id, 0.0) >= REREAD_SECONDS
            if read:
                self._reread_at[switch_id] = now
        if alert:
            self._alert(switch_id, message, now)
        if read and self._reread is not None:
            self._reread(switch_id)

    def _alert(self, switch_id: int, message: Message, now: float) -> None:
        try:
            with open_db(self._settings.db_path) as conn:
                connection = get_connection(conn, switch_id)
            if connection is None:
                return
            what = message.text
            if message.tag and message.source == SYSLOG:
                what = f"{message.tag}: {what}"
            text = f"{CATEGORIES[message.category]}: {what}"
            dispatch(
                self._settings,
                [AlertEvent(MESSAGE, text[:1000], key=f"message:{message.category}")],
                switch_label(connection),
                self._alert_transport(),
                background=self._background_alerts(),
                now=now,
            )
        except Exception:
            log.exception("could not send an alert for a switch message")

    # ---- writing ----

    def _flush(self, now: float, *, everything: bool = False) -> None:
        """Write the waiting messages (and purge old ones now and then), at most every few
        seconds unless ``everything``."""
        with self._lock:
            if not everything and now - self._flushed_at < FLUSH_SECONDS:
                return
            rows, self._waiting = self._waiting, []
            self._flushed_at = now
            purge = now - self._purged_at >= PURGE_SECONDS
            if purge:
                self._purged_at = now
        if not rows and not purge:
            return
        try:
            with open_db(self._settings.db_path) as conn:
                if rows:
                    store_messages(conn, rows)
                if purge:
                    purge_messages(conn, now)
        except Exception as exc:
            log.warning("messages: could not store %d messages: %s", len(rows), exc, exc_info=True)

    def _ticked(self) -> None:
        """Called each time a socket waited for nothing: write what is waiting."""
        try:
            self._flush(self._clock())
        except Exception:
            log.exception("writing the switch messages failed")

    def flush(self) -> None:
        """Write what is waiting now (a page about to show it, a test)."""
        self._flush(self._clock(), everything=True)
