# How HELIOS calculates a walk

The [public case](../contracts/walk.json) uses Rajiv Chowk Metro Gate No 3 and Palika Park, 17 December 2026 at 08:00 in Asia/Kolkata. The walker moves at 1.35 m/s with a three-minute allowance. [Inputs and ground truth checks](../contracts/acceptance-v1.json) are separate from service code. No route ranking or expected sun duration is loaded from the acceptance file.

## Coordinate systems and time

Interchange uses WGS84 longitude followed by latitude. The backend uses the [local ellipsoidal azimuthal equidistant projection](../backend/helios/geo.py) centred on 77.21945° E, 28.63280° N. East, north and up are positive metres. The study is 1,320 m square. The separate 2.5 km data buffer supports long shadows and walks. See [data quality](DATA_SOURCES.md) for exact footprints, barriers and street topology.

The visual layer projects positions into MapLibre spherical Mercator. At the centre latitude φ the local Three.js transform adds the projected origin and scales metre offsets by `(k, −k, k)`, where `k = 1 / (2π × 6371008.8 × cos φ)`. The sign change maps north onto decreasing map Y. The approximations used for camera feedback do not determine the reported distances or visibility.

Supply a timezone-aware date-time. The service normalises to Asia/Kolkata. Dates between 2000 and 2100 are supported. The local 08:00 departure corresponds to 02:30 UTC. Thermal day bins start at local midnight. Winterverse instead starts at the selected minute, including after Lens reconstruction. Cached results retain their original generation time.

## Solar position and shadows

[solar.py](../backend/helios/solar.py) uses [Astral](https://astral.readthedocs.io/en/latest/package.html) for position and local rise, noon and set. The geometric centre elevation excludes atmospheric refraction. Apparent rise and set are convenient clock landmarks. Near sunrise, the geometric centre can still be below zero. The 144-point daylight profile supports inexpensive playback previews.

For true-north clockwise azimuth `a`, geometric altitude `h` and height `H`, convert degrees to radians before evaluating

```text
sun unit vector = (sin a cos h, cos a cos h, sin h)
shadow bearing = (azimuth in degrees + 180) modulo 360
length = H / tan h
ground displacement = −length × (sin a, cos a)
```

A 10 m object gives 10 m at 45° and 17.32 m at 30°. For nonpositive elevation, length and bearing are null. Ground rays report night. For Indian Lens locations within 0.1° of the zenith, compute azimuth directly from the horizontal direction. This avoids the library's cardinal fallback for nearly vertical light. For latitude φ, solar declination δ and solar hour angle t, use `atan2(−cos δ sin t, cos φ sin δ − sin φ cos δ cos t)`. The hour angle follows [NOAA's solar time convention](https://gml.noaa.gov/grad/solcalc/solareqns.PDF). Extremely short shadows provide weak bearing evidence.

[shadows.py](../backend/helios/shadows.py) uses two independent geometric operations.

1. For display and ground area, project the roof and sweep each ring edge. A convex prism can use the convex hull of roof and base. Concave shapes and holes require the actual faces. Union on a 1 mm grid, intersect with the core, subtract solid footprints, then measure square metres. Display simplification to 5 cm and exclusion of tiny fragments below 0.02 m² occur **after** measuring.
2. For exposure, trace a horizontal line toward the Sun from each sample. Query trees grouped by caster height, then intersect candidate footprints only out to their own effective height divided by tan h. Subtract the receiver height for facade samples. Cap the search at 3,600 m, longer than the dataset diagonal. A verified obstruction gives shade. A clear ray that leaves the mapped buffer before clearing the assumed maximum surrounding height gives unknown. A virtual tower cannot change the height prior outside the dataset.

The [synthetic street](../contracts/street-reference.json) has three boxes of known height and five ordered ground probes. [Unit tests](../backend/tests/test_physics.py) compare swept footprints with indexed rays for opposite bearings, altitude changes, night and edge uncertainty. The [browser test](../web/e2e/shadows.spec.ts) separately looks at the real demo inspection point with and without a tower. Pixel brightness is a rendering check only.

### Edits and fixed comparisons

Place at most three rectangles with unique IDs, 3–80 m sides, 1–200 m height and rotation measured clockwise. All corners must lie inside the core. The server rejects intersecting buildings, virtual footprints, parks and benches, and clearance of 1.5 m or less from mapped streets or paths. The same street graph applies before and after. The prepared parcel is 14 × 11 m, rotated 18°, about 88 m east and 306 m south of the centre.

The original recommended path retains its ordered junctions when the scene changes. Measure that same path at identical speed, weather and departure before selecting a new winner. Occlusion cannot increase its direct sunlight. A longer reroute may have more sun seconds even while its sunlit percentage falls.

## Walking search

[Routing](../backend/helios/routes.py) first snaps each endpoint to the closest mapped junction within 40 m. Metrics start and end at the snapped nodes. Verify access to each entrance on site. No straight-line transfer across an unconnected road is inserted. Unsupported coordinates, the same endpoint and disconnected destinations return actionable errors.

Calculate shortest distance `D` with Dijkstra. A minute allowance `m` gives `B = 60m` seconds. A percent allowance `p` gives `B = D × p / (100 × speed)` seconds. Choose one. Filter against `min(3500, D + B × speed)` metres **before rounding**. At night, return the fastest path and still classify the samples if the walk crosses sunrise.

For daylight, a priority queue orders simple paths by distance travelled plus the reverse Dijkstra lower bound. It cannot revisit a junction. Exhaust small searches. Larger ones retain the shortest-first prefix when they reach 768 complete paths, 24,000 popped states or 240,000 sample visits. Supplement a truncated search with up to 48 diverse candidates chosen from single-via paths, connecting edges and ten overlap-penalised searches. These proposals use a fixed horizon and pass the original cap before ranking. The service labels a bounded result as potentially incomplete. Relaxing the allowance no longer discards an earlier winner at the cutoff.

For each directed edge of length `L`, use `ceil(L / spacing)` equal pieces, where spacing is 2–20 m. A single candidate may contain at most 3,000 samples. The default is 5 m. Evaluate the spatial midpoint at the nearest second to its arrival, using cumulative distance divided by speed. Only the same midpoint at the same second can reuse a ray. Time contributions use unrounded lengths.

| Preference | Ranking within budget |
|---|---|
| Fastest | Minimum walking seconds |
| Sunniest | Maximum confirmed sun seconds / **total** seconds |
| Shaded | Maximum confirmed shade seconds / **total** seconds |
| Balanced | Minimum total seconds × (1 + 0.65 × undesirable fraction) |

Winter undesirable time is shade, night and unknown. From April through September it is sun and unknown. This is a seasonal preference for Delhi. Fractions tie at twelve decimal places, then shorter time and deterministic node order break ties. Sun, shade, night and unknown partition the walk. Subtract the fastest path's actual sunlight to get the absolute gain. The route ID is a truncated SHA-256 of topology version, dataset and ordered node IDs. It is a display identifier with no authorisation role.

### Independent check and result

[verify_walk.py](../scripts/verify_walk.py) builds positions from inverse WGS84 geodesics and bearings, runs a separate heap and simple-path enumeration, computes [NREL SPA with pvlib](https://pvlib-python.readthedocs.io/en/stable/reference/generated/pvlib.solarposition.spa_python.html) and tests explicit finite wall intersections. Only after constructing the reference does it import the production calculations. It verifies the path set, preference winners, segment order, times and states, fixed-route estimates and zero-detour result. It does not independently survey the streets.

| Scenario | Walking s | Sun s | Sunlit share | Extra walk over baseline fastest |
|---|---:|---:|---:|---:|
| Original fastest | 364.647 | 178.635 | 48.99% | — |
| Original sunnier | 451.477 | 413.371 | 91.56% | 86.830 s |
| Fixed sunnier path under either tower | 451.477 | 388.212 | 85.99% | 86.830 s |
| New winner under either tower | 540.626 | 476.820 | 88.20% | 175.979 s |

The demo contains 598 eligible paths, 104,254 sample visits and 9,604 unique timed rays. The two solar implementations differ by less than 0.002° in both axes at departure. All returned segment states agree for all three skyline cases. The original gain of **234.737 s** depends on assumed heights. [Varying the imputed heights by ±20%](DATA_SOURCES.md) gives 171.398–246.399 s in two sensitivity runs. This range is a pair of what-if results, without a statistical confidence level.

## ShadowClock and calibration

[The synthetic reference](../contracts/lens-reference.png) uses a separately projected pinhole scene, a 1.2 m vertical rod and a known ground frame. [The generator](../scripts/lens_reference.py) derives light with NREL SPA. Four visible corners constrain a plane, and an independent fifth point tests it. A real photograph needs its own ground measurements.

For annotations, [Lens](../backend/helios/lens.py) uses [OpenCV planar homography](https://docs.opencv.org/4.x/d9/d0c/group__calib3d.html) from 4–12 correspondences. It checks spacing, general position, numerical conditioning, horizon crossings and extrapolation. Transform only points on the ground. The annotated top is a visual reference. The measured height supplies the vertical dimension. Reprojection must be at most 3 px RMS and 6 px per point. A holdout must be within the larger of 2 cm and 2% of the ground-control bounding-box diagonal. A fit on four corners alone cannot establish accuracy.

Compute the ground length between the reference base and shadow tip, or enter an actual length directly. If the orientation of positive ground Y is known, add that true bearing to `atan2(Δx, Δy)` in degrees. A handset pointing direction by itself cannot orient a photograph. The target altitude is `atan2(height, length)`. Apply the entered absolute error to both quantities in opposite directions for conservative bounds, with a 0.02° floor.

Search each local calendar day for up to seven consecutive days. Bound possible solar movement at 0.0045°/s, prune incompatible time spans and refine remaining windows down to seconds. Bearing uses circular distance across 0°. Merge contiguous matches. A coarse minute search with a local second pass supplies a representative time per window. Without a bearing, morning and afternoon can both fit. The example finds **09:35:11–09:44:57 IST**, including 09:40. The interval is conditional on geometry and tolerances. No EXIF time enters the calculation.

## ThermalCity

[thermal.py](../backend/helios/thermal.py) removes building interiors from the selected grid (6–32 cells per side). Each outdoor point has a current ray, a 144-bin day in 10-minute midpoints, and fifteen 2-minute midpoints for the next 30 minutes. The next transition is the first sampled state change, including across midnight. Brief changes between samples may be missed. Unknown rays add neither sun nor shade. Rank verified mapped public spaces by the next 30 minutes or by daily sunlight, with stable tie breaking.

The relative preference score is an illustrative, dimensionless 0–100 comparison. Temperature T is in °C, wind speed v in m/s, relative humidity RH and cloud C in percent. Set M to confirmed minutes over the next 30 minutes. For route context substitute 30 times its sunlit fraction.

```text
adjusted minutes = M × (1 − C/100)
offset = T − 22 + 6 × adjusted minutes / 30 − 2 × sqrt(v)
comfort = max(0, 100 − 3 × abs(offset) − 0.2 × abs(RH − 50))
```

The coefficients express an assumed preference for moderate conditions. The display is rounded to one decimal. Fog does not change this geometric or relative comfort calculation. [Winterverse](WINTERVERSE.md) uses the same outdoor rays for a separate 24-hour building, park, electricity, traffic and shelter study. No surface temperature, thermal-camera measurement or physiological safety conclusion is inferred.
