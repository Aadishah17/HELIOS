"""Independent pinhole rendering, physical measurement and invalid photograph tests."""

import json
from datetime import datetime
from math import atan2, degrees, radians, tan
from pathlib import Path

import pytest
from helios.lens import circular, estimate
from helios.models import LensInput, Problem
from helios.solar import angles
from pydantic import ValidationError

EXAMPLE = Path(__file__).resolve().parents[2] / "contracts/lens-reference.json"


def sample():
    return json.loads(EXAMPLE.read_text())


def measured():
    data = sample()
    del data["calibration"]
    return dict(data, lengthM=1.2 / tan(radians(25.717825)))


def test_known_perspective_with_holdout():
    result = estimate(LensInput.model_validate(sample()))
    assert result.check_error_m < 0.0001
    assert result.reprojection_error_px < 0.01
    assert result.bearing_deg == pytest.approx(319.837051, abs=0.002)
    assert result.altitude_deg == pytest.approx(25.717825, abs=0.002)
    assert result.in_area
    expected = datetime.fromisoformat("2026-12-17T09:40:00+05:30")
    (candidate,) = result.candidates
    assert candidate.start < expected < candidate.end
    assert abs((candidate.time - expected).total_seconds()) <= 2
    assert candidate.bearing_residual_deg < 0.01
    assert candidate.altitude_residual_deg < 0.01


def test_two_times_when_no_bearing_and_angular_window_bounds():
    data = measured()
    result = estimate(LensInput.model_validate(data))
    assert result.bearing_deg is result.reprojection_error_px is result.check_error_m is None
    assert len(result.candidates) == 2
    assert result.candidates[0].time.hour == 9 < result.candidates[1].time.hour
    assert all(c.bearing_residual_deg is None for c in result.candidates)
    assert degrees(atan2(1.2, data["lengthM"])) == result.altitude_deg
    assert circular(359.9, 0.1) == pytest.approx(0.2)
    assert circular(10, 190) == 180
    assert estimate(LensInput.model_validate(dict(data, bearingDeg=180))).candidates == []


def test_range_includes_every_day():
    data = measured()
    result = estimate(LensInput.model_validate(dict(data, endDate="2026-12-23", uncertaintyM=0)))
    assert len(result.candidates) == 14
    assert {c.start.day for c in result.candidates} == set(range(17, 24))
    data["location"] = [72.867, 19.034]
    assert not estimate(LensInput.model_validate(data)).in_area


def test_north_and_top_are_optional_and_off_plane():
    data = sample()
    for key in ["northDeg", "top", "check"]:
        del data["calibration"][key]
    result = estimate(LensInput.model_validate(data))
    assert len(result.candidates) == 2
    assert result.bearing_deg is None and result.check_error_m is None
    assert "independent" in result.explanation


def test_close_to_zenith_narrow_direction_tolerance():
    when = datetime.fromisoformat("2026-03-18T12:31:21+05:30")
    location = (77.22, 7.1)
    az, alt = angles(when, location)
    data = dict(
        measured(),
        location=location,
        date=when.date(),
        lengthM=1.2 / tan(radians(alt)),
        bearingDeg=(az + 180) % 360,
        bearingToleranceDeg=0.1,
        uncertaintyM=0,
    )
    assert any(
        c.start <= when <= c.end for c in estimate(LensInput.model_validate(data)).candidates
    )


@pytest.mark.parametrize(
    "case",
    [
        "duplicate",
        "line",
        "check",
        "check_reused",
        "tiny",
        "tip",
        "width",
        "disagree",
        "horizon",
        "top",
    ],
)
def test_bad_calibration(case):
    data = sample()
    cal = data["calibration"]
    if case == "duplicate":
        cal["controls"][1] = cal["controls"][2]
    if case == "line":
        for i, pt in enumerate(cal["controls"]):
            pt["pixel"] = [100 + 20 * i, 100 + i * 1.001]
    if case == "check":
        cal["check"]["ground"] = [-1.5, -1.6]
    if case == "check_reused":
        cal["check"] = cal["controls"][0]
    if case == "tiny":
        cal["tip"] = cal["base"]
    if case == "tip":
        cal["tip"] = [20000, 18000]
    if case == "width":
        cal["controls"][1]["ground"] = [-2.6499, 1.9]
    if case == "disagree":
        cal["controls"].append({"pixel": [642, 333], "ground": [-1, 1]})
    if case == "horizon":
        cal["controls"].reverse()
        cal["controls"][0]["pixel"], cal["controls"][1]["pixel"] = (
            cal["controls"][1]["pixel"],
            cal["controls"][0]["pixel"],
        )
    if case == "top":
        cal["top"] = cal["base"]
    with pytest.raises(Problem):
        estimate(LensInput.model_validate(data))


@pytest.mark.parametrize(
    "change",
    [
        {"date": "1998-12-18"},
        {"endDate": "2026-12-24"},
        {"endDate": "2026-12-15"},
        {"lengthM": 0},
        {"heightM": 0},
        {"location": [0, 0]},
        {"upload": "abc"},
        {"heightM": True},
        {"zone": "UTC"},
        {"date": 1800000000},
        {"date": "2026-12-17T00:00:00Z"},
        {"calibration": sample()["calibration"]},
    ],
)
def test_lens_rejects_malformed(change):
    with pytest.raises(ValidationError):
        LensInput.model_validate(dict(measured(), **change))


def test_almost_overhead_shadow_against_nrel_spa():
    # NREL SPA, 2026-06-21T12:01:40+05:30, near the Tropic of Cancer.
    request = LensInput.model_validate(
        dict(
            location=[82.5, 23.436],
            date="2026-06-21",
            zone="Asia/Kolkata",
            heightM=100,
            lengthM=0.04051,
            uncertaintyM=0.001,
            bearingDeg=265.1753,
            bearingToleranceDeg=2,
        )
    )
    result = estimate(request)
    assert "almost overhead" in result.explanation
    assert any(
        c.start.strftime("%H:%M:%S") <= "12:01:40" <= c.end.strftime("%H:%M:%S")
        and abs(c.shadow_bearing_deg - 265.1753) < 2
        for c in result.candidates
    )
