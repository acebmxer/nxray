"""The Messages page, the Settings page's section for it and the Switch admin page's "Send
to NXray" forms (#189), end to end against the fake switch."""

from __future__ import annotations

import socket
import time

from fastapi.testclient import TestClient

from app.config import Settings
from app.db import open_db
from app.switch_messages import (
    CONFIG,
    LINK,
    SYSLOG,
    TRAP,
    Message,
    save_message_settings,
    store_messages,
    trap_community,
)
from tests import test_switch_admin_page as admin_page
from tests.fake_switch import FakeSwitch

# The switch fixtures of the Switch admin page's tests: a set-up switch, and one whose
# changes are on. Bound here, not imported by name, so the tests can ask for them.
switch = admin_page.switch
enabled = admin_page.enabled
_config_requests = admin_page._config_requests  # noqa: SLF001
_csrf = admin_page._csrf  # noqa: SLF001
_db = admin_page._db  # noqa: SLF001
_text = admin_page._text  # noqa: SLF001

KEY = "test-secret-key-not-for-production"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _choose(settings: Settings, **form: str) -> None:
    with open_db(settings.db_path) as conn:
        save_message_settings(conn, KEY, {"syslog_port": "5514", "traps_port": "1162", **form})


def _post_settings(client: TestClient, **form: str):
    return client.post(
        "/settings/messages",
        data={
            "csrf": _csrf(client, "/settings"),
            "syslog_port": "5514",
            "traps_port": "1162",
            **form,
        },
    )


# ---- the Messages page ----


def test_the_page_needs_a_login(client: TestClient) -> None:
    assert client.get("/messages").status_code == 303


def test_the_menu_links_to_it(logged_in: TestClient) -> None:
    assert 'href="/messages"' in logged_in.get("/").text


def test_without_a_switch(logged_in: TestClient) -> None:
    assert "No switch connected yet" in _text(logged_in.get("/messages").text)


def test_it_says_when_nothing_is_listened_for(logged_in: TestClient, switch: FakeSwitch) -> None:
    text = _text(logged_in.get("/messages").text)
    assert "NXray is not listening for messages" in text
    assert "No message has been received yet." in text


def test_what_was_received_is_listed_newest_first_and_filtered(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    now = time.time()
    with open_db(settings.db_path) as conn:
        store_messages(
            conn,
            [
                (1, now - 120, Message(SYSLOG, 5, "ETHPORT-5-IF_UP", "Ethernet1/5 is up", LINK)),
                (1, now - 60, Message(TRAP, 3, "linkDown", "linkDown; port Ethernet1/7", LINK)),
                (1, now - 30, Message(SYSLOG, 5, "VSHD-5-X", "Configured by bob", CONFIG)),
                (2, now - 30, Message(SYSLOG, 5, "X-5-Y", "another switch")),
            ],
        )
    page = logged_in.get("/messages")
    text = _text(page.text)
    assert text.index("Configured by bob") < text.index("linkDown") < text.index("Ethernet1/5 is")
    assert "another switch" not in text
    assert "The time is when NXray received it." in text
    assert "SNMP trap" in text and "notice" in text and "error" in text
    only = _text(logged_in.get("/messages?source=trap").text)
    assert "linkDown" in only and "Ethernet1/5 is up" not in only
    urgent = _text(logged_in.get("/messages?level=3").text)
    assert "linkDown" in urgent and "Configured by bob" not in urgent
    kind = _text(logged_in.get("/messages?kind=config").text)
    assert "Configured by bob" in kind and "linkDown" not in kind
    found = _text(logged_in.get("/messages?search=ethernet1/7").text)
    assert "linkDown" in found and "Ethernet1/5 is up" not in found
    assert "No message matches." in _text(logged_in.get("/messages?search=nothing-like-it").text)
    recent = _text(logged_in.get("/messages?when=1h").text)
    assert "linkDown" in recent
    # Nonsense in the query is ignored, not an error.
    assert logged_in.get("/messages?source=x&level=99&kind=y&when=z").status_code == 200


def test_the_page_names_what_it_did_not_keep(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    _choose(settings, syslog_on="on")
    listeners = logged_in.app.state.messages  # type: ignore[attr-defined]
    listeners.unknown_sender, listeners.last_unknown = 3, "198.51.100.9"
    listeners.wrong_community = 2
    text = _text(logged_in.get("/messages").text)
    assert "3 messages from an address that is not one of its switches" in text
    assert "last from 198.51.100.9" in text and "2 traps with another community" in text


def test_a_message_that_just_arrived_is_on_the_page(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    _choose(settings, syslog_on="on", syslog_port=str(_free_port()))
    _db(settings, "UPDATE switch_connection SET host = '127.0.0.1'")
    listeners = logged_in.app.state.messages  # type: ignore[attr-defined]
    listeners.apply()
    listeners.receive(SYSLOG, b"<189>%ETHPORT-5-IF_UP: Interface Ethernet1/9 is up", "127.0.0.1")
    listeners.receive(SYSLOG, b"<189>%ETHPORT-5-IF_UP: Interface Ethernet1/8 is up", "127.0.0.1")
    text = _text(logged_in.get("/messages").text)
    assert "Interface Ethernet1/9 is up" in text and "Interface Ethernet1/8 is up" in text
    assert "listening" in text


# ---- the Settings page ----


def test_the_settings_page_has_the_section(logged_in: TestClient) -> None:
    page = logged_in.get("/settings")
    text = _text(page.text)
    assert 'action="/settings/messages"' in page.text
    assert "Messages from the switch" in text and "Listen for syslog" in text
    assert "A link went down or came up" in text and "The configuration was changed" in text
    assert 'name="syslog_port" type="number" min="1" max="65535" value="5514"' in page.text


def test_saving_turns_the_listeners_on_and_is_logged(
    logged_in: TestClient, settings: Settings
) -> None:
    syslog = _free_port()
    response = _post_settings(
        logged_in, syslog_on="on", syslog_port=str(syslog), act_link="on", act_fan="on"
    )
    assert response.status_code == 200
    assert "Saved. NXray is listening for syslog." in _text(response.text)
    assert f"on UDP port {syslog}" in _text(response.text)
    status = logged_in.app.state.messages.status(SYSLOG)  # type: ignore[attr-defined]
    assert status.listening and status.port == syslog
    with open_db(settings.db_path) as conn:
        logged = [r[0] for r in conn.execute("SELECT what FROM activity")]
    assert "Set the switch messages: listening for syslog" in logged
    page = logged_in.get("/settings").text
    assert 'name="act_link" checked' in page and 'name="act_power" checked' not in page
    off = _post_settings(logged_in)
    assert "Saved. NXray is not listening." in _text(off.text)
    assert not logged_in.app.state.messages.status(SYSLOG).listening  # type: ignore[attr-defined]


def test_traps_get_a_community_the_page_never_shows(
    logged_in: TestClient, settings: Settings
) -> None:
    response = _post_settings(logged_in, traps_on="on", traps_port=str(_free_port()))
    assert response.status_code == 200
    with open_db(settings.db_path) as conn:
        community = trap_community(conn, KEY)
    assert community and community not in response.text
    assert community not in logged_in.get("/settings").text
    assert "Set; leave empty to keep it" in logged_in.get("/settings").text


def test_a_bad_value_is_refused_and_the_old_ones_stay(
    logged_in: TestClient, settings: Settings
) -> None:
    response = _post_settings(logged_in, syslog_port="0")
    assert response.status_code == 400
    assert "The syslog port is a number from 1 to 65535" in _text(response.text)
    same = _post_settings(logged_in, syslog_on="on", traps_on="on", traps_port="5514")
    assert same.status_code == 400
    assert "different ports" in _text(same.text)
    assert not logged_in.app.state.messages.status(SYSLOG).on  # type: ignore[attr-defined]


def test_a_port_that_cannot_be_opened_is_said_so(logged_in: TestClient) -> None:
    taken = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    taken.bind(("0.0.0.0", 0))  # noqa: S104
    port = taken.getsockname()[1]
    try:
        response = _post_settings(logged_in, syslog_on="on", syslog_port=str(port))
    finally:
        taken.close()
    assert response.status_code == 400
    assert f"Saved, but NXray cannot listen: Syslog: cannot listen on UDP port {port}" in _text(
        response.text
    )


def test_the_form_needs_its_token(logged_in: TestClient) -> None:
    response = logged_in.post("/settings/messages", data={"syslog_port": "5514"})
    assert response.status_code == 403


# ---- Send to NXray on the Switch admin page ----


def _send(client: TestClient, confirm: bool = True, **fields: str):
    data = {"csrf": _csrf(client, "/switch-admin"), "address": "192.0.2.50", "vrf": "management"}
    data.update(fields)
    if confirm:
        data["confirm"] = "yes"
    return client.post("/switch-admin/send-to-nxray", data=data)


def test_the_page_offers_both_buttons_once_nxray_listens(
    logged_in: TestClient, enabled: FakeSwitch, settings: Settings
) -> None:
    first = logged_in.get("/switch-admin")
    assert 'id="send-to-nxray"' in first.text
    assert 'name="what" value="syslog" class="btn btn-primary" disabled' in first.text
    assert "NXray is listening for neither" in _text(first.text)
    _choose(settings, syslog_on="on", traps_on="on", syslog_port="5515", traps_port="1163")
    page = logged_in.get("/switch-admin")
    assert "disabled" not in page.text.split('id="send-to-nxray"')[1].split("</section>")[0]
    assert "Syslog goes to UDP port 5515 at level 5" in _text(page.text)
    assert "traps to 1163" in _text(page.text)


def test_syslog_asks_first_then_sends_one_line(
    logged_in: TestClient, enabled: FakeSwitch, settings: Settings
) -> None:
    _choose(settings, syslog_on="on", syslog_port="5515")
    asked = _send(logged_in, confirm=False, what="syslog")
    assert asked.status_code == 200
    text = _text(asked.text)
    assert "Send the switch's log messages to NXray at 192.0.2.50." in text
    assert "logging server 192.0.2.50 5 port 5515 use-vrf management" in text
    assert _config_requests(enabled) == []
    done = _send(logged_in, what="syslog")
    assert done.status_code == 200
    assert _config_requests(enabled) == [
        ["logging server 192.0.2.50 5 port 5515 use-vrf management"]
    ]
    assert "Not saved yet" in _text(done.text)
    with open_db(settings.db_path) as conn:
        logged = [r[0] for r in conn.execute("SELECT what FROM activity")]
    assert any("192.0.2.50" in what for what in logged)


def test_traps_send_the_host_line_with_the_community_masked_on_the_page(
    logged_in: TestClient, enabled: FakeSwitch, settings: Settings
) -> None:
    _choose(settings, traps_on="on", traps_port="1163", community="Trap-Pass-1")
    asked = _send(logged_in, confirm=False, what="traps")
    assert "Trap-Pass-1" not in asked.text
    assert "snmp-server host 192.0.2.50 traps version 2c *** udp-port 1163" in _text(asked.text)
    done = _send(logged_in, what="traps")
    assert done.status_code == 200 and "Trap-Pass-1" not in done.text
    assert _config_requests(enabled) == [
        ["snmp-server host 192.0.2.50 traps version 2c Trap-Pass-1 udp-port 1163"],
        ["snmp-server host 192.0.2.50 use-vrf management"],
    ]


def test_nothing_is_sent_while_nxray_is_not_listening(
    logged_in: TestClient, enabled: FakeSwitch
) -> None:
    for what in ("syslog", "traps"):
        refused = _send(logged_in, what=what)
        assert refused.status_code == 400
        assert "is not listening for" in _text(refused.text)
    assert _config_requests(enabled) == []


def test_a_bad_address_or_choice_is_refused(
    logged_in: TestClient, enabled: FakeSwitch, settings: Settings
) -> None:
    _choose(settings, syslog_on="on")
    for fields in (
        {"what": "syslog", "address": ""},
        {"what": "syslog", "address": "a b; c"},
        {"what": "syslog", "vrf": "no such vrf!"},
        {"what": "everything"},
    ):
        assert _send(logged_in, **fields).status_code == 400, fields
    assert _config_requests(enabled) == []


def test_it_needs_the_token_and_changes_on(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    _choose(settings, syslog_on="on")
    # Changes on the Switch admin page are still off on this switch.
    assert _send(logged_in, what="syslog").status_code == 400
    assert logged_in.post("/switch-admin/send-to-nxray", data={"what": "syslog"}).status_code == 403
    assert _config_requests(switch) == []
