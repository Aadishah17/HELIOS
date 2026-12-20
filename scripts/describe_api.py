"""Build or check the supplementary HELIOS OpenAPI guide without changing the wire contract."""

from __future__ import annotations

import argparse
import json
import os
from copy import deepcopy
from pathlib import Path
from typing import Any

from helios import MODEL_VERSION, SCHEMA_VERSION, models
from jsonschema import Draft202012Validator  # type: ignore[import-untyped]
from openapi_spec_validator import validate

type Json = dict[str, Any]
ROOT = Path(__file__).resolve().parents[1]
CONTRACTS = ROOT / "contracts"
OUT = ROOT / "docs/evidence/api"
TARGET = OUT / "reference.json"
API = "/api/v1/"
JSON = "application/json"

# Only these five anonymous, read-only operations lack public captures in contracts/fixtures.
CAPTURES = {
    "GET health": "health",
    "POST solar/day-profile": "profile",
    "POST shadows/compare": "shadow-change",
    "POST routes/calculate": "route",
    "POST simulation/run": "simulation",
}
FIXTURES = {
    "GET locations": ("locations",),
    "GET geography/buildings": ("buildings",),
    "GET geography/network": ("network",),
    "POST solar/position": ("solar",),
    "POST shadows/calculate": ("shadows",),
    "POST routes/compare": ("routes",),
    "POST thermal/grid": ("thermal",),
    "POST thermal/point": ("point",),
    "POST thermal/discover": ("discover",),
    "POST lens/estimate": ("lens",),
    "POST simulation/compare": ("study",),
    "POST simulation/winterverse": ("winterverse", "cold-wave"),
    **{key: (name,) for key, name in CAPTURES.items()},
}

NOTES = {
    "GET geography/delhi": "Search the named features and display the Delhi NCT boundary. "
    "To study a point, round longitude and latitude individually to thousandths of a degree "
    "and pass areaId=delhi-LON-LAT to locations, geography/network and geography/buildings.",
    "POST routes/delhi": "Plan a distance-only preview on connected streets within the territory. "
    "The snap offsets are excluded from distance. Verify real foot access, especially at crossings "
    "and bridges. Open a local window for shadow and comfort calculations.",
    "GET health": "Check data readiness first. A 503 can indicate a missing or invalid map.",
    "GET locations": "Start with data.areas[0].demo. Preserve its datasetVersion and zone. "
    "Use parcel and inspection from the same area for the skyline study.",
    "GET geography/buildings": "Read data.features as WGS84 polygons. Keep inner rings. "
    "Render heightM in metres and show source and attribution. Buffer buildings can cast shadows into the core.",
    "GET geography/network": "Inspect geometry.type and properties.kind before rendering. "
    "A mapped street may be context only. Request a route to establish connectivity.",
    "POST solar/position": "Use the Sun vector in east, north, up order. A nonpositive elevation "
    "gives no geometric daylight and null shadow bearing and length multiplier.",
    "POST solar/day-profile": "The 144 samples run from 00:00 through 23:50 on the local "
    "calendar day containing departure. Use position for an exact instant.",
    "POST shadows/calculate": "Read polygons for drawing and shadedAreaM2 for analysis. "
    "Existing footprints are removed from the shaded ground. Night returns no shadow polygons.",
    "POST shadows/compare": "The before calculation clears edits. The after calculation uses "
    "the submitted edits at the same instant. Intersections with parks or benches are rejected.",
    "POST routes/calculate": "Send a Walk, including the preference. Night falls back to the "
    "fastest path. Use routes/compare to examine alternatives within the same cap.",
    "POST routes/compare": "Match recommended to routes[].preference. Multiple preferences may "
    "produce the same ID. Use addedSeconds and gainedSunSeconds to compare with the fastest route. "
    "An increase in sun includes extra time outdoors. Bounded searches can miss alternatives. "
    "Send winterWalk as {} for Clear or set winterWalk.weatherScenario to fog. The smaller of "
    "the requested detour and 180 seconds applies. Fog leaves clear-sky routes unchanged. "
    "Omitting winterWalk preserves the regular preference and detour.",
    "POST thermal/grid": "Use resolution 6 to 32. Building interiors are omitted, so cells can "
    "be sparse. Match them by point and use the returned bounds.",
    "POST thermal/point": "Choose an outdoor point. Display nextTransition only if present. "
    "The 10-minute daily bins and 2-minute near-term bins give approximate transitions.",
    "POST thermal/discover": "Sort by next for the upcoming 30 minutes or daily for the local "
    "day. Supply a chosen place point as the Walk destination and check for a route.",
    "POST lens/estimate": "Submit a measured length with optional true bearing, or ground controls. "
    "Inspect every candidate. An empty list is a valid no-match result. The envelope instant is "
    "the start of the first local date. Set the walk departure from a selected candidate time.",
    "POST simulation/run": "Use a walk with the requested edits and a separate outdoor point. "
    "The result combines the walk comparison, point exposure and total shaded ground area.",
    "POST simulation/compare": "Compare fixedBefore and fixedAfter to isolate new shade along "
    "the same path. Show the separately re-selected walk from after.comparison.",
    "POST simulation/winterverse": "Send winter as an object, empty for defaults. Compare baseline "
    "to weatherOnly for weather effects and weatherOnly to scenario for skyline effects. "
    "All 24 hourly values and totals are simulated.",
    "POST scenarios": "Creates a new record on each call. Persist the one-time ownerKey securely. "
    "A null lens clears the selection. If selected, preserve the exact Lens candidate and time. "
    "New saves include a Winterverse report even when settings are omitted.",
    "GET scenarios/{id}": "Supply the original owner's bearer credential. Retain the frozen "
    "comparison until the user explicitly asks to recalculate. A stale version can return 409.",
    "DELETE scenarios/{id}": "Confirm deletion with the owner first. Success has no body. "
    "Associated reader links stop resolving even when cleanup is delayed.",
    "POST scenarios/{id}/shares": "Use the parent owner credential. Review all location and "
    "Lens fields before consent. includeLocation is a consent gate, not a redaction operation. "
    "The link expires no later than its parent. Keep shareId for revocation.",
    "POST shares/resolve": "Read the fragment locally and send only its value as the JSON token "
    "field. Never place it in the path, query, Authorization header or logs. No credential "
    "example is embedded. The response gives read-only access to the frozen result.",
    "DELETE shares/{shareId}": "Use the non-secret revocation handle and the parent owner "
    "credential. Other links and the parent remain usable. Success has no body.",
}

SCHEMAS = {
    "DelhiIndex": "Delhi NCT place index and simplified display boundary with closed outer rings.",
    "DelhiWalk": "Two territory points and walking speed for a citywide preview.",
    "DelhiRoute": "Mapped street preview with estimated walk time and uncounted endpoint gaps.",
    "WeatherScenario": "Clear-sky comparison or simulated fog. Neither is a forecast.",
    "WinterWalk": "Opt in to a maximum three-minute detour. Omitted weatherScenario means clear.",
    "WinterDecision": "Weather policy for the fastest and highest-ranked sunny paths. Exposure remains clear-sky.",
    "Area": "One supported district with its current map revision and public demo inputs.",
    "BBox": "West, south, east, north in WGS84 degrees.",
    "Bearing": "Degrees clockwise from true north, with 360 equivalent to zero.",
    "BuildingProperties": "Height provenance is recorded, estimated from levels, category or fallback.",
    "Buildings": "Attributed GeoJSON footprints including the shadow buffer.",
    "Calibration": "Four to twelve non-collinear ground correspondences. Keep a check point separate.",
    "Camera": "Map view for restoring a snapshot. The centre must be inside the study area.",
    "Candidate": "One feasible local time window with a representative instant and angular residuals.",
    "Cell": "Outdoor sample at the current instant, local day and upcoming 30-minute window.",
    "Comparison": "Feasible route choices in preference order, with fastest first.",
    "Control": "A point in decoded image pixels paired with its measured ground position in metres.",
    "Coord": "WGS84 [longitude, latitude] decimal degrees. Keep the order in every GeoJSON geometry.",
    "Detour": "Additional walking time capped at 15 minutes or 100% of the fastest duration.",
    "Discover": "Rank outdoor benches and park path points under the selected scene.",
    "Edit": "Opaque virtual rectangular prism. Keep clear of mapped buildings, public spaces and paths.",
    "Error": "Application error envelope. Use the status and code together to choose recovery.",
    "ErrorDetail": "A stable code, user-facing guidance and a request identifier for diagnostics.",
    "GeoPoint": "GeoJSON Point at a mapped public coordinate.",
    "Grid": "Outdoor samples only. Building interiors leave gaps in the nominal square grid.",
    "GridRequest": "Choose the number of cells along each side of the district.",
    "Health": "Service and versioned map readiness. Storage and cloud deployment require separate checks.",
    "Identifier": "Short identifier limited to ASCII letters, digits, underscores and hyphens.",
    "LensInput": "One to seven inclusive local days. Supply a length or calibration, never both.",
    "LensResult": "Plausible geometric solutions and calibration diagnostics. No match is an empty list.",
    "Line": "Ordered WGS84 GeoJSON LineString.",
    "Locations": "Available areas and their public walk, parcel, inspection point and place list.",
    "Meta": "Per-request provenance and model warnings. Keep this with a displayed result.",
    "Neighbor": "One nearby outdoor comparison point for the same day.",
    "Network": "Bounded street and park context, including features unavailable to walkers.",
    "NetworkProperties": "Map labels and access hints. A route requires connected walking nodes.",
    "Pair": "Ordered [x, y] in pixels or metres as specified by the containing field.",
    "ParkExposure": "Mean simulated direct-sun minutes across sampled outdoor points in one park.",
    "Percent": "Percentage on a 0 to 100 scale.",
    "Place": "Named public coordinate. A place can use a nearby path entrance.",
    "Places": "Ranked public points, possibly empty. Verify the route separately.",
    "PointRequest": "An outdoor coordinate and the scene to evaluate.",
    "PointResult": "Exposure and relative comfort for a point, with local-day samples.",
    "PointSample": "Sampled direct-sun state at a local instant.",
    "Polygon": "GeoJSON polygon. The first closed ring is exterior and subsequent rings are holes.",
    "Preference": "Optimise duration, fraction in sun, fraction in shade or a seasonal travel cost.",
    "Profile": "Solar samples for the complete local calendar day in increasing time order.",
    "Recommendation": "A public bench or park path point with modelled exposure.",
    "Resolve": "One reader capability from the URL fragment. Send only over a trusted connection.",
    "Route": "Ordered walk and exposure totals. A stable route ID identifies the path on this dataset.",
    "Sample": "Geometric solar position in degrees at a local instant.",
    "Saved": "New immutable snapshot plus its private owner credential, returned only at creation.",
    "Scene": "District, map version, local time, optional virtual buildings and assumed weather.",
    "Segment": "A sampled step along the walk. Exposure is evaluated at estimated midpoint arrival.",
    "Selection": "Unrounded Lens input and selected result, rechecked by the service when saving.",
    "ShadowChange": "Matched ground shadows before and after applying edits.",
    "Shadows": "Union of clipped, outdoor ground shadows with solar geometry at the same instant.",
    "Share": "New reader capability, expiry and a separate non-secret revocation handle.",
    "ShareRequest": "Consent for the complete saved scene and requested lifetime in minutes.",
    "Simulation": "One walk comparison, inspected outdoor point and shaded ground area.",
    "SimulationRequest": "Walk and point evaluated together at the same local instant.",
    "Snapshot": "Immutable, version-checked inputs and server-computed results.",
    "SnapshotInput": "Scene, view and selected measurements. Omitted winter settings use defaults.",
    "State": "Direct sun, confirmed shade, uncertain map coverage or geometric night.",
    "Study": "Matched simulations with the baseline walk also measured after the edit.",
    "Sun": "Geometric angles and daylight information. Rise and set use apparent horizon events.",
    "Token": "Private 43-character unpadded base64url value. Owner and reader capabilities differ.",
    "Walk": "A scene plus pedestrian endpoints, pace, sampling interval, objective and extra-time cap.",
    "Weather": "Illustrative atmospheric assumptions. Weather does not move geometric shadows.",
    "WinterHour": "One simulated hour of thermal energy, electricity, shelter movement and traffic.",
    "WinterInputs": "Illustrative assumptions. Initial occupancy cannot exceed shelter capacity.",
    "WinterReport": "Matched 24-hour simulations. Preserve the independent Winterverse model version.",
    "WinterRequest": "A walk, an outdoor point and a winter settings object.",
    "WinterRun": "Hourly simulated flows and totals, including peak capacity use.",
    "WinterTotals": "Energy totals and peak loads for one simulated 24-hour run.",
}

FIELDS = {
    "line": "Ordered longitude and latitude coordinates along the connected street network.",
    "routingAvailable": "False when a local walk cannot be established. Omitted on the pinned demo.",
    "coverageNote": "Coverage limits for the current window, including estimated heights.",
    "version": "City index release. Each detailed window has a separate datasetVersion.",
    "boundary": "Closed exterior rings of the Delhi NCT in longitude, latitude order.",
    "originSnapM": "Distance in metres from the chosen start to the mapped street.",
    "destinationSnapM": "Distance in metres from the chosen end to the mapped street.",
    "winterWalk": "Optional Winter Walk inputs or the matching decision in a comparison.",
    "weatherScenario": "Only the recommendation changes in simulated fog.",
    "fastestRouteId": "Baseline ID in routes.",
    "sunnierRouteId": "Distinct positive-gain option in routes, or null.",
    "recommendedRouteId": "ID of the walk selected by the server.",
    "reasonCode": "Stable explanation code for this decision.",
    "reason": "Plain-language recommendation explanation.",
    "coverageWarnings": "Uncertainty about ray coverage or bounded route search.",
    "areas": "Currently one bounded study area, Connaught Place in New Delhi.",
    "city": "Display city name for the study area.",
    "center": "WGS84 centre in longitude, latitude order.",
    "bounds": "Core rectangle in west, south, east, north order.",
    "places": "Search or display these points locally, preserving their IDs.",
    "demo": "Ready-to-submit public Walk for this dataset version.",
    "parcel": "Public virtual tower preset. Add to edits to compare skyline effects.",
    "inspection": "Outdoor demo point that changes exposure under the preset tower.",
    "attribution": "Keep the OpenStreetMap credit visible with rendered geography.",
    "estimatedPct": "Percentage of core footprints without a recorded height.",
    "id": "Identifier within the containing collection.",
    "name": "Display label, possibly empty for unnamed geographic features.",
    "kind": "Feature or place category. Use this alongside the geometry type.",
    "heightM": "Vertical height above level ground in metres.",
    "lengthM": "Horizontal length in metres.",
    "widthM": "Footprint width in metres before rotation.",
    "rotationDeg": "Clockwise rotation of the footprint on the local east-north plane.",
    "levels": "Usable mapped floor count, or null if unavailable.",
    "type": "GeoJSON type discriminator.",
    "features": "GeoJSON features in the bounded dataset.",
    "geometry": "WGS84 GeoJSON geometry with longitude first.",
    "coordinates": "Ordered coordinate pairs or rings according to geometry type.",
    "properties": "Feature metadata for labelling and styling.",
    "walkable": "Candidate for pedestrian use. Connectivity still depends on the endpoints.",
    "base": "Object-ground contact in original image pixels.",
    "tip": "Shadow tip in original image pixels.",
    "top": "Object top in image pixels for annotation. Height is supplied in metres.",
    "controls": "Surround the object and shadow with well-spread ground controls.",
    "pixel": "Image [x, y] measured from the decoded image origin.",
    "ground": "Corresponding [x, y] in metres in the calibrated ground plane.",
    "zoom": "Map camera zoom level.",
    "pitch": "Camera tilt in degrees from the overhead view.",
    "bearing": "Map camera rotation in degrees.",
    "start": "Beginning of the plausible local time window.",
    "end": "End of the plausible local time window.",
    "time": "Offset-aware local instant. Preserve all returned precision.",
    "elevationDeg": "Geometric solar elevation above the horizon in degrees.",
    "azimuthDeg": "Solar direction clockwise from true north in degrees.",
    "shadowBearingDeg": "Direction from object base towards shadow tip. Null at night.",
    "altitudeResidualDeg": "Absolute angular error against the measured altitude.",
    "bearingResidualDeg": "Circular angular error, or null without a measured bearing.",
    "point": "WGS84 outdoor coordinate in longitude, latitude order.",
    "state": "Direct sun, shade, night or unresolved coverage at this sample.",
    "routes": "Fastest first, followed by available preference choices.",
    "daylight": "True when the geometric Sun is above the horizon at departure.",
    "explanation": "Display interpretation and limitations alongside numeric results.",
    "unit": "Minutes of extra walking or percent of fastest duration.",
    "value": "Allowed detour, up to 15 minutes or 100 percent.",
    "scene": "Area, version, instant, edits and weather assumptions.",
    "sort": "Rank by the upcoming half hour or the local day.",
    "error": "Application failure and trace information.",
    "code": "Machine-readable identifier. Do not parse the human message.",
    "message": "Recovery guidance for the current problem.",
    "cells": "Outdoor grid centres. Missing cells must not be interpreted as shade.",
    "resolution": "Nominal sample count along each axis.",
    "status": "Readiness status for the service and map.",
    "location": "Measurement location. Lens accepts longitude 68 to 98 and latitude 6 to 38.",
    "date": "First local date in YYYY-MM-DD form.",
    "endDate": "Inclusive last date, at most six days after the first.",
    "bearingDeg": "True shadow bearing in degrees. Omit when unknown.",
    "calibration": "Image controls instead of physical shadow length and bearing.",
    "altitudeDeg": "Solar elevation inferred from vertical height and ground shadow length.",
    "candidates": "Plausible windows. Ask the user to select one when ambiguous.",
    "sampleCount": "Number of sampled exterior positions in the park.",
    "beforeMinutes": "Average simulated sun minutes before edits across this park.",
    "afterMinutes": "Average simulated sun minutes after edits across this park.",
    "timeline": "Direct-sun samples at local-day bin midpoints.",
    "nearby": "A neighbouring outdoor comparison, or null if none is available.",
    "samples": "Local solar positions every ten minutes starting at midnight.",
    "distanceM": "Projected walking distance in metres.",
    "durationSeconds": "Walking duration at the requested speed.",
    "sunSeconds": "Time classified as geometric direct sunlight, in seconds.",
    "shadeSeconds": "Confirmed building shade in seconds, excluding night and unknown coverage.",
    "snapshot": "Immutable inputs and server results. The owner secret is returned separately.",
    "from": "Segment start in traversal order.",
    "to": "Segment end in traversal order.",
    "street": "Mapped street name or fallback path type.",
    "input": "Original numeric Lens measurements, without a photograph.",
    "candidate": "Unmodified selected candidate. Use its time for walk.departure.",
    "before": "Original skyline at the submitted time.",
    "after": "Submitted skyline at the same time.",
    "solar": "Sun position used for the shadow projection.",
    "polygons": "Clipped outdoor shadow geometry for display.",
    "shadedAreaM2": "Area of the outdoor shadow union in square metres.",
    "comparison": "Route alternatives and the recommended preference for this walk.",
    "walk": "Complete walking request, including scene fields.",
    "winterverse": "Frozen hourly report, when available.",
    "scenario": "Normalised inputs stored with the immutable snapshot.",
    "winter": "Supply an empty object to use the study defaults.",
    "layer": "Client view to restore when opening the snapshot.",
    "camera": "Map view to restore, including the visible centre.",
    "lens": "Selected Lens result and measurements. Send null when absent.",
    "vector": "Unit direction toward the Sun in east, north, up order.",
    "sunrise": "Apparent sunrise on the local day.",
    "solarNoon": "Local time of solar noon.",
    "sunset": "Apparent sunset on the local day.",
    "daylightSeconds": "Elapsed seconds between apparent sunrise and sunset.",
    "lengthMultiplier": "Ground shadow metres per metre of vertical height, null at night.",
    "cloudPct": "Illustrative cloud cover. Reduces adjusted sun and simulated solar gains.",
    "windMps": "Wind speed in metres per second for comfort and heating assumptions.",
    "humidityPct": "Relative humidity for the comfort score.",
    "airC": "Assumed outdoor temperature in degrees Celsius.",
    "fogPct": "Scenario control for the traffic visibility proxy, independent of shadow geometry.",
    "facadeSunPct": "Estimated sunlit share of sampled facade width.",
    "solarGainKwh": "Heat credited to simulated sunlight in kWh.",
    "baseElectricityKwh": "Electrical energy supplied to non-heating demand in kWh.",
    "heatingElectricityKwh": "Electrical input to heating in kWh.",
    "shortfallKwh": "Unserved electrical demand, including the electrical equivalent of unmet heat.",
    "requests": "Expected new shelter requests. Fractions are permitted.",
    "arrivals": "Expected arrivals after simulated travel delay.",
    "departures": "Expected people leaving the shelter during the hour.",
    "occupancy": "Expected people inside after departures and admissions.",
    "waiting": "Expected people waiting for a place at the end of the hour.",
    "inTransit": "Expected people due to arrive in later hours.",
    "capacityHit": "True when the electricity limit leaves unserved load.",
    "baselineC": "Reference and recovery temperature in degrees Celsius.",
    "setpointC": "Assumed indoor target temperature in degrees Celsius.",
    "durationHours": "Duration of selected weather before recovery, within the 24-hour run.",
    "basePowerKw": "Nominal non-heating electrical load in kW before time-of-day adjustment.",
    "gridLimitKw": "Simulated supply ceiling in kW. Baseline demand has priority.",
    "heatLossKwPerK": "Aggregate heat loss in kW per kelvin of temperature difference.",
    "cop": "Ratio of delivered heat to electrical input.",
    "shelterCapacity": "Assumed shelter places, independent of electrical capacity.",
    "initialOccupancy": "People present at the start. Must fit the assumed shelter capacity.",
    "normalRequestsPerHour": "Base hourly shelter demand before cold and unmet heating effects.",
    "clearTripMinutes": "Reference vehicle journey time without fog.",
    "tripsPerHour": "Assumed vehicle trip count used to aggregate delay.",
    "settings": "Normalised values used in all three matched runs.",
    "facadeCount": "Number of exterior probes used in the facade calculation.",
    "parkCount": "Number of parks represented in the exposure comparison.",
    "parkChanges": "Mean sun minutes for individual sampled parks.",
    "parkSunMinutesBefore": "Mean of park-level sun minutes on the original skyline.",
    "parkSunMinutesAfter": "Mean of park-level sun minutes after the virtual edits.",
    "pointComfort": "Illustrative outdoor point preference score on a 0 to 100 scale.",
    "routeId": "ID of the recommended walk for this study.",
    "routeComfort": "Illustrative preference score using the walk's weather-adjusted sun fraction.",
    "assumptions": "Display these limitations with the simulated totals.",
    "hours": "Twenty-four consecutive simulated intervals starting at departure.",
    "totals": "Energy and demand sums together with peak loads and delays.",
    "peakKw": "Peak hourly mean electrical load supplied in kW.",
    "peakOccupancy": "Maximum simulated occupancy, including the initial state.",
    "peakWaiting": "Maximum simulated queue across the 24 intervals.",
    "maxDelayMinutes": "Largest per-vehicle travel delay in minutes.",
    "constrainedHours": "Hours during which some electricity demand goes unserved.",
    "meta": "Version, time, source, units and diagnostics for this response.",
    "data": "Typed result for this operation.",
    "areaId": "Use the areaId from locations.",
    "datasetVersion": "Exact map revision. Reload locations on a mismatch.",
    "schemaVersion": "Wire schema version, independent of the calculation model.",
    "scenarioVersion": "Saved record format revision.",
    "modelVersion": "Calculation algorithm version. WinterReport has its own model version.",
    "instantUtc": "Reference instant in UTC. Lens uses the first local midnight.",
    "zone": "IANA zone Asia/Kolkata. Supply the offset in date-time strings as well.",
    "generatedAt": "UTC generation time, retained for an observed server calculation cache hit.",
    "cacheHit": "True only for a measured hit in the server result cache.",
    "calculationId": "Per-request identifier, also in X-Calculation-ID.",
    "units": "General units. Explicit field suffixes take precedence, including sunSeconds.",
    "warnings": "Display coverage, model and assumption notices alongside the result.",
    "departure": "Offset-aware instant normalised to Asia/Kolkata for years 2000 through 2100.",
    "edits": "Up to three prisms with distinct IDs. An empty array uses the existing skyline.",
    "weather": "User-supplied conditions for thermal and winter simulations.",
    "origin": "Start within 40 m of a walking node.",
    "destination": "End near a distinct connected walking node.",
    "speedMps": "Constant walking speed in metres per second.",
    "spacingM": "Upper bound on each midpoint sampling interval in metres.",
    "detour": "Extra walking time allowed relative to the fastest route.",
    "preference": "Route objective. The same path can serve several objectives.",
    "recommended": "Find the route whose preference equals this value.",
    "candidateCount": "Distinct candidate paths evaluated, possibly bounded by a search limit.",
    "budgetSeconds": "Extra walking time allowed in seconds.",
    "addedSeconds": "Extra duration relative to the fastest route.",
    "gainedSunSeconds": "Sun seconds minus the fastest walk's sun seconds, including detour time.",
    "sunPct": "Direct-sun seconds divided by full walking time, as a percentage.",
    "unknownSeconds": "Time with uncertain shadow coverage. Excluded from direct sunlight.",
    "nightSeconds": "Time with solar elevation at or below zero.",
    "segments": "In travel order. Keep unrounded values to restore a frozen route.",
    "fixedBefore": "Original recommended walk in the original scene.",
    "fixedAfter": "Identical path and timing evaluated against the new skyline.",
    "dailySunMinutes": "Modelled direct sun for the local calendar day, using 10-minute bins.",
    "nextSunMinutes": "Direct sun in the next 30 minutes, using 2-minute bins.",
    "cloudAdjustedMinutes": "Near-term sun minutes reduced linearly by assumed cloud cover.",
    "shadePct": "Confirmed shade during the next 30 minutes, as a percentage.",
    "comfort": "Illustrative preference score from 0 to 100.",
    "nextTransition": "Approximate sampled change in exposure, or null if none is found.",
    "northDeg": "True bearing of positive ground Y. Omit when unknown.",
    "check": "Independent measured point excluded from fitting.",
    "checkErrorM": "Residual at the independent point in metres, if provided.",
    "reprojectionErrorPx": "Root-mean-square fitting residual in image pixels.",
    "uncertaintyM": "Absolute plus or minus tolerance in metres on height and shadow length.",
    "bearingToleranceDeg": "Allowed circular bearing error in degrees.",
    "inArea": "Whether the input location lies in the mapped Delhi core.",
    "ownerKey": "Private bearer credential returned once. Never put it in a link.",
    "token": "Read-only capability. Never log it or include it in a request URL.",
    "url": "HTTPS link with a private fragment. Handle the entire value as sensitive.",
    "shareId": "Non-secret revocation handle. Owner authentication is still required.",
    "includeLocation": "Explicit consent for non-demo points. False does not scrub fields.",
    "ttlMinutes": "Requested minutes, capped by the parent's remaining lifetime.",
    "expiresAt": "UTC cut-off enforced at read time.",
    "createdAt": "UTC save time. New snapshots expire seven days later.",
    "requestId": "Use this identifier for diagnosis without exposing the request payload.",
    "simulated": "Always true. Show an explicit simulation label.",
    "baseline": "Reference weather and no virtual buildings.",
    "weatherOnly": "Changed weather and no virtual buildings.",
    "heatDemandKwh": "Required thermal energy in kWh.",
    "deliveredHeatKwh": "Supplied thermal energy in kWh, after the electrical power limit.",
    "unmetHeatKwh": "Thermal energy demand that cannot be served, in kWh.",
    "electricityKwh": "Electrical energy supplied to baseline and heating loads, in kWh.",
    "delayMinutes": "Extra minutes per simulated vehicle journey.",
    "vehicleDelayHours": "Aggregate vehicle-hours lost across simulated journeys.",
    "routeAdjustedSunSeconds": "Weather-adjusted exposure, separate from geometric route sunlight.",
}

FIELD_OVERRIDES = {
    "Meta.source": "Local includes SAM emulation. AWS identifies a deployed invocation.",
    "BuildingProperties.source": "Recorded height, level estimate, category estimate or 9.6 m fallback.",
    "Simulation.point": "Full outdoor exposure result for the submitted point.",
    "Snapshot.id": "Non-secret save ID. Supply it in the owner path with a separate bearer credential.",
    "Route.id": "Stable identifier for this ordered path on the specified dataset.",
    "Edit.id": "Choose a distinct identifier for each virtual building.",
    "Candidate.time": "Use this exact instant as the saved walk departure.",
    "Candidate.shadowBearingDeg": "Predicted true shadow bearing at the representative instant.",
    "WinterReport.scenario": "Changed weather plus the submitted virtual buildings.",
}

ERRORS = {
    "400": "INVALID_JSON. Send one finite UTF-8 JSON object, with unique keys and nesting up to 16.",
    "401": "OWNER_REQUIRED. Supply the original owner bearer credential on protected operations.",
    "403": "NOT_OWNER. Use the credential issued for the parent snapshot.",
    "404": "MISSING_RECORD or HTTP_ERROR. Confirm the path and obtain a fresh link if needed.",
    "409": "DATASET_MISMATCH, VERSION_MISMATCH or REVISION_MISMATCH. Reload current inputs "
    "and ask before recalculating. RECORD_CHANGED, INVALID_LINK and SNAPSHOT_MISMATCH need a fresh copy.",
    "410": "EXPIRED. Ask the owner for a new link or a new save.",
    "413": "REQUEST_TOO_LARGE, RESPONSE_TOO_LARGE or SAVE_TOO_LARGE. Limit the body to 64 KiB, "
    "reduce grid size, shorten a walk or increase sample spacing.",
    "415": "UNSUPPORTED_MEDIA. POST accepts application/json. Keep photos on the device.",
    "422": "INVALID_INPUT or a domain error. Check the error code and correct the inputs before retrying.",
    "429": "RATE_LIMIT. Pause and respect Retry-After.",
    "500": "UNAVAILABLE. Record the request ID and check service readiness.",
    "503": "DATA_UNAVAILABLE, STORAGE_UNAVAILABLE, DATABASE_VERSION or LINK_CONFIGURATION. "
    "Respect Retry-After and check service configuration if failures persist.",
    "504": "TIMEOUT. Simplify the calculation before retrying. Check for prior writes first.",
}
HEADERS = {
    "X-Calculation-ID": ("Per-request trace ID. Also available in the application envelope.", None),
    "Cache-Control": ("Do not store the HTTP response in shared or browser caches.", "no-store"),
    "X-Content-Type-Options": ("Disable content sniffing.", "nosniff"),
    "Referrer-Policy": ("Suppress outgoing referrer information.", "no-referrer"),
    "WWW-Authenticate": ("Owner endpoints require a bearer credential.", "Bearer"),
    "Retry-After": (
        "Wait this many seconds before retrying. The application uses 60 for 429 and 5 for 503.",
        None,
    ),
}
COMMON_HEADERS = ("X-Calculation-ID", "Cache-Control", "X-Content-Type-Options", "Referrer-Policy")


def load(path: Path) -> Json:
    result = json.loads(path.read_bytes())
    if not isinstance(result, dict):
        raise ValueError(f"Expected an object in {path.name}")
    return result


def requests() -> dict[str, dict[str, Json]]:
    walk = load(CONTRACTS / "walk.json")
    demo = load(ROOT / "data/demo.json")
    scene = {
        k: walk[k] for k in ("areaId", "datasetVersion", "departure", "zone", "edits", "weather")
    }
    point = demo["inspection"]
    parcel = demo["parcel"]
    settings = load(CONTRACTS / "winter.json")
    study = {"walk": {**walk, "edits": [parcel]}, "point": point}
    stress = {
        **walk,
        "edits": [{**parcel, "heightM": 160}],
        "weather": {"airC": 2, "windMps": 4, "humidityPct": 85, "cloudPct": 65, "fogPct": 90},
    }
    snapshot = {
        **study,
        "layer": "twin",
        "camera": {"center": point, "zoom": 16, "pitch": 45, "bearing": 0},
        "lens": None,
        "winter": settings,
    }
    return {
        "POST routes/delhi": {
            "city-walk": {
                "origin": [77.2245, 28.6299],
                "destination": [77.2341, 28.6259],
                "speedMps": 1.25,
            },
        },
        "POST solar/position": {"solar": scene},
        "POST solar/day-profile": {"profile": scene},
        "POST shadows/calculate": {"shadows": scene},
        "POST shadows/compare": {"shadow-change": {**scene, "edits": [parcel]}},
        "POST routes/calculate": {"route": walk},
        "POST routes/compare": {"routes": walk},
        "POST thermal/grid": {"thermal": {"scene": scene, "resolution": 16}},
        "POST thermal/point": {"point": {"scene": scene, "point": point}},
        "POST thermal/discover": {"discover": {"scene": scene, "sort": "next"}},
        "POST lens/estimate": {"lens": load(CONTRACTS / "lens-reference.json")},
        "POST simulation/run": {"simulation": study},
        "POST simulation/compare": {"study": study},
        "POST simulation/winterverse": {
            "winterverse": {"walk": walk, "point": point, "winter": settings},
            "cold-wave": {"walk": stress, "point": point, "winter": settings},
        },
        "POST scenarios": {"save": snapshot},
        "POST scenarios/{id}/shares": {"share": {"ttlMinutes": 60, "includeLocation": False}},
    }


def verify_capture(name: str, recorded: Json, current: Json) -> None:
    """Ignore volatile trace IDs and tolerate native geometry rounding across platforms."""
    if "error" in current:
        for key in ("code", "message"):
            if current["error"][key] != recorded["error"][key]:
                raise ValueError(f"Changed {key} for {name}")
        return
    for key in ("modelVersion", "schemaVersion", "datasetVersion", "units", "zone", "source"):
        if current["meta"][key] != recorded["meta"][key]:
            raise ValueError(f"Changed {key} for {name}")
    a, b = current["data"], recorded["data"]
    if name == "health":
        valid = a == b
    elif name == "profile":
        valid = len(a["samples"]) == 144 and all(
            x["time"] == y["time"]
            and abs(x["elevationDeg"] - y["elevationDeg"]) < 1e-7
            and abs(x["azimuthDeg"] - y["azimuthDeg"]) < 1e-7
            for x, y in zip(a["samples"], b["samples"], strict=True)
        )
    elif name == "shadow-change":
        valid = all(
            abs(a[label]["shadedAreaM2"] - b[label]["shadedAreaM2"]) < 1
            for label in ("before", "after")
        )
    elif name == "route":
        valid = a["id"] == b["id"] and abs(a["sunSeconds"] - b["sunSeconds"]) < 1e-4
    elif name == "simulation":
        valid = (
            abs(a["shadedAreaM2"] - b["shadedAreaM2"]) < 1
            and a["point"]["state"] == b["point"]["state"]
            and a["comparison"]["recommended"] == b["comparison"]["recommended"]
            and all(
                x["id"] == y["id"] and abs(x["sunSeconds"] - y["sunSeconds"]) < 1e-4
                for x, y in zip(a["comparison"]["routes"], b["comparison"]["routes"], strict=True)
            )
        )
    else:
        raise ValueError(f"Missing example check for {name}")
    if not valid:
        raise ValueError(f"Changed local calculation for {name}")


def capture(*, verify: bool) -> None:
    """Refresh or verify the extra local, non-secret HTTP examples."""
    if os.getenv("HELIOS_MODE", "local") != "local" or os.getenv("HELIOS_DATA_PATH"):
        raise ValueError("Use the bundled local dataset for public example captures")
    from fastapi.testclient import TestClient
    from helios.main import app

    bodies = requests()
    samples = {}
    with TestClient(app) as client:
        for name, file in CAPTURES.items():
            method, path = name.split()
            url = API + path
            result = (
                client.get(url) if method == "GET" else client.post(url, json=bodies[name][file])
            )
            if result.status_code != 200 or result.json()["meta"]["source"] != "local":
                raise ValueError(f"Expected a successful local result for {name}")
            if not all(header in result.headers for header in COMMON_HEADERS) or (
                result.headers["X-Calculation-ID"] != result.json()["meta"]["calculationId"]
            ):
                raise ValueError(f"Expected application headers on {name}")
            samples[file] = result.content
        for name, status, result in (
            ("owner-required", 401, client.get(API + "scenarios/" + "0" * 32)),
            ("invalid-input", 422, client.post(API + "routes/compare", json={})),
        ):
            if (
                result.status_code != status
                or result.json()["error"]["requestId"] != result.headers["X-Calculation-ID"]
            ):
                raise ValueError(f"Unexpected error example for {name}")
            if status == 401 and result.headers.get("WWW-Authenticate") != "Bearer":
                raise ValueError("Missing bearer challenge")
            samples[name] = result.content
    folder = OUT / "responses"
    if verify:
        for name, content in samples.items():
            verify_capture(name, load(folder / f"{name}.json"), json.loads(content))
        return
    folder.mkdir(parents=True, exist_ok=True)
    for name, content in samples.items():
        (folder / f"{name}.json").write_bytes(content + b"\n")


def describe_schemas(schemas: Json) -> None:
    for name, model in schemas.items():
        if name.startswith("Reply_"):
            subject = name.removeprefix("Reply_").removesuffix("_")
            model["description"] = f"Successful {subject} result and per-request metadata."
        elif name.startswith("Feature_"):
            model["description"] = (
                "GeoJSON feature. Read the geometry type and preserve its properties."
            )
        elif name.startswith("Collection_"):
            model["description"] = (
                "GeoJSON collection of shadow polygons clipped to the study area."
            )
        else:
            model["description"] = SCHEMAS[name]
        for field, prop in model.get("properties", {}).items():
            prop["description"] = FIELD_OVERRIDES.get(f"{name}.{field}") or FIELDS[field]


def add_examples(doc: Json) -> None:
    """Small, representative real values only. Large envelopes stay in external example files."""
    walk = load(CONTRACTS / "walk.json")
    demo = load(ROOT / "data/demo.json")
    lens = load(CONTRACTS / "lens-reference.json")
    solar = load(CONTRACTS / "fixtures/solar.json")
    route = load(OUT / "responses/route.json")["data"]
    winter = load(CONTRACTS / "fixtures/winterverse.json")["data"]
    error = load(OUT / "responses/invalid-input.json")
    examples = {
        "Walk": walk,
        "Coord": walk["origin"],
        "Detour": walk["detour"],
        "Edit": demo["parcel"],
        "Weather": walk["weather"],
        "Preference": walk["preference"],
        "Calibration": lens["calibration"],
        "Control": lens["calibration"]["controls"][0],
        "Candidate": load(CONTRACTS / "fixtures/lens.json")["data"]["candidates"][0],
        "LensResult": load(CONTRACTS / "fixtures/lens.json")["data"],
        "Meta": solar["meta"],
        "Sun": solar["data"],
        "Segment": route["segments"][0],
        "State": route["segments"][0]["state"],
        "WinterInputs": winter["settings"],
        "WinterHour": winter["baseline"]["hours"][0],
        "WinterTotals": winter["baseline"]["totals"],
        "Cell": load(CONTRACTS / "fixtures/thermal.json")["data"]["cells"][0],
        "Recommendation": load(CONTRACTS / "fixtures/discover.json")["data"]["places"][0],
        "Error": error,
        "ErrorDetail": error["error"],
    }
    for name, value in examples.items():
        check_example(doc, {"$ref": f"#/components/schemas/{name}"}, value, name)
        doc["components"]["schemas"][name]["examples"] = [value]


def check_example(doc: Json, schema: Json, value: Any, label: str) -> None:
    # Resolve all component pointers from the in-memory document.
    root = {"components": doc["components"], **schema}
    if not Draft202012Validator(root).is_valid(value):
        raise ValueError(f"Example does not match the wire schema for {label}")


def external(doc: Json, media: Json, name: str, path: str) -> None:
    value = load(OUT / path)
    check_example(doc, media["schema"], value, name)
    if "meta" in value:
        meta = value["meta"]
        if (
            meta["source"] != "local"
            or meta["modelVersion"] != MODEL_VERSION
            or meta["schemaVersion"] != SCHEMA_VERSION
            or meta["datasetVersion"] != load(CONTRACTS / "walk.json")["datasetVersion"]
        ):
            raise ValueError(f"Stale or non-local example for {name}")
    media.setdefault("examples", {})[name] = {
        "summary": f"Local {name} response",
        "externalValue": path,
    }


def describe_responses(doc: Json, name: str, op: Json) -> None:
    for code, response in op["responses"].items():
        headers = list(COMMON_HEADERS)
        if code == "401":
            headers.append("WWW-Authenticate")
        if code in {"429", "503"}:
            headers.append("Retry-After")
        response["headers"] = {h: {"$ref": "#/components/headers/" + h} for h in headers}
        if code == "204":
            response["description"] = "Deleted. No response body."
            continue
        media = response["content"][JSON]
        if code in ERRORS:
            response["description"] = ERRORS[code]
            if code == "401" and op.get("security"):
                external(doc, media, "owner-required", "responses/owner-required.json")
            if code == "422" and name == "POST routes/compare":
                external(doc, media, "invalid-input", "responses/invalid-input.json")
            continue
        result = media["schema"]["$ref"].split("/")[-1].removeprefix("Reply_").removesuffix("_")
        response["description"] = f"{result} and request metadata. " + SCHEMAS[result]
        for file in FIXTURES.get(name, ()):
            folder = "responses" if name in CAPTURES else "../../../contracts/fixtures"
            external(doc, media, file, f"{folder}/{file}.json")


def add_links(ops: Json) -> None:
    for start, end, code, fields in (
        (
            "GET locations",
            "POST routes/compare",
            "200",
            {"requestBody": "$response.body#/data/areas/0/demo"},
        ),
        ("POST routes/compare", "POST routes/calculate", "200", {"requestBody": "$request.body"}),
        ("POST solar/position", "POST solar/day-profile", "200", {"requestBody": "$request.body"}),
        ("POST simulation/run", "POST simulation/compare", "200", {"requestBody": "$request.body"}),
        (
            "POST scenarios",
            "GET scenarios/{id}",
            "201",
            {"parameters": {"id": "$response.body#/data/snapshot/id"}},
        ),
    ):
        target = ops[end]
        ops[start]["responses"][code]["links"] = {
            "next": {
                "operationId": target["operationId"],
                "description": target["description"],
                **fields,
            }
        }


def build(source: Json) -> Json:
    doc = deepcopy(source)
    doc["info"]["description"] += (
        "\n\nUse http://127.0.0.1:8000 during local development or the configured HTTPS origin "
        "when deployed. All paths already include /api/v1. Start with GET /api/v1/locations. "
        "Examples use the public Delhi study, including map data © OpenStreetMap contributors "
        "(https://www.openstreetmap.org/copyright). Responses use Cache-Control: no-store. "
        "The shared error catalogue includes statuses that apply only to some operations."
    )
    doc["externalDocs"] = {
        "url": "../../API.md",
        "description": "Consumer guide and recovery steps",
    }
    doc["components"]["headers"] = {
        name: {
            "description": text,
            "schema": {"type": "string"},
            **({"example": value} if value else {}),
        }
        for name, (text, value) in HEADERS.items()
    }
    describe_schemas(doc["components"]["schemas"])
    operations = {
        f"{method.upper()} {path.removeprefix(API)}": op
        for path, item in doc["paths"].items()
        for method, op in item.items()
    }
    if set(operations) != set(NOTES):
        raise ValueError("Update the guide for new or removed operations")
    bodies = requests()
    for name, op in operations.items():
        op["description"] += "\n\n" + NOTES[name]
        if "requestBody" in op:
            request = op["requestBody"]
            media = request["content"][JSON]
            model = media["schema"]["$ref"].split("/")[-1]
            request["description"] = SCHEMAS[model]
            if name != "POST shares/resolve":
                media["examples"] = {}
                for key, value in bodies[name].items():
                    check_example(source, media["schema"], value, key)
                    getattr(models, model).model_validate(value)
                    media["examples"][key] = {"summary": f"Delhi demo · {key}", "value": value}
        describe_responses(doc, name, op)
    add_examples(doc)
    add_links(operations)
    return doc


def wire(document: Json) -> Json:
    """Remove only explicit annotation locations, preserving paths, auth and actual schemas."""
    result = deepcopy(document)
    result.pop("externalDocs", None)
    result["info"].pop("description", None)
    result["components"].pop("headers", None)
    for model in result["components"]["schemas"].values():
        model.pop("description", None)
        model.pop("examples", None)
        for prop in model.get("properties", {}).values():
            prop.pop("description", None)
    for item in result["paths"].values():
        for op in item.values():
            op.pop("description", None)
            if "requestBody" in op:
                op["requestBody"].pop("description", None)
                op["requestBody"]["content"][JSON].pop("examples", None)
            for response in op["responses"].values():
                for field in ("description", "headers", "links"):
                    response.pop(field, None)
                if "content" in response:
                    response["content"][JSON].pop("examples", None)
    return result


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    options = cli.add_mutually_exclusive_group()
    options.add_argument(
        "--capture",
        action="store_true",
        help="Refresh extra public responses locally before generation.",
    )
    options.add_argument(
        "--check",
        action="store_true",
        help="Verify local captures, examples, reference and wire equivalence without writing.",
    )
    args = cli.parse_args()
    source = load(CONTRACTS / "openapi.json")
    if args.capture or args.check:
        capture(verify=args.check)
    reference = build(source)
    validate(reference)
    if wire(source) != wire(reference):
        raise ValueError("The supplementary guide changed the HTTP contract")
    text = json.dumps(reference, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if args.check:
        if wire(source) != wire(load(TARGET)):
            raise ValueError("The checked-in guide differs from the HTTP contract")
        if TARGET.read_text(encoding="utf8") != text:
            raise ValueError("Rebuild the consumer guide using python -m scripts.describe_api")
    else:
        TARGET.write_text(text, encoding="utf8", newline="\n")
    print(
        f"Verified OpenAPI {source['openapi']}, {len(NOTES)} operations, {len(source['components']['schemas'])} schemas and unchanged wire definitions."
    )


if __name__ == "__main__":
    main()
