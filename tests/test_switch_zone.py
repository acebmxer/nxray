"""The switch's zone lines worked out from a zone name (app/switch_zone.py)."""

from __future__ import annotations

import pytest

from app.switch_zone import SummerRule, SwitchZone, zone_for_switch


def test_utc_is_the_switchs_default_with_no_summer_time() -> None:
    assert zone_for_switch("UTC", 2026) == SwitchZone("UTC", 0, 0, None)


def test_a_us_zone_gets_the_us_rule() -> None:
    assert zone_for_switch("America/New_York", 2026) == SwitchZone(
        "EST",
        -5,
        0,
        SummerRule("EDT", 2, "Sunday", "March", "02:00", 1, "Sunday", "November", "02:00", 60),
    )


def test_the_last_sunday_is_week_five() -> None:
    summer = zone_for_switch("Europe/Berlin", 2026).summer
    assert summer == SummerRule(
        "CEST", 5, "Sunday", "March", "02:00", 5, "Sunday", "October", "03:00", 60
    )


def test_a_southern_zone_starts_in_the_year_before_it_ends() -> None:
    summer = zone_for_switch("Australia/Sydney", 2026).summer
    assert summer is not None
    assert (summer.start_month, summer.end_month, summer.zone) == ("October", "April", "AEDT")


def test_a_half_hour_zone_and_one_without_summer_time() -> None:
    assert zone_for_switch("Asia/Kolkata", 2026) == SwitchZone("IST", 5, 30, None)
    assert zone_for_switch("America/St_Johns", 2026).minutes == 30


def test_the_rule_is_the_same_whatever_year_is_asked() -> None:
    assert zone_for_switch("America/Los_Angeles", 2030) == zone_for_switch(
        "America/Los_Angeles", 2026
    )


def test_the_values_are_those_of_the_summer_time_form() -> None:
    summer = zone_for_switch("America/New_York", 2026).summer
    assert summer is not None
    assert summer.values() == {
        "zone": "EDT",
        "start_week": "2",
        "start_day": "Sunday",
        "start_month": "March",
        "start_time": "02:00",
        "end_week": "1",
        "end_day": "Sunday",
        "end_month": "November",
        "end_time": "02:00",
        "offset": "60",
    }


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("America/Sao_Paulo", "no letters for a name"),
        ("Europe/Dublin", "puts its clock back in summer"),
        ("Asia/Jerusalem", "change from year to year"),
        ("Mars/Base", "not a time zone"),
    ],
)
def test_a_zone_the_switch_cannot_hold_is_refused_in_plain_words(name: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        zone_for_switch(name, 2026)
