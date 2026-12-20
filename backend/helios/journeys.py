"""Distance-only walks on Delhi's filtered, bidirectional OSM network."""

from __future__ import annotations

import math
import sqlite3
from array import array
from contextlib import closing
from dataclasses import dataclass
from functools import lru_cache
from heapq import heappop, heappush
from pathlib import Path
from threading import Lock
from typing import Any

import numpy as np
from numpy.typing import NDArray

from .geo import PROJECT, Coord
from .models import Problem

type Index = NDArray[np.int32]
type Metres = NDArray[np.float64]
MAX_SNAP_M = 200
_load_lock = Lock()


@dataclass(frozen=True, slots=True)
class _Graph:
    # Vertices retain their OSM identity even where two ways cross at the same coordinates.
    coordinates: NDArray[np.int64]
    x: Metres
    y: Metres
    component: Index
    # One row per original segment, including its metre-space bounding box for snapping.
    a: Index
    b: Index
    xmin: Metres
    xmax: Metres
    ymin: Metres
    ymax: Metres
    # Both directions, grouped into contiguous slices by source vertex.
    offsets: Index
    neighbours: Index
    lengths: Metres


@dataclass(frozen=True, slots=True)
class _Snap:
    a: int
    b: int
    point: Coord
    projected: Coord
    gap: float


def _vertices(path: Path) -> tuple[NDArray[np.int64], Index, Index]:
    uri = path.resolve().as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        rows = np.fromiter(db.execute("SELECT a,b,ax,ay,bx,by FROM walk"), (np.int64, 6))
    if not len(rows) or np.min(rows[:, :2]) <= 0:
        raise ValueError("Empty network or invalid node identifier")

    # Compress signed 64-bit OSM ids to dense array indexes without changing topology.
    _, first, nodes = np.unique(rows[:, :2].ravel(), return_index=True, return_inverse=True)
    points = rows[:, 2:].reshape(-1, 2)
    coordinates = points[first]
    if not np.array_equal(coordinates[nodes], points):
        raise ValueError("Inconsistent coordinates for a walking node")
    a, b = nodes.astype(np.int32).reshape(-1, 2).T
    return coordinates, a, b


def _components(offsets: Index, neighbours: Index) -> Index:
    """Label each component once, so an isolated path needn't strand either endpoint."""
    labels = np.full(len(offsets) - 1, -1, dtype=np.int32)
    component, start, adjacent = memoryview(labels), memoryview(offsets), memoryview(neighbours)
    for root in range(len(labels)):
        if component[root] != -1:
            continue
        component[root] = root
        stack = [root]
        while stack:
            u = stack.pop()
            for v in adjacent[start[u] : start[u + 1]]:
                if component[v] == -1:
                    component[v] = root
                    stack.append(v)
    return labels


@lru_cache(maxsize=1)
def _graph(path: Path) -> _Graph:
    try:
        coordinates, a, b = _vertices(path)
        x, y = PROJECT.transform(coordinates[:, 0] / 1e7, coordinates[:, 1] / 1e7)
        lengths = np.hypot(x[b] - x[a], y[b] - y[a])
        valid = np.isfinite(lengths) & (lengths > 0)
        if not valid.any():
            raise ValueError("No usable walking segments")
        a, b, lengths = a[valid], b[valid], lengths[valid]
        sources = np.concatenate((a, b))
        order = np.argsort(sources, kind="stable")
        neighbours = np.concatenate((b, a))[order]
        offsets = np.zeros(len(x) + 1, dtype=np.int32)
        np.cumsum(np.bincount(sources, minlength=len(x)), out=offsets[1:])
        return _Graph(
            coordinates,
            x,
            y,
            _components(offsets, neighbours),
            a,
            b,
            np.minimum(x[a], x[b]),
            np.maximum(x[a], x[b]),
            np.minimum(y[a], y[b]),
            np.maximum(y[a], y[b]),
            offsets,
            neighbours,
            np.tile(lengths, 2)[order],
        )
    except (OSError, sqlite3.Error, TypeError, ValueError, OverflowError):
        raise Problem(
            "DATA_UNAVAILABLE", "The Delhi walking network is unavailable. Please retry.", 503
        ) from None


def _nearby(graph: _Graph, point: Coord) -> dict[int, _Snap]:
    """Nearest point along an actual segment of each component within the snap radius."""
    x, y = PROJECT.transform(*point)
    candidates = (
        (graph.xmin <= x + MAX_SNAP_M)
        & (graph.xmax >= x - MAX_SNAP_M)
        & (graph.ymin <= y + MAX_SNAP_M)
        & (graph.ymax >= y - MAX_SNAP_M)
    )
    a, b = graph.a[candidates], graph.b[candidates]
    ax, ay = graph.x[a], graph.y[a]
    dx, dy = graph.x[b] - ax, graph.y[b] - ay
    t = np.clip(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy), 0, 1)
    sx, sy = ax + t * dx, ay + t * dy
    gaps = np.hypot(x - sx, y - sy)
    found: dict[int, _Snap] = {}
    for i in np.argsort(gaps, kind="stable"):
        if gaps[i] > MAX_SNAP_M:
            break
        u, v = int(a[i]), int(b[i])
        component = int(graph.component[u])
        if component not in found:
            p, q = graph.coordinates[u], graph.coordinates[v]
            lon, lat = (p + t[i] * (q - p)) / 1e7
            found[component] = _Snap(
                u, v, (float(lon), float(lat)), (float(sx[i]), float(sy[i])), float(gaps[i])
            )
    if not found:
        raise Problem(
            "NO_NEARBY_PATH", f"Choose both points within {MAX_SNAP_M} m of mapped walking paths."
        )
    return found


def _shortest(graph: _Graph, start: _Snap, end: _Snap) -> tuple[list[int], float]:
    """A* from both ends of the first partial segment to the last partial segment."""
    if {start.a, start.b} == {end.a, end.b}:
        return [], math.dist(start.projected, end.projected)

    # Straight-line distance is a lower bound and is exact at either end of the
    # target segment. Therefore the first such vertex popped finishes a shortest walk.
    x, y = end.projected
    heuristic = memoryview(np.hypot(graph.x - x, graph.y - y))
    best = array("d", [math.inf]) * len(graph.x)
    previous = memoryview(np.full(len(graph.x), -1, dtype=np.int32))
    offsets, neighbours = memoryview(graph.offsets), memoryview(graph.neighbours)
    lengths = memoryview(graph.lengths)
    queue: list[tuple[float, float, int]] = []
    for node in (start.a, start.b):
        cost = math.dist(start.projected, (graph.x[node], graph.y[node]))
        best[node] = cost
        heappush(queue, (cost + heuristic[node], cost, node))
    while queue:
        estimate, cost, node = heappop(queue)
        if cost != best[node]:
            continue
        if node == end.a or node == end.b:
            path = [node]
            while previous[node] != -1:
                node = previous[node]
                path.append(node)
            path.reverse()
            return path, estimate
        for i in range(offsets[node], offsets[node + 1]):
            v = neighbours[i]
            distance = cost + lengths[i]
            if distance < best[v]:
                best[v] = distance
                previous[v] = node
                heappush(queue, (distance + heuristic[v], distance, v))
    raise Problem("NO_ROUTE", "Choose points on connected walking paths.")


def route(path: Path, origin: Coord, destination: Coord, speed_mps: float) -> dict[str, Any]:
    """Route on a verified immutable database. Exclude off-network gaps from walk totals."""
    # lru_cache alone permits simultaneous cold loads in a threaded server.
    with _load_lock:
        graph = _graph(path)
    starts, ends = _nearby(graph, origin), _nearby(graph, destination)
    shared = starts.keys() & ends.keys()
    if not shared:
        raise Problem("NO_ROUTE", "No connected walking path links these points. Move either pin.")
    group = min(shared, key=lambda c: (starts[c].gap + ends[c].gap, c))
    start, end = starts[group], ends[group]
    if math.dist(start.projected, end.projected) < 0.01:
        raise Problem("SAME_ENDPOINT", "Choose distinct start and end points on the walking map.")

    nodes, distance = _shortest(graph, start, end)
    line = [list(start.point)]
    for point in [*(graph.coordinates[nodes] / 1e7).tolist(), list(end.point)]:
        if point != line[-1]:
            line.append(point)
    return {
        "line": line,
        "distanceM": distance,
        "durationSeconds": distance / speed_mps,
        "originSnapM": start.gap,
        "destinationSnapM": end.gap,
    }
