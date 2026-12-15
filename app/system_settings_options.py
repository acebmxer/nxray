"""Options of Switch-wide commands that the Switch-wide settings page sent without them (#175):
ECMP load sharing for tunnels, the TCAM region options, the buffer profile lines, the QoS
profile and onboard logging of one module, the default mode of a port, a reserved VLAN, a MACsec
key chain, a static MAC address with its options and the sFlow collector's source address.

The lines come from the switch's own ``show cli list recurse`` in configuration mode (cisco-25gb,
N9K-C92160YC-X, NX-OS 9.3(16)). None of them was typed on a switch: it is in production. Each goes
through the usual confirm page, and a line the switch refuses is shown with the switch's own
reason.
"""

from __future__ import annotations

from app.protocols import Field, Scope, Setting
from app.protocols import choice_field as _pick
from app.protocols import number_field as _num

_MODULE = Field("module", "Module", "int", 1, 32, optional=True, hint="Empty: every module")
_NAME = Field("region", "TCAM region", "name", hint="Such as ing-racl; see the Features page")

ROUTING = "Routing"
HARDWARE = "Hardware"
BUFFER = "Buffers"
PORTS = "Defaults for ports"
LOGGING = "Logging"
MAC = "MAC addresses"
SFLOW = "sFlow"
SLA = "IP SLA"


def _flag(name: str, word: str, label: str = "") -> Field:
    return Field(name, label or word, "flag", choices=(word,))


def _check_region(values: dict[str, str]) -> None:
    if values.get("double_wide") and values.get("per_port_stats"):
        raise ValueError("a region is double-wide or counts per port, not both")


def _check_mac(values: dict[str, str]) -> None:
    if bool(values.get("port")) == bool(values.get("drop")):
        raise ValueError("give a port, or tick drop, not both and not neither")
    if values.get("auto_learn") and values.get("port") and values.get("drop"):
        raise ValueError("give a port, or tick drop, not both")


def _check_inner(values: dict[str, str]) -> None:
    if (values.get("inner") or values.get("infra")) and values["kind"] != "port source-destination":
        raise ValueError("the inner header and infrastructure mode go with the ports")


SETTINGS: tuple[Setting, ...] = (
    Setting(
        "load_sharing_hash",
        "ECMP load sharing: what the hash covers",
        "ip load-sharing address source-destination {kind}[ {inner}][ {infra}]"
        "[ {concatenation}][ rotate {rotate}][ universal-id {universal}]",
        (
            _pick(
                "kind",
                "Hash on",
                ("port source-destination", "gre", "gre-outer", "gtpu", "ipv6-flowlabel"),
                "port source-destination: the addresses and the ports",
            ),
            _pick(
                "inner",
                "Inner header",
                ("inner all", "inner greheader", "inner greheader symmetric"),
                "Only with the ports: which inner header is hashed",
                optional=True,
            ),
            _flag("infra", "infra-mode", "Infrastructure mode"),
            _flag("concatenation", "concatenation", "Join the hash fields"),
            _num("rotate", "Rotate", 1, 63, "Hash rotation", optional=True),
            _num("universal", "Universal ID", 1, 4294967295, optional=True),
        ),
        no_line="no ip load-sharing address source-destination {kind}",
        check=_check_inner,
        group=ROUTING,
        warning="Changing how traffic is spread over equal-cost paths can move flows to other "
        "paths.",
        help="The same command as ECMP load sharing, with the tunnel and header options. "
        "Inner and infrastructure mode go with the ports.",
    ),
    Setting(
        "tcam_region_options",
        "TCAM region: size and options",
        "hardware access-list tcam region {region} {size}[ {double_wide}][ {per_port_stats}]",
        (
            _NAME,
            Field("size", "Size", "int", 0, 100000, hint="Entries; tcp-nat takes 2 to 100"),
            _flag("double_wide", "double-wide", "Double-wide entries"),
            _flag("per_port_stats", "per-port-stats", "Count per port"),
        ),
        no_line="no hardware access-list tcam region {region} {size}",
        check=_check_region,
        group=HARDWARE,
        warning="The switch must be restarted before a TCAM change takes effect, and the "
        "regions share a fixed space: taking space for one takes it from another.",
        help="How many entries a TCAM region has. Remove needs the same size.",
    ),
    Setting(
        "tcam_region_udf",
        "TCAM region: user-defined field",
        "hardware access-list tcam region {region} qualify {kind} {udf}",
        (
            _NAME,
            _pick("kind", "Field of", ("udf", "v6udf"), "udf: IPv4; v6udf: IPv6"),
            Field("udf", "User-defined field", "name"),
        ),
        group=HARDWARE,
        warning="The switch must be restarted before a TCAM change takes effect.",
        help="Makes the region match on a user-defined field.",
    ),
    Setting(
        "tcam_label",
        "TCAM labels",
        "hardware access-list tcam label {label}",
        (
            _pick(
                "label",
                "Label setting",
                ("ing-racl 9", "ing-ifacl 6", "egr-l2-qos 6", "ing-qos optimize"),
                "How many labels a region may use, or optimise the QoS ones",
            ),
        ),
        group=HARDWARE,
        warning="The switch must be restarted before a TCAM change takes effect.",
        help="Label limits of the TCAM. Remove sends the same line with no.",
    ),
    Setting(
        "buffer_monitor",
        "Buffer monitoring: sampling and threshold",
        "hardware profile buffer monitor {kind}[ sampling {sampling}][ threshold {threshold}]",
        (
            _pick("kind", "Traffic", ("unicast", "multicast")),
            _num("sampling", "Sampling interval", 10, 20000000, "Microseconds", optional=True),
            _num("threshold", "Threshold", 384, 6144, "Bytes", optional=True),
        ),
        no_line="no hardware profile buffer monitor {kind}",
        group=BUFFER,
        help="Watches the buffer of unicast or multicast traffic.",
    ),
    Setting(
        "buffer_qosgroup",
        "Buffer threshold of a QoS group",
        "hardware profile buffer qosgroup {group} threshold {percent}",
        (_num("group", "QoS group", 0, 4), _num("percent", "Threshold (percent)", 0, 100)),
        no_line="no hardware profile buffer qosgroup {group} threshold {percent}",
        group=BUFFER,
        help="The buffer share of a QoS group that raises a warning.",
    ),
    Setting(
        "buffer_span_threshold",
        "Buffer threshold for monitor sessions",
        "hardware profile buffer span-threshold {percent}",
        (_num("percent", "Percent", 2, 100),),
        no_line="no hardware profile buffer span-threshold",
        group=BUFFER,
    ),
    Setting(
        "buffer_stuck",
        "Buffer stuck: restart behaviour",
        "hardware profile buffer stuck reset-reload {mode}",
        (_pick("mode", "How eager", ("lenient", "aggressive")),),
        no_line="no hardware profile buffer stuck reset-reload",
        group=BUFFER,
        warning="The switch restarts itself when a buffer is found stuck.",
    ),
    Setting(
        "buffer_syslog_interval",
        "Buffer statistics in the log: how often",
        "hardware profile buffer info syslog-interval timer {seconds}",
        (_num("seconds", "Seconds", 0, None),),
        no_line="no hardware profile buffer info syslog-interval timer",
        group=BUFFER,
    ),
    Setting(
        "buffer_poll_module",
        "Buffer statistics polling: one module",
        "hardware profile buffer info poll-interval module {module} timer {milliseconds}",
        (_num("module", "Module", 1, 32), _num("milliseconds", "Milliseconds", 500, 60000)),
        no_line="no hardware profile buffer info poll-interval module {module}",
        group=BUFFER,
    ),
    Setting(
        "buffer_threshold_module",
        "Buffer port threshold: one module",
        "hardware profile buffer info port-threshold module {module} threshold {percent}",
        (_num("module", "Module", 1, 32), _num("percent", "Percent", 1, 95)),
        no_line="no hardware profile buffer info port-threshold module {module}",
        group=BUFFER,
    ),
    Setting(
        "afd_module",
        "Approximate fair drop profile: one module",
        "hardware qos afd profile {profile}[ module {module}]",
        (_pick("profile", "Profile", ("mesh", "burst", "ultra-burst")), _MODULE),
        no_line="no hardware qos afd profile[ module {module}]",
        group=HARDWARE,
        help="The same setting as the AFD profile, for one module.",
    ),
    Setting(
        "onboard_logging_module",
        "Onboard failure logging: one module",
        "hw-module logging onboard module {module} {kind}",
        (
            _num("module", "Module", 1, 32),
            _pick(
                "kind",
                "Kind",
                (
                    "counter-stats",
                    "cpuhog",
                    "environmental-history",
                    "error-stats",
                    "interrupt-stats",
                    "obfl-logs",
                ),
            ),
        ),
        group=LOGGING,
        help="Which onboard failure logs one module keeps. Remove turns the one picked off.",
    ),
    Setting(
        "default_switchport_fabricpath",
        "Ports are FabricPath ports by default",
        "system default switchport fabricpath",
        group=PORTS,
        warning="Every port without its own mode line changes mode, which can cut traffic.",
    ),
    Setting(
        "vlan_reserve",
        "Reserve a VLAN",
        "system vlan {vlan} reserve",
        (Field("vlan", "VLAN", "int", 2, 3968, hint="2 to 3968"),),
        group=PORTS,
        warning="The switch must be restarted before the reservation takes effect.",
        help="Keeps the VLAN number for the switch's own use.",
    ),
    Setting(
        "key_chain_macsec",
        "Make a MACsec key chain",
        "key chain {name} macsec",
        (Field("name", "Key chain", "name"),),
        no_line="no key chain {name}",
        group="Key chains",
        help="A key chain for MACsec. Its keys are made on the Key chains page.",
    ),
    Setting(
        "mac_static_vlan",
        "Static MAC address (VLAN), with auto-learn",
        "mac address-table static {mac} vlan {vlan}[ interface {port}][ {drop}][ {auto_learn}]",
        (
            Field("mac", "MAC address", "mac", hint="Written 0200.0000.0001"),
            Field("vlan", "VLAN", "int", 1, 4094),
            Field("port", "Port", "ifname", optional=True, hint="Empty: drop the traffic"),
            _flag("drop", "drop", "Drop traffic to it"),
            _flag("auto_learn", "auto-learn", "Let the switch move it"),
        ),
        no_line="no mac address-table static {mac} vlan {vlan}",
        check=_check_mac,
        group=MAC,
        help="A static MAC address on a port or dropped. Auto-learn lets the switch move it "
        "when the address shows up elsewhere.",
    ),
    Setting(
        "mac_static_vni",
        "Static MAC address (VXLAN), with a peer",
        "mac address-table static {mac} vni {vni} interface {port} peer-ip {peer}",
        (
            Field("mac", "MAC address", "mac", hint="Written 0200.0000.0001"),
            Field("vni", "VNI", "int", 1, 16777215),
            Field("port", "Port", "ifname", hint="nve1"),
            Field("peer", "Peer address", "ipv4"),
        ),
        no_line="no mac address-table static {mac} vni {vni}",
        group=MAC,
    ),
    *(
        Setting(
            f"{word}_source_vrf",
            f"{label} source interface, in a VRF",
            f"ip {word} source-interface {{interface}} vrf {{vrf}}",
            (
                Field("interface", "Interface", "ifname", hint="Its address is the one used"),
                Field("vrf", "VRF", "usevrf", hint="The VRF the interface is in"),
            ),
            no_line=f"no ip {word} source-interface {{interface}} vrf {{vrf}}",
            group="Client settings",
            help=f"The interface whose address the switch's {what} come from, in a VRF. Remove "
            "needs the same interface and VRF.",
        )
        for word, label, what in (
            ("dns", "DNS", "name lookups"),
            ("http", "HTTP", "web requests"),
        )
    ),
    *(
        Setting(
            f"ip{'v6' if v6 else ''}_route_options",
            f"{'IPv6' if v6 else 'IPv4'} static route with a tag, name, distance or track",
            f"ip{'v6' if v6 else ''} route {{prefix}} {{next_hop}}[ vrf {{vrf}}][ track {{track}}]"
            "[ name {name}][ tag {tag}][ {distance}]",
            (
                Field("prefix", "Network", "prefix6" if v6 else "prefix4"),
                Field("next_hop", "Next hop", "ipv6" if v6 else "ipv4"),
                Field("vrf", "VRF", "usevrf", hint="The VRF the route is in"),
                Field("track", "Track object", "int", 1, 512, optional=True),
                Field("name", "Name", "name", maximum=64, optional=True),
                Field("tag", "Tag", "int", 0, 4294967295, optional=True),
                Field(
                    "distance",
                    "Distance",
                    "int",
                    1,
                    255,
                    optional=True,
                    hint="Lower is preferred; empty: 1",
                ),
            ),
            no_line=f"no ip{'v6' if v6 else ''} route {{prefix}} {{next_hop}}[ vrf {{vrf}}]",
            group=ROUTING,
            help="A static route with the options the Routing page does not offer. Remove needs "
            "the network, the next hop and the VRF.",
        )
        for v6 in (False, True)
    ),
    Setting(
        "vdc_id",
        "Virtual device context with a number",
        "vdc {name} id {number}",
        (Field("name", "Name", "name"), Field("number", "Number", "int", 1, 16)),
        no_line="no vdc {name}",
        group=HARDWARE,
        warning="A Nexus 9000 has only its default VDC, and the switch refuses another.",
    ),
    Setting(
        "vdc_suspend",
        "Suspend a virtual device context",
        "vdc {name} suspend",
        (Field("name", "Name", "name"),),
        group=HARDWARE,
        warning="Everything in the VDC stops until it is resumed.",
        help="Remove resumes it.",
    ),
    Setting(
        "sflow_collector_source",
        "sFlow collector with a source address",
        "sflow collector-ip {collector} vrf {vrf} source {source}",
        (
            Field("collector", "Collector", "ipv4", hint="Where the samples go"),
            Field("vrf", "VRF", "usevrf", hint="The VRF the collector is reached in"),
            Field("source", "Source address", "ipv4", hint="The address the samples come from"),
        ),
        no_line="no sflow collector-ip {collector} vrf {vrf}",
        group=SFLOW,
        help="The same collector, with the address the switch sends the samples from.",
    ),
)

_SLA_NUMBERS = Field(
    "operations", "Entries", "numlist", 1, 2147483647, hint="Numbers and ranges: 1-3,7"
)

SETTINGS += (
    Setting(
        "sla_logging_traps",
        "IP SLA: send traps for its log messages",
        "ip sla logging traps",
        group=SLA,
        help="Send an SNMP trap when IP SLA logs a message.",
    ),
    Setting(
        "sla_responder_tcp",
        "IP SLA responder: TCP connect",
        "ip sla responder tcp-connect[ ipaddress {address}] port {port}",
        (
            Field("address", "Address", "ipv4", optional=True, hint="Empty: any address"),
            Field("port", "Port", "int", 1, 65535),
        ),
        no_line="no ip sla responder tcp-connect[ ipaddress {address}] port {port}",
        group=SLA,
        help="Answer IP SLA TCP connect measurements from other switches.",
    ),
    Setting(
        "sla_responder_udp",
        "IP SLA responder: UDP echo",
        "ip sla responder udp-echo[ ipaddress {address}] port {port}",
        (
            Field("address", "Address", "ipv4", optional=True, hint="Empty: any address"),
            Field("port", "Port", "int", 1, 65535),
        ),
        no_line="no ip sla responder udp-echo[ ipaddress {address}] port {port}",
        group=SLA,
        help="Answer IP SLA UDP echo measurements from other switches.",
    ),
    Setting(
        "sla_group_schedule",
        "IP SLA: schedule a group of entries",
        "ip sla group schedule {group} {operations} schedule-period {period}"
        "[ ageout {ageout}][ frequency {frequency}][ life {life}][ start-time {start}]",
        (
            Field("group", "Group", "int", 1, 2147483647),
            _SLA_NUMBERS,
            Field("period", "Start them over (seconds)", "int", 1, 604800),
            Field("ageout", "Kept after it stops (seconds)", "int", 0, 2073600, optional=True),
            Field("frequency", "Repeat every (seconds)", "int", 1, 604800, optional=True),
            Field("life", "Runs for", "slalife", optional=True, hint="Seconds, or forever"),
            Field("start", "Start", "slastart", optional=True, hint="now, pending, 14:30 Nov 12"),
        ),
        no_line="no ip sla group schedule {group}",
        group=SLA,
        help="Start several entries one after the other over the period, instead of all at once.",
    ),
    Setting(
        "sla_group_add",
        "IP SLA: add entries to a group schedule",
        "ip sla group schedule {group} add {operations}",
        (Field("group", "Group", "int", 1, 2147483647), _SLA_NUMBERS),
        no_line="ip sla group schedule {group} delete {operations}",
        group=SLA,
        help="Remove takes the entries out of the group again.",
    ),
)

# A slot's ports can be made Ethernet or Fibre Channel ports on the models with unified ports
# (``slot 1`` then ``port 1-8 type fc``). Nothing lists the slots, so this is a form that makes
# the line, as the other "make" forms of the switch-wide page do.
SLOT_PORT_TYPE = Scope(
    key="slot_port_type",
    label="Type of a slot's ports",
    ident=(
        Field("slot", "Slot", "int", 1, 32),
        Field("ports", "Ports", "numlist", 1, 96, hint="Numbers and ranges: 1-8,10"),
        Field("type", "Type", "choice", choices=("ethernet", "fc")),
    ),
    enter=("slot {slot}", "port {ports} type {type}"),
    create=True,
    create_label="Change the type of a slot's ports",
    delete=("slot {slot}", "no port {ports} type {type}"),
    delete_warning="The switch must be restarted before the ports change type.",
    help="Only the models with unified ports take it: a port is made an Ethernet or a Fibre "
    "Channel port. The switch refuses it on a model that has none, and says so.",
)
SCOPES = (SLOT_PORT_TYPE,)
