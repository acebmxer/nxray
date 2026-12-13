"""#152: the Dashboard's temperatures and power drawn as headroom bars, and its
Switch card without the facts the top bar already shows."""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from app.dashboard_headroom import power_bars, supply_bar, temperature_bar, temperature_bars
from app.switch import Environment, PowerSupply, TempSensor, parse_environment
from tests.conftest import load_fixture
from tests.fake_switch import FakeSwitch
from tests.test_dashboard import (
    _environment,
    _text,
    switch,  # noqa: F401 - the pytest fixture the page tests use
)


def _sensor(now: int | None, minor: int | None = 80, major: int | None = 90) -> TempSensor:
    return TempSensor("1", "Intake", now, minor, major, "Ok")


def test_the_recorded_switch_reports_its_total_output_and_usable_capacity() -> None:
    env = parse_environment(load_fixture("show_environment"))
    assert env.total_draw_w == 126
    assert env.total_output_w == 90
    assert env.total_capacity_w == 650  # PS-Redundant: one supply's worth


def test_a_cool_sensor_shows_the_room_left_below_its_minor_limit() -> None:
    bar = temperature_bar(_sensor(30))
    assert bar.value == "30°C" and bar.level == "ok" and bar.status == "OK"
    assert bar.room == "50° below the minor limit of 80°C"
    # 0°C to 15 % past the major limit: 90 + 14 = 104.
    assert bar.fill == round(30 * 100 / 104, 1)
    assert [(mark.level, mark.label) for mark in bar.marks] == [
        ("warn", "minor limit 80°C"),
        ("crit", "major limit 90°C"),
    ]
    assert bar.marks[0].at < bar.marks[1].at < 100
    assert bar.title == "Intake: 30°C now, minor limit 80°C, major limit 90°C"


def test_a_hot_sensor_says_how_far_past_each_limit_it_is() -> None:
    warm = temperature_bar(_sensor(84))
    assert warm.level == "warn" and warm.status == "Above minor"
    assert warm.room == "4° over the minor limit of 80°C, 6° below the major limit"
    hot = temperature_bar(_sensor(97))
    assert hot.level == "crit" and hot.status == "Above major"
    assert hot.room == "7° over the major limit of 90°C"
    assert hot.fill is not None and hot.fill < 100  # still inside the bar


def test_a_sensor_without_a_reading_or_limits() -> None:
    blank = temperature_bar(_sensor(None))
    assert blank.fill is None and blank.value == "unknown" and blank.room == ""
    bare = temperature_bar(_sensor(40, None, None))
    assert bare.marks == () and bare.room == "The switch gives no limits for this sensor"


def test_each_supply_and_the_total_are_set_against_their_capacity() -> None:
    bars = power_bars(parse_environment(load_fixture("show_environment")))
    assert [(bar.name, bar.value, bar.room, bar.status) for bar in bars] == [
        ("Supply 1", "24 W of 650 W", "626 W to spare", "OK"),
        ("Supply 2", "66 W of 650 W", "584 W to spare", "OK"),
        ("All supplies", "90 W of 650 W", "560 W to spare", ""),
    ]
    assert bars[0].title == "Supply 1, NXA-PAC-650W-PE: 24 W out, 43 W in, capacity 650 W"
    assert bars[2].title == "All supplies: 90 W out, 126 W in, 650 W usable in PS-Redundant mode"


def test_a_failed_supply_is_red_with_the_switchs_own_word() -> None:
    bar = supply_bar(PowerSupply("2", "NXA-PAC-650W-PE", 0, 0, 650, "Fail/Shutdown"))
    assert bar.level == "crit" and bar.status == "Fail/Shutdown"


def test_no_supplies_means_no_power_bars() -> None:
    env = Environment([], [], None, [], "", None, 90, 650)
    assert power_bars(env) == [] and temperature_bars(env) == []


def test_the_dashboard_draws_the_bars_and_keeps_every_figure(
    logged_in: TestClient,
    switch: FakeSwitch,  # noqa: F811 - the fixture imported above
) -> None:
    html = logged_in.get("/").text
    temperatures = html.split('id="temperatures"')[1].split("</section>")[0]
    assert temperatures.count('<div class="headroom-row"') == len(
        load_fixture("show_environment")["TABLE_tempinfo"]["ROW_tempinfo"]
    )
    assert 'title="Intake: 30°C now, minor limit 80°C, major limit 90°C"' in temperatures
    assert "50° below the minor limit of 80°C" in _text(temperatures)
    # The full table is still there, folded away.
    assert "<summary>All figures</summary>" in temperatures
    assert "Intake 30°C 80°C 90°C OK" in _text(temperatures)

    power = html.split('id="power"')[1].split("</section>")[0]
    text = _text(power)
    assert "Supply 1 24 W of 650 W 626 W to spare OK" in text
    assert "All supplies 90 W of 650 W 560 W to spare" in text
    assert "what the switch can count on in its PS-Redundant mode" in text
    assert "Total draw 126 W from the mains" in text and "Usable capacity 650 W" in text
    # No inline style: the Content-Security-Policy refuses it.
    assert 'style="' not in temperatures and 'style="' not in power


def test_the_switch_card_leaves_the_top_bar_facts_out(
    logged_in: TestClient,
    switch: FakeSwitch,  # noqa: F811 - the fixture imported above
) -> None:
    html = logged_in.get("/").text
    card = html.split('<h2 class="card-title">Switch</h2>')[1].split("</section>")[0]
    text = _text(card)
    assert "Up for" in text and "23 minutes" in text and "Module PowerCycled" in text
    for fact in ("Hostname", "nexus-lab", "Model", "NX-OS", "9.3(16)"):
        assert fact not in text, fact
    # They are still on the page, in the top bar.
    strip = html.split('<header class="strip">')[1].split("</header>")[0]
    assert "nexus-lab" in strip and "9.3(16)" in strip


def test_a_hot_sensor_is_drawn_red(
    logged_in: TestClient,
    switch: FakeSwitch,  # noqa: F811 - the fixture imported above
) -> None:
    switch.bodies["show environment"] = _environment(
        CPU={"curtemp": "101", "alarmstatus": "Major Alarm"}
    )
    temperatures = logged_in.get("/").text.split('id="temperatures"')[1].split("</section>")[0]
    assert re.search(r'class="headroom-bar headroom-crit"[^>]*aria-label="CPU: 101°C', temperatures)
    assert "1° over the major limit of 100°C" in _text(temperatures)


def test_the_refresh_draws_the_bars_too(
    logged_in: TestClient,
    switch: FakeSwitch,  # noqa: F811 - the fixture imported above
) -> None:
    logged_in.get("/")
    answer = logged_in.get("/live/dashboard").text
    assert 'id="temperatures"' in answer and "headroom-row" in answer
