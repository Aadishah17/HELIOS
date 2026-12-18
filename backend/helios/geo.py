"""Shared geographic conventions and immutable bounds for the Delhi study."""

from __future__ import annotations

from pyproj import CRS, Transformer

type Coord = tuple[float, float]
type Bounds = tuple[float, float, float, float]

CENTER: Coord = (77.21945, 28.63280)
RADIUS_M = 660.0
AREA_ID = "connaught-place"
ZONE = "Asia/Kolkata"
# Azimuthal equidistant is locally aligned with true north. An uncorrected
# UTM grid bearing could shift the edge of a long shadow by several metres.
CRS_LOCAL = CRS.from_proj4(
    f"+proj=aeqd +lat_0={CENTER[1]} +lon_0={CENTER[0]} +datum=WGS84 +units=m +no_defs"
)
PROJECT = Transformer.from_crs("EPSG:4326", CRS_LOCAL, always_xy=True)
UNPROJECT = Transformer.from_crs(CRS_LOCAL, "EPSG:4326", always_xy=True)


def xy(point: Coord) -> Coord:
    """Return east and north offsets in metres."""
    x, y = PROJECT.transform(*point)
    return float(x), float(y)


def lnglat(x: float, y: float) -> Coord:
    """Round WGS84 interchange coordinates to approximately one centimetre."""
    lon, lat = UNPROJECT.transform(x, y)
    return round(float(lon), 7), round(float(lat), 7)


BOUNDS: Bounds = (*lnglat(-RADIUS_M, -RADIUS_M), *lnglat(RADIUS_M, RADIUS_M))


def in_area(point: Coord) -> bool:
    """Whether a position is inside the public rectangle, including its edge."""
    return BOUNDS[0] <= point[0] <= BOUNDS[2] and BOUNDS[1] <= point[1] <= BOUNDS[3]
