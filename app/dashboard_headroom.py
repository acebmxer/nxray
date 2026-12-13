"""The Dashboard's headroom bars: each temperature sensor against its minor and
major limits, and each power supply's output against what it can give, with the
total against what the switch can count on in its power mode.

The bars only lay out the dashboard reading (``app/switch.py``, ``Environment``)
for the template: where the reading and the limits fall on the bar, in percent
of its length, and the words beside it. Nothing here reads the switch. The full
figures stay on the Dashboard in its "All figures" tables.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from app.switch import Environment, PowerSupply, TempSensor

# A temperature bar runs from 0°C to this much past the sensor's highest limit
# (or past the reading, when that is hotter), so the major limit mark sits
# inside the bar and a reading over it still shows.
_TEMPERATURE_MARGIN = 0.15
_TEMPERATURE_MARGIN_MIN_C = 10


@dataclass(frozen=True)
class Mark:
    """A limit drawn across a bar."""

    at: float  # percent of the bar's length
    level: str  # "warn" (minor limit) or "crit" (major limit)
    label: str  # "minor limit 80°C"


@dataclass(frozen=True)
class HeadroomBar:
    """One bar: a name, the reading as a filled share of the bar, the limits
    drawn across it and a line saying how much room is left."""

    name: str
    value: str  # the reading written out ("30°C", "24 W of 650 W"), or "unknown"
    fill: float | None  # percent of the bar's length; None without a reading
    level: str  # "ok", "warn", "crit" or "unknown"
    status: str  # the badge's word: "OK", "Above minor", the switch's own word; "" for none
    room: str  # how much is left before the next limit, in words; "" when unknown
    title: str  # every figure behind the bar, shown on hover
    marks: tuple[Mark, ...] = ()


def _percent(value: float, end: float) -> float:
    return round(max(0.0, min(100.0, value * 100 / end)), 1) if end > 0 else 0.0


def _degrees(value: int | None) -> str:
    return f"{value}°C" if value is not None else "unknown"


_TEMPERATURE_STATUS = {"ok": "OK", "warn": "Above minor", "crit": "Above major"}


def temperature_bar(sensor: TempSensor) -> HeadroomBar:
    """A sensor's reading on a bar from 0°C, with its minor and major limits."""
    now, minor, major = sensor.current_c, sensor.minor_c, sensor.major_c
    level = sensor.level
    limits = [limit for limit in (minor, major) if limit is not None]
    highest = max([*limits, now or 0, 1])
    end = highest + max(_TEMPERATURE_MARGIN_MIN_C, round(highest * _TEMPERATURE_MARGIN))

    marks: list[Mark] = []
    if minor is not None:
        marks.append(Mark(_percent(minor, end), "warn", f"minor limit {minor}°C"))
    if major is not None:
        marks.append(Mark(_percent(major, end), "crit", f"major limit {major}°C"))

    if now is None:
        room = ""
    elif major is not None and now >= major:
        room = f"{now - major}° over the major limit of {major}°C"
    elif minor is not None and now >= minor:
        room = f"{now - minor}° over the minor limit of {minor}°C"
        if major is not None:
            room += f", {major - now}° below the major limit"
    elif minor is not None:
        room = f"{minor - now}° below the minor limit of {minor}°C"
    elif major is not None:
        room = f"{major - now}° below the major limit of {major}°C"
    else:
        room = "The switch gives no limits for this sensor"

    title = (
        f"{sensor.name}: {_degrees(now)} now, minor limit {_degrees(minor)}, "
        f"major limit {_degrees(major)}"
    )
    return HeadroomBar(
        name=sensor.name,
        value=_degrees(now),
        fill=_percent(now, end) if now is not None else None,
        level=level,
        status=_TEMPERATURE_STATUS.get(level, sensor.status or "Unknown"),
        room=room,
        title=title,
        marks=tuple(marks),
    )


def _watts(value: int | None) -> str:
    return f"{value} W" if value is not None else "unknown"


def _power_bar(
    name: str, drawn: int | None, capacity: int | None, ok: bool, status: str, title: str
) -> HeadroomBar:
    if drawn is None:
        value = "unknown"
    elif capacity:
        value = f"{drawn} W of {capacity} W"
    else:
        value = f"{drawn} W"
    room = ""
    if drawn is not None and capacity:
        spare = capacity - drawn
        room = f"{spare} W to spare" if spare >= 0 else f"{-spare} W over"
    fill = _percent(drawn, capacity) if drawn is not None and capacity else None
    if not ok:
        level = "crit"
    elif fill is None:
        level = "unknown"
    else:
        level = "ok"
    return HeadroomBar(name, value, fill, level, "OK" if ok else status, room, title)


def supply_bar(supply: PowerSupply) -> HeadroomBar:
    """What a supply gives the switch against what it can give."""
    title = (
        f"Supply {supply.number}, {supply.model or 'model unknown'}: "
        f"{_watts(supply.output_w)} out, {_watts(supply.input_w)} in, "
        f"capacity {_watts(supply.capacity_w)}"
    )
    return _power_bar(
        f"Supply {supply.number}",
        supply.output_w,
        supply.capacity_w,
        supply.ok,
        supply.status or "Unknown",
        title,
    )


def total_power_bar(environment: Environment) -> HeadroomBar | None:
    """What every supply gives together against what the switch can count on in
    its power mode (in a redundant mode that is less than the supplies add up
    to). None when the switch gave neither figure."""
    drawn, capacity = environment.total_output_w, environment.total_capacity_w
    if drawn is None and capacity is None:
        return None
    mode = environment.redundancy_mode
    title = (
        f"All supplies: {_watts(drawn)} out, {_watts(environment.total_draw_w)} in, "
        f"{_watts(capacity)} usable" + (f" in {mode} mode" if mode else "")
    )
    # The total has no state of its own: each supply's badge says how it is.
    return replace(_power_bar("All supplies", drawn, capacity, True, "OK", title), status="")


def temperature_bars(environment: Environment) -> list[HeadroomBar]:
    return [temperature_bar(sensor) for sensor in environment.temperatures]


def power_bars(environment: Environment) -> list[HeadroomBar]:
    """One bar for each supply, then the total when the switch gave it; no
    bars without a supply."""
    bars = [supply_bar(supply) for supply in environment.power_supplies]
    total = total_power_bar(environment)
    if bars and total is not None:
        bars.append(total)
    return bars
