> **Development has moved.** [Open the maintained project](https://github.com/duyuuu2159/opensource-lab/tree/main/kits/ridgeprint). This repository preserves the original versions and history.

# RidgePrint

[简体中文](README.zh-CN.md) · Python 3.10+ · MIT · Zero runtime dependencies

**Offline GPX → print-ready SVG.**

| [Pine](examples/glasswind.svg) | [Tide](examples/tide.svg) | [Ink](examples/estuary.svg) |
|:---:|:---:|:---:|
| ![Glasswind Pass](examples/glasswind.svg) | ![Split dateline trail](examples/tide.svg) | ![No elevation](examples/estuary.svg) |

RidgePrint turns a hiking or cycling GPX file into a self contained vector poster with:

- a north up route plate, start and finish marks, scale bar and route echoes;
- a distance aligned elevation profile with honest partial coverage;
- stable JSON metrics for scripts and dashboards;
- segment aware distance calculations, dateline safe longitude unwrapping, regular map resampling and endpoint privacy trimming;
- deterministic output with no network, downloaded fonts, map tiles, image downloads or third party runtime dependencies.

The contour like rings are a graphic echo of the route. They are deliberately labelled **NOT TERRAIN** and never claim to be a topographic map.

## Quick start

Requires Python 3.10 or newer. From a checkout run `python -m pip install .` or use the wheel below. For a completely offline source run set `PYTHONPATH=src` and use `python -m ridgeprint` instead.

```powershell
python -m pip install dist/ridgeprint-0.1.0-py3-none-any.whl
ridgeprint examples/glasswind.gpx --language en --title "Glasswind Pass" -o glasswind.svg --json glasswind.json
```

Open `glasswind.svg` in a browser or vector editor. It is a standalone SVG in millimetres with an A4 view.

```text
ridgeprint TRACK.gpx [options]

-o, --output POSTER.svg       SVG poster, or - for stdout
--json STATS.json             metric JSON, or - for stdout
--title TITLE                 1–64 printable characters
--theme pine|tide|ink
--paper A4|A3
--language en|zh               poster labels; JSON keys remain English
--units metric|imperial
--trim METRES                  remove this distance from both journey ends
--spacing METRES               regular map samples; requires --output
--force                        replace existing output files
```

Without `-o` or `--json`, RidgePrint writes metric JSON to stdout. Input and output paths must be distinct. Existing files are protected unless `--force` is supplied, and outputs are staged then atomically published.

The CLI defaults to Chinese labels and diagnostics. Pass `--language en` for English.
Add `--summary` for a post-trim distance, point count, ascent and elevation coverage
on stderr. It never changes stdout, the metric JSON schema or the Python API.
Missing elevation is shown as unknown, not zero.

## Library

```python
from ridgeprint import load_gpx, measure, render_svg, trim

track = load_gpx("track.gpx")
private = trim(track, 80)       # clip 80 m at each end
print(measure(private).to_dict())
svg = render_svg(private, title="North Loop", theme="tide", spacing_m=12)
```

The public model is intentionally small: `Point`, `Track`, `Stats`, `load_gpx`, `measure`, `trim`, `resample`, and `render_svg`.

## GPX behavior

RidgePrint accepts GPX 1.0/1.1 `trk/trkseg/trkpt` and `rte/rtept`, including namespace qualified documents. It streams XML, bounds input to 128 MiB and points to 500,000, ignores waypoints and metadata, and rejects DTDs. Recording gaps remain separate SVG paths and are never counted as distance. Invalid coordinates, malformed XML and duplicate elevations fail with an actionable message.

Missing elevation is preserved as unknown. Distance remains available; ascent and descent become null when no adjacent pair has two elevation samples. Elevation coverage reports the share of travelled distance whose two endpoints have elevation.

Horizontal distance uses a mean-radius sphere; gain/loss is an unsmoothed sum of adjacent elevation changes. Raw GPS noise may inflate totals. The map is a local equirectangular approximation, not a navigation aid. Isolated points are kept, but a print needs a nonstationary segment.

## Privacy and limits

`--trim` clips both ends along the whole journey, interpolating coordinates and elevation on the edge. It does not bridge recording gaps. A trim value must be less than half the route distance. Use an SVG editor or a separate file if you need stronger anonymisation; RidgePrint is a local poster generator, not a privacy guarantee.

Trimming removes distance, not a radius: a loop can revisit its start. Embedded names and timestamps are ignored, but inspect your title and remaining shape before sharing. Output labels rely on local fonts. Each destination is published independently; without `--force` the filesystem must support hard links.

The reader and renderer are designed for ordinary routes and bounded public fixtures. Very dense traces can exceed the 500,000 point or echo raster budget; increase `--spacing` for the map. The original metric calculation still uses the input points.

## Included fictional fixtures

`examples/make_demo.py` creates `glasswind.gpx`, `tide.gpx` (dateline crossing and two segments), and `estuary.gpx` (missing elevation). They describe imaginary trails and are safe examples, not navigation data.

## Development

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
python examples/make_demo.py
python examples/render_gallery.py
python -m pip wheel --no-deps --wheel-dir dist .
```

CI is configured for Python 3.10, 3.12 and 3.14 on Linux and Windows. Building a wheel requires setuptools 77+. Tests and the runtime use only the standard library.

## License

MIT.
