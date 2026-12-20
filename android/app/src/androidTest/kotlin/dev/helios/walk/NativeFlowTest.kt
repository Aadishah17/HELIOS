package dev.helios.walk

import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.v2.createAndroidComposeRule
import androidx.compose.ui.unit.dp
import androidx.core.graphics.ColorUtils
import androidx.test.ext.junit.runners.AndroidJUnit4
import dev.helios.walk.domain.*
import dev.helios.walk.ui.*
import org.junit.Assert.*
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class NativeFlowTest {
    @get:Rule val ui = createAndroidComposeRule<MainActivity>()
    private val studio get() = ui.activity.studio

    private fun waitFor(predicate: (StudioState) -> Boolean) {
        val stream = studio.state
        ui.waitUntil(30_000) { predicate(stream.value) }
    }

    private fun click(label: String) {
        ui.waitUntil(10_000) { ui.onAllNodesWithText(label).fetchSemanticsNodes().size == 1 }
        ui.onNodeWithText(label).performScrollTo().performClick()
    }

    @Before fun publicDemo() {
        val model = studio
        ui.runOnUiThread { model.offline(); model.reset() }
        waitFor { it.storedOnly && it.comparison != null && it.busy.isEmpty() }
    }

    @Test fun cachedRouteSurvivesRecreationAndSupportsManualProgress() {
        ui.onNodeWithText("3m 55s more sun").assertIsDisplayed()
        ui.onNodeWithText("may be stale", substring = true).assertExists()
        click("View walking steps")
        waitFor { it.tab == Tab.Route }
        ui.onNodeWithText("609 m").performScrollTo().assertIsDisplayed()
        click("Follow walk")
        click("Next step")
        waitFor { it.progress == 1 }
        ui.activityRule.scenario.recreate()
        waitFor { it.tab == Tab.Route && it.storedOnly && it.progress == 1 }
        ui.onNodeWithContentDescription("Offline route", substring = true).assertExists()
        click("Start over")
        waitFor { it.progress == 0 }
        ui.onNode(hasText("Fastest") and hasClickAction()).performScrollTo().performClick()
        waitFor { it.focus == Preference.Fastest }
    }

    @Test fun controlsHaveLabelsTouchTargetsAndReadableForegroundColors() {
        for (label in listOf("Search Delhi", "Open shared snapshot", "Share this walk", "Settings and diagnostics")) {
            ui.onNodeWithContentDescription(label).assertHasClickAction()
                .assertHeightIsAtLeast(48.dp).assertWidthIsAtLeast(48.dp)
        }
        ui.onNodeWithText("View walking steps").assertHasClickAction().assertHeightIsAtLeast(48.dp)
        assertEquals(android.graphics.Color.BLACK, Ink.toArgb())
        listOf(Ink, Panel, Raised, Elevated).forEach { background ->
            assertTrue(ColorUtils.calculateContrast(ControlOutline.toArgb(), background.toArgb()) >= 3.0)
            listOf(Muted, White, Gold, Dawn, Blue, Cyan, Mint, Coral, Warning).forEach { foreground ->
                val contrast = ColorUtils.calculateContrast(foreground.toArgb(), background.toArgb())
                assertTrue("Foreground contrast is $contrast", contrast >= 4.5)
            }
        }
    }

    @Test fun offlineLocatorNeverReplacesThePublicDemoOrStartsRequests() {
        val before = studio.state.value
        ui.onNodeWithContentDescription("Search Delhi").performClick()
        waitFor { it.locator != null }
        ui.onNodeWithText("Delhi NCT").assertIsDisplayed()
        ui.onNodeWithText("Connaught Place demo works offline", substring = true).assertExists()
        assertTrue(studio.state.value.busy.isEmpty())
        ui.onNodeWithContentDescription("Close Delhi search").performClick()
        waitFor { it.locator == null }
        assertEquals(before.study, studio.state.value.study)
        assertEquals(before.scenario, studio.state.value.scenario)
        assertTrue(studio.state.value.storedOnly)
    }

    @Test fun offlineThermalOffersLegibleTextAndBothSeasonalLayers() {
        ui.onNodeWithText("Thermal").performClick()
        waitFor { it.tab == Tab.Thermal && it.grid != null && it.discovery != null && it.point != null }
        Heat.entries.chunked(2).forEach { pair ->
            val bounds = pair.map { heat ->
                ui.onNode(hasText(heat.label) and hasClickAction())
                    .assertHeightIsAtLeast(48.dp).assertWidthIsAtLeast(48.dp).getUnclippedBoundsInRoot()
            }
            assertEquals(bounds.first().top, bounds.last().top)
            assertTrue(bounds.first().right < bounds.last().left)
        }
        click("Summer shade")
        waitFor { it.heat == Heat.Summer }
        ui.onNodeWithText("Next 30 min • 0–100% shade").assertExists()
        click("Winter sun")
        waitFor { it.heat == Heat.Winter }
        ui.onNodeWithText("Rajiv Chowk bench 1").assertExists()
        ui.onAllNodesWithText("540 min").onFirst().assertExists()
        ui.onNodeWithContentDescription("Show sunlight overlay").performScrollTo().performClick()
        ui.onNodeWithText("Winter sun").assertDoesNotExist()
        ui.onNodeWithContentDescription("Show sunlight overlay").performClick()
        ui.onNode(hasText("Winter sun") and hasClickAction()).assertExists()
    }

    @Test fun renderedLensCanRotateAndDeleteWithoutAnyPermissionOrServer() {
        ui.onNodeWithText("Lens").performClick()
        click("Try calibrated example")
        ui.waitUntil(10_000) { ui.onAllNodesWithText("Ground calibration").fetchSemanticsNodes().isNotEmpty() }
        ui.onNodeWithContentDescription("Rotate photo clockwise").performScrollTo().performClick()
        ui.onNodeWithContentDescription("Zoom photo in").performClick()
        ui.onNodeWithText("1.5×").assertExists()
        ui.activityRule.scenario.recreate()
        ui.onNodeWithText("Ground calibration").assertExists()
        click("Edit pixels")
        ui.onNodeWithText("654.978").assertExists()
        click("Delete")
        ui.onNodeWithText("Ground calibration").assertDoesNotExist()
        ui.onNodeWithText("Estimate time").assertIsNotEnabled()
    }

    @Test fun invalidInputDoesNotOpenADeepLinkOrChangeTheWalk() {
        val before = studio.state.value.scenario
        ui.onNodeWithContentDescription("Open shared snapshot").performClick()
        ui.onNode(hasSetTextAction()).performTextInput("https://invalid.example/share#invalid")
        ui.onNode(hasText("Open shared snapshot") and hasClickAction()).performClick()
        ui.onNodeWithText("Invalid code.", substring = true).assertExists()
        assertEquals(before, studio.state.value.scenario)
    }

    @Test fun demoResetRestoresLayerVisibilityAndClearsProgress() {
        val model = studio
        ui.runOnUiThread {
            model.progress(1)
            model.setHeat(Heat.Summer)
            model.setOverlay(false)
            model.setShadow(false)
            model.sortDaily(true)
            model.showWinter(true)
            model.reset()
        }
        waitFor { it.busy.isEmpty() && it.shadows != null && it.tab == Tab.Explore }
        val state = model.state.value
        assertEquals(requireNotNull(state.area).initialScenario(), state.scenario)
        assertEquals(Heat.Direct, state.heat)
        assertEquals(0, state.progress)
        assertTrue(state.overlay && state.showShadow && state.storedOnly)
        assertFalse(state.longest || state.winterPanel || state.canUndo || state.canRedo)
    }

    @Test fun simulatedHourlyReportIsReadableWithoutTheNetwork() {
        val report = requireNotNull(studio.state.value.winter)
        check(report.simulated && report.scenario.hours.size == 24)
        click("Winterverse")
        ui.onNodeWithText("SIMULATED").assertExists()
        ui.onNodeWithText("Heat needed").assertExists()
        click("Traffic")
        ui.onNodeWithContentDescription("Next simulation hour").performScrollTo().performClick()
        ui.onNodeWithText("Hour 2 of 24", substring = true).assertExists()
        click("Shelter")
        ui.onNodeWithText("In transit").assertExists()
        click("Electricity")
        ui.onNodeWithText("Peak / limit").assertExists()
        click("Sunlight")
        ui.onNodeWithText("Palika Park").assertExists()
        click("Assumptions")
        ui.onNodeWithText("Electrical supply (kW)").assertExists()
        click("Conditions")
        ui.onNodeWithText("Reconnect to change", substring = true).assertExists()
        ui.onNodeWithContentDescription("Back to walk").performScrollTo().performClick()
        ui.onNodeWithText("View walking steps").assertExists()
    }
}
