import pytest
from helios.district import district
from helios.geo import in_area
from helios.models import Discover, GridRequest, PointRequest, Problem, Scene, SimulationRequest
from helios.thermal import discover, grid, inspect_point, study
from pydantic import ValidationError


@pytest.fixture
def area():
    return district().area


def scene(area, **updates):
    return Scene.model_validate(area.demo.model_dump(include=set(Scene.model_fields))).model_copy(
        update=updates
    )


def test_point_and_fixed_walk_change(area):
    example = SimulationRequest(
        walk=area.demo.model_copy(update={"edits": (area.parcel,)}), point=area.inspection
    )
    result = study(example)
    assert result.before.point.state == "sun"
    assert result.after.point.state == "shade"
    assert result.after.shaded_area_m2 > result.before.shaded_area_m2
    assert result.before.point.daily_sun_minutes > result.after.point.daily_sun_minutes
    assert result.after.point.next_sun_minutes <= result.before.point.next_sun_minutes
    assert result.fixed_before.id == result.fixed_after.id
    assert result.fixed_before.geometry == result.fixed_after.geometry
    assert result.fixed_before.sun_seconds > result.fixed_after.sun_seconds
    assert result.before.point.nearby and result.before.point.nearby.point != area.inspection
    assert result.before.point.next_transition > area.demo.departure
    assert (
        result.before.point.daily_sun_minutes
        == sum(s.state == "sun" for s in result.before.point.timeline) * 10
    )
    assert len(result.before.point.timeline) == 144


def test_no_changes_means_identical(area):
    result = study(SimulationRequest(walk=area.demo, point=area.inspection))
    assert result.before == result.after
    assert result.fixed_before == result.fixed_after


def test_weather_separation(area):
    plain = scene(area)

    def probe(**weather):
        changed = plain.weather.model_copy(update=weather)
        return inspect_point(
            PointRequest(scene=scene(area, weather=changed), point=area.inspection)
        )

    base = probe()
    assert probe(fog_pct=100) == base
    overcast = probe(cloud_pct=100)
    assert base.cloud_adjusted_minutes == base.next_sun_minutes > 0
    assert overcast.cloud_adjusted_minutes == 0
    assert overcast.next_sun_minutes == base.next_sun_minutes
    for other in [overcast, probe(air_c=25), probe(wind_mps=8), probe(humidity_pct=98)]:
        assert 0 <= other.comfort <= 100 and other.comfort != base.comfort
        assert (other.timeline, other.daily_sun_minutes) == (base.timeline, base.daily_sun_minutes)


def test_grid_outdoor_consistency_and_night(area):
    s = scene(area, departure=area.demo.departure.replace(hour=23))
    result = grid(GridRequest(scene=s, resolution=8))
    assert 0 < len(result.cells) < 64
    assert all(
        in_area(c.point) and c.state == "night" and c.next_sun_minutes == 0 and c.shade_pct == 0
        for c in result.cells
    )
    cell = result.cells[0]
    assert cell.next_transition.date() > s.departure.date()
    p = inspect_point(PointRequest(scene=s, point=cell.point))
    assert p.daily_sun_minutes == cell.daily_sun_minutes
    assert p.next_transition == cell.next_transition


def test_discovery_sort(area):
    for order, attr in (("daily", "daily_sun_minutes"), ("next", "next_sun_minutes")):
        seats = discover(Discover(scene=scene(area), sort=order)).places
        assert len(seats) > 2
        assert [getattr(p, attr) for p in seats] == sorted(
            [getattr(p, attr) for p in seats], reverse=True
        )
        assert all(district().snap(p.point) in district().graph for p in seats)
        p = inspect_point(PointRequest(scene=scene(area), point=seats[0].point))
        assert (p.next_sun_minutes, p.daily_sun_minutes) == (
            seats[0].next_sun_minutes,
            seats[0].daily_sun_minutes,
        )


def test_footprints_edges_and_limits(area):
    with pytest.raises(Problem, match="outdoor"):
        inspect_point(
            PointRequest(scene=scene(area, edits=(area.parcel,)), point=area.parcel.center)
        )
    with pytest.raises(Problem, match="inside"):
        inspect_point(PointRequest(scene=scene(area), point=(0, 0)))
    for size in (5, 33, 15.0, True):
        with pytest.raises(ValidationError):
            GridRequest(scene=scene(area), resolution=size)


def test_protect_public_park_samples_and_seats(area):
    # This parcel fits between mapped paths but would cover five park receivers.
    park = area.parcel.model_copy(
        update={
            "center": (77.2188364, 28.6324752),
            "width_m": 30.0,
            "length_m": 30.0,
            "height_m": 1.0,
        }
    )
    from helios.shadows import validate_edits

    with pytest.raises(Problem, match="parks"):
        validate_edits(district(), (park,))
    for seat in district().seats:
        if seat.kind == "bench":
            on_bench = area.parcel.model_copy(update={"center": seat.point})
            with pytest.raises(Problem):
                validate_edits(district(), (on_bench,))
    assert validate_edits(district(), (area.parcel,))
