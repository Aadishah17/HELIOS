"""Counterfactual sweeps and independent mass/energy reconciliation of simulated runs."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from helios.district import district
from helios.models import Weather, WinterInputs, WinterRequest
from helios.winterverse import WINTER_VERSION, winterverse

BASE = Path(__file__).resolve().parents[1]
TARGET = BASE / "docs/evidence/winter-sensitivity.json"
REFERENCE = Weather(air_c=15, wind_mps=1, humidity_pct=45, cloud_pct=0, fog_pct=0)
COLD = Weather(air_c=2, wind_mps=4, humidity_pct=85, cloud_pct=65, fog_pct=90)


def sensitivity() -> dict[str, object]:
    area = district().area
    inputs = WinterInputs.model_validate_json((BASE / "contracts/winter.json").read_bytes())
    clear = REFERENCE.model_copy(update={"air_c": 2})
    fog = REFERENCE.model_copy(update={"fog_pct": 90})
    scenarios = [
        ("Reference", REFERENCE, 0, inputs),
        ("Temperature only", clear, 0, inputs),
        ("Fog only", fog, 0, inputs),
        ("Cloud only", REFERENCE.model_copy(update={"cloud_pct": 65}), 0, inputs),
        ("Wind only", REFERENCE.model_copy(update={"wind_mps": 4}), 0, inputs),
        ("Humidity only", REFERENCE.model_copy(update={"humidity_pct": 85}), 0, inputs),
        ("50 storeys only", REFERENCE, 160, inputs),
        ("Cold wave", COLD, 0, inputs),
        ("Cold wave plus 52 m", COLD, 52, inputs),
        ("Cold wave plus 160 m", COLD, 160, inputs),
        ("Tighter shelter", COLD, 160, inputs.model_copy(update={"shelter_capacity": 120})),
        ("More grid capacity", COLD, 160, inputs.model_copy(update={"grid_limit_kw": 2000})),
        ("One-hour cold wave", COLD, 160, inputs.model_copy(update={"duration_hours": 1})),
        ("All-day cold wave", COLD, 160, inputs.model_copy(update={"duration_hours": 24})),
    ]
    results = {}
    for label, weather, height, s in scenarios:
        edits = (area.parcel.model_copy(update={"height_m": float(height)}),) if height else ()
        walk = area.demo.model_copy(update={"weather": weather, "edits": edits})
        report = winterverse(WinterRequest(walk=walk, point=area.inspection, winter=s))
        hours = report.scenario.hours
        # Sum from first principles, independent of the server's totals() function.
        totals = report.scenario.totals
        assert math.isclose(
            totals.electricity_kwh, totals.base_electricity_kwh + totals.delivered_heat_kwh / s.cop
        )
        assert math.isclose(
            totals.heat_demand_kwh, totals.delivered_heat_kwh + totals.unmet_heat_kwh
        )
        end = hours[-1]
        entered = s.initial_occupancy + totals.requests
        departed = sum(h.departures for h in hours)
        assert math.isclose(entered, departed + end.occupancy + end.waiting + end.in_transit)
        assert math.isclose(
            totals.vehicle_delay_hours, s.trips_per_hour * sum(h.delay_minutes for h in hours) / 60
        )
        assert all(
            0 <= h.occupancy <= s.shelter_capacity
            and h.waiting >= 0
            and h.electricity_kwh <= s.grid_limit_kw + 1e-8
            for h in hours
        )
        results[label] = {
            "towerM": height,
            "durationHours": s.duration_hours,
            "shelterCapacity": s.shelter_capacity,
            "gridLimitKw": s.grid_limit_kw,
            "weather": weather.model_dump(mode="json"),
            "totals": {k: round(v, 5) for k, v in totals.model_dump().items()},
            "route": report.route_id,
            "pointComfort": report.point_comfort,
            "routeComfort": report.route_comfort,
            "adjustedRouteSunSeconds": round(report.route_adjusted_sun_seconds, 3),
            "meanParkSunMinutes": round(report.park_sun_minutes_after, 3),
            "endOccupancy": round(end.occupancy, 4),
            "endInTransit": round(end.in_transit, 4),
            "endWaiting": round(end.waiting, 4),
        }
    return {
        "simulated": True,
        "dataset": area.dataset_version,
        "departure": walk.departure.isoformat(),
        "model": WINTER_VERSION,
        "assumptions": inputs.model_dump(mode="json"),
        "cases": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    data = sensitivity()
    if parser.parse_args().check:
        if data != json.loads(TARGET.read_bytes()):
            raise ValueError(
                "Simulation sensitivity drift. Inspect the inputs, model and tolerances."
            )
    else:
        TARGET.parent.mkdir(exist_ok=True, parents=True)
        TARGET.write_text(json.dumps(data, indent=2) + "\n", encoding="utf8")
    print("Verified 14 simulated scenarios and reconciled all stocks, energy and travel times.")
