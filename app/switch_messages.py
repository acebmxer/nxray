"""Messages the switch sends on its own: syslog lines and SNMP traps (#189).

NXray reads the switch once a minute, so a link that flapped between two reads, or
a power supply that failed a moment ago, is noticed late or never. The switch can
tell NXray at once: it sends a syslog line for each event it logs and, when asked,
an SNMP trap. This module is the part that needs no network:

- ``decode_syslog`` and ``decode_trap``: pure, bounds-checked decoders, so a damaged or
  hostile datagram is refused with ``MessageError``, never trusted. Syslog is read the
  way NX-OS writes it (``<189>2026 Dec 18 10:00:00 name %ETHPORT-5-IF_UP: Interface
  Ethernet1/5 is up``), RFC 3164 and RFC 5424 lines too. A trap is SNMP version 1 or 2c
  (BER, RFC 3416); version 3 is refused.
- ``category_of``: which of the kinds the Settings page can act on a message is
  (``LINK``, ``POWER``, ``FAN``, ``TEMPERATURE``, ``CONFIG``).
- The settings (``message_settings``, one row) and the stored messages
  (``switch_messages``), kept ``KEEP_DAYS`` days and at most ``MAX_ROWS`` for a switch.

The sockets, and what a matching message does, are in ``app/message_listener.py``.
Nothing here changes the switch.
"""

from __future__ import annotations

import ipaddress
import re
import secrets
import sqlite3
import string
from collections.abc import Sequence
from dataclasses import dataclass

from app.crypto import DecryptionError, decrypt, encrypt

SYSLOG = "syslog"
TRAP = "trap"
SOURCES = {SYSLOG: "Syslog", TRAP: "SNMP trap"}

DEFAULT_SYSLOG_PORT = 5514
DEFAULT_TRAP_PORT = 1162

KEEP_DAYS = 14
MAX_ROWS = 50000
# The most of one message that is kept, and the most of a datagram that is read.
TEXT_MAX = 1000
DATAGRAM_MAX = 8192
LIST_LIMIT = 500

# The kinds of message the Settings page can raise an alert and a read of the switch for.
LINK = "link"
POWER = "power"
FAN = "fan"
TEMPERATURE = "temperature"
CONFIG = "config"
CATEGORIES = {
    LINK: "A link went down or came up",
    POWER: "A power supply",
    FAN: "A fan",
    TEMPERATURE: "A temperature",
    CONFIG: "The configuration was changed",
}

SEVERITIES = (
    "emergency",
    "alert",
    "critical",
    "error",
    "warning",
    "notice",
    "informational",
    "debug",
)


class MessageError(ValueError):
    """A datagram that is not a message NXray can use; the text says why."""


@dataclass(frozen=True)
class Message:
    """One received message. ``severity`` is 0 (emergency) to 7 (debug); ``tag`` is the
    switch's ``FACILITY-SEVERITY-MNEMONIC`` of a syslog line, the trap's name for a trap;
    ``category`` is "" or one of ``CATEGORIES``."""

    source: str
    severity: int
    tag: str
    text: str
    category: str = ""


@dataclass(frozen=True)
class Trap:
    """A decoded trap: the community it carried, and what it says."""

    community: str
    message: Message


# ---- syslog -------------------------------------------------------------------------

_PRIORITY = re.compile(r"<(\d{1,3})>")
# NX-OS and IOS tags: %FACILITY-SEVERITY-MNEMONIC, now and then with "(sub)" after it.
_TAG = re.compile(r"%([A-Z][A-Z0-9_]*)-([0-7])-([A-Z][A-Z0-9_]*)(?:\([^)]*\))?:?\s*")
_RFC5424 = re.compile(r"1 (\S+) (\S+) (\S+) (\S+) (\S+) (-|(?:\[[^\]]*\])+) ?(.*)", re.DOTALL)
# A BSD or NX-OS time stamp at the start: "Dec 18 10:00:00", "2026 Dec 18 10:00:00".
_STAMP = re.compile(
    r"(?:\d{4} )?[A-Z][a-z]{2} +\d{1,2} (?:\d{4} )?\d\d:\d\d:\d\d(?:\.\d+)?(?: ?[A-Z]{2,5})?:? "
)
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_CONFIG_USER = re.compile(r"\bby (\S+) on\b")


def _clean(text: str) -> str:
    return " ".join(_CONTROL.sub(" ", text).split())[:TEXT_MAX]


def decode_syslog(data: bytes) -> Message:
    """A syslog datagram as a message. Raises ``MessageError`` for one that is empty or
    too long. The sender's clock and host name are not kept: when NXray received it is
    what counts."""
    if not data or len(data) > DATAGRAM_MAX:
        raise MessageError("not a syslog message")
    line = data.decode("utf-8", "replace").strip("\x00\r\n\t ")
    severity = 5
    found = _PRIORITY.match(line)
    if found:
        priority = int(found.group(1))
        if priority > 191:
            raise MessageError("not a syslog message")
        severity = priority & 7
        line = line[found.end() :]
    tag = _TAG.search(line)
    if tag:
        text = _clean(line[tag.end() :])
        return Message(
            SYSLOG, int(tag.group(2)), f"{tag.group(1)}-{tag.group(2)}-{tag.group(3)}", text
        )
    structured = _RFC5424.fullmatch(line)
    if structured:
        line = structured.group(7)
    else:
        stamp = _STAMP.match(line.lstrip(": "))
        if stamp:
            line = line.lstrip(": ")[stamp.end() :]
    text = _clean(line)
    if not text:
        raise MessageError("an empty syslog message")
    return Message(SYSLOG, severity, "", text)


_MNEMONIC = r"^[A-Z0-9_]+-\d-(?:[A-Z0-9_]*_)?"
_PATTERNS = (
    (CONFIG, re.compile(r"^VSHD-\d-VSHD_SYSLOG_CONFIG_I$")),
    (
        LINK,
        re.compile(
            r"^ETHPORT-\d-IF_(?:UP|DOWN|ADMIN_UP|ADMIN_DOWN)(?:_|$)"
            r"|^ETH_PORT_CHANNEL-\d-PORT_(?:UP|DOWN)$"
        ),
    ),
    (FAN, re.compile(_MNEMONIC + r"FAN(?:S|TRAY)?(?:_|$)")),
    (POWER, re.compile(_MNEMONIC + r"(?:PS|PSU|POWER|PWR)(?:_|$)")),
    (TEMPERATURE, re.compile(_MNEMONIC + r"(?:TEMP|TEMPERATURE|OVERTEMP|THERMAL|OVERHEAT)(?:_|$)")),
)


def category_of(message: Message, own_users: Sequence[str] = ()) -> str:
    """Which kind of message this is ("" for none). A configuration change made by one of
    ``own_users`` (the account NXray reads the switch with, which the switch logs for the
    reads it makes too) is not a change anybody needs telling about."""
    if message.source == TRAP:
        return message.category
    for category, pattern in _PATTERNS:
        if pattern.search(message.tag):
            if category == CONFIG:
                who = _CONFIG_USER.search(message.text)
                if who and who.group(1) in own_users:
                    return ""
            return category
    return ""


def with_category(message: Message, own_users: Sequence[str] = ()) -> Message:
    """``message`` with its ``category`` worked out."""
    category = category_of(message, own_users)
    return (
        message
        if category == message.category
        else Message(message.source, message.severity, message.tag, message.text, category)
    )


# ---- SNMP traps ---------------------------------------------------------------------

_INTEGER, _OCTETS, _NULL, _OID = 0x02, 0x04, 0x05, 0x06
_SEQUENCE = 0x30
_IPADDRESS, _COUNTER32, _GAUGE32 = 0x40, 0x41, 0x42
_TIMETICKS, _OPAQUE, _COUNTER64 = 0x43, 0x44, 0x46
_TRAP_V1, _INFORM, _TRAP_V2 = 0xA4, 0xA6, 0xA7
MAX_VARBINDS = 64
_MAX_ARCS = 128

SNMP_TRAP_OID = "1.3.6.1.6.3.1.1.4.1.0"
SYS_UP_TIME = "1.3.6.1.2.1.1.3.0"
_SNMP_TRAPS = "1.3.6.1.6.3.1.1.5"
_CISCO = "1.3.6.1.4.1.9.9"

# Trap OID -> (name, severity, category). The names are from the MIBs the switch sends
# them from (SNMPv2-MIB, IF-MIB, CISCO-ENTITY-FRU-CONTROL-MIB, CISCO-ENTITY-SENSOR-MIB,
# CISCO-CONFIG-MAN-MIB, CISCO-IF-EXTENSION-MIB); a trap not listed is shown by its OID.
TRAPS = {
    f"{_SNMP_TRAPS}.1": ("coldStart", 4, ""),
    f"{_SNMP_TRAPS}.2": ("warmStart", 4, ""),
    f"{_SNMP_TRAPS}.3": ("linkDown", 3, LINK),
    f"{_SNMP_TRAPS}.4": ("linkUp", 5, LINK),
    f"{_SNMP_TRAPS}.5": ("authenticationFailure", 4, ""),
    f"{_CISCO}.276.0.1": ("cieLinkDown", 3, LINK),
    f"{_CISCO}.276.0.2": ("cieLinkUp", 5, LINK),
    f"{_CISCO}.117.2.0.2": ("cefcPowerStatusChange", 4, POWER),
    f"{_CISCO}.117.2.0.3": ("cefcFRUInserted", 5, ""),
    f"{_CISCO}.117.2.0.4": ("cefcFRURemoved", 4, ""),
    f"{_CISCO}.117.2.0.6": ("cefcFanTrayStatusChange", 4, FAN),
    f"{_CISCO}.117.2.0.7": ("cefcPowerSupplyOutputChange", 4, POWER),
    f"{_CISCO}.91.2.0.1": ("entSensorThresholdNotification", 4, TEMPERATURE),
    f"{_CISCO}.43.2.0.1": ("ciscoConfigManEvent", 5, CONFIG),
    f"{_CISCO}.43.2.0.2": ("ccmCLIRunningConfigChanged", 5, CONFIG),
}
# The generic traps of SNMP version 1, by number.
_V1_GENERIC = (
    f"{_SNMP_TRAPS}.1",
    f"{_SNMP_TRAPS}.2",
    f"{_SNMP_TRAPS}.3",
    f"{_SNMP_TRAPS}.4",
    f"{_SNMP_TRAPS}.5",
)
# What the values a trap carries are called, by the OID before the index.
_NAMES = {
    "1.3.6.1.2.1.2.2.1.1": "ifIndex",
    "1.3.6.1.2.1.2.2.1.2": "interface",
    "1.3.6.1.2.1.2.2.1.7": "admin",
    "1.3.6.1.2.1.2.2.1.8": "oper",
    "1.3.6.1.2.1.31.1.1.1.1": "interface",
    "1.3.6.1.2.1.47.1.1.1.1.2": "entity",
    "1.3.6.1.2.1.47.1.1.1.1.7": "entity",
    f"{_CISCO}.117.1.1.2.1.2": "powerStatus",
    f"{_CISCO}.117.1.1.2.1.4": "fanStatus",
    f"{_CISCO}.91.1.1.1.1.4": "sensorValue",
    f"{_CISCO}.43.1.1.6.1.3": "source",
    f"{_CISCO}.43.1.1.6.1.4": "command",
}
_STATUS_WORDS = {"1": "up", "2": "down", "3": "testing"}
_STATUS_NAMES = ("admin", "oper")


@dataclass(frozen=True)
class _Value:
    tag: int
    data: bytes


def _length(data: bytes, pos: int, end: int) -> tuple[int, int]:
    """The length at ``pos`` and where the value starts."""
    if pos >= end:
        raise MessageError("a trap cut short")
    first = data[pos]
    pos += 1
    if first < 0x80:
        size = first
    else:
        count = first & 0x7F
        if count == 0 or count > 4 or pos + count > end:
            raise MessageError("a trap with a length NXray does not read")
        size = int.from_bytes(data[pos : pos + count], "big")
        pos += count
    if pos + size > end:
        raise MessageError("a trap cut short")
    return size, pos


def _items(data: bytes, start: int, end: int) -> list[_Value]:
    """The values (tag, content) one after another in ``data[start:end]``."""
    found: list[_Value] = []
    pos = start
    while pos < end:
        tag = data[pos]
        if tag & 0x1F == 0x1F:
            raise MessageError("a trap with a tag NXray does not read")
        size, begin = _length(data, pos + 1, end)
        found.append(_Value(tag, data[begin : begin + size]))
        pos = begin + size
        if len(found) > MAX_VARBINDS * 2 + 8:
            raise MessageError("a trap with too many parts")
    return found


def _contents(value: _Value, tag: int, what: str) -> list[_Value]:
    if value.tag != tag:
        raise MessageError(f"a trap with no {what}")
    return _items(value.data, 0, len(value.data))


def _integer(value: _Value) -> int:
    if value.tag != _INTEGER or not 1 <= len(value.data) <= 8:
        raise MessageError("a trap with a number NXray does not read")
    return int.from_bytes(value.data, "big", signed=True)


def _oid(raw: bytes) -> str:
    if not raw or len(raw) > 2 * _MAX_ARCS:
        raise MessageError("a trap with an object identifier NXray does not read")
    arcs: list[int] = []
    number = 0
    for index, byte in enumerate(raw):
        number = (number << 7) | (byte & 0x7F)
        if byte & 0x80:
            if index == len(raw) - 1:
                raise MessageError("a trap with an object identifier cut short")
            continue
        if not arcs:
            first = min(number // 40, 2)
            arcs.extend((first, number - 40 * first))
        else:
            arcs.append(number)
        number = 0
    return ".".join(str(arc) for arc in arcs)


def _show(value: _Value) -> str:
    """A value a trap carries, as text."""
    tag, raw = value.tag, value.data
    if tag == _INTEGER:
        return str(_integer(value))
    if tag in (_COUNTER32, _GAUGE32, _TIMETICKS, _COUNTER64):
        return str(int.from_bytes(raw[:8], "big"))
    if tag == _OID:
        return _oid(raw)
    if tag == _IPADDRESS and len(raw) == 4:
        return str(ipaddress.IPv4Address(raw))
    if tag == _NULL:
        return ""
    if tag in (_OCTETS, _OPAQUE):
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw.hex()
        return text if text.isprintable() else raw.hex()
    return raw.hex()


def _name_of(oid: str) -> tuple[str, str]:
    """(what the value is called, its index) for the OID of a value in a trap."""
    for prefix, name in _NAMES.items():
        if oid.startswith(prefix + "."):
            return name, oid[len(prefix) + 1 :]
    return oid, ""


def _trap_text(name: str, varbinds: Sequence[tuple[str, _Value]]) -> str:
    parts = []
    for oid, value in varbinds:
        if oid in (SNMP_TRAP_OID, SYS_UP_TIME):
            continue
        label, _index = _name_of(oid)
        shown = _show(value)
        if label in _STATUS_NAMES:
            shown = _STATUS_WORDS.get(shown, shown)
        parts.append(f"{label} {shown}".strip())
    return _clean("; ".join([name, *parts]))


def decode_trap(data: bytes) -> Trap:
    """An SNMP version 1 or 2c trap datagram. Raises ``MessageError`` for anything else,
    version 3 and informs included (an inform wants an answer NXray does not give)."""
    if not data or len(data) > DATAGRAM_MAX:
        raise MessageError("not an SNMP message")
    outer = _items(data, 0, len(data))
    if len(outer) != 1:
        raise MessageError("not an SNMP message")
    parts = _contents(outer[0], _SEQUENCE, "message")
    if len(parts) != 3 or parts[1].tag != _OCTETS:
        raise MessageError("not an SNMP message")
    version = _integer(parts[0])
    if version not in (0, 1):
        raise MessageError("an SNMP version NXray does not read (only 1 and 2c)")
    community = parts[1].data.decode("utf-8", "replace")
    pdu = parts[2]
    if pdu.tag == _INFORM:
        raise MessageError("an SNMP inform, which NXray does not answer: send traps")
    fields = _items(pdu.data, 0, len(pdu.data))
    if version == 0:
        if pdu.tag != _TRAP_V1 or len(fields) != 6:
            raise MessageError("not an SNMP trap")
        enterprise, generic, specific = _show(fields[0]), _integer(fields[2]), _integer(fields[3])
        bindings = fields[5]
        oid = (
            _V1_GENERIC[generic]
            if 0 <= generic < len(_V1_GENERIC)
            else f"{enterprise}.0.{specific}"
        )
    else:
        if pdu.tag != _TRAP_V2 or len(fields) != 4:
            raise MessageError("not an SNMP trap")
        bindings = fields[3]
        oid = ""
    varbinds: list[tuple[str, _Value]] = []
    rows = _contents(bindings, _SEQUENCE, "list of values")
    if len(rows) > MAX_VARBINDS:
        raise MessageError("a trap with too many values")
    for row in rows:
        pair = _contents(row, _SEQUENCE, "value")
        if len(pair) != 2 or pair[0].tag != _OID:
            raise MessageError("a trap with a value NXray does not read")
        name = _oid(pair[0].data)
        if name == SNMP_TRAP_OID and pair[1].tag == _OID:
            oid = _oid(pair[1].data)
        varbinds.append((name, pair[1]))
    if not oid:
        raise MessageError("a trap that names no event")
    known = TRAPS.get(oid)
    name, severity, category = known if known else (oid, 6, "")
    return Trap(community, Message(TRAP, severity, name, _trap_text(name, varbinds), category))


# ---- the settings -------------------------------------------------------------------


class MessageSettingsError(ValueError):
    """A value typed on the Settings page that cannot be used; the text says why."""


@dataclass(frozen=True)
class MessageSettings:
    """Whether NXray listens, where, and what a message may start. The community is only
    said to exist, never shown."""

    syslog_on: bool = False
    syslog_port: int = DEFAULT_SYSLOG_PORT
    traps_on: bool = False
    traps_port: int = DEFAULT_TRAP_PORT
    has_community: bool = False
    acts: frozenset[str] = frozenset()

    @property
    def listening_any(self) -> bool:
        return self.syslog_on or self.traps_on


def load_message_settings(conn: sqlite3.Connection) -> MessageSettings:
    row = conn.execute("SELECT * FROM message_settings WHERE id = 1").fetchone()
    if row is None:
        return MessageSettings()
    return MessageSettings(
        syslog_on=bool(row["syslog_on"]),
        syslog_port=row["syslog_port"],
        traps_on=bool(row["traps_on"]),
        traps_port=row["traps_port"],
        has_community=bool(row["community_encrypted"]),
        acts=frozenset(c for c in CATEGORIES if row[f"act_{c}"]),
    )


def trap_community(conn: sqlite3.Connection, secret_key: str) -> str:
    """The community a trap must carry, "" when there is none (or the key changed)."""
    row = conn.execute("SELECT community_encrypted FROM message_settings WHERE id = 1").fetchone()
    if row is None or not row["community_encrypted"]:
        return ""
    try:
        return decrypt(row["community_encrypted"], secret_key)
    except DecryptionError:
        return ""


def new_community() -> str:
    """A community nobody would guess: 24 letters and digits, the first a letter."""
    letters = string.ascii_letters
    return secrets.choice(letters) + "".join(
        secrets.choice(letters + string.digits) for _ in range(23)
    )


_COMMUNITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{3,31}")


def _port(text: str, what: str) -> int:
    if not text.strip().isdigit() or not 1 <= int(text) <= 65535:
        raise MessageSettingsError(f"{what} port is a number from 1 to 65535")
    return int(text)


def save_message_settings(
    conn: sqlite3.Connection, secret_key: str, form: dict[str, str]
) -> MessageSettings:
    """Check the Settings page's form and keep it. ``community`` empty keeps the one there
    is (a first one is made when traps are turned on and there is none). Raises
    ``MessageSettingsError`` with nothing stored."""
    syslog_on = form.get("syslog_on") == "on"
    traps_on = form.get("traps_on") == "on"
    syslog_port = _port(form.get("syslog_port", ""), "The syslog")
    traps_port = _port(form.get("traps_port", ""), "The SNMP trap")
    if syslog_on and traps_on and syslog_port == traps_port:
        raise MessageSettingsError("Syslog and SNMP traps need different ports")
    row = conn.execute("SELECT community_encrypted FROM message_settings WHERE id = 1").fetchone()
    stored = row["community_encrypted"] if row else ""
    typed = form.get("community", "").strip()
    if typed:
        if not _COMMUNITY.fullmatch(typed):
            raise MessageSettingsError(
                "The community is 4 to 32 letters, digits, '.', '_' or '-', starting with a "
                "letter or digit"
            )
        stored = encrypt(typed, secret_key)
    elif traps_on and not stored:
        stored = encrypt(new_community(), secret_key)
    acts = {category: int(form.get(f"act_{category}") == "on") for category in CATEGORIES}
    conn.execute(
        "UPDATE message_settings SET syslog_on = ?, syslog_port = ?, traps_on = ?, "
        "traps_port = ?, community_encrypted = ?, act_link = ?, act_power = ?, act_fan = ?, "
        "act_temperature = ?, act_config = ? WHERE id = 1",
        (
            int(syslog_on),
            syslog_port,
            int(traps_on),
            traps_port,
            stored,
            acts[LINK],
            acts[POWER],
            acts[FAN],
            acts[TEMPERATURE],
            acts[CONFIG],
        ),
    )
    conn.commit()
    return load_message_settings(conn)


# ---- what was received --------------------------------------------------------------


@dataclass(frozen=True)
class StoredMessage:
    id: int
    at: float
    source: str
    severity: int
    tag: str
    text: str
    category: str

    @property
    def source_label(self) -> str:
        return SOURCES.get(self.source, self.source)

    @property
    def severity_label(self) -> str:
        return SEVERITIES[self.severity] if 0 <= self.severity <= 7 else str(self.severity)


def store_messages(conn: sqlite3.Connection, rows: Sequence[tuple[int, float, Message]]) -> None:
    """Keep received messages: (switch id, when NXray received it, the message)."""
    conn.executemany(
        "INSERT INTO switch_messages (switch_id, at, source, severity, tag, text, category) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (switch_id, at, m.source, m.severity, m.tag, m.text, m.category)
            for switch_id, at, m in rows
        ],
    )
    conn.commit()


def purge_messages(conn: sqlite3.Connection, now: float, keep_days: int = KEEP_DAYS) -> int:
    """Delete messages older than ``keep_days`` and, for each switch, all but the newest
    ``MAX_ROWS``. Returns how many went."""
    removed = conn.execute(
        "DELETE FROM switch_messages WHERE at < ?", (now - keep_days * 86400,)
    ).rowcount
    for (switch_id,) in conn.execute(
        "SELECT switch_id FROM switch_messages GROUP BY switch_id HAVING COUNT(*) > ?",
        (MAX_ROWS,),
    ).fetchall():
        removed += conn.execute(
            "DELETE FROM switch_messages WHERE switch_id = ? AND id <= "
            "(SELECT id FROM switch_messages WHERE switch_id = ? ORDER BY id DESC "
            "LIMIT 1 OFFSET ?)",
            (switch_id, switch_id, MAX_ROWS),
        ).rowcount
    conn.commit()
    return removed


def list_messages(
    conn: sqlite3.Connection,
    switch_id: int,
    *,
    source: str = "",
    worst: int | None = None,
    category: str = "",
    since: float = 0.0,
    search: str = "",
    limit: int = LIST_LIMIT,
) -> list[StoredMessage]:
    """A switch's messages, newest first. ``worst`` keeps those of that severity number or
    lower (more urgent); ``search`` those whose tag or text contains it."""
    where = ["switch_id = ?", "at >= ?"]
    args: list[object] = [switch_id, since]
    if source in SOURCES:
        where.append("source = ?")
        args.append(source)
    if worst is not None:
        where.append("severity <= ?")
        args.append(worst)
    if category in CATEGORIES:
        where.append("category = ?")
        args.append(category)
    if search:
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        where.append("(text LIKE ? ESCAPE '\\' OR tag LIKE ? ESCAPE '\\')")
        args.extend((f"%{escaped}%", f"%{escaped}%"))
    rows = conn.execute(
        "SELECT id, at, source, severity, tag, text, category FROM switch_messages WHERE "
        + " AND ".join(where)
        + " ORDER BY id DESC LIMIT ?",
        (*args, limit),
    ).fetchall()
    return [StoredMessage(**dict(row)) for row in rows]


def count_messages(conn: sqlite3.Connection, switch_id: int) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM switch_messages WHERE switch_id = ?", (switch_id,)
    ).fetchone()
    return int(row[0])
