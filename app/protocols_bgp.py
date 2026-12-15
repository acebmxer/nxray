"""BGP: the switch's one BGP process, its VRF parts, address families and
neighbors, described for the Routing protocols pages (see ``app/protocols.py``).

Read, in one request, while the bgp feature is on:

- ``show bgp process``: the AS number, whether BGP runs, and per VRF the
  router ID (the one set by hand, too), the cluster ID, the confederation,
  the neighbor counts and the address families with their redistribution;
- ``show bgp all summary vrf all``: every neighbor per VRF and address
  family, with its state, how long it has been in it and the prefixes it sent;
- ``show bgp vrf all all neighbors``: each neighbor's settings (remote AS,
  description, update source, BFD, passive) and per address family its
  policies (route-maps, prefix-lists, filter-lists in and out) and options;
- ``show bgp sessions vrf all``: the TCP sessions, with their ports and drops;
- ``show bgp ipv6 unicast vrf all``: the IPv6 BGP table. ``show ip bgp vrf
  all`` is not read: NX-OS 9.3 refuses it as JSON ("does not support XML
  output"); the IPv4 routes BGP put in use are in the route table on the
  overview.

A switch has one BGP process, for one AS. What can be changed: making and
deleting the process; its router ID, neighbor logging, best-path choices,
timers, graceful restart, confederation, route reflector cluster ID and
safety checks; the VRF parts (each VRF's own router ID, timers, local AS);
the address families of the process and of each VRF (networks, aggregates,
redistribution through a route-map, maximum paths, distance, default route,
dampening, additional paths, next-hop and table maps, MPLS labels for every
route); the VPN address families of the process (``vpnv4 unicast``, ``vpnv6
unicast``) for Layer 3 VPNs over segment routing (MPLS page); neighbors (remote
AS, description, update source, multihop, timers, password, BFD, shutdown,
local AS, private AS removal and the session options) and each neighbor's
address families, labelled unicast, the VPN families and the VXLAN overlay families
(``l2vpn evpn``, ``ipv4 mvpn``) included (route-maps,
prefix-lists, filter-lists, soft reconfiguration, next-hop-self, communities,
route reflector client, maximum prefixes, allowas-in, default route, weight,
AS override, unsuppress-map). Route-maps, prefix-lists and AS-path lists are
made on the Routing policy page; here they are named.

Added for #172, from the command list the switch gives with BGP on (no line was tried on it):
the other address families (``af_other``, SRv6 inside an address family), peer-session, peer
and peer-policy templates, neighbors given as a prefix, BMP servers, event history, the
isolate and graceful-shutdown lines, and a ``reset`` setting that sends the ``default ...``
form of a line.

The VPN and labelled-unicast lines (``address-family vpnv4|vpnv6 unicast``,
``allocate-label option-b``, ``allocate-label all``, a neighbor's
``address-family ipv4 labeled-unicast``) follow Cisco's NX-OS 9.3 Label
Switching guide ("Configuring Segment Routing") and were not tried on a
switch: cisco-25gb refuses ``feature mpls l3vpn`` while VXLAN is on. The overlay families
(a neighbor's ``address-family l2vpn evpn`` and ``ipv4 mvpn``, and ``rewrite-rt-asn``) follow
Cisco's NX-OS 9.3 VXLAN guide ("Configure Tenant Routed Multicast") and were not tried on a
switch either: the probe that would have turned BGP and EVPN on was not run.

Tried on cisco-25gb (NX-OS 9.3(16)) as NXray's restricted account, all
accepted: ``router bgp 65001`` with ``router-id``, ``log-neighbor-changes``,
``bestpath as-path multipath-relax``; in ``address-family ipv4 unicast``
``network``, ``redistribute static route-map``, ``maximum-paths`` and
``aggregate-address ... summary-only``; ``address-family ipv6 unicast`` with
``network``; a neighbor with ``remote-as``, ``description``,
``update-source``, ``timers``, ``password 0``, ``bfd`` and, in its
``address-family ipv4 unicast``, ``route-map ... in``,
``soft-reconfiguration inbound``, ``next-hop-self``, ``send-community``; an
IPv6 neighbor with its address family; ``vrf`` with ``router-id`` and a
network; ``no neighbor``, ``no description`` and ``no router bgp``. Every
other line follows Cisco's NX-OS 9.3 Unicast Routing guide and command
reference. The neighbors on the probe switch never came up (nothing was
plugged in), so rows of an established neighbor were never seen live: their
handling follows the field names the switch used for idle neighbors and
Cisco's documented output.
"""

from __future__ import annotations

import re
from typing import Any

from app.protocols import (
    Field,
    Instance,
    Protocol,
    ProtocolView,
    Scope,
    Setting,
    Table,
    route_age,
    source_field,
    table_rows,
    vrf_field,
)
from app.routing import long_name
from app.switch import is_enabled, row_vrf, text

# ---- fields ----------------------------------------------------------------------

ADDRESS_FAMILIES = ("ipv4 unicast", "ipv6 unicast", "ipv4 multicast", "ipv6 multicast")
# Layer 3 VPN routes over MPLS (the MPLS page): the process's own families, default VRF only.
VPN_FAMILIES = ("vpnv4 unicast", "vpnv6 unicast")
# What a neighbor may exchange: the above, and IPv4 routes with their MPLS labels.
LABELED_UNICAST = "ipv4 labeled-unicast"
# The VXLAN EVPN overlay's families (Multicast over VXLAN page, VXLAN page): EVPN routes and
# tenant routed multicast's MVPN routes, default VRF only. The process's own part of them is
# on the Multicast over VXLAN page.
OVERLAY_FAMILIES = ("ipv4 mvpn", "l2vpn evpn")
# More a neighbor can exchange (#172): IPv6 labelled unicast, IPv4 multicast distribution trees,
# IPv6 multicast VPN, VPLS and BGP link-state.
MORE_NEIGHBOR_FAMILIES = (
    "ipv6 labeled-unicast",
    "ipv4 mdt",
    "ipv6 mvpn",
    "l2vpn vpls",
    "link-state",
)
NEIGHBOR_FAMILIES = (
    *ADDRESS_FAMILIES,
    LABELED_UNICAST,
    *VPN_FAMILIES,
    *OVERLAY_FAMILIES,
    *MORE_NEIGHBOR_FAMILIES,
)


def _asn_field() -> Field:
    return Field(
        "asn",
        "AS number",
        "asn",
        hint="The AS number of this switch's BGP process: 1 to 4294967295, or like 1.10",
        placeholder="65001",
    )


def _af_field(
    choices: tuple[str, ...] = ADDRESS_FAMILIES,
    hint: str = "Which kind of routes: IPv4 or IPv6, unicast (normal) or multicast",
) -> Field:
    return Field("af", "Address family", "choice", choices=choices, hint=hint)


def _neighbor_field() -> Field:
    return Field(
        "address",
        "Neighbor address",
        "ip",
        hint="The IPv4 or IPv6 address of the other router",
        placeholder="192.0.2.2",
    )


def _route_map(name: str = "route_map", optional: bool = False) -> Field:
    return Field(
        name,
        "Route-map",
        "name",
        optional=optional,
        hint="A route-map made on the Routing policy page",
    )


def _seconds(name: str, label: str, low: int, high: int, hint: str = "") -> Field:
    return Field(name, label, "int", minimum=low, maximum=high, hint=hint)


# ---- more settings (#172): lines the switch lists while the bgp feature is on -------------


_COMMUNITY = re.compile(
    r"^(?:[0-9]{1,10}(?:\.[0-9]{1,5})?|[0-9]{1,3}(?:\.[0-9]{1,3}){3}):[0-9]{1,10}$"
)


def _community_field() -> Field:
    return Field("community", "Community", "text", maximum=40, placeholder="65001:100")


def _check_community(values: dict[str, str]) -> None:
    """An extended community as the switch takes it: an AS number or an address, a colon and a
    number."""
    if not _COMMUNITY.fullmatch(values["community"]):
        raise ValueError("Community is written like 65001:100 or 192.0.2.1:100")


_UINT = 4294967295  # the largest value of a ``<uint>`` the switch lists without a range


def _flag_setting(
    key: str, label: str, line: str, help: str = "", group: str = "Settings", warning: str = ""
) -> Setting:
    """A setting that is one fixed line, on or off."""
    return Setting(key, label, line, help=help, group=group, warning=warning)


def _event_history(prefix: str, kinds: tuple[str, ...]) -> tuple[Setting, Setting]:
    """``event-history <kind> [size <small|medium|large|disable>]`` and ``... size <bytes>``:
    the switch's own debugging log of one kind of BGP event."""
    kind = Field("kind", "Events", "choice", choices=kinds)
    return (
        Setting(
            "event_history",
            "Event history",
            f"{prefix} {{kind}} [size {{size}}]",
            (
                kind,
                Field(
                    "size",
                    "Size",
                    "choice",
                    choices=("small", "medium", "large", "disable"),
                    optional=True,
                    hint="Empty: keep this kind of event with the default size",
                ),
            ),
            no_line=f"no {prefix} {{kind}}",
            help="Keep a log of one kind of event inside the switch, to read with show "
            "commands when something goes wrong",
            group="Event history",
        ),
        Setting(
            "event_history_bytes",
            "Event history, size in bytes",
            f"{prefix} {{kind}} size {{bytes}}",
            (kind, Field("bytes", "Bytes", "int", minimum=32768, maximum=8388608)),
            no_line=f"no {prefix} {{kind}}",
            help="The same log, with the size given in bytes",
            group="Event history",
        ),
    )


_NEXTHOP_DELAY = Setting(
    "nexthop_trigger_delay",
    "Next-hop change delay",
    "nexthop trigger-delay critical {critical} non-critical {non_critical}",
    (
        Field("critical", "Critical (ms)", "int", minimum=1, maximum=_UINT),
        Field("non_critical", "Non-critical (ms)", "int", minimum=1, maximum=_UINT),
    ),
    help="How long to wait before reacting when the route to a next hop changes: for a change "
    "that matters (critical) and one that does not",
    group="Next hops",
)
_RETAIN_ROUTE_TARGET = Setting(
    "retain_route_target",
    "Keep route-targets by route-map",
    "retain route-target route-map {route_map}",
    (Field("route_map", "Route-map", "name", hint="A route-map made on the Routing policy page"),),
    help="Keep routes whose route-targets this route-map allows, though no VRF imports them",
    group="Routes",
)


def _maximum_paths(key: str, word: str, label: str, help: str) -> Setting:
    return Setting(
        key,
        label,
        f"maximum-paths {word} {{paths}}",
        (Field("paths", "Paths", "int", minimum=1, maximum=64, hint="1 by default"),),
        help=help,
        group="Paths",
    )


_COMMON_MORE = (
    _flag_setting(
        "neighbor_down_fib_accelerate",
        "Remove routes at once when a neighbor goes down",
        "neighbor-down fib-accelerate",
        "Take a lost neighbor's routes out of forwarding first, before BGP recalculates",
        "Best path",
    ),
    Setting(
        "timers_bestpath_limit",
        "Best path limit",
        "timers bestpath-limit {seconds} [{always}]",
        (
            _seconds("seconds", "Seconds", 1, 3600),
            Field("always", "Also for new paths", "flag", choices=("always",)),
        ),
        help="Wait this long for a route's best path to settle after a restart",
        group="Timers",
    ),
    Setting(
        "timers_prefix_peer_timeout",
        "Dynamic neighbor timeout",
        "timers prefix-peer-timeout {seconds}",
        (_seconds("seconds", "Seconds", 0, _UINT, "30 by default"),),
        help="How long a neighbor made from a network range (dynamic neighbor) is kept after "
        "its session ends",
        group="Timers",
    ),
    Setting(
        "timers_prefix_peer_wait",
        "Dynamic neighbor wait",
        "timers prefix-peer-wait {seconds}",
        (_seconds("seconds", "Seconds", 0, _UINT, "90 by default"),),
        help="How long to wait for dynamic neighbors to come up after a restart",
        group="Timers",
    ),
)

_PROCESS_MORE = (
    Setting(
        "affinity_group_activate",
        "Activate an affinity group",
        "affinity-group activate {group}",
        (_seconds("group", "Group", 1, 65535),),
        help="Turn on the affinity group neighbors can be put in",
        group="Neighbor groups",
    ),
    _flag_setting(
        "disable_policy_batching",
        "Do not batch policy runs",
        "disable-policy-batching",
        "Run each route through the policy at once instead of in batches",
        "Policy",
    ),
    _flag_setting(
        "disable_policy_batching_nexthop",
        "Do not batch next-hop policy runs",
        "disable-policy-batching nexthop",
        "As above, for next-hop changes",
        "Policy",
    ),
    *(
        Setting(
            f"disable_policy_batching_ipv{version}",
            f"Do not batch policy runs for an IPv{version} prefix-list",
            f"disable-policy-batching ipv{version} prefix-list {{prefix_list}}",
            (
                Field(
                    "prefix_list",
                    "Prefix-list",
                    "name",
                    hint="A prefix-list made on the Routing policy page",
                ),
            ),
            help=f"As above, for the IPv{version} networks this prefix-list allows",
            group="Policy",
        )
        for version in (4, 6)
    ),
    Setting(
        "dynamic_med_interval",
        "Dynamic MED interval",
        "dynamic-med-interval {minutes}",
        (_seconds("minutes", "Minutes", 0, _UINT, "10 by default"),),
        help="How often a MED that follows the IGP metric is looked at again",
        group="Best path",
    ),
    _flag_setting(
        "enhanced_error",
        "Enhanced error handling",
        "enhanced-error",
        "Treat a damaged route attribute as a withdrawn route instead of resetting the session "
        "(on by default; removing it turns it off)",
        "Safety",
    ),
    *_event_history(
        "event-history",
        ("cli", "detail", "errors", "events", "nve", "objstore", "periodic", "socket"),
    ),
    Setting(
        "fabric_soo",
        "Fabric site of origin",
        "fabric-soo {community}",
        (_community_field(),),
        check=_check_community,
        help="The site-of-origin extended community of this fabric (VXLAN)",
        group="Fabric",
    ),
    Setting(
        "graceful_shutdown_activate",
        "Graceful shutdown",
        "graceful-shutdown activate [route-map {route_map}]",
        (_route_map(optional=True),),
        help="Tell neighbors to use other paths before this switch goes down: its routes are "
        "sent as the least wanted",
        warning="Traffic moves to other paths.",
        group="Graceful shutdown",
    ),
    _flag_setting(
        "graceful_shutdown_aware",
        "Graceful shutdown aware",
        "graceful-shutdown aware",
        "On by default: honour the graceful shutdown a neighbor announces",
        "Graceful shutdown",
    ),
    Setting(
        "isolate",
        "Isolate this switch",
        "isolate [{include_local}]",
        (Field("include_local", "Local routes too", "flag", choices=("include-local",)),),
        help="Take this switch out of the path for maintenance: its routes become the least "
        "wanted, so neighbors use others",
        warning="Traffic moves to other switches and BGP routes are announced as the least wanted.",
        group="On or off",
    ),
    _flag_setting(
        "nexthop_suppress_default_resolution",
        "Next hops may not resolve over the default route",
        "nexthop suppress-default-resolution",
        "Do not use a default route to reach a next hop",
        "Next hops",
    ),
    Setting(
        "rd_dual",
        "Dual route distinguishers",
        "rd dual [id {rd_id}]",
        (_seconds("rd_id", "ID", 1, 65535, "Empty: the switch picks one"),),
        no_line="no rd dual",
        help="Give each VRF route two route distinguishers, as a Layer 3 VPN needs for multihoming",
        group="Fabric",
    ),
    _flag_setting(
        "suppress_fib_pending",
        "Announce only routes in forwarding",
        "suppress-fib-pending",
        "Send a route to neighbors only after it is installed for forwarding",
        "Safety",
    ),
)

_VRF_MORE = (
    Setting(
        "allocate_index",
        "Allocate index",
        "allocate-index {index}",
        (_seconds("index", "Index", 1, 8000),),
        help="The label index this VRF takes",
        group="Identity",
    ),
)

_AF_MORE = (
    _flag_setting(
        "client_to_client_reflection",
        "Reflect between route reflector clients",
        "client-to-client reflection",
        "On by default: a route reflector passes a client's routes to its other clients. "
        "Removing it turns that off.",
        "Route reflection and confederation",
    ),
    Setting(
        "dampen_igp_metric",
        "Dampen IGP metric changes",
        "dampen-igp-metric {seconds}",
        (_seconds("seconds", "Seconds", 20, 3600),),
        help="Wait this long before BGP reacts to a changed IGP metric to a next hop",
        group="Stability",
    ),
    Setting(
        "inject_map",
        "Inject a more specific route",
        "inject-map {inject_map} exist-map {exist_map} [{copy_attributes}]",
        (
            Field(
                "inject_map",
                "Routes to announce",
                "name",
                hint="A route-map: the more specific routes",
            ),
            Field(
                "exist_map",
                "When these exist",
                "name",
                hint="A route-map: the aggregate and routes that must exist",
            ),
            Field("copy_attributes", "Copy the attributes", "flag", choices=("copy-attributes",)),
        ),
        help="Announce the more specific routes the first route-map names when an aggregate "
        "and the routes the second route-map names exist",
        group="What is announced",
    ),
    _maximum_paths(
        "maximum_paths_eibgp",
        "eibgp",
        "Equal paths used (outside and inside)",
        "How many equal routes, learned from outside and inside this AS, are used together",
    ),
    _maximum_paths(
        "maximum_paths_local",
        "local",
        "Equal paths used (local)",
        "How many equal locally originated routes are used together",
    ),
    _maximum_paths(
        "maximum_paths_mixed",
        "mixed",
        "Equal paths used (mixed)",
        "How many equal routes of any kind are used together",
    ),
    _NEXTHOP_DELAY,
    Setting(
        "timers_bestpath_defer",
        "Defer best path",
        "timers bestpath-defer {defer} maximum {maximum}",
        (
            _seconds("defer", "Defer (ms)", 100, 3000),
            _seconds("maximum", "At most (ms)", 300, 300000),
        ),
        help="After a restart, wait before choosing best paths, but no longer than the maximum",
        group="Timers",
    ),
    _flag_setting(
        "wait_igp_convergence",
        "Wait for the IGP",
        "wait-igp-convergence",
        "After a restart, wait for the IGP to settle before announcing routes",
        "Stability",
    ),
)

_VPN_AF_MORE = (
    _maximum_paths(
        "maximum_paths_eibgp",
        "eibgp",
        "Equal paths used (outside and inside)",
        "How many equal routes, learned from outside and inside this AS, are used together",
    ),
    _maximum_paths(
        "maximum_paths_mixed",
        "mixed",
        "Equal paths used (mixed)",
        "How many equal routes of any kind are used together",
    ),
    _NEXTHOP_DELAY,
    _RETAIN_ROUTE_TARGET,
)

# The other families a process (not a VRF) can have: their lines only exist while the family is
# in the process.
OTHER_FAMILIES = (
    "ipv4 labeled-unicast",
    "ipv6 labeled-unicast",
    "ipv4 mdt",
    "ipv4 mvpn",
    "ipv6 mvpn",
    "l2vpn evpn",
    "l2vpn vpls",
    "link-state",
)

_AF_OTHER_SETTINGS = (
    _flag_setting(
        "prefix_priority_high",
        "Labelled routes first",
        "prefix-priority high",
        "labeled-unicast: handle the routes that carry labels before the others",
        "Routes",
    ),
    _NEXTHOP_DELAY,
    _RETAIN_ROUTE_TARGET,
    _flag_setting(
        "advertise_system_mac",
        "Announce the system MAC",
        "advertise-system-mac",
        "l2vpn evpn: announce this switch's MAC address as an EVPN route",
        "EVPN",
    ),
    _flag_setting(
        "allow_vni_in_ethertag",
        "Allow the VNI in the Ethernet tag",
        "allow-vni-in-ethertag",
        "l2vpn evpn: accept routes that carry the VNI in their Ethernet tag",
        "EVPN",
    ),
    _maximum_paths(
        "maximum_paths_local",
        "local",
        "Equal paths used (local)",
        "l2vpn evpn: how many equal locally originated routes are used together",
    ),
    _maximum_paths(
        "maximum_paths_mixed",
        "mixed",
        "Equal paths used (mixed)",
        "l2vpn evpn: how many equal routes of any kind are used together",
    ),
)

_BMP_SETTINGS = (
    Setting(
        "address",
        "Server address and port",
        "address {address} port-number {port}",
        (
            Field("address", "Address", "ip", hint="The monitoring server's IPv4 or IPv6 address"),
            _seconds("port", "Port", 1, 65535),
        ),
        no_line="no address",
        help="Where the monitoring server listens",
        group="Server",
    ),
    Setting(
        "bmp_update_source",
        "Update source",
        "update-source {source}",
        (source_field("source", "Interface"),),
        no_line="no update-source",
        help="Talk to the monitoring server from this interface's address",
        group="Server",
    ),
    Setting(
        "bmp_vrf",
        "VRF of the server",
        "vrf {vrf}",
        (Field("vrf", "VRF", "name"),),
        no_line="no vrf {vrf}",
        help="The VRF the monitoring server is reached through",
        group="Server",
    ),
    Setting(
        "bmp_description",
        "Description",
        "description {description}",
        (Field("description", "Description", "text", maximum=80),),
        no_line="no description",
        help="A note for people: what this server is",
        group="Server",
    ),
    _flag_setting(
        "bmp_shutdown",
        "Turned off",
        "shutdown",
        "Stop sending to this server without deleting it",
        "Server",
    ),
    Setting(
        "initial_delay",
        "Start delay",
        "initial-delay {seconds}",
        (_seconds("seconds", "Seconds", 30, 720),),
        help="Wait this long after BGP starts before sending the monitoring server anything",
        group="Monitoring",
    ),
    Setting(
        "initial_refresh_delay",
        "Refresh delay",
        "initial-refresh delay {seconds}",
        (_seconds("seconds", "Seconds", 30, 720),),
        help="Wait this long before the first full copy of the routes goes to the server",
        group="Monitoring",
    ),
    _flag_setting(
        "initial_refresh_skip",
        "Skip the first full copy",
        "initial-refresh skip",
        "Send only changes, never the routes that existed when the session came up",
        "Monitoring",
    ),
    Setting(
        "stats_reporting_period",
        "Statistics period",
        "stats-reporting-period {seconds}",
        (_seconds("seconds", "Seconds", 30, 720),),
        help="How often counters go to the monitoring server",
        group="Monitoring",
    ),
)

_SRV6_SETTINGS = (
    Setting(
        "alloc_mode",
        "Allocation mode",
        "alloc mode {mode}",
        (Field("mode", "Mode", "choice", choices=("per-vrf",)),),
        help="How segment routing (SRv6) identifiers are given out: one for each VRF",
        group="Segment routing",
    ),
)

# ---- neighbor settings (#172) ----------------------------------------------------------

_SESSION_MORE = (
    Setting(
        "affinity_group",
        "Affinity group",
        "affinity-group {group}",
        (_seconds("group", "Group", 1, 65535),),
        help="Put the neighbor in an affinity group",
        group="Neighbor",
    ),
    _flag_setting(
        "bfd_singlehop",
        "BFD, directly connected",
        "bfd singlehop",
        "Notice a failed link within a second, for a neighbor on the same network",
        "BFD",
    ),
    _flag_setting(
        "bfd_multihop",
        "BFD, not directly connected",
        "bfd multihop",
        "Notice a failed path within a second, for a neighbor several hops away",
        "BFD",
    ),
    Setting(
        "bfd_multihop_interval",
        "BFD multihop timers",
        "bfd multihop interval {interval} min_rx {min_rx} multiplier {multiplier}",
        (
            _seconds("interval", "Send every (ms)", 250, 999),
            _seconds("min_rx", "Expect at least every (ms)", 250, 999),
            _seconds("multiplier", "Missed packets before down", 1, 50),
        ),
        no_line="no bfd multihop interval",
        help="How often BFD packets go back and forth, and how many may be missed",
        group="BFD",
    ),
    Setting(
        "bfd_multihop_authentication",
        "BFD multihop authentication",
        "bfd multihop authentication Keyed-SHA1 key-id {key_id} {key_kind} {key}",
        (
            _seconds("key_id", "Key ID", 1, 255),
            Field("key_kind", "Key written as", "choice", choices=("key", "hex-key")),
            Field("key", "Key", "secret"),
        ),
        no_line="no bfd multihop authentication",
        help="Sign the BFD packets with a key both sides know",
        group="BFD",
    ),
    Setting(
        "bmp_activate_server",
        "Monitoring server",
        "bmp-activate-server {server}",
        (_seconds("server", "Server", 1, 2, "One of the BMP servers made above"),),
        help="Send this neighbor's routes to a BMP monitoring server",
        group="Neighbor",
    ),
    _flag_setting(
        "dont_capability_negotiate",
        "Do not negotiate capabilities",
        "dont-capability-negotiate",
        "For an old neighbor that cannot take the capability exchange",
        "Session",
    ),
    Setting(
        "egress_engineering",
        "Egress engineering",
        "egress-engineering [peer-set {peer_set}]",
        (Field("peer_set", "Peer set", "name", optional=True, hint="Empty: no peer set"),),
        help="Let a controller steer traffic out through this neighbor (segment routing)",
        group="Neighbor",
    ),
    Setting(
        "graceful_shutdown_activate",
        "Graceful shutdown",
        "graceful-shutdown activate [route-map {route_map}]",
        (_route_map(optional=True),),
        help="Send this neighbor the routes as the least wanted, before shutting its session",
        warning="Traffic moves to other paths.",
        group="Session",
    ),
    Setting(
        "inherit_peer_session",
        "Use a session template",
        "inherit peer-session {template}",
        (Field("template", "Template", "name", hint="A session template made on this page"),),
        help="Take this neighbor's session settings from a template",
        group="Neighbor",
    ),
    _flag_setting(
        "log_neighbor_changes_disable",
        "Do not log this neighbor's changes",
        "log-neighbor-changes disable",
        "Stay quiet about this neighbor even though the process logs neighbor changes",
        "Session",
    ),
    _flag_setting(
        "low_memory_exempt",
        "Keep this session when memory runs low",
        "low-memory exempt",
        "Do not close this neighbor's session when the switch is short of memory",
        "Session",
    ),
    *(
        Setting(
            f"path_attribute_{word}{'_range' if span else ''}",
            f"Path attribute {label}{' (range)' if span else ''}",
            f"path-attribute {word}{' range' if span else ''} {{first}}"
            f"{' {last}' if span else ''} in",
            (
                _seconds("first", "From type" if span else "Type", 1, 255),
                *((_seconds("last", "To type", 1, 255),) if span else ()),
            ),
            help=f"{what}{' in a range of types' if span else ''}, in routes from this neighbor",
            group="Path attributes",
        )
        for word, label, what in (
            ("discard", "discard", "Drop an attribute and keep the route"),
            (
                "treat-as-withdraw",
                "treat as withdraw",
                "Treat a route with this attribute as withdrawn",
            ),
        )
        for span in (False, True)
    ),
    Setting(
        "peer_type",
        "Peer type",
        "peer-type {kind}",
        (Field("kind", "Type", "choice", choices=("fabric-external", "fabric-border-leaf")),),
        help="The role of this neighbor in a VXLAN fabric",
        group="Neighbor",
    ),
)

_INHERIT_PEER = Setting(
    "inherit_peer",
    "Use a peer template",
    "inherit peer {template}",
    (Field("template", "Template", "name", hint="A peer template made on this page"),),
    help="Take this neighbor's settings from a peer template",
    group="Neighbor",
)

_MAXIMUM_PEERS = Setting(
    "maximum_peers",
    "Most neighbors from this range",
    "maximum-peers {peers}",
    (_seconds("peers", "Neighbors", 1, 1000),),
    help="How many neighbors may come up inside this network range",
    group="Neighbor",
)

# What each "back to the default" list offers: the ``default <line>`` forms the switch lists with
# no value to give. Each one puts the setting back to what the switch does without it.
_RESET_SESSION = (
    "affinity-group",
    "bfd",
    "bfd multihop",
    "bfd singlehop",
    "capability suppress 4-byte-as",
    "description",
    "disable-connected-check",
    "dont-capability-negotiate",
    "dscp",
    "dynamic-capability",
    "ebgp-multihop",
    "graceful-shutdown activate",
    "local-as",
    "log-neighbor-changes",
    "log-neighbor-changes disable",
    "low-memory exempt",
    "peer-type",
    "remote-as",
    "remove-private-as",
    "remove-private-as all",
    "remove-private-as replace-as",
    "shutdown",
    "timers",
    "ttl-security hops",
    "update-source",
)
_RESET_ENGRESS = ("egress-engineering",)
_RESET_TRANSPORT = ("transport connection-mode passive",)
_RESET_AF = (
    "advertise local-labeled-route",
    "advertise-map",
    "advertisement-interval",
    "allowas-in",
    "as-override",
    "capability additional-paths receive",
    "capability additional-paths receive disable",
    "capability additional-paths send",
    "capability additional-paths send disable",
    "default-originate",
    "disable-peer-as-check",
    "maximum-prefix",
    "next-hop-self",
    "next-hop-self all",
    "next-hop-third-party",
    "route-reflector-client",
    "send-community",
    "send-community both",
    "send-community extended",
    "send-community standard",
    "soft-reconfiguration inbound",
    "soo",
    "suppress-inactive",
    "unsuppress-map",
    "weight",
)
# Only some families have these (EVPN, VPN, VPLS, MVPN): the switch says when a family has not.
_RESET_AF_OTHER = (
    "advertise-gw-ip",
    "encapsulation mpls",
    "import l2vpn evpn",
    "import vpn unicast",
    "rewrite-evpn-rt-asn",
    "rewrite-rt-asn",
    "suppress-signaling-protocol ldp",
)


def _reset(*tails: str) -> Setting:
    """One form with a list of the settings that can be put back to their default."""
    return Setting(
        "reset",
        "Back to the default",
        "default {what}",
        (Field("what", "Setting", "choice", choices=tuple(sorted(set(tails)))),),
        removable=False,
        button="Reset",
        help="Put one setting back to what the switch does without it, whatever it is set to now",
        group="Back to the default",
    )


def _reset_with_values(*, session: bool, policy: bool) -> tuple[Setting, ...]:
    """The ``default`` forms that need a value to name what goes back to the default."""
    found: list[Setting] = []
    if session:
        found += [
            Setting(
                "reset_bmp_activate_server",
                "Back to the default: monitoring server",
                "default bmp-activate-server {server}",
                (_seconds("server", "Server", 1, 2),),
                removable=False,
                button="Reset",
                group="Back to the default",
            ),
            Setting(
                "reset_egress_engineering_peer_set",
                "Back to the default: egress engineering peer set",
                "default egress-engineering peer-set {peer_set}",
                (Field("peer_set", "Peer set", "name"),),
                removable=False,
                button="Reset",
                group="Back to the default",
            ),
            *(
                Setting(
                    f"reset_path_attribute_{word}{'_range' if span else ''}",
                    f"Back to the default: path attribute {word}{' range' if span else ''}",
                    f"default path-attribute {word}{' range' if span else ''} {{first}}"
                    f"{' {last}' if span else ''} in",
                    (
                        _seconds("first", "From type" if span else "Type", 1, 255),
                        *((_seconds("last", "To type", 1, 255),) if span else ()),
                    ),
                    removable=False,
                    button="Reset",
                    group="Back to the default",
                )
                for word in ("discard", "treat-as-withdraw")
                for span in (False, True)
            ),
        ]
    if policy:
        found += [
            *(
                Setting(
                    f"reset_{key}",
                    f"Back to the default: {label}",
                    f"default {word} {{{key}}} {{way}}",
                    (
                        Field(key, label[0].upper() + label[1:], "name"),
                        Field("way", "Direction", "choice", choices=("in", "out")),
                    ),
                    removable=False,
                    button="Reset",
                    group="Back to the default",
                )
                for word, key, label in (
                    ("route-map", "route_map", "route-map"),
                    ("prefix-list", "prefix_list", "prefix-list"),
                    ("filter-list", "filter_list", "AS-path filter"),
                )
            ),
            Setting(
                "reset_default_originate_route_map",
                "Back to the default: default route with a route-map",
                "default default-originate route-map {route_map}",
                (_route_map(),),
                removable=False,
                button="Reset",
                group="Back to the default",
            ),
        ]
    return tuple(found)


def _reset_address_family() -> Setting:
    return Setting(
        "reset_address_family",
        "Back to the default: address family",
        "default address-family {af}",
        (
            Field(
                "af",
                "Address family",
                "choice",
                choices=(
                    "ipv4 unicast",
                    "ipv4 multicast",
                    "ipv4 labeled-unicast",
                    "ipv4 mdt",
                    "ipv4 mvpn",
                    "ipv6 unicast",
                    "ipv6 multicast",
                    "ipv6 labeled-unicast",
                    "ipv6 mvpn",
                    "vpnv4 unicast",
                    "vpnv6 unicast",
                    "link-state",
                    "l2vpn evpn",
                    "l2vpn vpls",
                ),
            ),
        ),
        removable=False,
        button="Reset",
        help="Take this family's settings off this neighbor and put them back to the default",
        group="Back to the default",
    )


_NEIGHBOR_AF_MORE = (
    _flag_setting(
        "advertise_local_labeled_route",
        "Send locally labelled routes",
        "advertise local-labeled-route",
        "labeled-unicast: send the routes this switch gave a label itself",
        "Routes",
    ),
    Setting(
        "advertise_map",
        "Send only when another route exists",
        "advertise-map {advertise_map} {when} {condition_map}",
        (
            Field("advertise_map", "Routes to send", "name", hint="A route-map"),
            Field("when", "When", "choice", choices=("exist-map", "non-exist-map")),
            Field("condition_map", "Route-map to look for", "name", hint="A route-map"),
        ),
        no_line="no advertise-map {advertise_map} {when} {condition_map}",
        help="Send the routes of the first route-map only while the routes of the second exist "
        "(or do not)",
        group="Filters",
    ),
    Setting(
        "advertisement_interval",
        "Time between updates",
        "advertisement-interval {seconds}",
        (_seconds("seconds", "Seconds", 1, 600),),
        help="How long to wait between sending this neighbor route updates",
        group="Routes",
    ),
    *(
        Setting(
            f"capability_additional_paths_{way}",
            f"Additional paths: {way}",
            f"capability additional-paths {way} [{{disable}}]",
            (Field("disable", "Turn it off", "flag", choices=("disable",)),),
            help=f"Agree with this neighbor to {way} more than the best path, or to not do so",
            group="Additional paths",
        )
        for way in ("send", "receive")
    ),
    Setting(
        "inherit_peer_policy",
        "Use a policy template",
        "inherit peer-policy {template} {sequence}",
        (
            Field("template", "Template", "name", hint="A policy template made on this page"),
            _seconds("sequence", "Order", 1, 65535, "Lower numbers are looked at first"),
        ),
        no_line="no inherit peer-policy {template} {sequence}",
        help="Take this family's settings from a policy template",
        group="Filters",
    ),
    _flag_setting(
        "next_hop_third_party",
        "Third-party next hop",
        "next-hop-third-party",
        "Keep the next hop as it is when it is on the neighbor's own network",
        "Routes",
    ),
    Setting(
        "send_community_kind",
        "Send communities (standard or both)",
        "send-community {kind}",
        (Field("kind", "Send", "choice", choices=("standard", "both")),),
        help="Which community tags go to this neighbor: standard only, or standard and extended",
        group="Routes",
    ),
    Setting(
        "soo",
        "Site of origin",
        "soo {community}",
        (_community_field(),),
        check=_check_community,
        help="Mark the routes from this neighbor with a site of origin, to stop loops between "
        "sites",
        group="Routes",
    ),
    _flag_setting(
        "soo_auto",
        "Site of origin, chosen by the switch",
        "soo auto",
        "Let the switch make the site of origin",
        "Routes",
    ),
    _flag_setting(
        "advertise_gw_ip",
        "Send the gateway address",
        "advertise-gw-ip",
        "l2vpn evpn: send the gateway IP address in EVPN routes",
        "EVPN",
    ),
    _flag_setting(
        "encapsulation_mpls",
        "EVPN over MPLS",
        "encapsulation mpls",
        "l2vpn evpn: send routes for MPLS transport instead of VXLAN",
        "EVPN",
    ),
    Setting(
        "import_vpn_unicast",
        "Import VPN routes",
        "import vpn unicast [route-map {route_map}] [{reoriginate}]",
        (
            _route_map(optional=True),
            Field("reoriginate", "Send them on", "flag", choices=("reoriginate",)),
        ),
        help="l2vpn evpn: also take in VPN unicast routes, through a route-map if given",
        group="EVPN",
    ),
    Setting(
        "import_l2vpn_evpn",
        "Import EVPN routes",
        "import l2vpn evpn [route-map {route_map}] [{reoriginate}]",
        (
            _route_map(optional=True),
            Field("reoriginate", "Send them on", "flag", choices=("reoriginate",)),
        ),
        help="VPN families: also take in EVPN routes, through a route-map if given",
        group="EVPN",
    ),
    _flag_setting(
        "rewrite_evpn_rt_asn",
        "Rewrite EVPN route-targets' AS",
        "rewrite-evpn-rt-asn",
        "l2vpn evpn: put this switch's AS into the route-targets of routes from an eBGP neighbor",
        "EVPN",
    ),
    _flag_setting(
        "suppress_signaling_protocol_ldp",
        "Do not signal with LDP",
        "suppress-signaling-protocol ldp",
        "l2vpn vpls: use BGP for pseudowire signalling and not LDP",
        "VPLS",
    ),
)


# ---- settings shared by the process and its VRF parts --------------------------------

_BESTPATH = (
    ("bestpath_multipath_relax", "as-path multipath-relax", "Share load over different AS paths",
     "Use paths of equal length through different AS numbers together"),
    ("bestpath_as_path_ignore", "as-path ignore", "Ignore AS path length",
     "Leave the AS path length out of choosing the best path"),
    ("bestpath_compare_routerid", "compare-routerid", "Compare router IDs",
     "Between equal paths from other ASes, prefer the lowest router ID"),
    ("bestpath_compare_neighborid", "compare-neighborid", "Compare neighbor addresses",
     "Between equal paths, prefer the neighbor with the lowest address"),
    ("bestpath_always_compare_med", "always-compare-med", "Always compare MED",
     "Compare MED between paths from different ASes too"),
    ("bestpath_med_missing_as_worst", "med missing-as-worst", "Missing MED is worst",
     "Treat a path without a MED as the worst"),
    ("bestpath_med_confed", "med confed", "MED inside the confederation",
     "Compare MED only between paths from inside the confederation"),
    ("bestpath_med_non_deterministic", "med non-deterministic", "Non-deterministic MED",
     "Do not always pick the best-MED path among those from the same AS"),
    ("bestpath_cost_community_ignore", "cost-community ignore", "Ignore cost community",
     "Leave the cost community out of choosing the best path"),
    ("bestpath_igp_metric_ignore", "igp-metric ignore", "Ignore IGP metric",
     "Leave the IGP metric to the next hop out of choosing the best path"),
)  # fmt: skip


def _common_settings() -> tuple[Setting, ...]:
    """The lines the process and each of its VRF parts both take."""
    bestpath = tuple(
        Setting(key, label, f"bestpath {words}", help=help_text, group="Best path")
        for key, words, label, help_text in _BESTPATH
    )
    return (
        Setting(
            "router_id",
            "Router ID",
            "router-id {router_id}",
            (Field("router_id", "Router ID", "ipv4", placeholder="192.0.2.1"),),
            help="The address this switch calls itself in BGP; by default the highest "
            "loopback or interface address",
            warning="Changing the router ID restarts every BGP session here.",
            group="Identity",
        ),
        Setting(
            "log_neighbor_changes",
            "Log neighbor changes",
            "log-neighbor-changes",
            help="Write a log message when a neighbor comes up or goes down",
            group="Identity",
        ),
        *bestpath,
        Setting(
            "timers",
            "Keepalive and hold timers",
            "timers bgp {keepalive} {hold}",
            (
                _seconds("keepalive", "Keepalive (seconds)", 0, 3600, "60 by default"),
                _seconds("hold", "Hold time (seconds)", 0, 3600, "180 by default"),
            ),
            help="How often neighbors say hello, and how long without one before a "
            "neighbor counts as gone",
            warning="New timers apply when sessions start again.",
            group="Timers",
        ),
        Setting(
            "graceful_restart",
            "Graceful restart",
            "graceful-restart",
            help="On by default: keep forwarding while BGP restarts, and help neighbors "
            "that restart. Removing it turns it off.",
            warning="Turning graceful restart on or off resets the BGP sessions.",
            group="Graceful restart",
        ),
        Setting(
            "graceful_restart_time",
            "Restart time",
            "graceful-restart restart-time {restart_time}",
            (_seconds("restart_time", "Restart time (seconds)", 1, 3600, "120 by default"),),
            help="How long neighbors wait for this switch to come back after a restart",
            group="Graceful restart",
        ),
        Setting(
            "graceful_restart_stalepath",
            "Stale path time",
            "graceful-restart stalepath-time {stalepath_time}",
            (_seconds("stalepath_time", "Stale path time (seconds)", 1, 3600, "300 by default"),),
            help="How long routes from a restarting neighbor are kept",
            group="Graceful restart",
        ),
        Setting(
            "graceful_restart_helper",
            "Graceful restart helper only",
            "graceful-restart-helper",
            help="Help restarting neighbors without restarting gracefully itself",
            group="Graceful restart",
        ),
        Setting(
            "cluster_id",
            "Route reflector cluster ID",
            "cluster-id {cluster_id}",
            (Field("cluster_id", "Cluster ID", "ipv4", placeholder="192.0.2.1"),),
            help="Shared by the route reflectors of one cluster; the router ID by default",
            warning="Changing the cluster ID refreshes every BGP session here.",
            group="Route reflection and confederation",
        ),
        Setting(
            "maxas_limit",
            "Longest AS path accepted",
            "maxas-limit {as_limit}",
            (Field("as_limit", "AS numbers", "int", minimum=1, maximum=512),),
            help="Drop routes from other ASes whose AS path is longer than this",
            group="Safety",
        ),
        *_COMMON_MORE,
    )


_PROCESS_SETTINGS = (
    *_common_settings(),
    Setting(
        "confederation_id",
        "Confederation identifier",
        "confederation identifier {confed_id}",
        (Field("confed_id", "Confederation AS", "asn"),),
        help="The AS number a confederation of ASes shows to the outside",
        warning="This resets every BGP session.",
        group="Route reflection and confederation",
    ),
    Setting(
        "confederation_peers",
        "Confederation peers",
        "confederation peers {peer1} [{peer2}] [{peer3}] [{peer4}]",
        (
            Field("peer1", "Member AS", "asn"),
            Field("peer2", "Member AS", "asn", optional=True),
            Field("peer3", "Member AS", "asn", optional=True),
            Field("peer4", "Member AS", "asn", optional=True),
        ),
        help="The other member ASes of the confederation",
        warning="This resets every BGP session.",
        group="Route reflection and confederation",
    ),
    Setting(
        "enforce_first_as",
        "Enforce first AS",
        "enforce-first-as",
        help="Refuse routes from an outside neighbor whose AS path does not start with "
        "that neighbor's AS. Removing it turns the check off.",
        group="Safety",
    ),
    Setting(
        "fast_external_fallover",
        "Fast external fallover",
        "fast-external-fallover",
        help="On by default: drop a session to a directly connected outside neighbor as "
        "soon as the link goes down. Removing it turns this off.",
        group="Safety",
    ),
    Setting(
        "shutdown",
        "Shut BGP down",
        "shutdown",
        help="Stop BGP without deleting its settings; removing it starts BGP again",
        warning="Every BGP session on the switch goes down and its routes are withdrawn.",
        group="On or off",
    ),
    *_PROCESS_MORE,
)

_VRF_SETTINGS = (
    *_common_settings(),
    Setting(
        "local_as",
        "Local AS for this VRF",
        "local-as {local_as}",
        (Field("local_as", "Local AS", "asn"),),
        help="The AS number this VRF uses instead of the process's own",
        warning="This resets the sessions in this VRF.",
        group="Identity",
    ),
    *_VRF_MORE,
)

# ---- address family settings -----------------------------------------------------------

_REDISTRIBUTED = ("direct", "static")
_PROTOCOLS = ("ospf", "ospfv3", "eigrp", "rip", "isis")

_AF_SETTINGS = (
    Setting(
        "network",
        "Network",
        "network {prefix} [route-map {route_map}]",
        (
            Field("prefix", "Network", "prefix", placeholder="192.0.2.0/24"),
            _route_map(optional=True),
        ),
        help="Announce this network; it must be in the routing table exactly",
        group="What is announced",
    ),
    Setting(
        "aggregate",
        "Aggregate (summary)",
        "aggregate-address {prefix} [{as_set}] [{summary_only}] "
        "[advertise-map {advertise_map}] [attribute-map {attribute_map}] "
        "[suppress-map {suppress_map}]",
        (
            Field("prefix", "Summary network", "prefix", placeholder="192.0.2.0/23"),
            Field(
                "as_set", "Keep the AS numbers of the parts (as-set)", "flag", choices=("as-set",)
            ),
            Field("summary_only", "Announce only the summary", "flag", choices=("summary-only",)),
            _route_map("advertise_map", optional=True),
            _route_map("attribute_map", optional=True),
            _route_map("suppress_map", optional=True),
        ),
        help="Announce one network in place of the smaller ones inside it",
        group="What is announced",
    ),
    Setting(
        "redistribute",
        "Redistribute connected or static",
        "redistribute {source} route-map {route_map}",
        (
            Field(
                "source",
                "Routes",
                "choice",
                choices=_REDISTRIBUTED,
                hint="direct: connected networks; static: static routes",
            ),
            _route_map(),
        ),
        help="Announce connected networks or static routes, through a route-map",
        group="What is announced",
    ),
    Setting(
        "redistribute_protocol",
        "Redistribute a routing protocol",
        "redistribute {protocol} {tag} route-map {route_map}",
        (
            Field(
                "protocol",
                "Protocol",
                "choice",
                choices=_PROTOCOLS,
                hint="ospf for IPv4, ospfv3 for IPv6",
            ),
            Field("tag", "Process tag", "name", hint="The process's tag, such as core"),
            _route_map(),
        ),
        help="Announce the routes another routing protocol learned, through a route-map",
        group="What is announced",
    ),
    Setting(
        "default_information",
        "Default route",
        "default-information originate",
        help="Let a redistributed default route (0.0.0.0/0, ::/0) be announced",
        group="What is announced",
    ),
    Setting(
        "maximum_paths",
        "Equal paths used (outside)",
        "maximum-paths {paths}",
        (Field("paths", "Paths", "int", minimum=1, maximum=64, hint="1 by default"),),
        help="How many equal routes learned from other ASes are used together",
        group="Paths",
    ),
    Setting(
        "maximum_paths_ibgp",
        "Equal paths used (inside)",
        "maximum-paths ibgp {paths}",
        (Field("paths", "Paths", "int", minimum=1, maximum=64, hint="1 by default"),),
        help="How many equal routes learned inside this AS are used together",
        group="Paths",
    ),
    Setting(
        "distance",
        "Distance",
        "distance {external} {internal} {local}",
        (
            Field(
                "external", "From other ASes", "int", minimum=1, maximum=255, hint="20 by default"
            ),
            Field(
                "internal",
                "From inside this AS",
                "int",
                minimum=1,
                maximum=255,
                hint="200 by default",
            ),
            Field(
                "local", "Local (aggregates)", "int", minimum=1, maximum=255, hint="220 by default"
            ),
        ),
        help="How trusted BGP routes are next to other sources; lower wins",
        group="Paths",
    ),
    Setting(
        "dampening",
        "Dampening",
        "dampening [{half_life} {reuse} {suppress} {max_suppress}]",
        (
            Field(
                "half_life",
                "Half-life (minutes)",
                "int",
                minimum=1,
                maximum=45,
                optional=True,
                hint="Leave all four empty for the defaults",
            ),
            Field("reuse", "Reuse limit", "int", minimum=1, maximum=20000, optional=True),
            Field("suppress", "Suppress limit", "int", minimum=1, maximum=20000, optional=True),
            Field(
                "max_suppress",
                "Longest suppression (minutes)",
                "int",
                minimum=1,
                maximum=255,
                optional=True,
            ),
        ),
        help="Hold back routes that keep coming and going",
        group="Stability",
    ),
    Setting(
        "dampening_route_map",
        "Dampening by route-map",
        "dampening route-map {route_map}",
        (_route_map(),),
        help="Dampening with the values a route-map sets",
        group="Stability",
    ),
    Setting(
        "additional_paths_send",
        "Send additional paths",
        "additional-paths send",
        help="Offer neighbors more than the best path",
        group="Additional paths",
    ),
    Setting(
        "additional_paths_receive",
        "Receive additional paths",
        "additional-paths receive",
        help="Accept more than the best path from neighbors",
        group="Additional paths",
    ),
    Setting(
        "additional_paths_selection",
        "Additional paths chosen by",
        "additional-paths selection route-map {route_map}",
        (_route_map(),),
        help="The route-map that picks which extra paths are sent",
        group="Additional paths",
    ),
    Setting(
        "nexthop_route_map",
        "Next hops allowed by",
        "nexthop route-map {route_map}",
        (_route_map(),),
        help="Only next hops this route-map allows are used",
        group="Maps",
    ),
    Setting(
        "table_map",
        "Table map",
        "table-map {route_map} [{filter}]",
        (
            _route_map(),
            Field("filter", "Keep out routes the map denies", "flag", choices=("filter",)),
        ),
        help="A route-map applied to BGP routes on their way into the routing table",
        group="Maps",
    ),
    Setting(
        "allocate_label_all",
        "MPLS labels for every route",
        "allocate-label all",
        help="IPv4 unicast in the default VRF: give BGP's routes MPLS labels, for "
        "neighbors that exchange labelled unicast (segment routing, on the MPLS page)",
        group="Labels",
    ),
    *_AF_MORE,
)

_VPN_AF_SETTINGS = (
    Setting(
        "allocate_label_option_b",
        "Labels for inter-AS option B",
        "allocate-label option-b",
        help="Hand out labels for VPN routes passed on to another AS (inter-AS option B); "
        "removing it turns that off",
        group="Labels",
    ),
    *_VPN_AF_MORE,
)

# ---- neighbor settings -----------------------------------------------------------

_NEIGHBOR_SETTINGS = (
    Setting(
        "remote_as",
        "Remote AS",
        "remote-as {remote_as}",
        (
            Field(
                "remote_as",
                "Remote AS",
                "asn",
                placeholder="65002",
                hint="The neighbor's AS number; this switch's own for a neighbor inside",
            ),
        ),
        removable=False,
        help="Set this first: a neighbor does nothing until it has its AS",
        group="Neighbor",
    ),
    Setting(
        "description",
        "Description",
        "description {description}",
        (Field("description", "Description", "text", maximum=80),),
        help="A note for people: who this neighbor is",
        group="Neighbor",
    ),
    Setting(
        "update_source",
        "Update source",
        "update-source {source}",
        (source_field("source", "Interface"),),
        help="Talk to the neighbor from this interface's address (a loopback for inside neighbors)",
        warning="The session to this neighbor restarts.",
        group="Neighbor",
    ),
    Setting(
        "ebgp_multihop",
        "Hops away (eBGP multihop)",
        "ebgp-multihop {ttl}",
        (Field("ttl", "Hops", "int", minimum=2, maximum=255),),
        help="For an outside neighbor that is not directly connected",
        warning="The session to this neighbor restarts.",
        group="Neighbor",
    ),
    Setting(
        "ttl_security",
        "TTL security",
        "ttl-security hops {hops}",
        (Field("hops", "Hops", "int", minimum=1, maximum=254),),
        help="Accept the neighbor's packets only from at most this many hops away",
        group="Neighbor",
    ),
    Setting(
        "timers",
        "Keepalive and hold timers",
        "timers {keepalive} {hold}",
        (
            _seconds("keepalive", "Keepalive (seconds)", 0, 3600, "60 by default"),
            _seconds("hold", "Hold time (seconds)", 0, 3600, "180 by default"),
        ),
        help="This neighbor's own timers, in place of the process's",
        group="Session",
    ),
    Setting(
        "password",
        "Password",
        "password 0 {password}",
        (Field("password", "Password", "secret"),),
        no_line="no password",
        help="An MD5 password both sides must share",
        warning="The session to this neighbor restarts and stays down until both sides "
        "have the same password.",
        group="Session",
    ),
    Setting(
        "bfd",
        "BFD",
        "bfd",
        help="Notice a failed link within a second (BFD must be on, on the BFD page)",
        group="Session",
    ),
    Setting(
        "shutdown",
        "Shut this neighbor down",
        "shutdown",
        help="Stop the session without deleting the neighbor; removing it starts it again",
        warning="The session to this neighbor goes down and its routes are withdrawn.",
        group="Session",
    ),
    Setting(
        "transport_passive",
        "Wait for the neighbor to connect",
        "transport connection-mode passive",
        help="Never start the connection; only accept it",
        group="Session",
    ),
    Setting(
        "local_as",
        "Local AS for this neighbor",
        "local-as {local_as} [{mode}]",
        (
            Field("local_as", "Local AS", "asn"),
            Field(
                "mode",
                "How",
                "choice",
                optional=True,
                choices=("no-prepend", "no-prepend replace-as", "no-prepend replace-as dual-as"),
            ),
        ),
        help="Show this neighbor another AS number than the process's own",
        group="Session",
    ),
    Setting(
        "remove_private_as",
        "Remove private AS numbers",
        "remove-private-as [{mode}]",
        (Field("mode", "Which", "choice", optional=True, choices=("all", "replace-as")),),
        help="Strip private AS numbers (64512 and up) from routes sent to this neighbor",
        group="Session",
    ),
    Setting(
        "disable_connected_check",
        "Skip the connected check",
        "disable-connected-check",
        help="Allow a one-hop outside session between loopbacks",
        group="Session",
    ),
    Setting(
        "dynamic_capability",
        "Dynamic capability",
        "dynamic-capability",
        help="Change capabilities without restarting the session",
        group="Session",
    ),
    Setting(
        "suppress_4byte_as",
        "Hide 4-byte AS support",
        "capability suppress 4-byte-as",
        help="For old neighbors that do not understand 4-byte AS numbers",
        group="Session",
    ),
)

_NEIGHBOR_AF_SETTINGS = (
    *(
        Setting(
            f"route_map_{way}",
            f"Route-map {way}",
            f"route-map {{route_map}} {way}",
            (_route_map(),),
            help=f"Filter or change the routes {'from' if way == 'in' else 'to'} this neighbor",
            group="Filters",
        )
        for way in ("in", "out")
    ),
    *(
        Setting(
            f"prefix_list_{way}",
            f"Prefix-list {way}",
            f"prefix-list {{prefix_list}} {way}",
            (
                Field(
                    "prefix_list",
                    "Prefix-list",
                    "name",
                    hint="A prefix-list made on the Routing policy page",
                ),
            ),
            help=f"Only the networks this list allows {'come in' if way == 'in' else 'go out'}",
            group="Filters",
        )
        for way in ("in", "out")
    ),
    *(
        Setting(
            f"filter_list_{way}",
            f"AS-path filter {way}",
            f"filter-list {{filter_list}} {way}",
            (Field("filter_list", "AS-path list", "name"),),
            help="Only routes whose AS path this list allows",
            group="Filters",
        )
        for way in ("in", "out")
    ),
    Setting(
        "unsuppress_map",
        "Unsuppress map",
        "unsuppress-map {route_map}",
        (_route_map(),),
        help="Still send this neighbor the parts of a summary the route-map allows",
        group="Filters",
    ),
    Setting(
        "soft_reconfiguration",
        "Soft reconfiguration",
        "soft-reconfiguration inbound [{always}]",
        (Field("always", "Even if the neighbor can refresh", "flag", choices=("always",)),),
        no_line="no soft-reconfiguration inbound",
        help="Keep a copy of what the neighbor sent, so a policy change applies without "
        "resetting the session",
        group="Routes",
    ),
    Setting(
        "next_hop_self",
        "Next hop self",
        "next-hop-self [{all}]",
        (Field("all", "Reflected routes too", "flag", choices=("all",)),),
        help="Send routes to this neighbor with this switch as the next hop",
        group="Routes",
    ),
    Setting(
        "send_community",
        "Send communities",
        "send-community",
        help="Pass the community tags of routes on to this neighbor",
        group="Routes",
    ),
    Setting(
        "send_community_extended",
        "Send extended communities",
        "send-community extended",
        help="Pass the extended community tags on to this neighbor",
        group="Routes",
    ),
    Setting(
        "route_reflector_client",
        "Route reflector client",
        "route-reflector-client",
        help="Pass routes from other neighbors inside this AS on to this one",
        group="Routes",
    ),
    Setting(
        "default_originate",
        "Send a default route",
        "default-originate [route-map {route_map}]",
        (_route_map(optional=True),),
        help="Send this neighbor a default route",
        group="Routes",
    ),
    Setting(
        "weight",
        "Weight",
        "weight {weight}",
        (Field("weight", "Weight", "int", minimum=0, maximum=65535),),
        help="Prefer routes from this neighbor: higher wins, on this switch only",
        group="Routes",
    ),
    Setting(
        "maximum_prefix",
        "Most prefixes accepted",
        "maximum-prefix {limit} [{threshold}] [{warning_only}]",
        (
            Field("limit", "Prefixes", "int", minimum=1, maximum=300000),
            Field(
                "threshold",
                "Warn at (percent)",
                "int",
                minimum=1,
                maximum=100,
                optional=True,
                hint="75 by default",
            ),
            Field("warning_only", "Only warn, keep the session", "flag", choices=("warning-only",)),
        ),
        help="Close the session when the neighbor sends more prefixes than this",
        group="Limits",
    ),
    Setting(
        "maximum_prefix_restart",
        "Most prefixes, then restart",
        "maximum-prefix {limit} [{threshold}] restart {restart}",
        (
            Field("limit", "Prefixes", "int", minimum=1, maximum=300000),
            Field("threshold", "Warn at (percent)", "int", minimum=1, maximum=100, optional=True),
            Field("restart", "Restart after (minutes)", "int", minimum=1, maximum=65535),
        ),
        help="As above, and start the session again after a while",
        group="Limits",
    ),
    Setting(
        "allowas_in",
        "Allow own AS",
        "allowas-in [{count}]",
        (
            Field(
                "count", "Times", "int", minimum=1, maximum=10, optional=True, hint="3 by default"
            ),
        ),
        help="Accept routes that already have this switch's AS in their path",
        group="Loops",
    ),
    Setting(
        "as_override",
        "AS override",
        "as-override",
        help="Replace the neighbor's AS with this switch's in routes sent to it",
        group="Loops",
    ),
    Setting(
        "disable_peer_as_check",
        "Skip the peer AS check",
        "disable-peer-as-check",
        help="Send routes even when their path already holds the neighbor's AS",
        group="Loops",
    ),
    Setting(
        "rewrite_rt_asn",
        "Rewrite route-targets' AS",
        "rewrite-rt-asn",
        help="l2vpn evpn and ipv4 mvpn: put this switch's AS into the route-targets of routes "
        "from an eBGP neighbor (Cisco's spine setting for multicast over VXLAN)",
        group="Loops",
    ),
    Setting(
        "suppress_inactive",
        "Only active routes",
        "suppress-inactive",
        help="Send this neighbor only the routes in use",
        group="Routes",
    ),
    *_NEIGHBOR_AF_MORE,
    _reset(*_RESET_AF, *_RESET_AF_OTHER),
    *_reset_with_values(session=False, policy=True),
)

# What a neighbor and the places that hold neighbor settings take (#172): the session lines, and
# the "back to the default" forms of the lines.
_SESSION_PLACE_SETTINGS = (
    *_NEIGHBOR_SETTINGS,
    *_SESSION_MORE,
    *_reset_with_values(session=True, policy=False),
)
_NEIGHBOR_ALL = (
    *_SESSION_PLACE_SETTINGS,
    _INHERIT_PEER,
    _reset(*_RESET_SESSION, *_RESET_ENGRESS, *_RESET_TRANSPORT),
    _reset_address_family(),
)
_PREFIX_NEIGHBOR_SETTINGS = (
    *_SESSION_PLACE_SETTINGS,
    _INHERIT_PEER,
    _MAXIMUM_PEERS,
    _reset(*_RESET_SESSION, *_RESET_ENGRESS),
    _reset_address_family(),
)
_TEMPLATE_SESSION_SETTINGS = (
    *_SESSION_PLACE_SETTINGS,
    _reset(*_RESET_SESSION, *_RESET_ENGRESS, *_RESET_TRANSPORT),
)
_TEMPLATE_PEER_SETTINGS = (
    *_SESSION_PLACE_SETTINGS,
    _reset(*_RESET_SESSION, *_RESET_ENGRESS, *_RESET_TRANSPORT),
    _reset_address_family(),
)

# ---- scopes ----------------------------------------------------------------------

_ENTER = "router bgp {asn}"
_IN_VRF = "[vrf {vrf}]"

PROCESS = Scope(
    "process",
    "BGP process",
    (_asn_field(),),
    (_ENTER,),
    _PROCESS_SETTINGS,
    create=True,
    create_label="Start BGP",
    delete=("no router bgp {asn}",),
    delete_warning="Deleting the BGP process removes every BGP setting on the switch: all "
    "neighbors, VRF parts and address families. Every BGP session goes down and every BGP "
    "route is withdrawn.",
    help="The switch has one BGP process, for its one AS number",
)

VRF = Scope(
    "vrf",
    "BGP in a VRF",
    (_asn_field(), vrf_field(optional=False)),
    (_ENTER, _IN_VRF),
    _VRF_SETTINGS,
    create=True,
    create_label="Add a VRF to BGP",
    delete=(_ENTER, "[no vrf {vrf}]"),
    delete_warning="Deleting the VRF part removes its neighbors and address families; "
    "their sessions go down.",
    help="BGP's own settings inside one VRF",
)

ADDRESS_FAMILY = Scope(
    "af",
    "Address family",
    (_asn_field(), vrf_field(), _af_field()),
    (_ENTER, _IN_VRF, "address-family {af}"),
    _AF_SETTINGS,
    create=True,
    create_label="Add an address family",
    delete=(_ENTER, _IN_VRF, "no address-family {af}"),
    delete_warning="Every network, aggregate and redistribution in it goes, and its routes "
    "are withdrawn.",
    help="What BGP announces for IPv4 or IPv6, in the default VRF or one VRF",
)

NEIGHBOR = Scope(
    "neighbor",
    "Neighbor",
    (_asn_field(), vrf_field(), _neighbor_field()),
    (_ENTER, _IN_VRF, "neighbor {address}"),
    _NEIGHBOR_ALL,
    create=True,
    create_label="Add a neighbor",
    delete=(_ENTER, _IN_VRF, "no neighbor {address}"),
    delete_warning="The session to this neighbor goes down and every route from it is withdrawn.",
    help="Another router BGP talks to. Set its remote AS first, then add an address "
    "family to it, or no routes are exchanged.",
)

VPN_AF = Scope(
    "vpn_af",
    "VPN address family",
    (
        _asn_field(),
        _af_field(VPN_FAMILIES, "vpnv4 for IPv4 VPN routes, vpnv6 for IPv6 VPN routes"),
    ),
    (_ENTER, "address-family {af}"),
    _VPN_AF_SETTINGS,
    create=True,
    create_label="Add a VPN address family",
    delete=(_ENTER, "no address-family {af}"),
    delete_warning="Every Layer 3 VPN route is withdrawn from the neighbors.",
    help="Carries the routes of Layer 3 VPNs (MPLS page) between switches, in the default "
    "VRF. Add the same family to each VPN neighbor, with extended communities sent.",
)

NEIGHBOR_AF = Scope(
    "neighbor_af",
    "Neighbor address family",
    (
        _asn_field(),
        vrf_field(),
        _neighbor_field(),
        _af_field(
            NEIGHBOR_FAMILIES,
            "Which kind of routes: IPv4 or IPv6, unicast (normal) or multicast; labelled "
            "unicast for routes with their MPLS labels; vpnv4 or vpnv6 for Layer 3 VPN "
            "routes; l2vpn evpn for VXLAN EVPN, mvpn and mdt for multicast over VXLAN or VPNs, "
            "l2vpn vpls and link-state (all of these in the default VRF only)",
        ),
    ),
    (_ENTER, _IN_VRF, "neighbor {address}", "address-family {af}"),
    _NEIGHBOR_AF_SETTINGS,
    create=True,
    create_label="Exchange this address family with the neighbor",
    delete=(_ENTER, _IN_VRF, "neighbor {address}", "no address-family {af}"),
    delete_warning="Routes of this address family from this neighbor are withdrawn.",
    help="Which routes go to and come from one neighbor, and how",
)


def _name_field(label: str, hint: str) -> Field:
    return Field("name", label, "name", hint=hint)


AF_OTHER = Scope(
    "af_other",
    "Other address family",
    (
        _asn_field(),
        _af_field(
            OTHER_FAMILIES,
            "labeled-unicast carries routes with labels; mdt and mvpn multicast over VPNs; "
            "l2vpn evpn and vpls Layer 2 over Layer 3; link-state the network map for a "
            "controller. Default VRF only.",
        ),
    ),
    (_ENTER, "address-family {af}"),
    _AF_OTHER_SETTINGS,
    create=True,
    create_label="Add an address family",
    delete=(_ENTER, "no address-family {af}"),
    delete_warning="Every route of this family is withdrawn from the neighbors.",
    help="The families the lists above leave out. A line only works in the families that have "
    "it: the switch says when one does not.",
)

PREFIX_NEIGHBOR = Scope(
    "prefix_neighbor",
    "Dynamic neighbors (a network range)",
    (
        _asn_field(),
        vrf_field(),
        Field(
            "peer_prefix",
            "Network range",
            "prefix",
            hint="Any router inside this range may connect, as a neighbor with these settings",
            placeholder="192.0.2.0/24",
        ),
    ),
    (_ENTER, _IN_VRF, "neighbor {peer_prefix}"),
    _PREFIX_NEIGHBOR_SETTINGS,
    create=True,
    create_label="Add a network range",
    delete=(_ENTER, _IN_VRF, "no neighbor {peer_prefix}"),
    delete_warning="Every session that came up inside this range goes down.",
    help="Neighbors that are made when a router inside a range connects. Set its remote AS first.",
)

TEMPLATE_SESSION = Scope(
    "template_session",
    "Session template",
    (_asn_field(), _name_field("Template", "The template's name on this switch")),
    (_ENTER, "template peer-session {name}"),
    _TEMPLATE_SESSION_SETTINGS,
    create=True,
    create_label="Make a session template",
    delete=(_ENTER, "no template peer-session {name}"),
    delete_warning="Neighbors that use this template lose its settings.",
    help="Session settings many neighbors can share (use one from a neighbor's form)",
)

TEMPLATE_PEER = Scope(
    "template_peer",
    "Peer template",
    (_asn_field(), _name_field("Template", "The template's name on this switch")),
    (_ENTER, "template peer {name}"),
    _TEMPLATE_PEER_SETTINGS,
    create=True,
    create_label="Make a peer template",
    delete=(_ENTER, "no template peer {name}"),
    delete_warning="Neighbors that use this template lose its settings.",
    help="A whole neighbor's settings many neighbors can share, address families included",
)

TEMPLATE_PEER_AF = Scope(
    "template_peer_af",
    "Peer template address family",
    (
        _asn_field(),
        _name_field("Template", "The peer template's name"),
        _af_field(NEIGHBOR_FAMILIES, "Which routes the template covers"),
    ),
    (_ENTER, "template peer {name}", "address-family {af}"),
    _NEIGHBOR_AF_SETTINGS,
    create=True,
    create_label="Add an address family to the template",
    delete=(_ENTER, "template peer {name}", "no address-family {af}"),
    delete_warning="Every neighbor that uses the template loses this family's settings.",
    help="Which routes a peer template sends and takes, and how",
)

TEMPLATE_POLICY = Scope(
    "template_policy",
    "Policy template",
    (_asn_field(), _name_field("Template", "The template's name on this switch")),
    (_ENTER, "template peer-policy {name}"),
    _NEIGHBOR_AF_SETTINGS,
    create=True,
    create_label="Make a policy template",
    delete=(_ENTER, "no template peer-policy {name}"),
    delete_warning="Neighbors that use this template lose its settings.",
    help="Policy settings (route-maps, prefix-lists and the like) many neighbors can share",
)

BMP_SERVER = Scope(
    "bmp_server",
    "BMP monitoring server",
    (_asn_field(), Field("server", "Server", "int", minimum=1, maximum=2)),
    (_ENTER, "bmp-server {server}"),
    _BMP_SETTINGS,
    create=True,
    create_label="Add a monitoring server",
    delete=(_ENTER, "no bmp-server {server}"),
    delete_warning="The server stops getting this switch's BGP routes and statistics.",
    help="Where BGP sends a copy of its routes and counters for a monitoring tool (1 or 2)",
)

SRV6 = Scope(
    "srv6",
    "Segment routing (SRv6)",
    (
        _asn_field(),
        vrf_field(),
        Field(
            "af",
            "Address family",
            "choice",
            choices=("ipv4 unicast", "ipv6 unicast"),
            optional=True,
            hint="Empty: the process or VRF itself",
        ),
    ),
    (_ENTER, _IN_VRF, "[address-family {af}]", "segment-routing srv6"),
    _SRV6_SETTINGS,
    create=True,
    create_label="Turn on segment routing",
    delete=(_ENTER, _IN_VRF, "[address-family {af}]", "no segment-routing srv6"),
    delete_warning="Segment routing identifiers are no longer handed out here.",
    help="SRv6 for BGP, in the process, a VRF or one of their address families",
)

# ---- parsing ---------------------------------------------------------------------


def _af_name(value: Any) -> str:
    """'IPv4 Unicast' -> 'ipv4 unicast' (the words the address-family line takes);
    'IPv4 Label Unicast' -> 'ipv4 labeled-unicast'; "" for a family NXray does not offer.

    The labelled unicast name is the one Cisco's guide shows (``show bgp ipv4
    labeled-unicast``); the VPN names follow the same pattern, not seen on a switch."""
    name = " ".join(text(value).lower().split())
    name = re.sub(r"^ipv4 label(?:ed)?[ -]unicast$", LABELED_UNICAST, name)
    return name if name in NEIGHBOR_FAMILIES else ""


def _af_scope(af: str) -> str:
    """The scope a family of the process (or a VRF part) belongs to: "af", "vpn_af", or ""
    for labelled unicast, which only neighbors have."""
    if af in VPN_FAMILIES:
        return "vpn_af"
    return "af" if af in ADDRESS_FAMILIES else ""


def _af_label(af: str) -> str:
    """'ipv4 unicast' -> 'IPv4 unicast', for titles."""
    return af.replace("ipv", "IPv")


def _set_id(value: Any) -> str:
    """An ID the switch reports, or "" for its 'not set' forms (0.0.0.0, 0)."""
    found = text(value)
    return "" if found in ("", "0", "0.0.0.0") else found


# The key a BGP row names its VRF under.
_VRF_KEYS = ("vrf-name-out",)


def _redistribution(row: dict[str, Any]) -> tuple[str, dict[str, str]] | None:
    """One TABLE_redist row as (setting key, values), or None for one NXray does not offer.

    Only ``static`` was seen live; protocol rows are read as ``ospf-core`` or
    ``ospf`` with a ``tag``, as Cisco's other outputs write them.
    """
    protocol = text(row.get("protocol")).lower()
    route_map = text(row.get("route-map"))
    if protocol in _REDISTRIBUTED:
        return "redistribute", {"source": protocol, "route_map": route_map}
    match = re.fullmatch(r"(ospfv3|ospf|eigrp|rip|isis)[- ]?(\S*)", protocol)
    if match:
        tag = match.group(2) or text(row.get("tag"))
        return "redistribute_protocol", {
            "protocol": match.group(1),
            "tag": tag,
            "route_map": route_map,
        }
    return None


def _process(body: dict[str, Any]) -> tuple[list[Instance], list[str]]:
    """The process, its VRF parts and address families from ``show bgp process``."""
    asn = text(body.get("protocoltag"))
    if not asn:
        return [], []
    instances: list[Instance] = []
    vrf_rows = table_rows(body, "TABLE_vrf", "ROW_vrf")
    default = next((r for r in vrf_rows if row_vrf(r, *_VRF_KEYS) == "default"), {})
    values: dict[str, dict[str, str]] = {}
    if router_id := _set_id(default.get("vrf-cfgd-id")):
        values["router_id"] = {"router_id": router_id}
    if cluster := _set_id(default.get("vrf-cluster-id")):
        values["cluster_id"] = {"cluster_id": cluster}
    if confed := _set_id(default.get("vrf-confed-id")):
        values["confederation_id"] = {"confed_id": confed}
    peers = sum(int(text(r.get("vrf-peers")) or 0) for r in vrf_rows)
    established = sum(int(text(r.get("vrf-est-peers")) or 0) for r in vrf_rows)
    state = text(body.get("protocolstate"))
    if text(body.get("isolatemode")).lower() == "yes":
        state += " (isolated)"
    instances.append(
        Instance(
            "process",
            {"asn": asn},
            f"BGP AS {asn}",
            (
                ("AS number", asn),
                ("Router ID", text(default.get("vrf-router-id"))),
                ("State", state),
                ("Neighbors", f"{established} of {peers} established"),
            ),
            values,
        )
    )
    vrfs = []
    for row in vrf_rows:
        vrf = row_vrf(row, *_VRF_KEYS)
        vrfs.append(vrf)
        if vrf != "default":
            vrf_values = {}
            if router_id := _set_id(row.get("vrf-cfgd-id")):
                vrf_values["router_id"] = {"router_id": router_id}
            if cluster := _set_id(row.get("vrf-cluster-id")):
                vrf_values["cluster_id"] = {"cluster_id": cluster}
            instances.append(
                Instance(
                    "vrf",
                    {"asn": asn, "vrf": vrf},
                    f"VRF {vrf}",
                    (
                        ("Router ID", text(row.get("vrf-router-id"))),
                        ("State", text(row.get("vrf-state"))),
                        (
                            "Neighbors",
                            f"{text(row.get('vrf-est-peers')) or '0'} of "
                            f"{text(row.get('vrf-peers')) or '0'} established",
                        ),
                    ),
                    vrf_values,
                )
            )
        for af_row in table_rows(row, "TABLE_af", "ROW_af"):
            af = _af_name(af_row.get("af-name"))
            scope = _af_scope(af)
            if scope == "vpn_af" and vrf == "default":
                instances.append(_vpn_af(asn, af, text(af_row.get("af-peer-routes")), af_row))
            if scope != "af":
                continue
            af_values: dict[str, dict[str, str]] = {}
            redistributed = []
            for redist in table_rows(af_row, "TABLE_redist", "ROW_redist"):
                found = _redistribution(redist)
                route_map = text(redist.get("route-map"))
                redistributed.append(
                    f"{text(redist.get('protocol'))} (route-map {route_map})"
                    if route_map
                    else text(redist.get("protocol"))
                )
                if found and found[0] not in af_values:
                    af_values[found[0]] = found[1]
            if is_enabled(af_row.get("default-information-enabled")):
                af_values["default_information"] = {}
            instances.append(
                Instance(
                    "af",
                    {"asn": asn, "vrf": vrf, "af": af},
                    f"{_af_label(af)} in VRF {vrf}",
                    (
                        ("Networks", text(af_row.get("af-peer-networks")) or "0"),
                        ("Aggregates", text(af_row.get("af-peer-aggregates")) or "0"),
                        ("Routes", text(af_row.get("af-peer-routes")) or "0"),
                        ("Neighbors", text(af_row.get("af-num-peers")) or "0"),
                        ("Redistributes", ", ".join(redistributed) or "nothing"),
                    ),
                    af_values,
                )
            )
    return instances, vrfs


def _vpn_af(asn: str, af: str, routes: str, row: dict[str, Any]) -> Instance:
    """A VPN address family of the process, from ``show bgp process`` (``af-peer-routes``,
    ``af-num-peers``) or the summary (``totalnetworks``, ``configuredpeers``)."""
    neighbors = text(row.get("af-num-peers")) or text(row.get("configuredpeers"))
    return Instance(
        "vpn_af",
        {"asn": asn, "af": af},
        _af_label(af).replace("vpnv", "VPNv"),
        (("Routes", routes or "0"), ("Neighbors", neighbors or "0")),
    )


def _summary_vrfs(summary: dict[str, Any], sessions: dict[str, Any]) -> dict[str, dict[str, str]]:
    """Every VRF BGP has, from the summary and sessions: router ID, local AS, neighbor counts."""
    found: dict[str, dict[str, str]] = {}
    for row in table_rows(summary, "TABLE_vrf", "ROW_vrf"):
        found.setdefault(row_vrf(row, *_VRF_KEYS), {}).update(
            {"router_id": text(row.get("vrf-router-id")), "asn": text(row.get("vrf-local-as"))}
        )
    for row in table_rows(sessions, "TABLE_vrf", "ROW_vrf"):
        entry = found.setdefault(row_vrf(row, *_VRF_KEYS), {})
        entry.setdefault("router_id", text(row.get("router-id")))
        entry.setdefault("asn", text(row.get("local-as")))
        entry["peers"] = text(row.get("vrfpeers")) or "0"
        entry["established"] = text(row.get("vrfestablishedpeers")) or "0"
    return found


def _summary_afs(summary: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    """(VRF, address family, row) for every family the summary gives details of.

    The switch lists IPv4 and IPv6 unicast for every VRF, configured or not;
    only a family it gives a table version for is one that is set up.
    """
    found = []
    for row in table_rows(summary, "TABLE_vrf", "ROW_vrf"):
        for af_row in table_rows(row, "TABLE_af", "ROW_af"):
            for saf in table_rows(af_row, "TABLE_saf", "ROW_saf"):
                af = _af_name(saf.get("af-name"))
                if af:
                    found.append((row_vrf(row, *_VRF_KEYS), af, saf))
    return found


def _policies(saf: dict[str, Any], way: str) -> dict[str, dict[str, str]]:
    """The route-map, prefix-list and filter-list a neighbor's family has, one way.

    ``TABLE_inpolicy`` was seen live; ``TABLE_outpolicy`` follows the same
    shape (Cisco's documented field names).
    """
    fields = {"route-map": "route_map", "prefix-list": "prefix_list", "filter-list": "filter_list"}
    values: dict[str, dict[str, str]] = {}
    for row in table_rows(saf, f"TABLE_{way}policy", f"ROW_{way}policy"):
        kind = text(row.get(f"{way}policytype"))
        name = text(row.get(f"{way}policyname"))
        if kind in fields and name:
            values[f"{fields[kind]}_{way}"] = {fields[kind]: name}
    return values


def _neighbor_af_values(saf: dict[str, Any]) -> dict[str, dict[str, str]]:
    values = {**_policies(saf, "in"), **_policies(saf, "out")}
    if is_enabled(saf.get("insoftreconfigallowed")):
        always = "always" if is_enabled(saf.get("insoftreconfigallowedalways")) else ""
        values["soft_reconfiguration"] = {"always": always}
    for key, setting in (
        ("sendcommunity", "send_community"),
        ("sendextcommunity", "send_community_extended"),
        ("asoverride", "as_override"),
        ("peerascheckdisabled", "disable_peer_as_check"),
        ("rrconfigured", "route_reflector_client"),
    ):
        if is_enabled(saf.get(key)):
            values[setting] = {}
    if is_enabled(saf.get("defaultoriginate")):
        values["default_originate"] = {"route_map": text(saf.get("defaultoriginatermap"))}
    return values


def _neighbors(body: dict[str, Any], asn: str) -> list[Instance]:
    """Neighbors and their address families from ``show bgp vrf all all neighbors``.

    The probe's neighbors were idle (nothing plugged in); established rows
    were never seen live and are read with the same field names.
    """
    instances = []
    for row in table_rows(body, "TABLE_neighbor", "ROW_neighbor"):
        address = text(row.get("neighbor")) or text(row.get("ipv6neighbor"))
        if not address:
            continue
        vrf = text(row.get("vrf")) or "default"
        remote_as = text(row.get("remoteas"))
        values: dict[str, dict[str, str]] = {}
        if remote_as:
            values["remote_as"] = {"remote_as": remote_as}
        if description := text(row.get("description")):
            values["description"] = {"description": description}
        if source := text(row.get("sourceif")):
            values["update_source"] = {"source": long_name(source)}
        if is_enabled(row.get("bfd")):
            values["bfd"] = {}
        if is_enabled(row.get("passiveonly")):
            values["transport_passive"] = {}
        if is_enabled(row.get("remove-privateas")):
            values["remove_private_as"] = {"mode": ""}
        state = text(row.get("state"))
        since = route_age(text(row.get("elapsedtime")))
        link = text(row.get("link"))
        facts = [
            ("Remote AS", remote_as),
            ("Kind", {"ebgp": "outside (eBGP)", "ibgp": "inside (iBGP)"}.get(link, link)),
            ("State", f"{state} for {since}" if since else state),
            ("Neighbor's router ID", _set_id(row.get("remote-id")) or "not known yet"),
        ]
        if description:
            facts.append(("Description", description))
        if source:
            facts.append(("Update source", long_name(source)))
        facts.append(
            (
                "Messages",
                f"{text(row.get('msgsent')) or '0'} sent, "
                f"{text(row.get('msgrecvd')) or '0'} received",
            )
        )
        reset = text(row.get("resetreason"))
        if reset and reset != "No error":
            facts.append(("Last reset", reset))
        ident = {"asn": asn, "vrf": vrf, "address": address}
        where = f" in VRF {vrf}" if vrf != "default" else ""
        instances.append(
            Instance("neighbor", ident, f"Neighbor {address}{where}", tuple(facts), values)
        )
        for peraf in table_rows(row, "TABLE_peraf", "ROW_peraf"):
            for saf in table_rows(peraf, "TABLE_persaf", "ROW_persaf"):
                af = _af_name(saf.get("per-af-name"))
                if not af:
                    continue
                instances.append(
                    Instance(
                        "neighbor_af",
                        {**ident, "af": af},
                        f"Neighbor {address}{where}, {_af_label(af)}",
                        (
                            ("Prefixes received", text(saf.get("pfxrecvd")) or "0"),
                            ("Prefixes sent", text(saf.get("pfxsent")) or "0"),
                        ),
                        _neighbor_af_values(saf),
                    )
                )
    return instances


def _neighbor_table(summary: dict[str, Any]) -> Table:
    rows = []
    for vrf, af, saf in _summary_afs(summary):
        for row in table_rows(saf, "TABLE_neighbor", "ROW_neighbor"):
            state = text(row.get("state"))
            rows.append(
                (
                    text(row.get("neighborid")),
                    vrf,
                    af,
                    text(row.get("neighboras")),
                    state,
                    route_age(text(row.get("time"))),
                    text(row.get("prefixreceived")) if state == "Established" else "",
                )
            )
    return Table(
        "Neighbors",
        ("Address", "VRF", "Address family", "Remote AS", "State", "For", "Prefixes received"),
        tuple(rows),
        empty="No neighbors yet.",
    )


def _session_table(sessions: dict[str, Any]) -> Table:
    rows = []
    for vrf_row in table_rows(sessions, "TABLE_vrf", "ROW_vrf"):
        vrf = row_vrf(vrf_row, *_VRF_KEYS)
        for row in table_rows(vrf_row, "TABLE_neighbor", "ROW_neighbor"):
            ports = [text(row.get("localport")), text(row.get("remoteport"))]
            rows.append(
                (
                    text(row.get("neighbor-id")),
                    vrf,
                    text(row.get("remoteas")),
                    text(row.get("state")),
                    route_age(text(row.get("lastflap"))),
                    "" if ports == ["0", "0"] else " / ".join(ports),
                    text(row.get("connectionsdropped")) or "0",
                    f"{text(row.get('notificationssent')) or '0'} / "
                    f"{text(row.get('notificationsreceived')) or '0'}",
                )
            )
    return Table(
        "Sessions",
        (
            "Neighbor",
            "VRF",
            "Remote AS",
            "State",
            "Last change",
            "Ports (here / there)",
            "Drops",
            "Notifications (sent / received)",
        ),
        tuple(rows),
        empty="No sessions.",
    )


def _ipv6_table(body: dict[str, Any]) -> Table:
    rows = []
    for vrf_row in table_rows(body, "TABLE_vrf", "ROW_vrf"):
        vrf = row_vrf(vrf_row, *_VRF_KEYS)
        for afi in table_rows(vrf_row, "TABLE_afi", "ROW_afi"):
            for safi in table_rows(afi, "TABLE_safi", "ROW_safi"):
                prefixes = table_rows(safi, "TABLE_prefix", "ROW_prefix")
                for rd in table_rows(safi, "TABLE_rd", "ROW_rd"):
                    prefixes += table_rows(rd, "TABLE_prefix", "ROW_prefix")
                for prefix in prefixes:
                    for path in table_rows(prefix, "TABLE_path", "ROW_path"):
                        best = text(path.get("best")).lower()
                        hop = text(path.get("ipv6nexthop"))
                        rows.append(
                            (
                                vrf,
                                text(prefix.get("ipv6prefix")),
                                "this switch" if hop in ("0::", "::") else hop,
                                "yes" if best not in ("", "none", "false") else "",
                                text(path.get("status")),
                                text(path.get("localpref")),
                                text(path.get("weight")),
                                text(path.get("aspath")),
                                text(path.get("origin")),
                            )
                        )
    return Table(
        "IPv6 BGP table",
        (
            "VRF",
            "Network",
            "Next hop",
            "Best",
            "Status",
            "Local preference",
            "Weight",
            "AS path",
            "Origin",
        ),
        tuple(rows),
        empty="No IPv6 BGP routes.",
        note="The switch does not give its IPv4 BGP table as data; the IPv4 routes BGP "
        "uses are in the route table on the Routing protocols page.",
    )


def parse_bgp(bodies: list[dict[str, Any]]) -> ProtocolView:
    """The BGP page from the bodies of ``BGP.commands``, in that order.

    Instances: the process (with its AS, router ID, state and neighbor
    count), each VRF part, each address family, each neighbor and each
    neighbor's address families, with the settings the output tells.
    Tables: neighbors, sessions and the IPv6 BGP table.
    """
    process, summary, neighbors, sessions, ipv6 = ([*bodies, {}, {}, {}, {}, {}])[:5]
    tables = (_neighbor_table(summary), _session_table(sessions), _ipv6_table(ipv6))
    instances, process_vrfs = _process(process)
    if not instances:
        return ProtocolView(
            tables=tables,
            notes=(
                "BGP is on, but there is no BGP process yet: start one with this "
                "switch's AS number.",
            ),
        )
    asn = instances[0].ident["asn"]
    seen_vrfs = set(process_vrfs)
    vrf_info = _summary_vrfs(summary, sessions)
    for vrf, info in vrf_info.items():
        if vrf in seen_vrfs:
            continue
        seen_vrfs.add(vrf)
        if vrf == "default":
            continue
        instances.append(
            Instance(
                "vrf",
                {"asn": asn, "vrf": vrf},
                f"VRF {vrf}",
                (
                    ("Router ID", info.get("router_id", "")),
                    (
                        "Neighbors",
                        f"{info.get('established', '0')} of {info.get('peers', '0')} established",
                    ),
                ),
            )
        )
    seen_afs = {(i.ident["vrf"], i.ident["af"]) for i in instances if i.scope == "af"}
    seen_vpn = {i.ident["af"] for i in instances if i.scope == "vpn_af"}
    for vrf, af, saf in _summary_afs(summary):
        scope = _af_scope(af)
        if not text(saf.get("tableversion")):
            continue
        if scope == "vpn_af" and vrf == "default" and af not in seen_vpn:
            seen_vpn.add(af)
            instances.append(_vpn_af(asn, af, text(saf.get("totalnetworks")), saf))
        if scope != "af" or (vrf, af) in seen_afs:
            continue
        seen_afs.add((vrf, af))
        instances.append(
            Instance(
                "af",
                {"asn": asn, "vrf": vrf, "af": af},
                f"{_af_label(af)} in VRF {vrf}",
                (
                    ("Networks", text(saf.get("totalnetworks")) or "0"),
                    ("Neighbors", text(saf.get("configuredpeers")) or "0"),
                ),
            )
        )
    instances.extend(_neighbors(neighbors, asn))
    others = sorted(v for v in seen_vrfs if v != "default")
    notes = []
    vrfs_without_af = [v for v in others if not any(vrf == v for vrf, _ in seen_afs)]
    if vrfs_without_af:
        notes.append(
            "The switch does not say which address families "
            + ", ".join(f"VRF {v}" for v in vrfs_without_af)
            + " has until one of them has a neighbor; adding one that is already there "
            "changes nothing."
        )
    facts = (*instances[0].facts, ("VRFs", ", ".join(["default", *others])))
    instances[0] = Instance(
        "process", instances[0].ident, instances[0].title, facts, instances[0].values
    )
    return ProtocolView(tuple(instances), tables, tuple(notes))


BGP = Protocol(
    key="bgp",
    name="BGP",
    summary="Exchange routes with other networks and data centres, by AS number",
    features=("bgp",),
    commands=(
        "show bgp process",
        "show bgp all summary vrf all",
        "show bgp vrf all all neighbors",
        "show bgp sessions vrf all",
        "show bgp ipv6 unicast vrf all",
    ),
    parse=parse_bgp,
    scopes=(
        PROCESS,
        VRF,
        ADDRESS_FAMILY,
        VPN_AF,
        AF_OTHER,
        SRV6,
        NEIGHBOR,
        NEIGHBOR_AF,
        PREFIX_NEIGHBOR,
        TEMPLATE_SESSION,
        TEMPLATE_PEER,
        TEMPLATE_PEER_AF,
        TEMPLATE_POLICY,
        BMP_SERVER,
    ),
    about="BGP exchanges routes between autonomous systems (AS): each network has an AS "
    "number, and BGP tells neighbors which networks it can reach. A neighbor in another "
    "AS is outside (eBGP), one in the same AS inside (iBGP). The switch runs one BGP "
    "process, for one AS number. Routes are only exchanged in the address families both "
    "the process and the neighbor have.",
)

PROTOCOLS: tuple[Protocol, ...] = (BGP,)
