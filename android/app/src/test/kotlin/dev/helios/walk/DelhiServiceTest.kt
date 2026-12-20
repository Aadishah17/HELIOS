package dev.helios.walk

import dev.helios.walk.data.apiAt
import dev.helios.walk.domain.*
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test

/** Opt-in interoperability check. Use only the local service and public directory entries. */
class DelhiServiceTest {
    @Test fun localDirectoryAndStudyAgreeWithAndroid() {
        assumeTrue(System.getenv("HELIOS_ANDROID_DELHI_TEST") == "true")
        assumeTrue(BuildConfig.DEBUG && BuildConfig.API_BASE_URL.matches(Regex("http://127\\.0\\.0\\.1:[0-9]+/api/v1/")))
        val api = apiAt(BuildConfig.API_BASE_URL)
        runBlocking {
            val demo = api.areas().data.areas.single()
            assertEquals(DEMO_AREA_ID, demo.areaId)
            val index = api.delhi()
            val city = index.data
            assertEquals(index.meta.datasetVersion, city.version)
            assertTrue(city.contains(demo.center))
            val dwarka = DelhiSearch(city.places).matches("Dwarka").first()
            assertEquals("Dwarka", dwarka.name)
            assertTrue(city.contains(dwarka.point))
            val areaId = dwarka.point.delhiAreaId()
            val catalog = api.areas(areaId)
            val area = catalog.data.areas.single()
            assertEquals(areaId, area.areaId)
            assertTrue(area.canRoute)
            assertTrue(area.contains(dwarka.point))
            assertEquals(area.datasetVersion, catalog.meta.datasetVersion)
            assertNotEquals(area.datasetVersion, demo.datasetVersion)
            val scene = area.initialScenario()
            val comparison = api.compare(scene.walk)
            assertTrue(comparison.data.routes.isNotEmpty())
            val report = api.winterverse(WinterRequest(scene.walk, scene.point, requireNotNull(scene.winter)))
            assertTrue(report.data.matches(scene, comparison.data))
            for (meta in listOf(
                comparison.meta, report.meta, api.buildings(areaId).meta, api.network(areaId).meta,
                api.shadows(scene.walk.scene()).meta,
                api.point(PointRequest(scene.walk.scene(), scene.point)).meta,
                api.grid(GridRequest(scene.walk.scene(), 16)).meta,
                api.discover(DiscoverRequest(scene.walk.scene(), "next")).meta,
            )) {
                assertEquals(area.datasetVersion, meta.datasetVersion)
                assertEquals(catalog.meta.modelVersion, meta.modelVersion)
            }
            val route = api.cityWalk(CityWalkRequest(demo.center, dwarka.point, 1.35))
            assertEquals(city.version, route.meta.datasetVersion)
            assertTrue(route.data.distanceM > 1000)
            assertEquals(route.data.distanceM / 1.35, route.data.durationSeconds, .1)
        }
    }
}
