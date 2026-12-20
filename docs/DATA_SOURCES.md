# Delhi map, route and tower selection

**Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/).** Keep the [data licence and redistribution notice](../data/LICENSE.md) with copies of the geography.

The demo uses Connaught Place, New Delhi, version `cp-20261217-22da7a62cc`. At 08:00 IST on 17 December 2026, its modelled sunnier walk gains **234.737 seconds of direct sun for 86.830 seconds of extra walking**. Only one of the 440 core building polygons has a recorded height. These results compare simulated routes under the same assumptions. Field conditions, gate access and actual sunlight remain unverified.

## Delhi NCT index

The [Delhi NCT database](../data/delhi/city.sqlite3) and [manifest](../data/delhi/manifest.json) accompany the original demonstration area. Both databases use [ODbL 1.0](../data/LICENSE.md). The [importer](../scripts/build_delhi.py) reads the 19 December 2026 00:27:21 UTC OpenStreetMap France extract. It clips the study to relation 1942586, indexes geometry in tiles, filters walking access, and builds the searchable place list and bidirectional walking graph. The snapshot contains 250,065 buildings, 640,075 pedestrian edges and 3,268 places. Of those buildings, 1,076 have recorded heights and 232,825 use a fallback height. The rest use levels or building categories. The manifest also records unresolved ways and unusable areas.

The app reads the checked-in database without downloading map tiles. To repeat the import, use the [pinned source digest and location](../data/delhi/manifest.json). The upstream URL changes over time. The importer rejects a different extract. In a Python 3.12 development environment with the backend dependencies installed, add `osmium==4.4.0` for the importer only, then run the following from the repository root with the matching PBF.

```sh
python -m scripts.build_delhi /path/to/delhi.osm.pbf --dest .local/rebuilt-delhi
```

Compare both output files with `data/delhi/`. A second build on Windows with Python 3.12.10 and SQLite 3.49.1 reproduced both files byte for byte. Database layout can vary by SQLite version. Use the distributed file and manifest together to preserve the version embedded in a saved walk.

## Reproduce the checks offline

Start at the repository root in an activated Python 3.12 environment with the [locked development dependencies](../backend/requirements-dev.txt) installed. Use local mode with `HELIOS_DATA_PATH` unset. These checks use packaged files and require no running server, map tiles, credentials or live queries.

```powershell
$env:PYTHONPATH = 'backend;.'
$env:PYTHONUTF8 = '1'
$env:OPENBLAS_NUM_THREADS = '1'
python -m scripts.validate_data --check
python -m scripts.scan_demo --check
python -m scripts.verify_walk --check
```

On Linux or macOS use `export PYTHONPATH=backend:. PYTHONUTF8=1 OPENBLAS_NUM_THREADS=1` before the same Python commands.

- [Validation](../scripts/validate_data.py) verifies the release files, source tags, geometry, network, access points and parcel. With `--check` it also reproduces all four surveys and rebuilds the import in memory. Run the two importer checks separately with `python -m scripts.import_area --survey --check` and `python -m scripts.import_area --check`.
- [Site scan](../scripts/scan_demo.py) compares the current service calculations with [site-selection.json](evidence/site-selection.json). Without `--check` it rewrites only that report. The production service never reads the report. Times are rounded to milliseconds for comparisons in the report, after route selection and budget checks.
- [Independent walk audit](../scripts/verify_walk.py) checks the [acceptance fixture](../contracts/acceptance-v1.json) using WGS84 inverse geodesics, a separate path search, NREL solar positions and ray intersections with walls. This checks the calculation on the same map. It cannot establish the real height of any building.

## Provenance and neighbourhood choice

The [screening queries and four compressed Overpass responses](../data/survey/) and [survey results](../data/survey.json) retain each OSM base timestamp and the SHA-256 of each decompressed response. The survey compares named neighbourhoods with different query rectangles. Counts describe those extracts. They are neither area-normalised nor direct estimates of final pedestrian access.

| Survey area | Building elements | Height or levels | Largest walking component, nodes | Independent cycles in that component | Bench nodes |
|---|---:|---:|---:|---:|---:|
| Connaught Place, Delhi | 1,608 | 12.19% | 865 | 64 | 95 |
| Bandra Kurla Complex, Mumbai | 752 | 1.73% | 217 | 4 | 0 |
| Nariman Point, Mumbai | 420 | 27.38% | 109 | 1 | 1 |
| MG Road, Bengaluru | 4,810 | 10.67% | 4,817 | 376 | 53 |

Nariman Point had the highest share of usable height or floor tags but very few mapped alternatives. Bengaluru had the largest walking component and the most independent cycles. Connaught Place combined the preferred Delhi location, more mapped benches and enough pedestrian alternatives for a metro-to-park walk. Screening counted tagged OSM ways and relations before geometry repair and access screening. The final import used a separate extent and stricter access checks.

The [final query](../data/raw/connaught-place.overpassql) includes barriers, access restrictions and selected land uses. The [archived response](../data/raw/connaught-place-20261217.json.gz) came from the [Overpass API](https://overpass-api.de/api/interpreter) on 17 December 2026, with OSM base timestamp `2026-12-17T10:24:21Z`. The [manifest](../data/manifest.json) pins the compressed and uncompressed source hashes, [processed archive](../data/processed/area.json.gz) hash, bounds, attribution and height assumptions. The scan records hashes of the query texts with LF line endings. Re-running a live query may return a different map.

The [importer](../scripts/import_area.py) preserves the raw responses. It assembles multipolygon outer rings and holes, repairs invalid geometries, and excludes underground, ruined and under-construction buildings. The dataset suffix uses the first ten hex digits of SHA-256 over the canonical uncompressed JSON, including [demo settings](../data/demo.json), before adding version fields and the demo area and zone. A new source needs a distinct archived release, manifest, regenerated contracts and fresh checks.

## Geometry and uncertainty

GeoJSON uses WGS84 longitude then latitude. The local azimuthal equidistant projection is centred at `[77.21945, 28.63280]`. Local coordinates in metres increase east, north and up. The web renderer maps north to decreasing Mercator Y. The nominal 1,320 m square core covers 1.7424 km². Walking edges stay within ±1,050 m of the origin along both axes. The shadow survey extends to about ±1,257 m. A footprint touching the core counts once per polygon, including any portion outside it.

| Height source in priority order | Core polygons | Share of core | Full area including buffer |
|---|---:|---:|---:|
| Recorded OSM `height` | 1 | 0.23% | 4 |
| OSM `building:levels` × 3.2 m | 109 | 24.77% | 178 |
| Building category estimate | 33 | 7.50% | 65 |
| Default 9.6 m | 297 | 67.50% | 1,544 |
| **Total** | **440** | **100%** | **1,791** |

The importer accepts numeric heights from 0.5 to 300 m, converting feet to metres, and 0.5 to 75 levels. Category estimates range from 3.2 m for a kiosk to 19.2 m for an office. The full lookup is in the manifest. **99.77% of core heights are estimated**, including buildings with recorded floor counts. One quarter of the core has either a height or a floor count.

The model uses vertical opaque prisms on level ground. It omits trees, terrain, moving objects and detailed overhangs. The tallest mapped buffered building is 101 m. For a ray that could leave coverage at that height, an unblocked sample is marked unknown. A taller unmapped structure could still cast a shadow into the area. Low winter sun magnifies height errors. Reported seconds describe numerical outputs and carry no field accuracy guarantee.

## Walking network and public points

The importer joins ways only at shared OSM nodes. It admits mapped pedestrian ways and selected quiet streets, applying way and node restrictions, excluding ambiguous gates, underground links and conditional or one-way walking segments. It screens segments against mapped restricted compounds and walls unless explicit foot permission applies. A drawn line or an apparent planar crossing alone does not create a walking connection.

- The final graph has 3,269 nodes, 3,304 edges and 153 components. The component with the most nodes **inside the core** has 390 of the 1,731 core nodes, 534 nodes overall, 569 edges and 36 independent cycles. All 97 listed destinations and the 36 Thermal points snap to it. Other map locations can be disconnected. Manual positions must be within 40 m of a graph node.
- Of 93 mapped crossing points, 24 belong to that component. Surfaces are unspecified on 2,670 edges. The remaining edges include 285 paving-stone, 281 asphalt, 55 concrete, 12 sett and one paved segment. A tagged surface alone cannot establish accessibility.
- The map contains 18 park polygons. Two named parks have eligible interior path points. The 34 bench candidates pass checks for outdoor location, proximity to connected footpaths, access tags and intervening barriers. Opening hours, working gates, seat condition, availability and accessibility were not field-checked.
- A separate projected line-versus-polygon check flags 82 edges entering a building interior, including 15 in the selected component. It permits contact along a boundary. Covered passages, vertical separation and map inaccuracies can create conflicts. **None of the candidates in the 16 scanned pairs enters a mapped building interior.** This check does not certify other routes.

## Why this walk

The [scan](evidence/site-selection.json) uses model `1.1.1`, eight named subway entrance access points, two park path points and five departures from 08:00 through 08:40 IST in ten-minute steps. Some names refer to nearby access points. The selected [Gate 3 node](https://www.openstreetmap.org/node/928597607) and [destination node](https://www.openstreetmap.org/node/14262056675) inside [Palika Park](https://www.openstreetmap.org/way/485053607) both coincide with graph vertices. Gate 3 is tagged `wheelchair=no`. Both displayed walks include [steps](https://www.openstreetmap.org/way/1306311539).

The service compared loop-free paths under a 180 s detour cap at 1.35 m/s, sampling each edge at intervals of at most 5 m using the estimated arrival time. It maximises the fraction of walking time in direct sun. All 16 pair searches finished exhaustively under this budget, 12 offered alternative paths and 50 of the 80 comparisons gained direct sun. Other endpoint pairs or budgets can reach the search limits.

| Origin and destination | Local departure | Paths | Extra walking | Extra sunlight | Loss on that same sunnier path with the 52 m tower |
|---|---:|---:|---:|---:|---:|
| Gate 6 to Rajiv Chowk Central Park | 08:00 | 6 | 71.243 s | 236.019 s | 0 s |
| **Gate 3 to Palika Park** | **08:00** | **598** | **86.830 s** | **234.737 s** | **25.160 s** |
| Gate 5 to Palika Park | 08:10 | 459 | 179.983 s | 226.514 s | 46.126 s |
| Gate 3 to Palika Park | 08:40 | 598 | 86.830 s | 116.173 s | 0 s |

Gate 6 gained slightly more sun for less walking. Gate 3 at 08:00 shows a large sunlight gain, a skyline effect and a change with departure time. Its fastest path takes 364.647 s over 492.273 m with 178.635 s of sun. The chosen path takes 451.477 s over 609.494 m with 413.371 s of sun. The gain includes the additional time outdoors. The modelled reduction in shade is 147.907 s.

### Sensitivity to missing heights

The scan repeats the 08:00 comparison across the same 598 paths, scaling all estimated heights together while holding the four recorded heights, date, endpoints, speed and budget fixed. The ±20% changes are illustrative stress tests. They do not constitute a statistical confidence interval.

| Estimated heights | Fastest path sun | Original sunnier path sun | Extra sun after re-selection | Extra walk after re-selection |
|---|---:|---:|---:|---:|
| 20% lower | 257.002 s | 428.400 s | 171.398 s | 86.830 s |
| As imported | 178.635 s | 413.371 s | 234.737 s | 86.830 s |
| 20% higher | 140.852 s | 385.152 s | 246.399 s | 83.010 s |

All three scenarios favour a sunnier alternative. At 20% higher estimates the winning path changes, so both the gain and the preferred street sequence depend on height quality.

## Why this virtual parcel

This is a local sensitivity check around the [preset](../data/demo.json), with a 14 × 11 m footprint rotated 18° clockwise. The scan tests centres up to 20 m away on each axis at 4 m intervals and up to 160 m at 20 m intervals. The two grids yield 401 unique centres. Of these, 36 first conflict with mapped parks or benches, 258 with the 1.5 m street and path clearance, and 85 with buildings. The remaining 22 pass the geometry checks. These are hypothetical placements with no cadastral, ownership, planning or engineering assessment.

Only three placements shade the selected Palika Park inspection point at departure. The middle one leaves the most clearance to mapped streets and paths among those three. The neighboring placements produce slightly larger losses. The scan also retains valid placements with zero loss.

| East, north in metres | Nearest path or street | Fixed walk loss at 52 m | Fixed walk loss at 160 m | Inspection point after edit |
|---|---:|---:|---:|---|
| 84, −306 | 1.893 m | 27.844 s | 27.844 s | Shade |
| **88, −306** | **2.324 m** | **25.160 s** | **25.160 s** | **Shade** |
| 92, −306 | 1.544 m | 28.636 s | 28.636 s | Shade |
| 228, −346 | 2.130 m | 0 s | 15.209 s | Sun |

At the preset, the original walk has 388.212 s of modelled sun under either height. The 50-storey study assumes 3.2 m per storey. Its additional height blocks no further sunlit samples on this walk. Re-selecting the route produces a **different** path lasting 540.626 s, with 476.820 s of sun. The sunlit share drops from 91.560% on the original baseline walk to 88.198% on that longer reroute.
