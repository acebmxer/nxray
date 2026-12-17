"""Line charts drawn on the server as inline SVG.

No script and no chart library: the page's Content-Security-Policy allows
neither inline script nor inline style, so every colour and font comes from
CSS classes in static/style.css and every position from SVG attributes.

Pure functions over plain numbers, so they are tested without a browser.
Every label that reaches the markup goes through ``html.escape``.
"""

from __future__ import annotations

import html
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from markupsafe import Markup

from app.display_time import clock, local_seconds, moment_of, time_of_day

WIDTH = 720
HEIGHT = 240
_LEFT = 72
_RIGHT = 12
_TOP = 12
_BOTTOM = 28
# How many differently coloured lines style.css defines (.s0 to .s7).
SERIES_COLOURS = 8
# A gap of more than this many buckets between two samples breaks the line.
_GAP_BUCKETS = 2.5

Point = tuple[float, float]


@dataclass(frozen=True)
class Line:
    """One series: its legend name and (unix seconds, value) points, oldest first."""

    label: str
    points: Sequence[Point]


def nice_ticks(low: float, high: float, target: int = 5) -> list[float]:
    """Round axis values covering low..high, about ``target`` of them."""
    span = high - low
    if span <= 0:
        span = abs(high) or 1.0
    raw = span / target
    magnitude = 10 ** math.floor(math.log10(raw))
    step = magnitude
    for factor in (1, 2, 2.5, 5, 10):
        step = factor * magnitude
        if raw <= step:
            break
    first = math.floor(low / step)
    last = math.ceil(high / step)
    return [round(index * step, 10) for index in range(first, last + 1)]


# Spacing between time labels, smallest first: a minute (for the live charts
# of the last few minutes) up to 5 days.
_TIME_STEPS = (
    *(60, 120, 300, 600, 1800),
    *(3600, 7200, 10800, 21600, 43200),
    *(86400, 2 * 86400, 5 * 86400),
)
_MAX_TIME_LABELS = 7


def time_ticks(
    start: float, end: float, steps: Sequence[int] = _TIME_STEPS
) -> tuple[list[float], int]:
    """Round clock times (in the zone NXray shows, app/display_time.py) to label an axis,
    and the gap between them in seconds.

    The smallest step that gives at most seven labels, each on a multiple of
    the step, so a day chart reads 04:00, 08:00, 12:00 and a week chart
    labels each midnight. ``steps`` is the list of spacings to choose from.
    """
    local_start = local_seconds(start)
    local_end = local_seconds(end)
    for step in steps:
        first = math.ceil(local_start / step)
        last = math.floor(local_end / step)
        if last - first + 1 <= _MAX_TIME_LABELS:
            break
    return [moment_of(index * step) for index in range(first, last + 1)], step


def time_label(moment: float, step: int) -> str:
    """A clock time, or the date when the labels are a day or more apart or at midnight."""
    if step >= 86400 or local_seconds(moment) % 86400 == 0:
        return clock(moment, "%b %d")
    return time_of_day(moment)


def _segments(points: Sequence[Point], bucket: float) -> list[list[Point]]:
    """Split a series wherever samples are missing for longer than a gap."""
    segments: list[list[Point]] = []
    for point in points:
        if segments and point[0] - segments[-1][-1][0] <= bucket * _GAP_BUCKETS:
            segments[-1].append(point)
        else:
            segments.append([point])
    return segments


def line_chart(
    lines: Sequence[Line],
    *,
    start: float,
    end: float,
    bucket: float,
    fmt: Callable[[float], str],
    zero_based: bool = True,
    y_max: float | None = None,
    label: str = "",
) -> Markup:
    """The SVG for lines drawn over start..end.

    ``fmt`` writes an axis value ("45", "12.5 Mb/s"). ``zero_based`` keeps the
    bottom of the axis at 0; otherwise the axis hugs the data, which is what a
    temperature wants. ``y_max`` fixes the top, for percentages.
    """
    values = [value for line in lines for _, value in line.points]
    low = 0.0 if zero_based else (min(values) if values else 0.0)
    high = y_max if y_max is not None else (max(values) if values else 1.0)
    if high <= low:
        high = low + 1.0
    ticks = nice_ticks(low, high)
    bottom_value, top_value = ticks[0], ticks[-1]
    if zero_based:
        bottom_value = min(bottom_value, 0.0)
    if y_max is not None:
        top_value = max(top_value, y_max)

    plot_width = WIDTH - _LEFT - _RIGHT
    plot_height = HEIGHT - _TOP - _BOTTOM

    def x_of(moment: float) -> float:
        return _LEFT + (moment - start) / (end - start) * plot_width

    def y_of(value: float) -> float:
        return _TOP + (top_value - value) / (top_value - bottom_value) * plot_height

    parts = [
        f'<svg class="chart" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
        f'aria-label="{html.escape(label)}" xmlns="http://www.w3.org/2000/svg">'
    ]
    for tick in ticks:
        if not bottom_value <= tick <= top_value:
            continue
        y = y_of(tick)
        parts.append(
            f'<line class="chart-grid" x1="{_LEFT}" x2="{WIDTH - _RIGHT}" '
            f'y1="{y:.1f}" y2="{y:.1f}"/>'
        )
        parts.append(
            f'<text class="chart-text" x="{_LEFT - 6}" y="{y + 4:.1f}" text-anchor="end">'
            f"{html.escape(fmt(tick))}</text>"
        )
    moments, step = time_ticks(start, end)
    for moment in moments:
        parts.append(
            f'<text class="chart-text" x="{x_of(moment):.1f}" y="{HEIGHT - 8}" '
            f'text-anchor="middle">{html.escape(time_label(moment, step))}</text>'
        )
    for number, line in enumerate(lines):
        colour = f"s{number % SERIES_COLOURS}"
        for segment in _segments(line.points, bucket):
            if len(segment) == 1:
                moment, value = segment[0]
                parts.append(
                    f'<circle class="chart-dot {colour}" cx="{x_of(moment):.1f}" '
                    f'cy="{y_of(value):.1f}" r="2"/>'
                )
                continue
            path = " ".join(
                f"{'M' if index == 0 else 'L'}{x_of(moment):.1f},{y_of(value):.1f}"
                for index, (moment, value) in enumerate(segment)
            )
            parts.append(f'<path class="chart-line {colour}" d="{path}"/>')
    parts.append("</svg>")
    return Markup("".join(parts))  # noqa: S704 - every label above went through html.escape


# A small filled chart for one series (a VLAN's card on the Traffic page): short
# and wide, the value axis on the right, no legend of its own.
AREA_WIDTH = 520
AREA_HEIGHT = 150
_AREA_LEFT = 8
_AREA_RIGHT = 70
_AREA_TOP = 8
_AREA_BOTTOM = 22


def area_chart(
    points: Sequence[Point],
    *,
    start: float,
    end: float,
    bucket: float,
    fmt: Callable[[float], str],
    colour: int = 0,
    label: str = "",
) -> Markup:
    """The SVG of one series as a filled area over start..end, from zero up.

    Same drawing rules as ``line_chart`` (gaps break the area, labels are
    escaped), but a short chart with the value axis on the right.
    """
    high = max((value for _, value in points), default=0.0)
    ticks = nice_ticks(0.0, high if high > 0 else 1.0, target=3)
    top_value = ticks[-1]
    plot_width = AREA_WIDTH - _AREA_LEFT - _AREA_RIGHT
    plot_height = AREA_HEIGHT - _AREA_TOP - _AREA_BOTTOM
    base = _AREA_TOP + plot_height
    class_colour = f"s{colour % SERIES_COLOURS}"

    def x_of(moment: float) -> float:
        return _AREA_LEFT + (moment - start) / (end - start) * plot_width

    def y_of(value: float) -> float:
        return _AREA_TOP + (top_value - value) / top_value * plot_height

    parts = [
        f'<svg class="chart chart-area-svg" viewBox="0 0 {AREA_WIDTH} {AREA_HEIGHT}" '
        f'role="img" aria-label="{html.escape(label)}" xmlns="http://www.w3.org/2000/svg">'
    ]
    right_edge = _AREA_LEFT + plot_width
    for tick in ticks:
        y = y_of(tick)
        parts.append(
            f'<line class="chart-grid" x1="{_AREA_LEFT}" x2="{right_edge}" '
            f'y1="{y:.1f}" y2="{y:.1f}"/>'
        )
        parts.append(
            f'<text class="chart-text" x="{right_edge + 6}" y="{y + 4:.1f}" '
            f'text-anchor="start">{html.escape(fmt(tick))}</text>'
        )
    moments, step = time_ticks(start, end)
    for moment in moments:
        parts.append(
            f'<text class="chart-text" x="{x_of(moment):.1f}" y="{AREA_HEIGHT - 6}" '
            f'text-anchor="middle">{html.escape(time_label(moment, step))}</text>'
        )
    parts.extend(_filled_segments(points, bucket, x_of, y_of, base, class_colour))
    parts.append("</svg>")
    return Markup("".join(parts))  # noqa: S704 - every label above went through html.escape


def _filled_segments(
    points: Sequence[Point],
    bucket: float,
    x_of: Callable[[float], float],
    y_of: Callable[[float], float],
    base: float,
    class_colour: str,
    *,
    stretched: bool = False,
) -> list[str]:
    """The SVG of one series filled between its line and ``base`` (a y position),
    broken where samples are missing; a lone sample is a dot.

    ``stretched`` is for a drawing stretched unevenly to its box (``in_out_chart``):
    a circle would come out as an oval there, so the dot is a round line cap
    instead, which keeps its size and shape (``.chart-dot-cap``).
    """
    parts = []
    for segment in _segments(points, bucket):
        if len(segment) == 1:
            moment, value = segment[0]
            if stretched:
                parts.append(
                    f'<path class="chart-dot chart-dot-cap {class_colour}" '
                    f'd="M{x_of(moment):.1f},{y_of(value):.1f} h0"/>'
                )
            else:
                parts.append(
                    f'<circle class="chart-dot {class_colour}" cx="{x_of(moment):.1f}" '
                    f'cy="{y_of(value):.1f}" r="2"/>'
                )
            continue
        edge = " ".join(f"L{x_of(m):.1f},{y_of(v):.1f}" for m, v in segment)
        first, last = x_of(segment[0][0]), x_of(segment[-1][0])
        parts.append(
            f'<path class="chart-area {class_colour}" '
            f'd="M{first:.1f},{base:.1f} {edge} L{last:.1f},{base:.1f} Z"/>'
        )
        line = " ".join(
            f"{'M' if index == 0 else 'L'}{x_of(m):.1f},{y_of(v):.1f}"
            for index, (m, v) in enumerate(segment)
        )
        parts.append(f'<path class="chart-line {class_colour}" d="{line}"/>')
    return parts


# The Dashboard's traffic cards: In above the zero line and Out below it, as a
# network interface is drawn in TrueNAS. The chart takes the size its box is
# given in CSS (``.traffic-chart .chart``) and is two layers in that box: the
# axis text in an <svg> with no viewBox, so it stays the size of the page's
# text at any screen width, and under it the plot, an <svg> stretched to fill
# what the axis text leaves (``.chart-plot``), its lines kept thin by
# ``vector-effect: non-scaling-stroke``. A drawing of a fixed size scaled up
# with the card made the charts and their text far too large on a wide screen
# (#154).
_PLOT_WIDTH = 1000  # the nested plot's own units, stretched to its box
_PLOT_HEIGHT = 200
# The axis text's room around the plot, in pixels (also in ``.chart-plot``).
_IN_OUT_LEFT = 8
_IN_OUT_RIGHT = 70
_IN_OUT_TOP = 8
_IN_OUT_BOTTOM = 22


def in_out_chart(
    ins: Sequence[Point],
    outs: Sequence[Point],
    *,
    start: float,
    end: float,
    bucket: float,
    fmt: Callable[[float], str],
    label: str = "",
    scale: tuple[float, float] | None = None,
    ticks: int = 4,
) -> Markup:
    """The SVG of In as a filled area above the zero line and Out as one below it.

    One scale for both sides, so the larger reaches further; the value axis on
    the right writes both sides without a minus sign. In takes the first
    series colour and Out the second, the colours of the legend beside it.
    Gaps break the areas as in ``area_chart``. ``scale`` is the highest In and
    Out the axis must reach (several charts drawn on one scale); without it
    the axis reaches this chart's own highest. ``ticks`` is about how many
    values the axis writes: more for a taller chart.
    """
    in_high = max((value for _, value in ins), default=0.0)
    out_high = max((value for _, value in outs), default=0.0)
    if scale is not None:
        in_high, out_high = max(in_high, scale[0]), max(out_high, scale[1])
    if in_high <= 0 and out_high <= 0:
        in_high = 1.0
    values = nice_ticks(-out_high, in_high, target=ticks)
    top_value, bottom_value = max(values[-1], 0.0), min(values[0], 0.0)
    across = _IN_OUT_LEFT + _IN_OUT_RIGHT
    down = _IN_OUT_TOP + _IN_OUT_BOTTOM

    def share_across(moment: float) -> float:
        return (moment - start) / (end - start)

    def share_down(value: float) -> float:
        return (top_value - value) / (top_value - bottom_value)

    def x_of(moment: float) -> float:
        return share_across(moment) * _PLOT_WIDTH

    def y_of(value: float) -> float:
        return share_down(value) * _PLOT_HEIGHT

    def y_below(value: float) -> float:
        return y_of(-value)

    # Text sits at a share of the box plus a fixed offset in pixels (x/y with
    # dx/dy), so it lines up with the stretched plot at any size.
    plot = [
        f'<svg class="chart-plot" viewBox="0 0 {_PLOT_WIDTH} {_PLOT_HEIGHT}" '
        f'preserveAspectRatio="none" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">'
    ]
    for tick in values:
        y = y_of(tick)
        kind = "chart-grid chart-zero" if tick == 0 else "chart-grid"
        plot.append(f'<line class="{kind}" x1="0" x2="{_PLOT_WIDTH}" y1="{y:.1f}" y2="{y:.1f}"/>')
    zero = y_of(0.0)
    plot.extend(_filled_segments(ins, bucket, x_of, y_of, zero, "s0", stretched=True))
    plot.extend(_filled_segments(outs, bucket, x_of, y_below, zero, "s1", stretched=True))
    plot.append("</svg>")
    parts = [
        f'<div class="chart chart-in-out" role="img" aria-label="{html.escape(label)}">',
        *plot,
        '<svg class="chart-axes" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">',
    ]
    for tick in values:
        share = share_down(tick)
        parts.append(
            f'<text class="chart-text" x="100%" dx="{6 - _IN_OUT_RIGHT}" '
            f'y="{share * 100:.2f}%" dy="{_IN_OUT_TOP + 4 - share * down:.1f}" '
            f'text-anchor="start">{html.escape(fmt(abs(tick)))}</text>'
        )
    moments, step = time_ticks(start, end)
    for moment in moments:
        share = share_across(moment)
        parts.append(
            f'<text class="chart-text" x="{share * 100:.2f}%" '
            f'dx="{_IN_OUT_LEFT - share * across:.1f}" y="100%" dy="-6" '
            f'text-anchor="middle">{html.escape(time_label(moment, step))}</text>'
        )
    parts.append("</svg></div>")
    return Markup("".join(parts))  # noqa: S704 - every label above went through html.escape


# The Dashboard's health tiles: a small chart of the last 10 minutes with a
# value scale from zero on the right and the times under it, like the traffic
# cards. It fills the width its tile gives it (a box with a stretched plot and
# the text over it, as ``in_out_chart`` does), at a fixed height in pixels
# (``.spark``), so its text stays 10px at any width.
_SPARK_LEFT = 2
_SPARK_RIGHT = 38  # room for the value labels
_SPARK_TOP = 6
_SPARK_BOTTOM = 14  # room for the time labels
# The times written come in three sets, for the plot widths in pixels of a
# narrow, a wide and a very wide tile; the stylesheet shows the one that suits
# the chart's width (``@container`` in style.css, at 240 and 300 pixels: the
# plot width plus the margins above).
_SPARK_PLOTS = (("narrow", 130), ("wide", 200), ("wider", 260))
_SPARK_TIME_GAP = 48  # the least room between two time labels ("12:56 PM" is about 42)
_SPARK_TIME_EDGE = 28  # a little over half a time label: none is cut off at either end
# The spacings a tile chart's times may have: the usual ones and 3 minutes,
# which puts three times under the last 10 minutes of a wide chart (the other
# charts do not use it); a very wide one has room for every 2 minutes.
_SPARK_TIME_STEPS = (*_TIME_STEPS[:2], 180, *_TIME_STEPS[2:])


def _spark_times(start: float, end: float, plot_width: int) -> tuple[list[float], int]:
    """The times to write under a tile chart whose plot is ``plot_width`` pixels wide:
    the closest spacing that keeps ``_SPARK_TIME_GAP`` pixels between two times,
    without those that would be cut off at either end."""
    for step in _SPARK_TIME_STEPS:
        if step / (end - start) * plot_width >= _SPARK_TIME_GAP:
            moments, _ = time_ticks(start, end, (step,))
            return [
                moment
                for moment in moments
                if _SPARK_TIME_EDGE
                <= (moment - start) / (end - start) * plot_width
                <= plot_width - _SPARK_TIME_EDGE
            ], step
    return [], _SPARK_TIME_STEPS[-1]


def sparkline(
    points: Sequence[Point],
    *,
    start: float,
    end: float,
    bucket: float,
    fmt: Callable[[float], str],
    top: float | None = None,
    colour: str = "s0",
    label: str = "",
) -> Markup | None:
    """The SVG of one series as a small filled chart over start..end, with its
    value scale and times, or None for no points.

    The scale runs from zero to ``top`` (a figure with a fixed range, such as
    a percentage) or, without it, to a round value above the highest point,
    so the height of the line is the size of the figure, as on the other
    charts (above, not on, the highest point). ``fmt`` writes the scale's
    values. Gaps break the line as in ``area_chart``. ``colour`` is the CSS class
    that gives the line its colour (``--series``). Three sets of times are written,
    for a narrow, a wide and a very wide chart, so none overlaps at any width.
    """
    if not points:
        return None
    high = top if top is not None else max(value for _, value in points)
    ticks = nice_ticks(0.0, high if high > 0 else 1.0, target=2)
    if top is None and high >= ticks[-1]:
        # The highest point is itself a round value (50 on 0, 25, 50): the line
        # would lie along the top edge, so the scale goes up to the next round value.
        ticks = nice_ticks(0.0, high * 1.1, target=2)
    scale_top = ticks[-1]
    across = _SPARK_LEFT + _SPARK_RIGHT
    down = _SPARK_TOP + _SPARK_BOTTOM

    def share_across(moment: float) -> float:
        return (moment - start) / (end - start)

    def share_down(value: float) -> float:
        return 1.0 - min(max(value, 0.0), scale_top) / scale_top

    def x_of(moment: float) -> float:
        return share_across(moment) * _PLOT_WIDTH

    def y_of(value: float) -> float:
        return share_down(value) * _PLOT_HEIGHT

    plot = [
        f'<svg class="chart-plot" viewBox="0 0 {_PLOT_WIDTH} {_PLOT_HEIGHT}" '
        f'preserveAspectRatio="none" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">'
    ]
    for tick in ticks:
        y = y_of(tick)
        plot.append(
            f'<line class="chart-grid" x1="0" x2="{_PLOT_WIDTH}" y1="{y:.1f}" y2="{y:.1f}"/>'
        )
    plot.extend(
        _filled_segments(points, bucket, x_of, y_of, y_of(0.0), html.escape(colour), stretched=True)
    )
    plot.append("</svg>")
    parts = [
        f'<div class="spark" role="img" aria-label="{html.escape(label)}">',
        *plot,
        '<svg class="chart-axes" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">',
    ]
    # Text sits at a share of the box plus a fixed offset in pixels, so it lines
    # up with the stretched plot at any size.
    for tick in ticks:
        share = share_down(tick)
        parts.append(
            f'<text class="chart-text" x="100%" dx="{4 - _SPARK_RIGHT}" '
            f'y="{share * 100:.2f}%" dy="{_SPARK_TOP + 3.5 - share * down:.1f}" '
            f'text-anchor="start">{html.escape(fmt(tick))}</text>'
        )
    for kind, plot_width in _SPARK_PLOTS:
        moments, step = _spark_times(start, end, plot_width)
        for moment in moments:
            share = share_across(moment)
            parts.append(
                f'<text class="chart-text spark-{kind}" x="{share * 100:.2f}%" '
                f'dx="{_SPARK_LEFT - share * across:.1f}" y="100%" dy="-2" '
                f'text-anchor="middle">{html.escape(time_label(moment, step))}</text>'
            )
    parts.append("</svg></div>")
    return Markup("".join(parts))  # noqa: S704 - every label above went through html.escape
