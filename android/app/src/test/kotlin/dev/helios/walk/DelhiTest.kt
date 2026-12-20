package dev.helios.walk

import dev.helios.walk.data.*
import dev.helios.walk.domain.*
import dev.helios.walk.ui.CityPin
import dev.helios.walk.ui.DelhiSelection
import dev.helios.walk.ui.Target
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.*
import org.junit.Test
import java.io.File
import java.net.InetAddress
import java.net.ServerSocket
import java.util.concurrent.FutureTask
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

class DelhiTest {
    private val root = File(requireNotNull(System.getProperty("helios.contracts")), "fixtures")
    private val catalog = wire.decodeFromString<Envelope<Areas>>(File(root, "locations.json").readText())
    private val demo = catalog.data.areas.single()
    private val points = listOf(
        Place("1", "Dwarka Sector 10", Coord(77.04, 28.58), "suburb"),
        Place("2", "Hauz Khas", Coord(77.20, 28.55), "neighbourhood"),
        Place("3", "Dwarka", Coord(77.05, 28.58), "suburb"),
        Place("4", "Connaught Place", demo.center, "suburb"),
        Place("5", "दिल्ली", demo.center, "city"),
    )
    private val city = Delhi(
        "nct-v1", listOf(77.0, 28.5, 77.4, 28.8),
        listOf(
            listOf(Coord(77.0, 28.5), Coord(77.3, 28.5), Coord(77.0, 28.8), Coord(77.0, 28.5)),
            listOf(Coord(77.3, 28.7), Coord(77.4, 28.8), Coord(77.4, 28.7)),
        ), points,
    )
    private val a = CityPin(points[0].point, points[0].name)
    private val b = CityPin(points[1].point, points[1].name)
    private val overview = CityWalk(listOf(a.point, b.point), 19000.5, 14074.44, 9.8, 5.0)

    @Test fun areaKeysFollowPositiveHalfUpRoundingAndNeverChangeDemoUrls() {
        assertNull(areaQuery(demo.areaId))
        assertEquals("delhi-77123-28678", Coord(77.1233, 28.6779).delhiAreaId())
        assertEquals("delhi-77124-28679", Coord(77.1235, 28.6785).delhiAreaId())
        assertEquals("delhi-77123-28678", areaQuery("delhi-77123-28678"))
        for (id in listOf("", "delhi", "delhi-77123-28678&x=1", "delhi-123456-12", "connaught-place/")) {
            assertThrows(IllegalArgumentException::class.java) { areaQuery(id) }
        }
    }

    @Test fun searchRanksExactNamesAndPreservesIndicText() {
        val search = DelhiSearch(points)
        assertEquals(listOf("Dwarka", "Dwarka Sector 10"), search.matches(" DWARKA ").map { it.name })
        assertEquals(points[0], search.matches("10 dwarka").single())
        assertEquals(points[1], search.matches("HAUZ-Khas").single())
        assertEquals(points[1], search.matches("hauzkhas").single())
        assertEquals(points[3], search.matches("CP").single())
        assertEquals(points[4], search.matches("दिल्ली").single())
        assertTrue(search.matches("!").isEmpty())
        assertTrue(search.matches("outside").isEmpty())
        assertTrue(points[2] in search.popular && points[1] in search.popular)
        assertEquals(1, search.matches("Dwarka", limit = 1).size)
        assertEquals(Coord(77.2, 28.55), parseCityPoint("28.55, 77.2"))
        listOf("nan,77", "28, 77, 2", "1e999,0", "181,0", "0,181", "no").forEach {
            assertNull(parseCityPoint(it))
        }
    }

    @Test fun boundaryChecksExteriorRingsAndRejectsEmptyOrMalformedGeometry() {
        assertTrue(city.contains(Coord(77.04, 28.57)))
        assertTrue(city.contains(Coord(77.35, 28.71)))
        assertTrue(city.contains(Coord(77.4, 28.7)))
        assertTrue(city.contains(Coord(77.1, 28.5)))
        assertFalse(city.contains(Coord(77.28, 28.69)))
        assertFalse(city.contains(Coord(76.99, 28.55)))
        assertEquals(city, wire.decodeFromString<Delhi>(wire.encodeToString(city)))
        assertThrows(IllegalArgumentException::class.java) { city.copy(boundary = emptyList()) }
        assertThrows(IllegalArgumentException::class.java) { city.copy(bounds = city.bounds.reversed()) }
        assertThrows(IllegalArgumentException::class.java) { city.copy(boundary = listOf(listOf(a.point))) }
    }

    @Test fun pinchAndPanKeepTheSelectedLocationUnderTheFingers() {
        val frame = DelhiFrame(city.bounds, 720.0, 520.0, DelhiView())
        val projected = frame.project(b.point)
        assertEquals(b.point, frame.unproject(projected.x, projected.y))
        val pan = frame.transform(projected.x, projected.y, -22.0, 30.0, 4.0)
        val moved = DelhiFrame(city.bounds, 720.0, 520.0, pan)
        val after = moved.unproject(projected.x - 22, projected.y + 30)
        assertEquals(b.point.x, after.x, 1e-10)
        assertEquals(b.point.y, after.y, 1e-10)
        assertEquals(DelhiView(), moved.transform(0.0, 0.0, 0.0, 0.0, .01))
        assertEquals(32.0, moved.transform(360.0, 260.0, 0.0, 0.0, 99.0).zoom, 0.0)
    }

    @Test fun overviewIsInvalidatedOnEndpointChangeAndCannotBecomeALocalStudy() {
        val local = DelhiSelection(a)
        assertNull(local.request())
        val start = local.copy(target = Target.Start).pick(a)
        assertEquals(Target.Finish, start.target)
        assertNull(start.request())
        assertNull(start.pick(a).request())
        val walk = start.pick(b).copy(preview = overview)
        assertEquals(CityWalkRequest(a.point, b.point, 1.35), walk.request())
        assertEquals(CityWalkRequest(b.point, a.point, 1.35), walk.swap().request())
        assertNull(walk.swap().preview)
        assertNull(walk.pick(a).preview)
        assertNull(walk.copy(target = Target.Inspect).request())
        assertEquals(overview, wire.decodeFromString<CityWalk>(wire.encodeToString(overview)))
        assertEquals(setOf("origin", "destination", "speedMps"), wire.parseToJsonElement(wire.encodeToString(walk.request())).jsonObject.keys)
        assertThrows(IllegalArgumentException::class.java) { CityWalkRequest(a.point, b.point, 2.6) }
        assertThrows(IllegalArgumentException::class.java) { overview.copy(line = emptyList()) }
        assertThrows(IllegalArgumentException::class.java) { overview.copy(originSnapM = -1.0) }
    }

    @Test fun generatedNeighbourhoodRequiresConsentEvenWithUneditedPublicPoints() {
        val key = demo.center.delhiAreaId()
        val area = demo.copy(areaId = key, demo = demo.demo.copy(areaId = key))
        val scene = area.initialScenario()
        assertTrue(demo.canRoute)
        assertTrue(area.canRoute)
        assertFalse(area.copy(routingAvailable = false).canRoute)
        assertTrue(scene.requiresConsent(area))
        assertThrows(IllegalArgumentException::class.java) { scene.approved(area, false) }
        assertEquals(scene, scene.approved(area, true))
        assertFalse(scene.matches(demo))
    }

    @Test fun customCacheCannotReplaceDemoOrDisplayInAnUnrelatedStudy() {
        val key = demo.center.delhiAreaId()
        val comparison = wire.decodeFromString<Envelope<Comparison>>(File(root, "routes.json").readText())
        val study = Study(demo.initialScenario(), comparison.data, comparison.meta)
        val pair = CachedWalk(catalog, study)
        assertTrue(pair.compatible())
        val other = study.copy(scene = study.scene.copy(walk = study.scene.walk.copy(areaId = key)))
        assertFalse(pair.copy(study = other).compatible())
        assertFalse(pair.copy(study = study.copy(meta = comparison.meta.copy(datasetVersion = "other"))).compatible())
        assertFalse(pair.copy(study = study.copy(comparison = comparison.data.copy(routes = emptyList()))).compatible())
        for (name in listOf("network", "buildings", "point", "grid", "places", "shadow")) {
            assertEquals(name, cacheSlot(DEMO_AREA_ID, name))
            assertNotEquals(name, cacheSlot(key, name))
            assertFalse(cacheSlot(key, name).contains(key))
            assertEquals(cacheSlot(key, name), cacheSlot(b.point.delhiAreaId(), name))
        }
    }

    @Test fun retrofitRoutesTheThreeMapRequestsAndSendsOnlyOverviewInputs() {
        val id = a.point.delhiAreaId()
        val envelopes = listOf(
            wire.encodeToString(catalog), wire.encodeToString(catalog),
            wire.encodeToString(Envelope(catalog.meta, JsonObject(emptyMap()))),
            wire.encodeToString(Envelope(catalog.meta, JsonObject(emptyMap()))),
            wire.encodeToString(Envelope(catalog.meta.copy(datasetVersion = city.version), city)),
            wire.encodeToString(Envelope(catalog.meta.copy(datasetVersion = city.version), overview)),
        )
        val paths = mutableListOf<String>()
        val bodies = mutableListOf<String>()
        ServerSocket(0, 1, InetAddress.getByName("127.0.0.1")).use { server ->
            server.soTimeout = 8000
            val task = FutureTask {
                for (json in envelopes) server.accept().use { peer ->
                    peer.soTimeout = 8000
                    val input = peer.getInputStream().bufferedReader()
                    paths += input.readLine().substringBeforeLast(' ')
                    var header = input.readLine()
                    var length = 0
                    while (!header.isNullOrEmpty()) {
                        if (header.startsWith("Content-Length:", ignoreCase = true)) length = header.substringAfter(':').trim().toInt()
                        header = input.readLine()
                    }
                    if (length > 0) bodies += buildString { repeat(length) { append(input.read().toChar()) } }
                    val data = json.toByteArray()
                    peer.getOutputStream().apply {
                        write("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: ${data.size}\r\nConnection: close\r\n\r\n".toByteArray())
                        write(data)
                    }
                }
            }
            thread(isDaemon = true) { task.run() }
            val api = apiAt("http://127.0.0.1:${server.localPort}/api/v1/")
            val request = CityWalkRequest(a.point, b.point, 1.35)
            runBlocking {
                assertEquals(catalog, api.areas())
                api.areas(id)
                api.buildings(id)
                api.network(id)
                assertEquals(city, api.delhi().data)
                assertEquals(overview, api.cityWalk(request).data)
            }
            task.get(8, TimeUnit.SECONDS)
            assertEquals(
                listOf(
                    "GET /api/v1/locations", "GET /api/v1/locations?areaId=$id",
                    "GET /api/v1/geography/buildings?areaId=$id", "GET /api/v1/geography/network?areaId=$id",
                    "GET /api/v1/geography/delhi", "POST /api/v1/routes/delhi",
                ), paths,
            )
            assertEquals(request, wire.decodeFromString<CityWalkRequest>(bodies.single()))
        }
    }
}
