"""Interface settings for lines that features add to a port (#173): 802.1X, DHCP relay, UDP relay,
PTP, vPC orphan ports, the 802.1Q tag strip and trunk pruning.

The lines come from the switch's own ``show cli list recurse`` read with each feature turned on
(cisco-25gb, N9K-C92160YC-X, NX-OS 9.3(16), 2026-12-14); the interfaces that take each are the
modes that list it. None of them was typed on a switch: it is in production, and the features are
off. Each goes through the usual confirm page, and a line the switch refuses is shown with the
switch's own reason.
"""

from __future__ import annotations

from app.interface_settings_kit import (
    CHANNEL,
    ETHERNET,
    LOOPBACK,
    NVE,
    PROFILE,
    SUB,
    TUNNEL,
    VLAN,
    Row,
    row,
)
from app.protocols import Field
from app.protocols import choice_field as pick
from app.protocols import number_field as num

DOT1X = "802.1X"
DHCP_RELAY = "DHCP and UDP relay"
PASSIVE = "Back to the default: passive"
PTP = "PTP"
VPC = "vPC"
TRUNK = "Trunk pruning"
EVPN = "EVPN and VXLAN"

# The interfaces that route, as the switch lists the relay lines: every kind but mgmt0.
_ROUTED = ETHERNET + CHANNEL + SUB + PROFILE + VLAN + LOOPBACK + TUNNEL
_PORT_OR_PROFILE = ETHERNET + PROFILE
_ROUTING_PORTS = ETHERNET + CHANNEL + SUB + PROFILE + TUNNEL + VLAN
_VPC_KINDS = ETHERNET + CHANNEL + PROFILE + SUB + TUNNEL
_SWITCHED = ETHERNET + CHANNEL + PROFILE


def _check_order(values: dict[str, str]) -> None:
    words = values["order"].split()
    if not words or any(word not in ("mab", "dot1x") for word in words):
        raise ValueError("Order is the words mab and dot1x, such as: mab dot1x")


def _check_pruning(values: dict[str, str]) -> None:
    if values["how"] in ("all", "none"):
        if values["vlans"]:
            raise ValueError(f"{values['how'].capitalize()} takes no VLAN list")
    elif not values["vlans"]:
        raise ValueError("VLANs is needed")


_EVPN_PORTS = ETHERNET + CHANNEL + SUB + PROFILE + VLAN

ROWS_EVPN: tuple[Row, ...] = (
    row(
        _EVPN_PORTS,
        "evpn_core_tracking",
        "EVPN multihoming core tracking",
        "evpn multihoming core-tracking",
        group=EVPN,
        help="Take the Ethernet segment down when the core links are lost. Needs the nv overlay "
        "feature.",
    ),
    row(
        _EVPN_PORTS,
        "evpn_fabric_tracking",
        "EVPN multisite fabric tracking",
        "evpn multisite fabric-tracking",
        group=EVPN,
        help="Track this interface as a link towards the fabric. Needs the nv overlay feature.",
    ),
    row(
        _EVPN_PORTS,
        "evpn_dci_tracking",
        "EVPN multisite DCI tracking",
        "evpn multisite dci-tracking",
        group=EVPN,
        help="Track this interface as a link towards the data center interconnect. Needs the nv "
        "overlay feature.",
    ),
    row(
        ETHERNET + CHANNEL + SUB + PROFILE,
        "fabric_inherit_profile_map",
        "Fabric profile map",
        "fabric database inherit-profile-map {map}",
        num("map", "Profile map", 2, 4096),
        no="no fabric database inherit-profile-map",
        group=EVPN,
        help="Needs the fabric forwarding feature.",
    ),
    row(
        VLAN,
        "fabric_forwarding_mode",
        "Fabric forwarding mode",
        "fabric forwarding mode anycast-gateway",
        no="no fabric forwarding mode",
        group=EVPN,
        help="Make this VLAN interface an anycast gateway. Needs the fabric forwarding feature.",
    ),
    row(
        CHANNEL,
        "ethernet_segment",
        "Ethernet segment",
        "ethernet-segment {segment}",
        num("segment", "Segment", 1, 65535),
        group=EVPN,
        help="Put this port-channel in an EVPN Ethernet segment. Needs the nv overlay feature.",
    ),
    row(
        NVE,
        "nve_auto_remap",
        "Remap replication servers by themselves",
        "auto-remap-replication-servers",
        group=EVPN,
        help="Needs the nv overlay feature.",
    ),
    row(
        NVE,
        "nve_host_reachability_controller",
        "Host reachability through a controller",
        "host-reachability protocol controller 1",
        no="no host-reachability protocol controller 1",
        group=EVPN,
        help="Learn hosts from controller 1 instead of BGP.",
    ),
    row(
        NVE,
        "nve_host_reachability_openflow",
        "Host reachability through OpenFlow",
        "host-reachability protocol openflow",
        group=EVPN,
        help="Learn hosts through OpenFlow. Needs the openflow feature.",
    ),
    row(
        NVE,
        "nve_host_reachability_openflow_ir",
        "Host reachability through OpenFlow with ingress replication",
        "host-reachability protocol openflow-ir",
        group=EVPN,
        help="Learn hosts through OpenFlow, with ingress replication. Needs the openflow feature.",
    ),
    row(
        NVE,
        "nve_border_gateway_interface",
        "Multisite border gateway interface",
        "multisite border-gateway interface {source}",
        Field("source", "Interface", "ifname", hint="A loopback, such as loopback100"),
        group=EVPN,
        help="The loopback this switch uses as a multisite border gateway.",
    ),
    row(
        NVE,
        "nve_overlay_encapsulation",
        "Overlay encapsulation",
        "overlay-encapsulation {kind}",
        pick("kind", "Encapsulation", ("vxlan", "vxlan-with-tag")),
        no="no overlay-encapsulation",
        group=EVPN,
    ),
    row(
        NVE,
        "nve_overlay_encapsulation_tcf",
        "Overlay encapsulation, with control frames tunnelled",
        "overlay-encapsulation {kind} tunnel-control-frames[ {protocol}]",
        pick("kind", "Encapsulation", ("vxlan", "vxlan-with-tag")),
        pick("protocol", "Protocol", ("LACP",), optional=True),
        no="no overlay-encapsulation",
        group=EVPN,
        help="Also carry the control frames of the protocol through the tunnel.",
    ),
    row(
        NVE,
        "nve_redundancy_group",
        "Redundancy group",
        "redundancy-group",
        group=EVPN,
    ),
    row(
        NVE,
        "nve_source_hold_down",
        "Source interface hold-down time",
        "source-interface hold-down-time {seconds}",
        num("seconds", "Seconds", 1, 1500),
        no="no source-interface hold-down-time {seconds}",
        group=EVPN,
        help="How long the NVE interface waits after its source interface comes up.",
    ),
    row(
        NVE,
        "nve_suppress_mac_route",
        "Suppress MAC routes",
        "suppress mac-route",
        group=EVPN,
    ),
)

ROWS: tuple[Row, ...] = (
    row(
        _ROUTING_PORTS,
        "default_ospf_passive",
        "OSPF passive: back to the default",
        "default ip ospf passive-interface",
        group=PASSIVE,
        removable=False,
        help="Put OSPF's passive setting on this interface back to what the switch does "
        "without it. The OSPF page sets it.",
    ),
    row(
        _ROUTING_PORTS,
        "default_ospfv3_passive",
        "OSPFv3 passive: back to the default",
        "default ospfv3 passive-interface",
        group=PASSIVE,
        removable=False,
        help="Put OSPFv3's passive setting on this interface back to its default.",
    ),
    row(
        _ROUTED,
        "default_isis_passive",
        "IS-IS passive: back to the default",
        "default isis passive-interface",
        group=PASSIVE,
        removable=False,
        help="Put IS-IS's passive setting on this interface back to its default.",
    ),
    row(
        _ROUTED,
        "default_eigrp_passive",
        "EIGRP passive (IPv4): back to the default",
        "default ip passive-interface eigrp {tag}",
        Field("tag", "EIGRP process", "name", hint="The process name given when it was made"),
        group=PASSIVE,
        removable=False,
    ),
    row(
        _ROUTED,
        "default_eigrp_passive6",
        "EIGRP passive (IPv6): back to the default",
        "default ipv6 passive-interface eigrp {tag}",
        Field("tag", "EIGRP process", "name", hint="The process name given when it was made"),
        group=PASSIVE,
        removable=False,
    ),
    row(
        _PORT_OR_PROFILE,
        "dot1x_order",
        "Order of 802.1X and MAC authentication",
        "dot1x authentication order {order}",
        Field("order", "Order", "text", hint="mab and dot1x, in the order they are tried"),
        no="no dot1x authentication order {order}",
        group=DOT1X,
        check=_check_order,
        help="Which sign-in method the port tries first. Needs the dot1x feature.",
    ),
    row(
        _PORT_OR_PROFILE,
        "dot1x_mab_eap",
        "MAC authentication over EAP",
        "dot1x mac-auth-bypass eap",
        group=DOT1X,
        help="Send the MAC address as an EAP request. Needs the dot1x feature.",
    ),
    row(
        ETHERNET + CHANNEL + PROFILE,
        "dhcp_option82_circuit",
        "DHCP option 82 circuit ID",
        "ip dhcp option82 suboption circuit-id {circuit}",
        Field("circuit", "Circuit ID", "text", hint="Text sent as the circuit ID"),
        group=DHCP_RELAY,
        help="What the relay writes in the circuit ID of option 82. Needs the dhcp feature.",
    ),
    row(
        _ROUTED,
        "dhcp_smart_relay",
        "DHCP smart relay",
        "ip dhcp smart-relay",
        group=DHCP_RELAY,
        help="Retry a request from another address of the interface when the server does not "
        "answer. Needs the dhcp feature.",
    ),
    row(
        _ROUTED,
        "udp_relay_group",
        "UDP relay to an address group",
        "ip udp relay addrgroup {group}",
        Field("group", "Address group", "name", hint="An object group of server addresses"),
        group=DHCP_RELAY,
        help="Forward the UDP broadcasts of the relayed ports to these servers.",
    ),
    row(
        _ROUTED,
        "udp_relay_subnet_broadcast",
        "UDP relay as a subnet broadcast",
        "ip udp relay subnet-broadcast",
        group=DHCP_RELAY,
        help="Forward UDP broadcasts as subnet broadcasts.",
    ),
    row(
        _PORT_OR_PROFILE,
        "ptp_mac_forwardable",
        "PTP: forwardable destination MAC with no match",
        "ptp destination-mac forwardable rx-no-match {no_match}",
        pick("no_match", "When no match", ("accept", "drop", "follow-rx")),
        no="no ptp destination-mac forwardable rx-no-match",
        group=PTP,
        help="What the port does with a PTP frame sent to the forwardable MAC when it "
        "matches nothing.",
    ),
    row(
        _PORT_OR_PROFILE,
        "ptp_mac_non_forwardable",
        "PTP: non-forwardable destination MAC with no match",
        "ptp destination-mac non-forwardable rx-no-match {no_match}",
        pick("no_match", "When no match", ("accept", "drop", "follow-rx")),
        no="no ptp destination-mac non-forwardable rx-no-match",
        group=PTP,
    ),
    row(
        _PORT_OR_PROFILE,
        "ptp_delay_threshold",
        "PTP: neighbor propagation delay limit",
        "ptp neighbor propagation-delay-threshold {nanoseconds}",
        num("nanoseconds", "Nanoseconds", 5, 2000000),
        no="no ptp neighbor propagation-delay-threshold",
        group=PTP,
    ),
    row(
        _PORT_OR_PROFILE,
        "ptp_profile_override",
        "PTP: use this port's profile",
        "ptp profile-override",
        group=PTP,
    ),
    row(
        _PORT_OR_PROFILE,
        "ptp_transport_ethernet",
        "PTP: carry over Ethernet",
        "ptp transport ethernet",
        group=PTP,
    ),
    row(
        _PORT_OR_PROFILE,
        "ptp_transport_ipv4",
        "PTP: carry over IPv4",
        "ptp transport ipv4",
        group=PTP,
    ),
    row(
        _PORT_OR_PROFILE,
        "ttag_strip",
        "Strip the extra tag",
        "ttag-strip",
        group="Tag handling",
        help="Take the tag added by the timestamp tagging (ttag) off outgoing frames.",
    ),
    row(
        _VPC_KINDS,
        "vpc_orphan_suspend",
        "Suspend an orphan port when the peer link fails",
        "vpc orphan-port suspend",
        group=VPC,
        help="A port with no vPC member on the other switch is suspended when the peer link "
        "goes down. Needs the vpc feature.",
    ),
    row(
        _SWITCHED,
        "trunk_pruning",
        "VLANs pruned from the trunk",
        "switchport trunk pruning vlan[ {how}][ {vlans}]",
        Field(
            "how",
            "Change",
            "choice",
            choices=("add", "remove", "except", "all", "none"),
            optional=True,
            hint="Empty: the VLANs below replace the list now set; all or none take no VLANs",
        ),
        Field("vlans", "VLANs", "numlist", 2, 1001, optional=True, hint="10 or 10,20-30"),
        no="no switchport trunk pruning vlan",
        group=TRUNK,
        check=_check_pruning,
        help="VLANs 2 to 1001 the trunk stops carrying when no switch beyond it needs them.",
    ),
)

FHRP = "First-hop redundancy"

ROWS_FHRP: tuple[Row, ...] = (
    row(
        _ROUTING_PORTS,
        "fhrp_delay_minimum",
        "First-hop redundancy: delay after the interface comes up",
        "fhrp delay minimum {seconds}",
        num("seconds", "Seconds", 0, 3600, "Default 0"),
        no="no fhrp delay minimum",
        group=FHRP,
        help="How long HSRP and VRRP wait after this interface comes up before they start.",
    ),
    row(
        _ROUTING_PORTS,
        "fhrp_delay_reload",
        "First-hop redundancy: delay after a restart",
        "fhrp delay reload {seconds}",
        num("seconds", "Seconds", 0, 3600, "Default 0"),
        no="no fhrp delay reload",
        group=FHRP,
        help="How long HSRP and VRRP wait after the switch restarts before they start here.",
    ),
)

ROWS_RIP: tuple[Row, ...] = (
    row(
        _ROUTING_PORTS,
        "rip_shutdown",
        "Shut down RIP here",
        "rip shutdown",
        group="RIP",
        help="Keep RIP from running on this interface without removing its other RIP lines. "
        "Needs the rip feature.",
    ),
)

ROWS = (*ROWS, *ROWS_EVPN, *ROWS_FHRP, *ROWS_RIP)
