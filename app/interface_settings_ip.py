"""Interface settings for IPv4, IGMP, IPv6, MLD and IPv6 neighbor discovery (#164).

The lines come from the switch's own ``show cli list recurse`` (the interface modes of cisco-25gb,
N9K-C92160YC-X, NX-OS 9.3(16), read 2026-12-13), with the value ranges it prints. None of them
was typed on a switch: it is in production. Each goes through the usual confirm page, and a line
the switch refuses is shown with the switch's own reason.

The VLAN-interface-only lines of the same issue (``autostate``, ``carrier-delay``, ``ip
drop-glean``, ``ip arp delete-adj-on-mac-delete``, ``ip arp refresh-adj-on-mac-delete``, ``ip arp
unnum-svi-dup-ip-detection``, ``ipv6 forward``, ``ipv6 nd delete-adj-on-mac-delete``, ``ipv6 nd
local-proxy`` and ``qos-mode pipe``) are listed only for VLAN, NVE and loopback modes, not for
ports; they belong with #165.
"""

from __future__ import annotations

from app.interface_settings_kit import (
    CHANNEL,
    ETHERNET,
    EVERYWHERE,
    PROFILE,
    SUB,
    Row,
    at_least_one,
    flag,
    lifetime,
    row,
)
from app.protocols import Field
from app.protocols import choice_field as pick
from app.protocols import number_field as num

IPV4 = "IPv4"
IGMP = "IGMP"
IPV6 = "IPv6"
MLD = "MLD"
ND = "IPv6 neighbor discovery"

# The interfaces that route: every kind but mgmt0.
_ROUTED = ETHERNET + CHANNEL + SUB + PROFILE
_PREFERENCES = ("High", "Medium", "Low")
_MOST = 4294967295


def _name(name: str, label: str, optional: bool = False, hint: str = "") -> Field:
    return Field(name, label, "name", optional=optional, hint=hint)


def _check_host_proxy(values: dict[str, str]) -> None:
    if values["route_map"] and values["prefix_list"]:
        raise ValueError("Host proxy takes a route map or a prefix list, not both")


def _check_state_limit(values: dict[str, str]) -> None:
    if bool(values["route_map"]) != bool(values["reserved"]):
        raise ValueError("Reserved needs a route map and a number: fill in both or neither")


def _check_prefix(values: dict[str, str]) -> None:
    for name, label in (("valid", "Valid lifetime"), ("preferred", "Preferred lifetime")):
        if values[name]:
            lifetime(values[name], label)
    if bool(values["valid"]) != bool(values["preferred"]):
        raise ValueError("Valid and preferred lifetime go together: fill in both or neither")
    flags = values["no_autoconfig"] or values["no_onlink"] or values["off_link"]
    if flags and not values["valid"]:
        raise ValueError("The prefix flags need the two lifetimes")


def _check_route(values: dict[str, str]) -> None:
    lifetime(values["lifetime"], "Lifetime")


def _check_dns(values: dict[str, str]) -> None:
    if values["lifetime"]:
        lifetime(values["lifetime"], "Lifetime")


def _check_bootfile(values: dict[str, str]) -> None:
    if " " in values["url"]:
        raise ValueError("Boot file URL has no spaces")


_VALID = Field("valid", "Valid lifetime", "text", optional=True, hint="Seconds, or infinite")
_PREFERRED = Field(
    "preferred", "Preferred lifetime", "text", optional=True, hint="Seconds, or infinite"
)
_PREFIX_FLAGS = (
    flag("no_autoconfig", "no-autoconfig", "No automatic address configuration"),
    flag("no_onlink", "no-onlink", "Not on-link"),
    flag("off_link", "off-link", "Off-link"),
)
_PREFIX_LINE = "[ {valid} {preferred}][ {no_autoconfig}][ {no_onlink}][ {off_link}]"


def _mld(
    key: str,
    label: str,
    word: str,
    low: int,
    high: int,
    unit: str = "Seconds",
    help: str = "",
) -> Row:
    """One MLD setting that takes a whole number."""
    return row(
        _ROUTED,
        f"mld_{key}",
        label,
        f"ipv6 mld {word} {{value}}",
        num("value", unit, low, high),
        no=f"no ipv6 mld {word}",
        group=MLD,
        help=help,
    )


ROWS: tuple[Row, ...] = (
    row(
        EVERYWHERE,
        "ip_arp_gratuitous",
        "Gratuitous ARP",
        "ip arp gratuitous {what}",
        pick("what", "Kind", ("update", "request", "hsrp duplicate")),
        group=IPV4,
        help="Remove needs the same kind.",
    ),
    row(
        _ROUTED,
        "ip_arp_timeout",
        "ARP cache timeout",
        "ip arp timeout {seconds}",
        num("seconds", "Seconds", 60, 28800),
        no="no ip arp timeout",
        group=IPV4,
    ),
    row(
        EVERYWHERE,
        "ip_directed_broadcast",
        "Directed broadcasts",
        "ip directed-broadcast[ {acl}]",
        _name("acl", "ACL", optional=True, hint="Empty: every directed broadcast"),
        no="no ip directed-broadcast[ {acl}]",
        group=IPV4,
        warning="Directed broadcasts are forwarded into the network behind the interface.",
    ),
    row(_ROUTED, "ip_forward", "IP forwarding", "ip forward", group=IPV4),
    row(
        _ROUTED,
        "ip_load_sharing_pp",
        "Load sharing per packet",
        "ip load-sharing per-packet",
        group=IPV4,
        help="Set shares traffic over equal-cost paths packet by packet; this can reorder "
        "packets of one flow.",
    ),
    row(
        _ROUTED,
        "ip_local_proxy_arp",
        "Local proxy ARP",
        "ip local-proxy-arp[ {no_flooding}]",
        flag("no_flooding", "no-hw-flooding", "Do not flood in hardware"),
        no="no ip local-proxy-arp[ {no_flooding}]",
        group=IPV4,
    ),
    row(
        EVERYWHERE,
        "ip_port_unreachable",
        "Port-unreachable messages",
        "ip port-unreachable",
        group=IPV4,
    ),
    row(_ROUTED, "ip_proxy_arp", "Proxy ARP", "ip proxy-arp", group=IPV4),
    row(EVERYWHERE, "ip_redirects", "ICMP redirects", "ip redirects", group=IPV4),
    row(
        _ROUTED,
        "ip_unnumbered",
        "Borrow the address of another interface",
        "ip unnumbered {interface}",
        Field("interface", "Interface", "ifname", hint="The interface whose address is used"),
        no="no ip unnumbered",
        group=IPV4,
    ),
    row(EVERYWHERE, "ip_unreachables", "ICMP unreachables", "ip unreachables", group=IPV4),
    row(
        _ROUTED,
        "ip_verify_unicast",
        "Unicast reverse path check",
        "ip verify unicast source reachable-via {mode}",
        pick("mode", "Mode", ("rx", "any", "any allow-default")),
        no="no ip verify unicast source reachable-via",
        group=IPV4,
        warning="Packets whose source fails the check are dropped.",
    ),
    row(
        _ROUTED,
        "igmp_host_proxy",
        "IGMP host proxy",
        "ip igmp host-proxy[ route-map {route_map}][ prefix-list {prefix_list}]"
        "[ unsolicited {seconds}]",
        _name("route_map", "Route map", optional=True),
        _name("prefix_list", "Prefix list", optional=True),
        num("seconds", "Unsolicited reports (seconds)", 3, 180, optional=True),
        no="no ip igmp host-proxy",
        group=IGMP,
        check=_check_host_proxy,
    ),
    row(
        _ROUTED,
        "igmp_query_timeout",
        "IGMP querier timeout",
        "ip igmp query-timeout {seconds}",
        num("seconds", "Seconds", 1, 65535),
        no="no ip igmp query-timeout",
        group=IGMP,
    ),
    row(
        _ROUTED,
        "igmp_state_limit",
        "IGMP state limit",
        "ip igmp state-limit {states}[ reserved {route_map} {reserved}]",
        num("states", "Most states", 1, _MOST),
        _name("route_map", "Reserved for route map", optional=True),
        num("reserved", "Reserved states", 1, _MOST, optional=True),
        no="no ip igmp state-limit",
        group=IGMP,
        check=_check_state_limit,
    ),
    row(
        _ROUTED,
        "igmp_suppress",
        "Suppress IGMPv3 group-specific queries",
        "ip igmp suppress v3-gsq",
        group=IGMP,
    ),
    row(
        _ROUTED,
        "ipv6_link_local_bia",
        "IPv6 link-local address from the burned-in MAC",
        "ipv6 link-local use-bia",
        group=IPV6,
    ),
    row(EVERYWHERE, "ipv6_redirects", "IPv6 ICMP redirects", "ipv6 redirects", group=IPV6),
    row(_ROUTED, "ipv6_unreachables", "IPv6 ICMP unreachables", "ipv6 unreachables", group=IPV6),
    row(
        _ROUTED,
        "ipv6_verify_unicast",
        "IPv6 unicast reverse path check",
        "ipv6 verify unicast source reachable-via {mode}",
        pick("mode", "Mode", ("rx", "rx allow vni-hosts", "any", "any allow-default")),
        no="no ipv6 verify unicast source reachable-via",
        group=IPV6,
        warning="Packets whose source fails the check are dropped.",
    ),
    _mld("version", "MLD version", "version", 1, 2, unit="Version"),
    row(
        _ROUTED,
        "mld_access_group",
        "MLD access group",
        "ipv6 mld access-group {route_map}",
        _name("route_map", "Route map"),
        no="no ipv6 mld access-group",
        group=MLD,
    ),
    _mld("group_timeout", "MLD group timeout", "group-timeout", 3, 65535),
    row(
        _ROUTED, "mld_immediate_leave", "MLD immediate leave", "ipv6 mld immediate-leave", group=MLD
    ),
    row(
        _ROUTED,
        "mld_join_map",
        "MLD join groups from a route map",
        "ipv6 mld join-group route-map {route_map}",
        _name("route_map", "Route map"),
        group=MLD,
        help="Remove needs the same route map.",
    ),
    row(
        _ROUTED,
        "mld_join_group",
        "MLD join group",
        "ipv6 mld join-group {group}[ source {source}]",
        Field("group", "Group", "maddr6", hint="ff1e::1"),
        Field("source", "Source", "ipv6", optional=True, hint="Empty: any source"),
        group=MLD,
        help="Remove needs the same group and source.",
    ),
    _mld(
        "lmq_count", "MLD last-member query count", "last-member-query-count", 1, 5, unit="Queries"
    ),
    _mld(
        "lmq_time", "MLD last-member query response time", "last-member-query-response-time", 1, 25
    ),
    _mld("querier_timeout", "MLD querier timeout", "querier-timeout", 1, 65535),
    _mld("query_interval", "MLD query interval", "query-interval", 1, 18000),
    _mld("query_max_response", "MLD query maximum response time", "query-max-response-time", 1, 25),
    _mld("query_timeout", "MLD query timeout", "query-timeout", 1, 65535),
    row(
        _ROUTED,
        "mld_report_link_local",
        "MLD reports for link-local groups",
        "ipv6 mld report-link-local-groups",
        group=MLD,
    ),
    row(
        _ROUTED,
        "mld_report_policy",
        "MLD report policy",
        "ipv6 mld report-policy {route_map}",
        _name("route_map", "Route map"),
        no="no ipv6 mld report-policy",
        group=MLD,
    ),
    _mld("robustness", "MLD robustness variable", "robustness-variable", 1, 7, unit="Value"),
    _mld("startup_count", "MLD startup query count", "startup-query-count", 1, 10, unit="Queries"),
    _mld("startup_interval", "MLD startup query interval", "startup-query-interval", 1, 18000),
    row(
        _ROUTED,
        "mld_state_limit",
        "MLD state limit",
        "ipv6 mld state-limit {states}[ reserved {route_map} {reserved}]",
        num("states", "Most states", 1, _MOST),
        _name("route_map", "Reserved for route map", optional=True),
        num("reserved", "Reserved states", 1, _MOST, optional=True),
        no="no ipv6 mld state-limit",
        group=MLD,
        check=_check_state_limit,
    ),
    row(
        _ROUTED,
        "mld_static_oif_map",
        "MLD static outgoing interface from a route map",
        "ipv6 mld static-oif route-map {route_map}",
        _name("route_map", "Route map"),
        group=MLD,
        help="Remove needs the same route map.",
    ),
    row(
        _ROUTED,
        "mld_static_oif",
        "MLD static outgoing interface",
        "ipv6 mld static-oif {group}[ source {source}]",
        Field("group", "Group", "maddr6", hint="ff1e::1"),
        Field("source", "Source", "ipv6", optional=True, hint="Empty: any source"),
        group=MLD,
        help="Remove needs the same group and source.",
    ),
    row(
        _ROUTED,
        "nd_dad_attempts",
        "Duplicate address detection attempts",
        "ipv6 nd dad attempts {attempts}",
        num("attempts", "Attempts", 0, 15),
        no="no ipv6 nd dad attempts",
        group=ND,
    ),
    row(
        _ROUTED,
        "nd_dadns",
        "Duplicate address detection discovery interval",
        "ipv6 nd dadns-discover {milliseconds}",
        num("milliseconds", "Milliseconds", 1000, 60000),
        no="no ipv6 nd dadns-discover",
        group=ND,
    ),
    row(
        _ROUTED,
        "nd_hop_limit",
        "Hop limit in router advertisements",
        "ipv6 nd hop-limit {hops}",
        num("hops", "Hops", 0, 255),
        no="no ipv6 nd hop-limit",
        group=ND,
    ),
    row(
        _ROUTED,
        "nd_mac_extract",
        "Take MAC addresses from neighbor discovery",
        "ipv6 nd mac-extract[ {exclude}]",
        flag("exclude", "exclude nud-phase", "Leave out the reachability-check phase"),
        group=ND,
    ),
    row(_ROUTED, "nd_managed_flag", "Managed-config flag", "ipv6 nd managed-config-flag", group=ND),
    row(
        _ROUTED,
        "nd_mtu",
        "MTU in router advertisements",
        "ipv6 nd mtu {bytes}",
        num("bytes", "Bytes", 1280, 65535),
        no="no ipv6 nd mtu",
        group=ND,
    ),
    row(
        _ROUTED,
        "nd_ns_interval",
        "Neighbor solicitation interval",
        "ipv6 nd ns-interval {milliseconds}",
        num("milliseconds", "Milliseconds", 1000, 3600000),
        no="no ipv6 nd ns-interval",
        group=ND,
    ),
    row(_ROUTED, "nd_other_flag", "Other-config flag", "ipv6 nd other-config-flag", group=ND),
    row(
        _ROUTED,
        "nd_prefix_default_noadv",
        "Do not advertise the default prefix",
        "ipv6 nd prefix default no-advertise",
        no="no ipv6 nd prefix default",
        group=ND,
    ),
    row(
        _ROUTED,
        "nd_prefix_default",
        "Default prefix advertised",
        f"ipv6 nd prefix default{_PREFIX_LINE}",
        _VALID,
        _PREFERRED,
        *_PREFIX_FLAGS,
        no="no ipv6 nd prefix default",
        group=ND,
        check=_check_prefix,
    ),
    row(
        _ROUTED,
        "nd_prefix_noadv",
        "Do not advertise a prefix",
        "ipv6 nd prefix {prefix} no-advertise",
        Field("prefix", "Prefix", "prefix6", hint="2001:db8::/64"),
        no="no ipv6 nd prefix {prefix}",
        group=ND,
    ),
    row(
        _ROUTED,
        "nd_prefix",
        "Prefix advertised",
        f"ipv6 nd prefix {{prefix}}{_PREFIX_LINE}",
        Field("prefix", "Prefix", "prefix6", hint="2001:db8::/64"),
        _VALID,
        _PREFERRED,
        *_PREFIX_FLAGS,
        no="no ipv6 nd prefix {prefix}",
        group=ND,
        check=_check_prefix,
    ),
    row(
        _ROUTED,
        "nd_ra_bootfile",
        "Boot file in router advertisements",
        "ipv6 nd ra bootfile-url {url}",
        Field("url", "URL", "text", hint="A web address, no spaces"),
        no="no ipv6 nd ra bootfile-url",
        group=ND,
        check=_check_bootfile,
    ),
    row(
        _ROUTED,
        "nd_ra_dns_search",
        "DNS search list in router advertisements",
        "ipv6 nd ra dns search-list {domain}[ {lifetime}] sequence {sequence}",
        Field("domain", "Domain", "domain"),
        Field("lifetime", "Lifetime", "text", optional=True, hint="Seconds, or infinite"),
        num("sequence", "Sequence", 0, None),
        group=ND,
        check=_check_dns,
        help="Remove needs the same domain, lifetime and sequence.",
    ),
    row(
        _ROUTED,
        "nd_ra_dns_search_suppress",
        "Leave the DNS search list out of router advertisements",
        "ipv6 nd ra dns search-list suppress",
        group=ND,
    ),
    row(
        _ROUTED,
        "nd_ra_dns_server",
        "DNS server in router advertisements",
        "ipv6 nd ra dns server {server}[ {lifetime}] sequence {sequence}",
        Field("server", "Server", "ipv6"),
        Field("lifetime", "Lifetime", "text", optional=True, hint="Seconds, or infinite"),
        num("sequence", "Sequence", 0, None),
        group=ND,
        check=_check_dns,
        help="Remove needs the same server, lifetime and sequence.",
    ),
    row(
        _ROUTED,
        "nd_ra_dns_server_suppress",
        "Leave the DNS servers out of router advertisements",
        "ipv6 nd ra dns server suppress",
        group=ND,
    ),
    row(
        _ROUTED,
        "nd_ra_route_suppress",
        "Leave the routes out of router advertisements",
        "ipv6 nd ra route suppress",
        group=ND,
    ),
    row(
        _ROUTED,
        "nd_ra_interval",
        "Router advertisement interval",
        "ipv6 nd ra-interval[ {seconds}][ min {minimum}]",
        num("seconds", "Seconds", 4, 1800, optional=True),
        num("minimum", "Shortest interval (seconds)", 3, 1350, optional=True),
        no="no ipv6 nd ra-interval",
        group=ND,
        check=at_least_one("seconds", "minimum", label="Router advertisement interval"),
    ),
    row(
        _ROUTED,
        "nd_ra_lifetime",
        "Router lifetime in advertisements",
        "ipv6 nd ra-lifetime {seconds}",
        num("seconds", "Seconds", 0, 9000),
        no="no ipv6 nd ra-lifetime",
        group=ND,
    ),
    row(
        _ROUTED,
        "nd_reachable_time",
        "Reachable time",
        "ipv6 nd reachable-time {milliseconds}",
        num("milliseconds", "Milliseconds", 0, 3600000),
        no="no ipv6 nd reachable-time",
        group=ND,
    ),
    row(EVERYWHERE, "nd_redirects", "Neighbor discovery redirects", "ipv6 nd redirects", group=ND),
    row(
        _ROUTED,
        "nd_retrans_timer",
        "Retransmit timer",
        "ipv6 nd retrans-timer {milliseconds}",
        num("milliseconds", "Milliseconds", 0, 4294967295),
        no="no ipv6 nd retrans-timer",
        group=ND,
    ),
    row(
        _ROUTED,
        "nd_route",
        "Route advertised",
        "ipv6 nd route {prefix} route-preference {preference} {lifetime}[ {verify}]",
        Field("prefix", "Prefix", "prefix6", hint="2001:db8::/64"),
        pick("preference", "Preference", _PREFERENCES),
        Field("lifetime", "Lifetime", "text", hint="Seconds, or infinite"),
        flag("verify", "verify-reachability", "Verify the route can be reached"),
        no="no ipv6 nd route {prefix} route-preference",
        group=ND,
        check=_check_route,
    ),
    row(
        _ROUTED,
        "nd_router_preference",
        "Router preference",
        "ipv6 nd router-preference {preference}",
        pick("preference", "Preference", _PREFERENCES),
        no="no ipv6 nd router-preference",
        group=ND,
    ),
    row(
        _ROUTED,
        "nd_suppress_ra",
        "Stop sending router advertisements",
        "ipv6 nd suppress-ra[ {mtu}]",
        flag("mtu", "mtu", "Leave the MTU out only"),
        group=ND,
    ),
)
