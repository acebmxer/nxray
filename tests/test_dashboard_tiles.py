"""The Dashboard's health tiles (#149): CPU, memory, power draw, a temperature and
the ports up, each with the last 10 minutes as a trend line, in place of the
green status line."""

from __future__ import annotations

import copy
import re
import sqlite3
import time
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.charts import sparkline
from app.dashboard_tiles import HealthTile, health_tiles, percent_level, shown_sensor
from app.db import init_db, open_db
from app.history import CPU, PORT_IN, POWER, TEMPERATURE, TRAFFIC_IN, percent_text, record
from app.live import TRAIL_CHART_SECONDS, HealthFigures, PortFigures
from app.switch import (
    Dashboard,
    SystemInfo,
    parse_environment,
    parse_port_summary,
    parse_resources,
)
from tests.conftest import load_fixture
from tests.fake_switch import ADMIN_PASSWORD, FakeSwitch

# ---- the trend line ------------------------------------------------------------------


def _ys(svg: str) -> list[float]:
    path = re.search(r'class="chart-line [^"]+" d="([^"]+)"', svg)
    assert path, "no line"
    return [float(y) for y in re.findall(r"[ML][\d.]+,([\d.]+)", path.group(1))]


def _labels(svg: str) -> list[str]:
    return re.findall(r'class="chart-text[^"]*"[^>]*>([^<]+)<', svg)


def test_a_trend_line_needs_a_point() -> None:
    assert sparkline([], start=0, end=60, bucket=1, fmt=percent_text) is None
    lone = str(sparkline([(30.0, 5.0)], start=0, end=60, bucket=1, fmt=percent_text))
    assert 'class="chart-dot chart-dot-cap s0"' in lone


def test_a_trend_line_has_a_scale_from_zero_and_its_times() -> None:
    # A percentage on 0 to 100%: 10% near the bottom, 90% near the top (the plot is
    # drawn 200 high and stretched to the chart's box).
    points = [(0.0, 10.0), (30.0, 50.0), (60.0, 90.0)]
    moving = str(sparkline(points, start=0, end=60, bucket=30, fmt=percent_text, top=100))
    ys = _ys(moving)
    assert ys[0] == pytest.approx(180.0) and ys[-1] == pytest.approx(20.0)
    assert _labels(moving)[:3] == ["0%", "50%", "100%"]
    # Without a fixed top the scale reaches a round value above the highest
    # point, still from zero: 40.0 and 40.4 draw a nearly flat line, high up,
    # instead of magnifying the difference.
    calm = str(sparkline([(0.0, 40.0), (60.0, 40.4)], start=0, end=60, bucket=60, fmt=str))
    assert _labels(calm)[:3] == ["0.0", "25.0", "50.0"]
    assert abs(_ys(calm)[0] - _ys(calm)[1]) < 2 and _ys(calm)[0] < 100  # the top half
    # A highest point that is itself a round value does not lie on the top edge:
    # a steady 50 gets the scale 0 to 100, so the line runs through the middle.
    steady = str(sparkline([(0.0, 50.0), (60.0, 50.0)], start=0, end=60, bucket=60, fmt=str))
    assert _labels(steady)[:3] == ["0", "50", "100"]
    assert _ys(steady)[0] == pytest.approx(100.0)
    # The times of the last 10 minutes are written under the line.
    end = 1_700_000_400.0
    timed = str(
        sparkline([(end - 300, 1.0), (end, 2.0)], start=end - 600, end=end, bucket=300, fmt=str)
    )
    assert sum(":" in label for label in _labels(timed)) >= 2


def test_a_wider_tile_chart_writes_more_times_that_never_overlap() -> None:
    # The last 10 minutes, as on the Dashboard, at every alignment of the clock: the
    # narrow set has one or two times, the wide set two or three (3 minutes apart),
    # the very wide set three or four (2 minutes apart).
    end = 1_700_000_400.0
    for shift in range(0, 360, 20):
        svg = str(
            sparkline(
                [(end - 300, 1.0), (end, 2.0)],
                start=end - 600 + shift,
                end=end + shift,
                bucket=300,
                fmt=str,
            )
        )
        counts = {
            kind: len(re.findall(rf'class="chart-text spark-{kind}"', svg))
            for kind in ("narrow", "wide", "wider")
        }
        assert counts["narrow"] in (1, 2)
        assert counts["wide"] in (2, 3)
        assert counts["wider"] in (3, 4)


def test_a_trend_line_breaks_at_a_gap_and_escapes_its_label() -> None:
    points = [(0.0, 1.0), (1.0, 2.0), (50.0, 1.0), (51.0, 2.0)]
    svg = str(
        sparkline(points, start=0, end=60, bucket=1, fmt=str, colour="spark-warn", label="a <b>")
    )
    assert svg.count('class="chart-line spark-warn"') == 2
    assert 'aria-label="a &lt;b&gt;"' in svg


# ---- what each tile says ---------------------------------------------------------------


def test_cpu_and_memory_turn_amber_then_red() -> None:
    assert percent_level(None) == "unknown"
    assert percent_level(69.9) == "ok"
    assert percent_level(70) == "warn"
    assert percent_level(90) == "crit"


def _dashboard() -> Dashboard:
    return Dashboard(
        system=SystemInfo("nexus-lab", "N9K", "9.3(16)", "1 day", ""),
        environment=parse_environment(load_fixture("show_environment")),
        resources=parse_resources(load_fixture("show_system_resources")),
        ports=parse_port_summary(load_fixture("show_interface_brief")),
    )


def test_the_temperature_tile_shows_a_sensor_over_its_limit_before_the_hottest() -> None:
    sensors = _dashboard().environment.temperatures
    assert shown_sensor(sensors).name == "Davos"  # 57°C, the hottest, all OK
    warm = [replace(s, current_c=55) if s.name == "Exhaust" else s for s in sensors]
    assert shown_sensor(warm).name == "Exhaust"  # 55°C, above its minor limit of 50°C
    assert shown_sensor([replace(s, current_c=None) for s in sensors]) is None


@pytest.fixture
def db(tmp_path) -> sqlite3.Connection:
    path = tmp_path / "nxray.db"
    init_db(path)
    with open_db(path) as conn:
        yield conn


def _by_key(tiles: list[HealthTile]) -> dict[str, HealthTile]:
    return {tile.key: tile for tile in tiles}


def _health(cpu: float, power: float = 126.0, davos: float = 57.0) -> HealthFigures:
    return HealthFigures(cpu, 40.5, power, 50.0, (("Intake", 30.0), ("Davos", davos)))


def test_all_well_gives_five_calm_tiles(db: sqlite3.Connection) -> None:
    now = time.time()
    trail = [(now - 20 + 2 * i, _health(10.0 + i)) for i in range(10)]
    tiles = health_tiles(db, 1, _dashboard(), trail, [], now=now, floor=2)
    assert [tile.label for tile in tiles] == [
        "CPU",
        "Memory",
        "Power draw",
        "Temperature",
        "Ports up",
    ]
    found = _by_key(tiles)
    assert {tile.level for tile in tiles} == {"ok"}
    assert (found["cpu"].value, found["cpu"].detail) == ("10.3%", "Load 0.62 (1 min)")
    assert found["memory"].value == "40.5%"
    assert (found["power"].value, found["power"].detail) == ("126 W", "2 of 2 supplies OK")
    assert found["temperature"].value == "57°C"
    assert found["temperature"].detail == "Davos, the hottest sensor"
    assert (found["ports"].value, found["ports"].detail) == ("0", "of 54 Ethernet ports")
    # The trend line ends at the figure just read; hovering gives the window's range.
    assert 'class="chart-line spark-ok"' in str(found["cpu"].svg)
    assert found["cpu"].summary == "Last 10 minutes: lowest 10%, highest 19%"


def test_the_stored_minutes_fill_the_time_with_no_reading(db: sqlite3.Connection) -> None:
    now = time.time()
    start = now - TRAIL_CHART_SECONDS
    for minute in range(9):
        moment = start + 30 + 60 * minute
        record(
            db,
            1,
            moment,
            [(CPU, "", 50.0), (POWER, "", 200.0), (TEMPERATURE, "Davos", 60.0 + minute)],
        )
    found = _by_key(health_tiles(db, 1, _dashboard(), [], [], now=now, floor=2))
    assert found["cpu"].summary == "Last 10 minutes: lowest 10.3%, highest 50%"
    assert found["power"].summary == "Last 10 minutes: lowest 126 W, highest 200 W"
    assert found["temperature"].summary == "Last 10 minutes: lowest 57°C, highest 68°C"
    # One unbroken line through the stored minutes to the figure now.
    assert str(found["cpu"].svg).count('class="chart-line') == 1


def test_a_failed_supply_or_hot_sensor_turns_its_tile_red(db: sqlite3.Connection) -> None:
    body = copy.deepcopy(load_fixture("show_environment"))
    body["powersup"]["TABLE_psinfo"]["ROW_psinfo"][1]["ps_status"] = "Fail/Shutdown"
    for row in body["TABLE_tempinfo"]["ROW_tempinfo"]:
        if row["sensor"] == "CPU":
            row.update(curtemp="101", alarmstatus="Major Alarm")
    data = replace(_dashboard(), environment=parse_environment(body))
    found = _by_key(health_tiles(db, 1, data, [], [], now=time.time(), floor=2))
    assert (found["power"].level, found["power"].detail) == ("crit", "1 of 2 supplies OK")
    assert found["temperature"].level == "crit"
    assert found["temperature"].value == "101°C"
    assert found["temperature"].detail == "CPU, at or above its major limit of 100°C"
    assert 'class="chart-dot chart-dot-cap spark-crit"' in str(found["temperature"].svg)


def _one_supply_unplugged(mode: str, output: str = "  97.00 W") -> Dashboard:
    """The switch as read live on cisco-25gb with supply 2's cord out (#160)."""
    body = copy.deepcopy(load_fixture("show_environment"))
    rows = body["powersup"]["TABLE_psinfo"]["ROW_psinfo"]
    rows[1].update(actual_out="    0 W", actual_input="    0 W", tot_capa="    0 W")
    rows[1]["ps_status"] = "Shutdown"
    body["powersup"]["power_summary"].update(
        ps_redun_mode=mode, ps_oper_mode="Non-Redundant", tot_pow_out_actual_draw=output
    )
    return replace(_dashboard(), environment=parse_environment(body))


def test_an_unplugged_supply_is_no_fault_in_combined_mode(db: sqlite3.Connection) -> None:
    # The second spelling is how cisco-25gb words the mode (read live, 2026-12-17).
    for mode in ("Combined", "Non-Redundant(combined)"):
        data = _one_supply_unplugged(mode)
        found = _by_key(health_tiles(db, 1, data, [], [], now=time.time(), floor=2))
        assert (found["power"].level, found["power"].detail) == (
            "ok",
            "1 of 2 supplies in use, combined mode",
        )


def test_an_unplugged_supply_is_red_when_a_backup_is_expected(db: sqlite3.Connection) -> None:
    for mode in ("PS-Redundant", "InSrc-Redundant"):
        data = _one_supply_unplugged(mode)
        found = _by_key(health_tiles(db, 1, data, [], [], now=time.time(), floor=2))
        assert (found["power"].level, found["power"].detail) == ("crit", "1 of 2 supplies OK")


def test_combined_mode_still_shows_a_failure_or_too_little_power(db: sqlite3.Connection) -> None:
    # More drawn than the supply left can give.
    data = _one_supply_unplugged("Combined", output=" 700.00 W")
    found = _by_key(health_tiles(db, 1, data, [], [], now=time.time(), floor=2))
    assert found["power"].level == "crit"
    # A supply that failed is no unplugged one.
    data = _one_supply_unplugged("Combined")
    failed = replace(data.environment.power_supplies[1], status="Fail/Shutdown")
    env = replace(data.environment, power_supplies=[data.environment.power_supplies[0], failed])
    data = replace(data, environment=env)
    found = _by_key(health_tiles(db, 1, data, [], [], now=time.time(), floor=2))
    assert (found["power"].level, found["power"].detail) == ("crit", "1 of 2 supplies OK")


def test_a_figure_the_switch_did_not_give_is_unknown(db: sqlite3.Connection) -> None:
    data = _dashboard()
    data = replace(data, resources=replace(data.resources, cpu_used_percent=None))
    found = _by_key(health_tiles(db, 1, data, [], [], now=time.time(), floor=2))
    assert (found["cpu"].value, found["cpu"].level) == ("unknown", "unknown")
    assert found["cpu"].svg is None and found["cpu"].summary == ""


def _ports(up: int) -> dict[str, PortFigures]:
    return {f"Ethernet1/{n}": PortFigures(n <= up, 0, 0) for n in range(1, 55)}


def test_fewer_ports_up_than_earlier_turns_the_tile_amber(db: sqlite3.Connection) -> None:
    now = time.time()
    data = _dashboard()
    data = replace(data, ports=replace(data.ports, up=3, down=51))
    steady = [(now - 10 + 2 * i, _ports(3)) for i in range(5)]
    found = _by_key(health_tiles(db, 1, data, [], steady, now=now, floor=2))
    assert (found["ports"].value, found["ports"].level) == ("3", "ok")
    dropped = [(now - 60, _ports(5)), *steady]
    found = _by_key(health_tiles(db, 1, data, [], dropped, now=now, floor=2))
    assert found["ports"].level == "warn"
    assert found["ports"].detail == "of 54, down from 5 in the last 10 minutes"


def test_the_stored_minutes_count_the_ports_that_were_up(db: sqlite3.Connection) -> None:
    now = time.time()
    # A port's In is stored only while it is up: four ports five minutes ago.
    record(db, 1, now - 300, [(PORT_IN, f"Ethernet1/{n}", 1000.0) for n in range(1, 5)])
    data = _dashboard()
    data = replace(data, ports=replace(data.ports, up=3, down=51))
    found = _by_key(health_tiles(db, 1, data, [], [], now=now, floor=2))
    assert found["ports"].level == "warn"
    assert found["ports"].summary == "Last 10 minutes: lowest 3, highest 4"
    # A sample with no port's In stored had none up: 0, not a hole in the line.
    record(db, 1, now - 180, [(TRAFFIC_IN, "", 0.0)])
    found = _by_key(health_tiles(db, 1, data, [], [], now=now, floor=2))
    assert found["ports"].summary == "Last 10 minutes: lowest 0, highest 4"


# ---- on the page -----------------------------------------------------------------------


@pytest.fixture
def switch(logged_in: TestClient) -> FakeSwitch:
    fake = FakeSwitch()
    logged_in.app.state.nxapi_transport = fake.transport()  # type: ignore[attr-defined]
    csrf = re.search(r'name="csrf" value="([0-9a-f]+)"', logged_in.get("/switch").text)
    assert csrf
    response = logged_in.post(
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
    assert "NXray created the account" in response.text
    fake.requests.clear()
    return fake


def _tiles(page: str) -> str:
    """The row of tiles: from its start to the status line or Needs attention box."""
    row = page.split('<div class="health-tiles">')[1]
    return re.split(r'<p class="note health-status">|<div class="alert', row)[0]


def test_the_ports_strip_comes_first(logged_in: TestClient, switch: FakeSwitch) -> None:
    # #155: every port's state is the first thing on the Dashboard.
    page = logged_in.get("/").text
    assert page.index("faceplate-strip") < page.index("health-tiles")
    assert page.index("health-tiles") < page.index("traffic-heading")


def test_the_tiles_replace_the_green_line(logged_in: TestClient, switch: FakeSwitch) -> None:
    page = logged_in.get("/").text
    assert "alert-ok" not in page
    tiles = _tiles(page)
    assert tiles.count('<section class="tile tile-ok"') == 5
    for label in ("CPU", "Memory", "Power draw", "Temperature", "Ports up"):
        assert f'<h2 class="tile-label">{label}</h2>' in tiles
    assert '<p class="tile-value">126 W</p>' in tiles
    assert '<div class="spark"' in tiles
    # The tiles come first, above the traffic cards.
    assert page.index("health-tiles") < page.index("traffic-heading")
    # The refresh draws them too, so they move with the rest of the page.
    answer = logged_in.get("/live/dashboard").text
    assert _tiles(answer).count('<section class="tile tile-ok"') == 5


def test_a_hot_sensor_turns_its_tile_red_on_the_page(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    body = copy.deepcopy(load_fixture("show_environment"))
    for row in body["TABLE_tempinfo"]["ROW_tempinfo"]:
        if row["sensor"] == "Exhaust":
            row["curtemp"] = "55"
    switch.bodies["show environment"] = body
    tiles = _tiles(logged_in.get("/").text)
    assert '<section class="tile tile-warn"' in tiles
    assert "Exhaust, at or above its minor limit of 50°C" in tiles
