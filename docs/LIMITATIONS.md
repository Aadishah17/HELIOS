# Reading HELIOS results

## Delhi coverage

City walk estimates distance and time on a bidirectional graph of mapped paths. Both endpoints must be within 200 metres of a mapped path and connect to a common component. The distance excludes the gaps to the pins. Mapped ways can omit a gate, a crossing restriction, or an inaccessible section of a bridge. Check the route before relying on it.

Local studies calculate sunlight within a window around the selected centre. The service reduces the radius from 660 m to as little as 150 m in dense neighbourhoods. It rejects a request if the geometry is still too large. Boundary coverage, unmapped buildings and inferred heights all affect the shadows. The map is a dated snapshot.

## What the map can establish

The [frozen Connaught Place study](DATA_SOURCES.md) covers 1.7424 km² with additional surrounding data. The route network is pedestrian-only and has disconnected components. A path in these data may be closed, inaccessible or unsafe in the field. The example passes steps at Gate 3. There is no step-free routing guarantee. A bench or park marker describes a mapped location, with no information about current seating, access or occupancy.

Only **one of 440** building footprints in the core has a recorded height. Floor counts, categories and a default supply the rest. Multiplying the inferred heights by 0.8 and 1.2 changes the demo gain from 234.74 seconds to 171.40 and 246.40 seconds across the two studies. These are sensitivity runs. They give no probability of seeing those conditions. Buildings are opaque prisms on level ground. Trees, vehicles, awnings, roof details, nearby hills and reflected light can change what a walker experiences. Low-angle rays can leave the map and enter the unknown category.

The 3D view previews sunshine while the clock moves. The reported numbers come from geometric tests. Walking pace is constant and the simulation has no crossing wait model. The budget is enforced before rounding. The sunniest score rewards the share of the walk in direct sun, so another route could provide more absolute minutes. The independent audit exhausted the demo's 598 feasible paths. Larger searches are bounded and labelled best found. The tower changes shadows only. It adds no tenants or streets.

## Interpreting an experiment

- **Lens.** The reference is a rendering. Real measurements require a vertical object, a level plane, physical distances and an appropriate date and location. A four-corner fit can be exact even with bad inputs. Use an independent check and a known true bearing if available. Morning and afternoon solutions can both be plausible. Camera perspective, lens distortion, slope, diffuse edges and leaning objects affect the interval. It cannot authenticate a photograph.
- **Thermal.** A colour represents a selected geometric exposure, time fraction or relative preference score. HELIOS has no infrared or meteorological sensor feed. The illustrative score has no medical or occupational meaning. Sampled transitions can miss short shadows.
- **Winterverse.** See [parameters and assumptions](WINTERVERSE.md). The hourly heat balance uses representative facade points and synthetic loads, with no calibrated indoor thermal mass, measured window dimensions or utility records. The 24-hour clock begins at the selected instant. A late shock can extend past the horizon. People in transit and queues carry forward to the final reported hour. Fractional occupancy is expected flow. Fog is a control dial, with no live road observations. Shelter capacity and availability are fictional.
- **Sharing.** The stored snapshot fixes its model and dataset. Use an explicit recalculation for a new study. A revoked link can no longer resolve but cannot recall downloaded copies. The browser owner key is tied to the original session. The emulator and browser must reach the same service. Offline maps and old results can outlive a network session. Inspect the source and timestamp.

## Operational boundaries

Local performance depends on available memory and graphics acceleration. The [desktop software run](evidence/web/performance.json) reached 59.9 frames/s during zoom with a temporary reduction in map detail. Headless results cannot establish physical display performance. A phone-sized desktop browser window does not measure handset performance. Use 2D on constrained devices. Concurrent test runners can exhaust the local per-address rate budget. Run suites sequentially and respect Retry-After.

[Verification](TESTING.md) distinguishes local checks from remaining physical Android, live cloud, release-signing, verified-domain and hosted CI checks. No public service or uptime guarantee is implied. See [security](SECURITY.md) before distributing a build.
