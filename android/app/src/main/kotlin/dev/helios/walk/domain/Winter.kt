package dev.helios.walk.domain

import kotlinx.serialization.Serializable
import java.time.OffsetDateTime

/** Synthetic assumptions. Keep the defaults in lockstep with contracts/winter.json. */
@Serializable
data class WinterInputs(
    val baselineC: Double = 15.0,
    val setpointC: Double = 20.0,
    val durationHours: Int = 12,
    val basePowerKw: Double = 420.0,
    val gridLimitKw: Double = 900.0,
    val heatLossKwPerK: Double = 68.0,
    val cop: Double = 2.2,
    val shelterCapacity: Int = 180,
    val initialOccupancy: Int = 76,
    val normalRequestsPerHour: Double = 7.0,
    val clearTripMinutes: Double = 22.0,
    val tripsPerHour: Int = 600,
) {
    init {
        require(baselineC in -20.0..60.0 && setpointC in 10.0..28.0 && durationHours in 1..24)
        require(basePowerKw in 0.0..100000.0 && gridLimitKw in 0.0..200000.0)
        require(heatLossKwPerK in 0.0..5000.0 && cop in 1.0..6.0)
        require(shelterCapacity in 1..100000 && initialOccupancy in 0..shelterCapacity)
        require(normalRequestsPerHour in 0.0..10000.0 && clearTripMinutes in 1.0..60.0 && tripsPerHour in 0..100000)
    }
}

@Serializable
data class WinterRequest(val walk: Walk, val point: Coord, val winter: WinterInputs)

@Serializable
data class WinterHour(
    val time: String,
    val airC: Double,
    val fogPct: Double,
    val facadeSunPct: Double,
    val solarGainKwh: Double,
    val heatDemandKwh: Double,
    val deliveredHeatKwh: Double,
    val unmetHeatKwh: Double,
    val electricityKwh: Double,
    val baseElectricityKwh: Double,
    val heatingElectricityKwh: Double,
    val shortfallKwh: Double,
    val requests: Double,
    val arrivals: Double,
    val departures: Double,
    val occupancy: Double,
    val waiting: Double,
    val inTransit: Double,
    val delayMinutes: Double,
    val vehicleDelayHours: Double,
    val capacityHit: Boolean,
)

@Serializable
data class WinterTotals(
    val heatDemandKwh: Double,
    val deliveredHeatKwh: Double,
    val unmetHeatKwh: Double,
    val solarGainKwh: Double,
    val electricityKwh: Double,
    val baseElectricityKwh: Double,
    val heatingElectricityKwh: Double,
    val peakKw: Double,
    val shortfallKwh: Double,
    val requests: Double,
    val peakOccupancy: Double,
    val peakWaiting: Double,
    val maxDelayMinutes: Double,
    val vehicleDelayHours: Double,
    val constrainedHours: Int,
)

@Serializable
data class WinterRun(val hours: List<WinterHour>, val totals: WinterTotals)

@Serializable
data class ParkChange(val name: String, val sampleCount: Int, val beforeMinutes: Double, val afterMinutes: Double)

@Serializable
data class WinterReport(
    val modelVersion: String,
    val simulated: Boolean,
    val settings: WinterInputs,
    val baseline: WinterRun,
    val weatherOnly: WinterRun,
    val scenario: WinterRun,
    val facadeCount: Int,
    val parkCount: Int,
    val parkChanges: List<ParkChange>,
    val parkSunMinutesBefore: Double,
    val parkSunMinutesAfter: Double,
    val pointComfort: Double,
    val routeId: String,
    val routeComfort: Double,
    val routeAdjustedSunSeconds: Double,
    val explanation: String,
    val assumptions: List<String>,
) {
    fun matches(scene: Scenario, comparison: Comparison): Boolean {
        if (!simulated || modelVersion != "winterverse-1.0.0" || settings != scene.winter ||
            comparison.routes.firstOrNull { it.preference == comparison.recommended }?.id != routeId) return false
        val start = OffsetDateTime.parse(scene.walk.departure)
        return listOf(baseline, weatherOnly, scenario).all { run ->
            run.hours.size == 24 && run.hours.withIndex().all { (index, hour) ->
                runCatching { OffsetDateTime.parse(hour.time).isEqual(start.plusHours(index.toLong())) }.getOrDefault(false) &&
                    hour.occupancy in 0.0..settings.shelterCapacity.toDouble() + 1e-6 &&
                    hour.waiting >= -1e-6 && hour.inTransit >= -1e-6
            }
        }
    }
}

enum class WinterPreset(val title: String, val weather: Weather) {
    Reference("Clear · 15°C", Weather(0.0, 1.0, 45.0, 15.0, 0.0)),
    Drop("Cold · 2°C", Weather(0.0, 1.0, 45.0, 2.0, 0.0)),
    Fog("Dense fog", Weather(0.0, 1.0, 45.0, 15.0, 90.0)),
    Wave("Cold wave + fog", Weather(65.0, 4.0, 85.0, 2.0, 90.0));

    fun conditions(reference: Double): Weather = when (this) {
        Reference, Fog -> weather.copy(airC = reference)
        Drop, Wave -> weather
    }

    fun label(reference: Double) = when (this) {
        Reference -> "Clear · ${reference.fixed(1).removeSuffix(".0")}°C"
        Fog -> "Dense fog · ${reference.fixed(1).removeSuffix(".0")}°C"
        else -> title
    }
}

/** Editable text stays outside the validated, versioned wire objects until applied. */
enum class WinterField(val label: String, val min: Double, val max: Double, val whole: Boolean = false) {
    Air("Air temperature (°C)", -20.0, 60.0),
    Wind("Wind (m/s)", 0.0, 40.0),
    Humidity("Humidity (%)", 0.0, 100.0),
    Fog("Fog proxy (%)", 0.0, 100.0),
    Cloud("Cloud cover (%)", 0.0, 100.0),
    Baseline("Reference air (°C)", -20.0, 60.0),
    Setpoint("Indoor setpoint (°C)", 10.0, 28.0),
    Duration("Event duration (h)", 1.0, 24.0, true),
    Base("Non-heating load (kW)", 0.0, 100000.0),
    Limit("Electrical supply (kW)", 0.0, 200000.0),
    Loss("Heat loss (kW/K)", 0.0, 5000.0),
    Cop("Heat per electrical input (COP)", 1.0, 6.0),
    Capacity("Shelter capacity (people)", 1.0, 100000.0, true),
    Occupied("Initial occupancy (people)", 0.0, 100000.0, true),
    Requests("Usual requests per hour", 0.0, 10000.0),
    Trip("Clear journey (min)", 1.0, 60.0),
    Traffic("Vehicle journeys per hour", 0.0, 100000.0, true);

    fun validate(raw: String): Double {
        val value = raw.trim().replace(',', '.').toDoubleOrNull()
        require(value != null && value in min..max && (!whole || value % 1.0 == 0.0)) {
            "$label requires ${if (whole) "a whole number" else "a value"} from ${min.fixed(0)} to ${max.fixed(0)}."
        }
        return value
    }

    companion object {
        fun valuesFor(weather: Weather, winter: WinterInputs) = mapOf(
            Air to weather.airC, Wind to weather.windMps, Humidity to weather.humidityPct,
            Fog to weather.fogPct, Cloud to weather.cloudPct, Baseline to winter.baselineC,
            Setpoint to winter.setpointC, Duration to winter.durationHours,
            Base to winter.basePowerKw, Limit to winter.gridLimitKw, Loss to winter.heatLossKwPerK,
            Cop to winter.cop, Capacity to winter.shelterCapacity, Occupied to winter.initialOccupancy,
            Requests to winter.normalRequestsPerHour, Trip to winter.clearTripMinutes, Traffic to winter.tripsPerHour,
        ).mapValues { (_, value) -> value.toString().removeSuffix(".0") }

        fun parse(values: Map<WinterField, String>): Pair<Weather, WinterInputs> {
            fun read(field: WinterField) = field.validate(values[field].orEmpty())
            val weather = Weather(read(Cloud), read(Wind), read(Humidity), read(Air), read(Fog))
            require(read(Occupied) <= read(Capacity)) { "Initial occupancy cannot exceed shelter capacity." }
            val winter = WinterInputs(
                read(Baseline), read(Setpoint), read(Duration).toInt(), read(Base), read(Limit),
                read(Loss), read(Cop), read(Capacity).toInt(), read(Occupied).toInt(),
                read(Requests), read(Trip), read(Traffic).toInt(),
            )
            return weather to winter
        }
    }
}

fun Double.changeFrom(before: Double, places: Int = 1): String {
    val value = this - before
    val magnitude = kotlin.math.abs(value).fixed(places)
    return when {
        value == 0.0 -> magnitude
        magnitude.toDouble() == 0.0 -> if (value > 0) "+<${Math.pow(.1, places.toDouble()).fixed(places)}"
            else "−<${Math.pow(.1, places.toDouble()).fixed(places)}"
        value < 0 -> "−$magnitude"
        else -> "+$magnitude"
    }
}
