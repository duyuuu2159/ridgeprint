"""Exercise the full reader → crop → render path, not a synthetic list of Points."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from xml.etree import ElementTree as ET

from ridgeprint import load_gpx, measure, render_svg, trim


class LargeRouteTests(TestCase):
    def test_hundred_thousand_points(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "long.gpx"
            with source.open("w", encoding="ascii") as target:
                target.write("<gpx><trk><trkseg>")
                for i in range(100_000):
                    target.write(f'<trkpt lat="0" lon="{i/1000000:.6f}"><ele>{i/100:.2f}</ele></trkpt>')
                target.write("</trkseg></trk></gpx>")
            route = load_gpx(source)
        stats = measure(route)
        self.assertEqual(stats.points, 100_000)
        self.assertAlmostEqual(stats.distance_m, 11119.397, delta=.001)
        self.assertAlmostEqual(stats.ascent_m, 999.99)
        self.assertAlmostEqual(stats.descent_m, 0.0)
        clipped = trim(route, 125.0)
        self.assertAlmostEqual(measure(clipped).distance_m, stats.distance_m - 250, places=3)
        svg = render_svg(clipped, spacing_m=20)
        self.assertLess(len(svg), 300_000)
        self.assertIsNotNone(ET.fromstring(svg).find(".//*[@id='profile']"))
