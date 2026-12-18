"""Re-screen the bundled Delhi metro-to-park walks and nearby hypothetical towers.

The public demo supplies the inputs and the location to examine. No previously
saved result enters the calculations. Pass --check for a read-only comparison.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import timedelta
from itertools import pairwise, product

import networkx as nx
import numpy as np
from helios import MODEL_VERSION, ROUTE_ID_VERSION
from helios.district import District
from helios.geo import lnglat, xy
from helios.models import Place, Problem, Walk
from helios.routes import Path, compare, measure, options, recommended, route_id, select
from helios.shadows import STATES, Sky, checked_sky, validate_edits
from helios.solar import angles

from scripts.import_area import ROOT, Json
from scripts.validate_data import Edge, require, validate

TARGET = ROOT / "docs/evidence/site-selection.json"
MINUTES = range(0, 41, 10)
# Search both the immediate block and a wider area. Overlapping centres are tested once.
GRIDS = ((20, 4), (160, 20))


def seconds(value: float) -> float:
    """Retain milliseconds in the scan. Ranking and feasibility use full precision."""
    return round(value, 3)


def fixed_sun(city: District, walk: Walk, path: Path) -> float:
    result = measure(city, checked_sky(walk), walk, [path])[0]
    require(result.unknown == 0 and result.night == 0, "Incomplete fixed-walk coverage")
    return result.sun


def pair_scan(city: District, start: Place, end: Place, blocked: set[Edge]) -> Json:
    walk = city.area.demo.model_copy(update={"origin": start.point, "destination": end.point})
    origin, destination = city.snap(start.point), city.snap(end.point)
    shortest, _ = nx.single_source_dijkstra(
        city.graph, origin, target=destination, weight="distance"
    )
    # In daylight, the path search depends on endpoints and budget, not the solar angle.
    paths, budget, exhaustive = options(city, walk)
    by_id = {route_id(walk.dataset_version, p): p for p in paths}
    crossings = {
        key
        for key, path in by_id.items()
        if any((min(a, b), max(a, b)) in blocked for a, b in pairwise(path))
    }
    require(len(paths) == len(by_id) and budget == 180, "Duplicate walk or wrong budget")
    departures = []
    for minute in MINUTES:
        current = walk.model_copy(update={"departure": walk.departure + timedelta(minutes=minute)})
        comparison = compare(current)
        fast = next(r for r in comparison.routes if r.preference == "fastest")
        sunny = recommended(comparison)
        require(
            comparison.daylight
            and comparison.candidate_count == len(paths)
            and abs(fast.distance_m - shortest) < 1e-6
            and 0 <= sunny.added_seconds <= budget
            and all(r.unknown_seconds == r.night_seconds == 0 for r in (fast, sunny))
            and fast.id in by_id
            and sunny.id in by_id,
            "Daylight, shortest route or detour invariant failed",
        )
        edited = current.model_copy(update={"edits": (city.area.parcel,)})
        loss = sunny.sun_seconds - fixed_sun(city, edited, by_id[sunny.id])
        require(loss >= -1e-7, "Adding an opaque tower increased fixed-route sunlight")
        departures.append(
            {
                "departure": current.departure.isoformat(),
                "fastestId": fast.id,
                "sunniestId": sunny.id,
                "fastestSunSeconds": seconds(fast.sun_seconds),
                "sunniestSunSeconds": seconds(sunny.sun_seconds),
                "extraWalkSeconds": seconds(sunny.added_seconds),
                "extraSunSeconds": seconds(sunny.gained_sun_seconds),
                "sunPercentagePointGain": round(sunny.sun_pct - fast.sun_pct, 3),
                "fastestCrossesBuilding": fast.id in crossings,
                "sunniestCrossesBuilding": sunny.id in crossings,
                "demoTowerFixedLossSeconds": seconds(loss),
            }
        )
    return {
        "origin": start.name,
        "originPlace": start.id,
        "originNode": origin,
        "destination": end.name,
        "destinationPlace": end.id,
        "destinationNode": destination,
        "candidateCount": len(paths),
        "exhaustive": exhaustive,
        "pathsEnteringBuildings": len(crossings),
        "shortestM": round(shortest, 3),
        "fastestSeconds": seconds(shortest / walk.speed_mps),
        "departures": departures,
    }


def point_state(city: District, walk: Walk) -> str:
    point = np.asarray([xy(city.area.inspection)])
    return STATES[int(checked_sky(walk).evaluate(point, *angles(walk.departure))[0])]


def height_sensitivity(city: District) -> list[Json]:
    """Stress estimated heights in isolated skylines. Leave recorded heights unchanged."""
    walk = city.area.demo
    paths = options(city, walk)[0]
    baseline = recommended(compare(walk))
    results = []
    for factor in (0.8, 1.0, 1.2):
        heights = tuple(
            p.height_m if p.source == "recorded" else p.height_m * factor
            for p in (f.properties for f in city.buildings.features)
        )
        sky = Sky(city.footprints, heights, city.coverage)
        measured = measure(city, sky, walk, paths)
        require(all(m.unknown == 0 for m in measured), "Height stress test exceeds map coverage")
        fast = select(measured, "fastest", False)
        sunny = select(measured, "sunniest", False)
        fixed = next(m for m in measured if route_id(walk.dataset_version, m.path) == baseline.id)
        if factor == 1.0:
            require(
                sunny.path == fixed.path and abs(fixed.sun - baseline.sun_seconds) < 1e-7,
                "Height sensitivity control differs from the baseline",
            )
        results.append(
            {
                "estimatedHeightFactor": factor,
                "fastestSunSeconds": seconds(fast.sun),
                "baselinePathSunSeconds": seconds(fixed.sun),
                "sunniestId": route_id(walk.dataset_version, sunny.path),
                "extraSunSeconds": seconds(sunny.sun - fast.sun),
                "extraWalkSeconds": seconds(sunny.duration - fast.duration),
            }
        )
    return results


def parcel_scan(city: District) -> Json:
    walk, tower = city.area.demo, city.area.parcel
    before = recommended(compare(walk))
    path = next(p for p in options(city, walk)[0] if route_id(walk.dataset_version, p) == before.id)
    east, north = (round(v) for v in xy(tower.center))
    require(lnglat(east, north) == tower.center, "Demo parcel is off the metre grid")
    centers = {
        (east + x, north + y)
        for span, step in GRIDS
        for x, y in product(range(-span, span + 1, step), repeat=2)
    }
    rejected: Counter[str] = Counter()
    valid = []
    reroutes = []
    for x, y in sorted(centers):
        edit = tower.model_copy(update={"center": lnglat(x, y)})
        try:
            (base,) = validate_edits(city, (edit,))
        except Problem as exc:
            if exc.code not in {"PATH_CONFLICT", "PUBLIC_SPACE_CONFLICT", "BUILDING_CONFLICT"}:
                raise
            rejected[exc.code] += 1
            continue
        selected = edit.center == tower.center
        results = []
        previous = before.sun_seconds
        for height in (tower.height_m, 160.0):
            changed = edit.model_copy(update={"height_m": height})
            scenario = walk.model_copy(update={"edits": (changed,)})
            sun = fixed_sun(city, scenario, path)
            require(sun <= previous + 1e-7, "A taller prism added sunlight to a fixed route")
            previous = sun
            results.append(
                {
                    "heightM": height,
                    "fixedSunSeconds": seconds(sun),
                    "fixedLossSeconds": seconds(before.sun_seconds - sun),
                    "inspection": point_state(city, scenario),
                }
            )
            if selected:
                route = recommended(compare(scenario))
                reroutes.append(
                    {
                        "heightM": height,
                        "id": route.id,
                        "durationSeconds": seconds(route.duration_seconds),
                        "sunSeconds": seconds(route.sun_seconds),
                        "sunPct": round(route.sun_pct, 3),
                    }
                )
        valid.append(
            {
                "eastM": x,
                "northM": y,
                "selected": selected,
                "nearestStreetOrPathM": round(
                    base.distance(city.roads.geometries[city.roads.nearest(base)]), 3
                ),
                "nearestBuildingM": round(
                    base.distance(city.footprints[city.structures.nearest(base)]), 3
                ),
                "results": results,
            }
        )
    chosen = next(item for item in valid if item["selected"])
    initial = point_state(city, walk)
    require(
        len(valid) > 1
        and initial == "sun"
        and all(
            r["fixedLossSeconds"] > 0 and r["inspection"] == "shade" for r in chosen["results"]
        ),
        "Demo parcel has no matched shadow transition or no valid alternative",
    )
    return {
        "fixedRouteId": before.id,
        "fixedDurationSeconds": seconds(before.duration_seconds),
        "fixedSunSecondsBefore": seconds(before.sun_seconds),
        "inspection": list(city.area.inspection),
        "inspectionBefore": initial,
        "demoParcel": tower.model_dump(mode="json"),
        "grids": [{"halfWidthM": span, "stepM": step} for span, step in GRIDS],
        "centersTested": len(centers),
        "firstRejection": dict(sorted(rejected.items())),
        "valid": valid,
        "reroutedAtSelectedParcel": reroutes,
    }


def scan() -> Json:
    city, audit, blocked = validate()
    walk = city.area.demo
    require(
        not walk.edits and walk.preference == "sunniest" and walk.detour.unit == "minutes",
        "Expected the unedited public comparison",
    )
    origins = [p for p in city.area.places if p.kind == "subway_entrance"]
    parks = [p for p in city.area.places if p.kind == "park"]
    pairs = [pair_scan(city, a, b, blocked) for a, b in product(origins, parks)]
    selected = next(
        pair
        for pair in pairs
        if (pair["originNode"], pair["destinationNode"])
        == (city.snap(walk.origin), city.snap(walk.destination))
    )
    first = selected["departures"][0]
    require(
        selected["candidateCount"] >= 2
        and selected["exhaustive"]
        and selected["pathsEnteringBuildings"] == 0
        and first["extraSunSeconds"] > 0,
        "The selected walk no longer meets the demo conditions",
    )
    return {
        "attribution": city.area.attribution,
        "modelVersion": MODEL_VERSION,
        "routeIdVersion": ROUTE_ID_VERSION,
        "dataAudit": audit,
        "demo": walk.model_dump(mode="json"),
        "selectedOrigin": selected["originPlace"],
        "selectedDestination": selected["destinationPlace"],
        "pairCount": len(pairs),
        "comparisonCount": len(pairs) * len(MINUTES),
        "walks": pairs,
        "heightSensitivity": height_sensitivity(city),
        "parcels": parcel_scan(city),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="Recompute and compare without writing.")
    args = cli.parse_args()
    report = scan()
    if args.check:
        require(report == json.loads(TARGET.read_bytes()), "Recomputed site selection changed")
    else:
        TARGET.parent.mkdir(parents=True, exist_ok=True)
        TARGET.write_text(
            json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
            encoding="utf8",
        )
    parcels = report["parcels"]
    print(
        f"{report['comparisonCount']} comparisons, {len(parcels['valid'])} of "
        f"{parcels['centersTested']} valid sites. "
        f"Fixed route {parcels['fixedRouteId']} at {parcels['fixedSunSecondsBefore']} s of sun."
    )
