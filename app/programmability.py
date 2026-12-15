"""The switch's programming interfaces: gRPC, NETCONF, RESTCONF, NX-SDK, Container Tracker and
OpenFlow. What each is doing, and the few settings the switch has for them.

The page is described with the same parts as the Monitor sessions page
(``app/protocols.py``): one scope per interface, each setting the one line it sends with
checked values in its blanks. ``NxapiClient.configure_programmability`` sends them. A
feature is turned on and off on the Features page; an interface whose feature is off shows
only a note saying so.

Read from the switch: ``show feature`` first; then, for the features that are on, ``show
running-config`` (text, for the values set), ``show grpc gnmi service statistics`` (gRPC),
``show nxsdk internal service`` (NX-SDK) and ``show openflow switch 1`` (OpenFlow).

Tried on cisco-25gb (N9K-C92160YC-X, NX-OS 9.3(16), 2026-11-13), each feature turned on and
off again, nothing saved:

- gRPC: ``grpc port <1024-65535>``, ``grpc gnmi max-concurrent-calls <1-16>`` and ``grpc
  certificate <name>``, each with a ``no`` form that names the value (a bare ``no grpc
  port`` is "% Incomplete command"). ``grpc use-vrf`` is "% Invalid command", so no VRF
  setting is offered. The certificate need not exist when typed. ``show grpc gnmi service
  statistics`` prints the endpoint (VRF, address, certificate dates, call counts).
- NETCONF: ``netconf sessions <1-10>`` and ``netconf idle-timeout <0-1440>`` (minutes) with
  their ``no`` forms. ``netconf ssh port`` is "% Invalid command", and no ``show netconf``
  command exists, so the page shows only the lines set.
- RESTCONF: ``feature restconf`` only; ``restconf port`` and ``restconf idle-timeout`` are
  "% Invalid command", and ``show restconf`` is "% Incomplete command".
- NX-SDK: ``feature nxsdk`` (``show feature`` calls it nxsdk_mgr); ``nxsdk service-name
  <name>`` (at most 20 characters) is refused with "Service <name> not found" unless an
  application of that name is installed, which NXray cannot do. ``show nxsdk internal
  service`` prints how many services run and the application path.
- Container Tracker: ``feature container-tracker`` turns on, but the switch has no
  ``container-tracker`` command and no ``show container-tracker``: the page shows the
  feature's state only.
- OpenFlow: ``feature openflow`` turns on, and ``openflow`` is accepted, but ``switch 1
  pipeline 201`` is refused ("OpenFlow Switch submode configuration command failed") because
  the 92160YC-X has no OpenFlow TCAM region, which needs a TCAM carve and a restart. NXray
  shows the state, and sets up a logical switch once the switch has the region; it does not
  carve TCAM.

The OpenFlow logical switch and its sub-switches (#174) are set from Cisco's OpenFlow plug-in
guide and the command words of the switch's own list (``switch``, ``sub-switch``): not typed on
the switch, which cannot make an OpenFlow switch (above). A line it refuses is shown with its
reason.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.features import feature_states
from app.nxapi import NxapiClient, NxapiCommandError
from app.protocols import (
    Field,
    Instance,
    Protocol,
    ProtocolChange,
    ProtocolView,
    Scope,
    Setting,
    Table,
    build_change,
    found_values,
)
from app.vxlan import parse_vxlan_config

GRPC = "grpc"
NETCONF = "netconf"
RESTCONF = "restconf"
NXSDK = "nxsdk_mgr"  # as show feature names it; the command is feature nxsdk
CONTAINER_TRACKER = "container-tracker"
OPENFLOW = "openflow"

CONFIG_COMMAND = "show running-config"
GRPC_COMMAND = "show grpc gnmi service statistics"
NXSDK_COMMAND = "show nxsdk internal service"
OPENFLOW_COMMAND = "show openflow switch 1"

NXSDK_NAME_MAX = 20

# Each interface: its scope key, its feature as show feature names it, what to call it.
INTERFACES = (
    ("grpc", GRPC, "gRPC"),
    ("netconf", NETCONF, "NETCONF"),
    ("restconf", RESTCONF, "RESTCONF"),
    ("nxsdk", NXSDK, "NX-SDK"),
    ("container_tracker", CONTAINER_TRACKER, "Container Tracker"),
    ("openflow", OPENFLOW, "OpenFlow"),
)


def _service_name(values: dict[str, str]) -> None:
    if len(values.get("name", "")) > NXSDK_NAME_MAX:
        raise ValueError(f"the service name is at most {NXSDK_NAME_MAX} characters")


_GRPC = Scope(
    key="grpc",
    label="gRPC",
    ident=(),
    enter=(),
    help="The gRPC server (gNMI): the port it listens on and its certificate. Remove puts a "
    "setting back to its default.",
    settings=(
        Setting(
            "port",
            "Port",
            "grpc port {port}",
            (Field("port", "Port", "int", 1024, 65535, hint="Default 50051"),),
            group="Server",
        ),
        Setting(
            "max_calls",
            "Calls at once",
            "grpc gnmi max-concurrent-calls {calls}",
            (Field("calls", "Calls", "int", 1, 16, hint="Default 8"),),
            group="Server",
            help="How many gNMI calls the server answers at once.",
        ),
        Setting(
            "certificate",
            "Certificate",
            "grpc certificate {name}",
            (
                Field(
                    "name",
                    "Trustpoint",
                    "name",
                    hint="A trustpoint made on the SSH and certificates page",
                ),
            ),
            group="Server",
            help="Without one the switch makes its own short-lived certificate.",
        ),
        Setting(
            "use_vrf",
            "VRF",
            "grpc use-vrf {vrf}",
            (Field("vrf", "VRF", "choice", choices=("default",), hint="The VRF it listens in"),),
            no_line="no grpc use-vrf {vrf}",
            group="Server",
            help="The switch's own list names the default VRF here. An earlier read on "
            "9.3(16) called this line invalid while gRPC was on, so the switch may refuse it.",
        ),
    ),
)

_NETCONF = Scope(
    key="netconf",
    label="NETCONF",
    ident=(),
    enter=(),
    help="The NETCONF server. Remove puts a setting back to its default.",
    settings=(
        Setting(
            "sessions",
            "Sessions at once",
            "netconf sessions {sessions}",
            (Field("sessions", "Sessions", "int", 1, 10),),
            group="Server",
        ),
        Setting(
            "idle_timeout",
            "Idle time",
            "netconf idle-timeout {minutes}",
            (Field("minutes", "Minutes", "int", 0, 1440, hint="0: never closes an idle session"),),
            group="Server",
        ),
    ),
)

_RESTCONF = Scope(
    key="restconf",
    label="RESTCONF",
    ident=(),
    enter=(),
    help="RESTCONF has no setting of its own on this switch: it answers on NX-API's web server.",
)

_NXSDK = Scope(
    key="nxsdk",
    label="NX-SDK",
    ident=(),
    enter=(),
    help="NX-SDK runs applications you wrote on the switch.",
    settings=(
        Setting(
            "service",
            "Application service",
            "nxsdk service-name {name}[ profile {profile}]",
            (
                Field(
                    "name",
                    "Service name",
                    "name",
                    hint=f"At most {NXSDK_NAME_MAX} characters; the application must be installed",
                ),
                Field(
                    "profile",
                    "Profile",
                    "name",
                    optional=True,
                    hint="A NX-SDK profile made on the switch; empty: none",
                ),
            ),
            no_line="no nxsdk service-name {name}",
            group="Applications",
            check=_service_name,
            help="Starts an application the switch has installed. NXray cannot install one.",
        ),
        Setting(
            "remote_port",
            "Port applications connect to",
            "nxsdk remote port {port}",
            (Field("port", "Port", "int", minimum=1, maximum=65535),),
            no_line="no nxsdk remote port",
            group="Applications",
            help="The port programs on other machines use to reach the NX-SDK service.",
        ),
    ),
)

_NXSDK_PROFILE = Scope(
    key="nxsdk_profile",
    label="NX-SDK profile",
    ident=(Field("name", "Profile", "name", placeholder="apps"),),
    enter=("nxsdk profile {name}",),
    create=True,
    create_label="Make an NX-SDK profile",
    delete=("no nxsdk profile {name}",),
    delete_warning="Applications that use the profile lose its permissions.",
    help="What the applications of this profile may change on the switch.",
    settings=(
        Setting(
            "profile_throttle",
            "Throttle the changes",
            "system modifications throttle",
            group="Changes",
            help="Slow down the changes the applications make to the switch.",
        ),
        Setting(
            "profile_permit",
            "Permit changes",
            "system modifications permit",
            group="Changes",
            help="Let the applications change the switch's configuration.",
            warning="Applications of this profile can change what the switch does.",
        ),
    ),
)

_CONTAINER_TRACKER = Scope(
    key="container_tracker",
    label="Container Tracker",
    ident=(),
    enter=(),
    help="Container Tracker has no command of its own on this switch beyond its feature.",
)

_OPENFLOW = Scope(
    key="openflow",
    label="OpenFlow",
    ident=(),
    enter=(),
    help="The OpenFlow agent. NXray shows its state; the logical switches and sub-switches "
    "below set it up.",
)

_OF_SWITCH = Field(
    "switch", "Logical switch", "int", minimum=1, maximum=255, hint="Its number, such as 1"
)
_OF_SUB = Field("sub", "Sub-switch", "int", minimum=1, maximum=255, hint="Its number, such as 1")


def _check_datapath(values: dict[str, str]) -> None:
    if not re.fullmatch(r"0x[0-9a-fA-F]{1,16}", values["id"]):
        raise ValueError("the datapath ID is a hexadecimal number of up to 16 digits: 0x1a2b")


def _openflow_settings(logical: bool) -> tuple[Setting, ...]:
    """The lines of an OpenFlow logical switch (``logical``) or of one of its sub-switches."""
    seconds = Field("seconds", "Seconds", "int", minimum=1, maximum=65535)
    settings = [
        Setting(
            key="controller",
            label="Controller",
            line="controller ipv4 {address}[ port {port}][ vrf {vrf}] security {security}",
            no_line="no controller ipv4 {address}[ port {port}][ vrf {vrf}] security {security}",
            group="Controller",
            fields=(
                Field("address", "Address", "ipv4", placeholder="192.0.2.10"),
                Field(
                    "port",
                    "Port",
                    "int",
                    minimum=1,
                    maximum=65535,
                    optional=True,
                    hint="6653 when empty",
                ),
                Field("vrf", "VRF", "name", optional=True, hint="Where the controller is reached"),
                Field("security", "Security", "choice", choices=("none", "tls")),
            ),
            help="The OpenFlow controller this switch takes its flow rules from. Remove needs "
            "the same values.",
        ),
        Setting(
            key="datapath_id",
            label="Datapath ID",
            line="datapath-id {id}",
            no_line="no datapath-id",
            group="Identity",
            fields=(Field("id", "ID", "text", hint="Hexadecimal, such as 0x1a2b3c"),),
            check=_check_datapath,
            help="The number the controller knows this switch by.",
        ),
        Setting(
            key="protocol_version",
            label="OpenFlow version",
            line="protocol-version {version}",
            no_line="no protocol-version",
            group="Controller",
            fields=(
                Field(
                    "version",
                    "Version",
                    "choice",
                    choices=("1.0", "1.3", "negotiate"),
                    hint="negotiate: the highest version both sides know",
                ),
            ),
        ),
        Setting(
            key="probe_interval",
            label="Probe interval",
            line="probe-interval {seconds}",
            no_line="no probe-interval",
            group="Controller",
            fields=(seconds,),
            help="How long the connection to the controller may be silent before the "
            "switch asks whether it is still there.",
        ),
        Setting(
            key="max_backoff",
            label="Longest wait before reconnecting",
            line="max-backoff {seconds}",
            no_line="no max-backoff",
            group="Controller",
            fields=(seconds,),
        ),
        Setting(
            key="rate_limit",
            label="Packets sent up to the controller",
            line="rate-limit packet_in {rate}[ burst {burst}]",
            no_line="no rate-limit packet_in",
            group="Controller",
            fields=(
                Field("rate", "Packets per second", "int", minimum=1, maximum=4294967295),
                Field("burst", "Burst", "int", minimum=1, maximum=4294967295, optional=True),
            ),
            help="Caps how many packets the switch hands to the controller.",
        ),
        Setting(
            key="logging_flow_mod",
            label="Log flow changes",
            line="logging flow-mod",
            group="Logging",
            help="Write a log line for each flow rule the controller adds, changes or removes.",
        ),
        Setting(
            key="tls_trust_point",
            label="TLS trust point",
            line="tls trust-point local {local}[ remote {remote}]",
            no_line="no tls trust-point",
            group="Controller",
            fields=(
                Field("local", "This switch's trust point", "name"),
                Field("remote", "Controller's trust point", "name", optional=True),
            ),
            help="The certificates a TLS connection to the controller uses.",
        ),
    ]
    if logical:
        settings += [
            Setting(
                key="default_miss",
                label="A packet no flow rule matches",
                line="default-miss {action}",
                no_line="no default-miss",
                group="Flows",
                fields=(
                    Field(
                        "action",
                        "Action",
                        "choice",
                        choices=(
                            "controller",
                            "continue-controller",
                            "continue-drop",
                            "continue-normal",
                            "drop",
                            "normal",
                        ),
                        hint="drop is the default; normal: forward as the switch would",
                    ),
                ),
            ),
            Setting(
                key="of_port",
                label="Port under OpenFlow",
                line="of-port interface {port}",
                no_line="no of-port interface {port}",
                group="Flows",
                fields=(Field("port", "Port", "ethport", placeholder="Ethernet1/5"),),
                help="Hand a port to OpenFlow: the controller's rules decide its traffic.",
                warning="Traffic on this port follows the controller's rules, not the "
                "switch's own tables.",
            ),
            Setting(
                key="statistics_interval",
                label="How often statistics are collected",
                line="statistics collection-interval {seconds}",
                no_line="no statistics collection-interval",
                group="Logging",
                fields=(Field("seconds", "Seconds", "int", minimum=0, maximum=65535),),
            ),
        ]
    return tuple(settings)


_OPENFLOW_SWITCH = Scope(
    key="openflow_switch",
    label="OpenFlow logical switch",
    ident=(
        _OF_SWITCH,
        Field(
            "pipeline",
            "Pipeline",
            "int",
            minimum=1,
            maximum=255,
            optional=True,
            hint="Needed to make the switch, such as 201; empty for one that exists",
        ),
    ),
    enter=("openflow", "switch {switch}[ pipeline {pipeline}]"),
    create=True,
    create_label="Make a logical switch",
    delete=("openflow", "no switch {switch}"),
    delete_warning="Its controller connections and flow rules go with it.",
    help="One OpenFlow switch on the switch's ports. Needs an OpenFlow TCAM region, which "
    "takes a TCAM carve and a restart: NXray does not carve TCAM.",
    settings=_openflow_settings(logical=True),
)

_OPENFLOW_SUB = Scope(
    key="openflow_sub",
    label="OpenFlow sub-switch",
    ident=(_OF_SWITCH, _OF_SUB),
    enter=("openflow", "switch {switch}", "sub-switch {sub}"),
    create=True,
    create_label="Make a sub-switch",
    delete=("openflow", "switch {switch}", "no sub-switch {sub}"),
    delete_warning="Its controller connections and flow rules go with it.",
    help="A part of a logical switch with its own controller.",
    settings=_openflow_settings(logical=False),
)

SCOPES = (
    _GRPC,
    _NETCONF,
    _RESTCONF,
    _NXSDK,
    _CONTAINER_TRACKER,
    _OPENFLOW,
    _OPENFLOW_SWITCH,
    _OPENFLOW_SUB,
    _NXSDK_PROFILE,
)
# The scopes that belong to a feature's card besides the one named after it.
_WITH = {"openflow_switch": OPENFLOW, "openflow_sub": OPENFLOW, "nxsdk_profile": "nxsdk"}

_ON_ONLY = {
    "restconf": "On. It uses NX-API's web server and has no setting of its own.",
    "container_tracker": "On. The switch has no setting or status command for it.",
}


def parse_facts(output: str | None) -> tuple[tuple[str, str], ...]:
    """The ``Name : value`` lines of a command's text as (name, value) pairs; lines of
    another shape are left out."""
    facts = []
    for line in (output or "").splitlines():
        if match := re.fullmatch(r"\s*([^:=\s][^:]*?)\s*:\s*(\S.*?)\s*", line):
            facts.append((match.group(1), match.group(2)))
    return tuple(facts)


def parse_programmability_config(config: str) -> dict[str, dict[str, dict[str, str]]]:
    """The top-level ``grpc``, ``netconf`` and ``nxsdk`` lines of ``show running-config``, as
    setting values by scope."""
    values: dict[str, dict[str, dict[str, str]]] = {"grpc": {}, "netconf": {}, "nxsdk": {}}
    for raw in config.splitlines():
        if raw[:1].isspace():
            continue
        line = raw.strip()
        if match := re.fullmatch(r"grpc port (\d+)", line):
            values["grpc"]["port"] = {"port": match.group(1)}
        elif match := re.fullmatch(r"grpc gnmi max-concurrent-calls (\d+)", line):
            values["grpc"]["max_calls"] = {"calls": match.group(1)}
        elif match := re.fullmatch(r"grpc certificate (\S+)", line):
            values["grpc"]["certificate"] = {"name": match.group(1)}
        elif match := re.fullmatch(r"netconf sessions (\d+)", line):
            values["netconf"]["sessions"] = {"sessions": match.group(1)}
        elif match := re.fullmatch(r"netconf idle-timeout (\d+)", line):
            values["netconf"]["idle_timeout"] = {"minutes": match.group(1)}
        elif match := re.fullmatch(r"nxsdk service-name (\S+)(?: profile (\S+))?", line):
            values["nxsdk"]["service"] = {
                "name": match.group(1),
                **({"profile": match.group(2)} if match.group(2) else {}),
            }
    return values


def openflow_instances(config: str) -> list[Instance]:
    """Each OpenFlow logical switch and sub-switch of ``show running-config``, with the lines
    it has (``openflow`` > ``switch N [pipeline P]`` > ``sub-switch M``)."""
    tree = parse_vxlan_config(config)
    found: list[Instance] = []
    for top in tree.children():
        if top != "openflow":
            continue
        for line in tree.children(top):
            words = line.split()
            if len(words) < 2 or words[0] != "switch":
                continue
            inner = tree.children(top, line)
            ident = {"switch": words[1], "pipeline": words[3] if len(words) >= 4 else ""}
            found.append(
                Instance(
                    "openflow_switch",
                    ident,
                    f"Logical switch {words[1]}",
                    (),
                    found_values(_OPENFLOW_SWITCH.settings, inner),
                )
            )
            for sub in inner:
                parts = sub.split()
                if len(parts) == 2 and parts[0] == "sub-switch":
                    found.append(
                        Instance(
                            "openflow_sub",
                            {"switch": words[1], "sub": parts[1]},
                            f"Sub-switch {parts[1]} of switch {words[1]}",
                            (),
                            found_values(_OPENFLOW_SUB.settings, tree.children(top, line, sub)),
                        )
                    )
    return found


def parse_programmability(
    states: dict[str, bool],
    config: str | None = None,
    grpc: str | None = None,
    nxsdk: str | None = None,
    openflow: str | None = None,
) -> ProtocolView:
    """The page from the feature states and the text of each read (None: not read, as
    while its feature is off or the account may not read it)."""
    values = parse_programmability_config(config or "")
    facts_of = {
        "grpc": parse_facts(grpc),
        "nxsdk": parse_facts(nxsdk),
        "openflow": (
            (("State", openflow.strip().splitlines()[0]),) if (openflow or "").strip() else ()
        ),
    }
    instances = []
    off = []
    for scope, feature, label in INTERFACES:
        if not states.get(feature, False):
            off.append(label)
            continue
        facts = facts_of.get(scope) or (("State", _ON_ONLY.get(scope, "On")),)
        instances.append(Instance(scope, {}, label, facts, values.get(scope, {})))
    if states.get(OPENFLOW, False) and config:
        instances.extend(openflow_instances(config))
    notes = []
    if off:
        notes.append(
            f"Off on the switch: {', '.join(off)}. An NXray admin turns a feature on on the "
            "Features page; its settings then appear here."
        )
    if config is None and any(states.get(f, False) for f in (GRPC, NETCONF, NXSDK)):
        notes.append(
            "The switch did not show its configuration to NXray's account: the values set "
            "are not shown."
        )
    tables = (
        Table(
            "Interfaces",
            ("Interface", "State"),
            tuple(
                (label, "on" if states.get(feature, False) else "off")
                for _, feature, label in INTERFACES
            ),
        ),
    )
    return ProtocolView(tuple(instances), tables, tuple(notes))


PROGRAMMABILITY = Protocol(
    key="programmability",
    name="Programmability",
    summary="gRPC, NETCONF, RESTCONF, NX-SDK, Container Tracker and OpenFlow",
    features=(),
    commands=(),
    parse=lambda bodies: parse_programmability({}),
    scopes=SCOPES,
    about=(
        "The ways a program can talk to the switch besides NX-API. Turning a feature on opens "
        "another way in, so each is off until an NXray admin turns it on on the Features page."
    ),
)


@dataclass(frozen=True)
class ProgrammabilityPage:
    """Everything the Programmability page shows."""

    protocol: Protocol
    view: ProtocolView
    problem: str = ""
    missing: tuple[str, ...] = ()  # always empty: each interface is shown or noted on its own
    # The scopes whose card is shown: those whose feature is on. The switch refuses an
    # interface's lines while its feature is off, so no form is offered for it.
    shown_scopes: tuple[Scope, ...] = ()


def _text(client: NxapiClient, command: str) -> str | None:
    try:
        return client.show_text(command)
    except NxapiCommandError:
        return None


def load_programmability_page(client: NxapiClient) -> ProgrammabilityPage:
    """``show feature``; for each feature that is on, its text reads."""
    (feature,) = client.show("show feature")
    states = feature_states(feature)
    on = {name for _, name, _ in INTERFACES if states.get(name, False)}
    config = _text(client, CONFIG_COMMAND) if on & {GRPC, NETCONF, NXSDK, OPENFLOW} else None
    view = parse_programmability(
        states,
        config,
        _text(client, GRPC_COMMAND) if GRPC in on else None,
        _text(client, NXSDK_COMMAND) if NXSDK in on else None,
        _text(client, OPENFLOW_COMMAND) if OPENFLOW in on else None,
    )
    shown = tuple(
        scope
        for scope in SCOPES
        if any(
            key == _WITH.get(scope.key, scope.key) and states.get(feature, False)
            for key, feature, _ in INTERFACES
        )
    )
    return ProgrammabilityPage(PROGRAMMABILITY, view, shown_scopes=shown)


def check_programmability_place(page: ProgrammabilityPage, ident: dict[str, str]) -> None:
    """Every scope is the whole switch: nothing to check."""


def build_programmability_change(
    scope: str, setting: str, action: str, ident: dict[str, str], values: dict[str, str]
) -> ProtocolChange:
    """``build_change`` for the Programmability page."""
    return build_change(PROGRAMMABILITY, scope, setting, action, ident, values)
