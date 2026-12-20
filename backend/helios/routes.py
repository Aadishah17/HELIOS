"""Bounded, loop-free candidate search and arrival-time exposure."""

from __future__ import annotations

import hashlib
import heapq
import math
from dataclasses import dataclass
from datetime import timedelta
from itertools import pairwise

import networkx as nx
import numpy as np
import shapely as sg

from . import ROUTE_ID_VERSION
from .district import District, district
from .geo import AREA_ID, Coord, get_geo, lnglat
from .models import (
    Comparison,
    Line,
    Preference,
    Problem,
    Route,
    Segment,
    Walk,
    WinterDecision,
    WinterWalk,
)
from .results import result_cache
from .shadows import NIGHT, SHADE, STATES, SUN, UNKNOWN, Sky, checked_sky
from .solar import angles

type Path = tuple[int, ...]
type Edge = tuple[int, int]
MAX_DIVERSE_PATHS = 48
MAX_EXACT_PATHS = 768
MAX_CANDIDATES = MAX_EXACT_PATHS + MAX_DIVERSE_PATHS
MAX_SEARCH_STATES = 24_000
MAX_SAMPLE_VISITS = 240_000
MAX_PROPOSAL_LINKS = 240_000
MAX_WALK_M = 3500.0
MAX_SAMPLES = 3000
WINTER_LIMIT_SECONDS = 180.0
PREFERENCES: tuple[Preference, ...] = ("fastest", "sunniest", "shaded", "balanced")


def route_id(version: str, nodes: Path) -> str:
    area_id = get_geo().area_id
    # Keep original Connaught Place identifiers in saved scenarios and fixtures.
    scope = version if area_id == AREA_ID else f"{area_id}|{version}"
    key = f"{ROUTE_ID_VERSION}|{scope}|" + ",".join(map(str, nodes))
    return "walk-" + hashlib.sha256(key.encode()).hexdigest()[:16]


def distance(g: nx.Graph, path: Path) -> float:
    return math.fsum(g[a][b]["distance"] for a, b in pairwise(path))


def enumerate_within(
    graph: nx.Graph, a: int, b: int, to_end: dict[int, float], cap: float, spacing: float
) -> tuple[list[Path], bool]:
    """Enumerate a shortest-first prefix using a reverse Dijkstra lower bound.

    The priority of every partial path is independent of the detour cap. A
    larger budget keeps earlier feasible alternatives even when work is bounded.
    """
    frontier: list[tuple[float, Path, float, int]] = [(to_end[a], (a,), 0.0, 0)]
    complete: list[Path] = []
    visits = 0
    states = 0
    while frontier:
        _, path, travelled, count = heapq.heappop(frontier)
        states += 1
        if states > MAX_SEARCH_STATES:
            return complete, False
        u = path[-1]
        if u == b:
            if distance(graph, path) <= cap:
                if len(complete) >= MAX_EXACT_PATHS or visits + count > MAX_SAMPLE_VISITS:
                    return complete, False
                complete.append(path)
                visits += count
            continue
        for v, edge in graph[u].items():
            if v in path or v not in to_end:
                continue
            nxt = travelled + edge["distance"]
            bound = nxt + to_end[v]
            if bound <= cap + 1e-7:
                samples = count + math.ceil(edge["distance"] / spacing)
                heapq.heappush(frontier, (bound, (*path, v), nxt, samples))
    return complete, True


def options(city: District, walk: Walk) -> tuple[list[Path], float, bool]:
    """Enumerate simple walks, supplementing large searches with diverse alternatives.

    No rewiring of streets is allowed. Use a shortest tree from each endpoint,
    combine at a node or edge and discard cycles. This is not an optimality proof.
    """
    a, b = city.snap(walk.origin), city.snap(walk.destination)
    if a == b:
        raise Problem("SAME_ENDPOINT", "Select distinct start and end junctions.")
    graph = city.graph
    if a not in graph or b not in graph:
        raise Problem("NO_ROUTE", "Choose endpoints connected to mapped walking paths.")
    # The two Dijkstra passes can accumulate the same links in opposite orders.
    # Check the precise summed length after allowing for machine roundoff.
    search_limit = MAX_WALK_M + 1e-7
    da, pa = nx.single_source_dijkstra(graph, a, cutoff=search_limit, weight="distance")
    fastest = tuple(pa.get(b, ()))
    best_distance = distance(graph, fastest)
    if not fastest or best_distance > MAX_WALK_M:
        raise Problem(
            "NO_ROUTE",
            "No connected walking route within 3.5 km. Choose another destination or reset the demo.",
        )
    if best_distance <= 0:
        raise Problem("SAME_ENDPOINT", "Select distinct start and end junctions.")
    limit = walk.detour
    added = (
        limit.value * 60
        if limit.unit == "minutes"
        else best_distance / walk.speed_mps * limit.value / 100
    )
    if walk.winter_walk:
        added = min(added, WINTER_LIMIT_SECONDS)
    # Allow for metre conversion noise during enumeration only. The unrounded
    # time subtraction below is authoritative, including exactly 180 seconds.
    cap = min(MAX_WALK_M, best_distance + added * walk.speed_mps + 1e-7)

    def eligible(paths: list[Path]) -> list[Path]:
        ordered = sorted((distance(graph, p), p) for p in paths)
        baseline = ordered[0][0] / walk.speed_mps
        return [p for d, p in ordered if d / walk.speed_mps - baseline <= added]

    if angles(walk.departure)[1] <= 0:
        return [fastest], added, False
    db, pb = nx.single_source_dijkstra(graph, b, cutoff=search_limit, weight="distance")
    prefix, exhaustive = enumerate_within(graph, a, b, db, cap, walk.spacing_m)
    if exhaustive and prefix:
        return eligible(prefix), added, True
    # Select diversity against a fixed horizon first, then apply the budget.
    # This keeps a larger allowance from evicting a previous diverse winner.
    results: dict[Path, float] = {fastest: best_distance}
    links = len(fastest) - 1

    def add(path: Path) -> bool:
        nonlocal links
        if path in results or len(set(path)) != len(path):
            return False
        d = distance(graph, path)
        if d > MAX_WALK_M:
            return False
        results[path] = d
        links += len(path) - 1
        return True

    # Bound memory and greedy scoring work even in tightly gridded districts.
    # Visit short via paths first, independently of this request's time allowance.
    for u in sorted(da.keys() & db.keys(), key=lambda v: (da[v] + db[v], v)):
        if links >= MAX_PROPOSAL_LINKS:
            break
        if da[u] + db[u] > search_limit:
            break
        add((*pa[u], *reversed(pb[u][:-1])))
        for v, attrs in graph[u].items():
            if links >= MAX_PROPOSAL_LINKS:
                break
            if v in db and da[u] + attrs["distance"] + db[v] <= search_limit:
                add((*pa[u], *reversed(pb[v])))

    # Penalize used links in both directions to find different combinations
    # of forks. Every proposal still has to pass the unmodified metric cap.
    penalties: dict[Edge, float] = {}
    last = fastest
    for _ in range(10):
        for u, v in pairwise(last):
            penalties[u, v] = penalties[v, u] = penalties.get((u, v), 1.0) + 0.65

        def weight(u: int, v: int, attrs: dict[str, float]) -> float:
            return attrs["distance"] * penalties.get((u, v), 1.0)

        last = tuple(nx.dijkstra_path(graph, a, b, weight=weight))
        add(last)
    ordered = sorted(results, key=lambda path: (results[path], path))
    # Keep the ten shortest, then greedily maximize newly covered metres.
    chosen = ordered[:10]
    unseen = {p: set(pairwise(p)) for p in ordered[10:]}
    used = {edge for p in chosen for edge in pairwise(p)}
    while unseen and len(chosen) < MAX_DIVERSE_PATHS:
        winner = max(
            unseen, key=lambda p: math.fsum(graph[u][v]["distance"] for u, v in unseen[p] - used)
        )
        used.update(unseen.pop(winner))
        chosen.append(winner)
    feasible = set(prefix).union(p for p in chosen if results[p] <= cap)
    return eligible(list(feasible)), added, False


@dataclass(frozen=True)
class Step:
    start: Coord
    end: Coord
    xy: Coord
    distance: float
    street: str


def split(city: District, path: Path, spacing: float) -> list[Step]:
    steps: list[Step] = []
    for a, b in pairwise(path):
        props = city.graph[a][b]
        count = math.ceil(props["distance"] / spacing)
        if len(steps) + count > MAX_SAMPLES:
            raise Problem("WALK_TOO_LONG", "Increase sample spacing or choose a shorter route.")
        start = city.vertices[a]
        x, y = city.projected[a]
        x2, y2 = city.projected[b]
        dx, dy = (x2 - x) / count, (y2 - y) / count
        for i in range(1, count + 1):
            end = city.vertices[b] if i == count else lnglat(x + dx * i, y + dy * i)
            mid = x + dx * (i - 0.5), y + dy * (i - 0.5)
            steps.append(Step(start, end, mid, props["distance"] / count, props["street"]))
            start = end
    return steps


@dataclass
class Measured:
    path: Path
    steps: list[Step]
    states: list[int]
    metres: float
    duration: float
    sun: float
    shade: float
    unknown: float
    night: float

    def route(self, walk: Walk, pref: Preference, fast: Measured) -> Route:
        segments = [
            Segment(
                from_=s.start,
                to=s.end,
                state=STATES[k],
                duration_seconds=s.distance / walk.speed_mps,
                distance_m=s.distance,
                street=s.street,
            )
            for s, k in zip(self.steps, self.states, strict=True)
        ]
        return Route(
            id=route_id(walk.dataset_version, self.path),
            preference=pref,
            distance_m=self.metres,
            duration_seconds=self.duration,
            sun_seconds=self.sun,
            shade_seconds=self.shade,
            unknown_seconds=self.unknown,
            night_seconds=self.night,
            sun_pct=min(100.0, 100 * self.sun / self.duration),
            added_seconds=self.duration - fast.duration,
            gained_sun_seconds=self.sun - fast.sun,
            geometry=Line(coordinates=[segments[0].from_, *(s.to for s in segments)]),
            segments=segments,
        )


def measure(city: District, sky: Sky, walk: Walk, paths: list[Path]) -> list[Measured]:
    """Use midpoint quadrature in distance and time. Coalesce repeated sample instants."""
    # Share edge samples between candidate paths. Only identical midpoint AND
    # arrival second can reuse a ray, since an earlier turn changes the shadow.
    edges: dict[Edge, list[Step]] = {}
    parts = []
    for path in paths:
        steps: list[Step] = []
        for edge in pairwise(path):
            if edge not in edges:
                edges[edge] = split(city, edge, walk.spacing_m)
            steps.extend(edges[edge])
        if len(steps) > MAX_SAMPLES:
            raise Problem("WALK_TOO_LONG", "Increase sample spacing or choose a shorter route.")
        parts.append(steps)
    segments = [step for steps in edges.values() for step in steps]
    ids = {id(s): i for i, s in enumerate(segments)}
    samples = np.fromiter((ids[id(s)] for steps in parts for s in steps), dtype=np.int64)
    lengths = np.asarray([s.distance for s in segments])[samples]
    arrival = np.concatenate(
        [
            (np.cumsum(ds) - ds / 2) / walk.speed_mps
            for ds in (np.array([s.distance for s in steps]) for steps in parts)
        ]
    )
    # Encode the two integer indexes with a collision-free stride.
    keys, indexes = np.unique(
        np.rint(arrival).astype(np.int64) * len(segments) + samples, return_inverse=True
    )
    timestamps, positions = np.divmod(keys, len(segments))
    points = np.asarray([s.xy for s in segments])[positions]
    seconds, index = np.unique(timestamps, return_inverse=True)
    orient = np.array([angles(walk.departure + timedelta(seconds=int(sec))) for sec in seconds])
    rays = np.empty(len(points), dtype=np.int8)
    for start in range(0, len(points), 2048):
        window = slice(start, start + 2048)
        rays[window] = sky.evaluate(
            points[window], orient[index[window], 0], orient[index[window], 1]
        )
    states = rays[indexes]
    result = []
    offset = 0
    for path, steps in zip(paths, parts, strict=True):
        sl = slice(offset, offset + len(steps))
        offset += len(steps)
        statuses = states[sl].tolist()
        totals = np.bincount(states[sl], weights=lengths[sl], minlength=4) / walk.speed_mps
        dist = distance(city.graph, path)
        # Night carries no direct light but remains a distinct segment state.
        duration = dist / walk.speed_mps
        sun = min(duration, float(totals[SUN]))
        result.append(
            Measured(
                path,
                steps,
                statuses,
                dist,
                duration,
                sun,
                float(totals[SHADE]),
                float(totals[UNKNOWN]),
                float(totals[NIGHT]),
            )
        )
    return result


def select(measurements: list[Measured], pref: Preference, summer: bool) -> Measured:
    if pref == "fastest":
        return min(measurements, key=lambda m: (m.duration, m.path))
    if pref == "balanced":

        def cost(m: Measured) -> float:
            undesirable = m.sun if summer else m.shade + m.night
            return m.duration * (1 + 0.65 * (undesirable + m.unknown) / m.duration)

        return min(measurements, key=lambda m: (cost(m), m.duration, m.path))

    # A coverage gap is never credited as either confirmed direct sun or shade.
    def fraction(m: Measured) -> float:
        return (m.sun if pref == "sunniest" else m.shade) / m.duration

    return min(measurements, key=lambda m: (-round(fraction(m), 12), m.duration, m.path))


def winter_decision(
    mode: WinterWalk,
    routes: list[Route],
    count: int,
    exhaustive: bool,
    budget: float,
    *,
    mapped_buildings: bool = True,
) -> WinterDecision:
    """Apply the weather policy after ranking. Never modify measured routes."""
    fast = routes[0]
    sun = next((r for r in routes if r.preference == "sunniest"), None)
    warnings = []
    if sun and not exhaustive:
        warnings.append("Search was bounded. A better walk may exist.")
    incomplete = fast.unknown_seconds > 0 or (sun is not None and sun.unknown_seconds > 0)
    if incomplete and not mapped_buildings:
        warnings.append("No buildings are mapped here. Unknown time earns no sun credit.")
    elif incomplete:
        warnings.append("Some shadow rays leave the mapped area. Unknown time earns no sun credit.")
    alternative = None
    selected_id = fast.id
    if sun is None:
        code, reason = (
            "NIGHT",
            "The sun is below the horizon at departure, so take the fastest walk.",
        )
    elif not mapped_buildings:
        code, reason = (
            "INCOMPLETE",
            "The map cannot establish direct sunlight here, so take the fastest walk.",
        )
    elif count == 1 or sun.duration_seconds - fast.duration_seconds > min(
        budget, WINTER_LIMIT_SECONDS
    ):
        code, reason = "NO_ALTERNATIVE", "No other walk was found within the time limit."
    elif sun.id == fast.id:
        code, reason = "SAME_PATH", "The fastest walk already ranks first for direct sunlight."
    elif sun.sun_seconds <= fast.sun_seconds:
        code, reason = (
            "NO_GAIN",
            "The alternative adds no modelled sunlight, so take the fastest walk.",
        )
    else:
        alternative = sun.id
        if incomplete:
            code, reason = (
                "INCOMPLETE",
                "Incomplete coverage makes the sunlight gain uncertain, so take the fastest walk.",
            )
        elif mode.weather_scenario == "fog":
            code, reason = (
                "FOG",
                "Take the fastest walk because fog may prevent the extra direct sunlight.",
            )
        else:
            selected_id = sun.id
            code, reason = (
                "SUN_GAIN",
                "Take the sunnier walk for more modelled direct sun within your time limit.",
            )
    return WinterDecision(
        weather_scenario=mode.weather_scenario,
        fastest_route_id=fast.id,
        sunnier_route_id=alternative,
        recommended_route_id=selected_id,
        reason_code=code,
        reason=reason,
        coverage_warnings=warnings,
    )


@result_cache(maxsize=24)
def compare(walk: Walk) -> Comparison:
    city = district()
    sky = checked_sky(walk)
    paths, added, exhaustive = options(city, walk)
    data = measure(city, sky, walk, paths)
    fast = select(data, "fastest", False)
    daylight = angles(walk.departure)[1] > 0
    summer = 4 <= walk.departure.month <= 9
    prefs = PREFERENCES if daylight else PREFERENCES[:1]
    chosen = [select(data, p, summer) for p in prefs]
    routes = [m.route(walk, p, fast) for m, p in zip(chosen, prefs, strict=True)]
    rec = walk.preference if daylight else "fastest"
    same = next(r for r in routes if r.preference == rec).id == routes[0].id
    decision = None
    if walk.winter_walk:
        decision = winter_decision(
            walk.winter_walk,
            routes,
            len(data),
            exhaustive,
            added,
            mapped_buildings=sky.boundary_height > 0,
        )
        rec = "sunniest" if decision.recommended_route_id != routes[0].id else "fastest"
        reason = decision.reason
    elif not daylight:
        reason = "Nighttime. Only the fastest walk is available while the sun is below the horizon."
    elif not sky.boundary_height and rec == "sunniest":
        rec = "fastest"
        reason = "Take the fastest walk because sunlight cannot be compared here."
    elif len(paths) == 1:
        reason = "Only one walk was found within budget. Sun percentage uses the full walk time."
    elif same:
        reason = (
            "The fastest walk also wins this comparison. Sun percentage uses the full walk time."
        )
    else:
        reason = "Best found within budget. Sun percentage uses the full walk time. Extra sun includes time spent walking farther."
    if daylight and not exhaustive:
        reason += " This bounded search may miss better walks."
    if daylight and not sky.boundary_height:
        reason += " No buildings are mapped here. Direct sunlight is unverified."
    if any(city.graph[a][b]["kind"] == "steps" for m in chosen for a, b in pairwise(m.path)):
        reason += " Mapped steps on at least one route. Step-free access is unverified."
    for path in {m.path for m in chosen}:
        line = sg.LineString([city.projected[i] for i in path])
        if any(
            line.relate_pattern(city.footprints[i], "T********")
            for i in city.structures.query(line, predicate="intersects")
        ):
            reason += " A mapped path enters a building footprint. Check access and covered sections on site."
            break
    return Comparison(
        winter_walk=decision,
        routes=routes,
        recommended=rec,
        candidate_count=len(data),
        budget_seconds=added,
        daylight=daylight,
        explanation=reason,
    )


def recommended(comparison: Comparison) -> Route:
    return next(r for r in comparison.routes if r.preference == comparison.recommended)


def fixed_change(walk: Walk, original: Route) -> Route:
    """Re-evaluate exactly the baseline route, without selecting a new path."""
    city = district()
    sky = checked_sky(walk)
    paths, _, _ = options(city, walk)
    path = next(p for p in paths if route_id(walk.dataset_version, p) == original.id)
    measured = measure(city, sky, walk, [path, paths[0]])
    return measured[0].route(walk, original.preference, measured[1])
