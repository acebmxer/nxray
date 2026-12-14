"""The Commands page's debugging and troubleshooting commands (#170): ``debug``, ``undebug``,
``debug-filter``, ``test`` and the other commands for finding faults, built a word at a time
from the switch's own list and sent with the stored admin login after a question that shows
the lines."""

from __future__ import annotations

import gzip
import importlib.util
import re
import sqlite3
from pathlib import Path
from types import ModuleType

import pytest
from fastapi.testclient import TestClient

from app import troubleshooting_commands as troubleshooting
from app.action_commands import CHANGES_RUNNING, DONT_ASK
from app.config import Settings
from app.nxapi import NxapiClient, SwitchTarget
from app.show_commands import (
    ACTIONS,
    SHOW,
    TROUBLESHOOT,
    TROUBLESHOOT_CONFIG_FILE,
    TROUBLESHOOT_FILE,
    Keywords,
    Slot,
    catalog,
    find_commands,
    in_configuration_list,
    parse_token,
    step,
)
from app.switch_connection import ROLE_STORED
from tests.fake_switch import ADMIN_PASSWORD, FakeSwitch
from tests.stage_d_helpers import csrf, enable, set_up, sign_in_as, text

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
HEADS = (SCRIPTS / "troubleshooting_commands_heads.txt").read_text().splitlines()

# The commands of issue #170 the page has no form for, and why (also written in the CHANGELOG).
# Eight are named in the issue but are no command of the switch's own list; nine only open a
# shell, or take a command line for one, which NXray never sends as typed text.
_SHELL = "opens a shell, or takes a command line for one"
NOT_BUILT = {
    "debug all": "no form in the switch's list",
    "debug-filter all": "no form in the switch's list",
    "dest": "no form in the switch's list",
    "iif": "no form in the switch's list",
    "l2 hg2": "no form in the switch's list",
    "l4": "no form in the switch's list",
    "pktmgr inband-frame": "no form in the switch's list",
    "test forwarding pd-history": "no form in the switch's list",
    "bcm-shell module": _SHELL,
    "bfshell": _SHELL,
    "bfshell cmd": _SHELL,
    "bfshell module": _SHELL,
    "dchal module": _SHELL,
    "innoshell": _SHELL,
    "innoshell cmd": _SHELL,
    "innoshell module": _SHELL,
    "tahoe-python module": _SHELL,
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
    assert len(HEADS) == 1119 == len(set(HEADS))
    missing = []
    for head in HEADS:
        reached = step(tuple(head.split()), TROUBLESHOOT)
        # The words of the issue's command lead somewhere: they are a command, or more words
        # follow them.
        if reached is None or not (reached.complete or reached.literals or reached.slots):
            missing.append(head)
    assert sorted(missing) == sorted(NOT_BUILT)
    assert len(HEADS) - len(missing) == 1102


def test_the_list_is_the_exec_forms_and_the_configuration_only_forms() -> None:
    from app.show_commands import _file_forms

    exec_forms = _file_forms(TROUBLESHOOT_FILE)
    config_forms = _file_forms(TROUBLESHOOT_CONFIG_FILE)
    assert 23000 < len(exec_forms) < 24000
    assert 100 < len(config_forms) < 200
    assert catalog(TROUBLESHOOT) == exec_forms + config_forms
    openings = {form[0].words[0] for form in catalog(TROUBLESHOOT) if isinstance(form[0], Keywords)}
    assert {"debug", "undebug", "debug-filter", "test", "bloggerd", "tac-pac"} <= openings
    assert "show" not in openings
    assert not any(isinstance(form[0], Slot) for form in catalog(TROUBLESHOOT))


def test_the_list_holds_only_plain_keywords_and_known_values() -> None:
    plain = re.compile(r"[A-Za-z0-9_.+/:-]+|\*")
    odd = set()
    for form in catalog(TROUBLESHOOT):
        for token in form:
            if isinstance(token, Keywords):
                odd.update(word for word in token.words if not plain.fullmatch(word))
    assert not odd


def test_a_value_of_the_list_is_one_the_builder_knows() -> None:
    """A lone ``<word>`` that no slot names is read as a keyword, so a new kind of value
    slipping into a refreshed list shows here."""
    words = set()
    for path in (TROUBLESHOOT_FILE, TROUBLESHOOT_CONFIG_FILE):
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            words |= {word for line in handle for word in line.split() if word.startswith("<")}
    lone = {word for word in words if "|" not in word and not isinstance(parse_token(word), Slot)}
    assert lone == {"<dump>"}


def test_forms_that_open_a_shell_or_end_in_a_command_line_are_not_in_the_list() -> None:
    for left in (
        "python",
        "bfshell",
        "innoshell",
        "bcm-shell module 1",
        "dchal module 1",
        "tahoe-python module 1",
    ):
        reached = step(tuple(left.split()), TROUBLESHOOT)
        assert reached is None or not reached.complete, left
    for left in (
        "bfshell cmd x",
        "bfshell module 1 cmd x",
        "innoshell cmd x",
        "bcm-shell module 1 x",
        "dchal module 1 x",
        "tahoe-python module 1 quoted x",
    ):
        assert step(tuple(left.split()), TROUBLESHOOT) is None, left
    # The forms of the same words that run a script file or take a name stay.
    assert step(("python", "instance", "1", "bootflash:a.py"), TROUBLESHOOT).complete  # type: ignore[union-attr]


def test_forms_with_a_kind_of_value_the_page_cannot_check_are_not_in_the_list() -> None:
    assert step(("test", "led", "1", "2"), TROUBLESHOOT) is None
    assert step(("test", "led", "chassis"), TROUBLESHOOT) is not None
    forwarding = ("test", "hardware", "internal", "forwarding", "L3", "modify", "copp")
    assert step((*forwarding, "scale-factor", "1.5"), TROUBLESHOOT) is None


def test_the_builder_script_reads_the_two_modes_for_the_heads() -> None:
    builder = _builder()
    modes = {
        "exec": [
            "debug ip arp event",
            "debug ip arp event <int:1-9>",
            "undebug ip arp",
            "bfshell",
            "bfshell cmd <str>",
            "test led chassis",
        ],
        "configure": [
            "bloggerd log-dump all",
            "bloggerd log-dump sap <int>",
            "debug ip arp event",
            "l2rib event-history mac size medium",
        ],
    }
    heads = [
        "debug ip arp event",
        "undebug ip arp",
        "bfshell cmd",
        "test led",
        "bloggerd log-dump all",
        "bloggerd log-dump sap",
        "l2rib event-history mac",
        "no such head",
    ]
    in_exec, in_configuration, unopened = builder.troubleshooting_lines(modes, heads)
    assert in_exec == [
        "debug ip arp event",
        "debug ip arp event <int:1-9>",
        "test led chassis",
        "undebug ip arp",
    ]
    assert in_configuration == [
        "bloggerd log-dump all",
        "bloggerd log-dump sap <int>",
        "l2rib event-history mac size medium",
    ]
    assert unopened == ["bfshell cmd", "no such head"]


# ---- walking the list -------------------------------------------------------------------------


def test_the_builder_starts_empty_and_offers_the_first_words() -> None:
    reached = step((), TROUBLESHOOT)
    assert reached is not None and not reached.complete and not reached.slots
    assert {"debug", "undebug", "debug-filter", "test", "bloggerd", "tac-pac"} <= set(
        reached.literals
    )
    assert "show" not in reached.literals and "reload" not in reached.literals


def test_a_command_is_whole_when_the_words_make_a_listed_form() -> None:
    assert step(("debug", "ip", "arp", "event"), TROUBLESHOOT).complete  # type: ignore[union-attr]
    assert step(("DEBUG", "IP", "ARP", "EVENT"), TROUBLESHOOT).words == (
        "debug",
        "ip",
        "arp",
        "event",
    )  # type: ignore[union-attr]
    assert step(("debug", "ip"), TROUBLESHOOT).complete is False  # type: ignore[union-attr]
    assert step(("undebug", "all"), TROUBLESHOOT).complete  # type: ignore[union-attr]
    assert step(("debug", "ip", "arp", "event;reload"), TROUBLESHOOT) is None


def test_the_groups_stay_apart() -> None:
    as_action = step(("debug", "ip", "arp", "event"), ACTIONS)
    assert as_action is None or not as_action.complete
    assert step(("reload",), TROUBLESHOOT) is None
    assert step(("show", "version"), TROUBLESHOOT) is None
    assert step(("debug", "ip", "arp", "event"), SHOW) is None


def test_a_search_finds_the_openings_of_the_troubleshooting_commands() -> None:
    found, _more = find_commands("debug ip arp event", group=TROUBLESHOOT)
    assert "debug ip arp event" in found
    assert not any(head.startswith("clear") for head in find_commands("ip", group=TROUBLESHOOT)[0])


def test_every_opening_found_is_a_command_the_builder_reaches() -> None:
    from app import show_commands

    for head in show_commands._heads(TROUBLESHOOT):
        assert step(tuple(head.split()), TROUBLESHOOT) is not None, head


def test_a_command_only_the_configuration_list_has_is_told_apart() -> None:
    assert in_configuration_list(("bloggerd", "log-dump", "all"))
    assert in_configuration_list(("terminal", "log-all"))
    assert not in_configuration_list(("debug", "ip", "arp", "event"))
    assert not in_configuration_list(("tac-pac",))


# ---- what a command does ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "said"),
    [
        ("debug ip arp event", troubleshooting.DEBUGGING),
        ("undebug all", troubleshooting.UNDEBUGGING),
        ("debug-filter ip packet protocol tcp", troubleshooting.FILTERING),
        ("test packet-tracer show", troubleshooting.INTERNAL_TEST),
        ("restart igmp", troubleshooting.RESTARTS_PROCESS),
        ("kill background job1", troubleshooting.KILLS),
        ("tac-pac", troubleshooting.WRITES_FILES),
        ("bloggerd log-dump all", troubleshooting.WRITES_FILES),
        ("python instance 1 bootflash:a.py", troubleshooting.RUNS_A_SCRIPT),
        ("bloggerd log-dump all", CHANGES_RUNNING),
    ],
)
def test_the_warnings_say_what_the_command_does(line: str, said: str) -> None:
    words = tuple(line.split())
    reached = step(words, TROUBLESHOOT)
    assert reached is not None and reached.complete, line
    assert said in troubleshooting.warnings(words)


def test_a_command_that_changes_nothing_has_no_configuration_warning() -> None:
    assert CHANGES_RUNNING not in troubleshooting.warnings(("debug", "ip", "arp", "event"))
    assert troubleshooting.warnings(("sleep", "instance", "1", "5")) == (CHANGES_RUNNING,)
    assert not troubleshooting.changes_configuration(("debug", "ip", "arp", "event"))
    event_history = ("l2rib", "event-history", "mac", "size", "medium")
    assert troubleshooting.changes_configuration(event_history)


def test_the_lines_sent_and_the_wait_are_known_before_the_run() -> None:
    assert troubleshooting.confirm_lines(("debug", "ip", "arp", "event")) == (
        DONT_ASK,
        "debug ip arp event",
    )
    assert troubleshooting.timeout(("tac-pac",)) > troubleshooting.timeout(
        ("debug", "ip", "arp", "event")
    )
    assert troubleshooting.restarts(("test", "watchdog")) is False


# ---- the client -------------------------------------------------------------------------------


def _client(switch: FakeSwitch) -> NxapiClient:
    target = SwitchTarget("192.0.2.10", 443, "admin", ADMIN_PASSWORD, 30.0)
    return NxapiClient(target, transport=switch.transport())


def test_the_client_sends_the_two_lines_as_one_request_and_gives_the_text() -> None:
    switch = FakeSwitch()
    switch.texts["debug ip arp event"] = "debug enabled\n"
    with _client(switch) as client:
        assert (
            client.run_action(("debug", "ip", "arp", "event"), 30.0, TROUBLESHOOT)
            == "debug enabled\n"
        )
    assert switch.requests == [["terminal dont-ask", "debug ip arp event"]]
    assert switch.actions_ran == ["debug ip arp event"]


@pytest.mark.parametrize(
    ("words", "group"),
    [
        (("clear", "ip", "arp"), TROUBLESHOOT),  # an action is not a troubleshooting command
        (("debug", "ip", "arp", "event"), ACTIONS),
        (("show", "version"), TROUBLESHOOT),
        (("debug", "ip"), TROUBLESHOOT),  # not a whole command
        (("debg", "ip", "arp", "event"), TROUBLESHOOT),  # words are never shortened
        (("debug", "ip", "arp", "event;reload"), TROUBLESHOOT),
        (("bfshell", "cmd", "x"), TROUBLESHOOT),
        (("debug", "ip", "arp", "event"), SHOW),
        ((), TROUBLESHOOT),
    ],
)
def test_the_client_refuses_a_line_the_list_does_not_hold(
    words: tuple[str, ...], group: str
) -> None:
    switch = FakeSwitch()
    with _client(switch) as client, pytest.raises(ValueError):
        client.run_action(words, 30.0, group)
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
        "/commands/act",
        data={"csrf": csrf(client, "/account"), "line": line, "group": TROUBLESHOOT, **more},
    )


def _activity(settings: Settings) -> list[tuple[str, str]]:
    conn = sqlite3.connect(settings.db_path)
    rows = conn.execute("SELECT area, what FROM activity").fetchall()
    conn.close()
    return rows


def _unsaved(settings: Settings) -> list[tuple[int]]:
    conn = sqlite3.connect(settings.db_path)
    rows = conn.execute("SELECT unsaved_changes FROM switch_connection").fetchall()
    conn.close()
    return rows


def test_the_page_offers_the_three_groups(logged_in: TestClient, switch: FakeSwitch) -> None:
    page = logged_in.get("/commands")
    assert "Troubleshooting" in text(page.text)
    assert "group=troubleshoot" in page.text
    assert "Every show command" in text(page.text)


def test_the_troubleshooting_commands_start_with_the_first_words(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    page = logged_in.get("/commands", params={"line": "", "group": "troubleshoot"})
    assert page.status_code == 200
    assert "Every debugging and troubleshooting command the switch lists" in text(page.text)
    assert "Pick the first word" in text(page.text)
    assert "line=debug&amp;group=troubleshoot" in page.text or (
        "line=debug&group=troubleshoot" in page.text
    )
    assert 'name="group" value="troubleshoot"' in page.text
    assert "Narrow the" in page.text
    assert switch.requests == []  # building a command asks the switch nothing


def test_choosing_words_walks_down_the_commands(logged_in: TestClient, switch: FakeSwitch) -> None:
    page = logged_in.get("/commands", params={"line": "debug ip", "group": "troubleshoot"})
    assert "group=troubleshoot" in page.text and "debug+ip+arp" in page.text
    assert "Run on the switch" not in page.text
    whole = logged_in.get(
        "/commands", params={"line": "debug ip arp event", "group": "troubleshoot"}
    )
    assert whole.status_code == 200
    assert "NXray asks once more first" in text(whole.text)


def test_a_value_is_added_when_it_fits(logged_in: TestClient, switch: FakeSwitch) -> None:
    line = "bloggerd log-dump sap"
    added = logged_in.get(
        "/commands", params={"line": line, "group": "troubleshoot", "value": "100"}
    )
    assert added.status_code == 200 and "bloggerd log-dump sap 100" in text(added.text)
    refused = logged_in.get(
        "/commands", params={"line": line, "group": "troubleshoot", "value": "x;reload"}
    )
    assert refused.status_code == 400
    assert "does not fit at this point" in text(refused.text)


def test_a_search_over_the_troubleshooting_commands_finds_them_only(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    page = logged_in.get("/commands", params={"q": "debug ip arp event", "group": "troubleshoot"})
    assert "line=debug+ip+arp" in page.text
    other = logged_in.get("/commands", params={"q": "clear ip arp", "group": "troubleshoot"})
    assert "line=clear+ip+arp" not in other.text


@pytest.mark.parametrize("line", ["show ntp peers", "clear ip arp", "debug ip", "nonsense"])
def test_a_line_the_group_does_not_hold_sends_nothing(
    logged_in: TestClient, stored: FakeSwitch, line: str
) -> None:
    page = _act(logged_in, line)
    assert page.status_code == 400  # type: ignore[attr-defined]
    assert stored.requests == []


def test_a_troubleshooting_line_is_not_run_as_a_show_or_an_action(
    logged_in: TestClient, stored: FakeSwitch
) -> None:
    token = csrf(logged_in, "/account")
    shown = logged_in.post("/commands/run", data={"csrf": token, "line": "debug ip arp event"})
    assert shown.status_code == 400
    acted = logged_in.post(
        "/commands/act", data={"csrf": token, "line": "debug ip arp event", "confirm": "yes"}
    )
    assert acted.status_code == 400  # no group: the actions' list does not hold it
    assert stored.requests == []


def test_the_troubleshooting_commands_are_for_admins_only(
    logged_in: TestClient, stored: FakeSwitch
) -> None:
    for role in ("operator", "viewer"):
        other = sign_in_as(logged_in, f"someone-{role}", role)
        sent = other.post(
            "/commands/act",
            data={"line": "debug ip arp event", "group": "troubleshoot", "confirm": "yes"},
        )
        assert sent.status_code in (400, 403)
    anonymous = TestClient(logged_in.app, follow_redirects=False)
    sent = anonymous.post(
        "/commands/act", data={"line": "debug ip arp event", "group": "troubleshoot"}
    )
    assert sent.status_code in (303, 403)
    assert stored.actions_ran == []


def test_without_the_stored_admin_login_the_page_says_so_and_sends_nothing(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    page = logged_in.get(
        "/commands", params={"line": "debug ip arp event", "group": "troubleshoot"}
    )
    assert "Run on the switch" not in page.text
    assert "stores the switch admin login" in text(page.text)
    sent = _act(logged_in, "debug ip arp event", confirm="yes")
    assert sent.status_code == 400  # type: ignore[attr-defined]
    assert "Not run" in text(sent.text)  # type: ignore[attr-defined]
    assert switch.requests == []


def test_a_command_asks_first_and_shows_the_lines_and_what_it_does(
    logged_in: TestClient, stored: FakeSwitch
) -> None:
    page = logged_in.get(
        "/commands", params={"line": "debug ip arp event", "group": "troubleshoot"}
    )
    assert "Run on the switch" in page.text and 'action="/commands/act"' in page.text
    asked = _act(logged_in, "debug ip arp event")
    assert asked.status_code == 200  # type: ignore[attr-defined]
    shown = text(asked.text)  # type: ignore[attr-defined]
    assert "terminal dont-ask debug ip arp" in shown
    assert "Yes, run it" in shown and "turns on debug messages" in shown
    assert 'name="group" value="troubleshoot"' in asked.text  # type: ignore[attr-defined]
    assert stored.requests == []  # nothing is sent before the answer


def test_a_command_is_sent_and_what_the_switch_printed_is_shown(
    logged_in: TestClient, settings: Settings, stored: FakeSwitch
) -> None:
    stored.texts["debug ip arp event"] = "ARP debugging is on\n"
    page = _act(logged_in, "DEBUG IP ARP EVENT", confirm="yes")
    assert page.status_code == 200  # type: ignore[attr-defined]
    assert stored.requests == [["terminal dont-ask", "debug ip arp event"]]
    assert stored.actions_ran == ["debug ip arp event"]
    assert "ARP debugging is on" in page.text  # type: ignore[attr-defined]
    assert ("Commands", "Ran debug ip arp event") in _activity(settings)
    assert _unsaved(settings) == [(0,)]  # a debug flag is not part of the configuration


def test_a_command_of_the_configuration_list_leaves_the_configuration_unsaved(
    logged_in: TestClient, settings: Settings, stored: FakeSwitch
) -> None:
    asked = _act(logged_in, "bloggerd log-dump all")
    assert "can change the running configuration" in text(asked.text)  # type: ignore[attr-defined]
    _act(logged_in, "bloggerd log-dump all", confirm="yes")
    assert stored.actions_ran == ["bloggerd log-dump all"]
    assert _unsaved(settings) == [(1,)]


def test_a_command_the_switch_refuses_shows_its_reason(
    logged_in: TestClient, stored: FakeSwitch
) -> None:
    stored.reject.add("debug ip arp event")
    page = _act(logged_in, "debug ip arp event", confirm="yes")
    assert page.status_code == 400  # type: ignore[attr-defined]
    shown = text(page.text)  # type: ignore[attr-defined]
    assert "Rejected by the fake switch" in shown and "gave no answer" in shown


def test_a_switch_that_cannot_be_reached_says_so(logged_in: TestClient, stored: FakeSwitch) -> None:
    stored.reachable = False
    page = _act(logged_in, "debug ip arp event", confirm="yes")
    assert page.status_code == 400  # type: ignore[attr-defined]
    assert "may still be running" in text(page.text)  # type: ignore[attr-defined]


def test_no_switch_set_up_says_so(logged_in: TestClient) -> None:
    page = logged_in.get("/commands", params={"line": "", "group": "troubleshoot"})
    assert "No switch connected yet" in page.text
    sent = _act(logged_in, "debug ip arp event", confirm="yes")
    assert sent.status_code == 400  # type: ignore[attr-defined]
