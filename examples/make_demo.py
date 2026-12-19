"""Generate fictional trails on an imaginary island, not directions or field data."""

from math import cos, exp, pi, sin
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = Path(__file__).parent


def curve(anchors, samples=12):
    """Cardinal spline with slight hand-drawn irregularities."""
    nodes = [anchors[0]] + anchors + [anchors[-1]]
    for i in range(len(anchors) - 1):
        for j in range(samples):
            t = j / samples
            q = (i + t) * pi
            x, y = (
                0.5 * (2 * b + (-a + c) * t + (2*a - 5*b + 4*c - d) * t*t
                       + (-a + 3*b - 3*c + d) * t**3)
                for a, b, c, d in zip(*nodes[i:i+4])
            )
            yield x + 2.1 * sin(q * 2.5) + 0.6 * sin(q * 7), y + 1.8 * cos(q * 3.5)
    yield anchors[-1]


def demo(name, segments, lon0=0.0, elevation=True):
    gpx = ET.Element("gpx", version="1.1", creator="RidgePrint synthetic fixture",
                     xmlns="http://www.topografix.com/GPX/1/1")
    trk = ET.SubElement(gpx, "trk")
    for section, anchors in enumerate(segments):
        seg = ET.SubElement(trk, "trkseg")
        line = list(curve(anchors))
        for i, (x, y) in enumerate(line):
            lat = (y - 300) * 0.000068
            lon = (lon0 + (x - 375) * 0.000068 + 180) % 360 - 180
            point = ET.SubElement(seg, "trkpt", lat=f"{lat:.7f}", lon=f"{lon:.7f}")
            if elevation:
                t = (section + i / (len(line) - 1)) / len(segments)
                height = 462 + sum(
                    amplitude * exp(-((t - peak) / radius) ** 2)
                    for peak, radius, amplitude in [
                        (0.17, .09, 146), (.37, .08, 301), (.58, .13, 623),
                        (.74, .047, 249), (.88, .035, 83),
                    ]
                )
                height += 16 * sin(77*t) + 9 * cos(121*t) + 4 * sin(313*t)
                ET.SubElement(point, "ele").text = f"{height:.1f}"
    ET.indent(gpx)
    ET.ElementTree(gpx).write(HERE / f"{name}.gpx", encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    demo("glasswind", [[
        (15, 42), (45, 101), (32, 145), (89, 177), (142, 156), (173, 185),
        (90, 207), (47, 265), (104, 280), (82, 323), (153, 333), (206, 373),
        (230, 451), (275, 453), (327, 540), (371, 520), (390, 566), (434, 512),
        (423, 466), (487, 439), (462, 381), (412, 351), (385, 289), (430, 259),
        (470, 293), (459, 319), (547, 373), (589, 330), (615, 363), (670, 322),
        (695, 251), (739, 222), (687, 197), (705, 158), (619, 183), (615, 142),
        (533, 105), (458, 99), (399, 61), (377, 117), (325, 130), (278, 184),
        (226, 111), (174, 120), (144, 64), (91, 54), (56, 8),
    ]])
    demo("tide", [
        [(0, 85), (53, 49), (110, 141), (198, 126), (139, 220), (225, 294),
         (261, 392), (328, 370), (349, 462), (436, 492), (413, 550)],
        [(491, 557), (495, 497), (563, 425), (516, 346), (566, 251), (658, 277),
         (718, 238), (689, 151), (756, 89), (704, 12)],
    ], lon0=180.0)
    demo("estuary", [[
        (110, 480), (156, 468), (127, 413), (195, 412), (241, 321), (211, 275),
        (251, 173), (324, 158), (361, 224), (320, 348), (388, 395), (461, 329),
        (516, 359), (534, 304), (491, 226), (536, 183), (507, 78), (602, 53),
    ]], elevation=False)
