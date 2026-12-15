"""Issue #176: the show, clear and other exec commands of the features that are off on the switch,
and the debugging commands #170's second comment lists for them.

The switch lists these only while their feature is on. They were read on the switch (cisco-25gb,
NX-OS 9.3(16)) with each feature turned on one at a time and off again, and sit in the Commands
page's lists (``scripts/build_show_commands.py --feature-listing``). Nothing here was run on the
switch."""

from __future__ import annotations

import gzip
from pathlib import Path

import pytest

from app.show_commands import ACTIONS, SHOW, TROUBLESHOOT, step

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
HEADS = [
    line.strip()
    for line in (SCRIPTS / "feature_commands_heads.txt").read_text().splitlines()
    if line.strip()
]
DEBUG_HEADS = [
    line.strip()
    for line in (SCRIPTS / "feature_debug_heads.txt").read_text().splitlines()
    if line.strip()
]

# Commands of the issue the page does not offer, and why.
_NO_LICENSE = (
    "needs ``feature license smart`` on, which also writes a Call Home block that sends to "
    "Cisco's servers into the running configuration of the production switch; the read of its "
    "commands was not done"
)
_HELP_TEXT = (
    "the switch's list has no command that starts with these words: they only appear in the "
    "help text of another command"
)
LEFT_OUT = {
    "license smart conversion": _NO_LICENSE,
    "license smart deregister": _NO_LICENSE,
    "license smart mfg": _NO_LICENSE,
    "license smart register": _NO_LICENSE,
    "license smart renew": _NO_LICENSE,
    "show license all": _NO_LICENSE,
    "show license status": _NO_LICENSE,
    "show license tech": _NO_LICENSE,
    "ipv6 redistribute route": _HELP_TEXT,
    "peer-id": _HELP_TEXT,
    "policy statistics": _HELP_TEXT,
    "unicast policy statistics": _HELP_TEXT,
    # A configuration line the BGP page sends (#172): a neighbor's ``path-attribute discard`` and
    # ``treat-as-withdraw``.
    "path-attribute": "a configuration line; the BGP page sends it (#172)",
}
# Entries of #170's comment that are no command: pieces of the switch's own help text.
DEBUG_LEFT_OUT = {
    "all dampening }": "a piece of help text",
    "all dampening }}": "a piece of help text",
    "payload-end ]": "a piece of help text",
    "payload-end ]}": "a piece of help text",
}


def _reached(head: str, group: str) -> bool:
    found = step(tuple(head.split()), group)
    return found is not None and (found.complete or bool(found.literals) or bool(found.slots))


def test_the_issue_has_450_commands() -> None:
    assert len(HEADS) == 450 == len(set(HEADS))


@pytest.mark.parametrize("head", HEADS)
def test_every_command_of_the_issue_is_built_or_left_out_with_a_reason(head: str) -> None:
    group = SHOW if head.startswith("show ") else ACTIONS
    if head in LEFT_OUT:
        assert LEFT_OUT[head]
        # a head left out is not a form the page builds under its own words
        if head != "path-attribute":
            assert not _reached(head, group), head
        return
    assert _reached(head, group), head


@pytest.mark.parametrize("head", DEBUG_HEADS)
def test_every_debugging_command_of_the_second_comment_is_built_or_left_out(head: str) -> None:
    if head in DEBUG_LEFT_OUT:
        assert not _reached(head, TROUBLESHOOT), head
        return
    assert _reached(head, TROUBLESHOOT), head


def test_the_forms_of_the_features_are_in_the_lists() -> None:
    with gzip.open(SCRIPTS / "feature_exec_forms.txt.gz", "rt", encoding="utf-8") as handle:
        forms = [line.strip() for line in handle if line.strip()]
    assert len(forms) > 10000
    assert any(form.lower().startswith("clear bgp ipv4") for form in forms)
    assert any(form.startswith("show ospfv3 ") for form in forms)
    assert any(form.startswith("debug ip ospf ") for form in forms)


def test_a_clear_command_of_a_feature_is_an_action_and_a_show_command_is_a_show_command() -> None:
    assert _reached("clear hsrp counters", ACTIONS)
    assert not _reached("clear hsrp counters", SHOW)
    assert _reached("show hsrp summary", SHOW)
    assert not _reached("show hsrp summary", ACTIONS)
    assert _reached("debug hsrp engine", TROUBLESHOOT)
