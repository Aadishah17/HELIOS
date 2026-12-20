# HELIOS

**How much more winter sunlight could you get by walking up to three extra minutes?**

On the modelled 08:00 walk from Rajiv Chowk Metro Gate No 3 to Palika Park in New Delhi, **1 minute 27 seconds of extra walking buys 3 minutes 55 seconds of extra direct sun**. The longer route spends 92% of its time in modelled direct sun, up from 49%. Those numbers depend on the date, the walker and a skyline with mostly estimated heights.

![HELIOS web route comparison over Connaught Place](docs/evidence/web/desktop.png)

HELIOS lets you change the city and repeat the calculation. Plan a walk in **Route**, add a high-rise in **Twin**, test a cold wave in **Winterverse**, find a sunny seat in **Thermal** and use **Lens** to reconstruct when a shadow could have been photographed. The React website and native Kotlin app use the same versioned Python service and the same neighbourhood.

Both clients use an AMOLED theme with black panels and gold sunlight cues. In the web map, **Settings → Reduce map detail** lowers drawing resolution and hides roof outlines. The routes and simulated conditions stay the same. See [desktop measurements](docs/WEB.md#measured-local-performance) and [Android checks](docs/ANDROID.md).

## Hosted demo

Open [Route](https://main.d1c4je2njhvj3c.amplifyapp.com/route) and choose **Winter Walk** to compare Clear and simulated Fog. On a phone, tap **Adjust walk** first. See the [live walkthrough and verification](docs/WINTER_WALK.md).

[Watch the demo on YouTube](https://www.youtube.com/watch?v=qiZ3b0tULs0) · [Hackathon write-up](docs/SUBMISSION.md) · [Walkthrough script](docs/DEMO_SCRIPT.md)

[Compare the walks](https://main.d1c4je2njhvj3c.amplifyapp.com/route) · [Open the digital twin](https://main.d1c4je2njhvj3c.amplifyapp.com/twin) · [API health](https://f7pr8v1vdj.execute-api.ap-south-1.amazonaws.com/api/v1/health)

The Amplify website and Android debug build reached the Mumbai API. Both calculations matched their [CloudWatch Lambda reports](docs/evidence/aws/live-verification.json). [Verification details](docs/TESTING.md#live-aws-verification) distinguish live requests from local tests.

## Explore Delhi locally

The [hosted demo](https://main.d1c4je2njhvj3c.amplifyapp.com/route) and the video use Connaught Place. The source release adds 3,268 searchable places across Delhi NCT. Start the [local demo](#start-the-local-demo) to try either of these walks.

- **Neighbourhood sunlight.** Open the Delhi search, choose Dwarka, then **Open neighbourhood**. Compare walks or try Winter Walk. **Launch Demo** returns to the original metro-to-park example.
- **City walk.** Choose Khan Market and Lodhi Gardens. **Find city walk** follows the mapped pedestrian network and shows an estimated 1.30 km in about 16 minutes at the default speed. The first 13 m and last 6 m are gaps between the selected pins and the path. Check access on the ground. Sunlight comparisons apply only inside a local study.

![The HELIOS city walk preview showing a mapped path between Khan Market and Lodhi Gardens](docs/evidence/web/delhi-walk.png)

[Data, licence and reproducible build](docs/DATA_SOURCES.md#delhi-nct-index) · [Device and browser checks](docs/TESTING.md#delhi-release-checks)

## Start the local demo

Use Python 3.12, uv and Node.js 22.12 or newer with npm. The initial install needs network access. The map, street graph and calibrated example are included. There is no account setup, API key, live weather dependency or map service to configure. Run from the repository root.

```powershell
uv venv --python 3.12 .venv
uv pip sync --require-hashes backend/requirements-dev.txt
uv pip check
npm ci --prefix web
npm run build --prefix web
.\.venv\Scripts\python.exe -m scripts.serve --preview
```

On Linux and macOS replace the last line with `.venv/bin/python -m scripts.serve --preview`. Open [HELIOS Route](http://127.0.0.1:4173/route) and choose **Launch Demo**. The launcher checks the [API](http://127.0.0.1:8000/api/v1/health) and the browser proxy. Stop both with Ctrl+C. For development omit `--preview` and open [the development server](http://127.0.0.1:5173/route). Use `--api-only` to run just the service. Stop earlier sessions before reusing the ports.

The defaults in [.env.example](.env.example) document a loopback setup. No environment file is required. For alternate origins and storage see the [web](web/.env.example), [Android](android/.env.example) and [service](backend/.env.example) examples. Local and AWS provenance appear separately.

## Repeat the experiment

1. Choose **Compare walks** at 08:00 IST on 17 December 2026. The [walk input](contracts/walk.json) specifies 1.35 m/s and a three-minute allowance. The fastest walk takes 364.65 seconds, including 178.63 in sun. The sunniest takes 451.48 seconds, including 413.37 in sun. Move the clock and compare again. Use **Launch Demo** to return.
2. In **Twin** choose **Add demo tower**. At the same time the original recommended path loses 25.16 seconds of sun. The best newly selected walk goes a different way. Inspect the marked point and undo the edit.
3. Open **Winterverse**, choose **Cold wave** and **50-storey study**. Compare the clear 15 °C reference, changed weather and identical weather with a 160 m tower. In **Assumptions**, reduce shelter capacity to 120 and inspect the hourly queue. **Reset study** restores the weather and capacity defaults. **Launch Demo** also removes construction.
4. In **Thermal**, compare daily sunlight and relative comfort. Pick a public place and choose **Walk to this spot**. In **Lens**, load the rendered calibration example, estimate the time and select **Reconstruct in Twin**. The known 09:40 instant falls in the recovered interval.
5. Use **Share scenario** and review its contents. Open the QR with the native scanner or paste the code in **Saved** on a second browser. Local development links use a reserved hostname. Open them inside HELIOS on the same service. Recipients can view the frozen result or explicitly recalculate. Revoke test links when done.

![Matched Winterverse study in the editable city](docs/evidence/web/winterverse.png)

**Every Winterverse outcome is simulated.** Heating demand, electricity consumption, shelter occupancy, fog delay and cascading effects use illustrative assumptions. The service has no utility, traffic or occupancy feeds. [Equations and sensitivity tests](docs/WINTERVERSE.md) explain why changing the weather adds about 13,364 kWh of heat demand while adding the tower at the same weather contributes only 1.13 kWh.

## Run Android

| Compare the walk | Inspect simulated effects | Reopen offline |
|---|---|---|
| ![Android walk](docs/evidence/android/route.png) | ![Android Winterverse](docs/evidence/android/winterverse.png) | ![Offline result](docs/evidence/android/offline.png) |

Use JDK 25, Android SDK 37.0, build tools 37.0.0 and platform tools on PATH. Start the local service first. With one running Android emulator, from the repository root in PowerShell run

```powershell
Set-Location android
.\gradlew.bat assembleDebug testDebugUnitTest lintDebug
adb -e install -r app/build/outputs/apk/debug/app-debug.apk
adb -e shell am start -W -n dev.helios.walk/.MainActivity
```

Use `./gradlew` on macOS or Linux. The debug app connects to `10.0.2.2:8000`. Tap **Connect** when prompted. For an attached physical device with USB debugging authorised, use the following commands from `android/`. Rebuild for the emulator afterwards.

```powershell
adb -d reverse tcp:8000 tcp:8000
.\gradlew.bat assembleDebug -PHELIOS_DEBUG_ORIGIN=http://127.0.0.1:8000
adb -d install -r app/build/outputs/apk/debug/app-debug.apk
adb -d shell am start -W -n dev.helios.walk/.MainActivity
```

Remove the tunnel with `adb -d reverse --remove tcp:8000` when finished. See [Android setup, permissions, signing and App Links](docs/ANDROID.md). The APK is debug signed. [Emulator transfer evidence](docs/evidence/emulator-roundtrip-cold-wave.json) covers an actual browser QR image and a returned native Lens QR. An optical scan on a physical phone remains unverified.

## Evidence and references

| Question | Evidence |
|---|---|
| Which inputs, geometry and paths produced these results? | [Data and licence](docs/DATA_SOURCES.md) · [Algorithms](docs/ALGORITHMS.md) · [Independent fixture](contracts/acceptance-v1.json) |
| How do the clients share state? | [Architecture](docs/ARCHITECTURE.md) · [API guide](docs/API.md) · [Wire contract](contracts/WIRE.md) · [Web](docs/WEB.md) |
| What was tested? | [Reproduction and release checks](docs/TESTING.md) · [Limitations](docs/LIMITATIONS.md) · [Security](docs/SECURITY.md) · [Work log](TASKS.md) |
| Where does AWS fit? | [SAM setup](docs/AWS_SETUP.md) · [Local invocation evidence](docs/evidence/aws/sam-local.json) · [Deployment and removal](docs/DEPLOYMENT.md) · [Costs](docs/COSTS.md) |
| How do I show the build? | [165-second script](docs/DEMO_SCRIPT.md) · [Project write-up](docs/SUBMISSION.md) |

The deployed Lambda image matches the [completed ECR scan](docs/evidence/aws/ecr-verified.json). Verified Android App Links and physical handset testing remain open.

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [ODbL 1.0](data/LICENSE.md). The repository includes the [processed database](data/processed/area.json.gz) and [importer](scripts/import_area.py). Keep these notices with redistributed data. See [third-party credits](docs/CREDITS.md).
