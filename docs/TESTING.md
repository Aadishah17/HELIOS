# Release verification

## Delhi release checks

On 20 December 2026, the [local release](../README.md#explore-delhi-locally) used index `dl-261219-e89c400a6`. Rebuilding from the [documented extract](DATA_SOURCES.md#delhi-nct-index) reproduced the database and manifest byte for byte. The hosted demo still uses Connaught Place.

| Check | Local result |
| --- | --- |
| Service and API | 170 tests passed with 95% coverage. Windows skipped the Unix socket check. The schema, example responses, walk reference and 14 winter scenarios matched. |
| Web | 106 unit tests and 25 Chromium cases passed, including keyboard access, reconnect and the [Khan Market walk](evidence/web/delhi-walk.png). The production build and dependency audit passed. |
| Android | 32 JVM tests passed with the directory check enabled. Lint and both debug builds passed. On an API 37 emulator, 10 native and storage tests, two service tests and the [Delhi flow](../android/app/src/androidTest/kotlin/dev/helios/walk/DelhiFlowTest.kt) passed. |
| Handoffs | The browser and emulator completed two round trips, including the cold wave. Both clients cleared their test data. |
| Packaging | 61 infrastructure tests passed. SAM template validation and offline staging checked the packaged index. Docker was unavailable for a fresh Lambda image build. |

To include the JVM service check, start the local API on port 8000 and run `testDebugUnitTest` from `android` with `HELIOS_DEBUG_ORIGIN=http://127.0.0.1:8000` and `HELIOS_ANDROID_DELHI_TEST=true`. Unset both before building for the emulator so it reaches the host via `10.0.2.2`. See the [device instructions](ANDROID.md#reproduce-device-checks).

## Offline and reconnect checks, 20 December 2026

The public website returned HTTP 429 during both a demo download and a Thermal refresh. The [web client tests](../web/test/api.test.ts) cover pacing, a single retry after a short delay, cancellation, timeouts and the exclusion of private requests. The new [browser case](../web/e2e/flows.spec.ts) interrupts the first grid request. Chromium, Firefox and WebKit each recovered automatically. All 90 unit tests and 62 browser cases passed.

The 26-file local package used the Mumbai API for seven Winter Walk cases, the 50-storey cold wave, Lens recovery at 09:40 IST and a Thermal grid with 468 outdoor cells. In a separate Chromium check a loopback relay forwarded public calculations to Mumbai. All 33 responses succeeded, the demo stored 12 datasets and offline reload sent no API requests. With both archives served locally, all three engines kept the prior installation after an interrupted update, then restored the saved demo after a successful update. The live website still matched the older 25-file package at the time of the check.

The Android emulator also encountered a closed local connection when estimating the time after reconnecting. The [connection test](../android/app/src/test/kotlin/dev/helios/walk/ApiClientTest.kt) failed before the fix and passed afterwards. Both regular and cold-wave [QR transfers](../scripts/handoff.cjs) passed twice consecutively using public example inputs and the local API. These exercises used an emulator and imported QR images. Physical camera and GPS checks remain open.

## Web and Android follow-up, 19 December 2026

The [updated browser tests](../web/e2e/flows.spec.ts) delay the first local save, dismiss its dialog, save a second walk and release the first response. Both walks must still be manageable after an encrypted reload. The earlier build lost one. The test deletes both temporary records. The [component tests](../web/test/share-camera.test.tsx) also cover a late link, independent revocation controls, a failed tab write and location choices when importing a custom building.

The [web results](WEB.md#measured-local-performance) distinguish browser submissions from display refresh. The [Android checks](ANDROID.md#verified-on-the-emulator) use an API 37 emulator and local QR transfers. A separate [hosted route check](ANDROID.md#hosted-route-check) compares standard, clear and fog scenarios through the public API.

The Windows service run passed 142 tests at 95.30% coverage. The POSIX socket-reuse test is skipped on Windows. Across 17 public demo operations, 157,161 local and hosted result values matched within an absolute tolerance of 0.000001 or relative tolerance of 0.000000001. The largest absolute difference was below 0.000000002. These checks used public inputs and did not save, publish or delete a hosted scenario.

## Local follow-up, 19 December 2026

The [verification log](../TASKS.md#local-verification-19-december-2026) distinguishes local builds from the published revision. The first local pass covered 57 unit tests and 56 browser journeys across Chromium, Firefox and WebKit. The browser runs include keyboard focus after closing a dialog, partial date and time edits and recovery from an offline restart. The [additional browser configuration](../web/playwright.cross.config.ts) runs separately from the default Chromium job.

The follow-up added two [API client regression tests](../web/test/api.test.ts), bringing the suite to 59 passing tests. A separate loopback check served HTTP 200 headers before interrupting the response body. Chromium showed the connection warning for a dropped stream, the version warning for an invalid JSON payload and the timeout warning for a body that stalled past 27 seconds. Each manual retry issued one request. Caller cancellation still propagates to the query that initiated the request.

## Release baseline, 18 December 2026

Checked locally on 18 December 2026 with dataset `cp-20261217-22da7a62cc`, API schema 1.1.0, calculation model 1.1.1 and simulation `winterverse-1.0.0`. The public reference departs at 08:00 IST on 17 December. The calculation timestamp is a separate field.

## What ran

| Surface | Result | Scope |
|---|---|---|
| Python service | 136 passed, 95.16% statement and branch coverage combined | Python 3.12.10 on Windows x64, pinned hash-checked environment, deprecations treated as errors |
| API | 23 operations, 93 schemas, 13 exported responses and 7 supplemental responses | [OpenAPI review](API.md) and caller examples. No incompatible annotated wire changes. Generic 69.5 D and 25 warnings remain on the supplementary guide. |
| Geographic and numerical audits | Four districts reviewed, 80 comparisons, 401 trial sites, 22 valid placements | [Source study](DATA_SOURCES.md), [site scan](evidence/site-selection.json) and [independent audit](../contracts/acceptance-v1.json) |
| Winterverse | 14 sensitivity scenarios and 1,200 seeded pairs with and without fog | [Accounting rules](WINTERVERSE.md), [scenario sweep](evidence/winter-sensitivity.json) and [parameter extremes](../backend/tests/test_winter_sweep.py) |
| Parallel calculations | 48 concurrent ray windows in six worker threads, 36 matched pairs over HTTP and 10 warm repeats | [HTTP evidence](evidence/concurrency.json). All 82 trace IDs distinct. The 72 parallel requests completed within 4.972 seconds each in this run. The warm route median was 15.42 ms. |
| Web | Production build, generated types, type check, formatting, ESLint, 54 unit tests and 15 Chromium flows passed | [Screenshots and timings](WEB.md). Nine axe audits with no findings for the selected rules. Unit instrumentation alone covered 62.01% of statements, excluding real GPU interaction from its observations. |
| Native Android | Debug and test APKs built, 20 JVM tests passed, lint clean, 9 regular connected tests passed | [API 37 emulator evidence](ANDROID.md). Four opt-in methods were skipped by the regular run and exercised separately through two service tests and two-way QR checks. APK signature v2 and 16 KiB alignment passed. |
| AWS tooling | SAM validation, cfn-lint, 51 tests and 84% combined coverage | [Setup and exact commands](AWS_SETUP.md), [runtime report](evidence/aws/sam-local-runtime.txt), [image suite](evidence/aws/image-suite.json). Local Linux container and native Windows handler each exercised 30 requests across 23 operations. |
| Build hygiene | Ruff, strict mypy for 15 modules, Bandit, npm audit and pip-audit passed | No known advisories returned by the service and web dependency checks at verification. [Threat model](SECURITY.md) and [CI definition](../.github/workflows/verify.yml). actionlint 1.7.12 passed locally. |

Before the AMOLED update, a clean copy was materialised from the Git index outside the checkout. It had no existing Python or npm installation, Android project cache, local settings, credentials or untracked demo assets. The system SDK, package download caches, debug signing environment and installed browser were available. Rebuilt the client with Node 26.3.1 and npm 11.17, created a fresh locked Python environment, checked development and production proxy startup and ran Gradle with `--no-build-cache` under JBR 25. All 90 Gradle tasks executed. The host SDK has an incomplete optional NDK 28.2.13676358 installation. Gradle warned about its missing source.properties. The project uses prebuilt libraries and completed assembly, lint, signature and alignment checks. The APK is debug signed and builds may differ byte-for-byte across workspaces.

## Live AWS verification

The [Winter Walk release](WINTER_WALK.md) passed seven hosted browser scenarios and three Android API checks. The [release evidence](evidence/aws/winter-walk.json) includes the matching Lambda reports and the SHA-256 digest of the Amplify bundle.

### Original deployment

On 18 December 2026 the [Amplify website](https://main.d1c4je2njhvj3c.amplifyapp.com/route) and a debug Kotlin build on an API 37 emulator called the same Mumbai API. The [live report](evidence/aws/live-verification.json) records matching successful Lambda reports for the browser and emulator, in that order. Both were cache hits. A separate uncached route took 388.32 ms of application time. These durations exclude client network time.

- The hosted [route](evidence/aws/hosted-route.png) and [cold-wave study](evidence/aws/hosted-twin.png) rendered in Chromium. The [browser checks](evidence/aws/hosted-ui.json) recorded no page errors or failed HTTP responses.
- Verified S3 public access blocks and data checksum, CORS, input rejection, complete route digest, 24 hourly intervals and 15 study totals. Saved, resolved, revoked and deleted a public demo snapshot. Confirmed service worker cache headers, app manifest, rewrite, CSP and credits.
- Matched the deployed image to the [ECR scan](evidence/aws/ecr-verified.json) and verified a USD 10 monthly budget with the approved recipient at 50%, 80% and 100% of actual cost. Email delivery has not been triggered. The budget does not stop spending.
- Run the [deployment checks](DEPLOYMENT.md) with the current browser and Android calculation IDs within the 30-minute log window. Use the [Android verification steps](ANDROID.md#hosted-route-check) to obtain a new ID. Add `--deployment-state` to the verification command separately to compare the deployed Lambda digest and check the approved email. No private credentials or share links are included in these reports.

## Reproduce

Follow [the setup](../README.md) through the production build. In a fresh PowerShell terminal at the repository root run the checks below. On POSIX, activate `.venv/bin/activate` and use `PYTHONPATH=backend:.`. Stop any running launcher before testing the ports.

```powershell
$env:Path = "$PWD\.venv\Scripts;$env:Path"
$env:PYTHONPATH = "backend;."
$env:PYTHONUTF8 = "1"
$env:OPENBLAS_NUM_THREADS = "1"
$env:AWS_EC2_METADATA_DISABLED = "true"
ruff check --config backend/pyproject.toml backend/helios backend/tests scripts infrastructure
ruff format --check --config backend/pyproject.toml backend/helios backend/tests scripts
ruff format --check infrastructure
mypy --config-file backend/pyproject.toml backend/helios
python -m bandit -q -r backend/helios
python -m pip_audit --disable-pip --no-deps -r backend/requirements-dev.txt
python -W error::DeprecationWarning -m pytest backend/tests -q --cov=backend/helios --cov-branch --cov-fail-under=90
python -m scripts.export_contracts --check
python -m scripts.describe_api --check
python -m scripts.validate_data --check
python -m scripts.scan_demo --check
python -m scripts.verify_walk --check
python -m scripts.winter_sensitivity --check
python -m scripts.serve --check
python -m scripts.serve --preview --check
```

Start `python -m scripts.serve --api-only` in its own terminal. Then run the browser checks in the prepared Python environment.

```powershell
Set-Location web
npm audit
npm run contract
git diff --exit-code -- src/api-schema.d.ts
npm run typecheck
npm run lint
npm run format:check
npm run test:coverage
npm run build
npx --no-install playwright install chromium
npm run e2e
Set-Location ..
```

For Firefox and WebKit, keep the API running. Allow the previous run's one-minute request window to clear, then run the [additional browser tests](../web/playwright.cross.config.ts) from the checkout root.

```powershell
Set-Location web
npx --no-install playwright install firefox webkit
npm run e2e -- --config=playwright.cross.config.ts
Set-Location ..
```

Chromium runs the rendering benchmark. WebKit runs both touch scenarios. Firefox runs the desktop journeys and the narrow Winter Walk test. The [serial fixture](../web/e2e/budget.ts) keeps the previous minute's request times in the ignored test output across browser workers. Only tests that inject responses disable the service worker. The offline test requires a real cache restore and a successful grid refresh after reconnecting.

Stop the API-only launcher and start `python -m scripts.serve --preview`. Use a dedicated local session for the next group. The rate budget is 240 requests per minute per address. Both simultaneous runners and a fast clean run exhausted it and returned HTTP 429. Run each group separately and allow the previous request window to clear. The tests use only public demo coordinates.

```powershell
node scripts/handoff.cjs --preview --browser-only
node scripts/handoff.cjs --preview --browser-only --cold-wave
python -m scripts.check_concurrency
```

Follow [the Android instructions](ANDROID.md) to install the debug app and test package on a disposable emulator. Use the same API. Run each handoff again without `--browser-only`. Add `--record` only to deliberately refresh a report. Use [AWS setup](AWS_SETUP.md) for the separate SAM toolchain and local image checks.

## Acceptance observations

1. **Walking budget.** Independent geodesics, path enumeration and solar rays cover 598 walks, 104,254 sample visits and 9,604 distinct timed rays. The selected walk gains 234.7367 s of modelled direct sun for 86.8301 s extra walking. Zero detour returns a fastest walk. The measured examples remain subject to [map limitations](LIMITATIONS.md).
2. **Skyline.** A 52 m building at the public parcel changes the probe from sun to shade in [both renderers](evidence/web/shadow-probe.json). A fixed route loses 25.1597 s. Re-optimising can find a longer, sunnier walk. Undo and reset restore the unedited scene. The cold-wave example uses 50 storeys at an assumed 3.2 m each.
3. **One study.** Both clients show simulated electricity and heating, shelter flow, vehicle delay and the lagged response to unmet heat. The 24-hour cold-wave study reaches 13 constrained hours and approximately 169 occupants out of 180. With capacity 120 a queue appears. Fog alone delays arrivals without rotating shadows or changing heat demand. Compare [three matched trajectories](evidence/winter-sensitivity.json).
4. **Cross-device.** [Browser 52 m](evidence/browser-loopback.json) and [browser cold wave](evidence/browser-loopback-cold-wave.json) use independent contexts. [Native 52 m](evidence/emulator-roundtrip.json) and [native cold wave](evidence/emulator-roundtrip-cold-wave.json) pass the rendered QR to the Android decoder through private test storage. The clients compare the stored route, all 188 ordered steps, version, time, hourly data and totals. Android sends a new Lens selection back. The browser opens 09:40 inside 09:35:11–09:44:57 IST. Reset, deletion and invalidation are checked. No token or original photo appears in the reports. A clean emulator attempt timed out after Lens reconstruction and an initial QR read failed. Disabled emulator animations and allowed the decoder to retry at larger integer scales. Both final transfers passed on the clean debug APK. The cause of the transient timeout was not isolated.
5. **Recovery.** Coverage includes stale versions, expiry, owner-only actions, revocation, malformed links, camera refusal, approximate location, rotation, cache restore, radio loss, manual code fallback, public-place navigation, invalid calibration, morning and afternoon ambiguity, night, unreachable paths and WebGL fallback. See the platform guides for differences between automated and manual checks.
6. **Concurrency.** A Windows service process terminated in the geometry intersection predicate during overlapping route work. Changed the ray test to operate on request-local lines and stopped attaching mutable prepared indexes to shared footprint and boundary objects. [The regression](../backend/tests/test_physics.py) checks both cached skylines, unchanged preparation state and identical classifications. A subsequent live study and the overlapping HTTP workload passed. Rebuilt the Lambda image and reran the isolated tests. These checks do not establish a sustained production load limit.

## Remaining checks

- [ ] A physical Android device for GPS, compass, optical QR capture, camera calibration, TalkBack and sustained frame pacing. Emulator measurements include missed deadlines. Repeat desktop software runs averaged 59.6–59.9 frames/s over the full test window. Physical display pacing remains unverified. See [performance definitions](WEB.md).
- [ ] Confirm delivery if an alert threshold is crossed. Teardown is deferred while the approved demo is online.
- [ ] Owned HTTPS domain and actual app-signing certificate for verified App Links. Release signing keys remain outside this repository.
- [ ] Manual assistive technology checks and final event submission. See the [hosted checks for each revision](https://github.com/Aadishah17/HELIOS/actions/workflows/verify.yml) and the [entry with public demo](SUBMISSION.md).
