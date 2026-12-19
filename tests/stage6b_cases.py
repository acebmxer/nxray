"""Case-table rows for the settings added in stage 6b (#173), one table per page.

The lines are written out here, not worked out from the code, so a changed template shows up
as a failing row.
"""

from __future__ import annotations

# (protocol, place, setting, values typed, the line sent), as the IGP test reads them.
IGP_CASES = [
    ("EIGRP", "interface", "mtu", {"tag": "core", "bytes": "1400"}, "ip mtu eigrp core 1400"),
    ("EIGRP", "interface", "mtu6", {"tag": "core", "bytes": "1400"}, "ipv6 mtu eigrp core 1400"),
    (
        "EIGRP",
        "interface",
        "offset_list",
        {
            "tag": "core",
            "list_kind": "prefix-list",
            "list_name": "pl1",
            "direction": "in",
            "offset": "5",
        },
        "ip offset-list eigrp core prefix-list pl1 in 5",
    ),
    (
        "EIGRP",
        "interface",
        "offset_list6",
        {
            "tag": "core",
            "list_kind": "route-map",
            "list_name": "rm1",
            "direction": "out",
            "offset": "7",
        },
        "ipv6 offset-list eigrp core route-map rm1 out 7",
    ),
    ("RIP", "interface", "offset_list", {"offset": "3"}, "ip rip offset-list 3"),
    ("RIP", "interface", "offset_list6", {"offset": "3"}, "ipv6 rip offset-list 3"),
    ("ISIS", "interface", "mtu_check", {"level": "level-1"}, "isis mtu-check level-1"),
    (
        "ISIS",
        "interface",
        "retransmit_throttle",
        {"ms": "30"},
        "isis retransmit-throttle-interval 30",
    ),
]

# The remove line when it is not "no " + the line, by (protocol key, place, setting).
IGP_NO_LINES = {
    ("eigrp", "interface", "offset_list"): "no ip offset-list eigrp core prefix-list pl1 in",
    ("eigrp", "interface", "offset_list6"): "no ipv6 offset-list eigrp core route-map rm1 out",
}

# OSPF and OSPFv3 interface settings: key -> (values, line set, line removed).
OSPF_INTERFACE_MORE = {
    "advertise_subnet": ({}, "ip ospf advertise-subnet", "no ip ospf advertise-subnet"),
}
OSPFV3_INTERFACE_MORE = {
    "auth_disable": ({}, "ospfv3 authentication disable", "no ospfv3 authentication disable"),
    "auth_ipsec": (
        {"spi": "300", "algorithm": "sha1", "key": "ipsecKey1"},
        "ospfv3 authentication ipsec spi 300 sha1 ipsecKey1",
        "no ospfv3 authentication ipsec spi 300",
    ),
}

# (protocol, scope, setting, values, line set, line removed), as the multicast test reads them.
MULTICAST_CASES = [
    ("pim", "interface", "border_router", {}, "ip pim border-router", "no ip pim border-router"),
    (
        "pim",
        "interface",
        "strict_rfc",
        {},
        "ip pim strict-rfc-compliant",
        "no ip pim strict-rfc-compliant",
    ),
    (
        "pim6",
        "interface",
        "border_router",
        {},
        "ipv6 pim border-router",
        "no ipv6 pim border-router",
    ),
    (
        "bfd",
        "interface",
        "echo_rx",
        {"ms": "100"},
        "bfd echo-rx-interval 100",
        "no bfd echo-rx-interval 100",
    ),
    (
        "bfd",
        "interface",
        "auth_interop",
        {},
        "bfd authentication interop",
        "no bfd authentication interop",
    ),
    (
        "bfd",
        "interface",
        "local_address",
        {"address": "192.0.2.1"},
        "bfd local-address 192.0.2.1",
        "no bfd local-address 192.0.2.1",
    ),
    (
        "bfd",
        "interface",
        "optimize_subinterface",
        {},
        "bfd optimize subinterface",
        "no bfd optimize subinterface",
    ),
    ("bfd", "interface", "per_link", {}, "bfd per-link", "no bfd per-link"),
]
for _short, _family in (("4", "ipv4"), ("6", "ipv6")):
    MULTICAST_CASES += [
        ("bfd", "interface", f"v{_short}_on", {}, f"bfd {_family}", f"no bfd {_family}"),
        (
            "bfd",
            "interface",
            f"v{_short}_interval",
            {"tx": "300", "rx": "300", "multiplier": "4"},
            f"bfd {_family} interval 300 min_rx 300 multiplier 4",
            f"no bfd {_family} interval 300 min_rx 300 multiplier 4",
        ),
        (
            "bfd",
            "interface",
            f"v{_short}_echo",
            {},
            f"bfd {_family} echo",
            f"no bfd {_family} echo",
        ),
        (
            "bfd",
            "interface",
            f"v{_short}_echo_rx",
            {"ms": "100"},
            f"bfd {_family} echo-rx-interval 100",
            f"no bfd {_family} echo-rx-interval 100",
        ),
        (
            "bfd",
            "interface",
            f"v{_short}_authentication",
            {"algorithm": "Meticulous-Keyed-SHA1", "key_id": "2", "form": "hex-key", "key": "a1b2"},
            f"bfd {_family} authentication Meticulous-Keyed-SHA1 key-id 2 hex-key a1b2",
            f"no bfd {_family} authentication",
        ),
        (
            "bfd",
            "interface",
            f"v{_short}_per_link",
            {},
            f"bfd {_family} per-link",
            f"no bfd {_family} per-link",
        ),
    ]
MULTICAST_CASES.append(
    (
        "bfd",
        "interface",
        "v4_optimize_subinterface",
        {},
        "bfd ipv4 optimize subinterface",
        "no bfd ipv4 optimize subinterface",
    )
)

# ---- PIM, PIM6 and MSDP lines of #174 (the vrf place), same shape as MULTICAST_CASES ----
_SRC = {"source": "Vlan10"}
MULTICAST_CASES += [
    (
        "pim",
        "vrf",
        "assert_rate_limit",
        {"packets": "100"},
        "ip pim assert-rate-limit 100",
        "no ip pim assert-rate-limit 100",
    ),
    ("pim", "vrf", "auto_enable", {}, "ip pim auto-enable", "no ip pim auto-enable"),
    (
        "pim",
        "vrf",
        "bidir_rp_limit",
        {"limit": "4"},
        "ip pim bidir-rp-limit 4",
        "no ip pim bidir-rp-limit 4",
    ),
    (
        "pim",
        "vrf",
        "bsr_candidate_short",
        {**_SRC, "hash_len": "30", "priority": "10", "interval": "60"},
        "ip pim bsr-candidate Vlan10 hash-len 30 priority 10 interval 60",
        "no ip pim bsr-candidate Vlan10 hash-len 30 priority 10 interval 60",
    ),
    (
        "pim",
        "vrf",
        "rp_candidate_group",
        {**_SRC, "group": "224.0.0.0/4", "priority": "5", "interval": "30", "bidir": "bidir"},
        "ip pim rp-candidate Vlan10 group-list 224.0.0.0/4 priority 5 interval 30 bidir",
        "no ip pim rp-candidate Vlan10 group-list 224.0.0.0/4 priority 5 interval 30 bidir",
    ),
    (
        "pim",
        "vrf",
        "rp_candidate_prefix_list",
        {**_SRC, "name": "pl1"},
        "ip pim rp-candidate Vlan10 prefix-list pl1",
        "no ip pim rp-candidate Vlan10 prefix-list pl1",
    ),
    (
        "pim",
        "vrf",
        "rp_candidate_route_map",
        {**_SRC, "name": "rm1", "interval": "30"},
        "ip pim rp-candidate Vlan10 route-map rm1 interval 30",
        "no ip pim rp-candidate Vlan10 route-map rm1 interval 30",
    ),
    (
        "pim",
        "vrf",
        "send_rp_announce",
        {**_SRC, "group": "224.0.0.0/4", "ttl": "16", "interval": "60", "bidir": "bidir"},
        "ip pim send-rp-announce Vlan10 group-list 224.0.0.0/4 scope 16 interval 60 bidir",
        "no ip pim send-rp-announce Vlan10 group-list 224.0.0.0/4 scope 16 interval 60 bidir",
    ),
    (
        "pim",
        "vrf",
        "send_rp_discovery",
        {**_SRC, "ttl": "16"},
        "ip pim send-rp-discovery Vlan10 scope 16",
        "no ip pim send-rp-discovery Vlan10 scope 16",
    ),
    ("pim", "vrf", "flush_routes", {}, "ip pim flush-routes", "no ip pim flush-routes"),
    (
        "pim",
        "vrf",
        "pre_build_spt",
        {"force": "force", "list_kind": "route-map", "list_name": "rm1"},
        "ip pim pre-build-spt force route-map rm1",
        "no ip pim pre-build-spt force route-map rm1",
    ),
    (
        "pim",
        "vrf",
        "register_until_stop",
        {},
        "ip pim register-until-stop",
        "no ip pim register-until-stop",
    ),
    (
        "pim",
        "vrf",
        "sg_expiry_timer",
        {"seconds": "infinity", "list_kind": "sg-list", "list_name": "sg1"},
        "ip pim sg-expiry-timer infinity sg-list sg1",
        "no ip pim sg-expiry-timer",
    ),
    (
        "pim",
        "vrf",
        "sg_expiry_timer_sparse",
        {"seconds": "600"},
        "ip pim sparse sg-expiry-timer 600",
        "no ip pim sparse sg-expiry-timer",
    ),
    (
        "pim",
        "vrf",
        "spt_switch_graceful",
        {},
        "ip pim spt-switch-graceful",
        "no ip pim spt-switch-graceful",
    ),
    (
        "pim",
        "vrf",
        "state_limit",
        {"states": "1000", "route_map": "rm1", "reserved": "10"},
        "ip pim state-limit 1000 reserved rm1 10",
        "no ip pim state-limit",
    ),
    (
        "pim",
        "vrf",
        "strict_rfc",
        {},
        "ip pim strict-rfc-compliant",
        "no ip pim strict-rfc-compliant",
    ),
    (
        "pim",
        "vrf",
        "use_shared_tree_only",
        {"prefix_list": "prefix-list", "name": "pl1"},
        "ip pim use-shared-tree-only group-list prefix-list pl1",
        "no ip pim use-shared-tree-only group-list prefix-list pl1",
    ),
    (
        "pim6",
        "vrf",
        "assert_rate_limit",
        {"packets": "100"},
        "ipv6 pim assert-rate-limit 100",
        "no ipv6 pim assert-rate-limit 100",
    ),
    (
        "pim6",
        "vrf",
        "bidir_rp_limit",
        {"limit": "4"},
        "ipv6 pim bidir-rp-limit 4",
        "no ipv6 pim bidir-rp-limit 4",
    ),
    ("pim6", "vrf", "flush_routes", {}, "ipv6 pim flush-routes", "no ipv6 pim flush-routes"),
    (
        "pim6",
        "vrf",
        "state_limit",
        {"states": "1000"},
        "ipv6 pim state-limit 1000",
        "no ipv6 pim state-limit",
    ),
    (
        "pim6",
        "vrf",
        "use_shared_tree_only",
        {"name": "rm1"},
        "ipv6 pim use-shared-tree-only group-list rm1",
        "no ipv6 pim use-shared-tree-only group-list rm1",
    ),
    (
        "msdp",
        "vrf",
        "redistribute",
        {"list_kind": "route-map", "list_name": "rm1"},
        "ip msdp redistribute route-map rm1",
        "no ip msdp redistribute",
    ),
]

# ---- BFD, whole switch (#174) ----
MULTICAST_CASES += [
    (
        "bfd",
        "global",
        "echo_interface",
        {"interface": "Vlan10"},
        "bfd echo-interface Vlan10",
        "no bfd echo-interface",
    ),
    (
        "bfd",
        "global",
        "echo_rx",
        {"ms": "100"},
        "bfd echo-rx-interval 100",
        "no bfd echo-rx-interval 100",
    ),
]
for _short, _family in (("4", "ipv4"), ("6", "ipv6")):
    MULTICAST_CASES += [
        (
            "bfd",
            "global",
            f"v{_short}_interval",
            {"tx": "300", "rx": "300", "multiplier": "4"},
            f"bfd {_family} interval 300 min_rx 300 multiplier 4",
            f"no bfd {_family} interval 300 min_rx 300 multiplier 4",
        ),
        (
            "bfd",
            "global",
            f"v{_short}_echo_rx",
            {"ms": "100"},
            f"bfd {_family} echo-rx-interval 100",
            f"no bfd {_family} echo-rx-interval 100",
        ),
        (
            "bfd",
            "global",
            f"v{_short}_slow_timer",
            {"milliseconds": "2000"},
            f"bfd {_family} slow-timer 2000",
            f"no bfd {_family} slow-timer 2000",
        ),
    ]
