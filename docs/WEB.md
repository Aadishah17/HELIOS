# HELIOS web

## Design and performance choices

The laptop is the initial planning surface over broadband. Mobile 4G users retain the same interactive route summary and controls. The HELIOS web maintainer owns WCAG 2.2 AA review. The public, login-free app has no search-indexing dependency.

Targets for p75 are [LCP 2,500 ms, INP 200 ms and CLS 0.1](https://web.dev/articles/vitals). Aim for Lighthouse accessibility 95, performance 85, initial interactive scene under 5 seconds and warm routes under 3 seconds. Separate the initial UI (200 KiB gzip target) and feature chunks (80 KiB each) from deferred 3D engines. No field measurements are implied by these budgets.

Use [Vite](https://vite.dev/guide/) and [React](https://react.dev/) for the interactive, statically hosted client. Coordinate server-owned physics with TanStack Query and cancellable requests. Use React Router to make each workspace reachable, Zustand for local state and Tailwind tokens from the brief. The product is a map, so search and solar controls stay available while the task panel changes.

## Visual pass

- Palette from the brief — ink #070B14, panel #101827, raised #172235, sunlight #FFB547, shadow #527BCE, text #F8FAFC.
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

A shared URL keeps its expiring reader token in the fragment. The receiver strips the fragment at confirmation. The encrypted owner capability and snapshot references live in session storage. The non-extractable AES-GCM key resides in IndexedDB. Private selections require explicit link consent. The preview shows the selected point, map centre, camera orientation and Lens inputs. The browser never requests GPS or uploads photo bytes. The Lens decoder accepts bounded still JPEG, PNG or WebP files up to 12 MiB, 16 megapixels and 8192 pixels on either side. Only measurements and calibration coordinates reach the API.

### Offline browser demo

In the production preview, use **Settings → Save public demo** while connected. On a fresh offline load, the original walk, map, thermal data and hourly simulation remain available with an offline banner, source and calculation time. Reconnect to edit or run fresh comparisons. **Clear demo** removes that public data package. Install using the browser menu or the in-app prompt when the browser offers one.

The generated service worker uses a versioned allowlist of public shell assets and an explicit set of offline navigation paths. It skips share navigation, requests with parameters or authorization, all API paths and private responses. The opt-in data download fetches the public area and pristine defaults independently of the active scene. It validates model, source and dataset compatibility before caching and on restoration. The client checks the Winterverse version, simulation marker, recommended route, settings and 24 matching time samples in all three runs for live, cached and frozen reports.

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

Windows x64 with Node 26.3.1 and npm 11.17.0 passed format, lint, typecheck, production build, unchanged generated API declarations and a zero-finding npm audit. Vitest passed 42 tests. Its jsdom run measured 58.29% statement coverage overall and 90.87% in the Winterverse folder. Real WebGL, service worker, encrypted session and canvas flows run separately in Chromium and are outside that coverage measurement.

The build budget script measured 118.8 KiB of gzipped initial JavaScript, 3.1–10.9 KiB per deferred feature and 420.8 KiB for the separate 3D map module. Vite still warns about the map chunk over 500 kB uncompressed. These script budgets exclude the separate map worker, fonts, styles and API payloads.

All 15 production browser tests passed on 18 December 2026 in 1.7 minutes on the final clean build. The [test fixture](../web/e2e/budget.ts) records request times and delays the next case at high volume. The application limit stays in force. Nine axe checks found no violations of the selected WCAG 2.0–2.2 A and AA rules. This leaves manual assistive technology review, cross-browser testing, physical device performance and field web vitals open. Portrait layout checks at 320, 360, 390 and 768 CSS pixels verify that the compact panel ends after the actions. At 390 × 844, expanding the panel exposes both endpoint buttons and swapping twice restores the journey.

At the public outdoor probe the API changed from sunlight to shade after adding the 52 m tower. The [render check](evidence/web/shadow-probe.json) measured brightness falling from 97.09 to 34.89 in 3D and from 86.01 to 38.81 in 2D. Disabling shadows restored brightness to 95.95 and 97.18 respectively. These samples verify a visual change at one point. Route exposure still comes from the geometric model.

### Measured local performance

Both [full Chromium](evidence/web/performance-full-chromium.json) and [Chromium with SwiftShader](evidence/web/performance.json) used build 160.0.8195.19 on the same Windows desktop. The first two rows use ANGLE on Intel Graphics with Direct3D 11. The last two use software rendering.

| Renderer | CSS viewport | Scene ready | Warm comparison, four runs | WebGL submissions per second |
|---|---:|---:|---:|---:|
| Intel | 1440 × 900 | 1,207 ms | 32–43 ms | 182.0 |
| Intel | 390 × 844 | 1,037 ms | 28–115 ms | 235.3 |
| SwiftShader | 1440 × 900 | 1,356 ms | 97–102 ms | 26.9 |
| SwiftShader | 390 × 844 | 1,204 ms | 82–111 ms | 40.4 |

Readiness includes two animation frames after the map, routes and enabled comparison action appear. Warm times span the automated click through the local response body. During about 4.3 seconds of alternating zoom, the probe counts animation frames with at least one WebGL clear. Headless submissions can exceed display refresh. SwiftShader missed the desktop 60 FPS target. The smaller viewport uses the same host GPU or software renderer. A phone's GPU, display, network and battery behaviour remain unmeasured.
