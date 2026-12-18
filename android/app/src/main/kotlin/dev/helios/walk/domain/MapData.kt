package dev.helios.walk.domain

import kotlinx.serialization.json.*
import kotlin.math.cos
import kotlin.math.sin

const val EMPTY_GEOMETRY = """{"type":"FeatureCollection","features":[]}"""

private fun feature(shape: String, coordinates: JsonElement, properties: JsonObject) = buildJsonObject {
    put("type", "Feature")
    putJsonObject("geometry") {
        put("type", shape)
        put("coordinates", coordinates)
    }
    put("properties", properties)
}

private fun collection(features: List<JsonObject>) = buildJsonObject {
    put("type", "FeatureCollection")
    put("features", JsonArray(features))
}.toString()

private fun polygon(ring: List<Coord>, properties: JsonObject = JsonObject(emptyMap())) =
    feature("Polygon", wire.encodeToJsonElement(listOf(ring + ring.first())), properties)

fun Grid.geoJson(heat: Heat): String {
    val cellWidth = (bounds[2] - bounds[0]) / resolution / 2
    val cellHeight = (bounds[3] - bounds[1]) / resolution / 2
    val maximum = cells.maxOfOrNull { it.dailySunMinutes } ?: 1.0
    return collection(cells.mapNotNull { cell ->
        val value = heat.fraction(cell, maximum) ?: return@mapNotNull null
        val (x, y) = cell.point
        polygon(
            listOf(
                Coord(x - cellWidth, y - cellHeight), Coord(x + cellWidth, y - cellHeight),
                Coord(x + cellWidth, y + cellHeight), Coord(x - cellWidth, y + cellHeight),
            ),
            buildJsonObject { put("value", value) },
        )
    })
}

/** Renderer approximation in local east/north metres. Server owns all analytical shadows. */
fun editGeometry(edits: List<Edit>): String = collection(edits.map { edit ->
    val angle = Math.toRadians(edit.rotationDeg)
    val xScale = 111320.0 * cos(Math.toRadians(edit.center.y))
    val ring = listOf(-1 to -1, 1 to -1, 1 to 1, -1 to 1).map { (signX, signY) ->
        val dx = signX * edit.widthM / 2
        val dy = signY * edit.lengthM / 2
        Coord(
            edit.center.x + (dx * cos(angle) + dy * sin(angle)) / xScale,
            edit.center.y + (dy * cos(angle) - dx * sin(angle)) / 110900.0,
        )
    }
    polygon(ring)
})

fun routeGeometry(primary: Route?, fastest: Route?) = collection(buildList {
    if (primary == null) return@buildList
    if (fastest != null && primary.id != fastest.id) add(
        feature("LineString", wire.encodeToJsonElement(fastest.geometry.coordinates), buildJsonObject {
            put("kind", "fastest")
        }),
    )
    primary.steps().forEach { step ->
        add(feature("LineString", wire.encodeToJsonElement(step.coordinates), buildJsonObject {
            put("kind", "step")
            put("exposure", step.state.name.lowercase())
            put(
                "color", when (step.state) {
                    Exposure.Sun -> "#FFB547"
                    Exposure.Shade -> "#527BCE"
                    Exposure.Unknown -> "#A6B6CF"
                    Exposure.Night -> "#A9A0F8"
                },
            )
        }))
    }
})

fun pointGeometry(spots: List<Spot>, inspected: Coord?, progress: Coord?) = collection(buildList {
    fun point(value: Coord, kind: String) = feature(
        "Point", wire.encodeToJsonElement(value), buildJsonObject { put("kind", kind) },
    )
    spots.forEach { add(point(it.point, "spot")) }
    inspected?.let { add(point(it, "selected")) }
    progress?.let { add(point(it, "progress")) }
})
