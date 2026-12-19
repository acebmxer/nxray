"""The management access and sign-in security commands (#162): the Switch-wide settings page
gets SSH, Telnet, NX-API, password rules, sign-in logs, AAA and RADIUS lines, the terminal lines,
RADIUS dynamic authorization, role policies and the fabric database servers; the SSH and
certificates page gets the certificate lookups and requests, the trust pool, certificate maps,
OCSP and the other revocation checks."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.pki import REVOCATION, build_pki_change, config_places
from app.protocols import Setting, blanks, check_value
from app.routes.system_settings import SIGN_IN_NEEDS_STORED_LOGIN, system_settings_needs
from app.switch_connection import ROLE_BROAD, ROLE_STORED
from app.system_settings import (
    SYSTEM_SETTINGS,
    build_system_settings_change,
    parse_system_config,
    parse_system_settings,
    set_lines,
)
from app.system_settings_access import (
    ACCESS_SCOPES,
    ACCESS_SETTINGS,
    SIGN_IN_KEYS,
    access_instances,
    fabric_instances,
)
from tests.fake_switch import FakeSwitch
from tests.stage_d_helpers import config_requests, csrf, enable, set_up, text

_SAMPLE = {
    "name": "n1",
    "text": "abc",
    "account": "user1",
    "secret": "Secret1x",
    "uri": "bootflash:cores",
    "host": "192.0.2.1",
    "ip": "192.0.2.1",
    "domain": "example.net",
    "ifname": "Ethernet1/1",
}
_TEXT = {("nxapi_ssl_protocols", "protocols"): "TLSv1.2 TLSv1.3"}


def _values(setting: Setting) -> dict[str, str]:
    values = {}
    for f in setting.fields:
        if f.kind in ("choice", "flag"):
            values[f.name] = f.choices[0] if f.kind == "choice" else "yes"
        elif (setting.key, f.name) in _TEXT:
            values[f.name] = _TEXT[(setting.key, f.name)]
        elif f.kind == "int":
            values[f.name] = str(f.minimum if f.minimum is not None else 1)
        else:
            values[f.name] = _SAMPLE[f.kind]
    return values


def _lines(scope: str, setting: str, action: str = "set", ident=None, **values: str) -> list[str]:
    return list(build_system_settings_change(scope, setting, action, ident or {}, values).lines)


@pytest.mark.parametrize("setting", ACCESS_SETTINGS, ids=lambda s: s.key)
def test_every_setting_reads_back_as_itself(setting: Setting) -> None:
    if not setting.settable:
        pytest.skip("only removed from here")
    values = _values(setting)
    (line,) = _lines("system", setting.key, **values)
    assert [row[1] for row in set_lines(f"{line}\n")] == [setting.label], line
    sent = blanks(setting.line)
    checked = {f.name: check_value(f, values[f.name]) for f in setting.fields if f.name in sent}
    read = parse_system_config(f"{line}\n")[setting.key]
    assert {k: v.lower() for k, v in read.items()} == {
        k: v.lower() for k, v in checked.items() if v
    }


def test_every_setting_can_be_removed_or_says_it_cannot() -> None:
    for setting in ACCESS_SETTINGS:
        if not setting.removable:
            with pytest.raises(ValueError, match="cannot be removed"):
                _lines("system", setting.key, "remove", **_values(setting))
            continue
        (line,) = _lines("system", setting.key, "remove", **_values(setting))
        assert line.startswith("no ") != setting.line.startswith("no "), setting.key


def test_the_keys_are_unique_across_the_page() -> None:
    keys = [s.key for s in SYSTEM_SETTINGS.scopes[0].settings]
    assert len(keys) == len(set(keys))
    for scope in ACCESS_SCOPES:
        scoped = [s.key for s in scope.settings]
        assert len(scoped) == len(set(scoped)), scope.key


def test_ssh_and_telnet_lines() -> None:
    assert _lines("system", "ssh_cipher_mode") == ["ssh cipher-mode weak"]
    assert _lines("system", "ssh_cipher_mode", "remove") == ["no ssh cipher-mode weak"]
    assert _lines("system", "ssh_ciphers", cipher="aes256-gcm") == ["ssh ciphers aes256-gcm"]
    assert _lines("system", "ssh_kexalgos", algorithm="ecdh-sha2-nistp384") == [
        "ssh kexalgos ecdh-sha2-nistp384"
    ]
    assert _lines("system", "ssh_idle", seconds="600", count="3") == [
        "ssh idle-timeout 600 keepalive-count 3"
    ]
    assert _lines("system", "ssh_idle", seconds="600", count="") == ["ssh idle-timeout 600"]
    assert _lines("system", "ssh_idle", "remove") == ["no ssh idle-timeout"]
    assert _lines("system", "ssh_rekey", data="1G", time="1H") == [
        "ssh rekey max-data 1G max-time 1H"
    ]
    assert _lines("system", "telnet_login_attempts", attempts="3") == ["telnet login-attempts 3"]
    with pytest.raises(ValueError, match="1 to 10"):
        _lines("system", "ssh_login_attempts", attempts="11")


def test_nxapi_lines() -> None:
    assert _lines("system", "nxapi_https", port="8443") == ["nxapi https port 8443"]
    assert _lines("system", "nxapi_https", "remove") == ["no nxapi https"]
    assert _lines("system", "nxapi_http", "remove") == ["no nxapi http"]
    assert _lines("system", "nxapi_use_vrf", vrf="management") == ["nxapi use-vrf management"]
    assert _lines("system", "nxapi_use_vrf", "remove", vrf="default") == [
        "no nxapi use-vrf default"
    ]
    assert _lines("system", "nxapi_ssl_protocols", protocols="TLSv1.2 TLSv1.3") == [
        "nxapi ssl protocols TLSv1.2 TLSv1.3"
    ]
    assert _lines("system", "nxapi_cert_key", file="bootflash:k.key", password="") == [
        "nxapi certificate httpskey keyfile bootflash:k.key"
    ]
    assert _lines("system", "nxapi_cert_key", file="bootflash:k.key", password="pw1") == [
        "nxapi certificate httpskey keyfile bootflash:k.key password pw1"
    ]
    assert _lines("system", "nxapi_client_cert", mode="strict") == [
        "nxapi client certificate authentication strict"
    ]
    assert _lines("system", "nxapi_client_cert", mode="") == [
        "nxapi client certificate authentication"
    ]
    with pytest.raises(ValueError, match="TLSv1"):
        _lines("system", "nxapi_ssl_protocols", protocols="SSLv3")
    with pytest.raises(ValueError, match="each once"):
        _lines("system", "nxapi_ssl_protocols", protocols="TLSv1.2 TLSv1.2")
    with pytest.raises(ValueError, match="cannot be removed"):
        _lines("system", "nxapi_cert_enable", "remove")


def test_password_and_sign_in_lines() -> None:
    assert _lines("system", "passphrase_length", min_length="8", max_length="") == [
        "userpassphrase min-length 8"
    ]
    assert _lines("system", "passphrase_length", min_length="8", max_length="100") == [
        "userpassphrase min-length 8 max-length 100"
    ]
    assert _lines("system", "passphrase_length", "remove") == ["no userpassphrase length"]
    assert _lines("system", "passphrase_times", lifetime="90", warntime="", gracetime="5") == [
        "userpassphrase default-lifetime 90 default-gracetime 5"
    ]
    assert _lines("system", "passphrase_times", "remove") == ["no userpassphrase timevalues"]
    assert _lines("system", "user_max_logins", logins="3") == ["user max-logins 3"]
    assert _lines("system", "login_failure_log") == ["login on-failure log"]
    assert _lines("system", "banner_exec", text="Keep out") == ["banner exec #Keep out#"]
    with pytest.raises(ValueError, match="at least one"):
        _lines("system", "passphrase_length", min_length="", max_length="")
    with pytest.raises(ValueError, match="at least one"):
        _lines("system", "passphrase_times", lifetime="", warntime="", gracetime="")
    with pytest.raises(ValueError, match="cannot contain"):
        _lines("system", "banner_exec", text="a#b")
    with pytest.raises(ValueError, match="1 to 7"):
        _lines("system", "user_max_logins", logins="8")


def test_aaa_and_radius_lines() -> None:
    assert _lines("system", "aaa_rejected", attempts="5", seconds="60", ban="300") == [
        "aaa authentication rejected 5 in 60 ban 300"
    ]
    assert _lines("system", "aaa_bypass", user="svc", authorization="yes", accounting="") == [
        "aaa bypass-user svc authorization"
    ]
    assert _lines("system", "aaa_bypass", user="svc", authorization="yes", accounting="yes") == [
        "aaa bypass-user svc authorization accounting"
    ]
    assert _lines("system", "aaa_bypass", "remove", user="svc") == ["no aaa bypass-user svc"]
    assert _lines("system", "radius_key_enc", keytype="7", key="0822455D0A16") == [
        "radius-server key 7 0822455D0A16"
    ]
    assert _lines("system", "radius_key_enc", "remove") == ["no radius-server key"]
    assert _lines(
        "system", "radius_test_login", username="probe", passtype="0", password="pw1", idle="5"
    ) == ["radius-server test username probe password 0 pw1 idle-time 5"]
    assert _lines("system", "radius_test_user", "remove", username="probe") == [
        "no radius-server test username probe"
    ]
    assert _lines("system", "radius_test_idle", idle="10") == ["radius-server test idle-time 10"]
    assert _lines("system", "role_feature_group", name="ops") == ["role feature-group name ops"]
    assert _lines("system", "radius_directed") == ["radius-server directed-request"]


def test_a_secret_is_masked_in_what_the_confirm_page_shows() -> None:
    change = build_system_settings_change(
        "system", "radius_key_enc", "set", {}, {"keytype": "7", "key": "0822455D0A16"}
    )
    assert "0822455D0A16" not in " ".join(change.labels)
    assert "0822455D0A16" in " ".join(change.lines)


def test_terminal_line_scopes_enter_the_line_first() -> None:
    assert _lines("line_vty", "exec_timeout", minutes="10") == ["line vty", "exec-timeout 10"]
    assert _lines("line_vty", "exec_timeout", "remove") == ["line vty", "no exec-timeout"]
    assert _lines("line_vty", "access_class", acl="mgmt", direction="in") == [
        "line vty",
        "access-class mgmt in",
    ]
    assert _lines("line_vty", "ipv6_access_class", "remove", acl="mgmt6", direction="in") == [
        "line vty",
        "no ipv6 access-class mgmt6 in",
    ]
    assert _lines("line_vty", "session_limit", sessions="8") == ["line vty", "session-limit 8"]
    assert _lines("line_console", "console_parity", parity="even") == [
        "line console",
        "parity even",
    ]
    assert _lines("line_console", "console_width", columns="80") == [
        "line console",
        "terminal width 80",
    ]
    assert _lines("mgmt0", "mgmt_arp_timeout", seconds="1800") == [
        "interface mgmt0",
        "ip arp timeout 1800",
    ]
    with pytest.raises(ValueError, match="5 to 8"):
        _lines("line_console", "console_databits", bits="9")


def test_dynamic_authorization_and_role_lines() -> None:
    enter = "aaa server radius dynamic-author"
    assert _lines("da_radius", "da_port", port="3799") == [enter, "port 3799"]
    assert _lines("da_radius", "da_server_key", keytype="0", key="k1") == [
        enter,
        "server-key 0 k1",
    ]
    assert _lines("da_radius", "da_client", host="192.0.2.5", vrf="", keytype="", key="") == [
        enter,
        "client 192.0.2.5",
    ]
    assert _lines(
        "da_radius", "da_client", host="192.0.2.5", vrf="management", keytype="7", key="0822"
    ) == [enter, "client 192.0.2.5 vrf management server-key 7 0822"]
    assert _lines("da_radius", "da_client", "remove", host="192.0.2.5", vrf="management") == [
        enter,
        "no client 192.0.2.5 vrf management",
    ]
    with pytest.raises(ValueError, match="both or neither"):
        _lines("da_radius", "da_client", host="192.0.2.5", vrf="", keytype="7", key="")
    assert _lines("role", "vlan_policy", ident={"name": "ops"}) == [
        "role name ops",
        "vlan policy deny",
    ]
    assert _lines("role", "vrf_policy", "remove", ident={"name": "ops"}) == [
        "role name ops",
        "no vrf policy deny",
    ]


def test_fabric_database_servers() -> None:
    ident = {"dbtype": "network", "ip": "192.0.2.7", "host": "", "port": "5222", "vrf": ""}
    change = build_system_settings_change("fabric_xmpp", "", "create", ident, {})
    assert change.lines == (
        "fabric database type network",
        "server protocol xmpp ip 192.0.2.7 port 5222",
    )
    assert _lines("fabric_xmpp", "db_jid", ident=ident, jid="db@example.net", key_type="yes") == [
        "fabric database type network",
        "server protocol xmpp ip 192.0.2.7 port 5222",
        "db-jid db@example.net key-type 1",
    ]
    assert (
        _lines(
            "fabric_xmpp",
            "user_jid",
            ident=ident,
            jid="u@example.net",
            passtype="0",
            password="pw1",
        )[-1]
        == "user-jid u@example.net password 0 pw1"
    )
    ldap = {"dbtype": "host", "ip": "", "host": "ldap.example.net", "port": "", "vrf": "management"}
    assert _lines(
        "fabric_ldap", "db_security_user", ident=ldap, user="svc", passtype="7", password="0822"
    ) == [
        "fabric database type host",
        "server protocol ldap host ldap.example.net vrf management",
        "db-security user svc password 7 0822",
    ]
    assert _lines("fabric_ldap", "db_table", "remove", ident=ldap, table="t1", key_type="")[-1] == (
        "no db-table t1"
    )
    radius = {"dbtype": "network", "group": "fabric-radius"}
    assert _lines("fabric_radius", "shared_secret", ident=radius, secret="s1", keytype="")[-2:] == [
        "server protocol radius group fabric-radius",
        "shared-secret s1",
    ]
    assert (
        _lines(
            "fabric_radius",
            "shared_secret",
            ident=radius,
            secret="s1",
            keytype="10",
            user="u",
            passtype="0",
            password="p",
        )[-1]
        == "shared-secret 10 s1 user u password 0 p"
    )
    delete = build_system_settings_change("fabric_radius", "", "delete", radius, {})
    assert delete.lines == (
        "fabric database type network",
        "no server protocol radius group fabric-radius",
    )
    with pytest.raises(ValueError, match="not both and not neither"):
        build_system_settings_change(
            "fabric_xmpp", "", "create", {**ident, "host": "x.example.net"}, {}
        )
    with pytest.raises(ValueError, match="not both and not neither"):
        build_system_settings_change("fabric_ldap", "", "create", {**ident, "ip": ""}, {})
    with pytest.raises(ValueError, match="all or none"):
        _lines("fabric_radius", "shared_secret", ident=radius, secret="s", keytype="", user="u")


def test_the_places_are_read_back_from_the_configuration() -> None:
    config = (
        "hostname x\n"
        "line vty\n"
        "  exec-timeout 15\n"
        "  access-class mgmt in\n"
        "line console\n"
        "  databits 8\n"
        "  parity none\n"
        "aaa server radius dynamic-author\n"
        "  port 3799\n"
        "role name ops\n"
        "  rule 1 permit read\n"
        "  vlan policy deny\n"
        "fabric database type network\n"
        "  server protocol xmpp ip 192.0.2.7 port 5222\n"
        "    db-jid db@example.net key-type 1\n"
        "  server protocol radius group g1\n"
        "    shared-secret 7 0822\n"
        "interface Ethernet1/1\n"
        "  exec-timeout 99\n"
    )
    places = {i.title: i for i in parse_system_settings(config).instances}
    vty = places["Terminal lines (SSH and Telnet sessions)"]
    assert vty.values["exec_timeout"] == {"minutes": "15"}
    assert vty.values["access_class"] == {"acl": "mgmt", "direction": "in"}
    assert places["Console line (the serial port)"].values["console_parity"] == {"parity": "none"}
    assert places["RADIUS dynamic authorization"].values["da_port"] == {"port": "3799"}
    assert places["Role ops"].values == {"vlan_policy": {}}
    xmpp = places["Fabric database XMPP server (network) ip 192.0.2.7 port 5222"]
    assert xmpp.ident == {"dbtype": "network", "ip": "192.0.2.7", "port": "5222"}
    assert xmpp.values["db_jid"] == {"jid": "db@example.net", "key_type": "key-type 1"}
    radius = places["Fabric database RADIUS server (network) group g1"]
    assert radius.ident == {"dbtype": "network", "group": "g1"}
    assert radius.values["shared_secret"] == {"keytype": "7", "secret": "0822"}


def test_a_place_with_nothing_set_is_not_listed() -> None:
    assert access_instances("hostname x\n") == ()
    assert access_instances(None) == ()
    assert fabric_instances("hostname x\n") == ()
    titles = [i.title for i in parse_system_settings("hostname x\n").instances]
    assert titles == ["Switch-wide settings"]


def test_the_lines_the_broad_role_refuses_need_the_stored_login() -> None:
    broad = SimpleNamespace(role_mode=ROLE_BROAD)
    stored = SimpleNamespace(role_mode=ROLE_STORED)
    assert SIGN_IN_KEYS >= {"aaa_rejected", "aaa_bypass", "radius_key_enc", "role_feature_group"}
    assert "ssh_idle" not in SIGN_IN_KEYS
    for scope, setting in (
        ("system", "aaa_rejected"),
        ("system", "radius_test_idle"),
        ("da_radius", "da_port"),
        ("role", "vlan_policy"),
    ):
        assert system_settings_needs(broad, scope, setting) == SIGN_IN_NEEDS_STORED_LOGIN
        assert system_settings_needs(stored, scope, setting) == ""
    for scope, setting in (("system", "ssh_idle"), ("line_vty", "exec_timeout")):
        assert system_settings_needs(broad, scope, setting) == ""


# ---- the SSH and certificates page ---------------------------------------------------


def _pki(scope: str, setting: str, action: str = "set", ident=None, **values: str) -> list[str]:
    return list(build_pki_change(scope, setting, action, ident or {}, values).lines)


def test_trustpoint_revocation_ocsp_and_crl() -> None:
    assert "ocsp crl none" in REVOCATION and "ocsp" in REVOCATION
    assert _pki("trustpoint", "revocation", ident={"name": "tp"}, how="ocsp crl") == [
        "crypto ca trustpoint tp",
        "revocation-check ocsp crl",
    ]
    assert _pki("trustpoint", "ocsp_url", ident={"name": "tp"}, url="http://ocsp.example.net") == [
        "crypto ca trustpoint tp",
        "ocsp url http://ocsp.example.net/",
    ]
    assert _pki("trustpoint", "ocsp_url", "remove", {"name": "tp"}, url="http://o.example.net") == [
        "crypto ca trustpoint tp",
        "no ocsp url http://o.example.net/",
    ]
    assert _pki("trustpoint", "delete_crl", ident={"name": "tp"}) == [
        "crypto ca trustpoint tp",
        "delete crl",
    ]


def test_certificate_lookups_requests_trust_pool_and_maps() -> None:
    assert _pki("checks", "lookup", where="both") == ["crypto ca lookup both"]
    assert _pki("checks", "lookup", "remove", where="both") == ["no crypto ca lookup both"]
    assert _pki("checks", "ldap") == ["crypto ca remote ldap"]
    assert _pki("checks", "ldap_group", group="g1") == ["crypto ca remote ldap server-group g1"]
    assert _pki("checks", "ldap_refresh", hours="12") == [
        "crypto ca remote ldap crl-refresh-time 12"
    ]
    assert _pki("checks", "crl_request", trustpoint="tp", file="bootflash:crl.der") == [
        "crypto ca crl request tp bootflash:crl.der"
    ]
    assert _pki("checks", "enroll", trustpoint="tp") == ["crypto ca enroll tp"]
    assert _pki("checks", "export", trustpoint="tp", file="bootflash:b.p12", password="pw1") == [
        "crypto ca export tp pkcs12 bootflash:b.p12 pw1"
    ]
    assert _pki("checks", "ssh_authorize") == ["crypto cert ssh-authorize"]
    assert _pki("checks", "ssh_authorize_map", account="svc", map1="m1", map2="m2") == [
        "crypto cert ssh-authorize svc map m1 m2"
    ]
    assert _pki("checks", "ssh_authorize_default", map1="m1", map2="") == [
        "crypto cert ssh-authorize default map m1"
    ]
    assert _pki("trustpool", "cabundle", url="https://example.net/ca.pem") == [
        "crypto ca trustpool policy",
        "cabundle url https://example.net/ca.pem",
    ]
    assert _pki("trustpool", "proxy", host="192.0.2.9", port="3128") == [
        "crypto ca trustpool policy",
        "http proxy server 192.0.2.9 port 3128",
    ]
    assert _pki("trustpool", "vrf", "remove", vrf="management") == [
        "crypto ca trustpool policy",
        "no vrf management",
    ]
    assert _pki("certmap", "", "create", {"name": "m1"}) == [
        "crypto certificatemap mapname m1",
        "filter",
    ]
    assert _pki("certmap", "filter_subject", ident={"name": "m1"}, value="CN=admin") == [
        "crypto certificatemap mapname m1",
        "filter",
        "filter subject-name CN=admin",
    ]
    assert _pki("certmap", "filter_email", ident={"name": "m1"}, value="a@example.net")[-1] == (
        "filter altname-email a@example.net"
    )
    assert _pki("certmap", "", "delete", {"name": "m1"}) == ["no crypto certificatemap mapname m1"]
    with pytest.raises(ValueError, match="cannot be removed"):
        _pki("checks", "enroll", "remove", trustpoint="tp")


def test_the_crypto_configuration_is_read_back() -> None:
    config = (
        "crypto ca lookup both\n"
        "crypto cert ssh-authorize default map m1\n"
        "crypto ca trustpool policy\n"
        "  cabundle url https://example.net/ca.pem\n"
        "crypto certificatemap mapname m1\n"
        "  filter subject-name CN=admin\n"
    )
    places = {i.scope: i for i in config_places(config)}
    assert places["checks"].values == {
        "lookup": {"where": "both"},
        "ssh_authorize_default": {"map1": "m1"},
    }
    assert places["trustpool"].values == {"cabundle": {"url": "https://example.net/ca.pem"}}
    assert places["certmap"].ident == {"name": "m1"}
    assert places["certmap"].values["filter_subject"] == {"value": "CN=admin"}
    assert config_places("") == () and config_places(None) == ()


# ---- the page, against the fake switch -------------------------------------------------


@pytest.fixture
def switch(logged_in: TestClient) -> FakeSwitch:
    return set_up(logged_in)


def _change(client: TestClient, confirm: bool = True, **fields: str):
    data = {"csrf": csrf(client), "scope": "system", **fields}
    if confirm:
        data["confirm"] = "yes"
    return client.post("/system-settings/change", data=data)


def test_a_management_line_is_sent_with_the_broad_role(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    done = _change(logged_in, setting="ssh_login_attempts", action="set", v_attempts="4")
    assert done.status_code == 200, text(done.text)
    assert switch.sys_lines == ["ssh login-attempts 4"]
    assert "ssh login-attempts 4" in text(logged_in.get("/system-settings").text)
    bad = _change(logged_in, setting="ssh_login_attempts", action="set", v_attempts="40")
    assert bad.status_code == 400 and "1 to 10" in text(bad.text)


def test_a_sign_in_line_asks_for_the_admin_login(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    fields = {"setting": "aaa_rejected", "action": "set"}
    values = {"v_attempts": "5", "v_seconds": "60", "v_ban": "300"}
    asked = _change(logged_in, **fields, **values)
    shown = text(asked.text)
    assert asked.status_code == 200 and "decides who may sign in" in shown
    assert "Switch admin password" in shown
    assert config_requests(switch) == []
    enable(logged_in, settings, switch, "stored")
    done = _change(logged_in, **fields, **values)
    assert done.status_code == 200, text(done.text)
    assert "aaa authentication rejected 5 in 60 ban 300" in switch.aaa_lines
    assert "admin" in switch.signed_in


def test_the_page_shows_the_new_places_and_forms(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    switch.sys_lines += ["line vty", "  exec-timeout 15", "role name ops", "  vlan policy deny"]
    shown = text(logged_in.get("/system-settings").text)
    for expected in (
        "SSH and Telnet",
        "NX-API",
        "Terminal lines (SSH and Telnet sessions)",
        "Console line (the serial port)",
        "RADIUS dynamic authorization",
        "Fabric database LDAP server",
        "Role ops",
    ):
        assert expected in shown, expected
    done = logged_in.post(
        "/system-settings/change",
        data={
            "csrf": csrf(logged_in),
            "scope": "line_vty",
            "setting": "exec_timeout",
            "action": "set",
            "v_minutes": "30",
        },
    )
    assert done.status_code == 200
    assert "line vty" in text(done.text) and "exec-timeout 30" in text(done.text)
    assert config_requests(switch) == []  # asked to confirm first, nothing sent
