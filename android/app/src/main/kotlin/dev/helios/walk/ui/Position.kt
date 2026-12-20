package dev.helios.walk.ui

import android.Manifest.permission.ACCESS_COARSE_LOCATION
import android.Manifest.permission.ACCESS_FINE_LOCATION
import android.content.Context
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.hardware.GeomagneticField
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.location.LocationManager
import android.os.CancellationSignal
import android.os.Build
import android.os.SystemClock
import android.view.Surface
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.core.location.LocationManagerCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.currentStateAsState
import dev.helios.walk.domain.*
import kotlinx.coroutines.delay
import kotlin.math.abs

private data class Fix(val coord: Coord, val accuracyM: Double, val precise: Boolean, val ageSeconds: Long)

private fun android.location.Location.asFix(precise: Boolean): Fix? {
    val age = (SystemClock.elapsedRealtimeNanos() - elapsedRealtimeNanos) / 1_000_000_000
    if (age !in 0..60 || !hasAccuracy() || !accuracy.isFinite()) return null
    return Fix(Coord(longitude, latitude), accuracy.toDouble(), precise, age)
}

private fun Context.hasPermission(name: String) = checkSelfPermission(name) == PERMISSION_GRANTED

/** A fix is requested once, with a time limit. Only an explicitly confirmed origin can leave this device. */
@Composable
fun LocationAction(
    state: StudioState, studio: Studio, start: Boolean,
    onCityPoint: ((CityPin) -> Unit)? = null,
) {
    val area = state.area ?: return
    val walk = state.walk ?: return
    val context = LocalContext.current
    val life by LocalLifecycleOwner.current.lifecycle.currentStateAsState()
    var pending by remember { mutableStateOf(false) }
    var fix by remember { mutableStateOf<Fix?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    val denial = "Location access is off. Choose a place or tap the map."
    val unavailable = "No current fix. Check your location settings or choose a place manually."
    val permissions = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        if (context.hasPermission(ACCESS_COARSE_LOCATION)) pending = true else error = denial
    }
    val city = onCityPoint != null
    val active = life == Lifecycle.State.RESUMED && if (city) state.locator != null
        else state.tab == Tab.Route && state.locator == null
    if (pending && active) {
        DisposableEffect(Unit) {
            val manager = context.getSystemService(LocationManager::class.java)
            val signal = CancellationSignal()
            val precise = context.hasPermission(ACCESS_FINE_LOCATION)
            val providers = buildList {
                if (precise) add(LocationManager.GPS_PROVIDER)
                if (Build.VERSION.SDK_INT >= 31) add(LocationManager.FUSED_PROVIDER)
                add(LocationManager.NETWORK_PROVIDER)
                if (!precise) add(LocationManager.GPS_PROVIDER)
            }
            try {
                val enabled = providers.filter(manager::isProviderEnabled)
                val provider = enabled.firstOrNull()
                if (provider == null || context.checkSelfPermission(ACCESS_COARSE_LOCATION) != PERMISSION_GRANTED) {
                    error = unavailable
                    pending = false
                } else {
                    // Android applies the same coarse-location obfuscation to cached and fresh fixes.
                    // Accept a recent fix only on first-party confirmation, never for automatic progress.
                    val recent = if (start) enabled.mapNotNull {
                        runCatching { manager.getLastKnownLocation(it)?.asFix(precise) }.getOrNull()
                    }.minByOrNull { it.ageSeconds } else null
                    if (recent != null) {
                        pending = false
                        fix = recent
                    } else {
                        LocationManagerCompat.getCurrentLocation(
                            manager, provider, signal, ContextCompat.getMainExecutor(context),
                        ) { location ->
                            if (signal.isCanceled) return@getCurrentLocation
                            pending = false
                            fix = location?.asFix(precise)
                            if (fix == null) error = unavailable
                        }
                    }
                }
            } catch (_: SecurityException) {
                error = denial
                pending = false
            } catch (_: IllegalArgumentException) {
                error = unavailable
                pending = false
            }
            onDispose {
                signal.cancel()
                pending = false
            }
        }
        LaunchedEffect(Unit) {
            delay(12_000)
            pending = false
            error = unavailable
        }
    }
    TextButton(onClick = {
        if (pending) pending = false
        else if (context.hasPermission(ACCESS_COARSE_LOCATION)) pending = true
        else permissions.launch(arrayOf(ACCESS_COARSE_LOCATION, ACCESS_FINE_LOCATION))
    }) {
        Mark(Glyph.Location)
        Spacer(Modifier.width(6.dp))
        Text(when {
            pending -> "Stop locating"
            city -> "Use my location"
            start -> "Start here"
            else -> "Find my step"
        })
    }

    val current = fix
    if (current != null || error != null) {
        val inside = current != null && if (city) state.directory?.contains(current.coord) == true
            else area.contains(current.coord)
        val index = if (current != null && !start && inside) {
            state.route?.steps()?.locate(current.coord, current.accuracyM, state.progress)
        } else null
        val close: () -> Unit = { fix = null; error = null }
        AlertDialog(
            onDismissRequest = close,
            title = { Text(if (city) "Place your pin" else if (start) "Choose your start" else "Check walk progress") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (current != null) {
                        val kind = if (!current.precise || current.accuracyM > 40) "Approximate" else "Device location"
                        Note("$kind · ±${current.accuracyM.fixed(0)} m · ${current.ageSeconds} s old", color = Dawn)
                        Note(when {
                            city && !inside -> "Outside Delhi NCT. Choose a place inside the boundary."
                            city -> "Use ${current.coord.label()}? Opening an area sends the rounded location to HELIOS. A walk preview sends both exact points."
                            !inside -> "Outside ${area.name}. Choose the demo entrance or another place."
                            start -> "Use ${current.coord.label()} as the origin? Calculating this walk sends this point to the HELIOS API."
                            index == null -> "The fix is too far away or too coarse to match a step. Choose a step manually."
                            else -> "You are near step ${index + 1}. The location match stays on this phone."
                        })
                    } else Note(error.orEmpty())
                }
            },
            confirmButton = {
                when {
                    onCityPoint != null -> if (inside) {
                        TextButton(onClick = {
                            close()
                            onCityPoint(CityPin(current.coord, "My location", deviceFix = true))
                        }) { Text("Use this point") }
                    }
                    start && inside -> TextButton(onClick = {
                        close()
                        studio.change(walk.copy(origin = current.coord))
                    }) { Text("Use this point") }
                    start -> TextButton(onClick = {
                        close()
                        studio.change(walk.copy(origin = area.demo.origin))
                    }) { Text("Demo entrance") }
                    index != null -> TextButton(onClick = { close(); studio.progress(index) }) { Text("Go to step") }
                }
            },
            dismissButton = { TextButton(onClick = close) { Text("Cancel") } },
        )
    }
}

private data class HeadingHint(val magnetic: Double, val pitch: Double, val roll: Double, val accuracy: Int)

@Composable
fun Compass(position: Coord?) {
    val manager = LocalContext.current.getSystemService(SensorManager::class.java)
    val sensor = remember(manager) { manager.getDefaultSensor(Sensor.TYPE_ROTATION_VECTOR) }
    val view = LocalView.current
    val life by LocalLifecycleOwner.current.lifecycle.currentStateAsState()
    var enabled by remember { mutableStateOf(false) }
    var missing by remember(sensor) { mutableStateOf(sensor == null) }
    var hint by remember { mutableStateOf<HeadingHint?>(null) }
    SwitchRow("Compass and level", enabled) { enabled = it }
    if (!enabled) return
    if (sensor != null && life == Lifecycle.State.RESUMED) {
        DisposableEffect(manager, sensor, view) {
            val listener = object : SensorEventListener {
                val matrix = FloatArray(9)
                val screen = FloatArray(9)
                val angles = FloatArray(3)
                var last = 0L
                override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) = Unit
                override fun onSensorChanged(event: SensorEvent) {
                    if (event.timestamp - last < 160_000_000L) return
                    last = event.timestamp
                    SensorManager.getRotationMatrixFromVector(matrix, event.values)
                    val (x, y) = when (view.display?.rotation) {
                        Surface.ROTATION_90 -> SensorManager.AXIS_Y to SensorManager.AXIS_MINUS_X
                        Surface.ROTATION_180 -> SensorManager.AXIS_MINUS_X to SensorManager.AXIS_MINUS_Y
                        Surface.ROTATION_270 -> SensorManager.AXIS_MINUS_Y to SensorManager.AXIS_X
                        else -> SensorManager.AXIS_X to SensorManager.AXIS_Y
                    }
                    if (!SensorManager.remapCoordinateSystem(matrix, x, y, screen)) return
                    SensorManager.getOrientation(screen, angles)
                    hint = HeadingHint(
                        (Math.toDegrees(angles[0].toDouble()) + 360) % 360,
                        Math.toDegrees(angles[1].toDouble()), Math.toDegrees(angles[2].toDouble()), event.accuracy,
                    )
                }
            }
            missing = !manager.registerListener(listener, sensor, SensorManager.SENSOR_DELAY_UI)
            onDispose {
                manager.unregisterListener(listener)
                hint = null
            }
        }
    }
    val direction = hint
    val declination = remember(position) {
        position?.let { GeomagneticField(it.y.toFloat(), it.x.toFloat(), 0f, System.currentTimeMillis()).declination }
    }
    when {
        missing -> Note("No rotation sensor available. Enter a measured bearing if known.", Dawn)
        direction == null -> Note("Waiting for a direction. Keep the phone flat.")
        else -> {
            LineItem("Magnetic heading", "${direction.magnetic.fixed()}°")
            if (declination != null) {
                val trueNorth = (direction.magnetic + declination + 360) % 360
                LineItem("True heading, approx.", "${trueNorth.fixed()}°")
            }
            LineItem("Pitch / roll", "${direction.pitch.fixed()}° / ${direction.roll.fixed()}°")
            if (direction.accuracy < SensorManager.SENSOR_STATUS_ACCURACY_HIGH ||
                abs(direction.pitch) > 20 || abs(direction.roll) > 20
            ) Note("Heading may be inaccurate. Hold flat, away from metal.", Dawn)
        }
    }
    Tiny("True heading uses the current estimated declination at the entered site. Phone heading cannot calibrate the ground plane of a photo.")
}
