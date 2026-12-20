package dev.helios.walk.domain

import java.net.URI
import java.time.Instant
import java.time.LocalDate
import java.time.LocalTime
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.cos
import kotlin.math.hypot
import kotlin.math.roundToInt

private val tokenFormat = Regex("[A-Za-z0-9_-]{43}")

/** Parse raw codes only in the explicit manual-entry field, never in an incoming intent. */
fun shareCode(value: String, host: String, manual: Boolean = false): String? {
    if (value.length > 512) return null
    val candidate = if (manual) value.trim() else value
    if (manual && candidate.matches(tokenFormat)) return candidate
    val uri = runCatching { URI(candidate) }.getOrNull() ?: return null
    if (uri.scheme != "https" || uri.rawAuthority != host || uri.host != host ||
        uri.rawPath != "/share" || uri.rawQuery != null
    ) return null
    return uri.rawFragment?.takeIf { it.matches(tokenFormat) }
}

fun Scenario.requiresConsent(area: Area): Boolean {
    // Even a generated Delhi walk discloses the neighbourhood selected by the user.
    if (area.areaId != DEMO_AREA_ID) return true
    val publicPoints = setOf(area.demo.origin, area.demo.destination)
    val known = publicPoints + area.center + area.inspection
    return setOf(walk.origin, walk.destination) != publicPoints ||
        walk.edits.any { it.center != area.parcel.center } ||
        point !in known || (lens != null && lens.input.location !in known)
}

/** The camera can follow a GPS fix. Retain zoom and orientation but omit its exact centre by default. */
fun Scenario.approved(area: Area, includeLocation: Boolean, includeMapCenter: Boolean = false): Scenario {
    require(includeLocation || !requiresConsent(area))
    return if (includeMapCenter) this else copy(camera = camera.copy(center = area.center))
}

fun Scenario.matches(area: Area) = walk.areaId == area.areaId && walk.datasetVersion == area.datasetVersion &&
    walk.zone == area.zone && area.contains(walk.origin) && area.contains(walk.destination)

fun Snapshot.compatible(area: Area, catalog: Meta): Boolean =
    datasetVersion == catalog.datasetVersion &&
        scenarioVersion == catalog.scenarioVersion &&
        modelVersion == catalog.modelVersion &&
        scenario.matches(area) && comparison.routes.isNotEmpty() && when {
            scenario.winter != null -> winterverse?.matches(scenario, comparison) == true
            else -> winterverse == null
        }

fun Area.initialScenario() = Scenario(demo, inspection, "explore", Viewport(center, 15.6, 0.0, 0.0), winter = WinterInputs())

private val clock = DateTimeFormatter.ofPattern("HH:mm", Locale.ENGLISH)
private val shortDay = DateTimeFormatter.ofPattern("EEE d MMM", Locale.ENGLISH)
private val stamp = DateTimeFormatter.ofPattern("d MMM yyyy, HH:mm", Locale.ENGLISH)

fun timeOf(value: String): String = runCatching { OffsetDateTime.parse(value).format(clock) }.getOrDefault("—")
fun preciseTime(value: String): String = runCatching {
    OffsetDateTime.parse(value).format(DateTimeFormatter.ofPattern("HH:mm:ss", Locale.ENGLISH))
}.getOrDefault("—")
fun dayOf(value: String): String = runCatching { OffsetDateTime.parse(value).format(shortDay) }.getOrDefault("—")
fun dated(value: String, zone: String): String =
    runCatching { Instant.parse(value).atZone(ZoneId.of(zone)).format(stamp) }.getOrDefault("—")

fun Walk.at(minute: Int, date: LocalDate = OffsetDateTime.parse(departure).toLocalDate()): Walk {
    require(minute in 0..1439 && date.year in 2000..2100)
    val local = LocalTime.of(minute / 60, minute % 60)
    val instant = date.atTime(local).atZone(ZoneId.of(zone)).toOffsetDateTime()
    return copy(departure = instant.format(DateTimeFormatter.ISO_OFFSET_DATE_TIME))
}

fun Walk.minutesOfDay(): Int = OffsetDateTime.parse(departure).toLocalTime().toSecondOfDay() / 60

fun Double.fixed(places: Int = 1): String = String.format(Locale.ENGLISH, "%.${places}f", this)
fun Coord.label(): String = "${y.fixed(5)}, ${x.fixed(5)}"
fun Double.duration(): String {
    val whole = roundToInt()
    val magnitude = kotlin.math.abs(whole)
    val sign = if (whole < 0) "−" else ""
    return sign + when {
        magnitude < 60 -> "${magnitude}s"
        magnitude % 60 == 0 -> "${magnitude / 60}m"
        else -> "${magnitude / 60}m ${magnitude % 60}s"
    }
}

data class Step(
    val street: String,
    val state: Exposure,
    val from: Coord,
    val to: Coord,
    val duration: Double,
    val distance: Double,
    val coordinates: List<Coord>,
)

/** Adjacent samples with the same state and street are a single readable walking step. */
fun Route.steps(): List<Step> = buildList {
    var start = 0
    while (start < segments.size) {
        val first = segments[start]
        var end = start + 1
        while (end < segments.size) {
            val next = segments[end]
            if (next.state != first.state || next.street != first.street) break
            end++
        }
        val group = segments.subList(start, end)
        add(
            Step(
                first.street.ifBlank { "Walking path" }, first.state, first.from, group.last().to,
                group.sumOf { it.durationSeconds }, group.sumOf { it.distanceM },
                listOf(first.from) + group.map { it.to },
            ),
        )
        start = end
    }
}

data class Remaining(val duration: Double, val sun: Double, val distance: Double)

fun List<Step>.remaining(index: Int) = drop(index).let { rest ->
    Remaining(
        rest.sumOf { it.duration },
        rest.filter { it.state == Exposure.Sun }.sumOf { it.duration },
        rest.sumOf { it.distance },
    )
}

/** Local short-distance projection for displaying GPS progress only. No routing or lighting logic. */
fun List<Step>.locate(fix: Coord, accuracyM: Double, startIndex: Int = 0): Int? {
    if (accuracyM !in 0.0..40.0 || startIndex !in indices) return null
    val dx = cos(Math.toRadians(fix.y)) * 111320.0
    val dy = 110900.0
    var match: Int? = null
    var best = maxOf(12.0, accuracyM)
    for (index in startIndex..lastIndex) {
        val vertices = this[index].coordinates
        for (offset in 1..vertices.lastIndex) {
            val a = vertices[offset - 1]
            val b = vertices[offset]
            val ax = (a.x - fix.x) * dx
            val ay = (a.y - fix.y) * dy
            val vx = (b.x - a.x) * dx
            val vy = (b.y - a.y) * dy
            val t = (-(ax * vx + ay * vy) / maxOf(1e-8, vx * vx + vy * vy)).coerceIn(0.0, 1.0)
            val distance = hypot(ax + t * vx, ay + t * vy)
            if (distance < best) {
                best = distance
                match = index
            }
        }
    }
    return match
}

enum class Heat(val label: String, val legend: String) {
    Direct("Direct sun", "Now • shade to sun"),
    Shade("Shade", "Next 30 min • 0–100% shade"),
    Daily("Daily sun", "Today • 0 to most sun minutes"),
    Comfort("Relative comfort", "Simulated index • 0–100"),
    Winter("Winter sun", "Next 30 min • 0–30 min of sun"),
    Summer("Summer shade", "Next 30 min • 0–100% shade");

    val key: String get() = name.lowercase(Locale.ROOT)

    fun fraction(cell: Cell, maxMinutes: Double): Double? {
        if (cell.state == Exposure.Unknown && this == Direct) return null
        return when (this) {
            Direct -> if (cell.state == Exposure.Sun) 1.0 else 0.0
            Shade, Summer -> cell.shadePct / 100.0
            Daily -> cell.dailySunMinutes / maxOf(1.0, maxMinutes)
            Comfort -> cell.comfort / 100.0
            Winter -> cell.nextSunMinutes / 30.0
        }.coerceIn(0.0, 1.0)
    }

    companion object {
        fun forLayer(layer: String) = entries.find { it.key == layer }
    }
}
