"""Deterministic, illustrative neighbourhood stress test.

Only geometry is mapped. Loads, weather, driving and shelter behaviour are
scenario assumptions. See docs/WINTERVERSE.md for dimensional derivations.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
import shapely as sg
from shapely.geometry import shape

from .district import district, project
from .geo import get_geo
from .models import (
    ParkExposure,
    PointRequest,
    Weather,
    WinterHour,
    WinterInputs,
    WinterReport,
    WinterRequest,
    WinterRun,
    WinterTotals,
)
from .results import geo_cache, result_cache
from .routes import compare, recommended
from .shadows import SUN, Array, Edits, skyline
from .solar import angles
from .thermal import as_scene, comfort, inspect_point, sample

WINTER_VERSION = "winterverse-1.0.0"
NOTICE = "Simulated scenario. Electricity, heating, occupancy and delay are illustrative, with no live utility, shelter or traffic feeds."
HOURS = 24
RECOVERY_HOURS = 3
# Fixed notional building stock. A virtual building is an occluder only.
GLAZING_M2 = 1200.0
SOLAR_TRANSMITTANCE = 0.50
BEAM_KW_M2 = 0.85
FACADE_HEIGHT_M = 1.5
FRACTION_EXITING = 0.10


@dataclass(frozen=True)
class Receivers:
    points: Array
    normals: Array
    widths: Array
    parks: Array
    park_groups: tuple[tuple[str, int, int], ...]


@geo_cache(maxsize=2)
def receivers(version: str) -> Receivers:
    """One exterior sample per nontrivial wall and a ground lattice inside each public park."""
    city = district()
    base = skyline(version, ())
    radius = get_geo().radius_m
    blocks = []
    for poly, height in zip(city.footprints, city.heights, strict=True):
        if height <= FACADE_HEIGHT_M:
            continue
        ring = poly.exterior
        coords = np.asarray(ring.coords)
        side = np.diff(coords, axis=0)
        lengths = np.linalg.norm(side, axis=1)
        valid = lengths >= 1.0
        if not valid.any():
            continue
        middle = (coords[:-1] + coords[1:])[valid] / 2
        normal = side[valid, ::-1] * np.array([1.0, -1.0]) / lengths[valid, None]
        if not ring.is_ccw:
            normal = -normal
        # Offset outward to avoid self-intersection. A neighbour can mask the wall.
        blocks.append(np.column_stack((middle + 0.15 * normal, normal, lengths[valid])))
    walls = np.vstack(blocks) if blocks else np.empty((0, 5))
    walls = walls[(np.abs(walls[:, :2]) < radius).all(axis=1)]
    walls = walls[sg.contains_xy([base.coverage], walls[:, 0], walls[:, 1])]
    covered, _ = base.index.query(sg.points(walls[:, :2]), predicate="intersects")
    walls = np.delete(walls, np.unique(covered), axis=0)
    axis = np.arange(-radius, radius + 1.0, 12.0)
    grid = np.column_stack((np.repeat(axis, len(axis)), np.tile(axis, len(axis))))
    grid = grid[sg.contains_xy([base.coverage], grid[:, 0], grid[:, 1])]
    park_ids = {p.id: p.name for p in city.seats if p.kind == "park"}
    groups = []
    park_sites = []
    cursor = 0
    for f in city.network.features:
        if f.properties.id not in park_ids or f.properties.kind != "park":
            continue
        polygon = project(shape(f.geometry.model_dump()))
        inside = grid[sg.contains_xy([polygon], grid[:, 0], grid[:, 1])]
        covered, _ = base.index.query(sg.points(inside), predicate="intersects")
        sites = np.delete(inside, np.unique(covered), axis=0)
        if len(sites):
            groups.append((park_ids[f.properties.id], cursor, cursor + len(sites)))
            park_sites.append(sites)
            cursor += len(sites)
    parks = np.vstack(park_sites) if park_sites else np.empty((0, 2))
    walls.flags.writeable = False
    parks.flags.writeable = False
    return Receivers(walls[:, :2], walls[:, 2:4], walls[:, 4], parks, tuple(groups))


@dataclass(frozen=True)
class Light:
    time: datetime
    facade_pct: float
    gain: float
    park_minutes: tuple[float, ...]


@geo_cache(maxsize=32)
def sunlight(version: str, edits: Edits, start: datetime) -> tuple[Light, ...]:
    """Hourly geometric gains are reusable across changes in weather, capacity or demand."""
    sky = skyline(version, edits)
    walls = receivers(version)
    total = float(walls.widths.sum())
    park = np.zeros((HOURS, len(walls.park_groups)))
    if len(walls.parks):
        # Five-minute sampling avoids missing a shadow crossing a small park entrance.
        times = tuple(start + timedelta(minutes=i + 2.5) for i in range(0, 60 * HOURS, 5))
        status = sample(sky, walls.parks, times)
        for idx, (_, lo, hi) in enumerate(walls.park_groups):
            park[:, idx] = (status[:, lo:hi] == SUN).reshape(HOURS, 12, -1).mean(axis=(1, 2)) * 60
    result = []
    for i in range(HOURS):
        t = start + timedelta(hours=i)
        az, alt = angles(t + timedelta(minutes=30))
        visible = 0.0
        gain = 0.0
        if alt > 0 and total > 0:
            a, h = math.radians(az), math.radians(alt)
            incidence = (
                walls.normals[:, 0] * math.sin(a) + walls.normals[:, 1] * math.cos(a)
            ) * math.cos(h)
            facing = np.flatnonzero(incidence > 0)
            states = sky.evaluate(walls.points[facing], az, alt, height_m=FACADE_HEIGHT_M)
            lit = facing[states == SUN]
            visible = 100 * float(walls.widths[lit].sum()) / total
            fraction = float(np.dot(walls.widths[lit], incidence[lit])) / total
            gain = GLAZING_M2 * SOLAR_TRANSMITTANCE * BEAM_KW_M2 * math.sin(h) ** 0.3 * fraction
        result.append(Light(t, visible, gain, tuple(float(x) for x in park[i])))
    return tuple(result)


def totals(hours: list[WinterHour], initial: int) -> WinterTotals:
    return WinterTotals(
        heat_demand_kwh=math.fsum(h.heat_demand_kwh for h in hours),
        delivered_heat_kwh=math.fsum(h.delivered_heat_kwh for h in hours),
        unmet_heat_kwh=math.fsum(h.unmet_heat_kwh for h in hours),
        solar_gain_kwh=math.fsum(h.solar_gain_kwh for h in hours),
        electricity_kwh=math.fsum(h.electricity_kwh for h in hours),
        base_electricity_kwh=math.fsum(h.base_electricity_kwh for h in hours),
        heating_electricity_kwh=math.fsum(h.heating_electricity_kwh for h in hours),
        peak_kw=max(h.electricity_kwh for h in hours),
        shortfall_kwh=math.fsum(h.shortfall_kwh for h in hours),
        requests=math.fsum(h.requests for h in hours),
        peak_occupancy=max(initial, *(h.occupancy for h in hours)),
        peak_waiting=max(h.waiting for h in hours),
        max_delay_minutes=max(h.delay_minutes for h in hours),
        vehicle_delay_hours=math.fsum(h.vehicle_delay_hours for h in hours),
        constrained_hours=sum(h.capacity_hit for h in hours),
    )


def schedule(hour: int) -> float:
    # Relative demand on an ordinary day. All three scenarios use the same schedule.
    if 6 <= hour < 10 or 17 <= hour < 22:
        return 1.15
    if 10 <= hour < 17:
        return 1.0
    return 0.7


def run(s: WinterInputs, weather: Weather, exposure: tuple[Light, ...]) -> WinterRun:
    """Hourly energy balance and deterministic fluid queue, all clocks in local time."""
    occupancy = float(s.initial_occupancy)
    waiting = 0.0
    previous_unmet = 0.0
    # Arrivals retain the journey duration at request time. Include the end-of-day tail.
    scheduled = [0.0] * (HOURS + 4)
    hours = []
    for i, light in enumerate(exposure):
        factor = 1 - min(1.0, max(0.0, (i + 1 - s.duration_hours) / RECOVERY_HOURS))
        temp = s.baseline_c + (weather.air_c - s.baseline_c) * factor
        wind = 1 + (weather.wind_mps - 1) * factor
        fog = weather.fog_pct * factor
        gain = light.gain * (1 - weather.cloud_pct * factor / 100)
        # A one-hour step converts mean power in kW into energy in kWh.
        loss = s.heat_loss_kw_per_k * (1 + 0.025 * wind) * max(0.0, s.setpoint_c - temp)
        demand = max(0.0, loss - gain)
        base_needed = s.base_power_kw * schedule(light.time.hour)
        base_used = min(s.grid_limit_kw, base_needed)
        delivered = min(demand, (s.grid_limit_kw - base_used) * s.cop)
        heating = delivered / s.cop
        unpaid = demand - delivered
        deficit = (base_needed - base_used) + unpaid / s.cop
        # An unmet fraction from the PREVIOUS interval can increase new requests.
        cold = max(0.0, 15 - temp)
        requests = s.normal_requests_per_hour * (1 + 0.11 * cold + 2 * previous_unmet)
        previous_unmet = unpaid / demand if demand > 0 else 0.0
        # Travel time is distance over a fraction of clear speed. Fog is a 0-100 scenario dial.
        travel = s.clear_trip_minutes / (1 - 0.5 * (fog / 100) ** 2)
        delay = travel - s.clear_trip_minutes
        lag = math.floor(travel / 60)
        carry = travel / 60 - lag
        scheduled[i + lag] += requests * (1 - carry)
        scheduled[i + lag + 1] += requests * carry
        arrivals = scheduled[i]
        departures = occupancy * FRACTION_EXITING
        open_places = s.shelter_capacity - (occupancy - departures)
        admitted = min(open_places, waiting + arrivals)
        waiting = max(0.0, waiting + arrivals - admitted)
        occupancy = min(float(s.shelter_capacity), occupancy - departures + admitted)
        hours.append(
            WinterHour(
                time=light.time,
                air_c=temp,
                fog_pct=fog,
                facade_sun_pct=light.facade_pct,
                solar_gain_kwh=gain,
                heat_demand_kwh=demand,
                delivered_heat_kwh=delivered,
                unmet_heat_kwh=unpaid,
                electricity_kwh=base_used + heating,
                base_electricity_kwh=base_used,
                heating_electricity_kwh=heating,
                shortfall_kwh=deficit,
                requests=requests,
                arrivals=arrivals,
                departures=departures,
                occupancy=occupancy,
                waiting=waiting,
                in_transit=math.fsum(scheduled[i + 1 :]),
                delay_minutes=delay,
                vehicle_delay_hours=s.trips_per_hour * delay / 60,
                capacity_hit=deficit > 1e-8,
            )
        )
    return WinterRun(hours=hours, totals=totals(hours, s.initial_occupancy))


def explain(before: WinterRun, weather: WinterRun, after: WinterRun) -> str:
    diff = after.totals.heat_demand_kwh - weather.totals.heat_demand_kwh
    result = [
        f"Over 24 hours, weather changes simulated heating by {weather.totals.heat_demand_kwh - before.totals.heat_demand_kwh:+,.1f} kWh of heat and the skyline adds {diff:,.2f} kWh."
    ]
    if after.totals.constrained_hours:
        result.append(f"Electricity supply falls short in {after.totals.constrained_hours} hours.")
        if after.totals.unmet_heat_kwh and any(h.requests for h in after.hours):
            result.append("Unmet heating can raise shelter requests the following hour.")
    else:
        result.append("The power supply meets this scenario's demand.")
    if after.totals.max_delay_minutes > 0:
        if after.totals.vehicle_delay_hours:
            result.append(
                f"Fog adds up to {after.totals.max_delay_minutes:.1f} min per vehicle trip."
            )
        else:
            result.append(
                f"Fog could add {after.totals.max_delay_minutes:.1f} min per trip, but zero vehicle trips are scheduled."
            )
        if after.totals.requests:
            result.append("Fog shifts some shelter arrivals later.")
        else:
            result.append("There are no shelter requests to delay.")
    if after.totals.peak_waiting > 0:
        result.append(f"At peak, {after.totals.peak_waiting:.1f} people are waiting for a place.")
    return " ".join(result)


@result_cache(maxsize=16)
def winterverse(request: WinterRequest) -> WinterReport:
    walk = request.walk
    settings = request.winter
    scene = as_scene(walk)
    point = inspect_point(PointRequest(scene=scene, point=request.point))
    original = inspect_point(
        PointRequest(scene=scene.model_copy(update={"edits": ()}), point=request.point)
    )
    chosen = recommended(compare(walk))
    unedited = sunlight(walk.dataset_version, (), walk.departure)
    edited = sunlight(walk.dataset_version, walk.edits, walk.departure)
    clear = Weather(air_c=settings.baseline_c, wind_mps=1, humidity_pct=45, cloud_pct=0, fog_pct=0)
    reference = run(settings, clear, unedited)
    weather = run(settings, walk.weather, unedited)
    scenario = run(settings, walk.weather, edited) if walk.edits else weather
    adjusted = chosen.sun_seconds * (1 - walk.weather.cloud_pct / 100)
    sites = receivers(walk.dataset_version)
    parks = [
        ParkExposure(
            name=name,
            sample_count=stop - start,
            before_minutes=math.fsum(h.park_minutes[i] for h in unedited),
            after_minutes=math.fsum(h.park_minutes[i] for h in edited),
        )
        for i, (name, start, stop) in enumerate(sites.park_groups)
    ]
    gaps = []
    if not len(sites.points):
        gaps.append(
            "No mapped facade samples are available. The simulation credits zero solar gain."
        )
    if not parks:
        gaps.append("No park samples are available. Zero park minutes indicate missing data.")
    return WinterReport(
        model_version=WINTER_VERSION,
        settings=settings,
        baseline=reference,
        weather_only=weather,
        scenario=scenario,
        facade_count=len(sites.points),
        park_count=len(parks),
        park_changes=parks,
        park_sun_minutes_before=math.fsum(p.before_minutes for p in parks) / max(1, len(parks)),
        park_sun_minutes_after=math.fsum(p.after_minutes for p in parks) / max(1, len(parks)),
        point_comfort=point.comfort,
        route_id=chosen.id,
        route_comfort=comfort(walk.weather, 30 * adjusted / chosen.duration_seconds),
        route_adjusted_sun_seconds=adjusted,
        explanation=" ".join([*gaps, explain(reference, weather, scenario)])
        + (
            f" At the same weather, point comfort changes from {original.comfort:g} to {point.comfort:g} out of 100 with the skyline edit."
            if abs(original.comfort - point.comfort) > 1e-8
            else f" At the same weather, point comfort stays at {point.comfort:g} out of 100."
        ),
        assumptions=[
            NOTICE,
            *gaps,
            "Only confirmed sunlight contributes to gains and park minutes. Low-angle rays can leave the map near sunrise or sunset.",
            "Each hour uses a single heat balance. Sun on modelled first-storey walls offsets demand. No measured windows or indoor temperatures.",
            "The reference has clear skies, wind at 1 m/s and no edits. The selected weather lasts for the chosen duration, then recovers over three hours.",
            "Base loads have priority. Unmet heat increases next-hour shelter requests. Each hour 10% of occupants leave.",
            "Fog can slow vehicle journeys and delay shelter arrivals. Counts are expected people. Walking time and solar direction are unchanged.",
            "Park minutes average modelled direct sun on a 12 m outdoor grid, weighting each park equally. Relative comfort is an illustrative score out of 100.",
        ],
    )
