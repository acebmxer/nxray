"""Lines for Nexus hardware this switch does not have, on the Switch-wide settings page (#171):
virtual device contexts (VDCs) and their templates, fabric extenders (FEX), the serial port
``line com1``, personality, VP groups, SRv6 locators, virtual-service signing, spanning-tree
pseudo-information, and the global FabricPath, FCoE, chassis and fabric database lines
(``hardware fabricpath mac-learning module`` was already on the page, in ``system_settings_more``).

The lines come from the switch's own ``show cli list recurse`` (cisco-25gb, N9K-C92160YC-X,
NX-OS 9.3(16), read 2026-12-13), the modes ``vdc``, ``vdc-template``, ``fex``, ``com1``,
``personality``, ``vp-group``, ``srv6``, ``locators``, ``encapsulation``, ``virt-serv-global``
and ``pseudo``, and the configuration mode, with the value ranges it prints. None of them was
typed on a switch: it has none of this hardware, and it is in production. Each goes through
the usual confirm page, and a line the switch refuses ("only the default VDC is supported",
"feature-set fex is not enabled") is shown with the switch's own reason, so a person finds out
what a model does not do from the switch.

How a mode is entered comes from the list where it names the line (``vdc <name>``, ``vdc
resource template <name>``, ``vp-group <n>``, ``personality``, ``line com1``), from the mode
that holds it (``segment-routing`` > ``srv6`` > ``locators`` > ``locator <name>``, and
``segment-routing`` > ``srv6`` > ``encapsulation``) or, where the list has no entry line
because the feature is off, from Cisco's guide (``fex <number>`` after ``feature-set fex``,
``virtual-service global``).

Left out, with the reason: ``attach module`` and ``attach console module`` (they open a shell on
a module and wait for a person at its keyboard: there is no way to answer one over NX-API, and
NXray sends no shell), and the lines ``vlan add`` and ``vp add interface`` are only actions
inside a VP group, so they have no "Remove".
"""

from __future__ import annotations

from collections.abc import Iterable

from app.config_tools import config_sections
from app.protocols import Field, Instance, Scope, Setting, found_values
from app.protocols import choice_field as _pick
from app.protocols import number_field as _num

HARDWARE = "Other Nexus hardware"
_NAME = Field("name", "Name", "name")
_NO_HARDWARE = (
    "A Nexus 9000 of this kind has no such hardware, and the switch refuses the line "
    "with its reason."
)


def _flag(key: str, label: str, line: str, group: str, help: str = "") -> Setting:
    """A line with no value."""
    return Setting(key, label, line, group=group, help=help)


# ---- resource limits (vdc and vdc-template) ----------------------------------------------

# (key, word, label, lowest, highest, form): ``both`` takes a minimum and a maximum or the
# maximum equal to the minimum, ``route`` takes a maximum with or without a minimum.
_LIMITS = (
    ("vlan", "vlan", "VLANs", 16, 4094, "both"),
    ("vrf", "vrf", "VRFs", 2, 4096, "both"),
    ("port_channel", "port-channel", "Port-channels", 0, None, "both"),
    ("monitor_session", "monitor-session", "Monitor sessions", 0, None, "both"),
    ("erspan_dst", "monitor-session-erspan-dst", "ERSPAN destination sessions", 0, None, "both"),
    ("inband_src", "monitor-session-inband-src", "Inband source sessions", 0, None, "both"),
    ("u4route", "u4route-mem", "IPv4 unicast route memory (MB)", 1, 768, "route"),
    ("u6route", "u6route-mem", "IPv6 unicast route memory (MB)", 1, 512, "route"),
    ("m4route", "m4route-mem", "IPv4 multicast route memory (MB)", 3, 150, "route"),
    ("m6route", "m6route-mem", "IPv6 multicast route memory (MB)", 3, 20, "route"),
)


def _check_limit(values: dict[str, str]) -> None:
    low, high = values.get("minimum", ""), values.get("maximum", "")
    if low and high and int(low) > int(high):
        raise ValueError("The minimum is more than the maximum")


def _limits(prefix: str) -> tuple[Setting, ...]:
    """The ``limit-resource`` lines of a VDC or a VDC template."""
    found: list[Setting] = []
    group = "Resource limits"
    for key, word, label, low, high, form in _LIMITS:
        if form == "both":
            found.append(
                Setting(
                    f"{prefix}limit_{key}",
                    f"{label}: minimum and maximum",
                    f"limit-resource {word} minimum {{minimum}} maximum {{maximum}}",
                    (_num("minimum", "Minimum", low, high), _num("maximum", "Maximum", low, high)),
                    no_line=f"no limit-resource {word}",
                    group=group,
                    check=_check_limit,
                    help="Remove puts the limit back to the default.",
                )
            )
            found.append(
                Setting(
                    f"{prefix}limit_{key}_equal",
                    f"{label}: maximum the same as the minimum",
                    f"limit-resource {word} minimum {{minimum}} maximum equal-to-min",
                    (_num("minimum", "Minimum", low, high),),
                    no_line=f"no limit-resource {word}",
                    group=group,
                )
            )
        else:
            found.append(
                Setting(
                    f"{prefix}limit_{key}",
                    label,
                    f"limit-resource {word}[ minimum {{minimum}}] maximum {{maximum}}",
                    (
                        _num("minimum", "Minimum", low, high, optional=True),
                        _num("maximum", "Maximum", low, high),
                    ),
                    no_line=f"no limit-resource {word}",
                    group=group,
                    check=_check_limit,
                    help="Remove puts the limit back to the default.",
                )
            )
    return tuple(found)


# ---- a virtual device context ------------------------------------------------------------

_MAKES_VDC = "A name the switch does not have asks it to make a VDC."


def _check_ha(values: dict[str, str]) -> None:
    if not values.get("single") and not values.get("dual"):
        raise ValueError("Pick what to do with one supervisor, with two, or both")


def _check_fcoe(values: dict[str, str]) -> None:
    if not values.get("vlans") and not values.get("vdcs"):
        raise ValueError("Give the VLANs, the VDCs to take them from, or both")


_VDC = Scope(
    key="vdc",
    label="Virtual device context (VDC)",
    ident=(_NAME,),
    enter=("vdc {name}",),
    help="Lines typed inside a VDC: its resource limits, the ports and FCoE VLANs given to it, "
    "what it does when a supervisor fails, its boot order and the feature sets it may use. "
    + _MAKES_VDC
    + " "
    + _NO_HARDWARE,
    settings=(
        *_limits("vdc_"),
        Setting(
            "vdc_module_type",
            "Module types",
            "limit-resource module-type {types}",
            (_pick("types", "Module type", ("m1", "f1", "m1xl", "f2", "m2xl")),),
            no_line="no limit-resource module-type",
            group="Resource limits",
            help="The line card types the VDC may take ports from.",
        ),
        Setting(
            "vdc_allocate",
            "Give ports to the VDC",
            "allocate interface {interfaces}",
            (Field("interfaces", "Ports", "ifrange", placeholder="Ethernet1/1-8"),),
            group="Ports",
            help="Remove needs the same ports.",
            warning="The ports leave the VDC they were in, and every setting on them is removed.",
        ),
        _flag(
            "vdc_allocate_unallocated",
            "Give every port nobody has to the VDC",
            "allocate interface unallocated-interfaces",
            "Ports",
        ),
        Setting(
            "vdc_allocate_shared",
            "Share ports with the VDC",
            "allocate shared interface {interfaces}",
            (Field("interfaces", "Ports", "ifrange", placeholder="Ethernet1/1-8"),),
            group="Ports",
            help="Remove needs the same ports.",
        ),
        Setting(
            "vdc_fcoe_vlans",
            "FCoE VLANs",
            "allocate fcoe-vlan-range[ {vlans}][ from vdcs {vdcs}]",
            (
                Field(
                    "vlans",
                    "VLANs",
                    "numlist",
                    1,
                    4095,
                    optional=True,
                    placeholder="100-200",
                ),
                Field("vdcs", "VDCs to take them from", "name", optional=True),
            ),
            group="FCoE",
            check=_check_fcoe,
            help="Remove needs the same VLANs and VDCs.",
        ),
        Setting(
            "vdc_ha_policy",
            "When a supervisor fails",
            "ha-policy[ single-sup {single}][ dual-sup {dual}]",
            (
                _pick(
                    "single",
                    "With one supervisor",
                    ("bringdown", "restart", "reload"),
                    optional=True,
                ),
                _pick(
                    "dual",
                    "With two supervisors",
                    ("bringdown", "restart", "switchover"),
                    optional=True,
                ),
            ),
            no_line="no ha-policy[ single-sup {single}][ dual-sup {dual}]",
            group="High availability",
            check=_check_ha,
            help="What the switch does with the VDC's software when it stops. Fill in one or both.",
        ),
        Setting(
            "vdc_boot_order",
            "Boot order",
            "boot-order {order}",
            (_num("order", "Order", 1, None),),
            no_line="no boot-order",
            group="Other",
            help="The order VDCs start in when the switch starts.",
        ),
        Setting(
            "vdc_allow_feature_set",
            "Allow a feature set",
            "allow feature-set {feature_set}",
            (Field("feature_set", "Feature set", "name", hint="fcoe, fex or mpls"),),
            group="Other",
            help="Remove needs the same feature set.",
        ),
    ),
)

_VDC_TEMPLATE = Scope(
    key="vdc_template",
    label="VDC resource template",
    ident=(_NAME,),
    enter=("vdc resource template {name}",),
    create=True,
    create_label="Make a VDC resource template",
    delete=("no vdc resource template {name}",),
    delete_warning="A VDC that uses the template is refused by the switch.",
    help="Resource limits a VDC takes by naming the template. " + _NO_HARDWARE,
    settings=_limits("template_"),
)

# ---- the serial port (line com1) ---------------------------------------------------------

_CONSOLE_WARNING = "A terminal set to other values than the switch's cannot read the port."

_LINE_COM1 = Scope(
    key="line_com1",
    label="Auxiliary serial port (line com1)",
    ident=(),
    enter=("line com1",),
    help="Settings of the second serial port (com1) of switches that have one. " + _NO_HARDWARE,
    settings=(
        Setting(
            "com1_databits",
            "Data bits",
            "databits {bits}",
            (_num("bits", "Bits", 5, 8),),
            no_line="no databits {bits}",
            group="Serial port",
            help="Remove needs the same number.",
            warning=_CONSOLE_WARNING,
        ),
        Setting(
            "com1_parity",
            "Parity",
            "parity {parity}",
            (_pick("parity", "Parity", ("none", "even", "odd")),),
            no_line="no parity {parity}",
            group="Serial port",
            help="Remove needs the same parity.",
            warning=_CONSOLE_WARNING,
        ),
        Setting(
            "com1_stopbits",
            "Stop bits",
            "stopbits {bits}",
            (_pick("bits", "Bits", ("1", "2")),),
            no_line="no stopbits {bits}",
            group="Serial port",
            help="Remove needs the same number.",
            warning=_CONSOLE_WARNING,
        ),
        _flag(
            "com1_flowcontrol",
            "Hardware flow control",
            "flowcontrol hardware",
            "Serial port",
            "Set makes the port wait for the other end (RTS and CTS) before it sends.",
        ),
    ),
)

# ---- a fabric extender (FEX) -------------------------------------------------------------

_FEX = Scope(
    key="fex",
    label="Fabric extender (FEX)",
    ident=(_num("chassis", "FEX number", 100, 199),),
    enter=("fex {chassis}",),
    help="Lines typed inside a fabric extender. The switch needs the fex feature set installed "
    "and enabled (install feature-set fex, then feature-set fex) before it takes the "
    "number. " + _NO_HARDWARE,
    settings=tuple(
        Setting(
            f"fex_slow_port_{model.lower().replace('-', '_')}",
            f"Time before a slow {model} port is disabled",
            f"hardware {model} slow-port-error-disable-time {{milliseconds}}",
            (_num("milliseconds", "Milliseconds", 200, 1000),),
            no_line=f"no hardware {model} slow-port-error-disable-time",
            group="Slow ports",
            help="How long a port of this model may be too slow before it is error-disabled.",
        )
        for model in ("N2232P", "N2232TM-E", "UCS2208XP", "UCS2204XP")
    ),
)

# ---- personality, VP groups, SRv6, virtual services, pseudo-information ----------------------

_PERSONALITY = Scope(
    key="personality",
    label="Personality",
    ident=(),
    enter=("personality",),
    help="Where the switch's personality (the software it boots as) is tracked and found. "
    + _NO_HARDWARE,
    settings=(
        _flag(
            "personality_running",
            "Track the running state",
            "track running-state",
            "Personality",
        ),
        _flag(
            "personality_startup",
            "Track the startup state",
            "track startup-state",
            "Personality",
        ),
        Setting(
            "personality_data",
            "Track a data file",
            "track data {uri}",
            (Field("uri", "Place", "uri", placeholder="bootflash:personality"),),
            group="Personality",
            help="Remove needs the same place.",
        ),
        Setting(
            "personality_binary",
            "Binary location",
            "binary-location {uri}",
            (Field("uri", "Place", "uri", placeholder="bootflash:personality"),),
            no_line="no binary-location",
            group="Personality",
        ),
    ),
)

_VP_GROUP = Scope(
    key="vp_group",
    label="VP group",
    ident=(_num("number", "Group number", 0, 255),),
    enter=("vp-group {number}",),
    create=True,
    create_label="Make a VP group",
    delete=("no vp-group {number}",),
    help="A group of virtual ports and the VLANs they carry. Each line below is an action: it "
    "adds, removes or moves what the group holds, and shows nothing after. " + _NO_HARDWARE,
    settings=(
        Setting(
            "vp_add",
            "Add virtual ports",
            "vp add interface {ports}",
            (Field("ports", "Virtual ports", "numlist", 1, 65535, placeholder="5,10-20"),),
            removable=False,
            group="Virtual ports",
            help="Numbers 1 to 65535: one number, or a list such as 5,10-20.",
        ),
        Setting(
            "vp_remove",
            "Remove virtual ports",
            "vp remove interface {ports}",
            (Field("ports", "Virtual ports", "numlist", 1, 65535, placeholder="5,10-20"),),
            removable=False,
            group="Virtual ports",
        ),
        Setting(
            "vp_move",
            "Move virtual ports to another group",
            "vp move interface {ports} group {group}",
            (
                Field("ports", "Virtual ports", "numlist", 1, 65535, placeholder="5,10-20"),
                _num("group", "Group", 0, 255),
            ),
            removable=False,
            group="Virtual ports",
        ),
        Setting(
            "vp_vlan_add",
            "Add VLANs",
            "vlan add {vlans}",
            (Field("vlans", "VLANs", "numlist", 1, 4094, placeholder="10,20-30"),),
            removable=False,
            group="VLANs",
        ),
        Setting(
            "vp_vlan_remove",
            "Remove VLANs",
            "vlan remove {vlans}",
            (Field("vlans", "VLANs", "numlist", 1, 4094, placeholder="10,20-30"),),
            removable=False,
            group="VLANs",
        ),
    ),
)

_SRV6 = ("segment-routing", "srv6")
_SRV6_NEEDS = "The srv6 feature must be on (Features page)."

_SRV6_LOCATOR = Scope(
    key="srv6_locator",
    label="SRv6 locator",
    ident=(_NAME,),
    enter=(*_SRV6, "locators", "locator {name}"),
    create=True,
    create_label="Make an SRv6 locator",
    delete=(*_SRV6, "locators", "no locator {name}"),
    help="A locator is a block of IPv6 addresses the switch hands out as SRv6 segment "
    "identifiers. " + _SRV6_NEEDS,
)

_SRV6_ENCAP = Scope(
    key="srv6_encapsulation",
    label="SRv6 encapsulation",
    ident=(),
    enter=(*_SRV6, "encapsulation"),
    help="The source address of the outer IPv6 header SRv6 puts on traffic. " + _SRV6_NEEDS,
    settings=(
        Setting(
            "srv6_source_address",
            "Source address",
            "source-address {address}",
            (Field("address", "Address", "ipv6"),),
            no_line="no source-address",
            group="Encapsulation",
        ),
    ),
)

_VIRTUAL_SERVICE = Scope(
    key="virtual_service",
    label="Virtual service (global)",
    ident=(),
    enter=("virtual-service global",),
    help="Settings for every virtual service (a guest application the switch runs).",
    settings=(
        Setting(
            "signing_level",
            "Signing level",
            "signing level {level}",
            (_pick("level", "Level", ("cisco", "unsigned", "none")),),
            no_line="no signing level",
            group="Virtual service",
            warning="A lower level lets a virtual service run that is not signed by Cisco: "
            "it runs on the switch, so only install what you trust.",
            help="Which packages the switch accepts: only Cisco-signed ones, or also unsigned "
            "ones.",
        ),
    ),
)

_PRIORITY = _num("priority", "Priority", 0, 61440, "A multiple of 4096 is the usual choice")


def _pseudo(key: str, label: str, word: str, what: str, field: Field) -> tuple[Setting, ...]:
    return tuple(
        Setting(
            f"pseudo_{key}_{role}",
            f"{label}: {role} priority",
            f"{word} {{{field.name}}} {role} priority {{priority}}",
            (field, _PRIORITY),
            no_line=f"no {word} {{{field.name}}} {role} priority",
            group="Pseudo-information",
            help=f"The {role} priority spanning tree reports for {what}.",
        )
        for role in ("designated", "root")
    )


_PSEUDO = Scope(
    key="stp_pseudo_block",
    label="Spanning-tree pseudo-information",
    ident=(),
    enter=("spanning-tree pseudo-information",),
    help="The priorities this switch reports as designated or root bridge, for VLANs, bridge "
    "domains and MST instances. Make the block first on the settings above (Spanning tree, "
    "Spanning-tree pseudo-information).",
    settings=(
        *_pseudo("vlan", "VLANs", "vlan", "these VLANs", Field("vlans", "VLANs", "vlans")),
        *_pseudo(
            "bd",
            "Bridge domains",
            "bridge-domain",
            "these bridge domains",
            Field("domains", "Bridge domains", "numlist", 1, 16383),
        ),
        *_pseudo(
            "mst",
            "MST instances",
            "mst",
            "these MST instances",
            Field("instances", "MST instances", "numlist", 0, 4094),
        ),
    ),
)

# ---- flat lines (global configuration) -----------------------------------------------------

HARDWARE_SETTINGS: tuple[Setting, ...] = (
    Setting(
        "downlink_delay",
        "Delay before the ports to a fabric extender come up",
        "downlink delay {state}[ timeout {seconds}]",
        (
            _pick("state", "Delay", ("enable", "disable")),
            _num("seconds", "Seconds", 5, 300, optional=True),
        ),
        group=HARDWARE,
        help="Holds the ports that lead to fabric extenders down for a while after the switch "
        "starts. Remove needs the same words.",
    ),
    Setting(
        "fabricpath_aggregate_routes",
        "FabricPath multicast: aggregate routes",
        "fabricpath multicast aggregate-routes[ exclude {vlans}]",
        (Field("vlans", "Except these VLANs", "numlist", 1, 1024, optional=True),),
        group=HARDWARE,
        help="Remove needs the same VLANs.",
    ),
    Setting(
        "ecp_max_retries",
        "Fibre Channel over Ethernet: ECP retries",
        "ecp max-retries {retries}",
        (_num("retries", "Retries", 0, 7),),
        no_line="no ecp max-retries",
        group=HARDWARE,
    ),
    _flag(
        "ecp_mode_lan",
        "Fibre Channel over Ethernet: ECP mode LAN",
        "ecp mode lan",
        HARDWARE,
    ),
    Setting(
        "ecp_timer",
        "Fibre Channel over Ethernet: ECP retransmission timer",
        "ecp retransmission-timer-exponent {exponent}",
        (_num("exponent", "Exponent", 10, 20, "The timer is 2 to this power microseconds"),),
        no_line="no ecp retransmission-timer-exponent",
        group=HARDWARE,
    ),
    Setting(
        "chassis_management",
        "Chassis management instance",
        "chassis management-instance {name} fabric {fabric}",
        (_NAME, _num("fabric", "Fabric", 1, 2)),
        no_line="no chassis management-instance {name} fabric {fabric}",
        group=HARDWARE,
        help="Remove needs the same name and fabric.",
    ),
    Setting(
        "fabric_override_profile",
        "Fabric database: override profile",
        "fabric database override-profile {profile}",
        (Field("profile", "Profile", "name"),),
        group=HARDWARE,
        help="Remove needs the same profile.",
    ),
    Setting(
        "fabric_override_vrf_profile",
        "Fabric database: override VRF profile",
        "fabric database override-vrf-profile {profile}",
        (Field("profile", "Profile", "name"),),
        group=HARDWARE,
        help="Remove needs the same profile.",
    ),
    _flag(
        "vdc_combined_hostname",
        "Combine the VDC name with the host name",
        "vdc combined-hostname",
        HARDWARE,
        "The prompt of a VDC shows the switch's host name and the VDC's name.",
    ),
)

HARDWARE_SCOPES: tuple[Scope, ...] = (
    _VDC,
    _VDC_TEMPLATE,
    _LINE_COM1,
    _FEX,
    _PERSONALITY,
    _VP_GROUP,
    _SRV6_LOCATOR,
    _SRV6_ENCAP,
    _VIRTUAL_SERVICE,
    _PSEUDO,
)

# ---- reading the places back --------------------------------------------------------------

# (scope, the configuration line that is its header)
_FIXED = (
    (_LINE_COM1, "line com1"),
    (_PERSONALITY, "personality"),
    (_VIRTUAL_SERVICE, "virtual-service global"),
    (_PSEUDO, "spanning-tree pseudo-information"),
)


def _instance(scope: Scope, ident: dict[str, str], title: str, kids: Iterable[str]) -> Instance:
    return Instance(scope.key, ident, title, (), found_values(scope.settings, kids))


def hardware_instances(config: str | None) -> tuple[Instance, ...]:
    """The places of this module that ``config`` (``show running-config`` text; None: not read)
    has, with the settings they have: each VDC, VDC template, fabric extender, VP group and
    SRv6 locator, then the fixed places (``line com1``, personality, the global virtual-service
    block, the spanning-tree pseudo-information block and the SRv6 source address) that have a
    line of this page. A fixed place with nothing set is not listed: its form is shown without
    values."""
    instances: list[Instance] = []
    for header, kids in config_sections(config or ""):
        words = header.split()
        if words[:3] == ["vdc", "resource", "template"] and len(words) == 4:
            instances.append(
                _instance(_VDC_TEMPLATE, {"name": words[3]}, f"Template {words[3]}", kids)
            )
        elif words[:1] == ["vdc"] and len(words) >= 2 and words[1] != "combined-hostname":
            instances.append(_instance(_VDC, {"name": words[1]}, f"VDC {words[1]}", kids))
        elif words[:1] == ["fex"] and len(words) == 2 and words[1].isdigit():
            instances.append(_instance(_FEX, {"chassis": words[1]}, f"FEX {words[1]}", kids))
        elif words[:1] == ["vp-group"] and len(words) == 2 and words[1].isdigit():
            instances.append(
                _instance(_VP_GROUP, {"number": words[1]}, f"VP group {words[1]}", kids)
            )
        elif header == "segment-routing":
            for line in kids:
                parts = line.split()
                if len(parts) == 2 and parts[0] == "locator":
                    instances.append(
                        _instance(_SRV6_LOCATOR, {"name": parts[1]}, f"Locator {parts[1]}", ())
                    )
            encapsulation = _instance(_SRV6_ENCAP, {}, _SRV6_ENCAP.label, kids)
            if encapsulation.values:
                instances.append(encapsulation)
        else:
            for scope, enter in _FIXED:
                if header == enter:
                    place = _instance(scope, {}, scope.label, kids)
                    if place.values:
                        instances.append(place)
    return tuple(instances)
