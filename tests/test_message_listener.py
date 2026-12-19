"""The syslog and SNMP trap listeners (app/message_listener.py, #189): who is believed, what
is kept, and what an alert-worthy message starts."""

from __future__ import annotations

import socket
import time
from collections.abc import Iterator

import pytest

from app import message_listener
from app.config import Settings
from app.db import init_db, open_db
from app.message_listener import MessageListeners
from app.switch_connection import save_connection
from app.switch_messages import (
    SYSLOG,
    TRAP,
    list_messages,
    save_message_settings,
)
from tests.test_switch_messages import KEY, _link_down, _trap_v2

SWITCH = "192.0.2.10"
LINK_UP = b"<189>2026 Dec 18 10:00:00 sw %ETHPORT-5-IF_UP: Interface Ethernet1/5 is up"
LINK_DOWN = b"<187>2026 Dec 18 10:00:01 sw %ETHPORT-3-IF_DOWN_LINK_FAILURE: Ethernet1/5 is down"
PS_FAIL = b"<186>2026 Dec 18 10:00:02 sw %PLATFORM-2-PS_FAIL: Power supply 2 failed"
CONFIGURED = b"<189>%VSHD-5-VSHD_SYSLOG_CONFIG_I: Configured from vty by {user} on vty0"


class Clock:
    def __init__(self) -> None:
        self.now = 1_000_000.0

    def __call__(self) -> float:
        return self.now


class Recorder:
    """Stands in for the alert dispatcher and the sampler's read-now queue."""

    def __init__(self) -> None:
        self.alerts: list[tuple[str, str]] = []
        self.rereads: list[int] = []

    def dispatch(self, settings, events, switch, transport=None, **kwargs) -> None:  # noqa: ANN001
        self.alerts.extend((switch, event.message) for event in events)


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch) -> Recorder:
    found = Recorder()
    monkeypatch.setattr(message_listener, "dispatch", found.dispatch)
    return found


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def listeners(settings: Settings, recorder: Recorder, clock: Clock) -> Iterator[MessageListeners]:
    init_db(settings.db_path)
    with open_db(settings.db_path) as conn:
        save_connection(
            conn,
            host=SWITCH,
            port=443,
            username="nxray",
            password="pw",
            switch_hostname="sw",
            config_saved=True,
            secret_key=KEY,
        )
    found = MessageListeners(settings, reread=recorder.rereads.append, clock=clock)
    yield found
    found.stop()


def _choose(settings: Settings, **form: str) -> None:
    with open_db(settings.db_path) as conn:
        save_message_settings(
            conn,
            KEY,
            {"syslog_port": "5514", "traps_port": "1162", "community": "trap-pass", **form},
        )


def _kept(settings: Settings) -> list[tuple[str, str, str]]:
    with open_db(settings.db_path) as conn:
        found = list_messages(conn, 1)
    return [(m.source, m.tag, m.category) for m in reversed(found)]


def test_a_syslog_line_from_the_switch_is_kept(
    settings: Settings, listeners: MessageListeners
) -> None:
    _choose(settings, syslog_on="on")
    listeners.apply()
    listeners.receive(SYSLOG, LINK_UP, SWITCH)
    listeners.flush()
    assert _kept(settings) == [(SYSLOG, "ETHPORT-5-IF_UP", "link")]


def test_a_datagram_from_anything_else_is_only_counted(
    settings: Settings, listeners: MessageListeners
) -> None:
    _choose(settings, syslog_on="on")
    listeners.apply()
    listeners.receive(SYSLOG, LINK_UP, "198.51.100.9")
    listeners.receive(SYSLOG, LINK_UP, "::ffff:192.0.2.10")
    listeners.flush()
    assert listeners.unknown_sender == 1 and listeners.last_unknown == "198.51.100.9"
    assert len(_kept(settings)) == 1


def test_a_trap_needs_the_community(settings: Settings, listeners: MessageListeners) -> None:
    _choose(settings, traps_on="on")
    listeners.apply()
    listeners.receive(TRAP, _link_down(), SWITCH)  # carries "secret"
    listeners.receive(TRAP, _trap_v2("1.3.6.1.6.3.1.1.5.3", community="trap-pass"), SWITCH)
    listeners.flush()
    assert listeners.wrong_community == 1
    assert _kept(settings) == [(TRAP, "linkDown", "link")]


def test_a_trap_is_never_believed_while_there_is_no_community(
    settings: Settings, listeners: MessageListeners
) -> None:
    with open_db(settings.db_path) as conn:
        conn.execute("UPDATE message_settings SET traps_on = 1")
        conn.commit()
    listeners.apply()
    listeners.receive(TRAP, _trap_v2("1.3.6.1.6.3.1.1.5.3", community=""), SWITCH)
    listeners.flush()
    assert listeners.wrong_community == 1 and _kept(settings) == []


def test_what_cannot_be_read_is_counted_with_its_reason(
    settings: Settings, listeners: MessageListeners
) -> None:
    _choose(settings, syslog_on="on", traps_on="on")
    listeners.apply()
    listeners.receive(SYSLOG, b"<999>x", SWITCH)
    listeners.receive(TRAP, b"not snmp", SWITCH)
    assert listeners.unreadable == 2
    assert listeners.last_unreadable.startswith(f"from {SWITCH}: ")


def test_a_burst_over_the_limit_is_dropped(
    settings: Settings, listeners: MessageListeners, clock: Clock
) -> None:
    _choose(settings, syslog_on="on")
    listeners.apply()
    for _ in range(message_listener.RATE_LIMIT + 30):
        listeners.receive(SYSLOG, LINK_UP, SWITCH)
    assert listeners.dropped == 30
    clock.now += 1
    listeners.receive(SYSLOG, LINK_UP, SWITCH)
    listeners.flush()
    assert len(_kept(settings)) == message_listener.RATE_LIMIT + 1


def test_a_chosen_kind_raises_one_alert_a_minute_and_asks_for_a_read(
    settings: Settings, listeners: MessageListeners, recorder: Recorder, clock: Clock
) -> None:
    _choose(settings, syslog_on="on", act_link="on")
    listeners.apply()
    listeners.receive(SYSLOG, LINK_DOWN, SWITCH)
    assert recorder.rereads == [1]
    assert recorder.alerts == [
        (
            "sw (192.0.2.10)",
            "A link went down or came up: ETHPORT-3-IF_DOWN_LINK_FAILURE: Ethernet1/5 is down",
        )
    ]
    # More of the same within seconds: kept, but no second alert, and no second read yet.
    clock.now += 5
    listeners.receive(SYSLOG, LINK_UP, SWITCH)
    assert len(recorder.alerts) == 1 and recorder.rereads == [1]
    clock.now += message_listener.REREAD_SECONDS
    listeners.receive(SYSLOG, LINK_UP, SWITCH)
    assert len(recorder.alerts) == 1 and recorder.rereads == [1, 1]
    clock.now += message_listener.ALERT_SECONDS
    listeners.receive(SYSLOG, LINK_UP, SWITCH)
    assert len(recorder.alerts) == 2


def test_a_kind_that_was_not_chosen_is_kept_and_nothing_more(
    settings: Settings, listeners: MessageListeners, recorder: Recorder
) -> None:
    _choose(settings, syslog_on="on", act_link="on")
    listeners.apply()
    listeners.receive(SYSLOG, PS_FAIL, SWITCH)
    listeners.flush()
    assert recorder.alerts == [] and recorder.rereads == []
    assert _kept(settings) == [(SYSLOG, "PLATFORM-2-PS_FAIL", "power")]


def test_a_trap_of_a_chosen_kind_acts_too(
    settings: Settings, listeners: MessageListeners, recorder: Recorder
) -> None:
    _choose(settings, traps_on="on", act_power="on")
    listeners.apply()
    listeners.receive(TRAP, _trap_v2("1.3.6.1.4.1.9.9.117.2.0.2", community="trap-pass"), SWITCH)
    assert recorder.rereads == [1]
    assert recorder.alerts[0][1].startswith("A power supply: cefcPowerStatusChange")


def test_nxrays_own_reads_are_not_configuration_changes(
    settings: Settings, listeners: MessageListeners, recorder: Recorder
) -> None:
    _choose(settings, syslog_on="on", act_config="on")
    listeners.apply()
    listeners.receive(SYSLOG, CONFIGURED.replace(b"{user}", b"nxray"), SWITCH)
    assert recorder.alerts == [] and recorder.rereads == []
    listeners.receive(SYSLOG, CONFIGURED.replace(b"{user}", b"bob"), SWITCH)
    assert len(recorder.alerts) == 1 and recorder.rereads == [1]
    listeners.flush()
    assert [category for *_rest, category in _kept(settings)] == ["", "config"]


def test_changed_choices_apply_at_once(settings: Settings, listeners: MessageListeners) -> None:
    _choose(settings, syslog_on="on")
    listeners.apply()
    listeners.receive(SYSLOG, PS_FAIL, SWITCH)
    _choose(settings, syslog_on="on", act_power="on")
    listeners.apply()
    assert listeners._wanted.acts == {"power"}  # noqa: SLF001


# ---- real sockets ----


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _send(port: int, data: bytes) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
        sender.sendto(data, ("127.0.0.1", port))


def _wait_for(settings: Settings, count: int) -> list[tuple[str, str, str]]:
    deadline = time.time() + 10
    while time.time() < deadline:
        found = _kept(settings)
        if len(found) >= count:
            return found
        time.sleep(0.1)
    return _kept(settings)


@pytest.fixture
def local_switch(settings: Settings, recorder: Recorder) -> Iterator[MessageListeners]:
    """Listeners on the real clock, for the machine the test sends from."""
    init_db(settings.db_path)
    with open_db(settings.db_path) as conn:
        save_connection(
            conn,
            host="127.0.0.1",
            port=443,
            username="nxray",
            password="pw",
            switch_hostname="sw",
            config_saved=True,
            secret_key=KEY,
        )
    found = MessageListeners(settings, reread=recorder.rereads.append)
    yield found
    found.stop()


def test_a_datagram_over_the_network_is_kept_without_any_help(
    settings: Settings, local_switch: MessageListeners
) -> None:
    syslog, traps = _free_port(), _free_port()
    _choose(
        settings,
        syslog_on="on",
        traps_on="on",
        syslog_port=str(syslog),
        traps_port=str(traps),
    )
    local_switch.apply()
    assert local_switch.status(SYSLOG).listening and local_switch.status(TRAP).listening
    _send(syslog, LINK_UP)
    _send(traps, _trap_v2("1.3.6.1.6.3.1.1.5.3", community="trap-pass"))
    found = _wait_for(settings, 2)
    assert sorted(found) == [
        (SYSLOG, "ETHPORT-5-IF_UP", "link"),
        (TRAP, "linkDown", "link"),
    ]


def test_a_listener_moves_and_stops_with_the_settings(
    settings: Settings, local_switch: MessageListeners
) -> None:
    first, second = _free_port(), _free_port()
    _choose(settings, syslog_on="on", syslog_port=str(first))
    local_switch.apply()
    assert local_switch.status(SYSLOG).port == first
    _choose(settings, syslog_on="on", syslog_port=str(second))
    local_switch.apply()
    _send(first, LINK_UP)
    _send(second, LINK_UP)
    assert len(_wait_for(settings, 1)) == 1
    time.sleep(0.5)
    assert len(_kept(settings)) == 1  # only the new port is heard
    _choose(settings)
    local_switch.apply()
    assert not local_switch.status(SYSLOG).listening and not local_switch.status(SYSLOG).on
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    probe.bind(("127.0.0.1", second))  # free again
    probe.close()


def test_a_port_that_is_taken_is_reported_and_nothing_crashes(
    settings: Settings, listeners: MessageListeners
) -> None:
    taken = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    taken.bind(("0.0.0.0", 0))  # noqa: S104
    port = taken.getsockname()[1]
    try:
        _choose(settings, syslog_on="on", syslog_port=str(port))
        listeners.apply()
        status = listeners.status(SYSLOG)
        assert status.on and not status.listening
        assert f"cannot listen on UDP port {port}" in status.error
    finally:
        taken.close()


def test_stopping_writes_what_is_waiting(settings: Settings, listeners: MessageListeners) -> None:
    _choose(settings, syslog_on="on")
    listeners.apply()
    listeners.receive(SYSLOG, LINK_UP, SWITCH)
    listeners.receive(SYSLOG, LINK_UP, SWITCH)
    listeners.stop()
    assert len(_kept(settings)) == 2
