from itertools import pairwise
from math import inf, nan
from random import Random
from unittest import TestCase

from ridgeprint import Point, Track, distance, measure, resample, trim
from ridgeprint.projection import project


def equator(*longitudes):
    return tuple(Point(0.0, x, x * 100) for x in longitudes)


class GeometryTests(TestCase):
    def test_distance_equator_and_dateline(self):
        self.assertAlmostEqual(distance(*equator(0, 1)), 111195.08, places=2)
        self.assertAlmostEqual(distance(*equator(179.99, -179.99)), 2223.9016, places=3)
        self.assertEqual(distance(*equator(180, -180)), 0)

    def test_short_arc_projection_across_antimeridian(self):
        route = Track((equator(179.98, -180, -179.98),))
        x, mid, y = [p[0] for p in project(route).paths[0]]
        self.assertLess(x, mid)
        self.assertLess(mid, y)
        self.assertAlmostEqual(mid, (x + y) / 2)
        self.assertAlmostEqual(abs(resample(route, measure(route).distance_m / 2).segments[0][1].lon),
                               180, places=6)

    def test_ignores_recording_gaps_and_elevation_discontinuity(self):
        route = Track((equator(0, 0.1), equator(80, 79.9)))
        stats = measure(route)
        self.assertAlmostEqual(stats.distance_m, 22239.016, places=2)
        self.assertAlmostEqual(stats.ascent_m, 10)
        self.assertAlmostEqual(stats.descent_m, 10)
        self.assertEqual(stats.elevation_coverage, 1)
        self.assertEqual(stats.segments, 2)

    def test_coverage_counts_edge_lengths_not_points(self):
        route = Track(((Point(0, 0, -18), Point(0, 2, 1), Point(0, 3), Point(0, 4, 0)),))
        stats = measure(route)
        self.assertEqual(stats.low_m, -18)
        self.assertEqual(stats.high_m, 1)
        self.assertEqual(stats.ascent_m, 19)
        self.assertEqual(stats.descent_m, 0)
        self.assertEqual(stats.elevation_coverage, 0.5)
        self.assertEqual(stats.elevation_points, 3)

    def test_isolated_elevations_do_not_invent_gain(self):
        route = Track(((Point(1, 3), Point(1, 4, 5), Point(1, 5)),))
        self.assertIsNone(measure(route).ascent_m)
        self.assertIsNone(measure(route).descent_m)
        self.assertEqual(measure(route).high_m, 5)
        self.assertEqual(measure(route).elevation_coverage, 0)

    def test_resampling_keeps_every_boundary_and_spacing(self):
        route = Track((equator(0, 0, .01), equator(42, 42.008), equator(41)))
        sample = resample(route, 250)
        for source, result in zip(route.segments, sample.segments):
            self.assertEqual(source[0], result[0])
            self.assertEqual(source[-1], result[-1])
            for a, b in pairwise(result[:-1]):
                self.assertAlmostEqual(distance(a, b), 250, places=5)
        self.assertEqual(len(sample.segments), 3)

    def test_resample_exact_boundary_and_budget(self):
        route = Track((equator(0, 1),))
        self.assertEqual(resample(route, measure(route).distance_m), route)
        for step in (0, -1, 1e-12, inf, nan):
            with self.subTest(step=step), self.assertRaises(ValueError):
                resample(route, step)

    def test_clip_inside_a_single_edge(self):
        route = Track((equator(0, 1),))
        clipped = trim(route, measure(route).distance_m / 4)
        self.assertAlmostEqual(clipped.segments[0][0].lon, .25)
        self.assertAlmostEqual(clipped.segments[0][-1].ele, 75)
        self.assertAlmostEqual(measure(clipped).distance_m, measure(route).distance_m / 2)

    def test_clip_across_segments_preserves_gaps(self):
        route = Track((equator(0, .01), equator(10, 11), equator(80, 82)))
        cropped = trim(route, 5000)
        self.assertEqual(len(cropped.segments), 2)
        self.assertGreater(cropped.segments[0][0].lon, 10)
        self.assertAlmostEqual(measure(cropped).distance_m, measure(route).distance_m - 10000)

    def test_clip_missing_elevation_on_dateline(self):
        route = Track(((Point(5, 179.99, 0), Point(5, -179.99)),))
        a, b = trim(route, 250).segments[0]
        self.assertGreater(a.lon, 179.99)
        self.assertLess(b.lon, -179.99)
        self.assertIsNone(a.ele)
        self.assertIsNone(b.ele)

    def test_invalid_clip_and_antipodes(self):
        route = Track((equator(0, 1),))
        self.assertIs(trim(route, 0), route)
        for step in (-1, inf, nan, measure(route).distance_m / 2, 10**6):
            with self.subTest(step=step), self.assertRaises(ValueError):
                trim(route, step)
        with self.assertRaisesRegex(ValueError, "antipodal"):
            trim(Track((equator(0, 180),)), 1)

    def test_random_short_arc_clipping_conserves_distance(self):
        rand = Random(102)
        for _ in range(80):
            segment = tuple(Point(rand.uniform(-75, 75), rand.uniform(-180, 180)) for _ in range(7))
            route = Track((segment[:3], segment[3:]))
            initial = measure(route).distance_m
            cut = rand.uniform(0.001, 0.49) * initial
            self.assertAlmostEqual(measure(trim(route, cut)).distance_m, initial - 2 * cut, delta=.001)

    def test_public_model_bounds(self):
        for point in ((inf, 0, 2), (0, nan, None), (0, 0, inf), (-90.1, 5, 0)):
            with self.assertRaises(ValueError):
                Point(*point)
        for segments in ((), ((),)):
            with self.assertRaises(ValueError):
                Track(segments)

    def test_public_model_rejects_boolean_and_non_numeric_coordinates(self):
        for point in ((True, 0), (0, False), ("1", 0), (0, "2"), (0, 0, True), (0, 0, "3")):
            with self.subTest(point=point), self.assertRaises(ValueError):
                Point(*point)

    def test_track_freezes_nested_segments_and_rejects_non_points(self):
        first, second = Point(1, 2), Point(3, 4)
        source = [[first, second]]
        route = Track(source)
        source[0].append(Point(5, 6))
        source.append([Point(7, 8)])
        self.assertEqual(route.segments, ((first, second),))
        with self.assertRaises(AttributeError):
            route.segments[0].append(Point(9, 10))
        for bad in (None, (("not a point",),), ((1,),)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                Track(bad)
