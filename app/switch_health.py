"""The Health check page: common weak settings, each with where to fix it (#190).

Ten checks read what NXray can already read, change nothing, and give each a
status: **pass**, **warning**, **fail**, or **unknown** when the switch would
not show what the check needs (a role that may not read the configuration). Each
carries one line on why it matters and a link to the NXray page that changes it.

The checks are plain functions of one ``Reading`` (the configuration text, the
saved configuration, the NTP servers, the features, the ports and the NXray
admins), so the page, the background refresh and the tests all share them.

**What the checks mean** (decided in #190, see ``docs/health-check.md``):

- *fail*: the switch is open to a known risk, or its clock cannot be trusted
  (no NTP server, Telnet on, a default SNMP community, password strength
  checking off);
- *warning*: a good habit is missing (no logging server, configuration not
  saved, no banner, unused ports left on, no spanning-tree root, an NXray admin
  without two-factor, an NTP server set that the clock does not follow yet).

**The Dashboard count.** The history sampler (``app/history.py``) already reads
the running configuration and the ports every minute. At most every
``REFRESH_SECONDS`` it makes one more read (NTP, features, the saved
configuration), runs the checks and stores the totals (``store_summary``); the
Dashboard's Needs attention box shows a line when ``failing`` is above zero.
Opening the Health check page runs the checks fresh and stores the totals too.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.config_tools import config_diff, diff_counts
from app.features import feature_states
from app.nxapi import NxapiClient, NxapiCommandError
from app.ports import Port, load_ports
from app.spanning_tree import parse_stp_config
from app.switch_admin import (
    CONFIG_COMMAND,
    NTP_COMMAND,
    AdminConfig,
    NtpPeer,
    parse_admin_config,
    parse_ntp_status,
)
from app.users import User

PASS = "pass"
WARNING = "warning"
FAIL = "fail"
UNKNOWN = "unknown"
STATUS_LABELS = {PASS: "Pass", WARNING: "Warning", FAIL: "Fail", UNKNOWN: "Could not check"}

# The background refresh reads the switch for the Dashboard's count at most this often.
REFRESH_SECONDS = 900

# SNMP community names that everyone tries first; any one of them is a fail.
DEFAULT_COMMUNITIES = frozenset(
    {
        "public",
        "private",
        "community",
        "cisco",
        "snmp",
        "snmpd",
        "admin",
        "default",
        "read",
        "write",
    }
)
# SNMP groups that can change the switch.
WRITE_GROUPS = frozenset({"network-admin", "vdc-admin"})
# How many ports a line names before it says "and N more".
LISTED_PORTS = 6
# The VLAN every port is in until someone moves it.
DEFAULT_VLAN = "1"

SHOW_FEATURE = "show feature"


@dataclass
class Reading:
    """What the checks look at. ``None`` means the switch would not show it."""

    running: str | None = None
    startup: str | None = None
    ntp: list[NtpPeer] | None = None
    features: dict[str, bool] | None = None
    ports: list[Port] | None = None
    # NXray accounts that are admins and not disabled, as (name, has two-factor on).
    admins: list[tuple[str, bool]] = field(default_factory=list)


@dataclass(frozen=True)
class Check:
    """One line of the page: what was looked at, how it came out, and where to fix it."""

    key: str
    title: str
    why: str
    status: str
    found: str
    href: str
    link_text: str

    @property
    def label(self) -> str:
        return STATUS_LABELS[self.status]


@dataclass(frozen=True)
class Summary:
    """The totals the Dashboard shows, and what failed, as stored."""

    checked_at: float
    failing: int
    warning: int
    unknown: int
    failed_titles: tuple[str, ...]


def _check(
    key: str,
    title: str,
    why: str,
    href: str,
    link_text: str,
    status: str,
    found: str,
) -> Check:
    return Check(key, title, why, status, found, href, link_text)


def _ports_named(names: Sequence[str]) -> str:
    shown = ", ".join(names[:LISTED_PORTS])
    more = len(names) - LISTED_PORTS
    return f"{shown} and {more} more" if more > 0 else shown


def _plural(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def _needs_config(reading: Reading) -> AdminConfig | None:
    return parse_admin_config(reading.running) if reading.running is not None else None


_CANNOT_READ_CONFIG = "NXray's switch account may not read the running configuration."


def check_ntp(reading: Reading, config: AdminConfig | None) -> Check:
    args = (
        "ntp",
        "NTP is set and the clock follows it",
        "Without a time source the logs, certificates and every time NXray shows are wrong.",
        "/switch-admin",
        "Switch admin",
    )
    peers = reading.ntp
    servers = len(config.ntp_servers) if config is not None else None
    followed = [peer for peer in peers or [] if peer.synced]
    if followed:
        return _check(*args, PASS, f"The clock follows {followed[0].address}.")
    if peers is None and servers is None:
        return _check(*args, UNKNOWN, "The switch would not show its NTP servers.")
    if not peers and not servers:
        return _check(*args, FAIL, "No NTP server is set.")
    return _check(
        *args,
        WARNING,
        f"{_plural(len(peers or []) or servers or 0, 'NTP server is', 'NTP servers are')} set "
        "but the clock follows none of them yet.",
    )


def check_logging(reading: Reading, config: AdminConfig | None) -> Check:
    args = (
        "logging",
        "A logging server is set",
        "The switch keeps only its own recent log, and loses it at a restart.",
        "/switch-admin",
        "Switch admin",
    )
    if config is None:
        return _check(*args, UNKNOWN, _CANNOT_READ_CONFIG)
    if config.log_servers:
        return _check(*args, PASS, f"Logs go to {config.log_servers[0]['address']}.")
    return _check(*args, WARNING, "No logging server is set.")


def check_telnet(reading: Reading, config: AdminConfig | None) -> Check:
    args = (
        "telnet",
        "Telnet is off",
        "Telnet sends passwords unencrypted. SSH does the same job safely.",
        "/features",
        "Features",
    )
    if reading.features is not None and "telnetServer" in reading.features:
        on = reading.features["telnetServer"]
    elif reading.running is not None:
        on = any(line.strip() == "feature telnet" for line in reading.running.splitlines())
    else:
        return _check(*args, UNKNOWN, "The switch would not show its features.")
    return _check(*args, FAIL, "Telnet is on.") if on else _check(*args, PASS, "Telnet is off.")


def check_snmp(reading: Reading, config: AdminConfig | None) -> Check:
    args = (
        "snmp",
        "SNMP communities are not default or open",
        "An SNMP community is a password sent in the clear; the default ones are tried first.",
        "/switch-admin",
        "Switch admin",
    )
    if config is None:
        return _check(*args, UNKNOWN, _CANNOT_READ_CONFIG)
    if not config.communities:
        return _check(*args, PASS, "No SNMP version 1 or 2c community is set.")
    weak = [name for name, _group in config.communities if name.lower() in DEFAULT_COMMUNITIES]
    if weak:
        return _check(
            *args, FAIL, f"The community {weak[0]} is one everyone tries; set a private name."
        )
    writable = [name for name, group in config.communities if group in WRITE_GROUPS]
    if writable:
        return _check(
            *args, WARNING, f"The community {writable[0]} can change the switch, not only read it."
        )
    return _check(
        *args,
        PASS,
        f"{_plural(len(config.communities), 'community is', 'communities are')} set, "
        "none a default name or able to change the switch.",
    )


def check_saved(reading: Reading, config: AdminConfig | None) -> Check:
    args = (
        "saved",
        "The configuration is saved",
        "A restart brings back the saved configuration; anything unsaved is lost.",
        "/config",
        "Config",
    )
    if reading.running is None or reading.startup is None:
        return _check(*args, UNKNOWN, "The switch would not show its saved configuration.")
    removed, added = diff_counts(config_diff(reading.startup, reading.running))
    if not removed and not added:
        return _check(*args, PASS, "The running and saved configurations are the same.")
    return _check(
        *args,
        WARNING,
        f"The running configuration differs from the saved one by {removed + added} "
        f"line{'' if removed + added == 1 else 's'}.",
    )


def check_banner(reading: Reading, config: AdminConfig | None) -> Check:
    args = (
        "banner",
        "A login banner is set",
        "A banner states who may use the switch, which matters if anyone has to act on a break-in.",
        "/switch-admin",
        "Switch admin",
    )
    if config is None:
        return _check(*args, UNKNOWN, _CANNOT_READ_CONFIG)
    if config.banner:
        return _check(*args, PASS, "A message of the day is set.")
    return _check(*args, WARNING, "No login banner is set.")


def check_password_rules(reading: Reading, config: AdminConfig | None) -> Check:
    args = (
        "passwords",
        "Passwords must be strong",
        "With the strength check off the switch accepts passwords such as 123456.",
        "/system-settings",
        "Switch-wide settings",
    )
    if reading.running is None:
        return _check(*args, UNKNOWN, _CANNOT_READ_CONFIG)
    off = any(line.strip() == "no password strength-check" for line in reading.running.splitlines())
    if off:
        return _check(*args, FAIL, "The password strength check is off.")
    return _check(*args, PASS, "The switch checks that a password is strong.")


def check_unused_ports(reading: Reading, config: AdminConfig | None) -> Check:
    args = (
        "ports",
        "Unused ports are shut down and parked",
        "A port with nothing plugged in is an open door; shut, it is not, and out of VLAN 1 "
        "a device plugged in later joins nothing.",
        "/ports",
        "Ports",
    )
    if reading.ports is None:
        return _check(*args, UNKNOWN, "The switch would not show its ports.")
    unused = [port for port in reading.ports if not port.up]
    left_on = [port.name for port in unused if port.admin_up]
    unparked = [
        port.name
        for port in unused
        if not port.admin_up and port.vlan == DEFAULT_VLAN and port.mode != "trunk"
    ]
    if not left_on and not unparked:
        return _check(
            *args,
            PASS,
            f"{_plural(len(unused), 'unused port is', 'unused ports are')} shut down "
            "and none is in VLAN 1.",
        )
    parts = []
    if left_on:
        parts.append(
            f"{_plural(len(left_on), 'unused port is', 'unused ports are')} not shut down "
            f"({_ports_named(left_on)})"
        )
    if unparked:
        parts.append(
            f"{_plural(len(unparked), 'shut port is', 'shut ports are')} still in "
            f"VLAN 1 ({_ports_named(unparked)})"
        )
    return _check(*args, WARNING, "; ".join(parts) + ".")


def check_spanning_tree(reading: Reading, config: AdminConfig | None) -> Check:
    args = (
        "stp",
        "A spanning-tree root is chosen",
        "Without a set priority the oldest switch in the network wins the root by chance.",
        "/spanning-tree",
        "Spanning tree",
    )
    if reading.running is None:
        return _check(*args, UNKNOWN, _CANNOT_READ_CONFIG)
    stp = parse_stp_config(reading.running)
    if any("priority" in values for values in stp.vlans.values()) or any(
        "priority" in values for values in stp.instances.values()
    ):
        return _check(*args, PASS, "A bridge priority is set.")
    return _check(*args, WARNING, "No bridge priority is set; every switch keeps the default.")


def check_two_factor(reading: Reading, config: AdminConfig | None) -> Check:
    args = (
        "two_factor",
        "Every NXray admin uses two-factor sign-in",
        "An admin can change the switch; a stolen password alone should not be enough.",
        "/account",
        "Account",
    )
    without = [name for name, enabled in reading.admins if not enabled]
    if not without:
        return _check(*args, PASS, "Every admin account has two-factor sign-in on.")
    return _check(
        *args,
        WARNING,
        f"{_plural(len(without), 'admin has', 'admins have')} no two-factor sign-in: "
        f"{', '.join(without[:LISTED_PORTS])}.",
    )


CHECKS = (
    check_ntp,
    check_logging,
    check_telnet,
    check_snmp,
    check_saved,
    check_banner,
    check_password_rules,
    check_unused_ports,
    check_spanning_tree,
    check_two_factor,
)


def run_checks(reading: Reading) -> list[Check]:
    """Every check, in the order the page lists them."""
    config = _needs_config(reading)
    return [check(reading, config) for check in CHECKS]


def summarize(checks: Sequence[Check], checked_at: float) -> Summary:
    """The totals of one run."""
    return Summary(
        checked_at=checked_at,
        failing=sum(1 for c in checks if c.status == FAIL),
        warning=sum(1 for c in checks if c.status == WARNING),
        unknown=sum(1 for c in checks if c.status == UNKNOWN),
        failed_titles=tuple(c.title for c in checks if c.status == FAIL),
    )


# ---- reading ------------------------------------------------------------------------


def admin_accounts(users: Sequence[User]) -> list[tuple[str, bool]]:
    """The admins that can sign in, as (name, has two-factor on)."""
    return [
        (user.username, user.totp_enabled) for user in users if user.is_admin and not user.disabled
    ]


def _optional_text(client: NxapiClient, command: str) -> str | None:
    try:
        return client.show_text(command)
    except NxapiCommandError:
        return None


def load_reading(
    client: NxapiClient,
    admins: list[tuple[str, bool]],
    running: str | None = None,
    ports: list[Port] | None = None,
) -> Reading:
    """Read what the checks need from the switch. ``running`` and ``ports`` are passed when
    the caller already has them (the sampler read both a moment ago). What the switch refuses
    is left ``None`` and the check that needs it says "could not check"."""
    if running is None:
        running = _optional_text(client, CONFIG_COMMAND)
    startup = _optional_text(client, "show startup-config")
    try:
        (ntp_body,) = client.show(NTP_COMMAND)
        peers: list[NtpPeer] | None = parse_ntp_status(ntp_body)
    except NxapiCommandError:
        peers = []  # a switch with no NTP servers may refuse the command
    try:
        (feature_body,) = client.show(SHOW_FEATURE)
        features: dict[str, bool] | None = feature_states(feature_body)
    except NxapiCommandError:
        features = None
    if ports is None:
        try:
            ports = load_ports(client)
        except NxapiCommandError:
            ports = None
    return Reading(running, startup, peers, features, ports, admins)


# ---- what the Dashboard shows -------------------------------------------------------


def store_summary(conn: sqlite3.Connection, switch_id: int, summary: Summary) -> None:
    """Keep the totals of the latest run for a switch."""
    conn.execute(
        "INSERT OR REPLACE INTO health_summary "
        "(switch_id, checked_at, failing, warning, unknown, failed_titles) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            switch_id,
            summary.checked_at,
            summary.failing,
            summary.warning,
            summary.unknown,
            "\n".join(summary.failed_titles),
        ),
    )
    conn.commit()


def load_summary(conn: sqlite3.Connection, switch_id: int) -> Summary | None:
    """The totals of the latest run for a switch; None before the first run."""
    row = conn.execute("SELECT * FROM health_summary WHERE switch_id = ?", (switch_id,)).fetchone()
    if row is None:
        return None
    titles = tuple(row["failed_titles"].split("\n")) if row["failed_titles"] else ()
    return Summary(row["checked_at"], row["failing"], row["warning"], row["unknown"], titles)


def refresh_due(conn: sqlite3.Connection, switch_id: int, now: float) -> bool:
    """Whether the background read for the Dashboard's count is due."""
    summary = load_summary(conn, switch_id)
    return summary is None or now - summary.checked_at >= REFRESH_SECONDS
