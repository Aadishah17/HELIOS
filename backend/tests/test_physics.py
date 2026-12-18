from datetime import datetime, timedelta

import pytest
import shapely as sg
from helios.models import LOCAL
from helios.shadows import project_prism, shadow_vector, union_shadow
from helios.solar import day_profile, position


def test_parallel_ray_windows_leave_shared_footprints_unprepared():
    from concurrent.futures import ThreadPoolExecutor

    import numpy as np
    from helios.district import district
    from helios.shadows import SHADE, SUN, skyline

    area = district().area
    skies = [skyline(area.dataset_version, edits) for edits in ((), (area.parcel,))]
    axis = np.linspace(-400, 400, 36)
    points = np.stack(np.meshgrid(axis, axis), axis=-1).reshape(-1, 2)

    def classify(index):
        return skies[index % 2].evaluate(points, 123.09, 9.21)

    def check_shared_state():
        for sky in skies:
            assert not sg.is_prepared(sky.coverage)
            assert not sg.is_prepared(sky.footprints).any()

    # Check before dispatch too, so regressions fail before native threads race.
    check_shared_state()
    expected = [classify(i) for i in range(2)]
    check_shared_state()
    assert all(SHADE in sample and SUN in sample for sample in expected)
    with ThreadPoolExecutor(max_workers=6) as pool:
        for i, result in enumerate(pool.map(classify, range(48))):
            np.testing.assert_array_equal(result, expected[i % 2])
    check_shared_state()


@pytest.mark.parametrize("alt,expected", [(45, 10), (30, 17.320508), (90, 0)])
def test_shadow_length(alt: float, expected: float) -> None:
    assert shadow_vector(10, 90, alt) == pytest.approx((-expected, 0), abs=1e-5)
    assert shadow_vector(10, 180, alt) == pytest.approx((0, expected), abs=1e-5)


def test_swept_prism_handles_holes_and_concavities() -> None:
    ring = sg.box(0, 0, 12, 12).difference(sg.box(2, 2, 10, 10))
    shadow = project_prism(ring, 0, 3)
    assert shadow.area == pytest.approx(12 * 15 - 8 * 5)
    assert not shadow.contains(sg.Point(6, 6))
    assert shadow.contains(sg.Point(6, 4))
    concave = sg.Polygon([(0, 0), (3, 0), (3, 3), (1, 3), (1, 6), (0, 6)])
    assert not project_prism(concave, 0, 1).covers(sg.Point(2, 5))


def test_overlap_and_height_change() -> None:
    p = sg.box(0, 0, 10, 10)
    one = union_shadow([p], [10], 180, 45)
    assert one.area == pytest.approx(200)
    assert union_shadow([p, p], [10, 10], 180, 45).area == pytest.approx(200)
    assert union_shadow([p], [20], 180, 45).area == pytest.approx(300)
    assert union_shadow([p], [20], 180, -5).is_empty


def test_sun_day_night_and_profile() -> None:
    t = datetime(2026, 12, 17, 9, 0, tzinfo=LOCAL)
    winter = position(t)
    assert winter == position(t.astimezone(tz=__import__("datetime").UTC))
    assert 6 <= winter.sunrise.hour <= 7 and 17 <= winter.sunset.hour <= 18
    assert winter.sunrise < winter.solar_noon < winter.sunset
    assert winter.daylight_seconds == (winter.sunset - winter.sunrise).total_seconds()
    assert winter.daylight and winter.shadow_bearing_deg == pytest.approx(
        (winter.azimuth_deg + 180) % 360
    )
    assert winter.vector[0] > 0 and winter.vector[1] < 0 and winter.vector[2] > 0
    assert not position(winter.sunrise - timedelta(minutes=2)).daylight
    night = position(winter.sunset + timedelta(minutes=2))
    assert (
        not night.daylight and night.length_multiplier is None and night.shadow_bearing_deg is None
    )
    assert position(winter.solar_noon).elevation_deg > winter.elevation_deg
    assert position(t.replace(month=6)).daylight_seconds > winter.daylight_seconds
    assert len(day_profile(t.date()).samples) == 144


def test_known_synthetic_street_projection_and_ordered_ground_rays():
    import json
    from pathlib import Path

    import numpy as np
    from helios.shadows import STATES, Sky

    street = json.loads(
        (Path(__file__).parents[2] / "contracts/street-reference.json").read_bytes()
    )
    footprints = tuple(sg.box(*b["bounds"]) for b in street["buildingBoxes"])
    heights = tuple(b["heightM"] for b in street["buildingBoxes"])
    model = Sky(footprints, heights, sg.box(*street["bounds"]))
    path = np.array(street["path"], dtype=float)
    for case in street["cases"]:
        az, alt = case["azimuthDeg"], case["elevationDeg"]
        states = [STATES[s] for s in model.evaluate(path, az, alt)]
        assert states == case["states"]
        projected = union_shadow(footprints, heights, az, alt)
        assert sg.contains_xy(projected, path[:, 0], path[:, 1]).tolist() == [
            s == "shade" for s in states
        ]
