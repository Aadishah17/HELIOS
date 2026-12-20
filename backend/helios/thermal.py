"""Outdoor daylight samples shared by the grid, public place list and Twin."""

from __future__ import annotations

import math
from datetime import datetime, timedelta

import numpy as np
import shapely as sg
from numpy.typing import NDArray

from .district import district, validate_point
from .geo import Coord, get_geo, in_area, lnglat, xy
from .models import (
    Cell,
    Discover,
    Grid,
    GridRequest,
    Neighbor,
    Places,
    PointRequest,
    PointResult,
    PointSample,
    Problem,
    Recommendation,
    Scene,
    Simulation,
    SimulationRequest,
    Study,
    Weather,
)
from .results import geo_cache, result_cache
from .routes import compare, fixed_change, recommended
from .shadows import SHADE, STATES, SUN, Array, Sky, checked_sky, shadows
from .solar import angles

type States = NDArray[np.int8]
DAY_MIN = 10
WINDOW_MIN = 30
STEP_MIN = 2
ASSUMPTIONS = [
    "Sun minutes count confirmed direct light only. Incomplete low-angle coverage near sunrise and sunset can reduce totals.",
    "Daily sunlight uses 10-minute samples. The next 30 minutes use 2-minute samples. Transitions are approximate.",
    "Comfort is illustrative. Cloud attenuation is linear. Fog affects visibility and simulated vehicle delays, leaving geometric shadows unchanged.",
]


def outdoors(sky: Sky, points: list[Coord]) -> list[Coord]:
    if not points:
        return []
    coords = np.asarray([xy(p) for p in points])
    inside = sg.contains_xy([sky.coverage], coords[:, 0], coords[:, 1])
    covered, _ = sky.index.query(sg.points(coords), predicate="intersects")
    invalid = set(covered)
    return [p for i, p in enumerate(points) if inside[i] and i not in invalid]


def comfort(weather: Weather, adjusted_minutes: float) -> float:
    """A transparent preference score, not a temperature or a physiological model."""
    warmth = (
        weather.air_c - 22 + 6 * adjusted_minutes / WINDOW_MIN - 2 * math.sqrt(weather.wind_mps)
    )
    penalty = 3 * abs(warmth) + 0.2 * abs(weather.humidity_pct - 50)
    return round(max(0.0, 100 - penalty), 1)


def sample(sky: Sky, points: Array, times: tuple[datetime, ...]) -> States:
    # Keep batches small at sunrise when one ray can intersect many footprints.
    result = np.empty((len(times), len(points)), dtype=np.int8)
    if not len(points):
        result.flags.writeable = False
        return result
    size = max(1, 4000 // len(points))
    for i in range(0, len(times), size):
        directions = np.array([angles(t) for t in times[i : i + size]])
        az, el = np.repeat(directions, len(points), axis=0).T
        result[i : i + size] = sky.evaluate(np.tile(points, (len(directions), 1)), az, el).reshape(
            -1, len(points)
        )
    result.flags.writeable = False
    return result


def day_bins(start: datetime) -> tuple[datetime, ...]:
    return tuple(start + timedelta(minutes=i + DAY_MIN / 2) for i in range(0, 1440, DAY_MIN))


@geo_cache(maxsize=16)
def day_states(version: str, sky: Sky, points: tuple[Coord, ...], midnight: datetime) -> States:
    return sample(sky, np.asarray([xy(p) for p in points]), day_bins(midnight))


def next_changes(
    sky: Sky, points: Array, now: datetime, times: tuple[datetime, ...], daily: States, soon: States
) -> list[datetime | None]:
    current = soon[0]
    out: list[datetime | None] = [None] * len(current)
    remaining = np.ones(len(current), dtype=bool)

    def consider(t: datetime, values: States) -> None:
        change = remaining & (current != values)
        for i in np.flatnonzero(change):
            out[i] = t
        remaining[change] = False

    for i, row in enumerate(soon[1:]):
        consider(now + timedelta(minutes=i * STEP_MIN + STEP_MIN / 2), row)
    for t, row in zip(times, daily, strict=True):
        if t > now + timedelta(minutes=WINDOW_MIN):
            consider(t, row)
    # A late-night inspection should still report tomorrow's first lit sample.
    for t in times:
        if not remaining.any() or t > now:
            break
        tomorrow = t + timedelta(days=1)
        values = sample(sky, points[remaining], (tomorrow,))[0]
        future = current.copy()
        future[remaining] = values
        consider(tomorrow, future)
    return out


def exposures(scene: Scene, locations: list[Coord]) -> tuple[list[Cell], list[PointSample]]:
    sky = checked_sky(scene)
    if not locations:
        return [], []
    coords = np.asarray([xy(p) for p in locations])
    now = scene.departure
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    times = day_bins(start)
    daily = day_states(scene.dataset_version, sky, tuple(locations), start)
    window = (
        now,
        *(now + timedelta(minutes=i + STEP_MIN / 2) for i in range(0, WINDOW_MIN, STEP_MIN)),
    )
    soon = sample(sky, coords, window)
    transitions = next_changes(sky, coords, now, times, daily, soon)
    daily_minutes = (daily == SUN).sum(axis=0) * DAY_MIN
    next_minutes = (soon[1:] == SUN).sum(axis=0) * STEP_MIN
    # Unknown and night count in the denominator, never as verified shade.
    shade = (soon[1:] == SHADE).mean(axis=0) * 100.0
    cells = []
    for i, point in enumerate(locations):
        adjusted = next_minutes[i] * (1 - scene.weather.cloud_pct / 100)
        cells.append(
            Cell(
                point=point,
                state=STATES[soon[0, i]],
                daily_sun_minutes=float(daily_minutes[i]),
                next_sun_minutes=float(next_minutes[i]),
                shade_pct=float(shade[i]),
                comfort=comfort(scene.weather, adjusted),
                cloud_adjusted_minutes=float(adjusted),
                next_transition=transitions[i],
            )
        )
    timeline = [
        PointSample(time=t, state=STATES[row[0]]) for t, row in zip(times, daily, strict=True)
    ]
    return cells, timeline


@result_cache(maxsize=8)
def grid(request: GridRequest) -> Grid:
    sky = checked_sky(request.scene)
    size = request.resolution
    bounds = get_geo().bounds
    west, south, east, north = bounds
    positions = [
        (
            round(west + (x + 0.5) * (east - west) / size, 7),
            round(south + (y + 0.5) * (north - south) / size, 7),
        )
        for y in range(size)
        for x in range(size)
    ]
    cells, _ = exposures(request.scene, outdoors(sky, positions))
    return Grid(cells=cells, bounds=bounds, resolution=size)


@result_cache(maxsize=32)
def inspect_point(request: PointRequest) -> PointResult:
    validate_point(request.point)
    sky = checked_sky(request.scene)
    if not outdoors(sky, [request.point]):
        raise Problem("INDOOR_POINT", "Select an outdoor ground point just outside the building.")
    x, y = xy(request.point)
    offsets = [(0, 20), (20, 0), (0, -20), (-20, 0), (20, 20), (20, -20), (-20, -20), (-20, 20)]
    candidates = [lnglat(x + dx, y + dy) for dx, dy in offsets]
    other = outdoors(sky, [q for q in candidates if in_area(q)])[:1]
    cells, timeline = exposures(request.scene, [request.point, *other])
    nearby = (
        Neighbor(point=other[0], daily_sun_minutes=cells[1].daily_sun_minutes) if other else None
    )
    return PointResult(**cells[0].model_dump(), timeline=timeline, nearby=nearby)


@result_cache(maxsize=16)
def discover(request: Discover) -> Places:
    sky = checked_sky(request.scene)
    seats = district().seats
    points = outdoors(sky, [p.point for p in seats])
    matches = {c.point: c for c in exposures(request.scene, points)[0]}
    places = [
        Recommendation(
            **p.model_dump(),
            state=matches[p.point].state,
            daily_sun_minutes=matches[p.point].daily_sun_minutes,
            next_sun_minutes=matches[p.point].next_sun_minutes,
        )
        for p in seats
        if p.point in matches
    ]
    places.sort(
        key=lambda p: (
            -(p.next_sun_minutes if request.sort == "next" else p.daily_sun_minutes),
            -p.daily_sun_minutes,
            -p.next_sun_minutes,
            p.name,
            p.id,
        )
    )
    return Places(places=places)


def as_scene(scene: Scene) -> Scene:
    # Route parameters must not fragment the thermal cache.
    return Scene.model_validate(scene.model_dump(include=set(Scene.model_fields)))


@result_cache(maxsize=8)
def simulate(request: SimulationRequest) -> Simulation:
    scene = as_scene(request.walk)
    point = inspect_point(PointRequest(scene=scene, point=request.point))
    return Simulation(
        comparison=compare(request.walk), point=point, shaded_area_m2=shadows(scene).shaded_area_m2
    )


@result_cache(maxsize=8)
def study(request: SimulationRequest) -> Study:
    after = simulate(request)
    before = simulate(
        request.model_copy(update={"walk": request.walk.model_copy(update={"edits": ()})})
    )
    fixed = recommended(before.comparison)
    return Study(
        before=before,
        after=after,
        fixed_before=fixed,
        fixed_after=fixed_change(request.walk, fixed) if request.walk.edits else fixed,
    )
