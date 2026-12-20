package dev.helios.walk.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.os.PersistableBundle
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.core.net.toUri
import com.google.zxing.BarcodeFormat
import com.google.zxing.qrcode.QRCodeWriter
import dev.helios.walk.BuildConfig
import dev.helios.walk.data.Owner
import dev.helios.walk.domain.*

@Composable
fun Settings(state: StudioState, studio: Studio, connect: () -> Unit, close: () -> Unit) {
    var confirmClear by rememberSaveable { mutableStateOf(false) }
    var remove by remember { mutableStateOf<Owner?>(null) }
    var license by remember { mutableStateOf<String?>(null) }
    val context = LocalContext.current
    Section {
        Heading("Walk settings")
        Note("Reset returns to the original winter morning in Connaught Place and removes local building edits.")
        Primary("Reset demo", Glyph.Rotate) { studio.reset(); close() }
        SwitchRow("Use saved data only", state.storedOnly) {
            if (it) studio.offline() else connect()
        }
        TextButton(onClick = { confirmClear = true }) { Text("Clear cached walks and maps") }
        Tiny("Stored data is encrypted on this phone. Photos never leave your device. Clearing the cache keeps separate access keys for your shared links.")
        HorizontalDivider(color = Edge)
        Text("Your shared walks", style = MaterialTheme.typography.titleMedium)
        if (state.owners.isEmpty()) Note("When you share, you can revoke the link here.")
        state.owners.forEach { owner ->
            Column {
                Text("Saved ${dated(owner.createdAt, "Asia/Kolkata")} IST", style = MaterialTheme.typography.titleSmall)
                Tiny(owner.expiresAt?.let { "Link expiry ${dated(it, "Asia/Kolkata")} IST" } ?: "No active link")
                FlowRow(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    if (owner.shareId != null) {
                        TextButton(
                            onClick = { studio.forget(owner, false) },
                            enabled = state.available && Work.Share !in state.busy,
                        ) { Text("Revoke link") }
                    }
                    TextButton(onClick = { remove = owner }, enabled = state.available && Work.Share !in state.busy) {
                        Text("Delete snapshot", color = Warning)
                    }
                }
            }
        }
        state.issues[Work.Share]?.let { Note(it, Warning) }
        HorizontalDivider(color = Edge)
        Text("Calculation details", style = MaterialTheme.typography.titleMedium)
        state.study?.let { study ->
            val meta = study.meta
            LineItem("Origin", state.studySource)
            LineItem("Data", meta.datasetVersion)
            LineItem("Model", meta.modelVersion)
            LineItem("API", meta.schemaVersion)
            LineItem("Scenario version", meta.scenarioVersion.toString())
            LineItem("Generated", dated(meta.generatedAt, meta.zone))
            study.sharedCreatedAt?.let { LineItem("Snapshot saved", dated(it, meta.zone)) }
            study.winterverse?.let {
                LineItem("Simulated study", it.modelVersion)
                LineItem("Hourly samples", it.scenario.hours.size.toString())
            }
            LineItem("Service cache", if (meta.cacheHit) "Hit" else "Miss")
            LineItem("Zone", meta.zone)
            LineItem("Calculation ID", meta.calculationId)
            LineItem("Departure", study.scene.walk.departure)
            val route = study.comparison.route(state.focus ?: study.comparison.recommended)
            LineItem("Route ID", route.id)
            LineItem("Walk seconds", route.durationSeconds.toString())
            LineItem("Direct sun seconds", route.sunSeconds.toString())
            LineItem("Samples", route.segments.size.toString())
            LineItem("Virtual buildings", study.scene.walk.edits.size.toString())
        }
        Tiny("Map data © OpenStreetMap contributors. ODbL 1.0. Height estimates and mapped access may be incomplete.")
        TextButton(onClick = {
            context.startActivity(Intent(Intent.ACTION_VIEW, "https://www.openstreetmap.org/copyright".toUri()))
        }) { Text("OpenStreetMap licence") }
        Tiny("Typeface licences")
        FlowRow {
            listOf("Inter", "SpaceGrotesk", "JetBrainsMono").forEach { name ->
                TextButton(onClick = { license = name.lowercase() }) { Text(name) }
            }
        }
    }
    if (confirmClear) Confirm(
        "Clear saved walks?", "The bundled demo remains. Your separate share controls will be kept.",
        { confirmClear = false },
    ) { studio.reset(erase = true); close() }
    remove?.let { owner ->
        Confirm("Delete this snapshot?", "The link will stop working. Copies already opened on other devices are unaffected.", { remove = null }) {
            studio.forget(owner, true)
            remove = null
        }
    }
    license?.let { name ->
        val terms = remember(name) { context.assets.open("licenses/$name.txt").bufferedReader().use { it.readText() } }
        AlertDialog(onDismissRequest = { license = null }, title = { Text("Typeface licence") },
            text = { androidx.compose.foundation.lazy.LazyColumn { item { Text(terms) } } },
            confirmButton = { TextButton(onClick = { license = null }) { Text("Done") } })
    }
}

@Composable
private fun Confirm(title: String, detail: String, close: () -> Unit, action: () -> Unit) {
    AlertDialog(
        onDismissRequest = close, title = { Text(title) }, text = { Text(detail) },
        dismissButton = { TextButton(onClick = close) { Text("Cancel") } },
        confirmButton = { TextButton(onClick = action) { Text("Confirm") } },
    )
}

@Composable
fun Receive(studio: Studio, close: () -> Unit, scan: () -> Unit) {
    var code by remember { mutableStateOf("") }
    var error by remember { mutableStateOf(false) }
    Section {
        Heading("Open shared snapshot")
        Note("Scan the QR on another screen, or paste the complete link or 43-character code.")
        Primary("Scan QR code", Glyph.Qr, onClick = scan)
        OutlinedTextField(
            code, { code = it.take(513); error = false }, Modifier.fillMaxWidth(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
            visualTransformation = PasswordVisualTransformation(),
            label = { Text("Link or code") }, singleLine = true, isError = error,
        )
        if (error) Note("Invalid code. Use the full ${BuildConfig.SHARE_HOST} link or only the part after #.", Warning)
        OutlinedButton(
            onClick = { if (studio.openCode(code, manual = true)) close() else error = true },
            enabled = code.isNotBlank(), modifier = Modifier.fillMaxWidth().heightIn(min = 50.dp),
        ) { Text("Open shared snapshot") }
        Tiny("The saved result opens first. Recalculating creates an editable copy.")
    }
}

private fun copyPrivate(context: Context, value: String) {
    val clip = ClipData.newPlainText("Helios share", value)
    clip.description.extras = PersistableBundle().apply {
        // This metadata key is supported by Android 13 and later.
        putBoolean("android.content.extra.IS_SENSITIVE", true)
    }
    context.getSystemService(ClipboardManager::class.java).setPrimaryClip(clip)
}

internal fun makeQr(value: String): Bitmap {
    val code = QRCodeWriter().encode(value, BarcodeFormat.QR_CODE, 720, 720)
    val pixels = IntArray(code.width * code.height) { i ->
        if (code[i % code.width, i / code.width]) android.graphics.Color.BLACK else android.graphics.Color.WHITE
    }
    return Bitmap.createBitmap(pixels, code.width, code.height, Bitmap.Config.ARGB_8888)
}

@Composable
fun SharePanel(state: StudioState, studio: Studio, close: () -> Unit) {
    val area = state.area
    val scene = remember(state.scenario, state.focus) { studio.snapshot() }
    val context = LocalContext.current
    var consent by remember(scene) { mutableStateOf(false) }
    var includeMapCenter by remember(scene) { mutableStateOf(false) }
    val result = state.outgoing
    Section {
        Heading(if (scene?.lens != null) "Share result back" else "Share a walk")
        if (result != null) {
            val bitmap = remember(result.url) { makeQr(result.url).asImageBitmap() }
            Image(bitmap, "Private QR for this snapshot", Modifier.align(Alignment.CenterHorizontally).size(228.dp))
            Note("Anyone with this link can read the snapshot until ${dated(result.expiresAt, "Asia/Kolkata")} IST.")
            if (BuildConfig.SHARE_HOST.endsWith(".example")) {
                Tiny("Development link. Open Helios on the other device, then scan or paste the code.", Dawn)
            }
            Primary("Copy share code", Glyph.Copy) {
                copyPrivate(context, result.token)
                close()
            }
            FlowRow(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                TextButton(onClick = { copyPrivate(context, result.url); close() }) { Text("Copy link") }
                TextButton(onClick = {
                    val send = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, result.url)
                    context.startActivity(Intent.createChooser(send, "Share Helios walk"))
                }) { Text("Share link") }
            }
            Tiny("Revoke the link or delete its snapshot in Settings.")
        } else if (area?.canRoute == false) {
            Note("There is no connected local walk to share here. Choose a different Delhi neighbourhood.")
        } else if (area == null || scene == null || !state.available || state.comparison == null) {
            Note("Reconnect and calculate a walk to share it.")
        } else if (!state.readyToShare) {
            Note(if (Work.Winter in state.busy) "Finishing the 24-hour study…" else "Complete the Winterverse simulation before sharing.")
            if (Work.Winter !in state.busy) TextButton({ studio.calculateWinter() }) { Text("Retry simulation") }
        } else {
            val walk = scene.walk
            val needsConsent = scene.requiresConsent(area)
            Note("A new read-only copy includes the route, map view, selected point, simulated weather and skyline edits. The link expires after one hour.")
            LineItem("Start", area.placeName(walk.origin) ?: walk.origin.label())
            LineItem("Destination", area.placeName(walk.destination) ?: walk.destination.label())
            LineItem("Selected point", scene.point.label())
            LineItem("Shared map centre", (if (includeMapCenter) scene.camera.center else area.center).label())
            LineItem("Walk", walk.preference.title)
            LineItem("Departure", "${dayOf(walk.departure)} ${timeOf(walk.departure)} IST")
            LineItem("Building edits", walk.edits.size.toString())
            walk.edits.forEachIndexed { index, edit ->
                if (edit.center != area.parcel.center) LineItem("Building ${index + 1} centre", edit.center.label())
            }
            scene.winter?.let {
                LineItem("Simulated weather", "${walk.weather.airC.fixed()}°C · ${walk.weather.fogPct.fixed(0)}% fog")
                Tiny("Includes Winterverse assumptions and 24 simulated hourly values for heat, electricity, shelter demand and traffic.")
            }
            scene.lens?.let {
                LineItem("Lens location", it.input.location.label())
                LineItem("Lens candidate", "${timeOf(it.candidate.time)} IST")
                Tiny("Includes measurements, calibration points and the chosen time. The photo always stays on this device.")
            }
            if (needsConsent) {
                Tiny("Anyone with the link can see the exact selected locations, including custom building centres.", Dawn)
                SwitchRow("Include my selected locations in this link", consent) { consent = it }
            } else {
                Tiny("Uses public demo points.")
            }
            if (scene.camera.center != area.center) {
                Tiny("The map uses the neighbourhood centre unless you share the current view.")
                SwitchRow("Include the current map centre", includeMapCenter) { includeMapCenter = it }
            }
            Tiny("No GPS history is included.")
            if (state.issues.containsKey(Work.Share)) Note(state.issues.getValue(Work.Share), Warning)
            Primary(
                if (Work.Share in state.busy) "Creating link…" else "Create link",
                Glyph.Share, enabled = (!needsConsent || consent) && Work.Share !in state.busy,
            ) { studio.createShare(scene, consent, includeMapCenter) }
        }
        TextButton(onClick = close) { Text("Close") }
    }
}
