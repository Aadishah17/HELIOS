package dev.helios.walk.ui

import dev.helios.walk.domain.*

/** Temporary choices stay in memory, including any explicitly confirmed device fix. */
data class CityPin(val point: Coord, val label: String, val deviceFix: Boolean = false)

data class DelhiSelection(
    val origin: CityPin,
    val destination: CityPin? = null,
    val target: Target = Target.Inspect,
    val preview: CityWalk? = null,
    val speedMps: Double = 1.35,
    val error: String? = null,
) {
    val acrossCity get() = target != Target.Inspect

    fun pick(pin: CityPin): DelhiSelection = when (target) {
        Target.Inspect -> copy(origin = pin, preview = null, error = null)
        Target.Start -> copy(origin = pin, target = Target.Finish, preview = null, error = null)
        Target.Finish -> copy(destination = pin, preview = null, error = null)
    }

    fun swap(): DelhiSelection = if (destination == null) this else copy(
        origin = destination, destination = origin, preview = null, error = null,
    )

    fun request(): CityWalkRequest? {
        if (!acrossCity || destination == null || destination.point == origin.point) return null
        return CityWalkRequest(origin.point, destination.point, speedMps)
    }
}
