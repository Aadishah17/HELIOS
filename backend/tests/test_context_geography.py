"""Independent study windows, including incomplete OSM coverage."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, replace
from datetime import datetime
from threading import Barrier
from types import SimpleNamespace

import networkx as nx
import numpy as np
import pytest
import shapely as sg
from helios import routes, shadows, thermal, winterverse
from helios.district import district
from helios.geo import (
    AREA_ID,
    BOUNDS,
    CENTER,
    PROJECT,
    UNPROJECT,
    get_geo,
    in_area,
    lnglat,
    make_geo,
    using_geo,
    xy,
)
from helios.models import (
    LOCAL,
    Discover,
    GridRequest,
    PointRequest,
    Problem,
    WinterInputs,
    WinterRequest,
    WinterWalk,
)
from helios.results import observe
from helios.solar import angles, day_profile, day_times, position

AM = datetime(2026, 12, 17, 8, 0, tzinfo=LOCAL)
WEST = make_geo("test-west", (77.10, 28.65))
EAST = make_geo("test-east", (77.31, 28.68), 90)


def test_default_geometry_and_restoration_after_error():
    initial = get_geo()
    assert initial.area_id == AREA_ID == "connaught-place"
    assert initial.center == CENTER and initial.radius_m == 660
    assert initial.project is PROJECT and initial.unproject is UNPROJECT
    assert initial.bounds == BOUNDS == (77.2127006, 28.6268447, 77.2262001, 28.6387549)
    with pytest.raises(FrozenInstanceError):
        initial.radius_m = 5
    with using_geo(EAST):
        assert xy(EAST.center) == (0, 0)
        assert xy(lnglat(42, -30)) == pytest.approx((42, -30), abs=0.01)
        assert in_area(EAST.bounds[:2]) and in_area(EAST.bounds[2:])
        assert not in_area(CENTER) and not in_area(lnglat(100, 0))
        with pytest.raises(RuntimeError), using_geo(WEST):
            assert in_area(WEST.center) and not in_area(EAST.center)
            raise RuntimeError("stop this request")
        assert get_geo() == EAST
    assert get_geo() == initial


@pytest.mark.parametrize(
    "center,radius",
    [((float("nan"), 28), 600), ((77, 95), 600), (CENTER, 0), (CENTER, float("inf"))],
)
def test_invalid_geometry_rejected(center, radius):
    with pytest.raises(ValueError):
        make_geo("invalid", center, radius)


def test_solar_cache_depends_on_center_and_size_even_for_same_area_id():
    base = position(AM)
    contexts = [
        make_geo("cache-test", WEST.center),
        make_geo("cache-test", EAST.center),
        make_geo("cache-test", EAST.center, 80),
    ]
    for context in contexts:
        with using_geo(context):
            values, cold = observe(day_profile, AM.date())
            again, warm = observe(day_profile, AM.date())
            assert not cold.hit and warm.hit and cold.created == warm.created
            assert values == again
            expected = position(AM, context.center)
            assert position(AM) == expected != base
            assert angles(AM) == angles(AM, context.center)
            assert day_times(AM.date()) == day_times(AM.date(), context.center)
            assert values.samples[48].azimuth_deg == expected.azimuth_deg
            assert position(AM, CENTER) == base
    assert position(AM) == base


def test_async_tasks_keep_their_own_geography():
    async def check(context):
        with using_geo(context):
            await asyncio.sleep(0)
            assert get_geo() == context
            return position(AM)

    async def concurrent():
        return await asyncio.gather(check(WEST), check(EAST))

    assert asyncio.run(concurrent()) == [position(AM, WEST.center), position(AM, EAST.center)]


def _city(default, context, footprints):
    """A single footpath and measured rectangles in a synthetic east/north plane."""
    with using_geo(context):
        coords = {1: (-30, -40), 2: (30, -40)}
        vertices = {node: lnglat(*point) for node, point in coords.items()}
        graph = nx.Graph()
        graph.add_edge(1, 2, distance=60, street="Test", kind="footway")
        demo = default.area.demo.model_copy(
            update=dict(
                area_id=context.area_id,
                dataset_version="context-test",
                origin=vertices[1],
                destination=vertices[2],
                departure=AM,
            )
        )
        area = default.area.model_copy(
            update=dict(
                area_id=context.area_id,
                dataset_version=demo.dataset_version,
                center=context.center,
                bounds=context.bounds,
                places=[],
                demo=demo,
                inspection=context.center,
            )
        )
        return replace(
            default,
            area=area,
            network=default.network.model_copy(update={"features": []}),
            buildings=default.buildings.model_copy(update={"features": []}),
            seats=(),
            vertices=vertices,
            projected=coords,
            graph=nx.freeze(graph),
            ids=tuple(vertices),
            vertex_tree=sg.STRtree([sg.Point(p) for p in coords.values()]),
            footprints=footprints,
            heights=(15.0,) * len(footprints),
            structures=sg.STRtree(footprints),
            roads=sg.STRtree([sg.LineString(list(coords.values()))]),
            public_spaces=sg.STRtree([]),
            coverage=sg.box(-1000, -1000, 1000, 1000),
        )


@pytest.fixture
def cities(monkeypatch):
    original = district()
    mapped = _city(original, EAST, (sg.box(20, 20, 30, 30),))
    empty = _city(original, WEST, ())
    windows = {EAST: mapped, WEST: empty}
    for module in (shadows, routes, thermal, winterverse):
        monkeypatch.setattr(module, "district", lambda: windows[get_geo()])
    return windows


def test_parallel_results_separate_the_same_dataset_version(cities):
    barrier = Barrier(2)

    def calculate(context):
        with using_geo(context):
            area = cities[context].area
            scene = thermal.as_scene(area.demo)
            barrier.wait(timeout=5)
            shade = shadows.shadows(scene)
            grid = thermal.grid(GridRequest(scene=scene, resolution=6))
            route = routes.compare(area.demo).routes[0]
            report = winterverse.winterverse(
                WinterRequest(walk=area.demo, point=area.inspection, winter=WinterInputs())
            )
            assert grid.bounds == context.bounds and all(in_area(c.point) for c in grid.cells)
            assert all(in_area(p) for p in route.geometry.coordinates)
            assert shade.solar == position(AM, context.center)
            assert report.park_count == 0 and report.park_changes == []
            assert thermal.discover(Discover(scene=scene)).places == []
            return shade, route, report, grid

    with ThreadPoolExecutor(2) as workers:
        east, west, east_again, west_again = workers.map(calculate, [EAST, WEST] * 2)
    assert east_again == east and west_again == west
    assert east[1].id != west[1].id
    shade, route, report, grid = east
    assert shade.shaded_area_m2 > 0
    with using_geo(EAST):
        assert shade.polygons.features
        for feature in shade.polygons.features:
            for ring in feature.geometry.coordinates:
                assert all(in_area(p) for p in ring)
    assert route.unknown_seconds == 0 and any(c.state == "sun" for c in grid.cells)
    assert report.facade_count == 4 and report.scenario.totals.solar_gain_kwh > 0
    shade, route, report, grid = west
    assert shade.shaded_area_m2 == 0 and not shade.polygons.features
    assert route.unknown_seconds == pytest.approx(route.duration_seconds)
    assert all(c.state == "unknown" and c.daily_sun_minutes == 0 for c in grid.cells)
    assert report.facade_count == 0 and report.scenario.totals.solar_gain_kwh == 0
    assert len(report.scenario.hours) == 24 and "No mapped facade" in report.explanation
    assert get_geo().area_id == AREA_ID


def test_sparse_edits_keep_unmapped_ground_unknown(cities):
    with using_geo(WEST):
        area = cities[WEST].area
        walk = area.demo.model_copy(update={"winter_walk": WinterWalk()})
        comparison = routes.compare(walk)
        assert any("No buildings" in line for line in comparison.winter_walk.coverage_warnings)
        assert comparison.winter_walk.reason_code == "INCOMPLETE"
        assert routes.compare(area.demo).recommended == "fastest"
        scene = thermal.as_scene(walk)
        point = thermal.inspect_point(PointRequest(scene=scene, point=area.inspection))
        assert point.state == "unknown"
        assert {item.state for item in point.timeline} == {"unknown", "night"}
        tower = area.parcel.model_copy(update={"center": WEST.center})
        sky = shadows.skyline(area.dataset_version, (tower,))
        rays = np.array([[-60, 0], [60, 0]], dtype=float)
        assert list(sky.evaluate(rays, 90, 2)) == [shadows.SHADE, shadows.UNKNOWN]
        assert list(sky.evaluate(rays, 90, -1)) == [shadows.NIGHT, shadows.NIGHT]
        assert thermal.sample(sky, np.empty((0, 2)), (AM,)).shape == (1, 0)
        with pytest.raises(Problem) as error:
            routes.options(replace(cities[WEST], ids=()), walk)
        assert error.value.code == "NO_NEARBY_PATH"
    with using_geo(EAST):
        edge = area.parcel.model_copy(update={"center": lnglat(89, 0)})
        with pytest.raises(Problem) as error:
            shadows.validate_edits(cities[EAST], (edge,))
        assert error.value.code == "INVALID_PARCEL"


def test_exact_walk_budget_and_isolated_vertices():
    walk = district().area.demo.model_copy(update={"speed_mps": 1.0})
    graph = nx.Graph()
    for i, extra in enumerate((0, 180, 180.00000001), start=1):
        graph.add_edge(0, i, distance=50)
        graph.add_edge(i, 4, distance=50 + extra)
    city = SimpleNamespace(graph=graph, snap=lambda p: 0 if p == walk.origin else 4)
    paths, limit, exhaustive = routes.options(city, walk)
    assert exhaustive and limit == 180 and paths == [(0, 1, 4), (0, 2, 4)]
    graph.remove_node(4)
    with pytest.raises(Problem) as error:
        routes.options(city, walk)
    assert error.value.code == "NO_ROUTE"


def test_ray_leaving_and_reentering_the_survey_is_unknown(cities):
    # The survey has a notch between x=0 and x=10. Both ray endpoints
    # are mapped, but only the northern ray stays within the survey.
    coverage = sg.box(-80, -80, 80, 80).difference(sg.box(0, -90, 10, 20))
    sky = shadows.Sky((sg.box(-50, -50, -45, -45),), (30,), coverage)
    rays = np.array([[-10, 0], [-10, 40]], dtype=float)
    assert list(sky.evaluate(rays, 90, 45)) == [shadows.UNKNOWN, shadows.SUN]
    assert not sg.is_prepared(sky.coverage)
    with using_geo(EAST):
        inside, outside = lnglat(-10, 0), lnglat(5, 0)
        assert thermal.outdoors(sky, [inside, outside]) == [inside]
        city = replace(cities[EAST], coverage=coverage)
        parcel = city.area.parcel.model_copy(
            update={"center": lnglat(-1, 0), "width_m": 5, "length_m": 5}
        )
        with pytest.raises(Problem) as error:
            shadows.validate_edits(city, (parcel,))
        assert error.value.code == "INVALID_PARCEL"
        ground, area = sky.ground(AM)
        assert area > 0 and coverage.covers(ground)


def test_absolute_walk_limit_uses_unrounded_lengths():
    walk = district().area.demo
    graph = nx.Graph()
    city = SimpleNamespace(graph=graph, snap=lambda p: 0 if p == walk.origin else 1)
    graph.add_edge(0, 1, distance=3500.0)
    assert routes.options(city, walk)[0] == [(0, 1)]
    graph[0][1]["distance"] += 1e-8
    with pytest.raises(Problem) as error:
        routes.options(city, walk)
    assert error.value.code == "NO_ROUTE"
