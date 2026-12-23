"""Console adapter; all substantive computation is also available as a library."""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from . import PAPERS, THEMES, Stats, __version__, load_gpx, measure, render_svg, trim


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ridgeprint", allow_abbrev=False,
        description="离线生成 GPX 轨迹海报（SVG）和公制统计数据（JSON）。",
        epilog="不指定输出时，将公制 JSON 写到标准输出。用 - 表示标准输入或标准输出。",
    )
    parser.add_argument("source", metavar="TRACK.gpx", help="GPX 轨迹或路线文件")
    parser.add_argument("-o", "--output", metavar="POSTER.svg", help="写入可打印 SVG 海报")
    parser.add_argument("--json", metavar="STATS.json", help="输出公制 JSON，字段固定为英文")
    parser.add_argument("--language", choices=("en", "zh"), default="zh", help="海报和提示语言（默认中文）")
    parser.add_argument("--title", help="海报标题（1–64 个可打印字符）")
    parser.add_argument("--theme", choices=THEMES, default="pine", help="海报配色（默认 pine）")
    parser.add_argument("--paper", choices=PAPERS, default="A4", help="纸张尺寸（默认 A4）")
    parser.add_argument("--units", choices=("metric", "imperial"), default="metric",
                        help="海报和摘要单位；JSON、裁剪和采样始终使用米")
    parser.add_argument("--trim", type=float, default=0.0, metavar="METRES",
                        help="统计前沿轨迹从首尾各裁去指定米数，不跨越断点计算距离")
    parser.add_argument("--spacing", type=float, metavar="METRES",
                        help="仅对海报地图重采样，单位为米，需同时指定 --output")
    parser.add_argument("--force", action="store_true", help="允许替换已有输出，不能覆盖输入")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--summary", action="store_true",
                        help="成功后将裁剪后的路线摘要写到标准错误，不混入 SVG 或 JSON")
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


def _summary(stats: Stats, units: str, language: str) -> str:
    """Describe the measured route, not the resampled artwork. No source path or coordinates."""
    imperial = units == "imperial"
    distance = stats.distance_m / (1609.344 if imperial else 1000)
    unit = "mi" if imperial else "km"
    height = "ft" if imperial else "m"
    up = "—" if stats.ascent_m is None else (
        f"{stats.ascent_m / (0.3048 if imperial else 1):,.1f} {height}"
    )
    coverage = f"{stats.elevation_coverage:.1%}"
    if 0 < stats.elevation_coverage < 0.0005:
        coverage = "<0.1%"
    elif 0.9995 <= stats.elevation_coverage < 1:
        coverage = ">99.9%"
    if language == "zh":
        if not stats.elevation_points:
            coverage = "无海拔记录"
        elif not stats.distance_m:
            coverage = "无移动距离"
        return (f"共 {stats.segments} 段，{stats.points:,} 个轨迹点 | "
                f"总里程 {distance:,.2f} {unit} | 累计爬升 {up} | 海拔覆盖率：{coverage}")
    if not stats.elevation_points:
        coverage = "no elevation data"
    elif not stats.distance_m:
        coverage = "no movement"
    return (f"Segments: {stats.segments} | Points: {stats.points:,} | "
            f"Distance: {distance:,.2f} {unit} | Ascent: {up} | Elevation coverage: {coverage}")


def _hint(error: Exception) -> str:
    if isinstance(error, FileNotFoundError):
        return "找不到 GPX 文件或输出目录，请检查路径"
    if isinstance(error, PermissionError):
        return "没有读写权限，请检查文件或输出目录"
    message = str(error)
    line = re.fullmatch(r"malformed or unsupported XML near line (\d+)", message)
    if line:
        return f"第 {line[1]} 行附近的 XML 不完整或不受支持，请检查 GPX 标签"
    point = re.fullmatch(r"(.+) at point (\d+)", message)
    if point:
        issue = {
            "bad coordinates": "坐标错误，请检查 lat 和 lon",
            "duplicate elevation": "含重复的 ele 海拔标签",
            "bad elevation": "海拔格式错误",
            "elevation too long": "海拔数值过长",
            "invalid coordinates or elevation": "坐标或海拔超出有效范围",
        }.get(point[1], point[1])
        return f"第 {point[2]} 个轨迹点：{issue}"
    hints = {
        "--spacing requires --output": "--spacing 仅用于绘图，请同时指定 -o 海报.svg 或移除 --spacing",
        "only one output can use stdout": "不能同时把 SVG 和 JSON 写到标准输出，请为其中一个指定文件",
        "output directory does not exist": "输出目录不存在，请先创建目录",
        "expected a regular, non-symlink output file": "请指定普通文件，不要使用目录或符号链接",
        "input and output paths must all be different": "输入、SVG 和 JSON 路径必须各不相同",
        "output already exists; use --force to replace it": "输出文件已存在，请换名；确认要替换时才使用 --force",
        "trim distance must be finite and non-negative": "--trim 应为非负的有限米数",
        "trim leaves no travel; use less than half the route distance": "--trim 是每端裁去的米数，必须小于总里程的一半",
        "sample spacing must be finite and positive": "--spacing 必须是大于 0 的有限米数",
        "trace too complex to print; use wider sample spacing": "轨迹过于复杂，请增大 --spacing 的米数",
        "expected a GPX 1.0 or 1.1 document": "请选择 GPX 1.0 或 1.1 文件",
        "expected non-empty GPX track segments or routes": "未找到轨迹点，请检查是否含 trkpt 或 rtept，而非只有航点",
        "title must contain 1–64 printable characters": "标题须含 1–64 个可打印字符，不能全为空白",
        "a poster needs at least one segment with movement": "海报至少需要一段有移动距离的轨迹；只看统计可去掉 -o",
        "no visible movement; check route and sample spacing": "无法绘制移动路径，请检查轨迹或减小 --spacing",
        "GPX exceeds the 128 MiB input limit": "GPX 超过 128 MiB，请先拆分文件",
        "DOCTYPE is not supported": "不支持含 DOCTYPE 声明的 GPX",
        "invalid GPX number": "GPX 中存在无效数值",
    }
    return hints.get(message, message)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stderr, sys.stdout):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    args = _parser().parse_args(argv)
    if args.output == "" or args.json == "":
        message = "输出路径不能为空" if args.language == "zh" else "empty output path"
        print(f"ridgeprint: {message}", file=sys.stderr)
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
        stats = measure(track) if args.json or args.summary else None
        if args.json:
            results[args.json] = json.dumps(stats.to_dict(), indent=2, allow_nan=False) + "\n"
        for name, content in results.items():
            _publish(name, content.encode("utf-8"), args.force)
        if args.summary:
            print(_summary(stats, args.units, args.language), file=sys.stderr)
    except (OSError, ValueError) as error:
        message = _hint(error) if args.language == "zh" else str(error)
        print(f"ridgeprint: {message}", file=sys.stderr)
        return 2
    return 0
