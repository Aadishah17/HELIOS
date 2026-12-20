"""Strict external types. GeoJSON coordinates are longitude then latitude."""

from __future__ import annotations

from datetime import date as CalendarDay
from datetime import datetime
from typing import Annotated, Any, Literal, Self
from zoneinfo import ZoneInfo

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictFloat,
    StrictInt,
    field_validator,
    model_validator,
)
from pydantic.alias_generators import to_camel

from .geo import ZONE

LOCAL = ZoneInfo(ZONE)
type Coord = tuple[
    Annotated[StrictFloat, Field(ge=-180, le=180)], Annotated[StrictFloat, Field(ge=-90, le=90)]
]
type Pair = tuple[StrictFloat, StrictFloat]
type BBox = tuple[float, float, float, float]
type Percent = Annotated[StrictFloat, Field(ge=0, le=100)]
type Bearing = Annotated[StrictFloat, Field(ge=0, le=360)]
type Preference = Literal["fastest", "sunniest", "shaded", "balanced"]
type State = Literal["sun", "shade", "unknown", "night"]
type Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")]
type Token = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{43}$")]


class Wire(BaseModel):
    """Serialize only the documented camelCase keys and disallow non-finite numbers."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        validate_by_name=True,
        validate_by_alias=True,
        extra="forbid",
        allow_inf_nan=False,
        serialize_by_alias=True,
        frozen=True,
    )


class Problem(Exception):
    """Only actionable text without the submitted value is safe to return."""

    def __init__(self, code: str, message: str, status: int = 422) -> None:
        self.code, self.message, self.status = code, message, status
        super().__init__(message)


class ErrorDetail(Wire):
    code: str
    message: str
    request_id: str


class Error(Wire):
    error: ErrorDetail


class Meta(Wire):
    schema_version: str
    scenario_version: int
    dataset_version: str
    model_version: str
    units: dict[str, str]
    instant_utc: AwareDatetime
    zone: str
    source: Literal["local", "aws"]
    calculation_id: str
    warnings: list[str]
    generated_at: AwareDatetime
    cache_hit: bool


class Reply[T](Wire):
    meta: Meta
    data: T


class Health(Wire):
    status: Literal["ok"] = "ok"


class Place(Wire):
    id: str
    name: str
    point: Coord
    kind: str


class Edit(Wire):
    id: Identifier
    center: Coord
    width_m: StrictFloat = Field(ge=3, le=80)
    length_m: StrictFloat = Field(ge=3, le=80)
    height_m: StrictFloat = Field(ge=1, le=200)
    rotation_deg: Bearing


class Weather(Wire):
    cloud_pct: Percent
    wind_mps: StrictFloat = Field(ge=0, le=40)
    humidity_pct: Percent
    air_c: StrictFloat = Field(ge=-20, le=60)
    fog_pct: Percent


class Scene(Wire):
    area_id: Identifier
    dataset_version: Identifier
    departure: AwareDatetime
    zone: Literal["Asia/Kolkata"]
    edits: tuple[Edit, ...] = Field(max_length=3)
    weather: Weather

    @field_validator("departure", mode="before")
    @classmethod
    def iso_time(cls, value: Any) -> Any:
        if not isinstance(value, datetime) and (not isinstance(value, str) or "T" not in value):
            raise ValueError("Use an ISO date and time with a UTC offset.")
        return value

    @field_validator("departure")
    @classmethod
    def as_local(cls, dt: datetime) -> datetime:
        if not 1999 <= dt.year <= 2101:
            raise ValueError("Date outside the supported range.")
        dt = dt.astimezone(LOCAL)
        if not 2000 <= dt.year <= 2100:
            raise ValueError("Date outside the supported range.")
        return dt

    @field_validator("edits")
    @classmethod
    def unique_ids(cls, edits: tuple[Edit, ...]) -> tuple[Edit, ...]:
        if len({e.id for e in edits}) != len(edits):
            raise ValueError("Use a distinct identifier for each virtual building.")
        return edits


class Detour(Wire):
    unit: Literal["minutes", "percent"]
    value: Percent

    @model_validator(mode="after")
    def max_minutes(self) -> Self:
        if self.unit == "minutes" and self.value > 15:
            raise ValueError("Select at most 15 extra minutes.")
        return self


type WeatherScenario = Literal["clear", "fog"]


class WinterWalk(Wire):
    weather_scenario: WeatherScenario = "clear"


class Walk(Scene):
    origin: Coord
    destination: Coord
    speed_mps: StrictFloat = Field(ge=0.6, le=2.5)
    preference: Preference
    detour: Detour
    spacing_m: StrictFloat = Field(ge=2, le=20)
    winter_walk: WinterWalk | None = Field(default=None, exclude_if=lambda value: value is None)


class Area(Wire):
    area_id: str
    name: str
    city: str
    center: Coord
    bounds: BBox
    zone: str
    dataset_version: str
    places: list[Place]
    demo: Walk
    parcel: Edit
    inspection: Coord
    attribution: str
    estimated_pct: float
    routing_available: bool | None = Field(default=None, exclude_if=lambda value: value is None)
    coverage_note: str | None = Field(default=None, exclude_if=lambda value: value is None)


class Locations(Wire):
    areas: list[Area]


class DelhiIndex(Wire):
    version: str
    bounds: BBox
    boundary: list[list[Coord]]
    places: list[Place]


class DelhiWalk(Wire):
    origin: Coord
    destination: Coord
    speed_mps: StrictFloat = Field(ge=0.6, le=2.5)


class DelhiRoute(Wire):
    line: list[Coord]
    distance_m: float
    duration_seconds: float
    origin_snap_m: float
    destination_snap_m: float


class Line(Wire):
    type: Literal["LineString"] = "LineString"
    coordinates: list[Coord]


class Polygon(Wire):
    type: Literal["Polygon"] = "Polygon"
    coordinates: list[list[Coord]]


class GeoPoint(Wire):
    type: Literal["Point"] = "Point"
    coordinates: Coord


class Feature[G, P](Wire):
    type: Literal["Feature"] = "Feature"
    geometry: G
    properties: P


class Collection[G, P](Wire):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[Feature[G, P]]


class BuildingProperties(Wire):
    id: str
    name: str
    height_m: float
    levels: float | None
    source: Literal["recorded", "levels", "category", "fallback"]
    kind: str


class NetworkProperties(Wire):
    id: str
    name: str
    kind: str
    walkable: bool


class Buildings(Collection[Polygon, BuildingProperties]):
    pass


class Network(Collection[Line | Polygon | GeoPoint, NetworkProperties]):
    pass


class Sun(Wire):
    azimuth_deg: float
    elevation_deg: float
    vector: tuple[float, float, float]
    sunrise: AwareDatetime
    sunset: AwareDatetime
    solar_noon: AwareDatetime
    daylight_seconds: float
    daylight: bool
    shadow_bearing_deg: float | None
    length_multiplier: float | None


class Sample(Wire):
    time: AwareDatetime
    azimuth_deg: float
    elevation_deg: float


class Profile(Wire):
    samples: list[Sample]


class Shadows(Wire):
    solar: Sun
    polygons: Collection[Polygon, dict[str, str]]
    shaded_area_m2: float


class ShadowChange(Wire):
    before: Shadows
    after: Shadows


class Segment(Wire):
    from_: Coord = Field(alias="from")
    to: Coord
    state: State
    duration_seconds: float
    distance_m: float
    street: str


class Route(Wire):
    id: str
    preference: Preference
    distance_m: float
    duration_seconds: float
    sun_seconds: float
    shade_seconds: float
    unknown_seconds: float
    night_seconds: float = 0.0
    sun_pct: float
    added_seconds: float
    gained_sun_seconds: float
    geometry: Line
    segments: list[Segment]


class WinterDecision(Wire):
    weather_scenario: WeatherScenario
    fastest_route_id: str
    sunnier_route_id: str | None
    recommended_route_id: str
    reason_code: Literal[
        "SUN_GAIN", "FOG", "NIGHT", "NO_ALTERNATIVE", "SAME_PATH", "NO_GAIN", "INCOMPLETE"
    ]
    reason: str
    coverage_warnings: list[str]


class Comparison(Wire):
    routes: list[Route]
    recommended: Preference
    candidate_count: int
    budget_seconds: float
    daylight: bool
    explanation: str
    winter_walk: WinterDecision | None = Field(default=None, exclude_if=lambda value: value is None)


class PointRequest(Wire):
    scene: Scene
    point: Coord


class GridRequest(Wire):
    scene: Scene
    resolution: StrictInt = Field(default=20, ge=6, le=32)


class Discover(Wire):
    scene: Scene
    sort: Literal["next", "daily"] = "next"


class PointSample(Wire):
    time: AwareDatetime
    state: State


class Cell(Wire):
    point: Coord
    state: State
    daily_sun_minutes: float
    next_sun_minutes: float
    shade_pct: float
    comfort: float
    cloud_adjusted_minutes: float
    next_transition: AwareDatetime | None


class Neighbor(Wire):
    point: Coord
    daily_sun_minutes: float


class PointResult(Cell):
    timeline: list[PointSample]
    nearby: Neighbor | None


class Grid(Wire):
    cells: list[Cell]
    bounds: BBox
    resolution: int


class Recommendation(Place):
    next_sun_minutes: float
    daily_sun_minutes: float
    state: State


class Places(Wire):
    places: list[Recommendation]


class SimulationRequest(Wire):
    walk: Walk
    point: Coord


class Simulation(Wire):
    comparison: Comparison
    point: PointResult
    shaded_area_m2: float


class Study(Wire):
    before: Simulation
    after: Simulation
    fixed_before: Route
    fixed_after: Route


class Control(Wire):
    pixel: Pair
    ground: Pair

    @model_validator(mode="after")
    def within_mat(self) -> Self:
        if min(self.pixel) < 0 or max(self.pixel) > 32768 or max(map(abs, self.ground)) > 2000:
            raise ValueError("Check the image and ground coordinates.")
        return self


class Calibration(Wire):
    base: Pair
    tip: Pair
    top: Pair | None = None
    controls: tuple[Control, ...] = Field(min_length=4, max_length=12)
    check: Control | None = None
    north_deg: Bearing | None = None

    @model_validator(mode="after")
    def photo(self) -> Self:
        for p in (self.base, self.tip, self.top):
            if p and (min(p) < 0 or max(p) > 32768):
                raise ValueError("Image coordinates must be within 32768 pixels.")
        return self


class LensInput(Wire):
    location: Coord
    date: CalendarDay
    end_date: CalendarDay | None = None
    zone: Literal["Asia/Kolkata"]
    height_m: StrictFloat = Field(ge=0.02, le=300)
    uncertainty_m: StrictFloat = Field(ge=0, le=10)
    bearing_tolerance_deg: StrictFloat = Field(ge=0.1, le=90)
    length_m: StrictFloat | None = Field(default=None, ge=0.02, le=1000)
    bearing_deg: Bearing | None = None
    calibration: Calibration | None = None

    @field_validator("date", "end_date", mode="before")
    @classmethod
    def calendar_day(cls, value: Any) -> Any:
        from datetime import date as day

        if value is None or type(value) is day:
            return value
        if not isinstance(value, str) or len(value) != 10 or value[4] != "-" or value[7] != "-":
            raise ValueError("Use a calendar date in YYYY-MM-DD form.")
        return value

    @model_validator(mode="after")
    def complete(self) -> Self:
        if self.calibration:
            if self.length_m is not None or self.bearing_deg is not None:
                raise ValueError("Provide a ground calibration or physical measurements.")
        elif self.length_m is None:
            raise ValueError("Measure the ground length or calibrate the image.")
        lon, lat = self.location
        if not (68 <= lon <= 98 and 6 <= lat <= 38):
            raise ValueError("Use an Indian location in the supported bounds.")
        end = self.end_date or self.date
        if not 2000 <= self.date.year <= end.year <= 2100 or not 0 <= (end - self.date).days <= 6:
            raise ValueError("Search at most seven consecutive days between 2000 and 2100.")
        return self


class Candidate(Wire):
    start: AwareDatetime
    end: AwareDatetime
    time: AwareDatetime
    shadow_bearing_deg: Bearing
    elevation_deg: float = Field(ge=0, le=90)
    altitude_residual_deg: float = Field(ge=0, le=90)
    bearing_residual_deg: float | None = Field(ge=0, le=180)


class LensResult(Wire):
    altitude_deg: float
    length_m: float
    bearing_deg: float | None
    reprojection_error_px: float | None
    check_error_m: float | None
    candidates: list[Candidate]
    in_area: bool
    explanation: str


class Selection(Wire):
    input: LensInput
    candidate: Candidate


class Camera(Wire):
    center: Coord
    zoom: StrictFloat = Field(ge=10, le=22)
    pitch: StrictFloat = Field(ge=0, le=85)
    bearing: StrictFloat = Field(ge=-360, le=360)


class WinterInputs(Wire):
    """Assumptions for a stylised service area. These are editable scenario values."""

    baseline_c: StrictFloat = Field(default=15, ge=-20, le=60)
    setpoint_c: StrictFloat = Field(default=20, ge=10, le=28)
    duration_hours: StrictInt = Field(default=12, ge=1, le=24)
    base_power_kw: StrictFloat = Field(default=420, ge=0, le=100_000)
    grid_limit_kw: StrictFloat = Field(default=900, ge=0, le=200_000)
    heat_loss_kw_per_k: StrictFloat = Field(default=68, ge=0, le=5000)
    cop: StrictFloat = Field(default=2.2, ge=1, le=6)
    shelter_capacity: StrictInt = Field(default=180, ge=1, le=100_000)
    initial_occupancy: StrictInt = Field(default=76, ge=0, le=100_000)
    normal_requests_per_hour: StrictFloat = Field(default=7, ge=0, le=10_000)
    clear_trip_minutes: StrictFloat = Field(default=22, ge=1, le=60)
    trips_per_hour: StrictInt = Field(default=600, ge=0, le=100_000)

    @model_validator(mode="after")
    def within_capacity(self) -> Self:
        if self.initial_occupancy > self.shelter_capacity:
            raise ValueError("Initial occupancy cannot exceed shelter capacity.")
        return self


class WinterRequest(SimulationRequest):
    winter: WinterInputs


class WinterHour(Wire):
    time: AwareDatetime
    air_c: float
    fog_pct: float
    facade_sun_pct: float
    solar_gain_kwh: float
    heat_demand_kwh: float
    delivered_heat_kwh: float
    unmet_heat_kwh: float
    electricity_kwh: float
    base_electricity_kwh: float
    heating_electricity_kwh: float
    shortfall_kwh: float
    requests: float
    arrivals: float
    departures: float
    occupancy: float
    waiting: float
    in_transit: float
    delay_minutes: float
    vehicle_delay_hours: float
    capacity_hit: bool


class WinterTotals(Wire):
    heat_demand_kwh: float
    delivered_heat_kwh: float
    unmet_heat_kwh: float
    solar_gain_kwh: float
    electricity_kwh: float
    base_electricity_kwh: float
    heating_electricity_kwh: float
    peak_kw: float
    shortfall_kwh: float
    requests: float
    peak_occupancy: float
    peak_waiting: float
    max_delay_minutes: float
    vehicle_delay_hours: float
    constrained_hours: int


class WinterRun(Wire):
    hours: list[WinterHour]
    totals: WinterTotals


class ParkExposure(Wire):
    name: str
    sample_count: int
    before_minutes: float
    after_minutes: float


class WinterReport(Wire):
    model_version: str
    simulated: Literal[True] = True
    settings: WinterInputs
    baseline: WinterRun
    weather_only: WinterRun
    scenario: WinterRun
    facade_count: int
    park_count: int
    park_changes: list[ParkExposure]
    park_sun_minutes_before: float
    park_sun_minutes_after: float
    point_comfort: float
    route_id: str
    route_comfort: float
    route_adjusted_sun_seconds: float
    explanation: str
    assumptions: list[str]


class SnapshotInput(SimulationRequest):
    winter: WinterInputs | None = Field(default=None, exclude_if=lambda value: value is None)
    layer: Literal[
        "explore",
        "route",
        "twin",
        "lens",
        "direct",
        "shade",
        "daily",
        "comfort",
        "winter",
        "summer",
    ]
    camera: Camera
    lens: Selection | None


class Snapshot(Wire):
    winterverse: WinterReport | None = Field(default=None, exclude_if=lambda value: value is None)
    id: str
    scenario: SnapshotInput
    comparison: Comparison
    model_version: str
    dataset_version: str
    scenario_version: int
    created_at: AwareDatetime


class Saved(Wire):
    snapshot: Snapshot
    owner_key: Token


class ShareRequest(Wire):
    ttl_minutes: StrictInt = Field(default=60, ge=1, le=1440)
    include_location: bool = Field(default=False, strict=True)


class Share(Wire):
    share_id: str
    token: Token
    url: str
    expires_at: AwareDatetime


class Resolve(Wire):
    token: Token
