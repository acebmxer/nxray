"""The second pass of the audit behind #174: commands of features that could not be on together
with others, or open a sign-in service (VRRPv3, NBM, segment-routing traffic engineering, NX-SDK,
gRPC, MPLS). Every command is sent by a page (a setting's line, or the line that enters a place
a page makes), or is left out here with the reason.

The command words were read on the switch (cisco-25gb, NX-OS 9.3(16)) with each feature turned
on and off again; nothing else was tried there."""

from __future__ import annotations

import pytest

import tests.test_routing_features as routing
from app.itd import ITD  # noqa: F401  (imported so every page module is loaded before the walk)
from app.protocols import Scope
from tests.test_feature_coverage_174 import _split


def _scopes() -> list[Scope]:
    found: list[Scope] = []
    seen: set[int] = set()
    for module in routing.coverage._modules():
        for value in list(vars(module).values()):
            routing.coverage._walk(value, seen, found)
    return [x for x in found if isinstance(x, Scope)]


def _enter_lines() -> set[str]:
    """The lines that enter or delete a place, with the blanks cut off."""
    lines: set[str] = set()
    for scope in _scopes():
        for template in (*scope.enter, *(scope.delete or ())):
            words = [w for w in template.split() if not w.startswith(("{", "[", "no"))]
            lines.add(" ".join(words))
    return lines


ISSUE_COMMANDS = """
fhrp delay minimum; fhrp delay reload; vrrs pathway; include-any; include-all; exclude-any;
disjoint; candidate-paths; timers srgb cleanup; timers srgb retry; association-group; affinity;
pcep; type igp; switch-role border-leaf; controller ip; controller-credentials username;
logging level nbm; system modifications throttle; system modifications permit;
pce-address ipv4; source-address ipv4; default deny; explicit segment-list; unprotected;
dataplane mpls; on-demand color; segment-list name; pcc; encapsulation mpls source;
affinity-map; type link; type node; vrrs leader; vrrpv2; mac advert interval;
logging level vrrpv3; logging level mpls; logging level segment-routing; logging level nxsdk;
mpls ip propagate-ttl; mpls ip ttl-expiration; grpc use-vrf default; nxsdk remote port;
nxsdk profile
"""

LEFT_OUT_NBM_CONTROLLER = """
switch-role border-leaf; controller ip; controller-credentials username
"""

COMMANDS = _split(ISSUE_COMMANDS)
LEFT_OUT = {
    c: "read again on the switch (2026-12-14): the mode nbm-controller is listed, but no line "
    "enters it (`nbm controller` is a syntax error)"
    for c in _split(LEFT_OUT_NBM_CONTROLLER)
}


def _is_sent(command: str) -> bool:
    words = command.split()
    return any(line.split()[: len(words)] == words for line in routing.SENT)


def test_the_comment_lists_these_commands() -> None:
    assert len(COMMANDS) == len(set(COMMANDS)) == 45


@pytest.mark.parametrize("command", [c for c in COMMANDS if c not in LEFT_OUT])
def test_every_command_is_sent_by_a_page_or_left_out(command: str) -> None:
    assert _is_sent(command) or command in _enter_lines(), command


@pytest.mark.parametrize("command", sorted(LEFT_OUT))
def test_a_left_out_command_is_not_sent_by_any_page(command: str) -> None:
    assert command in COMMANDS
    assert not _is_sent(command), f"{command}: now sent, remove it from the left-out list"
