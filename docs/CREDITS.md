# Provenance and third-party credits

## Geography and visual material

The neighbourhood, paths and comparison extracts come from OpenStreetMap contributors. [Data terms](../data/LICENSE.md), [source notes](DATA_SOURCES.md), [queries and raw inputs](../data/raw/) and the [processed geographic database](../data/processed/area.json.gz) accompany the release under ODbL 1.0. The virtual parcel, inferred heights and simulation inputs are HELIOS assumptions.

The skyline-and-sun mark and application styling were made for HELIOS. The [rendered Lens reference](../contracts/lens-reference.png) is generated from [known geometry](../scripts/lens_reference.py) and the [rendering script](../scripts/render_reference.cjs). It supplies a repeatable calibration target. Browser and emulator captures show the product running on the public example.

The typefaces are Inter, Space Grotesk and JetBrains Mono. The Android package carries the corresponding SIL Open Font License texts for [Inter](../android/app/src/main/assets/licenses/inter.txt), [Space Grotesk](../android/app/src/main/assets/licenses/spacegrotesk.txt) and [JetBrains Mono](../android/app/src/main/assets/licenses/jetbrainsmono.txt).

## Software

- **Browser** uses React, Vite, TypeScript, React Router, Zustand, TanStack Query, Tailwind, Motion, Lucide, MapLibre GL JS, Three.js, Turf, qrcode.react and Fontsource. See the [npm lock](../web/package-lock.json). The [notice collector](../web/scripts/notices.mjs) packages local dependency notices into `NOTICES.txt` at the root of the production site.
- **Android** uses Kotlin, AndroidX, Jetpack Compose, Material 3, CameraX, Room, DataStore, MapLibre Native, ZXing, Kotlin serialization, coroutines, Retrofit and OkHttp. See [declared dependencies](../android/app/build.gradle.kts) and [locked components](../android/app/gradle.lockfile). The Gradle wrapper is included with its upstream notices.
- **Service** uses Astral, FastAPI, Pydantic, Uvicorn, Mangum, Boto3, NumPy, NetworkX, Shapely, PyProj, OpenCV and tzdata. [Production dependencies](../backend/requirements.txt) and [development tools](../backend/requirements-dev.txt) include exact pins. The independent check uses pvlib's NREL SPA implementation. [Calculations](ALGORITHMS.md) and [Winterverse](WINTERVERSE.md) identify the source methods and assumptions.
- **Build and testing** use AWS SAM CLI, cfn-lint, Moto, pytest, Ruff, mypy, Vitest, Testing Library, Playwright, axe and AndroidX Test. [AWS tooling](../infrastructure/requirements.txt) has a separate dependency lock.

Preserve upstream licences and copyright notices with redistributed components. The geographic database and bundled fonts retain their own terms. No new licence for the original application code is granted by this inventory. The [write-up](SUBMISSION.md) discloses AI assistance.
