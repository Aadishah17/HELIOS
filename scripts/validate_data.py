"""Audit the pinned OSM release, its pedestrian topology and demo inputs offline."""

from __future__ import annotations

import argparse
import gzip
import json
import math
import os
from collections import Counter
from itertools import pairwise

import networkx as nx
import shapely as sg
from helios.district import District, district, project
from helios.geo import AREA_ID, BOUNDS, CENTER, ZONE, in_area, xy
from helios.shadows import validate_edits

from scripts.import_area import (
    AREA,
    ATTRIBUTION,
    CATEGORIES,
    DATA,
    MANIFEST,
    RAW,
    ROOT,
    Json,
    allowed_node,
    digest,
    height,
    index,
    rebuild,
    survey,
    walkable,
)

type Edge = tuple[int, int]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def check_sources() -> tuple[Json, Json]:
    # Confirm fixed local paths before district() can open a file or create an S3 client.
    require(
        os.getenv("HELIOS_MODE", "local") == "local" and not os.getenv("HELIOS_DATA_PATH"),
        "Use local mode and unset HELIOS_DATA_PATH to audit the bundled release.",
    )
    manifest = json.loads(MANIFEST.read_bytes())
    require(
        manifest["raw"]["path"] == RAW.relative_to(DATA).as_posix()
        and manifest["processed"]["path"] == AREA.relative_to(DATA).as_posix()
        and manifest["query"] == "raw/connaught-place.overpassql"
        and (DATA / manifest["query"]).is_file(),
        "Unexpected or missing release files",
    )
    packed = RAW.read_bytes()
    require(digest(packed) == manifest["raw"]["sha256"], "Raw archive hash mismatch")
    raw = gzip.decompress(packed)
    require(digest(raw) == manifest["raw"]["uncompressedSha256"], "Raw JSON hash mismatch")
    source = json.loads(raw)
    require(
        manifest["osmTimestamp"] == source["osm3s"]["timestamp_osm_base"]
        and manifest["attribution"] == ATTRIBUTION
        and manifest["license"] == "https://opendatacommons.org/licenses/odbl/1-0/"
        and manifest["floorsM"] == 3.2
        and manifest["defaultM"] == 9.6
        and manifest["categoryM"] == CATEGORIES,
        "Source metadata or height assumptions differ",
    )
    blob = AREA.read_bytes()
    require(
        len(blob) == manifest["processed"]["bytes"]
        and digest(blob) == manifest["processed"]["sha256"],
        "Processed archive size or hash mismatch",
    )
    # The runtime loader enforces the compressed and expanded limits as well.
    return manifest, source


def check_surveys() -> None:
    expected = json.loads((DATA / "survey.json").read_bytes())
    observed = {}
    for key, name in {
        "cp": "connaught-place",
        "bkc": "bandra-kurla",
        "nariman": "nariman-point",
        "blr": "bengaluru-mg-road",
    }.items():
        require((DATA / "survey" / f"{name}.overpassql").is_file(), f"Missing {name} query")
        raw = gzip.decompress((DATA / "survey" / f"{name}.json.gz").read_bytes())
        observed[key] = {"sha256": digest(raw), **survey(json.loads(raw))}
    require(expected == observed, "Candidate survey hashes, timestamps or metrics differ")


def crossing_edges(city: District) -> set[Edge]:
    """Flag edges entering a footprint interior, allowing mere frontage contact."""
    blocked = set()
    for a, b in city.graph.edges:
        line = sg.LineString([city.projected[a], city.projected[b]])
        if any(
            line.relate_pattern(city.footprints[i], "T********")
            for i in city.structures.query(line, predicate="intersects")
        ):
            blocked.add((min(a, b), max(a, b)))
    return blocked


def validate() -> tuple[District, Json, set[Edge]]:
    manifest, source = check_sources()
    city = district()
    area = city.area
    city.check(area.demo)
    require(
        (area.area_id, area.zone, area.center, area.bounds) == (AREA_ID, ZONE, CENTER, BOUNDS)
        and area.dataset_version == manifest["datasetVersion"]
        and area.attribution == ATTRIBUTION
        and list(BOUNDS) == manifest["bounds"]
        and city.coverage.equals(project(sg.box(*manifest["coverage"])))
        and city.coverage.covers(project(sg.box(*BOUNDS))),
        "Area bounds, version, coverage or attribution mismatch",
    )
    require(
        area.demo.model_dump(mode="json")
        == json.loads((ROOT / "contracts/walk.json").read_bytes()),
        "Public walk differs from the packaged demo",
    )
    validate_edits(city, (area.parcel,))
    nodes, ways, relations = index(source)
    relation_tags = {r["id"]: r["tags"] for r in relations}
    core = sg.box(*BOUNDS)
    counts: Counter[str] = Counter()
    for feature in city.buildings.features:
        props = feature.properties
        osm_id = int(props.id[1:].split("-")[0])
        tags = ways[osm_id]["tags"] if props.id.startswith("w") else relation_tags[osm_id]
        require(
            height(tags) == (props.height_m, props.levels, props.source),
            f"Height provenance mismatch for {props.id}",
        )
        if core.intersects(sg.geometry.shape(feature.geometry.model_dump())):
            counts[props.source] += 1
    stats = manifest["stats"]
    require(
        counts == stats["heightSourcesCore"]
        and counts.total() > 0
        and area.estimated_pct
        == round(100 * (counts.total() - counts["recorded"]) / counts.total(), 2)
        and len(city.footprints) == stats["buildingPolygons"]
        and Counter(f.properties.source for f in city.buildings.features)
        == stats["heightSourcesBuffered"],
        "Height coverage mismatch",
    )
    for collection in (city.network, city.buildings):
        ids = [f.properties.id for f in collection.features]
        require(len(set(ids)) == len(ids), "Duplicate feature ID")
    for segment in city.network.features:
        geom = project(sg.geometry.shape(segment.geometry.model_dump()))
        require(not geom.is_empty and geom.is_valid, f"Invalid geometry {segment.properties.id}")

    graph = city.graph
    require(set(graph) == set(city.vertices), "Unreferenced or missing pedestrian node")
    for i, point in city.vertices.items():
        node = nodes[i]
        require(
            point == (node["lon"], node["lat"])
            and max(map(abs, city.projected[i])) <= 1050
            and allowed_node(node.get("tags", {})),
            f"Invalid walking node {i}",
        )
    surfaces: Counter[str] = Counter()
    for a, b, edge in graph.edges(data=True):
        way = ways[int(edge["way"])]
        require(
            walkable(way["tags"])
            and edge["distance"] >= 0.01
            and any((i, j) in {(a, b), (b, a)} for i, j in pairwise(way["nodes"])),
            f"Invalid or disconnected way segment on {edge['way']}",
        )
        surfaces[way["tags"].get("surface", "unspecified")] += 1
    components = list(nx.connected_components(graph))
    main = max(components, key=lambda group: sum(in_area(city.vertices[n]) for n in group))
    main_core = sum(in_area(city.vertices[n]) for n in main)
    observed = {
        "pedestrianEdges": graph.number_of_edges(),
        "pedestrianNodes": len(graph),
        "components": len(components),
        "connectedNodes": len(main),
        "connectedNodesCore": main_core,
        "corePlaces": len(area.places),
        "publicSeatsOrParkPoints": len(city.seats),
        "networkFeatures": len(city.network.features),
    }
    require(all(stats[k] == v for k, v in observed.items()), "Network statistics mismatch")
    for place in [*area.places, *city.seats]:
        require(city.snap(place.point) in main, f"Disconnected place {place.id}")
    for place in city.seats:
        require(
            not len(city.structures.query(sg.Point(xy(place.point)), predicate="intersects"))
            and math.dist(xy(place.point), city.projected[city.snap(place.point)]) <= 24,
            f"Indoor or remote seat or park point {place.id}",
        )
    for point in (area.demo.origin, area.demo.destination):
        require(city.vertices[city.snap(point)] == point, "Demo endpoint requires snapping")
    main_graph = graph.subgraph(main)
    blocked = crossing_edges(city)
    report = {
        "datasetVersion": area.dataset_version,
        "osmTimestamp": manifest["osmTimestamp"],
        "rawSha256": manifest["raw"]["sha256"],
        "processedSha256": manifest["processed"]["sha256"],
        "querySha256LF": {
            query.relative_to(DATA).as_posix(): digest(query.read_text(encoding="utf8").encode())
            for query in sorted(DATA.glob("*/*.overpassql"))
        },
        "coreBuildings": counts.total(),
        "heightSourcesCore": dict(counts),
        "estimatedPct": area.estimated_pct,
        **observed,
        "allCoreNodes": sum(in_area(p) for p in city.vertices.values()),
        "selectedComponentEdges": main_graph.number_of_edges(),
        "selectedComponentCycles": main_graph.number_of_edges() - len(main) + 1,
        "largestBiconnectedInSelection": max(map(len, nx.biconnected_components(main_graph))),
        "edgeSurfaces": dict(sorted(surfaces.items())),
        "possibleBuildingInteriorEdges": len(blocked),
        "selectedComponentInteriorEdges": sum(a in main for a, _ in blocked),
        "publicPointsByKind": dict(Counter(p.kind for p in city.seats)),
        "parkPolygons": sum(f.properties.kind == "park" for f in city.network.features),
        "crossingPoints": sum(f.properties.kind == "crossing" for f in city.network.features),
        "selectedComponentCrossings": sum(
            f.properties.kind == "crossing" and f.properties.walkable for f in city.network.features
        ),
    }
    return city, report, blocked


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--check", action="store_true", help="Also reproduce the four surveys and import."
    )
    args = cli.parse_args()
    report = validate()[1]
    if args.check:
        check_surveys()
        rebuild(check=True)
    print(json.dumps(report, indent=2, ensure_ascii=False))
