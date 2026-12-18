package dev.helios.walk

import android.graphics.Bitmap
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.v2.createAndroidComposeRule
import androidx.test.platform.app.InstrumentationRegistry
import dev.helios.walk.data.Study
import dev.helios.walk.data.Vault
import dev.helios.walk.domain.*
import dev.helios.walk.ui.*
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import java.io.File
import java.time.OffsetDateTime

/**
 * Optional, real browser round trip. Operates only on a disposable emulator and public test fixtures.
 * Private cache files avoid putting bearer values in arguments, UI dumps, logs or artifacts.
 */
class HandoffTest {
    @Before fun enabled() {
        assumeTrue(InstrumentationRegistry.getArguments().getString("browserHandoff") == "true")
        assumeTrue(BuildConfig.DEBUG && BuildConfig.API_BASE_URL == "http://10.0.2.2:8000/api/v1/")
    }

    @get:Rule val ui = createAndroidComposeRule<MainActivity>()
    private val context get() = ui.activity.application as HeliosApp
    private val repository get() = context.repository
    private val studio get() = ui.activity.studio
    private val state get() = studio.state.value
    private val marker get() = File(context.cacheDir, "helios-test-owner")
    private val markerKey = "browser-comparison-test"

    private fun await(predicate: (StudioState) -> Boolean) {
        val stream = studio.state
        ui.waitUntil(45_000) { predicate(stream.value) }
    }

    private fun click(label: String) {
        val button = hasText(label) and isEnabled() and hasClickAction()
        ui.waitUntil(10_000) { ui.onAllNodes(button).fetchSemanticsNodes().size == 1 }
        // The transient "snapshot opened" snackbar can obscure a scrolled button.
        // Exercise the same accessible action as TalkBack without tapping the snackbar.
        ui.onNode(button).performScrollTo().assertIsEnabled()
            .performSemanticsAction(SemanticsActions.OnClick)
    }

    /** Uses the same scanner and UI path with an Android-generated public demo QR. */
    @Test fun localRoundTrip() {
        val api = repository.api
        val area = runBlocking { api.areas().data.areas.single() }
        val scene = area.initialScenario().copy(
            walk = area.demo.copy(edits = listOf(area.parcel)),
            layer = "route",
        )
        val saved = runBlocking { api.save(scene).data }
        val key = "Bearer " + saved.ownerKey
        val id = saved.snapshot.id
        try {
            val link = runBlocking { api.share(id, key, ShareOptions(includeLocation = false)).data }
            val verified = runBlocking { api.resolve(Token(link.token)) }
            File(context.cacheDir, "helios-check.json").writeText(wire.encodeToString(verified))
            File(context.cacheDir, "helios-in.png").outputStream().use { check(makeQr(link.url).compress(Bitmap.CompressFormat.PNG, 100, it)) }
            browserRoundTrip()
            val returned = requireNotNull(state.outgoing)
            val reverse = runBlocking { api.resolve(Token(returned.token)).data }
            check(reverse.scenario.lens?.candidate?.time == reverse.scenario.walk.departure)
            check(reverse.scenario.walk.edits == scene.walk.edits)
            browserCleanup()
            val revoked = runCatching { runBlocking { api.resolve(Token(returned.token)) } }.exceptionOrNull()
            check((revoked as? retrofit2.HttpException)?.code() in setOf(404, 410))
            // Exercise the manual field's code path without exposing a bearer to UI-test diagnostics.
            val model = studio
            ui.runOnUiThread {
                model.clearOutgoing()
                check(model.openCode(link.token, manual = true))
            }
            await { it.shared && Work.Share !in it.busy }
            check(state.study?.sharedId == id && state.comparison == verified.data.comparison)
            runBlocking { check(api.revoke(link.shareId, key).isSuccessful) }
            ui.runOnUiThread { check(model.openCode(link.token, manual = true)) }
            await { Work.Share !in it.busy && Work.Share in it.issues }
            check(state.issues.getValue(Work.Share).startsWith("No active result"))
            check(state.study?.sharedId == id && state.comparison == verified.data.comparison)
        } finally {
            if (marker.exists()) browserCleanup()
            runBlocking { check(api.delete(id, key).isSuccessful) }
        }
    }

    @Test fun browserRoundTrip() {
        val input = File(context.cacheDir, "helios-in.png")
        val check = File(context.cacheDir, "helios-check.json")
        val output = File(context.cacheDir, "helios-out.png")
        val link: String
        val expected: Snapshot
        try {
            check(!output.exists() && !marker.exists()) { "Finish previous browser cleanup before starting a new run." }
            val photo = input.inputStream().use { decodePhoto(it, "image/png") }
            link = requireNotNull(readQr(photo.bitmap)) { "The browser QR image is unreadable." }
            expected = wire.decodeFromString<Envelope<Snapshot>>(check.readText()).data
        } finally {
            input.delete()
            check.delete()
        }
        val model = studio
        await { it.locations != null && Work.Load !in it.busy }
        if (state.locations?.meta?.modelVersion != expected.modelVersion) {
            ui.runOnUiThread { model.reset() }
        }
        await { it.available && Work.Load !in it.busy && Work.Compare !in it.busy }
        val owners = state.owners.map { it.scenarioId }.toSet()
        ui.runOnUiThread { check(model.openCode(link)) }
        await { it.shared && Work.Share !in it.busy }
        val study = requireNotNull(state.study)
        check(study.scene == expected.scenario) { "Saved scenario differs from browser." }
        check(study.comparison == expected.comparison) { "Route order, geometry or full-precision values differ." }
        check(study.winterverse == expected.winterverse) { "Frozen Winterverse report differed from sender." }
        assertEquals(expected.createdAt, study.sharedCreatedAt)
        check(study.meta.source in setOf("local", "aws"))
        check(study.meta.generatedAt.isNotBlank())
        assertTrue(study.scene.walk.edits.isNotEmpty())
        assertEquals("Asia/Kolkata", study.scene.walk.zone)
        assertEquals(expected.datasetVersion, study.meta.datasetVersion)
        assertEquals(expected.modelVersion, study.meta.modelVersion)
        expected.comparison.routes.forEach { route ->
            val opened = study.comparison.route(route.preference)
            check(opened.steps().flatMap { it.coordinates.zipWithNext() } == route.segments.map { it.from to it.to })
        }
        ui.runOnUiThread { model.offline() }
        await { it.storedOnly && !it.available }
        ui.onNodeWithText("may be stale", substring = true).assertExists()
        val saved = runBlocking { repository.cache.read<Study>("study") }
        check(saved == study) { "Encrypted offline retrieval differed from the shared result." }
        ui.runOnUiThread { model.restoreLast() }
        await { it.shared && it.comparison == expected.comparison }
        ui.runOnUiThread { model.reconnect() }
        await { it.shared && it.available && Work.Load !in it.busy }
        ui.onNodeWithText("Lens").performClick()
        click("Try calibrated example")
        ui.waitUntil(10_000) { ui.onAllNodesWithText("Ground calibration").fetchSemanticsNodes().isNotEmpty() }
        click("Estimate time")
        await { it.reading != null || Work.Lens in it.issues }
        check(Work.Lens !in state.issues) { "Lens calculation did not succeed." }
        val recovered = requireNotNull(state.reading).result.data.candidates.single()
        assertEquals("09:40", timeOf(recovered.time))
        click("Open in Twin")
        await { it.tab == Tab.Explore && !it.shared && it.readyToShare && Work.Compare !in it.busy }
        val selected = requireNotNull(state.scenario)
        val instant = OffsetDateTime.parse(selected.walk.departure)
        check(instant in OffsetDateTime.parse(recovered.start)..OffsetDateTime.parse(recovered.end))
        check(selected.lens?.candidate == recovered)
        check(selected.walk.edits == expected.scenario.walk.edits)
        check(selected.walk.weather == expected.scenario.walk.weather)
        check(selected.winter == (expected.scenario.winter ?: WinterInputs()))
        check(state.winter?.scenario?.hours?.first()?.time == selected.walk.departure)
        check(state.available) { "Study unexpectedly went offline, failed tasks = ${state.issues.keys}" }
        click("Share result back")
        if (selected.requiresConsent(requireNotNull(state.area))) click("Include my selected locations in this link")
        click("Create link")
        await { it.outgoing != null && Work.Share !in it.busy }
        val share = requireNotNull(state.outgoing)
        val created = state.owners.single { it.scenarioId !in owners && it.shareId == share.shareId }
        marker.writeBytes(Vault().seal(markerKey, created.scenarioId.encodeToByteArray()))
        val qr = makeQr(share.url)
        check(readQr(qr) == share.url)
        output.outputStream().use { check(qr.compress(Bitmap.CompressFormat.PNG, 100, it)) }
    }

    @Test fun browserCleanup() {
        val id = Vault().open(markerKey, marker.readBytes()).decodeToString()
        runBlocking {
            val owner = repository.cache.owners().single { it.scenarioId == id }
            repository.remove(owner, entireSnapshot = true)
            check(repository.cache.owners().none { it.scenarioId == id })
        }
        check(marker.delete())
        File(context.cacheDir, "helios-out.png").delete()
    }
}
