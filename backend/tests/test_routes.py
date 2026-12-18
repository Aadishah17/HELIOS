from __future__ import annotations

import math
from datetime import timedelta
from itertools import pairwise

import networkx as nx
import pytest
from helios.district import district
from helios.geo import in_area
from helios.models import Detour, Problem
from helios.routes import MAX_CANDIDATES, compare, distance, measure, options, recommended, select
from helios.shadows import checked_sky
from pydantic import ValidationError


@pytest.fixture
def demo():
    return district().area.demo


def test_shortest_path_and_rankings(demo):
    d = district()
    a, b = d.snap(demo.origin), d.snap(demo.destination)
    ref = nx.bellman_ford_path_length(d.graph, a, b, weight="distance")
    routes = compare(demo)
    fast, sun, shade, balanced = routes.routes
    assert math.isclose(fast.distance_m, ref)
    assert routes.candidate_count == 598
    assert "Mapped steps" in routes.explanation and "building footprint" not in routes.explanation
    assert sun.id != fast.id
    assert sun.sun_pct == max(r.sun_pct for r in routes.routes)
    assert shade.shade_seconds / shade.duration_seconds == max(
        r.shade_seconds / r.duration_seconds for r in routes.routes
    )
    assert balanced.duration_seconds + 0.65 * balanced.shade_seconds == pytest.approx(
        min(r.duration_seconds + 0.65 * r.shade_seconds for r in routes.routes)
    )
    paths, cap, exhaustive = options(d, demo)
    assert exhaustive
    assert len(set(paths)) == len(paths)
    for path in paths:
        assert len(set(path)) == len(path) and path[0] == a and path[-1] == b
        assert all(d.graph.has_edge(u, v) for u, v in pairwise(path))
        assert distance(d.graph, path) / demo.speed_mps <= fast.duration_seconds + cap


@pytest.mark.parametrize(
    "unit,value",
    [
        ("minutes", 0),
        ("minutes", 3),
        ("percent", 0),
        ("percent", 25),
        ("percent", 10.143),
        ("minutes", 15),
    ],
)
def test_independent_unrounded_budgets(demo, unit, value):
    w = demo.model_copy(update={"detour": Detour(unit=unit, value=value)})
    result = compare(w)
    fast = result.routes[0].duration_seconds
    limit = value * 60 if unit == "minutes" else fast * value / 100
    assert limit == result.budget_seconds
    assert all(0 <= r.added_seconds <= limit for r in result.routes)
    if limit == 0:
        assert recommended(result).duration_seconds == fast
    if value == 15:
        assert result.candidate_count <= MAX_CANDIDATES


@pytest.mark.parametrize("hour,minute", [(8, 0), (14, 0), (17, 20), (22, 15), (7, 10), (7, 30)])
def test_arrival_time_partition_and_geometry(demo, hour, minute):
    w = demo.model_copy(update={"departure": demo.departure.replace(hour=hour, minute=minute)})
    result = compare(w)
    for r in result.routes:
        assert r.duration_seconds == pytest.approx(
            r.shade_seconds + r.sun_seconds + r.unknown_seconds + r.night_seconds
        )
        assert 0 <= r.sun_pct <= 100
        assert r.sun_pct == pytest.approx(r.sun_seconds * 100 / r.duration_seconds)
        assert all(0 < s.distance_m <= w.spacing_m + 1e-10 for s in r.segments)
        assert r.distance_m == pytest.approx(math.fsum(s.distance_m for s in r.segments))
        assert r.geometry.coordinates == [r.segments[0].from_, *(s.to for s in r.segments)]
        assert all(a.to == b.from_ for a, b in pairwise(r.segments))
        for status in ["sun", "shade", "unknown", "night"]:
            assert getattr(r, status + "_seconds") == pytest.approx(
                sum(s.duration_seconds for s in r.segments if s.state == status)
            )
    if hour == 22:
        assert result.recommended == "fastest" and len(result.routes) == 1
        assert recommended(result).sun_seconds == recommended(result).shade_seconds == 0
    if hour == 17:
        assert any(r.night_seconds > 0 for r in result.routes)
    if hour == 7 and minute == 30:
        assert any(r.unknown_seconds > 0 for r in result.routes)
    if hour == 7 and minute == 10:
        assert (
            not result.daylight
            and 0 < recommended(result).night_seconds < recommended(result).duration_seconds
        )


def test_season_preference_and_same_path(demo):
    d = district()
    w = demo.model_copy(
        update={"departure": demo.departure.replace(month=6, hour=14), "preference": "balanced"}
    )
    paths, _, _ = options(d, w)
    sample = measure(d, checked_sky(w), w, paths)
    assert select(sample, "balanced", True) == min(
        sample, key=lambda m: (m.duration + 0.65 * (m.sun + m.unknown), m.duration, m.path)
    )
    assert recommended(compare(w)).sun_seconds == select(sample, "balanced", True).sun
    assert recommended(compare(w)).id != recommended(compare(demo)).id
    zero = demo.model_copy(update={"detour": Detour(unit="percent", value=0)})
    assert "one walk" in compare(zero).explanation


def test_restrictions_and_disconnected_component(demo):
    d = district()
    group = nx.node_connected_component(d.graph, d.snap(demo.origin))
    isolated = next(
        p
        for key, p in d.vertices.items()
        if key not in group and in_area(p) and d.snap(p) not in group
    )
    for end, code in [
        (isolated, "NO_ROUTE"),
        (demo.origin, "SAME_ENDPOINT"),
        ((0, 0), "OUTSIDE_AREA"),
    ]:
        with pytest.raises(Problem) as raised:
            compare(demo.model_copy(update={"destination": end}))
        assert raised.value.code == code
    with pytest.raises(ValidationError):
        Detour(unit="minutes", value=15.00001)


def test_same_weather_does_not_change_shadow_positions(demo):
    result = compare(demo)
    fog = demo.weather.model_copy(update={"cloud_pct": 100.0, "fog_pct": 100.0})
    assert compare(demo.model_copy(update={"weather": fog})) == result
    later = demo.model_copy(update={"departure": demo.departure + timedelta(hours=1)})
    assert compare(later) != result


def test_larger_budget_preserves_eligible_shorter_candidates(demo):
    previous = set()
    best = 0
    for minutes in (0, 1, 3, 3.2, 3.5, 6, 15):
        w = demo.model_copy(update={"detour": Detour(unit="minutes", value=minutes)})
        paths = set(options(district(), w)[0])
        assert previous <= paths, "Increasing the cap lost a feasible alternative"
        result = compare(w)
        assert recommended(result).sun_pct >= best - 1e-9
        if minutes >= 3.5:
            assert "bounded" in result.explanation.lower()
        previous, best = paths, recommended(result).sun_pct
