"""Exact swept prisms for drawing, independent indexed rays for exposure.

All geometric operations are on the level east/north metre plane. The renderer
never supplies a visibility measurement to this service.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache

import numpy as np
import shapely as sg
from numpy.typing import NDArray
from shapely import affinity

from .district import District, district, validate_point
from .geo import RADIUS_M, get_geo, xy
from .models import Collection, Edit, Feature, Polygon, Problem, Scene, Shadows, State
from .results import geo_cache, result_cache
from .solar import position

type Array = NDArray[np.float64]
type Edits = tuple[Edit, ...]


@lru_cache(maxsize=8)
def _core(radius: float) -> sg.Polygon:
    return sg.box(-radius, -radius, radius, radius)


def _survey_core(coverage: sg.Geometry) -> sg.Geometry:
    core = _core(get_geo().radius_m)
    return core if coverage.covers(core) else sg.intersection(core, coverage, grid_size=0.001)


CORE = _core(RADIUS_M)
# No building in the 2.5 km square can reach a sample beyond this diagonal.
MAX_RAY_M = 3600.0
SUN, SHADE, UNKNOWN, NIGHT = range(4)
STATES: tuple[State, ...] = ("sun", "shade", "unknown", "night")


def shadow_vector(height: float, azimuth: float, elevation: float) -> tuple[float, float]:
    if elevation <= 0:
        raise ValueError("No geometric shadow below the horizon")
    length = min(MAX_RAY_M, height / math.tan(math.radians(elevation)))
    az = math.radians(azimuth)
    return -length * math.sin(az), -length * math.cos(az)


def project_prism(footprint: sg.Polygon, dx: float, dy: float) -> sg.Geometry:
    """Closed solid projection, including the inaccessible ground footprint."""
    if abs(dx) + abs(dy) < 1e-9:
        return footprint
    roof = affinity.translate(footprint, xoff=dx, yoff=dy)
    if footprint.area >= footprint.convex_hull.area - 1e-9:
        return sg.convex_hull(sg.GeometryCollection([footprint, roof]))
    return sg.union_all([footprint, roof, *walls(footprint, dx, dy)])


def walls(poly: sg.Polygon, dx: float, dy: float) -> list[sg.Polygon]:
    # Every vertical face sweeps a parallelogram, including courtyard walls.
    faces = []
    for ring in (poly.exterior, *poly.interiors):
        vertices = np.asarray(ring.coords)
        a, b = vertices[:-1], vertices[1:]
        offsets = np.array([dx, dy])
        cross = (b[:, 0] - a[:, 0]) * dy - (b[:, 1] - a[:, 1]) * dx
        quads = np.stack((a, b, b + offsets, a + offsets), axis=1)
        faces.extend(sg.polygons(quads[np.abs(cross) > 1e-10]))
    return faces


def union_shadow(
    buildings: Sequence[sg.Polygon], heights: Sequence[float], azimuth: float, elevation: float
) -> sg.Geometry:
    if elevation <= 0:
        return sg.GeometryCollection()
    parts = [
        project_prism(p, *shadow_vector(h, azimuth, elevation))
        for p, h in zip(buildings, heights, strict=True)
    ]
    return sg.union_all(parts, grid_size=0.001)


def rectangle(edit: Edit) -> sg.Polygon:
    x, y = xy(edit.center)
    half_w, half_l = edit.width_m / 2, edit.length_m / 2
    box = sg.box(x - half_w, y - half_l, x + half_w, y + half_l)
    return affinity.rotate(box, -edit.rotation_deg, origin=(x, y))


def validate_edits(city: District, edits: Edits) -> tuple[sg.Polygon, ...]:
    core = _core(get_geo().radius_m)
    polygons: list[sg.Polygon] = []
    for edit in edits:
        validate_point(edit.center)
        b = rectangle(edit)
        if not core.covers(b) or not city.coverage.covers(b):
            raise Problem("INVALID_PARCEL", "Move the entire building inside the mapped area.")
        if len(city.public_spaces.query(b, predicate="intersects")):
            raise Problem("PUBLIC_SPACE_CONFLICT", "Keep public parks and benches clear.")
        if len(city.roads.query(b, predicate="dwithin", distance=1.5)):
            raise Problem(
                "PATH_CONFLICT",
                "Keep the footprint at least 1.5 m from all mapped streets and paths.",
            )
        if len(city.structures.query(b, predicate="intersects")) or any(
            b.intersects(p) for p in polygons
        ):
            raise Problem(
                "BUILDING_CONFLICT", "Choose an open parcel away from existing buildings."
            )
        polygons.append(b)
    return tuple(polygons)


@dataclass(frozen=True)
class Group:
    tree: sg.STRtree
    heights: Array
    tallest: float


class Sky:
    """An immutable skyline with height-banded spatial indexes for batches of rays."""

    def __init__(
        self,
        footprints: tuple[sg.Polygon, ...],
        heights: tuple[float, ...],
        coverage: sg.Geometry,
        *,
        boundary_height: float | None = None,
    ):
        self.footprints = footprints
        self.heights = heights
        self.tallest = max(heights, default=0)
        # A local virtual tower cannot change the height prior outside the survey.
        self.boundary_height = self.tallest if boundary_height is None else boundary_height
        self.coverage = coverage
        self._convex = coverage.equals(coverage.convex_hull)
        self.index = sg.STRtree(footprints)
        self.groups = []
        for lower, upper in [(0, 12.8), (12.8, 25.6), (25.6, 55), (55, 110), (110, 300)]:
            selected = [i for i, h in enumerate(heights) if lower < h <= upper]
            if not selected:
                continue
            tree = sg.STRtree([footprints[i] for i in selected])
            chosen = np.array([heights[i] for i in selected], dtype=float)
            chosen.flags.writeable = False
            # Cached footprints are shared across request workers. Never attach
            # mutable prepared GEOS indexes to those shared geometry instances.
            self.groups.append(Group(tree, chosen, float(chosen.max())))

    def evaluate(
        self,
        points: Array,
        azimuth: float | Array,
        elevation: float | Array,
        *,
        height_m: float = 0.0,
    ) -> NDArray[np.int8]:
        """Trace a sample toward the sun only as far as each prism could shade it."""
        count = len(points)
        out = np.full(count, NIGHT, dtype=np.int8)
        alt = np.broadcast_to(np.asarray(elevation, dtype=float), (count,))
        live = np.flatnonzero(alt > 0)
        if live.size == 0:
            return out
        az = np.radians(np.broadcast_to(np.asarray(azimuth, dtype=float), (count,))[live])
        direction = np.column_stack((np.sin(az), np.cos(az)))
        multiplier = 1 / np.tan(np.radians(alt[live]))
        src = points[live]
        terminal = (
            src
            + direction
            * np.minimum(max(0.0, self.boundary_height - height_m) * multiplier, MAX_RAY_M)[:, None]
        )
        # Empty mapping cannot establish open sky. A virtual tower can still
        # shade a sample, but cannot fill gaps in the original survey.
        out[live] = UNKNOWN
        if self.boundary_height > 0:
            clear = sg.contains_xy([self.coverage], terminal[:, 0], terminal[:, 1])
            clear &= sg.contains_xy([self.coverage], src[:, 0], src[:, 1])
            if not self._convex and clear.any():
                # At the NCT boundary a ray can leave Delhi and re-enter it,
                # even when both ends of the ray are on surveyed ground.
                rays = sg.linestrings(np.stack((src[clear], terminal[clear]), axis=1))
                clear[clear] = sg.covered_by(rays, self.coverage)
            out[live[clear]] = SUN
        for group in self.groups:
            if group.tallest <= height_m:
                continue
            todo = np.flatnonzero(out[live] != SHADE)
            if not todo.size:
                break
            start = src[todo]
            end = (
                start
                + direction[todo]
                * np.minimum((group.tallest - height_m) * multiplier[todo], MAX_RAY_M)[:, None]
            )
            rays = sg.linestrings(np.stack((start, end), axis=1))
            which, candidates = group.tree.query(rays, predicate="intersects")
            if height_m:
                above = group.heights[candidates] > height_m
                which, candidates = which[above], candidates[above]
            if not len(which):
                continue
            i = todo[which]
            length = np.minimum((group.heights[candidates] - height_m) * multiplier[i], MAX_RAY_M)
            hits = sg.linestrings(
                np.stack((src[i], src[i] + direction[i] * length[:, None]), axis=1)
            )
            # Keep the request-local line as the left predicate operand.
            blocked = sg.intersects(hits, group.tree.geometries[candidates])
            out[live[i[blocked]]] = SHADE
        return out

    def ground(self, when: datetime) -> tuple[sg.Geometry, float]:
        sun = position(when)
        if not sun.daylight or not self.footprints:
            return sg.GeometryCollection(), 0.0
        # A projected caster can touch the core only if the volume swept by
        # the core back toward the sun reaches the original footprint.
        dx, dy = shadow_vector(self.tallest, sun.azimuth_deg, sun.elevation_deg)
        core = _core(get_geo().radius_m)
        search = project_prism(core, -dx, -dy)
        ids = self.index.query(search, predicate="intersects")
        parts = [self.footprints[i] for i in ids]
        all_shade = union_shadow(
            parts, [self.heights[i] for i in ids], sun.azimuth_deg, sun.elevation_deg
        )
        solid = sg.union_all(parts, grid_size=0.001)
        surveyed = _survey_core(self.coverage)
        ground = sg.difference(
            sg.intersection(all_shade, surveyed, grid_size=0.001), solid, grid_size=0.001
        )
        return ground, float(ground.area)


@geo_cache(maxsize=8)
def skyline(version: str, edits: Edits) -> Sky:
    city = district()
    if city.area.dataset_version != version:
        raise Problem("DATASET_MISMATCH", "Reload the current area.", 409)
    additions = validate_edits(city, edits)
    mapped = city.structures.query(_survey_core(city.coverage), predicate="intersects")
    return Sky(
        city.footprints + additions,
        city.heights + tuple(b.height_m for b in edits),
        city.coverage,
        # Buffer-only buildings may cast known shadows, but do not establish
        # that the actual study window has been mapped.
        boundary_height=max(city.heights) if len(mapped) else 0.0,
    )


def checked_sky(scene: Scene) -> Sky:
    district().check(scene)
    return skyline(scene.dataset_version, scene.edits)


def polygons(geom: sg.Geometry) -> list[sg.Polygon]:
    if geom.is_empty:
        return []
    if geom.geom_type == "Polygon":
        return [geom]
    return [part for g in getattr(geom, "geoms", ()) for part in polygons(g)]


@result_cache(maxsize=12)
def shadow_result(version: str, edits: Edits, instant: datetime) -> Shadows:
    sky = skyline(version, edits)
    shade, area = sky.ground(instant)
    features = []
    unproject = get_geo().unproject
    # Display precision only. Preserve the unsimplified analytic area and all rays.
    for p in polygons(sg.simplify(shade, 0.05, preserve_topology=True)):
        if p.area < 0.02:
            continue
        ll = sg.transform(p, unproject.transform, interleaved=False)
        coords = [np.asarray(r.coords).round(8).tolist() for r in (ll.exterior, *ll.interiors)]
        features.append(
            Feature[Polygon, dict[str, str]](geometry=Polygon(coordinates=coords), properties={})
        )
    return Shadows(
        solar=position(instant),
        shaded_area_m2=area,
        polygons=Collection[Polygon, dict[str, str]](features=features),
    )


def shadows(scene: Scene) -> Shadows:
    district().check(scene)
    return shadow_result(scene.dataset_version, scene.edits, scene.departure)
