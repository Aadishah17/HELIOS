"""Read-only, spatially indexed map of Delhi NCT.

Only a bounded window and its solar buffer are decoded for a local study. The
database is inside the verified image. Requests never select a file or URL.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import zlib
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
from typing import Any

import networkx as nx
import shapely as sg

from .geo import Bounds, Coord, Geo, get_geo, in_area, lnglat, make_geo, xy
from .models import DelhiIndex, DelhiRoute, DelhiWalk, Problem

ROOT = Path(__file__).resolve().parents[1]
DATA = (ROOT.parent if ROOT.name == "backend" else ROOT) / "data" / "delhi"
SCALE = 10_000_000
TILE = 50_000
AREA_RE = re.compile(r"delhi-([0-9]{5})-([0-9]{5})")
ATTRIBUTION = "© OpenStreetMap contributors, ODbL 1.0"
type Json = dict[str, Any]


@dataclass(frozen=True)
class Source:
    path: Path
    region: sg.Geometry
    catalog: DelhiIndex
    walk: Json


def connect(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)


@lru_cache(maxsize=1)
def source() -> Source:
    try:
        path = DATA / "city.sqlite3"
        meta = json.loads((DATA / "manifest.json").read_bytes())
        if meta["file"] != path.name or path.stat().st_size != meta["bytes"] or path.is_symlink():
            raise ValueError("Invalid city index")
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != meta["sha256"]:
                raise ValueError("Invalid city digest")
        with closing(connect(path)) as db:
            settings = dict(db.execute("SELECT k,body FROM settings"))
        region = sg.from_wkb(settings["region"])
        if not region.is_valid or region.is_empty or not sg.contains_xy(region, 77.21945, 28.63280):
            raise ValueError("Invalid city extent")
        sg.prepare(region)
        shape = region.simplify(0.00009, preserve_topology=True)
        rings = [
            list(p.exterior.coords) for p in sorted(sg.get_parts(shape), key=lambda p: -p.area)
        ]
        catalog = DelhiIndex.model_validate(
            {
                "version": meta["version"],
                "bounds": region.bounds,
                "boundary": rings,
                "places": json.loads(zlib.decompress(settings["places"])),
            }
        )
        return Source(path, region, catalog, json.loads(settings["defaults"]))
    except (
        OSError,
        sqlite3.Error,
        ValueError,
        KeyError,
        TypeError,
        zlib.error,
        sg.errors.GEOSException,
    ):
        raise Problem(
            "DATA_UNAVAILABLE",
            "The Delhi map is unavailable. Reopen Connaught Place or retry.",
            503,
        ) from None


def city_index() -> DelhiIndex:
    return source().catalog


def city_route(request: DelhiWalk) -> DelhiRoute:
    from .journeys import route

    data = source()
    if not all(sg.contains_xy(data.region, *p) for p in (request.origin, request.destination)):
        raise Problem("OUTSIDE_DELHI", "Choose both walking points inside Delhi NCT.")
    return DelhiRoute.model_validate(
        route(data.path, request.origin, request.destination, request.speed_mps)
    )


def dataset_id(area_id: str) -> str:
    return city_index().version + "-" + area_id.removeprefix("delhi-")


def query(db: sqlite3.Connection, kind: str, bounds: Bounds) -> Iterator[list[Any]]:
    x0, y0, x1, y1 = (round(c * SCALE) for c in bounds)
    # Features can straddle tiles. Never count a footprint or a path twice.
    seen: set[str] = set()
    for x in range(x0 // TILE, x1 // TILE + 1):
        rows = db.execute(
            "SELECT body FROM tiles WHERE x=? AND y BETWEEN ? AND ? AND kind=? ORDER BY y",
            (x, y0 // TILE, y1 // TILE, kind),
        )
        for (body,) in rows:
            for f in json.loads(zlib.decompress(body)):
                if f[2] < x0 or f[0] > x1 or f[3] < y0 or f[1] > y1 or f[4] in seen:
                    continue
                seen.add(f[4])
                yield f


def extent(center: Coord, r: float) -> Bounds:
    return make_geo("buffer", center, r).bounds


@lru_cache(maxsize=16)
def study_context(area_id: str) -> Geo:
    match = AREA_RE.fullmatch(area_id)
    if not match:
        raise Problem("UNSUPPORTED_AREA", "Choose Connaught Place or a Delhi NCT neighbourhood.")
    lon, lat = (int(v) / 1000 for v in match.groups())
    data = source()
    if not sg.contains_xy(data.region, lon, lat):
        # A point on the NCT border can round to the next 0.001-degree cell.
        overlap = data.region.intersection(
            sg.box(lon - 0.0005, lat - 0.0005, lon + 0.0005, lat + 0.0005)
        )
        if overlap.is_empty or not overlap.area:
            raise Problem("OUTSIDE_DELHI", "Choose a location inside Delhi NCT.")
        p = overlap.representative_point()
        lon, lat = p.x, p.y
    center = (lon, lat)
    # Keep the renderer, Lambda and mobile transfer bounded in dense cells.
    # Shrink the study, never silently drop a building inside it.
    with closing(connect(data.path)) as db:
        for radius in (660.0, 520.0, 400.0, 300.0, 220.0, 150.0):
            bbox = extent(center, radius + buffer_m(radius))
            facets = 0
            for rec in query(db, "building", bbox):
                facets += max(6, sum(len(ring) for ring in rec[10]))
                if facets > 27000:
                    break
            if facets <= 27000:
                return make_geo(area_id, center, radius)
    raise Problem(
        "DENSE_AREA", "The mapped geometry is too dense here. Choose a nearby centre.", 422
    )


def buffer_m(radius: float) -> float:
    return min(420.0, radius * 0.65)


def rings(raw: list[Any]) -> list[list[Coord]]:
    return [[(x / SCALE, y / SCALE) for x, y in ring] for ring in raw]


def feature(geo_type: str, coords: Any, **props: Any) -> Json:
    return {
        "type": "Feature",
        "geometry": {"type": geo_type, "coordinates": coords},
        "properties": props,
    }


def footprints(db: sqlite3.Connection, bounds: Bounds) -> tuple[list[Json], int, int]:
    result = []
    core = sg.box(*get_geo().bounds)
    count = recorded = 0
    for rec in query(db, "building", bounds):
        _, _, _, _, ident, name, kind, h, levels, origin, raw = rec
        poly = rings(raw)
        if core.intersects(sg.Polygon(poly[0], poly[1:])):
            count += 1
            recorded += int(origin == "recorded")
        result.append(
            feature(
                "Polygon",
                poly,
                id=ident,
                name=name,
                kind=kind,
                heightM=h,
                levels=levels,
                source=origin,
            )
        )
    return result, count, recorded


def streets(
    db: sqlite3.Connection, bounds: Bounds
) -> tuple[list[Json], dict[int, Coord], list[list[Any]], nx.Graph]:
    network = []
    vertices: dict[int, Coord] = {}
    graph = nx.Graph()
    edges = []
    x0, y0, x1, y1 = bounds
    for rec in query(db, "road", bounds):
        _, _, _, _, ident, kind, name, access, points = rec
        coords = [(x / SCALE, y / SCALE) for _, x, y in points]
        network.append(
            feature("LineString", coords, id=ident, name=name, kind=kind, walkable=access)
        )
        if not access:
            continue
        for i, (p, q) in enumerate(pairwise(coords)):
            if not all(x0 <= x <= x1 and y0 <= y <= y1 for x, y in (p, q)):
                continue
            a, b = points[i][0], points[i + 1][0]
            if a == b or p == q or graph.has_edge(a, b):
                continue
            vertices[a] = p
            vertices[b] = q
            graph.add_edge(a, b, distance=math.dist(xy(p), xy(q)), name=name, kind=kind)
            edges.append([a, b, ident.split("-")[0][1:], name, kind])
    return network, vertices, edges, graph


def near_name(center: Coord) -> str:
    lon, lat = center
    local = [
        p
        for p in city_index().places
        if p.kind
        in {"city", "town", "suburb", "village", "neighbourhood", "quarter", "hamlet", "locality"}
    ]

    def dist(p: Any) -> float:
        return float(((p.point[0] - lon) * 0.88) ** 2 + (p.point[1] - lat) ** 2)

    closest = min(local, key=dist)
    if dist(closest) > 0.03**2:
        return f"Delhi · {lat:.3f}° N, {lon:.3f}° E"
    return closest.name if dist(closest) < 0.006**2 else f"Near {closest.name}"


def select_walk(vertices: dict[int, Coord], graph: nx.Graph) -> tuple[set[int], int, int]:
    inside = {i for i, p in vertices.items() if in_area(p)}
    local: set[int] = max(
        (group & inside for group in nx.connected_components(graph)), key=len, default=set()
    )
    if len(local) < 2:
        return set(), 0, 0
    start = min(local, key=lambda i: (math.hypot(*xy(vertices[i])), i))
    distances = nx.single_source_dijkstra_path_length(graph, start, cutoff=1100, weight="distance")
    preferred = min(get_geo().radius_m * 0.72, 440.0)
    viable = (i for i in local if i != start and i in distances)
    end = min(viable, key=lambda i: (abs(distances[i] - preferred), i), default=0)
    if not end:
        return set(), 0, 0
    return local, start, end


def place(ident: str, name: str, kind: str, p: Coord) -> Json:
    return {"id": ident, "name": name, "kind": kind, "point": p}


def meeting_points(
    graph: nx.Graph, vertices: dict[int, Coord], local: set[int], start: int, end: int
) -> list[Json]:
    if not local:
        return []
    choices = [start, end]
    # Spread remaining choices through the connected component rather than
    # selecting adjacent vertices of one polyline.
    used = set()
    for v in sorted(local, key=lambda i: (-graph.degree[i], i)):
        x, y = xy(vertices[v])
        key = math.floor(x / 145), math.floor(y / 145)
        if key not in used and v not in choices:
            choices.append(v)
            used.add(key)
        if len(choices) >= 28:
            break
    result = []
    for ix, i in enumerate(choices, 1):
        name = next((e["name"] for e in graph[i].values() if e["name"]), "")
        kind = next(iter(graph[i].values()))["kind"]
        result.append(
            place(
                f"n{i}", f"{name or kind.replace('_', ' ').capitalize()} · {ix}", kind, vertices[i]
            )
        )
    return result


def public_places(
    db: sqlite3.Connection, network: list[Json], vertices: dict[int, Coord], local: set[int]
) -> list[Json]:
    seats: list[Json] = []
    ordered = sorted(local)
    pts = sg.points([vertices[i] for i in ordered]) if local else []
    tree = sg.STRtree(pts)
    for rec in query(db, "park", get_geo().bounds):
        _, _, _, _, ident, name, raw = rec
        coords = rings(raw)
        geom = sg.Polygon(coords[0], coords[1:])
        network.append(feature("Polygon", coords, id=ident, name=name, kind="park", walkable=False))
        ids = tree.query(geom, predicate="contains")
        if len(ids):
            center = geom.representative_point()
            j = min(ids, key=lambda i: (pts[i].distance(center), i))
            seats.append(
                place(ident, name or f"Park path {len(seats) + 1}", "park", vertices[ordered[j]])
            )
    for rec in query(db, "seat", get_geo().bounds):
        x, y, _, _, ident, name = rec
        p = (x / SCALE, y / SCALE)
        idx = tree.nearest(sg.Point(p))
        if idx is not None and math.dist(xy(p), xy(vertices[ordered[int(idx)]])) < 22:
            seats.append(place(ident, name or f"Bench {len(seats) + 1}", "bench", p))
            network.append(feature("Point", p, id=ident, name=name, kind="bench", walkable=True))
    return sorted(seats, key=lambda p: math.hypot(*xy(p["point"])))[:36]


def free_space(buildings: list[Json], network: list[Json], origin: Coord) -> tuple[Coord, Coord]:
    """Pick an outdoor probe and a distinct tower site on mapped open ground."""
    from shapely.geometry import shape

    from .district import project

    buildings_xy = sg.STRtree([project(shape(f["geometry"])) for f in buildings])
    context = sg.STRtree([project(shape(f["geometry"])) for f in network])
    region = source().region
    limit = get_geo().radius_m - 13
    cx, cy = xy(origin)
    probe = None
    parcel = None
    step = max(9, round(limit / 28))
    candidates = sorted(
        (
            (x, y)
            for x in range(-int(limit), int(limit), step)
            for y in range(-int(limit), int(limit), step)
        ),
        key=lambda p: math.hypot(p[0] - cx, p[1] - cy),
    )
    for x, y in candidates:
        loc = lnglat(x, y)
        if not sg.contains_xy(region, *loc):
            continue
        if probe is None and not len(
            buildings_xy.query(sg.Point(x, y), predicate="dwithin", distance=1.0)
        ):
            probe = loc
        if parcel is None and probe is not None and math.dist(xy(probe), (x, y)) > 18:
            box = sg.box(x - 7.05, y - 5.55, x + 7.05, y + 5.55)
            if not region.covers(sg.Polygon([lnglat(*p) for p in box.exterior.coords])):
                continue
            if not len(buildings_xy.query(box, predicate="intersects")) and not len(
                context.query(box, predicate="dwithin", distance=1.55)
            ):
                parcel = loc
        if parcel is not None and probe is not None:
            return probe, parcel
    # Return a candidate only. The normal edit/point checks still reject any
    # conflicts in places where a clear site cannot be established.
    return probe or origin, parcel or get_geo().center


def area_data() -> Json:
    context = get_geo()
    data = source()
    center = context.center
    coverage = extent(center, context.radius_m + buffer_m(context.radius_m))
    with closing(connect(data.path)) as db:
        buildings, count, recorded = footprints(db, coverage)
        network, vertices, edges, graph = streets(db, coverage)
        local, start, end = select_walk(vertices, graph)
        places = meeting_points(graph, vertices, local, start, end)
        seats = public_places(db, network, vertices, local)
    origin, destination = (vertices[start], vertices[end]) if local else (center, center)
    probe, site = free_space(buildings, network, origin)
    parcel = {
        "center": site,
        "id": "tower",
        "widthM": 14.0,
        "lengthM": 11.0,
        "heightM": 52.0,
        "rotationDeg": 0.0,
    }
    version = dataset_id(context.area_id)
    demo = {
        **data.walk,
        "areaId": context.area_id,
        "datasetVersion": version,
        "zone": "Asia/Kolkata",
        "origin": origin,
        "destination": destination,
    }
    notes = ["Mapped streets and modelled shadows. Check sidewalks and crossings."]
    if not local:
        notes.insert(0, "No connected walk is mapped here. Choose another centre for routes.")
    if not count:
        notes.insert(0, "No building footprints in this window. Sunlight coverage is uncertain.")
    elif count < 20:
        notes.insert(0, "Few mapped buildings. Local shade may be missing.")
    else:
        notes.append(f"{count - recorded:,} of {count:,} heights estimated.")
    if context.radius_m < 660:
        notes.append("Smaller view for dense buildings.")
    area = {
        "areaId": context.area_id,
        "name": near_name(center),
        "center": center,
        "bounds": context.bounds,
        "city": "Delhi",
        "zone": "Asia/Kolkata",
        "datasetVersion": version,
        "places": places + seats,
        "attribution": ATTRIBUTION,
        "demo": demo,
        "inspection": probe,
        "parcel": parcel,
        "estimatedPct": round(100 * (count - recorded) / count, 2) if count else 100.0,
        "routingAvailable": bool(local),
        "coverageNote": " ".join(notes),
    }
    return {
        "area": area,
        "coverage": coverage,
        "vertices": vertices,
        "edges": edges,
        "seats": seats,
        "network": {"type": "FeatureCollection", "features": network},
        "buildings": {"type": "FeatureCollection", "features": buildings},
    }
