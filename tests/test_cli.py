import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from xml.etree import ElementTree as ET

from ridgeprint import __version__

DEMO = Path(__file__).resolve().parents[1] / "examples" / "glasswind.gpx"


class CliTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.source = self.folder / "source file.gpx"
        self.source.write_bytes(DEMO.read_bytes())
        self.svg = self.folder / "trip.svg"
        self.stats = self.folder / "trip.json"

    def cli(self, *args, status=0, data=b""):
        rv = subprocess.run(
            [sys.executable, "-m", "ridgeprint", *map(str, args)], input=data,
            capture_output=True, timeout=40, check=False,
        )
        self.assertEqual(rv.returncode, status, rv.stderr)
        if not status:
            self.assertEqual(rv.stderr, b"")
        else:
            self.assertIn(b"ridgeprint", rv.stderr)
            self.assertNotIn(b"Traceback", rv.stderr)
            self.assertEqual(rv.stdout, b"")
        return rv.stdout

    def test_default_chinese_poster_and_explicit_english(self):
        zh = self.cli(self.source, "-o", "-")
        en = self.cli(self.source, "-o", "-", "--language", "en")
        self.assertIn("山野足迹", ET.fromstring(zh).find("{*}title").text)
        self.assertIn("总里程", zh.decode())
        self.assertIn("Open Trail", en.decode())
        self.assertIn("553 POINTS", en.decode())

    def test_trimmed_summary_uses_stderr_and_never_changes_json(self):
        for language, unit, expected in (("zh", "metric", "总里程 22.61 km"),
                                         ("en", "imperial", "Distance: 14.05 mi")):
            result = subprocess.run(
                [sys.executable, "-m", "ridgeprint", str(self.source), "--trim", "175",
                 "--summary", "--units", unit, "--language", language],
                capture_output=True, timeout=40,
            )
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout, self.cli(self.source, "--trim", 175))
            self.assertIn(expected, result.stderr.decode())
            self.assertNotIn(self.source.name, result.stderr.decode())

    def test_summary_does_not_invent_zero_elevation(self):
        data = b'<gpx><rte><rtept lat="10" lon="0"/><rtept lat="10" lon="1"/></rte></gpx>'
        proc = subprocess.run([sys.executable, "-m", "ridgeprint", "-", "--summary"],
                              input=data, capture_output=True, timeout=40)
        self.assertEqual(proc.returncode, 0)
        self.assertIsNone(json.loads(proc.stdout)["ascent_m"])
        self.assertIn("累计爬升 —", proc.stderr.decode())
        self.assertIn("无海拔记录", proc.stderr.decode())

    def test_diagnostics_name_bad_point_or_missing_option(self):
        for data, flags, expected in (
                (b'<gpx><rte><rtept lat="bad" lon="1"/></rte></gpx>', [], "第 1 个轨迹点"),
                (b"<gpx><trk>", [], "第 1 行附近"),
                (b"", ["--spacing", "5"], "请同时指定 -o")):
            result = subprocess.run(
                [sys.executable, "-m", "ridgeprint", "-", "--summary", *flags],
                input=data, capture_output=True, timeout=40,
            )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, b"")
            self.assertIn(expected, result.stderr.decode())
            self.assertNotIn("总里程 ", result.stderr.decode())

    def test_version(self):
        self.assertEqual(self.cli("--version").decode().strip(), "ridgeprint " + __version__)

    def test_json_default_and_stdin(self):
        stats = json.loads(self.cli(self.source))
        self.assertEqual(stats, json.loads(self.cli("-", data=self.source.read_bytes())))
        self.assertEqual(stats["points"], 553)
        self.assertAlmostEqual(stats["distance_m"], 22964.033, places=3)
        self.assertNotIn("lat", stats)
        self.assertNotIn("lon", stats)

    def test_privacy_trim_precedes_both_outputs(self):
        self.assertEqual(self.cli(self.source, "-o", self.svg, "--json", self.stats,
                                  "--trim", 175, "--spacing", 80, "--units", "imperial",
                                  "--title", "River + Ridge"), b"")
        stats = json.loads(self.stats.read_bytes())
        self.assertAlmostEqual(stats["distance_m"], 22614.033, delta=.002)
        doc = ET.parse(self.svg)
        self.assertEqual(doc.find("{*}title").text, "River + Ridge")
        self.assertIn(f'{stats["points"]:,} 轨迹点', "".join(doc.getroot().itertext()))
        self.assertNotIn("source file", self.svg.read_text(encoding="utf-8"))

    def test_svg_stdout_and_no_elevations(self):
        data = b'<gpx><rte><rtept lat="10" lon="0"/><rtept lat="10" lon="1"/></rte></gpx>'
        raw = self.cli("-", "-o", "-", "--json", self.stats, data=data)
        self.assertEqual(ET.fromstring(raw).get("width"), "210mm")
        self.assertIsNone(json.loads(self.stats.read_bytes())["ascent_m"])

    def test_sources_and_hardlinks_are_protected(self):
        self.cli(self.source, "-o", self.source, "--force", status=2)
        os.link(self.source, self.stats)
        self.cli(self.source, "--json", self.stats, "--force", status=2)
        self.assertEqual(self.source.read_bytes(), DEMO.read_bytes())

    def test_existing_file_requires_force_and_preflights_both_outputs(self):
        self.stats.write_bytes(b"original")
        self.cli(self.source, "-o", self.svg, "--json", self.stats, status=2)
        self.assertFalse(self.svg.exists())
        self.assertEqual(self.stats.read_bytes(), b"original")
        self.cli(self.source, "--json", self.stats, "--force")
        self.assertEqual(json.loads(self.stats.read_bytes())["points"], 553)
        self.assertEqual(list(self.folder.glob(".ridgeprint-*")), [])

    def test_bad_requests_write_nothing(self):
        for args in (("-o", ""), ("-o", "-", "--json", "-"), ("--trim", "inf"), ("--trim", "999999"),
                     ("--spacing", "5"), ("-o", self.svg, "--json", self.svg),
                     ("-o", self.svg, "--json", self.stats, "--title", " "),
                     ("-o", self.svg, "--spacing", "nan"), ("-o", self.folder / "missing" / "x.svg")):
            with self.subTest(args=args):
                self.cli(self.source, *args, status=2)
                self.assertFalse(self.svg.exists())
                self.assertFalse(self.stats.exists())

    def test_malformed_gpx_no_traceback_or_output(self):
        self.cli("-", "-o", self.svg, "--json", self.stats, status=2, data=b"<gpx><trk>")
        self.assertFalse(self.svg.exists())
        self.assertFalse(self.stats.exists())
