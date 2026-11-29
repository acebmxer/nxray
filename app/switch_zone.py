"""The switch's own time zone, worked out from a zone name.

The Settings page picks the zone NXray shows times in (``America/New_York``). The switch
holds its zone as two lines instead: ``clock timezone EST -5 0`` (a name, hours and
minutes from UTC) and ``clock summer-time EDT 2 Sunday March 02:00 1 Sunday November
02:00 60`` (when the clock moves forward and back each year). This module turns a zone
name into those values, from the time zone database, so one button on the Switch admin
page can set the switch to the zone chosen under Settings.

The summer-time dates are read from the zone's changes in the year asked for and checked
against the next seven years and the one before: a zone whose dates do not follow a "this
weekday of this week" rule every year (some zones decide them year by year) is refused with a plain
message, so the switch is never given a rule that is right for one year only.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_MONTHS = tuple(calendar.month_name)[1:]
# What the switch takes as a zone's name: letters only, so "+03" or "-03" (zones the
# database gives no letters for) cannot be used.
_NAME = re.compile(r"^[A-Za-z]{1,8}$")
_STEP = timedelta(hours=1)


@dataclass(frozen=True)
class SummerRule:
    """The ten values after ``clock summer-time``."""

    zone: str
    start_week: int
    start_day: str
    start_month: str
    start_time: str
    end_week: int
    end_day: str
    end_month: str
    end_time: str
    offset: int  # minutes the clock moves forward

    def values(self) -> dict[str, str]:
        return {name: str(value) for name, value in self.__dict__.items()}


@dataclass(frozen=True)
class SwitchZone:
    """What the switch is told: ``clock timezone <zone> <hours> <minutes>`` and, for a zone
    with summer time, ``clock summer-time ...`` (``None``: no summer time)."""

    zone: str
    hours: int
    minutes: int
    summer: SummerRule | None


@dataclass(frozen=True)
class _Change:
    after: datetime  # the first moment of the new clock, in the zone
    before: datetime  # the clock's reading at that moment on the old clock (no zone)
    to_summer: bool


def _dst(moment: datetime, zone: tzinfo) -> bool:
    return bool(moment.astimezone(zone).dst())


def _changes(zone: tzinfo, year: int) -> list[_Change]:
    """The moments in ``year`` where the zone's summer-time state changes, to the minute."""
    found: list[_Change] = []
    moment = datetime(year, 1, 1, tzinfo=UTC)
    state = _dst(moment, zone)
    while moment.year == year:
        moment += _STEP
        now = _dst(moment, zone)
        if now != state:
            low, high = moment - _STEP, moment  # the old state at low, the new at high
            while high - low > timedelta(minutes=1):
                middle = low + (high - low) / 2
                if _dst(middle, zone) == state:
                    low = middle
                else:
                    high = middle
            old_offset = low.astimezone(zone).utcoffset() or timedelta(0)
            found.append(
                _Change(high.astimezone(zone), high.replace(tzinfo=None) + old_offset, now)
            )
        state = now
    return found


def _week(day: int, month: int, year: int) -> int:
    """Which week of the month a date is in: 1 to 4, or 5 for the last such weekday."""
    if day + 7 > calendar.monthrange(year, month)[1]:
        return 5
    return (day - 1) // 7 + 1


def _wall(change: _Change) -> tuple[int, str, str, str]:
    """(week, weekday, month, time) the switch is told for a change: the date and clock
    reading just before the change, as the switch counts it."""
    moment = change.before
    return (
        _week(moment.day, moment.month, moment.year),
        _DAYS[moment.weekday()],
        _MONTHS[moment.month - 1],
        moment.strftime("%H:%M"),
    )


def _rule(zone: tzinfo, year: int) -> tuple[tuple[int, str, str, str], tuple[int, str, str, str]]:
    changes = _changes(zone, year)
    starts = [c for c in changes if c.to_summer]
    ends = [c for c in changes if not c.to_summer]
    if len(starts) != 1 or len(ends) != 1:
        raise ValueError("its summer time does not start and end once a year")
    return _wall(starts[0]), _wall(ends[0])


def zone_for_switch(name: str, year: int) -> SwitchZone:
    """The switch's zone lines for the zone ``name``, using the summer-time dates of ``year``.

    ``UTC`` gives the zone name UTC at 0:00 with no summer time. ``ValueError`` (in plain
    words, to show) for a zone the switch cannot hold: an unknown name, a zone with no letters
    for a name, or summer-time dates that change from year to year.
    """
    if name == "UTC":
        return SwitchZone("UTC", 0, 0, None)
    try:
        zone = ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        raise ValueError(f"{name!r} is not a time zone NXray knows") from exc

    winter = [
        moment
        for moment in (
            datetime(year, month, 15, 12, tzinfo=UTC).astimezone(zone) for month in range(1, 13)
        )
        if not moment.dst()
    ]
    if not winter:
        raise ValueError(f"{name} has summer time all year, which the switch cannot be given")
    standard = winter[0]
    seconds = int((standard.utcoffset() or timedelta(0)).total_seconds())
    if seconds % 60:
        raise ValueError(f"{name} is not a whole number of minutes from UTC")
    zone_name = standard.tzname() or ""
    if not _NAME.match(zone_name):
        raise ValueError(
            f"{name} has no letters for a name ({zone_name}), which the switch needs: "
            "use Time zone, by hand, on the Switch admin page"
        )
    sign = -1 if seconds < 0 else 1
    hours, minutes = divmod(abs(seconds) // 60, 60)
    changes = _changes(zone, year)
    if not changes:
        return SwitchZone(zone_name, sign * hours, minutes, None)

    first = next(c for c in changes if c.to_summer)
    if (first.after.dst() or timedelta(0)) <= timedelta(0):
        raise ValueError(f"{name} puts its clock back in summer, which the switch cannot be given")
    first_name = first.after.tzname() or ""
    if not _NAME.match(first_name):
        raise ValueError(
            f"{name} has no letters for its summer name ({first_name}), which the switch "
            "needs: use Time zone, by hand, on the Switch admin page"
        )
    try:
        start, end = _rule(zone, year)
        for other in range(year - 1, year + 8):
            if _rule(zone, other) != (start, end):
                raise ValueError("its summer-time dates change from year to year")
    except ValueError as exc:
        raise ValueError(
            f"{name}: {exc}, so NXray cannot give the switch one rule for it. "
            "Use Time zone, by hand, on the Switch admin page"
        ) from exc
    summer_minutes = int((first.after.dst() or timedelta(0)).total_seconds() // 60)
    return SwitchZone(
        zone_name,
        sign * hours,
        minutes,
        SummerRule(first_name, *start, *end, summer_minutes),
    )
