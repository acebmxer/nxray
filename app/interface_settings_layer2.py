"""Interface settings for switching: the ``switchport`` lines with no page, VLAN mapping, layer 2
protocol tunnelling, spanning tree per bridge domain, IPv6 first-hop security, multicast VLAN
registration, tap aggregation, and the port-channel and LACP lines (#164).

The lines come from the switch's own ``show cli list recurse`` (the interface modes of cisco-25gb,
N9K-C92160YC-X, NX-OS 9.3(16), read 2026-12-13), with the value ranges it prints. None of them
was typed on a switch: it is in production. Each goes through the usual confirm page, and a line
the switch refuses is shown with the switch's own reason.
"""

from __future__ import annotations

import ipaddress

from app.interface_settings_kit import (
    CHANNEL,
    ETHERNET,
    EVERYWHERE,
    MGMT,
    PROFILE,
    Row,
    flag,
    row,
)
from app.protocols import Field
from app.protocols import choice_field as pick
from app.protocols import number_field as num

SWITCHPORT = "Switchport"
VLAN_MAPPING = "VLAN mapping"
L2PT = "Layer 2 protocol tunnelling"
STP = "Spanning tree"
FHS = "IPv6 first-hop security"
MVR = "Multicast VLAN registration"
PORT_CHANNEL = "Port-channel and LACP"
OTHER = "Tap aggregation and MPLS"

_SWITCHED = ETHERNET + CHANNEL + PROFILE
_NO_MGMT = EVERYWHERE.replace(MGMT, "")
_PROTOCOLS = ("cdp", "dot1x", "stp", "stp-bridge", "vtp", "lldp", "lacp")


def _check_autostate(values: dict[str, str]) -> None:
    if values["change"] == "all" and values["vlans"]:
        raise ValueError("All VLANs takes no VLAN list")
    if values["change"] != "all" and not values["vlans"]:
        raise ValueError("VLANs is needed")


def _check_priority(values: dict[str, str]) -> None:
    if bool(values["cos"]) == bool(values["trust"]):
        raise ValueError("Priority extend takes a CoS value or trust: give one of them")


def _check_voice(values: dict[str, str]) -> None:
    voice = values["voice"]
    if voice in ("dot1p", "untagged"):
        return
    if not (voice.isascii() and voice.isdigit() and 1 <= int(voice) <= 4094):
        raise ValueError("Voice VLAN is a VLAN from 1 to 4094, dot1p or untagged")


def _check_mvr_group(values: dict[str, str]) -> None:
    group = values["group"]
    try:
        if "/" in group:
            network = ipaddress.IPv4Network(group)
            multicast = network.is_multicast
        else:
            multicast = ipaddress.IPv4Address(group).is_multicast
    except ValueError:
        raise ValueError("Group is a multicast address such as 239.1.1.1, or a prefix") from None
    if not multicast:
        raise ValueError(
            f"Group: {group} is not a multicast address (224.0.0.0 to 239.255.255.255)"
        )
    if "/" in group and (values["mask"] or values["count"]):
        raise ValueError("A group written as a prefix takes no mask and no count")
    if values["mask"] and values["count"]:
        raise ValueError("A group takes a mask or a count, not both")


ROWS: tuple[Row, ...] = (
    row(
        _SWITCHED,
        "sw_autostate",
        "Leave the port out of autostate",
        "switchport autostate exclude",
        group=SWITCHPORT,
        help="Set leaves this port out when the switch decides whether a VLAN interface is up.",
    ),
    row(
        _SWITCHED,
        "sw_autostate_vlans",
        "Leave the port out of autostate for VLANs",
        "switchport autostate exclude vlan[ {change}][ {vlans}]",
        pick(
            "change",
            "Change",
            ("add", "all", "except", "remove"),
            hint="Empty: exactly these VLANs",
            optional=True,
        ),
        Field("vlans", "VLANs", "vlans", optional=True, hint="10 or 10,20-30"),
        no="no switchport autostate exclude",
        group=SWITCHPORT,
        check=_check_autostate,
        help="Remove clears the port's autostate exclusion.",
    ),
    row(
        _SWITCHED,
        "sw_block",
        "Block unknown traffic leaving the port",
        "switchport block {block}",
        pick("block", "Block", ("unicast", "multicast")),
        group=SWITCHPORT,
        help="Stops the port sending unknown unicast or unknown multicast frames. Remove needs "
        "the same kind.",
    ),
    row(
        _SWITCHED,
        "sw_ethertype",
        "Ethertype of the VLAN tag",
        "switchport dot1q ethertype {ethertype}",
        pick("ethertype", "Ethertype", ("0x8100", "0x88A8", "0x9100")),
        no="no switchport dot1q ethertype",
        group=SWITCHPORT,
    ),
    row(
        ETHERNET + PROFILE,
        "sw_host",
        "Host port",
        "switchport host",
        group=SWITCHPORT,
        help="Set makes the port a host port: an access port in spanning-tree edge mode.",
    ),
    row(
        _SWITCHED,
        "sw_isolated",
        "Isolated port",
        "switchport isolated",
        group=SWITCHPORT,
        help="Set stops the port from exchanging traffic with the other isolated ports.",
    ),
    row(
        _SWITCHED,
        "sw_mac_learn_off",
        "Stop learning MAC addresses",
        "switchport mac-learn disable",
        group=SWITCHPORT,
        warning="Traffic from hosts behind the port is flooded while their addresses are not "
        "learned.",
    ),
    row(
        _SWITCHED,
        "sw_monitor",
        "Monitor ingress traffic on the port",
        "switchport monitor ingress[ {learning}]",
        flag("learning", "learning", "Keep learning addresses"),
        no="no switchport monitor",
        group=SWITCHPORT,
        warning="Remove takes the port out of any monitor-destination use too: the switch's "
        "own no form is not specific.",
    ),
    row(
        ETHERNET + PROFILE,
        "sw_priority_extend",
        "Priority of the traffic of an attached phone",
        "switchport priority extend[ cos {cos}][ {trust}]",
        num("cos", "CoS", 0, 7, optional=True, hint="Empty when trust is ticked"),
        flag("trust", "trust", "Trust the phone's own value"),
        no="no switchport priority extend",
        group=SWITCHPORT,
        check=_check_priority,
    ),
    row(
        _SWITCHED,
        "sw_multitag",
        "Allow multi-tagged frames on the trunk",
        "switchport trunk allow-multi-tag",
        group=SWITCHPORT,
    ),
    row(
        _SWITCHED,
        "sw_veb",
        "Virtual Ethernet bridge",
        "switchport virtual-ethernet-bridge",
        group=SWITCHPORT,
    ),
    row(
        ETHERNET + PROFILE,
        "sw_voice_vlan",
        "Voice VLAN",
        "switchport voice vlan {voice}",
        Field("voice", "Voice VLAN", "text", hint="A VLAN from 1 to 4094, dot1p or untagged"),
        no="no switchport voice vlan",
        group=SWITCHPORT,
        check=_check_voice,
    ),
    row(
        _SWITCHED,
        "vm_translate",
        "Translate a VLAN on the port",
        "switchport vlan mapping {original} {translated}",
        num("original", "VLAN on the wire", 1, 4094),
        num("translated", "VLAN inside the switch", 1, 4094),
        group=VLAN_MAPPING,
        help="Frames arriving with the first VLAN are handled as the second. Remove needs the "
        "same two numbers.",
    ),
    row(
        _SWITCHED,
        "vm_translate_inner",
        "Translate a VLAN on the port, by its inner tag",
        "switchport vlan mapping {original} inner {inner} {translated}",
        num("original", "Outer VLAN on the wire", 1, 4094),
        num("inner", "Inner VLAN on the wire", 1, 4094),
        num("translated", "VLAN inside the switch", 1, 4094),
        group=VLAN_MAPPING,
        help="Remove needs the same three numbers.",
    ),
    row(
        _SWITCHED,
        "vm_tunnel_all",
        "Tunnel every VLAN in a provider VLAN",
        "switchport vlan mapping all dot1q-tunnel {outer}",
        num("outer", "Provider VLAN", 1, 4094),
        no="no switchport vlan mapping all dot1q-tunnel",
        group=VLAN_MAPPING,
    ),
    row(
        _SWITCHED,
        "vm_tunnel",
        "Tunnel VLANs in a provider VLAN",
        "switchport vlan mapping {original} dot1q-tunnel {outer}",
        Field("original", "VLANs on the wire", "numlist", 1, 4094, hint="10 or 10,20-30"),
        num("outer", "Provider VLAN", 1, 4094),
        group=VLAN_MAPPING,
        help="Remove needs the same VLANs and provider VLAN.",
    ),
    row(
        _SWITCHED,
        "vm_tunnel_allowed",
        "VLANs allowed through the tunnel",
        "switchport vlan mapping dot1q-tunnel allowed-vlan {vlans}",
        Field("vlans", "VLANs", "numlist", 1, 4094, hint="10 or 10,20-30"),
        group=VLAN_MAPPING,
        help="Remove needs the same VLANs.",
    ),
    row(
        _SWITCHED,
        "vm_enable",
        "VLAN mapping on the port",
        "switchport vlan mapping enable",
        group=VLAN_MAPPING,
    ),
    row(
        _SWITCHED,
        "vm_remove_all",
        "Every VLAN mapping on the port",
        "switchport vlan mapping all",
        no="no switchport vlan mapping all",
        settable=False,
        group=VLAN_MAPPING,
        help="Only removed from here: Remove takes away all the port's translations.",
    ),
    row(
        _NO_MGMT,
        "l2pt",
        "Tunnel a layer 2 protocol",
        "l2protocol tunnel[ {protocol}]",
        pick(
            "protocol",
            "Protocol",
            _PROTOCOLS,
            hint="Empty: every protocol the switch can tunnel",
            optional=True,
        ),
        no="no l2protocol tunnel[ {protocol}]",
        group=L2PT,
    ),
    row(
        _NO_MGMT,
        "l2pt_double_tag",
        "Allow double-tagged frames",
        "l2protocol tunnel allow-double-tag",
        group=L2PT,
    ),
    row(
        _NO_MGMT,
        "l2pt_drop",
        "Tunnelled frames dropped above a rate",
        "l2protocol tunnel drop-threshold[ {protocol}] {packets}",
        pick("protocol", "Protocol", _PROTOCOLS, hint="Empty: every protocol", optional=True),
        num("packets", "Packets per second", 1, 4096),
        no="no l2protocol tunnel drop-threshold[ {protocol}]",
        group=L2PT,
    ),
    row(
        _NO_MGMT,
        "l2pt_shutdown",
        "Port shut down above a tunnelled-frame rate",
        "l2protocol tunnel shutdown-threshold[ {protocol}] {packets}",
        pick("protocol", "Protocol", _PROTOCOLS, hint="Empty: every protocol", optional=True),
        num("packets", "Packets per second", 1, 4096),
        no="no l2protocol tunnel shutdown-threshold[ {protocol}]",
        group=L2PT,
        warning="The port goes down when tunnelled frames pass this rate.",
    ),
    row(
        _NO_MGMT,
        "stp_bd_cost",
        "Spanning-tree cost per bridge domain",
        "spanning-tree bridge-domain {domains} cost {cost}",
        Field("domains", "Bridge domains", "numlist", 2, 3967, hint="10 or 10,20-30"),
        num("cost", "Cost", 1, 200000000),
        no="no spanning-tree bridge-domain {domains} cost",
        group=STP,
        help="Remove needs the bridge domains only.",
    ),
    row(
        _NO_MGMT,
        "stp_bd_cost_auto",
        "Automatic spanning-tree cost per bridge domain",
        "spanning-tree bridge-domain {domains} cost auto",
        Field("domains", "Bridge domains", "numlist", 2, 3967, hint="10 or 10,20-30"),
        group=STP,
    ),
    row(
        _NO_MGMT,
        "stp_bd_priority",
        "Spanning-tree port priority per bridge domain",
        "spanning-tree bridge-domain {domains} port-priority {priority}",
        Field("domains", "Bridge domains", "numlist", 2, 3967, hint="10 or 10,20-30"),
        num("priority", "Priority", 0, 224, hint="Multiples of 32"),
        no="no spanning-tree bridge-domain {domains} port-priority",
        group=STP,
        help="Remove needs the bridge domains only.",
    ),
    row(
        _NO_MGMT,
        "stp_lc_issu",
        "Spanning-tree line-card upgrade mode",
        "spanning-tree lc-issu {mode}",
        pick("mode", "Mode", ("auto", "disruptive", "non-disruptive")),
        no="no spanning-tree lc-issu",
        group=STP,
    ),
    row(
        _NO_MGMT,
        "fhs_dhcp_guard",
        "DHCPv6 guard",
        "ipv6 dhcp guard[ attach-policy {policy}]",
        Field("policy", "Policy", "name", optional=True, hint="Empty: the default guard"),
        no="no ipv6 dhcp guard[ attach-policy {policy}]",
        group=FHS,
        help="A policy is made on the Switch-wide settings page.",
    ),
    row(
        _NO_MGMT,
        "fhs_raguard",
        "Router-advertisement guard",
        "ipv6 nd raguard attach-policy {policy}",
        Field("policy", "Policy", "name"),
        group=FHS,
        help="A policy is made on the Switch-wide settings page. Remove needs the same policy.",
    ),
    row(
        _NO_MGMT,
        "fhs_snooping",
        "IPv6 snooping",
        "ipv6 snooping[ attach-policy {policy}]",
        Field("policy", "Policy", "name", optional=True, hint="Empty: the default policy"),
        no="no ipv6 snooping[ attach-policy {policy}]",
        group=FHS,
        help="A policy is made on the Switch-wide settings page.",
    ),
    row(
        ETHERNET + CHANNEL + PROFILE,
        "mvr_type",
        "Multicast VLAN registration type",
        "mvr-type {type}",
        pick("type", "Type", ("receiver", "source")),
        group=MVR,
        help="Remove needs the same type.",
    ),
    row(
        ETHERNET + CHANNEL + PROFILE,
        "mvr_vlan",
        "Multicast VLAN registration VLAN",
        "mvr-vlan {vlan}",
        num("vlan", "VLAN", 1, 3967),
        group=MVR,
        help="Remove needs the same VLAN.",
    ),
    row(
        ETHERNET + CHANNEL + PROFILE,
        "mvr_group",
        "Multicast group of the registration",
        "mvr-group {group}[ {mask}][ count {count}][ vlan {vlan}]",
        Field("group", "Group", "text", hint="239.1.1.1, or a range such as 239.1.1.0/24"),
        Field("mask", "Mask", "ipv4", optional=True, hint="255.255.255.0, with a group address"),
        num("count", "How many groups", 1, 64, optional=True, hint="Empty: this group only"),
        num("vlan", "VLAN", 1, 3967, optional=True),
        group=MVR,
        check=_check_mvr_group,
        help="A group address, with a mask or a count; or a group range written as a prefix. "
        "Remove needs the same group, mask, count and VLAN.",
    ),
    row(
        _NO_MGMT,
        "tap_aggregation",
        "Tap aggregation port",
        "mode tap-aggregation[ vlan {vlan}]",
        num("vlan", "VLAN", 2, 4095, optional=True),
        no="no mode tap-aggregation[ vlan {vlan}]",
        group=OTHER,
    ),
    row(
        _NO_MGMT,
        "mpls_acl",
        "MPLS ACL on the port",
        "mpls port access-group {acl} in",
        Field("acl", "ACL", "name"),
        group=OTHER,
        help="Remove needs the same ACL.",
    ),
    row(
        CHANNEL + PROFILE,
        "lacp_graceful",
        "LACP graceful convergence",
        "lacp graceful-convergence",
        group=PORT_CHANNEL,
    ),
    row(
        CHANNEL + PROFILE,
        "lacp_max_bundle",
        "Most member links in the bundle",
        "lacp max-bundle {links}",
        num("links", "Links", 1, 32),
        no="no lacp max-bundle",
        group=PORT_CHANNEL,
    ),
    row(
        CHANNEL + PROFILE,
        "lacp_mode_delay",
        "LACP delay before a member joins",
        "lacp mode delay",
        group=PORT_CHANNEL,
    ),
    row(
        CHANNEL + PROFILE,
        "lacp_suspend",
        "Suspend a member that gets no LACP",
        "lacp suspend-individual",
        group=PORT_CHANNEL,
        help="Set takes a member that gets no LACP messages out of use; Remove lets it carry "
        "traffic on its own.",
    ),
    row(
        CHANNEL + PROFILE,
        "lacp_vpc_convergence",
        "LACP convergence with vPC",
        "lacp vpc-convergence",
        group=PORT_CHANNEL,
    ),
    row(
        CHANNEL + PROFILE,
        "pc_bfd_destination",
        "BFD for the port-channel: destination",
        "port-channel bfd destination {address}",
        Field("address", "Address", "ip"),
        no="no port-channel bfd destination",
        group=PORT_CHANNEL,
    ),
    row(
        CHANNEL + PROFILE,
        "pc_bfd_start",
        "BFD for the port-channel: start",
        "port-channel bfd start[ {seconds}]",
        num("seconds", "Seconds", 60, 3600, optional=True, hint="Empty: the default"),
        no="no port-channel bfd start",
        group=PORT_CHANNEL,
    ),
    row(
        CHANNEL + PROFILE,
        "pc_bfd_track",
        "BFD for the port-channel: follow the member links",
        "port-channel bfd track-member-link",
        group=PORT_CHANNEL,
    ),
    row(
        CHANNEL + PROFILE,
        "pc_hash_distribution",
        "Hash distribution over the members",
        "port-channel port hash-distribution {type}",
        pick("type", "Type", ("adaptive", "fixed")),
        no="no port-channel port hash-distribution",
        group=PORT_CHANNEL,
    ),
    row(
        CHANNEL + PROFILE,
        "pc_load_defer",
        "Defer loading the members",
        "port-channel port load-defer",
        group=PORT_CHANNEL,
    ),
)
