"""Bounded, streaming GPX reader. No DOM, remote resources or metadata import."""

from __future__ import annotations

from os import PathLike
from typing import BinaryIO
from xml.parsers import expat

from .model import MAX_POINTS, MAX_SEGMENTS, Point, Segment, Track

MAX_BYTES = 128 * 1024 * 1024
_NAMESPACES = {"", "http://www.topografix.com/GPX/1/0", "http://www.topografix.com/GPX/1/1"}
_SEGMENTS = {("gpx", "trk", "trkseg"), ("gpx", "rte")}
_POINTS = {("gpx", "trk", "trkseg", "trkpt"), ("gpx", "rte", "rtept")}


def _number(text: str) -> float:
    # Python float() alone accepts underscores and non-ASCII digits.
    if len(text) > 80 or not text.isascii() or "_" in text:
        raise ValueError("invalid GPX number")
    return float(text)


class _Reader:
    def __init__(self) -> None:
        self.namespace = ""
        self.path: tuple[str, ...] = ()
        self.segments: list[Segment] = []
        self.segment: list[Point] = []
        self.ele: str | None = None
        self.count = 0

    @staticmethod
    def reject_dtd(*_args: object) -> None:
        raise ValueError("DOCTYPE is not supported")

    def start(self, name: str, attrs: dict[str, str]) -> None:
        namespace, _, local = name.rpartition("|")
        if not self.path:
            if local != "gpx" or namespace not in _NAMESPACES:
                raise ValueError("expected a GPX 1.0 or 1.1 document")
            self.namespace = namespace
        if len(self.path) >= 64:
            raise ValueError("XML nesting too deep")
        self.path += (local if namespace == self.namespace else "",)
        if self.path in _POINTS:
            self.count += 1
            if self.count > MAX_POINTS:
                raise ValueError(f"more than {MAX_POINTS:,} points")
            try:
                self.lat = _number(attrs["lat"])
                self.lon = _number(attrs["lon"])
            except (KeyError, ValueError):
                raise ValueError(f"bad coordinates at point {self.count}") from None
            self.ele = None
        elif self.path[-1] == "ele" and self.path[:-1] in _POINTS:
            if self.ele is not None:
                raise ValueError(f"duplicate elevation at point {self.count}")
            self.ele = ""
        elif self.path[-2:-1] == ("ele",) and self.path[:-2] in _POINTS:
            raise ValueError(f"bad elevation at point {self.count}")

    def data(self, text: str) -> None:
        if self.ele is not None and self.path[-1:] == ("ele",) and self.path[:-1] in _POINTS:
            if len(self.ele) + len(text) > 80:
                raise ValueError(f"elevation too long at point {self.count}")
            self.ele += text

    def end(self, _name: str) -> None:
        if self.path in _POINTS:
            try:
                ele = _number(self.ele) if self.ele is not None else None
                self.segment.append(Point(self.lat, self.lon, ele))
            except ValueError:
                raise ValueError(f"invalid coordinates or elevation at point {self.count}") from None
        elif self.path in _SEGMENTS and self.segment:
            if len(self.segments) >= MAX_SEGMENTS:
                raise ValueError(f"more than {MAX_SEGMENTS:,} segments")
            self.segments.append(tuple(self.segment))
            self.segment = []
        self.path = self.path[:-1]

    def parse(self, stream: BinaryIO) -> Track:
        parser = expat.ParserCreate(namespace_separator="|")
        parser.StartDoctypeDeclHandler = self.reject_dtd
        parser.StartElementHandler = self.start
        parser.EndElementHandler = self.end
        parser.CharacterDataHandler = self.data
        total = 0
        try:
            while chunk := stream.read(64 * 1024):
                total += len(chunk)
                if total > MAX_BYTES:
                    raise ValueError("GPX exceeds the 128 MiB input limit")
                parser.Parse(chunk, False)
            parser.Parse(b"", True)
        except (expat.ExpatError, LookupError, UnicodeError):
            raise ValueError(f"malformed or unsupported XML near line {parser.ErrorLineNumber}") from None
        return Track(tuple(self.segments))


def load_gpx(source: str | PathLike[str] | BinaryIO) -> Track:
    """Read track segments and routes in file order; ignore metadata and waypoints."""
    if isinstance(source, (str, PathLike)):
        with open(source, "rb") as stream:
            return _Reader().parse(stream)
    return _Reader().parse(source)
