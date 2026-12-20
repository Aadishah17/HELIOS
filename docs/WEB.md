# HELIOS web

Use the [Delhi selector](../web/src/delhi/Delhi.tsx) with the local API. You can search by name, place a pin by touch or use the keyboard. The [browser tests](../web/e2e/delhi.spec.ts) cover narrow displays, network retries, city walking estimates, returning to the original walk and the accessible name of the area selector.

## Design and performance choices

The laptop is the initial planning surface over broadband. Mobile 4G users retain the same interactive route summary and controls. The HELIOS web maintainer owns WCAG 2.2 AA review. The public, login-free app has no search-indexing dependency.

Targets for p75 are [LCP 2,500 ms, INP 200 ms and CLS 0.1](https://web.dev/articles/vitals). Aim for Lighthouse accessibility 95, performance 85, initial interactive scene under 5 seconds and warm routes under 3 seconds. Separate the initial UI (200 KiB gzip target) and feature chunks (80 KiB each) from deferred 3D engines. No field measurements are implied by these budgets.

Use [Vite](https://vite.dev/guide/) and [React](https://react.dev/) for the interactive, statically hosted client. Coordinate server-owned physics with TanStack Query and cancellable requests. Use React Router to make each workspace reachable, Zustand for local state and Tailwind tokens from the brief. The product is a map, so search and solar controls stay available while the task panel changes.

## Visual pass

- AMOLED palette with black #000000, panel #080A0D and raised surface #14181E. Sunlight #FFB547, shadow #527BCE and text #F8FAFC retain their original roles.
- Space Grotesk carries headings, Inter the controls, JetBrains Mono the measurements. Serve fonts locally.
- Keep controls left-aligned and readings inline. Make the sunlit street geometry the dominant image. Reserve strong gold for the active path, sun and primary action.

```text
[orbit skyline]   [search]         [date/time]   [source]   [demo]  [help]
[Explore] [walk endpoints]   [                  solar direction           ]
[Route  ] [preferences   ]   [          3D buildings and two walks        ]
[Twin   ] [walk outcomes ]   [                                     zoom  ]
[Lens   ] [save & share  ]   [             street labels                  ]
[Thermal]                    [   playback and sunrise / sunset track      ]
[Saved  ]
```

The design review favours a single spatial comparison with a time dial over a grid of generic statistics. On small screens the map shares the viewport with a collapsible task panel. A flat analytical view covers unsupported WebGL devices.

## Run the local application

Start the shared service on `127.0.0.1:8000` with the prepared Connaught Place data. From `web/`, use Node 22.12 or later and run `npm ci` followed by `npm run dev`. Open [the local workspace](http://127.0.0.1:5173/route). For production behaviour including offline support, run `npm run build` then `npm run preview` and open [the production preview](http://127.0.0.1:4173/route). Both servers proxy `/api` to the local service.

For hosting, set `VITE_WEB_URL` to the public HTTPS origin without a trailing slash and `VITE_API_BASE_URL` to the HTTPS API ending in `/api/v1`. The local QR origin is `helios.example`. That placeholder cannot open a deployed site. Scan inside the native client or paste the manual code in **Saved → Open shared snapshot** on a client using the same backend. The server determines whether results say Local or AWS.

The production build collects notices for all 50 runtime packages in the lockfile, including the three OFL fonts, into `dist/NOTICES.txt`. Select the source indicator, then **Font and software licences**. Notices are part of the offline shell. The map carries separate [OpenStreetMap attribution](DATA_SOURCES.md).

On a portrait phone the first panel shows two walk cards. Choose **Adjust walk** or tap the route title to expose the two endpoint selectors, detour and route preference. Minimise the sheet for more map space. In landscape the controls move back to the left.

**Launch Demo** resets the whole workspace. The individual study and skyline resets affect only those parts of the scenario. Walking times use minutes and seconds. In **Thermal**, the map uses the same ranks as the ten listed places. Close markers use leader lines or group together on a small map. The list keeps all ten places available even when a marker is off-screen. When durations tie, the other sunlight measure breaks the tie, followed by name and map ID. Choosing a place reveals **Walk to this spot**.

**Winterverse** rounds the headline estimates for readability. The hourly view keeps the more precise calculations and shows how much the skyline changes each metric with weather held constant. The chart, selected hour and tables use the same underlying values. Scroll cues indicate when more records are available.

## A reproducible walk

These values come from the [shared fixtures](../contracts/fixtures/) for model 1.1.1, schema 1.1.0 and dataset `cp-20261217-22da7a62cc`. The application reads the API at runtime.

1. Choose **Launch Demo**. At 08:00 IST on 17 December 2026, travel from Rajiv Chowk Metro Gate No 3 to Palika Park with a three-minute allowance. The fastest walk takes 364.65 seconds with 178.63 seconds in direct sun. The sunniest recommendation takes 451.48 seconds with 413.37 seconds in direct sun. The gain is 3 min 55 s for 1 min 27 s extra walking. Select a row to inspect distance, segment states, time after dark and uncertainty. Scrub or play the timeline, then reset.
2. In **Twin** select **Add demo tower**. The 52 m tower shifts the outdoor point from sun to shade. Daily direct sun falls from 540 to 510 minutes, and exposure in the next 30 minutes drops from 30 to 14 minutes. Relative comfort changes from 81 to 71.4 out of 100. The fixed path and re-optimised paths are shown separately. Undo restores the original skyline.
3. In **Twin → Winterverse** choose **Cold wave** and **50-storey study**. The 160 m tower occupies the demo parcel. The hourly model compares the reference, changed weather without edits and identical weather with edits. Peak simulated shelter occupancy is about 169 of 180 places. Reduce **Shelter places** to 120 in **Assumptions** to see the queue. **Explore hourly effects** provides a keyboard-operable chart, a linked effects explanation, all hourly values, totals and assumptions. **Reset study** restores the clear 15 °C reference and model defaults while keeping skyline edits. **Launch Demo** resets the entire scene.
4. Use **Comfort map** to inspect the same simulated weather in **Thermal**, change the layer and rank public spaces. Choose **Walk to this spot** to update the destination. Cloud attenuation affects adjusted exposure. Fog affects visibility and simulated vehicle delays. Neither changes solar direction.
5. In **Lens → Photo**, load the synthetic example, inspect calibration, then estimate time. The independent check recovers 09:40 IST with a 09:35:11–09:44:57 interval in the fixture. **Reconstruct in Twin** applies the selected instant and refreshes Winterverse. The next change to departure clears the Lens selection.
6. Share the scene or save it to the tab. Receivers see a read-only snapshot with the stored route and hourly simulation. They must choose **Recalculate with current conditions** to edit the study. Resolve either a QR link or a 43-character manual code. The owner can revoke links or delete the underlying scenario from **Saved**.

### Interpretation

The cold-wave study uses `winterverse-1.0.0`. It simulates 21,078.95 kWh of heat demand and 17,386.65 kWh of electricity used over 24 hours. Peak power is 900 kW and the maximum simulated delay is 14.97 minutes per vehicle. Compare changed weather before and after the tower to isolate 1.13 kWh of additional heat demand. Mean direct sunlight across 92 outdoor samples in Palika Park falls from 463.64 to 451.79 minutes. Weather, capacities, energy, traffic, comfort and shelter demand are illustrative. No live forecast or occupancy feed is implied.

## Map, data flow and privacy

MapLibre supplies the camera and locally sourced street and label layers. Three.js uses the same WebGL context and converts the Mercator projection into local east, north and up using the centre's metre scale. A negative Y scale maps north to decreasing map Y. Outward normals are preserved across this reflection. Back faces cast shadows within an elevation-adjusted frustum. The renderer previews daylight during scrubbing. Server calculations resume after 300 ms of stability, with request cancellation and query keys tied to the specific input. The service computes exposure and 2D polygons. A canvas fallback retains panning, zoom, picking, overlays and the analytical view when WebGL fails. The map needs no external tile or font requests.

A shared URL keeps its expiring reader token in the fragment. The receiver strips the fragment at confirmation. The encrypted owner capability and snapshot references live in session storage. The non-extractable AES-GCM key resides in IndexedDB. The web client asks before sharing selected locations, including building centres away from the demonstration parcel. Moving a location invalidates its earlier approval. Including the exact camera centre requires a separate choice. Saves and links default to the public neighbourhood centre. The preview shows the selected point, map centre, camera orientation and Lens inputs. Closing the dialog cancels pending reads. If a link was already being created, the app retains the controls to revoke it in **Saved**. The browser never requests GPS or uploads photo bytes. The Lens decoder accepts bounded still JPEG, PNG or WebP files up to 12 MiB, 16 megapixels and 8192 pixels on either side. Only measurements and calibration coordinates reach the API.

### Offline browser demo

In the production preview, use **Settings → Save public demo** while connected. On a fresh offline load, the original walk, map, thermal data and hourly simulation remain available with an offline banner, source and calculation time. Reconnect to edit or run fresh comparisons. **Clear demo** removes that public data package. Install using the browser menu or the in-app prompt when the browser offers one.

The generated service worker uses a versioned allowlist of public shell assets and an explicit set of offline navigation paths. It skips share navigation, requests with parameters or authorization, all API paths and private responses. The opt-in data download fetches the public area and pristine defaults independently of the active scene. It validates model, source and dataset compatibility before caching and on restoration. The client checks the Winterverse version, simulation marker, recommended route, settings and 24 matching time samples in all three runs for live, cached and frozen reports.

The download starts with one request for the public neighbourhood, then fetches up to two datasets every half second. Closing Settings cancels pending work. A new package replaces the previous copy only after all 12 datasets pass validation.

For reads and calculations, the browser retries HTTP 429 once within the original 27-second deadline. It waits one second when the gateway omits the delay and honours a two-second delay when requested. Longer or unrecognised delays are left to the user. The browser never automatically retries a save, a deletion or a request that uses a private link.

## Reproduce browser verification

From `web/` with the local Python service on port 8000, run these commands in PowerShell. Playwright starts its own production preview on 4174. Keep bulk API tests and Android runs separate from the browser suite. A combined run reached the server's per-IP limit of 240 requests in a minute and displayed the expected retry prompt. Allow a minute after such a run.

```powershell
npm ci
npm audit
npm run contract
npm run typecheck
npm run lint
npm run format:check
npm run test:coverage
npm run build
npx --no-install playwright install chromium
$env:HELIOS_EVIDENCE = '1'
npm run e2e
$env:HELIOS_FULL_CHROMIUM = '1'
npm run e2e -- performance.spec.ts
Remove-Item Env:HELIOS_FULL_CHROMIUM, Env:HELIOS_EVIDENCE
```

The evidence flag refreshes the [screenshots and measurements](evidence/web/). Omit it to avoid writing new captures. The tests use public demo inputs. Transfer tests disable screenshots, traces and video. Comparisons to stored fixtures tolerate platform variation under 0.00000005 on fractional outputs. Integer counts, IDs, timestamps and sequence order remain exact. The read-only handoff compares the complete snapshot exactly.

On 20 December 2026, the Windows x64 build passed formatting, lint, type checking, npm audit and production compilation. Vitest passed 90 tests. Its jsdom run measured 65.03% statement coverage overall and 92.55% in Winterverse. Browser tests exercise WebGL, service workers, encrypted sessions and canvas interactions separately.

The build budget script measured 122.2 KiB of gzipped initial JavaScript, 3.2–11.5 KiB per deferred feature and 421.3 KiB for the separate 3D map module. Vite still warns about the map chunk over 500 kB uncompressed. These script budgets exclude the separate map worker, fonts, styles and API payloads.

The production preview passed 22 tests in Chromium, 19 in Firefox and 21 in WebKit. The [test fixture](../web/e2e/budget.ts) delays cases at high request volume to keep the service limits in force. The suite checks keyboard focus, selected axe rules, the offline notice, automatic recovery from a brief rate limit, access to map controls and scenario changes. The mobile tests include 320 × 568 and 390 × 844 viewports. Manual screen reader testing, physical device performance and field web vitals remain open.

At the public outdoor probe the API changed from sunlight to shade after adding the 52 m tower. The [render check](evidence/web/shadow-probe.json) measured brightness falling from 102.635 to 36.014 in 3D and from 91.476 to 40.163 in 2D. Disabling shadows restored brightness to 101.547 and 102.609 respectively. These samples verify a visual change at one point. Route exposure still comes from the geometric model.

### Rendering policy

At rest the map targets 1.5–1.8 drawing pixels per CSS pixel. Extra detail is capped at four million pixels, with a floor of one drawing pixel per CSS pixel. The shared WebGL context uses a single pass for the shadow receiver and reuses the filtered shadow map as the camera moves. The 3D renderer draws buildings and their shadows throughout a zoom.

When the browser reports a software renderer, camera motion temporarily uses a smaller drawing buffer and hides fine roof outlines. The motion budget is about 300,000 pixels with a minimum scale of 0.55. Full detail returns 130 ms after the last movement ends. GPU rendering keeps the full buffer throughout by default. **Reduce map detail** enables the motion budget on any renderer, hides roof outlines, limits the stationary scale to 1 and changes shadow resolution from 2048 to 1024. The renderer name stays in the browser during normal use.

Route strokes, endpoint controls and route labels stay at screen resolution. The overlay projects each route vertex once and draws adjacent segments with the same exposure as one path. With exposure enabled, the [demo regression test](../web/test/overlay.test.tsx) uses 279 projections and 12 exposure paths, down from 1,107 and 275. The simulation inputs and server calculations are unchanged.

### Measured local performance

Both [full Chromium](evidence/web/performance-full-chromium.json) and [Chromium with SwiftShader](evidence/web/performance.json) used build 160.0.8195.19 on the same Windows desktop. The first two rows use ANGLE on Intel Graphics with Direct3D 11. The last two use software rendering.

| Renderer | CSS viewport | Scene ready | Warm comparison, four runs | Whole window, FPS | Active FPS | Median / p95 gap |
|---|---:|---:|---:|---:|---:|---:|
| Intel | 1440 × 900 | 1,108 ms | 29–68 ms | 204.4 | 204.6 | 4 / 8 ms |
| Intel | 390 × 844 | 1,089 ms | 31–42 ms | 231.0 | 231.2 | 4 / 4 ms |
| SwiftShader | 1440 × 900 | 1,354 ms | 92–105 ms | 59.6 | 59.8 | 17 / 17 ms |
| SwiftShader | 390 × 844 | 1,114 ms | 64–83 ms | 59.7 | 59.8 | 17 / 17 ms |

The [previous desktop software run](evidence/web/performance-before-amoled.json) recorded 26.9 FPS with a median gap of 33 ms. Three consecutive desktop software runs on 19 December measured 59.8, 59.9 and 59.6 FPS across the test window. The table shows the last run, with 257 frames in 4,312 ms. An earlier check during heavy CPU use measured 50.7 FPS, so 60 FPS is a target and varies with system load. During zoom, the desktop drawing buffer went from 1,484 pixels wide to 598 on SwiftShader and stayed at 1,484 on Intel. The [browser test](../web/e2e/performance.spec.ts) verifies route movement, resolution recovery after zoom and drag, and switching reduced detail on and off.

Readiness includes two animation frames after the map, routes and enabled comparison action appear. Warm times span the automated click through the local response body. During about 4.3 seconds of alternating zoom, the probe counts animation frames with at least one WebGL clear. Whole-window FPS includes startup. Active FPS divides the number of intervals by the time between the first and last counted frames. Both measure browser submissions. These headless rates can exceed physical display refresh. The smaller viewport uses the same desktop hardware. A phone's GPU, display, network and battery behaviour remain unmeasured.
