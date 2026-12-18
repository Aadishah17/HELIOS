package dev.helios.walk

import androidx.test.platform.app.InstrumentationRegistry
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.util.UUID

/** Opt-in public demo calculation using the installed app's real network client. */
class CloudRouteTest {
    @Test fun verifyHostedWalk() {
        val args = InstrumentationRegistry.getArguments()
        assumeTrue(BuildConfig.DEBUG && args.getString("cloudRoute") == "true")
        val url = BuildConfig.API_BASE_URL
        require(url.startsWith("https://") && url == args.getString("expectedApi"))
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val app = instrumentation.targetContext.applicationContext as HeliosApp
        val api = app.repository.api
        val area = runBlocking { api.areas().data.areas.single() }
        val result = runBlocking { api.compare(area.demo) }
        assertEquals("aws", result.meta.source)
        assertEquals("Asia/Kolkata", result.meta.zone)
        assertTrue(result.data.routes.size >= 2)
        val best = result.data.route(result.data.recommended)
        assertEquals(args.getString("expectedRoute"), best.id)
        val trace = UUID.fromString(result.meta.calculationId)
        instrumentation.sendStatus(2, android.os.Bundle().apply {
            putString("heliosCalculationId", trace.toString())
            putString("heliosRouteId", best.id)
        })
    }
}
