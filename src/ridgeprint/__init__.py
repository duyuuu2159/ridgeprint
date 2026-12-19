"""Offline GPX cartography and print design."""

from .geometry import distance, measure, resample, trim
from .gpx import load_gpx
from .model import Point, Segment, Stats, Track
from .poster import PAPERS, THEMES, render_svg

__version__ = "0.1.0"
__all__ = [
    "PAPERS", "THEMES", "Point", "Segment", "Stats", "Track", "distance",
    "load_gpx", "measure", "render_svg", "resample", "trim",
]
