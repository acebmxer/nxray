"""Segment-routing traffic engineering on the Switch-wide settings page (#174, second pass):
colors, policies, segment lists, candidate paths with their dynamic, metric, constraint,
disjoint-path and affinity lines, the PCE client, the affinity map and the interface affinities.

The lines and their value ranges come from the switch's own ``show cli list recurse`` read on
cisco-25gb (N9K-C92160YC-X, NX-OS 9.3(16), 2026-12-14) with ``feature mpls segment-routing
traffic-engineering`` turned on and off again: the modes ``config-sr`` (entered with
``segment-routing``), ``te`` (``traffic-engineering``), ``color``, ``pol``, ``cndpaths``,
``pref``, ``dyn``, ``metric``, ``constraint``, ``sgmnt``, ``assoc``, ``type-disj``, ``aff``,
``inclall``, ``inclany``, ``exclany``, ``exp_seg_list``, ``pcc``, ``affmap`` and ``if``. Each is
entered by the line that names it (``on-demand color <n>``, ``policy <name>``, ``candidate-paths``,
``preference <n>``, ``dynamic``, ``constraints``, ``segments``, ``association-group``,
``disjoint``, ``affinity``, ``include-any`` and so on). None of the lines was typed on the
switch: the feature is off on it, and it is in production. Each goes through the usual confirm
page, and a line the switch refuses is shown with the switch's own reason.
"""

from __future__ import annotations

from collections.abc import Iterable

from app.protocols import Field, Instance, Scope, Setting, found_values
from app.protocols import choice_field as _pick
from app.protocols import number_field as _num
from app.vxlan import parse_vxlan_config

TE = "Segment-routing traffic engineering"
SR = ("segment-routing", "traffic-engineering")
_NEEDS = "Needs the mpls segment-routing traffic-engineering feature."

_COLOR = _num("color", "Color", 1, 4294967295)
_NAME = Field("name", "Name", "name")

# The two places a candidate path hangs on: an on-demand color or a policy.
_KIND = _pick("kind", "Of", ("on-demand color", "policy"), "An on-demand color or a policy")
_OWNER = Field("owner", "Color or policy", "name", hint="The color number or the policy name")
_PREF = _num("pref", "Preference", 1, 65535)
_PATH_IDENT = (_KIND, _OWNER, _PREF)
_PATH_ENTER = (*SR, "{kind} {owner}", "candidate-paths", "preference {pref}")
_RULES = ("include-any", "include-all", "exclude-any")


def _flag(key: str, label: str, line: str, group: str, help: str = "") -> Setting:
    return Setting(key, label, line, group=group, help=help)


_GLOBAL = Scope(
    key="srte_global",
    label="Traffic engineering",
    ident=(),
    enter=SR,
    help="Settings of segment-routing traffic engineering as a whole. " + _NEEDS,
    settings=(
        Setting(
            "srte_source",
            "MPLS encapsulation source address",
            "encapsulation mpls source ipv4 {address}",
            (Field("address", "Address", "ipv4", placeholder="192.0.2.1"),),
            no_line="no encapsulation mpls source ipv4 {address}",
            group=TE,
            help="The address labelled traffic of a policy is sent from. Remove needs the "
            "same address.",
        ),
    ),
)

_ON_DEMAND = Scope(
    key="srte_color",
    label="On-demand color",
    ident=(_COLOR,),
    enter=(*SR, "on-demand color {color}"),
    create=True,
    create_label="Make an on-demand color",
    delete=(*SR, "no on-demand color {color}"),
    delete_warning="Its candidate paths go with it.",
    help="Traffic that BGP marks with this color gets a path made on demand. Give the color "
    "candidate paths below. " + _NEEDS,
)

_POLICY = Scope(
    key="srte_policy",
    label="Policy",
    ident=(Field("policy", "Policy", "name", placeholder="to-dc2"),),
    enter=(*SR, "policy {policy}"),
    create=True,
    create_label="Make a policy",
    delete=(*SR, "no policy {policy}"),
    delete_warning="Traffic that used the policy goes by the routing table again.",
    help="A path through the network for traffic of one color to one end point. " + _NEEDS,
    settings=(
        Setting(
            "srte_policy_endpoint",
            "Color and end point",
            "color {color} endpoint {endpoint}",
            (_COLOR, Field("endpoint", "End point", "ip", placeholder="192.0.2.9")),
            no_line="no color {color} endpoint {endpoint}",
            group=TE,
            help="Which traffic the policy carries. Remove needs the same color and end point.",
        ),
    ),
)

_SEGMENT_LIST = Scope(
    key="srte_segment_list",
    label="Segment list",
    ident=(Field("list", "Segment list", "name", placeholder="via-core"),),
    enter=(*SR, "segment-list name {list}"),
    create=True,
    create_label="Make a segment list",
    delete=(*SR, "no segment-list name {list}"),
    delete_warning="A candidate path that uses the list loses its hops.",
    help="The hops of an explicit path, in order. " + _NEEDS,
    settings=(
        Setting(
            "srte_hop_label",
            "A hop by MPLS label",
            "index {index} mpls label {label}",
            (_num("index", "Position", 1, 65535), _num("label", "Label", 16, 471804)),
            no_line="no index {index}",
            group=TE,
            help="Remove needs only the position.",
        ),
        Setting(
            "srte_hop_srv6",
            "A hop by SRv6 address",
            "index {index} segment-routing srv6 {address}",
            (_num("index", "Position", 1, 65535), Field("address", "Address", "ipv6")),
            no_line="no index {index}",
            group=TE,
            help="Remove needs only the position.",
        ),
    ),
)

_AFFINITY_MAP = Scope(
    key="srte_affinity_map",
    label="Affinity map",
    ident=(),
    enter=(*SR, "affinity-map"),
    help="Names for the link affinity bits. " + _NEEDS,
    settings=(
        Setting(
            "srte_affinity_color",
            "Name a bit",
            "color {color_name} bit-position {bit}",
            (Field("color_name", "Name", "name"), _num("bit", "Bit", 0, 4294967295)),
            no_line="no color {color_name} bit-position {bit}",
            group=TE,
            help="Remove needs the same name and bit.",
        ),
    ),
)

_PCC = Scope(
    key="srte_pcc",
    label="Path computation client (PCC)",
    ident=(),
    enter=(*SR, "pcc"),
    help="The switch asks a path computation element (PCE) for paths. " + _NEEDS,
    settings=(
        Setting(
            "srte_pce",
            "PCE address",
            "pce-address ipv4 {address}[ precedence {precedence}]",
            (
                Field("address", "Address", "ipv4"),
                _num("precedence", "Precedence", 0, 255, optional=True),
            ),
            no_line="no pce-address ipv4 {address}",
            group=TE,
            help="Remove needs only the address.",
        ),
        Setting(
            "srte_pcc_source",
            "Source address",
            "source-address ipv4 {address}",
            (Field("address", "Address", "ipv4"),),
            no_line="no source-address ipv4",
            group=TE,
        ),
    ),
)

_PATH = Scope(
    key="srte_path",
    label="Candidate path",
    ident=_PATH_IDENT,
    enter=_PATH_ENTER,
    create=True,
    create_label="Make a candidate path",
    delete=(*SR, "{kind} {owner}", "candidate-paths", "no preference {pref}"),
    delete_warning="Traffic of the color or policy falls back to its next preference.",
    help="One way to reach the end point; the highest preference that works is used. " + _NEEDS,
    settings=(
        Setting(
            "srte_explicit",
            "Explicit segment list",
            "explicit segment-list {list}",
            (Field("list", "Segment list", "name"),),
            no_line="no explicit segment-list {list}",
            group=TE,
            help="Use the hops of a segment list. Remove needs the same list.",
        ),
        _flag(
            "srte_dynamic",
            "Dynamic path",
            "dynamic",
            TE,
            "Let the switch (or a PCE) work the path out. Set its details below.",
        ),
    ),
)

_DYNAMIC = Scope(
    key="srte_dynamic",
    label="Dynamic path",
    ident=_PATH_IDENT,
    enter=(*_PATH_ENTER, "dynamic"),
    help="How a dynamic path is worked out. " + _NEEDS,
    settings=(
        _flag(
            "srte_pcep",
            "Ask a PCE",
            "pcep",
            TE,
            "Let a path computation element work the path out.",
        ),
    ),
)

_METRIC = Scope(
    key="srte_metric",
    label="Dynamic path metric",
    ident=_PATH_IDENT,
    enter=(*_PATH_ENTER, "dynamic", "metric"),
    help="What a dynamic path minimises. " + _NEEDS,
    settings=(_flag("srte_metric_igp", "IGP metric", "type igp", TE),),
)

_SEGMENTS = Scope(
    key="srte_segments",
    label="Path constraints: segments",
    ident=_PATH_IDENT,
    enter=(*_PATH_ENTER, "constraints", "segments"),
    help="What kind of segments a path may use. " + _NEEDS,
    settings=(
        _flag("srte_protected", "Protected segments only", "protected", TE),
        _flag("srte_unprotected", "Unprotected segments only", "unprotected", TE),
        _flag("srte_dataplane", "MPLS data plane", "dataplane mpls", TE),
    ),
)

_DISJOINT = Scope(
    key="srte_disjoint",
    label="Path constraints: disjoint paths",
    ident=_PATH_IDENT,
    enter=(*_PATH_ENTER, "constraints", "association-group", "disjoint"),
    help="Keep this path apart from the other paths of the same association. " + _NEEDS,
    settings=(
        Setting(
            "srte_disjoint_id",
            "Association ID",
            "id {id}",
            (_num("id", "ID", 0, 4294967295),),
            no_line="no id",
            group=TE,
        ),
        Setting(
            "srte_disjoint_type",
            "Disjoint by",
            "type {how}",
            (_pick("how", "By", ("link", "node")),),
            no_line="no type",
            group=TE,
        ),
    ),
)

_AFFINITY_RULE = Scope(
    key="srte_affinity",
    label="Path constraints: link affinity",
    ident=(*_PATH_IDENT, _pick("rule", "Rule", _RULES)),
    enter=(*_PATH_ENTER, "constraints", "affinity", "{rule}"),
    help="Which links a path may use, by the affinity names of its links. " + _NEEDS,
    settings=(
        Setting(
            "srte_affinity_name",
            "Affinity name",
            "color {color_name}",
            (Field("color_name", "Name", "name", hint="A name given in the affinity map"),),
            no_line="no color {color_name}",
            group=TE,
            help="Remove needs the same name.",
        ),
    ),
)

_INTERFACE_AFFINITY = Scope(
    key="srte_interface",
    label="Interface affinity",
    ident=(Field("interface", "Interface", "ifname"), _pick("rule", "Rule", _RULES)),
    enter=(*SR, "interface {interface}", "affinity", "{rule}"),
    help="The affinity names a link carries, so paths can include or avoid it. " + _NEEDS,
    settings=(
        Setting(
            "srte_interface_name",
            "Affinity name",
            "color {color_name}",
            (Field("color_name", "Name", "name", hint="A name given in the affinity map"),),
            no_line="no color {color_name}",
            group=TE,
            help="Remove needs the same name.",
        ),
    ),
)

SRTE_SCOPES: tuple[Scope, ...] = (
    _GLOBAL,
    _ON_DEMAND,
    _POLICY,
    _SEGMENT_LIST,
    _AFFINITY_MAP,
    _PCC,
    _PATH,
    _DYNAMIC,
    _METRIC,
    _SEGMENTS,
    _DISJOINT,
    _AFFINITY_RULE,
    _INTERFACE_AFFINITY,
)

# ---- reading the places back ----------------------------------------------------------------


def _instance(scope: Scope, ident: dict[str, str], title: str, kids: Iterable[str]) -> Instance:
    return Instance(scope.key, ident, title, (), found_values(scope.settings, kids))


def srte_instances(config: str | None) -> tuple[Instance, ...]:
    """The places of this module that ``config`` (``show running-config`` text; None: not read)
    has: the colors, policies, segment lists, candidate paths and what is set inside them."""
    tree = parse_vxlan_config(config or "")
    if "segment-routing" not in tree.children():
        return ()
    base = ("segment-routing", "traffic-engineering")
    found: list[Instance] = []
    top = tree.children(*base)
    if (place := _instance(_GLOBAL, {}, _GLOBAL.label, top)).values:
        found.append(place)
    for line in top:
        words = line.split()
        inner = tree.children(*base, line)
        if words[:2] == ["on-demand", "color"] and len(words) == 3:
            found.append(_instance(_ON_DEMAND, {"color": words[2]}, f"Color {words[2]}", ()))
            found.extend(_paths(tree, base, line, "on-demand color", words[2]))
        elif words[:1] == ["policy"] and len(words) == 2:
            found.append(_instance(_POLICY, {"policy": words[1]}, f"Policy {words[1]}", inner))
            found.extend(_paths(tree, base, line, "policy", words[1]))
        elif words[:2] == ["segment-list", "name"] and len(words) == 3:
            found.append(
                _instance(_SEGMENT_LIST, {"list": words[2]}, f"Segment list {words[2]}", inner)
            )
        elif line == "affinity-map":
            found.append(_instance(_AFFINITY_MAP, {}, _AFFINITY_MAP.label, inner))
        elif line == "pcc":
            found.append(_instance(_PCC, {}, _PCC.label, inner))
        elif words[:1] == ["interface"] and len(words) == 2:
            for rule_line in tree.children(*base, line, "affinity"):
                if rule_line in _RULES:
                    kids = tree.children(*base, line, "affinity", rule_line)
                    found.append(
                        _instance(
                            _INTERFACE_AFFINITY,
                            {"interface": words[1], "rule": rule_line},
                            f"{words[1]} {rule_line}",
                            kids,
                        )
                    )
    return tuple(found)


def _paths(tree, base: tuple[str, ...], owner_line: str, kind: str, owner: str) -> list[Instance]:  # type: ignore[no-untyped-def]
    """The candidate paths of an on-demand color or a policy, and the blocks inside them."""
    found: list[Instance] = []
    where = (*base, owner_line, "candidate-paths")
    for pref_line in tree.children(*where):
        words = pref_line.split()
        if words[:1] != ["preference"] or len(words) != 2:
            continue
        ident = {"kind": kind, "owner": owner, "pref": words[1]}
        path = (*where, pref_line)
        kids = tree.children(*path)
        title = f"{kind} {owner}, preference {words[1]}"
        found.append(_instance(_PATH, ident, title, kids))
        if "dynamic" in kids:
            dynamic = tree.children(*path, "dynamic")
            found.append(_instance(_DYNAMIC, ident, title, dynamic))
            if "metric" in dynamic:
                found.append(
                    _instance(_METRIC, ident, title, tree.children(*path, "dynamic", "metric"))
                )
        if "constraints" in kids:
            constraints = (*path, "constraints")
            if "segments" in tree.children(*constraints):
                found.append(
                    _instance(_SEGMENTS, ident, title, tree.children(*constraints, "segments"))
                )
            group = (*constraints, "association-group")
            if "disjoint" in tree.children(*group):
                found.append(_instance(_DISJOINT, ident, title, tree.children(*group, "disjoint")))
            for rule in tree.children(*constraints, "affinity"):
                if rule in _RULES:
                    found.append(
                        _instance(
                            _AFFINITY_RULE,
                            {**ident, "rule": rule},
                            f"{title}, {rule}",
                            tree.children(*constraints, "affinity", rule),
                        )
                    )
    return found
