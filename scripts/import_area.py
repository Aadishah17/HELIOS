"""Rebuild the public demo from the pinned OSM response, or compare candidate cities.

Run with the repo root and backend on PYTHONPATH. This command never contacts
Overpass. A changed source needs a new data release and new acceptance checks.
"""

from __future__ import annotations

import argparse
import collections
import gzip
import hashlib
import json
import math
import re
from itertools import pairwise
from pathlib import Path
from typing import Any

import networkx as nx
import shapely as sg
from helios.geo import AREA_ID, BOUNDS, CENTER, RADIUS_M, ZONE, Coord, in_area, xy

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = DATA / "raw" / "connaught-place-20261217.json.gz"
AREA = DATA / "processed" / "area.json.gz"
MANIFEST = DATA / "manifest.json"
ATTRIBUTION = "© OpenStreetMap contributors, ODbL 1.0"
OPEN = {"yes", "designated", "permissive", "official"}
FOOT = {"footway", "steps", "path", "pedestrian", "living_street"}
STREET = {"service", "residential", "unclassified"}
BLOCKING = {
    "gate",
    "lift_gate",
    "afc_gate",
    "block",
    "fence",
    "wall",
    "yes",
    "door",
    "toll_booth",
}
CATEGORIES = {
    "commercial": 12.8,
    "retail": 9.6,
    "office": 19.2,
    "apartments": 12.8,
    "school": 9.6,
    "residential": 9.6,
    "house": 6.4,
    "hotel": 16.0,
    "roof": 3.2,
    "toilets": 3.2,
    "kiosk": 3.2,
    "shed": 3.2,
    "hut": 3.2,
}
type Json = dict[str, Any]


def allowed_node(tags: dict[str, str]) -> bool:
    """Prefer explicit pedestrian access. Omit ambiguous gates and restrictions."""
    permit = tags.get("foot", tags.get("access"))
    if permit is not None:
        return permit in OPEN
    return tags.get("barrier") not in BLOCKING


def walkable(tags: dict[str, str]) -> bool:
    """Restrict car roads to quiet streets or an explicit foot permission."""
    kind = tags.get("highway", "")
    if not allowed_node(tags) or tags.get("area") == "yes":
        return False
    if (
        tags.get("indoor") == "yes"
        or tags.get("location") == "underground"
        or tags.get("level", "").startswith("-")
        or tags.get("layer", "").startswith("-")
    ):
        return False
    if tags.get("oneway:foot") in {"yes", "-1", "1"} or tags.get("conveying") in {
        "yes",
        "forward",
        "backward",
    }:
        return False
    if tags.get("construction") or tags.get("tunnel") in {"yes", "building_passage"}:
        return False
    if tags.get("foot:conditional") or tags.get("access:conditional"):
        return False
    if tags.get("foot") in OPEN and kind in {
        "cycleway",
        "tertiary",
        "secondary",
        "primary",
    }:
        return True
    if kind in FOOT:
        return True
    return (
        kind in STREET
        and tags.get("service")
        not in {"driveway", "drive-through", "parking_aisle", "emergency_access"}
        and tags.get("sidewalk") not in {"separate", "no"}
    )


def metric(raw: str) -> float | None:
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(m|metres?|ft|')?\s*", raw, flags=re.I)
    if not match:
        return None
    return float(match[1]) * (0.3048 if (match[2] or "").lower() in {"ft", "'"} else 1)


def height(tags: dict[str, str]) -> tuple[float, float | None, str]:
    levels = metric(tags.get("building:levels", ""))
    if levels is not None and not 0.5 <= levels <= 75:
        levels = None
    recorded = metric(tags.get("height", ""))
    if recorded and 0.5 <= recorded <= 300:
        return round(recorded, 3), levels, "recorded"
    if levels:
        return round(3.2 * levels, 2), levels, "levels"
    if tags.get("building") in CATEGORIES:
        return CATEGORIES[tags["building"]], None, "category"
    return 9.6, None, "fallback"


def index(source: Json) -> tuple[dict[int, Json], dict[int, Json], list[Json]]:
    if source.get("remark") or not source.get("elements"):
        raise ValueError("Missing or truncated Overpass result")
    nodes = {e["id"]: e for e in source["elements"] if e["type"] == "node"}
    ways = {e["id"]: e for e in source["elements"] if e["type"] == "way"}
    relations = [e for e in source["elements"] if e["type"] == "relation"]
    return nodes, ways, relations


def survey(source: Json) -> Json:
    """Cheap screening on each raw, buffered candidate, prior to rendering."""
    nodes, ways, relations = index(source)
    graph = nx.Graph()
    tagged = [e["tags"] for e in [*ways.values(), *relations] if "building" in e.get("tags", {})]
    for way in ways.values():
        if not walkable(way.get("tags", {})):
            continue
        for a, b in pairwise(way["nodes"]):
            if a != b and all(allowed_node(nodes[n].get("tags", {})) for n in (a, b)):
                graph.add_edge(a, b)
    main = graph.subgraph(max(nx.connected_components(graph), key=len))
    biconnected = max(nx.biconnected_components(main), key=len)
    return {
        "osmTimestamp": source["osm3s"]["timestamp_osm_base"],
        "buildingElements": len(tagged),
        "explicitHeight": sum(height(t)[2] == "recorded" for t in tagged),
        "levelsOnly": sum(height(t)[2] == "levels" for t in tagged),
        "heightOrLevelsPct": round(
            100 * sum(height(t)[2] in {"recorded", "levels"} for t in tagged) / len(tagged),
            2,
        ),
        "pedestrianNodes": graph.number_of_nodes(),
        "largestComponent": main.number_of_nodes(),
        "independentCycles": main.number_of_edges() - main.number_of_nodes() + 1,
        "largestBiconnected": len(biconnected),
        "footwayWays": sum(w.get("tags", {}).get("highway") == "footway" for w in ways.values()),
        "benches": sum(n.get("tags", {}).get("amenity") == "bench" for n in nodes.values()),
        "parkWays": sum(w.get("tags", {}).get("leisure") == "park" for w in ways.values()),
    }


def part_polys(geom: sg.Geometry) -> list[sg.Polygon]:
    if geom.is_empty:
        return []
    if geom.geom_type == "Polygon":
        return [geom]
    return [g for p in getattr(geom, "geoms", ()) for g in part_polys(p)]


def as_feature(identifier: str, kind: str, name: str, geometry: sg.Geometry, **props: Any) -> Json:
    return {
        "type": "Feature",
        "properties": {"id": identifier, "kind": kind, "name": name, **props},
        "geometry": sg.geometry.mapping(geometry),
    }


def label(tags: dict[str, str]) -> str:
    return (tags.get("name:en") or tags.get("name") or "").strip()[:100]


def build(source: Json) -> tuple[Json, Json]:
    nodes, ways, relations = index(source)
    coords = {i: (n["lon"], n["lat"]) for i, n in nodes.items()}
    metres = {i: xy(p) for i, p in coords.items()}
    buildings, network = [], []
    park_geoms, obstacles, barriers = [], [], []
    rings_used = set()
    counts: collections.Counter[str] = collections.Counter()
    core = sg.box(*BOUNDS)
    study = sg.box(77.20660, 28.62145, 77.23230, 28.64415)

    def add_polygon(identifier: str, tags: Json, shape: sg.Geometry) -> None:
        # The Rajiv Chowk concourse sits below the park. Extruding a zero-storey
        # station at the fallback height would manufacture a large false shadow.
        if tags.get("location") == "underground" or (
            tags.get("layer", "").startswith("-") and tags.get("building:levels", "0") == "0"
        ):
            return
        if not shape.is_valid:
            shape = sg.make_valid(shape)
        for idx, poly in enumerate(part_polys(shape)):
            if not poly.intersects(study) or poly.area < 1e-11:
                continue
            feature_id = identifier if idx == 0 else f"{identifier}-{idx}"
            if "building" in tags and tags["building"] not in {
                "no",
                "construction",
                "ruins",
            }:
                h, levels, origin = height(tags)
                buildings.append(
                    as_feature(
                        feature_id,
                        tags["building"],
                        label(tags),
                        poly,
                        heightM=h,
                        levels=levels,
                        source=origin,
                    )
                )
                if core.intersects(poly):
                    counts[origin] += 1
            elif tags.get("leisure") == "park" and allowed_node(tags):
                park_geoms.append((poly, feature_id, label(tags)))
                network.append(as_feature(feature_id, "park", label(tags), poly, walkable=False))
            if tags.get("landuse") in {
                "military",
                "construction",
                "railway",
            } or not allowed_node(tags):
                obstacles.append(poly)

    # Assemble split relation rings first. An inner courtyard is a void, not a tower.
    for relation in relations:
        members = [m for m in relation["members"] if m["type"] == "way"]
        parts: dict[str, list[sg.LineString]] = {"outer": [], "inner": []}
        for member in members:
            refs = ways[member["ref"]]["nodes"]
            parts["inner" if member["role"] == "inner" else "outer"].append(
                sg.LineString([coords[i] for i in refs])
            )
        outer = sg.build_area(sg.MultiLineString(parts["outer"]))
        inner = sg.build_area(sg.MultiLineString(parts["inner"]))
        if outer.is_empty:
            raise ValueError(f"Unclosed relation {relation['id']}")
        add_polygon("r" + str(relation["id"]), relation["tags"], outer.difference(inner))
        rings_used.update(m["ref"] for m in members if m["role"] != "inner")

    for wid, way in ways.items():
        tags = way.get("tags", {})
        refs = way["nodes"]
        if tags.get("barrier") in {"wall", "fence", "hedge", "retaining_wall"}:
            barriers.append(sg.LineString([coords[i] for i in refs]))
        if (
            wid not in rings_used
            and refs[0] == refs[-1]
            and len(refs) >= 4
            and ("highway" not in tags or tags.get("area") == "yes")
        ):
            add_polygon("w" + str(wid), tags, sg.Polygon([coords[i] for i in refs]))

    # Only join roads at shared OSM node IDs. A planar intersection may be a bridge.
    # Screen against private compounds in addition to explicit way and node access.
    restricted = sg.STRtree(obstacles)
    walls = sg.STRtree(barriers)
    graph = nx.Graph()
    edge_records = []
    for wid, way in ways.items():
        tags = way.get("tags", {})
        kind = tags.get("highway")
        if (
            not kind
            or kind in {"corridor", "construction", "proposed", "elevator"}
            or tags.get("indoor") == "yes"
        ):
            continue
        refs = way["nodes"]
        permitted = walkable(tags)
        # Split at each actual change of access to avoid drawing a forbidden stub as open.
        runs: list[tuple[bool, list[int]]] = []
        for a, b in pairwise(refs):
            dist = math.dist(metres[a], metres[b])
            if dist < 0.01:
                continue
            segment = sg.LineString([coords[a], coords[b]])
            if not study.intersects(segment):
                continue
            ok = permitted and all(allowed_node(nodes[n].get("tags", {})) for n in (a, b))
            if ok and tags.get("foot") not in OPEN:
                ok = (
                    not len(restricted.query(segment, predicate="crosses"))
                    and not len(restricted.query(segment, predicate="within"))
                    and not len(walls.query(segment, predicate="crosses"))
                )
            if ok and max(abs(k) for n in (a, b) for k in metres[n]) > 1050:
                ok = False
            if ok:
                graph.add_edge(a, b)
                edge_records.append([a, b, str(wid), label(tags), kind])
            if not runs or runs[-1][0] != ok or runs[-1][1][-1] != a:
                runs.append((ok, [a]))
            runs[-1][1].append(b)
        for idx, (access, ids) in enumerate(runs):
            line = sg.LineString([coords[i] for i in ids])
            network.append(as_feature(f"w{wid}-{idx}", kind, label(tags), line, walkable=access))

    # Rank by mapped *inside* the study area, not by streets in the caster buffer.
    connected = max(
        nx.connected_components(graph),
        key=lambda group: sum(in_area(coords[i]) for i in group),
    )
    footpath_nodes = {n for a, b, _, _, kind in edge_records if kind in FOOT for n in (a, b)}
    all_nodes = sorted(graph)
    complete_tree = sg.STRtree([sg.Point(metres[i]) for i in all_nodes])
    center_ids = sorted(n for n in connected if in_area(coords[n]))
    tree = sg.STRtree([sg.Point(metres[i]) for i in center_ids])
    structures = sg.STRtree([sg.geometry.shape(f["geometry"]) for f in buildings])

    def usable_entry(p: Coord, limit: float = 40) -> Coord | None:
        indexes = tree.query(sg.Point(xy(p)), predicate="dwithin", distance=limit)
        for i in sorted(
            indexes,
            key=lambda i: (math.dist(metres[center_ids[i]], xy(p)), center_ids[i]),
        ):
            q = coords[center_ids[i]]
            if (
                not len(walls.query(sg.LineString([p, q]), predicate="crosses"))
                and not len(structures.query(sg.Point(q), predicate="within"))
                and not len(restricted.query(sg.Point(q), predicate="within"))
            ):
                return q
        return None

    places, seats, names = [], [], set()
    for nid, node in sorted(nodes.items()):
        p = coords[nid]
        if not in_area(p):
            continue
        tags = node.get("tags", {})
        if not tags or not allowed_node(tags):
            continue
        if tags.get("highway") == "crossing":
            network.append(
                as_feature(
                    "n" + str(nid),
                    "crossing",
                    label(tags),
                    sg.Point(p),
                    walkable=nid in connected,
                )
            )
        if tags.get("amenity") == "bench" and not tags.get("indoor"):
            if len(restricted.query(sg.Point(p), predicate="within")) or len(
                structures.query(sg.Point(p), predicate="within")
            ):
                continue
            entry = usable_entry(p, 24)
            if entry is None:
                continue
            # Require a positive public signal. Untagged seats off the public path
            # network or inside an inaccessible site are never promoted.
            park = next(
                (label_ for poly, _, label_ in park_geoms if poly.covers(sg.Point(p))),
                None,
            )
            nearest = all_nodes[int(complete_tree.nearest(sg.Point(xy(p))))]
            if nearest not in connected or nearest not in footpath_nodes:
                continue
            if park is None and math.dist(metres[nearest], xy(p)) > 8:
                continue
            connector = sg.LineString([p, coords[nearest]])
            if any(
                len(index_.query(connector, predicate="crosses"))
                for index_ in (structures, walls, restricted)
            ):
                continue
            name = (park or "Rajiv Chowk") + f" bench {len(seats) + 1}"
            seats.append({"id": "n" + str(nid), "name": name, "point": p, "kind": "bench"})
            network.append(as_feature("n" + str(nid), "bench", name, sg.Point(p), walkable=True))
            continue
        kind = next(
            (
                tags[k]
                for k in (
                    "railway",
                    "tourism",
                    "amenity",
                    "place",
                    "shop",
                    "office",
                    "public_transport",
                    "historic",
                    "highway",
                )
                if k in tags
            ),
            None,
        )
        text = label(tags)
        if (
            not kind
            or not text
            or text.casefold() in names
            or tags.get("access") in {"private", "no"}
        ):
            continue
        if kind in {
            "subway_entrance",
            "station",
            "attraction",
            "monument",
            "museum",
            "bus_stop",
            "post_office",
            "theatre",
            "cinema",
            "cafe",
            "restaurant",
            "mall",
            "bookshop",
            "department_store",
            "library",
            "hotel",
            "fast_food",
            "marketplace",
            "place_of_worship",
            "pharmacy",
            "bank",
            "ice_cream",
            "neighbourhood",
        }:
            access_point = usable_entry(p, 55)
            if access_point is not None:
                places.append(
                    {
                        "id": "n" + str(nid),
                        "name": text,
                        "point": access_point,
                        "kind": kind,
                    }
                )
                names.add(text.casefold())

    for poly, uid, name in park_geoms:
        if not name or not core.intersects(poly):
            continue
        pts = [coords[i] for i in center_ids if poly.covers(sg.Point(coords[i]))]
        if len(pts) < 2:
            continue
        target = min(pts, key=lambda q: poly.centroid.distance(sg.Point(q)))
        place = {"id": uid, "name": name, "point": target, "kind": "park"}
        if not len(structures.query(sg.Point(target), predicate="within")):
            seats.append(place)
            places.append(place)

    # Named street entrances add addresses even where no POI is close to the route.
    street_nodes: dict[str, list[int]] = collections.defaultdict(list)
    for a, _, _, text, _ in edge_records:
        if text and a in connected and in_area(coords[a]):
            street_nodes[text].append(a)
    for text, ids in street_nodes.items():
        if text.casefold() not in names:
            node = min(ids, key=lambda i: math.hypot(*metres[i]))
            places.append(
                {
                    "id": f"street-{node}",
                    "name": text,
                    "point": coords[node],
                    "kind": "street",
                }
            )
            names.add(text.casefold())
    places.sort(key=lambda p: (p["kind"] != "subway_entrance", p["name"]))
    total = sum(counts.values())
    metadata = {
        "areaId": AREA_ID,
        "name": "Connaught Place",
        "city": "New Delhi",
        "center": CENTER,
        "bounds": BOUNDS,
        "zone": ZONE,
        "places": places,
        "attribution": ATTRIBUTION,
        "estimatedPct": round(100 * (total - counts["recorded"]) / total, 2),
    }
    data = {
        "area": metadata,
        "coverage": list(study.bounds),
        "buildings": {"type": "FeatureCollection", "features": buildings},
        "network": {"type": "FeatureCollection", "features": network},
        "vertices": {str(i): coords[i] for i in sorted(graph)},
        "edges": edge_records,
        "seats": seats,
    }
    provenance = {
        "coreWidthM": RADIUS_M * 2,
        "coreKm2": (RADIUS_M * 2 / 1000) ** 2,
        "heightSourcesCore": dict(counts),
        "buildingPolygons": len(buildings),
        "heightSourcesBuffered": dict(
            collections.Counter(f["properties"]["source"] for f in buildings)
        ),
        "pedestrianEdges": graph.number_of_edges(),
        "pedestrianNodes": len(graph),
        "connectedNodes": len(connected),
        "connectedNodesCore": len(center_ids),
        "components": nx.number_connected_components(graph),
        "corePlaces": len(places),
        "publicSeatsOrParkPoints": len(seats),
        "networkFeatures": len(network),
    }
    return data, provenance


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def pack(data: Json) -> bytes:
    # gzip OS markers differ by platform with gzip.compress(mtime=0) on CPython 3.12.
    import io

    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0, compresslevel=9) as stream:
        stream.write(
            json.dumps(
                data,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            ).encode()
        )
    return buf.getvalue()


def rebuild(check: bool = False) -> None:
    compressed = RAW.read_bytes()
    source = json.loads(gzip.decompress(compressed))
    prior = json.loads(MANIFEST.read_text(encoding="utf8")) if MANIFEST.exists() else None
    if prior and digest(compressed) != prior["raw"]["sha256"]:
        raise ValueError(
            "Source hash changed. Preserve the original release and create a new version."
        )
    data, stats = build(source)
    config = json.loads((DATA / "demo.json").read_text(encoding="utf8"))
    data["area"].update(config)
    version = "cp-20261217-" + digest(gzip.decompress(pack(data)))[:10]
    data["area"]["datasetVersion"] = version
    data["area"]["demo"].update({"areaId": AREA_ID, "datasetVersion": version, "zone": ZONE})
    blob = pack(data)
    manifest = {
        "datasetVersion": version,
        "retrieved": "2026-12-17",
        "osmTimestamp": source["osm3s"]["timestamp_osm_base"],
        "attribution": ATTRIBUTION,
        "license": "https://opendatacommons.org/licenses/odbl/1-0/",
        "endpoint": "https://overpass-api.de/api/interpreter",
        "query": "raw/connaught-place.overpassql",
        "raw": {
            "path": RAW.relative_to(DATA).as_posix(),
            "sha256": digest(compressed),
            "uncompressedSha256": digest(gzip.decompress(compressed)),
        },
        "processed": {
            "path": AREA.relative_to(DATA).as_posix(),
            "sha256": digest(blob),
            "bytes": len(blob),
        },
        "crs": "WGS84 local azimuthal equidistant, lon_0=77.21945 lat_0=28.6328",
        "bounds": BOUNDS,
        "coverage": data["coverage"],
        "stats": stats,
        "floorsM": 3.2,
        "categoryM": CATEGORIES,
        "defaultM": 9.6,
    }
    if check:
        if not prior or prior["datasetVersion"] != version or prior["stats"] != stats:
            raise ValueError("Computed geography differs from the pinned release")
        existing = AREA.read_bytes()
        if digest(existing) != prior["processed"]["sha256"] or gzip.decompress(
            existing
        ) != gzip.decompress(blob):
            raise ValueError("Invalid processed file or different content")
    else:
        AREA.parent.mkdir(exist_ok=True)
        AREA.write_bytes(blob)
        MANIFEST.write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
        )
    print(version, stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Recompute and compare without writing."
    )
    parser.add_argument(
        "--survey",
        type=Path,
        nargs="?",
        const=DATA / "survey",
        help="Compare the four packaged candidate extracts or pass an alternate directory.",
    )
    args = parser.parse_args()
    if args.survey:
        result = {}
        for city, source in {
            "cp": "connaught-place",
            "bkc": "bandra-kurla",
            "nariman": "nariman-point",
            "blr": "bengaluru-mg-road",
        }.items():
            archive = args.survey / f"{source}.json.gz"
            raw = (
                gzip.decompress(archive.read_bytes())
                if archive.exists()
                else (args.survey / f"{city}.json").read_bytes()
            )
            result[city] = {"sha256": digest(raw), **survey(json.loads(raw))}
        if args.check and result != json.loads((DATA / "survey.json").read_bytes()):
            raise ValueError("Candidate data or screening metrics differ from the recorded survey")
        print(json.dumps(result, indent=2))
    else:
        rebuild(args.check)
