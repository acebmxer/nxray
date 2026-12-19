"""Switch messages (app/switch_messages.py, #189): the syslog and SNMP trap decoders, which
kind a message is, the Settings page's choices and what is kept."""

from __future__ import annotations

import random
import sqlite3
from pathlib import Path

import pytest

from app import switch_messages
from app.db import init_db, open_db
from app.switch_messages import (
    CONFIG,
    FAN,
    LINK,
    POWER,
    SYSLOG,
    TEMPERATURE,
    TRAP,
    Message,
    MessageError,
    MessageSettingsError,
    category_of,
    count_messages,
    decode_syslog,
    decode_trap,
    list_messages,
    load_message_settings,
    purge_messages,
    save_message_settings,
    store_messages,
    trap_community,
    with_category,
)

KEY = "test-secret-key-not-for-production"


# ---- syslog ----


def test_a_nx_os_line_is_split_into_its_tag_and_text() -> None:
    line = b"<189>2026 Dec 18 10:00:00 core-1 %ETHPORT-5-IF_UP: Interface Ethernet1/5 is up"
    message = decode_syslog(line)
    assert message == Message(SYSLOG, 5, "ETHPORT-5-IF_UP", "Interface Ethernet1/5 is up")


def test_the_tags_own_severity_wins_over_the_priority() -> None:
    message = decode_syslog(b"<189>%ETHPORT-3-IF_DOWN_LINK_FAILURE: Interface Ethernet1/5 is down")
    assert message.severity == 3
    assert message.tag == "ETHPORT-3-IF_DOWN_LINK_FAILURE"


def test_a_line_with_a_sequence_number_and_a_trailing_repeat_note() -> None:
    line = b"<187>: 2026 Dec 18 10:00:00 UTC: %PLATFORM-2-PS_FAIL: Power supply 2 failed (x2)\n"
    message = decode_syslog(line)
    assert message.tag == "PLATFORM-2-PS_FAIL"
    assert message.text == "Power supply 2 failed (x2)"


def test_a_line_with_no_tag_loses_its_time_stamp() -> None:
    assert decode_syslog(b"<14>Dec 18 10:00:00 host sshd: accepted").text == "host sshd: accepted"
    assert decode_syslog(b"<14>2026 Dec 18 10:00:00 UTC: link flapped").text == "link flapped"


def test_an_rfc_5424_line_keeps_only_its_message() -> None:
    line = b"<165>1 2026-12-18T10:00:00Z host app 123 ID47 - restarted cleanly"
    message = decode_syslog(line)
    assert message == Message(SYSLOG, 5, "", "restarted cleanly")


def test_a_line_with_no_priority_is_still_a_message() -> None:
    assert decode_syslog(b"plain words").severity == 5


@pytest.mark.parametrize(
    "data", [b"", b"<999>too high", b"<14>", b"\x00\x00", b"<14>" + b"x" * 9000]
)
def test_unusable_syslog_is_refused(data: bytes) -> None:
    with pytest.raises(MessageError):
        decode_syslog(data)


def test_control_characters_never_reach_the_text() -> None:
    message = decode_syslog(b"<14>%SYS-6-X: one\x1b[31m red\x07\nline two")
    assert "\x1b" not in message.text and "\x07" not in message.text
    assert "\n" not in message.text


def test_a_very_long_line_is_cut() -> None:
    message = decode_syslog(b"<14>%SYS-6-X: " + b"a" * 5000)
    assert len(message.text) == switch_messages.TEXT_MAX


# ---- which kind it is ----


@pytest.mark.parametrize(
    ("tag", "kind"),
    [
        ("ETHPORT-5-IF_UP", LINK),
        ("ETHPORT-3-IF_DOWN_LINK_FAILURE", LINK),
        ("ETHPORT-5-IF_DOWN_ADMIN_DOWN", LINK),
        ("ETHPORT-5-IF_ADMIN_UP", LINK),
        ("ETH_PORT_CHANNEL-5-PORT_UP", LINK),
        ("PLATFORM-2-PS_FAIL", POWER),
        ("PLATFORM-4-PS_OUTPUT_FAIL", POWER),
        ("PLATFORM-2-POWER_SUPPLY_FAILURE", POWER),
        ("PLATFORM-2-FAN_FAIL", FAN),
        ("PLATFORM-2-FANTRAY_REMOVED", FAN),
        ("PLATFORM-2-TEMP_MAJOR_ALARM", TEMPERATURE),
        ("PLATFORM-4-OVERTEMP", TEMPERATURE),
        ("VSHD-5-VSHD_SYSLOG_CONFIG_I", CONFIG),
        ("ETHPORT-5-SPEED", ""),
        ("PLATFORM-5-TEMPLATE_APPLIED", ""),
        ("SYSMGR-2-SERVICE_CRASHED", ""),
        ("", ""),
    ],
)
def test_the_kind_of_a_syslog_tag(tag: str, kind: str) -> None:
    assert category_of(Message(SYSLOG, 5, tag, "x")) == kind


def test_a_configuration_change_by_nxrays_own_account_is_not_one() -> None:
    tag = "VSHD-5-VSHD_SYSLOG_CONFIG_I"
    mine = Message(SYSLOG, 5, tag, "Configured from vty by nxray on nginx")
    other = Message(SYSLOG, 5, tag, "Configured from vty by bob on vty0")
    assert category_of(mine, ("nxray",)) == ""
    assert category_of(other, ("nxray",)) == CONFIG
    assert category_of(mine) == CONFIG
    assert with_category(other, ("nxray",)).category == CONFIG


# ---- SNMP traps ----


def _tlv(tag: int, body: bytes) -> bytes:
    if len(body) < 0x80:
        return bytes([tag, len(body)]) + body
    size = len(body).to_bytes((len(body).bit_length() + 7) // 8, "big")
    return bytes([tag, 0x80 | len(size)]) + size + body


def _int(number: int) -> bytes:
    size = max(1, (number.bit_length() + 8) // 8)
    return _tlv(0x02, number.to_bytes(size, "big", signed=True))


def _oid(text: str) -> bytes:
    arcs = [int(part) for part in text.split(".")]
    body = bytes([40 * arcs[0] + arcs[1]])
    for arc in arcs[2:]:
        chunk = [arc & 0x7F]
        arc >>= 7
        while arc:
            chunk.append(0x80 | (arc & 0x7F))
            arc >>= 7
        body += bytes(reversed(chunk))
    return _tlv(0x06, body)


def _binding(oid: str, value: bytes) -> bytes:
    return _tlv(0x30, _oid(oid) + value)


def _trap_v2(trap_oid: str, *extra: bytes, community: str = "secret", version: int = 1) -> bytes:
    bindings = [
        _binding("1.3.6.1.2.1.1.3.0", _tlv(0x43, bytes([1, 2, 3]))),
        _binding("1.3.6.1.6.3.1.1.4.1.0", _oid(trap_oid)),
        *extra,
    ]
    pdu = _tlv(0xA7, _int(7) + _int(0) + _int(0) + _tlv(0x30, b"".join(bindings)))
    return _tlv(0x30, _int(version) + _tlv(0x04, community.encode()) + pdu)


def _link_down() -> bytes:
    return _trap_v2(
        "1.3.6.1.6.3.1.1.5.3",
        _binding("1.3.6.1.2.1.2.2.1.1.436207616", _int(436207616)),
        _binding("1.3.6.1.2.1.2.2.1.7.436207616", _int(1)),
        _binding("1.3.6.1.2.1.2.2.1.8.436207616", _int(2)),
        _binding("1.3.6.1.2.1.31.1.1.1.1.436207616", _tlv(0x04, b"Ethernet1/5")),
    )


def test_a_version_2c_link_down_trap_is_named_and_spelled_out() -> None:
    trap = decode_trap(_link_down())
    assert trap.community == "secret"
    assert trap.message == Message(
        TRAP,
        3,
        "linkDown",
        "linkDown; ifIndex 436207616; admin up; oper down; interface Ethernet1/5",
        LINK,
    )


def test_a_trap_nxray_has_no_name_for_is_shown_by_its_oid() -> None:
    value = _binding("1.3.6.1.4.1.9.9.5.1", _tlv(0x04, b"hi"))
    trap = decode_trap(_trap_v2("1.3.6.1.4.1.9.9.999.0.1", value))
    assert trap.message.tag == "1.3.6.1.4.1.9.9.999.0.1"
    assert trap.message.category == ""
    assert "hi" in trap.message.text


@pytest.mark.parametrize(
    ("oid", "kind"),
    [
        ("1.3.6.1.4.1.9.9.117.2.0.2", POWER),
        ("1.3.6.1.4.1.9.9.117.2.0.6", FAN),
        ("1.3.6.1.4.1.9.9.91.2.0.1", TEMPERATURE),
        ("1.3.6.1.4.1.9.9.43.2.0.2", CONFIG),
        ("1.3.6.1.6.3.1.1.5.4", LINK),
    ],
)
def test_the_kind_of_a_trap(oid: str, kind: str) -> None:
    assert decode_trap(_trap_v2(oid)).message.category == kind
    assert category_of(decode_trap(_trap_v2(oid)).message) == kind


def test_a_version_1_trap_is_read_too() -> None:
    pdu = _tlv(
        0xA4,
        _oid("1.3.6.1.4.1.9")
        + _tlv(0x40, bytes([192, 0, 2, 10]))
        + _int(2)
        + _int(0)
        + _tlv(0x43, bytes([5]))
        + _tlv(0x30, _binding("1.3.6.1.2.1.2.2.1.1.9", _int(9))),
    )
    trap = decode_trap(_tlv(0x30, _int(0) + _tlv(0x04, b"public") + pdu))
    assert trap.community == "public"
    assert trap.message.tag == "linkDown" and trap.message.category == LINK


def test_a_long_form_length_is_read() -> None:
    long_value = _tlv(0x04, b"x" * 300)
    value = _binding("1.3.6.1.4.1.9.9.5.1", long_value)
    trap = decode_trap(_trap_v2("1.3.6.1.4.1.9.9.999.0.1", value))
    assert "xxx" in trap.message.text


def test_version_3_informs_and_other_things_are_refused() -> None:
    with pytest.raises(MessageError, match="version"):
        decode_trap(_trap_v2("1.3.6.1.6.3.1.1.5.3", version=3))
    inform = _tlv(
        0x30,
        _int(1) + _tlv(0x04, b"c") + _tlv(0xA6, _int(1) + _int(0) + _int(0) + _tlv(0x30, b"")),
    )
    with pytest.raises(MessageError, match="inform"):
        decode_trap(inform)
    for data in (b"", b"\x00", b"hello", b"<14>%SYS-6-X: syslog sent to the trap port"):
        with pytest.raises(MessageError):
            decode_trap(data)


def test_every_cut_short_trap_is_refused_and_nothing_else_is_raised() -> None:
    whole = _link_down()
    for size in range(len(whole)):
        with pytest.raises(MessageError):
            decode_trap(whole[:size])


def test_damaged_traps_raise_nothing_but_message_error() -> None:
    random.seed(189)
    whole = bytearray(_link_down())
    for _ in range(2000):
        damaged = bytearray(whole)
        for _ in range(random.randint(1, 4)):
            damaged[random.randrange(len(damaged))] = random.randrange(256)
        try:
            decode_trap(bytes(damaged))
        except MessageError:
            pass
    for _ in range(500):
        junk = bytes(random.randrange(256) for _ in range(random.randint(0, 120)))
        try:
            decode_trap(junk)
        except MessageError:
            pass


def test_an_indefinite_length_and_a_huge_one_are_refused() -> None:
    with pytest.raises(MessageError):
        decode_trap(bytes([0x30, 0x80, 0x00, 0x00]))
    with pytest.raises(MessageError):
        decode_trap(bytes([0x30, 0x84, 0xFF, 0xFF, 0xFF, 0xFF, 0x02, 0x01, 0x01]))


def test_too_many_values_are_refused() -> None:
    many = [_binding("1.3.6.1.4.1.9.9.5.1", _int(1))] * (switch_messages.MAX_VARBINDS + 1)
    with pytest.raises(MessageError):
        decode_trap(_trap_v2("1.3.6.1.6.3.1.1.5.3", *many))


# ---- the settings ----


@pytest.fixture
def db(tmp_path: Path) -> sqlite3.Connection:
    path = tmp_path / "nxray.db"
    init_db(path)
    with open_db(path) as conn:
        yield conn


def _form(**changes: str) -> dict[str, str]:
    return {"syslog_port": "5514", "traps_port": "1162", **changes}


def test_nothing_is_listened_for_until_asked(db: sqlite3.Connection) -> None:
    saved = load_message_settings(db)
    assert not saved.listening_any and saved.syslog_port == 5514 and saved.traps_port == 1162
    assert saved.acts == frozenset() and not saved.has_community


def test_the_choices_are_kept(db: sqlite3.Connection) -> None:
    saved = save_message_settings(
        db, KEY, _form(syslog_on="on", syslog_port="514", act_link="on", act_fan="on")
    )
    assert saved.syslog_on and not saved.traps_on and saved.syslog_port == 514
    assert saved.acts == {LINK, FAN}
    assert load_message_settings(db) == saved


def test_turning_traps_on_makes_a_community_and_keeps_it(db: sqlite3.Connection) -> None:
    assert trap_community(db, KEY) == ""
    save_message_settings(db, KEY, _form(traps_on="on"))
    first = trap_community(db, KEY)
    assert len(first) == 24 and first[0].isalpha()
    save_message_settings(db, KEY, _form(traps_on="on", syslog_on="on"))
    assert trap_community(db, KEY) == first
    save_message_settings(db, KEY, _form(traps_on="on", community="My-Own.Comm_1"))
    assert trap_community(db, KEY) == "My-Own.Comm_1"


def test_the_community_is_stored_encrypted(db: sqlite3.Connection) -> None:
    save_message_settings(db, KEY, _form(traps_on="on", community="visible-secret"))
    stored = db.execute("SELECT community_encrypted FROM message_settings").fetchone()[0]
    assert stored and "visible-secret" not in stored
    assert trap_community(db, "another-key-entirely") == ""


@pytest.mark.parametrize(
    "form",
    [
        {"syslog_port": "0"},
        {"syslog_port": "70000"},
        {"traps_port": "x"},
        {"traps_port": ""},
        {"syslog_on": "on", "traps_on": "on", "traps_port": "5514"},
        {"traps_on": "on", "community": "no spaces allowed"},
        {"traps_on": "on", "community": "abc"},
        {"traps_on": "on", "community": "-starts-badly"},
    ],
)
def test_a_value_that_cannot_be_used_is_refused_and_nothing_is_kept(
    db: sqlite3.Connection, form: dict[str, str]
) -> None:
    with pytest.raises(MessageSettingsError):
        save_message_settings(db, KEY, _form(**form))
    assert load_message_settings(db) == switch_messages.MessageSettings()


def test_the_same_port_is_fine_while_one_listener_is_off(db: sqlite3.Connection) -> None:
    saved = save_message_settings(db, KEY, _form(syslog_on="on", traps_port="5514"))
    assert saved.syslog_on and saved.traps_port == 5514


# ---- what is kept ----


def _rows(count: int, at: float = 1000.0) -> list[tuple[int, float, Message]]:
    return [
        (1, at + n, Message(SYSLOG, 5, "ETHPORT-5-IF_UP", f"Interface Ethernet1/{n} is up", LINK))
        for n in range(count)
    ]


def test_messages_are_listed_newest_first_for_their_own_switch(db: sqlite3.Connection) -> None:
    store_messages(db, _rows(3))
    store_messages(db, [(2, 1000.0, Message(TRAP, 3, "linkDown", "elsewhere"))])
    listed = list_messages(db, 1)
    assert [m.text for m in listed] == [
        "Interface Ethernet1/2 is up",
        "Interface Ethernet1/1 is up",
        "Interface Ethernet1/0 is up",
    ]
    assert listed[0].source_label == "Syslog" and listed[0].severity_label == "notice"
    assert count_messages(db, 1) == 3 and count_messages(db, 2) == 1


def test_the_list_can_be_filtered(db: sqlite3.Connection) -> None:
    store_messages(
        db,
        [
            (1, 1000.0, Message(SYSLOG, 5, "ETHPORT-5-IF_UP", "Ethernet1/5 is up", LINK)),
            (1, 2000.0, Message(TRAP, 3, "linkDown", "linkDown; interface Ethernet1/7", LINK)),
            (1, 3000.0, Message(SYSLOG, 2, "PLATFORM-2-PS_FAIL", "Power supply 100% bad", POWER)),
        ],
    )
    assert [m.tag for m in list_messages(db, 1, source=TRAP)] == ["linkDown"]
    assert [m.tag for m in list_messages(db, 1, worst=3)] == ["PLATFORM-2-PS_FAIL", "linkDown"]
    assert [m.tag for m in list_messages(db, 1, category=POWER)] == ["PLATFORM-2-PS_FAIL"]
    assert [m.tag for m in list_messages(db, 1, since=1500.0)] == [
        "PLATFORM-2-PS_FAIL",
        "linkDown",
    ]
    assert [m.tag for m in list_messages(db, 1, search="ethernet1/7")] == ["linkDown"]
    assert [m.tag for m in list_messages(db, 1, search="PS_FAIL")] == ["PLATFORM-2-PS_FAIL"]
    # A search is text, not a pattern.
    assert list_messages(db, 1, search="100%") != []
    assert list_messages(db, 1, search="1%") == []
    assert list_messages(db, 1, search="Ethernet1/_") == []
    assert list_messages(db, 1, limit=1)[0].tag == "PLATFORM-2-PS_FAIL"


def test_old_messages_and_the_excess_are_purged(
    db: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = 100 * 86400.0
    store_messages(db, _rows(2, at=now - 20 * 86400) + _rows(5, at=now - 60))
    assert purge_messages(db, now) == 2
    assert count_messages(db, 1) == 5
    monkeypatch.setattr(switch_messages, "MAX_ROWS", 3)
    assert purge_messages(db, now) == 2
    assert [m.text for m in list_messages(db, 1)] == [
        "Interface Ethernet1/4 is up",
        "Interface Ethernet1/3 is up",
        "Interface Ethernet1/2 is up",
    ]
