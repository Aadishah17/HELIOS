package dev.helios.walk.domain

import kotlinx.serialization.Serializable
import kotlin.math.abs
import kotlin.math.roundToInt

const val DEMO_AREA_ID = "connaught-place"
private val delhiId = Regex("delhi-[0-9]{5}-[0-9]{5}")

/** Keep the original demo URLs unchanged. Only canonical area keys can reach the API. */
fun areaQuery(areaId: String): String? = when {
    areaId == DEMO_AREA_ID -> null
    areaId.matches(delhiId) -> areaId
    else -> throw IllegalArgumentException("Unknown neighbourhood")
}

fun Coord.delhiAreaId(): String = "delhi-${(x * 1000).roundToInt()}-${(y * 1000).roundToInt()}"

private fun Coord.geographic() = x in -180.0..180.0 && y in -90.0..90.0

@Serializable
data class Delhi(
    val version: String,
    val bounds: List<Double>,
    val boundary: List<List<Coord>>,
    val places: List<Place>,
) {
    init {
        require(version.isNotBlank() && bounds.size == 4 && bounds.all(Double::isFinite))
        require(bounds[0] < bounds[2] && bounds[1] < bounds[3])
        require(Coord(bounds[0], bounds[1]).geographic() && Coord(bounds[2], bounds[3]).geographic())
        require(boundary.isNotEmpty() && boundary.all { it.size >= 3 && it.all(Coord::geographic) })
        require(places.all { it.name.isNotBlank() && it.point.geographic() })
    }

    /** The directory supplies exterior rings. The service validates the rounded study cell. */
    fun contains(point: Coord): Boolean = point.x in bounds[0]..bounds[2] && point.y in bounds[1]..bounds[3] &&
        boundary.any { ring ->
            var inside = false
            var a = ring.last()
            for (b in ring) {
                if (point.x in minOf(a.x, b.x)..maxOf(a.x, b.x) &&
                    point.y in minOf(a.y, b.y)..maxOf(a.y, b.y) &&
                    abs((point.x - a.x) * (b.y - a.y) - (point.y - a.y) * (b.x - a.x)) < 1e-12
                ) return true
                if ((a.y > point.y) != (b.y > point.y) &&
                    point.x < a.x + (b.x - a.x) * (point.y - a.y) / (b.y - a.y)
                ) inside = !inside
                a = b
            }
            inside
        }
}

@Serializable
data class CityWalkRequest(val origin: Coord, val destination: Coord, val speedMps: Double) {
    init {
        require(origin.geographic() && destination.geographic() && origin != destination)
        require(speedMps in 0.6..2.5)
    }
}

/** Network overview only. There is deliberately no exposure or Winterverse result here. */
@Serializable
data class CityWalk(
    val line: List<Coord>,
    val distanceM: Double,
    val durationSeconds: Double,
    val originSnapM: Double,
    val destinationSnapM: Double,
) {
    init {
        require(line.size >= 2 && line.all(Coord::geographic))
        require(listOf(distanceM, durationSeconds, originSnapM, destinationSnapM).all { it.isFinite() && it >= 0 })
    }
}

private val separator = Regex("[^\\p{L}\\p{M}\\p{N}]+")
private fun String.searchKey() = lowercase().replace(separator, " ").trim()

/** Search the public directory on the phone. Typed names and coordinates never become queries. */
class DelhiSearch(places: List<Place>) {
    private class Entry(val place: Place) {
        val name = place.name.searchKey()
        val compact = name.replace(" ", "")
        val locality = place.kind in setOf("city", "town", "suburb", "neighbourhood", "quarter", "village", "locality")
    }

    private val entries = places.map(::Entry)
    val popular = listOf(
        "Dwarka", "Rohini", "Hauz Khas", "Shahdara", "Karol Bagh", "Saket", "Lajpat Nagar",
        "Narela", "Najafgarh", "Connaught Place", "Mayur Vihar", "Janakpuri", "Chandni Chowk",
    ).mapNotNull { name ->
        val key = name.searchKey()
        entries.firstOrNull { it.locality && it.name == key }?.place
    }.ifEmpty { places.take(8) }

    fun matches(query: String, limit: Int = 8): List<Place> {
        val key = query.take(100).searchKey().let { if (it == "cp") "connaught place" else it }
        if (key.isEmpty()) return emptyList()
        val compact = key.replace(" ", "")
        val tokens = key.split(' ')
        return entries.mapNotNull { item ->
            val rank = when {
                item.compact == compact -> 0
                item.name.startsWith(key) -> 1
                item.compact.startsWith(compact) -> 2
                item.name.contains(" $key") -> 3
                tokens.all { it in item.name } -> 4
                compact in item.compact -> 5
                else -> return@mapNotNull null
            }
            rank to item
        }.sortedWith(compareBy({ it.first }, { !it.second.locality }, { it.second.name.length }, { it.second.name }))
            .take(limit).map { it.second.place }
    }
}

/** Text alternative to pin placement. The field displays latitude first, as in the study UI. */
fun parseCityPoint(value: String): Coord? {
    val pair = value.split(',')
    if (pair.size != 2) return null
    val latitude = pair[0].trim().toDoubleOrNull()?.takeIf { it in -90.0..90.0 } ?: return null
    val longitude = pair[1].trim().toDoubleOrNull()?.takeIf { it in -180.0..180.0 } ?: return null
    return Coord(longitude, latitude)
}
