"""Segment-routing traffic engineering on the Switch-wide settings page (#174, second pass).

The command words and value ranges were read on the switch (cisco-25gb, NX-OS 9.3(16)) with
the feature turned on and off again; none of the lines was typed on it. The lines are written
out here, not worked out from the code, so a changed template shows up as a failing row."""

from __future__ import annotations

import pytest

from app.system_settings import SYSTEM_SETTINGS, build_system_settings_change
from app.system_settings_srte import SRTE_SCOPES, srte_instances

SR = ["segment-routing", "traffic-engineering"]
PATH = {"kind": "policy", "owner": "to-dc2", "pref": "100"}
PATH_ENTER = [*SR, "policy to-dc2", "candidate-paths", "preference 100"]
RULE_IDENT = {**PATH, "rule": "include-any"}

# (scope, identity, setting, values typed, lines sent, line that removes it or None)
CASES = [
    (
        "srte_global",
        {},
        "srte_source",
        {"address": "192.0.2.1"},
        [*SR],
        "encapsulation mpls source ipv4 192.0.2.1",
    ),
    (
        "srte_policy",
        {"policy": "p"},
        "srte_policy_endpoint",
        {"color": "100", "endpoint": "192.0.2.9"},
        [*SR, "policy p"],
        "color 100 endpoint 192.0.2.9",
    ),
    (
        "srte_policy",
        {"policy": "p"},
        "srte_policy_endpoint",
        {"color": "7", "endpoint": "2001:db8::9"},
        [*SR, "policy p"],
        "color 7 endpoint 2001:db8::9",
    ),
    (
        "srte_segment_list",
        {"list": "core"},
        "srte_hop_label",
        {"index": "10", "label": "16001"},
        [*SR, "segment-list name core"],
        "index 10 mpls label 16001",
    ),
    (
        "srte_segment_list",
        {"list": "core"},
        "srte_hop_srv6",
        {"index": "20", "address": "2001:db8::1"},
        [*SR, "segment-list name core"],
        "index 20 segment-routing srv6 2001:db8::1",
    ),
    (
        "srte_affinity_map",
        {},
        "srte_affinity_color",
        {"color_name": "red", "bit": "3"},
        [*SR, "affinity-map"],
        "color red bit-position 3",
    ),
    (
        "srte_pcc",
        {},
        "srte_pce",
        {"address": "192.0.2.50", "precedence": "5"},
        [*SR, "pcc"],
        "pce-address ipv4 192.0.2.50 precedence 5",
    ),
    (
        "srte_pcc",
        {},
        "srte_pce",
        {"address": "192.0.2.50"},
        [*SR, "pcc"],
        "pce-address ipv4 192.0.2.50",
    ),
    (
        "srte_pcc",
        {},
        "srte_pcc_source",
        {"address": "192.0.2.1"},
        [*SR, "pcc"],
        "source-address ipv4 192.0.2.1",
    ),
    (
        "srte_path",
        PATH,
        "srte_explicit",
        {"list": "core"},
        PATH_ENTER,
        "explicit segment-list core",
    ),
    ("srte_path", PATH, "srte_dynamic", {}, PATH_ENTER, "dynamic"),
    ("srte_dynamic", PATH, "srte_pcep", {}, [*PATH_ENTER, "dynamic"], "pcep"),
    ("srte_metric", PATH, "srte_metric_igp", {}, [*PATH_ENTER, "dynamic", "metric"], "type igp"),
    (
        "srte_segments",
        PATH,
        "srte_protected",
        {},
        [*PATH_ENTER, "constraints", "segments"],
        "protected",
    ),
    (
        "srte_segments",
        PATH,
        "srte_unprotected",
        {},
        [*PATH_ENTER, "constraints", "segments"],
        "unprotected",
    ),
    (
        "srte_segments",
        PATH,
        "srte_dataplane",
        {},
        [*PATH_ENTER, "constraints", "segments"],
        "dataplane mpls",
    ),
    (
        "srte_disjoint",
        PATH,
        "srte_disjoint_id",
        {"id": "5"},
        [*PATH_ENTER, "constraints", "association-group", "disjoint"],
        "id 5",
    ),
    (
        "srte_disjoint",
        PATH,
        "srte_disjoint_type",
        {"how": "node"},
        [*PATH_ENTER, "constraints", "association-group", "disjoint"],
        "type node",
    ),
    (
        "srte_affinity",
        RULE_IDENT,
        "srte_affinity_name",
        {"color_name": "red"},
        [*PATH_ENTER, "constraints", "affinity", "include-any"],
        "color red",
    ),
    (
        "srte_interface",
        {"interface": "Ethernet1/5", "rule": "exclude-any"},
        "srte_interface_name",
        {"color_name": "red"},
        [*SR, "interface Ethernet1/5", "affinity", "exclude-any"],
        "color red",
    ),
]


def test_every_scope_is_on_the_page_and_every_setting_has_a_row() -> None:
    assert {s.key for s in SRTE_SCOPES} <= {s.key for s in SYSTEM_SETTINGS.scopes}
    assert {(s.key, x.key) for s in SRTE_SCOPES for x in s.settings} == {
        (scope, setting) for scope, _ident, setting, *_ in CASES
    }


@pytest.mark.parametrize(("scope", "ident", "setting", "values", "enter", "line"), CASES)
def test_a_line_is_sent_inside_its_place(scope, ident, setting, values, enter, line) -> None:
    lines = build_system_settings_change(scope, setting, "set", ident, values).lines
    assert list(lines) == [*enter, line]
    undo = build_system_settings_change(scope, setting, "remove", ident, values).lines
    assert undo[-1].startswith("no ")


def test_colors_policies_and_paths_are_made_and_deleted() -> None:
    def change(scope: str, action: str, ident: dict[str, str]) -> list[str]:
        return list(build_system_settings_change(scope, "", action, ident, {}).lines)

    assert change("srte_color", "create", {"color": "100"}) == [*SR, "on-demand color 100"]
    assert change("srte_color", "delete", {"color": "100"}) == [*SR, "no on-demand color 100"]
    assert change("srte_policy", "create", {"policy": "p"}) == [*SR, "policy p"]
    assert change("srte_policy", "delete", {"policy": "p"}) == [*SR, "no policy p"]
    assert change("srte_segment_list", "create", {"list": "core"}) == [
        *SR,
        "segment-list name core",
    ]
    assert change("srte_path", "create", PATH) == PATH_ENTER
    assert change("srte_path", "delete", {**PATH, "kind": "on-demand color", "owner": "100"}) == [
        *SR,
        "on-demand color 100",
        "candidate-paths",
        "no preference 100",
    ]


def test_the_ranges_are_checked() -> None:
    for scope, ident, setting, bad in (
        ("srte_segment_list", {"list": "c"}, "srte_hop_label", {"index": "1", "label": "15"}),
        ("srte_segment_list", {"list": "c"}, "srte_hop_label", {"index": "0", "label": "16"}),
        ("srte_path", PATH, "srte_explicit", {"list": "bad list"}),
        (
            "srte_policy",
            {"policy": "p"},
            "srte_policy_endpoint",
            {"color": "0", "endpoint": "1.1.1.1"},
        ),
    ):
        with pytest.raises(ValueError):
            build_system_settings_change(scope, setting, "set", ident, bad)
    with pytest.raises(ValueError):
        build_system_settings_change(
            "srte_path", "srte_explicit", "set", {**PATH, "pref": "0"}, {"list": "a"}
        )
    with pytest.raises(ValueError):
        build_system_settings_change(
            "srte_path", "srte_explicit", "set", {**PATH, "kind": "other"}, {"list": "a"}
        )


CONFIG = """\
segment-routing
  traffic-engineering
    encapsulation mpls source ipv4 192.0.2.1
    on-demand color 100
      candidate-paths
        preference 10
          dynamic
            metric
              type igp
    policy to-dc2
      color 7 endpoint 192.0.2.9
      candidate-paths
        preference 100
          explicit segment-list core
          constraints
            segments
              protected
            association-group
              disjoint
                type node
            affinity
              include-any
                color red
    segment-list name core
      index 10 mpls label 16001
    pcc
      source-address ipv4 192.0.2.1
    interface Ethernet1/5
      affinity
        exclude-any
          color red
"""


def test_the_places_are_read_from_the_configuration() -> None:
    found = {(p.scope, tuple(sorted(p.ident.items()))): p for p in srte_instances(CONFIG)}
    scopes = {scope for scope, _ in found}
    assert scopes == {
        "srte_global",
        "srte_color",
        "srte_policy",
        "srte_segment_list",
        "srte_pcc",
        "srte_path",
        "srte_dynamic",
        "srte_metric",
        "srte_segments",
        "srte_disjoint",
        "srte_affinity",
        "srte_interface",
    }
    policy = next(p for p in srte_instances(CONFIG) if p.scope == "srte_policy")
    assert policy.ident == {"policy": "to-dc2"}
    assert policy.values["srte_policy_endpoint"] == {"color": "7", "endpoint": "192.0.2.9"}
    paths = [p for p in srte_instances(CONFIG) if p.scope == "srte_path"]
    assert [p.ident["pref"] for p in paths] == ["10", "100"]
    assert paths[1].values["srte_explicit"] == {"list": "core"}
    affinity = next(p for p in srte_instances(CONFIG) if p.scope == "srte_affinity")
    assert affinity.ident["rule"] == "include-any"
    assert affinity.values["srte_affinity_name"] == {"color_name": "red"}
    interface = next(p for p in srte_instances(CONFIG) if p.scope == "srte_interface")
    assert interface.ident == {"interface": "Ethernet1/5", "rule": "exclude-any"}


def test_nothing_is_listed_without_the_configuration_or_the_block() -> None:
    assert srte_instances(None) == ()
    assert srte_instances("interface Ethernet1/1\n  description x\n") == ()
