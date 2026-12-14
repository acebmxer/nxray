"""The Commands page (#168): the show commands the switch lists, built a word at a time."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import show_commands
from app.config import Settings
from app.show_commands import (
    MAX_OUTPUT,
    Keywords,
    Slot,
    catalog,
    clip_output,
    find_commands,
    is_heavy,
    parse_line,
    parse_token,
    step,
)
from tests.fake_switch import FakeSwitch
from tests.stage_d_helpers import csrf, set_up, sign_in_as, text

FIXTURES = Path(__file__).parent / "fixtures"
# The 963 show commands issue #168 lists, as the issue writes them.
ISSUE_COMMANDS = (FIXTURES / "show_commands_issue_168.txt").read_text().splitlines()

CALLHOME = "show callhome transport-email"


# ---- the list ---------------------------------------------------------------------------------


def test_every_command_of_the_issue_can_be_built() -> None:
    assert len(ISSUE_COMMANDS) == 963 == len(set(ISSUE_COMMANDS))
    missing = []
    for command in ISSUE_COMMANDS:
        reached = step(tuple(command.split()))
        # The words of the issue's command lead somewhere: they are a command, or more words
        # follow them. (``show class-map xxx`` is the issue's name for a command that takes a
        # class-map's name; "xxx" fills that name.)
        if reached is None or not (reached.complete or reached.literals or reached.slots):
            missing.append(command)
    assert not missing


def test_the_list_holds_only_plain_keywords_and_known_values() -> None:
    plain = re.compile(r"[A-Za-z0-9_.+/-]+")
    odd = set()
    for form in catalog():
        assert form[0] == Keywords(("show",))
        for token in form:
            if isinstance(token, Keywords):
                odd.update(word for word in token.words if not plain.fullmatch(word))
    assert not odd
    assert len(catalog()) > 17000


def test_help_text_placeholders_and_notes_are_gone() -> None:
    words = {
        word
        for form in catalog()
        for token in form
        if isinstance(token, Keywords)
        for word in token.words
    }
    assert not {"xxx", "yyy", "zzz", "(no", "abbrev)"} & words


# ---- one word of a listed form ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("word", "token"),
    [
        ("peers", Keywords(("peers",))),
        ("<brief|detail>", Keywords(("brief", "detail"))),
        ("<summary>", Keywords(("summary",))),
        ("<xbar>", Keywords(("xbar",))),
        ("<ip|ipv6|mac>", Keywords(("ip", "ipv6", "mac"))),
        ("<int:1-4094>", Slot("int", 1, 4094)),
        ("<uint:1-48>", Slot("int", 1, 48)),
        ("<uint:0--1>", Slot("int", 0, 2**32 - 1)),
        ("<uint:1--2>", Slot("int", 1, 2**32 - 2)),
        ("<int-mr:1-30>", Slot("ranges", 1, 30)),
        ("<int-r:1-5>", Slot("range", 1, 5)),
        ("<uint>", Slot("int", 0, 2**32 - 1)),
        ("<str>", Slot("str")),
        ("<ipv6/len>", Slot("prefix6")),
        ("<if-mr>", Slot("ifs")),
    ],
)
def test_a_word_of_the_list_is_a_keyword_or_a_value(word: str, token: object) -> None:
    assert parse_token(word) == token


@pytest.mark.parametrize(
    ("slot", "good", "bad"),
    [
        (Slot("int", 1, 4094), ["1", "4094"], ["0", "4095", "-1", "1.5", "x", "", "1;2"]),
        (Slot("int", -5, 5), ["-5", "0"], ["6", "--1"]),
        (Slot("range", 1, 30), ["3", "1-30", "4-4"], ["0-3", "5-3", "1-31", "1,2"]),
        (Slot("ranges", 1, 30), ["3", "1-5,8", "2,3"], ["1-5,40", "1,,2", ","]),
        (Slot("ip"), ["10.0.0.1"], ["10.0.0", "10.0.0.256", "::1", "a b"]),
        (Slot("ipv6"), ["2001:db8::1", "::1"], ["10.0.0.1", "2001:db8::g"]),
        (Slot("prefix4"), ["10.0.0.0/8", "10.1.2.3/32"], ["10.0.0.0", "10.0.0.0/33"]),
        (Slot("prefix6"), ["2001:db8::/32"], ["2001:db8::", "2001:db8::/129"]),
        (Slot("mac"), ["0011.2233.4455", "00:11:22:33:44:55"], ["0011.2233", "zz11.2233.4455"]),
        (Slot("hex"), ["1f3a", "0xFF"], ["xyz", "", "0x"]),
        (
            Slot("if"),
            ["Ethernet1/1", "port-channel41", "Vlan10", "mgmt0", "Ethernet1/1.100", "loopback0"],
            ["Ethernet", "1/1", "Ethernet1/1;shutdown", "Eth 1/1"],
        ),
        (
            Slot("ifs"),
            ["Ethernet1/1-4", "Ethernet1/1,Ethernet1/7", "port-channel41-43"],
            ["Ethernet1/1-", "Ethernet1/1,,x"],
        ),
        (
            Slot("str"),
            ["vlan_10", "a.b-c:d/e", "^ip"],
            ["a b", "a;b", "a|b", "a>b", "a`b", "a$b", ""],
        ),
        (Slot("uri"), ["bootflash:file.txt", "scp://u@h/p"], ["a b", "a;b", "a?b"]),
    ],
)
def test_a_value_is_accepted_only_when_it_fits_its_slot(
    slot: Slot, good: list[str], bad: list[str]
) -> None:
    assert all(slot.accepts(word) for word in good)
    assert not any(slot.accepts(word) for word in bad)


def test_every_slot_explains_itself_in_words() -> None:
    kinds = {token.kind: token for form in catalog() for token in form if isinstance(token, Slot)}
    every = {"int", "range", "ranges", "ip", "ipv6", "prefix4", "prefix6", "mac", "hex"}
    assert every | {"if", "ifs", "str", "uri"} <= set(kinds)
    for slot in kinds.values():
        assert slot.hint and not slot.hint.startswith("<")


# ---- walking the list -------------------------------------------------------------------------


def test_the_builder_starts_at_show() -> None:
    reached = step(("show",))
    assert reached is not None and not reached.complete
    assert {"ntp", "aaa", "spanning-tree", "ip", "tech-support"} <= set(reached.literals)


def test_a_command_with_nothing_after_it_is_whole() -> None:
    reached = step(("show", "ntp", "peers"))
    assert reached is not None and reached.complete and not reached.literals and not reached.slots


def test_a_command_with_options_is_whole_and_offers_them() -> None:
    reached = step(("show", "spanning-tree", "interface", "Ethernet1/1"))
    assert reached is not None and reached.complete
    assert {"active", "cost", "detail", "brief"} <= set(reached.literals)


def test_words_that_only_start_a_command_are_not_whole() -> None:
    reached = step(("show", "aaa", "client"))
    assert reached is not None and not reached.complete and reached.literals == ("radius",)


def test_a_value_slot_follows_its_keyword() -> None:
    reached = step(("show", "cdp", "entry", "name"))
    assert reached is not None and not reached.complete
    assert reached.slots == (Slot("str"),)
    assert step(("show", "cdp", "entry", "name", "sw1")).complete  # type: ignore[union-attr]


def test_the_alternatives_of_a_choice_are_each_a_word() -> None:
    reached = step(("show", "ip", "access-lists"))
    assert reached is not None and reached.complete
    assert {"dynamic", "expanded", "summary", "capture"} <= set(reached.literals)
    assert step(("show", "mac", "access-lists")) is not None
    assert step(("show", "ipv6", "access-lists")) is not None


@pytest.mark.parametrize(
    "words",
    [
        ("show", "ntp", "peers", "extra"),
        ("show", "ntp", "pe"),  # words are never shortened
        ("show", "SHOW"),
        ("show", "vlan", "id", "4095"),
        ("show", "ntp", "peers;", "reload"),
        ("show", "ntp", "peers|", "include"),
        ("configure",),
        ("reload",),
    ],
)
def test_a_line_that_is_not_a_listed_form_leads_nowhere(words: tuple[str, ...]) -> None:
    assert step(words) is None


def test_keywords_are_read_in_any_case_and_sent_as_the_list_spells_them() -> None:
    # The issue writes "show snmp engineid"; the switch's list has "show snmp engineID".
    reached = step(("SHOW", "snmp", "engineid"))
    assert reached is not None and reached.complete
    assert reached.words == ("show", "snmp", "engineID")
    assert step(("show", "vlan", "dot1q", "tag", "native")).words[2] == "dot1Q"  # type: ignore[union-attr]
    # A value keeps the case it was typed in.
    assert step(("show", "cdp", "entry", "name", "SW-One")).words[-1] == "SW-One"  # type: ignore[union-attr]


def test_a_line_must_start_with_show_and_hold_plain_text() -> None:
    assert parse_line("  show   ntp  peers ") == ("show", "ntp", "peers")
    for bad in ["", "reload", "ntp peers", "show ntp\npeers", "show ntp\x00", "show " + "a " * 41]:
        with pytest.raises(ValueError):
            parse_line(bad)
    with pytest.raises(ValueError):
        parse_line("show " + "x" * 1100)
    with pytest.raises(ValueError):
        parse_line("show ntp " + "x" * 256)


def test_a_search_finds_command_openings_with_every_word() -> None:
    found, more = find_commands("ntp")
    assert "show ntp peers" in found and not more
    assert all("ntp" in head for head in found)
    assert found == sorted(found, key=lambda head: (head.count(" "), head))
    narrower, _ = find_commands("NTP peers")
    assert "show ntp peers" in narrower and "show ntp status" not in narrower
    assert find_commands("") == ([], False)
    assert find_commands("zzzz-no-such-word") == ([], False)
    # The openings reach the choices ("show ip access-lists", not only "show").
    assert "show ipv6 access-lists" in find_commands("access-lists ipv6")[0]
    assert find_commands("a", limit=5)[1] is True


def test_every_opening_found_is_a_command_the_builder_reaches() -> None:
    for head in show_commands._heads():
        assert step(tuple(head.split())) is not None, head


@pytest.mark.parametrize(
    ("line", "heavy"),
    [
        ("show tech-support aaa", True),
        ("show system internal mts buffers", True),
        ("show consistency-checker l2", True),
        ("show forwarding ipv4 route", True),
        ("show routing ipv4 unicast", True),
        ("show running-config all", True),
        ("show logging onboard obfl-logs", True),
        ("show ntp peers", False),
        ("show running-config interface", False),
        ("show interface brief", False),
    ],
)
def test_the_commands_that_can_run_long_are_marked(line: str, heavy: bool) -> None:
    assert is_heavy(tuple(line.split())) is heavy


def test_a_long_answer_is_cut_at_a_line_and_says_how_much() -> None:
    assert clip_output("short\n") == ("short\n", 0)
    long = ("x" * 99 + "\n") * (MAX_OUTPUT // 100 + 50)
    shown, cut = clip_output(long)
    assert len(shown) <= MAX_OUTPUT and shown.endswith("x") and cut == len(long) - len(shown)
    no_break = "y" * (MAX_OUTPUT + 10)
    assert clip_output(no_break) == ("y" * MAX_OUTPUT, 10)


# ---- the page ---------------------------------------------------------------------------------


@pytest.fixture
def switch(logged_in: TestClient) -> FakeSwitch:
    return set_up(logged_in)


def _run(client: TestClient, line: str, **more: str) -> object:
    return client.post(
        "/commands/run", data={"csrf": csrf(client, "/account"), "line": line, **more}
    )


def test_the_page_is_for_admins_only(logged_in: TestClient, switch: FakeSwitch) -> None:
    for role in ("operator", "viewer"):
        other = sign_in_as(logged_in, f"someone-{role}", role)
        assert other.get("/commands").status_code == 403
        sent = other.post("/commands/run", data={"line": "show ntp peers"})
        assert sent.status_code in (400, 403)
        assert "/commands" not in other.get("/account").text
    assert 'href="/commands"' in logged_in.get("/account").text
    anonymous = TestClient(logged_in.app, follow_redirects=False)
    assert anonymous.get("/commands").status_code == 303
    sent = anonymous.post("/commands/run", data={"line": "show ntp peers"})
    assert sent.status_code in (303, 403)


def test_the_page_starts_at_show_and_lists_the_next_words(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    page = logged_in.get("/commands")
    assert page.status_code == 200
    assert 'href="/commands?line=show+ntp"' in page.text
    assert "Narrow the" in page.text  # more than a few words: a box to narrow them
    assert switch.requests == []  # building a command asks the switch nothing


def test_choosing_words_walks_down_the_list(logged_in: TestClient, switch: FakeSwitch) -> None:
    page = logged_in.get("/commands?line=show+ntp")
    assert 'href="/commands?line=show+ntp+peers"' in page.text
    assert "Run on the switch" not in page.text
    whole = logged_in.get("/commands?line=show+ntp+peers")
    assert "Run on the switch" in whole.text
    assert "Nothing more can be added to it" in text(whole.text)


def test_the_words_can_be_narrowed_down(logged_in: TestClient, switch: FakeSwitch) -> None:
    page = logged_in.get("/commands?line=show&find=spanning")
    assert 'href="/commands?line=show+spanning-tree"' in page.text
    assert 'href="/commands?line=show+ntp"' not in page.text
    nothing = logged_in.get("/commands?line=show&find=zzzzq")
    assert "has “zzzzq” in it" in text(nothing.text)


def test_a_value_is_added_when_it_fits_and_refused_when_it_does_not(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    page = logged_in.get("/commands?line=show+spanning-tree+interface")
    assert "Add an interface" in text(page.text)
    added = logged_in.get("/commands?line=show+spanning-tree+interface&value=Ethernet1/1")
    assert added.status_code == 200
    assert "show spanning-tree interface Ethernet1/1" in text(added.text)
    assert "Run on the switch" in added.text
    refused = logged_in.get("/commands?line=show+spanning-tree+interface&value=Ethernet1/1;reload")
    assert refused.status_code == 400
    assert "does not fit at this point" in text(refused.text)
    assert "Run on the switch" not in refused.text


def test_a_search_lists_the_openings_as_links(logged_in: TestClient, switch: FakeSwitch) -> None:
    page = logged_in.get("/commands?q=ntp+peers")
    assert 'href="/commands?line=show+ntp+peers"' in page.text
    nothing = logged_in.get("/commands?q=zzzzq")
    assert nothing.status_code == 200
    assert "lists no command with all of those words" in text(nothing.text)


@pytest.mark.parametrize(
    "line",
    [
        "reload",
        "show ntp peers; reload",
        "show ntp peers | include a",
        "show nonsense",
        "show ntp pe",
    ],
)
def test_a_line_that_is_not_listed_is_refused_on_the_page(
    logged_in: TestClient, switch: FakeSwitch, line: str
) -> None:
    page = logged_in.get("/commands", params={"line": line})
    assert page.status_code == 400
    assert 'class="alert alert-error"' in page.text
    assert "Run on the switch" not in page.text


def test_a_command_is_sent_and_what_the_switch_printed_is_shown(
    logged_in: TestClient, settings: Settings, switch: FakeSwitch
) -> None:
    switch.texts[CALLHOME] = "transport email from  : nxray@example.net\nsmtp port: 25\n"
    page = logged_in.post(
        "/commands/run", data={"csrf": csrf(logged_in, "/account"), "line": CALLHOME}
    )
    assert page.status_code == 200
    assert switch.requests == [[CALLHOME]]
    assert "What the switch printed" in page.text
    assert "transport email from  : nxray@example.net" in page.text
    conn = sqlite3.connect(settings.db_path)
    rows = conn.execute("SELECT area, what FROM activity").fetchall()
    conn.close()
    assert ("Commands", f"Ran {CALLHOME}") in rows


def test_a_command_that_prints_nothing_says_so(logged_in: TestClient, switch: FakeSwitch) -> None:
    page = _run(logged_in, CALLHOME)
    assert page.status_code == 200  # type: ignore[attr-defined]
    assert "printed nothing" in text(page.text)  # type: ignore[attr-defined]


def test_a_command_the_switch_refuses_shows_its_reason(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    switch.reject.add(CALLHOME)
    page = _run(logged_in, CALLHOME)
    assert page.status_code == 400  # type: ignore[attr-defined]
    shown = text(page.text)  # type: ignore[attr-defined]
    assert "The switch refused a command" in shown and "Rejected by the fake switch" in shown
    assert "What the switch printed" in shown and "gave no answer" in shown


def test_a_switch_that_cannot_be_reached_says_so(logged_in: TestClient, switch: FakeSwitch) -> None:
    switch.reachable = False
    page = _run(logged_in, CALLHOME)
    assert page.status_code == 400  # type: ignore[attr-defined]
    assert "could not reach the switch" in text(page.text)  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    "line",
    [
        "show ntp peers; reload",
        "show ntp peers\nreload",
        "show ntp peers | include a",
        "reload",
        "configure terminal",
        "show nonsense",
        "show ntp pe",
        "show spanning-tree interface Ethernet1/1;shutdown",
    ],
)
def test_nothing_is_sent_for_a_line_the_list_does_not_hold(
    logged_in: TestClient, switch: FakeSwitch, line: str
) -> None:
    page = _run(logged_in, line)
    assert page.status_code == 400  # type: ignore[attr-defined]
    assert switch.requests == []


def test_nothing_is_sent_for_words_that_do_not_make_a_command_yet(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    page = _run(logged_in, "show aaa client")
    assert page.status_code == 400  # type: ignore[attr-defined]
    assert "not a whole command yet" in text(page.text)  # type: ignore[attr-defined]
    assert switch.requests == []


def test_a_form_without_the_token_does_nothing(logged_in: TestClient, switch: FakeSwitch) -> None:
    page = logged_in.post("/commands/run", data={"line": CALLHOME})
    assert page.status_code == 403
    assert switch.requests == []


def test_a_command_that_can_run_long_asks_first(logged_in: TestClient, switch: FakeSwitch) -> None:
    line = "show tech-support aaa"
    asked = _run(logged_in, line)
    assert asked.status_code == 200  # type: ignore[attr-defined]
    assert "Yes, run it" in asked.text  # type: ignore[attr-defined]
    assert "Run on the switch" not in asked.text  # type: ignore[attr-defined]
    assert switch.requests == []
    sent = _run(logged_in, line, confirm="yes")
    assert switch.requests == [[line]]
    assert "What the switch printed" in sent.text  # type: ignore[attr-defined]


def test_the_command_reaches_the_switch_with_a_long_wait_only_when_it_is_heavy(
    logged_in: TestClient, switch: FakeSwitch, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.nxapi import NxapiClient

    waits: list[tuple[str, float]] = []
    real = NxapiClient.show_line

    def record(self: NxapiClient, command: str, timeout: float) -> str:
        waits.append((command, timeout))
        return real(self, command, timeout)

    monkeypatch.setattr(NxapiClient, "show_line", record)
    _run(logged_in, CALLHOME)
    _run(logged_in, "show tech-support aaa", confirm="yes")
    assert waits == [(CALLHOME, 60.0), ("show tech-support aaa", 300.0)]


def test_a_long_answer_is_cut_on_the_page(
    logged_in: TestClient, switch: FakeSwitch, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(show_commands, "MAX_OUTPUT", 100)
    switch.texts[CALLHOME] = "line of text\n" * 50
    page = _run(logged_in, CALLHOME)
    assert "left out" in text(page.text)  # type: ignore[attr-defined]


def test_the_page_says_so_when_no_switch_is_set_up(logged_in: TestClient) -> None:
    page = logged_in.get("/commands")
    assert page.status_code == 200
    assert "No switch connected yet" in page.text
    sent = _run(logged_in, CALLHOME)
    assert sent.status_code == 400  # type: ignore[attr-defined]
