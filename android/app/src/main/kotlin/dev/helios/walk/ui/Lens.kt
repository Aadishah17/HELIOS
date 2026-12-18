package dev.helios.walk.ui

import android.app.DatePickerDialog
import android.view.WindowManager
import androidx.activity.compose.LocalActivity
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.relocation.BringIntoViewRequester
import androidx.compose.foundation.relocation.bringIntoViewRequester
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.*
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewmodel.compose.viewModel
import dev.helios.walk.domain.*
import kotlinx.coroutines.*
import java.time.LocalDate
import java.time.OffsetDateTime
import java.time.ZoneId
import kotlin.math.cos
import kotlin.math.sin

/** Rotation-safe, memory-only editing. No pixel data, local image paths or EXIF in the Studio model. */
class LensSession : ViewModel() {
    var revision = 0
    var draft by mutableStateOf<Measurements?>(null)
    var photo by mutableStateOf<LocalPhoto?>(null)
    var rendered by mutableStateOf(false)
    var photoMode by mutableStateOf(false)

    fun release() {
        photo = null
        rendered = false
        photoMode = false
        draft = null
    }

    override fun onCleared() = release()
}

@Composable
fun LensPanel(state: StudioState, studio: Studio, share: () -> Unit) {
    val scene = state.scenario ?: return
    val initial = remember(scene.point, scene.walk.departure) {
        Measurements.initial(scene.point, OffsetDateTime.parse(scene.walk.departure).toLocalDate())
    }
    val session = viewModel<LensSession>()
    LaunchedEffect(state.resetKey) {
        if (state.resetKey != session.revision) {
            session.release()
            session.revision = state.resetKey
        }
    }
    val form = session.draft ?: initial
    var problem by remember { mutableStateOf<String?>(null) }
    var capture by rememberSaveable { mutableStateOf(false) }
    var loading by remember { mutableStateOf(false) }
    val context = LocalContext.current
    val activity = LocalActivity.current
    val scope = rememberCoroutineScope()
    val photo = session.photo
    val photoMode = session.photoMode
    val sample = session.rendered

    if (photo != null && !sample) DisposableEffect(activity) {
        val window = activity?.window
        val flag = WindowManager.LayoutParams.FLAG_SECURE
        val secure = window?.attributes?.flags?.and(flag) == flag
        if (!secure) window?.addFlags(flag)
        onDispose { if (!secure) window?.clearFlags(flag) }
    }

    fun update(value: Measurements) {
        session.draft = value
        studio.clearReading()
        problem = null
    }
    fun setPhoto(value: LocalPhoto, reference: Measurements? = null) {
        capture = false
        session.photoMode = true
        session.photo = value
        session.rendered = reference != null
        update(reference ?: initial)
    }
    fun example() {
        if (loading) return
        loading = true
        scope.launch {
            try {
                val (image, reference) = withContext(Dispatchers.IO) {
                    context.assets.open("lens-reference.png").use { decodePhoto(it) } to
                        Measurements.example(studio.lensReference())
                }
                setPhoto(image, reference)
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                problem = "Reference unavailable. Choose a photo or enter measured values."
            } finally {
                loading = false
            }
        }
    }
    fun estimate() {
        val input = try {
            require(!photoMode || photo != null) { "Choose a photo or enter measured values." }
            form.input(if (photoMode) photo?.width else null, if (photoMode) photo?.height else null)
        } catch (error: IllegalArgumentException) {
            problem = error.message
            return
        }
        problem = null
        session.draft = form
        studio.estimate(input)
    }
    if (capture) CameraDialog(false, close = { capture = false }, onPhoto = { setPhoto(it) })
    Section {
        Heading("When was this shadow?")
        Note("Use an upright object of known height on level ground. A measured shadow can match more than one time.")
        if (scene.lens != null) {
            Note("Twin is set to ${timeOf(scene.lens.candidate.time)} IST.", Dawn)
            if (state.shared) {
                TextButton({ studio.requestTab(Tab.Explore) }) { Text("View reconstruction") }
            } else TextButton(share, enabled = state.readyToShare) { Text("Share result back") }
        }
        if (!sample) {
            Primary(if (loading) "Opening example…" else "Try calibrated example", Glyph.Lens, enabled = !loading, onClick = ::example)
            Tiny("Rendered image with known ground coordinates and a separate accuracy check.")
        }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            OutlinedButton(onClick = { capture = true }, modifier = Modifier.heightIn(min = 48.dp)) {
                Mark(Glyph.Camera)
                Spacer(Modifier.width(8.dp))
                Text("Camera")
            }
            PhotoPicker("Choose photo", { problem = it }) { setPhoto(it) }
        }
        if (photo != null) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Choice("Calibrated photo", photoMode) { session.photoMode = true; update(form) }
                Choice("Measured", !photoMode) { session.photoMode = false; update(form) }
            }
        }
        if (photoMode && photo != null) key(photo) {
            Annotation(photo, form, sample, ::update, remove = {
                studio.clearReading()
                session.release()
                problem = null
            })
        }
        HorizontalDivider(color = Edge)
        Text(if (photoMode) "Ground calibration" else "Enter measurements", style = MaterialTheme.typography.titleLarge)
        DateControls(form, ::update)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Field("Latitude", form.latitude, Modifier.weight(1f)) { update(form.copy(latitude = it)) }
            Field("Longitude", form.longitude, Modifier.weight(1f)) { update(form.copy(longitude = it)) }
        }
        Tiny("India · Asia/Kolkata (IST). Confirm the site and local date. Image capture time is never read.")
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Field("Height (m)", form.height, Modifier.weight(1f)) { update(form.copy(height = it)) }
            Field("Uncertainty ±m", form.uncertainty, Modifier.weight(1f)) { update(form.copy(uncertainty = it)) }
        }
        if (!photoMode) Field("Ground shadow length (m)", form.length, Modifier.fillMaxWidth()) {
            update(form.copy(length = it))
        }
        if (photoMode) {
            Field("True bearing of ground +Y (°)", form.north, Modifier.fillMaxWidth()) { update(form.copy(north = it)) }
            Tiny("Optional. Clockwise from true north to +Y, with +X to its right. Leave blank if unknown.")
        } else {
            Field("True shadow bearing (°)", form.shadow, Modifier.fillMaxWidth()) { update(form.copy(shadow = it)) }
            Tiny("Optional. Clockwise from true north, from base to tip.")
        }
        Field("Bearing tolerance (±°)", form.tolerance, Modifier.fillMaxWidth()) { update(form.copy(tolerance = it)) }
        Compass(runCatching { form.location() }.getOrNull())
        Tiny("Estimating sends only the entered coordinates, dates and measurements to the HELIOS service. Photos stay on your phone.")
        problem?.let { Note(it, Warning, Modifier.semantics { liveRegion = LiveRegionMode.Polite }) }
        if (!state.available) Note("Reconnect to search daylight. You can still edit marks offline.", Dawn)
        state.issues[Work.Lens]?.let { Note(it, Warning) }
        Primary(
            if (Work.Lens in state.busy) "Searching daylight…" else "Estimate time", Glyph.Clock,
            enabled = state.available && Work.Lens !in state.busy, onClick = ::estimate,
        )
    }
    state.reading?.let { Results(it, studio) }
}

@Composable
private fun DateControls(form: Measurements, update: (Measurements) -> Unit) {
    val context = LocalContext.current
    var picking by rememberSaveable { mutableStateOf<String?>(null) }
    if (picking != null) {
        DisposableEffect(picking) {
            val range = picking == "end"
            val date = if (range) form.end ?: form.day else form.day
            val dialog = DatePickerDialog(context, { _, year, month, day ->
                val selected = LocalDate.of(year, month + 1, day)
                update(if (range) form.copy(end = selected) else form.copy(day = selected, end = null))
                picking = null
            }, date.year, date.monthValue - 1, date.dayOfMonth)
            val zone = ZoneId.systemDefault()
            val min = if (range) form.day else LocalDate.of(2000, 1, 1)
            val last = LocalDate.of(2100, 12, 31)
            val max = if (range) minOf(last, form.day.plusDays(6)) else last
            dialog.datePicker.minDate = min.atStartOfDay(zone).toInstant().toEpochMilli()
            dialog.datePicker.maxDate = max.atStartOfDay(zone).toInstant().toEpochMilli()
            dialog.setOnDismissListener { picking = null }
            dialog.show()
            onDispose { dialog.setOnDismissListener(null); dialog.dismiss() }
        }
    }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedButton({ picking = "start" }, modifier = Modifier.heightIn(min = 48.dp)) {
            Mark(Glyph.Calendar)
            Spacer(Modifier.width(7.dp))
            Text(form.day.toString())
        }
        TextButton({ picking = "end" }) { Text(form.end?.let { "To $it" } ?: "Add end date") }
        if (form.end != null) TextButton({ update(form.copy(end = null)) }) { Text("Single day") }
    }
}

@Composable
private fun Results(reading: Reading, studio: Studio) {
    val data = reading.result.data
    val input = reading.input
    val bring = remember { BringIntoViewRequester() }
    LaunchedEffect(reading.result.meta.calculationId) { withFrameNanos {}; bring.bringIntoView() }
    HorizontalDivider(color = Edge)
    Section {
        Column(Modifier.bringIntoViewRequester(bring).semantics { liveRegion = LiveRegionMode.Polite }) {
            Heading(when (data.candidates.size) {
                0 -> "No plausible match"
                1 -> "1 plausible window"
                else -> "${data.candidates.size} plausible windows"
            })
            Note(data.explanation)
        }
        if (data.candidates.size > 1) Note("Altitude may repeat in the morning and afternoon. A known bearing can distinguish them.", Dawn)
        LineItem("Sun altitude", "${data.altitudeDeg.fixed(2)}°")
        LineItem("Ground shadow", "${data.lengthM.fixed(3)} m")
        data.bearingDeg?.let { LineItem("True bearing", "${it.fixed(2)}°") }
        LineItem("Measurement uncertainty", "±${input.uncertaintyM} m")
        if (data.bearingDeg != null) LineItem("Bearing tolerance", "±${input.bearingToleranceDeg}°")
        data.reprojectionErrorPx?.let { LineItem("Reprojection residual", "${it.fixed(3)} px") }
        data.checkErrorM?.let { LineItem("Independent check", "${it.fixed(4)} m") }
        if (!data.inArea) Note("Outside the mapped area. Twin will show a reference dial and the same time in Delhi.", Dawn)
        reading.result.meta.warnings.forEach { Tiny(it, Dawn) }
        if (data.candidates.isEmpty()) Note("Check height, ground length, true direction, date and uncertainty before trying again.")
        data.candidates.forEach { candidate ->
            Column(
                Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(Raised).padding(14.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Tiny("${dayOf(candidate.time)} · IST", Dawn)
                Text("${preciseTime(candidate.start)}–${preciseTime(candidate.end)}", style = MaterialTheme.typography.headlineSmall)
                Note("Best match ${timeOf(candidate.time)} · Shadow ${candidate.shadowBearingDeg.fixed()}°")
                Tiny("Altitude residual ${candidate.altitudeResidualDeg.fixed(3)}°" +
                    (candidate.bearingResidualDeg?.let { " · Bearing residual ${it.fixed(3)}°" } ?: ""))
                Primary("Open in Twin", Glyph.Explore) { studio.openCandidate(candidate) }
            }
        }
    }
}

@Composable
fun ShadowDial(selection: Selection) {
    val bearing = selection.candidate.shadowBearingDeg
    val angle = Math.toRadians(bearing)
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(Raised).padding(12.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Tiny("N", White)
            Canvas(Modifier.size(92.dp)) {
                val r = size.minDimension / 2 - 3.dp.toPx()
                val v = Offset(sin(angle).toFloat() * r * .8f, -cos(angle).toFloat() * r * .8f)
                drawCircle(Edge, r, style = Stroke(1.dp.toPx()))
                drawLine(Edge, center - Offset(0f, r), center + Offset(0f, r), 1.dp.toPx())
                drawLine(Edge, center - Offset(r, 0f), center + Offset(r, 0f), 1.dp.toPx())
                drawLine(Blue, center, center + v, 5.dp.toPx(), cap = StrokeCap.Round)
                drawCircle(Gold, 7.dp.toPx(), center - v)
                drawCircle(White, 4.dp.toPx(), center)
            }
        }
        Column(Modifier.weight(1f)) {
            Text("Reference scene", style = MaterialTheme.typography.titleSmall)
            Tiny("${selection.input.location.label()} · ${selection.input.heightM.fixed(2)} m upright")
            Tiny("Sun ${selection.candidate.elevationDeg.fixed(2)}° high · blue shadow points ${bearing.fixed(1)}°")
            Tiny("${preciseTime(selection.candidate.start)}–${preciseTime(selection.candidate.end)} IST", Dawn)
        }
    }
}
