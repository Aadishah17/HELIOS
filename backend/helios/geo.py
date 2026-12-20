"""Request-local metric projections and bounds for the Delhi study."""

from __future__ import annotations

import math
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import lru_cache

from pyproj import CRS, Transformer

type Coord = tuple[float, float]
type Bounds = tuple[float, float, float, float]

CENTER: Coord = (77.21945, 28.63280)
RADIUS_M = 660.0
AREA_ID = "connaught-place"
ZONE = "Asia/Kolkata"


@dataclass(frozen=True, slots=True)
class Geo:
    """The area, centre and size identify a projection independently of its lifetime."""

    area_id: str
    center: Coord
    radius_m: float
    bounds: Bounds
    project: Transformer = field(compare=False, repr=False)
    unproject: Transformer = field(compare=False, repr=False)


def _lnglat(transformer: Transformer, x: float, y: float) -> Coord:
    lon, lat = transformer.transform(x, y)
    return round(float(lon), 7), round(float(lat), 7)


def _crs(center: Coord) -> CRS:
    # Azimuthal equidistant is locally aligned with true north. An uncorrected
    # UTM grid bearing could shift the edge of a long shadow by several metres.
    return CRS.from_proj4(
        f"+proj=aeqd +lat_0={center[1]} +lon_0={center[0]} +datum=WGS84 +units=m +no_defs"
    )


@lru_cache(maxsize=32)
def make_geo(area_id: str, center: Coord, radius_m: float = RADIUS_M) -> Geo:
    lon, lat = center
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise ValueError("Invalid study centre")
    if not math.isfinite(radius_m) or radius_m <= 0:
        raise ValueError("Invalid study radius")
    crs = _crs(center)
    forward = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    inverse = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    bounds: Bounds = (
        *_lnglat(inverse, -radius_m, -radius_m),
        *_lnglat(inverse, radius_m, radius_m),
    )
    return Geo(area_id, center, radius_m, bounds, forward, inverse)


# The offline import and validation tools still use these Connaught Place constants.
_DEFAULT = make_geo(AREA_ID, CENTER)
CRS_LOCAL = _crs(CENTER)
PROJECT = _DEFAULT.project
UNPROJECT = _DEFAULT.unproject
BOUNDS = _DEFAULT.bounds
_current: ContextVar[Geo] = ContextVar("study_geography", default=_DEFAULT)


def get_geo() -> Geo:
    return _current.get()


@contextmanager
def using_geo(context: Geo) -> Iterator[Geo]:
    token = _current.set(context)
    try:
        yield context
    finally:
        _current.reset(token)


def xy(point: Coord) -> Coord:
    """Return east and north offsets in metres."""
    x, y = get_geo().project.transform(*point)
    return float(x), float(y)


def lnglat(x: float, y: float) -> Coord:
    """Round WGS84 interchange coordinates to approximately one centimetre."""
    return _lnglat(get_geo().unproject, x, y)


def in_area(point: Coord) -> bool:
    """Whether a position is inside the public rectangle, including its edge."""
    west, south, east, north = get_geo().bounds
    return west <= point[0] <= east and south <= point[1] <= north
