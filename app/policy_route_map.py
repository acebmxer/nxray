"""More route-map clauses (#167): the ``match`` and ``set`` lines of a route-map entry that
``app/protocols_policy.py`` has no form for.

They are written from the switch's own command list (``show cli list recurse`` in route-map
configuration mode, NX-OS 9.3(16)) and sent in the route-map entry the page already enters
(``route-map {name} {action} {seq}``). The route-map page adds them to its entry settings;
what the switch prints back in ``show route-map`` is read for the ones whose text is known.
"""

from __future__ import annotations

import re
from typing import Any

from app.protocols import Field, Setting

UINT32 = 4294967295
MATCH = "Match: which routes this entry is about"
SET = "Set: what it changes on them"

EVPN_ROUTE_TYPES = ("1", "2", "2-mac-only", "2-mac-ip", "3", "4", "5", "6")
IPV6_PRECEDENCE = (
    "0",
    "1",
    "2",
    "3",
    "4",
    "5",
    "6",
    "7",
    "routine",
    "priority",
    "immediate",
    "flash",
    "flash-override",
    "critical",
    "internet",
    "network",
)
PATH_SELECTIONS = ("all", "backup", "best2", "multipaths")

_AS_NUMBERS = re.compile(r"^\d{1,10}(?:-\d{1,10})?(?:,\d{1,10}(?:-\d{1,10})?)*$")
_COMMUNITY = re.compile(r"^\d{1,10}:\d{1,10}$")
_RT = re.compile(r"^(?:\d{1,10}|\d{1,3}(?:\.\d{1,3}){3}):\d{1,10}$")


def _name(name: str, label: str, hint: str = "", placeholder: str = "") -> Field:
    return Field(name, label, "name", hint=hint, placeholder=placeholder)


def _list_name(name: str, label: str, hint: str) -> Field:
    return _name(name, label, hint)


def _setting(
    key: str,
    label: str,
    line: str,
    fields: tuple[Field, ...],
    group: str,
    explain: str = "",
    **more: Any,
) -> Setting:
    return Setting(key, label, line, fields, help=explain, group=group, **more)


# ---- checks ----------------------------------------------------------------------------


def _as_numbers(values: dict[str, str]) -> None:
    text = values["as_numbers"].replace(" ", "")
    if not _AS_NUMBERS.fullmatch(text):
        raise ValueError("AS numbers are numbers and ranges such as 65001,65010-65020")
    for part in text.split(","):
        low, _, high = part.partition("-")
        if not 1 <= int(low) <= UINT32 or (high and not int(low) < int(high) <= UINT32):
            raise ValueError(f"AS numbers run from 1 to {UINT32}, a range from low to high")
    values["as_numbers"] = text


def _some(*names: str, what: str):
    def check(values: dict[str, str]) -> None:
        if not any(values[name] for name in names):
            raise ValueError(f"fill in {what}")

    return check


def _multicast_check(values: dict[str, str]) -> None:
    if not any(values[n] for n in ("rp", "group", "group_from", "source")):
        raise ValueError("fill in a rendezvous point, group, group range or source")
    if values["rp_type"] and not values["rp"]:
        raise ValueError("the rendezvous point type needs a rendezvous point")
    if bool(values["group_from"]) != bool(values["group_to"]):
        raise ValueError("a group range needs both its first and its last address")
    if values["group"] and values["group_from"]:
        raise ValueError("give a group or a group range, not both")


def _communities(*names: str):
    def check(values: dict[str, str]) -> None:
        for name in names:
            if values[name] and not _COMMUNITY.fullmatch(values[name]):
                raise ValueError("a community is written as two numbers with a colon: 65001:100")

    return check


def _extcommunity_4byte(values: dict[str, str]) -> None:
    _some("transitive", "non_transitive", "additive", what="a community or additive")(values)
    _communities("transitive", "non_transitive")(values)


def _route_targets(values: dict[str, str]) -> None:
    _some("rt_1", "additive", what="a route target or additive")(values)
    for name in ("rt_1", "rt_2"):
        if values[name] and not _RT.fullmatch(values[name]):
            raise ValueError("a route target is written 65001:100 or 192.0.2.1:100")
    if values["rt_2"] and not values["rt_1"]:
        raise ValueError("fill in the first route target before the second")


def _ipv6_default(values: dict[str, str]) -> None:
    if values["verify"] and not values["address"]:
        raise ValueError("verify-availability needs a next-hop address")
    if values["track"] and not values["verify"]:
        raise ValueError("a track object goes with verify-availability")
    if not values["address"] and not values["load_share"]:
        raise ValueError("fill in a next-hop address, or tick load-share")


def _multicast(version: int) -> Setting:
    v6 = version == 6
    word = "ipv6" if v6 else "ip"
    prefix = "prefix6" if v6 else "prefix4"
    group_kind = "maddr6" if v6 else "maddr4"
    example = "ff1e::/16" if v6 else "239.1.0.0/16"
    return Setting(
        f"match_{word}_multicast",
        f"{'IPv6' if v6 else 'IPv4'} multicast",
        f"match {word} multicast[ rp {{rp}}][ rp-type {{rp_type}}][ group {{group}}]"
        "[ group-range {group_from} to {group_to}][ source {source}]",
        (
            Field("rp", "Rendezvous point", prefix, optional=True, placeholder=example),
            Field(
                "rp_type",
                "Rendezvous point type",
                "choice",
                choices=("ASM", "Bidir"),
                optional=True,
                hint="Goes with a rendezvous point",
            ),
            Field("group", "Group", prefix, optional=True, placeholder=example),
            Field("group_from", "Group range from", group_kind, optional=True),
            Field("group_to", "Group range to", group_kind, optional=True),
            Field("source", "Source", prefix, optional=True, placeholder=example),
        ),
        no_line=None,
        help="Multicast routes (PIM) with this rendezvous point, group or source: fill in "
        "any of them. Remove takes the same values",
        group=MATCH,
        check=_multicast_check,
    )


def _route_source(version: int) -> Setting:
    word = "ipv6" if version == 6 else "ip"
    return _setting(
        f"match_{word}_route_source",
        f"{'IPv6' if version == 6 else 'IPv4'} route source",
        f"match {word} route-source prefix-list {{{word}_source_list}}",
        (_list_name(f"{word}_source_list", "Prefix list", "A prefix list's name, made below"),),
        MATCH,
        f"Routes learned from a router whose address is in an {word.upper()} prefix list",
    )


MATCH_SETTINGS: tuple[Setting, ...] = (
    Setting(
        "match_as_number",
        "AS numbers",
        "match as-number {as_numbers}",
        (
            Field(
                "as_numbers",
                "AS numbers",
                "text",
                maximum=120,
                hint="AS numbers and ranges, with commas: 65001,65010-65020",
                placeholder="65001,65010-65020",
            ),
        ),
        help="BGP routes whose origin AS is one of these (not for every protocol)",
        group=MATCH,
        check=_as_numbers,
    ),
    _setting(
        "match_as_number_path_list",
        "AS numbers from an AS path list",
        "match as-number as-path-list {as_number_path_list}",
        (_list_name("as_number_path_list", "AS path list", "An ip as-path access-list name"),),
        MATCH,
        "BGP routes whose origin AS an AS path list allows",
    ),
    Setting(
        "match_evpn_route_type",
        "EVPN route types",
        "match evpn route-type" + "".join(f"[ {{evpn_{i}}}]" for i in range(len(EVPN_ROUTE_TYPES))),
        tuple(
            Field(f"evpn_{i}", f"Type {name}", "flag", choices=(name,))
            for i, name in enumerate(EVPN_ROUTE_TYPES)
        ),
        help="EVPN routes of the ticked types: 1 Ethernet auto-discovery, 2 MAC and IP, "
        "2-mac-only, 2-mac-ip, 3 inclusive multicast, 4 Ethernet segment, 5 IP prefix, "
        "6 multicast membership",
        group=MATCH,
        check=_some(*(f"evpn_{i}" for i in range(len(EVPN_ROUTE_TYPES))), what="a route type"),
    ),
    _setting(
        "match_extcommunity",
        "Extended community list",
        "match extcommunity {ext_community_list}[ {ext_exact}]",
        (
            _list_name(
                "ext_community_list", "Extended community list", "An extcommunity-list name"
            ),
            Field(
                "ext_exact",
                "Exactly these communities",
                "flag",
                choices=("exact-match",),
                hint="Only routes with exactly the list's communities, no others",
            ),
        ),
        MATCH,
        "BGP routes carrying the extended communities a list names",
    ),
    _multicast(4),
    _multicast(6),
    _route_source(4),
    _route_source(6),
    _setting(
        "match_mac_list",
        "MAC list",
        "match mac-list {mac_list}",
        (_list_name("mac_list", "MAC list", "A MAC list's name"),),
        MATCH,
        "Routes (EVPN MAC routes) whose MAC address a MAC list allows",
    ),
    _setting(
        "match_ospf_area",
        "OSPF area",
        "match ospf-area {ospf_area}",
        (Field("ospf_area", "Area", "int", 0, UINT32, hint="0 to 4294967295"),),
        MATCH,
        "OSPF routes learned in this area",
    ),
    _setting(
        "match_source_protocol",
        "Source protocol",
        "match source-protocol {source_protocol}",
        (
            Field(
                "source_protocol",
                "Protocol",
                "name",
                hint="The routing protocol the routes came from, as the switch names it: "
                "static, direct, bgp-65001, ospf-core",
                placeholder="static",
            ),
        ),
        MATCH,
        "Routes that came from this routing protocol",
    ),
)

SET_SETTINGS: tuple[Setting, ...] = (
    _setting(
        "set_as_path_tag",
        "BGP AS path tag",
        "set as-path tag",
        (),
        SET,
        "Stuck as the routes' tag the AS path they have",
    ),
    _setting(
        "set_comm_list_delete",
        "BGP delete communities (list)",
        "set comm-list {delete_comm_list} delete",
        (_list_name("delete_comm_list", "Community list", "An ip community-list name"),),
        SET,
        "Remove from the routes the communities a community list names",
    ),
    _setting(
        "set_extcomm_list_delete",
        "BGP delete extended communities (list)",
        "set extcomm-list {delete_extcomm_list} delete",
        (
            _list_name(
                "delete_extcomm_list", "Extended community list", "An extcommunity-list name"
            ),
        ),
        SET,
        "Remove from the routes the extended communities a list names",
    ),
    _setting(
        "set_dampening",
        "BGP route dampening",
        "set dampening {half_life} {reuse} {suppress} {max_suppress}",
        (
            Field("half_life", "Half-life (minutes)", "int", 1, 45),
            Field("reuse", "Reuse limit", "int", 1, 20000),
            Field("suppress", "Suppress limit", "int", 1, 20000),
            Field("max_suppress", "Longest suppression (minutes)", "int", 1, 255),
        ),
        SET,
        "How a flapping route is held back: its penalty halves every half-life, it is used "
        "again below the reuse limit, held back above the suppress limit",
        no_line="no set dampening",
    ),
    _setting(
        "set_evpn_gateway_ip",
        "EVPN gateway IP",
        "set evpn gateway-ip {gateway}",
        (Field("gateway", "Gateway address", "ip"),),
        SET,
        "The gateway address EVPN prefix routes carry",
        no_line="no set evpn gateway-ip",
    ),
    _setting(
        "set_evpn_gateway_nexthop",
        "EVPN gateway IP from the next hop",
        "set evpn gateway-ip use-nexthop",
        (),
        SET,
        "EVPN prefix routes carry their next hop as the gateway address",
        no_line="no set evpn gateway-ip use-nexthop",
    ),
    _setting(
        "set_extcomm_4byte_none",
        "BGP no 4-byte AS extended communities",
        "set extcommunity 4byteas-generic none",
        (),
        SET,
        "Strip the generic 4-byte AS extended communities from the routes",
        no_line="no set extcommunity 4byteas-generic none",
    ),
    Setting(
        "set_extcomm_4byte",
        "BGP 4-byte AS extended community",
        "set extcommunity 4byteas-generic[ transitive {transitive}]"
        "[ non-transitive {non_transitive}][ {additive}]",
        (
            Field(
                "transitive",
                "Transitive community",
                "text",
                optional=True,
                maximum=21,
                placeholder="65551:100",
            ),
            Field(
                "non_transitive",
                "Non-transitive community",
                "text",
                optional=True,
                maximum=21,
                placeholder="65551:200",
            ),
            Field(
                "additive",
                "Keep the communities routes have",
                "flag",
                choices=("additive",),
            ),
        ),
        no_line="no set extcommunity 4byteas-generic",
        help="Fill in a transitive or non-transitive community (a 4-byte AS number, a colon and "
        "a number), or only tick additive",
        group=SET,
        check=_extcommunity_4byte,
    ),
    _setting(
        "set_extcomm_color",
        "BGP color extended community",
        "set extcommunity color {color}",
        (Field("color", "Color", "int", 1, UINT32),),
        SET,
        "A color number for traffic steering",
        no_line="no set extcommunity color",
    ),
    _setting(
        "set_extcomm_cost",
        "BGP cost extended community",
        "set extcommunity cost[ {cost_point}] {cost_id} {cost_value}",
        (
            Field(
                "cost_point",
                "Compared",
                "choice",
                choices=("igp", "pre-bestpath"),
                optional=True,
                hint="Leave empty for the switch's own default point",
            ),
            Field("cost_id", "Community ID", "int", 0, 255),
            Field("cost_value", "Cost", "int", 0, UINT32),
        ),
        SET,
        "A cost the best-path choice compares, from the community with the lowest ID",
        no_line="no set extcommunity cost",
    ),
    _setting(
        "set_extcomm_evpn_rmac",
        "EVPN router MAC extended community",
        "set extcommunity evpn rmac {rmac}",
        (Field("rmac", "Router MAC", "mac"),),
        SET,
        "The router MAC address EVPN routes carry",
        no_line="no set extcommunity evpn rmac",
    ),
    Setting(
        "set_extcomm_rt",
        "BGP route targets",
        "set extcommunity rt[ {rt_1}][ {rt_2}][ {additive}]",
        (
            Field(
                "rt_1", "Route target", "text", optional=True, maximum=24, placeholder="65001:100"
            ),
            Field(
                "rt_2",
                "Second route target",
                "text",
                optional=True,
                maximum=24,
                placeholder="65001:200",
            ),
            Field(
                "additive",
                "Keep the communities routes have",
                "flag",
                choices=("additive",),
            ),
        ),
        no_line="no set extcommunity rt",
        help="One or two route targets (an AS number or address, a colon and a number), or "
        "only tick additive",
        group=SET,
        check=_route_targets,
    ),
    _setting(
        "set_forwarding_address",
        "OSPF forwarding address",
        "set forwarding-address",
        (),
        SET,
        "OSPF external routes carry the forwarding address of their next hop",
    ),
    _setting(
        "set_ip_address_prefix_list",
        "IPv4 address (prefix list)",
        "set ip address prefix-list {set_ip_list}",
        (_list_name("set_ip_list", "Prefix list", "A prefix list's name, made below"),),
        SET,
        "Routes get the networks an IPv4 prefix list names",
    ),
    _setting(
        "set_ipv6_address_prefix_list",
        "IPv6 address (prefix list)",
        "set ipv6 address prefix-list {set_ipv6_list}",
        (_list_name("set_ipv6_list", "Prefix list", "A prefix list's name, made below"),),
        SET,
        "Routes get the networks an IPv6 prefix list names",
    ),
    *(
        item
        for word, kind in (("ip", "ipv4"), ("ipv6", "ipv6"))
        for item in (
            _setting(
                f"set_{word}_next_hop_kind",
                f"{'IPv4' if word == 'ip' else 'IPv6'} next hop: keep or take a peer's",
                f"set {word} next-hop {{next_hop_kind}}",
                (
                    Field(
                        "next_hop_kind",
                        "Next hop",
                        "choice",
                        choices=("peer-address", "redist-unchanged", "unchanged"),
                        hint="peer-address: the neighbor's address; unchanged: keep the next "
                        "hop; redist-unchanged: keep it for redistributed routes",
                    ),
                ),
                SET,
                "What the next hop of the routes becomes (BGP)",
                no_line=f"no set {word} next-hop {{next_hop_kind}}",
            ),
            Setting(
                f"set_{word}_next_hop_verify",
                f"{'IPv4' if word == 'ip' else 'IPv6'} next hop, only while it is reachable",
                f"set {word} next-hop verify-availability {{address}}[ track {{track}}]"
                "[ {drop_on_fail}][ {force_order}][ {load_share}]",
                (
                    Field("address", "Next hop", kind),
                    Field("track", "Track object", "int", 1, 512, optional=True),
                    Field("drop_on_fail", "Drop when it fails", "flag", choices=("drop-on-fail",)),
                    Field("force_order", "Keep the order", "flag", choices=("force-order",)),
                    Field("load_share", "Share the load", "flag", choices=("load-share",)),
                ),
                no_line=f"no set {word} next-hop verify-availability {{address}}",
                help="Policy-routed traffic goes to this next hop while the track object is up. "
                "Remove needs the next hop.",
                group=SET,
            ),
        )
    ),
    Setting(
        "set_ipv6_default_next_hop",
        "IPv6 default next hop",
        "set ipv6 default next-hop[ {verify}][ {address}][ track {track}][ {load_share}]",
        (
            Field(
                "verify",
                "Check it is reachable",
                "flag",
                choices=("verify-availability",),
            ),
            Field("address", "Next hop", "ipv6", optional=True),
            Field("track", "Track object", "int", 1, 512, optional=True),
            Field("load_share", "Share the load", "flag", choices=("load-share",)),
        ),
        help="Where policy-routed IPv6 traffic with no route goes. Remove takes the same values",
        group=SET,
        check=_ipv6_default,
    ),
    _setting(
        "set_ipv6_precedence",
        "IPv6 precedence",
        "set ipv6 precedence {ipv6_precedence}",
        (Field("ipv6_precedence", "Precedence", "choice", choices=IPV6_PRECEDENCE),),
        SET,
        "The precedence bits of the IPv6 packets (policy routing)",
        no_line="no set ipv6 precedence",
    ),
    _setting(
        "set_nssa_only",
        "OSPF NSSA only",
        "set nssa-only",
        (),
        SET,
        "Redistributed routes go only into not-so-stubby areas",
    ),
    _setting(
        "set_path_selection",
        "BGP path advertisement",
        "set path-selection {path_selection} advertise",
        (Field("path_selection", "Paths", "choice", choices=PATH_SELECTIONS),),
        SET,
        "Advertise all paths, the backup path, the best two or the multipaths (BGP add-path)",
    ),
)

MORE_ENTRY_SETTINGS: tuple[Setting, ...] = (*MATCH_SETTINGS, *SET_SETTINGS)

# What ``show route-map`` prints for the clauses above, where it is known; the page shows the
# clause text itself for the rest.
MATCH_READ: tuple[tuple[re.Pattern[str], str, tuple[str, ...]], ...] = (
    (
        re.compile(r"as-number:? (\d[\d,-]*)"),
        "match_as_number",
        ("as_numbers",),
    ),
    (re.compile(r"ospf-area:? (\d+).*"), "match_ospf_area", ("ospf_area",)),
    (re.compile(r"mac-list:? (\S+).*"), "match_mac_list", ("mac_list",)),
    (re.compile(r"source-protocol:? (\S+).*"), "match_source_protocol", ("source_protocol",)),
    (
        re.compile(r"ip route-source prefix-lists?:? (\S+).*"),
        "match_ip_route_source",
        ("ip_source_list",),
    ),
    (
        re.compile(r"ipv6 route-source prefix-lists?:? (\S+).*"),
        "match_ipv6_route_source",
        ("ipv6_source_list",),
    ),
)

SET_READ: tuple[tuple[re.Pattern[str], str, tuple[str, ...]], ...] = (
    (
        re.compile(r"dampening:? (\d+) (\d+) (\d+) (\d+)"),
        "set_dampening",
        ("half_life", "reuse", "suppress", "max_suppress"),
    ),
    (re.compile(r"evpn gateway-ip:? use-nexthop"), "set_evpn_gateway_nexthop", ()),
    (re.compile(r"evpn gateway-ip:? (\S+)"), "set_evpn_gateway_ip", ("gateway",)),
    (re.compile(r"extcommunity color:? (\d+)"), "set_extcomm_color", ("color",)),
    (re.compile(r"nssa-only"), "set_nssa_only", ()),
    (re.compile(r"forwarding-address"), "set_forwarding_address", ()),
    (re.compile(r"as-path:? tag"), "set_as_path_tag", ()),
    (
        re.compile(r"ip address prefix-lists?:? (\S+).*"),
        "set_ip_address_prefix_list",
        ("set_ip_list",),
    ),
    (
        re.compile(r"ipv6 address prefix-lists?:? (\S+).*"),
        "set_ipv6_address_prefix_list",
        ("set_ipv6_list",),
    ),
)
