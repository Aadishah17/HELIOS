# HELIOS API v1 working contract

Base `/api/v1`. VITE_API_BASE_URL includes this suffix. Development web uses Vite proxy on 127.0.0.1:5173 to 127.0.0.1:8000. Android emulator http://10.0.2.2:8000/api/v1/. HTTPS web origin for unhosted demo links https://helios.example plus /share#TOKEN. Tokens and owner keys are random 43-character unpadded base64url. Support link hash and manual raw token entry. No photos or traces sent. Keep owner keys out of links.

Schema `1.1.0`, calculation model `1.1.1`, walking topology identifier `1.0.0`, simulation `winterverse-1.0.0`. The original computation time of a cached calculation is in `meta.generatedAt`. Each transport request receives a different calculation ID. Snapshot age uses `data.createdAt`, including on a later resolve operation.

Every successful endpoint except 204 returns {meta:Meta,data:T}. Every error {error:{code:string,message:string,requestId:string}}. No null unless marked. All field names camelCase. Times ISO 8601 to seconds with offset +05:30 (UTC as Z for generatedAt, instantUtc, expiresAt). Date YYYY-MM-DD. GeoJSON lng first. All geometry endpoints are bounded to one dataset. Only the model fields below are accepted.

```ts
type Coord = [number, number] // longitude, latitude
type Meta = {schemaVersion:string, scenarioVersion:number, datasetVersion:string, modelVersion:string, units:Record<string,string>, instantUtc:string, zone:string, source:"local"|"aws", calculationId:string, warnings:string[], generatedAt:string, cacheHit:boolean}
type Place = {id:string, name:string, point:Coord, kind:string}
type Edit = {id:string, center:Coord, widthM:number, lengthM:number, heightM:number, rotationDeg:number} // clockwise from north; dims 3..80, height 1..200, 0..360, id [a-zA-Z0-9_-] 1..40, max 3 edits
type Weather = {cloudPct:number, windMps:number, humidityPct:number, airC:number, fogPct:number} // percentages 0..100, wind 0..40, temp -20..60
type Scene = {areaId:string, datasetVersion:string, departure:string, zone:"Asia/Kolkata", edits:Edit[], weather:Weather} // dates 2000..2100
type Pref = "fastest"|"sunniest"|"shaded"|"balanced"
type WeatherScenario = "clear"|"fog"
type Walk = Scene & {origin:Coord,destination:Coord,speedMps:number,preference:Pref,detour:{unit:"minutes"|"percent",value:number},spacingM:number,winterWalk?:{weatherScenario?:WeatherScenario}|null} // speed 0.6..2.5 m/s, 0..15 minutes or 0..100%, spacing 2..20 (default 5)
type Area = {areaId:string,name:string,city:string,center:Coord,bounds:[number,number,number,number],datasetVersion:string,zone:"Asia/Kolkata",places:Place[],demo:Walk,parcel:Edit,inspection:Coord,attribution:string,estimatedPct:number}
GET /health -> {status:"ok"}
GET /locations -> {areas:Area[]} // first area includes demo inputs, no expected results
GET /geography/buildings -> GeoJSON FeatureCollection of Polygon properties {id:string,name:string,heightM:number,levels:number|null,source:"recorded"|"levels"|"category"|"fallback",kind:string}
GET /geography/network -> GeoJSON FeatureCollection of LineString roads/paths, Polygon parks, Point crossings/benches. properties {id:string,name:string,kind:string,walkable:boolean} // kind OSM highway type or "park"/"bench"/"crossing"
type Sun = {azimuthDeg:number,elevationDeg:number,vector:[number,number,number],sunrise:string,sunset:string,solarNoon:string,daylightSeconds:number,daylight:boolean,shadowBearingDeg:number|null,lengthMultiplier:number|null}
POST /solar/position body Scene -> Sun
POST /solar/day-profile body Scene -> {samples:{time:string,azimuthDeg:number,elevationDeg:number}[]} // 10 min
type Shadows = {solar:Sun,polygons:GeoJSON.FeatureCollection<GeoJSON.Polygon>,shadedAreaM2:number}
POST /shadows/calculate body Scene -> Shadows
POST /shadows/compare body Scene -> {before:Shadows,after:Shadows}
type State = "sun"|"shade"|"unknown"|"night"
type Segment = {from:Coord,to:Coord,state:State,durationSeconds:number,distanceM:number,street:string}
type Route = {id:string,preference:Pref,distanceM:number,durationSeconds:number,sunSeconds:number,shadeSeconds:number,unknownSeconds:number,nightSeconds:number,sunPct:number,addedSeconds:number,gainedSunSeconds:number,geometry:GeoJSON.LineString,segments:Segment[]}
type WinterDecision = {weatherScenario:WeatherScenario,fastestRouteId:string,sunnierRouteId:string|null,recommendedRouteId:string,reasonCode:"SUN_GAIN"|"FOG"|"NIGHT"|"NO_ALTERNATIVE"|"SAME_PATH"|"NO_GAIN"|"INCOMPLETE",reason:string,coverageWarnings:string[]}
type Comparison = {routes:Route[],recommended:Pref,candidateCount:number,budgetSeconds:number,daylight:boolean,explanation:string,winterWalk?:WinterDecision|null} // always fastest first, per preference (same id when same walk). At night only fastest. Geometry coordinates follow segments.
POST /routes/compare body Walk -> Comparison
POST /routes/calculate body Walk -> Route
type PointResult = {point:Coord,state:State,dailySunMinutes:number,nextSunMinutes:number,nextTransition:string|null,shadePct:number,cloudAdjustedMinutes:number,comfort:number,timeline:{time:string,state:State}[],nearby:{point:Coord,dailySunMinutes:number}|null}
POST /thermal/point body {scene:Scene,point:Coord} -> PointResult
POST /thermal/grid body {scene:Scene,resolution:number} -> {cells:{point:Coord,state:State,dailySunMinutes:number,nextSunMinutes:number,shadePct:number,comfort:number,cloudAdjustedMinutes:number,nextTransition:string|null}[],bounds:[number,number,number,number],resolution:number} // 6..32 default 20 square grid across area, outdoor cells only, point=center. next window 30 min. comfort relative 0..100. winter sun = nextSunMinutes, summer shade = shadePct
POST /thermal/discover body {scene:Scene,sort:"next"|"daily"} -> {places:(Place & {nextSunMinutes:number,dailySunMinutes:number,state:State})[]}
POST /simulation/run body {walk:Walk,point:Coord} -> {comparison:Comparison,point:PointResult,shadedAreaM2:number}
POST /simulation/compare body {walk:Walk,point:Coord} -> {before:{comparison:Comparison,point:PointResult,shadedAreaM2:number},after:{comparison:Comparison,point:PointResult,shadedAreaM2:number},fixedBefore:Route,fixedAfter:Route} // before excludes edits, fixed path is before recommended
```

Lens and persistence contract follows.

## Delhi and neighbourhoods

`GET /geography/delhi` returns `version`, `bounds`, `boundary` and `places`. Clients search the directory locally. For a neighbourhood study, pass the same optional `areaId` (for example `delhi-77239-28612`) to `GET /locations`, `GET /geography/buildings` and `GET /geography/network`. Omit it for the Connaught Place demo. Use the selected area's dataset version in its scenes.

`POST /routes/delhi` accepts `origin` and `destination` as longitude/latitude pairs and `speedMps` from 0.6 to 2.5. It returns `line`, `distanceM`, `durationSeconds`, `originSnapM` and `destinationSnapM`. The two snap distances are gaps to the mapped path, excluded from distance and time. The city preview leaves the current sunlight study unchanged.

## Lens

Location and date required, bounds for Lens are India including locations outside the dataset. Angles in degrees clockwise from true north. A photo stays on device. Inputs are numeric measurements only. Coordinates in original decoded image pixels and in metres on the ground. True north calibration is the compass bearing of positive ground Y, positive X points to its right. No assumed direction if null.

```ts
type Pair = [number,number]
type Calibration = {base:Pair,tip:Pair,top?:Pair|null,controls:{pixel:Pair,ground:Pair}[],northDeg?:number|null} // 4..12 controls, optional 5th independent validation point stored separately as check
// Calibration can also include check?:{pixel:Pair,ground:Pair}|null
type LensInput = {location:Coord,date:string,endDate?:string|null,zone:"Asia/Kolkata",heightM:number,uncertaintyM:number,bearingToleranceDeg:number,lengthM?:number|null,bearingDeg?:number|null,calibration?:Calibration|null}
// endDate inclusive up to 6 days after first date, metres 0.02..300 height, 0.02..1000 length, uncertainty 0..10, bearing tol 0.1..90. Provide length and optional bearing OR calibration. uncertainty is absolute ±m on both measurements.
type Candidate = {start:string,end:string,time:string,shadowBearingDeg:number,elevationDeg:number,altitudeResidualDeg:number,bearingResidualDeg:number|null}
type LensResult = {altitudeDeg:number,lengthM:number,bearingDeg:number|null,reprojectionErrorPx:number|null,checkErrorM:number|null,candidates:Candidate[],inArea:boolean,explanation:string}
POST /lens/estimate body LensInput -> LensResult // no match returns empty candidates
type Selection = {input:LensInput,candidate:Candidate} // input measured values not photo for shares. select time by setting walk.departure=candidate.time
```

## Immutable saves

```ts
type SnapshotInput = {walk:Walk,point:Coord,layer:string,camera:{center:Coord,zoom:number,pitch:number,bearing:number},lens:Selection|null}
// layer one of explore, route, twin, lens, direct, shade, daily, comfort, winter, summer. zoom 10..22 pitch 0..85 bearing -360..360
type Snapshot = {id:string,scenario:SnapshotInput,comparison:Comparison,modelVersion:string,datasetVersion:string,scenarioVersion:number,createdAt:string}
POST /scenarios body SnapshotInput -> {snapshot:Snapshot,ownerKey:string} 201 // server computes, normalizes, never takes a client route result
GET /scenarios/{id} -> Snapshot // Authorization: Bearer <ownerKey>
DELETE /scenarios/{id} -> 204 // Authorization: Bearer <ownerKey>, invalidates every associated share
POST /scenarios/{id}/shares body {ttlMinutes:number,includeLocation:boolean} -> {shareId:string,token:string,url:string,expiresAt:string} 201 // owner auth, 1..1440 default 60. false allowed for demo origin and destination incl swapped, else must explicitly opt in or change endpoints to demo. Show shared measurements/selected points before creating links.
POST /shares/resolve body {token:string} -> Snapshot // no owner data or token returned
DELETE /shares/{shareId} -> 204 // Authorization: Bearer <ownerKey> of parent
```

All saves are immutable revision 1. Changes require new POST and new owner key. Unsupported versions 409. Unknown or expired tokens 404/410. Do not log bearer keys or fragments, or store these in unencrypted preferences. Web session-only owner vault acceptable. Resolve shared result before recalculating. Show exact stored route until explicit new calculation. Treat dates and coords in the shared scene (including Lens) as potentially sensitive and require consent for non-demo points.


## Winterverse — shared hourly study

`POST /api/v1/simulation/winterverse` takes `{walk:Walk,point:Coord,winter:WinterInputs}` and returns the normal envelope with `data:WinterReport`. Supply an empty object for default winter inputs. All fields are required in the normalized response. For compatibility a caller may omit `SnapshotInput.winter` or send null. New saves always include normalized settings and a server-calculated `Snapshot.winterverse` report. Read this stored report while frozen. Incompatible older models return 409. Start a fresh study explicitly rather than replacing the original results.

```ts
type WinterInputs = {
  baselineC:number, setpointC:number, durationHours:number, basePowerKw:number, gridLimitKw:number,
  heatLossKwPerK:number, cop:number, shelterCapacity:number, initialOccupancy:number,
  normalRequestsPerHour:number, clearTripMinutes:number, tripsPerHour:number
}
type WinterHour = {
  time:string, airC:number, fogPct:number, facadeSunPct:number, solarGainKwh:number,
  heatDemandKwh:number, deliveredHeatKwh:number, unmetHeatKwh:number, electricityKwh:number,
  baseElectricityKwh:number, heatingElectricityKwh:number, shortfallKwh:number,
  requests:number, arrivals:number, departures:number, occupancy:number, waiting:number, inTransit:number,
  delayMinutes:number, vehicleDelayHours:number, capacityHit:boolean
}
type WinterTotals = {
  heatDemandKwh:number, deliveredHeatKwh:number, unmetHeatKwh:number, solarGainKwh:number,
  electricityKwh:number, baseElectricityKwh:number, heatingElectricityKwh:number,
  peakKw:number, shortfallKwh:number, requests:number, peakOccupancy:number, peakWaiting:number,
  maxDelayMinutes:number, vehicleDelayHours:number, constrainedHours:number
}
type WinterRun = {hours:WinterHour[],totals:WinterTotals}
type WinterReport = {
  modelVersion:string, simulated:true, settings:WinterInputs, baseline:WinterRun, weatherOnly:WinterRun,
  scenario:WinterRun, facadeCount:number, parkCount:number, parkSunMinutesBefore:number,
  parkChanges:{name:string,sampleCount:number,beforeMinutes:number,afterMinutes:number}[],
  parkSunMinutesAfter:number, pointComfort:number, routeId:string, routeComfort:number,
  routeAdjustedSunSeconds:number, explanation:string, assumptions:string[]
}
```

Defaults in `contracts/winter.json`. 24 hourly intervals starting at walk.departure. baseline uses baselineC and reference weather with no edits. weatherOnly applies walk.weather without edits. scenario includes edits. Weather holds for durationHours, then recovers over 3 hours. Use temperature, fog, cloud, humidity and wind on the common walk. Baseline 15°C, 0 fog, 0 cloud, 1 m/s wind and 45% humidity. Cold wave preset uses airC 2, fogPct 90, cloudPct 65, windMps 4, humidityPct 85. Compare same weather before vs after for the skyline effect. Park sun minutes use five-minute midpoint samples for 24 hours on a 12 m outdoor grid. Each park's mean receives equal weight. Only confirmed direct sun counts. Keep geometric sun and cloud-adjusted exposure separate. All flows are simulations. Counts are expected people (fractions permitted in results). Display bounded rounding without changing stored metrics.

Ranges inclusive. baselineC −20..60, setpointC 10..28, durationHours integer 1..24, basePowerKw 0..100000, gridLimitKw 0..200000, heatLossKwPerK 0..5000, cop 1..6, shelterCapacity integer 1..100000, initialOccupancy integer 0..capacity, normalRequestsPerHour 0..10000, clearTripMinutes 1..60, tripsPerHour integer 0..100000.
