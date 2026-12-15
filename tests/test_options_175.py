"""Issue #175: every option the issue lists for a command the pages already send is sent by a page
now, or is named here with the reason it is not.

``ISSUE_CONFIG`` holds the issue's lines for configuration mode, ``ISSUE_EXEC`` those for exec
mode, as the issue writes them: the command's fixed words, and the options it names. A command in
configuration mode counts as sent when a line a page can build holds the command's words and,
after them, the option; a command in exec mode when a form of the Commands page does (the show
commands are there whole).

The command list was read on the switch (cisco-25gb, NX-OS 9.3(16)); nothing here was tried
there."""

from __future__ import annotations

import gzip

import pytest

import tests.test_routing_features as routing
from app.show_commands import DATA_FILES

ISSUE_CONFIG = {
    "aaa authentication login": (
        "ascii-authentication",
        "chap",
        "invalid-username-log",
        "mschap",
        "mschapv2",
    ),
    "action": (
        "force",
        "forceshut",
        "intdata1",
        "intdata2",
        "overbudgetshut",
        "purge-time",
        "reset-reason",
        "test",
    ),
    "address": ("port-number",),
    "advertise-map": (
        "exist-map",
        "non-exist-map",
    ),
    "area": (
        "ipsec",
        "sha1",
        "sham-link",
        "spi",
        "supress-fa",
    ),
    "authentication md5 key-string": ("compatibility",),
    "bandwidth": ("bps",),
    "bfd authentication": ("hex-key",),
    "channel-group": ("force",),
    "class": (
        "insert-before",
        "psp",
    ),
    "class type queuing": ("insert-before",),
    "client": (
        "management",
        "server-key",
    ),
    "collect counter bytes": ("long",),
    "color": (
        "bit-position",
        "endpoint",
    ),
    "delay up": ("milliseconds",),
    "destination-profile": ("linecard-hardware",),
    "domain-id": ("secondary",),
    "eigrp": (
        "event-history",
        "ha",
    ),
    "entry-op": ("ent_gt",),
    "entry-val": ("exit-comb",),
    "errdisable recovery cause": (
        "dcbx-no-ack",
        "pause-rate-limit",
        "vlan-membership",
    ),
    "event tag": (
        "cdp",
        "delete",
        "neighbor-discovery",
        "update",
    ),
    "event timer cron": ("cron-entry",),
    "event timer tag": (
        "absolute",
        "cron",
        "cron-entry",
    ),
    "exit-op": ("ex_gt",),
    "exit-val": ("exit-time",),
    "feature mpls segment-routing": ("traffic-engineering",),
    "filter vlan": ("include-untagged",),
    "hardware access-list tcam": (
        "double-wide",
        "egr-l2-qos",
        "ing-flow-redirect",
        "ing-qos",
        "label",
        "optimize",
        "per-port-stats",
        "qualify",
        "tcp-nat",
        "udf",
        "v6udf",
    ),
    "hardware profile buffer": (
        "aggressive",
        "lenient",
        "module",
        "monitor",
        "qosgroup",
        "reset-reload",
        "sampling",
        "span-threshold",
        "stuck",
        "syslog-interval",
    ),
    "hardware qos afd": ("module",),
    "hw-module logging onboard": ("module",),
    "index": ("srv6",),
    "ip address": ("route-preference",),
    "ip arp inspection": (
        "all",
        "dhcp-bindings",
    ),
    "ip delay eigrp": ("picoseconds",),
    "ip dhcp relay": (
        "circuit-id",
        "cisco",
        "customized",
        "format",
        "format-type",
        "server-id-override-disable",
        "source-interface",
        "string",
        "sub-option",
        "subnet-selection",
        "trust-all",
    ),
    "ip dhcp snooping": (
        "circuit-id",
        "format",
        "format-type",
        "ipsg-excluded",
        "string",
        "sub-option",
    ),
    "ip dns source-interface": ("vrf",),
    "ip eigrp": (
        "disable",
        "errors",
        "event-history",
        "fsm",
        "msgs",
        "packet",
        "rib",
    ),
    "ip http source-interface": ("vrf",),
    "ip igmp snooping": (
        "drop",
        "holddown-timer",
        "many-to-one-enhance",
        "max-gq-miss",
        "optimise-multicast-flood",
        "syslog-threshold",
        "vpc-peer-link",
        "vsi",
        "vxlan-umc",
    ),
    "ip load-sharing address": (
        "concatenation",
        "gre",
        "gre-outer",
        "greheader",
        "gtpu",
        "infra-mode",
        "inner",
        "ipv6-flowlabel",
        "symmetric",
        "universal-id",
    ),
    "ip multicast multipath": (
        "legacy",
        "nbm",
        "resilient",
    ),
    "ip nat inside": (
        "group",
        "no-alias",
    ),
    "ip nat outside": (
        "group",
        "no-alias",
    ),
    "ip nat pool": ("no-alias",),
    "ip nat translation": (
        "creation-delay",
        "sampling-timeout",
    ),
    "ip prefix-list": (
        "eq",
        "mask",
    ),
    "ip route": ("tag",),
    "ip sla group": (
        "april",
        "august",
        "december",
        "february",
        "january",
        "july",
        "june",
        "march",
        "may",
        "november",
        "october",
        "schedule-period",
        "september",
    ),
    "ip sla logging": ("traps",),
    "ip sla responder": ("ipaddress",),
    "ip sla schedule": (
        "april",
        "august",
        "december",
        "february",
        "january",
        "july",
        "june",
        "march",
        "may",
        "november",
        "october",
        "september",
    ),
    "ipv6 address": (
        "aggregate-prefix-length",
        "anycast",
        "eui64",
        "route-preference",
    ),
    "ipv6 dhcp relay": (
        "cisco",
        "option79",
        "source-interface",
    ),
    "ipv6 eigrp": (
        "errors",
        "event-history",
        "fsm",
        "msgs",
        "packet",
        "rib",
    ),
    "ipv6 prefix-list": (
        "eq",
        "mask",
    ),
    "ipv6 route": (
        "max-display-count",
        "tag",
    ),
    "isis ipv6 bfd": ("disable",),
    "key chain": ("macsec",),
    "ldap-server host": (
        "idle-time",
        "referral-disable",
        "test",
        "username",
    ),
    "load-balance": ("least-bit",),
    "logging logfile": (
        "persistent",
        "threshold",
    ),
    "logging server": (
        "auth",
        "authpriv",
        "client-identity",
        "cron",
        "daemon",
        "facility",
        "ftp",
        "kernel",
        "local0",
        "local1",
        "local2",
        "local3",
        "local4",
        "local5",
        "local6",
        "local7",
        "lpr",
        "mail",
        "news",
        "secure",
        "trustpoint",
        "user",
        "uucp",
    ),
    "mac address-table static": (
        "auto-learn",
        "peer-ip",
    ),
    "max-lsa": (
        "ignore-count",
        "ignore-time",
        "reset-time",
    ),
    "monitor": ("input",),
    "monitor session": ("acl-capture",),
    "mst": ("designated",),
    "nbm flow bandwidth": ("immediate-recovery",),
    "ntp server": (
        "maxpoll",
        "minpoll",
    ),
    "nxsdk service-name": ("profile",),
    "oid": (
        "exact",
        "get-type",
    ),
    "path": ("alias",),
    "pause pfc-cos": ("receive",),
    "peer-keepalive destination": (
        "hold-timeout",
        "interval",
        "timeout",
        "tos-byte",
        "udp-port",
    ),
    "police cir": (
        "bps",
        "cir-markdown-map",
        "dscp1",
        "dscp2",
        "dscp3",
        "dscp4",
        "exceed",
        "pir",
        "pir-markdown-map",
        "set-cos-transmit",
        "set-dscp-transmit",
        "set-prec-transmit",
        "set-qos-transmit",
        "set1",
        "table",
        "table1",
    ),
    "policy-map type qos": ("match-first",),
    "policy-map type queuing": ("match-first",),
    "port": ("fc",),
    "priority-flow-control mode on": ("send-tlv",),
    "priority-flow-control watch-dog-interval on": (
        "disable-action",
        "interface-multiplier",
    ),
    "ptp announce interval": (
        "aes67",
        "smpte-2059-2",
    ),
    "ptp announce timeout": (
        "aes67",
        "smpte-2059-2",
    ),
    "ptp delay-request minimum": (
        "aes67",
        "smpte-2059-2",
    ),
    "ptp domain": (
        "clock-accuracy-threshold",
        "clock-class-threshold",
    ),
    "ptp notification type": (
        "disable",
        "enable",
        "periodic-notification",
    ),
    "ptp sync interval": (
        "aes67",
        "smpte-2059-2",
    ),
    "qos": (
        "oq-stats",
        "q0",
    ),
    "queue-limit": (
        "kbytes",
        "mbytes",
        "us",
    ),
    "radius-server host": (
        "idle-time",
        "pac",
        "test",
        "username",
    ),
    "rule": ("oid",),
    "service-name": ("profile",),
    "service-policy": ("no-stats",),
    "service-policy type qos": ("no-stats",),
    "service-policy type queuing": ("no-stats",),
    "set cos cos": ("table",),
    "set dscp dscp": ("table",),
    "set dscp mpls-exp-imposition": ("table",),
    "set ip next-hop": (
        "peer-address",
        "redist-unchanged",
        "track",
        "unchanged",
        "verify-availability",
    ),
    "set ipv6 next-hop": (
        "peer-address",
        "redist-unchanged",
        "track",
        "unchanged",
        "verify-availability",
    ),
    "set precedence precedence": ("table",),
    "sflow collector-ip": ("source",),
    "shape min": (
        "bps",
        "pps",
    ),
    "snmp-server community": (
        "use-ipv4acl",
        "use-ipv6acl",
    ),
    "snmp-server host": (
        "auth",
        "filter-vrf",
        "priv",
        "source-interface",
        "udp-port",
    ),
    "source interface": ("allow-pfc",),
    "storm-control broadcast level": ("pps",),
    "storm-control multicast level": ("pps",),
    "storm-control port level": ("pps",),
    "storm-control unicast level": ("pps",),
    "switch": ("pipeline",),
    "switchport mode monitor": (
        "buffer-limit",
        "bytes",
        "kbytes",
        "mbytes",
        "packets",
    ),
    "switchport private-vlan mapping": ("add",),
    "switchport private-vlan trunk": (
        "add",
        "all",
        "except",
    ),
    "switchport trunk allowed": ("remove",),
    "system default switchport": ("fabricpath",),
    "system mode maintenance": (
        "dont-generate-profile",
        "non-interactive",
        "shutdown",
    ),
    "system vlan": ("reserve",),
    "tacacs-server host": (
        "idle-time",
        "single-connection",
        "test",
        "username",
    ),
    "track": (
        "force",
        "hmm",
    ),
    "udp-echo": (
        "control",
        "disable",
        "enable",
    ),
    "udp-jitter": (
        "advantage-factor",
        "codec-interval",
        "codec-numpackets",
        "codec-size",
        "control",
        "disable",
        "enable",
    ),
    "username": (
        "bash",
        "ecdsa",
        "expire",
        "export",
        "force",
        "generate",
        "gracetime",
        "import",
        "keypair",
        "lifetime",
        "passphrase",
        "rsa",
        "shelltype",
        "ssh-cert-dn",
        "sshkey",
        "timevalues",
        "warntime",
    ),
    "vdc": (
        "id",
        "suspend",
    ),
    "virtual ip": ("disable",),
    "virtual ipv6": (
        "device-group",
        "disable",
    ),
}

ISSUE_EXEC = {
    "adjacency": (
        "module",
        "mpls",
    ),
    "clear counters interface": ("snmp",),
    "clear ip igmp": (
        "all",
        "bridge-domain",
        "event-history",
        "mac-oifs",
        "proxy",
        "querier",
        "report-policy",
    ),
    "clear mac address-table": (
        "local",
        "multicast-entries",
        "not-notified",
        "peer-ip",
    ),
    "copy": (
        "compact",
        "echo-commands",
        "ignore-certificate",
        "recursive",
        "scheduled-config",
        "source-interface",
        "use-kstack",
        "use-tls1.0",
    ),
    "copy running-config": (
        "source-interface",
        "use-kstack",
        "vdc-all",
    ),
    "copy running-config startup-config": ("vdc-all",),
    "core": ("backtrace",),
    "hash": (
        "eos",
        "ip-proto",
        "mpls",
    ),
    "inconsistency": ("suppress-transient",),
    "install all nxos": (
        "bios",
        "bios-force",
        "compact",
        "epld",
        "kickstart",
        "no-reload",
        "no-save",
        "override",
        "package",
        "serial",
        "system",
    ),
    "ipv4": ("l3-type",),
    "l2": ("snap_vld",),
    "mroute": ("vdc-omf",),
    "multicast": ("bitfield",),
    "ping": ("df-bit",),
    "rollback running-config checkpoint": (
        "atomic",
        "best-effort",
        "stop-at-first-failure",
        "verbose",
    ),
    "route": ("max-display-count",),
    "show": (
        "access-lists",
        "capture",
    ),
    "show aaa authentication": (
        "ascii-authentication",
        "chap",
        "invalid-username-log",
        "mschap",
        "mschapv2",
    ),
    "show aaa user": ("blocked",),
    "show accounting log": (
        "end-seqnum",
        "end-time",
        "last-index",
        "nvram",
        "start-seqnum",
        "start-time",
    ),
    "show checkpoint": ("all",),
    "show checkpoint summary": (
        "no",
        "system",
        "user",
    ),
    "show class-map type": ("control-plane",),
    "show crypto ca": (
        "certstore",
        "download",
        "last",
        "policy",
        "remote-certstore",
        "status",
        "trustpool",
    ),
    "show event manager": (
        "action-log",
        "clients",
        "counters",
        "debug",
        "detail",
        "dme-info",
        "event-type",
        "event-types",
        "evmc",
        "evms",
        "inactive",
        "internal",
        "maximum",
        "mem-stats",
        "msgs",
        "mvsh",
        "policy-state",
        "script",
        "severity",
    ),
    "show file": ("cksum",),
    "show hardware access-list": (
        "aqm-d",
        "aqm-q",
        "bank",
        "database",
        "default-tcam-allocation",
        "hardware-telemetry",
        "inband",
        "index",
        "input",
        "ipv6-compression",
        "l2-l3",
        "l3",
        "l4ops",
        "labels",
        "lou",
        "mac-compression",
        "merge",
        "module",
        "nfe",
        "nfe2",
        "opool",
        "oq",
        "output",
        "policy",
        "pooling",
        "prm",
        "process",
        "redirect",
        "resource",
        "sampler",
        "template",
        "threshold",
        "utilization",
        "vdc",
    ),
    "show install all": (
        "detail",
        "epld",
        "failed-standby",
        "failure-reason",
        "handshake",
        "progress",
        "time-stats",
    ),
    "show interface": (
        "cable-diagnostics-tdr",
        "cached",
        "calibrations",
        "debounce",
        "detailed",
        "err-vlans",
        "fcoe",
        "fex-fabric",
        "queuing-drop",
        "quick",
        "sprom",
    ),
    "show interface counters": (
        "cached",
        "detailed",
        "module",
        "non-zero",
        "snmp",
        "table",
        "verbose",
    ),
    "show interface flowcontrol": ("module",),
    "show interface priority-flow-control": ("module",),
    "show interface queuing-drop": ("history",),
    "show interface status": (
        "err-vlans",
        "inactive",
        "module",
    ),
    "show interface transceiver": (
        "calibrations",
        "details",
        "fex-fabric",
    ),
    "show interface trunk": (
        "fex",
        "module",
    ),
    "show interface untagged-cos": ("module",),
    "show ip arp": (
        "anycast",
        "bdi",
        "buffer-size",
        "cli",
        "client",
        "client-errors",
        "client-event",
        "control",
        "controller-errors",
        "controller-statistics",
        "dme-event",
        "error-statistics",
        "errors",
        "esi",
        "event",
        "event-ext",
        "event-history",
        "fastboot-cache",
        "fhrp-non-active-learn",
        "ha",
        "hmm",
        "info",
        "interface-all",
        "internal",
        "ip-sync-event",
        "l2",
        "lcache",
        "lcache-errors",
        "library-info",
        "local",
        "mem-stats",
        "msgs",
        "multihoming-statistics",
        "no-libs",
        "off-list",
        "open-flow",
        "packet",
        "remote",
        "shared",
        "sm-trace",
        "snmp",
        "static",
        "statistics",
        "suppression",
        "suppression-cache",
        "suppression-errors",
        "suppression-event",
        "sync-entries",
        "sync-error",
        "sync-event",
        "topo-info",
        "tunnel-statistics",
        "vpc-statistics",
    ),
    "show ip igmp": (
        "bridge-domain",
        "details",
        "emulated-switch",
        "errors",
        "info",
        "iod-cache",
        "library-info",
        "local-groups",
        "lookup-mode",
        "mac-oif",
        "mem-stats",
        "memory",
        "mrib-buffers",
        "mrib-cache",
        "mrib-txlist",
        "msgs",
        "mts-group",
        "no-libs",
        "otv",
        "pim-cache",
        "platform",
        "proxy-querier",
        "pss-dump",
        "pw",
        "ribs",
        "route-txlist",
        "trace",
    ),
    "show ip interface": (
        "include-secondary",
        "operational",
    ),
    "show ip mroute": (
        "detail",
        "flags",
        "rpf-failed",
        "software-forwarded",
        "source-tree",
        "sr",
    ),
    "show ip prefix-list": ("first-match",),
    "show ip route": (
        "bind-label",
        "detail",
        "l3vm-info",
        "next-hop",
        "next-hop-v6",
        "rpf",
        "since",
        "summary",
        "topology",
        "unicast",
        "until",
        "updated",
    ),
    "show ip static-route": (
        "internal",
        "multicast",
        "track-table",
    ),
    "show ipv6 interface": ("include-secondary",),
    "show ipv6 prefix-list": ("first-match",),
    "show ipv6 route": (
        "bind-label",
        "detail",
        "next-hop",
        "rpf",
        "since",
        "summary",
        "unicast",
        "until",
        "updated",
    ),
    "show ipv6 static-route": (
        "multicast",
        "track-table",
    ),
    "show key chain": ("decrypt",),
    "show lldp neighbors": ("system-detail",),
    "show mac address-table": (
        "bridge-domain",
        "count",
        "dynamic",
        "es",
        "hex",
        "limit",
        "local",
        "loop-detect",
        "mac-move",
        "multicast",
        "notification",
        "peer-ip",
        "peer-ipv6",
        "static",
        "sub-switch-id",
        "switch-id",
        "system",
        "user-defined",
        "vni",
    ),
    "show module": (
        "bandwidth-fairness",
        "port",
        "type",
    ),
    "show monitor session": (
        "drops",
        "range",
        "warp",
    ),
    "show policy-map interface": (
        "detail",
        "module",
    ),
    "show policy-map type": (
        "control-plane",
        "expand",
    ),
    "show queuing interface": (
        "module",
        "summary",
    ),
    "show running-config interface": (
        "expand-port-profile",
        "membership",
    ),
    "show snapshots compare": (
        "ipv4routes",
        "ipv6routes",
    ),
    "show spanning-tree": ("active",),
    "show spanning-tree mst": ("digest",),
    "show spanning-tree summary": ("totals",),
    "show ssh key": ("md5",),
    "show system resources": ("all-modules",),
    "slot": ("quoted",),
    "ssh": ("source-ip",),
    "summary": ("software-forwarded",),
    "telnet": ("source",),
    "terminal": (
        "bypass",
        "event-manager",
        "sticky-mode",
        "verify-only",
    ),
    "traceroute": ("source-interface",),
    "write": ("display",),
}

# Words of the switch's list that are no option of the command (the list's help text, a note, a
# value that is written like a word), and why the issue's check found them.
ARTIFACTS = {
    **{
        (command, month): "the start field takes every month's name (a test below), so the "
        "word is part of a value"
        for command in ("ip sla group", "ip sla schedule")
        for month in (
            "january february march april may june july august september october november "
            "december".split()
        )
    },
    ("ip nat inside", "no-alias"): "a flag of the static translation's key, built by the NAT "
    "page's own test",
    ("ip nat outside", "no-alias"): "a flag of the static translation's key, built by the NAT "
    "page's own test",
    ("ip nat pool", "no-alias"): "a flag of the pool's key, built by the NAT page's own test",
    ("entry-op", "ent_gt"): "the list's help text spells the operators ent_gt and so on; the "
    "switch takes gt, which the event has (OPS)",
    ("exit-op", "ex_gt"): "the list's help text spells the operators ex_gt and so on; the switch "
    "takes gt, which the event has (OPS)",
    ("client", "management"): "a VRF's name, which the form takes as a value",
    ("hardware access-list tcam", "ing-flow-redirect"): "a region's name, which the form takes "
    "as a value",
    ("hardware access-list tcam", "tcp-nat"): "a region's name, which the form takes as a value",
    ("multicast", "bitfield"): "a word of the show command's help text",
    ("show checkpoint summary", "no"): "'(no abbrev)' is a note in the list, not a word",
}

# Not built, with the reason (also written in the CHANGELOG).
LEFT_OUT = {
    ("ip dhcp relay", "subnet-selection"): "an interface line, and the limited role has no rule "
    "for it (rule 203 covers only ip dhcp relay address)",
    ("ipv6 dhcp relay", "cisco"): "the limited role has no rule for the IPv6 relay options "
    "(rule 199 is the bare line only)",
    ("ipv6 dhcp relay", "option79"): "the limited role has no rule for the IPv6 relay options "
    "(rule 199 is the bare line only)",
    ("ipv6 dhcp relay", "source-interface"): "the limited role has no rule for the IPv6 relay "
    "options (rule 199 is the bare line only)",
    ("ip eigrp", "disable"): "the switch's list has no ip eigrp line with disable; the word is "
    "from the issue's help text",
    ("isis ipv6 bfd", "disable"): "the switch's list has no isis ipv6 bfd line; the word is from "
    "the issue's help text",
    ("virtual ipv6", "device-group"): "the switch's ITD list has no virtual ipv6 line",
    ("virtual ipv6", "disable"): "the switch's ITD list has no virtual ipv6 line",
    ("system mode maintenance", "dont-generate-profile"): "it starts maintenance mode",
    ("system mode maintenance", "shutdown"): "it starts maintenance mode",
    ("system mode maintenance", "non-interactive"): "it starts maintenance mode",
    ("action", "purge-time"): "the list gives the two values of the collect action no names",
    ("action", "test"): "the list gives the value of the eem test action no name",
    ("slot", "quoted"): "its last value is a command line for the module to run",
}


# Not built yet: the switch lists these only while their feature is on (BGP, OSPF, HSRP, IP SLA,
# NAT, PTP, DHCP, ITD, vPC, TACACS+, LDAP and others), and the command list of those modes has not
# been read since. Each goes when its feature's list has been read and the option is built.
def _forms() -> list[list[str]]:
    forms = []
    for files in DATA_FILES.values():
        for path in files:
            with gzip.open(path, "rt", encoding="utf-8") as handle:
                forms += [line.lower().split() for line in handle if line.strip()]
    return forms


def _has(lines: list[list[str]], command: str, option: str) -> bool:
    words = command.lower().split()
    for line in lines:
        for start in range(len(line) - len(words) + 1):
            if line[start : start + len(words)] == words and option.lower() in line[start:]:
                return True
    return False


SENT = [line.split() for line in routing.SENT]
FORMS = _forms()


def _cases(table: dict[str, tuple[str, ...]]) -> list[tuple[str, str]]:
    return [(command, option) for command, options in table.items() for option in options]


def _check(lines: list[list[str]], command: str, option: str) -> None:
    key = (command, option)
    if key in ARTIFACTS or key in LEFT_OUT:
        assert not _has(lines, command, option) or key in ARTIFACTS
        return
    assert _has(lines, command, option), key


@pytest.mark.parametrize(("command", "option"), _cases(ISSUE_CONFIG))
def test_every_configuration_option_of_the_issue_is_sent_by_a_page(
    command: str, option: str
) -> None:
    # A command the issue lists for exec mode too (``ipv6 route``) is also a form of the page.
    _check([*SENT, *FORMS], command, option)


@pytest.mark.parametrize(("command", "option"), _cases(ISSUE_EXEC))
def test_every_exec_option_of_the_issue_is_a_form_of_the_commands_page(
    command: str, option: str
) -> None:
    _check(FORMS, command, option)


def test_the_issue_names_the_options_it_names() -> None:
    assert len(_cases(ISSUE_CONFIG)) == 370
    assert len(_cases(ISSUE_EXEC)) == 338


def test_a_command_left_out_is_not_sent() -> None:
    assert not _has(FORMS, "slot", "quoted")
    assert all(reason for reason in {**ARTIFACTS, **LEFT_OUT}.values())


def test_the_start_field_of_an_ip_sla_schedule_takes_every_month_name() -> None:
    """The twelve month names the switch's list gives ``ip sla schedule`` and ``ip sla group
    schedule`` (``ARTIFACTS``) are values of the start field, spelled out or short."""
    from app.protocols import Field, check_value

    start = Field("start", "Start", "slastart")
    months = (
        "January February March April May June July August September October November December"
    ).split()
    for month in months:
        assert check_value(start, f"14:30:00 {month.lower()} 5") == f"14:30:00 {month} 5"
        assert check_value(start, f"14:30:00 {month[:3]} 5") == f"14:30:00 {month[:3]} 5"
