"""The rest of the Switch-wide settings page: every switch-wide configuration command
the switch lists that no other NXray page sends (#161).

The commands come from ``show cli list recurse`` in configuration mode on cisco-25gb
(N9K-C92160YC-X, NX-OS 9.3(16), read 2026-12-13), each form with its ``no`` form. Each
setting below is one command, or one family of commands that take no value and differ in
a word or two (the packet checks of ``hardware ip verify``, the event-history buffers of
one process), offered as a list to pick from. The page reads the lines back from ``show
running-config`` with ``protocols.find_setting_lines``, from these templates.

None of these lines was typed on a switch: the switch is in production and nearly every
one changes how all its ports forward, how its hardware is carved up, or what it loads at
the next restart. Each carries a warning where it can cut traffic or needs a restart; a
line the switch refuses is shown with the switch's own reason. Left out on purpose: the
options of each command beyond its main form (#175 lists them), the switch's own
supervisor and FEX options (this switch has neither), and these forms the listing gives
without the values they take: ``boot mode docker_cluster dhcp``, the second number of
``xml server timeout`` and ``hardware rate-limiter <name>`` for a name of one's own.

The switch lists ``hardware rate-limiter``, ``platform rate-limiter``, ``hardware qos mac
ipg``, ``platform qos mac ipg`` and the nodrop threshold lines only in their ``no`` forms;
the set lines here are those forms without the ``no``.

Boot lines need the stored admin login: NXray's broad role refuses every ``boot`` line
(``port_changes._DENIED_CONFIG``), so the route refuses them earlier with a sentence that
says so (``BOOT_SETTINGS``).
"""

from __future__ import annotations

import re
from collections.abc import Callable

from app.protocols import Field, Setting, check_value

# ---- fields used by many settings ----------------------------------------------

SIZES = ("small", "medium", "large", "disabled")
_MODULE = Field("module", "Module", "int", 1, 32, optional=True, hint="Empty: every module")
_INTERFACE = Field("interface", "Interface", "ifname", hint="Its address is the one used")
_USE_VRF = Field("vrf", "VRF", "usevrf", optional=True, hint="Where the interface is")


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


def _flag(name: str, word: str) -> Field:
    return Field(name, word, "flag", choices=(word,))


def _name(name: str = "name", label: str = "Name", hint: str = "") -> Field:
    return Field(name, label, "name", hint=hint)


def _toggles(
    key: str,
    label: str,
    prefix: str,
    words: tuple[str, ...],
    group: str,
    help: str = "",
    warning: str = "",
) -> Setting:
    """One setting for a family of lines that take no value: ``<prefix> <word>``, the
    word picked from a list. Remove sends the ``no`` form of the word picked."""
    return Setting(
        key,
        label,
        f"{prefix} {{option}}",
        (_pick("option", "Which", words),),
        group=group,
        help=help or "Set turns the one picked on, Remove turns it off again.",
        warning=warning,
    )


# ---- checks that one field alone cannot make ------------------------------------

_COMMUNITY_WORDS = ("internet", "local-AS", "no-advertise", "no-export", "graceful-shutdown")
_COMMUNITY = re.compile(r"^[0-9]{1,5}:[0-9]{1,5}$")


def _check_communities(values: dict[str, str]) -> None:
    """Communities written aa:nn, or the well-known words, separated by spaces."""
    for word in values["communities"].split():
        if word in _COMMUNITY_WORDS:
            continue
        match = _COMMUNITY.fullmatch(word)
        if match is None or any(int(part) > 65535 for part in word.split(":")):
            raise ValueError(
                f"Communities: {word!r} is not aa:nn (each half 0 to 65535) or one of "
                + ", ".join(_COMMUNITY_WORDS)
            )


def _check_all_or_number(
    name: str, label: str, low: int, high: int
) -> Callable[[dict[str, str]], None]:
    def check(values: dict[str, str]) -> None:
        value = values[name]
        if value == "all":
            return
        if not value.isdigit() or not low <= int(value) <= high:
            raise ValueError(f"{label} is all or a number from {low} to {high}")

    return check


def _check_peak_classes(values: dict[str, str]) -> None:
    """none, or classes and ranges 0 to 7 (1,3-5)."""
    value = values["classes"]
    if value == "none":
        return
    check_value(Field("classes", "Classes", "numlist", 0, 7), value)


def _check_reflect_from(values: dict[str, str]) -> None:
    """all, or one interface."""
    if values["source"] != "all":
        check_value(Field("source", "From", "ifname"), values["source"])


def _check_binding_time(values: dict[str, str]) -> None:
    value = values["time"]
    if value != "infinite" and not (value.isdigit() and 1 <= int(value) <= 86400):
        raise ValueError("Time is infinite or a number of seconds from 1 to 86400")


_PORT_GROUPS = tuple(f"{n}-{n + 3}" for n in range(1, 48, 4))


def _check_port_groups(values: dict[str, str]) -> None:
    groups = values["groups"].split()
    if not groups or any(g not in _PORT_GROUPS for g in groups) or len(set(groups)) < len(groups):
        raise ValueError("Port groups are some of " + " ".join(_PORT_GROUPS) + ", each once")


_BRIDGE_RANGES = {
    "priority": (0, 61440),
    "hello-time": (1, 10),
    "forward-time": (4, 30),
    "max-age": (6, 40),
}


def _check_bridge_value(values: dict[str, str]) -> None:
    low, high = _BRIDGE_RANGES[values["param"]]
    if not low <= int(values["value"]) <= high:
        raise ValueError(f"{values['param']} is from {low} to {high}")


def _check_pause_timeout(values: dict[str, str]) -> None:
    if values.get("timeout") and values["kind"] == "pause" and int(values["timeout"]) > 500:
        raise ValueError("A pause timeout is from 100 to 500 milliseconds")


# ---- the settings, by group ------------------------------------------------------

_LLDP = (
    Setting(
        "lldp_timer",
        "LLDP send interval",
        "lldp timer {seconds}",
        (_num("seconds", "Seconds", 1, 254, "Default 30"),),
        no_line="no lldp timer {seconds}",
        group="LLDP",
        help="How often the switch sends LLDP on each port. Remove needs the same number.",
    ),
    Setting(
        "lldp_holdtime",
        "LLDP hold time",
        "lldp holdtime {seconds}",
        (_num("seconds", "Seconds", 1, 255, "Default 120"),),
        no_line="no lldp holdtime {seconds}",
        group="LLDP",
        help="How long neighbours keep what this switch sent. Remove needs the same number.",
    ),
    Setting(
        "lldp_reinit",
        "LLDP restart delay",
        "lldp reinit {seconds}",
        (_num("seconds", "Seconds", 1, 10, "Default 2"),),
        no_line="no lldp reinit {seconds}",
        group="LLDP",
        help="How long a port waits before starting LLDP again. Remove needs the same number.",
    ),
    Setting(
        "lldp_portid",
        "LLDP port ID kind",
        "lldp portid-subtype {subtype}",
        (_num("subtype", "Subtype", 0, 1, "0 is the default"),),
        no_line="no lldp portid-subtype {subtype}",
        group="LLDP",
        help="What the switch sends as each port's ID. Remove needs the same number.",
    ),
    Setting("lldp_multi", "Several LLDP neighbours per port", "lldp multi-neighbor", group="LLDP"),
    Setting(
        "lldp_port_channel",
        "LLDP on port-channels",
        "lldp port-channel",
        group="LLDP",
        help="Sends LLDP on each port-channel as well as on its member ports.",
    ),
    Setting(
        "lldp_tlv_off",
        "Left out of LLDP messages",
        "no lldp tlv-select {tlv}",
        (
            _pick(
                "tlv",
                "Information",
                (
                    "system-name",
                    "system-description",
                    "system-capabilities",
                    "port-description",
                    "port-vlan",
                    "management-address",
                    "management-address v4",
                    "management-address v6",
                    "dcbxp",
                    "power-management",
                    "four-wire-power-management",
                ),
            ),
        ),
        no_line="lldp tlv-select {tlv}",
        group="LLDP",
        help="Every kind is sent by default. Set leaves the one picked out; Remove sends it again.",
        button="Leave out",
    ),
)

_CDP = (
    Setting(
        "cdp_timer",
        "CDP send interval",
        "cdp timer {seconds}",
        (_num("seconds", "Seconds", 5, 254, "Default 60"),),
        no_line="no cdp timer {seconds}",
        group="CDP",
        help="Remove needs the same number.",
    ),
    Setting(
        "cdp_holdtime",
        "CDP hold time",
        "cdp holdtime {seconds}",
        (_num("seconds", "Seconds", 10, 255, "Default 180"),),
        no_line="no cdp holdtime {seconds}",
        group="CDP",
        help="How long neighbours keep what this switch sent. Remove needs the same number.",
    ),
    Setting(
        "cdp_version",
        "CDP version sent",
        "cdp advertise {version}",
        (_pick("version", "Version", ("v2", "v1"), "Default v2"),),
        no_line="no cdp advertise",
        group="CDP",
    ),
    Setting(
        "cdp_device_id",
        "CDP device ID",
        "cdp format device-id {format}",
        (_pick("format", "Sent as", ("system-name", "serial-number", "mac-address")),),
        no_line="no cdp format device-id {format}",
        group="CDP",
        help="What the switch sends as its name in CDP.",
    ),
)

_LOAD_FIELDS = (
    "mac",
    "ip",
    "l4port",
    "ip-l4port",
    "ip-vlan",
    "ip-l4port-vlan",
    "ip-gre",
    "inner-header",
    "gtpu",
    "mac-ip-l4port-vlan",
)
_ETHERNET_METHODS = (
    "source-dest-ip",
    "source-dest-ip-only",
    "source-ip",
    "destination-ip",
    "source-dest-mac",
    "source-mac",
    "destination-mac",
    "source-dest-port",
    "source-dest-port-only",
    "source-port",
    "destination-port",
    "source-dest-ip-gre",
    "source-ip-gre",
    "destination-ip-gre",
)
_MOVES_FLOWS = (
    "Flows can move to other member ports of every port-channel, which can briefly reorder packets."
)

_PORT_CHANNELS = (
    Setting(
        "pc_load_balance",
        "Port-channel load balancing",
        "port-channel load-balance {direction} {fields}[ rotate {rotate}][ {concatenation}]"
        "[ {symmetric}]",
        (
            _pick("direction", "Addresses", ("src-dst", "src", "dst")),
            _pick("fields", "Fields", _LOAD_FIELDS),
            _num("rotate", "Rotate", 0, 63, "Hash rotation", optional=True),
            _flag("concatenation", "concatenation"),
            _flag("symmetric", "symmetric"),
        ),
        no_line="no port-channel load-balance",
        group="Port-channels",
        help="Which parts of a packet pick the member port it leaves on. Remove goes back to "
        "the default.",
        warning=_MOVES_FLOWS,
    ),
    Setting(
        "pc_load_balance_ethernet",
        "Port-channel load balancing (ethernet form)",
        "port-channel load-balance ethernet {method}[ {symmetric}]",
        (_pick("method", "Method", _ETHERNET_METHODS), _flag("symmetric", "symmetric")),
        no_line="no port-channel load-balance ethernet",
        group="Port-channels",
        warning=_MOVES_FLOWS,
    ),
    Setting(
        "pc_load_balance_internal",
        "Port-channel internal hashing",
        "port-channel load-balance internal {mode}",
        (
            _pick(
                "mode", "Mode", ("rtag7", "rtag7 murmur", "rtag7 local_crc", "dlb", "dynamic-pin")
            ),
        ),
        no_line="no port-channel load-balance internal {mode}",
        group="Port-channels",
        warning=_MOVES_FLOWS,
    ),
    Setting(
        "pc_resilient",
        "Resilient port-channel hashing",
        "port-channel load-balance resilient",
        group="Port-channels",
        help="Keeps flows on their member port when another member goes down.",
    ),
    Setting(
        "pc_hash_distribution",
        "Port-channel hash distribution",
        "port-channel hash-distribution {mode}",
        (_pick("mode", "Mode", ("adaptive", "fixed")),),
        no_line="no port-channel hash-distribution",
        group="Port-channels",
        warning=_MOVES_FLOWS,
    ),
    Setting(
        "pc_fast_convergence",
        "Port-channel fast convergence",
        "port-channel fast-convergence",
        group="Port-channels",
    ),
    Setting(
        "pc_load_defer",
        "Port-channel load defer time",
        "port-channel load-defer {seconds}",
        (_num("seconds", "Seconds", 1, 1800, "Default 120"),),
        no_line="no port-channel load-defer",
        group="Port-channels",
        help="How long a port-channel set to load-defer waits before sending on a new member.",
    ),
    Setting(
        "pc_scale_fanout",
        "Port-channel scale fan-out",
        "port-channel scale-fanout",
        group="Port-channels",
    ),
    Setting(
        "lacp_system_mac",
        "LACP system MAC address",
        "lacp system-mac {mac}[ role {role}]",
        (
            Field("mac", "MAC address", "mac", placeholder="0200.0000.0001"),
            Field("role", "Role", "choice", choices=("primary", "secondary"), optional=True),
        ),
        no_line="no lacp system-mac",
        group="Port-channels",
        warning="Every LACP port-channel negotiates again with the new address, which drops "
        "its traffic for a few seconds.",
    ),
)

_HOSTS = (
    Setting(
        "ip_host",
        "Host name (IPv4)",
        "ip host {name} {address}",
        (_name("name", "Host name"), Field("address", "Address", "ipv4")),
        no_line="no ip host {name} {address}",
        group="Host names and DNS",
        help="A name the switch knows without asking a DNS server. Set adds one; Remove "
        "needs the same name and address.",
    ),
    Setting(
        "ipv6_host",
        "Host name (IPv6)",
        "ipv6 host {name} {address}",
        (_name("name", "Host name"), Field("address", "Address", "ipv6")),
        no_line="no ipv6 host {name} {address}",
        group="Host names and DNS",
        help="Set adds one; Remove needs the same name and address.",
    ),
    Setting(
        "domain_list",
        "Domain search list",
        "ip domain-list {domain}",
        (Field("domain", "Domain", "domain", placeholder="example.net"),),
        group="Host names and DNS",
        help="Domains tried after a short name, in the order added. Set adds one.",
    ),
)


# How the help text names each service.
_SERVICE_NAMES = {
    "ftp": "FTP",
    "tftp": "TFTP",
    "ssh": "SSH",
    "telnet": "Telnet",
    "radius": "RADIUS",
}


def _source(key: str, label: str, service: str, vrf: bool = True) -> Setting:
    fields = (_INTERFACE, _USE_VRF) if vrf else (_INTERFACE,)
    tail = "[ vrf {vrf}]" if vrf else ""
    return Setting(
        key,
        label,
        f"ip {service} source-interface {{interface}}{tail}",
        fields,
        no_line=f"no ip {service} source-interface {{interface}}{tail}"
        if vrf
        else (f"no ip {service} source-interface"),
        group="Client settings",
        help=f"The interface whose address the switch's {_SERVICE_NAMES.get(service, service)} "
        "requests come from." + (" Remove needs the same interface." if vrf else ""),
    )


_SOURCES = (
    _source("ftp_source", "FTP source interface", "ftp"),
    _source("tftp_source", "TFTP source interface", "tftp"),
    _source("ssh_source", "SSH source interface", "ssh"),
    _source("telnet_source", "Telnet source interface", "telnet"),
    _source("ping_source", "Ping source interface", "ping"),
    _source("traceroute_source", "Traceroute source interface", "traceroute"),
    _source("radius_source", "RADIUS source interface", "radius", vrf=False),
)

_IMAGE = Field(
    "image", "Image file", "flashfile", placeholder="nxos.9.3.16.bin", hint="A file on bootflash"
)
_NEXT_RESTART = (
    "The switch loads this at its next restart. A wrong or missing file leaves it at the "
    "loader prompt, where only the console reaches it."
)

# The settings that need the stored admin login (the broad role refuses ``boot``).
BOOT_SETTINGS = (
    Setting(
        "boot_nxos",
        "Boot image",
        "boot nxos bootflash:{image}[ {supervisor}]",
        (
            _IMAGE,
            Field("supervisor", "Supervisor", "choice", choices=("sup-1", "sup-2"), optional=True),
        ),
        no_line="no boot nxos",
        group="Boot",
        help="The NX-OS image the switch starts from.",
        warning=_NEXT_RESTART,
    ),
    Setting(
        "boot_system",
        "Boot system image (older form)",
        "boot system bootflash:{image}",
        (_IMAGE,),
        no_line="no boot system",
        group="Boot",
        warning=_NEXT_RESTART,
    ),
    Setting(
        "boot_kickstart",
        "Boot kickstart image (older form)",
        "boot kickstart bootflash:{image}",
        (_IMAGE,),
        no_line="no boot kickstart",
        group="Boot",
        warning=_NEXT_RESTART,
    ),
    Setting(
        "boot_aci",
        "Boot into ACI",
        "boot aci bootflash:{image}",
        (_IMAGE,),
        no_line="no boot aci",
        group="Boot",
        warning="At its next restart the switch starts the ACI image instead of NX-OS, and "
        "NX-API and NXray no longer work with it.",
    ),
    Setting(
        "boot_fex",
        "Boot image for FEX units",
        "boot fex[ bootflash:{image}]",
        (Field("image", "Image file", "flashfile", optional=True, hint="A file on bootflash"),),
        no_line="no boot fex",
        group="Boot",
    ),
    Setting(
        "boot_auto_copy",
        "Copy the boot image to the standby",
        "boot auto-copy",
        group="Boot",
    ),
    Setting(
        "boot_poap",
        "Boot with POAP every time",
        "boot poap enable",
        group="Boot",
        warning="At every restart the switch looks for its configuration on the network (POAP) "
        "instead of using its saved one.",
    ),
    Setting(
        "boot_order",
        "Boot order",
        "boot order {order}",
        (_pick("order", "Order", ("bootflash", "bootflash pxe", "pxe", "pxe bootflash")),),
        no_line="no boot order {order}",
        group="Boot",
        warning="With pxe first the switch tries to start from the network at its next restart.",
    ),
    Setting(
        "boot_mode",
        "Boot mode",
        "boot mode {mode}",
        (_pick("mode", "Mode", ("lxc", "docker_cluster")),),
        no_line="no boot mode {mode}",
        group="Boot",
        warning="Changes how NX-OS itself runs from the next restart.",
    ),
)

_CLI = (
    Setting(
        "cli_alias",
        "Command alias",
        "cli alias name {name} {command}",
        (_name("name", "Alias"), Field("command", "Command", "text", maximum=200)),
        no_line="no cli alias name {name}",
        group="Command line and clock display",
        help="A short word the switch's command line turns into a longer command.",
    ),
    Setting(
        "cli_alias_check",
        "Alias check",
        "cli alias check {mode}",
        (_pick("mode", "Mode", ("strict", "loose")),),
        no_line="no cli alias check",
        group="Command line and clock display",
    ),
    Setting(
        "cli_var",
        "Command line variable",
        "cli var name {name} {value}",
        (_name("name", "Variable"), Field("value", "Value", "text", maximum=200)),
        no_line="no cli var name {name}",
        group="Command line and clock display",
    ),
    Setting(
        "clock_format",
        "Clock format",
        "clock format {hours}",
        (_pick("hours", "Hours", ("24-hours", "12-hours")),),
        no_line="no clock format {hours}",
        group="Command line and clock display",
        help="How the switch's command line shows times.",
    ),
    Setting(
        "clock_show_zone",
        "Time zone in messages",
        "clock format show-timezone {where}",
        (_pick("where", "Where", ("syslog", "debug")),),
        no_line="no clock format show-timezone {where}",
        group="Command line and clock display",
        help="Adds the time zone to the times in log or debug messages.",
    ),
)

_SIGN_IN = (
    Setting(
        "login_block",
        "Block sign-ins after failures",
        "system login block-for {seconds} attempts {attempts} within {within}",
        (
            _num("seconds", "Block for (seconds)", 1, 65535),
            _num("attempts", "Failed attempts", 1, 65535),
            _num("within", "Within (seconds)", 1, 65535),
        ),
        no_line="no system login block-for",
        group="Sign-in protection",
        help="After that many failed sign-ins within that time, the switch refuses every "
        "sign-in for a while.",
        warning="While sign-ins are blocked NXray cannot sign in either, unless its address "
        "is allowed by a quiet-mode access list.",
    ),
    Setting(
        "login_quiet",
        "Allowed while blocked",
        "system login quiet-mode access-class {acl}",
        (_name("acl", "IPv4 ACL"),),
        no_line="no system login quiet-mode",
        group="Sign-in protection",
        help="While sign-ins are blocked, addresses this ACL permits may still sign in.",
    ),
    Setting(
        "sudo_password",
        "Ask for the password on sudo",
        "system security sudo prompt-password",
        group="Sign-in protection",
    ),
    Setting(
        "common_criteria",
        "Common Criteria mode",
        "system security compliance common-criteria",
        group="Sign-in protection",
        warning="Tightens the switch's security rules, which can refuse sign-ins and settings "
        "that work today.",
    ),
    Setting(
        "password_recovery_off",
        "Password recovery off",
        "no service password-recovery",
        no_line="service password-recovery",
        group="Sign-in protection",
        help="Set stops anyone resetting the admin password from the console; Remove allows "
        "it again.",
        warning="A lost admin password then cannot be reset: the switch has to be wiped.",
    ),
)

_SYNC = (
    _toggles(
        "cfs_distribute",
        "Configuration distribution (CFS)",
        "cfs",
        ("distribute", "eth distribute", "ipv4 distribute", "ipv6 distribute"),
        "Configuration sync and profiles",
    ),
    Setting(
        "cfs_ipv4_mcast",
        "CFS IPv4 multicast address",
        "cfs ipv4 mcast-address {address}",
        (Field("address", "Address", "ipv4", placeholder="239.255.70.83"),),
        no_line="no cfs ipv4 mcast-address",
        group="Configuration sync and profiles",
    ),
    Setting(
        "cfs_ipv6_mcast",
        "CFS IPv6 multicast address",
        "cfs ipv6 mcast-address {address}",
        (Field("address", "Address", "ipv6"),),
        no_line="no cfs ipv6 mcast-address",
        group="Configuration sync and profiles",
    ),
    Setting(
        "cfs_region",
        "CFS region",
        "cfs region {region}",
        (_num("region", "Region", 1, 200),),
        group="Configuration sync and profiles",
        help="Makes the region. Which features it holds is set inside it, not here.",
    ),
    Setting(
        "sync_peers",
        "Config-sync peer",
        "sync-peers destination {address}",
        (Field("address", "Peer address", "ipv4"),),
        no_line="no sync-peers destination",
        group="Configuration sync and profiles",
    ),
    Setting(
        "switch_profile",
        "Switch profile",
        "switch-profile {name}",
        (
            _name(),
            _pick(
                "keep",
                "On remove, keep",
                ("local-config", "all-config", "profile-only local", "profile-only all"),
                "What Remove leaves behind",
            ),
        ),
        no_line="no switch-profile {name} {keep}",
        group="Configuration sync and profiles",
        help="Makes the profile. Its lines are set inside it, not here.",
    ),
    Setting(
        "import_interface",
        "Import an interface into the switch profile",
        "import interface {interface}",
        (Field("interface", "Interface", "ifname"),),
        removable=False,
        group="Configuration sync and profiles",
    ),
    Setting(
        "import_running",
        "Import the running configuration into the switch profile",
        "import running-config[ {exclude}]",
        (_flag("exclude", "exclude interface ethernet"),),
        removable=False,
        group="Configuration sync and profiles",
    ),
    Setting(
        "apply_profile",
        "Apply a configuration profile",
        "apply profile {profile}[ include-profile {include}][ param-instance {param}]"
        "[ include-instance {instance}]",
        (
            _name("profile", "Profile"),
            Field("include", "Include profile", "name", optional=True),
            Field("param", "Parameter instance", "name", optional=True),
            Field("instance", "Include instance", "name", optional=True),
        ),
        no_line="no apply profile {profile}",
        group="Configuration sync and profiles",
    ),
    Setting(
        "include_profile",
        "Include a configuration profile",
        "include profile {profile}",
        (_name("profile", "Profile", "any: every profile"),),
        group="Configuration sync and profiles",
    ),
    Setting(
        "param_list",
        "Parameter list",
        "param-list {name}",
        (_name(),),
        group="Configuration sync and profiles",
        help="Makes the list. Its parameters are set inside it, not here.",
    ),
    Setting(
        "port_profile",
        "Port profile",
        "port-profile[ type {kind}] {name}",
        (
            Field(
                "kind",
                "Type",
                "choice",
                choices=("ethernet", "port-channel", "interface-vlan"),
                optional=True,
            ),
            _name(),
        ),
        group="Configuration sync and profiles",
        help="Makes the profile. Its lines are set inside it, not here.",
    ),
)

_RATE_LIMITERS = (
    "access-list-log",
    "span-egress",
    "layer-2 storm-control",
    "layer-2 port-security",
    "layer-2 mcast-snooping",
    "layer-2 vpc-low",
    "layer-2 l2pt",
    "layer-2 vpc-peer-gw",
    "layer-2 lisp-map-cache",
    "layer-3 ttl",
    "layer-3 control",
    "layer-3 glean",
    "f1 rl-1",
    "f1 rl-2",
    "f1 rl-3",
    "f1 rl-4",
    "f1 rl-5",
)


def _rate_limiters(word: str) -> tuple[Setting, ...]:
    other = "" if word == "hardware" else " (the same limits under the name platform)"
    return (
        Setting(
            f"{word}_rate_limit",
            f"Rate limit to the CPU{other}",
            f"{word} rate-limiter {{limiter}} {{pps}}[ module {{module}}]",
            (
                _pick("limiter", "Traffic", _RATE_LIMITERS),
                _num("pps", "Packets per second", 0, None),
                _MODULE,
            ),
            no_line=f"no {word} rate-limiter {{limiter}}",
            group="Control plane (CoPP)",
            help="How many packets of this kind may reach the switch's CPU each second. Remove "
            "goes back to the default.",
            warning="Too low a limit drops traffic the switch itself needs.",
        ),
        Setting(
            f"{word}_rate_limit_off",
            f"Rate limit off{other}",
            f"{word} rate-limiter {{limiter}} disable",
            (_pick("limiter", "Traffic", _RATE_LIMITERS),),
            group="Control plane (CoPP)",
            warning="With no limit, a flood of this traffic can overload the switch's CPU.",
        ),
    )


_COPP = (
    Setting(
        "copp_profile",
        "CoPP profile",
        "copp profile {profile}",
        (
            _pick(
                "profile",
                "Profile",
                ("strict", "moderate", "lenient", "dense"),
                "The switch starts with strict",
            ),
        ),
        no_line="no copp profile",
        group="Control plane (CoPP)",
        help="How much traffic of each kind may reach the switch's CPU. The Control-plane "
        "policing page shows the policy in use.",
        warning="The switch's control-plane policy is replaced; traffic over the new limits "
        "is dropped.",
    ),
    Setting(
        "copp_rate_limit_off",
        "CoPP rate limits off",
        "copp rate-limit disable",
        group="Control plane (CoPP)",
        warning="Nothing then limits what reaches the switch's CPU.",
    ),
    Setting(
        "control_plane_dynamic",
        "Dynamic control plane",
        "control-plane dynamic",
        removable=False,
        group="Control plane (CoPP)",
    ),
    Setting(
        "cp_class_map",
        "Control-plane class map",
        "class-map type control-plane[ {match}] {name}",
        (
            Field("match", "Match", "choice", choices=("match-any", "match-all"), optional=True),
            _name(),
        ),
        no_line="no class-map type control-plane {name}",
        group="Control plane (CoPP)",
        help="Makes or deletes the class map. Its match lines are set inside it, not here.",
    ),
    Setting(
        "cp_policy_map",
        "Control-plane policy map",
        "policy-map type control-plane {name}",
        (_name(),),
        group="Control plane (CoPP)",
        help="Makes or deletes the policy map. Its classes are set inside it, not here.",
    ),
    *_rate_limiters("hardware"),
    *_rate_limiters("platform"),
)

_QOS = (
    Setting(
        "queuing_class_map",
        "Queuing class map",
        "class-map type queuing[ {match}] {name}",
        (Field("match", "Match", "choice", choices=("match-any",), optional=True), _name()),
        no_line="no class-map type queuing {name}",
        group="QoS",
        help="Makes or deletes the class map. Its match lines are set inside it, not here.",
    ),
    Setting(
        "match_first_policy",
        "Match-first policy map",
        "policy-map match-first {name}",
        (_name(),),
        group="QoS",
        help="Makes or deletes the policy map. Its classes are set inside it, not here.",
    ),
    Setting(
        "shared_policer",
        "Shared policer",
        "qos shared-policer type qos {name} cir {cir} bps bc {bc} bytes pir {pir} bps be {be} "
        "bytes conform transmit[ exceed {exceed}][ violate {violate}]",
        (
            _name(),
            _num("cir", "Committed rate (bits/s)", 1, None),
            _num("bc", "Committed burst (bytes)", 1, None),
            _num("pir", "Peak rate (bits/s)", 1, None),
            _num("be", "Peak burst (bytes)", 1, None),
            Field(
                "exceed",
                "Over the committed rate",
                "choice",
                choices=("transmit", "drop"),
                optional=True,
            ),
            Field(
                "violate",
                "Over the peak rate",
                "choice",
                choices=("drop", "transmit"),
                optional=True,
            ),
        ),
        no_line="no qos shared-policer type qos {name}",
        group="QoS",
        help="A rate limit several classes share. Remove needs only the name.",
    ),
    Setting("qos_statistics", "QoS counters", "qos statistics", group="QoS"),
    Setting(
        "qos_policy_statistics", "QoS policy counters", "qos qos-policies statistics", group="QoS"
    ),
    Setting(
        "wrr_unicast",
        "Unicast share of bandwidth",
        "wrr unicast-bandwidth {percent}",
        (_num("percent", "Percent", 0, 100),),
        no_line="no wrr unicast-bandwidth {percent}",
        group="QoS",
        help="Remove needs the same number.",
    ),
    Setting(
        "wrr_queue_map",
        "Queue for a QoS group (WRR)",
        "wrr-queue qos-group-map {queue} {qos_group}",
        (_num("queue", "Queue", 0, None), _num("qos_group", "QoS group", 0, None)),
        group="QoS",
    ),
    Setting(
        "wred_queue_map",
        "Queue-only WRED for a QoS group",
        "wred-queue qos-group-map queue-only {qos_group}",
        (_num("qos_group", "QoS group", 0, None),),
        group="QoS",
    ),
    Setting(
        "global_buffer_wred",
        "WRED on the shared buffer",
        "congestion-control random-detect global-buffer minimum-threshold {low} {low_unit} "
        "maximum-threshold {high} {high_unit}",
        (
            _num("low", "Minimum", 1, 50000),
            _pick("low_unit", "Minimum in", ("packets", "bytes", "kbytes", "mbytes")),
            _num("high", "Maximum", 1, 50000),
            _pick("high_unit", "Maximum in", ("packets", "bytes", "kbytes", "mbytes")),
        ),
        group="QoS",
        warning="Packets start being dropped early once the shared buffer passes the minimum.",
    ),
    Setting(
        "dscp_lop",
        "DSCP for the switch's own packets",
        "ip dscp-lop {dscp}",
        (_num("dscp", "DSCP", 0, 63),),
        no_line="no ip dscp-lop",
        group="QoS",
    ),
    Setting(
        "per_ingress_mtu",
        "MTU checked per incoming port",
        "per-ingress-port-mtu-mode",
        group="QoS",
    ),
)

_TCAM_REGIONS = (
    "racl",
    "e-racl",
    "vacl",
    "e-vacl",
    "ifacl",
    "qos",
    "e-qos",
    "e-qos-lite",
    "e-ipv6-qos",
    "e-mac-qos",
    "qoslbl",
    "ipsg",
    "ipv6-racl",
    "ipv6-e-racl",
    "ipv6-sup",
    "ipv6-qos",
    "ipv6-span",
    "ipv6-span-l2",
    "pbr",
    "ipv6-pbr",
    "arpacl",
    "mcast-bidir",
    "fhs",
    "arp-storm-acl",
    "svi",
    "sup",
    "nat",
)
_RESTART = "The switch must be restarted (after Save config) before this takes effect."
_PROFILE_GROUP = "Hardware: TCAM and forwarding profiles"


def _module_all(name: str = "module") -> Field:
    return Field(name, "Module", "text", hint="all, or a module number")


_HARDWARE_PROFILES = (
    Setting(
        "tcam_region",
        "TCAM region size (hardware profile)",
        "hardware profile tcam region {region} {size}[ {double}]",
        (
            _pick("region", "Region", _TCAM_REGIONS),
            _num("size", "Entries", 0, None),
            _flag("double", "double-wide"),
        ),
        no_line="no hardware profile tcam region {region} {size}",
        group=_PROFILE_GROUP,
        help="The older form of the TCAM sizes; the ACL TCAM page sets the form this switch "
        "uses (hardware access-list tcam region). Remove needs the same size.",
        warning=_RESTART,
    ),
    Setting(
        "tcam_span_udf",
        "SPAN TCAM qualified by a UDF",
        "hardware profile tcam region {region} qualify udf {udf}",
        (_pick("region", "Region", ("span", "spanv6", "spanv6-l2")), _name("udf", "UDF")),
        group=_PROFILE_GROUP,
        warning=_RESTART,
    ),
    Setting(
        "tcam_template",
        "TCAM resource template",
        "hardware profile tcam resource template {name} ref-template {ref}",
        (_name(), _pick("ref", "Based on", ("l2-l3", "l3", "nfe", "nfe2"))),
        no_line="no hardware profile tcam resource template {name}",
        group=_PROFILE_GROUP,
        warning=_RESTART,
    ),
    Setting(
        "tcam_service_template",
        "TCAM service template",
        "hardware profile tcam resource service-template {name}",
        (_name(),),
        group=_PROFILE_GROUP,
        warning=_RESTART,
    ),
    Setting(
        "tcam_syslog",
        "TCAM use warning",
        "hardware profile tcam syslog-threshold {percent}",
        (_num("percent", "Percent full", 1, 100),),
        no_line="no hardware profile tcam syslog-threshold",
        group=_PROFILE_GROUP,
        help="Logs a message when a TCAM region is this full.",
    ),
    Setting(
        "unicast_syslog",
        "Unicast table use warning",
        "hardware profile unicast syslog-threshold {percent}",
        (_num("percent", "Percent full", 1, 100),),
        no_line="no hardware profile unicast syslog-threshold",
        group=_PROFILE_GROUP,
    ),
    Setting(
        "multicast_syslog",
        "Multicast table use warning",
        "hardware profile multicast syslog-threshold {percent}",
        (_num("percent", "Percent full", 1, 100),),
        no_line="no hardware profile multicast syslog-threshold",
        group=_PROFILE_GROUP,
    ),
    _toggles(
        "hw_profile_toggles",
        "Hardware profile switches",
        "hardware profile",
        (
            "tcam ipv6-sup-tcam match-inner",
            "tcam mcast racl-bridge",
            "disable parse-err",
            "ecmp resilient",
            "gpe-5-timer enable",
            "mpls adjacency-stats bytes",
            "mpls extended-ecmp",
            "multicast nlb",
            "multicast nlb Port-channel",
            "multicast flex-stats-enable",
            "multicast optimization disable",
            "multicast prefer-source-tree",
            "multicast prefer-source-tree eternity",
            "multicast rpf-check-optimization",
            "openflow",
            "openflow forward-pdu",
            "packet-drop",
            "pbr skip-selfip",
            "racl priority toggle",
            "statistics pstat",
            "statistics pstat peak",
            "sub-interface flex-stats",
            "svi flex-stats-enable",
            "svi-and-si flex-stats-enable",
            "tap-aggregation",
            "tap-aggregation l2drop",
            "unicast enable-host-ecmp",
            "unicast enable-host-ecmp ipv4",
            "unicast enable-host-ecmp ipv4 arp",
            "unicast enable-host-ecmp ipv6",
            "unicast enable-host-ecmp ipv6 nd",
            "unicast enable-host-ecmp arp-nd",
        ),
        _PROFILE_GROUP,
        warning="Most hardware profile lines take effect only after a restart, and some "
        "change how every port forwards.",
    ),
    Setting(
        "hw_profile_module",
        "Hardware profile for a module",
        "hardware profile {feature} module {module}",
        (
            _pick("feature", "Feature", ("acl-eg-ext", "acl-stats", "mpls", "mvpn-stats", "vxlan")),
            _module_all(),
        ),
        group=_PROFILE_GROUP,
        check=_check_all_or_number("module", "Module", 1, 32),
        warning=_RESTART,
    ),
    Setting(
        "ecmp_template",
        "ECMP template",
        "hardware profile ecmp template[ {l3vpn}] module {module}",
        (_flag("l3vpn", "l3vpn"), _num("module", "Module", 1, 32)),
        group=_PROFILE_GROUP,
        warning=_RESTART,
    ),
    Setting(
        "ecmp_auto_recovery",
        "ECMP auto-recovery threshold",
        "hardware profile ecmp auto-recovery threshold {percent}",
        (_num("percent", "Percent", 1, 100),),
        no_line="no hardware profile ecmp auto-recovery threshold",
        group=_PROFILE_GROUP,
    ),
    Setting(
        "forwarding_mode",
        "Forwarding mode",
        "hardware profile forwarding-mode {mode}",
        (_pick("mode", "Mode", ("normal", "warp", "openflow-hybrid", "openflow-only")),),
        no_line="no hardware profile forwarding-mode {mode}",
        group=_PROFILE_GROUP,
        warning=_RESTART + " The forwarding tables are carved up differently.",
    ),
    Setting(
        "front_portmode",
        "Front port mode",
        "hardware profile front portmode {mode}",
        (_pick("mode", "Mode", ("sfp-plus", "qsfp")),),
        no_line="no hardware profile front portmode",
        group=_PROFILE_GROUP,
        warning=_RESTART + " Ports change speed and some may stop working.",
    ),
    Setting(
        "portmode",
        "Port mode",
        "hardware profile portmode {mode}[ {tuple}]",
        (
            Field("mode", "Mode", "text", hint="As the switch names it, such as 48x25g+4x100g"),
            _flag("tuple", "2-tuple"),
        ),
        no_line="no hardware profile portmode",
        group=_PROFILE_GROUP,
        warning=_RESTART + " Ports change speed and some may stop working.",
    ),
    Setting(
        "ipv6_lpm_max",
        "IPv6 LPM entries",
        "hardware profile ipv6 lpm-entries maximum {entries}",
        (_num("entries", "Entries", 0, None),),
        no_line="no hardware profile ipv6 lpm-entries maximum {entries}",
        group=_PROFILE_GROUP,
        warning=_RESTART,
    ),
    Setting(
        "ipv6_alpm",
        "IPv6 ALPM carve value",
        "hardware profile ipv6 alpm carve-value {value}",
        (_num("value", "Value", 0, None),),
        no_line="no hardware profile ipv6 alpm carve-value {value}",
        group=_PROFILE_GROUP,
        warning=_RESTART,
    ),
    Setting(
        "ucast6_max",
        "IPv6 unicast table limit",
        "hardware profile ucast6 {which} {entries}",
        (
            _pick("which", "Which", ("max-limit", "lpm-65-to-127-max-limit")),
            _num("entries", "Entries", 0, None),
        ),
        no_line="no hardware profile ucast6 {which}",
        group=_PROFILE_GROUP,
        warning=_RESTART,
    ),
    Setting(
        "multicast_max",
        "Multicast table limit",
        "hardware profile multicast max-limit[ {lpm}] {entries}",
        (_flag("lpm", "lpm-entries"), _num("entries", "Entries", 0, None)),
        no_line="no hardware profile multicast max-limit",
        group=_PROFILE_GROUP,
        warning=_RESTART,
    ),
    Setting(
        "multicast_eternity_limit",
        "Multicast source-tree limit",
        "hardware profile multicast prefer-source-tree eternity limit {limit}",
        (_num("limit", "Limit", 256, 4000),),
        group=_PROFILE_GROUP,
    ),
    Setting(
        "multicast_port",
        "Multicast port for slow receivers or service reflection",
        "hardware profile multicast {use} port {port}",
        (
            _pick("use", "Use", ("slow-receiver", "service-reflect")),
            _num("port", "Port number", 1, 48),
        ),
        no_line="no hardware profile multicast {use}",
        group=_PROFILE_GROUP,
    ),
    Setting(
        "latency_monitor",
        "Latency monitor",
        "hardware profile latency monitor[ threshold-avg {average}][ threshold-max {maximum}]"
        "[ sampling {sampling}]",
        (
            _num("average", "Average threshold (ns)", 300, 2000000, optional=True),
            _num("maximum", "Maximum threshold (ns)", 300, 2000000, optional=True),
            _num("sampling", "Sampling (seconds)", 1, 30, optional=True),
        ),
        no_line="no hardware profile latency monitor",
        group=_PROFILE_GROUP,
    ),
    Setting(
        "pbr_ecmp_paths",
        "PBR ECMP paths",
        "hardware profile pbr ecmp paths {paths}",
        (_num("paths", "Paths", 1, 64),),
        no_line="no hardware profile pbr ecmp paths {paths}",
        group=_PROFILE_GROUP,
    ),
    Setting(
        "pfc_buffer_reservation",
        "PFC buffer reservation",
        "hardware profile pfc mmu buffer-reservation {percent}",
        (_num("percent", "Percent", 0, 100),),
        no_line="no hardware profile pfc mmu buffer-reservation {percent}",
        group=_PROFILE_GROUP,
        warning=_RESTART,
    ),
    _toggles(
        "hw_access_list_toggles",
        "Hardware ACL switches",
        "hardware access-list",
        (
            "capture",
            "match inner-header",
            "update atomic",
            "update atomic strict",
            "update default-result permit",
        ),
        _PROFILE_GROUP,
    ),
    Setting(
        "acl_lou_threshold",
        "ACL port-range (LOU) threshold",
        "hardware access-list lou resource threshold {threshold}",
        (_num("threshold", "Threshold", 1, 50),),
        no_line="no hardware access-list lou resource threshold {threshold}",
        group=_PROFILE_GROUP,
    ),
    Setting(
        "acl_pooling",
        "ACL TCAM pooling",
        "hardware access-list resource pooling module {modules}",
        (Field("modules", "Modules", "numlist", 1, 32, hint="Such as 1 or 1-2"),),
        group=_PROFILE_GROUP,
    ),
    Setting("acl_tap_agg", "ACL tap aggregation", "hardware acl tap-agg", group=_PROFILE_GROUP),
    Setting(
        "breakout_profile",
        "Breakout profile",
        "interface breakout-profile {profile}",
        (_pick("profile", "Profile", ("50g-2x-only",)),),
        no_line="no interface breakout-profile",
        group=_PROFILE_GROUP,
        warning=_RESTART,
    ),
)

_CHECK_GROUP = "Hardware: packet checks and forwarding"
_IP_CHECKS = (
    "address source broadcast",
    "address source multicast",
    "address class-e",
    "address destination zero",
    "address identical",
    "address reserved",
    "checksum",
    "protocol",
    "fragment",
    "length minimum",
    "length consistent",
    "length maximum max-frag",
    "length maximum max-tcp",
    "tcp tiny-frag",
    "version",
    "syslog",
)


def _glean(family: str) -> tuple[Setting, ...]:
    word = "IPv4" if family == "ip" else "IPv6"
    prefix = f"hardware {family} glean throttle"
    return (
        Setting(
            f"{family}_glean_throttle",
            f"Throttle {word} glean",
            prefix,
            group=_CHECK_GROUP,
            help="Limits how often packets to an address with no ARP or neighbour entry yet "
            "are sent to the CPU.",
        ),
        Setting(
            f"{family}_glean_maximum",
            f"{word} glean throttle entries",
            f"{prefix} maximum {{entries}}",
            (_num("entries", "Entries", 0, None),),
            no_line=f"no {prefix} maximum",
            group=_CHECK_GROUP,
        ),
        Setting(
            f"{family}_glean_timeout",
            f"{word} glean throttle timeout",
            f"{prefix} timeout {{seconds}}",
            (_num("seconds", "Seconds", 300, 1800),),
            no_line=f"no {prefix} timeout",
            group=_CHECK_GROUP,
        ),
        Setting(
            f"{family}_glean_syslog",
            f"{word} glean throttle log rate",
            f"{prefix} syslog {{packets}}",
            (_num("packets", "Packets", 0, 65535),),
            no_line=f"no {prefix} syslog",
            group=_CHECK_GROUP,
        ),
    )


_HARDWARE_CHECKS = (
    _toggles(
        "ip_verify",
        "IPv4 packet checks",
        "hardware ip verify",
        _IP_CHECKS,
        _CHECK_GROUP,
        help="Packets failing a check that is on are dropped in hardware. Set turns the one "
        "picked on, Remove turns it off.",
    ),
    _toggles(
        "ipv6_verify",
        "IPv6 packet checks",
        "hardware ipv6 verify",
        (
            "length consistent",
            "length maximum max-frag",
            "length maximum max-tcp",
            "tcp tiny-frag",
            "version",
        ),
        _CHECK_GROUP,
    ),
    *_glean("ip"),
    *_glean("ipv6"),
    Setting(
        "ecmp_hash_offset",
        "ECMP hash offset",
        "hardware ecmp hash-offset {offset}[ {concatenation}]",
        (_num("offset", "Offset", 0, 63), _flag("concatenation", "concatenation")),
        no_line="no hardware ecmp hash-offset",
        group=_CHECK_GROUP,
        warning="Flows can move to other equal-cost paths.",
    ),
    Setting(
        "ecmp_hash_polynomial",
        "ECMP hash polynomial",
        "hardware ecmp hash-polynomial {polynomial}",
        (_pick("polynomial", "Polynomial", ("CRC16", "CRC32HI")),),
        no_line="no hardware ecmp hash-polynomial",
        group=_CHECK_GROUP,
        warning="Flows can move to other equal-cost paths.",
    ),
    Setting(
        "forwarding_statistics",
        "Interface statistics mode",
        "hardware forwarding interface statistics mode {mode}[ module {module}]",
        (_pick("mode", "Mode", ("default", "mpls")), _MODULE),
        group=_CHECK_GROUP,
    ),
    _toggles(
        "forwarding_toggles",
        "Hardware forwarding switches",
        "hardware forwarding",
        (
            "ip statistics",
            "l3 resource route non-deterministic",
            "layer-2 f1 exclude supervisor",
            "unicast trace",
        ),
        _CHECK_GROUP,
    ),
    Setting(
        "fabricpath_learning",
        "FabricPath MAC learning per port group",
        "hardware fabricpath mac-learning module {module} port-group {groups}",
        (
            _num("module", "Module", 1, 32),
            Field("groups", "Port groups", "text", hint="Such as 1-4 5-8"),
        ),
        group=_CHECK_GROUP,
        check=_check_port_groups,
    ),
    Setting(
        "module_boot_order",
        "Start modules in reverse order",
        "hardware module boot-order reverse",
        group=_CHECK_GROUP,
    ),
    Setting(
        "switch_id",
        "Hardware switch ID",
        "hardware switch-id {switch_id}",
        (_num("switch_id", "Switch ID", 0, None),),
        no_line="no hardware switch-id {switch_id}",
        group=_CHECK_GROUP,
    ),
    Setting(
        "mtc_ethertype",
        "Timing tag EtherType",
        "hardware internal mtc-usd ttag-eth-type {ethertype}",
        (_num("ethertype", "EtherType (decimal)", 34997, 35077),),
        no_line="no hardware internal mtc-usd ttag-eth-type",
        group=_CHECK_GROUP,
    ),
)

_QUEUE_GROUP = "Hardware: queues and buffers"
_HARDWARE_QUEUES = (
    _toggles(
        "hw_qos_toggles",
        "Hardware QoS switches",
        "hardware qos",
        (
            "classify ns-only",
            "dynamic-buffer-sharing",
            "pfc mc-drop",
            "include ipg",
            "ing-pg-share",
            "ing-pg-no-min",
        ),
        _QUEUE_GROUP,
    ),
    Setting(
        "ns_buffer_profile",
        "Buffer profile",
        "hardware qos ns-buffer-profile {profile}[ module {module}]",
        (_pick("profile", "Profile", ("mesh", "burst", "ultra-burst")), _MODULE),
        group=_QUEUE_GROUP,
        warning="Changes how the switch shares its packet buffer between queues.",
    ),
    Setting(
        "min_buffer",
        "Minimum buffer per QoS group",
        "hardware qos min-buffer qos-group {groups}[ module {module}]",
        (_pick("groups", "QoS groups", ("all", "none", "default")), _MODULE),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "buffer_peak_monitor",
        "Buffer peak counter classes",
        "hardware qos buffer peak monitor {counter} class {classes}",
        (
            _pick("counter", "Counter", ("counter0", "counter1")),
            Field("classes", "Classes", "text", hint="none, or such as 1,3-5"),
        ),
        group=_QUEUE_GROUP,
        check=_check_peak_classes,
    ),
    Setting(
        "buffer_input_peak",
        "Input buffer peak counter",
        "hardware qos buffer input peak {what}[ module {module}]",
        (_pick("what", "Counts", ("port", *(f"class{n}" for n in range(1, 8)))), _MODULE),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "burst_records",
        "Burst detection records",
        "hardware qos burst-detect max-records {records}",
        (_num("records", "Records", 200, 2000),),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "burst_thresholds",
        "Burst detection thresholds",
        "hardware qos burst-detect rise-threshold {rise} bytes fall-threshold {fall} bytes",
        (
            _num("rise", "Rise at (bytes)", 208, 13319072),
            _num("fall", "Fall at (bytes)", 208, 13319072),
        ),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "cpu_pg_size",
        "CPU buffer sizes",
        "hardware qos cpu-pg-size {cpu}[ lcpu-pg-size {lcpu}][ span-pg-size {span}]",
        (
            _num("cpu", "CPU", 200, 1500),
            _num("lcpu", "Line card CPU", 200, 10000, optional=True),
            _num("span", "SPAN", 200, 10000, optional=True),
        ),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "lcpu_pg_size",
        "Line card CPU buffer size",
        "hardware qos lcpu-pg-size {lcpu}[ span-pg-size {span}]",
        (
            _num("lcpu", "Line card CPU", 200, 10000),
            _num("span", "SPAN", 200, 10000, optional=True),
        ),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "span_pg_size",
        "SPAN buffer size",
        "hardware qos span-pg-size {span}",
        (_num("span", "SPAN", 200, 10000),),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "dpp_age",
        "Dynamic packet prioritisation age",
        "hardware qos dynamic-packet-prioritization age-period {usec} usec[ module {module}]",
        (_num("usec", "Microseconds", 5000, 1000000), _MODULE),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "dpp_packets",
        "Dynamic packet prioritisation packets",
        "hardware qos dynamic-packet-prioritization max-num-pkts {packets}[ module {module}]",
        (_num("packets", "Packets", 1, 1023), _MODULE),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "eoq_stats",
        "Egress queue counters per QoS group",
        "hardware qos eoq stats-class qos-group {qos_group}",
        (Field("qos_group", "QoS group", "text", hint="all, or a group number"),),
        group=_QUEUE_GROUP,
        check=_check_all_or_number("qos_group", "QoS group", 0, 7),
    ),
    Setting(
        "etrap",
        "Elephant flow trap",
        "hardware qos etrap {what} {value}",
        (
            _pick("what", "Setting", ("age-period", "byte-count", "bandwidth-threshold")),
            _num("value", "Value", 1, 1073741824, "age-period in µs, the others in bytes"),
        ),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "headroom_reserve",
        "Ingress headroom reserve",
        "hardware qos ing-pg-hdrm-reserve percent {percent}",
        (_num("percent", "Percent", 20, 100),),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "pg_no_min",
        "Ingress buffer with no minimum (pgmin)",
        "hardware qos ing-pg-no-min pgmin {pgmin}",
        (_num("pgmin", "pgmin", 0, None),),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "internal_pause",
        "Internal interface pause",
        "hardware qos internal-interface pause buffer-size {size} pause-threshold {pause} "
        "resume-threshold {resume}",
        (
            _num("size", "Buffer (bytes)", 27456, 12582912),
            _num("pause", "Pause at (bytes)", 12480, 12582912),
            _num("resume", "Resume at (bytes)", 12480, 12582912),
        ),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "internal_dynamic",
        "Internal interface buffer",
        "hardware qos internal-interface dynamic[ ingress {ingress}][ egress {egress}]",
        (
            _num("ingress", "Ingress", 0, None, optional=True),
            _num("egress", "Egress", 0, None, optional=True),
        ),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "mac_ipg",
        "Inter-packet gap",
        "hardware qos mac ipg {bytes}",
        (_num("bytes", "Bytes", 16, 63),),
        no_line="no hardware qos mac ipg",
        group=_QUEUE_GROUP,
    ),
    Setting(
        "platform_mac_ipg",
        "Inter-packet gap (the same under the name platform)",
        "platform qos mac ipg {bytes}",
        (_num("bytes", "Bytes", 16, 63),),
        no_line="no platform qos mac ipg",
        group=_QUEUE_GROUP,
    ),
    Setting(
        "nodrop_resume",
        "No-drop pause resume offset",
        "hardware qos nodrop pause resume-offset {offset}",
        (_num("offset", "Offset", 10, 100),),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "nodrop_qlimit",
        "No-drop dynamic queue limit",
        "hardware qos nodrop pause dynamic q-limit {limit}",
        (_num("limit", "Limit", 1, 8),),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "nodrop_pg",
        "No-drop buffer thresholds",
        "hardware qos nodrop-PG-thresholds PG-size {size}[ reserved-size nodrop {nodrop} drop "
        "{drop}][ slice {slice}]",
        (
            _num("size", "Buffer size", 0, None),
            _num("nodrop", "Reserved no-drop", 0, None, optional=True),
            _num("drop", "Reserved drop", 0, None, optional=True),
            _num("slice", "Slice", 0, 5, optional=True),
        ),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "nodrop_pg_fx",
        "No-drop buffer size (FX)",
        "hardware qos nodrop-PG-thresholds-FX PG-size {size}",
        (_num("size", "Buffer size", 0, None),),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "nodrop_queue",
        "No-drop queue thresholds",
        "hardware qos nodrop-queue-thresholds[ Queue-yellow {yellow}] Queue-green {green}",
        (_num("yellow", "Yellow", 0, None, optional=True), _num("green", "Green", 0, None)),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "nodrop_queue_fx",
        "No-drop queue threshold (FX)",
        "hardware qos nodrop-queue-thresholds-FX Queue-green {green}",
        (_num("green", "Green", 0, None),),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "oq_drops",
        "Output queue drop counters",
        "hardware qos oq-drops type {kind}[ module {module}]",
        (_pick("kind", "Counts", ("occupancy", "aqm", "both")), _MODULE),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "oq_stats",
        "Output queue statistics",
        "hardware qos oq-stats {queue}[ counter{counter}] type {kind}[ module {module}]",
        (
            _pick("queue", "Queue", ("q0", "q1")),
            _num("counter", "Counter", 0, 9, optional=True),
            _pick("kind", "Counts", ("all", "occupancy", "aqm", "ecn-stats")),
            _MODULE,
        ),
        group=_QUEUE_GROUP,
    ),
    Setting(
        "q_noise",
        "Queue noise",
        "hardware qos q-noise percent {percent}",
        (_num("percent", "Percent", 0, 100),),
        group=_QUEUE_GROUP,
    ),
)

_ARP = (
    Setting(
        "arp_timeout",
        "ARP entry lifetime",
        "ip arp timeout {seconds}",
        (_num("seconds", "Seconds", 60, 28800, "Default 1500"),),
        no_line="no ip arp timeout",
        group="ARP",
    ),
    Setting(
        "arp_cache_limit",
        "ARP table limit",
        "ip arp cache limit {entries}[ syslog {rate}]",
        (
            _num("entries", "Entries", 1, 614400),
            _num("rate", "Log messages per second", 1, 1000, optional=True),
        ),
        no_line="no ip arp cache limit",
        group="ARP",
    ),
    Setting(
        "arp_cos",
        "CoS of ARP packets",
        "ip arp cos {cos}",
        (_num("cos", "CoS", 0, 7),),
        no_line="no ip arp cos",
        group="ARP",
    ),
    Setting(
        "arp_off_list",
        "ARP off-list timeout",
        "ip arp off-list timeout {seconds}",
        (_num("seconds", "Seconds", 180, 1800),),
        no_line="no ip arp off-list timeout",
        group="ARP",
    ),
    Setting(
        "arp_evpn_timeout",
        "ARP EVPN timeout",
        "ip arp evpn timeout {milliseconds}",
        (_num("milliseconds", "Milliseconds", 2000, 30000),),
        no_line="no ip arp evpn timeout",
        group="ARP",
    ),
    Setting(
        "arp_suppression_timeout",
        "ARP suppression timeout",
        "ip arp suppression timeout {seconds}",
        (_num("seconds", "Seconds", 0, None),),
        no_line="no ip arp suppression timeout",
        group="ARP",
    ),
    Setting(
        "arp_rarp",
        "RARP fabric forwarding",
        "ip arp rarp fabric-forwarding[ rate-limit {rate}]",
        (_num("rate", "Rate limit", 200, 400, optional=True),),
        no_line="no ip arp rarp fabric-forwarding",
        group="ARP",
    ),
    _toggles(
        "arp_toggles",
        "ARP switches",
        "ip arp",
        ("allow-static-arp-outside-subnet", "unnum-svi-sw-replication"),
        "ARP",
    ),
    Setting(
        "adjacency_distance",
        "Distance of adjacency routes (IPv4)",
        "ip adjacency route distance {distance}",
        (_num("distance", "Distance", 2, 250),),
        no_line="no ip adjacency route distance",
        group="ARP",
    ),
    Setting(
        "pps_threshold",
        "Packet rate warning",
        "ip pps threshold unicast-forward {pps}[ {interval}]",
        (
            _num("pps", "Packets per second", 1, 30000),
            _num("interval", "Interval (seconds)", 1, 60, optional=True),
        ),
        no_line="no ip pps threshold unicast-forward",
        group="ARP",
    ),
    Setting(
        "auto_discard",
        "Discard routes for unreachable networks",
        "ip auto-discard",
        group="ARP",
    ),
    Setting(
        "source_route",
        "IP source routing",
        "ip source-route",
        group="ARP",
        help="Set accepts packets that name their own route; Remove refuses them.",
    ),
)

_ND_GROUP = "IPv6 neighbour discovery"
_ND = (
    Setting(
        "nd_cache_limit",
        "Neighbour table limit",
        "ipv6 nd cache limit {entries}[ syslog {rate}]",
        (
            _num("entries", "Entries", 1, 614400),
            _num("rate", "Log messages per second", 1, 1000, optional=True),
        ),
        no_line="no ipv6 nd cache limit",
        group=_ND_GROUP,
    ),
    Setting(
        "nd_off_list",
        "Neighbour off-list timeout",
        "ipv6 nd off-list timeout {seconds}",
        (_num("seconds", "Seconds", 180, 1800),),
        no_line="no ipv6 nd off-list timeout",
        group=_ND_GROUP,
    ),
    Setting(
        "nd_solicit_na",
        "Answer to unsolicited neighbour advertisements",
        "ipv6 nd solicit-na {mode}",
        (_pick("mode", "Mode", ("accept", "accept no-probe", "no-accept")),),
        no_line="no ipv6 nd solicit-na",
        group=_ND_GROUP,
    ),
    Setting(
        "v6_adjacency_distance",
        "Distance of adjacency routes (IPv6)",
        "ipv6 adjacency route distance {distance}",
        (_num("distance", "Distance", 2, 250),),
        no_line="no ipv6 adjacency route distance",
        group=_ND_GROUP,
    ),
    Setting(
        "v6_adjacency_stale",
        "Stale IPv6 adjacency timer",
        "ipv6 adjacency-stale-timer {seconds}",
        (_num("seconds", "Seconds", 30, 65535),),
        no_line="no ipv6 adjacency-stale-timer",
        group=_ND_GROUP,
    ),
    Setting(
        "icmp_adjacency_stale",
        "Stale ICMPv6 adjacency timer",
        "ipv6 icmp adjacency-stale-timer {seconds}",
        (_num("seconds", "Seconds", 30, 65535),),
        no_line="no ipv6 icmp adjacency-stale-timer",
        group=_ND_GROUP,
    ),
    Setting(
        "neighbor_tracking",
        "Neighbour tracking",
        "ipv6 neighbor tracking[ retry-interval {seconds}]",
        (_num("seconds", "Retry interval (seconds)", 1, 3600, optional=True),),
        no_line="no ipv6 neighbor tracking",
        group=_ND_GROUP,
    ),
    _toggles(
        "ipv6_toggles",
        "IPv6 switches",
        "ipv6",
        (
            "nd drop-fragments",
            "neighbor allow-static-neighbor-outside-subnet",
            "queue-packets",
            "switch-packets",
            "switch-packets lla",
        ),
        _ND_GROUP,
    ),
)

_FHS_GROUP = "IPv6 first-hop security"
_FHS = (
    Setting(
        "snooping_policy",
        "IPv6 snooping policy",
        "ipv6 snooping policy {name}",
        (_name(),),
        group=_FHS_GROUP,
        help="Makes or deletes the policy. Its lines are set inside it, not here.",
    ),
    Setting(
        "dhcp_guard_policy",
        "DHCPv6 guard policy",
        "ipv6 dhcp guard policy {name}",
        (_name(),),
        group=_FHS_GROUP,
        help="Makes or deletes the policy. Its lines are set inside it, not here.",
    ),
    Setting(
        "raguard_policy",
        "RA guard policy",
        "ipv6 nd raguard policy {name}",
        (_name(),),
        group=_FHS_GROUP,
        help="Makes or deletes the policy. Its lines are set inside it, not here.",
    ),
    Setting(
        "binding_logging",
        "Log binding table changes",
        "ipv6 neighbor binding logging",
        group=_FHS_GROUP,
    ),
    Setting(
        "binding_limits",
        "Binding table limits",
        "ipv6 neighbor binding max-entries {entries}[ vlan-limit {vlan}][ port-limit {port}]"
        "[ mac-limit {mac}]",
        (
            _num("entries", "Entries", 1, 1000000),
            _num("vlan", "Per VLAN", 1, 200000, optional=True),
            _num("port", "Per port", 1, 100000, optional=True),
            _num("mac", "Per MAC address", 1, 100000, optional=True),
        ),
        no_line="no ipv6 neighbor binding max-entries",
        group=_FHS_GROUP,
    ),
    Setting(
        "binding_lifetime",
        "Binding lifetime",
        "ipv6 neighbor binding {lifetime} {time}",
        (
            _pick(
                "lifetime", "Lifetime", ("reachable-lifetime", "stale-lifetime", "down-lifetime")
            ),
            Field("time", "Time", "text", hint="infinite, or seconds from 1 to 86400"),
        ),
        group=_FHS_GROUP,
        check=_check_binding_time,
    ),
    Setting(
        "binding_static",
        "Static binding",
        "ipv6 neighbor binding vlan {vlan} {address} interface {interface} {mac}"
        "[ tracking {tracking}]",
        (
            _num("vlan", "VLAN", 1, 4094),
            Field("address", "IPv6 address", "ipv6"),
            Field("interface", "Port", "port"),
            Field("mac", "MAC address", "mac"),
            Field(
                "tracking",
                "Tracking",
                "choice",
                choices=("default", "enable", "disable"),
                optional=True,
            ),
        ),
        no_line="no ipv6 neighbor binding vlan {vlan} {address} interface {interface} {mac}",
        group=_FHS_GROUP,
        help="Remove needs the same VLAN, address, port and MAC address.",
    ),
)

_MCAST_GROUP = "IGMP and MLD"
_IGMP_MLD = (
    _toggles(
        "igmp_toggles",
        "IGMP switches",
        "ip igmp",
        (
            "any-query-destination",
            "enforce-router-alert",
            "flush-routes",
            "heavy-template",
            "querier-elect strict",
            "spoof-check",
        ),
        _MCAST_GROUP,
    ),
    Setting(
        "igmp_ssm_translate",
        "IGMP SSM translation",
        "ip igmp ssm-translate {group} {source}",
        (
            Field("group", "Group range", "group4", placeholder="232.1.1.0/24"),
            Field("source", "Source", "ipv4"),
        ),
        group=_MCAST_GROUP,
        help="Treats IGMPv1 and v2 joins for the groups as joins for that source.",
    ),
    Setting(
        "igmp_syslog",
        "IGMP table use warning",
        "ip igmp syslog-threshold {percent}",
        (_num("percent", "Percent full", 1, 100),),
        no_line="no ip igmp syslog-threshold",
        group=_MCAST_GROUP,
    ),
    Setting(
        "mld_snooping",
        "MLD snooping",
        "ipv6 mld snooping",
        group=_MCAST_GROUP,
        help="Set turns MLD snooping on for the switch, Remove turns it off.",
    ),
    _toggles(
        "mld_snooping_toggles",
        "MLD snooping switches",
        "ipv6 mld snooping",
        (
            "link-local-groups-suppression",
            "report-suppression",
            "v2-report-suppression",
            "many-to-one-enhance",
            "mrouter vpc-peer-link",
            "disable-nve-static-router-port",
            "optimise-multicast-flood",
            "proxy general-queries",
            "vxlan-umc drop",
            "group-timeout never",
        ),
        _MCAST_GROUP,
    ),
    Setting(
        "mld_snooping_value",
        "MLD snooping timer or limit",
        "ipv6 mld snooping {what} {value}",
        (
            _pick(
                "what",
                "Setting",
                (
                    "group-timeout",
                    "holddown-timer",
                    "max-gq-miss",
                    "syslog-threshold",
                    "proxy general-queries mrt",
                ),
            ),
            _num(
                "value",
                "Value",
                1,
                10080,
                "group-timeout 1-10080 min, holddown 1-300 s, max-gq-miss 3-5, syslog 1-100 %, "
                "mrt 1-25 s",
            ),
        ),
        no_line="no ipv6 mld snooping {what}",
        group=_MCAST_GROUP,
    ),
    Setting(
        "mld_vxlan_umc",
        "Drop unknown multicast over VXLAN for VLANs",
        "ipv6 mld snooping vxlan-umc drop vlan {vlans}",
        (Field("vlans", "VLANs", "vlans"),),
        group=_MCAST_GROUP,
    ),
    Setting(
        "mld_ssm_translate",
        "MLD SSM translation",
        "ipv6 mld ssm-translate {group} {source}",
        (Field("group", "Group range", "group6"), Field("source", "Source", "ipv6")),
        group=_MCAST_GROUP,
    ),
    Setting(
        "icmp_mld_ssm_translate",
        "MLD SSM translation (ipv6 icmp form)",
        "ipv6 icmp mld ssm-translate {group} {source}",
        (Field("group", "Group range", "group6"), Field("source", "Source", "ipv6")),
        group=_MCAST_GROUP,
    ),
    Setting(
        "mld_syslog",
        "MLD table use warning",
        "ipv6 mld syslog-threshold {percent}",
        (_num("percent", "Percent full", 1, 100),),
        no_line="no ipv6 mld syslog-threshold",
        group=_MCAST_GROUP,
    ),
    Setting(
        "icmp_mld_syslog",
        "MLD table use warning (ipv6 icmp form)",
        "ipv6 icmp mld syslog-threshold {percent}",
        (_num("percent", "Percent full", 1, 100),),
        no_line="no ipv6 icmp mld syslog-threshold",
        group=_MCAST_GROUP,
    ),
    Setting(
        "mvr_config",
        "MVR",
        "mvr-config",
        group=_MCAST_GROUP,
        help="Makes or deletes the switch's multicast VLAN registration block. Its lines are "
        "set inside it, not here.",
    ),
    Setting(
        "mac_multicast",
        "Static multicast MAC address",
        "mac address-table multicast {mac} vlan {vlan} interface {interface}",
        (
            Field("mac", "Multicast MAC address", "anymac", placeholder="0100.5e01.0101"),
            _num("vlan", "VLAN", 1, 4094),
            Field("interface", "Port", "port"),
        ),
        group=_MCAST_GROUP,
    ),
)

_ROUTE_GROUP = "Multicast routing and service reflection"
_MCAST_ROUTING = (
    _toggles(
        "system_mcast_toggles",
        "Multicast system switches",
        "system",
        ("mld snooping", "mrouting", "multicast dcs-check", "high-multicast-priority"),
        _ROUTE_GROUP,
    ),
    Setting(
        "mcast_rpf_select",
        "Multicast RPF lookup in another VRF",
        "ip multicast rpf select vrf {vrf} group-list {groups}",
        (_name("vrf", "VRF"), Field("groups", "Group range", "group4")),
        group=_ROUTE_GROUP,
    ),
    Setting(
        "v6_multipath",
        "IPv6 multicast multipath",
        "ipv6 multicast multipath {mode}",
        (_pick("mode", "Mode", ("s-g-hash", "none", "resilient")),),
        group=_ROUTE_GROUP,
    ),
    Setting(
        "mcast_trace",
        "Multicast route tracing",
        "{family} routing multicast trace enable",
        (_pick("family", "Family", ("ip", "ipv6")),),
        group=_ROUTE_GROUP,
    ),
    Setting(
        "mcast_trace_size",
        "Multicast route trace size",
        "{family} routing multicast trace {what} {count}",
        (
            _pick("family", "Family", ("ip", "ipv6")),
            _pick("what", "Keep", ("entries", "records")),
            _num("count", "How many", 0, None),
        ),
        no_line="no {family} routing multicast trace {what}",
        group=_ROUTE_GROUP,
    ),
    Setting(
        "mcast_holddown",
        "Multicast route hold-down",
        "{family} routing multicast holddown {seconds}",
        (_pick("family", "Family", ("ipv4", "ipv6")), _num("seconds", "Seconds", 0, 3600)),
        no_line="no {family} routing multicast holddown",
        group=_ROUTE_GROUP,
    ),
    Setting(
        "mfdm_route_count",
        "Multicast forwarding route batch",
        "ipv4 routing multicast mfdm-buffer-route-count {count}",
        (_num("count", "Routes", 50, 500),),
        no_line="no ipv4 routing multicast mfdm-buffer-route-count",
        group=_ROUTE_GROUP,
    ),
    _toggles(
        "flow_path",
        "Multicast flow path",
        "multicast flow-path",
        ("export", "disable-stats-table"),
        _ROUTE_GROUP,
    ),
    Setting(
        "reflect_interface",
        "Multicast service reflection map",
        "multicast service-reflect interface {source} map interface {target}"
        "[ max-replication {copies}]",
        (
            Field("source", "From", "text", hint="all, or an interface"),
            Field("target", "To interface", "ifname"),
            _num("copies", "Most copies", 1, 40, optional=True),
        ),
        no_line="no multicast service-reflect interface {source} map interface {target}",
        group=_ROUTE_GROUP,
        check=_check_reflect_from,
    ),
    Setting(
        "reflect_mode",
        "Service reflection mode",
        "ip service-reflect mode {mode}",
        (_pick("mode", "Mode", ("regular", "fast-pass", "fast-pass no-rewrite")),),
        no_line="no ip service-reflect mode {mode}",
        group=_ROUTE_GROUP,
    ),
    Setting(
        "reflect_mode_range",
        "Service reflection by direction",
        "ip service-reflect mode {direction} {prefix}",
        (
            _pick("direction", "Direction", ("ingress", "egress")),
            Field("prefix", "Range", "prefix4"),
        ),
        group=_ROUTE_GROUP,
    ),
    Setting(
        "reflect_source",
        "Service reflection source interface",
        "ip service-reflect source-interface {interface}",
        (_INTERFACE,),
        no_line="no ip service-reflect source-interface",
        group=_ROUTE_GROUP,
    ),
    Setting(
        "reflect_destination",
        "Service reflection rule",
        "ip service-reflect destination {group} to {new_group} mask-len {mask} source {source}"
        "[ to {new_source} mask-len {source_mask}][ to-udp-src-port {sport}]"
        "[ to-udp-dest-port {dport}][ static-oif {oif}]",
        (
            Field("group", "Group", "ipv4"),
            Field("new_group", "Rewritten to", "ipv4"),
            _num("mask", "Mask length", 0, 32),
            Field("source", "Source", "ipv4"),
            Field("new_source", "Source rewritten to", "ipv4", optional=True),
            _num("source_mask", "Source mask length", 1, 32, optional=True),
            _num("sport", "UDP source port", 0, 65535, optional=True),
            _num("dport", "UDP destination port", 0, 65535, optional=True),
            Field("oif", "Static outgoing interface", "ifname", optional=True),
        ),
        no_line="no ip service-reflect destination {group} to {new_group} mask-len {mask} "
        "source {source}",
        group=_ROUTE_GROUP,
    ),
)

_MAC_GROUP = "MAC address table"
_MAC = (
    Setting(
        "mac_limit_system",
        "MAC address limit for the switch",
        "mac address-table limit system {limit}[ {drop}]",
        (_num("limit", "Addresses", 1, None), _flag("drop", "actiondrop")),
        no_line="no mac address-table limit system",
        group=_MAC_GROUP,
        help="With actiondrop, traffic from new addresses is dropped once the limit is reached.",
    ),
    Setting(
        "mac_limit_vlan",
        "MAC address limit per VLAN",
        "mac address-table limit vlan {vlans} {limit}[ {drop}]",
        (
            Field("vlans", "VLANs", "vlans"),
            _num("limit", "Addresses", 1, None),
            _flag("drop", "actiondrop"),
        ),
        no_line="no mac address-table limit vlan {vlans}",
        group=_MAC_GROUP,
    ),
    Setting(
        "mac_limit_interface",
        "MAC address limit per port",
        "mac address-table limit interface {interface} {limit}[ {drop}]",
        (
            Field("interface", "Port", "port"),
            _num("limit", "Addresses", 1, None),
            _flag("drop", "actiondrop"),
        ),
        no_line="no mac address-table limit interface {interface}",
        group=_MAC_GROUP,
    ),
    Setting(
        "mac_limit_user",
        "User-defined MAC address limit",
        "mac address-table limit {limit} user-defined",
        (_num("limit", "Addresses", 16, 256),),
        no_line="no mac address-table limit user-defined",
        group=_MAC_GROUP,
    ),
    Setting(
        "mac_loop_detect",
        "Shut a port on a MAC address loop",
        "mac address-table loop-detect[ {nve}] port-down",
        (_flag("nve", "nve"),),
        group=_MAC_GROUP,
        warning="A port where the switch sees a loop is shut down.",
    ),
    Setting(
        "mac_notify_move",
        "Log MAC address moves",
        "mac address-table notification mac-move",
        group=_MAC_GROUP,
    ),
    Setting(
        "mac_notify_threshold",
        "MAC table use warning",
        "mac address-table notification threshold[ limit {percent} interval {seconds}]",
        (
            _num("percent", "Percent full", 1, 100, optional=True),
            _num("seconds", "Interval (seconds)", 10, 10000, optional=True),
        ),
        no_line="no mac address-table notification threshold",
        group=_MAC_GROUP,
    ),
    Setting(
        "mac_guard_peergw",
        "Guard vPC peer-gateway MAC addresses",
        "mac address-table guard-vpc-peergw-mac",
        group=_MAC_GROUP,
    ),
    Setting(
        "static_move_drop",
        "Allow static MAC address moves",
        "system internal dis-static-move-drop",
        group=_MAC_GROUP,
    ),
    Setting(
        "mac_list",
        "MAC list entry",
        "mac-list {name}[ seq {seq}] {rule} {mac}[ {mask}]",
        (
            _name(),
            _num("seq", "Sequence", 1, 4294967294, optional=True),
            _pick("rule", "Action", ("permit", "deny")),
            Field("mac", "MAC address", "anymac"),
            Field("mask", "Mask", "anymac", optional=True, hint="Such as ffff.ff00.0000"),
        ),
        group=_MAC_GROUP,
        help="Set adds the entry; Remove takes the same entry out.",
    ),
    Setting(
        "mac_list_delete",
        "Delete a MAC list",
        "mac-list {name}",
        (_name(),),
        settable=False,
        no_line="no mac-list {name}",
        group=_MAC_GROUP,
    ),
)

_LIST_GROUP = "BGP community lists and renumbering"
_LISTS = (
    Setting(
        "community_standard",
        "Community list entry (standard)",
        "ip community-list standard {name}[ seq {seq}] permit {communities}",
        (
            _name(),
            _num("seq", "Sequence", 1, 4294967294, optional=True),
            Field(
                "communities",
                "Communities",
                "text",
                hint="aa:nn or internet, local-AS, no-advertise, no-export, graceful-shutdown",
            ),
        ),
        group=_LIST_GROUP,
        check=_check_communities,
        help="Set adds the entry; Remove takes the same entry out.",
    ),
    Setting(
        "community_expanded",
        "Community list entry (expanded)",
        "ip community-list expanded {name}[ seq {seq}] {rule} {regex}",
        (
            _name(),
            _num("seq", "Sequence", 1, 4294967294, optional=True),
            _pick("rule", "Action", ("permit", "deny")),
            Field("regex", "Regular expression", "text"),
        ),
        group=_LIST_GROUP,
    ),
    Setting(
        "extcommunity_standard",
        "Extended community list entry (standard)",
        "ip extcommunity-list standard {name} permit {communities}",
        (
            _name(),
            Field(
                "communities",
                "Extended communities",
                "text",
                hint="Such as rt 65001:10 soo 65001:20",
            ),
        ),
        group=_LIST_GROUP,
    ),
    Setting(
        "extcommunity_expanded",
        "Extended community list entry (expanded)",
        "ip extcommunity-list expanded {name} {rule} {regex}",
        (
            _name(),
            _pick("rule", "Action", ("permit", "deny")),
            Field("regex", "Regular expression", "text"),
        ),
        group=_LIST_GROUP,
    ),
    Setting(
        "community_delete",
        "Delete a community list",
        "ip {kind} {style} {name}",
        (
            _pick("kind", "Kind", ("community-list", "extcommunity-list")),
            _pick("style", "Style", ("standard", "expanded")),
            _name(),
        ),
        settable=False,
        group=_LIST_GROUP,
    ),
    Setting(
        "resequence_acl",
        "Renumber an ACL",
        "resequence {family} access-list {name} {start} {step}",
        (
            _pick("family", "Kind", ("ip", "ipv6", "mac", "arp")),
            _name(),
            _num("start", "First number", 1, 4294967295),
            _num("step", "Step", 1, 4294967295),
        ),
        removable=False,
        group=_LIST_GROUP,
        help="Gives the ACL's entries new sequence numbers.",
    ),
    Setting(
        "resequence_time_range",
        "Renumber a time range",
        "resequence time-range {name} {start} {step}",
        (
            _name(),
            _num("start", "First number", 1, 4294967295),
            _num("step", "Step", 1, 4294967295),
        ),
        removable=False,
        group=_LIST_GROUP,
    ),
)

_MPLS = (
    Setting(
        "mpls_strip",
        "Strip MPLS labels",
        "mpls strip",
        group="MPLS",
        help="Forwards MPLS packets without their labels (tap aggregation).",
    ),
    Setting(
        "mpls_strip_dest_mac",
        "Destination MAC after stripping",
        "mpls strip dest-mac {mac}",
        (Field("mac", "MAC address", "anymac"),),
        no_line="no mpls strip dest-mac",
        group="MPLS",
    ),
    Setting(
        "mpls_strip_label",
        "Static label to strip",
        "mpls strip label {label}",
        (_num("label", "Label", 0, 1048575),),
        group="MPLS",
    ),
    Setting(
        "mpls_strip_age",
        "Stripped label age",
        "mpls strip label-age {age}[ {unit}]",
        (
            _num("age", "Age", 61, 31622400),
            Field("unit", "Unit", "choice", choices=("sec", "min", "hrs", "days"), optional=True),
        ),
        no_line="no mpls strip label-age",
        group="MPLS",
    ),
    Setting(
        "mpls_strip_dot1q",
        "Keep the VLAN tag when stripping",
        "mpls strip mode dot1q",
        group="MPLS",
    ),
    Setting(
        "mpls_load_sharing",
        "MPLS load sharing",
        "mpls load-sharing {mode}",
        (_pick("mode", "Mode", ("label-ip", "label-only")),),
        group="MPLS",
    ),
    Setting(
        "mpls_access_list",
        "MPLS access list",
        "mpls access-list {name}",
        (_name(),),
        group="MPLS",
        help="Makes or deletes the list. Its entries are set inside it, not here.",
    ),
)

_VXLAN_GROUP = "VXLAN and EVPN"
_VXLAN = (
    _toggles(
        "nve_toggles",
        "NVE switches",
        "system nve",
        ("ecmp-reuse", "ingress-replication round-robin", "mac-nat-enable", "policy-install-all"),
        _VXLAN_GROUP,
    ),
    Setting(
        "nve_infra_vlans",
        "NVE infrastructure VLANs",
        "system nve infra-vlans {vlans}[ {force}]",
        (Field("vlans", "VLANs", "vlans"), _flag("force", "force")),
        no_line="no system nve infra-vlans {vlans}",
        group=_VXLAN_GROUP,
    ),
    Setting(
        "nve_ipmc",
        "NVE multicast index size",
        "system nve ipmc global index-size {size}",
        (_num("size", "Size", 1000, 7000),),
        no_line="no system nve ipmc global index-size",
        group=_VXLAN_GROUP,
        warning=_RESTART,
    ),
    Setting(
        "nve_overlay_vlans",
        "NVE overlay VLANs",
        "system vlan nve-overlay id {vlans}",
        (Field("vlans", "VLANs", "vlans"),),
        group=_VXLAN_GROUP,
    ),
    Setting(
        "evpn_storm",
        "EVPN storm control",
        "evpn storm-control {kind} level {level}",
        (
            _pick("kind", "Traffic", ("broadcast", "multicast", "unicast")),
            Field("level", "Percent", "decimal", minimum=0, maximum=100),
        ),
        group=_VXLAN_GROUP,
    ),
    Setting(
        "dot1q_transit",
        "802.1Q tunnel transit",
        "system dot1q-tunnel transit[ vlan {vlans}]",
        (Field("vlans", "VLANs", "vlans", optional=True),),
        no_line="no system dot1q-tunnel transit",
        group=_VXLAN_GROUP,
    ),
    Setting(
        "native_vlan_tagged",
        "Tag the native VLAN",
        "vlan dot1Q tag native[ {txonly}]",
        (_flag("txonly", "tx-only"),),
        no_line="no vlan dot1Q tag native",
        group=_VXLAN_GROUP,
        warning="Every trunk then sends its native VLAN tagged, so a device that expects it "
        "untagged on a trunk loses that traffic.",
    ),
    Setting(
        "fabric_vlans",
        "Fabric VLANs",
        "system fabric {kind} {vlans}",
        (_pick("kind", "Kind", ("core-vlans", "dynamic-vlans")), Field("vlans", "VLANs", "vlans")),
        no_line="no system fabric {kind}",
        group=_VXLAN_GROUP,
    ),
    Setting(
        "fabric_full_rate",
        "Fabric at full rate",
        "system fabric-mode full-rate",
        group=_VXLAN_GROUP,
        warning=_RESTART,
    ),
)

_STP_GROUP = "Spanning tree"
_STP = (
    Setting(
        "stp_domain",
        "Spanning-tree domain",
        "spanning-tree domain {domain}",
        (_num("domain", "Domain", 1, 1023),),
        no_line="no spanning-tree domain",
        group=_STP_GROUP,
    ),
    Setting(
        "stp_domain_state",
        "Spanning-tree domain on or off",
        "spanning-tree domain {state}",
        (_pick("state", "State", ("enable", "disable")),),
        no_line="no spanning-tree domain {state}",
        group=_STP_GROUP,
    ),
    Setting(
        "stp_domain_clear",
        "Clear spanning-tree domain counters",
        "spanning-tree domain clear statistics",
        removable=False,
        config=False,
        button="Clear",
        group=_STP_GROUP,
    ),
    Setting("stp_fcoe", "Spanning tree on FCoE VLANs", "spanning-tree fcoe", group=_STP_GROUP),
    Setting(
        "stp_lc_issu",
        "Spanning tree during line card upgrades",
        "spanning-tree lc-issu {mode}",
        (_pick("mode", "Mode", ("auto", "disruptive", "non-disruptive")),),
        no_line="no spanning-tree lc-issu",
        group=_STP_GROUP,
    ),
    Setting(
        "stp_pseudo",
        "Spanning-tree pseudo-information",
        "spanning-tree pseudo-information",
        removable=False,
        group=_STP_GROUP,
        help="Makes the block. Its lines are set inside it, not here.",
    ),
    Setting(
        "stp_bridge_domain",
        "Spanning tree for bridge domains",
        "spanning-tree bridge-domain {domains}",
        (Field("domains", "Bridge domains", "numlist", 1, 16383),),
        group=_STP_GROUP,
    ),
    Setting(
        "stp_bridge_domain_value",
        "Bridge-domain timer or priority",
        "spanning-tree bridge-domain {domains} {param} {value}",
        (
            Field("domains", "Bridge domains", "numlist", 1, 16383),
            _pick("param", "Setting", tuple(_BRIDGE_RANGES)),
            _num(
                "value",
                "Value",
                0,
                61440,
                "priority 0-61440, hello 1-10, forward 4-30, max-age 6-40",
            ),
        ),
        no_line="no spanning-tree bridge-domain {domains} {param}",
        group=_STP_GROUP,
        check=_check_bridge_value,
    ),
    Setting(
        "stp_bridge_domain_root",
        "Bridge-domain root",
        "spanning-tree bridge-domain {domains} root {role}",
        (
            Field("domains", "Bridge domains", "numlist", 1, 16383),
            _pick("role", "Role", ("primary", "secondary")),
        ),
        no_line="no spanning-tree bridge-domain {domains} root",
        group=_STP_GROUP,
    ),
)

_ROUTING_TEMPLATES = (
    "template-dual-stack-host-scale",
    "template-dual-stack-mcast",
    "template-internet-peering",
    "template-l2-heavy",
    "template-l2-scale",
    "template-l3-heavy",
    "template-lpm-heavy",
    "template-mpls-heavy",
    "template-multicast-ext-heavy",
    "template-multicast-heavy",
    "template-service-provider",
    "l3-scale",
    "hierarchical max-mode l3 64b-alpm",
    "non-hierarchical",
    "non-hierarchical max-mode l3",
)
_TEMPLATE_GROUP = "Routing templates"
_TEMPLATES = (
    Setting(
        "routing_template",
        "Routing template",
        "system routing {template}",
        (_pick("template", "Template", _ROUTING_TEMPLATES),),
        no_line="no system routing {template}",
        group=_TEMPLATE_GROUP,
        help="How the switch carves its forwarding tables between hosts, routes, MAC addresses "
        "and multicast.",
        warning=_RESTART + " The tables are carved up differently, which can leave routes or "
        "addresses that fit today without room.",
    ),
    _toggles(
        "routing_toggles",
        "Routing switches",
        "system",
        ("routing unknown-unicast-flood", "pic-core", "vrf-member-change retain-l3-config", "acl"),
        _TEMPLATE_GROUP,
    ),
)

_SWITCH_GROUP = "Switch and modules"
_SWITCH = (
    Setting(
        "switch_mode",
        "Switch mode",
        "system switch-mode {mode}",
        (_pick("mode", "Mode", ("n9k", "n3k")),),
        removable=False,
        group=_SWITCH_GROUP,
        warning=_RESTART + " The switch then works as the other product line, with other "
        "features and limits.",
    ),
    Setting(
        "emon",
        "Enhanced module monitoring",
        "system module emon-enhanced[ {slow}]",
        (_flag("slow", "slow-timeout"),),
        no_line="no system module emon-enhanced",
        group=_SWITCH_GROUP,
    ),
    Setting(
        "emon_multiplier",
        "Enhanced monitoring timeout multiplier",
        "system module emon-enhanced timeout-multiplier {multiplier}",
        (_num("multiplier", "Multiplier", 2, 4),),
        group=_SWITCH_GROUP,
    ),
    Setting(
        "failure_action",
        "Shut a failing module down",
        "system module failure-action shutdown[ {parity}]",
        (_flag("parity", "multibit-parity"),),
        no_line="no system module failure-action shutdown",
        group=_SWITCH_GROUP,
        warning="A module with a hardware fault is shut down, with every port on it.",
    ),
    Setting(
        "fan_direction",
        "Shut down on wrong fan direction",
        "system shutdown fan-direction mismatch",
        group=_SWITCH_GROUP,
        warning="The switch turns itself off when a fan blows the other way from the rest.",
    ),
    Setting(
        "simulate_fans",
        "Pretend every fan is there",
        "system simulate fan-presence",
        group=_SWITCH_GROUP,
        warning="The switch stops noticing a missing fan and can overheat.",
    ),
    Setting(
        "fast_reload_timer",
        "Fast reload settle time",
        "system fast-reload stabilization-timer {seconds}",
        (_num("seconds", "Seconds", 10, 10000),),
        no_line="no system fast-reload stabilization-timer",
        group=_SWITCH_GROUP,
    ),
    Setting(
        "cores",
        "Where crash files are copied",
        "system cores {uri}[ vrf {vrf}]",
        (
            Field("uri", "Place", "uri", placeholder="tftp://192.0.2.9/cores"),
            Field("vrf", "VRF", "name", optional=True),
        ),
        no_line="no system cores",
        group=_SWITCH_GROUP,
    ),
    Setting(
        "system_trace",
        "System trace mask",
        "system trace {mask}",
        (Field("mask", "Mask", "hexnum", placeholder="0x1"),),
        no_line="no system trace",
        group=_SWITCH_GROUP,
    ),
    Setting(
        "memory_thresholds",
        "Memory warnings",
        "system memory-thresholds minor {minor} severe {severe} critical {critical}",
        (
            _num("minor", "Minor at (%)", 50, 100),
            _num("severe", "Severe at (%)", 50, 100),
            _num("critical", "Critical at (%)", 50, 100),
        ),
        group=_SWITCH_GROUP,
        help="How full the memory must be for each kind of warning. Remove needs the same numbers.",
    ),
    Setting(
        "interface_shutdown",
        "System interface shutdown",
        "system interface shutdown[ {exclude}]",
        (_flag("exclude", "exclude fex-fabric"),),
        no_line="no system interface shutdown",
        group=_SWITCH_GROUP,
        warning="Can shut ports down.",
    ),
    Setting(
        "default_pause_congestion",
        "Default pause or congestion mode for ports",
        "system default interface {kind}[ timeout {timeout}] mode {mode}",
        (
            _pick("kind", "Kind", ("pause", "congestion")),
            _num(
                "timeout",
                "Timeout (ms)",
                100,
                1000,
                "pause 100-500, congestion 100-1000",
                optional=True,
            ),
            _pick("mode", "Mode", ("edge", "core")),
        ),
        group=_SWITCH_GROUP,
        check=_check_pause_timeout,
    ),
    Setting(
        "autostate_off",
        "VLAN interfaces stay up with no port up",
        "no system default interface-vlan autostate",
        no_line="system default interface-vlan autostate",
        group=_SWITCH_GROUP,
        help="By default a VLAN interface goes down when no port in its VLAN is up. Set keeps "
        "it up; Remove goes back to the default.",
    ),
    Setting(
        "feature_set",
        "Install a feature set",
        "install feature-set {feature_set}",
        (_pick("feature_set", "Feature set", ("fex", "fcoe", "fcoe-npv")),),
        group=_SWITCH_GROUP,
    ),
    Setting(
        "pnp_vlan",
        "Plug-and-play start VLAN",
        "pnp startup-vlan {vlan}",
        (_num("vlan", "VLAN", 2, 4094),),
        no_line="no pnp startup-vlan",
        group=_SWITCH_GROUP,
    ),
    Setting(
        "unsupported_transceiver",
        "Allow other makers' transceivers",
        "service unsupported-transceiver",
        group=_SWITCH_GROUP,
        help="Lets ports use transceivers that are not Cisco's own.",
    ),
    Setting(
        "exclude_bootconfig",
        "Exclude the boot configuration",
        "service exclude-bootconfig",
        group=_SWITCH_GROUP,
    ),
    Setting(
        "ptp_hardware_correction",
        "PTP correction in hardware",
        "ptp correction hardware",
        group=_SWITCH_GROUP,
    ),
    Setting(
        "udf",
        "User-defined field (UDF)",
        "udf {name} {base} {offset} {length}",
        (
            _name(),
            _pick(
                "base",
                "Counted from",
                (
                    "packet-start",
                    "header outer l3",
                    "header outer l4",
                    "header inner l3",
                    "header inner l4",
                ),
            ),
            _num("offset", "Offset (bytes)", 0, None),
            _num("length", "Length (bytes)", 1, 2),
        ),
        no_line="no udf {name}",
        group=_SWITCH_GROUP,
        help="Names some bytes of a packet that ACLs and TCAM regions can then match.",
    ),
    Setting(
        "udf_rtp",
        "UDF for RTP flows",
        "udf {name} netflow-rtp",
        (_name(),),
        no_line="no udf {name}",
        group=_SWITCH_GROUP,
    ),
    Setting(
        "xml_timeout",
        "XML server session timeout",
        "xml server timeout {seconds}",
        (_num("seconds", "Seconds", 1, None),),
        no_line="no xml server timeout {seconds}",
        group="XML server",
        help="Remove needs the same number.",
    ),
)

# Event-history buffers: (key, what they record, the line before the buffer, the buffers,
# whether the size may also be given in bytes and from what to what).
_EVENT_HISTORY = (
    ("eh_adjmgr", "Adjacency manager", "ip adjmgr internal event-history", None),
    ("eh_arp", "ARP", "ip arp event-history", None),
    ("eh_igmp", "IGMP", "ip igmp event-history", None),
    ("eh_ip", "IPv4", "ip internal event-history", None),
    ("eh_ip_routing", "IPv4 routing", "ip routing event-history", (0, 5242880)),
    ("eh_ip_mcast", "IPv4 multicast routing", "ip routing multicast event-history", None),
    ("eh_ipv6", "IPv6", "ipv6 internal event-history", None),
    ("eh_icmpv6", "ICMPv6", "ipv6 icmp internal event-history", None),
    ("eh_icmp_mld", "MLD (ipv6 icmp form)", "ipv6 icmp mld internal event-history", None),
    ("eh_mld", "MLD", "ipv6 mld internal event-history", None),
    ("eh_mld_snooping", "MLD snooping", "ipv6 mld snooping event-history", None),
    ("eh_ipv6_routing", "IPv6 routing", "ipv6 routing event-history", (0, 1048576)),
    ("eh_ipv6_mcast", "IPv6 multicast routing", "ipv6 routing multicast event-history", None),
    ("eh_clis", "Command line", "system internal clis event-history", (8196, 10485760)),
)
# Each process's buffers, as the switch lists them.
_BUFFERS = {
    "eh_adjmgr": "control errors ipc stats ha cli sdb snmp nb dme-event event",
    "eh_arp": "packet event sync-event sync-error ip-sync-event control ha errors lcache "
    "lcache-errors client-event client-errors snmp cli suppression-event suppression-errors "
    "controller-errors sm-trace event-ext dme-event",
    "eh_igmp": "mtrace igmp-internal vrf interface-events group-events interface-debugs "
    "group-debugs policy cli ha mvr nbm",
    "eh_ip": "errors log ipc snmp ha static-rt ppf cli vrf-errors arp-miss pkt-buffer dampening",
    "eh_ip_routing": "add-route cli delete-route detail errors general ha loop-detection "
    "modify-route notifications recursive-next-hop summary ufdm ufdm-detail ufdm-summary",
    "eh_ip_mcast": "rib rib-summary mfdm-debugs notify-clients mfdm-stats mfdm-events vrf mdt cli "
    "urib-debugs nbm objstore-events objstore-error",
    "eh_ipv6": "errors bfd log ipc snmp ha sdb",
    "eh_icmpv6": "errors icmpv6-internal nd ha sync-event sync-event-brief ipv6-sync-event vrf cli",
    "eh_icmp_mld": "cli group-debugs group-events ha interface-debugs interface-events "
    "mld-internal policy vrf",
    "eh_mld": "cli group-debugs group-events ha interface-debugs interface-events mld-internal "
    "policy vrf",
    "eh_mld_snooping": "vlan vlan-events mld-snoop-internal mfdm mfdm-sum vpc rib",
    "eh_ipv6_routing": "am cli detail dme errors general ha lfe recursive-next-hop summary ufdm "
    "ufdm-detail ufdm-summary cc sidmgr",
    "eh_ipv6_mcast": "rib rib-summary mfdm-debugs notify-clients mfdm-stats mfdm-events vrf mdt "
    "cli "
    "urib-debugs objstore-events objstore-error",
    "eh_clis": "nvdb client errors parser ha cli objstr objstr-errors nvdb-errors init-log",
}
_EH_GROUP = "Event history sizes"


def _event_history() -> tuple[Setting, ...]:
    settings: list[Setting] = []
    for key, what, prefix, numeric in _EVENT_HISTORY:
        buffer = _pick("buffer", "Buffer", tuple(_BUFFERS[key].split()))
        settings.append(
            Setting(
                key,
                f"{what} event history",
                f"{prefix} {{buffer}} size {{size}}",
                (buffer, _pick("size", "Size", SIZES)),
                group=_EH_GROUP,
                help="How much of its own history this process keeps for Cisco's support "
                "(show ... event-history). disabled keeps none.",
            )
        )
        if numeric is not None:
            settings.append(
                Setting(
                    f"{key}_bytes",
                    f"{what} event history in bytes",
                    f"{prefix} {{buffer}} size {{bytes}}",
                    (buffer, _num("bytes", "Bytes", numeric[0], numeric[1])),
                    group=_EH_GROUP,
                )
            )
    return tuple(settings)


SETTINGS = (
    *_LLDP,
    *_CDP,
    *_PORT_CHANNELS,
    *_HOSTS,
    *_SOURCES,
    *BOOT_SETTINGS,
    *_CLI,
    *_SIGN_IN,
    *_SYNC,
    *_COPP,
    *_QOS,
    *_HARDWARE_PROFILES,
    *_HARDWARE_CHECKS,
    *_HARDWARE_QUEUES,
    *_ARP,
    *_ND,
    *_FHS,
    *_IGMP_MLD,
    *_MCAST_ROUTING,
    *_MAC,
    *_LISTS,
    *_MPLS,
    *_VXLAN,
    *_STP,
    *_TEMPLATES,
    *_SWITCH,
    *_event_history(),
)

BOOT_KEYS = frozenset(s.key for s in BOOT_SETTINGS)
