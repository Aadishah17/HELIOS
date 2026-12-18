"""System invariants for the matched Winterverse experiments."""

from pathlib import Path

import pytest
from helios.district import district
from helios.models import Weather, WinterInputs, WinterRequest
from helios.routes import compare, recommended
from helios.winterverse import winterverse
from pydantic import ValidationError

CLEAR = Weather(air_c=15, wind_mps=1, fog_pct=0, cloud_pct=0, humidity_pct=45)
COLD = Weather(air_c=2, wind_mps=4, fog_pct=90, cloud_pct=65, humidity_pct=85)


def case(weather=CLEAR, height=None, **settings):
    area = district().area
    edits = () if height is None else (area.parcel.model_copy(update={"height_m": height}),)
    walk = area.demo.model_copy(update={"edits": edits, "weather": weather})
    return WinterRequest(
        walk=walk, point=area.inspection, winter=WinterInputs.model_validate(settings)
    )


def test_default_reference():
    settings = WinterInputs.model_validate_json(
        (Path(__file__).parents[2] / "contracts/winter.json").read_bytes()
    )
    assert settings == WinterInputs()
    result = winterverse(case())
    assert result.simulated and result.settings == settings
    assert result.baseline == result.weather_only == result.scenario
    assert len(result.scenario.hours) == 24
    assert result.park_sun_minutes_before == result.park_sun_minutes_after
    assert result.park_count >= 2 and result.facade_count > 100
    assert 0 <= result.route_comfort <= 100 and 0 <= result.point_comfort <= 100
    assert result.route_id == recommended(compare(case().walk)).id


@pytest.mark.parametrize(
    "settings",
    [
        {},
        dict(gridLimitKw=0),
        dict(shelterCapacity=5, initialOccupancy=5),
        dict(initialOccupancy=0, normalRequestsPerHour=0, basePowerKw=0, heatLossKwPerK=0),
        dict(clearTripMinutes=60),
        dict(cop=6, durationHours=24, gridLimitKw=200000),
    ],
)
def test_hourly_mass_and_energy_balances(settings):
    result = winterverse(case(COLD, 160, **settings))
    s = result.settings
    for run in (result.baseline, result.weather_only, result.scenario):
        people = s.initial_occupancy
        pipeline = 0.0
        occupied = s.initial_occupancy
        queue = 0.0
        for i, h in enumerate(run.hours):
            assert h.time == case().walk.departure + __import__("datetime").timedelta(hours=i)
            assert 0 <= h.electricity_kwh <= s.grid_limit_kw + 1e-7
            assert h.electricity_kwh == pytest.approx(
                h.base_electricity_kwh + h.heating_electricity_kwh
            )
            assert h.delivered_heat_kwh == pytest.approx(h.heating_electricity_kwh * s.cop)
            assert h.unmet_heat_kwh + h.delivered_heat_kwh == pytest.approx(h.heat_demand_kwh)
            assert h.unmet_heat_kwh >= 0 and h.shortfall_kwh >= 0
            assert h.capacity_hit == (h.shortfall_kwh > 1e-8)
            assert 0 <= h.occupancy <= s.shelter_capacity and h.waiting >= 0 and h.in_transit >= 0
            assert 0 <= h.facade_sun_pct <= 100
            assert h.vehicle_delay_hours == pytest.approx(s.trips_per_hour * h.delay_minutes / 60)
            assert h.in_transit == pytest.approx(pipeline + h.requests - h.arrivals, abs=1e-6)
            assert h.occupancy + h.waiting == pytest.approx(
                occupied + queue + h.arrivals - h.departures
            )
            people += h.requests - h.departures
            assert h.occupancy + h.in_transit + h.waiting == pytest.approx(people)
            occupied, queue, pipeline = h.occupancy, h.waiting, h.in_transit
        for k in (
            "heat_demand_kwh",
            "electricity_kwh",
            "unmet_heat_kwh",
            "shortfall_kwh",
            "requests",
            "vehicle_delay_hours",
        ):
            assert getattr(run.totals, k) == pytest.approx(sum(getattr(h, k) for h in run.hours))
        assert run.totals.peak_kw == max(h.electricity_kwh for h in run.hours)
        assert run.totals.peak_occupancy >= max(h.occupancy for h in run.hours)
        assert run.totals.constrained_hours == sum(h.capacity_hit for h in run.hours)


def test_cold_wave_heating_grid_failure_shelter_and_recovery():
    r = winterverse(case(COLD, 160))
    baseline, stress = r.baseline.totals, r.scenario.totals
    assert stress.heat_demand_kwh > baseline.heat_demand_kwh
    assert stress.electricity_kwh > baseline.electricity_kwh
    assert stress.shortfall_kwh > baseline.shortfall_kwh == 0
    assert stress.constrained_hours > 0
    assert stress.requests > baseline.requests
    assert baseline.peak_occupancy < stress.peak_occupancy < r.settings.shelter_capacity
    assert stress.peak_waiting == 0
    tight = winterverse(case(COLD, 160, shelterCapacity=120)).scenario.totals
    assert tight.peak_occupancy == 120 and tight.peak_waiting > 0
    assert stress.max_delay_minutes > baseline.max_delay_minutes == 0
    spare = winterverse(case(COLD, 160, gridLimitKw=100000))
    assert spare.scenario.totals.unmet_heat_kwh == 0
    assert spare.scenario.totals.requests < stress.requests
    assert r.scenario.hours[0].requests == spare.scenario.hours[0].requests
    assert r.scenario.hours[1].requests > spare.scenario.hours[1].requests
    assert [hour.air_c for hour in r.scenario.hours[:12]] == [2] * 12
    assert r.scenario.hours[12].air_c > 2
    assert r.scenario.hours[-1].air_c == 15 and r.scenario.hours[-1].delay_minutes == 0


def test_fog_only_postpones_arrivals_and_leaves_shadow_geometry_intact():
    fog = winterverse(case(CLEAR.model_copy(update={"fog_pct": 95})))
    base, thick = fog.baseline, fog.scenario
    assert base.totals.requests == thick.totals.requests
    assert base.totals.electricity_kwh == thick.totals.electricity_kwh
    assert thick.hours[0].arrivals < base.hours[0].arrivals
    assert [h.facade_sun_pct for h in base.hours] == [h.facade_sun_pct for h in thick.hours]
    assert fog.route_adjusted_sun_seconds == winterverse(case()).route_adjusted_sun_seconds


def test_tower_occludes_exteriors_and_park_without_changing_weather():
    r = winterverse(case(CLEAR, 160))
    assert r.scenario.totals.solar_gain_kwh < r.weather_only.totals.solar_gain_kwh
    assert r.scenario.totals.heat_demand_kwh > r.weather_only.totals.heat_demand_kwh
    assert r.park_sun_minutes_before > r.park_sun_minutes_after
    assert all(p.sample_count > 1 and p.before_minutes >= p.after_minutes for p in r.park_changes)
    assert r.point_comfort != winterverse(case()).point_comfort
    assert r.route_id == recommended(compare(case(CLEAR, 160).walk)).id
    assert all(
        a.facade_sun_pct <= b.facade_sun_pct + 1e-8
        for a, b in zip(r.scenario.hours, r.weather_only.hours, strict=True)
    )


@pytest.mark.parametrize(
    "wrong",
    [
        dict(durationHours=0),
        dict(durationHours=25),
        dict(gridLimitKw=-1),
        dict(heatLossKwPerK=-1),
        dict(shelterCapacity=30),
        dict(unknown=0),
        dict(normalRequestsPerHour=True),
        dict(cop=0.5),
        dict(tripsPerHour=100001),
        dict(cop="3"),
    ],
)
def test_invalid_controls(wrong):
    with pytest.raises(ValidationError):
        WinterInputs.model_validate(wrong)


def test_canonical_snapshot_and_consumer(client, snapshot):
    request = case(COLD, 160)
    body = request.model_dump(mode="json")
    response = client.post("simulation/winterverse", json=body)
    assert response.status_code == 200
    report = response.json()["data"]
    assert report["simulated"]
    saved = client.post("scenarios", json={**snapshot, **body}).json()["data"]
    row = saved["snapshot"]
    assert row["winterverse"] == report and row["scenario"]["winter"] == report["settings"]
    headers = {"Authorization": "Bearer " + saved["ownerKey"]}
    share = client.post("scenarios/" + row["id"] + "/shares", json={}, headers=headers).json()[
        "data"
    ]
    opened = client.post("shares/resolve", json={"token": share["token"]}).json()["data"]
    assert opened == row
    assert (
        client.post("scenarios", json={**snapshot, **body, "winterverse": report}).status_code
        == 422
    )
    stale = body
    stale["walk"]["datasetVersion"] = "unknown"
    assert client.post("simulation/winterverse", json=stale).status_code == 409


def test_inactive_links_are_explained():
    result = winterverse(case(COLD, normalRequestsPerHour=0, tripsPerHour=0))
    assert result.scenario.totals.vehicle_delay_hours == 0
    assert result.scenario.totals.requests == 0
    assert "no shelter requests" in result.explanation.lower()
    assert "zero vehicle trips" in result.explanation.lower()
    assert "shifts some arrivals" not in result.explanation.lower()
