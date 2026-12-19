"""History: what a sample stores, how it is read back, and the pages that draw it."""

from __future__ import annotations

import dataclasses
import re
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from app import history
from app.config import Settings
from app.db import init_db, open_db
from app.ports import parse_ports
from app.switch import parse_environment, parse_resources
from tests.conftest import load_fixture
from tests.fake_switch import ADMIN_PASSWORD, FakeSwitch

HOUR = 3600


def _parsed(errors_on_3: int = 0, up: tuple[str, ...] = ("Ethernet1/3",)):
    interfaces = load_fixture("show_interface")
    for row in interfaces["TABLE_interface"]["ROW_interface"]:
        if row["interface"] in up:
            row.update(
                {
                    "state": "up",
                    "eth_inrate1_bits": "8000000",
                    "eth_outrate1_bits": "2000000",
                    "eth_inerr": str(errors_on_3),
                }
            )
    return (
        parse_environment(load_fixture("show_environment")),
        parse_resources(load_fixture("show_system_resources")),
        parse_ports(interfaces, {}, {}),
    )


def _by_metric(rows):
    found: dict[str, list[tuple[str, float]]] = {}
    for metric, item, value in rows:
        found.setdefault(metric, []).append((item, value))
    return found


def test_a_sample_holds_every_kind_of_number() -> None:
    rows, _ = history.build_rows(*_parsed(), {})
    found = _by_metric(rows)
    for metric in (
        history.TEMPERATURE,
        history.CPU,
        history.MEMORY,
        history.POWER,
        history.FAN,
        history.TRAFFIC_IN,
        history.TRAFFIC_OUT,
    ):
        assert metric in found, metric
    assert [item for item, _ in found[history.TEMPERATURE]]  # named by sensor


def test_only_ports_that_are_up_get_traffic_rows() -> None:
    rows, _ = history.build_rows(*_parsed(), {})
    found = _by_metric(rows)
    assert found[history.PORT_IN] == [("Ethernet1/3", 8_000_000.0)]
    assert found[history.PORT_OUT] == [("Ethernet1/3", 2_000_000.0)]


def test_total_traffic_adds_up_every_port() -> None:
    rows, _ = history.build_rows(*_parsed(up=("Ethernet1/3", "Ethernet1/4")), {})
    found = _by_metric(rows)
    assert found[history.TRAFFIC_IN] == [("", 16_000_000.0)]
    assert found[history.TRAFFIC_OUT] == [("", 4_000_000.0)]


def test_errors_are_stored_as_the_increase_since_the_last_sample() -> None:
    _, totals = history.build_rows(*_parsed(errors_on_3=4), {})
    assert totals["Ethernet1/3"] == 4
    rows, totals = history.build_rows(*_parsed(errors_on_3=9), totals)
    assert _by_metric(rows)[history.PORT_ERRORS] == [("Ethernet1/3", 5.0)]
    assert totals["Ethernet1/3"] == 9


def test_the_first_sample_stores_no_errors_for_want_of_a_baseline() -> None:
    rows, _ = history.build_rows(*_parsed(errors_on_3=40), {})
    assert history.PORT_ERRORS not in _by_metric(rows)


def test_no_new_errors_and_cleared_counters_store_nothing() -> None:
    _, totals = history.build_rows(*_parsed(errors_on_3=9), {})
    same, _ = history.build_rows(*_parsed(errors_on_3=9), totals)
    cleared, _ = history.build_rows(*_parsed(errors_on_3=2), totals)
    assert history.PORT_ERRORS not in _by_metric(same)
    assert history.PORT_ERRORS not in _by_metric(cleared)


def test_rows_older_than_thirty_days_are_deleted(settings: Settings) -> None:
    init_db(settings.db_path)
    now = 1_700_000_000.0
    with open_db(settings.db_path) as conn:
        history.record(conn, 1, now - 31 * 86400, [(history.CPU, "", 1.0)])
        history.record(conn, 1, now - 29 * 86400, [(history.CPU, "", 2.0)])
        assert history.purge(conn, now) == 1
        left = conn.execute("SELECT value FROM history").fetchall()
    assert [row["value"] for row in left] == [2.0]


def test_read_series_averages_each_bucket(settings: Settings) -> None:
    init_db(settings.db_path)
    start = 1_700_000_000.0
    with open_db(settings.db_path) as conn:
        for offset, value in ((10, 10.0), (20, 30.0), (70, 50.0)):
            history.record(conn, 1, start + offset, [(history.CPU, "", value)])
        series = history.read_series(conn, 1, history.CPU, start=start, end=start + 120, bucket=60)
    assert series[""] == [(start + 30, 20.0), (start + 90, 50.0)]


def test_read_series_can_add_each_bucket_up(settings: Settings) -> None:
    init_db(settings.db_path)
    start = 1_700_000_000.0
    with open_db(settings.db_path) as conn:
        for offset in (10, 20):
            history.record(conn, 1, start + offset, [(history.PORT_ERRORS, "Ethernet1/3", 3.0)])
        history.record(conn, 1, start + 20, [(history.PORT_ERRORS, "Ethernet1/4", 7.0)])
        series = history.read_series(
            conn,
            1,
            history.PORT_ERRORS,
            start=start,
            end=start + 60,
            bucket=60,
            item="Ethernet1/3",
            total=True,
        )
    assert series == {"Ethernet1/3": [(start + 30, 6.0)]}


def test_missing_buckets_are_filled_with_zero() -> None:
    filled = history.fill_zeros([(150.0, 4.0)], 0, 300, 60)
    assert [value for _, value in filled] == [0.0, 0.0, 4.0, 0.0, 0.0]


def test_a_long_range_is_averaged_into_at_most_500_points() -> None:
    assert history.bucket_seconds(HOUR) == 60
    assert history.bucket_seconds(30 * 86400) * history.MAX_POINTS >= 30 * 86400
    assert history.bucket_seconds(30 * 86400) > 60


def test_an_unknown_range_falls_back_to_the_default() -> None:
    assert history.range_key("7d") == "7d"
    assert history.range_key("forever") == history.DEFAULT_RANGE
    assert history.range_key(None) == history.DEFAULT_RANGE


# ---- the sampler, against the pretend switch ----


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


def _rows(settings: Settings) -> list[tuple[str, str, float]]:
    with open_db(settings.db_path) as conn:
        return [
            (row["metric"], row["item"], row["value"])
            for row in conn.execute("SELECT metric, item, value FROM history")
        ]


def test_the_sampler_stores_one_sample_with_four_requests(
    settings: Settings, switch: FakeSwitch
) -> None:
    sampler = history.Sampler(settings, switch.transport)
    assert sampler.sample_once() is None
    # All four commands in one NX-API request, the running configuration (#185), then the
    # tables and the neighbor list that show what changed on the switch (#186).
    assert len(switch.requests) == 4
    assert switch.requests[0][0] == "show environment"
    assert {metric for metric, _, _ in _rows(settings)} >= {history.CPU, history.TEMPERATURE}


def test_the_sampler_does_nothing_without_a_switch(
    settings: Settings, logged_in: TestClient
) -> None:
    assert history.Sampler(settings).sample_once() is None
    assert _rows(settings) == []


def test_the_sampler_leaves_the_switch_alone_while_a_role_is_applied(
    settings: Settings, switch: FakeSwitch
) -> None:
    with open_db(settings.db_path) as conn:
        conn.execute("UPDATE switch_connection SET paused_until = ?", (time.time() + 600,))
        conn.commit()
    assert history.Sampler(settings, switch.transport).sample_once() is None
    assert switch.requests == []
    assert _rows(settings) == []


def test_an_unreachable_switch_is_reported_and_nothing_is_stored(
    settings: Settings, switch: FakeSwitch
) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    sampler = history.Sampler(settings, lambda: httpx.MockTransport(refuse))
    message = sampler.sample_once()
    assert message and "192.0.2.10" in message
    assert _rows(settings) == []


def test_a_failed_sample_keeps_the_error_baseline(settings: Settings, switch: FakeSwitch) -> None:
    sampler = history.Sampler(settings, switch.transport)
    sampler.sample_once()
    before = dict(sampler._errors[1])
    assert before

    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    sampler._transport = lambda: httpx.MockTransport(refuse)
    assert sampler.sample_once()
    assert sampler._errors[1] == before


def test_history_off_starts_no_thread(settings: Settings) -> None:
    assert history.start_sampler(settings, lambda: None) is None


def test_the_thread_takes_a_sample_and_stops_when_told(
    settings: Settings, switch: FakeSwitch
) -> None:
    fast = dataclasses.replace(settings, history_interval=10)
    stop = history.start_sampler(fast, switch.transport)
    assert stop is not None
    try:
        deadline = time.time() + 5
        while not _rows(settings) and time.time() < deadline:
            time.sleep(0.05)
        assert _rows(settings)
    finally:
        stop.set()


def test_a_switch_asked_for_is_read_at_once(settings: Settings, switch: FakeSwitch) -> None:
    """A syslog line or a trap asks the sampler for a read ahead of the regular one (#189)."""
    slow = dataclasses.replace(settings, history_interval=3600)
    rereads = history.RereadQueue()
    stop = history.start_sampler(slow, switch.transport, rereads=rereads)
    assert stop is not None
    try:
        deadline = time.time() + 5
        while not _rows(settings) and time.time() < deadline:
            time.sleep(0.05)
        first = len(_rows(settings))
        assert first, "the first sample was not taken"
        rereads.request(1)
        deadline = time.time() + 5
        while len(_rows(settings)) == first and time.time() < deadline:
            time.sleep(0.05)
        assert len(_rows(settings)) > first, "the asked-for read was not taken"
    finally:
        stop.set()


def test_the_queue_gives_each_switch_once_and_times_out_empty() -> None:
    queue = history.RereadQueue()
    assert queue.wait(0.01) == set()
    queue.request(2)
    queue.request(2)
    queue.request(5)
    assert queue.wait(1) == {2, 5}
    assert queue.wait(0.01) == set()


# ---- the pages ----


def test_the_history_page_says_so_without_a_switch(logged_in: TestClient) -> None:
    body = logged_in.get("/history").text
    assert "No switch connected yet" in body


def test_the_history_page_has_a_chart_for_each_recorded_kind(
    settings: Settings, logged_in: TestClient, switch: FakeSwitch
) -> None:
    now = time.time()
    with open_db(settings.db_path) as conn:
        for minute in range(30):
            rows, _ = history.build_rows(*_parsed(), {})
            history.record(conn, 1, now - minute * 60, rows)
    body = logged_in.get("/history").text
    for title in ("Temperatures", "CPU and memory", "Power draw", "Fan speed", "Traffic through"):
        assert title in body
    assert body.count('<svg class="chart"') == 5
    assert "History is turned off" in body  # the test settings switch the sampler off


def test_the_range_links_pick_the_range_and_a_bad_one_is_ignored(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    page = logged_in.get("/history?range=7d").text
    assert re.search(r'filter filter-on" href="/history\?range=7d"', page)
    fallback = logged_in.get("/history?range=forever").text
    assert re.search(r'filter filter-on" href="/history\?range=24h"', fallback)


def test_a_range_with_no_rows_says_there_is_no_data(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    body = logged_in.get("/history?range=24h").text
    assert "No data in this range yet." in body
    assert '<svg class="chart"' not in body


def test_the_port_page_draws_that_ports_traffic_and_errors(
    settings: Settings, logged_in: TestClient, switch: FakeSwitch
) -> None:
    now = time.time()
    with open_db(settings.db_path) as conn:
        for minute in range(30):
            rows, _ = history.build_rows(*_parsed(), {})
            history.record(conn, 1, now - minute * 60, rows)
        history.record(conn, 1, now - 120, [(history.PORT_ERRORS, "Ethernet1/3", 4.0)])
    page = logged_in.get("/ports/detail?name=Ethernet1/3&range=6h").text
    assert "Traffic over time" in page
    assert "Errors and discards over time" in page
    assert page.count('<svg class="chart"') == 2
    assert "4 in this range" in page
    assert re.search(r'filter filter-on" href="/ports/detail\?name=Ethernet1/3&amp;range=6h"', page)


def test_a_port_with_no_errors_says_so(
    settings: Settings, logged_in: TestClient, switch: FakeSwitch
) -> None:
    page = logged_in.get("/ports/detail?name=Ethernet1/3").text
    assert "No errors were recorded for this port in this range." in page


def test_numbers_in_the_legend_have_at_most_one_decimal() -> None:
    assert history._degrees(45.5591) == "45.6°C"
    assert history.percent_text(5.88) == "5.9%"
    assert history._watts(150.0) == "150 W"


def test_axis_rates_drop_a_needless_decimal() -> None:
    assert history.rate_text(500_000_000) == "500 Mb/s"
    assert history.rate_text(1_500_000_000) == "1.5 Gb/s"


# ---- each VLAN's traffic, estimated from its access ports ----


def _parsed_with_vlans(up: dict[str, tuple[str, int, int]]):
    """The recorded sample with ports up as {port: (VLAN, in, out)}."""
    interfaces = load_fixture("show_interface")
    for row in interfaces["TABLE_interface"]["ROW_interface"]:
        if row["interface"] in up:
            _, inward, outward = up[row["interface"]]
            row.update(state="up", eth_inrate1_bits=str(inward), eth_outrate1_bits=str(outward))
    statuses = load_fixture("show_interface_status")
    for row in statuses["TABLE_interface"]["ROW_interface"]:
        if row["interface"] in up:
            row["vlan"] = up[row["interface"]][0]
    return (
        parse_environment(load_fixture("show_environment")),
        parse_resources(load_fixture("show_system_resources")),
        parse_ports(interfaces, statuses, {}),
    )


def test_a_sample_adds_up_each_vlans_access_ports() -> None:
    data = _parsed_with_vlans(
        {
            "Ethernet1/1": ("10", 100, 10),
            "Ethernet1/2": ("10", 200, 20),
            "Ethernet1/3": ("20", 5, 6),
        }
    )
    found = _by_metric(history.build_rows(*data, {})[0])
    assert found[history.VLAN_IN] == [("10", 300.0), ("20", 5.0)]
    assert found[history.VLAN_OUT] == [("10", 30.0), ("20", 6.0)]


def test_the_sampler_reads_each_ports_vlan(settings: Settings, switch: FakeSwitch) -> None:
    sampler = history.Sampler(settings, switch.transport)
    assert sampler.sample_once() is None
    sent = switch.requests[0]
    assert "show interface status" in str(sent)


def _record_vlans(settings: Settings, now: float, vlans: dict[str, tuple[float, float]]) -> None:
    with open_db(settings.db_path) as conn:
        for minute in range(10):
            rows = [(history.CPU, "", 1.0)]
            for vlan, (inward, outward) in vlans.items():
                rows += [(history.VLAN_IN, vlan, inward), (history.VLAN_OUT, vlan, outward)]
            history.record(conn, 1, now - minute * 60, rows)


def test_vlan_charts_draw_both_directions_in_the_same_colours(settings: Settings) -> None:
    init_db(settings.db_path)
    now = time.time()
    _record_vlans(settings, now, {"10": (1000.0, 0.0), "20": (0.0, 2000.0)})
    with open_db(settings.db_path) as conn:
        sent, received = history.vlan_charts(conn, 1, "1h", now)
    assert sent.anchor == "vlan-traffic"
    for chart in (sent, received):
        assert chart.svg is not None
        assert [(entry.label, entry.colour) for entry in chart.legend] == [
            ("VLAN 10", 0),
            ("VLAN 20", 1),
        ]
        assert "An estimate" in chart.note and "not drawn" not in chart.note


def test_vlan_charts_draw_only_the_busiest(settings: Settings) -> None:
    init_db(settings.db_path)
    now = time.time()
    vlans = {str(vlan): (float(vlan), 0.0) for vlan in range(1, history.MAX_VLAN_LINES + 3)}
    _record_vlans(settings, now, vlans)
    with open_db(settings.db_path) as conn:
        sent, _ = history.vlan_charts(conn, 1, "1h", now)
    labels = [entry.label for entry in sent.legend]
    assert len(labels) == history.MAX_VLAN_LINES
    assert "VLAN 1" not in labels and "VLAN 2" not in labels  # the quietest two
    assert "2 quieter VLANs are not drawn." in sent.note


def test_vlan_charts_say_when_nothing_was_recorded(settings: Settings) -> None:
    init_db(settings.db_path)
    with open_db(settings.db_path) as conn:
        charts = history.vlan_charts(conn, 1, "24h", time.time())
    assert all(chart.svg is None for chart in charts)
    assert "access ports is up" in charts[0].empty


def test_latest_vlan_traffic_is_the_newest_sample(settings: Settings) -> None:
    init_db(settings.db_path)
    now = time.time()
    with open_db(settings.db_path) as conn:
        history.record(conn, 1, now - 120, [(history.VLAN_IN, "10", 5.0)])
        history.record(
            conn,
            1,
            now - 60,
            [(history.CPU, "", 1.0), (history.VLAN_IN, "20", 7.0), (history.VLAN_OUT, "20", 8.0)],
        )
        # VLAN 10 had no access port up in the newest sample, so it is not given.
        assert history.latest_vlan_traffic(conn, 1, now=now, max_age=180) == {20: (7.0, 8.0)}
        # An old sample is not shown as today's.
        assert history.latest_vlan_traffic(conn, 1, now=now, max_age=30) == {}
        assert history.latest_vlan_traffic(conn, 2, now=now, max_age=180) == {}


def test_the_history_page_draws_each_vlans_traffic(
    settings: Settings, logged_in: TestClient, switch: FakeSwitch
) -> None:
    _record_vlans(settings, time.time(), {"10": (1000.0, 500.0)})
    body = logged_in.get("/history").text
    assert 'id="vlan-traffic"' in body
    assert "Traffic per VLAN: sent by its devices" in body
    assert "Traffic per VLAN: sent to its devices" in body


def test_the_vlans_page_shows_each_vlans_traffic_now(
    settings: Settings, logged_in: TestClient, switch: FakeSwitch
) -> None:
    logged_in.app.state.settings = dataclasses.replace(settings, history_interval=60)  # type: ignore[attr-defined]
    with open_db(settings.db_path) as conn:
        history.record(
            conn,
            1,
            time.time() - 30,
            [(history.VLAN_IN, "1", 8_000_000.0), (history.VLAN_OUT, "1", 2_000_000.0)],
        )
    body = logged_in.get("/vlans").text
    assert "Traffic now" in body
    assert "8.0 Mb/s in, 2.0 Mb/s out" in body
    assert "last history sample" in body


def test_the_vlans_page_shows_no_traffic_with_history_off(
    settings: Settings, logged_in: TestClient, switch: FakeSwitch
) -> None:
    with open_db(settings.db_path) as conn:
        history.record(conn, 1, time.time() - 30, [(history.VLAN_IN, "1", 8_000_000.0)])
    body = logged_in.get("/vlans").text
    assert "8.0 Mb/s in" not in body
    assert "history, which is turned off" in body


def test_the_sampler_tells_the_sflow_collector_each_ports_vlan(
    settings: Settings, switch: FakeSwitch
) -> None:
    from app.sflow import SflowCollector

    collector = SflowCollector()
    sampler = history.Sampler(settings, switch.transport, sflow_collector=collector)
    assert sampler.sample_once() is None
    assert collector._port_vlans == {}  # not listening: no extra request
    collector.listening_port = 6343
    assert sampler.sample_once() is None
    assert collector._port_vlans[1]  # ifIndex -> VLAN for the switch's ports


def _counted(in_bytes: int, out_bytes: int):
    """A sample's figures with Ethernet1/3 up, its byte counters at the given
    totals and the switch's own 30-second averages at 8 and 2 Mb/s."""
    environment, resources, ports = _parsed()
    return (
        environment,
        resources,
        [
            dataclasses.replace(port, in_bytes=in_bytes, out_bytes=out_bytes)
            if port.name == "Ethernet1/3"
            else port
            for port in ports
        ],
    )


def _stored_port(settings: Settings, metric: str) -> list[float]:
    with open_db(settings.db_path) as conn:
        return [
            row["value"]
            for row in conn.execute(
                "SELECT value FROM history WHERE metric = ? AND item = 'Ethernet1/3' ORDER BY ts",
                (metric,),
            )
        ]


def test_a_stored_minute_counts_every_byte_since_the_sample_before(
    settings: Settings, switch: FakeSwitch, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The switch's 30-second average misses a burst that ended more than 30
    # seconds before the sample; the byte counters do not (issue #109).
    readings = iter(
        [
            _counted(0, 0),
            _counted(750_000_000, 75_000_000),  # 100 Mb/s in, 10 Mb/s out over 60 s
            _counted(1_500_000_000, 150_000_000),  # read after a 10-minute pause
        ]
    )
    monkeypatch.setattr(history, "_read", lambda client: next(readings))
    sampler = history.Sampler(settings, switch.transport)
    for moment in (1_000.0, 1_060.0, 1_660.0):
        assert sampler.sample_switch(1, now=moment) is None
    # First sample: nothing to measure from, so the switch's own figure. After a
    # pause of more than two intervals, the same.
    assert _stored_port(settings, history.PORT_IN) == [8_000_000, 100_000_000, 8_000_000]
    assert _stored_port(settings, history.PORT_OUT) == [2_000_000, 10_000_000, 2_000_000]
