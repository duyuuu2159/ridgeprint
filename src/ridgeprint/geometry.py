"""Segment-aware spherical distances, endpoint clipping and regular sampling."""

from __future__ import annotations

from itertools import pairwise
from math import asin, atan2, cos, degrees, isfinite, pi, radians, remainder, sin, sqrt

from .model import MAX_POINTS, Point, Segment, Stats, Track

RADIUS = 6_371_008.8


def distance(a: Point, b: Point) -> float:
    """Short-arc spherical distance. Elevation is deliberately not a distance axis."""
    dlat = radians(b.lat - a.lat)
    dlon = radians(remainder(b.lon - a.lon, 360))
    h = sin(dlat / 2) ** 2 + cos(radians(a.lat)) * cos(radians(b.lat)) * sin(dlon / 2) ** 2
    return 2 * RADIUS * asin(sqrt(min(1.0, h)))


def _interpolate(a: Point, b: Point, offset: float, length: float) -> Point:
    if offset <= 0:
        return a
    if offset >= length:
        return b
    angle = length / RADIUS
    if pi - angle < 1e-10:
        raise ValueError("cannot interpolate an antipodal edge")
    t = offset / length
    # Spherical linear interpolation on the unit sphere; atan2 wraps at ±180°.
    x, y = sin(angle * (1 - t)), sin(angle * t)
    lat1, lat2, lon1, lon2 = map(radians, (a.lat, b.lat, a.lon, b.lon))
    u = x * cos(lat1) * cos(lon1) + y * cos(lat2) * cos(lon2)
    v = x * cos(lat1) * sin(lon1) + y * cos(lat2) * sin(lon2)
    w = x * sin(lat1) + y * sin(lat2)
    ele = None if a.ele is None or b.ele is None else a.ele + (b.ele - a.ele) * t
    return Point(degrees(atan2(w, sqrt(u * u + v * v))), degrees(atan2(v, u)), ele)


def measure(track: Track) -> Stats:
    """Compute totals on adjacent pairs only. Unknown is not the same as zero."""
    low = high = None
    total = covered = up = down = 0.0
    points = observations = pairs = 0
    for segment in track.segments:
        points += len(segment)
        for p in segment:
            if p.ele is not None:
                observations += 1
                low = p.ele if low is None else min(low, p.ele)
                high = p.ele if high is None else max(high, p.ele)
        for a, b in pairwise(segment):
            length = distance(a, b)
            total += length
            if a.ele is not None and b.ele is not None:
                pairs += 1
                covered += length
                up += max(0.0, b.ele - a.ele)
                down += max(0.0, a.ele - b.ele)
    return Stats(
        len(track.segments), points, total, observations,
        covered / total if total else 0.0, low, high,
        up if pairs else None, down if pairs else None,
    )


def trim(track: Track, metres: float) -> Track:
    """Remove a distance at both ends of the journey, not at every recording gap."""
    if not isfinite(metres) or metres < 0:
        raise ValueError("trim distance must be finite and non-negative")
    if metres == 0:
        return track
    start, stop = metres, measure(track).distance_m - metres
    if start >= stop:
        raise ValueError("trim leaves no travel; use less than half the route distance")
    result: list[Segment] = []
    position = 0.0
    for segment in track.segments:
        clipped: list[Point] = []
        if len(segment) == 1 and start < position < stop:
            clipped.append(segment[0])
        for a, b in pairwise(segment):
            length = distance(a, b)
            end = position + length
            if end > start and position < stop:
                if not clipped:
                    clipped.append(_interpolate(a, b, start - position, length))
                clipped.append(b if end <= stop else _interpolate(a, b, stop - position, length))
            position = end
        if clipped:
            result.append(tuple(clipped))
        if position >= stop:
            break
    return Track(tuple(result))


def resample(track: Track, spacing_m: float) -> Track:
    """Regular distance samples, restarting at every segment and retaining endpoints."""
    if not isfinite(spacing_m) or spacing_m <= 0:
        raise ValueError("sample spacing must be finite and positive")
    result: list[Segment] = []
    count = 0
    for segment in track.segments:
        samples = [segment[0]]
        position = 0.0
        for a, b in pairwise(segment):
            length = distance(a, b)
            end = position + length
            if end > (MAX_POINTS - count - 1) * spacing_m:
                raise ValueError(f"resampling exceeds {MAX_POINTS:,} points; use wider spacing")
            while len(samples) * spacing_m < end:
                offset = len(samples) * spacing_m - position
                samples.append(_interpolate(a, b, offset, length))
            position = end
        if len(segment) > 1:
            samples.append(segment[-1])
        count += len(samples)
        if count > MAX_POINTS:
            raise ValueError(f"resampling exceeds {MAX_POINTS:,} points; use wider spacing")
        result.append(tuple(samples))
    return Track(tuple(result))
