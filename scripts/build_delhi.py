"""Build the NCT study tiles, place index and connected edge data from a pinned OSM PBF.

This is an offline build tool. Pyosmium is deliberately absent from the runtime.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import zlib
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import osmium
import shapely as sg
from pyproj import Geod

from scripts.import_area import (
    BLOCKING,
    OPEN,
    allowed_node,
    height,
    part_polys,
    walkable,
)

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "https://download.openstreetmap.fr/extracts/asia/india/national_capital_territory_of_delhi.osm.pbf"
PBF_DIGEST = "817af12794ae4f1e0337399e9e11d5466947f7a923efb39302fee1e18ebf1ab8"
NCT_ID = 1942586
SCALE = 10_000_000
TILE = 50_000  # 0.005 degrees. Only an index, never a distance unit.
CREDIT = "© OpenStreetMap contributors, ODbL 1.0"
DATE = "2026-12-19T00:27:21Z"
type Tags = dict[str, str]
type Node = tuple[int, int, int]
type Point = tuple[float, float]


def dump(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def label(tags: Tags) -> str:
    return " ".join((tags.get("name:en") or tags.get("name") or "").split())[:90]


def public_kind(t: Tags) -> str | None:
    if t.get("place") in {
        "city",
        "town",
        "village",
        "suburb",
        "quarter",
        "neighbourhood",
        "locality",
        "hamlet",
    }:
        return t["place"]
    if not allowed_node(t):
        return None
    if t.get("railway") in {"station", "halt"} or t.get("public_transport") == "station":
        return "metro" if t.get("station") == "subway" or t.get("subway") == "yes" else "station"
    if t.get("historic") in {
        "monument",
        "fort",
        "memorial",
        "archaeological_site",
        "castle",
    }:
        return "landmark"
    if t.get("tourism") in {"attraction", "museum", "gallery", "zoo"}:
        return "landmark"
    if t.get("leisure") == "park":
        return "park"
    if t.get("amenity") in {"university", "hospital", "bus_station", "marketplace"}:
        return t["amenity"]
    if t.get("shop") == "mall":
        return "mall"
    return None


class Boundary(osmium.SimpleHandler):
    def __init__(self) -> None:
        super().__init__()
        self.factory = osmium.geom.GeoJSONFactory()
        self.found: list[sg.Geometry] = []

    def area(self, a: Any) -> None:
        if a.from_way() or a.orig_id() != NCT_ID or a.tags.get("ISO3166-2") != "IN-DL":
            return
        geom = sg.from_geojson(self.factory.create_multipolygon(a))
        if not geom.is_valid or not sg.contains_xy(geom, 77.21945, 28.6328):
            raise ValueError("Invalid NCT boundary")
        self.found.append(geom)


# Shared vertices are joined by OSM id, never by crossing projected lines.
# Keep the original demo's restrictions. For NCT previews also consider ordinary
# through streets with unknown foot access. These remain explicitly unverified.
def sidewalk(t: Tags) -> bool:
    return t.get("sidewalk") in {"yes", "both", "left", "right"} or any(
        t.get("sidewalk:" + side) == "yes" for side in ("left", "right", "both")
    )


def can_walk(t: Tags) -> bool:
    if (
        t.get("motorroad") in {"yes", "1", "true"}
        or t.get("oneway:foot") == "true"
        or t.get("building")
        or t.get("location") == "indoor"
        or t.get("junction") == "motorway_junction"
    ):
        return False
    if t.get("highway") not in {"primary", "secondary", "tertiary"}:
        return walkable(t)
    if not allowed_node(t) or t.get("sidewalk") == "separate":
        return False
    if t.get("foot") in OPEN:
        return walkable(t)
    if t.get("access", "yes") not in OPEN or t.get("sidewalk") in {"no", "none"}:
        return False
    if not sidewalk(t):
        name = (t.get("name", "") + t.get("name:en", "")).lower().replace(" ", "").replace("-", "")
        if any(word in name for word in ("flyover", "elevated", "expressway")):
            return False
        if (t.get("layer", "0") != "0" and t.get("bridge") in {None, "no"}) or t.get(
            "covered"
        ) == "yes":
            return False
        if t.get("tunnel") not in {None, "no"}:
            return False
    return walkable({**t, "foot": "yes"})


def int_point(point: Point) -> tuple[int, int]:
    return round(point[0] * SCALE), round(point[1] * SCALE)


class Extract(osmium.SimpleHandler):
    def __init__(self, mask: sg.Geometry, db: sqlite3.Connection) -> None:
        super().__init__()
        self.db = db
        self.mask = mask
        self.factory = osmium.geom.GeoJSONFactory()
        self.denied: set[int] = set()
        self.hazards: list[sg.Geometry] = []
        self.structures: list[sg.Geometry] = []
        self.water: list[sg.Geometry] = []
        self.unverified_bridges: dict[int, sg.Geometry] = {}
        self.walls: list[sg.Geometry] = []
        self.tiles: dict[tuple[int, int, str], list[bytes]] = defaultdict(list)
        self.totals: Counter[str] = Counter()
        self.places: dict[tuple[str, int, int], dict[str, Any]] = {}
        self.heights: Counter[str] = Counter()
        self.roads: list[tuple[int, str, str, bool, bool, list[Node]]] = []

    def tile(self, layer: str, box: tuple[int, int, int, int], record: list[Any]) -> None:
        x0, y0, x1, y1 = box
        if (x1 // TILE - x0 // TILE + 1) * (y1 // TILE - y0 // TILE + 1) > 1000:
            raise ValueError("Unexpected large feature")
        raw = dump([*box, *record])
        for x in range(x0 // TILE, x1 // TILE + 1):
            for y in range(y0 // TILE, y1 // TILE + 1):
                self.tiles[x, y, layer].append(raw)
        self.totals[layer] += 1

    def place(self, ident: str, t: Tags, p: Point) -> None:
        name = label(t)
        kind = public_kind(t)
        if not name or not kind or not sg.contains_xy(self.mask, *p):
            return
        key = (name.casefold(), round(p[0] * 300), round(p[1] * 300))
        self.places.setdefault(key, {"id": ident, "name": name, "kind": kind, "point": p})

    def node(self, n: Any) -> None:
        if not len(n.tags):
            return
        t = dict(n.tags)
        if not allowed_node(t):
            self.denied.add(n.id)
        if not n.location.valid():
            return
        point = (n.location.lon, n.location.lat)
        if "name" in t or "name:en" in t:
            self.place("n" + str(n.id), t, point)
        if (
            allowed_node(t)
            and t.get("amenity") == "bench"
            and t.get("indoor") != "yes"
            and sg.contains_xy(self.mask, *point)
        ):
            x, y = int_point(point)
            self.tile("seat", (x, y, x, y), ["n" + str(n.id), label(t)])

    def way(self, w: Any) -> None:
        t = dict(w.tags)
        kind = t.get("highway")
        wall = t.get("barrier") in BLOCKING
        water = t.get("waterway") in {"river", "canal", "drain", "stream"}
        if not kind and not wall and not water:
            return
        if len(w.nodes) < 2 or any(not n.location.valid() for n in w.nodes):
            self.totals["unresolvedWays"] += 1
            return
        points = [(n.ref, n.location.x, n.location.y) for n in w.nodes]
        if water:
            self.water.append(sg.LineString([(x / SCALE, y / SCALE) for _, x, y in points]))
        if (
            kind in {"primary", "secondary", "tertiary"}
            and t.get("bridge") not in {None, "no"}
            and not sidewalk(t)
            and t.get("foot") not in OPEN
        ):
            self.unverified_bridges[w.id] = sg.LineString(
                [(x / SCALE, y / SCALE) for _, x, y in points]
            )
        if wall:
            self.walls.append(sg.LineString([(x / SCALE, y / SCALE) for _, x, y in points]))
        if (
            not kind
            or kind
            in {
                "corridor",
                "construction",
                "proposed",
                "elevator",
                "platform",
                "raceway",
            }
            or t.get("indoor") == "yes"
        ):
            return
        if t.get("area") == "yes":
            return
        self.roads.append((w.id, kind, label(t), can_walk(t), t.get("foot") in OPEN, points))

    def area(self, a: Any) -> None:
        t = dict(a.tags)
        is_building = t.get("building") not in {None, "no", "construction", "ruins"}
        is_park = t.get("leisure") == "park" and allowed_node(t)
        restricted = t.get("landuse") in {
            "military",
            "construction",
            "railway",
        } or not allowed_node(t)
        is_place = bool(label(t) and public_kind(t))
        if not (is_building or is_park or restricted or is_place):
            return
        if t.get("location") == "underground" or (
            t.get("layer", "").startswith("-") and t.get("building:levels", "0") == "0"
        ):
            return
        try:
            geom = sg.from_geojson(self.factory.create_multipolygon(a))
        except (RuntimeError, sg.errors.GEOSException):
            self.totals["unusableAreas"] += 1
            return
        if not geom.is_valid:
            geom = sg.make_valid(geom)
        if geom.is_empty or not self.mask.intersects(geom):
            return
        if restricted:
            self.hazards.append(geom)
        if is_building:
            self.structures.append(geom)
        base = ("w" if a.from_way() else "r") + str(a.orig_id())
        if is_place:
            p = geom.representative_point()
            self.place(base, t, (round(p.x, 7), round(p.y, 7)))
        if not (is_building or is_park):
            return
        for i, poly in enumerate(part_polys(geom)):
            if poly.area < 1e-11 or not self.mask.intersects(poly):
                continue
            feature = base + (f"-{i}" if i else "")
            rings = [[int_point(xy) for xy in r.coords] for r in (poly.exterior, *poly.interiors)]
            shape = sg.Polygon(rings[0], rings[1:])
            if not shape.is_valid or shape.area <= 0:
                self.totals["roundingExcluded"] += 1
                continue
            box = tuple(round(c * SCALE) for c in poly.bounds)
            if is_building:
                h, levels, origin = height(t)
                self.heights[origin] += 1
                self.tile(
                    "building",
                    box,
                    [feature, label(t), t["building"], h, levels, origin, rings],
                )
            else:
                self.tile("park", box, [feature, label(t), rings])

    def network(self) -> None:
        """Batch the geometry tests and split visual lines at access changes."""
        hazard = sg.STRtree(self.hazards)
        wall = sg.STRtree(self.walls)
        buildings = sg.STRtree(self.structures)
        water = sg.STRtree(self.water)
        # Without an explicit pedestrian facility an elevated road may be a
        # vehicle flyover. Keep only likely water crossings for the preview.
        excluded = {
            wid
            for wid, line in self.unverified_bridges.items()
            if not len(water.query(line, predicate="intersects"))
        }
        for start in range(0, len(self.roads), 4000):
            batch = self.roads[start : start + 4000]
            spans = []
            candidates = []
            explicit = []
            for wid, _, _, allowed, permit, nodes in batch:
                for a, b in pairwise(nodes):
                    spans.append([a[1:], b[1:]])
                    candidates.append(
                        allowed
                        and wid not in excluded
                        and a[0] not in self.denied
                        and b[0] not in self.denied
                        and a[1:] != b[1:]
                        and a[0] != b[0]
                    )
                    explicit.append(permit)
            lines = sg.linestrings(np.asarray(spans, dtype=float) / SCALE)
            contained = sg.covers(self.mask, lines)
            usable = np.array(candidates, dtype=bool) & contained
            to_check = np.flatnonzero(usable & ~np.asarray(explicit))
            for index, how in (
                (hazard, "crosses"),
                (hazard, "within"),
                (wall, "crosses"),
                (buildings, "crosses"),
                (buildings, "within"),
            ):
                matches = index.query(lines[to_check], predicate=how)[0]
                usable[to_check[matches]] = False
            cursor = 0
            edges = []
            for wid, kind, name, _, _, points in batch:
                chunk: list[Node] = []
                prev = False
                part = 0

                for a, b in pairwise(points):
                    within = bool(contained[cursor])
                    allow = bool(usable[cursor])
                    cursor += 1
                    if not within or a[1:] == b[1:]:
                        part = self.road_part(wid, part, kind, name, prev, chunk)
                        chunk = []
                        continue
                    if not chunk or allow != prev or len(chunk) >= 24:
                        part = self.road_part(wid, part, kind, name, prev, chunk)
                        prev = allow
                        chunk = [a]
                    chunk.append(b)
                    if allow:
                        edges.append((a[0], b[0], a[1], a[2], b[1], b[2]))
                self.road_part(wid, part, kind, name, prev, chunk)
            self.db.executemany("INSERT INTO walk VALUES(?,?,?,?,?,?)", edges)
            self.totals["pedestrianEdges"] += len(edges)

    def road_part(
        self, wid: int, part: int, kind: str, name: str, access: bool, chunk: list[Node]
    ) -> int:
        if len(chunk) < 2:
            return part
        x = [n[1] for n in chunk]
        y = [n[2] for n in chunk]
        self.tile(
            "road",
            (min(x), min(y), max(x), max(y)),
            [f"w{wid}-{part}", kind, name, access, chunk],
        )
        return part + 1

    def write(self) -> None:
        for x, y, layer in sorted(self.tiles):
            raw = b"[" + b",".join(self.tiles.pop((x, y, layer))) + b"]"
            self.db.execute(
                "INSERT INTO tiles VALUES(?,?,?,?)",
                (x, y, layer, zlib.compress(raw, 6)),
            )
        places = sorted(
            self.places.values(),
            key=lambda p: (p["name"].casefold(), p["kind"], p["id"]),
        )
        assert len({p["id"] for p in places}) == len(places)
        self.totals["searchPlaces"] = len(places)
        self.db.execute("INSERT INTO settings VALUES(?,?)", ("places", zlib.compress(dump(places))))
        self.db.execute(
            "INSERT INTO settings VALUES(?,?)",
            ("region", sg.to_wkb(self.mask, byte_order=1)),
        )
        demo = json.loads((ROOT / "data/demo.json").read_bytes())["demo"]
        self.db.execute("INSERT INTO settings VALUES(?,?)", ("defaults", dump(demo)))


def build(source: Path, dest: Path) -> None:
    with source.open("rb") as f:
        if sha256(f.read()).hexdigest() != PBF_DIGEST:
            raise ValueError(
                "Expected the pinned NCT extract. Check source or update version and tests."
            )
    boundary = Boundary()
    boundary.apply_file(str(source), locations=True, idx="flex_mem")
    if len(boundary.found) != 1:
        raise ValueError("Missing NCT geometry")
    mask = boundary.found[0]
    sg.prepare(mask)
    km2 = abs(Geod(ellps="WGS84").geometry_area_perimeter(sg.orient_polygons(mask))[0]) / 1e6
    if not 1470 < km2 < 1490:
        raise ValueError("Unexpected territory area")
    dest.mkdir(parents=True, exist_ok=True)
    temp = dest / "building.sqlite3"
    output = dest / "city.sqlite3"
    if temp.exists():
        raise FileExistsError("Inspect unfinished build before restarting")
    db = sqlite3.connect(temp)
    try:
        db.executescript("""
            CREATE TABLE tiles(x INTEGER, y INTEGER, kind TEXT, body BLOB, PRIMARY KEY(x,y,kind)) WITHOUT ROWID;
            CREATE TABLE walk(a INTEGER,b INTEGER,ax INTEGER,ay INTEGER,bx INTEGER,by INTEGER);
            CREATE TABLE settings(k TEXT PRIMARY KEY,body BLOB) WITHOUT ROWID;
        """)
        extract = Extract(mask, db)
        print("NCT boundary:", round(km2, 2), "km²", flush=True)
        extract.apply_file(str(source), locations=True, idx="flex_mem")
        print(
            "Screened features:",
            extract.totals,
            len(extract.roads),
            "streets",
            flush=True,
        )
        extract.network()
        print("Screened paths:", extract.totals["pedestrianEdges"], flush=True)
        extract.write()
        db.commit()
        if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("Database check failed")
    finally:
        db.close()
    digest = sha256(temp.read_bytes()).hexdigest()
    meta = {
        "file": output.name,
        "bytes": temp.stat().st_size,
        "sha256": digest,
        "version": "dl-261219-" + digest[:9],
        "source": SOURCE,
        "sourceSha256": PBF_DIGEST,
        "osmTimestamp": DATE,
        "boundaryRelation": NCT_ID,
        "attribution": CREDIT,
        "license": "https://opendatacommons.org/licenses/odbl/1-0/",
        "bounds": mask.bounds,
        "areaKm2": round(km2, 4),
        "stats": extract.totals,
        "heights": extract.heights,
    }
    temp.replace(output)
    (dest / "manifest.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf8", newline="\n"
    )
    print(json.dumps(meta, indent=2, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--dest", type=Path, default=ROOT / "data/delhi")
    options = parser.parse_args()
    build(options.source, options.dest)
