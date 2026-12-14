"""PIM, PIM6, MSDP and multicast forwarding lines that were not on their pages (#174): the
shortened ``ip pim bsr-candidate`` and ``rp-candidate`` forms, Auto-RP announcing, the SG
expiry timer, state limits, register and assert limits, pre-built SPTs and the rest.

The lines come from the switch's own ``show cli list recurse`` in configuration mode and in
``vrf context``, read with PIM, PIM6 and MSDP turned on and off again (cisco-25gb, N9K-C92160YC-X,
NX-OS 9.3(16), 2026-12-14). None of them was typed on a switch: PIM is off on it, and it is in
production.
"""

from __future__ import annotations

from app.protocols import Field, Setting

MORE = "More PIM settings"
RP = "Rendezvous points (short forms)"
LIMITS = "Limits and timers"


def _int(
    name: str, label: str, low: int, high: int, optional: bool = False, hint: str = ""
) -> Field:
    return Field(name, label, "int", minimum=low, maximum=high, optional=optional, hint=hint)


def _name(name: str, label: str, hint: str = "") -> Field:
    return Field(name, label, "name", hint=hint)


def _check_expiry(values: dict[str, str]) -> None:
    seconds = values["seconds"]
    if seconds != "infinity" and not (
        seconds.isascii() and seconds.isdigit() and 180 <= int(seconds) <= 604800
    ):
        raise ValueError("Time is infinity, or a number of seconds from 180 to 604800")
    if bool(values["list_kind"]) != bool(values["list_name"]):
        raise ValueError("The filter takes a kind and a name: fill in both or neither")


def _check_pre_build(values: dict[str, str]) -> None:
    if bool(values["list_kind"]) != bool(values["list_name"]):
        raise ValueError("The filter takes a kind and a name: fill in both or neither")


def _check_state_limit(values: dict[str, str]) -> None:
    if bool(values["route_map"]) != bool(values["reserved"]):
        raise ValueError("Reserved needs a route map and a number: fill in both or neither")


def _timer(key: str, label: str, word: str) -> Setting:
    return Setting(
        key,
        label,
        f"ip pim {word} {{seconds}}[ {{list_kind}} {{list_name}}]",
        (
            Field(
                "seconds",
                "Time",
                "text",
                hint="Seconds from 180 to 604800, or infinity",
            ),
            Field(
                "list_kind",
                "Only for",
                "choice",
                choices=("prefix-list", "sg-list"),
                optional=True,
            ),
            Field("list_name", "Its name", "name", optional=True),
        ),
        no_line=f"no ip pim {word}",
        check=_check_expiry,
        group=LIMITS,
        help="How long a (source, group) entry lives with no traffic; infinity keeps it.",
    )


def _use_shared(ip: str, label_ip: str) -> Setting:
    return Setting(
        f"use_shared_tree_only{'' if ip == 'ip' else '6'}",
        f"Shared tree only ({label_ip})",
        f"{ip} pim use-shared-tree-only group-list[ {{prefix_list}}] {{name}}",
        (
            Field("prefix_list", "Name is a", "flag", choices=("prefix-list",)),
            _name("name", "Route map or prefix list"),
        ),
        no_line=f"no {ip} pim use-shared-tree-only group-list[ {{prefix_list}}] {{name}}",
        group=LIMITS,
        help="Never switch these groups to the shortest-path tree.",
    )


_SHARED = (_use_shared("ip", "IPv4"),)

PIM_VRF_MORE: tuple[Setting, ...] = (
    Setting(
        "assert_rate_limit",
        "Assert rate limit",
        "ip pim assert-rate-limit {packets}",
        (_int("packets", "Packets per second", 1, 65535),),
        group=LIMITS,
    ),
    Setting(
        "auto_enable",
        "Turn PIM on automatically",
        "ip pim auto-enable",
        group=MORE,
        help="Turn PIM on for an interface the first time it is needed.",
    ),
    Setting(
        "bidir_rp_limit",
        "Most Bidir rendezvous points",
        "ip pim bidir-rp-limit {limit}",
        (_int("limit", "Limit", 0, 8),),
        group=LIMITS,
    ),
    Setting(
        "bsr_candidate_short",
        "Candidate bootstrap router (short form)",
        "ip pim bsr-candidate {source}[ hash-len {hash_len}][ priority {priority}]"
        "[ interval {interval}]",
        (
            Field("source", "Interface", "source", hint="Its address is the candidate"),
            _int("hash_len", "Hash length", 0, 32, optional=True),
            _int("priority", "Priority", 1, 255, optional=True),
            _int("interval", "Interval (seconds)", 1, 65535, optional=True),
        ),
        group=RP,
    ),
    Setting(
        "rp_candidate_group",
        "Candidate RP for groups (short form)",
        "ip pim rp-candidate {source} group-list {group}[ priority {priority}]"
        "[ interval {interval}][ {bidir}]",
        (
            Field("source", "Interface", "source", hint="Its address is the candidate"),
            Field("group", "Groups", "group4", placeholder="224.0.0.0/4"),
            _int("priority", "Priority", 0, 255, optional=True),
            _int("interval", "Interval (seconds)", 1, 65535, optional=True),
            Field("bidir", "Bidirectional", "flag", choices=("bidir",)),
        ),
        group=RP,
    ),
    Setting(
        "rp_candidate_prefix_list",
        "Candidate RP for a prefix list (short form)",
        "ip pim rp-candidate {source} prefix-list {name}[ priority {priority}]"
        "[ interval {interval}][ {bidir}]",
        (
            Field("source", "Interface", "source", hint="Its address is the candidate"),
            _name("name", "Prefix list"),
            _int("priority", "Priority", 0, 255, optional=True),
            _int("interval", "Interval (seconds)", 1, 65535, optional=True),
            Field("bidir", "Bidirectional", "flag", choices=("bidir",)),
        ),
        group=RP,
    ),
    Setting(
        "rp_candidate_route_map",
        "Candidate RP for a route map (short form)",
        "ip pim rp-candidate {source} route-map {name}[ priority {priority}]"
        "[ interval {interval}][ {bidir}]",
        (
            Field("source", "Interface", "source", hint="Its address is the candidate"),
            _name("name", "Route map"),
            _int("priority", "Priority", 0, 255, optional=True),
            _int("interval", "Interval (seconds)", 1, 65535, optional=True),
            Field("bidir", "Bidirectional", "flag", choices=("bidir",)),
        ),
        group=RP,
    ),
    Setting(
        "send_rp_announce",
        "Announce this switch as an RP (Auto-RP)",
        "ip pim send-rp-announce {source} group-list {group} scope {ttl}"
        "[ interval {interval}][ {bidir}]",
        (
            Field("source", "Interface", "source", hint="Its address is announced"),
            Field("group", "Groups", "group4", placeholder="224.0.0.0/4"),
            _int("ttl", "Scope (hops)", 1, 255),
            _int("interval", "Interval (seconds)", 1, 65535, optional=True),
            Field("bidir", "Bidirectional", "flag", choices=("bidir",)),
        ),
        group=RP,
    ),
    Setting(
        "send_rp_discovery",
        "Be the Auto-RP mapping agent",
        "ip pim send-rp-discovery {source}[ scope {ttl}]",
        (
            Field("source", "Interface", "source", hint="Its address is the agent"),
            _int("ttl", "Scope (hops)", 1, 255, optional=True),
        ),
        group=RP,
    ),
    Setting(
        "flush_routes",
        "Flush routes on restart",
        "ip pim flush-routes",
        group=MORE,
        help="Remove the multicast routes when PIM restarts.",
    ),
    Setting(
        "pre_build_spt",
        "Build the shortest-path tree in advance",
        "ip pim pre-build-spt[ {force}][ {list_kind} {list_name}]",
        (
            Field("force", "Force", "flag", choices=("force",)),
            Field(
                "list_kind",
                "Only for",
                "choice",
                choices=("prefix-list", "route-map"),
                optional=True,
            ),
            Field("list_name", "Its name", "name", optional=True),
        ),
        check=_check_pre_build,
        group=MORE,
    ),
    Setting(
        "register_until_stop",
        "Send registers until the RP says stop",
        "ip pim register-until-stop",
        group=MORE,
    ),
    _timer("sg_expiry_timer", "SG expiry timer", "sg-expiry-timer"),
    _timer("sg_expiry_timer_sparse", "SG expiry timer (sparse form)", "sparse sg-expiry-timer"),
    Setting(
        "spt_switch_graceful",
        "Switch to the shortest-path tree gracefully",
        "ip pim spt-switch-graceful",
        group=MORE,
    ),
    Setting(
        "state_limit",
        "State limit",
        "ip pim state-limit {states}[ reserved {route_map} {reserved}]",
        (
            _int("states", "Most routes", 1, 4294967295),
            Field("route_map", "Reserved for route map", "name", optional=True),
            _int("reserved", "Reserved routes", 1, 4294967295, optional=True),
        ),
        no_line="no ip pim state-limit",
        check=_check_state_limit,
        group=LIMITS,
    ),
    Setting(
        "strict_rfc",
        "Strict RFC 4601 checks",
        "ip pim strict-rfc-compliant",
        group=MORE,
    ),
    *_SHARED,
)

PIM6_VRF_MORE: tuple[Setting, ...] = (
    Setting(
        "assert_rate_limit",
        "Assert rate limit",
        "ipv6 pim assert-rate-limit {packets}",
        (_int("packets", "Packets per second", 1, 65535),),
        group=LIMITS,
    ),
    Setting(
        "bidir_rp_limit",
        "Most Bidir rendezvous points",
        "ipv6 pim bidir-rp-limit {limit}",
        (_int("limit", "Limit", 0, 8),),
        group=LIMITS,
    ),
    Setting(
        "flush_routes",
        "Flush routes on restart",
        "ipv6 pim flush-routes",
        group=MORE,
    ),
    Setting(
        "state_limit",
        "State limit",
        "ipv6 pim state-limit {states}[ reserved {route_map} {reserved}]",
        (
            _int("states", "Most routes", 1, 4294967295),
            Field("route_map", "Reserved for route map", "name", optional=True),
            _int("reserved", "Reserved routes", 1, 4294967295, optional=True),
        ),
        no_line="no ipv6 pim state-limit",
        check=_check_state_limit,
        group=LIMITS,
    ),
    Setting(
        "use_shared_tree_only",
        "Shared tree only",
        "ipv6 pim use-shared-tree-only group-list {name}",
        (_name("name", "Route map"),),
        group=LIMITS,
    ),
)

MSDP_VRF_MORE: tuple[Setting, ...] = (
    Setting(
        "redistribute",
        "Announce sources from the routing table",
        "ip msdp redistribute[ {list_kind} {list_name}]",
        (
            Field(
                "list_kind",
                "Only for",
                "choice",
                choices=("route-map", "prefix-list"),
                optional=True,
            ),
            Field("list_name", "Its name", "name", optional=True),
        ),
        no_line="no ip msdp redistribute",
        check=_check_pre_build,
        group="MSDP",
        help="Tell MSDP peers about the sources this switch learns from its unicast routes.",
    ),
)
