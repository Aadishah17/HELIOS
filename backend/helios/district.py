"""Load the pinned demo or a bounded NCT study from verified local geometry."""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import math
import os
import threading
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import networkx as nx
import shapely as sg
from shapely.geometry import shape

from .geo import AREA_ID, Coord, Geo, get_geo, in_area, xy
from .models import Area, Buildings, Network, Place, Problem, Scene

DATA = Path(__file__).resolve().parents[2] / "data"
MAX_COMPRESSED = 4 * 1024 * 1024
MAX_EXPANDED = 32 * 1024 * 1024


def cloud() -> bool:
    return os.getenv("HELIOS_MODE", "local") == "aws"


def load_data() -> dict[str, Any]:
    if cloud():
        import boto3
        from botocore.config import Config

        s3 = boto3.client(
            "s3",
            config=Config(connect_timeout=2, read_timeout=4, retries={"total_max_attempts": 2}),
        )
        body = s3.get_object(Bucket=os.environ["HELIOS_BUCKET"], Key=os.environ["HELIOS_DATA_KEY"])[
            "Body"
        ]
        try:
            blob = body.read(MAX_COMPRESSED + 1)
        finally:
            body.close()
        expected = os.environ["HELIOS_DATA_SHA256"]
    else:
        path = os.getenv("HELIOS_DATA_PATH")
        if path:
            blob = Path(path).read_bytes()
            expected = os.getenv("HELIOS_DATA_SHA256") or hashlib.sha256(blob).hexdigest()
        else:
            manifest = json.loads((DATA / "manifest.json").read_bytes())
            blob = (DATA / manifest["processed"]["path"]).read_bytes()
            expected = manifest["processed"]["sha256"]
    if len(blob) > MAX_COMPRESSED or hashlib.sha256(blob).hexdigest() != expected:
        raise ValueError("Invalid dataset digest or size")
    with gzip.GzipFile(fileobj=io.BytesIO(blob)) as gz:
        raw = gz.read(MAX_EXPANDED + 1)
    if len(raw) > MAX_EXPANDED:
        raise ValueError("Dataset exceeds expanded size limit")
    result = json.loads(raw)
    if not isinstance(result, dict):
        raise ValueError("Invalid dataset structure")
    return result


@dataclass(frozen=True)
class District:
    area: Area
    buildings: Buildings
    network: Network
    seats: tuple[Place, ...]
    vertices: dict[int, Coord]
    projected: dict[int, Coord]
    graph: nx.Graph
    ids: tuple[int, ...]
    vertex_tree: sg.STRtree
    footprints: tuple[sg.Polygon, ...]
    heights: tuple[float, ...]
    structures: sg.STRtree
    roads: sg.STRtree
    public_spaces: sg.STRtree
    coverage: sg.Polygon

    def snap(self, point: Coord) -> int:
        validate_point(point)
        if not self.ids or self.area.routing_available is False:
            raise Problem(
                "NO_NEARBY_PATH", "No connected walk is mapped here. Choose another centre."
            )
        p = sg.Point(xy(point))
        nearest = int(self.vertex_tree.nearest(p))
        if p.distance(self.vertex_tree.geometries[nearest]) > 40:
            raise Problem(
                "NO_NEARBY_PATH", "Choose a point within 40 m of a mapped walking junction."
            )
        return self.ids[nearest]

    def check(self, scene: Scene) -> None:
        if scene.area_id != self.area.area_id:
            raise Problem("UNSUPPORTED_AREA", "Reopen the matching Delhi neighbourhood.")
        if scene.dataset_version != self.area.dataset_version:
            raise Problem(
                "DATASET_MISMATCH",
                "This map has changed. Reload the current area before recalculating.",
                409,
            )


def validate_point(point: Coord) -> None:
    if not in_area(point):
        raise Problem("OUTSIDE_AREA", "Select a point inside the study area or use the demo entry.")
    if get_geo().area_id != AREA_ID:
        from .delhi import source

        if not sg.contains_xy(source().region, *point):
            raise Problem("OUTSIDE_DELHI", "Choose a point inside Delhi NCT.")


def project(geometry: sg.Geometry) -> sg.Geometry:
    return sg.transform(geometry, get_geo().project.transform, interleaved=False)


def from_data(data: dict[str, Any]) -> District:
    verts = {int(i): (p[0], p[1]) for i, p in data["vertices"].items()}
    projected = {i: xy(p) for i, p in verts.items()}
    graph = nx.Graph()
    for a, b, wid, street, kind in data["edges"]:
        graph.add_edge(
            a,
            b,
            distance=math.dist(projected[a], projected[b]),
            way=wid,
            kind=kind,
            street=street or kind.replace("_", " ").capitalize(),
        )
    ordered = tuple(sorted(verts))
    tree = sg.STRtree([sg.Point(projected[i]) for i in ordered])
    buildings = Buildings.model_validate(data["buildings"])
    network = Network.model_validate(data["network"])
    footprints = tuple(project(shape(f["geometry"])) for f in data["buildings"]["features"])
    heights = tuple(f.properties.height_m for f in buildings.features)
    if (not footprints and get_geo().area_id == AREA_ID) or not all(
        p.is_valid and p.area > 0 for p in footprints
    ):
        raise ValueError("Invalid building geometry")
    if not all(0 < h <= 300 and math.isfinite(h) for h in heights):
        raise ValueError("Invalid building height")
    lines = [
        project(shape(f["geometry"]))
        for f in data["network"]["features"]
        if f["geometry"]["type"] == "LineString"
    ]
    public_spaces = [
        project(shape(f["geometry"]))
        for f in data["network"]["features"]
        if f["properties"]["kind"] in ("park", "bench")
    ]
    cover = sg.box(*data["coverage"])
    if get_geo().area_id != AREA_ID:
        from .delhi import source

        cover = cover.intersection(source().region)
    return District(
        Area.model_validate(data["area"]),
        buildings,
        network,
        tuple(Place.model_validate(p) for p in data["seats"]),
        verts,
        projected,
        nx.freeze(graph),
        ordered,
        tree,
        footprints,
        heights,
        sg.STRtree(footprints),
        sg.STRtree(lines),
        sg.STRtree(public_spaces),
        project(cover),
    )


_build_lock = threading.RLock()


@lru_cache(maxsize=4)
def _load(geo: Geo) -> District:
    try:
        if geo.area_id != AREA_ID:
            from .delhi import area_data

            return from_data(area_data())
        return from_data(load_data())
    except Problem:
        raise
    except Exception:
        raise Problem(
            "DATA_UNAVAILABLE", "The versioned map is unavailable. Retry or open a saved demo.", 503
        ) from None


def district() -> District:
    # Several parallel requests can open the same uncached study on page load.
    with _build_lock:
        return _load(get_geo())


district.cache_clear = _load.cache_clear  # type: ignore[attr-defined]
