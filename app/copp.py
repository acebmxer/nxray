"""Control-plane policing (CoPP): the policy that limits the traffic sent to the switch's
own CPU, its classes, their rate limits and what each class passed or dropped.

The switch puts every packet meant for its CPU (routing protocols, ARP, LLDP, SSH, ...)
into one of the classes of the policy applied to the control plane, and polices each
class to a rate so a flood cannot overload the CPU. The page shows it and, from #167,
changes it: class-maps and policy-maps of type control-plane, the policy applied to the
control plane and its scale factor. It is built on the same parts as the QoS page
(``app/protocols.py``); ``NxapiClient.configure_copp`` sends what ``build_copp_change``
builds. The lines follow the switch's own command list (NX-OS 9.3(16)); none is tried on a
switch. Cisco's own classes and policies (``copp-system-p-...``) cannot be changed.

Read from the switch: ``show policy-map interface control-plane`` (JSON). Read on
cisco-25gb (NX-OS 9.3(16), 2026-11-10): the policy is ``copp-system-p-policy-strict``
with 25 classes; each class row has its matches (access groups, exceptions, protocols),
``set cos``, the police rate and burst, and per module the bytes that conformed
(transmitted) and violated (dropped) with their 5-minute rates in bytes per second.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.config_tools import RUNNING_COMMAND
from app.nxapi import NxapiClient, NxapiCommandError
from app.ports import human_bytes, human_rate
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
    table_rows,
)
from app.qos_more import name_field
from app.switch import int_or, text

COMMAND = "show policy-map interface control-plane"
BUILT_IN_PREFIX = "copp-system-p-"
EXCEPTIONS = (
    "ip option",
    "ip icmp redirect",
    "ip icmp unreachable",
    "ip municast",
    "ipv6 option",
    "ipv6 icmp redirect",
    "ipv6 icmp unreachable",
    "ipv6 municast",
    "ttl-failure",
    "glean",
    "mtu-failure",
    "nat-flow",
    "sflow",
    "mvpn",
    "multicast rpf-failure",
    "multicast sg-rpf-failure",
    "multicast dest-miss",
    "multicast ipv6-rpf-failure",
    "multicast ipv6-sg-rpf-failure",
    "multicast ipv6-dest-miss",
)
PROTOCOLS = ("arp", "mpls", "mpls router-alert", "mpls exp 6")
RATE_UNITS = ("kbps", "mbps", "gbps", "pps")
BURST_UNITS = ("bytes", "kbytes", "mbytes", "packets")

# ---- what the page changes --------------------------------------------------------------

CONTROL_PLANE = Scope(
    key="control_plane",
    label="Control plane (the policy applied to the CPU)",
    ident=(),
    enter=("control-plane",),
    help="The policy that polices the traffic sent to the switch's own CPU, and how its "
    "limits scale per module.",
    settings=(
        Setting(
            "service_policy",
            "Policy",
            "service-policy input {policy}",
            (name_field("policy", "Policy-map", "A control-plane policy-map made below"),),
            help="Applies the policy to the control plane. To take it off, type the same "
            "policy again.",
            warning="Traffic to the switch's own CPU is limited by this policy at once: a "
            "limit that is too low drops routing protocol and management traffic, "
            "NXray's too.",
            group="Policy",
        ),
        Setting(
            "scale_factor",
            "Scale factor",
            "scale-factor {factor} module {module}",
            (
                Field(
                    "factor",
                    "Factor",
                    "decimal",
                    minimum=0,
                    maximum=10,
                    hint="A number such as 0.5 or 1.5: the policy's limits are multiplied by it",
                ),
                Field(
                    "module",
                    "Module",
                    "numlist",
                    minimum=1,
                    maximum=64,
                    hint="The module number, such as 1",
                    placeholder="1",
                ),
            ),
            help="Multiplies the limits of the control-plane policy on a module. To remove "
            "it, type the same factor and module again.",
            group="Policy",
        ),
    ),
)

CONTROL_PLANE_DYNAMIC = Scope(
    key="control_plane_dynamic",
    label="Control plane, dynamic policy",
    ident=(),
    enter=("control-plane dynamic",),
    help="A second policy for the control plane, applied beside the first.",
    settings=(
        Setting(
            "service_policy_dynamic",
            "Dynamic policy",
            "service-policy-dynamic input {policy}",
            (name_field("policy", "Policy-map", "A control-plane policy-map made below"),),
            help="Applies the policy dynamically. To take it off, type the same policy again.",
            warning="Traffic to the switch's own CPU is limited by this policy at once.",
            group="Policy",
        ),
    ),
)

CLASS_MAP = Scope(
    key="copp_cmap",
    label="Class-map (match traffic to the CPU)",
    ident=(
        name_field("cmap", "Class-map"),
        Field(
            "mode",
            "Match",
            "choice",
            choices=("match-any", "match-all"),
            hint="match-any: traffic that fits one of the lines; match-all: traffic that fits "
            "every line",
        ),
    ),
    enter=("class-map type control-plane {mode} {cmap}",),
    create=True,
    create_label="Make a control-plane class-map",
    delete=("no class-map type control-plane {cmap}",),
    delete_warning="The switch refuses while a policy-map uses the class-map.",
    help="Picks out traffic sent to the CPU for a control-plane policy-map's class.",
    settings=(
        Setting(
            "match_acl",
            "Match an ACL",
            "match access-group name {acl}",
            (name_field("acl", "ACL", "An IP or MAC ACL made on the ACLs page"),),
            help="Traffic the ACL permits.",
            group="Match",
        ),
        Setting(
            "match_redirect",
            "Match redirected packets",
            "match redirect {kind}",
            (
                Field(
                    "kind",
                    "Redirected by",
                    "choice",
                    choices=("dhcp-snoop", "arp-inspect"),
                ),
            ),
            help="Packets DHCP snooping or ARP inspection sent to the CPU.",
            group="Match",
        ),
        Setting(
            "match_exception",
            "Match an exception",
            "match exception {exception}",
            (Field("exception", "Exception", "choice", choices=EXCEPTIONS),),
            help="Packets that reach the CPU because the hardware could not forward them: "
            "IP options, ICMP, TTL, MTU, glean, multicast RPF failures and others.",
            group="Match",
        ),
        Setting(
            "match_protocol",
            "Match a protocol",
            "match protocol {protocol}",
            (Field("protocol", "Protocol", "choice", choices=PROTOCOLS),),
            help="ARP, or MPLS packets (all, with the router alert option, or with "
            "experimental bits 6).",
            group="Match",
        ),
    ),
)

POLICY = Scope(
    key="copp_policy",
    label="Policy-map (limit traffic to the CPU)",
    ident=(name_field("policy", "Policy-map"),),
    enter=("policy-map type control-plane {policy}",),
    create=True,
    create_label="Make a control-plane policy-map",
    delete=("no policy-map type control-plane {policy}",),
    delete_warning="The switch refuses to delete one that is applied to the control plane.",
    help="A list of classes, each with a rate limit. Make the policy-map, add its classes "
    "below, then apply it to the control plane.",
)

POLICY_CLASS = Scope(
    key="copp_pclass",
    label="Class in a control-plane policy-map",
    ident=(
        name_field("policy", "Policy-map"),
        name_field("class", "Class-map", "A control-plane class-map made above, or class-default"),
    ),
    enter=("policy-map type control-plane {policy}", "class {class}"),
    create=True,
    create_label="Add a class to a control-plane policy-map",
    delete=("policy-map type control-plane {policy}", "no class {class}"),
    delete_warning="The class and its limit are removed from the policy-map.",
    help="Traffic is given to the first class (top down) that matches it; class-default "
    "catches the rest.",
    settings=(
        Setting(
            "police",
            "Limit the rate",
            "police cir {rate} {unit}[ bc {burst} {burst_unit}] conform transmit violate drop",
            (
                Field("rate", "Rate", "int", minimum=1, maximum=100000000, hint="A whole number"),
                Field("unit", "Unit", "choice", choices=RATE_UNITS),
                Field(
                    "burst",
                    "Burst",
                    "int",
                    minimum=1,
                    maximum=100000000,
                    optional=True,
                    hint="Leave empty for the switch's own",
                ),
                Field(
                    "burst_unit",
                    "Burst unit",
                    "choice",
                    choices=BURST_UNITS,
                    optional=True,
                ),
            ),
            help="Traffic over the rate is dropped before it reaches the CPU. To remove it, "
            "type the same rate and unit again.",
            warning="A rate that is too low drops routing protocol and management traffic.",
            group="Limit",
        ),
        Setting(
            "set_cos",
            "Set CoS",
            "set cos {cos}",
            (Field("cos", "CoS", "int", minimum=0, maximum=7, hint="0 to 7"),),
            help="The 802.1p priority the traffic gets when it is sent to the CPU.",
            group="Mark the traffic",
        ),
    ),
)

SCOPES = (CONTROL_PLANE, CONTROL_PLANE_DYNAMIC, CLASS_MAP, POLICY, POLICY_CLASS)


def is_built_in(name: str) -> bool:
    """True for a class-map or policy-map Cisco's control-plane profiles have."""
    return name.startswith(BUILT_IN_PREFIX)


# ---- reading what is set ------------------------------------------------------------------


def parse_places(config: str | None) -> list[Instance]:
    """The control-plane lines of ``show running-config``: the policy on the control plane,
    the control-plane class-maps and policy-maps that are not Cisco's own, and the classes
    of each policy-map (None: not read)."""
    if not config:
        return []
    sections: dict[str, list[tuple[int, str]]] = {}
    header = ""
    for raw in config.splitlines():
        if not raw.strip() or raw.startswith("!"):
            continue
        if not raw[:1].isspace():
            header = raw.strip()
            sections.setdefault(header, [])
        elif header:
            sections[header].append((len(raw) - len(raw.lstrip()), raw.strip()))
    found: list[Instance] = []
    for key, scope, scope_key in (
        ("control-plane", CONTROL_PLANE, "control_plane"),
        ("control-plane dynamic", CONTROL_PLANE_DYNAMIC, "control_plane_dynamic"),
    ):
        if key in sections:
            lines = [line for _indent, line in sections[key]]
            values = found_values(scope.settings, lines)
            facts = tuple(
                (setting.label, " ".join(values[setting.key].values()))
                for setting in scope.settings
                if setting.key in values
            )
            found.append(Instance(scope_key, {}, scope.label, facts, values))
    for header, body in sections.items():
        words = header.split()
        if words[:3] == ["class-map", "type", "control-plane"] and len(words) in (4, 5):
            mode = words[3] if len(words) == 5 else "match-any"
            name = words[-1]
            if is_built_in(name):
                continue
            lines = [line for _indent, line in body]
            found.append(
                Instance(
                    "copp_cmap",
                    {"cmap": name, "mode": mode},
                    f"Class-map {name}",
                    (("Matches", "; ".join(lines) or "nothing yet"), ("Match", mode)),
                    found_values(CLASS_MAP.settings, lines),
                )
            )
        elif words[:3] == ["policy-map", "type", "control-plane"] and len(words) == 4:
            name = words[3]
            if is_built_in(name):
                continue
            classes: list[tuple[str, list[str]]] = []
            for indent, line in body:
                if line.startswith("class ") and indent <= 2:
                    classes.append((line.split(None, 1)[1], []))
                elif classes:
                    classes[-1][1].append(line)
            found.append(
                Instance(
                    "copp_policy",
                    {"policy": name},
                    f"Policy-map {name}",
                    (("Classes", ", ".join(c for c, _lines in classes) or "none yet"),),
                )
            )
            for cls, lines in classes:
                found.append(
                    Instance(
                        "copp_pclass",
                        {"policy": name, "class": cls},
                        f"{name}: {cls}",
                        (("Does", "; ".join(lines) or "nothing set"),),
                        found_values(POLICY_CLASS.settings, lines),
                    )
                )
    return found


# Cisco's built-in profiles name their policy copp-system-p-policy-<profile>.
_PROFILE = re.compile(r"copp-system-p-policy-(strict|moderate|lenient|dense)")


def _matches(row: dict[str, Any]) -> str:
    """A class's match lines in a few words: "access-group copp-system-p-acl-bgp,
    exception glean, protocol arp"."""
    found: list[str] = []
    for match in table_rows(row, "TABLE_match", "ROW_match"):
        if group := text((match.get("access_grp") or {}).get("acc_grp_name")):
            found.append(f"access-group {group}")
        if exception := text((match.get("exception") or {}).get("opt_match_excpt")):
            found.append(f"exception {exception}")
        if proto := text((match.get("protocol") or {}).get("opt_match_protocol")):
            found.append(f"protocol {proto}")
    return ", ".join(found) or "-"


def _amount(value: Any, unit: Any) -> str:
    """A rate or size with its unit ("800 kbps", "32000 bytes"), or "-"."""
    amount = text(value)
    return f"{amount} {text(unit)}".strip() if amount else "-"


def parse_copp(bodies: list[dict[str, Any]], config: str | None = None) -> ProtocolView:
    """The control-plane policy from ``show policy-map interface control-plane``: a note
    naming it, and a table of its classes with their limits and counters, the counters of
    every module added up; with ``config`` (``show running-config`` as text) the places the
    page changes."""
    body = bodies[0] if bodies else {}
    places = tuple(parse_places(config))
    name = text((body or {}).get("pmap-name"))
    if not name:
        return ProtocolView(places, notes=("No CoPP policy is applied to the control plane.",))
    profile = _PROFILE.fullmatch(name)
    notes = (
        f"Policy on the control plane: {name}"
        + (f" (Cisco's {profile.group(1)} profile)." if profile else "."),
    )
    classes: list[tuple[str, ...]] = []
    for row in table_rows(body, "TABLE_cmap", "ROW_cmap"):
        cls = text(row.get("cmap-name-out")) or text(row.get("cmap-key"))
        if not cls:
            continue
        cos = text((row.get("cos") or {}).get("cos-val"))
        slots = table_rows(row, "TABLE_slot", "ROW_slot")
        passed = sum(int_or(s.get("conform-bytes")) for s in slots)
        dropped = sum(int_or(s.get("violate-bytes")) for s in slots)
        offered = sum(int_or(s.get("conform-avg-rate")) for s in slots)
        dropping = sum(int_or(s.get("violate-avg-rate")) for s in slots)
        classes.append(
            (
                cls,
                _matches(row),
                cos or "-",
                _amount(row.get("cir"), row.get("opt_kbps_mbps_gbps_pps_cir")),
                _amount(row.get("bc"), row.get("opt_kbytes_mbytes_gbytes_bc")),
                human_bytes(passed),
                human_bytes(dropped),
                human_rate(offered * 8),
                human_rate(dropping * 8),
            )
        )
    table = Table(
        "Classes",
        (
            "Class",
            "Matches",
            "CoS",
            "Rate limit",
            "Burst",
            "Passed",
            "Dropped",
            "Offered (5 min)",
            "Dropped (5 min)",
        ),
        tuple(classes),
        empty="The policy has no classes.",
        wrap_column=1,
        note="Passed and dropped count bytes since the counters were last cleared. Traffic "
        "over a class's rate limit is dropped before it reaches the switch's CPU.",
    )
    return ProtocolView(places, (table,), notes)


COPP = Protocol(
    key="copp",
    name="Control-plane policing",
    summary="The limits on traffic sent to the switch's own CPU, per class, with what each "
    "class passed and dropped (CoPP)",
    features=(),
    commands=(COMMAND,),
    parse=parse_copp,
    scopes=SCOPES,
    about="Make a class-map for the traffic, a policy-map with a rate limit per class, then "
    "apply the policy-map to the control plane. Cisco's own policy stays applied until you "
    "do; a limit that is too low cuts the switch off.",
)


@dataclass(frozen=True)
class CoppPage:
    """Everything the Control-plane policing page shows."""

    protocol: Protocol
    view: ProtocolView
    problem: str = ""
    missing: tuple[str, ...] = ()  # CoPP needs no feature; kept for the template


def load_copp_page(client: NxapiClient) -> CoppPage:
    """One request for the control-plane policy and its counters, one for the configuration
    text (the places the page changes)."""
    (body,) = client.show(COMMAND)
    try:
        config: str | None = client.show_text(RUNNING_COMMAND)
    except NxapiCommandError:
        config = None
    return CoppPage(COPP, parse_copp([body], config))


def build_copp_change(
    scope: str, setting: str, action: str, ident: dict[str, str], values: dict[str, str]
) -> ProtocolChange:
    """``build_change`` for the Control-plane policing page."""
    return build_change(COPP, scope, setting, action, ident, values)
