package dev.helios.walk

import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.v2.createAndroidComposeRule
import androidx.test.platform.app.InstrumentationRegistry
import dev.helios.walk.domain.*
import dev.helios.walk.ui.*
import dev.helios.walk.ui.Target
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test

/** Only run on a disposable emulator with the local service and -e delhiStudy true. */
class DelhiFlowTest {
    @get:Rule val ui = createAndroidComposeRule<MainActivity>()

    private fun click(label: String) {
        // An editable search field also exposes click and the typed place name.
        val button = hasText(label) and hasClickAction() and isEnabled() and !hasSetTextAction()
        ui.waitUntil(12_000) { ui.onAllNodes(button).fetchSemanticsNodes().isNotEmpty() }
        ui.onAllNodes(button).onFirst().performScrollTo().performSemanticsAction(SemanticsActions.OnClick)
    }

    @Test fun fromDemoToDelhiOverviewAndBackThroughALocalStudy() {
        assumeTrue(InstrumentationRegistry.getArguments().getString("delhiStudy") == "true")
        assumeTrue(BuildConfig.DEBUG && BuildConfig.API_BASE_URL.matches(Regex("http://(127\\.0\\.0\\.1|10\\.0\\.2\\.2):[0-9]+/api/v1/")))
        val studio = ui.activity.studio
        val stream = studio.state
        fun await(predicate: (StudioState) -> Boolean) = ui.waitUntil(60_000) { predicate(stream.value) }
        await { it.locations != null && Work.Load !in it.busy }
        ui.runOnUiThread { studio.reset() }
        if (stream.value.storedOnly) {
            await { it.area?.areaId == DEMO_AREA_ID && it.busy.isEmpty() }
            ui.runOnUiThread { studio.reconnect() }
        }
        await { it.readyToShare && it.busy.isEmpty() && it.area?.areaId == DEMO_AREA_ID }
        val demo = requireNotNull(stream.value.area)
        val baseline = stream.value.comparison
        ui.onNodeWithContentDescription("Search Delhi").performClick()
        await { it.locator != null && it.directory != null }
        ui.onNodeWithContentDescription("Delhi NCT map", substring = true).assertExists()
        ui.onNodeWithContentDescription("Zoom Delhi in").performClick()
        ui.onNodeWithContentDescription("Show all Delhi").performClick()
        click("Across Delhi")
        await { it.locator?.target == Target.Finish }
        ui.onNode(hasSetTextAction()).performTextInput("Dwarka")
        click("Dwarka")
        await { it.locator?.destination?.label == "Dwarka" }
        val destination = requireNotNull(stream.value.locator?.destination)
        click("Preview walk")
        await { it.locator?.preview != null }
        assertTrue(requireNotNull(stream.value.locator?.preview).distanceM > 1000)
        assertEquals(baseline, stream.value.comparison)
        ui.onNodeWithText("bridge access", substring = true).assertExists()
        ui.onNodeWithContentDescription("Swap Delhi endpoints").performClick()
        await { it.locator?.origin == destination && it.locator.preview == null }
        click("Local study")
        click("Open neighbourhood")
        await { it.locator == null && it.readyToShare && it.geography?.version == it.area?.datasetVersion && it.busy.isEmpty() }
        val area = requireNotNull(stream.value.area)
        assertEquals(destination.point.delhiAreaId(), area.areaId)
        assertNotEquals(demo.datasetVersion, area.datasetVersion)
        assertTrue(requireNotNull(stream.value.scenario).requiresConsent(area))
        assertEquals(area.datasetVersion, stream.value.shadows?.value?.meta?.datasetVersion)
        ui.onNodeWithText("Thermal").performClick()
        await { it.tab == Tab.Thermal && it.grid != null && it.discovery != null }
        assertEquals(area.datasetVersion, stream.value.grid?.value?.meta?.datasetVersion)
        ui.runOnUiThread { studio.offline() }
        await { it.storedOnly && it.busy.isEmpty() }
        assertEquals(area.datasetVersion, stream.value.geography?.version)
        assertNotNull(stream.value.winter)
        ui.runOnUiThread { studio.reset() }
        await { it.area?.areaId == DEMO_AREA_ID && it.shadows != null && it.busy.isEmpty() }
        assertEquals(demo.initialScenario(), stream.value.scenario)
        assertEquals(baseline, stream.value.comparison)
        assertEquals(demo.datasetVersion, stream.value.geography?.version)
    }
}
