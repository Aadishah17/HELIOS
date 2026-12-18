package dev.helios.walk

import dev.helios.walk.domain.*
import org.junit.Assert.*
import org.junit.Test
import java.io.File
import kotlin.math.abs

class WinterTest {
    private val folder = File(requireNotNull(System.getProperty("helios.contracts")))
    private inline fun <reified T> fixture(name: String): Envelope<T> =
        wire.decodeFromString(File(folder, "fixtures/$name.json").readText())
    private val regular = fixture<WinterReport>("winterverse").data
    private val stress = fixture<WinterReport>("cold-wave").data
    private val catalog = fixture<Areas>("locations")
    private val area = catalog.data.areas.single()
    private val comparison = fixture<Comparison>("routes").data

    @Test fun browserAndAndroidDefaultsAndPresetsMatch() {
        val expected = wire.decodeFromString<WinterInputs>(File(folder, "winter.json").readText())
        assertEquals(expected, WinterInputs())
        assertEquals(expected, regular.settings)
        assertEquals(expected, stress.settings)
        assertEquals(8.5, WinterPreset.Reference.conditions(8.5).airC, .0)
        assertEquals(8.5, WinterPreset.Fog.conditions(8.5).airC, .0)
        assertEquals(2.0, WinterPreset.Wave.conditions(8.5).airC, .0)
        WinterPreset.entries.forEach { preset ->
            val editable = WinterField.valuesFor(preset.weather, expected)
            assertEquals(preset.weather to expected, WinterField.parse(editable))
        }
        assertEquals(2.0, stress.scenario.hours.first().airC, .0)
        assertEquals(90.0, stress.scenario.hours.first().fogPct, .0)
        assertTrue(stress.baseline.hours.all { it.airC == 15.0 && it.fogPct == 0.0 })
        assertEquals(stress.baseline.hours.last().airC, stress.scenario.hours.last().airC, .0)
    }

    @Test fun everyInputBoundIsEnforcedBeforeSending() {
        val fields = WinterField.valuesFor(area.demo.weather, WinterInputs())
        WinterField.entries.forEach { field ->
            assertEquals(field.min, field.validate(field.min.toString()), .0)
            assertEquals(field.max, field.validate(field.max.toString()), .0)
            listOf("NaN", "1e700", "", (field.min - 1).toString(), (field.max + 1).toString()).forEach {
                assertThrows(IllegalArgumentException::class.java) { WinterField.parse(fields + (field to it)) }
            }
            if (field.whole) assertThrows(IllegalArgumentException::class.java) { field.validate("2.5") }
        }
        assertThrows(IllegalArgumentException::class.java) {
            WinterField.parse(fields + (WinterField.Capacity to "75"))
        }
    }

    @Test fun frozenReportMustBelongToTheExactScenario() {
        val scene = area.initialScenario()
        val report = Snapshot(
            "public", scene, comparison, catalog.meta.modelVersion, area.datasetVersion,
            catalog.meta.scenarioVersion, catalog.meta.generatedAt, regular,
        )
        assertTrue(report.compatible(area, catalog.meta))
        assertFalse(report.copy(winterverse = null).compatible(area, catalog.meta))
        assertFalse(report.copy(winterverse = stress).compatible(area, catalog.meta))
        assertFalse(regular.copy(simulated = false).matches(scene, comparison))
        assertFalse(regular.copy(modelVersion = "").matches(scene, comparison))
        assertFalse(regular.copy(modelVersion = "winterverse-2.0.0").matches(scene, comparison))
        assertFalse(regular.copy(routeId = comparison.routes.first().id).matches(scene, comparison))
        assertFalse(regular.matches(scene.copy(walk = scene.walk.at(65)), comparison))
        assertFalse(regular.matches(scene.copy(winter = WinterInputs(cop = 3.4)), comparison))
        val truncated = regular.scenario.copy(hours = regular.scenario.hours.dropLast(1))
        assertFalse(regular.copy(scenario = truncated).matches(scene, comparison))
        assertEquals(report, wire.decodeFromString<Snapshot>(wire.encodeToString(report)))
    }

    @Test fun allHourlyStatesConservePeopleAndSeparateHeatFromElectricity() {
        for (report in listOf(regular, stress)) {
            val limits = report.settings
            for (run in listOf(report.baseline, report.weatherOnly, report.scenario)) {
                assertEquals(24, run.hours.size)
                var people = limits.initialOccupancy.toDouble()
                for (hour in run.hours) {
                    people += hour.requests - hour.departures
                    assertEquals(people, hour.occupancy + hour.waiting + hour.inTransit, 1e-6)
                    assertTrue(hour.occupancy in .0..limits.shelterCapacity.toDouble())
                    assertEquals(hour.heatDemandKwh, hour.deliveredHeatKwh + hour.unmetHeatKwh, 1e-6)
                    assertEquals(hour.deliveredHeatKwh, hour.heatingElectricityKwh * limits.cop, 1e-6)
                    assertEquals(hour.electricityKwh, hour.baseElectricityKwh + hour.heatingElectricityKwh, 1e-6)
                    assertTrue(hour.electricityKwh <= limits.gridLimitKw + 1e-6)
                }
                assertEquals(run.hours.sumOf { it.heatDemandKwh }, run.totals.heatDemandKwh, 1e-6)
                assertEquals(run.hours.sumOf { it.electricityKwh }, run.totals.electricityKwh, 1e-6)
                assertEquals(run.hours.sumOf { it.requests }, run.totals.requests, 1e-6)
                assertEquals(run.hours.sumOf { it.vehicleDelayHours }, run.totals.vehicleDelayHours, 1e-6)
                assertEquals(run.hours.maxOf { it.electricityKwh }, run.totals.peakKw, 1e-6)
            }
        }
    }

    @Test fun daylightGeometryOnlyChangesWithTheSkyline() {
        assertEquals(regular.scenario, regular.weatherOnly)
        assertEquals(stress.baseline.hours.map { it.facadeSunPct }, stress.weatherOnly.hours.map { it.facadeSunPct })
        assertTrue(stress.scenario.hours.zip(stress.weatherOnly.hours).any { (a, b) ->
            abs(a.facadeSunPct - b.facadeSunPct) > 1e-6
        })
        assertTrue(stress.scenario.totals.heatDemandKwh > stress.weatherOnly.totals.heatDemandKwh)
        assertTrue(stress.scenario.totals.unmetHeatKwh > 0)
        assertTrue(stress.scenario.totals.vehicleDelayHours > 0)
        assertTrue(stress.scenario.totals.peakOccupancy > stress.baseline.totals.peakOccupancy)
        val park = stress.parkChanges.single { it.name == "Palika Park" }
        assertEquals(463.64, park.beforeMinutes, .01)
        assertEquals(451.79, park.afterMinutes, .01)
        assertTrue(park.sampleCount > 0)
    }
}
