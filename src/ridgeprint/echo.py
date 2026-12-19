"""Generate decorative iso-distance rings around the trace, not terrain contours.

The grid is fixed by paper geometry rather than GPX size. It is used for
drawing only: metrics and the foreground polyline never pass through it.
"""

from __future__ import annotations

from math import ceil, hypot

from .projection import HEIGHT, WIDTH, XY

_CELL = 5
_PAD = 3
_COLS = ceil(WIDTH / _CELL) + 2 * _PAD + 1
_ROWS = ceil(HEIGHT / _CELL) + 2 * _PAD + 1
_INTERVAL = 2.8


def _field(paths: list[list[XY]]) -> list[list[float]]:
    """Propagate nearest trace samples in opposite raster scans, then soften."""
    rows, cols = _ROWS, _COLS
    seeds = [[(-1000.0, -1000.0)] * cols for _ in range(rows)]
    budget = 2_000_000
    for path in paths:
        x0, y0 = path[0]
        for x1, y1 in path:
            n = max(1, ceil(hypot(x1 - x0, y1 - y0) * 1.5 / _CELL))
            budget -= n
            if budget < 0:
                raise ValueError("trace too complex to print; use wider sample spacing")
            for k in range(1, n + 1):
                x = _PAD + (x0 + (x1 - x0) * (k / n)) / _CELL
                y = _PAD + (y0 + (y1 - y0) * (k / n)) / _CELL
                seeds[round(y)][round(x)] = (x, y)
            x0, y0 = x1, y1
    grid = [[0.0] * cols for _ in range(rows)]
    for direction in (1, -1):
        rows_order = range(rows)[::direction]
        cols_order = range(cols)[::direction]
        for y in rows_order:
            for x in cols_order:
                best = seeds[y][x]
                value = (x - best[0]) ** 2 + (y - best[1]) ** 2
                for i, j in ((x - direction, y), (x - 1, y - direction),
                             (x, y - direction), (x + 1, y - direction)):
                    if 0 <= i < cols and 0 <= j < rows:
                        u, v = seeds[j][i]
                        d2 = (u - x) ** 2 + (v - y) ** 2
                        if d2 < value:
                            value, best = d2, (u, v)
                seeds[y][x] = best
                grid[y][x] = value ** 0.5
    for _ in range(3):
        nxt = [row.copy() for row in grid]
        for y in range(1, rows - 1):
            up, row, down = grid[y - 1:y + 2]
            for x in range(1, cols - 1):
                nxt[y][x] = (
                    4 * row[x] + 2 * (row[x-1] + row[x+1] + up[x] + down[x])
                    + up[x-1] + up[x+1] + down[x-1] + down[x+1]
                ) / 16
        grid = nxt
    return grid


def _stitch(edges: list[tuple[XY, XY]]) -> str:
    """Join crossing segments, starting at open ends before visiting closed rings."""
    graph: dict[XY, list[XY]] = {}
    for a, b in edges:
        graph.setdefault(a, []).append(b)
        graph.setdefault(b, []).append(a)
    paths: list[str] = []
    ends = [v for v, neighbours in graph.items() if len(neighbours) == 1]
    for start in ends + list(graph):
        if not graph[start]:
            continue
        points = [start]
        while graph[points[-1]]:
            u = points[-1]
            v = graph[u].pop()
            graph[v].remove(u)
            points.append(v)
        if len(points) < 5 and points[-1] == start:
            continue
        # Keep every other cell intersection; the field is already low-pass filtered.
        chosen = points[:-1:2] + [points[-1]]
        coords = " ".join(f"{x:.1f},{y:.1f}" for x, y in chosen)
        paths.append("M" + coords + ("Z" if points[-1] == start else ""))
    return "".join(paths)


def echoes(paths: list[list[XY]]) -> tuple[str, str]:
    """March each cell once. Adjacent cells share exactly ordered edge endpoints."""
    grid = _field(paths)
    layers: dict[int, list[tuple[XY, XY]]] = {}
    for y in range(_ROWS - 1):
        for x in range(_COLS - 1):
            a, b = grid[y][x:x + 2]
            c, d = grid[y + 1][x:x + 2]
            k = int(min(a, b, c, d) / _INTERVAL) + 1
            while k * _INTERVAL <= max(a, b, c, d):
                level = k * _INTERVAL
                crossings = []
                left, top = (x - _PAD) * _CELL, (y - _PAD) * _CELL
                if (a < level) != (b < level):
                    crossings.append((left + (level - a) / (b - a) * _CELL, top))
                if (b < level) != (d < level):
                    crossings.append((left + _CELL, top + (level - b) / (d - b) * _CELL))
                if (c < level) != (d < level):
                    crossings.append((left + (level - c) / (d - c) * _CELL, top + _CELL))
                if (a < level) != (c < level):
                    crossings.append((left, top + (level - a) / (c - a) * _CELL))
                if len(crossings) == 4 and (a < level) == (a + b + c + d > 4 * level):
                    crossings.reverse()
                    crossings.append(crossings.pop(0))
                layer = layers.setdefault(k, [])
                layer.extend(zip(crossings[::2], crossings[1::2]))
                k += 1
    thin, thick = [], []
    for k, edges in layers.items():
        (thin if k % 5 else thick).append(_stitch(edges))
    return "".join(thin), "".join(thick)
