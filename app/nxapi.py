"""Client for Cisco NX-API (JSON-RPC over HTTPS).

This is the only module that talks to the switch. Everything else asks it to
run commands and receives parsed JSON bodies back.

NX-API is turned on with ``feature nxapi`` on the switch. It accepts CLI
commands at ``https://<switch>/ins`` as JSON-RPC 2.0 requests and answers
with the same structured data that ``<command> | json`` prints in an SSH
session.

The switch's HTTPS certificate is not checked. NX-API ships with a
self-signed certificate it generates itself, and NXray deliberately accepts
it: the traffic is still encrypted, but the switch's identity is not
verified. This is a project decision, not an oversight.

Read-only ``show`` commands go through ``show()``. The few configuration
commands NXray needs have their own methods (``create_user``,
``give_role``, ``delete_user``, ``configure_port``, ``configure_vlan``,
``delete_vlan``, ``configure_port_vlans``, ``configure_port_settings``,
``breakout_port``, ``join_port``, ``set_load_interval``, ``configure_sflow``,
``set_feature``,
``set_port_discovery``,
``set_mac_aging``, ``add_static_mac``, ``remove_static_mac``,
``clear_learned_macs``, ``join_port_channel``, ``leave_port_channel``,
``delete_port_channel``, ``configure_port_channel``, ``set_port_lacp``,
``set_lacp_system_priority``, ``configure_vlan_interface``,
``delete_vlan_interface``, ``set_interface_addresses``, ``reset_ports``,
``reset_port_channel``, ``save_config``), each building
its commands from checked values, so nothing that renders a page can change
the switch by accident and no caller can pass free text to the switch's
configuration.
"""

from __future__ import annotations

import contextlib
import ipaddress
import re
import threading
from collections.abc import Callable, Iterable
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

import httpx

from app.action_commands import DONT_ASK
from app.oui import is_group_mac, normalize_mac
from app.show_commands import ACTIONS, TROUBLESHOOT, step

# A hostname (RFC 1123 labels) or an IPv4/IPv6 literal. Anything else, such
# as a value with a path, scheme or credentials in it, is refused so the
# setting can never point the client at a URL other than the switch's /ins.
_HOSTNAME = re.compile(
    r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$"
)

# NX-API runs several commands in one "cli" call when they are separated by
# " ;". Refusing ";" and line breaks keeps one request entry equal to exactly
# one command, so a value that reaches show() cannot smuggle a second one in.
_FORBIDDEN_IN_COMMAND = re.compile(r"[;\r\n]")

# NX-OS user names: up to 28 characters. Stricter than NX-OS itself (which
# also allows + and =) so a name is always safe inside a command line.
_ACCOUNT_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9._-]{0,27}$")

# Only letters and digits: no character the NX-OS command line could read as
# a separator, a quote or a request for help ("?").
_SAFE_PASSWORD = re.compile(r"^[A-Za-z0-9]{8,64}$")

# The only role NXray creates its own account with.
ALLOWED_ROLES = frozenset({"network-operator"})

# The role that allows port and VLAN changes (app/port_changes.py builds it).
# The only role NXray ever adds to its account afterwards.
PORT_CHANGES_ROLE = "nxray-ports"

# The roles NXray gives the switch accounts of people (app/switch_accounts.py):
# viewer, operator (with nxray-ports) and admin. Never NXray's own account.
PERSON_ROLES = frozenset({"network-operator", "network-admin", PORT_CHANGES_ROLE})

# A front-panel port: Ethernet1/3, or a breakout port such as Ethernet1/49/2.
_PORT_NAME = re.compile(r"^Ethernet[0-9]{1,2}/[0-9]{1,3}(?:/[0-9]{1,2})?$")

# What NX-OS stores in a port description, found by trying them on the
# switch: printable ASCII up to 254 characters. NX-API refuses "?" and ";"
# anywhere in a request, and anything outside ASCII is silently cut off.
DESCRIPTION_MAX = 254
_DESCRIPTION = re.compile(r"^[\x20-\x7e]*$")

# VLAN numbers a port or the VLAN list can name. VLAN 1 always exists and
# cannot be deleted; NX-OS keeps a block at the top (3968-4094 unless changed
# on the switch) for itself and refuses to create those with its own message.
VLAN_MIN = 1
VLAN_MAX = 4094

# The highest VLAN that can have a VLAN interface NXray changes. NXray's role
# names the VLAN interfaces as one range, and NX-OS 9.3(16) stores that range
# as one line per VLAN interface: Vlan1-4094 took the switch minutes (NXray's
# SSH session timed out at Vlan3400) and NX-API stopped answering (issue #11).
# Vlan1-254 is 254 lines, a few seconds.
VLAN_INTERFACE_MAX = 254

# What NX-OS 9.3 stores as a VLAN name, found by trying them on the switch:
# no spaces ("% Invalid command"), and a name of 33 to 128 characters is
# accepted but silently not stored. NXray allows the plainest subset.
VLAN_NAME_MAX = 32
_VLAN_NAME = re.compile(r"^[A-Za-z0-9._-]{1,32}$")

# One item of a VLAN list as typed: "10" or "10-20".
_VLAN_LIST_ITEM = re.compile(r"^([0-9]{1,4})(?:-([0-9]{1,4}))?$")

# The two port modes NXray sets.
PORT_MODES = ("access", "trunk")

# Port settings (app/port_settings.py checks a form against the port first).
# Speeds are in Mb/s, as the switch's "speed" command takes them.
PORT_SPEEDS = ("auto", "100", "1000", "10000", "25000", "40000", "50000", "100000")
FEC_MODES = ("auto", "off", "fc-fec", "rs-fec", "rs-ieee", "rs-cons16")
ON_OFF = ("on", "off")
STORM_TYPES = ("broadcast", "multicast", "unicast")
STORM_ACTIONS = ("shutdown", "trap")
MTU_MIN = 576
MTU_MAX = 9216
# How a 100G port is split: four 10G or four 25G ports.
BREAKOUT_MAPS = ("10g-4x", "25g-4x")
# How many seconds the switch averages a port's In and Out rate over
# (``load-interval counter 1 <seconds>``). Cisco's NX-OS 9.3 Interfaces
# Configuration Guide for the Nexus 9000 gives 5 to 300 seconds; NXray offers
# a few steps of it, and ``no load-interval counter 1`` goes back to the
# switch's default of 30. Not yet tried on cisco-25gb: a value the switch does
# not take is refused by it, and the page says so.
LOAD_INTERVALS = (5, 10, 15, 30, 60, 120, 300)
DEFAULT_LOAD_INTERVAL = 30
# sFlow (``NxapiClient.configure_sflow``): one frame in every N is sampled.
# Cisco's NX-OS 9.3 System Management Configuration Guide gives 4096 to
# 1000000000 for the Nexus 9000, 4096 by default; NXray offers a few steps.
# Not yet tried on cisco-25gb.
SFLOW_SAMPLING_RATES = (4096, 8192, 16384, 32768, 65536)
SFLOW_DEFAULT_RATE = 4096
SFLOW_DEFAULT_PORT = 6343

# What may follow "feature": the commands ``feature ?`` lists on an
# N9K-C92160YC-X with NX-OS 9.3(16), with the two-word ones written out
# (``feature nv ?`` gives overlay). Left out: ``password`` (not a feature),
# ``license`` alone. ``ntp`` and ``signature-verification`` are accepted but
# ``show feature`` does not list them, so NXray cannot show whether they are on.
# ``show cli list`` also lists commands this model then refuses with a syntax
# error (poe, ofm, macsec, srv6, hardware-telemetry, frequency-synchronization,
# pong, mvpn, mpls ldp/evpn/oam) or "not supported" (pnp, netflow); tried one by one
# on cisco-25gb, 2026-11-13.
FEATURE_COMMANDS = frozenset(
    {
        "analytics", "bash-shell", "bfd", "bgp", "container-tracker", "dhcp", "dot1x", "eigrp",
        "epbr", "evb", "evmed", "fabric forwarding", "flexlink", "grpc", "hsrp", "imp",
        "interface-vlan", "isis", "itd", "lacp", "ldap", "license smart", "lldp",
        "mpls segment-routing", "mpls segment-routing traffic-engineering", "msdp", "nat",
        "nbm", "netconf", "ngmvpn", "ngoam", "ntp", "nv overlay", "nxapi", "nxsdk", "openflow",
        "ospf", "ospfv3", "pbr", "pim", "pim6", "port-security", "privilege", "private-vlan", "ptp",
        "restconf", "rip", "scheduler", "scp-server", "sflow", "sftp-server",
        "signature-verification", "sla responder", "sla sender", "sla twamp-server", "ssh",
        "tacacs+", "telemetry", "telnet", "tunnel", "tunnel-encryption", "udld", "vmtracker",
        "vn-segment-vlan-based", "vpc", "vrrp", "vrrpv3", "vtp",
    }
)  # fmt: skip

# How long the switch keeps a learned MAC address without traffic, in
# seconds: 0 keeps them for good, otherwise 120 to 918000 in steps of 5 (the
# switch rounds anything else down to a multiple of 5 and only says so in a
# note; found by trying it on the switch).
MAC_AGING_MIN = 120
MAC_AGING_MAX = 918000
MAC_AGING_STEP = 5

# Port-channels, as the switch numbers them (``interface port-channel ?``).
CHANNEL_MIN = 1
CHANNEL_MAX = 4096
# How a port joins a port-channel: LACP active (it starts the negotiation),
# LACP passive (it answers one) or static "on" (no LACP at all).
CHANNEL_MODES = ("active", "passive", "on")
# How often a port sends LACP messages: every 30 seconds or every second.
LACP_RATES = ("normal", "fast")
# The ranges ``lacp system-priority ?``, ``lacp port-priority ?`` and
# ``lacp min-links ?`` give on an N9K-C92160YC-X with NX-OS 9.3(16).
LACP_PRIORITY_MIN = 1
LACP_PRIORITY_MAX = 65535
MIN_LINKS_MIN = 1
MIN_LINKS_MAX = 32

# VRF names: Cisco's guides give up to 32 case-sensitive letters and digits;
# NXray also allows "-" and "_" inside one. NX-OS keeps default and management
# for itself (mgmt0 lives in management), and "all" is what show commands take
# for every VRF, so NXray never creates, deletes or moves interfaces into those.
VRF_NAME_MAX = 32
_VRF_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")
RESERVED_VRFS = frozenset({"default", "management", "all"})
DEFAULT_VRF = "default"

# Features NXray needs itself: it never sends their "no feature".
NEEDED_FEATURES = frozenset({"nxapi", "ssh"})

# Turning a feature on or off can take the switch a while.
FEATURE_TIMEOUT = 120.0

# Names NX-OS keeps for itself, plus the switch's own admin account.
RESERVED_ACCOUNT_NAMES = frozenset(
    {
        "admin", "adm", "bin", "daemon", "ftp", "ftpuser", "games", "gdm", "gopher",
        "halt", "lp", "mail", "mailnull", "man", "mtsuser", "news", "nobody", "nscd",
        "operator", "root", "rpc", "rpcuser", "shutdown", "sync", "sys", "uucp", "xfs",
    }
)  # fmt: skip

# Saving the configuration can take a while on a busy switch.
SAVE_CONFIG_TIMEOUT = 120.0

# One save at a time from this process. NX-OS refuses a second copy while
# one runs ("another request for config change is already in progress"),
# so a double-clicked Save config would turn a save that worked into an
# error on the page. A second save waits here for the first, then runs.
_save_lock = threading.Lock()


class NxapiError(Exception):
    """Base class: the switch could not give an answer."""


class NxapiUnreachable(NxapiError):
    """No HTTP answer at all: wrong address, NX-API off, firewall, timeout."""


class NxapiAuthError(NxapiError):
    """The switch refused the username or password."""


class NxapiCommandError(NxapiError):
    """The switch answered, but rejected a command."""


class NxapiProtocolError(NxapiError):
    """The switch answered with something that is not a usable NX-API reply."""


@dataclass(frozen=True)
class SwitchTarget:
    """Where the switch's NX-API is and how to log in to it."""

    host: str
    port: int
    username: str
    password: str
    timeout: float

    def __repr__(self) -> str:
        # Never let the password reach a log line or a traceback.
        return f"SwitchTarget(host={self.host!r}, port={self.port}, username={self.username!r})"

    @property
    def url(self) -> str:
        host = f"[{self.host}]" if ":" in self.host else self.host
        return f"https://{host}:{self.port}/ins"


def is_valid_host(value: str) -> bool:
    """True for a bare hostname or IP address, with nothing else attached."""
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return bool(_HOSTNAME.fullmatch(value))


def check_switch_password(password: str) -> str:
    """Return the password if NXray may send it to the switch, or raise ValueError.

    8 to 64 letters and digits only: nothing the NX-OS command line could read
    as a separator, a quote or a request for help ("?"). The message never
    repeats the password.
    """
    if not _SAFE_PASSWORD.fullmatch(password):
        raise ValueError(
            "a switch password is 8 to 64 letters and digits, with no other characters"
        )
    return password


def _person_roles(roles: Iterable[str], *, allow_empty: bool = False) -> list[str]:
    """The roles, each one NXray gives people (PERSON_ROLES), in the order given."""
    found = list(dict.fromkeys(roles))
    for role in found:
        if role not in PERSON_ROLES:
            raise ValueError(f"role {role!r} is not one NXray gives a person's switch account")
    if not found and not allow_empty:
        raise ValueError("a switch account needs a role")
    return found


def validate_account_name(name: str) -> str:
    """Return the name, or raise ValueError if NXray would not use it on a switch."""
    if not _ACCOUNT_NAME.fullmatch(name):
        raise ValueError(
            "an account name is 1-28 characters: a letter first, then letters, "
            "digits, dots, dashes or underscores"
        )
    if name.lower() in RESERVED_ACCOUNT_NAMES:
        raise ValueError(f"{name!r} is reserved on the switch; pick another name")
    return name


def validate_port_name(name: str) -> str:
    """Return the name, or raise ValueError if it is not a front-panel Ethernet port."""
    if not _PORT_NAME.fullmatch(name):
        raise ValueError(f"{name!r} is not a front-panel port name such as Ethernet1/3")
    return name


def validate_description(text: str) -> str:
    """Return the description as the switch will store it, or raise ValueError.

    Leading spaces are dropped (the switch drops them too). An empty result
    means "no description".
    """
    cleaned = text.lstrip(" ").rstrip("\r\n")
    if len(cleaned) > DESCRIPTION_MAX:
        raise ValueError(f"a description is at most {DESCRIPTION_MAX} characters")
    if not _DESCRIPTION.match(cleaned):
        raise ValueError(
            "a description can only use plain letters, digits, spaces and the usual "
            "punctuation (no accented letters, tabs or line breaks)"
        )
    if "?" in cleaned or ";" in cleaned:
        raise ValueError('a description cannot contain "?" or ";" (NX-API refuses them)')
    return cleaned


def validate_vlan_id(value: int | str) -> int:
    """Return the VLAN number as an int, or raise ValueError if it is not 1-4094."""
    text = str(value).strip()
    if not text.isascii() or not text.isdigit() or not VLAN_MIN <= int(text) <= VLAN_MAX:
        raise ValueError(f"a VLAN is a number from {VLAN_MIN} to {VLAN_MAX}")
    return int(text)


def validate_vlan_name(name: str) -> str:
    """Return the VLAN name, or raise ValueError if the switch would not store it."""
    cleaned = name.strip()
    if not _VLAN_NAME.match(cleaned):
        raise ValueError(
            f"a VLAN name is 1-{VLAN_NAME_MAX} letters, digits, dots, dashes or "
            "underscores, with no spaces"
        )
    return cleaned


def parse_vlan_list(text: str) -> list[int]:
    """Turn a typed VLAN list into numbers: "10,20-22" gives [10, 20, 21, 22].

    "all" gives 1-4094 and "none" (or nothing) gives []. Raises ValueError
    for anything else, so only numbers reach a command.
    """
    cleaned = text.strip().lower()
    if cleaned == "all":
        return list(range(VLAN_MIN, VLAN_MAX + 1))
    if cleaned in ("none", ""):
        return []
    found: set[int] = set()
    # Spaces are allowed around the commas only: "10 20" is refused, not read as 1020.
    for item in (part.strip() for part in cleaned.split(",")):
        match = _VLAN_LIST_ITEM.match(item)
        if not match:
            raise ValueError(
                f"{item!r} is not a VLAN or range; write VLANs like 10,20-30, or all, or none"
            )
        first = validate_vlan_id(match.group(1))
        last = validate_vlan_id(match.group(2)) if match.group(2) else first
        if last < first:
            raise ValueError(f"the range {item} runs backwards")
        found.update(range(first, last + 1))
    return sorted(found)


def format_vlan_list(vlans: Iterable[int]) -> str:
    """[1, 10, 11, 12, 30] -> "1,10-12,30", as the switch writes it; [] -> "none"."""
    ordered = sorted({validate_vlan_id(vlan) for vlan in vlans})
    if not ordered:
        return "none"
    parts: list[str] = []
    start = previous = ordered[0]
    for vlan in [*ordered[1:], None]:
        if vlan is not None and vlan == previous + 1:
            previous = vlan
            continue
        parts.append(str(start) if start == previous else f"{start}-{previous}")
        if vlan is not None:
            start = previous = vlan
    return ",".join(parts)


def validate_ip_interface(text: str) -> str:
    """Return an IPv4 address with its prefix ("192.0.2.1/24"), or raise ValueError.

    The address must be one a port can have: not the network's own address
    or its broadcast address (both allowed on /31 and /32).
    """
    cleaned = text.strip()
    try:
        interface = ipaddress.IPv4Interface(cleaned)
    except ValueError as exc:
        raise ValueError(
            f"{cleaned!r} is not an IPv4 address with a prefix length, such as 192.0.2.1/24"
        ) from exc
    if "/" not in cleaned:
        raise ValueError(f"add the prefix length to {cleaned!r}, such as /24")
    network = interface.network
    if network.prefixlen < 31 and interface.ip in (
        network.network_address,
        network.broadcast_address,
    ):
        raise ValueError(f"{cleaned} is the network's own or broadcast address")
    return f"{interface.ip}/{network.prefixlen}"


def validate_ipv6_interface(text: str) -> str:
    """Return an IPv6 address with its prefix ("2001:db8::1/64"), or raise ValueError.

    Only an address a device can be reached at: not a link-local address
    (the switch makes one of those on every IPv6 interface by itself), and not
    a multicast, loopback or unspecified one.
    """
    cleaned = text.strip()
    try:
        interface = ipaddress.IPv6Interface(cleaned)
    except ValueError as exc:
        raise ValueError(
            f"{cleaned!r} is not an IPv6 address with a prefix length, such as 2001:db8::1/64"
        ) from exc
    if "/" not in cleaned:
        raise ValueError(f"add the prefix length to {cleaned!r}, such as /64")
    address = interface.ip
    if address.is_link_local:
        raise ValueError(
            f"{address} is a link-local address; the switch makes one by itself on every "
            "IPv6 interface"
        )
    if address.is_multicast or address.is_loopback or address.is_unspecified:
        raise ValueError(f"{address} is not an address a device can be reached at")
    return f"{address}/{interface.network.prefixlen}"


def validate_interface_address(text: str) -> str:
    """An IPv4 or IPv6 address with its prefix, as the switch takes it; or raise ValueError."""
    cleaned = text.strip()
    if ":" in cleaned:
        return validate_ipv6_interface(cleaned)
    return validate_ip_interface(cleaned)


def validate_routed_interface(name: str) -> str:
    """Return a name an address can go on: ``Vlan10``, a front port or ``port-channel5``.

    Raises ValueError for anything else (mgmt0 above all, which NXray never
    changes).
    """
    cleaned = name.strip()
    if match := re.fullmatch(r"[Vv]lan([0-9]{1,4})", cleaned):
        return f"Vlan{validate_vlan_id(match.group(1))}"
    if match := re.fullmatch(r"port-channel([0-9]{1,4})", cleaned):
        return f"port-channel{validate_channel_number(match.group(1))}"
    return validate_port_name(cleaned)


def validate_route_prefix(text: str) -> str:
    """A static route's destination, a network with its prefix length
    (``203.0.113.0/24``, ``2001:db8::/48``, ``0.0.0.0/0``), or raise ValueError."""
    cleaned = text.strip()
    if "/" not in cleaned:
        raise ValueError(f"add the prefix length to {cleaned!r}, such as /24")
    try:
        loose = ipaddress.ip_network(cleaned, strict=False)
    except ValueError as exc:
        raise ValueError(
            f"{cleaned!r} is not a network such as 203.0.113.0/24 or 2001:db8::/48"
        ) from exc
    try:
        network = ipaddress.ip_network(cleaned)
    except ValueError as exc:
        raise ValueError(
            f"{cleaned} is not the start of its network; did you mean {loose}?"
        ) from exc
    if network.is_multicast or (network.prefixlen and network.network_address.is_unspecified):
        raise ValueError(f"{network} is not a network a route can go to")
    return str(network)


def validate_next_hop(text: str) -> str:
    """A static route's next hop: one IPv4 or IPv6 address a device can have, or
    raise ValueError. Not a link-local IPv6 address: the switch would also need
    the interface it is on."""
    cleaned = text.strip()
    try:
        address = ipaddress.ip_address(cleaned)
    except ValueError as exc:
        raise ValueError(
            f"{cleaned!r} is not an address such as 192.0.2.254 or 2001:db8::fe"
        ) from exc
    if address.is_link_local and address.version == 6:
        raise ValueError(f"{address} is a link-local address; use the router's other address")
    if address.is_multicast or address.is_loopback or address.is_unspecified:
        raise ValueError(f"{address} is not an address a router can have")
    return str(address)


def static_route_line(prefix: str, next_hop: str) -> str:
    """``ip route P NH`` or ``ipv6 route P NH``; its ``no`` form removes the route."""
    network = validate_route_prefix(prefix)
    hop = validate_next_hop(next_hop)
    if (":" in network) != (":" in hop):
        raise ValueError("the destination and the next hop must both be IPv4 or both IPv6")
    return f"{'ipv6' if ':' in network else 'ip'} route {network} {hop}"


def validate_vrf_name(name: str) -> str:
    """Return a VRF name NXray may create, delete or move interfaces into, or raise
    ValueError (never default, management or all)."""
    cleaned = name.strip()
    if not _VRF_NAME.fullmatch(cleaned):
        raise ValueError(
            f"a VRF name is 1 to {VRF_NAME_MAX} letters, digits, '-' or '_', starting with a "
            "letter or digit"
        )
    if cleaned.lower() in RESERVED_VRFS:
        raise ValueError(f"the switch keeps the VRF name {cleaned!r} for itself")
    return cleaned


def validate_sflow_address(text: str) -> str:
    """An IPv4 address for sFlow's collector or agent, or raise ValueError.

    The switch takes IPv4 addresses there; NXray refuses any address that
    cannot be one host's (0.0.0.0, broadcast, multicast, loopback).
    """
    try:
        address = ipaddress.IPv4Address(text.strip())
    except ValueError as exc:
        raise ValueError(f"{text.strip()!r} is not an IPv4 address") from exc
    if (
        address.is_unspecified
        or address.is_multicast
        or address.is_loopback
        or address == ipaddress.IPv4Address("255.255.255.255")
    ):
        raise ValueError(f"{address} cannot be one host's address")
    return str(address)


def validate_sflow_vrf(name: str) -> str:
    """The VRF the switch reaches the collector in: default, management or one of its own."""
    cleaned = name.strip()
    if cleaned.lower() in ("default", "management"):
        return cleaned.lower()
    return validate_vrf_name(cleaned)


def sflow_data_source(name: str) -> str:
    """``Ethernet1/5`` -> ``ethernet 1/5`` and ``port-channel41`` -> ``port-channel 41``,
    as ``sflow data-source interface`` takes them. The switch refuses a port
    that is in a port-channel; its port-channel is the data source instead."""
    if name.startswith("port-channel"):
        return f"port-channel {validate_channel_number(name.removeprefix('port-channel'))}"
    return "ethernet " + validate_port_name(name).removeprefix("Ethernet")


def validate_storm_level(value: str | float) -> str:
    """A storm-control level as the switch writes it ("10.00"), or raise ValueError."""
    text = str(value).strip()
    if not re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,2})?", text) or not 0 <= float(text) <= 100:
        raise ValueError(
            "a storm-control level is a percentage from 0 to 100, with up to two decimals"
        )
    return f"{float(text):.2f}"


def validate_mac_aging(value: int | str) -> int:
    """The MAC address aging time in seconds, or raise ValueError.

    0 (never forget) or 120 to 918000 in steps of 5, as the switch takes it.
    """
    text = str(value).strip()
    seconds = int(text) if text.isascii() and text.isdigit() else -1
    if seconds == 0:
        return 0
    if not MAC_AGING_MIN <= seconds <= MAC_AGING_MAX:
        raise ValueError(
            f"the aging time is 0 (never forget) or {MAC_AGING_MIN} to {MAC_AGING_MAX} seconds"
        )
    if seconds % MAC_AGING_STEP:
        raise ValueError(
            f"the switch takes the aging time in steps of {MAC_AGING_STEP} seconds, such as "
            f"{seconds - seconds % MAC_AGING_STEP}"
        )
    return seconds


def validate_device_mac(text: str) -> str:
    """One device's MAC address in the switch's own form (``0200.0000.0001``), or raise ValueError.

    Accepts any common way of writing one. A group (multicast or broadcast)
    address and the all-zero address belong to no device and are refused:
    static entries and clearing one address are for a device.
    """
    digits = normalize_mac(text)
    if digits is None:
        raise ValueError(f"{text.strip()!r} is not a MAC address such as 00:11:22:33:44:55")
    if is_group_mac(digits):
        raise ValueError("that is a multicast address, not one device's address")
    if digits == "0" * 12:
        raise ValueError("00:00:00:00:00:00 is not a device's address")
    return f"{digits[0:4]}.{digits[4:8]}.{digits[8:12]}"


def validate_channel_number(value: int | str) -> int:
    """A port-channel's number as an int, or raise ValueError if it is not 1-4096."""
    text = str(value).strip()
    if not text.isascii() or not text.isdigit() or not CHANNEL_MIN <= int(text) <= CHANNEL_MAX:
        raise ValueError(f"a port-channel is a number from {CHANNEL_MIN} to {CHANNEL_MAX}")
    return int(text)


def validate_lacp_priority(value: int | str) -> int:
    """An LACP priority (the switch's or a port's), or raise ValueError if not 1-65535."""
    text = str(value).strip()
    if (
        not text.isascii()
        or not text.isdigit()
        or not LACP_PRIORITY_MIN <= int(text) <= LACP_PRIORITY_MAX
    ):
        raise ValueError(
            f"an LACP priority is a number from {LACP_PRIORITY_MIN} to {LACP_PRIORITY_MAX}"
        )
    return int(text)


def validate_min_links(value: int | str) -> int:
    """How many ports must be up for a port-channel to be up, or raise ValueError if not 1-32."""
    text = str(value).strip()
    if not text.isascii() or not text.isdigit() or not MIN_LINKS_MIN <= int(text) <= MIN_LINKS_MAX:
        raise ValueError(f"the minimum is a number from {MIN_LINKS_MIN} to {MIN_LINKS_MAX}")
    return int(text)


def breakout_numbers(name: str) -> tuple[int, int]:
    """(module, port) of a port or breakout port: Ethernet1/50/2 gives (1, 50)."""
    validate_port_name(name)
    module, port = name[len("Ethernet") :].split("/")[:2]
    return int(module), int(port)


def address_line(address: str, secondary: bool = False) -> str:
    """The interface line that puts an address on: ``ip address A [secondary]`` or
    ``ipv6 address A``. Its ``no`` form takes it off again."""
    text = validate_interface_address(address)
    if ":" in text:
        if secondary:
            raise ValueError("an IPv6 address has no primary or secondary")
        return f"ipv6 address {text}"
    return f"ip address {text}" + (" secondary" if secondary else "")


def _address_commands(
    remove: Iterable[tuple[str, bool]], add: Iterable[tuple[str, bool]]
) -> list[str]:
    return [f"no {address_line(a, s)}" for a, s in remove] + [address_line(a, s) for a, s in add]


# NXray's own switch checkpoints (Config page): "nxray-" and the backup's number.
CHECKPOINT_PREFIX = "nxray-"
_CHECKPOINT_NAME = re.compile(r"^nxray-[0-9]{1,9}$")

# How long a rollback may take: the switch compares and applies the whole
# configuration.
ROLLBACK_TIMEOUT = 300.0


def validate_checkpoint_name(name: str) -> str:
    """Return ``name`` if it is one of NXray's checkpoints (``nxray-<n>``), else raise
    ValueError: NXray never makes, deletes or rolls back to another one."""
    if not _CHECKPOINT_NAME.fullmatch(name):
        raise ValueError(f"{name!r} is not one of NXray's checkpoints (nxray-<number>)")
    return name


# A file name on bootflash, the one form NXray names a file in: a letter or digit, then
# letters, digits, ".", "_" or "-" (backup.cfg, nxos.9.3.16.bin); no folder, no "..".
# app/protocols.py's "flashfile" field kind checks with the same pattern.
FLASH_FILE = re.compile(r"^(?!.*\.\.)[A-Za-z0-9][A-Za-z0-9._-]{0,62}$")


def validate_show_command(command: str) -> str:
    """Return the command stripped, or raise ValueError if it is not a lone show."""
    cleaned = command.strip()
    if not cleaned.lower().startswith("show "):
        raise ValueError(f"only show commands are allowed here, got {cleaned!r}")
    if _FORBIDDEN_IN_COMMAND.search(cleaned):
        raise ValueError(f"a command must not contain ';' or a line break: {cleaned!r}")
    return cleaned


def build_payload(commands: list[str], method: str = "cli") -> list[dict[str, Any]]:
    """The JSON-RPC request body for running ``commands`` in order.

    ``method`` is ``cli`` (structured answers) or ``cli_ascii`` (the text the
    CLI prints, for the few show commands with no structured form).
    """
    if method not in ("cli", "cli_ascii"):
        raise ValueError(f"unknown NX-API method {method!r}")
    return [
        {
            "jsonrpc": "2.0",
            "method": method,
            "params": {"cmd": command, "version": 1},
            "id": index,
        }
        for index, command in enumerate(commands, start=1)
    ]


def parse_response(
    payload: Any,
    commands: list[str],
    labels: list[str] | None = None,
    allow_text: bool = False,
) -> list[dict[str, Any]]:
    """Turn a JSON-RPC reply into one body per command, in request order.

    NX-API answers a one-command request with a single object rather than a
    one-element list, so both shapes are accepted. A command that prints
    nothing comes back with a null body, returned here as an empty dict.

    ``labels`` replace the commands in error messages, for commands that
    carry a secret (a password) that must never reach a log or a page.
    ``allow_text`` accepts a plain-text answer (configuration commands have
    no structured output) and returns it as ``{"text": ...}``.
    """
    names = labels if labels is not None else commands
    entries = payload if isinstance(payload, list) else [payload]
    if len(entries) != len(commands):
        raise NxapiProtocolError(
            f"asked for {len(commands)} command(s), the switch answered {len(entries)}"
        )

    by_id: dict[int, dict[str, Any]] = {}
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), int):
            raise NxapiProtocolError("the switch sent a reply entry without an id")
        by_id[entry["id"]] = entry

    bodies: list[dict[str, Any]] = []
    for index, command in enumerate(names, start=1):
        entry = by_id.get(index)
        if entry is None:
            raise NxapiProtocolError(f"no answer for {command!r}")
        if "error" in entry:
            raise NxapiCommandError(f"{command!r}: {error_message(entry['error'])}")
        result = entry.get("result")
        if result is None:
            bodies.append({})
            continue
        body = result.get("body") if isinstance(result, dict) else None
        if body is None:
            bodies.append({})
        elif isinstance(body, dict):
            bodies.append(body)
        elif allow_text and isinstance(body, str):
            bodies.append({"text": body})
        else:
            raise NxapiProtocolError(f"{command!r} returned text, not structured data")
    return bodies


def error_message(error: Any) -> str:
    """The most specific message in a JSON-RPC error object."""
    if not isinstance(error, dict):
        return "unknown error"
    data = error.get("data")
    if isinstance(data, dict) and isinstance(data.get("msg"), str) and data["msg"].strip():
        return data["msg"].strip()
    message = error.get("message")
    return message.strip() if isinstance(message, str) and message.strip() else "unknown error"


# Set for the length of one request from a page refreshing itself (app/live.py,
# ``shared_show_reads``): ``show`` and ``show_text`` then hand their read to it
# instead of asking the switch, so any number of open pages cost the switch one
# read per interval. ``(key, text, read)``: ``key`` names the switch, account and
# command(s); ``text`` is True for printed text (a slower floor); ``read()`` asks
# the switch. None, the default, reads the switch every time.
shared_reads: ContextVar[Callable[[tuple[str, ...], bool, Callable[[], Any]], Any] | None] = (
    ContextVar("nxray_shared_reads", default=None)
)

# Set for the length of one page a person opened (app/page_reads.py): ``show`` then
# hands its commands to it, and it answers those it read a few seconds ago from
# memory and asks the switch only for the rest. ``(switch, commands, read)``:
# ``switch`` names the switch and account, ``read(missing)`` asks the switch for some
# of the commands. None, the default, reads the switch every time.
page_reads: ContextVar[
    Callable[
        [tuple[str, ...], list[str], Callable[[list[str]], list[dict[str, Any]]]],
        list[dict[str, Any]],
    ]
    | None
] = ContextVar("nxray_page_reads", default=None)


class NxapiClient:
    """A connection to one switch's NX-API.

    ``transport`` exists for tests, which pass an ``httpx.MockTransport`` that
    answers from recorded switch output instead of opening a socket.
    """

    def __init__(self, target: SwitchTarget, transport: httpx.BaseTransport | None = None):
        self._target = target
        self._http = httpx.Client(
            auth=(target.username, target.password),
            # The switch's self-signed certificate is accepted on purpose;
            # see the module docstring.
            verify=False,
            timeout=target.timeout,
            transport=transport,
            headers={"Content-Type": "application/json-rpc"},
        )

    def __enter__(self) -> NxapiClient:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    def _shared[T](self, key: tuple[str, ...], text: bool, read: Callable[[], T]) -> T:
        """Run ``read``, through the request's shared reads when it has any."""
        share = shared_reads.get()
        if share is None:
            return read()
        target = self._target
        return share((target.host, str(target.port), target.username, *key), text, read)  # type: ignore[no-any-return]

    def show(self, *commands: str) -> list[dict[str, Any]]:
        """Run show commands in one request; one parsed body per command."""
        if not commands:
            raise ValueError("no commands given")
        cleaned = [validate_show_command(command) for command in commands]
        timeout = self._target.timeout
        if (reuse := page_reads.get()) is not None:
            target = self._target
            return reuse(
                (target.host, str(target.port), target.username),
                cleaned,
                lambda missing: self._send(missing, missing, timeout),
            )
        return self._shared(
            ("show", *cleaned),
            False,
            lambda: self._send(cleaned, cleaned, timeout),
        )

    def show_text(self, command: str) -> str:
        """One show command's printed text, for commands with no structured form
        (``show running-config spanning-tree``). NX-API gives that text only with
        the ``cli_ascii`` method; the ``cli`` method answers it with nothing."""
        cleaned = validate_show_command(command)
        return self._shared(("text", cleaned), True, lambda: self._read_text(cleaned))

    def _read_text(self, cleaned: str) -> str:
        return self._exec_text(cleaned, self._target.timeout)

    def show_line(self, command: str, timeout: float) -> str:
        """One show command built by the Commands page (``app/show_commands.py`` checked
        every word), printed as the CLI prints it, waiting up to ``timeout`` seconds (never
        less than the login's own). Always asks the switch: the answer is never one shared
        with, or kept for, another page."""
        cleaned = validate_show_command(command)
        return self._exec_text(cleaned, max(timeout, self._target.timeout))

    def run_action(self, words: tuple[str, ...], timeout: float, group: str = ACTIONS) -> str:
        """One action (#169) or, with ``group`` ``troubleshoot``, one debugging or
        troubleshooting command (#170), built by the Commands page: ``terminal dont-ask`` and
        then the command, as two commands of one request so the first still applies to the second,
        printed as the CLI prints it, waiting up to ``timeout`` seconds (never less than the
        login's own). Needs an admin login: the broad role permits no command outside
        configuration mode.

        The words are checked here again against the switch's list for the group
        (``app/show_commands.py``), so only a whole listed form is ever sent. A refusal, or
        the answer to either command being an error, raises ``NxapiCommandError``; no answer
        at all raises ``NxapiUnreachable`` (for a restart, that is the answer).
        """
        if group not in (ACTIONS, TROUBLESHOOT):
            raise ValueError(f"{group!r} is not a group of commands that change the switch")
        reached = step(tuple(words), group)
        if reached is None or not reached.complete or reached.words != tuple(words):
            raise ValueError(f"{' '.join(words)!r} is not a command the switch lists for {group}")
        command = " ".join(words)
        if _FORBIDDEN_IN_COMMAND.search(command):
            raise ValueError("a command must not contain ';' or a line break")
        commands = [DONT_ASK, command]
        payload = self._post(
            build_payload(commands, "cli_ascii"), max(timeout, self._target.timeout)
        )
        entries = payload if isinstance(payload, list) else [payload]
        by_id = {entry.get("id"): entry for entry in entries if isinstance(entry, dict)}
        text = ""
        for ident, name in enumerate(commands, start=1):
            entry = by_id.get(ident)
            if entry is None:
                raise NxapiProtocolError(f"no answer for {name!r}")
            if "error" in entry:
                raise NxapiCommandError(f"{name!r}: {error_message(entry['error'])}")
            result = entry.get("result")
            message = result.get("msg") if isinstance(result, dict) else None
            text = message if isinstance(message, str) else ""
        return text

    def create_user(self, name: str, password: str, role: str) -> None:
        """Create a local switch account. Needs an admin login.

        Every value is checked before anything is sent, so the one command
        built here can only ever be ``username <name> password <pw> role <r>``.
        The password never appears in an error message.
        """
        validate_account_name(name)
        if not _SAFE_PASSWORD.fullmatch(password):
            raise ValueError("the password must be 8-64 letters and digits")
        if role not in ALLOWED_ROLES:
            raise ValueError(f"role {role!r} is not one NXray gives its account")
        command = f"username {name} password {password} role {role}"
        label = f"username {name} password ... role {role}"
        self._send([command], [label], self._target.timeout, allow_text=True)

    def give_role(self, name: str, role: str) -> None:
        """Add NXray's port-changes role to an account. Needs an admin login.

        Used by Run setup again when it makes NXray's account again: the
        role must be on the account before its first sign-in, because the
        switch keeps a signed-in account's roles until its NX-API session
        ends.
        """
        validate_account_name(name)
        if role != PORT_CHANGES_ROLE:
            raise ValueError(f"role {role!r} is not one NXray gives its account")
        command = f"username {name} role {role}"
        self._send([command], [command], self._target.timeout, allow_text=True)

    def delete_user(self, name: str) -> None:
        """Remove a local switch account. Needs an admin login.

        Only used to undo an account NXray created moments earlier when the
        rest of setup failed, so a retry is not blocked by a leftover. The
        switch refuses it while the account has an NX-API session.
        """
        validate_account_name(name)
        command = f"no username {name}"
        self._send([command], [command], self._target.timeout, allow_text=True)

    # ---- people's switch accounts (app/switch_accounts.py) ----------------
    # Separate from create_user and delete_user, which exist only for NXray's
    # own account. Each needs an admin login; app/switch_accounts.py refuses
    # NXray's own account before any of them is called.

    def create_person_account(self, name: str, password: str, roles: Iterable[str]) -> None:
        """Make a person's local switch account with its roles, in one request:
        ``username <name> password <pw> role <first>``, then ``username <name>
        role <r>`` for each other role. The password never appears in an error."""
        validate_account_name(name)
        check_switch_password(password)
        wanted = _person_roles(roles)
        commands = [f"username {name} password {password} role {wanted[0]}"]
        labels = [f"username {name} password ... role {wanted[0]}"]
        for role in wanted[1:]:
            commands.append(f"username {name} role {role}")
            labels.append(commands[-1])
        self._send(commands, labels, self._target.timeout, allow_text=True)

    def set_person_password(self, name: str, password: str) -> None:
        """``username <name> password <pw>``: a person's switch account gets a new
        password and keeps its roles."""
        validate_account_name(name)
        check_switch_password(password)
        command = f"username {name} password {password}"
        label = f"username {name} password ..."
        self._send([command], [label], self._target.timeout, allow_text=True)

    def set_person_roles(self, name: str, *, add: Iterable[str], remove: Iterable[str]) -> None:
        """Add and take off roles of a person's switch account, in one request:
        ``username <name> role <r>`` first, then ``no username <name> role <r>``,
        so the account never has no role on the way."""
        validate_account_name(name)
        added = _person_roles(add, allow_empty=True)
        removed = _person_roles(remove, allow_empty=True)
        commands = [f"username {name} role {role}" for role in added]
        commands += [f"no username {name} role {role}" for role in removed]
        if not commands:
            raise ValueError("nothing to change")
        self._send(commands, commands, self._target.timeout, allow_text=True)

    def remove_person_account(self, name: str) -> None:
        """``no username <name>``: remove a person's switch account."""
        validate_account_name(name)
        command = f"no username {name}"
        self._send([command], [command], self._target.timeout, allow_text=True)

    def configure_port(
        self, name: str, *, description: str | None = None, enabled: bool | None = None
    ) -> None:
        """Set one port's description and/or turn it on or off, in one request.

        ``description=""`` removes the description. Only these two settings
        exist here, matching the role NXray's account is given for them.
        """
        validate_port_name(name)
        if description is None and enabled is None:
            raise ValueError("nothing to change")
        commands = [f"interface {name}"]
        if description is not None:
            text = validate_description(description)
            commands.append(f"description {text}" if text else "no description")
        if enabled is not None:
            commands.append("no shutdown" if enabled else "shutdown")
        self._send(commands, commands, self._target.timeout, allow_text=True)

    def configure_vlan(self, vlan_id: int, name: str | None = None) -> None:
        """Create a VLAN, or rename one: ``vlan <n>`` then ``name <name>``.

        ``vlan <n>`` creates the VLAN when it does not exist yet and only
        selects it when it does, so the caller decides which one it means.
        """
        vlan = validate_vlan_id(vlan_id)
        commands = [f"vlan {vlan}"]
        if name is not None:
            commands.append(f"name {validate_vlan_name(name)}")
        self._send(commands, commands, self._target.timeout, allow_text=True)

    def delete_vlan(self, vlan_id: int) -> None:
        """``no vlan <n>``. VLAN 1 is refused here as it is on the switch."""
        vlan = validate_vlan_id(vlan_id)
        if vlan == 1:
            raise ValueError("VLAN 1 cannot be deleted")
        command = f"no vlan {vlan}"
        self._send([command], [command], self._target.timeout, allow_text=True)

    def configure_port_vlans(
        self,
        name: str,
        *,
        mode: str | None = None,
        access_vlan: int | None = None,
        native_vlan: int | None = None,
        allowed_vlans: list[int] | None = None,
    ) -> None:
        """Set a port's mode and VLANs, in one request; only the values given are sent.

        ``mode`` is access or trunk. ``allowed_vlans`` is the trunk's whole
        list (it replaces the old one); an empty list allows none.
        """
        validate_port_name(name)
        commands = [f"interface {name}"]
        if mode is not None:
            if mode not in PORT_MODES:
                raise ValueError(f"mode {mode!r} is not access or trunk")
            commands.append(f"switchport mode {mode}")
        if access_vlan is not None:
            commands.append(f"switchport access vlan {validate_vlan_id(access_vlan)}")
        if native_vlan is not None:
            commands.append(f"switchport trunk native vlan {validate_vlan_id(native_vlan)}")
        if allowed_vlans is not None:
            commands.append(f"switchport trunk allowed vlan {format_vlan_list(allowed_vlans)}")
        if len(commands) == 1:
            raise ValueError("nothing to change")
        self._send(commands, commands, self._target.timeout, allow_text=True)

    def configure_port_settings(
        self,
        name: str,
        *,
        layer: str | None = None,
        remove_extra: Iterable[tuple[str, bool]] = (),
        remove_ip: str | None = None,
        ip_address: str | None = None,
        speed: str | None = None,
        mtu: int | None = None,
        fec: str | None = None,
        flow_receive: str | None = None,
        flow_send: str | None = None,
        storm_levels: dict[str, str] | None = None,
        storm_action: str | None = None,
        old_storm_action: str | None = None,
    ) -> None:
        """Change a port's settings in one request; only the values given are sent.

        ``layer`` is "switched" (``switchport``) or "routed" (``no
        switchport``). ``remove_extra`` are (address, secondary) pairs taken
        off first: a routed port's extra IPv4 and its IPv6 addresses.
        ``remove_ip`` is the address to take off the port, sent before a new
        ``ip_address`` and before ``switchport``. A storm-control
        level of 100.00 is the switch's own default (no limit).
        ``storm_action`` "none" removes ``old_storm_action``.
        """
        validate_port_name(name)
        commands = [f"interface {name}"]
        if layer is not None and layer not in ("switched", "routed"):
            raise ValueError(f"layer {layer!r} is not switched or routed")
        commands += _address_commands(remove_extra, ())
        if remove_ip is not None:
            commands.append(f"no ip address {validate_ip_interface(remove_ip)}")
        if layer == "switched":
            commands.append("switchport")
        elif layer == "routed":
            commands.append("no switchport")
        if ip_address is not None:
            commands.append(f"ip address {validate_ip_interface(ip_address)}")
        if speed is not None:
            if speed not in PORT_SPEEDS:
                raise ValueError(f"speed {speed!r} is not one the switch takes")
            commands.append(f"speed {speed}")
        if mtu is not None:
            if not MTU_MIN <= int(mtu) <= MTU_MAX:
                raise ValueError(f"an MTU is {MTU_MIN} to {MTU_MAX}")
            commands.append(f"mtu {int(mtu)}")
        if fec is not None:
            if fec not in FEC_MODES:
                raise ValueError(f"FEC {fec!r} is not one NXray sets")
            commands.append(f"fec {fec}")
        for direction, value in (("receive", flow_receive), ("send", flow_send)):
            if value is not None:
                if value not in ON_OFF:
                    raise ValueError("flow control is on or off")
                commands.append(f"flowcontrol {direction} {value}")
        for kind, level in (storm_levels or {}).items():
            if kind not in STORM_TYPES:
                raise ValueError(f"storm-control type {kind!r} is not known")
            commands.append(f"storm-control {kind} level {validate_storm_level(level)}")
        if storm_action is not None:
            if storm_action in STORM_ACTIONS:
                commands.append(f"storm-control action {storm_action}")
            elif storm_action == "none" and old_storm_action in STORM_ACTIONS:
                commands.append(f"no storm-control action {old_storm_action}")
            else:
                raise ValueError("storm-control action is none, shutdown or trap")
        if len(commands) == 1:
            raise ValueError("nothing to change")
        self._send(commands, commands, self._target.timeout, allow_text=True)

    def breakout_port(self, name: str, mapping: str) -> None:
        """Split a 100G port into four: ``interface breakout module M port P map <map>``."""
        if mapping not in BREAKOUT_MAPS:
            raise ValueError(f"split {mapping!r} is not 10g-4x or 25g-4x")
        module, port = breakout_numbers(name)
        command = f"interface breakout module {module} port {port} map {mapping}"
        self._send([command], [command], self._target.timeout, allow_text=True)

    def join_port(self, name: str, mapping: str) -> None:
        """Join a split port's four ports back into one: the ``no`` form of the split."""
        if mapping not in BREAKOUT_MAPS:
            raise ValueError(f"split {mapping!r} is not 10g-4x or 25g-4x")
        module, port = breakout_numbers(name)
        command = f"no interface breakout module {module} port {port} map {mapping}"
        self._send([command], [command], self._target.timeout, allow_text=True)

    def set_load_interval(self, name: str, seconds: int | None) -> None:
        """How long one port's In and Out rates are averaged over.

        ``load-interval counter 1 <seconds>`` for one of LOAD_INTERVALS, or
        ``no load-interval counter 1`` (None) to go back to the switch's default.
        Only the first counter, the one NXray reads, is ever changed.
        """
        validate_port_name(name)
        if seconds is None:
            line = "no load-interval counter 1"
        elif seconds in LOAD_INTERVALS and not isinstance(seconds, bool):
            line = f"load-interval counter 1 {int(seconds)}"
        else:
            raise ValueError(f"the rate is averaged over one of {LOAD_INTERVALS} seconds")
        commands = [f"interface {name}", line]
        self._send(commands, commands, self._target.timeout, allow_text=True)

    def configure_sflow(
        self,
        *,
        sampling_rate: int | None = None,
        collector: str | None = None,
        vrf: str | None = None,
        collector_port: int | None = None,
        agent: str | None = None,
        add_ports: Iterable[str] = (),
        remove_ports: Iterable[str] = (),
    ) -> None:
        """Set where the switch sends its sFlow samples and which ports it samples,
        in one request; only the values given are sent.

        ``collector`` goes with ``vrf`` (``sflow collector-ip <ip> vrf <vrf>``).
        ``add_ports`` and ``remove_ports`` are front ports or port-channels, each
        one ``sflow data-source interface ethernet <n>`` (``port-channel <n>``)
        or its ``no`` form. The switch refuses all of it while the sflow feature
        is off, and refuses a port that is in a port-channel.
        """
        commands = []
        if sampling_rate is not None:
            if sampling_rate not in SFLOW_SAMPLING_RATES or isinstance(sampling_rate, bool):
                raise ValueError(f"the sampling rate is one of {SFLOW_SAMPLING_RATES}")
            commands.append(f"sflow sampling-rate {int(sampling_rate)}")
        if (collector is None) != (vrf is None):
            raise ValueError("the collector's address and VRF go together")
        if collector is not None and vrf is not None:
            commands.append(
                f"sflow collector-ip {validate_sflow_address(collector)} "
                f"vrf {validate_sflow_vrf(vrf)}"
            )
        if collector_port is not None:
            if isinstance(collector_port, bool) or not 1 <= int(collector_port) <= 65535:
                raise ValueError("the collector's UDP port is 1 to 65535")
            commands.append(f"sflow collector-port {int(collector_port)}")
        if agent is not None:
            commands.append(f"sflow agent-ip {validate_sflow_address(agent)}")
        commands += [f"sflow data-source interface {sflow_data_source(p)}" for p in add_ports]
        commands += [f"no sflow data-source interface {sflow_data_source(p)}" for p in remove_ports]
        if not commands:
            raise ValueError("nothing to change")
        self._send(commands, commands, self._target.timeout, allow_text=True)

    def set_feature(self, command: str, enabled: bool) -> None:
        """``feature <command>`` or ``no feature <command>``, for one known feature.

        ``command`` must be one of FEATURE_COMMANDS. NX-API and SSH, which
        NXray itself uses, are never turned off from here.
        """
        if command not in FEATURE_COMMANDS:
            raise ValueError(f"{command!r} is not a feature NXray turns on or off")
        if not enabled and command in NEEDED_FEATURES:
            raise ValueError(f"NXray does not turn off {command}: it needs it")
        line = f"feature {command}" if enabled else f"no feature {command}"
        lines = [line]
        if enabled and command.startswith("mpls "):
            # The MPLS commands exist only once the MPLS feature set is installed and on.
            lines = ["install feature-set mpls", "feature-set mpls", line]
        timeout = max(self._target.timeout, FEATURE_TIMEOUT)
        self._send(lines, lines, timeout, allow_text=True)

    def set_port_discovery(
        self,
        name: str,
        *,
        cdp: bool | None = None,
        lldp_transmit: bool | None = None,
        lldp_receive: bool | None = None,
    ) -> None:
        """Turn CDP, LLDP sending and LLDP listening on or off on one port, in one request.

        Only the values given are sent. The switch refuses the LLDP lines while
        the lldp feature is off.
        """
        validate_port_name(name)
        commands = [f"interface {name}"]
        for value, line in (
            (cdp, "cdp enable"),
            (lldp_transmit, "lldp transmit"),
            (lldp_receive, "lldp receive"),
        ):
            if value is not None:
                commands.append(line if value else f"no {line}")
        if len(commands) == 1:
            raise ValueError("nothing to change")
        self._send(commands, commands, self._target.timeout, allow_text=True)

    def set_mac_aging(self, seconds: int) -> None:
        """``mac address-table aging-time <seconds>``; 0 keeps learned addresses for good."""
        command = f"mac address-table aging-time {validate_mac_aging(seconds)}"
        self._send([command], [command], self._target.timeout, allow_text=True)

    def add_static_mac(self, mac: str, vlan: int, port: str | None) -> None:
        """A static MAC address entry: always on ``port``, or dropped when ``port`` is None.

        ``mac address-table static <mac> vlan <n> interface <port>`` or ``... drop``.
        """
        command = self._static_mac_line(mac, vlan, port)
        self._send([command], [command], self._target.timeout, allow_text=True)

    def remove_static_mac(self, mac: str, vlan: int, port: str | None) -> None:
        """Remove a static entry: the ``no`` form of the line that made it."""
        command = "no " + self._static_mac_line(mac, vlan, port)
        self._send([command], [command], self._target.timeout, allow_text=True)

    @staticmethod
    def _static_mac_line(mac: str, vlan: int, port: str | None) -> str:
        where = "drop" if port is None else f"interface {validate_port_name(port)}"
        return (
            f"mac address-table static {validate_device_mac(mac)} "
            f"vlan {validate_vlan_id(vlan)} {where}"
        )

    def clear_learned_macs(
        self, *, port: str | None = None, vlan: int | None = None, mac: str | None = None
    ) -> None:
        """``clear mac address-table dynamic``: forget learned addresses.

        Everything when nothing is given; else those on one port, in one VLAN,
        or one address (optionally only in one VLAN), the forms the switch
        takes. Static entries stay. Not a configuration change, so there is
        nothing to save afterwards.
        """
        command = "clear mac address-table dynamic"
        if port is not None:
            if vlan is not None or mac is not None:
                raise ValueError("a port cannot be combined with a VLAN or an address")
            command += f" interface {validate_port_name(port)}"
        else:
            if mac is not None:
                command += f" address {validate_device_mac(mac)}"
            if vlan is not None:
                command += f" vlan {validate_vlan_id(vlan)}"
        self._send([command], [command], self._target.timeout, allow_text=True)

    def join_port_channel(
        self,
        number: int,
        ports: list[str],
        mode: str,
        *,
        fast_rate: bool = False,
        description: str | None = None,
    ) -> None:
        """Put ports into a port-channel, in one request; the switch creates it if needed.

        Per port: ``interface <port>``, ``lacp rate fast`` when asked (the
        switch takes it only before the port is in a channel), then
        ``channel-group <n> mode active|passive``, or ``channel-group <n>``
        for static "on". ``description`` then names the port-channel itself.
        """
        channel = validate_channel_number(number)
        if mode not in CHANNEL_MODES:
            raise ValueError(f"mode {mode!r} is not active, passive or on")
        if fast_rate and mode == "on":
            raise ValueError("a static port-channel sends no LACP, so it has no LACP rate")
        if not ports:
            raise ValueError("no ports given")
        commands: list[str] = []
        for port in ports:
            commands.append(f"interface {validate_port_name(port)}")
            if fast_rate:
                commands.append("lacp rate fast")
            commands.append(
                f"channel-group {channel}"
                if mode == "on"
                else f"channel-group {channel} mode {mode}"
            )
        if description is not None:
            text = validate_description(description)
            if text:
                commands += [f"interface port-channel{channel}", f"description {text}"]
        self._send(commands, commands, self._target.timeout, allow_text=True)

    def leave_port_channel(self, port: str) -> None:
        """Take a port out of its port-channel: ``no channel-group``. Its own settings stay."""
        commands = [f"interface {validate_port_name(port)}", "no channel-group"]
        self._send(commands, commands, self._target.timeout, allow_text=True)

    def delete_port_channel(self, number: int) -> None:
        """``no interface port-channel<n>``.

        The switch also takes the ports out of the channel when it still has
        some; NXray refuses that before it gets here (app/port_channels.py).
        """
        command = f"no interface port-channel{validate_channel_number(number)}"
        self._send([command], [command], self._target.timeout, allow_text=True)

    def reset_ports(self, names: Iterable[str]) -> None:
        """``default interface <name>`` for one or more front-panel ports, in one request.

        Puts each port back to how it came out of the box: no description,
        a plain access port in VLAN 1, the switch's default speed, MTU, FEC,
        flow control, storm control and layer, and no IP address. Every name
        is checked first, so this can only ever send one such command per port.
        """
        names = [validate_port_name(name) for name in names]
        if not names:
            raise ValueError("no ports given")
        commands = [f"default interface {name}" for name in names]
        self._send(commands, commands, self._target.timeout, allow_text=True)

    def reset_port_channel(self, number: int) -> None:
        """``default interface port-channel<n>``: the port-channel's own settings

        (its description, LACP minimum links, admin state and layer) go back
        to the switch's defaults. Its members keep their channel-group
        membership, which is set on each member port, not on the port-channel.
        """
        command = f"default interface port-channel{validate_channel_number(number)}"
        self._send([command], [command], self._target.timeout, allow_text=True)

    def configure_port_channel(
        self, number: int, *, description: str | None = None, min_links: int | None = None
    ) -> None:
        """Set a port-channel's description and/or LACP minimum links, in one request.

        ``description=""`` removes the description.
        """
        commands = [f"interface port-channel{validate_channel_number(number)}"]
        if description is not None:
            text = validate_description(description)
            commands.append(f"description {text}" if text else "no description")
        if min_links is not None:
            commands.append(f"lacp min-links {validate_min_links(min_links)}")
        if len(commands) == 1:
            raise ValueError("nothing to change")
        self._send(commands, commands, self._target.timeout, allow_text=True)

    def set_port_lacp(
        self, port: str, *, rate: str | None = None, priority: int | None = None
    ) -> None:
        """Set a port's LACP rate (normal or fast) and/or LACP port priority, in one request.

        The switch refuses a rate change on a port that is in a port-channel
        and not turned off.
        """
        commands = [f"interface {validate_port_name(port)}"]
        if rate is not None:
            if rate not in LACP_RATES:
                raise ValueError(f"LACP rate {rate!r} is not normal or fast")
            commands.append(f"lacp rate {rate}")
        if priority is not None:
            commands.append(f"lacp port-priority {validate_lacp_priority(priority)}")
        if len(commands) == 1:
            raise ValueError("nothing to change")
        self._send(commands, commands, self._target.timeout, allow_text=True)

    def set_lacp_system_priority(self, priority: int) -> None:
        """``lacp system-priority <n>``: the switch's LACP priority, for every port-channel."""
        command = f"lacp system-priority {validate_lacp_priority(priority)}"
        self._send([command], [command], self._target.timeout, allow_text=True)

    def configure_vlan_interface(
        self,
        vlan: int,
        *,
        description: str | None = None,
        mtu: int | None = None,
        enabled: bool | None = None,
        remove: Iterable[tuple[str, bool]] = (),
        add: Iterable[tuple[str, bool]] = (),
        vrf: str | None = None,
    ) -> None:
        """Make a VLAN interface (``interface vlan<n>``) or change one, in one request.

        ``interface vlan<n>`` makes it when it does not exist yet. ``vrf`` puts
        it into that VRF first (``vrf member``; for a new one, since the switch
        deletes an interface's addresses when its VRF changes). ``remove`` and
        ``add`` are (address, secondary) pairs, sent in that order, before the
        description and MTU; turning it on or off comes last. Only the values
        given are sent. ``description=""`` removes the description.
        """
        commands = [f"interface vlan{validate_vlan_id(vlan)}"]
        if vrf is not None:
            commands.append(f"vrf member {validate_vrf_name(vrf)}")
        commands += _address_commands(remove, add)
        if description is not None:
            text = validate_description(description)
            commands.append(f"description {text}" if text else "no description")
        if mtu is not None:
            if not MTU_MIN <= int(mtu) <= MTU_MAX:
                raise ValueError(f"an MTU is {MTU_MIN} to {MTU_MAX}")
            commands.append(f"mtu {int(mtu)}")
        if enabled is not None:
            commands.append("no shutdown" if enabled else "shutdown")
        if len(commands) == 1:
            raise ValueError("nothing to change")
        self._send(commands, commands, self._target.timeout, allow_text=True)

    def delete_vlan_interface(self, vlan: int) -> None:
        """``no interface vlan<n>``. Its addresses go with it; the VLAN itself stays."""
        number = validate_vlan_id(vlan)
        if number == 1:
            # The switch answers "Vlan 1 is default vlan and cannot be deleted"
            # as a note, not an error, and keeps it.
            raise ValueError("the switch keeps the VLAN 1 interface; turn it off instead")
        command = f"no interface vlan{number}"
        self._send([command], [command], self._target.timeout, allow_text=True)

    def set_interface_addresses(
        self,
        name: str,
        *,
        remove: Iterable[tuple[str, bool]] = (),
        add: Iterable[tuple[str, bool]] = (),
    ) -> None:
        """Take addresses off and put addresses on a VLAN interface, routed port or
        routed port-channel, in one request.

        ``remove`` and ``add`` are (address, secondary) pairs: ``ip address A``,
        ``ip address A secondary`` or ``ipv6 address A``, and their ``no`` forms.
        """
        commands = [f"interface {validate_routed_interface(name)}"]
        commands += _address_commands(remove, add)
        if len(commands) == 1:
            raise ValueError("nothing to change")
        self._send(commands, commands, self._target.timeout, allow_text=True)

    def create_vrf(self, name: str) -> None:
        """``vrf context <name>``, which makes the VRF when it does not exist yet."""
        command = f"vrf context {validate_vrf_name(name)}"
        self._send([command], [command], self._target.timeout, allow_text=True)

    def delete_vrf(self, name: str) -> None:
        """``no vrf context <name>``.

        The switch also takes the interfaces out of it; NXray refuses that
        before it gets here (app/routing.py).
        """
        command = f"no vrf context {validate_vrf_name(name)}"
        self._send([command], [command], self._target.timeout, allow_text=True)

    def set_interface_vrf(self, name: str, vrf: str, *, current: str) -> None:
        """Move a VLAN interface, routed port or routed port-channel from VRF
        ``current`` to ``vrf`` (either may be ``default``), in one request.

        ``no vrf member <current>`` leaves a VRF, ``vrf member <vrf>`` joins
        one. The switch deletes the interface's addresses each time ("Deleted
        all L3 config on interface").
        """
        commands = [f"interface {validate_routed_interface(name)}"]
        if current != DEFAULT_VRF:
            commands.append(f"no vrf member {validate_vrf_name(current)}")
        if vrf != DEFAULT_VRF:
            commands.append(f"vrf member {validate_vrf_name(vrf)}")
        if len(commands) == 1 or vrf == current:
            raise ValueError("nothing to change")
        self._send(commands, commands, self._target.timeout, allow_text=True)

    def set_static_route(self, vrf: str, prefix: str, next_hop: str, *, add: bool) -> None:
        """Add (``add=True``) or remove one static route in a VRF: ``ip route P NH``
        or ``ipv6 route P NH`` and their ``no`` forms, inside ``vrf context <vrf>``
        unless ``vrf`` is ``default``. Never in management."""
        line = static_route_line(prefix, next_hop)
        if not add:
            line = "no " + line
        commands = [line] if vrf == DEFAULT_VRF else [f"vrf context {validate_vrf_name(vrf)}", line]
        self._send(commands, commands, self._target.timeout, allow_text=True)

    def configure_protocol(
        self,
        protocol: str,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on a routing protocol's page (OSPF, BGP, HSRP, route-maps, ...).

        The lines are built here from the protocol's own description and the
        checked values (``routing_protocols.build_protocol_change``): entering the
        place (``router ospf core``, ``interface Vlan10``) and the one setting
        line, or making or deleting the place. Secrets are masked in error
        messages.
        """
        # Imported here: the protocol modules use this module's checks.
        from app.routing_protocols import build_protocol_change

        change = build_protocol_change(protocol, scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_spanning_tree(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Spanning tree page: a switch-wide line, one VLAN's,
        the MST region's, or one port's.

        The lines are built from the page's description and the checked values
        (``spanning_tree.build_stp_change``), as for the routing protocols.
        """
        # Imported here: the spanning tree description uses this module's checks.
        from app.spanning_tree import build_stp_change

        change = build_stp_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_vpc(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the vPC page: the vPC domain and its settings, or the peer-link
        and vPC number of a port-channel.

        The lines are built from the page's description and the checked values
        (``vpc.build_vpc_change``), as for spanning tree.
        """
        # Imported here: the vPC description uses this module's checks.
        from app.vpc import build_vpc_change

        change = build_vpc_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_vxlan(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the VXLAN page: the NVE interface and its member VNIs, a VLAN's
        VNI, the EVPN settings of a VNI, a VRF's VNI and route-targets, or the
        switch-wide EVPN lines.

        The lines are built from the page's description and the checked values
        (``vxlan.build_vxlan_change``), as for vPC.
        """
        # Imported here: the VXLAN description uses this module's checks.
        from app.vxlan import build_vxlan_change

        change = build_vxlan_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_monitor(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Monitor sessions page: a local or ERSPAN source session and
        its settings, a destination port, or the ERSPAN source address.

        The lines are built from the page's description and the checked values
        (``monitor.build_monitor_change``), as for vPC.
        """
        # Imported here: the monitor description uses this module's checks.
        from app.monitor import build_monitor_change

        change = build_monitor_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_qos(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the QoS page: a class-map or policy-map (classification,
        network-qos or queuing) and its classes, a port's incoming policy, or a policy
        applied to the system.

        The lines are built from the page's description and the checked values
        (``qos.build_qos_change``), as for the Monitor sessions page.
        """
        # Imported here: the QoS description uses this module's checks.
        from app.qos import build_qos_change

        change = build_qos_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_copp(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Control-plane policing page: a control-plane class-map or
        policy-map and its classes, the policy applied to the control plane, or its scale
        factor.

        The lines are built from the page's description and the checked values
        (``copp.build_copp_change``), as for the QoS page.
        """
        # Imported here: the CoPP description uses this module's checks.
        from app.copp import build_copp_change

        change = build_copp_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_pfc(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Priority flow control page: a port's PFC mode or watchdog, or
        the switch-wide watchdog or override.

        The lines are built from the page's description and the checked values
        (``pfc.build_pfc_change``), as for the Monitor sessions page.
        """
        # Imported here: the PFC description uses this module's checks.
        from app.pfc import build_pfc_change

        change = build_pfc_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_private_vlans(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Private VLANs page: a VLAN's type or secondary VLANs, a
        port's mode, host association, mapping or trunk lines, or a VLAN interface's
        mapping.

        The lines are built from the page's description and the checked values
        (``private_vlans.build_private_vlan_change``), as for the Monitor sessions page.
        """
        # Imported here: the Private VLANs description uses this module's checks.
        from app.private_vlans import build_private_vlan_change

        change = build_private_vlan_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_udld(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the UDLD page: a port's UDLD state or aggressive mode, or the
        switch-wide message interval or aggressive mode.

        The lines are built from the page's description and the checked values
        (``udld.build_udld_change``), as for the Monitor sessions page.
        """
        # Imported here: the UDLD description uses this module's checks.
        from app.udld import build_udld_change

        change = build_udld_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_vtp(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the VTP page: the switch's VTP mode, domain, version or password,
        or VTP on a port.

        The lines are built from the page's description and the checked values
        (``vtp.build_vtp_change``), as for the Monitor sessions page.
        """
        # Imported here: the VTP description uses this module's checks.
        from app.vtp import build_vtp_change

        change = build_vtp_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_dot1x(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the 802.1X page: the switch-wide 802.1X lines, or a port's
        port control, host mode, timers or MAC authentication bypass.

        The lines are built from the page's description and the checked values
        (``dot1x.build_dot1x_change``), as for the Monitor sessions page.
        """
        # Imported here: the 802.1X description uses this module's checks.
        from app.dot1x import build_dot1x_change

        change = build_dot1x_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_ip_sla(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the IP SLA page: what an entry measures and its settings, an
        entry's schedule, or its reactions and reaction trigger.

        The lines are built from the page's description and the checked values
        (``ip_sla.build_ip_sla_change``), as for the Monitor sessions page.
        """
        # Imported here: the IP SLA description uses this module's checks.
        from app.ip_sla import build_ip_sla_change

        change = build_ip_sla_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_errdisable(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Errdisable page: the causes it detects and recovers from, or
        the recovery interval.

        The lines are built from the page's description and the checked values
        (``errdisable.build_errdisable_change``), as for the Monitor sessions page.
        """
        # Imported here: the Errdisable description uses this module's checks.
        from app.errdisable import build_errdisable_change

        change = build_errdisable_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_callhome(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Call Home page: the contact details, the transport, a
        destination profile, Call Home on or off, or a test message.

        The lines are built from the page's description and the checked values
        (``callhome.build_callhome_change``), as for the Monitor sessions page.
        """
        # Imported here: the Call Home description uses this module's checks.
        from app.callhome import build_callhome_change

        change = build_callhome_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_scheduler(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Scheduler page: the log size, a job (made with its commands from
        the menu) or a schedule.

        The lines are built from the page's description and the checked values
        (``scheduler.build_scheduler_change``), as for the Monitor sessions page.
        """
        # Imported here: the Scheduler description uses this module's checks.
        from app.scheduler import build_scheduler_change

        change = build_scheduler_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_eem(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the EEM page: an applet (its event, actions and description) or an
        environment variable.

        The lines are built from the page's description and the checked values
        (``eem.build_eem_change``), as for the Monitor sessions page.
        """
        # Imported here: the EEM description uses this module's checks.
        from app.eem import build_eem_change

        change = build_eem_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_loopbacks(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Loopbacks page: make or delete a loopback, or set its
        description, addresses, VRF or state.

        The lines are built from the page's description and the checked values
        (``loopbacks.build_loopback_change``), as for the Monitor sessions page.
        """
        # Imported here: the Loopbacks description uses this module's checks.
        from app.loopbacks import build_loopback_change

        change = build_loopback_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_itd(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the ITD page: a device group and its probe, a node, a service and
        its lines, or a service's counters.

        The lines are built from the page's description and the checked values
        (``itd.build_itd_change``), as for the Monitor sessions page.
        """
        # Imported here: the ITD description uses this module's checks.
        from app.itd import build_itd_change

        change = build_itd_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_mpls(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the MPLS page: the feature set and static MPLS, the label range,
        MPLS on an interface, or a static binding and its next hops.

        The lines are built from the page's description and the checked values
        (``mpls.build_mpls_change``), as for the Monitor sessions page.
        """
        # Imported here: the MPLS description uses this module's checks.
        from app.mpls import build_mpls_change

        change = build_mpls_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_pbr(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Policy-based routing page: a route-map entry's match and set
        lines, a route-map's counters or deletion, an interface's policy.

        The lines are built from the page's description and the checked values
        (``pbr.build_pbr_change``), as for the Monitor sessions page.
        """
        # Imported here: the PBR description uses this module's checks.
        from app.pbr import build_pbr_change

        change = build_pbr_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_nat(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the NAT page: an interface's side, a static or dynamic translation,
        a pool, a timeout or limit, or clearing the translations or counters.

        The lines are built from the page's description and the checked values
        (``nat.build_nat_change``), as for the Monitor sessions page.
        """
        # Imported here: the NAT description uses this module's checks.
        from app.nat import build_nat_change

        change = build_nat_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_epbr(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Enhanced policy-based routing page: a service and its probe,
        an end-point or reverse end-point, a policy, a match and its spreading, a step of a
        chain, an interface's policy, or clearing a policy's counters.

        The lines are built from the page's description and the checked values
        (``epbr.build_epbr_change``), as for the Monitor sessions page. When they go inside
        an ePBR session and the switch refuses one, the session it left open is closed with
        ``abort``, so the next change starts clean.
        """
        # Imported here: the ePBR description uses this module's checks.
        from app.epbr import ABORT_LINE, SESSION_LINE, build_epbr_change

        change = build_epbr_change(scope, setting, action, ident, values)
        try:
            self._send(
                list(change.lines), list(change.labels), self._target.timeout, allow_text=True
            )
        except NxapiCommandError:
            if change.lines[:1] == (SESSION_LINE,):
                with contextlib.suppress(NxapiError):
                    abort = [SESSION_LINE, ABORT_LINE]
                    self._send(abort, abort, self._target.timeout, allow_text=True)
            raise

    def configure_track(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Tracked objects page: make or delete an object, or set its
        wait, VRF, list members or thresholds.

        The lines are built from the page's description and the checked values
        (``track.build_track_change``), as for the Monitor sessions page.
        """
        # Imported here: the Tracked objects description uses this module's checks.
        from app.track import build_track_change

        change = build_track_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_igmp_snooping(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the IGMP snooping page: a switch-wide or VLAN setting, a VLAN's router
        port, static group, report flooding port or report filter.

        The lines are built from the page's description and the checked values
        (``igmp_snooping.build_snooping_change``), as for the Monitor sessions page.
        """
        # Imported here: the page's description uses this module's checks.
        from app.igmp_snooping import build_snooping_change

        change = build_snooping_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_nbm(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Non-blocking multicast page: NBM's mode and flow defaults, a flow
        policy or one of its groups, a host policy entry or default, a flow definition, or an
        external link.

        The lines are built from the page's description and the checked values
        (``nbm.build_nbm_change``), as for the Monitor sessions page.
        """
        # Imported here: the page's description uses this module's checks.
        from app.nbm import build_nbm_change

        change = build_nbm_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_trm(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Multicast over VXLAN page: a switch-wide line, the NVE interface's
        multicast source, a layer 3 VNI's group, a VRF's MVPN settings, or a BGP overlay
        family.

        The lines are built from the page's description and the checked values
        (``trm.build_trm_change``), as for the Monitor sessions page.
        """
        # Imported here: the page's description uses this module's checks.
        from app.trm import build_trm_change

        change = build_trm_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_flexlink(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Flex Links page: a pair of an active and a backup port, or its
        preemption and multicast settings.

        The lines are built from the page's description and the checked values
        (``flexlink.build_flexlink_change``), as for the Monitor sessions page.
        """
        # Imported here: the page's description uses this module's checks.
        from app.flexlink import build_flexlink_change

        change = build_flexlink_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_vmtracker(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the VM Tracker page: fabric auto-configuration, a vCenter connection or
        one of its settings (the password masked in the labels), a port, or syncing a
        connection now.

        The lines are built from the page's description and the checked values
        (``vmtracker.build_vmtracker_change``), as for the Monitor sessions page.
        """
        # Imported here: the page's description uses this module's checks.
        from app.vmtracker import build_vmtracker_change

        change = build_vmtracker_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_evb(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Edge Virtual Bridging page: the VDP address, timers or batch
        answers.

        The lines are built from the page's description and the checked values
        (``evb.build_evb_change``), as for the Monitor sessions page.
        """
        # Imported here: the page's description uses this module's checks.
        from app.evb import build_evb_change

        change = build_evb_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_tunnel_encryption(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the VXLAN tunnel encryption page: a switch-wide line, a key chain or
        key (its string masked in the labels), a policy, a peer, or a link.

        The lines are built from the page's description and the checked values
        (``tunnel_encryption.build_tunnel_encryption_change``), as for the Monitor sessions
        page.
        """
        # Imported here: the page's description uses this module's checks.
        from app.tunnel_encryption import build_tunnel_encryption_change

        change = build_tunnel_encryption_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_ngoam(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> str | None:
        """One change on the VXLAN OAM page: a switch-wide line, a profile or flow line, loop
        detection, a counters' clear, or one of the tools.

        The lines are built from the page's description and the checked values
        (``ngoam.build_ngoam_change``), as for the Monitor sessions page. A tool (ping,
        traceroute or pathtrace nve) is one command typed outside configuration mode, whose
        printed answer is returned; it may take as long as its count and timeouts add up to
        (``ngoam.tool_wait``). Anything else returns None.
        """
        # Imported here: the page's description uses this module's checks.
        from app.ngoam import TOOLS, build_ngoam_change, tool_wait

        change = build_ngoam_change(scope, setting, action, ident, values)
        if scope not in TOOLS:
            self._send(
                list(change.lines), list(change.labels), self._target.timeout, allow_text=True
            )
            return None
        (line,) = change.lines
        wait = max(self._target.timeout, tool_wait(line))
        return self._exec_text(line, wait)

    def _exec_text(self, command: str, timeout: float) -> str:
        """One command typed outside configuration mode, built and checked by the caller,
        whose printed text is the answer (``cli_ascii``, as for ``show_text``)."""
        payload = self._post(build_payload([command], "cli_ascii"), timeout)
        entry = payload[0] if isinstance(payload, list) and payload else payload
        if not isinstance(entry, dict):
            raise NxapiProtocolError(f"no answer for {command!r}")
        if "error" in entry:
            raise NxapiCommandError(f"{command!r}: {error_message(entry['error'])}")
        result = entry.get("result")
        message = result.get("msg") if isinstance(result, dict) else None
        return message if isinstance(message, str) else ""

    def configure_programmability(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Programmability page: a gRPC, NETCONF or NX-SDK setting.

        The lines are built from the page's description and the checked values
        (``programmability.build_programmability_change``), as for the Monitor sessions page.
        """
        # Imported here: the page's description uses this module's checks.
        from app.programmability import build_programmability_change

        change = build_programmability_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_licensing(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Smart Licensing page: the licence reservation.

        The lines are built from the page's description and the checked values
        (``licensing.build_licensing_change``), as for the Monitor sessions page.
        """
        # Imported here: the page's description uses this module's checks.
        from app.licensing import build_licensing_change

        change = build_licensing_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_twamp(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the TWAMP server page: the server's port and idle time, or the
        responder line.

        The lines are built from the page's description and the checked values
        (``twamp.build_twamp_change``), as for the Monitor sessions page.
        """
        # Imported here: the page's description uses this module's checks.
        from app.twamp import build_twamp_change

        change = build_twamp_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_system_settings(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Switch-wide settings page: a logging, TCP, DNS, HTTP, XML server,
        ACL log, power, fan, LLDP, CDP, port-channel, boot, hardware or other switch-wide line,
        set or removed.

        The lines are built from the page's description and the checked values
        (``system_settings.build_system_settings_change``), as for the Monitor sessions page.
        """
        # Imported here: the page's description uses this module's checks.
        from app.system_settings import build_system_settings_change

        change = build_system_settings_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_interface_settings(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Interface settings page: a line of an Ethernet port, a
        port-channel, a sub-interface, mgmt0 or a port profile, set or removed, or a
        sub-interface made or deleted.

        The lines are built from the page's description and the checked values
        (``interface_settings.build_interface_settings_change``), as for the Switch-wide
        settings page.
        """
        # Imported here: the page's description uses this module's checks.
        from app.interface_settings import build_interface_settings_change

        change = build_interface_settings_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_rmon(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the RMON page: an event, an alarm or a high-capacity alarm, made or
        deleted.

        The lines are built from the page's description and the checked values
        (``rmon.build_rmon_change``), as for the Monitor sessions page.
        """
        # Imported here: the page's description uses this module's checks.
        from app.rmon import build_rmon_change

        change = build_rmon_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_analytics(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Flow analytics page: a flow exporter, record, monitor, profile,
        filter or event, or the system settings.

        The lines are built from the page's description and the checked values
        (``analytics.build_analytics_change``), as for the Monitor sessions page.
        """
        # Imported here: the page's description uses this module's checks.
        from app.analytics import build_analytics_change

        change = build_analytics_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_maintenance(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> str | None:
        """One change on the Maintenance mode page: a setting of how maintenance mode runs,
        or a snapshot (taken, deleted or compared).

        The lines are built from the page's description and the checked values
        (``maintenance.build_maintenance_change``). A snapshot's commands are typed outside
        configuration mode, and their printed answer is returned (taking one takes a few
        seconds, ``maintenance.SNAPSHOT_WAIT``); a setting returns None. Nothing here puts
        the switch into or out of maintenance mode.
        """
        # Imported here: the page's description uses this module's checks.
        from app.maintenance import EXEC_SCOPES, SNAPSHOT_WAIT, build_maintenance_change

        change = build_maintenance_change(scope, setting, action, ident, values)
        if scope not in EXEC_SCOPES:
            self._send(
                list(change.lines), list(change.labels), self._target.timeout, allow_text=True
            )
            return None
        (line,) = change.lines
        return self._exec_text(line, max(self._target.timeout, SNAPSHOT_WAIT))

    def configure_ptp(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the PTP page: a setting of the switch's PTP clock (source address,
        domain, priorities, limits, notifications) or of one port (PTP on or off, role,
        transmission, VLAN, message intervals, unicast peers).

        The lines are built from the page's description and the checked values
        (``ptp.build_ptp_change``), as for the Monitor sessions page.
        """
        # Imported here: the PTP description uses this module's checks.
        from app.ptp import build_ptp_change

        change = build_ptp_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_telemetry(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Telemetry page: the destination profile, or make, change or
        delete a destination group, sensor group or subscription.

        The lines are built from the page's description and the checked values
        (``telemetry.build_telemetry_change``), as for the Monitor sessions page.
        """
        # Imported here: the Telemetry description uses this module's checks.
        from app.telemetry import build_telemetry_change

        change = build_telemetry_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_aaa(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the AAA page: the sign-in, accounting and command authorization
        methods, a RADIUS or TACACS+ server or switch-wide setting, or a server group.

        The lines are built from the page's description and the checked values
        (``aaa.build_aaa_change``), as for the Monitor sessions page.
        """
        # Imported here: the AAA description uses this module's checks.
        from app.aaa import build_aaa_change

        change = build_aaa_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_pki(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the SSH and certificates page: a new SSH host key, a key pair, or
        a trustpoint (its settings, a PKCS#12 import, deleting its certificates).

        A new SSH key is made with SSH off (``no feature ssh``, the key, ``feature ssh``);
        when the switch refuses the key, ``feature ssh`` is sent again on its own so SSH
        is never left off. The lines are built by ``pki.build_pki_change``.
        """
        # Imported here: the description uses this module's checks.
        from app.pki import SSH_ON, build_pki_change

        change = build_pki_change(scope, setting, action, ident, values)
        try:
            self._send(
                list(change.lines), list(change.labels), self._target.timeout, allow_text=True
            )
        except NxapiCommandError:
            if SSH_ON in change.lines:
                self._send([SSH_ON], [SSH_ON], self._target.timeout, allow_text=True)
            raise

    def list_files(self) -> dict[str, Any]:
        """``dir bootflash:``: its files and folders with their sizes and dates, and the
        space used and free."""
        command = "dir bootflash:"
        (body,) = self._send([command], [command], self._target.timeout)
        return body

    def delete_file(self, name: str) -> None:
        """``delete bootflash:<name> no-prompt``: remove one file. ``name`` is checked to
        be a plain file name (no folder, no other file system) before anything is sent."""
        if not FLASH_FILE.fullmatch(name):
            raise ValueError(f"{name!r} is not a bootflash file name NXray deletes")
        command = f"delete bootflash:{name} no-prompt"
        (body,) = self._send([command], [command], self._target.timeout, allow_text=True)
        printed = str(body.get("text", body.get("msg", ""))).strip()
        if printed:
            raise NxapiCommandError(f"{command!r}: {printed}")

    def configure_tunnels(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Tunnels page: make or delete a tunnel, or set its mode,
        source, destination, transport VRF, TTL, address, description, MTU, VRF, path MTU
        discovery or state.

        The lines are built from the page's description and the checked values
        (``tunnels.build_tunnel_change``), as for the Monitor sessions page.
        """
        # Imported here: the Tunnels description uses this module's checks.
        from app.tunnels import build_tunnel_change

        change = build_tunnel_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_switch_admin(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Switch admin page: the hostname, banner, clock, DNS,
        logging and SNMP lines, and the NTP, DNS, logging and SNMP trap servers.

        The lines are built from the page's description and the checked values
        (``switch_admin.build_admin_change``), as for spanning tree. SNMP
        communities are masked in error messages.
        """
        # Imported here: the switch admin description uses this module's checks.
        from app.switch_admin import build_admin_change

        change = build_admin_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_acl(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the ACLs page: make or delete an IPv4, IPv6 or MAC ACL, an
        object group or a VLAN access map entry, add or remove one of their entries,
        apply one to an interface, port or VLANs, or size a TCAM region.

        The lines are built from the page's description and the checked values
        (``acls.build_acl_change``), as for spanning tree.
        """
        # Imported here: the ACL description uses this module's checks.
        from app.acls import build_acl_change

        change = build_acl_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_port_security(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the Port security page: one port's port security setting.

        The lines are built from the page's description and the checked values
        (``port_security.build_port_security_change``).
        """
        # Imported here: the port security description uses this module's checks.
        from app.port_security import build_port_security_change

        change = build_port_security_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def configure_dhcp(
        self,
        scope: str,
        setting: str,
        action: str,
        ident: dict[str, str],
        values: dict[str, str],
    ) -> None:
        """One change on the DHCP and ARP page: a DHCP snooping, DHCP relay, ARP
        inspection or IP Source Guard setting, switch-wide, on a port or on a layer 3
        interface, or an ARP ACL.

        The lines are built from the page's description and the checked values
        (``dhcp_security.build_dhcp_change``).
        """
        # Imported here: the DHCP description uses this module's checks.
        from app.dhcp_security import build_dhcp_change

        change = build_dhcp_change(scope, setting, action, ident, values)
        self._send(list(change.lines), list(change.labels), self._target.timeout, allow_text=True)

    def create_checkpoint(self, name: str) -> None:
        """``checkpoint nxray-<n>``: the switch keeps a copy of its running
        configuration under that name, to roll back to later."""
        self._checkpoint_command(f"checkpoint {validate_checkpoint_name(name)}")

    def delete_checkpoint(self, name: str) -> None:
        """``no checkpoint nxray-<n>``: delete one of NXray's checkpoints."""
        self._checkpoint_command(f"no checkpoint {validate_checkpoint_name(name)}")

    def rollback_to_checkpoint(self, name: str) -> str:
        """``rollback running-config checkpoint nxray-<n>``: make the running
        configuration that checkpoint again. NX-OS rolls back atomically: when a
        line fails, nothing changes. Sent with the switch admin login (the Config
        page asks for it each time); NXray's own role has no rule for it. Returns
        what the switch printed."""
        command = f"rollback running-config checkpoint {validate_checkpoint_name(name)}"
        timeout = max(self._target.timeout, ROLLBACK_TIMEOUT)
        (body,) = self._send([command], [command], timeout, allow_text=True)
        text = str(body.get("text", body.get("msg", "")))
        if "fail" in text.lower() or "error" in text.lower():
            raise NxapiCommandError(f"{command!r}: {text.strip()}")
        return text

    def _checkpoint_command(self, command: str) -> None:
        (body,) = self._send([command], [command], self._target.timeout, allow_text=True)
        text = str(body.get("text", body.get("msg", "")))
        if "fail" in text.lower() or "error" in text.lower() or "invalid" in text.lower():
            raise NxapiCommandError(f"{command!r}: {text.strip()}")

    def save_config(self) -> None:
        """``copy running-config startup-config``: keep changes over a reboot.

        Saves from this process run one after another (``_save_lock``).
        """
        command = "copy running-config startup-config"
        timeout = max(self._target.timeout, SAVE_CONFIG_TIMEOUT)
        if not _save_lock.acquire(timeout=timeout):
            raise NxapiCommandError(
                f"{command!r}: another save from NXray is still running; try again shortly"
            )
        try:
            (body,) = self._send([command], [command], timeout, allow_text=True)
        finally:
            _save_lock.release()
        # The switch reports a failed copy as text, not as an error.
        text = str(body.get("text", ""))
        if "fail" in text.lower() or "error" in text.lower():
            raise NxapiCommandError(f"{command!r}: {text.strip()}")

    def reload_switch(self) -> None:
        """Restart the switch: ``terminal dont-ask``, then ``reload``, as two commands
        of one request so the first still applies to the second.

        The switch drops the connection as it goes down, so no answer after the
        request was sent is the answer that means it is restarting. A refusal
        or an error answer raises NxapiCommandError.
        """
        commands = ["terminal dont-ask", "reload"]
        try:
            self._send(commands, commands, self._target.timeout, allow_text=True)
        except NxapiUnreachable:
            return

    def _send(
        self,
        commands: list[str],
        labels: list[str],
        timeout: float,
        allow_text: bool = False,
    ) -> list[dict[str, Any]]:
        """POST commands as one JSON-RPC request and parse the answer."""
        payload = self._post(build_payload(commands), timeout)
        return parse_response(payload, commands, labels, allow_text)

    def _post(self, body: list[dict[str, Any]], timeout: float) -> Any:
        """POST one JSON-RPC request; the decoded JSON answer, whatever its HTTP status."""
        try:
            response = self._http.post(self._target.url, json=body, timeout=timeout)
        except httpx.TimeoutException as exc:
            raise NxapiUnreachable(
                f"no answer from {self._target.host}:{self._target.port} within {timeout:g} seconds"
            ) from exc
        except httpx.HTTPError as exc:
            raise NxapiUnreachable(
                f"could not connect to {self._target.host}:{self._target.port}: {exc}"
            ) from exc

        if response.status_code in (401, 403):
            raise NxapiAuthError("the switch refused the NX-API username or password")

        # A rejected command comes back as HTTP 500 with a JSON-RPC error
        # body, so the body is read before the status decides anything.
        try:
            return response.json()
        except ValueError as exc:
            raise NxapiProtocolError(
                f"the switch answered HTTP {response.status_code} without JSON "
                "(is this address really NX-API?)"
            ) from exc
