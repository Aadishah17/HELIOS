# HELIOS HTTP API

Use [the annotated reference](evidence/api/reference.json) for examples, field meanings and HTTP headers. Generate clients from [the service contract](../contracts/openapi.json). Both describe 25 operations on 24 paths. [WIRE.md](../contracts/WIRE.md) has compact TypeScript shapes. The API supports a versioned neighbourhood per calculation and a separate Delhi walking preview. Winterverse and comfort results are **simulations**. The API receives numeric Lens measurements only.

With the [development dependencies](../README.md) installed, run `python -m scripts.serve --api-only` from the project root. Open [interactive docs](http://127.0.0.1:8000/docs) with public inputs or fetch [the raw schema](http://127.0.0.1:8000/openapi.json). The interactive page loads third-party assets and requires internet access. The calculations and checked-in examples work offline. Use HTTPS for a remote deployment.

## Delhi search and city walks

Use the local service for these additions. `GET /api/v1/geography/delhi` returns the NCT boundary and a searchable list of places. Search text stays on the client. The neighbourhood selector forms `delhi-LON-LAT` with longitude and latitude rounded to thousandths of a degree, for example `delhi-77239-28612`. Pass the same `areaId` query to `/locations`, `/geography/buildings` and `/geography/network`. Omission selects the pinned Connaught Place demo. Retain the resulting area's dataset version for calculations and shares.

For a longer walk, post `origin`, `destination` and `speedMps` (0.6–2.5) to `/api/v1/routes/delhi`. Each endpoint is a longitude/latitude pair. The response includes an ordered line, distance in metres, duration in seconds and both endpoint gaps. The walk excludes those gaps. The preview leaves the active sunlight study unchanged.

## A single scene across four modules

Start with `GET /api/v1/locations` and use the returned `data.areas[0].demo` as the complete walking request. Preserve the map version. Coordinates are WGS84 `[longitude, latitude]`. Use an explicit offset such as `2026-12-17T08:00:00+05:30` and the zone `Asia/Kolkata`. Keep one copy of the walk and derive requests from it. Ignore superseded replies when a person changes the controls mid-calculation.

### Compare routes with JavaScript

Run this in a browser console on the local HELIOS site, with its API proxy running. SunRoute ranks the sunniest walk by fraction of the trip in direct sun. Additional sun seconds include time spent walking farther.

```js
const api = async (path, body) => {
  const response = await fetch("/api/v1/" + path, body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body)
  })
  const reply = await response.json()
  if (!response.ok) throw Error(reply.error.code + " " + reply.error.requestId)
  return reply.data
}
const [area] = (await api("locations")).areas
const result = await api("routes/compare", area.demo)
const walk = result.routes.find(r => r.preference === result.recommended)
console.table({ extraWalkSeconds: walk.addedSeconds, extraSunSeconds: walk.gainedSunSeconds })
```

For the [recorded morning walk](../contracts/fixtures/routes.json), the answer is approximately 87 additional walking seconds and 235 additional sun seconds. A route ID identifies the path. Multiple preferences can select the same path. At night the only choice is fastest. Show the service's bounded-search and access warnings where applicable.

### Recompute the cold wave with Python

This example applies a 160 m tower and cold weather to that same walk. It uses the project's development environment and only reads public data.

```python
import httpx

with httpx.Client(base_url="http://127.0.0.1:8000/api/v1/", timeout=30) as client:
    area = client.get("locations").raise_for_status().json()["data"]["areas"][0]
    walk = {
        **area["demo"],
        "edits": [{**area["parcel"], "heightM": 160}],
        "weather": {"airC": 2, "windMps": 4, "humidityPct": 85, "cloudPct": 65, "fogPct": 90},
    }
    body = {"walk": walk, "point": area["inspection"], "winter": {}}
    response = client.post("simulation/winterverse", json=body).raise_for_status()
    study = response.json()["data"]
    assert study["simulated"] is True
    for run in ("baseline", "weatherOnly", "scenario"):
        totals = study[run]["totals"]
        print(run, round(totals["heatDemandKwh"], 2), "simulated kWh of heat")
```

The [recorded cold wave](../contracts/fixtures/cold-wave.json) produces **21,078.95 kWh** of simulated heating demand and **17,386.65 kWh** of simulated electricity consumption. Heat demand includes unmet heat. Electricity includes the electrical input to heating. Keep those two totals separate. The occupancy peak of 169.34 reflects expected people in a 180-place shelter. Delay peaks at 14.97 minutes per vehicle trip. Each series covers 24 hours. Compare `weatherOnly` against `baseline` to isolate weather and `scenario` against `weatherOnly` to isolate the tower. See [model equations, defaults and limitations](WINTERVERSE.md).

### Change the clock or inspect a location

Send the [calibration example](../contracts/lens-reference.json) to `POST /lens/estimate` under the same API prefix. Preserve the chosen candidate and set `walk.departure` to its exact `time`. The [example window](../contracts/fixtures/lens.json) includes 09:40 local time. Empty and multiple matches are valid. A Lens measurement outside the mapped area can inform the clock, but walking endpoints must remain within the study area.

To query ThermalCity, select only `areaId`, `datasetVersion`, `departure`, `zone`, `edits` and `weather` from the updated walk as `scene`. Submit `{"scene": …, "point": …}` to `POST /thermal/point`, using `area.inspection` for the public test. Omit walking-only fields inside `scene`. Refresh the thermal layer, route comparison and Winterverse from the same revision. Cloud changes adjusted exposure. The geometry of shadows still follows the clock and skyline. Fog delays simulated vehicle trips and shelter arrivals. Walking speed stays under user control.

## Operation map

All paths below are relative to `/api/v1`. The public calculations do not create saves. The service accepts one area at a time and returns complete bounded collections without cursor or page parameters.

| Method and path | Payload or purpose | Example result |
|---|---|---|
| GET `/health` | Service and map readiness | [Health](evidence/api/responses/health.json) |
| GET `/geography/delhi` | NCT ring coordinates and places | [Directory contract](../contracts/openapi.json) |
| POST `/routes/delhi` | Walking estimate with path access gaps | [City walk](evidence/web/delhi-walk.png) |
| GET `/locations` | District, public walk and parcel | [Area](../contracts/fixtures/locations.json) |
| GET `/geography/buildings` | Footprints, heights and provenance | [Buildings](../contracts/fixtures/buildings.json) |
| GET `/geography/network` | Paths, streets, crossings and parks | [Network](../contracts/fixtures/network.json) |
| POST `/solar/position` | Scene at one instant | [Sun](../contracts/fixtures/solar.json) |
| POST `/solar/day-profile` | Scene for one local day | [144 samples](evidence/api/responses/profile.json) |
| POST `/shadows/calculate` | Scene at one instant | [Shadows](../contracts/fixtures/shadows.json) |
| POST `/shadows/compare` | Scene with edits | [Original and edited](evidence/api/responses/shadow-change.json) |
| POST `/routes/calculate` | Walk with preference | [Selected path](evidence/api/responses/route.json) |
| POST `/routes/compare` | Walk with detour budget | [Alternatives](../contracts/fixtures/routes.json) |
| POST `/thermal/grid` | Scene and grid resolution | [Outdoor cells](../contracts/fixtures/thermal.json) |
| POST `/thermal/point` | Scene and outdoor point | [Exposure](../contracts/fixtures/point.json) |
| POST `/thermal/discover` | Scene sorted by `next` or `daily` | [Public places](../contracts/fixtures/discover.json) |
| POST `/lens/estimate` | Length or ground calibration | [Windows](../contracts/fixtures/lens.json) |
| POST `/simulation/run` | Walk and outdoor point | [Single run](evidence/api/responses/simulation.json) |
| POST `/simulation/compare` | Walk with edits and outdoor point | [Fixed walk and reroute](../contracts/fixtures/study.json) |
| POST `/simulation/winterverse` | Walk, point and winter settings | [Default](../contracts/fixtures/winterverse.json) · [Cold wave](../contracts/fixtures/cold-wave.json) |

When rendering map data, credit [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright) and follow [the data licence](../data/LICENSE.md).

## Save, hand off and revoke

Creating a save or link generates a fresh credential. These POST operations have no idempotency key. Avoid automatic retries after ambiguous timeouts. Published examples omit live credentials and private responses. The [scenario tests](../backend/tests/test_scenarios.py) exercise the flow locally.

| Method and path | Authority | Successful outcome |
|---|---|---|
| POST `/scenarios` | No prior key | 201 with `data.snapshot` and one-time `data.ownerKey` |
| GET `/scenarios/{id}` | Owner | 200 with the frozen snapshot |
| POST `/scenarios/{id}/shares` | Owner | 201 with `shareId`, `token`, `url` and `expiresAt` |
| POST `/shares/resolve` | Reader token in JSON | 200 with the frozen snapshot |
| DELETE `/shares/{shareId}` | Owner | 204 revokes one reader link |
| DELETE `/scenarios/{id}` | Owner | 204 invalidates the parent and all links |

1. Submit `walk`, `point`, `layer`, `camera`, `lens` and optionally `winter`. Use `lens: null` when absent. The service computes the comparison and Winterverse report. Save the 32-character hexadecimal `snapshot.id` and protect the owner key in encrypted storage. Owner requests use `Authorization: Bearer <ownerKey>`.
2. Show the user all coordinates, camera, edits and Lens measurements before sharing. The sample body `{"ttlMinutes":60,"includeLocation":false}` is intended for public demo points. The server requires explicit consent for other endpoints, inspection points or Lens locations. False **does not redact** any values. If consent is withheld, skip sharing. Reader links last 1–1,440 minutes and expire no later than the seven-day parent.
3. Treat the full `/share#…` link as private. Extract its fragment locally and send `{"token": "…"}` in the resolve body. Never put credentials in paths, queries, logs, screenshots or analytics. The default `helios.example` host is a placeholder. Use local token entry or the paired QR workflow until a trusted host is configured.
4. Display the immutable result and original `createdAt` until the user explicitly requests a new calculation. Keep the 64-character hexadecimal `shareId` for revocation. Expiry and revocation prevent future reads. Recipients may still hold downloaded copies.

## Response handling

A success contains `meta` and `data` except for a bodyless 204. Preserve warnings, units and versions. `meta.source` is `local` for development and SAM emulation. The `aws` value identifies a deployed invocation. Neither describes field measurements. `meta.generatedAt` can reflect a prior computation when `cacheHit` is true. Every request has a new `X-Calculation-ID`, mirrored in `meta.calculationId` or `error.requestId`. Keep the ID for diagnostics and discard sensitive inputs.

POST accepts one finite UTF-8 JSON object with unique keys, depth at most 16 and `Content-Type: application/json`. The application limits requests to 64 KiB, replies to 4 MiB before gzip, and each process to 240 requests per IP in 60 seconds. The application time limit is 22 seconds. HTTP responses use `Cache-Control: no-store`. A gateway or network failure may return a different response format. Check the status and content type before decoding in production.

| Status | Recovery |
|---|---|
| 400, 415 | Correct JSON syntax, duplicate keys or media type. |
| 401, 403 | Retrieve the original owner key on the saving device. [401 example](evidence/api/responses/owner-required.json) |
| 404, 410 | Confirm the path. Ask the owner for a new link or save if expired or revoked. |
| 409 | Reload area metadata and check model, dataset and record versions. Ask before recalculating. |
| 413 | Reduce the grid or walk length, increase sample spacing, or shrink the body. |
| 422 | Check `error.code` and `error.message`. Correct the named field, map location or consent. [422 example](evidence/api/responses/invalid-input.json) |
| 429, 503 | Respect `Retry-After` when available. Application defaults are 60 and 5 seconds respectively. Check service readiness before trying again. |
| 500, 504 | Keep the request ID, check service readiness and simplify heavy computations. Avoid blind retries of writes. |

## Reproduce the reference

Set `PYTHONPATH` to include `backend` and the project root. Run the following commands from that root using the development environment.

```sh
python -m scripts.export_contracts --check
python -m scripts.describe_api --check
```

The first command compares the service schema and 13 fixtures. The second checks five more public success responses and two application errors in process, validates the examples and OpenAPI 3.1 document, and checks wire definitions after stripping annotations. Refresh intentionally with `python -m scripts.export_contracts` followed by `python -m scripts.describe_api --capture`. The latter records new trace IDs and timestamps. A plain `python -m scripts.describe_api` only rebuilds the annotated reference from existing files.

The schema is 1.1.0, calculation model 1.1.1 and Winterverse model `winterverse-1.0.0`. [Wire comparison](evidence/api/reference-compatibility.json) reports zero changes for the annotated file. [Comparison with the earlier Winterverse contract](evidence/api/reference-winter-compatibility.json) reports two compatible changes including optional `nightSeconds`. [The earliest development comparison](evidence/api/compatibility.json) flags one potential break from adding the `OwnerKey` scheme. The affected management endpoints were new. Existing anonymous calculations retain their access pattern. Old snapshots can still fail version checks.

| Review | Errors | Warnings | Generic design score |
|---|---:|---:|---:|
| [Service lint](evidence/api/lint.json) | 0 | 25 | [61.89 D](evidence/api/scorecard.json) |
| [Reference lint](evidence/api/reference-lint.json) | 0 | 25 | [69.50 D](evidence/api/reference-scorecard.json) |

The design reviewer's example B threshold remains unmet. Twenty-four warnings concern FastAPI-generated generic component names, and one concerns an unspecified public contact. The scorecard also recommends additional authentication, filtering, pagination and caching. This version exposes anonymous bounded calculations, uses owner credentials for management, and keeps HTTP responses out of caches. Review these choices before extending to larger datasets or an account-based public service.
