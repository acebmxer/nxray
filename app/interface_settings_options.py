"""Options of interface lines that the Interface settings page sent without them (#175): a
route preference and tag on an address, the IPv6 address kinds, storm control in packets per
second, a monitor port's buffer, the trunk VLANs to take away, ``channel-group ... force``, the
priority flow control options and a policy applied without counters.

The lines come from the switch's own ``show cli list recurse`` (the interface modes of
cisco-25gb, N9K-C92160YC-X, NX-OS 9.3(16)). None of them was typed on a switch: it is in
production. Each goes through the usual confirm page, and a line the switch refuses is shown with
the switch's own reason.
"""

from __future__ import annotations

from app.interface_settings_kit import (
    CHANNEL,
    ETHERNET,
    LOOPBACK,
    SUB,
    VLAN,
    Row,
    flag,
    row,
)
from app.protocols import Field
from app.protocols import choice_field as pick
from app.protocols import number_field as num

ADDRESS = "Addresses"
SWITCHED = "Switched port options"
PFC = "Priority flow control"
POLICY = "Policy"
_MOST = 4294967295
_ROUTED = ETHERNET + CHANNEL + SUB + VLAN + LOOPBACK
_PORTS = ETHERNET + CHANNEL


def _name(name: str, label: str, hint: str = "") -> Field:
    return Field(name, label, "name", hint=hint)


def _tag_needs_preference(values: dict[str, str]) -> None:
    if values.get("tag") and not values.get("preference"):
        raise ValueError("a route tag goes with a route preference: fill in both")


ROWS: tuple[Row, ...] = (
    row(
        _ROUTED,
        "ip_address_options",
        "IPv4 address with route preference and tag",
        "ip address {address}[ {secondary}][ route-preference {preference}][ tag {tag}]",
        Field("address", "Address", "ifaddr4", hint="192.0.2.1/24"),
        flag("secondary", "secondary", "Secondary address"),
        num("preference", "Route preference", 1, 255, "Of the interface's route (distance)"),
        num("tag", "Route tag", 0, _MOST),
        no="no ip address {address}",
        check=_tag_needs_preference,
        group=ADDRESS,
        help="The same address with the preference the switch gives the interface's route "
        "and a tag it carries into routing protocols. Remove deletes the address.",
    ),
    row(
        _ROUTED,
        "ipv6_address_options",
        "IPv6 address: EUI-64, anycast, preference and tag",
        "ipv6 address {address}[ {eui64}][ route-preference {preference}][ tag {tag}]"
        "[ {anycast}][ aggregate-prefix-length {aggregate}]",
        Field("address", "Address", "ifaddr6", hint="2001:db8::1/64"),
        flag("eui64", "eui64", "Build it from the port's MAC address"),
        num("preference", "Route preference", 1, 255),
        num("tag", "Route tag", 0, _MOST),
        flag("anycast", "anycast", "Anycast address"),
        num("aggregate", "Aggregate prefix length", 1, 127),
        no="no ipv6 address {address}",
        check=_tag_needs_preference,
        group=ADDRESS,
        help="The same address built from the port's MAC address (EUI-64), as an anycast "
        "address, with a route preference, a tag or an aggregate prefix length. Remove "
        "deletes the address.",
    ),
    row(
        _PORTS,
        "storm_control_pps",
        "Storm control in packets per second",
        "storm-control {kind} level pps {pps}",
        pick("kind", "Traffic", ("broadcast", "multicast", "unicast", "port")),
        num("pps", "Packets per second", 0, 200000000),
        no="no storm-control {kind} level pps",
        group=SWITCHED,
        help="Traffic above this rate is held back. Remove puts the kind back to no limit.",
    ),
    row(
        _PORTS,
        "monitor_buffer",
        "Monitor port buffer",
        "switchport mode monitor buffer-limit {limit}[ {unit}]",
        num("limit", "Buffer", 1, 36000),
        pick("unit", "Unit", ("bytes", "kbytes", "mbytes", "packets"), optional=True),
        no="no switchport mode monitor buffer-limit",
        group=SWITCHED,
        help="Makes the port a monitor (SPAN destination) port with this buffer.",
    ),
    row(
        _PORTS,
        "trunk_allowed_remove",
        "Trunk: take VLANs away",
        "switchport trunk allowed vlan remove {vlans}",
        Field("vlans", "VLANs", "vlans", hint="10 or 10,20-30", placeholder="10,20-30"),
        group=SWITCHED,
        removable=False,
        help="Takes these VLANs off the trunk's allowed list and leaves the rest.",
    ),
    row(
        ETHERNET,
        "channel_group_force",
        "Port-channel member (forced)",
        "channel-group {number} force mode {mode}",
        num("number", "Port-channel", 1, 4096),
        pick("mode", "Mode", ("active", "passive", "on")),
        no="no channel-group",
        group=SWITCHED,
        help="Adds the port to the port-channel even when its settings differ from the "
        "channel's: the port takes the channel's settings. Remove takes the port out.",
    ),
    row(
        _PORTS,
        "pfc_send_tlv",
        "Priority flow control on, send its TLV",
        "priority-flow-control mode on send-tlv",
        group=PFC,
        help="Priority flow control on, and the DCBX TLV that announces it is sent.",
    ),
    row(
        _PORTS,
        "pfc_watchdog_options",
        "Priority flow control watchdog: action and multiplier",
        "priority-flow-control watch-dog-interval on[ {disable_action}]"
        "[ interface-multiplier {multiplier}]",
        flag("disable_action", "disable-action", "Turn the watchdog's action off"),
        num("multiplier", "Interface multiplier", 1, 10),
        group=PFC,
        help="The watchdog on this port, with its action turned off or a multiplier for the "
        "wait before it acts.",
    ),
    row(
        _PORTS,
        "service_policy_qos_no_stats",
        "Incoming policy, without counters",
        "service-policy type qos input {policy} no-stats",
        _name("policy", "Policy-map", "A classification policy-map made on the QoS page"),
        group=POLICY,
        help="Marks and limits the traffic coming in on this port and keeps no counters. "
        "To take it off, type the same policy again.",
    ),
    row(
        _PORTS,
        "service_policy_queuing_no_stats",
        "Queuing policy (output), without counters",
        "service-policy type queuing output {policy} no-stats",
        _name("policy", "Policy-map", "A queuing policy-map made on the QoS page"),
        group=POLICY,
        help="Applies the queuing policy to this port's output queues and keeps no counters. "
        "To take it off, type the same policy again.",
    ),
)
