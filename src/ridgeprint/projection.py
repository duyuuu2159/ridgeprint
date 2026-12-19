"""Local, north-up cartography. All output coordinates are in map-panel units."""

from __future__ import annotations

from dataclasses import dataclass
from math import cos, radians, remainder

from .geometry import RADIUS
from .model import Track

WIDTH = 880
HEIGHT = 744
XY = tuple[float, float]


@dataclass(slots=True)
class Map:
    paths: list[list[XY]]
    pixels_per_m: float


def project(track: Track) -> Map:
    """Unwrap the shortest longitude changes before fitting an equirectangular map."""
    south = min(p.lat for segment in track.segments for p in segment)
    north = max(p.lat for segment in track.segments for p in segment)
    parallel = cos(radians((north + south) / 2))
    prev = track.segments[0][0].lon
    west = east = x = 0.0
    paths: list[list[XY]] = []
    for segment in track.segments:
        path = []
        for p in segment:
            x += radians(remainder(p.lon - prev, 360)) * parallel * RADIUS
            prev = p.lon
            west, east = min(x, west), max(x, east)
            path.append((x, radians(north - p.lat) * RADIUS))
        paths.append(path)
    span_x = east - west
    span_y = radians(north - south) * RADIUS
    if max(span_x, span_y) < 1e-3:
        raise ValueError("no visible movement; check route and sample spacing")
    factor = min((WIDTH - 138) / (span_x or 1e-6), (HEIGHT - 150) / (span_y or 1e-6))
    dx, dy = (WIDTH - span_x * factor) / 2, (HEIGHT - span_y * factor) / 2
    # Cull only sub-pixel repeats. Keep the exact endpoint even on a closed loop.
    for i, path in enumerate(paths):
        output: list[XY] = []
        for j, (x, y) in enumerate(path):
            u, v = dx + (x - west) * factor, dy + y * factor
            if not output or j == len(path) - 1 or (
                (output[-1][0] - u) ** 2 + (output[-1][1] - v) ** 2 >= 0.7 ** 2
            ):
                output.append((u, v))
        paths[i] = output
    return Map(paths, factor)
