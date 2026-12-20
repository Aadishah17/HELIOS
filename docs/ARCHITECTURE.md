# One scenario across four modules

Each HELIOS study works from one selected neighbourhood, a selected local instant and a versioned set of user inputs. Browser and phone share computations through one [FastAPI application](../backend/helios/main.py). The web client draws the editable skyline. The Android client combines an offline-capable walking list, a native map and device inputs. Each uses the returned ordered route and simulated series.

## Choosing an area

[Delhi search](../backend/helios/delhi.py) checks the packaged database digest before opening it read-only. The HTTP layer binds a request-local projection and restores the previous context at the end of the request. Each district has a separate dataset version. Route, solar and shadow results must stay with that version. A saved study loads its own area before validation. The [city walk solver](../backend/helios/journeys.py) uses a separate pedestrian graph and leaves the current study untouched. See [the API](API.md#delhi-search-and-city-walks) for the inputs.

## Runtime and data ownership

```mermaid
flowchart LR
  OSM["Archived OSM extracts"] --> Import["Offline importer + validation"]
  Import --> Map["Hashed, versioned dataset"]
  Map --> Disk["Local gzip"]
  Map --> S3["Private S3 object"]
  Web["React · MapLibre GL JS · Three.js"] --> Proxy["Vite proxy on loopback"]
  Phone["Kotlin · Compose · MapLibre Native"] --> Local["Uvicorn"]
  Proxy --> Local
  Web --> GW["API Gateway HTTP API"]
  Phone --> GW
  Hosting["Amplify Hosting"] --> Web
  GW --> Lambda["Lambda image · Mangum"]
  Lambda --> API["FastAPI /api/v1"]
  Local --> API
  API --> Physics["Solar, shadow, walk, Lens and Winterverse engine"]
  Physics --> District["Indexed district in memory"]
  Disk --> District
  S3 --> District
  API --> Save["Snapshot repository"]
  Save --> DB["SQLite in local mode"]
  Save --> DDB["DynamoDB in AWS mode"]
  Lambda --> Logs["Sanitised CloudWatch logs"]
```

The two storage branches are alternatives selected by environment. The local launcher explicitly selects local mode. Lambda uses the same functions with a role scoped to the dataset and snapshot table. No Lambda credentials belong to either client. The [AWS guide](AWS_SETUP.md) distinguishes tests from a deployment. The diagram describes the deployment design.

| State | Authority | Invalidation |
|---|---|---|
| Footprints, heights, streets, public spaces | Saved OSM extract, importer and SHA-256 manifest | New dataset version and rebuilt fixtures |
| Clock and physical scene | Area ID, dataset version, offset-bearing departure, zone, ordered edits and weather | Change the scene to trigger matching queries |
| Walking choices | Origin, destination, speed, detour unit and cap, spacing, preference | A new walk recomputes rankings and summaries |
| Photograph and annotations | Original pixels and local orientation on device, measured values sent to Lens | Selecting a candidate sets the departure. Changing weather leaves the measurement alone. |
| Simulated district | Reference, event, equipment, capacity, travel and demand inputs in the selected scene | New report at the selected hour and point |
| Saved result | Immutable snapshot, version, comparison, inputs, 24-hour report and creation time | Explicit new calculation, expiry, revocation or owner deletion |
| UI presentation | Active module, overlay, map centre, bearing, pitch and zoom | Local view changes or explicit restoration |

## Dependency paths

```mermaid
flowchart TD
  Lens["ShadowClock · Lens"] -->|selected candidate| Time["Local time and date"]
  Time --> Sun["Solar azimuth and altitude"]
  Edit["Twin footprint edits"] --> Sky["Indexed skyline"]
  Sun --> Rays["Timed line of sight and shadow polygons"]
  Sky --> Rays
  Rays --> Thermal["ThermalCity · daily and next 30 min"]
  Rays --> Facade["Facade incidence and park light"]
  Rays --> Route["SunRoute · ranked walks"]
  Thermal -->|seat or park as destination| Route
  Weather["Scenario weather"] --> Thermal
  Weather --> Heat["Winterverse heat demand"]
  Facade --> Heat
  Heat --> Power["Electricity consumption and unmet heat"]
  Power -->|one-hour lag| Queue["Shelter requests"]
  Weather -->|cold| Queue
  Weather -->|fog| Delay["Vehicle delay"]
  Delay --> Arrival["Shelter arrivals"]
  Queue --> Arrival
  Arrival --> Occupancy["Occupancy, waiting and departures"]
  Route --> Context["Walk comfort and cloud-adjusted light"]
  Weather --> Context
```

The effects have specific directions. Cloud cover attenuates received light. Fog affects visual conditions and simulated road travel. Neither changes the direction of a solar ray. A virtual structure casts shadows but never adds households or changes the streets. A constrained electricity supply can leave a heating deficit, while extra electric capacity can eliminate that part of the shelter response. See the [simulation equations and controls](WINTERVERSE.md).

## Shadow and route computation

```mermaid
flowchart LR
  LL["WGS84 longitude, latitude"] --> XY["District east and north in metres"]
  XY --> Prism["Extruded footprints and virtual rectangles"]
  Prism --> Sweep["Project roof and swept walls"]
  Sweep --> Union["Union, clip, subtract buildings"]
  Union --> Layer["2D outdoor shadow overlay"]
  Prism --> Index["Height-grouped spatial indexes"]
  XY --> Graph["Filtered pedestrian graph"]
  Graph --> Distance["Dijkstra distances and detour bound"]
  Distance --> Paths["Simple walks under cap"]
  Paths --> Segments["Distance midpoints at arrival seconds"]
  Segments --> Index
  Index --> State["Sun, shade, unknown or night"]
  State --> Rank["Time-weighted fractions and ranking"]
  Rank --> Compare["Fixed-path loss and separate rerouting"]
```

The GPU sees an approximate directional light and the same estimated heights. Browser shading uses a shared MapLibre camera with a Three.js custom layer, a local east/north/up world and a Y flip into Mercator. Android and the 2D fallback can show the projected polygons even when real-time rendering is unavailable. [Algorithm notes](ALGORITHMS.md) explain independent checks, units and error sources.

## Lens and handoff

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as HELIOS API
  participant S as Snapshot store
  participant P as Android
  B->>A: Submit scene, walk, inspection, view and settings
  A->>A: Validate, recompute and freeze route and all series
  A->>S: Store compressed revision, digest and owner hash
  A-->>B: Return snapshot and separate owner capability
  B->>A: Authorise time-limited read link and consent
  A->>S: Check parent, bind digest and expiry
  A-->>B: Return HTTPS link with fragment
  B-->>P: Show QR or copy code
  P->>A: Resolve fragment in JSON body
  A->>S: Check expiry, parent, revision and digest
  A-->>P: Return frozen results without owner key
  P->>P: Keep encrypted offline copy and timestamp
  P->>P: Mark ground points or enter measured length
  P->>A: Send measurements and local dates
  A-->>P: Return all plausible Lens windows
  P->>P: Choose candidate and open in Twin
  P->>A: Explicitly save recalculated study and share back
  A->>A: Recheck Lens and candidate time
  A-->>P: New share with independent owner
  P-->>B: Reverse QR or code
  B->>A: Resolve and display the selected instant
```

The QR contains a read capability. A recipient may retain a copy, so revocation blocks new resolutions and cannot recall downloaded data. Ownership stays with the device that created that save. Raw photographs, EXIF and GPS trails are outside the contract. A custom point can identify a person, so it requires an informed choice. See [privacy and trust boundaries](SECURITY.md).

## Failure handling and provenance

- The backend validates each request, rejects malformed or oversized input, limits work and returns a structured error with a trace ID. The storage adapter never falls back from a failing cloud table to local records.
- Each cached calculation retains its generation timestamp. Cache observations use request-local context, so a simultaneous hit cannot relabel another request. A new HTTP request has its own ID. An immutable snapshot also carries its original creation time.
- Local test handlers and SAM use local source labels. Only the configured cloud mode with a Lambda context and function environment outside SAM qualifies for the AWS label. A real deployment also requires a client trace correlated with the AWS logs.
- Clients reject incompatible results and avoid replacing a more recent selection with an obsolete response. The browser cancels obsolete queries. Android uses lifecycle-aware state and a bounded encrypted cache. Offline mode clearly exposes stale or packaged examples.
- The [wire contract](../contracts/WIRE.md) distinguishes schema, model, dataset, scenario and simulation versions. A route ID is a label for a directed street sequence on one map. A different time or load can change its exposure without changing the ID.
