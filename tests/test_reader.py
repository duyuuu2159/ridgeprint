from io import BytesIO
from unittest import TestCase, mock

from ridgeprint import Point, Track, load_gpx


def gpx(body: str) -> BytesIO:
    return BytesIO(f'<gpx><trk><trkseg>{body}</trkseg></trk></gpx>'.encode())


class Fragmented(BytesIO):
    def read(self, size=-1):
        if not 0 < size <= 65536:
            raise AssertionError("reader requested unbounded XML")
        return super().read(3)


class ReaderTests(TestCase):
    def test_gpx10_gpx11_and_unqualified(self):
        for ns in ("", "http://www.topografix.com/GPX/1/0", "http://www.topografix.com/GPX/1/1"):
            with self.subTest(ns=ns):
                xml = f"""<gpx xmlns="{ns}">
                <wpt lat="12" lon="34"/>
                <trk><trkseg/><trkseg><trkpt lat="90" lon="-180">
                <ele>-4.25</ele></trkpt></trkseg></trk>
                <rte><rtept lat="-90" lon="180"/></rte></gpx>"""
                self.assertEqual(load_gpx(Fragmented(xml.encode())),
                                 Track(((Point(90, -180, -4.25),), (Point(-90, 180),))))

    def test_prefixes_extensions_and_nested_metadata(self):
        xml = b"""<g:gpx xmlns:g="http://www.topografix.com/GPX/1/1" xmlns:x="urn:foreign">
        <g:metadata><g:trk><g:trkseg><g:trkpt/></g:trkseg></g:trk></g:metadata>
        <g:trk><g:trkseg><x:trkpt/><g:trkpt lat="0" lon="0">
        <g:extensions><g:ele>4567</g:ele></g:extensions><x:ele>111</x:ele>
        </g:trkpt></g:trkseg></g:trk></g:gpx>"""
        self.assertEqual(load_gpx(BytesIO(xml)).segments[0][0], Point(0, 0))

    def test_rejects_wrong_root_and_empty_files(self):
        for sample in (b"", b"<xml/>", b'<gpx xmlns="foo"/>', b"<gpx></gpx>",
                       b"<gpx><trk><trkseg/></trk></gpx>", b"<gpx>"):
            with self.subTest(sample=sample), self.assertRaises(ValueError):
                load_gpx(BytesIO(sample))

    def test_invalid_coordinates(self):
        for pair in ['lat="0"', 'lon="0"', 'lat="91" lon="0"', 'lat="0" lon="-180.1"',
                     'lat="NaN" lon="1"', 'lat="1" lon="-Inf"', 'lat="2_0" lon="1"']:
            with self.subTest(pair=pair), self.assertRaisesRegex(ValueError, "point 1"):
                load_gpx(gpx(f"<trkpt {pair}/>"))

    def test_invalid_elevations(self):
        for body in ("<ele/>", "<ele>1</ele><ele>2</ele>", "<ele>abc</ele>",
                     "<ele>100001</ele>", "<ele>12<bad/></ele>", "<ele>NaN</ele>",
                     "<ele>" + "1" * 81 + "</ele>"):
            with self.subTest(body=body), self.assertRaisesRegex(ValueError, "point 1"):
                load_gpx(gpx(f'<trkpt lat="1" lon="2">{body}</trkpt>'))

    def test_forbid_doctype_even_when_utf16(self):
        xml = '<!DOCTYPE gpx><gpx/>'
        for encoding in ("utf-8", "utf-16"):
            with self.assertRaisesRegex(ValueError, "DOCTYPE"):
                load_gpx(BytesIO(xml.encode(encoding)))

    def test_depth_and_byte_limits(self):
        with self.assertRaisesRegex(ValueError, "nesting"):
            load_gpx(gpx("<node>" * 64))
        with mock.patch("ridgeprint.gpx.MAX_BYTES", 12), self.assertRaisesRegex(ValueError, "MiB"):
            load_gpx(gpx('<trkpt lat="0" lon="0"/>'))

    def test_segment_and_point_limits(self):
        xml = b'<gpx><rte><rtept lat="1" lon="2"/></rte><rte><rtept lat="0" lon="0"/></rte></gpx>'
        for var in ("MAX_POINTS", "MAX_SEGMENTS"):
            with mock.patch(f"ridgeprint.gpx.{var}", 1), self.assertRaisesRegex(ValueError, "more than"):
                load_gpx(BytesIO(xml))

    def test_malformed_input_does_not_echo_private_fields(self):
        with self.assertRaises(ValueError) as error:
            load_gpx(gpx('<trkpt lat="privatename" lon="2"/>'))
        self.assertNotIn("privatename", str(error.exception))
