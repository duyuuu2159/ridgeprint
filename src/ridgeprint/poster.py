"""A self-contained vector print: real trace, echo plate and distance profile."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from math import floor, log10
import unicodedata

from .echo import echoes
from .geometry import distance, measure, resample
from .model import Stats, Track
from .projection import HEIGHT, WIDTH, Map, XY, project


@dataclass(frozen=True, slots=True)
class Palette:
    page: str
    ink: str
    accent: str
    field: str
    contour: str
    trace: str
    disc: str


THEMES = {
    "pine": Palette("#F7F2E6", "#163D34", "#BA4521", "#123F38", "#C3D3AD", "#FFDA67", "#EA6435"),
    "tide": Palette("#10192C", "#E8EDFA", "#70DCED", "#15375B", "#89CADE", "#FFDA94", "#EF785D"),
    "ink": Palette("#FAF9F4", "#171916", "#171916", "#E7E5DC", "#65675F", "#111210", "#B3B2A9"),
}
PAPERS = {"A4": (210, 297), "A3": (297, 420)}
_SANS = "Arial, Helvetica, sans-serif"
_SERIF = "Georgia, Times New Roman, serif"
_MONO = "Consolas, Liberation Mono, monospace"


def _text(x: float, y: float, value: str, size: float = 16, *, weight: int = 400,
          anchor: str = "start", spacing: float = 0, face: str = _SANS,
          color: str = "inherit") -> str:
    return (
        f'<text x="{x:g}" y="{y:g}" font-family="{face}" font-size="{size:g}" '
        f'font-weight="{weight}" text-anchor="{anchor}" letter-spacing="{spacing:g}" '
        f'fill="{color}">{escape(value)}</text>'
    )


def _heading(title: str) -> str:
    if not title.strip() or len(title) > 64 or any(
        unicodedata.category(c) in {"Cc", "Cs"} or c in "\ufffe\uffff" for c in title
    ):
        raise ValueError("title must contain 1–64 printable characters")
    # Estimate advance without font files and leave space for fallback faces.
    width = sum(
        1.23 if c in "MWmw@%" else 1.06 if unicodedata.east_asian_width(c) in "WF" else
        0.88 if c.isupper() else 0.40 if c in "il .,!" else 0.66
        for c in title
    )
    size = min(104, 870 / width)
    return _text(56, 150 + 0.31 * size, title, size, face=_SERIF, weight=700)


def _path(points: list[XY]) -> str:
    return "M" + " ".join(f"{x:.2f},{y:.2f}" for x, y in points)


def _scale(factor: float, imperial: bool) -> tuple[float, str]:
    max_m = 156 / factor
    unit, metres = ("mi", 1609.344) if imperial else ("km", 1000.0)
    if max_m < metres:
        unit, metres = ("ft", 0.3048) if imperial else ("m", 1.0)
    target = max_m / metres
    power = 10 ** floor(log10(target))
    value = max(m * power for m in (0.5, 1, 2, 5) if m * power <= target)
    return value * metres * factor, f"{value:g} {unit}"


def _plate(chart: Map, palette: Palette, imperial: bool, zh: bool) -> str:
    p = palette
    thin, thick = echoes(chart.paths)
    trace = "".join(_path(path) for path in chart.paths if len(path) > 1)
    start, finish = chart.paths[0][0], chart.paths[-1][-1]
    # Put the decorative sun on the less busy side of the plate.
    corners = [(150, 147), (WIDTH - 150, 147)]
    cx, cy = max(corners, key=lambda c: min(
        (c[0] - x)**2 + (c[1] - y)**2 for path in chart.paths for x, y in path
    ))
    bar, label = _scale(chart.pixels_per_m, imperial)
    white = p.ink if p == THEMES["ink"] else "#F7F2E6"
    parts = [
        f'<g transform="translate(60 220)" clip-path="url(#plate)" fill="{white}">',
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="{p.field}"/>',
        f'<circle cx="{cx}" cy="{cy}" r="86" fill="{p.disc}"/>',
        f'<path d="{thin}" fill="none" stroke="{p.contour}" stroke-width="1" opacity=".31"/>',
        f'<path d="{thick}" fill="none" stroke="{p.contour}" stroke-width="1.65" opacity=".5"/>',
        f'<g fill="none" stroke-linecap="round" stroke-linejoin="round">',
        f'<path d="{trace}" stroke="{p.field}" stroke-width="12"/>',
        f'<path id="route" d="{trace}" stroke="{p.trace}" stroke-width="5.5"/></g>',
    ]
    for path in chart.paths:
        if len(path) == 1:
            x, y = path[0]
            parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3" fill="{p.trace}"/>')
    parts.extend([
        f'<circle cx="{start[0]:.2f}" cy="{start[1]:.2f}" r="12" stroke="{p.trace}" '
        f'stroke-width="4.5" fill="{p.field}"/>',
        f'<circle cx="{finish[0]:.2f}" cy="{finish[1]:.2f}" r="7" stroke="{p.field}" '
        f'stroke-width="3" fill="{p.trace}"/>',
        _text(834, 43, "北" if zh else "N", 17, weight=700, anchor="middle"),
        '<path d="M834 53L846 92L834 84L822 92Z"/>',
        f'<path d="M834 57V81L843 88Z" fill="{p.field}"/>',
        _text(33, 694, label, 17, face=_MONO),
        f'<path d="M34 703v9h{bar:.2f}v-9" stroke="{white}" stroke-width="2" fill="none"/>',
        f'<circle cx="619" cy="703" r="7" fill="{p.field}" stroke="{p.trace}" stroke-width="3"/>',
        _text(637, 709, "起点" if zh else "START", 15, weight=700, spacing=1.5),
        f'<circle cx="746" cy="703" r="6" fill="{p.trace}"/>',
        _text(764, 709, "终点" if zh else "FINISH", 15, weight=700, spacing=1.5),
        '</g>',
    ])
    return "\n".join(parts)


def _profile_paths(track: Track, stats: Stats) -> list[list[XY]]:
    """Keep first, low, high and last for each horizontal unit, preserving order."""
    if stats.high_m is None or stats.low_m is None:
        return []
    span = stats.high_m - stats.low_m
    runs: list[list[XY]] = []
    position = 0.0
    for segment in track.segments:
        run: list[XY] = []
        bucket: list[XY] = []

        def flush() -> None:
            if bucket:
                keep = {0, len(bucket) - 1, min(range(len(bucket)), key=lambda i: bucket[i][1]),
                        max(range(len(bucket)), key=lambda i: bucket[i][1])}
                run.extend(bucket[i] for i in sorted(keep))
                bucket.clear()

        for i, p in enumerate(segment):
            if i:
                position += distance(segment[i-1], p)
            x = 60 + WIDTH * position / stats.distance_m
            if bucket and (p.ele is None or int(x) != int(bucket[-1][0])):
                flush()
            if p.ele is None:
                if run:
                    runs.append(run)
                    run = []
            else:
                y = 1213 if not span else 1266 - (p.ele - stats.low_m) / span * 106
                bucket.append((x, y))
        flush()
        if run:
            runs.append(run)
    return runs


def _summary(track: Track, stats: Stats, p: Palette, imperial: bool, zh: bool) -> str:
    dunit, dist = ("mi", stats.distance_m / 1609.344) if imperial else ("km", stats.distance_m / 1000)
    eunit, divisor = ("ft", 0.3048) if imperial else ("m", 1.0)
    if dist < 0.1:
        dunit, dist = eunit, stats.distance_m / divisor

    def height(value: float | None) -> str:
        return "—" if value is None else f"{round(value / divisor):,}"

    def length(value: float) -> str:
        places = 0 if value >= 1000 else 1 if value >= 100 else 2 if value >= 1 else 3
        return f"{value:,.{places}f}" if value else "0"

    metrics = [
        ("总里程" if zh else "DISTANCE", length(dist), dunit),
        ("累计爬升" if zh else "ASCENT", height(stats.ascent_m), eunit),
        ("累计下降" if zh else "DESCENT", height(stats.descent_m), eunit),
        ("最高海拔" if zh else "HIGH POINT", height(stats.high_m), eunit),
    ]
    parts = []
    for x, (name, value, unit) in zip((60, 300, 518, 736), metrics):
        parts.append(_text(x, 1019, name, 15, spacing=2.2, weight=700))
        fontsize = min(48, 172 / (0.6 * len(value)))
        parts.append(_text(x - 1, 1072, value, fontsize, weight=700, color=p.accent))
        if value != "—":
            offset = sum(0.28 if ch in ",." else 0.56 for ch in value) * fontsize
            parts.append(_text(x + offset + 9, 1071, unit, 19, weight=700))
    parts.append(f'<path d="M60 1108H940" stroke="{p.ink}" stroke-width="2"/>')
    parts.append(_text(60, 1140, "海拔剖面" if zh else "ELEVATION", 15, weight=700, spacing=2.2))
    if stats.low_m is not None:
        low, high = ("最低", "最高") if zh else ("LOW", "HIGH")
        info = f"{low} {height(stats.low_m)} {eunit}    /    {high} {height(stats.high_m)} {eunit}"
        if stats.elevation_points < stats.points:
            info = ("部分缺失" if zh else "PARTIAL") + "   /   " + info
        parts.append(_text(940, 1140, info, 16, face=_MONO, anchor="end"))
    for y in ((1160, 1213, 1266) if stats.elevation_points else (1160, 1266)):
        parts.append(f'<path d="M60 {y}H940" stroke="{p.ink}" stroke-opacity=".22" stroke-dasharray="3 5"/>')
    runs = _profile_paths(track, stats)
    if not runs:
        parts.append(_text(500, 1222, "无海拔记录" if zh else "No elevation samples", 23, anchor="middle", face=_SERIF))
    else:
        parts.append('<g id="profile">')
        for run in runs:
            if len(run) == 1:
                x, y = run[0]
                parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2.8" fill="{p.accent}"/>')
            else:
                line = _path(run)
                parts.append(f'<path d="{line}V1280H{run[0][0]:.2f}Z" fill="url(#wash)"/>')
                parts.append(f'<path d="{line}" fill="none" stroke="{p.accent}" stroke-width="3.5" '
                             'stroke-linejoin="round" stroke-linecap="round"/>')
        if len(track.segments) > 1:
            # Denote real recording breaks even if both elevations coincide.
            position = 0.0
            previous = 0.0
            for section in track.segments[:-1]:
                position += sum(distance(a, b) for a, b in zip(section, section[1:]))
                x = 60 + WIDTH * position / stats.distance_m
                if x - previous >= 6:
                    parts.append(f'<path d="M{x:.2f} 1159V1280" stroke="{p.page}" stroke-width="5"/>')
                    parts.append(f'<path d="M{x:.2f} 1159V1280" stroke="{p.ink}" stroke-width="1.2" '
                                 'stroke-dasharray="4 4"/>')
                    previous = x
        parts.append("</g>")
    parts.append(f'<path d="M60 1280H940" stroke="{p.ink}" stroke-width="1.5"/>')
    for i in range(5):
        x = 60 + i * WIDTH / 4
        anchor = "start" if i == 0 else "end" if i == 4 else "middle"
        parts.append(f'<path d="M{x} 1280v10" stroke="{p.ink}" stroke-width="1.5"/>')
        parts.append(_text(x, 1313, f"{length(i * dist / 4)} {dunit}", 16, anchor=anchor, face=_MONO))
    note = "轨迹回声线  /  非地形等高线" if zh else "TRACE ECHOES  /  NOT TERRAIN"
    parts.append(_text(60, 1361, note, 13, spacing=1.9, weight=700))
    coverage = f"{stats.elevation_coverage:.0%}"
    if 0 < stats.elevation_coverage < 0.005:
        coverage = "<1%"
    elif 0.995 <= stats.elevation_coverage < 1:
        coverage = ">99%"
    label = "海拔覆盖率" if zh else "ELEVATION COVERAGE"
    parts.append(_text(940, 1361, f"{label}  {coverage}", 13,
                       spacing=1.9, weight=700, anchor="end"))
    return "\n".join(parts)


def render_svg(track: Track, *, title: str | None = None, theme: str = "pine", language: str = "en",
               paper: str = "A4", units: str = "metric", spacing_m: float | None = None) -> str:
    """Render a north-up print. Optional resampling affects the map only."""
    if theme not in THEMES or paper not in PAPERS or units not in {"metric", "imperial"}:
        raise ValueError("unknown theme, paper size or unit system")
    if language not in {"en", "zh"}:
        raise ValueError("unknown poster language")
    zh = language == "zh"
    if title is None:
        title = "山野足迹" if zh else "Open Trail"
    heading = _heading(title)
    stats = measure(track)
    if stats.distance_m < 0.001:
        raise ValueError("a poster needs at least one segment with movement")
    chart = project(track if spacing_m is None else resample(track, spacing_m))
    width, height = PAPERS[paper]
    p = THEMES[theme]
    imperial = units == "imperial"
    label = "SEGMENT" if stats.segments == 1 else "SEGMENTS"
    if zh:
        counter = f"{stats.segments:02} 轨段   /   {stats.points:,} 轨迹点"
        desc = f"{stats.segments} 段轨迹，共 {stats.points:,} 点。正北朝上。回声线不代表地形。"
    else:
        counter = f"{stats.segments:02} {label}   /   {stats.points:,} POINTS"
        desc = f"{stats.segments} {label.lower()}, {stats.points:,} points. North up. Rings echo the route, not terrain."
    return "\n".join([
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}mm" height="{height}mm" '
        f'viewBox="0 0 1000 1414" xml:lang="{language}" fill="{p.ink}" role="img" aria-labelledby="name description">',
        f'<title id="name">{escape(title)}</title><desc id="description">{desc}</desc>',
        '<defs>',
        f'<clipPath id="plate"><rect width="{WIDTH}" height="{HEIGHT}"/></clipPath>',
        '<linearGradient id="wash" x1="0" x2="0" y1="0" y2="1">',
        f'<stop stop-color="{p.accent}" stop-opacity=".38"/>',
        f'<stop offset="1" stop-color="{p.accent}" stop-opacity=".07"/></linearGradient>',
        '</defs>',
        f'<rect width="1000" height="1414" fill="{p.page}"/>',
        f'<path d="M60 74L80 44L89 58L99 42L121 74H108L99 60L89 76L80 62L72 74Z" fill="{p.accent}"/>',
        _text(136, 72, "RIDGEPRINT", 23, spacing=4, weight=700),
        _text(940, 70, counter,
              17, anchor="end", face=_MONO, spacing=1.4),
        heading,
        _plate(chart, p, imperial, zh),
        _summary(track, stats, p, imperial, zh),
        "</svg>\n",
    ])
