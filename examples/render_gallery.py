"""Recreate the example prints with the local source or an installed wheel."""

import json
from pathlib import Path

from ridgeprint import load_gpx, measure, render_svg, trim

HERE = Path(__file__).parent
CASES = [
    ("glasswind", "glasswind", 0, {"title": "Glasswind Pass"}),
    ("tide", "tide", 0, {"title": "Tide Divide", "theme": "tide", "units": "imperial"}),
    ("estuary", "estuary", 0, {"title": "Quiet Estuary", "theme": "ink"}),
    ("glasswind", "glasswind-zh", 300, {"language": "zh", "title": "风穿琉璃岭", "spacing_m": 25}),
]


if __name__ == "__main__":
    for source, stem, cut, options in CASES:
        track = trim(load_gpx(HERE / f"{source}.gpx"), cut)
        poster = render_svg(track, **options)
        (HERE / f"{stem}.svg").write_text(poster, encoding="utf-8", newline="\n")
        if stem == "glasswind":
            metrics = json.dumps(measure(track).to_dict(), indent=2, allow_nan=False)
            (HERE / "glasswind.json").write_text(metrics + "\n", encoding="utf-8", newline="\n")
