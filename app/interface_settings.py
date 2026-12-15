"""Interface settings: every interface line the switch lists that no other NXray page sends, for
Ethernet ports, port-channels, sub-interfaces, mgmt0 and port profiles (#164), and for VLAN
interfaces, loopbacks, tunnels and the NVE interface (#165).

The lines are in ``app/interface_settings_link.py`` (link, media, power saving, logging, LLDP),
``app/interface_settings_layer2.py`` (switchport, VLAN mapping, layer 2 tunnelling, spanning tree,
first-hop security, multicast VLAN registration, port-channel and LACP) and
``app/interface_settings_ip.py`` (IPv4, IGMP, IPv6, MLD, neighbor discovery). The lines the
virtual interfaces add, and which of the lines above they take too, are in
``app/interface_settings_virtual.py``. Each is described once, as data, in the parts the
Switch-wide settings page is built from (``app/protocols.py``).

The page reads ``show running-config`` (text) for the lines set and ``show interface brief`` for
the ports. It has well over a hundred settings, so a scope is drawn for one place at a time: the
page offers a form to pick the port, port-channel, sub-interface, port profile, VLAN interface,
loopback, tunnel or NVE interface, lists the places
that already have a setting of this page, and shows the forms of the picked one only
(``Scope.pick``). A change goes through ``POST /interface-settings/change`` with a confirm page
first; ``NxapiClient.configure_interface_settings`` sends it.

Which interface takes a line comes from the switch's own ``show cli list recurse`` (cisco-25gb,
N9K-C92160YC-X, NX-OS 9.3(16), read 2026-12-13). None of the lines was typed on a switch: it is
in production.
"""

from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass

from app.config_tools import config_sections
from app.interface_settings_features import ROWS as FEATURE_ROWS
from app.interface_settings_ip import ROWS as IP_ROWS
from app.interface_settings_kit import (
    CHANNEL,
    ETHERNET,
    LOOPBACK,
    MGMT,
    NVE,
    OTHER,
    PROFILE,
    SUB,
    TUNNEL,
    VLAN,
    Row,
)
from app.interface_settings_layer2 import ROWS as LAYER2_ROWS
from app.interface_settings_link import ROWS as LINK_ROWS
from app.interface_settings_options import ROWS as OPTION_ROWS
from app.interface_settings_virtual import ROWS as VIRTUAL_ROWS
from app.interface_settings_virtual import WIDEN
from app.nxapi import NxapiClient, NxapiCommandError
from app.protocols import (
    Field,
    FoundLine,
    Instance,
    Protocol,
    ProtocolChange,
    ProtocolView,
    Scope,
    Setting,
    Table,
    build_change,
    check_value,
    find_setting_lines,
    found_values,
    table_rows,
)
from app.protocols import number_field as num
from app.switch import text
from app.system_settings_monitor import PORT_PROFILE_SETTINGS
from app.track import track_interfaces

CONFIG_COMMAND = "show running-config"
PAGE_COMMANDS = ("show interface brief",)

# The rows of the port modules also go on the interfaces that are not ports where the switch
# lists them there (``WIDEN``); the rows of ``interface_settings_virtual`` are for those only.
ROWS: tuple[Row, ...] = (
    *(
        (kinds + WIDEN.get(setting.key, ""), setting)
        for kinds, setting in (
            *LINK_ROWS,
            *LAYER2_ROWS,
            *IP_ROWS,
        )
    ),
    *VIRTUAL_ROWS,
    *FEATURE_ROWS,
    *OPTION_ROWS,
)

_ETHERNET_NAME = re.compile(r"Ethernet[0-9]+/[0-9]+(?:/[0-9]+)?")
_CHANNEL_NAME = re.compile(r"port-channel[0-9]+")
_VLAN_NAME = re.compile(r"[Vv]lan([0-9]+)")
_LOOPBACK_NAME = re.compile(r"[Ll]oopback([0-9]+)")
_TUNNEL_NAME = re.compile(r"[Tt]unnel([0-9]+)")
_NVE_NAME = re.compile(r"[Nn]ve([0-9]+)")
_SUB_NAME = re.compile(r"((?:Ethernet[0-9]+/[0-9]+(?:/[0-9]+)?)|(?:port-channel[0-9]+))\.([0-9]+)")
_OTHER_NAME = re.compile(r"[A-Za-z][A-Za-z-]*[0-9]+(?:/[0-9]+){0,2}(?:\.[0-9]+)?")


def _settings(kind: str) -> tuple[Setting, ...]:
    """The settings of ``ROWS`` that belong on one kind of interface, in the order of the rows."""
    return tuple(setting for kinds, setting in ROWS if kind in kinds)


_ETHERNET_SCOPE = Scope(
    key="ethernet",
    label="Ethernet port",
    ident=(
        Field(
            "port",
            "Port",
            "ethport",
            hint="A front port such as Ethernet1/3",
            placeholder="Ethernet1/3",
        ),
    ),
    enter=("interface {port}",),
    settings=_settings(ETHERNET),
    pick=True,
    help="Pick a port to see and change its lines. A line the port cannot take (a routing line "
    "on a switched port, for one) is refused by the switch, and its reason is shown.",
)

_CHANNEL_SCOPE = Scope(
    key="channel",
    label="Port-channel",
    ident=(
        Field(
            "channel",
            "Port-channel",
            "channel",
            hint="A port-channel made on the Port-channels page",
            placeholder="port-channel20",
        ),
    ),
    enter=("interface {channel}",),
    settings=_settings(CHANNEL),
    pick=True,
    help="Pick a port-channel to see and change its lines.",
)

_SUB_SCOPE = Scope(
    key="subinterface",
    label="Sub-interface",
    ident=(
        Field(
            "parent",
            "Parent",
            "port",
            hint="A routed front port or port-channel",
            placeholder="Ethernet1/3",
        ),
        num("number", "Sub-interface number", 1, 4094),
    ),
    enter=("interface {parent}.{number}",),
    settings=_settings(SUB),
    create=True,
    create_label="Make a sub-interface",
    delete=("no interface {parent}.{number}",),
    delete_warning="The sub-interface and its address and settings are removed.",
    pick=True,
    help="A sub-interface carries one VLAN of a routed port or port-channel. Make it first, "
    "then pick it.",
)

_MGMT_SCOPE = Scope(
    key="mgmt",
    label="Management interface (mgmt0)",
    ident=(),
    enter=("interface mgmt0",),
    settings=_settings(MGMT),
)

_PROFILE_SCOPE = Scope(
    key="profile",
    label="Port profile",
    ident=(
        Field("name", "Name", "name"),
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
    settings=(*PORT_PROFILE_SETTINGS, *_settings(PROFILE)),
    create=True,
    create_label="Make a port profile",
    pick=True,
    help="A set of interface lines applied to many ports at once. Make a profile, pick it, "
    "and set the lines it should carry; the lines reach the ports that inherit it. The switch "
    "refuses a line the profile's type cannot take.",
)

_VLAN_SCOPE = Scope(
    key="vlan_interface",
    label="VLAN interface",
    ident=(Field("vlan", "VLAN", "vlan", hint="A VLAN interface made on the Routing page"),),
    enter=("interface Vlan{vlan}",),
    settings=_settings(VLAN),
    pick=True,
    help="Pick a VLAN interface to see and change its lines. The interface must exist: make it "
    "on the Routing page first (the interface-vlan feature must be on).",
)

_LOOPBACK_SCOPE = Scope(
    key="loopback",
    label="Loopback",
    ident=(num("loopback", "Loopback number", 0, 1023, "A loopback made on the Loopbacks page"),),
    enter=("interface loopback{loopback}",),
    settings=_settings(LOOPBACK),
    pick=True,
    help="Pick a loopback to see and change its lines. Make it on the Loopbacks page first.",
)

_TUNNEL_SCOPE = Scope(
    key="tunnel",
    label="Tunnel",
    ident=(num("tunnel", "Tunnel number", 0, 65535, "A tunnel made on the Tunnels page"),),
    enter=("interface tunnel{tunnel}",),
    settings=_settings(TUNNEL),
    pick=True,
    help="Pick a tunnel to see and change its lines. Make it on the Tunnels page first (the "
    "tunnel feature must be on).",
)

_NVE_SCOPE = Scope(
    key="nve",
    label="NVE interface",
    ident=(num("nve", "NVE interface number", 1, 1, "The switch has one: nve1"),),
    enter=("interface nve{nve}",),
    settings=_settings(NVE),
    pick=True,
    help="Pick the NVE interface to see and change its lines. Make it on the VXLAN page first "
    "(the nv overlay feature must be on).",
)

_OTHER_SCOPE = Scope(
    key="other",
    label="Other interface type",
    ident=(
        Field(
            "name",
            "Interface",
            "otherif",
            hint="An interface of hardware this switch does not have: a fabric extender, "
            "virtual Ethernet or Fibre Channel, MPLS-TE or pseudowire interface",
            placeholder="vethernet1",
        ),
    ),
    enter=("interface {name}",),
    settings=_settings(OTHER),
    pick=True,
    help="Type the name of an interface of another Nexus model (vethernet1, vfc1, fc1/1, "
    "Tunnel-te1, pseudowire1 and so on). This switch has none, so the switch refuses the name "
    "and says why; on a model that has them the lines go through. A fabric extender's host "
    "port (Ethernet101/1/1) is an Ethernet port: use that place.",
)

SCOPES = (
    _ETHERNET_SCOPE,
    _CHANNEL_SCOPE,
    _SUB_SCOPE,
    _MGMT_SCOPE,
    _PROFILE_SCOPE,
    _VLAN_SCOPE,
    _LOOPBACK_SCOPE,
    _TUNNEL_SCOPE,
    _NVE_SCOPE,
    _OTHER_SCOPE,
)
_SCOPE_BY_KEY = {scope.key: scope for scope in SCOPES}

INTERFACE_SETTINGS = Protocol(
    key="interface-settings",
    name="Interface settings",
    summary="The interface lines the other port pages do not have: link and media, switchport, "
    "VLAN mapping, layer 2 tunnelling, LACP, IPv4, IPv6, IGMP and MLD, for ports, "
    "port-channels, sub-interfaces, mgmt0, port profiles, VLAN interfaces, loopbacks, tunnels, "
    "the NVE interface and the interface types of other Nexus hardware",
    features=(),
    commands=(),
    parse=lambda bodies: parse_interface_settings(None),
    scopes=SCOPES,
    about=(
        "Pick a port, port-channel, sub-interface, port profile, VLAN interface, loopback, "
        "tunnel, the NVE interface or an interface of other Nexus hardware, then open a group "
        "to see its settings. Each shows its "
        "current value when the interface has it set; a setting at its default is not stored in "
        "the configuration. A line the interface cannot take is refused by the switch, and the "
        "switch's reason is shown."
    ),
)


@dataclass(frozen=True)
class InterfaceSettingsPage:
    """Everything the Interface settings page shows."""

    protocol: Protocol
    view: ProtocolView
    interfaces: tuple[str, ...] = ()  # mgmt0, ports, port-channels, VLAN interfaces, loopbacks
    ports: tuple[str, ...] = ()  # the front ports and port-channels
    ethernets: tuple[str, ...] = ()  # the front ports
    channels: tuple[str, ...] = ()  # the port-channels
    vrfs: tuple[str, ...] = ()
    config: str | None = None  # ``show running-config``; None when the account may not read it
    problem: str = ""
    missing: tuple[str, ...] = ()


# ---- reading the places back ---------------------------------------------------------------


def _place(header: str) -> tuple[Scope, dict[str, str]] | None:
    """The scope and identity of a ``interface ...`` or ``port-profile ...`` line, or None."""
    words = header.split()
    if words[:1] == ["port-profile"] and len(words) >= 2:
        kind = words[2] if words[1] == "type" and len(words) > 3 else ""
        return _PROFILE_SCOPE, {"name": words[-1], **({"kind": kind} if kind else {})}
    if words[:1] != ["interface"] or len(words) != 2:
        return None
    name = words[1]
    if _ETHERNET_NAME.fullmatch(name):
        return _ETHERNET_SCOPE, {"port": name}
    if _CHANNEL_NAME.fullmatch(name):
        return _CHANNEL_SCOPE, {"channel": name}
    if match := _SUB_NAME.fullmatch(name):
        return _SUB_SCOPE, {"parent": match.group(1), "number": match.group(2)}
    if name == "mgmt0":
        return _MGMT_SCOPE, {}
    for scope, pattern, field in (
        (_VLAN_SCOPE, _VLAN_NAME, "vlan"),
        (_LOOPBACK_SCOPE, _LOOPBACK_NAME, "loopback"),
        (_TUNNEL_SCOPE, _TUNNEL_NAME, "tunnel"),
        (_NVE_SCOPE, _NVE_NAME, "nve"),
    ):
        if match := pattern.fullmatch(name):
            return scope, {field: str(int(match.group(1)))}
    if _OTHER_NAME.fullmatch(name):
        return _OTHER_SCOPE, {"name": name}
    return None


def _title(scope: Scope, ident: dict[str, str]) -> str:
    if scope is _MGMT_SCOPE:
        return "mgmt0"
    if scope is _SUB_SCOPE:
        return f"{ident['parent']}.{ident['number']}"
    if scope is _PROFILE_SCOPE:
        return f"Port profile {ident['name']}"
    if scope is _VLAN_SCOPE:
        return f"Vlan{ident['vlan']}"
    if scope is _LOOPBACK_SCOPE:
        return f"loopback{ident['loopback']}"
    if scope is _TUNNEL_SCOPE:
        return f"Tunnel{ident['tunnel']}"
    if scope is _NVE_SCOPE:
        return f"nve{ident['nve']}"
    if scope is _OTHER_SCOPE:
        return ident["name"]
    return ident.get("port") or ident.get("channel", "")


def _instance(scope: Scope, ident: dict[str, str], kids: list[str], picked: bool) -> Instance:
    found = [f for f in find_setting_lines(scope.settings, "\n".join(kids))]
    facts = tuple((f.setting.label, f.line) for f in found)
    return Instance(
        scope.key,
        ident,
        _title(scope, ident),
        facts,
        found_values(scope.settings, kids),
        picked,
    )


def interface_places(config: str | None) -> tuple[Instance, ...]:
    """The interfaces and port profiles of ``config`` (``show running-config`` text; None: not
    read) that have a line of this page set, with the settings they have."""
    places: list[Instance] = []
    for header, kids in config_sections(config or ""):
        place = _place(header)
        if place is None:
            continue
        scope, ident = place
        instance = _instance(scope, ident, kids, picked=False)
        if instance.facts:
            places.append(instance)
    return tuple(places)


def _set_lines(config: str) -> tuple[tuple[str, str, str], ...]:
    """(interface, setting, line) for every line of this page in the configuration."""
    rows: list[tuple[str, str, str]] = []
    for header, kids in config_sections(config):
        place = _place(header)
        if place is None:
            continue
        scope, ident = place
        found: list[FoundLine] = find_setting_lines(scope.settings, "\n".join(kids))
        rows += [(_title(scope, ident), f.setting.label, f.line) for f in found]
    return tuple(rows)


def parse_interface_settings(config: str | None) -> ProtocolView:
    """The page from the text of ``show running-config`` (None: not read, as when the account
    may not)."""
    notes: tuple[str, ...] = ()
    tables: tuple[Table, ...] = ()
    if config is None:
        notes = (
            "The switch did not show its configuration to NXray's account: the values set "
            "are not shown.",
        )
    else:
        tables = (
            Table(
                "Set on the switch",
                ("Interface", "Setting", "Line"),
                _set_lines(config),
                empty="None of this page's settings is set on any interface: each is at the "
                "switch's default.",
                note="Every interface line of the configuration that a setting on this page "
                "makes. A line starting with no is a setting that is on by default and was "
                "turned off.",
                wrap_column=2,
            ),
        )
    return ProtocolView(interface_places(config), tables, notes)


def _names(brief: dict[str, object] | None) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The front ports and the port-channels in ``show interface brief``."""
    ethernets: list[str] = []
    channels: list[str] = []
    for row in table_rows(brief or {}, "TABLE_interface", "ROW_interface"):
        name = text(row.get("interface"))
        if _ETHERNET_NAME.fullmatch(name):
            ethernets.append(name)
        elif _CHANNEL_NAME.fullmatch(name):
            channels.append(name)
    return tuple(dict.fromkeys(ethernets)), tuple(dict.fromkeys(channels))


def load_interface_settings_page(client: NxapiClient) -> InterfaceSettingsPage:
    """One request for the ports, then ``show running-config`` as text."""
    (brief,) = client.show(*PAGE_COMMANDS)
    try:
        config: str | None = client.show_text(CONFIG_COMMAND)
    except NxapiCommandError:
        config = None
    ethernets, channels = _names(brief)
    return InterfaceSettingsPage(
        INTERFACE_SETTINGS,
        parse_interface_settings(config),
        interfaces=tuple(dict.fromkeys(("mgmt0", *track_interfaces(brief)))),
        ports=(*ethernets, *channels),
        ethernets=ethernets,
        channels=channels,
        config=config,
    )


# ---- the picked place -----------------------------------------------------------------------


def pick_interface_place(
    page: InterfaceSettingsPage, place: dict[str, str]
) -> InterfaceSettingsPage:
    """``page`` with the place named in ``place`` (``scope`` and ``id_<name>``, from the page's
    own address or a form that was refused) drawn with its forms: its lines from the
    configuration, or none when it has nothing set. A place the switch does not have, or a
    value that is no good, is said on the page instead."""
    scope = _SCOPE_BY_KEY.get(place.get("scope", ""))
    if scope is None or not scope.pick:
        return page
    given = {f.name: place.get(f"id_{f.name}", "") for f in scope.ident}
    if not any(value.strip() for value in given.values()):
        return page
    try:
        ident = {f.name: check_value(f, given[f.name]) for f in scope.ident}
        check_interface_settings_place(page, ident)
    except ValueError as exc:
        return dataclasses.replace(page, problem=f"{scope.label}: {exc}.")
    ident = {name: value for name, value in ident.items() if value}
    kids: list[str] = []
    for header, lines in config_sections(page.config or ""):
        found = _place(header)
        if found is not None and found[0] is scope and _same_place(scope, found[1], ident):
            ident, kids = found[1], lines
            break
    picked = _instance(scope, ident, kids, picked=True)
    others = tuple(
        i for i in page.view.instances if not (i.scope == scope.key and i.ident == ident)
    )
    view = dataclasses.replace(page.view, instances=(*others, picked))
    return dataclasses.replace(page, view=view)


def _same_place(scope: Scope, found: dict[str, str], ident: dict[str, str]) -> bool:
    """A port profile is found by its name (the type is not needed to name it again)."""
    if scope is _PROFILE_SCOPE:
        return found["name"] == ident["name"]
    return found == ident


# ---- building a change ----------------------------------------------------------------------


def check_interface_settings_place(page: InterfaceSettingsPage, ident: dict[str, str]) -> None:
    """Refuse a port or port-channel the switch does not have."""
    port = ident.get("port", "").strip()
    if port and port not in page.ethernets:
        raise ValueError(f"the switch has no port {port}")
    channel = ident.get("channel", "").strip()
    if channel and channel not in page.channels:
        raise ValueError(f"the switch has no {channel}; make it on the Port-channels page first")
    parent = ident.get("parent", "").strip()
    if parent and parent not in page.ports:
        raise ValueError(f"the switch has no {parent}")
    for field, name, advice in (
        ("vlan", "Vlan", "make it on the Routing page first"),
        ("loopback", "loopback", "make it on the Loopbacks page first"),
        ("tunnel", "Tunnel", "make it on the Tunnels page first"),
        ("nve", "nve", "make it on the VXLAN page first"),
    ):
        number = ident.get(field, "").strip()
        if number and f"{name}{int(number)}".lower() not in _known_interfaces(page):
            raise ValueError(f"the switch has no {name}{int(number)}; {advice}")


def _known_interfaces(page: InterfaceSettingsPage) -> frozenset[str]:
    """The interfaces the switch has that are not ports, lower-cased: the VLAN interfaces and
    loopbacks of ``show interface brief``, and every ``interface ...`` of the configuration (a
    tunnel or the NVE interface is not in the brief list)."""
    names = {name.lower() for name in page.interfaces}
    for header, _kids in config_sections(page.config or ""):
        words = header.split()
        if len(words) == 2 and words[0] == "interface":
            names.add(words[1].lower())
    return frozenset(names)


def build_interface_settings_change(
    scope: str, setting: str, action: str, ident: dict[str, str], values: dict[str, str]
) -> ProtocolChange:
    """``build_change`` for the Interface settings page."""
    return build_change(INTERFACE_SETTINGS, scope, setting, action, ident, values)
