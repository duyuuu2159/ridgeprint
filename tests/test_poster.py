from io import BytesIO
from pathlib import Path
from unittest import TestCase
from xml.etree import ElementTree as ET

from ridgeprint import Point, Track, load_gpx, render_svg
from ridgeprint.poster import _profile_paths
from ridgeprint.geometry import measure

BASE = Path(__file__).resolve().parents[1] / "examples"
LINE = Track(((Point(0, 0, 9), Point(0, .02, 9)),))


class PosterTests(TestCase):
    def test_print_size_and_self_containment(self):
        doc = ET.fromstring(render_svg(LINE, paper="A3", theme="tide", units="imperial"))
        self.assertEqual((doc.get("width"), doc.get("height")), ("297mm", "420mm"))
        for node in doc.iter():
            self.assertNotIn(node.tag.split("}")[-1], {"image", "script", "use", "foreignObject"})
            self.assertFalse(any(attr.endswith("href") for attr in node.attrib))
        self.assertIn("mi", "".join(doc.itertext()))
        self.assertIn("ft", "".join(doc.itertext()))
        self.assertIn("NOT TERRAIN", "".join(doc.itertext()))

    def test_user_title_is_literal_and_input_metadata_is_not_imported(self):
        title = '山谷 & <script>"Hello"</script>'
        route = load_gpx(BytesIO(b'<gpx><rte><name>alice-private-home</name><rtept lat="1" lon="2"/>'
                                 b'<rtept lat="2" lon="3"/></rte></gpx>'))
        svg = render_svg(route, title=title)
        self.assertNotIn("alice-private-home", svg)
        self.assertNotIn("<script>", svg)
        self.assertEqual(ET.fromstring(svg).find("{*}title").text, title)

    def test_missing_and_sparse_elevation(self):
        svg = render_svg(load_gpx(BASE / "estuary.gpx"), theme="ink")
        self.assertIn("No elevation samples", svg)
        self.assertNotIn('id="profile"', svg)
        route = Track(((Point(0, 0, 2), Point(1, 1), Point(2, 2, 8)),))
        sparse = ET.fromstring(render_svg(route))
        self.assertIn("PARTIAL", "".join(sparse.itertext()))
        profile = sparse.find(".//*[@id='profile']")
        self.assertEqual(len(profile.findall("{*}circle")), 2)
        self.assertFalse(profile.findall("{*}path"))

    def test_dateline_segments_are_not_connected(self):
        svg = render_svg(load_gpx(BASE / "tide.gpx"))
        doc = ET.fromstring(svg)
        route = doc.find(".//*[@id='route']")
        self.assertEqual(route.get("d").count("M"), 2)
        self.assertIn("02 SEGMENTS", svg)
        self.assertIn('stroke-dasharray="4 4"', svg)

    def test_flat_profile_and_repeated_render(self):
        svg = render_svg(LINE)
        self.assertEqual(svg, render_svg(LINE))
        self.assertEqual(_profile_paths(LINE, measure(LINE)), [[(60, 1213), (940, 1213)]])

    def test_profile_retains_min_and_max_despite_map_resampling(self):
        section = tuple(Point(0, i / 1e6, 130 if i == 7502 else -10 if i == 7503 else 0)
                        for i in range(12000))
        route = Track((section,))
        run = _profile_paths(route, measure(route))[0]
        self.assertIn(1160, [y for _, y in run])
        self.assertIn(1266, [y for _, y in run])
        self.assertLess(len(run), 3600)
        svg = render_svg(route, spacing_m=250)
        self.assertIn("12,000 POINTS", svg)
        self.assertIn("HIGH 130 m", svg)

    def test_bad_render_options(self):
        for args in ({"title": ""}, {"title": "A" * 65}, {"title": "x\x00"}, {"title": "\ud800"},
                     {"theme": "other"}, {"paper": "A5"}, {"units": "yards"}, {"language": "other"}, {"spacing_m": -1}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                render_svg(LINE, **args)

    def test_chinese_labels_and_default_title(self):
        svg = render_svg(LINE, language="zh")
        doc = ET.fromstring(svg)
        self.assertEqual(doc.find("{*}title").text, "山野足迹")
        self.assertIn("海拔剖面", svg)
        self.assertIn("总里程", svg)
        self.assertIn("非地形等高线", svg)
        self.assertIn("轨迹点", svg)

    def test_no_visible_travel(self):
        for route in (Track(((Point(1, 1),),)), Track(((Point(2, 1), Point(2, 1)),))):
            with self.assertRaisesRegex(ValueError, "movement"):
                render_svg(route)
        loop = Track(((Point(0, 0), Point(1, 0), Point(0, 0)),))
        with self.assertRaisesRegex(ValueError, "sample spacing"):
            render_svg(loop, spacing_m=1e6)
