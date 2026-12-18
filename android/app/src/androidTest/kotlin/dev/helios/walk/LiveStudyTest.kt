package dev.helios.walk

import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.v2.createAndroidComposeRule
import androidx.test.platform.app.InstrumentationRegistry
import dev.helios.walk.domain.*
import dev.helios.walk.ui.*
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test

/** Deliberately opt in on a temporary emulator attached to the local study service. */
class LiveStudyTest {
    @get:Rule val ui = createAndroidComposeRule<MainActivity>()

    private fun click(label: String) {
        val button = hasText(label) and hasClickAction() and isEnabled()
        ui.waitUntil(12_000) { ui.onAllNodes(button).fetchSemanticsNodes().isNotEmpty() }
        ui.onAllNodes(button).onFirst().performScrollTo().performSemanticsAction(SemanticsActions.OnClick)
    }

    @Test fun linkedStudy() {
        assumeTrue(InstrumentationRegistry.getArguments().getString("browserHandoff") == "true")
        assumeTrue(BuildConfig.DEBUG && BuildConfig.API_BASE_URL == "http://10.0.2.2:8000/api/v1/")
        val studio = ui.activity.studio
        val stream = studio.state
        fun waitFor(match: (StudioState) -> Boolean) = ui.waitUntil(45_000) { match(stream.value) }
        fun stable() = waitFor { state ->
            state.readyToShare && state.busy.none { it in listOf(Work.Load, Work.Compare, Work.Winter, Work.Shadow, Work.Point) }
        }
        waitFor { it.locations != null && Work.Load !in it.busy }
        ui.runOnUiThread { studio.reset() }
        stable()
        val area = requireNotNull(stream.value.area)
        val original = requireNotNull(stream.value.scenario)
        assertEquals(area.demo, original.walk)
        click("Winterverse")
        click("Conditions")
        click("Clear · 15°C")
        stable()
        val clear = requireNotNull(stream.value.winter)
        assertEquals(clear.baseline, clear.scenario)
        val sunlight = stream.value.shadows?.value?.data
        click("Dense fog · 15°C")
        stable()
        val fog = requireNotNull(stream.value.winter)
        check(sunlight != null && stream.value.shadows?.value?.data == sunlight)
        check(fog.scenario.totals.vehicleDelayHours > 0)
        assertEquals(clear.scenario.totals.heatDemandKwh, fog.scenario.totals.heatDemandKwh, 1e-6)
        click("Cold · 2°C")
        stable()
        check(requireNotNull(stream.value.winter).scenario.totals.heatDemandKwh > clear.scenario.totals.heatDemandKwh)
        click("Cold wave + fog")
        click("50 storeys")
        stable()
        val stress = requireNotNull(stream.value.winter)
        assertTrue(stress.scenario.totals.unmetHeatKwh > 0)
        assertEquals(160.0, stream.value.walk!!.edits.single().heightM, 0.0)
        check(stress.parkChanges.any { it.beforeMinutes > it.afterMinutes })
        click("Undo")
        stable()
        check(stream.value.walk!!.edits.isEmpty())
        click("Redo")
        stable()
        check(stream.value.winter == stress)
        val limited = WinterInputs(shelterCapacity = 120, baselineC = 11.0)
        ui.runOnUiThread { studio.change(requireNotNull(stream.value.walk), 0, settings = limited) }
        stable()
        check(stream.value.winter!!.scenario.totals.peakWaiting > 0)
        click("Dense fog · 11°C")
        stable()
        assertEquals(11.0, stream.value.walk!!.weather.airC, 0.0)
        assertEquals(limited, stream.value.winter!!.settings)
        click("Reset conditions")
        stable()
        check(stream.value.winter!!.settings == WinterInputs())
        check(stream.value.walk!!.weather == WinterPreset.Reference.weather)
        check(stream.value.walk!!.edits.single().heightM == 160.0)
        val next = area.demo.at(560)
        ui.runOnUiThread {
            studio.change(area.demo.at(695), 0)
            studio.change(area.demo.at(951), 0)
            studio.change(next, 0)
        }
        stable()
        assertEquals(next, stream.value.walk)
        check(stream.value.winter!!.scenario.hours.first().time == next.departure)
        check(stream.value.shadows!!.value.meta.instantUtc == stream.value.study!!.meta.instantUtc)
        ui.onNodeWithText("Thermal").performClick()
        waitFor { it.tab == Tab.Thermal && it.grid != null && it.discovery != null }
        val seat = stream.value.discovery!!.value.data.places.first()
        click("Walk here")
        waitFor { it.tab == Tab.Route && it.readyToShare }
        stable()
        assertEquals(seat.point, stream.value.walk!!.destination)
        assertTrue(stream.value.route!!.segments.isNotEmpty())
        assertTrue(requireNotNull(studio.snapshot()).requiresConsent(area))
        ui.runOnUiThread { studio.reset() }
        stable()
        assertEquals(area.demo, stream.value.walk)
        check(stream.value.scenario?.lens == null && !stream.value.canUndo)
    }
}
