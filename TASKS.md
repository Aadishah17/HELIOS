# HELIOS milestones

Each checked item links to evidence or gives a command. Local tests, emulator checks and deployed AWS evidence are separate.

## Current release — local verification

- [x] Read all 551 lines of the master specification, SHA-256 900011dc6387258c27b494b711d39c1b62d245cec0c02c33803ff8da90434122. Checked [event](https://www.wemakedevs.org/aws/winter) and [rules](https://www.wemakedevs.org/aws/winter/rules) on 2026-12-17 after opening. Created new local Git repo and scoped guidance.
- [x] Inventory Git 2.54, Python 3.12.10, uv 0.11.25, Node 26.3.1, npm 11.17, Android Studio1 JBR 25, SDK through 37, adb 37.0.1, Pixel_10_Pro_XL emulator available, AWS CLI 2.44.2. No physical device attached, SAM CLI missing on PATH, Docker 29.6.2 engine initially stopped. No local AWS account configuration found.
- [x] Updated the external master goal in place. The 575-line revision makes all five Winterverse outcomes mandatory. SHA-256 `2d5ec712d387b070e00765a38af11bb4b5ba2ad460a5bed71623bee17eb8949c`.
- [x] Compared four [real areas](docs/DATA_SOURCES.md). Preserved licensed data, checked access and selected the walk and tower parcel.
- [x] Implemented [versioned API](docs/API.md), physics and path sampling. Checked [independent benchmark](contracts/acceptance-v1.json).
- [x] Built [3D and 2D web](docs/WEB.md), [native Android](docs/ANDROID.md), time and scenario edits.
- [x] Verified ownership, immutability, expiry, revocation, offline restoration and [reverse Lens transfer](docs/evidence/emulator-roundtrip-cold-wave.json).
- [x] Connected Lens, Thermal, Route and Twin. Checked [simulated Winterverse](docs/WINTERVERSE.md) heat, electricity, shelter, vehicle delay and lagged cold-wave effects.
- [x] Checked the AWS templates and local image, storage adapters, hosting archive, cost model and teardown instructions. See [AWS evidence](docs/AWS_SETUP.md).
- [x] Clean builds, updated evidence and distribution checks. See [release verification](docs/TESTING.md), [security boundaries](docs/SECURITY.md) and [demo script](docs/DEMO_SCRIPT.md).
- [x] Applied the AMOLED palette on both clients and checked camera motion, map detail recovery and private map-centre consent. See [rendering results](docs/WEB.md#measured-local-performance).

## External gates

- [x] [Live AWS verification](docs/TESTING.md#live-aws-verification) covers the hosted web client, Android emulator and Lambda traces.
- [ ] Verify production Android App Links with the release signing certificate.
- [ ] Real outdoor sensor and camera checks need a physical Android handset.
- [x] Published the [repository](https://github.com/Aadishah17/HELIOS) and [public demo](https://www.youtube.com/watch?v=qiZ3b0tULs0). The solo entrant confirmed event check-in and student verification.
- [x] The entrant confirmed the public YouTube video plays while signed out.
- [x] Reviewed the [Winter Hacks form](https://www.wemakedevs.org/aws/winter/submit) with the solo entrant's approval. The event dashboard records submission status.
- [x] On 20 December 2026, reproduced the Delhi map index and verified [local Delhi search, city walks and neighbourhood studies](docs/TESTING.md#delhi-release-checks) on web and Android. The deployed demo and video show the Connaught Place study.

The log below preserves earlier observations and next actions as they were recorded. The checklist above and [release evidence](docs/TESTING.md) supersede earlier status reports.

### First walk, 2026-12-17 10:46 UTC

- [x] Compared four licensed OpenStreetMap extracts in data/survey. Chose the Connaught Place walking component with the most core nodes, not the most buffer nodes. Fixed false shade by excluding two below-grade metro buildings. Imported 1,791 buffered footprints, 440 touching the core, 97 places and 36 eligible public points. Rebuilt and byte-checked with `python -m scripts.import_area --check`.
- [x] Central types, sun, shadows, routing, local Handler and initial contract in backend/helios. `python -m pytest backend/tests -q` passed 18 tests. The first importer test failed before the importer existed, then all access cases passed. `python -m scripts.export_contracts --check` validated OpenAPI and six live fixtures. Uvicorn health and route HTTP checks passed on port 8000.
- [x] First local Graphify and Obsidian pass over project guidance, client configuration and wire contract. 238 nodes and 385 edges. Initial extraction flagged a dangling endpoint, a self-loop and two undirected collapses. Refresh after all source changes.
- [ ] Verify 22 paths at 08:00 IST, then compare fixed and rerouted exposure after the 52 m tower. Provide the independent solar and route audit.
- [ ] Next implement Lens and Thermal against the shared contract. AWS base image dependency check passed under Docker, API image invocation still pending.

Working commands assume Python 3.12, backend and repository root on PYTHONPATH, e.g. `$env:PYTHONPATH="$(Resolve-Path backend);$(Get-Location)"` in PowerShell. Additional gates above still apply.


### Shared service and first client evidence, 2026-12-17 11:11 UTC

- [x] `python -m scripts.import_area --survey --check` reproduced all four survey hashes and metrics from the packaged files. The highest count of independent cycles was in Bengaluru. Connaught Place offered a higher proportion of height/level tags, more public seats and a usable pair of alternative walks.
- [x] All 22 HTTP operations running on localhost. OpenAPI 3.1 and 11 real offline response fixtures exported and checked via `python -m scripts.export_contracts --check`. The baseline contract had 10 operations. Added Lens, Thermal, simulation, scenario and share operations in backend/helios, plus tests in backend/tests.
- [x] Rendered independent NREL reference and its image-space controls under contracts/lens-reference.*. 27 Lens tests passed. The fifth point misses by 0.0000063 m on the ideal rendering. The 09:35:11–09:44:57 IST window contains 09:40:00. Four fitted corners by themselves cannot validate accuracy.
- [x] 6 Thermal and Twin tests. 32×32 grid, 812 outdoor cells, 0.354 s for a single local warm-process calculation. At the demo point 540→510 minutes for the day, 30→14 for the next half hour after editing. Same-route sunlight fell 18.365 s. Rerouting limited the loss to 15.015 s.
- [x] 9 scenario tests including SQLite and Moto DynamoDB double. Covered owner enforcement, privacy consent, no raw keys in records, Lens residual tampering, expiry before TTL deletion, stale models, revocation and deletion. First combined coverage run passed 60 Python tests with 90% line/branch coverage. Fixed 4 mypy errors and Ruff findings, strict mypy now passes on 13 service files. Repeat after further changes.
- [x] First SAM build and local container route, 22 candidates and matching walk metrics. See [SAM evidence](docs/evidence/aws/sam-first-route.json). No deployed trace. First Chromium view at 1440×900 shows both walks in the 3D city. Kotlin map and data layers compiled.
- [ ] Next verify real QR decoding and a reverse Lens share through the emulator. Independently audit arrival-time visibility and reference metrics, then expand release checks, automation and documentation.


### Scope update, 2026-12-17 13:43 UTC

- [x] Amended the original master goal in place and synchronized the private project copy. New 575-line goal SHA-256 2d5ec712d387b070e00765a38af11bb4b5ba2ad460a5bed71623bee17eb8949c. Previous version preserved privately. The optional Winterverse clause is superseded by all five mandatory outcomes.
- [x] Browser QR image loopback, 147 matching steps, explicit recalculation and reset, invalidation after deletion. See [Chromium evidence](docs/evidence/browser-loopback.json). First reset assertion expected a new request on cache restore. Corrected by explicitly using Compare walks.
- [ ] Add bounded hourly heating, electricity, shelter, fog delay and interconnected cold-wave simulation. Wire contract and defaults in contracts/WIRE.md and winter.json. Support all clients, 50-storey study, matched clear and weather controls, energy reconciliation, capacity, conservation and recovery.
- [ ] Finish the cross-client QR test, preserve original demo metrics and add a Winterverse round trip on identical settings. Re-run SAM Linux tests when emulator resources are free. An earlier Docker Desktop restart timed out.
- [ ] Candidate-quality audit found 598 feasible loop-free walks for the 08:00 reference. The original search checks 22, underestimating the highest sun fraction by 0.226 percentage points. Investigate bounded improvements, document tradeoffs and re-check contract snapshots before release.


### Version 1.1.0 with mandatory Winterverse, 2026-12-17 13:55 UTC

- [x] Shared 24-hour reference, weather-only and edited runs, heating, electricity allocation, shelter occupancy and waiting, vehicle delay, lagged requests, delayed arrivals and recovery in backend/helios/winterverse.py. 3,753 exterior probes and 382 outdoor park cells. Two early test assumptions failed. Default demand left spare shelter places, so overflow is now tested at 120 places. Entrance-only samples missed changes inside parks, so the area study now uses 12 m grids and 5-minute intervals.
- [x] Upgraded routing to exhaust small bounded searches and reuse identical sample-time rays. Versioned contract 1.1.0 adds explicit night time. Night, shade, direct sun and unknown are disjoint. Added low-angle, mixed sun/night walks, Bellman-Ford and budget checks. 598 paths in the reference case. After edits, the original walk loses about 25.16 s of direct sun. The newly chosen walk is longer and has more absolute sun, at a lower fraction. Stable IDs belong to topology and dataset.
- [x] 23 operations and 13 offline fixtures via `python -m scripts.export_contracts --check`. Strict mypy on 14 production modules and Ruff pass. 97 tests passed with 92% branch-aware coverage including 21 new Winterverse checks. One third-party Mangum event-loop warning remains to investigate.
- [x] [Browser to native](docs/evidence/emulator-roundtrip.json) and [cold wave](docs/evidence/emulator-roundtrip-cold-wave.json) with `node scripts/handoff.cjs --preview --record` and `--cold-wave`. Android SDK 37 on emulator-5566. Updated Espresso resolved removed input API and fixed native bitmap decoding. QR PNG transferred to the test application's private cache. Decoded with native scanner, opened read-only scenario, verified 188-step walk, exercised encrypted offline retrieval and reopened, reconstructed 09:40 via Lens, decoded a new native QR back on Chromium, reset and deleted both test scenarios. No raw QR artifact retained. Optical camera validation and actual network loss are separate gates.
- [ ] Next finish native Winterverse interaction verification, independent numerical reference, full client performance, security review, CI, clean rebuild and release documentation. SAM local container tests follow the emulator slot.


### Independent checks and model 1.1.1, 2026-12-17 16:52 UTC

- [x] [Independent 08:00 audit](contracts/acceptance-v1.json) — 598 eligible walks, 104,254 sample visits, 9,604 distinct rays. Separate geodesics, queue, NREL SPA and ray-wall intersection calculations agreed on all returned segments with no tower, with 52 m and with 160 m. All 598 paths avoid mapped building interiors. The entries have steps. These are mapped walks, with no step-free or current access guarantee.
- [x] Regression reproduced when changing the detour from 3.2 to 3.5 min dropped a better allowed option. Kept a shortest-first bounded prefix, added cap-independent diverse alternatives, and label incomplete searches. Two initially failing regressions now pass, including no claim of delayed arrivals when requests and trips are zero. 24 route, related thermal and regression tests passed.
- [x] A 30 m square could cover 5 public park receivers. Confirmed the test failed first. Protected parks and benches, validated the study area before cached shadow queries, and normalized every new save to a full Winterverse report. 38 focused thermal, persistence and Winterverse tests passed. Updated simulation and UI checks are ongoing.
- [ ] Next verify request boundaries, cache timestamps, Lambda and S3 adapters. Refresh fixtures and all client builds. Recheck the emulator handoff and SAM with the final code. Preserve earlier evidence separately.


### Local service and browser ↔ Android verification, 2026-12-17 18:17 UTC

- [x] Model 1.1.1 and schema 1.1.0. The 13 checked fixture responses, route IDs and independent [reference](contracts/acceptance-v1.json) are synchronized. Fixed an overhead tropical shadow bearing and covered a 12:01:40 NREL case. Cached results keep the computation timestamp, with separate request IDs across concurrent lookups.
- [x] Reject duplicate fields, nonfinite JSON, non-object bodies and wildcard, invalid or insecure production origins. Enforce 4 MiB before compression and return a Bearer challenge on 401. Added Moto S3, checksum and synthetic Lambda event checks. No real account accessed. Solved the Mangum warning with an invocation-scoped event loop. 133 tests passed, including 32 HTTP and cloud-adapter checks, at 95.16% combined coverage. 7 physics tests passed after adding a [synthetic street](contracts/street-reference.json).
- [x] New [52 m QR round trip](docs/evidence/emulator-roundtrip.json) and [cold-wave round trip](docs/evidence/emulator-roundtrip-cold-wave.json) on 1.1.1. First simultaneous browser runs lost the local service, so restarted it and serialized those checks. ADB transfer initially failed. Added whole-file verification with bounded retry. Both scenarios passed after recovery, including reverse Lens at 09:40, full reset, token invalidation and disposal of temporary owner records.
- [x] 80 [route comparisons and 401 parcel tests](docs/evidence/site-selection.json). Checking a ±20% change in inferred heights changes the sunnier-walk gain to 171.398–246.399 seconds. Documented the sensitivity and Gate 3 steps.
- [x] Bandit found no service issues. npm audit returned zero. pip-audit identified four advisories in unused orjson 3.13.0. Removed it from direct dependencies, both locked environments and the Dockerfile check. Rerun reported no known vulnerabilities. Review the supplemental API design findings separately.
- [x] Added environment samples, two-process launcher and four CI jobs. actionlint 1.7.12 passed locally. Actual GitHub-hosted jobs have not run.
- [ ] Finish a clean build with the updated locks, client evidence, SAM 1.1.1, documentation, diagrams, privacy review and release package. Physical and deployed checks remain open.

### Local release verification, 18 December 2026

- [x] Recovered the AWS guest evidence after interruption. Reproduced a Windows native crash at Shapely intersects in Sky.evaluate. Stopped sharing mutable prepared geometry and moved the ray predicate to the request-local operand. Removed duplicate scene validation. Confirmed identical route results, 48 overlapping ray batches and [72 concurrent requests](docs/evidence/concurrency.json) plus 10 serial warm hits. No model or API contract changed.
- [x] Built a clean copy from the index. The first partial export lacked supplemental API evidence. Included docs and reran the reference check. Hash-locked Python environment passed 136 tests at 95.16% combined coverage. Added 1,200 seeded pairs with and without fog. All 14 sensitivity cases passed. Ruff, mypy, Bandit, npm audit, pip-audit and actionlint passed.
- [x] Rebuilt OCI release after the geometry fix. The [matching SAM Local report](docs/evidence/aws/sam-local-runtime.txt) returned HTTP 200 in 1,303.20 ms. Linux and Windows image/handler checks passed all 30 calls and 15 Winterverse totals. 45 AWS tooling tests, 84% coverage. Hosting package includes third-party notices. No live deployment.
- [x] npm ci, type generation, lint, type check, formatting and 42 Vitest tests passed. Initial combined runs hit HTTP 429. A fast clean run also hit the shared limit. Isolated CI services and paced test cases in web/e2e/budget.ts. All 15 browser flows then passed on the clean build, including nine axe checks. [Web measurements](docs/WEB.md) separate graphics hardware from software rendering.
- [x] Fixed a clipped Android service label at 150% type size. Final connected checks passed, including the live study after API recovery. Clean debug build executed all 90 tasks with the build cache disabled. Signed APK installed in a disposable API 37 emulator. Verified both [regular](docs/evidence/emulator-roundtrip.json) and [cold wave](docs/evidence/emulator-roundtrip-cold-wave.json) QR round trips after resolving a transient timeout and QR read failure. See [details](docs/TESTING.md). Shut down the test emulator.
- [x] Reviewed [submission](docs/SUBMISSION.md), licences, numerical limitations and privacy. Reviewed the event and rules again on 18 December. Local Graphify index and Obsidian vault at graphify-out/obsidian/00 HELIOS Start.md contain 2,587 notes with 18,230 valid wiki links. Generated vault and local release artifacts stay outside Git.
- [ ] External gates above remain pending. Review account access, cost controls, physical-device checks and signing details before any authorised deployment or publication.

### AMOLED and desktop performance, 18 December 2026

- [x] At 1440 × 900 the [software baseline](docs/evidence/web/performance-before-amoled.json) of 26.9 frames/s rose to [59.9 frames/s](docs/evidence/web/performance.json) over the full window, with 60.0 between the first and last submissions. Median and p95 frame gaps were both 17 ms. [Intel graphics](docs/evidence/web/performance-full-chromium.json) retained full resolution. Both checks verified zoom, pan, resolution recovery and detail controls.
- [x] Updated the web theme, launcher icons, map lighting, overlay paths and [map-centre consent](docs/SECURITY.md). Type generation, formatting, lint, type checks, build, 54 unit tests and 15 production browser tests passed. The [visual probe](docs/evidence/web/shadow-probe.json) confirmed the tower shadow in 3D and 2D.
- [x] Updated [Android](docs/ANDROID.md) map colours, route drawing, labels and charts. Verified 20 JVM tests, nine regular device tests, two service tests and [both](docs/evidence/emulator-roundtrip.json) [handoffs](docs/evidence/emulator-roundtrip-cold-wave.json) in the API 37 emulator. Verified the signed debug APK and shut down the emulator. Physical handset performance remains open.
- [x] Rechecked the service with 136 tests, contract generation, the independent route reference and 14 simulated Winterverse cases. All 45 infrastructure tests passed. Rebuilt the [example hosting package](docs/evidence/aws/web-package.json) offline. No resources were deployed.
- [x] Refreshed the local Graphify index and Obsidian vault with 2,618 notes and 18,440 working wiki links. Three unresolved raw references are documented in the local graph report. No broken exported links.
- [x] Prepared the 165-second local demo with synthetic narration and captions. Used browser playback, web and Android emulator captures, and separate evidence for FastAPI and SAM Local. Updated the disclosure in [the write-up](docs/SUBMISSION.md). Publication and submission remain pending.

### AWS deployment preparation, 18 December 2026

- [x] Recovered Docker Desktop and completed [SAM BuildKit invocation](docs/evidence/aws/buildkit-local.json) with an identical route digest. Passed the [30-request image suite](docs/evidence/aws/buildkit-suite.json). Refreshed public prices.
- [x] Confirmed the account and regional quota. Prepared separate deployment and runtime identities. Added [shared-capacity mode](docs/DEPLOYMENT.md#small-account-deployment), an externally provisioned role option and a root-identity guard. 48 local infrastructure tests passed with 84% coverage.
- [x] Confirmed the non-root session and verified deletion of the one bootstrap access key. AWS reported CREATE_COMPLETE for the monthly budget stack and the Mumbai assets stack. The first API deployment rolled back at stage tagging. Cleared the empty failed stack, scoped the missing stage permission to Mumbai CloudFormation operations, and granted publishing against the provisioned Amplify main branch.
- [x] Pinned Amazon Linux security updates and checked the [private image scan](docs/evidence/aws/ecr-verified.json). The [patched image suite](docs/evidence/aws/patched-suite.json) passed all 30 requests. 50 infrastructure tests passed. Verified the SAM package retry preserves the existing ECR URI.
- [x] Renewed the approved non-root session with a second single-use bootstrap key and verified its deletion. All three stacks completed. Verified [actual browser and Android Lambda requests](docs/evidence/aws/live-verification.json), a full cloud save and revoke workflow, and the deployed digest and budget. Ran 51 infrastructure tests at 84% combined coverage. Refreshed the narrated video with the actual client IDs. No hackathon submission or external video upload.

### Public release, 18 December 2026

- [x] Reviewed both source revisions and tested the release ZIP. Preserved the original Git tree, message and timestamps in the public history while replacing the first commit's private email with the owner's GitHub no-reply address. The original commit remains local.
- [x] Rechecked web, service and infrastructure dependencies with npm audit and pip-audit. No known advisories were returned. Reviewed images, tracked files, the solo [write-up](docs/SUBMISSION.md) and third-party credits.
- [x] Verified the public video ID, channel, title and description. YouTube reports 2 minutes 46 seconds.
- [x] Reproduced the hosted Linux reference difference. Rounded the detour limit and sun gain to microseconds in the audit fixture. Windows and Ubuntu matched all 598 walks. Verified immediate POSIX server restarts and active listener rejection. [Hosted checks](https://github.com/Aadishah17/HELIOS/actions/workflows/verify.yml) track each revision.
- [x] Confirmed [all four hosted jobs](https://github.com/Aadishah17/HELIOS/actions/runs/50288441090) passed on `e4ed897`. The [Android job](https://github.com/Aadishah17/HELIOS/actions/runs/50288441090/job/155112219661) built the debug and instrumentation APKs, ran JVM tests and lint, and completed the regular connected tests on the API 37 emulator. The earlier ADB timeout did not recur. Live AWS and browser handoff tests remain separate opt-in runs. The runner logged a nonblocking Protobuf 3.25.5 Java deprecation warning.

### Winter Walk · release after e4ed897

- [x] Added the opt-in [Winter Walk](docs/WINTER_WALK.md) policy to the existing route and Twin calculations. Verified the [seven-case fixture](contracts/winter-walk.json), strict unrounded budget, scenario isolation, missing exposure, stale responses, tower edits and night fallback.
- [x] Local checks passed with 142 Python tests on Windows plus seven focused Ubuntu tests, 54 web tests, 18 Chromium journeys and 21 Android JVM tests. Built the production web client and both debug APKs. Recorded and decoded the local captioned walkthrough.
- [x] Deployed the Mumbai Lambda image and Amplify web build. Verified all 25 hosted files against the release package and passed 53 infrastructure tests.
- [x] Matched [seven live browser scenarios and three Android requests](docs/evidence/aws/winter-walk.json) to Lambda reports. Nine regular connected tests and the opt-in cloud test passed on an API 37 emulator. Rechecked the hosted cold-wave study and the original route.
- [x] Consolidated the project disclosure in the write-up and checked the README and credits links locally.
- [ ] Hackathon submission remains on hold for review.

### Local verification, 19 December 2026

- [x] Rechecked [all four GitHub jobs](https://github.com/Aadishah17/HELIOS/actions/runs/50456303228) on public `83a50d6`. Tested the subsequent repairs and browser configuration in a clean local copy and compared the tested changes with this checkout.
- [x] Fixed keyboard focus after dialog dismissal, partial clock and Lens date input, clipping in a narrow text date field and a missed reconnect event after an offline restart. [Web checks](docs/TESTING.md) passed 57 unit tests, 20 Chromium journeys, 17 Firefox journeys and 19 WebKit journeys. At 1440×900 the local software renderer submitted 59.9 frames/s across the test window, 60.0 while active. This browser test cannot measure physical display refresh.
- [x] Ran the [service and numerical checks](docs/TESTING.md). Windows passed 142 tests at 95.30% combined coverage and skipped one POSIX-only test. Linux CI passed 143. Rechecked all 598 candidate walks and 14 Winterverse sensitivity scenarios. The pinned Python environments and web dependency audits returned no known advisories.
- [x] Passed 53 infrastructure tests, SAM validation and 30 local Linux image requests covering 23 API operations. Compared 17 public read-only or calculation operations with local results. Exercised the hosted route, Winter Walk, Lens, Twin, 24-hour Winterverse and Thermal interaction. Used the [previously recorded deployment checks](docs/TESTING.md#live-aws-verification) for private AWS configuration and logs.
- [x] Rebuilt the debug and test APKs. Passed Android lint, 21 JVM tests, nine regular API 37 emulator tests and five opt-in methods in separate runs. Repeated the [two-way handoff](docs/ANDROID.md) for the demo and cold wave. Checked the existing AWS debug APK, permission denial, approximate location, airplane-mode restart and recovery on the emulator.
- [x] Reproduced the local 25-file hosting package twice and previewed it against the public API. Checked the four local delivery manifests, decoded seven videos and validated five caption files.
- [ ] Production App Links, physical Android checks and fresh signed-out YouTube playback remain unverified in this pass. Hackathon submission stays on hold.

### Web release candidate, 19 December 2026

- [x] Built the same 25-file Amplify package twice and checked SHA-256 `f9ca834a1c1c2795fba380229070a8959386338147a5a02463969848e0604fbb`. The isolated preview against the Mumbai API completed 12 requests without retries. Each Winter Walk recommendation matched its corresponding 24-hour simulation.
- [x] Confirmed that the web release leaves the backend, Android app, infrastructure and API contract unchanged. See [the release workflow](https://github.com/Aadishah17/HELIOS/actions/workflows/verify.yml) for checks by commit.

### Interrupted downloads, 19 December 2026

- [x] Verified [all four GitHub jobs](https://github.com/Aadishah17/HELIOS/actions/runs/50468047417) for `7eb8983`. Compared all 25 published files with the previous hosting package and opened seven routes directly. The hosted app passed all seven Winter Walk cases after a period of connection failures.
- [x] Reproduced a misleading version warning when a response stopped after its headers arrived. Fixed the [API client](web/src/api.ts) and checked timeout, disconnect, cancellation and malformed JSON handling in the [follow-up tests](docs/TESTING.md#local-follow-up-19-december-2026). The timeout remains 27 seconds.
- [x] Built a new Amplify ZIP with SHA-256 `0254c8a19abac640542b30144df66dd78d7beadf900332283fa35455bf4adc70`. The isolated preview used the live Mumbai API for the seven walking cases, the 50-storey cold wave, Lens reconstruction, Thermal layers and a public-space walk. Help returned keyboard focus in the preview. The previous hosted build still lost focus.

### Offline map visibility, 19 December 2026

- [x] Confirmed [all four GitHub jobs](https://github.com/Aadishah17/HELIOS/actions/runs/50488864462) for `249ba13`. Rechecked the 25 files of the existing deployment, seven direct links and 13 public API cases. In Chromium the live app saved the public demo, reloaded offline and refreshed the thermal grid after reconnecting.
- [x] Reproduced the offline warning covering the solar compass. Gave the notice its own row below the header. The [offline browser test](web/e2e/flows.spec.ts) now checks that the warning stays above the workspace at 320 × 640, 390 × 844, 844 × 390 and 1440 × 900. It passed locally in Chromium, Firefox and WebKit.

### Web and Android release checks, 19 December 2026 UTC

- [x] Reproduced lost saves and missing revocation controls when a response arrived late. Changed the browser to merge each response into the current list and serialize tab writes. [Tests](web/test/share-camera.test.tsx) cover dismissal, storage failure and links finishing out of order. The overlapping-save [browser test](web/e2e/flows.spec.ts) failed on the earlier build and passed after the fix.
- [x] Added separate client approval for the exact map centre and checks for custom building positions, including imported scenarios. Preserved the share origin restriction. See [consent and server limits](docs/SECURITY.md#consent-before-sharing).
- [x] Checked short screens, date and detour editing, modal focus and visible scroll cues. Matched list and map ranks in Thermal, added a skyline-only comparison to Winterverse and used minutes and seconds across walking results. The [web checks](docs/WEB.md#reproduce-browser-verification) include 84 unit tests, 59 browser tests and fresh rendering measurements.
- [x] Passed 22 Android JVM tests, lint, nine regular emulator tests, two local service tests and both QR transfers. Checked [the large-text layout](docs/evidence/android/large-text.png), map labels during movement and tab restoration. Verified the debug APK signature and alignment. The [public Android check](docs/ANDROID.md#hosted-route-check) matched the standard, clear and fog routes.
- [x] Passed both dependency audits, 142 Windows service tests, API regeneration, licensed data reproduction, the independent walk check and all 14 Winterverse sensitivity scenarios. The POSIX socket test requires a Unix host. [Public comparisons](docs/TESTING.md#web-and-android-follow-up-19-december-2026) matched across 17 operations.
- [ ] Once deployment resumes, publish the web package with an existing non-root profile and repeat the checks against the public release. The server and infrastructure remain unchanged. The hackathon submission is on hold.

### Reconnect and offline verification, 20 December 2026 UTC

- [x] Reproduced HTTP 429 during a public demo download and a Thermal refresh. Paced the download and covered short limits, deadlines, cancellation and private request exclusions in the [API tests](web/test/api.test.ts). Passed 90 unit tests and [62 browser checks](docs/WEB.md#reproduce-browser-verification), plus lint, formatting, types, build and both dependency audits.
- [x] Reproduced a closed connection during Lens recovery on the emulator. [Android](docs/ANDROID.md#verified-on-the-emulator) passed 23 JVM tests, lint, nine connected checks, two local API tests and three transfers per scenario. The hosted debug APK matched the public route and both Winter Walk conditions. Verified the signature and alignment.
- [x] Verified the [offline update](docs/TESTING.md#offline-and-reconnect-checks-20-december-2026) on three engines and all seven Winter Walk cases on both the original live site and the new local web package. The app and infrastructure remain separately releasable.
