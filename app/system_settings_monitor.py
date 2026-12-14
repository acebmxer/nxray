"""Monitoring and management-plane settings on the Switch-wide settings page: logging, NTP, SNMP,
sFlow, diagnostics, ICAM, the configuration archive, the VRF lines of ``vrf context``, port
profiles and the packet-drop profile (#163).

The commands come from ``show cli list recurse`` in configuration mode on cisco-25gb
(N9K-C92160YC-X, NX-OS 9.3(16), read 2026-12-13), each form with its ``no`` form. A command
the list gives no ``no`` form for is not removable here. A key or password typed here is sent
as typed and never shown back.

None of these lines was typed on a switch: the switch is in production. Each is sent through
the usual confirm page; a line the switch refuses is shown with the switch's own reason.

What is not here, and why:

- ``logging level`` takes one facility at a time (the list below holds all 121 the switch
  lists); ``show current`` and ``show pending`` are show commands of the private VLAN
  synchronization mode, with nothing to set; the Interface lists on this page's forms read the
  switch, so ``snmp-server source-interface`` and ``ntp source-interface`` take any interface.
- ``start-threshold`` and ``stop-threshold`` (the ``profile`` mode) and ``verify profile`` (the
  ``param-inst`` mode): the switch's list does not say which command enters those modes, so
  NXray cannot reach them.
- ``exit-val1``: an artifact of the list; the EEM counter event already sends ``exit-val``.
- ``event manager policy`` needs the stored admin login (the broad role refuses ``event manager``
  lines), like the lines beginning ``aaa`` and ``role`` (``EVENT_MANAGER_KEYS``).
"""

from __future__ import annotations

from collections.abc import Callable

from app.config_tools import config_sections
from app.protocols import Field, Instance, Scope, Setting, found_values
from app.system_settings_more import SETTINGS as MORE_SETTINGS

# ---- fields ----------------------------------------------------------------------

_LOG_FACILITIES = (
    "aaa",
    "acllog",
    "aclmgr",
    "adbm",
    "adjmgr",
    "all",
    "arp",
    "ascii-cfg",
    "auth",
    "authpriv",
    "bloggerd",
    "bootvar",
    "callhome",
    "capability",
    "cdp",
    "cert_enroll",
    "cfs",
    "clis",
    "clk_mgr",
    "confcheck",
    "copp",
    "core-dmon",
    "cron",
    "daemon",
    "dhclient",
    "diag_port_lb",
    "diagclient",
    "diagmgr",
    "ecp",
    "eltm",
    "ethdstats",
    "ethpm",
    "evmc",
    "evms",
    "feature-mgr",
    "fs-daemon",
    "ftp",
    "gpixm",
    "icam",
    "icmpv6",
    "igmp",
    "im",
    "interface-vlan",
    "ip",
    "ipconf",
    "ipfib",
    "ipqos",
    "ipv6",
    "kernel",
    "l2fm",
    "l2pt",
    "l2rib",
    "l3vm",
    "lacp",
    "licmgr",
    "lim",
    "lldp",
    "local0",
    "local1",
    "local2",
    "local3",
    "local4",
    "local5",
    "local6",
    "local7",
    "lpr",
    "m2rib",
    "m6rib",
    "mail",
    "mfdm",
    "mmode",
    "module",
    "monitor",
    "mrib",
    "mvsh",
    "netstack",
    "news",
    "nfm",
    "ntp",
    "oim",
    "pfstat",
    "pixm",
    "pktmgr",
    "platform",
    "plcmgr",
    "pltfm_config",
    "plugin",
    "port-channel",
    "port-profile",
    "radius",
    "res_mgr",
    "routing",
    "rpm",
    "sal",
    "security",
    "session-mgr",
    "sflow",
    "sksd",
    "smm",
    "snmpd",
    "snmpmib_proc",
    "spanning-tree",
    "spm",
    "stripcl",
    "syslog",
    "sysmgr",
    "template_manager",
    "track",
    "u6rib",
    "ufdm",
    "urib",
    "user",
    "uucp",
    "vdc_mgr",
    "virtual-service",
    "vlan_mgr",
    "vmm",
    "vshd",
    "xbar",
    "xml",
    "xmlma",
)

_ICAM_SCALES = (
    "l2-switching infra mac",
    "l2-switching stp mst-instance",
    "l2-switching stp mst-vport",
    "l2-switching stp rpvst-vport",
    "l2-switching stp rpvst-vlan",
    "l2-switching stp isolated-portvlan",
    "l2-switching vlan vlan-count",
    "multicast-routing routing-forwarding route-v4",
    "multicast-routing routing-forwarding route-v6",
    "multicast-routing routing-forwarding route-sg-v4",
    "multicast-routing routing-forwarding route-starg-v4",
    "multicast-routing routing-forwarding route-sg-v6",
    "multicast-routing routing-forwarding route-starg-v6",
    "multicast-routing pim neighbor",
    "unicast-routing bfd session",
    "unicast-routing bgp neighbor",
    "unicast-routing eigrp route",
    "unicast-routing eigrp neighbor",
    "unicast-routing hsrp mac",
    "unicast-routing arp arp-count",
    "unicast-routing ipv6-nd nd-count",
    "unicast-routing routing host-route-v4",
    "unicast-routing routing host-route-v6",
    "unicast-routing routing lpm-route-v4",
    "unicast-routing routing lpm-route-v6",
    "unicast-routing isis adjacency",
    "unicast-routing isis bfd-session",
    "unicast-routing isis route",
    "unicast-routing ospf neighbor",
    "unicast-routing ospf lsa",
    "unicast-routing ospf area",
    "unicast-routing vrf vrf-count",
    "unicast-routing vrrp grp-per-intf",
    "unicast-routing pbr seq-per-policy",
    "unicast-routing pbr nh-per-policy",
    "unicast-routing pbr ace-v4",
    "unicast-routing pbr ace-v6",
    "unicast-routing pbr intf",
    "unicast-routing vrrp3 grp-per-intf",
    "unicast-routing vrrp3 grp-dft-timer",
    "unicast-routing vrrp3 grp-relax-timer",
    "unicast-routing vrrp3 path-dft-timer",
    "unicast-routing vrrp3 grp-and-path",
    "vxlan fl vni",
    "vxlan fl underlay-mcast-group",
    "vxlan fl total-mac",
    "vxlan fl vtep",
    "vxlan fl ir-peer",
    "vxlan fl ir-vni",
    "vxlan fl ir-mac",
    "vxlan fl static-mac-to-vtep",
    "vxlan fl vlan-logical-port-vp",
    "vxlan fl vlan-per-fex-port",
    "vxlan fl vni-for-vpc-gw",
    "vxlan fl igmp-group",
    "vxlan bgp vni",
    "vxlan bgp svi",
    "vxlan bgp vrf",
    "vxlan bgp underlay-mcast-group",
    "vxlan bgp vtep",
    "vxlan bgp mac",
    "vxlan bgp host-route-v4",
    "vxlan bgp host-route-v6",
    "vxlan bgp overlay-lpm-route-v4",
    "vxlan bgp overlay-lpm-route-v6",
    "vxlan bgp vlan-logical-port-vp",
    "vxlan bgp vlan-per-fex-port",
    "vxlan bgp igmp-group",
    "vxlan bgp-ir vni",
    "vxlan bgp-ir svi",
    "vxlan bgp-ir vrf",
    "vxlan bgp-ir vtep",
    "vxlan bgp-ir mac",
    "vxlan bgp-ir host-route-v4",
    "vxlan bgp-ir host-route-v6",
    "vxlan bgp-ir overlay-lpm-route-v4",
    "vxlan bgp-ir overlay-lpm-route-v6",
    "vxlan bgp-ir vlan-logical-port-vp",
    "vxlan bgp-ir vlan-per-fex-port",
    "vxlan bgp-ir igmp-group",
)


_LEVEL_HINT = "0 emergencies, 1 alerts, 2 critical, 3 errors, 4 warnings, 5 notifications, "
_LEVEL_HINT += "6 informational, 7 debugging"
_VRF_NAME = Field("vrf", "VRF", "name", hint="The VRF's name, such as management")
# The VRF a place belongs to. Not called ``vrf``: some settings inside a VRF have a blank of that
# name of their own (``ip multicast rpf select vrf {vrf}``).
_CONTEXT = Field("context", "VRF", "name", hint="The VRF's name, such as management")


def _num(
    name: str,
    label: str,
    low: int | None,
    high: int | None,
    hint: str = "",
    optional: bool = False,
) -> Field:
    """A whole number from ``low`` to ``high`` (None: no limit NXray knows of)."""
    return Field(name, label, "int", low, high, hint=hint, optional=optional)


def _pick(name: str, label: str, choices: tuple[str, ...], hint: str = "") -> Field:
    return Field(name, label, "choice", choices=choices, hint=hint)


def _secret(name: str, label: str, hint: str = "", optional: bool = False) -> Field:
    return Field(
        name,
        label,
        "secret",
        optional=optional,
        maximum=127,
        hint=hint or "Never shown back",
    )


def _flag(name: str, label: str, word: str, hint: str = "") -> Field:
    return Field(name, label, "flag", choices=(word,), hint=hint)


def _both_or_neither(first: str, second: str, label: str) -> Callable[[dict[str, str]], None]:
    def check(values: dict[str, str]) -> None:
        if bool(values.get(first)) != bool(values.get(second)):
            raise ValueError(f"{label}: fill in both or neither")

    return check


def _check_module_inst(values: dict[str, str]) -> None:
    if values["inst"] and not values["module"]:
        raise ValueError("an instance needs its module")


def _check_priv(values: dict[str, str]) -> None:
    if values["priv"] and values["priv_aes"]:
        raise ValueError("give the privacy password once: plain DES or AES-128, not both")
    if (values["priv"] or values["priv_aes"]) and not values["auth"]:
        raise ValueError("a privacy password needs an authentication type and password")
    if bool(values["auth"]) != bool(values["auth_password"]):
        raise ValueError("Authentication type and password go together: fill in both or neither")
    if values["localized"] and not values["auth"]:
        raise ValueError("a localized key needs an authentication password")
    if values["enforce"] and values["auth"]:
        raise ValueError("enforce privacy is for a user without authentication")


def _check_trap(values: dict[str, str]) -> None:
    if values["trap"] and not values["trap_group"]:
        raise ValueError("one trap needs its trap group")


def _check_routes(values: dict[str, str]) -> None:
    if values["warning"] and (values["threshold"] or values["reinstall"]):
        raise ValueError("warning only takes no threshold and no reinstall value")
    if values["reinstall"] and not values["threshold"]:
        raise ValueError("a reinstall value needs a threshold")


# ---- flat settings ---------------------------------------------------------------

LOGGING_GROUP = "Logging"
NTP_GROUP = "NTP"
SNMP_GROUP = "SNMP"
SFLOW_GROUP = "sFlow"
DIAGNOSTIC_GROUP = "Diagnostics and ICAM"
OTHER_GROUP = "Other monitoring"

_LOGGING = (
    Setting(
        "log_level",
        "Logging level of a facility",
        "logging level {facility} {level}",
        (
            _pick("facility", "Facility", _LOG_FACILITIES, "all sets every facility"),
            _num("level", "Level", 0, 7, _LEVEL_HINT),
        ),
        no_line="no logging level {facility}",
        group=LOGGING_GROUP,
        help="Which messages a facility (a part of the switch's software) logs: this level "
        "and every more serious one. Remove puts the facility back to its own default.",
    ),
    Setting(
        "log_event_link",
        "Log link status changes",
        "logging event link-status {mode}",
        (
            _pick(
                "mode", "Log", ("enable", "default"), "enable: always; default: as each port is set"
            ),
        ),
        no_line="no logging event link-status {mode}",
        group=LOGGING_GROUP,
        help="Whether every port logs when its link goes up or down.",
    ),
    Setting(
        "log_event_trunk",
        "Log trunk status changes",
        "logging event trunk-status {mode}",
        (
            _pick(
                "mode", "Log", ("enable", "default"), "enable: always; default: as each port is set"
            ),
        ),
        no_line="no logging event trunk-status {mode}",
        group=LOGGING_GROUP,
        help="Whether every port logs when its trunk comes up or goes down.",
    ),
    Setting(
        "log_history",
        "Logging history level",
        "logging history {level}",
        (_num("level", "Level", 0, 7, _LEVEL_HINT),),
        no_line="no logging history",
        group=LOGGING_GROUP,
        help="The messages of this level and more serious ones are kept in the history table.",
    ),
    Setting(
        "log_history_size",
        "Logging history size",
        "logging history size {size}",
        (_num("size", "Messages", 1, 500, "How many messages the history table holds"),),
        no_line="no logging history size",
        group=LOGGING_GROUP,
    ),
    Setting(
        "log_acl_entries",
        "ACL log cache entries",
        "logging ip access-list cache entries {entries}",
        (_num("entries", "Entries", 0, 1048576),),
        no_line="no logging ip access-list cache entries {entries}",
        group=LOGGING_GROUP,
        help="How many flows the ACL log keeps before it reports them. Remove needs the same "
        "number.",
    ),
    Setting(
        "log_acl_threshold",
        "ACL log cache threshold",
        "logging ip access-list cache threshold {packets}",
        (_num("packets", "Packets", 0, 1000000),),
        no_line="no logging ip access-list cache threshold {packets}",
        group=LOGGING_GROUP,
        help="How many matching packets a flow needs before the ACL log reports it. Remove "
        "needs the same number.",
    ),
    Setting(
        "log_acl_interval",
        "ACL log report interval",
        "logging ip access-list cache interval {seconds}",
        (_num("seconds", "Seconds", 5, 86400),),
        no_line="no logging ip access-list cache interval {seconds}",
        group=LOGGING_GROUP,
        help="How often the ACL log is reported. Remove needs the same number.",
    ),
    Setting(
        "log_acl_sgt",
        "ACL log: include the security group tag",
        "logging ip access-list include sgt",
        group=LOGGING_GROUP,
    ),
    Setting(
        "log_acl_detailed",
        "ACL log: detailed messages",
        "logging ip access-list detailed",
        group=LOGGING_GROUP,
    ),
    Setting(
        "log_message_interface",
        "Interface description in link messages",
        "logging message interface type ethernet description",
        group=LOGGING_GROUP,
        help="An Ethernet port's own description is added to its link up and down messages.",
    ),
    Setting(
        "log_module",
        "Log module messages",
        "logging module[ {level}]",
        (_num("level", "Level", 0, 7, _LEVEL_HINT, optional=True),),
        no_line="no logging module",
        group=LOGGING_GROUP,
        help="Send the module's messages to the log, from this level on when one is given.",
    ),
    Setting(
        "log_origin_hostname",
        "Log origin: the switch's name",
        "logging origin-id hostname",
        group=LOGGING_GROUP,
        help="Every log message carries the switch's host name as its origin.",
    ),
    Setting(
        "log_origin_ip",
        "Log origin: an address",
        "logging origin-id ip {address}",
        (Field("address", "Address", "ip"),),
        no_line="no logging origin-id ip {address}",
        group=LOGGING_GROUP,
        help="Every log message carries this address as its origin. Remove needs the same address.",
    ),
    Setting(
        "log_origin_string",
        "Log origin: a text",
        "logging origin-id string {text}",
        (Field("text", "Text", "name", hint="One word"),),
        no_line="no logging origin-id string {text}",
        group=LOGGING_GROUP,
        help="Every log message carries this text as its origin. Remove needs the same text.",
    ),
    Setting(
        "log_rate_limit",
        "Limit the log message rate",
        "logging rate-limit",
        group=LOGGING_GROUP,
    ),
    Setting(
        "log_rfc5424",
        "Strict RFC 5424 log messages",
        "logging rfc-strict 5424",
        group=LOGGING_GROUP,
    ),
    Setting(
        "log_ocsp_strict",
        "Strict certificate check for secure logging",
        "logging secure ocsp strict",
        group=LOGGING_GROUP,
        help="A log server whose certificate cannot be checked by OCSP is not used.",
    ),
    Setting(
        "log_distribute",
        "Share logging settings (CFS)",
        "logging distribute",
        group=LOGGING_GROUP,
        help="The logging settings are shared with other switches over CFS.",
    ),
    Setting(
        "log_commit",
        "Commit the shared logging settings",
        "logging commit",
        removable=False,
        config=False,
        group=LOGGING_GROUP,
        help="Needs Share logging settings on. Applies the pending shared settings.",
    ),
    Setting(
        "log_abort",
        "Throw away the shared logging settings",
        "logging abort",
        removable=False,
        config=False,
        group=LOGGING_GROUP,
        help="Needs Share logging settings on. Drops the pending shared settings.",
    ),
)

_NTP = (
    Setting(
        "ntp_acl",
        "NTP access group",
        "ntp access-group {kind} {acl}",
        (
            _pick(
                "kind",
                "What it allows",
                ("peer", "query-only", "serve", "serve-only"),
                "peer: peers and server; serve: requests and queries; serve-only: requests; "
                "query-only: control queries",
            ),
            Field("acl", "ACL", "name", hint="An IP ACL made on the ACLs page"),
        ),
        no_line="no ntp access-group {kind} {acl}",
        group=NTP_GROUP,
        help="Which addresses may use the switch's NTP in which way. Remove needs the same ACL.",
    ),
    Setting(
        "ntp_match_all",
        "NTP access groups: all must match",
        "ntp access-group match-all",
        group=NTP_GROUP,
        help="A request must pass every access group, not the first that applies.",
    ),
    Setting(
        "ntp_allow_control",
        "Allow NTP control queries",
        "ntp allow control[ rate-limit {rate}]",
        (_num("rate", "Rate limit", 1, 65535, "Queries a second", optional=True),),
        no_line="no ntp allow control",
        group=NTP_GROUP,
    ),
    Setting(
        "ntp_allow_private",
        "Allow NTP private-mode queries",
        "ntp allow private",
        group=NTP_GROUP,
    ),
    Setting(
        "ntp_authenticate",
        "Check NTP authentication",
        "ntp authenticate",
        group=NTP_GROUP,
        help="Only time from a source with a trusted key is used.",
    ),
    Setting(
        "ntp_key",
        "NTP authentication key",
        "ntp authentication-key {key} md5 {secret}[ {form}]",
        (
            _num("key", "Key number", 1, 65535),
            _secret("secret", "Key", "Never shown back"),
            Field(
                "form",
                "Key form",
                "choice",
                choices=("0", "7"),
                optional=True,
                hint="Empty or 0: typed here; 7: as the switch encrypts it",
            ),
        ),
        no_line="no ntp authentication-key {key} md5 {secret}[ {form}]",
        group=NTP_GROUP,
        help="Remove needs the same key and form.",
    ),
    Setting(
        "ntp_trusted_key",
        "NTP trusted key",
        "ntp trusted-key {key}",
        (_num("key", "Key number", 1, 65535),),
        no_line="no ntp trusted-key {key}",
        group=NTP_GROUP,
    ),
    Setting("ntp_logging", "Log NTP events", "ntp logging", group=NTP_GROUP),
    Setting(
        "ntp_master",
        "Be an NTP master",
        "ntp master[ {stratum}]",
        (_num("stratum", "Stratum", 1, 15, "Empty: the switch's own", optional=True),),
        no_line="no ntp master",
        group=NTP_GROUP,
        help="The switch gives out its own clock as time, with no source above it.",
    ),
    Setting("ntp_passive", "NTP passive peers", "ntp passive", group=NTP_GROUP),
    Setting(
        "ntp_peer",
        "NTP peer",
        "ntp peer {address}[ {prefer}][ key {key}][ use-vrf {vrf}][ minpoll {minpoll}]"
        "[ maxpoll {maxpoll}]",
        (
            Field("address", "Address or name", "host", placeholder="192.0.2.123"),
            _flag("prefer", "Prefer this peer", "prefer"),
            _num("key", "Key number", 1, 65535, "Its authentication key", optional=True),
            Field("vrf", "Reached in VRF", "usevrf", optional=True),
            _num("minpoll", "Shortest poll (2^n s)", 4, 17, optional=True),
            _num("maxpoll", "Longest poll (2^n s)", 4, 17, optional=True),
        ),
        no_line="no ntp peer {address}",
        group=NTP_GROUP,
        help="A switch of equal rank that keeps time with this one both ways. Remove needs "
        "only the address.",
    ),
    Setting(
        "ntp_source",
        "NTP source address",
        "ntp source {address}",
        (Field("address", "Address", "ip"),),
        no_line="no ntp source {address}",
        group=NTP_GROUP,
        help="The address the switch's NTP packets come from. Remove needs the same address.",
    ),
    Setting(
        "ntp_source_interface",
        "NTP source interface",
        "ntp source-interface {interface}",
        (Field("interface", "Interface", "ifname", hint="Its address is the one used"),),
        no_line="no ntp source-interface {interface}",
        group=NTP_GROUP,
        help="Remove needs the same interface.",
    ),
)

_SNMP = (
    Setting(
        "snmp_aaa_cache",
        "SNMP AAA user cache time",
        "snmp-server aaa-user cache-timeout {seconds}",
        (_num("seconds", "Seconds", 1, 86400),),
        no_line="no snmp-server aaa-user cache-timeout {seconds}",
        group=SNMP_GROUP,
        help="How long a user checked by AAA stays known to SNMP. Remove needs the same number.",
    ),
    Setting(
        "snmp_context",
        "SNMP context",
        "snmp-server context {context}[ instance {instance}][ vrf {vrf}][ topology {topology}]",
        (
            Field("context", "Context", "name"),
            Field("instance", "Protocol instance", "name", optional=True),
            Field("vrf", "VRF", "name", optional=True, hint="A VRF's name"),
            Field("topology", "Topology", "name", optional=True),
        ),
        no_line="no snmp-server context {context}[ instance {instance}][ vrf {vrf}]"
        "[ topology {topology}]",
        group=SNMP_GROUP,
        help="Maps an SNMP context to a protocol instance, a VRF or a topology. Remove needs "
        "the same values.",
    ),
    Setting(
        "snmp_counter_cache",
        "SNMP counter cache",
        "snmp-server counter cache enable",
        group=SNMP_GROUP,
        help="Interface counters are kept briefly so that many SNMP reads do not each read "
        "the hardware.",
    ),
    Setting(
        "snmp_counter_timeout",
        "SNMP counter cache time",
        "snmp-server counter cache timeout {seconds}",
        (_num("seconds", "Seconds", 1, 3600),),
        no_line="no snmp-server counter cache timeout {seconds}",
        group=SNMP_GROUP,
        help="Remove needs the same number.",
    ),
    Setting(
        "snmp_drop_engine",
        "Drop SNMP packets of an unknown engine ID",
        "snmp-server drop unknown-engine-id",
        group=SNMP_GROUP,
    ),
    Setting(
        "snmp_drop_user",
        "Drop SNMP packets of an unknown user",
        "snmp-server drop unknown-user",
        group=SNMP_GROUP,
    ),
    Setting(
        "snmp_traps",
        "SNMP traps sent",
        "snmp-server enable traps[ {trap_group}][ {trap}]",
        (
            Field(
                "trap_group",
                "Trap group",
                "name",
                optional=True,
                hint="Such as link, bgp, entity, config or snmp; empty turns on every trap",
            ),
            Field(
                "trap",
                "One trap of the group",
                "name",
                optional=True,
                hint="Such as cieLinkDown; empty turns on the whole group",
            ),
        ),
        no_line="no snmp-server enable traps[ {trap_group}][ {trap}]",
        check=_check_trap,
        group=SNMP_GROUP,
        help="Which traps the switch sends to the hosts set on the Switch admin page. Remove "
        "takes the same traps off.",
    ),
    Setting(
        "snmp_storm_rate",
        "Storm control trap rate",
        "snmp-server enable traps storm-control trap-rate {rate}",
        (_num("rate", "Traps a minute", 0, 1000),),
        no_line="no snmp-server enable traps storm-control trap-rate {rate}",
        group=SNMP_GROUP,
        help="Remove needs the same number.",
    ),
    Setting(
        "snmp_engine_id",
        "SNMP engine ID",
        "snmp-server engineID local {engine}",
        (Field("engine", "Engine ID", "text", maximum=64, hint="Hex digits with colons"),),
        no_line="no snmp-server engineID local",
        group=SNMP_GROUP,
        warning="SNMPv3 users made with the old engine ID stop working: make them again.",
    ),
    Setting(
        "snmp_enforce_priv",
        "SNMP: require privacy for every user",
        "snmp-server globalEnforcePriv",
        group=SNMP_GROUP,
        help="Every SNMPv3 request must be encrypted.",
    ),
    Setting(
        "snmp_local_vrf",
        "SNMP local VRF",
        "snmp-server local use-vrf {vrf}",
        (_VRF_NAME,),
        no_line="no snmp-server local use-vrf {vrf}",
        group=SNMP_GROUP,
        help="The VRF SNMP requests to the switch are accepted in. Remove needs the same VRF.",
    ),
    Setting(
        "snmp_community_map",
        "SNMP community to context",
        "snmp-server mib community-map {community} context {context}",
        (Field("community", "Community", "name"), Field("context", "Context", "name")),
        no_line="no snmp-server mib community-map {community} context {context}",
        group=SNMP_GROUP,
        help="Reads under this community come from this context. Remove needs the same two.",
    ),
    Setting(
        "snmp_packetsize",
        "SNMP packet size",
        "snmp-server packetsize {bytes}",
        (_num("bytes", "Bytes", 484, 17382),),
        no_line="no snmp-server packetsize {bytes}",
        group=SNMP_GROUP,
        help="Remove needs the same number.",
    ),
    Setting(
        "snmp_protocol",
        "SNMP protocol",
        "snmp-server protocol enable",
        group=SNMP_GROUP,
        help="Turns the SNMP protocol on or off; it is on by default.",
    ),
    Setting(
        "snmp_source",
        "SNMP source interface",
        "snmp-server source-interface {kind} {interface}",
        (
            _pick("kind", "For", ("informs", "traps")),
            Field("interface", "Interface", "ifname", hint="Its address is the one used"),
        ),
        no_line="no snmp-server source-interface {kind} {interface}",
        group=SNMP_GROUP,
        help="The interface whose address the switch's informs or traps come from. Remove "
        "needs the same interface.",
    ),
    Setting(
        "snmp_shutdown",
        "SNMP may restart the switch",
        "snmp-server system-shutdown",
        group=SNMP_GROUP,
        help="An SNMP set may make the switch shut down.",
        warning="A host that can write SNMP could then restart the switch.",
    ),
    Setting(
        "snmp_tcp",
        "SNMP over TCP",
        "snmp-server tcp-session[ {auth}]",
        (_flag("auth", "Only for authenticated users", "auth"),),
        no_line="no snmp-server tcp-session[ {auth}]",
        group=SNMP_GROUP,
        help="Remove needs the same choice.",
    ),
    Setting(
        "snmp_user",
        "SNMPv3 user",
        "snmp-server user {name}[ {group}][ auth {auth} {auth_password}][ priv {priv}]"
        "[ priv aes-128 {priv_aes}][ {localized}][ engineID {engine}][ use-ipv4acl {acl4}]"
        "[ use-ipv6acl {acl6}][ {enforce}]",
        (
            Field("name", "User", "name"),
            Field("group", "Role", "name", optional=True, hint="Such as network-operator"),
            Field(
                "auth", "Authentication", "choice", choices=("md5", "sha", "sha-256"), optional=True
            ),
            _secret("auth_password", "Authentication password", optional=True),
            _secret("priv", "Privacy password (DES)", optional=True),
            _secret("priv_aes", "Privacy password (AES-128)", optional=True),
            Field(
                "localized",
                "Password form",
                "choice",
                choices=("localizedkey", "localizedV2key"),
                optional=True,
                hint="Only when the password is already a localized key",
            ),
            Field("engine", "Engine ID", "text", maximum=64, optional=True),
            Field("acl4", "IPv4 ACL", "name", optional=True),
            Field("acl6", "IPv6 ACL", "name", optional=True),
            _flag("enforce", "Require privacy", "enforcePriv"),
        ),
        no_line="no snmp-server user {name}",
        check=_check_priv,
        group=SNMP_GROUP,
        help="An SNMPv3 user. Remove deletes the user by name. The passwords are never shown back.",
    ),
)

_SFLOW = (
    Setting(
        "sflow_poll",
        "sFlow counter poll interval",
        "sflow counter-poll-interval {seconds}",
        (_num("seconds", "Seconds", 0, None, "How often port counters are sent; 0 stops them"),),
        no_line="no sflow counter-poll-interval",
        group=SFLOW_GROUP,
    ),
    Setting(
        "sflow_extended",
        "sFlow extended switch data",
        "sflow extended switch",
        group=SFLOW_GROUP,
        help="Samples also carry the VLAN and priority the switch saw.",
    ),
    Setting(
        "sflow_datagram",
        "sFlow largest datagram",
        "sflow max-datagram-size {bytes}",
        (_num("bytes", "Bytes", 200, 9000),),
        no_line="no sflow max-datagram-size",
        group=SFLOW_GROUP,
    ),
    Setting(
        "sflow_sampled",
        "sFlow largest sampled size",
        "sflow max-sampled-size {bytes}",
        (_num("bytes", "Bytes", 64, 256, "How much of a sampled packet is sent"),),
        no_line="no sflow max-sampled-size",
        group=SFLOW_GROUP,
    ),
)

_DIAGNOSTICS = (
    Setting(
        "diag_bootup",
        "Boot-up diagnostics level",
        "diagnostic bootup level {level}",
        (_pick("level", "Level", ("bypass", "complete", "minimal")),),
        no_line="no diagnostic bootup level",
        group=DIAGNOSTIC_GROUP,
        help="How many diagnostic tests run when the switch starts.",
    ),
    Setting(
        "diag_monitor",
        "Health monitoring test",
        "diagnostic monitor module {module} test {test}",
        (
            _num("module", "Module", 1, 30),
            Field("test", "Test", "name", hint="A test's name or number, or all"),
        ),
        no_line="no diagnostic monitor module {module} test {test}",
        group=DIAGNOSTIC_GROUP,
        help="Run a health-monitoring test while the switch works. Remove needs the same "
        "module and test.",
    ),
    Setting(
        "diag_interval",
        "Health monitoring interval",
        "diagnostic monitor interval module {module} test {test} hour {hour} min {minute} "
        "second {second}",
        (
            _num("module", "Module", 1, 30),
            Field("test", "Test", "name", hint="A test's name or number, or all"),
            _num("hour", "Hours", 0, 23),
            _num("minute", "Minutes", 0, 59),
            _num("second", "Seconds", 0, 59),
        ),
        no_line="no diagnostic monitor interval module {module} test {test}",
        group=DIAGNOSTIC_GROUP,
        help="How often a health-monitoring test runs.",
    ),
    Setting(
        "diag_syslog",
        "Log health monitoring failures",
        "diagnostic monitor syslog",
        group=DIAGNOSTIC_GROUP,
    ),
    Setting(
        "icam_entries",
        "ICAM: watch ACL entries",
        "icam monitor entries acl[ module {module}][ inst {inst}]",
        (
            _num("module", "Module", 1, 30, optional=True),
            _num("inst", "Instance", 0, 15, optional=True),
        ),
        no_line="no icam monitor entries acl[ module {module}][ inst {inst}]",
        check=_check_module_inst,
        group=DIAGNOSTIC_GROUP,
        help="ICAM watches how full the ACL entry tables are. Remove needs the same module "
        "and instance.",
    ),
    Setting(
        "icam_interval",
        "ICAM: how often it looks",
        "icam monitor interval {hours} history {history}",
        (
            _num("hours", "Interval (hours)", 1, 24),
            _num("history", "History kept (hours)", 168, 1344),
        ),
        no_line="no icam monitor interval",
        group=DIAGNOSTIC_GROUP,
    ),
    Setting(
        "icam_resource",
        "ICAM: watch a TCAM",
        "icam monitor resource {resource}[ module {module}][ inst {inst}]",
        (
            _pick("resource", "Table", ("acl-tcam", "fib-tcam")),
            _num("module", "Module", 1, 30, optional=True),
            _num("inst", "Instance", 0, 15, optional=True),
        ),
        no_line="no icam monitor resource {resource}[ module {module}][ inst {inst}]",
        check=_check_module_inst,
        group=DIAGNOSTIC_GROUP,
        help="ICAM watches how full a forwarding table is. Remove needs the same values.",
    ),
    Setting(
        "icam_scale",
        "ICAM: scale limit",
        "icam monitor scale {item} limit {limit}",
        (
            _pick("item", "What it counts", _ICAM_SCALES),
            _num("limit", "Limit", 1, None, "The most the switch is meant to hold"),
        ),
        no_line="no icam monitor scale {item} limit {limit}",
        group=DIAGNOSTIC_GROUP,
        help="The number of entries ICAM treats as full for one kind of entry. Remove needs "
        "the same limit.",
    ),
    Setting(
        "icam_scale_threshold",
        "ICAM: scale alarm levels",
        "icam monitor scale threshold info {info} warning {warning} critical {critical}",
        (
            _num("info", "Information at (percent)", 1, 100),
            _num("warning", "Warning at (percent)", 1, 100),
            _num("critical", "Critical at (percent)", 1, 100),
        ),
        no_line="no icam monitor scale threshold info {info} warning {warning} critical {critical}",
        group=DIAGNOSTIC_GROUP,
        help="Remove needs the same three numbers.",
    ),
    Setting(
        "icam_system",
        "ICAM: watch the system",
        "icam monitor system[ threshold info {info} warning {warning} critical {critical}]",
        (
            _num("info", "Information at (percent)", 1, 100, optional=True),
            _num("warning", "Warning at (percent)", 1, 100, optional=True),
            _num("critical", "Critical at (percent)", 1, 100, optional=True),
        ),
        no_line="no icam monitor system",
        group=DIAGNOSTIC_GROUP,
        check=lambda values: _all_or_none(values, ("info", "warning", "critical")),
        help="ICAM watches the system's own resources. Give the three alarm levels, or none "
        "for the switch's own.",
    ),
)


def _all_or_none(values: dict[str, str], names: tuple[str, ...]) -> None:
    if 0 < sum(bool(values[name]) for name in names) < len(names):
        raise ValueError("Fill in all three alarm levels or none")


EVENT_MANAGER_KEYS = frozenset({"event_policy"})

_OTHER = (
    Setting(
        "archive",
        "Configuration archive",
        "archive",
        group=OTHER_GROUP,
        help="Makes the archive its settings below belong to. Remove deletes the archive.",
    ),
    Setting(
        "analytics_cluster",
        "Analytics cluster",
        "analytics cluster {name}[ vrf {vrf}][ srcIf {interface}]",
        (
            Field("name", "Name", "name"),
            Field("vrf", "VRF", "usevrf", optional=True),
            Field("interface", "Source interface", "ifname", optional=True),
        ),
        no_line="no analytics cluster {name}",
        group=OTHER_GROUP,
        help="Where the switch sends its analytics data to be kept together. Remove needs "
        "only the name.",
    ),
    Setting(
        "event_policy",
        "EEM policy file",
        "event manager policy {file}",
        (Field("file", "File", "flashfile", placeholder="policy.tcl"),),
        removable=False,
        group=OTHER_GROUP,
        help="Registers a policy script kept on the switch's bootflash. Needs the stored admin "
        "login.",
    ),
    Setting(
        "private_vlan_sync",
        "Apply private VLAN changes",
        "private-vlan synchronize",
        removable=False,
        config=False,
        group=OTHER_GROUP,
        help="Makes the switch apply the private VLAN changes it holds back.",
    ),
)

MONITOR_SETTINGS = (*_LOGGING, *_NTP, *_SNMP, *_SFLOW, *_DIAGNOSTICS, *_OTHER)

# ---- places ---------------------------------------------------------------------


_ARCHIVE = Scope(
    key="archive",
    label="Configuration archive",
    ident=(),
    enter=("archive",),
    help="How the switch keeps copies of its configuration. Turn on the archive above first.",
    settings=(
        Setting(
            "archive_period",
            "Archive every",
            "time-period {minutes}",
            (_num("minutes", "Minutes", 1, None),),
            no_line="no time-period",
            group="Archive",
            help="A copy is kept this often.",
        ),
        Setting(
            "archive_write",
            "Archive on every save",
            "write-memory",
            group="Archive",
            help="A copy is kept whenever the configuration is saved.",
        ),
        Setting(
            "archive_now",
            "Keep a copy now",
            "archive config",
            removable=False,
            config=False,
            group="Archive",
        ),
    ),
)

_VRF_ONLY = (
    Setting(
        "vrf_permit",
        "Permit another VRF",
        "permit vrf {name}",
        (Field("name", "VRF", "name"),),
        no_line="no permit vrf {name}",
        group="VRF",
        help="Lets the named VRF use this one. Remove needs the same VRF.",
    ),
    Setting(
        "vrf_vpn_id",
        "VPN ID",
        "vpn id {vpn}",
        (Field("vpn", "VPN ID", "text", maximum=20, hint="Written 0000ff:1234"),),
        no_line="no vpn id",
        group="VRF",
        help="The VRF's RFC 2685 VPN identifier.",
    ),
)

# The VRF-level lines of the settings that Switch-wide settings has at the top level (#161): the
# same lines, typed inside ``vrf context``.
_VRF_SHARED = (
    "auto_discard",
    "domain_list",
    "igmp_ssm_translate",
    "mld_ssm_translate",
    "icmp_mld_ssm_translate",
    "mcast_rpf_select",
    "v6_multipath",
    "reflect_mode",
    "reflect_mode_range",
    "reflect_source",
    "reflect_destination",
)


_VRF = Scope(
    key="vrf",
    label="VRF settings",
    ident=(_CONTEXT,),
    enter=("vrf context {context}",),
    help="Settings that belong to one VRF: the same lines as the whole-switch settings, typed "
    "inside the VRF, and its permitted VRFs and VPN ID.",
    settings=(*_VRF_ONLY, *(s for s in MORE_SETTINGS if s.key in _VRF_SHARED)),
)


_MAXIMUM_ROUTES = Setting(
    "maximum_routes",
    "Most routes",
    "maximum routes {limit}[ {threshold}][ reinstall {reinstall}][ {warning}]",
    (
        _num("limit", "Routes", 1, None),
        _num("threshold", "Warn at (percent)", 1, 100, optional=True),
        _num("reinstall", "Take routes again at (percent)", 1, 100, optional=True),
        _flag("warning", "Only warn", "warning-only"),
    ),
    no_line="no maximum routes {limit}",
    check=_check_routes,
    group="Routes",
    help="The most routes the VRF's table takes. Past it the switch warns, or stops taking "
    "routes. Remove needs the same number.",
)


def _vrf_af(af: str) -> Scope:
    return Scope(
        key=f"vrf_{af}",
        label=f"VRF routes ({'IPv4' if af == 'ipv4' else 'IPv6'})",
        ident=(_CONTEXT,),
        enter=("vrf context {context}", f"address-family {af} unicast"),
        help=f"How many {'IPv4' if af == 'ipv4' else 'IPv6'} routes a VRF may hold.",
        settings=(_MAXIMUM_ROUTES,),
    )


_VRF_V4 = _vrf_af("ipv4")
_VRF_V6 = _vrf_af("ipv6")

_PROFILE_NAME = Field("name", "Name", "name")
_PORT_PROFILE = Scope(
    key="port_profile",
    label="Port profile",
    ident=(
        _PROFILE_NAME,
        Field(
            "kind",
            "Type",
            "choice",
            choices=("ethernet", "port-channel", "interface-vlan"),
            optional=True,
            hint="Empty for a profile made without a type",
        ),
    ),
    enter=("port-profile[ type {kind}] {name}",),
    help="A set of port lines applied to many ports at once. Make the profile above first.",
    settings=(
        Setting(
            "profile_max_ports",
            "Most ports",
            "max-ports {ports}",
            (_num("ports", "Ports", 1, 1024),),
            no_line="no max-ports",
            group="Profile",
            help="How many ports the profile may be applied to.",
        ),
        Setting(
            "profile_enabled",
            "Profile enabled",
            "state enabled",
            group="Profile",
            help="Set turns the profile on; its lines then reach the ports it is applied to.",
        ),
    ),
)

_PACKET_DROP = Scope(
    key="packet_drop",
    label="Packet-drop profile",
    ident=(),
    enter=("hardware profile packet-drop",),
    help="Which packet drops the switch records, and from which ports. Not tried on a switch.",
    settings=(
        Setting(
            "drop_egress",
            "Trigger on egress admission drops",
            "drop-trigger egress-admission",
            group="Triggers",
        ),
        Setting(
            "drop_ingress",
            "Trigger on ingress admission drops",
            "drop-trigger ingress-admission",
            group="Triggers",
        ),
        Setting("drop_wred", "Trigger on WRED drops", "drop-trigger wred", group="Triggers"),
        Setting(
            "drop_sampling",
            "Packets kept around a drop",
            "sampling-rate pre-trigger {pre} post-trigger {post}",
            (
                _num("pre", "Before the drop", 1, 16),
                _num("post", "After the drop", 1, 16),
            ),
            no_line="no sampling-rate pre-trigger {pre} post-trigger {post}",
            group="Triggers",
            help="Remove needs the same two numbers.",
        ),
        Setting(
            "drop_source_egress",
            "Watch an egress interface",
            "source egress interface {interface}",
            (Field("interface", "Interface", "ifname"),),
            no_line="no source egress interface {interface}",
            group="Sources",
        ),
        Setting(
            "drop_source_ingress",
            "Watch an ingress interface",
            "source ingress interface {interface}",
            (Field("interface", "Interface", "ifname"),),
            no_line="no source ingress interface {interface}",
            group="Sources",
        ),
        Setting(
            "drop_source_queue",
            "Watch an interface's unicast queue",
            "source unicast-queue interface {interface} qos-group {group}",
            (
                Field("interface", "Interface", "ifname"),
                _num("group", "QoS group", 0, 7),
            ),
            no_line="no source unicast-queue interface {interface} qos-group {group}",
            group="Sources",
            help="Remove needs the same interface and QoS group.",
        ),
    ),
)

MONITOR_SCOPES = (_ARCHIVE, _VRF, _VRF_V4, _VRF_V6, _PORT_PROFILE, _PACKET_DROP)


# ---- reading the places back --------------------------------------------------------------


def _vrf_blocks(config: str) -> list[tuple[str, list[str], dict[str, list[str]]]]:
    """Each ``vrf context NAME`` of the configuration: its name, the lines directly under it
    and, per address family (ipv4, ipv6), the lines under its ``address-family`` line."""
    blocks: list[tuple[str, list[str], dict[str, list[str]]]] = []
    family = ""
    for raw in config.splitlines():
        line = raw.strip()
        if not line or line.startswith("!"):
            continue
        indent = len(raw) - len(raw.lstrip())
        if indent == 0:
            family = ""
            if line.startswith("vrf context "):
                blocks.append((line.removeprefix("vrf context ").strip(), [], {}))
            else:
                blocks.append(("", [], {}))
        elif blocks and blocks[-1][0]:
            _, direct, families = blocks[-1]
            parts = line.split()
            if parts[:1] == ["address-family"] and len(parts) > 1:
                family = parts[1]
                families.setdefault(family, [])
            elif family and indent > 2:
                families[family].append(line)
            else:
                family = ""
                direct.append(line)
    return [block for block in blocks if block[0]]


def monitor_instances(config: str | None) -> tuple[Instance, ...]:
    """The places of this module that ``config`` (``show running-config`` text; None: not
    read) has lines for: the archive, each VRF and its address families, each port profile and
    the packet-drop profile, with the settings they have. A place with nothing set is not
    listed: its form is shown without values."""
    text = config or ""
    instances: list[Instance] = []
    for header, kids in config_sections(text):
        if header == "archive":
            instances.append(
                Instance("archive", {}, _ARCHIVE.label, (), found_values(_ARCHIVE.settings, kids))
            )
        elif header == "hardware profile packet-drop":
            values = found_values(_PACKET_DROP.settings, kids)
            instances.append(Instance("packet_drop", {}, _PACKET_DROP.label, (), values))
        elif header.startswith("port-profile "):
            words = header.split()[1:]
            kind = words[1] if words[:1] == ["type"] and len(words) > 2 else ""
            name = words[-1]
            ident = {"name": name, **({"kind": kind} if kind else {})}
            values = found_values(_PORT_PROFILE.settings, kids)
            instances.append(Instance("port_profile", ident, f"Port profile {name}", (), values))
    for name, direct, families in _vrf_blocks(text):
        values = found_values(_VRF.settings, direct)
        instances.append(Instance("vrf", {"context": name}, f"VRF {name}", (), values))
        for scope in (_VRF_V4, _VRF_V6):
            lines = families.get(scope.key.removeprefix("vrf_"), [])
            if lines:
                values = found_values(scope.settings, lines)
                instances.append(
                    Instance(scope.key, {"context": name}, f"{scope.label} {name}", (), values)
                )
    return tuple(instances)
