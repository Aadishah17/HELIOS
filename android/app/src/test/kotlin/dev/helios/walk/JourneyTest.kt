package dev.helios.walk

import dev.helios.walk.data.Api
import dev.helios.walk.domain.*
import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Test
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.POST
import java.io.File
import java.time.LocalDate
import java.time.OffsetDateTime

private val contractRoot = File(requireNotNull(System.getProperty("helios.contracts")))
private inline fun <reified T> decode(file: String): T = wire.decodeFromString(File(contractRoot, file).readText())
private inline fun <reified T> fixture(name: String) = decode<Envelope<T>>("fixtures/$name.json")

class JourneyTest {
    private val catalog = fixture<Areas>("locations")
    private val area = catalog.data.areas.single()
    private val sample = fixture<Comparison>("routes")
    private val recommended = sample.data.route(sample.data.recommended)
    private val reference = decode<LensInput>("lens-reference.json")

    @Test fun winterWalkIsOptionalAndHonoursTheServerRecommendation() {
        assertFalse(wire.encodeToJsonElement(area.demo).jsonObject.containsKey("winterWalk"))
        val fog = area.demo.copy(winterWalk = WinterWalk("fog"))
        assertEquals(fog, wire.decodeFromJsonElement<Walk>(wire.encodeToJsonElement(fog)))
        val comparison = wire.encodeToJsonElement(sample.data).jsonObject
        val extended = JsonObject(comparison + mapOf(
            "recommended" to JsonPrimitive("fastest"),
            "winterWalk" to buildJsonObject {
                put("weatherScenario", "fog")
                put("reasonCode", "FOG")
                put("recommendedRouteId", sample.data.routes.first().id)
            },
        ))
        val response = wire.decodeFromJsonElement<Comparison>(extended)
        assertEquals(sample.data.routes, response.routes)
        assertEquals(sample.data.routes.first(), response.route(response.recommended))
    }

    @Test fun apiMethodsAgreeWithOpenApi() {
        val paths = decode<JsonObject>("openapi.json").getValue("paths").jsonObject
        val operations = Api::class.java.declaredMethods.flatMap { it.annotations.asList() }.mapNotNull {
            when (it) {
                is GET -> it.value to "get"
                is POST -> it.value to "post"
                is DELETE -> it.value to "delete"
                else -> null
            }
        }
        assertTrue(operations.size >= 14)
        for ((endpoint, verb) in operations) {
            val schema = paths.getValue("/api/v1/$endpoint").jsonObject.getValue(verb).jsonObject
            assertTrue(schema.getValue("responses").jsonObject.keys.any { it.startsWith('2') })
        }
    }

    @Test fun fixturesShareMetadataAndUnits() {
        val layers = listOf(
            sample.meta, fixture<JsonObject>("buildings").meta, fixture<JsonObject>("network").meta,
            fixture<Shadows>("shadows").meta, fixture<PointResult>("point").meta, fixture<Discovery>("discover").meta,
            fixture<Grid>("thermal").meta, fixture<LensResult>("lens").meta,
        )
        layers.forEach { meta ->
            assertEquals(catalog.meta.schemaVersion, meta.schemaVersion)
            assertEquals(catalog.meta.scenarioVersion, meta.scenarioVersion)
            assertEquals(catalog.meta.modelVersion, meta.modelVersion)
            assertEquals(catalog.meta.datasetVersion, meta.datasetVersion)
            assertEquals(area.zone, meta.zone)
            assertEquals("s", meta.units["duration"])
            assertEquals("m", meta.units["distance"])
            assertTrue(meta.calculationId.isNotBlank())
        }
        assertEquals(OffsetDateTime.parse(area.demo.departure).toInstant(), OffsetDateTime.parse(sample.meta.instantUtc).toInstant())
    }

    @Test fun fixedPublicWalkKeepsFullPrecisionAndOrder() {
        assertEquals("walk-705b7200d857e6fe", sample.data.routes.first().id)
        assertEquals("walk-4204a85daea0de61", recommended.id)
        assertEquals(152, recommended.segments.size)
        assertEquals(609.4937376918796, recommended.distanceM, 1e-9)
        assertEquals(451.4768427347256, recommended.durationSeconds, 1e-9)
        assertEquals(413.3714411555065, recommended.sunSeconds, 1e-9)
        assertEquals(86.8300714470825, recommended.addedSeconds, 1e-9)
        assertEquals("3m 55s", recommended.gainedSunSeconds.duration())
        assertEquals("1m 27s", recommended.addedSeconds.duration())
        for (route in sample.data.routes) {
            assertTrue(route.addedSeconds <= sample.data.budgetSeconds + .001)
            val steps = route.steps()
            assertEquals(route.geometry.coordinates, listOf(steps.first().from) + steps.flatMap { it.coordinates.drop(1) })
            assertEquals(route.segments.map { it.from to it.to }, steps.flatMap { it.coordinates.zipWithNext() })
            assertEquals(route.durationSeconds, steps.remaining(0).duration, 1e-6)
            assertEquals(route.distanceM, steps.remaining(0).distance, 1e-6)
            assertEquals(route.sunSeconds, steps.remaining(0).sun, 1e-6)
            assertEquals(Remaining(.0, .0, .0), steps.remaining(steps.size))
            assertTrue(steps.remaining(1).duration < steps.remaining(0).duration)
        }
    }

    @Test fun gpsOnlyMatchesNearbyPreciseForwardSteps() {
        val steps = recommended.steps()
        assertEquals(0, steps.locate(steps.first().from, 5.0))
        assertNull(steps.locate(steps.first().from, 120.0))
        assertNull(steps.locate(Pair2(77.0, 29.0), 5.0))
        assertNull(steps.locate(steps.first().from, 5.0, steps.size))
        assertEquals(steps.lastIndex, steps.locate(steps.last().to, 5.0, steps.lastIndex))
    }

    @Test fun localTimeUsesStudyZoneAndPreservesConstraints() {
        assertEquals(480, area.demo.minutesOfDay())
        val evening = area.demo.at(1439, LocalDate.of(2027, 3, 1))
        assertEquals("2027-03-01T23:59:00+05:30", evening.departure)
        assertEquals(area.demo.detour, evening.detour)
        assertEquals("23:59", timeOf(evening.departure))
        assertThrows(IllegalArgumentException::class.java) { area.demo.at(1440) }
        assertThrows(IllegalArgumentException::class.java) { area.demo.at(10, LocalDate.of(2101, 1, 1)) }
    }

    @Test fun locationConsentCoversEachSensitivePart() {
        val demo = area.initialScenario()
        val other = area.places.first { it.point !in setOf(area.demo.origin, area.demo.destination, area.inspection, area.center) }.point
        assertFalse(demo.requiresConsent(area))
        val moved = demo.copy(camera = demo.camera.copy(center = other))
        assertEquals(area.center, moved.approved(area, false).camera.center)
        assertEquals(area.center, moved.approved(area, true).camera.center)
        assertEquals(other, moved.approved(area, false, includeMapCenter = true).camera.center)
        assertThrows(IllegalArgumentException::class.java) { demo.copy(point = other).approved(area, false) }
        assertFalse(demo.copy(walk = area.demo.copy(origin = area.demo.destination, destination = area.demo.origin)).requiresConsent(area))
        assertTrue(demo.copy(walk = area.demo.copy(origin = other)).requiresConsent(area))
        assertTrue(demo.copy(point = other).requiresConsent(area))
        val choice = Selection(reference, fixture<LensResult>("lens").data.candidates.single())
        assertFalse(demo.copy(lens = choice).requiresConsent(area))
        assertTrue(demo.copy(lens = choice.copy(input = reference.copy(location = other))).requiresConsent(area))
    }

    @Test fun importedBuildingCentresRequireConsentEvenWhenOnlyOneCoordinateDiffers() {
        val demo = area.initialScenario()
        val parcel = area.parcel
        val tower = parcel.copy(heightM = 160.0)
        for (edit in listOf(parcel, tower)) {
            val standard = demo.copy(walk = demo.walk.copy(edits = listOf(edit)))
            assertFalse(standard.requiresConsent(area))
            assertEquals(listOf(edit), standard.approved(area, false).walk.edits)
        }
        val moved = tower.copy(id = "other", center = tower.center.copy(x = Math.nextUp(tower.center.x)))
        val shared = demo.copy(walk = demo.walk.copy(edits = listOf(parcel, moved)))
        val imported = wire.decodeFromString<Scenario>(wire.encodeToString(shared))
        assertTrue(imported.requiresConsent(area))
        assertThrows(IllegalArgumentException::class.java) { imported.approved(area, false) }
        assertThrows(IllegalArgumentException::class.java) { imported.approved(area, false, includeMapCenter = true) }
        assertEquals(shared, imported.approved(area, true))
    }

    @Test fun mixedCatalogsAreNeverRecalculatedAsSameSnapshot() {
        val snapshot = Snapshot("id", area.initialScenario().copy(winter = null), sample.data, sample.meta.modelVersion,
            area.datasetVersion, sample.meta.scenarioVersion, sample.meta.generatedAt)
        assertTrue(snapshot.compatible(area, catalog.meta))
        assertFalse(snapshot.copy(modelVersion = "other").compatible(area, catalog.meta))
        assertFalse(snapshot.copy(datasetVersion = "other").compatible(area, catalog.meta))
        assertFalse(snapshot.copy(scenarioVersion = 999).compatible(area, catalog.meta))
        assertFalse(snapshot.copy(scenario = snapshot.scenario.copy(walk = area.demo.copy(origin = Coord(.0, .0)))).compatible(area, catalog.meta))
    }

    @Test fun shareLinksUseOneExactAuthorityPathAndFragment() {
        val code = "a".repeat(41) + "-_"
        val host = "helios.example"
        val link = "https://$host/share#$code"
        assertEquals(code, shareCode(link, host))
        assertEquals(code, shareCode(" $code ", host, manual = true))
        listOf(
            code, "http://$host/share#$code", "https://$host@other.example/share#$code",
            "https://a@$host/share#$code", "https://$host:443/share#$code", "https://$host/share?x=1#$code",
            "https://$host/share/#$code", "https://$host.example/share#$code", "$link=", "$link#",
            link.dropLast(1), "$link\n", link.replace("-_", "%21"), "x".repeat(513),
        ).forEach { assertNull(shareCode(it, host)) }
    }

    @Test fun invalidPairsAndMalformedNumbersAreRejected() {
        listOf("[]", "[1]", "[1,2,3]", "[NaN,2]", "[1e900,3]").forEach { invalid ->
            assertTrue(runCatching { wire.decodeFromString<Coord>(invalid) }.isFailure)
        }
        assertEquals(area.demo, wire.decodeFromString<Walk>(wire.encodeToString(area.demo)))
        assertEquals(reference, wire.decodeFromString<LensInput>(wire.encodeToString(reference)))
    }

    @Test fun overlaysDoNotMutateServerGeometry() {
        val city = fixture<Grid>("thermal").data
        val spots = fixture<Discovery>("discover").data.places
        assertTrue(spots.isNotEmpty())
        assertTrue(spots.all { area.contains(it.point) })
        assertEquals(area.inspection, fixture<PointResult>("point").data.point)
        Heat.entries.forEach { heat ->
            val polygons = wire.parseToJsonElement(city.geoJson(heat)).jsonObject.getValue("features").jsonArray
            assertTrue(polygons.isNotEmpty())
            polygons.forEach {
                val value = it.jsonObject.getValue("properties").jsonObject.getValue("value").jsonPrimitive.double
                assertTrue(value in 0.0..1.0)
            }
        }
        assertEquals(EMPTY_GEOMETRY, routeGeometry(null, recommended))
        assertTrue(routeGeometry(recommended, sample.data.routes.first()).contains("fastest"))
        assertEquals(EMPTY_GEOMETRY, editGeometry(emptyList()))
        assertTrue(editGeometry(listOf(area.parcel)).contains("Polygon"))
        assertTrue(pointGeometry(spots, area.center, area.demo.origin).contains("progress"))
    }
}
