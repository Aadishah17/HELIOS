"""HELIOS public HTTP API. Runtime composition is identical on Lambda and localhost."""

import asyncio
import logging
from datetime import datetime, time
from typing import Annotated, Any

from fastapi import APIRouter, FastAPI, Query
from mangum import Mangum

from . import SCHEMA_VERSION
from .district import district
from .http import cached, configure, envelope
from .lens import estimate
from .models import (
    LOCAL,
    Buildings,
    Comparison,
    DelhiIndex,
    DelhiRoute,
    DelhiWalk,
    Discover,
    Error,
    Grid,
    GridRequest,
    Health,
    LensInput,
    LensResult,
    Locations,
    Network,
    Places,
    PointRequest,
    PointResult,
    Profile,
    Reply,
    Route,
    Scene,
    ShadowChange,
    Shadows,
    Simulation,
    SimulationRequest,
    Study,
    Sun,
    Walk,
    WinterReport,
    WinterRequest,
)
from .routes import compare, recommended
from .scenarios import router as scenarios
from .shadows import shadow_result, shadows
from .solar import day_profile, position
from .thermal import ASSUMPTIONS, discover, grid, inspect_point, simulate, study
from .winterverse import NOTICE, winterverse

app = FastAPI(
    title="HELIOS",
    version=SCHEMA_VERSION,
    description=(
        "Explore Delhi NCT with a local sunlight model. Points are longitude, latitude. "
        "Times require an explicit offset. Angles use degrees clockwise from true north. "
        "Every response includes a trace ID. No photographs are accepted."
    ),
    servers=[{"url": "/", "description": "Current deployment"}],
)
configure(app)
errors: dict[int | str, dict[str, Any]] = {
    n: {"model": Error, "description": reason}
    for n, reason in {
        400: "Invalid JSON",
        401: "Missing owner capability",
        403: "Owner capability rejected",
        404: "Record unavailable",
        409: "Stale version",
        410: "Record expired",
        413: "Request or result too large",
        415: "Send JSON",
        422: "Invalid input or no route",
        429: "Rate limited",
        500: "Service error",
        503: "Unavailable dataset or storage",
        504: "Time limit exceeded",
    }.items()
}
api = APIRouter(prefix="/api/v1", responses=errors)
AreaQuery = Annotated[
    str,
    Query(
        alias="areaId",
        pattern=r"^(connaught-place|delhi-[0-9]{5}-[0-9]{5})$",
        description="Default Connaught Place, or delhi-LON-LAT rounded to thousandths of a degree.",
    ),
]


@api.get("/health", tags=["System"])
def health() -> Reply[Health]:
    """Confirm that the computation service and verified dataset are available."""
    return envelope(Health())


@api.get("/locations", tags=["Geography"])
def locations(area_id: AreaQuery = "connaught-place") -> Reply[Locations]:
    """Return the selected study window, searchable places and repeatable walk inputs."""
    return envelope(Locations(areas=[district().area]))


@api.get("/geography/buildings", tags=["Geography"])
def buildings(area_id: AreaQuery = "connaught-place") -> Reply[Buildings]:
    """Get all licensed building footprints including the solar buffer."""
    return envelope(district().buildings)


@api.get("/geography/network", tags=["Geography"])
def network(area_id: AreaQuery = "connaught-place") -> Reply[Network]:
    """Get bounded street context, walkable paths, crossings, public seats and parks."""
    return envelope(district().network)


@api.get("/geography/delhi", tags=["Geography"])
def delhi_index() -> Reply[DelhiIndex]:
    """Return the NCT outline and local place index for citywide search."""
    from .delhi import city_index

    index = city_index()
    return envelope(index, dataset_version=index.version)


@api.post("/routes/delhi", tags=["Routes"])
def delhi_walk(request: DelhiWalk) -> Reply[DelhiRoute]:
    """Follow connected mapped streets. Exposure estimates apply only inside a local study."""
    from .delhi import city_index, city_route

    return envelope(
        city_route(request),
        dataset_version=city_index().version,
        warnings=[
            "Estimated walking time on mapped streets. Sidewalks, crossings and bridge access may be unverified."
        ],
    )


@api.post("/solar/position", tags=["Sunlight"])
def solar_position(scene: Scene) -> Reply[Sun]:
    """Get the geometric Sun vector, rise, set and shadow direction at the scene instant."""
    district().check(scene)
    return envelope(position(scene.departure), scene.departure)


@api.post("/solar/day-profile", tags=["Sunlight"])
def solar_profile(scene: Scene) -> Reply[Profile]:
    """Return a complete local day of ten-minute solar positions for playback."""
    district().check(scene)
    return envelope(cached(day_profile, scene.departure.date()), scene.departure)


@api.post("/shadows/calculate", tags=["Sunlight"])
def calculate_shadows(scene: Scene) -> Reply[Shadows]:
    """Compute the union of outdoor shadows, clipped to the public study area."""
    district().check(scene)
    return envelope(
        cached(shadow_result, scene.dataset_version, scene.edits, scene.departure), scene=scene
    )


@api.post("/shadows/compare", tags=["Sunlight"])
def compare_shadows(scene: Scene) -> Reply[ShadowChange]:
    """Compare original footprints and a shadow-only virtual development at one time."""
    return envelope(
        ShadowChange(before=shadows(scene.model_copy(update={"edits": ()})), after=shadows(scene)),
        scene=scene,
    )


@api.post("/routes/calculate", tags=["Walking"])
def calculate_route(walk: Walk) -> Reply[Route]:
    """Return the selected best-found walk with segments in travel order."""
    return envelope(recommended(cached(compare, walk)), scene=walk)


@api.post("/routes/compare", tags=["Walking"])
def compare_routes(walk: Walk) -> Reply[Comparison]:
    """Compare fastest, sunniest, shaded and seasonally balanced feasible walks."""
    return envelope(cached(compare, walk), scene=walk)


@api.post("/thermal/grid", tags=["Thermal"])
def thermal_grid(request: GridRequest) -> Reply[Grid]:
    """Sample outdoor cell centres for the selected day and next 30 minutes."""
    return envelope(cached(grid, request), scene=request.scene, warnings=ASSUMPTIONS)


@api.post("/thermal/point", tags=["Thermal"])
def thermal_point(request: PointRequest) -> Reply[PointResult]:
    """Inspect outdoor daylight, the next sampled state change and a nearby comparison."""
    return envelope(cached(inspect_point, request), scene=request.scene, warnings=ASSUMPTIONS)


@api.post("/thermal/discover", tags=["Thermal"])
def thermal_places(request: Discover) -> Reply[Places]:
    """Rank mapped, walkable public seats and park points by confirmed sunlight."""
    return envelope(cached(discover, request), scene=request.scene, warnings=ASSUMPTIONS)


@api.post("/lens/estimate", tags=["Lens"])
def estimate_time(request: LensInput) -> Reply[LensResult]:
    """Recover all plausible daylight windows from ground measurements. No photos."""
    result = estimate(request)
    start = datetime.combine(request.date, time.min, LOCAL)
    return envelope(
        result, start, warnings=["Reference time is the start of the local search date."]
    )


@api.post("/simulation/run", tags=["Twin"])
def run_simulation(request: SimulationRequest) -> Reply[Simulation]:
    """Study the walk, ground point and total shaded area for one edited scene."""
    return envelope(cached(simulate, request), scene=request.walk, warnings=ASSUMPTIONS)


@api.post("/simulation/compare", tags=["Twin"])
def compare_simulation(request: SimulationRequest) -> Reply[Study]:
    """Compare the original walk and re-optimised walk with and without the virtual buildings."""
    return envelope(cached(study, request), scene=request.walk, warnings=ASSUMPTIONS)


@api.post("/simulation/winterverse", tags=["Twin"])
def simulate_winter(request: WinterRequest) -> Reply[WinterReport]:
    """Run three matched 24-hour simulated heat, electricity, shelter and traffic studies."""
    return envelope(cached(winterverse, request), scene=request.walk, warnings=[NOTICE])


api.include_router(scenarios)
app.include_router(api)
logging.getLogger("mangum.http").setLevel(logging.WARNING)


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Provide a current loop only for synchronous Lambda invocations.

    Mangum runs ASGI on that loop. Close it after each invocation while reusing
    the app, the versioned geometry and the bounded pure-calculation caches.
    """
    with asyncio.Runner():
        return Mangum(app, lifespan="off")(event, context)
