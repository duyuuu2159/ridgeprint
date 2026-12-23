"""Immutable public route types. Elevations and all distances are in metres."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from math import isfinite
from typing import Any

MAX_POINTS = 500_000
MAX_SEGMENTS = 10_000


@dataclass(frozen=True, slots=True)
class Point:
    lat: float
    lon: float
    ele: float | None = None

    def __post_init__(self) -> None:
        if (isinstance(self.lat, bool) or not isinstance(self.lat, (int, float))
                or isinstance(self.lon, bool) or not isinstance(self.lon, (int, float))
                or not isfinite(self.lat) or not isfinite(self.lon)
                or not -90 <= self.lat <= 90 or not -180 <= self.lon <= 180):
            raise ValueError("latitude or longitude outside valid range")
        if self.ele is not None and (
            isinstance(self.ele, bool) or not isinstance(self.ele, (int, float))
            or not isfinite(self.ele) or abs(self.ele) > 100_000
        ):
            raise ValueError("invalid elevation (expected metres)")


Segment = tuple[Point, ...]


@dataclass(frozen=True, slots=True)
class Track:
    segments: tuple[Segment, ...]

    def __post_init__(self) -> None:
        try:
            segments = tuple(tuple(segment) for segment in self.segments)
        except TypeError:
            raise ValueError("expected non-empty GPX track segments or routes") from None
        if not segments or not all(segments):
            raise ValueError("expected non-empty GPX track segments or routes")
        if any(not isinstance(point, Point) for segment in segments for point in segment):
            raise ValueError("expected Point objects in every segment")
        if len(segments) > MAX_SEGMENTS:
            raise ValueError(f"more than {MAX_SEGMENTS:,} segments")
        if sum(map(len, segments)) > MAX_POINTS:
            raise ValueError(f"more than {MAX_POINTS:,} points")
        object.__setattr__(self, "segments", segments)


@dataclass(frozen=True, slots=True)
class Stats:
    segments: int
    points: int
    distance_m: float
    elevation_points: int
    elevation_coverage: float
    low_m: float | None
    high_m: float | None
    ascent_m: float | None
    descent_m: float | None

    def to_dict(self) -> dict[str, Any]:
        """Stable metric JSON fields, rounded only at the output boundary."""
        return {
            key: round(value, 6 if key == "elevation_coverage" else 3)
            if isinstance(value, float) else value
            for key, value in asdict(self).items()
        }
