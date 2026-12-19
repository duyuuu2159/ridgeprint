"""Console adapter; all substantive computation is also available as a library."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from . import PAPERS, THEMES, __version__, load_gpx, measure, render_svg, trim


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ridgeprint", allow_abbrev=False,
        description="Turn GPX into a self-contained SVG print or metric JSON. No network.",
        epilog="Without an output option, prints metric JSON. Use - for standard input/output.",
    )
    parser.add_argument("source", metavar="TRACK.gpx")
    parser.add_argument("-o", "--output", metavar="POSTER.svg", help="write the poster")
    parser.add_argument("--json", metavar="STATS.json", help="write metric statistics")
    parser.add_argument("--language", choices=("en", "zh"), default="en", help="poster labels")
    parser.add_argument("--title", help="poster title (1–64 characters)")
    parser.add_argument("--theme", choices=THEMES, default="pine")
    parser.add_argument("--paper", choices=PAPERS, default="A4")
    parser.add_argument("--units", choices=("metric", "imperial"), default="metric")
    parser.add_argument("--trim", type=float, default=0.0, metavar="METRES",
                        help="clip both ends along the route, before statistics")
    parser.add_argument("--spacing", type=float, metavar="METRES",
                        help="resample map only; requires --output")
    parser.add_argument("--force", action="store_true", help="replace existing output files")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def _validate(source: str, destinations: list[str], force: bool) -> None:
    if destinations.count("-") > 1:
        raise ValueError("only one output can use stdout")
    protected = [] if source == "-" else [Path(source)]
    for name in destinations:
        if name == "-":
            continue
        path = Path(name)
        if not path.parent.is_dir():
            raise ValueError("output directory does not exist")
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError("expected a regular, non-symlink output file")
        for other in protected:
            if (path.resolve() == other.resolve()
                    or (path.exists() and other.exists() and path.samefile(other))):
                raise ValueError("input and output paths must all be different")
        if path.exists() and not force:
            raise ValueError("output already exists; use --force to replace it")
        protected.append(path)


def _publish(name: str, content: bytes, force: bool) -> None:
    if name == "-":
        sys.stdout.buffer.write(content)
        return
    path = Path(name)
    tmp = NamedTemporaryFile(dir=path.parent, prefix=".ridgeprint-", delete=False)
    staged = Path(tmp.name)
    try:
        with tmp:
            tmp.write(content)
        if force:
            os.replace(staged, path)
        else:
            # Publish a fully-written file without a check-then-overwrite race.
            os.link(staged, path)
    finally:
        staged.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.output == "" or args.json == "":
        print("ridgeprint: empty output path", file=sys.stderr)
        return 2
    if not args.output and not args.json:
        args.json = "-"
    try:
        if args.spacing is not None and not args.output:
            raise ValueError("--spacing requires --output")
        _validate(args.source, [s for s in (args.output, args.json) if s], args.force)
        track = trim(load_gpx(sys.stdin.buffer if args.source == "-" else args.source), args.trim)
        results = {}
        if args.output:
            results[args.output] = render_svg(
                track, title=args.title, theme=args.theme, paper=args.paper, units=args.units,
                spacing_m=args.spacing, language=args.language,
            )
        if args.json:
            results[args.json] = json.dumps(measure(track).to_dict(), indent=2, allow_nan=False) + "\n"
        for name, content in results.items():
            _publish(name, content.encode("utf-8"), args.force)
    except (OSError, ValueError) as error:
        print(f"ridgeprint: {error}", file=sys.stderr)
        return 2
    return 0
