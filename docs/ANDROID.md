# HELIOS for Android

On the current local API, open **Search Delhi** and choose **Across Delhi** to preview a walk. Swap your endpoints or switch to **Local study** to open a neighbourhood. When offline, a stored study retains its own geometry and results. See the [emulator regression](../android/app/src/androidTest/kotlin/dev/helios/walk/DelhiFlowTest.kt). The deployed walkthrough uses the original Connaught Place study.

The phone app is in `android/`. It shares a FastAPI service and versioned study with the web client. All geography is bundled or supplied by that service. The map works without downloading third-party map tiles.

## Build and install

Use a JDK supported by Gradle 9.9.4 and Android Gradle Plugin 9.5.3. This build was tested with OpenJDK 21 and JetBrains Runtime 25, Java bytecode target 17, Android SDK 37.0 and Android Studio's platform tools. The app targets API 37 and supports API 26 or later on arm64-v8a and x86_64. The wrapper verifies its distribution SHA-256. The checked-in `app/gradle.lockfile` covers the debug and release classpaths plus the unit and instrumented test runtimes.

Start the API using the [repository guide](../README.md) on port 8000. From the checkout root, run these commands in PowerShell with the Android SDK and JDK installed. Replace the JDK example with your installation path.

```powershell
$env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
$env:PATH = "$env:JAVA_HOME\bin;$env:ANDROID_HOME\platform-tools;$env:PATH"
Set-Location android
.\gradlew.bat assembleDebug testDebugUnitTest lintDebug
adb devices
adb -e install -r app\build\outputs\apk\debug\app-debug.apk
adb -e shell am start -W -n dev.helios.walk/.MainActivity
```

On macOS or Linux, set `JAVA_HOME` and `ANDROID_HOME` in your current shell, put `platform-tools` on PATH and run `./gradlew assembleDebug testDebugUnitTest lintDebug` inside `android/`. The APK is `android/app/build/outputs/apk/debug/app-debug.apk`. With only a disposable test emulator attached, `./gradlew connectedDebugAndroidTest` installs the test and app APKs and can remove them afterwards. Reinstall the debug APK before a demonstration. Use `adb -s <serial>` for a specific device if more than one is available.

### Development networking

| Target | Origin | Setup |
|---|---|---|
| Android Emulator | `http://10.0.2.2:8000` | Default debug origin. Tap **Connect** to grant local-network access on Android 17. The permission dialog refers to nearby devices. |
| USB debugging | `http://127.0.0.1:8000` | Run `adb -d reverse tcp:8000 tcp:8000`, then build with `-PHELIOS_DEBUG_ORIGIN=http://127.0.0.1:8000`. Install with `adb -d install -r app/build/outputs/apk/debug/app-debug.apk`. Remove the tunnel with `adb -d reverse --remove tcp:8000`. |
| Hosted API | Your HTTPS origin | Use `-PHELIOS_DEBUG_ORIGIN=https://api.your-host.example` for debug or `-PHELIOS_API_ORIGIN=https://api.your-host.example` for release. |

Origins are scheme and host with an optional API port. The build appends `/api/v1/`. Set Gradle properties or environment variables with the same name. Cleartext is limited to debug builds on 10.0.2.2, localhost and 127.0.0.1. Never send a private study over a public cleartext network. See Android's [local-network permission guide](https://developer.android.com/privacy-and-security/local-network-permission).

The emulator can try to reuse a connection after a local server has closed it. The debug HTTP client closes idle sockets immediately. Hosted HTTPS connections still use the default pool. Neither configuration follows redirects or automatically replays failed requests. [ApiClientTest](../android/app/src/test/kotlin/dev/helios/walk/ApiClientTest.kt) compares the two configurations against a local test server.

### Signing and App Links

Release builds require a separately managed signing key, an owned HTTPS web domain and a working HTTPS API. The defaults `helios.example` and `api.helios.example` are reserved placeholders. Set **`HELIOS_WEB_URL` on the server** and **`HELIOS_WEB_ORIGIN` for Android** to the same HTTPS web origin without a port or path. Android reads build-time environment variables or corresponding `-P` Gradle properties. The [example file](../android/.env.example) lists them. Copying it into the project does not load its values.

Configure the exact host in Android's Digital Asset Links file at `/.well-known/assetlinks.json` using package `dev.helios.walk`, relation `delegate_permission/common.handle_all_urls` and the SHA-256 fingerprint of the actual app-signing certificate. Keep the private key outside the repository. Use the Play app-signing certificate when Play signs the distributed build. Follow the [Android App Links verification steps](https://developer.android.com/training/app-links/verify-android-applinks).

For development, open the QR control, then scan a code, import a QR image or paste the full HTTPS link or raw code. Links accept only the exact configured host, HTTPS, path `/share`, no query or port, and a 43-character base64url fragment. No ownership key is sent in a QR. The owner can revoke the link or delete its snapshot in Settings. A previously opened offline copy can remain on a recipient's device.

## Device data and permissions

- Route uses a one-time foreground fix after **Start here** or **Find my step**. For a start point, a fix from the last minute can be previewed with its age and estimated uncertainty. A fresh request times out after 12 seconds. The app offers the public entrance outside the map and asks before sending an origin. A fix with more than 40 m uncertainty never moves the progress marker. Matching stays on the phone. The manual list and map can be used without location access.
- CameraX starts only on request. The system photo picker requires no broad media permission. Local images are limited to JPEG, PNG and WebP, 12 MiB, 24 megapixels and 8192 px per side. The preview is downsampled, while annotation coordinates stay in the original raster through EXIF orientation correction, rotation, pan and zoom. No pixels or EXIF data enter the API, Room, analytics or SavedState.
- A Lens editing session survives rotation in memory. Delete releases the image reference. Process death deliberately discards photo pixels. The last calculated walk, its version and selected measurement can be restored from encrypted storage. The optional orientation display uses the phone's rotation vector in the current screen orientation and estimated magnetic declination. It never supplies an automatic ground bearing.
- Room stores bounded compressed blocks sealed with AES-GCM using an Android Keystore key. DataStore stores a separate sealed list of owner capabilities. The cache-clear action preserves those capabilities for future revocation. Android backup is disabled. No background location, analytics SDK, photo upload, map access token, signing secret or AWS credential is included.
- The share preview asks before publishing a custom route, selected point, Lens location or building centre outside the demo parcel. This includes buildings in imported scenarios. The preview lists the coordinates. A separate switch includes the exact camera centre. With it off, the map uses the public neighbourhood centre even after approval of other locations. No device trace is recorded. Shared snapshots are read-only. Editing creates a local copy.

## Walk, weather and photography

1. Start in Explore at 08:00 IST in Connaught Place. The initial walk links Rajiv Chowk Metro Gate No 3 and Palika Park. **Compare walks** opens the step list and preference controls. In Settings, **Calculation details** gives the full-precision service metrics and route ID.
2. Explore includes the lightweight Twin map and time controls. **Winterverse** shows the simulated 24-hour report. Select **Conditions** to change the temperature, fog or skyline. **Weather, capacity and demand** opens numeric controls. The 50-storey study assumes 3.2 m per floor. Undo and redo let you compare the same study. **Reset conditions** restores clear 15 °C and the initial inputs while preserving the selected buildings. **Launch demo** restores the unedited walk.
3. In **Outcomes**, select Heating, Electricity, Shelter, Traffic or Sunlight. Move through hours with the slider or previous and next buttons. The adjacent numbers show the reference, changed weather alone, the selected skyline and their differences. The assumptions tab gives units and parameters. These are illustrative simulations. The source and equations are in [Winterverse](WINTERVERSE.md).
4. Open Thermal to inspect the next 30 minutes of sunlight, comfort and nearby public spaces. Choose **Walk here** to compare pedestrian routes. A changed weather input affects comfort and received light. Geometric sunlight and walking duration stay independent of the vehicle-delay model.
5. In Lens choose a photo or the explicitly rendered reference. Mark the base, top and tip and four distributed ground controls. Use a fifth measured check where possible. Enter the true bearing of +Y only when known. The alternative measured mode accepts a real shadow length. No confidence score is inferred from pixels. **Estimate time** lists possible intervals. **Open in Twin** sets the selected time and keeps the weather, settings and skyline. **Share result back** sends the measurements and selected candidate after confirmation.

## Reproduce device checks

Use a temporary emulator with the API 37 x86_64 Google Play image. Run the regular connected suite separately from the opt-in, live service tests. The latter create and remove temporary public demo snapshots. Close other Android emulators first. These commands assume adb is on PATH and the default debug origin is unchanged.

```powershell
Set-Location android
.\gradlew.bat connectedDebugAndroidTest
.\gradlew.bat assembleDebug assembleDebugAndroidTest
$tools = "$env:ANDROID_HOME\build-tools\37.0.0"
& "$tools\apksigner.bat" verify --verbose app/build/outputs/apk/debug/app-debug.apk
& "$tools\zipalign.exe" -c -P 16 4 app/build/outputs/apk/debug/app-debug.apk
adb -e install -r app/build/outputs/apk/debug/app-debug.apk
adb -e install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb -e shell pm grant dev.helios.walk android.permission.ACCESS_LOCAL_NETWORK
adb -e shell am instrument -w -e class "dev.helios.walk.HandoffTest#localRoundTrip" -e browserHandoff true dev.helios.walk.test/androidx.test.runner.AndroidJUnitRunner
adb -e shell am instrument -w -e class "dev.helios.walk.LiveStudyTest#linkedStudy" -e browserHandoff true dev.helios.walk.test/androidx.test.runner.AndroidJUnitRunner
```

For the browser round trip, use [the cross-device script](../scripts/handoff.cjs) at the project root with the website and service running and Python OpenCV available. It renders the web QR in Chromium and passes the transient PNG to the emulator over stdin into private test storage. Android decodes it with the same ZXing reader used for imported QR images and resolves it through Retrofit. The test compares the entire typed scenario, all routes and ordered segments, every value in the three 24-hour runs, source, snapshot timestamp and the encrypted offline copy. It selects a calibrated Lens result in Compose and creates a return QR. Chromium checks the resulting Twin time. Both temporary studies are deleted. The test bypasses optical camera capture of the QR. It does not test the camera's ability to focus on a physical display.

After building and serving the website at `127.0.0.1:4173`, run both transfers from the project root.

```powershell
node scripts/handoff.cjs --preview
node scripts/handoff.cjs --preview --cold-wave
```

## Verified on the emulator

| Build or check | Local result on 20 December 2026 |
|---|---|
| Debug app and test APKs | Both assembled and installed on Android 17, API 37, x86_64 |
| JVM unit tests | 23 passed across Journey, Lens, Winter and the API client |
| Android lint | No issues found |
| Connected instrumentation | All 9 tests in NativeFlowTest and DeviceStorageTest passed |
| Local service tests | `HandoffTest#localRoundTrip` and `LiveStudyTest#linkedStudy` passed separately |
| Browser transfer and cleanup | Three runs of each scenario passed with the connection fix. The final pair used the updated web download and retry policy. |
| APK checks | Build Tools 37.0.0 verified the debug APK v2 signature and 16 KiB alignment |

The AMOLED theme uses black for the system bars, app header and navigation. Charcoal panels separate controls from the map. Gold and blue show sunlight and shade alongside the duration labels. The connected test checks black, 4.5:1 contrast for text colours and 3:1 for control outlines across four background levels. At [150% font scale](evidence/android/large-text.png) on a 360 dp wide emulator the header keeps the connection state visible, shortens the neighbourhood name and leaves room for the route start marker below the time. Map labels follow the camera while dragging. The route panel shows walk distance and duration before the detailed controls. Thermal markers scale with zoom, and layer controls use two columns.

The Explore, Route and Thermal captures below show this build at 400 dp. Lens, Winterverse and Offline show the preceding emulator run. The study date and the time the service calculated a result can differ.

| [Explore](evidence/android/explore.png) | [Route](evidence/android/route.png) | [Lens](evidence/android/lens.png) |
|---|---|---|
| ![Baseline comparison](evidence/android/explore.png) | ![Start and destination](evidence/android/route.png) | ![Rendered calibration with marked points](evidence/android/lens.png) |
| [Thermal](evidence/android/thermal.png) | [Winterverse](evidence/android/winterverse.png) | [Offline](evidence/android/offline.png) |
| ![Sun and shade overlay](evidence/android/thermal.png) | ![Simulated 24-hour outcomes](evidence/android/winterverse.png) | ![Cached reroute with stale warning](evidence/android/offline.png) |

Android used a private API 37 x86_64 emulator, a local FastAPI process and MapLibre Native 13.8.0. The current model is `1.1.1` and the neighbourhood dataset is `cp-20261217-22da7a62cc`. On 17 December 2026 at 08:00 IST the unedited 3-minute-budget study returns route `walk-4204a85daea0de61`, 152 segments and 451.4768427347256 seconds of walking. The app rounds the difference for a walker to **3 min 55 s more direct sunlight for 1 min 27 s more walking**.

The [edited skyline](evidence/emulator-roundtrip.json) and [160 m cold wave](evidence/emulator-roundtrip-cold-wave.json) transfers both opened the browser's frozen walk on Android. Both reconstructed 09:40 IST with the rendered example and opened that selection in the browser. Both confirmed the original geometry after reset and deleted the temporary records.

In a separate manual test at 08:00 IST, applying **Cold wave + fog** and **50 storeys** on Android gave 21,079.0 kWh of simulated heating demand, 17,386.7 kWh of simulated electricity consumption, 169.3 peak occupants out of 180 places and 15.0 minutes of peak simulated delay per vehicle journey. With the app force-stopped, airplane mode on, both radios off and no default network, relaunching recovered the modified map and walk with the saved calculation time and a stale warning. Its sunnier walk gained 5 min 10 s for 2 min 56 s extra. **Retry** restored local service access and preserved that comparison.

### Android rendering sample

The walk comparison now draws each exposure strip in one canvas. The map caches route samples for label placement. The hourly chart reuses the three series while the selected hour changes.

The debug emulator used host GPU acceleration, two cores and a display of 800 × 1782 pixels at 320 dpi. With the edited Winterverse **Outcomes** report open, each run reset `adb shell dumpsys gfxinfo dev.helios.walk reset`, sent four alternating 1,050 ms vertical swipes between (450, 1470) and (450, 910) in one shell call, then read `adb shell dumpsys gfxinfo dev.helios.walk`.

| Run | Android UI frames | Elapsed | Frames/s | Median | 95th percentile | Missed deadlines |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 150 | 4.420 s | 33.9 | 17 ms | 31 ms | 94 |
| 2 | 251 | 4.343 s | 57.8 | 17 ms | 18 ms | 4 |
| 3 | 194 | 4.321 s | 44.9 | 17 ms | 18 ms | 58 |

These wall-clock samples include input gaps and vary with host load. They do not isolate native map rendering or measure the desktop website. A release build on a physical phone is needed to assess sustained mobile performance.

An earlier emulator pass verified permission denial for both location and camera, manual alternatives, a one-time virtual rear-camera capture, selecting the rendered reference from the system picker, editing transformed pixels and deleting the image. The camera disconnected on exit. The [compass warning](evidence/android/compass-warning.png) appeared while the virtual handset was tilted. The rotation-vector listener unregistered when Lens closed. A coarse-only permission grant without a fix led to manual selection. A force-stop and restart with airplane mode enabled, both radios disabled and no default route restored a modified 09:40 walk. Clearing walks and maps and restarting offline restored the unedited bundled 08:00 walk. Retry succeeded after reconnecting.

An emulator cannot establish outdoor position accuracy, real handset frame rates, TalkBack speech quality or optical QR recognition from a display. Verification on a physical handset and signed App Links against an owned domain remain open. The checks above use the local service. AWS verification is tracked separately.

## Hosted route check

The debug APK was built for [the live site](https://main.d1c4je2njhvj3c.amplifyapp.com/route). On 19 December 2026 the API 37 emulator ran the standard public walk and Winter Walk through Retrofit. The clear run chose the sunniest route (`walk-4204a85daea0de61`) and fog chose the fastest (`walk-705b7200d857e6fe`). Both retained the original set of routes. The earlier [Lambda report](evidence/aws/live-verification.json) covers the previous deployment check. The new run checked public responses only.

Use an isolated connected emulator. These commands are for PowerShell in the Android project directory.

```powershell
$env:HELIOS_DEBUG_ORIGIN = 'https://f7pr8v1vdj.execute-api.ap-south-1.amazonaws.com'
$env:HELIOS_WEB_ORIGIN = 'https://main.d1c4je2njhvj3c.amplifyapp.com'
.\gradlew.bat assembleDebug assembleDebugAndroidTest
adb -e install -r app/build/outputs/apk/debug/app-debug.apk
adb -e install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb -e shell am instrument -w -e class dev.helios.walk.CloudRouteTest -e cloudRoute true -e winterWalk true -e expectedApi "$env:HELIOS_DEBUG_ORIGIN/api/v1/" -e expectedRoute walk-4204a85daea0de61 dev.helios.walk.test/androidx.test.runner.AndroidJUnitRunner
```

For a server without Winter Walk, omit `-e winterWalk true`. With this option the test sends Clear and Fog through Retrofit, requires both route lists to match the legacy response, checks the selected preferences and returns both calculation IDs. This exercises contract compatibility. The mode selector is on the web.

Keep manual code entry available until the release signing certificate is associated with the web origin. This APK uses the local debug signature.
