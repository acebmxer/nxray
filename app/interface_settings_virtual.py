"""Interface settings for the interfaces that are not ports: VLAN interfaces, loopbacks, tunnels
and the NVE interface (#165).

Most of the lines of these interfaces are lines the port modules already describe
(``interface_settings_ip``, ``_link``, ``_layer2``): ``ip proxy-arp``, ``ipv6 nd ra-lifetime``,
``ipv6 mld version`` and the rest are typed the same on a VLAN interface as on a routed port. The
switch's own ``show cli list recurse`` (cisco-25gb, N9K-C92160YC-X, NX-OS 9.3(16), read
2026-12-13) says which of the four lists each: ``WIDEN`` names, for every setting of the port
modules that one of them lists, the extra kinds it belongs on (``V`` a VLAN interface, ``L`` a
loopback, ``T`` a tunnel, ``N`` the NVE interface). The lines only these interfaces have are
``ROWS`` below.

``interface nve1`` lists only ``shutdown``, ``description``, ``service-policy`` and ``qos-mode
pipe``; the first three are sent by the pages that already make and change the NVE interface, so
this page adds ``qos-mode pipe`` for it. A port profile of type interface-vlan takes the lines
of the VLAN interface, so they are listed on port profiles too (the switch refuses a line the
profile's type cannot take). None of the lines was typed on a switch: it is in production.
"""

from __future__ import annotations

from app.interface_settings_ip import IPV4, IPV6, ND
from app.interface_settings_kit import NVE, OTHER, PROFILE, VLAN, Row, row
from app.interface_settings_link import LINK
from app.protocols import Field
from app.protocols import number_field as num

# Kinds each setting of the port modules is also listed on, by setting key.
_VLAN_LOOPBACK_TUNNEL = (
    "ip_arp_gratuitous",
    "ip_arp_timeout",
    "ip_directed_broadcast",
    "ip_forward",
    "ip_load_sharing_pp",
    "ip_local_proxy_arp",
    "ip_port_unreachable",
    "ip_proxy_arp",
    "ip_redirects",
    "ip_unreachables",
    "ip_verify_unicast",
    "igmp_host_proxy",
    "igmp_query_timeout",
    "igmp_state_limit",
    "igmp_suppress",
    "ipv6_link_local_bia",
    "ipv6_redirects",
    "ipv6_unreachables",
    "ipv6_verify_unicast",
    "mld_version",
    "mld_access_group",
    "mld_group_timeout",
    "mld_immediate_leave",
    "mld_join_map",
    "mld_join_group",
    "mld_lmq_count",
    "mld_lmq_time",
    "mld_querier_timeout",
    "mld_query_interval",
    "mld_query_max_response",
    "mld_query_timeout",
    "mld_report_link_local",
    "mld_report_policy",
    "mld_robustness",
    "mld_startup_count",
    "mld_startup_interval",
    "mld_state_limit",
    "mld_static_oif_map",
    "mld_static_oif",
    "nd_dad_attempts",
    "nd_dadns",
    "nd_hop_limit",
    "nd_mac_extract",
    "nd_managed_flag",
    "nd_mtu",
    "nd_ns_interval",
    "nd_other_flag",
    "nd_prefix_default_noadv",
    "nd_prefix_default",
    "nd_prefix_noadv",
    "nd_prefix",
    "nd_ra_bootfile",
    "nd_ra_dns_search",
    "nd_ra_dns_search_suppress",
    "nd_ra_dns_server",
    "nd_ra_dns_server_suppress",
    "nd_ra_route_suppress",
    "nd_ra_interval",
    "nd_ra_lifetime",
    "nd_reachable_time",
    "nd_redirects",
    "nd_retrans_timer",
    "nd_route",
    "nd_router_preference",
    "nd_suppress_ra",
    "site_of_origin",
    "inherit_profile",
)

_WIDEN: dict[str, str] = {
    **dict.fromkeys(_VLAN_LOOPBACK_TUNNEL, "VLT"),
    "ip_unnumbered": "VT",  # a loopback takes no ``ip unnumbered``
    "shutdown_force": "VLN",
    "shutdown_lan": "VLN",
    "mac_ipv6_extract": "V",
    "medium": "V",
    "bandwidth_inherit": "V",
    "snmp_link_trap": "V",
    "untagged_cos": "T",
    "log_port_link": "L",
}

# The lines the switch's own list gives the interface types of other Nexus hardware (#171):
# virtual Ethernet, virtual Fibre Channel, Fibre Channel, MPLS-TE tunnels, pseudowires and the
# rest. Every one is a line a port or another interface has too; the new place only lets the
# page send it there.
_OTHER_INTERFACE = (
    "inherit_profile",
    "shutdown_force",
    "ip_unnumbered",
    "untagged_cos",
    "lldp_dcbx",
    "lldp_mgmt4",
    "lldp_mgmt6",
    "lldp_tlv_vlan",
)
WIDEN: dict[str, str] = {
    **_WIDEN,
    **{key: _WIDEN.get(key, "") + OTHER for key in _OTHER_INTERFACE},
}


ROWS: tuple[Row, ...] = (
    row(
        VLAN + PROFILE,
        "autostate",
        "Autostate",
        "autostate",
        group=LINK,
        help="On by default: the VLAN interface goes down when no port of its VLAN is up. "
        "Remove turns autostate off, so the interface stays up with no port.",
    ),
    row(
        VLAN + PROFILE,
        "carrier_delay",
        "Carrier delay",
        "carrier-delay {seconds}",
        num("seconds", "Seconds", 0, 60),
        no="no carrier-delay",
        group=LINK,
        help="How long the interface waits before it follows a change of its ports. The "
        "milliseconds form below replaces this one.",
    ),
    row(
        VLAN + PROFILE,
        "carrier_delay_msec",
        "Carrier delay in milliseconds",
        "carrier-delay msec {milliseconds}",
        num("milliseconds", "Milliseconds", 0, 1000),
        no="no carrier-delay",
        group=LINK,
    ),
    row(
        VLAN + PROFILE,
        "ip_drop_glean",
        "Drop packets that wait for ARP",
        "ip drop-glean",
        group=IPV4,
        help="Packets for an address the switch has not resolved yet are dropped instead of "
        "sent to the CPU.",
    ),
    row(
        VLAN + PROFILE,
        "ip_arp_delete_adj",
        "Delete the ARP entry when its MAC address is deleted",
        "ip arp delete-adj-on-mac-delete",
        group=IPV4,
    ),
    row(
        VLAN + PROFILE,
        "ip_arp_refresh_adj",
        "Refresh the ARP entry when its MAC address is deleted",
        "ip arp refresh-adj-on-mac-delete {milliseconds}",
        num("milliseconds", "Time-out (milliseconds)", 800, 2000),
        no="no ip arp refresh-adj-on-mac-delete",
        group=IPV4,
    ),
    row(
        VLAN + PROFILE,
        "ip_arp_unnum_svi_dup",
        "Duplicate address detection on an unnumbered VLAN interface",
        "ip arp unnum-svi-dup-ip-detection",
        group=IPV4,
    ),
    row(
        VLAN + PROFILE,
        "ipv6_forward",
        "IPv6 forwarding",
        "ipv6 forward",
        group=IPV6,
    ),
    row(
        VLAN + PROFILE,
        "nd_delete_adj",
        "Delete the neighbor entry when its MAC address is deleted",
        "ipv6 nd delete-adj-on-mac-delete",
        group=ND,
    ),
    row(
        VLAN + PROFILE,
        "nd_local_proxy",
        "Local proxy for a prefix",
        "ipv6 nd local-proxy {prefix} no-hw-flooding",
        Field(
            "prefix",
            "Prefix",
            "prefix6",
            hint="The addresses answered for",
            placeholder="2001:db8::/64",
        ),
        group=ND,
        help="Remove needs the same prefix.",
    ),
    row(
        NVE,
        "qos_mode_pipe",
        "QoS pipe mode",
        "qos-mode pipe",
        group=LINK,
        help="Set uses the pipe model: the QoS marking of the outer header is not copied from "
        "the inner one.",
    ),
)
