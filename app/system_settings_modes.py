"""Places of features that are off on the probe switch, on the Switch-wide settings page (#174):
the HSRP anycast group, EVPN multisite border gateway, EVPN Ethernet-segment multihoming, EVPN
over MPLS instances, and NGOAM connectivity checks.

The command words come from the switch's own ``show cli list recurse`` in configuration mode
(cisco-25gb, N9K-C92160YC-X, NX-OS 9.3(16), read 2026-12-14 with each feature turned on and off
again): the modes ``anycast``, ``config-evpn-msite-bgw``, ``evpn-esi-mh``, ``evi`` and
``configngoamconnectcheck``, and the commands in them. The lines that enter a place and the value
ranges come from Cisco's NX-OS 9.3 guides, wide where the guide gives none, so the switch has the
last word. None of them was typed on a switch: the features are off on it, and it is in
production. Each goes through the usual confirm page, and a line the switch refuses is shown with
the switch's own reason.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from app.config_tools import config_sections
from app.protocols import Field, Instance, Scope, Setting, found_values, vrf_field
from app.protocols import choice_field as _pick
from app.protocols import number_field as _num


def _flag(key: str, label: str, line: str, group: str, help: str = "") -> Setting:
    """A line with no value."""
    return Setting(key, label, line, group=group, help=help)


# ---- HSRP anycast group (``hsrp anycast <n> <family>``) --------------------------------------

_HSRP_ANYCAST = Scope(
    key="hsrp_anycast_group",
    label="HSRP anycast group",
    ident=(
        _num("number", "Anycast ID", 1, 4096),
        _pick("family", "For", ("ipv4", "ipv6", "both")),
    ),
    enter=("hsrp anycast {number} {family}",),
    help="The anycast gateway a vPC pair or a FabricPath fabric shares. Needs the hsrp feature.",
    settings=(
        Setting(
            "anycast_switch_id",
            "Switch ID",
            "switch-id {switch_id}",
            (_num("switch_id", "Switch ID", 1, 4094),),
            no_line="no switch-id",
            group="Anycast",
            help="The FabricPath switch ID the group answers as.",
        ),
    ),
)

# ---- EVPN multisite border gateway (``evpn multisite border-gateway <site>``) ---------------

_MULTISITE = Scope(
    key="evpn_multisite",
    label="EVPN multisite border gateway",
    ident=(_num("site", "Site ID", 1, 4294967295, "The multisite site this switch is in"),),
    enter=("evpn multisite border-gateway {site}",),
    help="Timers and split horizon of a border gateway between VXLAN EVPN sites. Needs the "
    "nv overlay feature.",
    settings=(
        Setting(
            "msite_delay_restore",
            "Delay before the border gateway takes over again",
            "delay-restore time {seconds}",
            (_num("seconds", "Seconds", 30, 1000, "Default 180"),),
            no_line="no delay-restore time",
            group="Timers",
            help="How long the site's links stay down after a restart, so routes are ready first.",
        ),
        Setting(
            "msite_df_election",
            "Designated forwarder election time",
            "df-election time {seconds}",
            (_num("seconds", "Seconds", 1, 30, "Default 3"),),
            no_line="no df-election time",
            group="Timers",
            help="How long the border gateways of a site wait to pick which one forwards "
            "multi-destination traffic.",
        ),
        _flag(
            "msite_split_horizon",
            "Split horizon per site",
            "split-horizon per-site",
            "Behaviour",
            "Do not send a site's own traffic back to it.",
        ),
    ),
)

# ---- EVPN Ethernet-segment multihoming (``evpn esi multihoming``) -------------------------

_ESI = Scope(
    key="evpn_esi",
    label="EVPN Ethernet-segment multihoming",
    ident=(),
    enter=("evpn esi multihoming",),
    help="Settings for the Ethernet segments of an EVPN multihomed host. Needs the nv overlay "
    "feature.",
    settings=(
        Setting(
            "esi_delay_restore",
            "Delay before an Ethernet segment comes up",
            "ethernet-segment delay-restore time {seconds}",
            (_num("seconds", "Seconds", 30, 1000, "Default 180"),),
            no_line="no ethernet-segment delay-restore time",
            group="Ethernet segments",
            help="How long a restarted switch keeps its segment ports down.",
        ),
        _flag(
            "esi_vlan_consistency",
            "VLAN consistency check",
            "vlan-consistency-check",
            "Ethernet segments",
            "Take a segment's ports down when the two switches disagree on its VLANs.",
        ),
    ),
)

# ---- EVPN over MPLS (``evpn`` and ``evi <n>``) -----------------------------------------------

_EVPN = Scope(
    key="evpn_top",
    label="EVPN instances (EVIs)",
    ident=(),
    enter=("evpn",),
    help="EVPN over MPLS or segment routing names its networks by EVPN instance. Make an "
    "instance here, then set its route distinguisher below.",
    settings=(
        Setting(
            "evpn_evi",
            "EVPN instance",
            "evi {evi}",
            (_num("evi", "EVI", 1, 16777215),),
            group="Instances",
            help="Make an EVPN instance. Remove takes it out with its settings.",
        ),
    ),
)

_EVI = Scope(
    key="evpn_evi",
    label="EVPN instance",
    ident=(_num("evi", "EVI", 1, 16777215),),
    enter=("evpn", "evi {evi}"),
    help="Name an EVPN instance's route distinguisher.",
    settings=(
        _flag(
            "evi_rd_auto",
            "Route distinguisher worked out by the switch",
            "rd auto",
            "Route distinguisher",
            "The switch builds it from its router ID and the EVI.",
        ),
    ),
)

# ---- NGOAM connectivity check (``ngoam connect-check <id>``) ---------------------------------

_CONNECT = Scope(
    key="ngoam_connect",
    label="NGOAM connectivity check",
    ident=(_num("check", "Check", 1, 4294967295, "Its number"),),
    enter=("ngoam connect-check {check}",),
    create=True,
    create_label="Make a connectivity check",
    delete=("no ngoam connect-check {check}",),
    delete_warning="The check stops running.",
    help="A check that probes a destination now and then and reports when it stops answering. "
    "Needs the ngoam feature.",
    settings=(
        _flag(
            "connect_dest_unknown",
            "Destination: any unknown address",
            "dest ip unknown",
            "Destination",
            "Probe addresses the switch has not learned.",
        ),
        Setting(
            "connect_dest_ip",
            "Destination address",
            "dest ip {address}",
            (Field("address", "Address", "ip"),),
            no_line="no dest ip {address}",
            group="Destination",
            help="Where the check sends its probes.",
        ),
        Setting(
            "connect_dest_mac",
            "Destination MAC address",
            "dest mac {mac}",
            (Field("mac", "MAC address", "mac", placeholder="0200.0000.0001"),),
            no_line="no dest mac {mac}",
            group="Destination",
        ),
        Setting(
            "connect_pad",
            "Probe data pattern",
            "data-pattern pad {pad}",
            (Field("pad", "Pattern", "hexnum", hint="Hexadecimal, such as 0xab"),),
            no_line="no data-pattern pad",
            group="Probe",
            help="The byte pattern the probes are padded with.",
        ),
    ),
)

# ---- 802.1X sign-in profile (``dot1x credentials <name>``) -------------------------------------

_DOT1X_CREDENTIAL = Scope(
    key="dot1x_credential",
    label="802.1X sign-in profile (credentials)",
    ident=(Field("name", "Profile", "name", hint="The profile's name", placeholder="uplink"),),
    enter=("dot1x credentials {name}",),
    create=True,
    create_label="Make a sign-in profile",
    delete=("no dot1x credentials {name}",),
    delete_warning="Ports that use the profile cannot sign in as a device any more.",
    help="The name and password this switch signs in with when it is itself a device behind "
    "another switch's 802.1X port. Needs the dot1x feature.",
    settings=(
        Setting(
            "dot1x_anonymous_id",
            "Anonymous identity",
            "anonymous-id {identity}",
            (
                Field(
                    "identity",
                    "Identity",
                    "text",
                    hint="Sent in the clear before the real name is protected",
                ),
            ),
            no_line="no anonymous-id",
            group="Profile",
            help="The name the first, unprotected step of the sign-in shows.",
        ),
    ),
)

# ---- multicast VPN of a VRF (``vrf context <name>`` > ``mdt ...``) ---------------------------

MDT = "Multicast VPN (MDT)"

_MDT_VRF = Scope(
    key="mdt_vrf",
    label="Multicast VPN (MDT) of a VRF",
    ident=(vrf_field(optional=False),),
    enter=("vrf context {vrf}",),
    help="The multicast distribution tree a VRF's multicast VPN uses between the provider edge "
    "switches. Make the VRF first. These lines are typed here, not on the PIM page, because "
    "NXray's limited role has no rule for them.",
    settings=(
        Setting(
            "mdt_default",
            "Default MDT group",
            "mdt default {group}",
            (Field("group", "Group", "maddr4", placeholder="232.1.1.1"),),
            no_line="no mdt default",
            group=MDT,
            help="The multicast group that carries this VRF's multicast VPN traffic between "
            "the provider edge switches.",
        ),
        Setting(
            "mdt_data",
            "Data MDT groups",
            "mdt data {range}[ threshold {kbps}]",
            (
                Field("range", "Group range", "group4", placeholder="232.2.0.0/24"),
                _num("kbps", "Switch over above (kbps)", 1, 4294967, optional=True),
            ),
            no_line="no mdt data {range}",
            group=MDT,
            help="Groups big flows move to, so only the switches that want them get them.",
        ),
        Setting(
            "mdt_source",
            "MDT source interface",
            "mdt source {source}",
            (Field("source", "Interface", "source", hint="Its address is the tunnel source"),),
            no_line="no mdt source",
            group=MDT,
        ),
        Setting(
            "mdt_mtu",
            "MDT MTU",
            "mdt mtu {mtu}",
            (_num("mtu", "MTU", 576, 9216),),
            no_line="no mdt mtu",
            group=MDT,
        ),
        Setting(
            "mdt_asm_shared_tree",
            "MDT: use the shared tree for ASM groups",
            "mdt asm-use-shared-tree",
            group=MDT,
        ),
        Setting(
            "mdt_enforce_safi",
            "MDT: only BGP MDT SAFI",
            "mdt enforce-bgp-mdt-safi",
            group=MDT,
            help="Take MDT information only from BGP's MDT address family.",
        ),
        Setting(
            "mdt_hello",
            "MDT PIM hello interval",
            "mdt pim hello-interval {milliseconds}",
            (_num("milliseconds", "Milliseconds", 1, 18724286),),
            no_line="no mdt pim hello-interval",
            group=MDT,
        ),
        Setting(
            "mdt_jp",
            "MDT PIM join and prune interval",
            "mdt pim jp-interval {seconds}",
            (_num("seconds", "Seconds", 1, 65535),),
            no_line="no mdt pim jp-interval",
            group=MDT,
        ),
    ),
)

# ---- fabric database profile maps and static hosts -----------------------------------------

FABRIC = "Fabric database"
_HOW = _pick(
    "how", "Profile", ("static", "dynamic"), "static: a profile you name; dynamic: learned"
)
_PROFILE_NAME = Field("profile", "Profile name", "name", optional=True, hint="For static only")
_ENCAP = _pick("encap", "Encapsulation", ("dot1q", "vni"))


def _check_map_line(values: dict[str, str]) -> None:
    """A static line names its profile; a dynamic one has none; the number fits its kind."""
    if values["how"] == "static" and not values["profile"]:
        raise ValueError("A static line needs the profile's name")
    if values["how"] == "dynamic" and values["profile"]:
        raise ValueError("A dynamic line takes no profile name")
    number = values.get("id", "")
    if number:
        low, high = (2, 4095) if values["encap"] == "dot1q" else (1, 16777214)
        if not low <= int(number) <= high:
            raise ValueError(f"A {values['encap']} number is {low} to {high}")


def _map_settings(vrf: bool) -> tuple[Setting, ...]:
    tail = "{how}[ {profile}]"
    one = (_ENCAP, _num("id", "Number", 1, 16777214), _HOW, _PROFILE_NAME)
    every = (_ENCAP, _HOW, _PROFILE_NAME)
    settings = [
        Setting(
            "map_ethertag_id",
            "Ethernet tag: one tag",
            f"ethernet-tag encapsulation {{encap}} {{id}} {tail}",
            one,
            no_line="no ethernet-tag encapsulation {encap} {id}",
            check=_check_map_line,
            group=FABRIC,
            help="How a tag of the encapsulation is configured: with a named profile, or "
            "dynamically. Remove needs the encapsulation and the number.",
        ),
        Setting(
            "map_ethertag_default",
            "Ethernet tag: every other tag",
            f"ethernet-tag encapsulation {{encap}} default {tail}",
            every,
            no_line="no ethernet-tag encapsulation {encap} default",
            check=_check_map_line,
            group=FABRIC,
        ),
        Setting(
            "map_vdp_id",
            "VDP: one tag",
            f"vdp {{encap}} {{id}} {tail}",
            one,
            no_line="no vdp {encap} {id}",
            check=_check_map_line,
            group=FABRIC,
            help="The same for tags that virtual stations ask for with VDP.",
        ),
        Setting(
            "map_vdp_default",
            "VDP: every other tag",
            f"vdp {{encap}} default {tail}",
            every,
            no_line="no vdp {encap} default",
            check=_check_map_line,
            group=FABRIC,
        ),
        _flag("map_dot1q_dynamic", "Dynamic profile for 802.1Q", "dot1q default dynamic", FABRIC),
        _flag("map_vni_dynamic", "Dynamic profile for VNIs", "vni default dynamic", FABRIC),
    ]
    if vrf:
        settings.append(
            Setting(
                "map_vrf_default",
                "Default VRF",
                f"vrf default {tail}",
                (_HOW, _PROFILE_NAME),
                no_line="no vrf default",
                check=_check_map_line_vrf,
                group=FABRIC,
                help="How the default VRF is configured.",
            )
        )
        settings.append(
            Setting(
                "map_vrf",
                "A VRF",
                f"vrf {{vrf_name}} {tail}",
                (
                    Field("vrf_name", "VRF", "name", hint="A VRF made on the switch"),
                    _HOW,
                    _PROFILE_NAME,
                ),
                no_line="no vrf {vrf_name}",
                check=_check_map_line_vrf,
                group=FABRIC,
                help="How a VRF is configured. Remove needs the VRF.",
            )
        )
    return tuple(settings)


def _check_map_line_vrf(values: dict[str, str]) -> None:
    _check_map_line({**values, "encap": "dot1q", "id": ""})


_PROFILE_MAP = Scope(
    key="fabric_profile_map",
    label="Fabric database profile map",
    ident=(_num("map", "Profile map", 2, 4096),),
    enter=("fabric database profile-map {map}",),
    create=True,
    create_label="Make a profile map",
    delete=("no fabric database profile-map {map}",),
    delete_warning="Interfaces that inherit the map lose its profiles.",
    help="Which configuration profile a tag gets on the interfaces that inherit this map. "
    "Needs the fabric forwarding feature.",
    settings=_map_settings(vrf=False),
)

_PROFILE_MAP_GLOBAL = Scope(
    key="fabric_profile_map_global",
    label="Fabric database global profile map",
    ident=(),
    enter=("fabric database profile-map global",),
    help="The profile map every interface uses unless it inherits its own. Needs the fabric "
    "forwarding feature.",
    settings=_map_settings(vrf=True),
)

_STATIC_HOST = Scope(
    key="fabric_static_host",
    label="Fabric database static host",
    ident=(),
    enter=("fabric database static-host",),
    help="Hosts the fabric knows without learning them. Needs the fabric forwarding feature.",
    settings=(
        Setting(
            "static_host_vni",
            "VNI",
            "vni {vni}",
            (_num("vni", "VNI", 1, 16777214),),
            no_line="no vni {vni}",
            group=FABRIC,
            help="Remove needs the same VNI.",
        ),
    ),
)

# ---- VRRS pathway (``vrrs pathway <name>`` on an interface) -----------------------------------

_VRRS = Scope(
    key="vrrs_pathway",
    label="VRRS pathway",
    ident=(
        Field("interface", "Interface", "interface", hint="A VLAN interface or a routed port"),
        Field("pathway", "Pathway", "name"),
    ),
    enter=("interface {interface}", "vrrs pathway {pathway}"),
    create=True,
    create_label="Make a VRRS pathway",
    delete=("interface {interface}", "no vrrs pathway {pathway}"),
    delete_warning="Groups that follow the pathway lose it.",
    help="A virtual router redundancy service pathway: the address and virtual MAC a group of "
    "services shares. Needs the vrrpv3 feature.",
    settings=(
        Setting(
            "vrrs_address",
            "IPv4 address",
            "address {address}",
            (Field("address", "Address", "ipv4"),),
            no_line="no address {address}",
            group="VRRS",
            help="Remove needs the same address.",
        ),
        Setting(
            "vrrs_address6",
            "IPv6 address",
            "address {address6}",
            (Field("address6", "Address", "ipv6"),),
            no_line="no address {address6}",
            group="VRRS",
            help="Remove needs the same address.",
        ),
        Setting(
            "vrrs_mac",
            "Virtual MAC address",
            "mac address {mac}",
            (Field("mac", "MAC address", "mac", placeholder="0200.0000.0001"),),
            no_line="no mac address {mac}",
            group="VRRS",
        ),
        _flag("vrrs_mac_inherit", "Virtual MAC: inherit", "mac address inherit", "VRRS"),
        Setting(
            "vrrs_advert",
            "How often the MAC is advertised",
            "mac advert interval {seconds}",
            (_num("seconds", "Seconds", 1, 300),),
            no_line="no mac advert interval",
            group="VRRS",
        ),
        Setting(
            "vrrs_description",
            "Description",
            "description {text}",
            (Field("text", "Text", "text"),),
            no_line="no description",
            group="VRRS",
        ),
        _flag("vrrs_shutdown", "Turned off", "shutdown", "VRRS"),
    ),
)

# ---- Kubernetes server of Container Tracker (``kubernetes server ip-address <a> port <p>``) -----

_KUBERNETES = Scope(
    key="kubernetes_server",
    label="Kubernetes server",
    ident=(Field("address", "Address", "ip"), _num("port", "Port", 1, 65535)),
    enter=("kubernetes server ip-address {address} port {port}",),
    create=True,
    create_label="Add a Kubernetes server",
    delete=("no kubernetes server ip-address {address} port {port}",),
    delete_warning="Container Tracker stops following its services.",
    help="A Kubernetes server Container Tracker follows. Needs the container-tracker feature.",
    settings=(
        Setting(
            "kubernetes_watch",
            "Watch a service",
            "watch service {service} action apply-acl {acl}",
            (Field("service", "Service", "name"), Field("acl", "Access list", "name")),
            no_line="no watch service {service} action apply-acl {acl}",
            group="Services",
            help="Apply an access list for a service of the server. Remove needs both names.",
        ),
    ),
)

MODE_SCOPES: tuple[Scope, ...] = (
    _HSRP_ANYCAST,
    _MDT_VRF,
    _MULTISITE,
    _ESI,
    _EVPN,
    _EVI,
    _CONNECT,
    _DOT1X_CREDENTIAL,
    _PROFILE_MAP,
    _PROFILE_MAP_GLOBAL,
    _STATIC_HOST,
    _VRRS,
    _KUBERNETES,
)

# ---- reading the places back ----------------------------------------------------------------

_ANYCAST = re.compile(r"hsrp anycast (\d+) (ipv4|ipv6|both)")
_SITE = re.compile(r"evpn multisite border-gateway (\d+)")
_CHECK = re.compile(r"ngoam connect-check (\d+)")
_CREDENTIAL = re.compile(r"dot1x credentials (\S+)")
_PROFILE_MAP_HEAD = re.compile(r"fabric database profile-map (\d+)")
_VRRS_HEAD = re.compile(r"vrrs pathway (\S+)")
_KUBERNETES_HEAD = re.compile(r"kubernetes server ip-address (\S+) port (\d+)(?: vrf \S+)?")


def _instance(scope: Scope, ident: dict[str, str], title: str, kids: Iterable[str]) -> Instance:
    return Instance(scope.key, ident, title, (), found_values(scope.settings, kids))


def mode_instances(config: str | None) -> tuple[Instance, ...]:
    """The places of this module that ``config`` (``show running-config`` text; None: not read)
    has, with the settings they have."""
    found: list[Instance] = []
    for header, kids in config_sections(config or ""):
        words = header.split()
        if match := _ANYCAST.fullmatch(header):
            number, family = match.groups()
            found.append(
                _instance(
                    _HSRP_ANYCAST,
                    {"number": number, "family": family},
                    f"Anycast group {number} ({family})",
                    kids,
                )
            )
        elif match := _SITE.fullmatch(header):
            found.append(
                _instance(_MULTISITE, {"site": match.group(1)}, f"Site {match.group(1)}", kids)
            )
        elif match := _CHECK.fullmatch(header):
            found.append(
                _instance(_CONNECT, {"check": match.group(1)}, f"Check {match.group(1)}", kids)
            )
        elif match := _CREDENTIAL.fullmatch(header):
            found.append(
                _instance(
                    _DOT1X_CREDENTIAL, {"name": match.group(1)}, f"Profile {match.group(1)}", kids
                )
            )
        elif words[:2] == ["vrf", "context"] and len(words) == 3:
            place = _instance(_MDT_VRF, {"vrf": words[2]}, f"VRF {words[2]}", kids)
            if place.values:
                found.append(place)
        elif match := _PROFILE_MAP_HEAD.fullmatch(header):
            found.append(
                _instance(_PROFILE_MAP, {"map": match.group(1)}, f"Map {match.group(1)}", kids)
            )
        elif header == "fabric database profile-map global":
            found.append(_instance(_PROFILE_MAP_GLOBAL, {}, _PROFILE_MAP_GLOBAL.label, kids))
        elif match := _KUBERNETES_HEAD.fullmatch(header):
            ident = {"address": match.group(1), "port": match.group(2)}
            found.append(
                _instance(_KUBERNETES, ident, f"{match.group(1)} port {match.group(2)}", kids)
            )
        elif header == "fabric database static-host":
            found.append(_instance(_STATIC_HOST, {}, _STATIC_HOST.label, kids))
        elif header.startswith("interface "):
            for line in kids:
                if match := _VRRS_HEAD.fullmatch(line):
                    ident = {"interface": header.split()[1], "pathway": match.group(1)}
                    found.append(
                        _instance(_VRRS, ident, f"{ident['interface']} {match.group(1)}", ())
                    )
        elif header == "evpn esi multihoming":
            place = _instance(_ESI, {}, _ESI.label, kids)
            if place.values:
                found.append(place)
        elif header == "evpn":
            numbers = [
                parts[1]
                for parts in (line.split() for line in kids)
                if len(parts) == 2 and parts[0] == "evi" and parts[1].isdigit()
            ]
            if numbers:
                found.append(_instance(_EVPN, {}, _EVPN.label, kids))
            found.extend(_instance(_EVI, {"evi": n}, f"EVI {n}", ()) for n in numbers)
    return tuple(found)
