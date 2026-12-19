"""More QoS lines (#167): the class-map, policy-map, queuing, network-qos and table-map lines
that ``app/qos.py`` has no form for.

They are written from the switch's own command list (``show cli list recurse`` in the QoS
configuration modes, NX-OS 9.3(16)) and sent in the places the QoS page already enters, plus
four places it did not have: a class-map of type queuing, a policy-map class of another kind
(``class type psp``, ``class __inline__``), a table-map, and what ``app/copp.py`` adds for the
control plane. Nothing here is tried on a switch: the switch refuses a line it does not take at
that place and its reason is shown.
"""

from __future__ import annotations

import re

from app.protocols import Field, Instance, Scope, Setting

LONG = 9223372036854775807
UINT32 = 4294967295
NAME_MAX = 40
BYTE_UNITS = ("bytes", "kbytes", "mbytes")
DSCP_NAMES = (
    "af11",
    "af12",
    "af13",
    "af21",
    "af22",
    "af23",
    "af31",
    "af32",
    "af33",
    "af41",
    "af42",
    "af43",
    "cs1",
    "cs2",
    "cs3",
    "cs4",
    "cs5",
    "cs6",
    "cs7",
    "default",
    "ef",
)
PRECEDENCE_NAMES = (
    "routine",
    "priority",
    "immediate",
    "flash",
    "flash-override",
    "critical",
    "internet",
    "network",
)
CLASS_MAP_PROTOCOLS = ("arp", "bridging", "cdp", "dhcp", "isis", "fcoe", "lacp", "lldp")
POLICY_PROTOCOLS = (
    "arp",
    "bridging",
    "cdp",
    "clns",
    "clns_es",
    "clns_is",
    "dhcp",
    "isis",
    "ldp",
    "netbios",
    "iscsi",
)


def name_field(key: str, label: str, hint: str = "") -> Field:
    return Field(
        key,
        label,
        "name",
        maximum=NAME_MAX,
        hint=hint or f"Up to {NAME_MAX} letters, digits, '.', '_' or '-'",
    )


def _nums(key: str, label: str, low: int, high: int, hint: str, example: str) -> Field:
    return Field(key, label, "numlist", low, high, hint=hint, placeholder=example)


def _int(
    key: str, label: str, low: int, high: int, hint: str = "", optional: bool = False
) -> Field:
    return Field(key, label, "int", low, high, hint=hint, optional=optional)


def _long(key: str, label: str, hint: str = "", optional: bool = False) -> Field:
    return Field(key, label, "int", 0, LONG, hint=hint, optional=optional)


def _setting(
    key: str,
    label: str,
    line: str,
    fields: tuple[Field, ...],
    group: str,
    explain: str = "",
    no_line: str | None = None,
    warning: str = "",
) -> Setting:
    return Setting(
        key,
        label,
        line,
        fields,
        no_line=no_line,
        help=explain,
        group=group,
        warning=warning,
    )


def _switch_flag(
    key: str, label: str, line: str, group: str, explain: str = "", warning: str = ""
) -> Setting:
    """A line with no blank: it is there or it is not."""
    return _setting(key, label, line, (), group, explain, warning=warning)


# ---- matches (class-map type qos, inline classes) --------------------------------------


def _pair(
    key: str,
    label: str,
    words: str,
    fields: tuple[Field, ...],
    explain: str,
    group: str = "Match",
    only_not: bool = False,
) -> tuple[Setting, ...]:
    """A ``match`` line and its ``match not`` form, as two settings."""
    blanks = " ".join(f"{{{f.name}}}" for f in fields)
    tail = f" {blanks}" if blanks else ""
    found = []
    if not only_not:
        found.append(
            _setting(f"match_{key}", label, f"match {words}{tail}", fields, group, explain)
        )
    found.append(
        _setting(
            f"match_not_{key}",
            f"Not: {label}",
            f"match not {words}{tail}",
            fields,
            group,
            f"Everything except: {explain[:1].lower()}{explain[1:]}" if explain else "",
        )
    )
    return tuple(found)


def _protocol_field(choices: tuple[str, ...]) -> Field:
    return Field("protocol", "Protocol", "choice", choices=choices)


def _common_matches(positive: bool, protocols: tuple[str, ...], roce: bool) -> tuple[Setting, ...]:
    """The ``match`` lines a class-map and an inline class share, each with its ``match not``
    form. A class-map type qos has the plain cos, dscp, precedence and rtp lines already
    (``positive`` false); an inline class has none of them."""
    found = [
        *_pair(
            "class_map",
            "Another class-map",
            "class-map",
            (name_field("class_map", "Class-map", "A class-map of this type made above"),),
            "Traffic that fits another class-map",
        ),
        *_pair(
            "discard_class",
            "Discard class",
            "discard-class",
            (_nums("values", "Discard classes", 0, 63, "Numbers 0 to 63, such as 3", "3"),),
            "Traffic in these discard classes",
        ),
        *_pair(
            "mpls_exp",
            "MPLS experimental bits",
            "mpls experimental topmost",
            (_nums("values", "Values", 0, 7, "Numbers 0 to 7, such as 5", "5"),),
            "MPLS packets whose top label has these experimental bits",
        ),
        *_pair(
            "packet_length",
            "Packet length",
            "packet length",
            (_nums("values", "Bytes", 1, 9198, "Sizes 1 to 9198, such as 64-128", "64-128"),),
            "Packets of these sizes",
        ),
        *_pair(
            "protocol",
            "Protocol",
            "protocol",
            (_protocol_field(protocols),),
            "Layer 2 protocol packets of this kind",
        ),
        *_pair(
            "cos",
            "CoS",
            "cos",
            (_nums("values", "CoS values", 0, 7, "Numbers 0 to 7, such as 5 or 0-3", "5"),),
            "Traffic with these 802.1p priority values",
            only_not=not positive,
        ),
        *_pair(
            "dscp",
            "DSCP",
            "dscp",
            (_nums("values", "DSCP values", 0, 63, "Numbers 0 to 63, such as 46", "46"),),
            "Traffic marked with these DSCP values",
            only_not=not positive,
        ),
        *_pair(
            "dscp_name",
            "DSCP (by name)",
            "dscp",
            (Field("dscp", "DSCP", "choice", choices=DSCP_NAMES),),
            "Traffic marked with this DSCP name",
            only_not=not positive,
        ),
        *_pair(
            "precedence",
            "IP precedence",
            "precedence",
            (_nums("values", "Precedence", 0, 7, "Numbers 0 to 7, such as 5", "5"),),
            "Traffic with these IP precedence values",
            only_not=not positive,
        ),
        *_pair(
            "precedence_name",
            "IP precedence (by name)",
            "precedence",
            (Field("precedence", "Precedence", "choice", choices=PRECEDENCE_NAMES),),
            "Traffic with this IP precedence name",
            only_not=not positive,
        ),
        *_pair(
            "rtp",
            "RTP ports",
            "ip rtp",
            (_nums("ports", "UDP ports", 2000, 65535, "A range from 2000", "16384-32767"),),
            "Voice and video (RTP) traffic on these UDP ports",
            only_not=not positive,
        ),
    ]
    if roce:
        found += _pair(
            "ip_roce",
            "RoCE ports",
            "ip roce",
            (_nums("ports", "UDP ports", 2000, 65535, "A range from 2000, such as 4791", "4791"),),
            "RDMA over Converged Ethernet traffic on these UDP ports",
        )
    return tuple(found)


CLASS_MAP_MORE: tuple[Setting, ...] = _common_matches(False, CLASS_MAP_PROTOCOLS, True)

# A network-qos class-map matches QoS groups; the switch also lists the ``not`` form.
NQ_MAP_MORE: tuple[Setting, ...] = (
    *_pair(
        "group",
        "QoS groups",
        "qos-group",
        (_nums("groups", "QoS groups", 0, 7, "Numbers 0 to 7, such as 3", "3"),),
        "The QoS groups a classification policy sets",
        only_not=True,
    ),
    # The switch lists it in this class-map only (#171): storage traffic.
    _setting(
        "match_protocol",
        "Protocol",
        "match protocol {protocol}",
        (_protocol_field(("fcoe", "iscsi")),),
        "Match",
        "Fibre Channel over Ethernet or iSCSI traffic",
    ),
)

# ---- class-map type queuing ------------------------------------------------------------

QUEUING_MAP = Scope(
    key="qcmap",
    label="Queuing class-map",
    ident=(name_field("qcmap", "Class-map"),),
    enter=("class-map type queuing match-any {qcmap}",),
    create=True,
    create_label="Make a queuing class-map",
    delete=("no class-map type queuing {qcmap}",),
    delete_warning="A queuing policy-map that uses the class-map is refused by the switch.",
    help="Picks out traffic for a queuing policy-map's class: by CoS, DSCP, QoS group or "
    "another class-map. Not yet tried on a switch.",
    settings=(
        _setting(
            "description",
            "Description",
            "description {text}",
            (Field("text", "Description", "text", maximum=200),),
            "Description",
            "A note on what it is for.",
            no_line="no description",
        ),
        _setting(
            "match_cos",
            "Match CoS",
            "match cos {values}",
            (_nums("values", "CoS values", 0, 7, "Numbers 0 to 7, such as 5", "5"),),
            "Match",
            "Traffic with these 802.1p priority values.",
        ),
        _setting(
            "match_dscp",
            "Match DSCP",
            "match dscp {values}",
            (_nums("values", "DSCP values", 0, 63, "Numbers 0 to 63, such as 46", "46"),),
            "Match",
            "Traffic marked with these DSCP values.",
        ),
        _setting(
            "match_group",
            "Match QoS groups",
            "match qos-group {groups}",
            (_nums("groups", "QoS groups", 0, 7, "Numbers 0 to 7, such as 3", "3"),),
            "Match",
            "The QoS groups a classification policy sets.",
        ),
        _setting(
            "match_class_map",
            "Match another class-map",
            "match class-map {class_map}",
            (name_field("class_map", "Class-map", "A queuing class-map made above"),),
            "Match",
            "Traffic that fits another queuing class-map.",
        ),
    ),
)

# ---- a policy-map class of another kind --------------------------------------------------

_MARK = "Mark the traffic"
_ACTION = "Actions"
_LIMIT = "Limit"

CLASS_KINDS = ("type psp", "__inline__", "__inline__ type psp")

POLICY_CLASS_MORE: tuple[Setting, ...] = (
    _setting(
        "set_discard_class",
        "Set discard class",
        "set discard-class {discard}",
        (_int("discard", "Discard class", 0, 63, "0 to 63"),),
        _MARK,
        "The discard class the traffic is put in.",
    ),
    _setting(
        "set_discard_class_copy",
        "Set discard class from a table",
        "set discard-class discard-class[ table {table}]",
        (
            Field(
                "table",
                "Table-map",
                "name",
                maximum=NAME_MAX,
                optional=True,
                hint="A table-map made below; empty copies the value as it is",
            ),
        ),
        _MARK,
        "The discard class is taken over from the packet's own, through a table-map when "
        "one is named.",
    ),
    _setting(
        "set_ip_tos",
        "Set IP type of service",
        "set ip-tos {tos} {mask}",
        (_int("tos", "Value", 0, 255, "0 to 255"), _int("mask", "Mask", 0, 255, "0 to 255")),
        _MARK,
        "Re-mark the IP type of service bits the mask covers.",
    ),
    _setting(
        "set_mpls_exp",
        "Set MPLS experimental bits",
        "set mpls experimental {where} {exp}",
        (
            Field("where", "Label", "choice", choices=("topmost", "imposition")),
            _int("exp", "Value", 0, 7, "0 to 7"),
        ),
        _MARK,
        "The experimental bits of the top label, or of the labels pushed on.",
    ),
    _switch_flag(
        "set_mpls_exp_cos",
        "Set MPLS experimental bits from CoS",
        "set mpls-exp-topmost cos table exp-cos-map",
        _MARK,
        "The top label's experimental bits are taken from the CoS through the switch's "
        "exp-cos-map table.",
    ),
    _setting(
        "set_mpls_exp_dscp",
        "Set MPLS experimental bits from DSCP",
        "set mpls-exp-topmost dscp[ table {table}]",
        (Field("table", "Table-map", "name", maximum=NAME_MAX, optional=True),),
        _MARK,
        "The top label's experimental bits are taken from the DSCP, through a table-map when "
        "one is named.",
    ),
    _setting(
        "set_mpls_exp_copy",
        "Copy MPLS experimental bits",
        "set mpls-exp-topmost mpls-exp-topmost[ table {table}]",
        (Field("table", "Table-map", "name", maximum=NAME_MAX, optional=True),),
        _MARK,
        "The top label's experimental bits are copied over, through a table-map when one is named.",
    ),
    _setting(
        "set_eth_dest",
        "Set destination MAC address",
        "set eth-dest-mac-addr {mac}",
        (Field("mac", "MAC address", "mac"),),
        _ACTION,
        "Rewrite the destination MAC address of the traffic.",
    ),
    _setting(
        "set_eth_src",
        "Set source MAC address",
        "set eth-src-mac-addr {mac}",
        (Field("mac", "MAC address", "mac"),),
        _ACTION,
        "Rewrite the source MAC address of the traffic.",
    ),
    _setting(
        "set_out_interface",
        "Send out of a port",
        "set out-interface {interface}",
        (Field("interface", "Port", "ethport", hint="A front port"),),
        _ACTION,
        "Send the traffic out of this port instead of where it was going.",
        warning="The traffic of this class no longer goes where its address says.",
    ),
    _setting(
        "set_goto_pmap",
        "Go on in another policy",
        "set goto-pmap {pmap}",
        (Field("pmap", "Policy entry", "int", 0, UINT32),),
        _ACTION,
        "After this class, go on with another entry of the policy.",
    ),
    _switch_flag(
        "set_load_sharing",
        "Share the load per packet",
        "set load-sharing per-packet",
        _ACTION,
        "Spread this class's traffic over the paths packet by packet.",
    ),
    _switch_flag(
        "set_action_decrement_ttl",
        "Decrement the TTL",
        "set action-decrement-ttl",
        _ACTION,
        "The time to live of the traffic goes down by one.",
    ),
    _switch_flag(
        "set_action_drop_pkt",
        "Drop the packets",
        "set action-drop-pkt",
        _ACTION,
        "The traffic of this class is dropped.",
        warning="The traffic of this class is dropped once the policy is applied.",
    ),
    _switch_flag(
        "set_action_strip_vlan",
        "Strip the VLAN tag",
        "set action-strip-vlan",
        _ACTION,
        "The VLAN tag is taken off the traffic.",
    ),
    _switch_flag(
        "set_copy_action",
        "Copy the packets",
        "set copy-action",
        _ACTION,
        "The traffic is also copied.",
    ),
    _switch_flag(
        "set_divert_action",
        "Divert the packets",
        "set divert-action",
        _ACTION,
        "The traffic is diverted.",
    ),
    _switch_flag(
        "set_dlb_disable",
        "Turn off dynamic load balancing",
        "set dlb-disable",
        _ACTION,
        "The traffic of this class is not moved between paths.",
    ),
    _switch_flag(
        "set_forward_normal",
        "Forward as normal",
        "set forward-normal",
        _ACTION,
        "The traffic is forwarded as it would be without the policy.",
    ),
    _setting(
        "police_pps",
        "Limit the rate (packets per second)",
        "police pps {pps}",
        (_long("pps", "Packets per second"),),
        _LIMIT,
        "Traffic over the rate is dropped. To remove it, type the same rate again.",
    ),
    _setting(
        "dpp_set_qos_group",
        "Set QoS group (dynamic packet prioritization)",
        "dpp set-qos-group {group}",
        (_int("group", "QoS group", 0, 7, "0 to 7"),),
        _MARK,
        "The QoS group the dynamic packet prioritization puts the traffic in.",
    ),
)


def _inline_matches() -> tuple[Setting, ...]:
    """The ``match`` lines of an inline class, each with its ``match not`` form."""
    int_ = _int
    mac_pair = (
        Field("mac", "MAC address", "anymac", placeholder="0200.0000.0001"),
        Field("mask", "Mask", "anymac", placeholder="0000.0000.0000"),
    )
    v4_pair = (Field("address", "Address", "ipv4"), Field("mask", "Wildcard mask", "ipv4"))
    v6_pair = (Field("address", "Address", "ipv6"), Field("mask", "Mask", "ipv6"))
    port = (int_("port", "Port", 0, 65535, "0 to 65535"),)
    found: list[Setting] = []
    for key, label, words, fields, explain in (
        ("any", "Any traffic", "any", (), "Every packet"),
        ("eth_src", "Source MAC", "eth-src", mac_pair, "Frames from this MAC address"),
        ("eth_dest", "Destination MAC", "eth-dest", mac_pair, "Frames to this MAC address"),
        (
            "eth_type",
            "EtherType",
            "eth-type",
            (int_("number", "EtherType", 0, 65535, "A number, 2048 for IPv4"),),
            "Frames of this EtherType",
        ),
        (
            "vlan",
            "VLAN",
            "vlan",
            (int_("vlan_id", "VLAN", 1, 4094, "1 to 4094"),),
            "Traffic in this VLAN",
        ),
        (
            "ip_tos",
            "IP type of service",
            "ip-tos",
            (int_("tos", "Value", 0, 255), int_("mask", "Mask", 0, 255)),
            "Traffic whose type of service bits fit",
        ),
        (
            "ip_protocol",
            "IPv4 protocol",
            "ip-protocol",
            (int_("number", "Protocol number", 0, 255, "6 is TCP, 17 UDP"),),
            "IPv4 packets of this protocol",
        ),
        ("ip_src", "IPv4 source", "ip-src-addr", v4_pair, "Packets from these IPv4 addresses"),
        (
            "ip_dst",
            "IPv4 destination",
            "ip-dst-addr",
            v4_pair,
            "Packets to these IPv4 addresses",
        ),
        ("tcp_src", "TCP source port", "tcp-src-port", port, "TCP from this port"),
        ("tcp_dst", "TCP destination port", "tcp-dst-port", port, "TCP to this port"),
        ("udp_src", "UDP source port", "udp-src-port", port, "UDP from this port"),
        ("udp_dst", "UDP destination port", "udp-dst-port", port, "UDP to this port"),
        (
            "input_interface",
            "Input port",
            "input-interface",
            (Field("interface", "Port", "ethport", hint="A front port"),),
            "Traffic that came in on this port",
        ),
        ("ipv6_src", "IPv6 source", "ipv6-src-addr", v6_pair, "Packets from these IPv6 addresses"),
        (
            "ipv6_dst",
            "IPv6 destination",
            "ipv6-dst-addr",
            v6_pair,
            "Packets to these IPv6 addresses",
        ),
        (
            "ipv6_protocol",
            "IPv6 protocol",
            "ipv6-protocol",
            (int_("number", "Protocol number", 9, 15, "9 to 15"),),
            "IPv6 packets of this protocol",
        ),
        (
            "ipv6_flowlabel",
            "IPv6 flow label",
            "ipv6-flowlabel",
            (int_("label", "Flow label", 0, 1048575, "0 to 1048575"),),
            "IPv6 packets with this flow label",
        ),
        (
            "icmpv6_type",
            "ICMPv6 type",
            "icmpv6-type",
            (int_("number", "Type", 0, 255),),
            "ICMPv6 packets of this type",
        ),
        (
            "icmpv6_code",
            "ICMPv6 code",
            "icmpv6-code",
            (int_("number", "Code", 0, 255),),
            "ICMPv6 packets with this code",
        ),
        (
            "ipv4_dscp",
            "IPv4 DSCP",
            "ipv4-dscp",
            (int_("number", "DSCP", 0, 63, "0 to 63"),),
            "IPv4 packets marked with this DSCP value",
        ),
        (
            "ipv6_dscp",
            "IPv6 DSCP",
            "ipv6-dscp",
            (int_("number", "DSCP", 0, 63, "0 to 63"),),
            "IPv6 packets marked with this DSCP value",
        ),
    ):
        found.extend(_pair(key, label, words, fields, explain, "Match"))
    found.extend(_common_matches(True, POLICY_PROTOCOLS, False))
    found.extend(
        _pair(
            "group",
            "QoS groups",
            "qos-group",
            (_nums("groups", "QoS groups", 0, 7, "Numbers 0 to 7, such as 3", "3"),),
            "The QoS groups a classification policy sets",
        )
    )
    found.append(
        _setting(
            "match_acl",
            "Match an ACL",
            "match access-group name {acl}",
            (
                Field(
                    "acl",
                    "ACL",
                    "name",
                    maximum=64,
                    hint="An IPv4 or MAC ACL made on the ACLs page",
                ),
            ),
            "Match",
            "Traffic the ACL permits.",
        )
    )
    return tuple(found)


INLINE_MATCHES = _inline_matches()

OTHER_CLASS = Scope(
    key="pclass_other",
    label="Class of another kind in a policy-map",
    ident=(
        name_field("policy", "Policy-map", "A classification policy-map made above"),
        Field(
            "kind",
            "Kind of class",
            "choice",
            choices=CLASS_KINDS,
            hint="type psp: a class-map of that type; __inline__: a class written in the "
            "policy-map itself",
        ),
        name_field("oclass", "Class name"),
    ),
    enter=("policy-map type qos {policy}", "class {kind} {oclass}"),
    create=True,
    create_label="Add a class of another kind to a policy-map",
    delete=("policy-map type qos {policy}", "no class {kind} {oclass}"),
    delete_warning="The class and what it does are removed from the policy-map.",
    help="The switch also lists classes of type psp and inline classes in a classification "
    "policy-map, with their own match and set lines. Not yet tried on a switch.",
    settings=(*INLINE_MATCHES, *POLICY_CLASS_MORE),
)

# ---- queuing and network-qos class lines ------------------------------------------------

_Q = "Queue"
_ECN = "ECN and congestion control"
_THRESHOLD = "Drop thresholds"


def _threshold_pair() -> tuple[Field, ...]:
    return (
        _long("min", "Minimum threshold"),
        Field(
            "min_unit",
            "Minimum unit",
            "choice",
            choices=(*BYTE_UNITS, "packets"),
            optional=True,
            hint="Leave empty for the switch's own unit",
        ),
        _long("max", "Maximum threshold"),
        Field(
            "max_unit",
            "Maximum unit",
            "choice",
            choices=(*BYTE_UNITS, "packets"),
            optional=True,
            hint="Leave empty for the switch's own unit",
        ),
    )


def _red(key: str, label: str, word: str, explain: str) -> Setting:
    line = (
        f"{word} minimum-threshold {{min}}[ {{min_unit}}] maximum-threshold {{max}}"
        "[ {max_unit}][ drop-probability {probability}][ weight {weight}][ {cap_average}]"
    )
    return Setting(
        key,
        label,
        line,
        (
            *_threshold_pair(),
            _int("probability", "Drop probability (%)", 1, 100, "1 to 100", optional=True),
            _int("weight", "Weight", 0, 15, "Averaging weight", optional=True),
            Field("cap_average", "Cap the average", "flag", choices=("cap-average",)),
        ),
        help=explain,
        group=_THRESHOLD,
    )


QUEUING_CLASS_MORE: tuple[Setting, ...] = (
    _setting(
        "afd",
        "AFD queue-desired",
        "afd queue-desired {size} {unit}[ {ecn}]",
        (
            _long("size", "Queue depth"),
            Field("unit", "Unit", "choice", choices=BYTE_UNITS),
            Field("ecn", "Mark with ECN", "flag", choices=("ecn",)),
        ),
        _Q,
        "The queue depth approximate fair drop (AFD) aims for.",
    ),
    _setting(
        "bandwidth_percent",
        "Bandwidth share (percent of the link)",
        "bandwidth percent {percent}",
        (_int("percent", "Percent", 0, 100, "0 to 100"),),
        _Q,
        "A share of the whole link, not of what the priority queue leaves.",
    ),
    _setting(
        "bandwidth_rate",
        "Bandwidth (rate)",
        "bandwidth {rate}[ {unit}]",
        (
            _long("rate", "Rate"),
            Field(
                "unit",
                "Unit",
                "choice",
                choices=("bps", "kbps", "mbps", "gbps"),
                optional=True,
                hint="Leave empty for the switch's own unit",
            ),
        ),
        _Q,
        "A fixed rate for the queue. To remove it, type the same values again.",
    ),
    _switch_flag(
        "burst_detect_enable",
        "Burst detection",
        "burst-detect enable",
        _Q,
        "The switch watches this queue for bursts.",
    ),
    _setting(
        "burst_detect_threshold",
        "Burst detection thresholds",
        "burst-detect rise-threshold {rise} bytes fall-threshold {fall} bytes",
        (_long("rise", "Rise threshold (bytes)"), _long("fall", "Fall threshold (bytes)")),
        _Q,
        "A burst starts when the queue rises past the first size and ends when it falls "
        "below the second. To remove it, type the same sizes again.",
    ),
    _setting(
        "ecn_threshold",
        "DCTCP ECN threshold",
        "congestion-control dctcp ecn-threshold {bytes} bytes",
        (_int("bytes", "Bytes", 1, 500000, "1 to 500000"),),
        _ECN,
        "Packets are marked with ECN above this queue depth (data center TCP).",
    ),
    _switch_flag(
        "congestion_ecn",
        "Congestion control: ECN",
        "congestion-control ecn",
        _ECN,
        "Mark packets instead of dropping them when the queue fills.",
    ),
    _switch_flag(
        "congestion_random_detect_ecn",
        "Congestion control: random detect with ECN",
        "congestion-control random-detect ecn",
        _ECN,
        "Weighted random early detection that marks packets with ECN.",
    ),
    _switch_flag(
        "congestion_tail_drop",
        "Congestion control: tail drop",
        "congestion-control tail-drop",
        _ECN,
        "Drop the packets that do not fit in the queue.",
    ),
    _setting(
        "congestion_tail_drop_threshold",
        "Congestion control: tail drop thresholds",
        "congestion-control tail-drop threshold {profile}",
        (Field("profile", "Profile", "choice", choices=("mesh-optimized", "burst-optimized")),),
        _ECN,
        "Tail drop with the thresholds tuned for mesh or burst traffic.",
    ),
    _setting(
        "congestion_random_detect_threshold",
        "Congestion control: random detect thresholds",
        "congestion-control random-detect threshold {profile}[ {ecn}]",
        (
            Field("profile", "Profile", "choice", choices=("mesh-optimized", "burst-optimized")),
            Field("ecn", "Mark with ECN", "flag", choices=("ecn",)),
        ),
        _ECN,
        "Random early detection with the thresholds tuned for mesh or burst traffic.",
    ),
    _setting(
        "congestion_random_detect",
        "Congestion control: random detect thresholds (own sizes)",
        "congestion-control random-detect minimum-threshold {min}[ {min_unit}] "
        "maximum-threshold {max}[ {max_unit}] drop-probability {probability}[ {ecn}]",
        (
            *_threshold_pair(),
            _int("probability", "Drop probability (%)", 1, 100, "1 to 100"),
            Field("ecn", "Mark with ECN", "flag", choices=("ecn",)),
        ),
        _ECN,
        "Random early detection between two queue depths, with the share of packets dropped "
        "at the top.",
    ),
    _setting(
        "logging_drop_threshold",
        "Log drops",
        "logging drop threshold {bytes}[ level {level}]",
        (
            _long("bytes", "Dropped bytes"),
            _int("level", "Log level", 1, 7, "1 to 7", optional=True),
        ),
        _Q,
        "A log line is written when the queue drops this many bytes.",
    ),
    _setting(
        "queue_limit_cos",
        "Queue limit for a CoS",
        "queue-limit cos {cos} {size}[ {unit}]",
        (
            _int("cos", "CoS", 0, 7, "0 to 7"),
            _long("size", "Size"),
            Field(
                "unit",
                "Unit",
                "choice",
                choices=("us", "ms", *BYTE_UNITS),
                optional=True,
                hint="Leave empty for the switch's own unit",
            ),
        ),
        _Q,
        "How much of this queue traffic of one CoS may take. To remove it, type the same "
        "values again.",
    ),
    _setting(
        "queue_limit_cos_percent",
        "Queue limit for a CoS (percent)",
        "queue-limit cos {cos} percent {percent}",
        (_int("cos", "CoS", 0, 7, "0 to 7"), _int("percent", "Percent", 1, 100, "1 to 100")),
        _Q,
        "The share of this queue traffic of one CoS may take.",
    ),
    _setting(
        "queue_limit_dynamic",
        "Queue limit (dynamic)",
        "queue-limit dynamic {alpha}",
        (_int("alpha", "Alpha", 0, 10, "0 to 10: how much of the free buffer the queue may use"),),
        _Q,
        "The queue's limit follows the free buffer.",
    ),
    _setting(
        "queue_limit_percent",
        "Queue limit (percent)",
        "queue-limit percent {percent}",
        (_int("percent", "Percent", 1, 100, "1 to 100"),),
        _Q,
        "The share of the buffer the queue may hold.",
    ),
    _switch_flag(
        "random_detect_ecn",
        "Random detect: ECN",
        "random-detect ecn",
        _THRESHOLD,
        "Weighted random early detection marks packets with ECN.",
    ),
    _red(
        "random_detect_minimum",
        "Random detect thresholds",
        "random-detect",
        "Weighted random early detection between two queue depths.",
    ),
    Setting(
        "random_detect_non_ecn",
        "Random detect thresholds (packets without ECN)",
        "random-detect non-ecn minimum-threshold {min}[ {min_unit}] maximum-threshold {max}"
        "[ {max_unit}] drop-probability {probability}",
        (*_threshold_pair(), _int("probability", "Drop probability (%)", 1, 100)),
        help="The thresholds that apply to packets that do not support ECN.",
        group=_THRESHOLD,
    ),
    _setting(
        "random_detect_threshold",
        "Random detect: threshold profile",
        "random-detect threshold {profile}[ {ecn}]",
        (
            Field("profile", "Profile", "choice", choices=("mesh-optimized", "burst-optimized")),
            Field("ecn", "Mark with ECN", "flag", choices=("ecn",)),
        ),
        _THRESHOLD,
        "Random early detection with the thresholds tuned for mesh or burst traffic.",
    ),
    _setting(
        "random_detect_cos",
        "Random detect for a CoS",
        "random-detect cos {cos} minimum-threshold {min} {min_unit} maximum-threshold {max} "
        "{max_unit}",
        (
            Field(
                "cos",
                "CoS",
                "numlist",
                0,
                7,
                hint="Numbers 0 to 7, such as 2 or 4-5",
                placeholder="2",
            ),
            _long("min", "Minimum threshold"),
            Field(
                "min_unit", "Minimum unit", "choice", choices=("us", "ms", *BYTE_UNITS, "packets")
            ),
            _long("max", "Maximum threshold"),
            Field(
                "max_unit", "Maximum unit", "choice", choices=("us", "ms", *BYTE_UNITS, "packets")
            ),
        ),
        _THRESHOLD,
        "Early detection thresholds for traffic of these CoS values.",
    ),
    _setting(
        "random_detect_cos_percent",
        "Random detect for a CoS (maximum in percent)",
        "random-detect cos {cos} minimum-threshold {min} {min_unit} maximum-threshold percent "
        "{percent}",
        (
            Field("cos", "CoS", "numlist", 0, 7, hint="Numbers 0 to 7, such as 2", placeholder="2"),
            _long("min", "Minimum threshold"),
            Field(
                "min_unit", "Minimum unit", "choice", choices=("us", "ms", *BYTE_UNITS, "packets")
            ),
            _int("percent", "Maximum (percent)", 1, 100, "1 to 100"),
        ),
        _THRESHOLD,
        "Early detection for these CoS values, with the top as a share of the queue.",
    ),
    _setting(
        "random_detect_cos_based",
        "Random detect, CoS-based aggregate",
        "random-detect cos-based aggregate minimum-threshold {min} {min_unit} maximum-threshold "
        "{max} {max_unit}",
        (
            _long("min", "Minimum threshold"),
            Field(
                "min_unit", "Minimum unit", "choice", choices=("us", "ms", *BYTE_UNITS, "packets")
            ),
            _long("max", "Maximum threshold"),
            Field(
                "max_unit", "Maximum unit", "choice", choices=("us", "ms", *BYTE_UNITS, "packets")
            ),
        ),
        _THRESHOLD,
        "Early detection thresholds for the queue as a whole when it is split by CoS.",
    ),
    _setting(
        "random_detect_cos_based_percent",
        "Random detect, CoS-based aggregate (maximum in percent)",
        "random-detect cos-based aggregate minimum-threshold {min} {min_unit} maximum-threshold "
        "percent {percent}",
        (
            _long("min", "Minimum threshold"),
            Field(
                "min_unit", "Minimum unit", "choice", choices=("us", "ms", *BYTE_UNITS, "packets")
            ),
            _int("percent", "Maximum (percent)", 1, 100, "1 to 100"),
        ),
        _THRESHOLD,
        "Early detection for the queue as a whole, with the top as a share of the queue.",
    ),
    _setting(
        "shape_kbps",
        "Shape the rate (kbps)",
        "shape kbps {rate}[ min {minimum}]",
        (_long("rate", "Maximum (kbps)"), _long("minimum", "Minimum (kbps)", optional=True)),
        _Q,
        "The queue is held to this rate. To remove it, type the same values again.",
    ),
    _setting(
        "shape_pps",
        "Shape the rate (packets per second)",
        "shape pps {rate}[ min {minimum}]",
        (_long("rate", "Maximum (pps)"), _long("minimum", "Minimum (pps)", optional=True)),
        _Q,
        "The queue is held to this packet rate. To remove it, type the same values again.",
    ),
)

NETWORK_QOS_CLASS_MORE: tuple[Setting, ...] = (
    _setting(
        "pause_buffer",
        "Pause buffer",
        "pause buffer-size {size} pause-threshold {pause} resume-threshold {resume}"
        "[ pfc-cos {cos}][ {receive}]",
        (
            _long("size", "Buffer size (bytes)"),
            _long("pause", "Pause threshold (bytes)"),
            _long("resume", "Resume threshold (bytes)"),
            _int("cos", "CoS", 0, 7, "0 to 7", optional=True),
            Field("receive", "Honour received pause", "flag", choices=("receive",)),
        ),
        "Class",
        "The buffer a pause class keeps and when it asks its sender to stop and go on. "
        "Receive goes with a CoS.",
        warning="Pause changes how the switch treats this traffic once the policy is applied "
        "to the system.",
    ),
    _switch_flag(
        "pause_no_drop",
        "Pause without drops",
        "pause no-drop",
        "Class",
        "The class stops its sender with a pause frame instead of dropping.",
        warning="Pause changes how the switch treats this traffic once the policy is applied "
        "to the system.",
    ),
    _setting(
        "pause_priority_group",
        "Pause priority group",
        "pause priority-group {group}",
        (_int("group", "Priority group", 0, 5, "0 to 5"),),
        "Class",
        "The priority group the pause class belongs to.",
    ),
    _switch_flag(
        "pause_receive",
        "Honour received pause",
        "pause receive",
        "Class",
        "The class stops sending when it receives a pause frame.",
    ),
)

# ---- table-maps -----------------------------------------------------------------------------

TABLE_MAP = Scope(
    key="table_map",
    label="Table-map (map one marking to another)",
    ident=(name_field("table", "Table-map"),),
    enter=("table-map {table}",),
    create=True,
    create_label="Make a table-map",
    delete=("no table-map {table}",),
    delete_warning="A policy-map that names the table-map is refused by the switch.",
    help="Turns one value (a DSCP, CoS or discard class) into another for a policy-map's "
    "set lines. Not yet tried on a switch.",
    settings=(
        _setting(
            "description",
            "Description",
            "description {text}",
            (Field("text", "Description", "text", maximum=200),),
            "Description",
            "A note on what it is for.",
            no_line="no description",
        ),
        _setting(
            "map_from",
            "Map values",
            "from {source} to {target}",
            (
                _nums("source", "From", 0, 63, "Numbers 0 to 63, such as 8,10-12", "8"),
                _int("target", "To", 0, 63, "0 to 63"),
            ),
            "Map",
            "Values on the left become the value on the right. To remove it, type the same "
            "values again.",
        ),
        _setting(
            "map_default",
            "Default value",
            "default {value}",
            (_int("value", "Value", 0, 63, "0 to 63"),),
            "Map",
            "The value for everything not mapped above.",
        ),
        _switch_flag(
            "map_default_copy",
            "Default: copy the value",
            "default copy",
            "Map",
            "Everything not mapped above keeps its value.",
        ),
        _switch_flag(
            "map_default_ignore",
            "Default: ignore",
            "default ignore",
            "Map",
            "Everything not mapped above is left unchanged.",
        ),
    ),
)

# ---- reading what the QoS page does not read -------------------------------------------------

_HEADERS = {
    "qcmap": re.compile(r"class-map type queuing(?: match-any)? (\S+)"),
    "table_map": re.compile(r"table-map (\S+)"),
}


def extra_places(config: str | None) -> list[Instance]:
    """The queuing class-maps and table-maps of ``show running-config`` as places."""
    if not config:
        return []
    found: list[Instance] = []
    for raw in config.splitlines():
        if raw[:1].isspace():
            continue
        line = raw.strip()
        for scope, pattern in _HEADERS.items():
            if match := pattern.fullmatch(line):
                name = match.group(1)
                key = "qcmap" if scope == "qcmap" else "table"
                title = f"{'Queuing class-map' if scope == 'qcmap' else 'Table-map'} {name}"
                found.append(Instance(scope, {key: name}, title))
    return found
