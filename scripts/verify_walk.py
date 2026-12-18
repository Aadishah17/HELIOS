"""Independent audit of all legal alternatives for a versioned public walk.

Build XY positions with WGS84 inverse geodesics, find the shortest length using
a heap, enumerate alternatives, use NREL SPA and test analytic ray-wall crossings.
The production service is imported only in check_service, after the reference is built.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import heapq
import json
import math
from collections import defaultdict
from datetime import datetime
from functools import cache
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from pvlib.solarposition import spa_python
from pyproj import Geod

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "contracts/acceptance-v1.json"
GEOD = Geod(ellps="WGS84")
type Pair = tuple[float, float]
type PathNodes = tuple[int, ...]
type Data = dict[str, Any]
type Graph = dict[int, dict[int, float]]


def project(center: Pair, point: Pair) -> Pair:
    bearing, _, length = GEOD.inv(*center, *point)
    return length * math.sin(math.radians(bearing)), length * math.cos(math.radians(bearing))


def shortest(graph: Graph, end: int) -> dict[int, float]:
    distances = {end: 0.0}
    heap = [(0.0, end)]
    while heap:
        length, i = heapq.heappop(heap)
        if length > distances[i]:
            continue
        for j, d in graph[i].items():
            if length + d < distances.get(j, math.inf):
                distances[j] = length + d
                heapq.heappush(heap, (length + d, j))
    return distances


def alternatives(
    graph: Graph, origin: int, end: int, limit: float, bounds: dict[int, float]
) -> list[PathNodes]:
    results = []
    # Visit cheapest partial walks first. This offline check has no candidate truncation.
    queue = [(0.0, (origin,))]
    while queue:
        travelled, path = heapq.heappop(queue)
        at = path[-1]
        if at == end:
            results.append(path)
            continue
        for neighbour, weight in graph[at].items():
            distance = travelled + weight
            if neighbour not in path and distance + bounds[neighbour] <= limit + 1e-7:
                heapq.heappush(queue, (distance, (*path, neighbour)))
    return results


def control_walls(model: Data, center: Pair) -> np.ndarray:
    walls = []
    for feature in model["buildings"]["features"]:
        h = feature["properties"]["heightM"]
        for ring in feature["geometry"]["coordinates"]:
            for a, b in pairwise(project(center, p) for p in ring):
                if a != b:
                    walls.append((*a, *b, h))
    return np.asarray(walls, dtype=float)


def tower_walls(parcel: Data, center: Pair, height: float) -> np.ndarray:
    x, y = project(center, parcel["center"])
    a = math.radians(parcel["rotationDeg"])
    c, s = math.cos(a), math.sin(a)
    w, h = parcel["widthM"] / 2, parcel["lengthM"] / 2
    corners = [
        (x + u * c + v * s, y - u * s + v * c)
        for u, v in [(-w, h), (w, h), (w, -h), (-w, -h), (-w, h)]
    ]
    return np.asarray([(*p, *q, height) for p, q in pairwise(corners)])


def occlusion(points: np.ndarray, angles: np.ndarray, walls: np.ndarray) -> np.ndarray:
    """Solve point + t * direction = edge_start + u * edge_delta by 2D cross products."""
    az, alt = np.radians(angles.T)
    assert alt.min() > 0
    rx, ry = np.sin(az), np.cos(az)
    slope = np.tan(alt)
    # Conservative axis-aligned filter, independent of the service's spatial tree.
    a, b = walls[:, :2], walls[:, 2:4]
    reach = walls[:, 4] / slope.min()
    keep = (
        (np.maximum(a, b) + reach[:, None] >= points.min(0))
        & (np.minimum(a, b) - reach[:, None] <= points.max(0))
    ).all(axis=1)
    x, y, x2, y2, h = walls[keep].T
    dx, dy = x2 - x, y2 - y
    result = np.zeros(len(points), dtype=bool)
    for i in range(0, len(points), 128):
        window = slice(i, i + 128)
        vx, vy = rx[window, None], ry[window, None]
        qx = x - points[window, 0, None]
        qy = y - points[window, 1, None]
        det = vx * dy - vy * dx
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (qx * dy - qy * dx) / det
            u = (qx * vy - qy * vx) / det
        valid = (u >= 0) & (u <= 1) & (t >= 0) & (t * slope[window, None] <= h)
        result[window] = valid.any(axis=1)
    return result


def compute() -> tuple[Data, list[PathNodes], list[np.ndarray], np.ndarray, np.ndarray, np.ndarray]:
    manifest = json.loads((ROOT / "data/manifest.json").read_bytes())
    compressed = (ROOT / "data" / manifest["processed"]["path"]).read_bytes()
    assert hashlib.sha256(compressed).hexdigest() == manifest["processed"]["sha256"]
    model = json.loads(gzip.decompress(compressed))
    area = model["area"]
    w = area["demo"]
    assert w == json.loads((ROOT / "contracts/walk.json").read_bytes())
    center = area["center"]
    raw = {int(i): p for i, p in model["vertices"].items()}
    coords = {i: project(center, p) for i, p in raw.items()}
    graph: Graph = defaultdict(dict)
    for u, v, *_ in model["edges"]:
        graph[u][v] = graph[v][u] = math.dist(coords[u], coords[v])
    a, b = [next(i for i, p in raw.items() if p == w[k]) for k in ("origin", "destination")]
    targets = shortest(graph, b)
    speed = w["speedMps"]
    assert w["detour"]["unit"] == "minutes"
    cap = targets[a] + 60 * w["detour"]["value"] * speed
    paths = alternatives(graph, a, b, cap, targets)
    locations = []
    seconds = []
    lengths = []

    @cache
    def sample(u: int, v: int, j: int, second: int) -> int:
        count = math.ceil(graph[u][v] / w["spacingM"])
        ratio = (j + 0.5) / count
        locations.append(
            tuple(x * (1 - ratio) + y * ratio for x, y in zip(coords[u], coords[v], strict=True))
        )
        lengths.append(graph[u][v] / count)
        seconds.append(second)
        return len(locations) - 1

    samples = []
    for path in paths:
        offset = 0.0
        indexes = []
        for u, v in pairwise(path):
            count = math.ceil(graph[u][v] / w["spacingM"])
            for j in range(count):
                sec = round((offset + (j + 0.5) * graph[u][v] / count) / speed)
                indexes.append(sample(u, v, j, sec))
            offset += graph[u][v]
        samples.append(np.asarray(indexes))
    points = np.asarray(locations)
    dates = pd.date_range(
        start=datetime.fromisoformat(w["departure"]), periods=max(seconds) + 1, freq="s"
    )
    independent = spa_python(dates, latitude=center[1], longitude=center[0], altitude=0, pressure=0)
    solar = independent[["azimuth", "elevation"]].to_numpy()[seconds]
    # The public case must have full caster coverage for every sample.
    walls = control_walls(model, center)
    az, alt = np.radians(solar.T)
    rays = (
        points
        + np.column_stack([np.sin(az), np.cos(az)]) * (walls[:, 4].max() / np.tan(alt))[:, None]
    )
    low = project(center, model["coverage"][:2])
    high = project(center, model["coverage"][2:])
    assert ((rays > np.asarray(low) + 1) & (rays < np.asarray(high) - 1)).all()
    base = occlusion(points, solar, walls)
    blocked = np.vstack(
        [
            base,
            *(
                base | occlusion(points, solar, tower_walls(area["parcel"], center, h))
                for h in (52, 160)
            ),
        ]
    )
    # Verify projected rays on the selected ground inspection point as well.
    p = np.asarray([project(center, area["inspection"])])
    az0 = independent[["azimuth", "elevation"]].to_numpy()[:1]
    assert not occlusion(p, az0, walls)[0]
    assert occlusion(p, az0, tower_walls(area["parcel"], center, 52))[0]
    meta = {
        "walk": w,
        "parcel": area["parcel"],
        "inspection": area["inspection"],
        "independent": {
            "method": "WGS84 inverse geodesics, heap search, NREL SPA and explicit finite wall crossings",
            "shortestM": round(targets[a], 7),
            "pathCount": len(paths),
            "uniqueTimedRays": len(points),
            "sampleVisits": sum(map(len, samples)),
            "maxExtraSeconds": round((cap - targets[a]) / speed, 6),
            "originNode": a,
            "destinationNode": b,
            "pointBefore": "sun",
            "pointAfter": "shade",
            "azimuthDeg": round(float(az0[0, 0]), 7),
            "elevationDeg": round(float(az0[0, 1]), 7),
        },
    }
    return meta, paths, samples, np.asarray(lengths) / speed, blocked, np.array(seconds)


def check_service() -> Data:
    meta, paths, samples, seconds, blocked, arrival = compute()
    from helios import MODEL_VERSION, ROUTE_ID_VERSION, SCHEMA_VERSION
    from helios.district import district
    from helios.models import Detour, SimulationRequest
    from helios.routes import compare, options, recommended, route_id
    from helios.thermal import study

    area = district().area
    meta.update(
        modelVersion=MODEL_VERSION,
        schemaVersion=SCHEMA_VERSION,
        routeIdVersion=ROUTE_ID_VERSION,
        datasetVersion=area.dataset_version,
    )
    actual_paths, _, exhaustive = options(district(), area.demo)
    assert exhaustive
    assert set(paths) == set(actual_paths) and len(paths) == len(actual_paths)
    costs = np.array([seconds[indexes].sum() for indexes in samples])
    expected = []
    fixed = None
    for i, height in enumerate((0, 52, 160)):
        sun = np.array([seconds[ids][~blocked[i, ids]].sum() for ids in samples])
        assert np.all(sun <= costs + 1e-8)
        ranks = {
            "fastest": min(range(len(paths)), key=lambda j: (costs[j], paths[j])),
            "sunniest": min(
                range(len(paths)), key=lambda j: (-round(sun[j] / costs[j], 12), costs[j], paths[j])
            ),
            "shaded": min(
                range(len(paths)), key=lambda j: (round(sun[j] / costs[j], 12), costs[j], paths[j])
            ),
            "balanced": min(
                range(len(paths)),
                key=lambda j: (costs[j] + 0.65 * (costs[j] - sun[j]), costs[j], paths[j]),
            ),
        }
        if fixed is None:
            fixed = ranks["sunniest"]
        edits = () if not height else (area.parcel.model_copy(update={"height_m": float(height)}),)
        w = area.demo.model_copy(update={"edits": edits})
        actual = compare(w)
        assert actual.candidate_count == len(paths)
        assert 0 <= recommended(actual).added_seconds <= 180
        rows = {}
        for route in actual.routes:
            j = ranks[route.preference]
            assert route.id == route_id(area.dataset_version, paths[j]), (
                height,
                route.preference,
                route.id,
                route_id(area.dataset_version, paths[j]),
            )
            indexes = samples[j]
            assert len(indexes) == len(route.segments)
            assert abs(route.duration_seconds - costs[j]) < 1e-6
            assert all(
                abs(seconds[k] - s.duration_seconds) < 1e-7
                for k, s in zip(indexes, route.segments, strict=True)
            )
            mismatches = [
                n
                for n, (k, s) in enumerate(zip(indexes, route.segments, strict=True))
                if s.state != ("shade" if blocked[i, k] else "sun")
            ]
            assert not mismatches, (height, route.preference, mismatches)
            rows[route.preference] = {
                "id": route.id,
                "nodes": list(paths[j]),
                "samples": len(indexes),
                "durationSeconds": round(float(costs[j]), 7),
                "sunSeconds": round(float(sun[j]), 7),
                "addedSeconds": round(float(costs[j] - costs.min()), 7),
                "sunPct": round(float(100 * sun[j] / costs[j]), 7),
                # Subtracting two geodesic sums can shift the seventh decimal across platforms.
                "gainedSunSeconds": round(float(sun[j] - sun[ranks["fastest"]]), 6),
                "stateMismatches": mismatches,
            }
        report = study(SimulationRequest(walk=w, point=area.inspection))
        assert report.fixed_after.id == report.fixed_before.id
        assert report.fixed_after.sun_seconds <= report.fixed_before.sun_seconds
        assert abs(report.fixed_after.sun_seconds - sun[fixed]) < 1e-6
        assert report.after.point.state == ("shade" if height else "sun")
        expected.append(
            {"heightM": height, "fixedSunSeconds": round(float(sun[fixed]), 7), "routes": rows}
        )
    zero = compare(area.demo.model_copy(update={"detour": Detour(unit="minutes", value=0)}))
    assert abs(recommended(zero).duration_seconds - costs.min()) < 1e-6
    meta["expected"] = expected
    meta["zeroDetourId"] = recommended(zero).id
    meta["independent"]["lastArrivalSampleSecond"] = int(arrival.max())
    return meta


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    fixture = check_service()
    if parser.parse_args().check:
        if fixture != json.loads(TARGET.read_bytes()):
            raise ValueError("Independent reference differs from the committed acceptance fixture.")
    else:
        TARGET.write_text(json.dumps(fixture, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
    print(fixture["independent"])
