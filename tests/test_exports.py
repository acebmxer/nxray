"""The CSV downloads of the Ports page and the Neighbors page (issue #188), against a
pretend switch."""

from __future__ import annotations

import csv
import io
import re

import pytest
from fastapi.testclient import TestClient

from app.exports import csv_text
from tests.conftest import load_fixture
from tests.fake_switch import ADMIN_PASSWORD, FakeSwitch


@pytest.fixture
def switch(logged_in: TestClient) -> FakeSwitch:
    fake = FakeSwitch()
    logged_in.app.state.nxapi_transport = fake.transport()  # type: ignore[attr-defined]
    csrf = re.search(r'name="csrf" value="([0-9a-f]+)"', logged_in.get("/switch").text)
    assert csrf
    logged_in.post(
        "/switch/setup",
        data={
            "csrf": csrf.group(1),
            "host": "192.0.2.10",
            "port": "443",
            "admin_user": "admin",
            "admin_password": ADMIN_PASSWORD,
            "account_name": "nxray",
            "confirm_save": "yes",
        },
    )
    fake.requests.clear()
    return fake


def _rows(response) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(response.text)))


def test_csv_text_neutralises_formulas_and_keeps_numbers() -> None:
    out = csv_text(["a", "b", "c"], [["=1+1", -5, "plain"], ["", "-x", "@y"]])
    assert out.splitlines() == ["a,b,c", "'=1+1,-5,plain", ",'-x,'@y"]


def test_ports_csv(logged_in: TestClient, switch: FakeSwitch) -> None:
    interfaces = load_fixture("show_interface")
    for row in interfaces["TABLE_interface"]["ROW_interface"]:
        if row["interface"] == "Ethernet1/3":
            row.update(
                {
                    "state": "up",
                    "eth_speed": "25 Gb/s",
                    "desc": "=cmd()",
                    "eth_inrate1_bits": "12500000",
                    "eth_inerr": "4",
                }
            )
    switch.bodies["show interface"] = interfaces
    response = logged_in.get("/ports.csv")
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.headers["content-disposition"] == 'attachment; filename="nxray-ports.csv"'
    rows = _rows(response)
    assert len(rows) == 54
    port = next(row for row in rows if row["port"] == "Ethernet1/3")
    assert port["state"] == "up" and port["in_bits_per_second"] == "12500000"
    assert port["errors"] == "4"
    assert port["description"] == "'=cmd()"
    # The filter narrows it like the page.
    assert [r["port"] for r in _rows(logged_in.get("/ports.csv?show=up"))] == ["Ethernet1/3"]
    assert len(_rows(logged_in.get("/ports.csv?show=nonsense"))) == 54


def test_neighbor_tables_csv(logged_in: TestClient, switch: FakeSwitch) -> None:
    macs = logged_in.get("/neighbors/macs.csv")
    assert macs.status_code == 200
    assert macs.headers["content-disposition"] == 'attachment; filename="nxray-mac-table.csv"'
    mac_rows = _rows(macs)
    assert mac_rows and set(mac_rows[0]) == {"mac_address", "vlan", "type", "port", "maker"}
    # The page's own search narrows the download.
    one_vlan = mac_rows[0]["vlan"]
    narrowed = _rows(logged_in.get(f"/neighbors/macs.csv?q={one_vlan}"))
    assert narrowed and all(row["vlan"] == one_vlan for row in narrowed)

    arp = logged_in.get("/neighbors/arp.csv")
    assert arp.headers["content-disposition"] == 'attachment; filename="nxray-arp.csv"'
    assert _rows(arp) and "ipv4_address" in _rows(arp)[0]

    devices = logged_in.get("/neighbors/devices.csv")
    assert devices.headers["content-disposition"] == 'attachment; filename="nxray-neighbors.csv"'
    assert _rows(devices) and _rows(devices)[0]["protocol"] == "CDP"


def test_the_pages_offer_the_downloads(logged_in: TestClient, switch: FakeSwitch) -> None:
    assert 'href="/ports.csv?show=all"' in logged_in.get("/ports").text
    page = logged_in.get("/neighbors").text
    for link in ("/neighbors/macs.csv?q=", "/neighbors/arp.csv", "/neighbors/devices.csv"):
        assert f'href="{link}"' in page


def test_downloads_need_a_sign_in_and_a_switch(logged_in: TestClient) -> None:
    for path in ("/ports.csv", "/neighbors/macs.csv", "/neighbors/arp.csv"):
        response = logged_in.get(path)
        assert response.status_code == 502
        assert "text/plain" in response.headers["content-type"]
    logged_in.cookies.clear()
    for path in (
        "/ports.csv",
        "/neighbors/macs.csv",
        "/neighbors/arp.csv",
        "/neighbors/devices.csv",
    ):
        assert logged_in.get(path).status_code == 303
