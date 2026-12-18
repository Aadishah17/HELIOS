# Winter Walk · Connaught Place

**At 08:00, walking 1 min 27 s farther buys 3 min 55 s more modelled direct sun.** In simulated fog HELIOS recommends the fastest walk. The route timings, shadows and clear-sky exposure totals stay fixed.

## Reproduce the comparison

Open [Route on AWS](https://main.d1c4je2njhvj3c.amplifyapp.com/route) with the demo endpoints and no virtual buildings. On a narrow phone screen, tap **Adjust walk** to expand the panel. You can also [run the demo locally](../README.md#start-the-local-demo).

1. Select **Winter Walk**. Check **Clear**, **17 December 2026**, **08:00 IST** and **AWS** (or **Local** for the local build). The solid gold line is the sunnier walk, the dashed blue line the fastest. Look for the check mark and the word **Recommended**.
2. Choose **Fog**. The two lines, walking times and clear-sky exposure totals stay put. The recommendation moves to Fastest because the extra direct sun may not materialise. This is a simulated decision scenario. It makes no claim about weather forecasts or route safety.
3. Choose **Clear**, then **Change time or skyline in Twin**. Change the top departure time to **09:00**. The sunnier geometry changes. The detour now costs 1 min 19 s and gains 1 min 20 s of modelled sun. Set **07:30** to see incomplete coverage or **22:00** to see night fallback.
4. To test a building change, return to **08:30**, select **Add demo tower** in Skyline and then **Undo**. The 52 m tower changes the sunnier walk from 442.423 s to 431.995 s of modelled direct sun. At 09:00 this tower does not change the compared routes.
5. Return to **Route** and choose **All routes** to restore the regular preference controls. Review the [recorded AWS request and selected response fields](evidence/aws/winter-walk.json) separately.

## Demo inputs and modelled results

Rajiv Chowk Metro Gate No 3 (77.2207506, 28.6336414) to Palika Park (77.2189787, 28.6307185), longitude first. Dataset `cp-20261217-22da7a62cc`, 17 December 2026, Asia/Kolkata (UTC+05:30), 1.35 m/s, maximum sample spacing 5 m. The values below are seconds displayed to three decimals. The [portable fixture](../contracts/winter-walk.json) keeps full response precision, IDs, deltas, warnings and inputs for seven cases.

| IST | Walk | Walk time | Direct sun | Shade | Unknown | Night |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 08:00 Clear or Fog | Fastest | 364.647 | 178.635 | 186.012 | 0 | 0 |
| 08:00 Clear or Fog | Sunnier | 451.477 | 413.371 | 38.105 | 0 | 0 |
| 09:00 Clear | Fastest | 364.647 | 360.421 | 4.226 | 0 | 0 |
| 09:00 Clear | Sunnier | 443.233 | 439.972 | 3.260 | 0 | 0 |

These are simulations. The [building data](DATA_SOURCES.md) contain estimated heights. A coverage warning means some samples cannot be classified reliably. Unknown exposure never receives sun credit. Extra sunlight includes time spent walking farther.

## Contract and selection

Send the fixture's `request` object to `POST /api/v1/routes/compare` or as the `walk` in `POST /api/v1/simulation/compare`. The existing FastAPI app and Lambda handler use the same function. An omitted `winterWalk` keeps normal preferences and existing detour behaviour. An empty `winterWalk: {}` means Clear. Set `winterWalk.weatherScenario` to `"clear"` or `"fog"`. Unsupported values return HTTP 422. This toggle is independent of the numeric Winterverse fog input.

The web mode sets the three-minute budget. A direct API caller can request less. The engine filters loop-free paths by unrounded candidate duration minus fastest duration, inclusive of the smaller of 180 seconds and the requested limit. Existing solar rays use estimated arrival at each sample midpoint. The original sun-fraction ranking, duration and path tie-breaks are unchanged. A scenario is part of both the query and calculation cache keys.

Match `data.winterWalk.fastestRouteId`, `sunnierRouteId` and `recommendedRouteId` to `data.routes`. A missing useful alternative is represented by a null sunnier ID. The standard route list can still include multiple preference labels for one path. The panel uses the distinct IDs, `addedSeconds` and `gainedSunSeconds` from the response. The full route objects retain the line geometry, ordered segments and separate exposure totals.

| Reason code | Recommendation |
| --- | --- |
| SUN_GAIN | The distinct highest-ranked sunny option adds direct sun with complete coverage on both walks. |
| FOG | Fastest. Keep the positive-gain alternative visible with its unchanged clear-sky estimates. |
| INCOMPLETE | Fastest. A compared walk has unknown exposure. Show the modelled alternative with a warning. |
| NIGHT | Fastest only. The sun is below the horizon at departure. |
| SAME_PATH, NO_GAIN, NO_ALTERNATIVE | Fastest. Do not display a duplicate or unsupported alternative. |

A bounded search is called out separately. The reference 08:00 calculation enumerated all 598 walks. Pending requests can retain labelled previous cards and lines. Errors show a retry action and remove the failed comparison. The older Android client accepts extra response keys. The optional Kotlin request field preserves the scenario across handoff and stays absent for ordinary walks. There is no new Android mode selector.

## Verification on 18 December 2026

Use the project Python 3.12 environment with the repository and backend on PYTHONPATH. Run web checks inside web and Gradle checks inside android. The Playwright suite needs the local API on port 8000.

| Check | Observed |
| --- | --- |
| `python -W error::DeprecationWarning -m pytest backend/tests -q --cov=backend/helios --cov-branch --cov-fail-under=90` | 142 passed on Windows, POSIX restart test skipped, 95.30% coverage. The focused Ubuntu run passed all seven checks, including that restart test and the local Lambda adapter. |
| `python -m scripts.export_contracts --check`, `python -m scripts.describe_api --check`, `python -m scripts.verify_walk --check` | OpenAPI, fixtures, reference and independent walk audit passed. Ruff and mypy passed. |
| `npm run contract`, `npm run typecheck`, `npm run lint`, `npm run format:check`, `npm run build` | Generated types, static checks and production budgets passed. Vite flagged the lazy map chunk size. |
| `npm run test:coverage`, `npm run e2e` | 54 unit and component tests and 18 Chromium tests passed. Includes a delayed older response, 503 failure, mobile, tower, unknown coverage and night. |
| `.\gradlew.bat --offline --no-daemon testDebugUnitTest assembleDebug assembleDebugAndroidTest lintDebug` | 21 JVM tests passed, both APKs built and lint passed. Nine connected tests passed on the API 37 emulator. The opt-in cloud test also passed, with matching Lambda reports for baseline, Clear and Fog. No physical phone was tested. |
| Mumbai API and Amplify | All 25 hosted files matched the release bundle. Seven browser calculations matched Lambda reports, covering Clear, Fog, a Twin time change, the skyline before and after adding the tower, incomplete coverage and night. |
| Infrastructure | 53 tests passed, including retry and error handling for the Amplify upload. The public API accepted Fog and rejected an unsupported scenario with HTTP 422. |

The [live verification report](evidence/aws/winter-walk.json) records route comparisons, image and bundle hashes, and AWS traces. The selector is available on the web. Android supports scenario requests and handoff. The earlier local video predates this release.

![The hosted Winter Walk panel recommends Fastest in simulated fog](evidence/aws/winter-walk-fog.png)
