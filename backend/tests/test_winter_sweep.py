"""Seeded combinations exercise the model at and between configured limits."""

from random import Random

from helios.district import district
from helios.models import Weather, WinterInputs
from helios.winterverse import run, sunlight


def test_paired_hourly_capacity_and_stock_sweep():
    walk = district().area.demo
    exposure = sunlight(walk.dataset_version, (), walk.departure)
    rng = Random(20261217)

    def value(low: float, high: float) -> float:
        return rng.choice((low, high, rng.uniform(low, high)))

    for case in range(1200):
        capacity = int(value(1, 100_000))
        settings = WinterInputs(
            baseline_c=value(-20, 60),
            setpoint_c=value(10, 28),
            duration_hours=int(value(1, 24)),
            base_power_kw=value(0, 100_000),
            grid_limit_kw=value(0, 200_000),
            heat_loss_kw_per_k=value(0, 5000),
            cop=value(1, 6),
            shelter_capacity=capacity,
            initial_occupancy=int(value(0, capacity)),
            normal_requests_per_hour=value(0, 10_000),
            clear_trip_minutes=value(1, 60),
            trips_per_hour=int(value(0, 100_000)),
        )
        weather = Weather(
            air_c=value(-20, 60),
            wind_mps=value(0, 40),
            cloud_pct=value(0, 100),
            humidity_pct=value(0, 100),
            fog_pct=value(0, 100),
        )
        observed = run(settings, weather, exposure)
        clear = run(settings, weather.model_copy(update={"fog_pct": 0}), exposure)
        assert observed.totals.heat_demand_kwh == clear.totals.heat_demand_kwh
        assert observed.totals.electricity_kwh == clear.totals.electricity_kwh
        assert observed.totals.requests == clear.totals.requests
        assert len(observed.hours) == len(clear.hours) == 24
        people = float(settings.initial_occupancy)
        for h, reference in zip(observed.hours, clear.hours, strict=True):
            people += h.requests - h.departures
            assert abs(people - h.occupancy - h.waiting - h.in_transit) < 1e-7, case
            assert 0 <= h.occupancy <= capacity and min(h.waiting, h.in_transit) >= 0, case
            assert 0 <= h.electricity_kwh <= settings.grid_limit_kw + 1e-8, case
            assert 0 <= h.delay_minutes <= settings.clear_trip_minutes, case
            assert h.in_transit + 1e-8 >= reference.in_transit, case
            assert abs(h.delivered_heat_kwh + h.unmet_heat_kwh - h.heat_demand_kwh) < 1e-8
            needed = h.base_electricity_kwh + h.delivered_heat_kwh / settings.cop
            assert abs(needed - h.electricity_kwh) < 1e-8, case
