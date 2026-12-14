"""The Commands page's actions (#169): the commands that clear, copy, install, restart and
so on, built a word at a time from the switch's own list and sent with the stored admin
login after a question that shows the lines."""

from __future__ import annotations

import gzip
import importlib.util
import re
import sqlite3
from pathlib import Path
from types import ModuleType

import pytest
from fastapi.testclient import TestClient

from app import action_commands
from app.config import Settings
from app.nxapi import NxapiClient, SwitchTarget
from app.show_commands import (
    ACTIONS,
    ACTIONS_FILE,
    SHOW,
    Keywords,
    Slot,
    catalog,
    find_commands,
    parse_line,
    parse_token,
    step,
)
from app.switch_connection import ROLE_STORED
from tests.fake_switch import ADMIN_PASSWORD, FakeSwitch
from tests.stage_d_helpers import csrf, enable, set_up, sign_in_as, text

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
HEADS = (SCRIPTS / "action_commands_heads.txt").read_text().splitlines()

# The heads of issue #169 the page has no form for, and why (also written in the CHANGELOG).
# Six are only named inside the help text of debug lines (they are no command of their own);
# six end in a command line or a password, which NXray never sends as typed text.
NOT_BUILT = {
    "ip mpacket": "help text of a debug line",
    "ipv6 adjacency": "help text of a debug line",
    "ipv6 mpacket": "help text of a debug line",
    "ipv6 multicast route": "help text of a debug line",
    "ipv6 packet": "help text of a debug line",
    "security group-tag": "help text of a debug line",
    "guestshell run": "ends in a command line",
    "send session": "ends in a command line",
    "watch differences": "ends in a command line",
    "watch differences interval": "ends in a command line",
    "watch interval": "ends in a command line",
    "terminal password": "takes a password",
}


def _builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "build_show_commands", SCRIPTS / "build_show_commands.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---- the list ---------------------------------------------------------------------------------


def test_every_command_of_the_issue_is_built_or_left_out_with_a_reason() -> None:
    assert len(HEADS) == 380 == len(set(HEADS))
    missing = []
    for head in HEADS:
        reached = step(tuple(head.split()), ACTIONS)
        # The words of the issue's command lead somewhere: they are a command, or more words
        # follow them.
        if reached is None or not (reached.complete or reached.literals or reached.slots):
            missing.append(head)
    assert sorted(missing) == sorted(NOT_BUILT)
    assert len(HEADS) - len(missing) == 368


def test_the_actions_are_the_switchs_forms_and_no_show_command() -> None:
    forms = catalog(ACTIONS)
    assert 2700 < len(forms) < 3000
    assert all(form[0] != Keywords(("show",)) for form in forms)
    assert not any(isinstance(form[0], Slot) for form in forms)


def test_the_list_holds_only_plain_keywords_and_known_values() -> None:
    plain = re.compile(r"[A-Za-z0-9_.+/:-]+|\*")
    odd = set()
    for form in catalog(ACTIONS):
        for token in form:
            if isinstance(token, Keywords):
                odd.update(word for word in token.words if not plain.fullmatch(word))
    assert not odd


def test_a_value_of_the_list_is_one_the_builder_knows() -> None:
    """A word in angle brackets is a value or a choice (``<a|b>``); a lone ``<word>`` that no
    slot names would be read as a keyword, so a new kind of value slipping into a refreshed
    list shows here."""
    with gzip.open(ACTIONS_FILE, "rt", encoding="utf-8") as handle:
        words = {word for line in handle for word in line.split() if word.startswith("<")}
    lone = {word for word in words if "|" not in word and not isinstance(parse_token(word), Slot)}
    assert lone == {"<glean>", "<local-groups>"}


def test_forms_that_end_in_a_command_line_or_a_password_are_not_in_the_list() -> None:
    texts = [
        form
        for form in catalog(ACTIONS)
        if any(isinstance(token, Slot) and token.kind == "text" for token in form)
    ]
    openings = {" ".join(token.words[0] for token in form[:2]) for form in texts}
    assert openings == {"checkpoint description", "cli var"}
    for left in ("guestshell run", "guestshell x", "send session", "watch", "terminal password"):
        assert step(tuple(left.split()) + ("x",), ACTIONS) is None
    assert step(("terminal", "alias"), ACTIONS).complete  # type: ignore[union-attr]
    assert step(("terminal", "alias", "name"), ACTIONS).complete  # type: ignore[union-attr]
    assert step(("terminal", "alias", "name", "show"), ACTIONS) is None


def test_the_builder_script_keeps_a_head_in_any_case_and_skips_help_text() -> None:
    builder = _builder()
    commands = [
        "clear ip route *",
        "clear ip route vrf xxx *",
        "    ip mpacket [ snoop ]",
        "trap cErrDisableInterfaceEventRev1 <int>",
        "watch interval <int> <remainder>",
        "terminal alias persist (no abbrev) <str> <remainder>",
        "terminal alias persist (no abbrev) <str>",
        "terminal password <userdef>",
        "show ntp peers",
    ]
    heads = ["clear ip route", "ip mpacket", "trap cerrdisableinterfaceeventrev1", "watch interval"]
    heads += ["terminal alias persist", "terminal password"]
    kept, unopened = builder.action_lines(commands, heads)
    assert kept == [
        "clear ip route *",
        "clear ip route vrf <str> *",
        "terminal alias persist <str>",
        "trap cErrDisableInterfaceEventRev1 <int>",
    ]
    assert unopened == ["ip mpacket", "watch interval", "terminal password"]


def test_the_builder_script_writes_the_same_bytes_every_time(tmp_path: Path) -> None:
    builder = _builder()
    first, second = tmp_path / "a.gz", tmp_path / "b.gz"
    builder.write_catalog(["a b", "c"], first)
    builder.write_catalog(["a b", "c"], second)
    assert first.read_bytes() == second.read_bytes()
    assert gzip.decompress(first.read_bytes()) == b"a b\nc\n"


# ---- one word of the list ---------------------------------------------------------------------


def test_the_new_values_are_known() -> None:
    assert parse_token("<host/ip>") == Slot("host")
    assert parse_token("<remainder>") == Slot("text")


@pytest.mark.parametrize(
    ("slot", "good", "bad"),
    [
        (
            Slot("host"),
            ["10.0.0.1", "switch-1.example.net", "2001:db8::1"],
            ["a b", "a;b", "-x", "", "x|y"],
        ),
        (Slot("text"), ["before", "upgrade_1", "a.b-c"], ["a b", "a;b", "a|b", ""]),
        (
            Slot("uri"),
            ["bootflash:file.txt", "scp://user@host/path", "tftp://10.0.0.1/file"],
            ["scp://user:secret@host/path", "ftp://u:p@10.0.0.1/f", "a b"],
        ),
    ],
)
def test_a_value_is_accepted_only_when_it_fits_its_slot(
    slot: Slot, good: list[str], bad: list[str]
) -> None:
    assert all(slot.accepts(word) for word in good)
    assert not any(slot.accepts(word) for word in bad)


def test_every_slot_of_the_actions_explains_itself_in_words() -> None:
    kinds = {t.kind: t for form in catalog(ACTIONS) for t in form if isinstance(t, Slot)}
    assert {"int", "str", "uri", "host", "text", "if", "ip", "ipv6"} <= set(kinds)
    for slot in kinds.values():
        assert slot.hint and not slot.hint.startswith("<")


# ---- walking the list -------------------------------------------------------------------------


def test_the_builder_starts_empty_and_offers_the_first_words() -> None:
    reached = step((), ACTIONS)
    assert reached is not None and not reached.complete and not reached.slots
    assert {"clear", "copy", "install", "reload", "write", "factory-reset"} <= set(reached.literals)
    assert "show" not in reached.literals


def test_an_action_is_whole_when_the_words_make_a_listed_form() -> None:
    reached = step(("clear", "ip", "route", "*"), ACTIONS)
    assert reached is not None and reached.complete
    assert step(("clear", "ip", "route"), ACTIONS).complete is False  # type: ignore[union-attr]
    assert step(("reload",), ACTIONS).complete  # type: ignore[union-attr]
    assert step(("RELOAD", "Cancel"), ACTIONS).words == ("reload", "cancel")  # type: ignore[union-attr]


def test_a_text_value_takes_every_word_after_it_and_each_word_is_checked() -> None:
    first = step(("checkpoint", "description"), ACTIONS)
    assert first is not None and not first.complete and first.slots == (Slot("text"),)
    one = step(("checkpoint", "description", "before"), ACTIONS)
    assert one is not None and one.complete and one.slots == (Slot("text"),)
    many = step(("checkpoint", "description", "before", "the", "upgrade", "2026-12-14"), ACTIONS)
    assert many is not None and many.complete
    assert step(("checkpoint", "description", "before", "the;reload"), ACTIONS) is None


def test_a_show_line_and_an_action_line_stay_in_their_own_groups() -> None:
    assert step(("show", "ntp", "peers"), ACTIONS) is None
    assert step(("reload",), SHOW) is None
    assert step(("clear", "counters"), SHOW) is None


def test_an_action_line_may_start_empty_but_holds_plain_text() -> None:
    assert parse_line("", ACTIONS) == ()
    assert parse_line("  clear   ip route * ", ACTIONS) == ("clear", "ip", "route", "*")
    for bad in ["reload\nshow version", "clear \x00", "clear " + "a " * 41]:
        with pytest.raises(ValueError):
            parse_line(bad, ACTIONS)
    with pytest.raises(ValueError):
        parse_line("reload", SHOW)  # the show group still starts with "show"


def test_a_search_finds_the_openings_of_the_actions() -> None:
    found, more = find_commands("clear ip route", group=ACTIONS)
    assert "clear ip route" in found
    assert not any(head.startswith("show") for head in find_commands("ntp", group=ACTIONS)[0])
    assert any(
        head.startswith("install all") for head in find_commands("install all", group=ACTIONS)[0]
    )


def test_every_opening_found_is_a_command_the_builder_reaches() -> None:
    from app import show_commands

    for head in show_commands._heads(ACTIONS):
        assert step(tuple(head.split()), ACTIONS) is not None, head


# ---- what an action does ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "restarts"),
    [
        ("reload", True),
        ("reload in 5", True),
        ("reload module 1", True),
        ("reload cancel", False),
        ("factory-reset", True),
        ("install all network-os bootflash:nxos.bin", True),
        ("system switchover", True),
        ("copy licenses bootflash:keys", False),
        ("clear ip route *", False),
        ("write erase", False),
    ],
)
def test_the_actions_that_restart_the_switch_are_marked(line: str, restarts: bool) -> None:
    words = tuple(line.split())
    reached = step(words, ACTIONS)
    assert reached is not None and reached.complete, line
    assert action_commands.restarts(words) is restarts


def test_the_warnings_say_what_the_action_does() -> None:
    assert action_commands.RESTARTS in action_commands.warnings(("reload",))
    assert action_commands.warnings(("factory-reset",)) == (action_commands.ERASES_EVERYTHING,)
    assert action_commands.ERASES_CONFIGURATION in action_commands.warnings(("write", "erase"))
    assert action_commands.ERASES_FILES in action_commands.warnings(("rmdir", "bootflash:old"))
    assert action_commands.CLEARS in action_commands.warnings(("clear", "ip", "route", "*"))
    assert action_commands.SESSION_ONLY in action_commands.warnings(("terminal", "width", "80"))
    assert action_commands.warnings(("pwd",)) == ()


def test_an_action_that_changes_the_running_configuration_is_marked() -> None:
    changes = action_commands.changes_configuration
    assert changes(("rollback", "running-config", "checkpoint", "x"))
    assert changes(("configure", "replace", "bootflash:a"))
    assert not changes(("configure", "replace", "abort"))
    assert changes(("copy", "startup-config", "running-config"))
    assert not changes(("copy", "running-config", "startup-config"))
    assert not changes(("clear", "counters"))


def test_the_lines_sent_and_the_wait_are_known_before_the_run() -> None:
    assert action_commands.confirm_lines(("clear", "ip", "arp")) == (
        "terminal dont-ask",
        "clear ip arp",
    )
    assert action_commands.timeout(("copy", "a", "b")) == action_commands.LONG_TIMEOUT
    assert action_commands.timeout(("clear", "ip", "arp")) == action_commands.ACTION_TIMEOUT


# ---- the client -------------------------------------------------------------------------------


def _client(switch: FakeSwitch) -> NxapiClient:
    target = SwitchTarget("192.0.2.10", 443, "admin", ADMIN_PASSWORD, 30.0)
    return NxapiClient(target, transport=switch.transport())


def test_the_client_sends_the_two_lines_as_one_request_and_gives_the_text() -> None:
    switch = FakeSwitch()
    switch.texts["clear ip arp"] = "ARP table cleared\n"
    with _client(switch) as client:
        assert client.run_action(("clear", "ip", "arp"), 30.0) == "ARP table cleared\n"
    assert switch.requests == [["terminal dont-ask", "clear ip arp"]]
    assert switch.actions_ran == ["clear ip arp"]


@pytest.mark.parametrize(
    "words",
    [
        ("show", "version"),
        ("clear", "ip", "arp", "x"),
        ("clear", "ip"),  # not a whole command
        ("clea", "ip", "arp"),  # words are never shortened
        ("clear", "ip", "arp;reload"),
        (),
    ],
)
def test_the_client_refuses_a_line_the_list_does_not_hold(words: tuple[str, ...]) -> None:
    switch = FakeSwitch()
    with _client(switch) as client, pytest.raises(ValueError):
        client.run_action(words, 30.0)
    assert switch.requests == []


# ---- the page ---------------------------------------------------------------------------------


@pytest.fixture
def switch(logged_in: TestClient) -> FakeSwitch:
    return set_up(logged_in)


@pytest.fixture
def stored(logged_in: TestClient, settings: Settings, switch: FakeSwitch) -> FakeSwitch:
    return enable(logged_in, settings, switch, ROLE_STORED)


def _act(client: TestClient, line: str, **more: str) -> object:
    return client.post(
        "/commands/act", data={"csrf": csrf(client, "/account"), "line": line, **more}
    )


def _activity(settings: Settings) -> list[tuple[str, str]]:
    conn = sqlite3.connect(settings.db_path)
    rows = conn.execute("SELECT area, what FROM activity").fetchall()
    conn.close()
    return rows


def test_the_page_offers_the_two_groups(logged_in: TestClient, switch: FakeSwitch) -> None:
    page = logged_in.get("/commands")
    assert 'href="/commands?line=show"' in page.text
    assert 'href="/commands?line=&amp;group=actions"' in page.text or (
        'href="/commands?line=&group=actions"' in page.text
    )
    assert "Every show command" in text(page.text)


def test_the_actions_start_with_the_first_words(logged_in: TestClient, switch: FakeSwitch) -> None:
    page = logged_in.get("/commands", params={"line": "", "group": "actions"})
    assert page.status_code == 200
    assert "Every action the switch lists" in text(page.text)
    assert "Pick the first word" in text(page.text)
    assert 'href="/commands?line=clear&amp;group=actions"' in page.text or (
        'href="/commands?line=clear&group=actions"' in page.text
    )
    assert "Narrow the" in page.text
    assert 'name="group" value="actions"' in page.text
    assert switch.requests == []  # building a command asks the switch nothing


def test_choosing_words_walks_down_the_actions(logged_in: TestClient, switch: FakeSwitch) -> None:
    page = logged_in.get("/commands", params={"line": "clear ip", "group": "actions"})
    assert "group=actions" in page.text and "clear+ip+arp" in page.text
    assert "Run on the switch" not in page.text
    whole = logged_in.get("/commands", params={"line": "clear ip arp", "group": "actions"})
    assert whole.status_code == 200
    assert "NXray asks once more first" in text(whole.text)


def test_a_value_is_added_to_an_action_when_it_fits(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    page = logged_in.get("/commands", params={"line": "ping6", "group": "actions"})
    assert "Add" in text(page.text)
    added = logged_in.get(
        "/commands", params={"line": "ping6", "group": "actions", "value": "2001:db8::1"}
    )
    assert added.status_code == 200 and "ping6 2001:db8::1" in text(added.text)
    refused = logged_in.get(
        "/commands", params={"line": "ping6", "group": "actions", "value": "x;reload"}
    )
    assert refused.status_code == 400
    assert "does not fit at this point" in text(refused.text)


def test_a_search_over_the_actions_does_not_find_a_show_command(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    page = logged_in.get("/commands", params={"q": "clear ip arp", "group": "actions"})
    assert "clear+ip+arp" in page.text
    other = logged_in.get("/commands", params={"q": "ntp peers", "group": "actions"})
    assert "show+ntp+peers" not in other.text
    nothing = logged_in.get("/commands", params={"q": "zzzzq", "group": "actions"})
    assert "lists no command with all of those words" in text(nothing.text)


@pytest.mark.parametrize("line", ["show ntp peers", "clear ip", "nonsense", "reload;reload"])
def test_a_line_the_actions_do_not_hold_sends_nothing(
    logged_in: TestClient, stored: FakeSwitch, line: str
) -> None:
    page = _act(logged_in, line)
    assert page.status_code == 400  # type: ignore[attr-defined]
    assert stored.requests == []


def test_an_action_line_is_not_run_as_a_show_command(
    logged_in: TestClient, stored: FakeSwitch
) -> None:
    page = logged_in.post(
        "/commands/run", data={"csrf": csrf(logged_in, "/account"), "line": "clear ip arp"}
    )
    assert page.status_code == 400
    assert stored.requests == []


def test_the_actions_are_for_admins_only(logged_in: TestClient, stored: FakeSwitch) -> None:
    for role in ("operator", "viewer"):
        other = sign_in_as(logged_in, f"someone-{role}", role)
        sent = other.post("/commands/act", data={"line": "clear ip arp", "confirm": "yes"})
        assert sent.status_code in (400, 403)
    anonymous = TestClient(logged_in.app, follow_redirects=False)
    assert anonymous.post("/commands/act", data={"line": "reload"}).status_code in (303, 403)
    assert stored.actions_ran == []


def test_a_form_without_the_token_does_nothing(logged_in: TestClient, stored: FakeSwitch) -> None:
    page = logged_in.post("/commands/act", data={"line": "clear ip arp", "confirm": "yes"})
    assert page.status_code == 403
    assert stored.requests == []


def test_without_the_stored_admin_login_the_page_says_so_and_sends_nothing(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    page = logged_in.get("/commands", params={"line": "clear ip arp", "group": "actions"})
    assert "Run on the switch" not in page.text
    assert "stores the switch admin login" in text(page.text)
    sent = _act(logged_in, "clear ip arp", confirm="yes")
    assert sent.status_code == 400  # type: ignore[attr-defined]
    assert "Not run" in text(sent.text)  # type: ignore[attr-defined]
    assert switch.requests == []


def test_an_action_asks_first_and_shows_the_lines_it_will_send(
    logged_in: TestClient, stored: FakeSwitch
) -> None:
    page = logged_in.get("/commands", params={"line": "clear ip arp", "group": "actions"})
    assert "Run on the switch" in page.text and 'action="/commands/act"' in page.text
    asked = _act(logged_in, "clear ip arp")
    assert asked.status_code == 200  # type: ignore[attr-defined]
    shown = text(asked.text)  # type: ignore[attr-defined]
    assert "terminal dont-ask clear ip arp" in shown
    assert "Yes, run it" in shown and "cannot give it back" in shown
    assert stored.requests == []  # nothing is sent before the answer


def test_an_action_is_sent_and_what_the_switch_printed_is_shown(
    logged_in: TestClient, settings: Settings, stored: FakeSwitch
) -> None:
    stored.texts["clear ip arp"] = "ARP table cleared\n"
    page = _act(logged_in, "CLEAR IP ARP", confirm="yes")
    assert page.status_code == 200  # type: ignore[attr-defined]
    assert stored.requests == [["terminal dont-ask", "clear ip arp"]]
    assert stored.actions_ran == ["clear ip arp"]
    assert "ARP table cleared" in page.text  # type: ignore[attr-defined]
    assert ("Commands", "Ran clear ip arp") in _activity(settings)


def test_an_action_that_prints_nothing_says_so(logged_in: TestClient, stored: FakeSwitch) -> None:
    page = _act(logged_in, "clear ip arp", confirm="yes")
    assert "printed nothing" in text(page.text)  # type: ignore[attr-defined]


def test_an_action_the_switch_refuses_shows_its_reason(
    logged_in: TestClient, stored: FakeSwitch
) -> None:
    stored.reject.add("clear ip arp")
    page = _act(logged_in, "clear ip arp", confirm="yes")
    assert page.status_code == 400  # type: ignore[attr-defined]
    shown = text(page.text)  # type: ignore[attr-defined]
    assert "Rejected by the fake switch" in shown and "gave no answer" in shown


def test_a_switch_that_cannot_be_reached_says_so(logged_in: TestClient, stored: FakeSwitch) -> None:
    stored.reachable = False
    page = _act(logged_in, "clear ip arp", confirm="yes")
    assert page.status_code == 400  # type: ignore[attr-defined]
    assert "may still be running" in text(page.text)  # type: ignore[attr-defined]


def test_a_restart_asks_with_its_warning_and_no_answer_afterwards_is_the_answer(
    logged_in: TestClient, settings: Settings, stored: FakeSwitch
) -> None:
    asked = _act(logged_in, "reload")
    assert "restarts the switch" in text(asked.text)  # type: ignore[attr-defined]
    assert stored.requests == []
    stored.nxapi_frozen = True  # the switch goes quiet as it goes down
    page = _act(logged_in, "reload", confirm="yes")
    assert page.status_code == 200  # type: ignore[attr-defined]
    assert "the switch is restarting" in text(page.text)  # type: ignore[attr-defined]
    assert ("Commands", "Ran reload") in _activity(settings)


def test_an_action_that_changes_the_running_configuration_leaves_it_unsaved(
    logged_in: TestClient, settings: Settings, stored: FakeSwitch
) -> None:
    line = "rollback running-config file bootflash:before"
    assert step(tuple(line.split()), ACTIONS).complete  # type: ignore[union-attr]
    _act(logged_in, line, confirm="yes")
    conn = sqlite3.connect(settings.db_path)
    rows = conn.execute("SELECT unsaved_changes FROM switch_connection").fetchall()
    conn.close()
    assert rows == [(1,)]


def test_an_action_that_changes_nothing_leaves_the_flag_alone(
    logged_in: TestClient, settings: Settings, stored: FakeSwitch
) -> None:
    _act(logged_in, "clear ip arp", confirm="yes")
    conn = sqlite3.connect(settings.db_path)
    rows = conn.execute("SELECT unsaved_changes FROM switch_connection").fetchall()
    conn.close()
    assert rows == [(0,)]


def test_no_switch_set_up_says_so(logged_in: TestClient) -> None:
    page = logged_in.get("/commands", params={"line": "", "group": "actions"})
    assert "No switch connected yet" in page.text
    sent = _act(logged_in, "clear ip arp", confirm="yes")
    assert sent.status_code == 400  # type: ignore[attr-defined]
