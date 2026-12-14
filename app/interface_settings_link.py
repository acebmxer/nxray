"""Interface settings for the link, the media, power saving, logging and LLDP (#164).

Every line comes from the switch's own ``show cli list recurse`` (the interface modes of
cisco-25gb, N9K-C92160YC-X, NX-OS 9.3(16), read 2026-12-13), with the value ranges it prints.
None of these lines was typed on a switch: it is in production. Each goes through the usual
confirm page, and a line the switch refuses is shown with the switch's own reason.
"""

from __future__ import annotations

import re

from app.interface_settings_kit import (
    CHANNEL,
    ETHERNET,
    EVERYWHERE,
    MGMT,
    PROFILE,
    SUB,
    Row,
    at_least_one,
    flag,
    row,
)
from app.protocols import Field
from app.protocols import choice_field as pick
from app.protocols import number_field as num

LINK = "Link and media"
LOGGING = "Logging and SNMP"
LLDP = "LLDP"
CHASSIS = "Profiles and chassis"

_PORTS = ETHERNET + PROFILE


def _check_debounce(values: dict[str, str]) -> None:
    if values["up"] and values["time"] and not 1000 <= int(values["time"]) <= 10000:
        raise ValueError("Debounce time after link-up is 1000 to 10000 milliseconds")


def _check_site(values: dict[str, str]) -> None:
    community = values["community"]
    if not re.fullmatch(
        r"[0-9]{1,10}:[0-9]{1,10}|[0-9]{1,3}(?:\.[0-9]{1,3}){3}:[0-9]{1,5}", community
    ):
        raise ValueError("Site of origin is a number pair such as 65000:100, or 192.0.2.1:100")


ROWS: tuple[Row, ...] = (
    row(
        _PORTS,
        "beacon",
        "Beacon",
        "beacon",
        group=LINK,
        help="Set flashes the port's light so the port can be found. Remove stops it.",
    ),
    row(
        ETHERNET + CHANNEL + PROFILE,
        "buffer_boost",
        "Buffer boost",
        "buffer-boost",
        group=LINK,
        help="Set turns the port's buffer boost on; Remove turns it off.",
    ),
    row(
        _PORTS,
        "dfe_tuning_delay",
        "Receiver tuning delay",
        "dfe-tuning-delay {milliseconds}",
        num("milliseconds", "Milliseconds", 100, 10000),
        no="no dfe-tuning-delay",
        group=LINK,
        help="How long the port waits before it tunes its receiver (DFE).",
    ),
    row(
        _PORTS,
        "errdisable_acl",
        "Error-disable on an ACL exception",
        "errdisable port detect cause acl-exception",
        group=LINK,
        help="Set lets the port go into the error-disabled state when an ACL exception is "
        "detected; Remove stops that.",
    ),
    row(
        _PORTS,
        "ingress_mtu",
        "Largest frame accepted (ingress MTU)",
        "ingress-mtu {bytes}",
        num("bytes", "Bytes", 64, 9216),
        no="no ingress-mtu",
        group=LINK,
    ),
    row(
        _PORTS,
        "link_jitter",
        "Active jitter management",
        "link active-jitter-management",
        group=LINK,
    ),
    row(
        _PORTS,
        "link_debounce",
        "Link debounce",
        "link debounce[ {up}][ time {time}]",
        flag("up", "link-up", "Only after the link comes up"),
        num("time", "Milliseconds", 0, 10000, hint="After link-up: 1000 to 10000", optional=True),
        no="no link debounce[ {up}]",
        group=LINK,
        check=_check_debounce,
        help="How long the port waits before it reports a link change. Tick the box to debounce "
        "only the link coming up.",
    ),
    row(
        _PORTS,
        "link_dfe",
        "Adaptive receiver tuning",
        "link dfe adaptive-tuning",
        group=LINK,
    ),
    row(
        _PORTS,
        "link_loopback",
        "Link loopback",
        "link loopback",
        group=LINK,
        warning="The port loops its own traffic back: what it sends comes back to it.",
    ),
    row(
        _PORTS,
        "link_mac_up",
        "Wait before the MAC is up",
        "link mac-up timer {milliseconds}",
        num("milliseconds", "Milliseconds", 0, None),
        no="no link mac-up timer",
        group=LINK,
    ),
    row(
        _PORTS,
        "link_bringup",
        "Longest link bring-up",
        "link max-bringup timer {milliseconds}",
        num("milliseconds", "Milliseconds", 0, None),
        no="no link max-bringup timer",
        group=LINK,
    ),
    row(
        _PORTS,
        "link_reset_skip",
        "Skip the transmit reset",
        "link transmit reset-skip",
        group=LINK,
    ),
    row(
        _PORTS,
        "mdix_auto",
        "Automatic cable crossover (MDIX)",
        "mdix auto",
        group=LINK,
    ),
    row(
        ETHERNET + MGMT + PROFILE,
        "media_type",
        "Media type",
        "media-type {media}",
        pick("media", "Media", ("auto", "rj45", "sfp", "10g-tx")),
        no="no media-type",
        group=LINK,
        help="Which connector a port with more than one uses. Remove puts it back to the default.",
    ),
    row(
        ETHERNET + CHANNEL + PROFILE,
        "negotiate_auto",
        "Auto-negotiation",
        "negotiate auto",
        group=LINK,
    ),
    row(
        ETHERNET + CHANNEL + PROFILE,
        "negotiate_auto_25g",
        "Auto-negotiation at 25 Gb/s",
        "negotiate auto 25000",
        group=LINK,
    ),
    row(
        _PORTS,
        "power_eee",
        "Energy-efficient Ethernet",
        "power efficient-ethernet auto",
        group=LINK,
    ),
    row(
        _PORTS,
        "power_eee_sleep",
        "Energy-efficient Ethernet, aggressive sleep",
        "power efficient-ethernet sleep threshold aggressive",
        group=LINK,
    ),
    row(
        ETHERNET + MGMT + PROFILE,
        "speed_auto",
        "Speed negotiation, limited to speeds",
        "speed auto[ {speeds}]",
        pick(
            "speeds",
            "Speeds (Mb/s)",
            ("100", "100 1000", "100 1000 2500 5000", "2500 5000 10000"),
            hint="Empty: negotiate every speed the port has",
            optional=True,
        ),
        no="no speed",
        group=LINK,
        warning="Changing the speed can drop the link for a moment.",
        help="Remove puts the speed back to its default.",
    ),
    row(
        _PORTS,
        "speed_group",
        "Speed group",
        "speed-group {speed}",
        pick("speed", "Speed (Mb/s)", ("10000", "40000")),
        no="no speed-group",
        group=LINK,
        warning="Changing the speed group can drop the links of the ports in the group.",
    ),
    row(
        _PORTS,
        "timestamp",
        "Time-stamp source IDs",
        "timestamp[ ingress id {ingress}][ egress id {egress}]",
        num("ingress", "Ingress source ID", 0, None, optional=True),
        num("egress", "Egress source ID", 0, None, optional=True),
        no="no timestamp",
        group=LINK,
        check=at_least_one("ingress", "egress", label="Time-stamp source IDs"),
    ),
    row(
        _PORTS,
        "unidirectional",
        "Send only (unidirectional link)",
        "unidirectional send-only",
        group=LINK,
        warning="The port only sends: nothing it receives is handled.",
    ),
    row(
        ETHERNET + CHANNEL + PROFILE,
        "mac_packet_classify",
        "Classify packets by MAC",
        "mac packet-classify",
        group=LINK,
    ),
    row(
        EVERYWHERE.replace(MGMT, ""),
        "mac_ipv6_extract",
        "Take the MAC address from IPv6 addresses",
        "mac-address ipv6-extract",
        group=LINK,
    ),
    row(_PORTS, "ttag", "Time tag", "ttag", group=LINK),
    row(
        ETHERNET + CHANNEL + PROFILE,
        "ttag_marker",
        "Time-tag marker",
        "ttag-marker enable",
        group=LINK,
    ),
    row(
        EVERYWHERE.replace(MGMT, ""),
        "port_type",
        "Port type",
        "port-type {type}",
        pick("type", "Type", ("fabric",)),
        group=LINK,
    ),
    row(
        EVERYWHERE.replace(MGMT, ""),
        "medium",
        "Medium",
        "medium {medium}",
        pick("medium", "Medium", ("broadcast", "p2p")),
        group=LINK,
        help="Whether the link is treated as a shared medium or a point-to-point link.",
    ),
    row(
        EVERYWHERE.replace(MGMT, ""),
        "bandwidth_inherit",
        "Inherit the bandwidth",
        "bandwidth inherit[ {kbps}]",
        num("kbps", "Kbit/s", 1, 100000000, optional=True, hint="Empty: only inherit"),
        no="no bandwidth inherit",
        group=LINK,
    ),
    row(
        EVERYWHERE.replace(MGMT, ""),
        "untagged_cos",
        "Class of service of untagged traffic",
        "untagged cos {cos}",
        num("cos", "CoS", 0, 7),
        no="no untagged cos",
        group=LINK,
    ),
    row(
        SUB,
        "dot1q_encapsulation",
        "Sub-interface VLAN (encapsulation dot1q)",
        "encapsulation dot1q {vlan}",
        num("vlan", "VLAN", 1, 4094),
        no="no encapsulation dot1q",
        group=LINK,
        help="The VLAN whose tagged frames this sub-interface carries.",
    ),
    row(
        ETHERNET + CHANNEL + PROFILE,
        "storm_cpu_arp",
        "ARP storm control towards the CPU",
        "storm-control-cpu arp[ rate {pps}]",
        num("pps", "Packets per second", 1, 40000, optional=True, hint="Empty: the default rate"),
        no="no storm-control-cpu arp",
        group=LINK,
    ),
    row(
        EVERYWHERE,
        "shutdown_force",
        "Shutdown with the force option",
        "shutdown force",
        group=LINK,
        warning="The interface goes down: traffic through it stops.",
        help="Set shuts the interface down with the force option; Remove brings it back up.",
    ),
    row(
        ETHERNET + CHANNEL + PROFILE,
        "shutdown_lan",
        "Shutdown of the LAN side",
        "shutdown lan",
        group=LINK,
        warning="The port's LAN traffic stops.",
        help="Set shuts the port's LAN side down; Remove brings it back.",
    ),
    row(
        EVERYWHERE,
        "site_of_origin",
        "Site of origin",
        "site-of-origin {community}",
        Field("community", "Site of origin", "text", hint="65000:100 or 192.0.2.1:100"),
        no="no site-of-origin",
        group=LINK,
        check=_check_site,
    ),
    row(
        EVERYWHERE,
        "snmp_link_trap",
        "SNMP link-status traps",
        "snmp trap link-status",
        group=LOGGING,
        help="Set sends link-up and link-down traps for this interface (the default); Remove "
        "turns them off.",
    ),
    row(
        EVERYWHERE.replace(MGMT, ""),
        "log_port_link",
        "Log link-status changes",
        "logging event port link-status[ {default}]",
        flag("default", "default", "Follow the switch-wide setting"),
        no="no logging event port link-status[ {default}]",
        group=LOGGING,
        help="Set logs the interface's link going up and down; Remove stops the messages.",
    ),
    row(
        EVERYWHERE.replace(MGMT, ""),
        "log_port_trunk",
        "Log trunk-status changes",
        "logging event port trunk-status[ {default}]",
        flag("default", "default", "Follow the switch-wide setting"),
        no="no logging event port trunk-status[ {default}]",
        group=LOGGING,
        help="Set logs the interface becoming or ceasing to be a trunk; Remove stops the messages.",
    ),
    row(
        ETHERNET + MGMT + PROFILE,
        "lldp_dcbx",
        "LLDP DCBX version",
        "lldp dcbx version {version}",
        pick("version", "Version", ("auto", "cee", "ieee")),
        no="no lldp dcbx version",
        group=LLDP,
    ),
    row(
        ETHERNET + MGMT + PROFILE,
        "lldp_mgmt4",
        "LLDP management address (IPv4)",
        "lldp tlv-set management-address {address}",
        Field("address", "Address", "ipv4"),
        group=LLDP,
        help="The address LLDP advertises as this port's management address. Remove needs the "
        "same address.",
    ),
    row(
        ETHERNET + MGMT + PROFILE,
        "lldp_mgmt6",
        "LLDP management address (IPv6)",
        "lldp tlv-set management-address {address} ipv6",
        Field("address", "Address", "ipv6"),
        group=LLDP,
        help="Remove needs the same address.",
    ),
    row(
        ETHERNET + MGMT + PROFILE,
        "lldp_tlv_vlan",
        "LLDP VLAN in the port's advertisement",
        "lldp tlv-set vlan[ {vlan}]",
        num("vlan", "VLAN", 1, 4094, optional=True, hint="Empty: the port's own VLAN"),
        no="no lldp tlv-set vlan[ {vlan}]",
        group=LLDP,
    ),
    row(
        ETHERNET + CHANNEL + PROFILE,
        "chassis_associate",
        "Associate a chassis",
        "chassis associate {chassis} chassis-serial {chassis_serial} module-serial "
        "{module_serial} port-profile {profile} module-side {side}",
        num("chassis", "Chassis number", 1, 255),
        Field("chassis_serial", "Chassis serial number", "name"),
        Field("module_serial", "Module serial number", "name"),
        Field("profile", "Port profile", "name"),
        pick("side", "Module side", ("left", "right")),
        no="no chassis associate {chassis}",
        group=CHASSIS,
        help="Remove needs only the chassis number.",
    ),
    row(
        EVERYWHERE.replace(MGMT, ""),
        "inherit_profile",
        "Inherit a port profile",
        "inherit port-profile {profile}",
        Field("profile", "Port profile", "name", hint="A profile made on this page"),
        group=CHASSIS,
        help="Applies the profile's lines to this interface. Remove needs the same profile.",
    ),
)
