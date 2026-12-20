package dev.helios.walk.domain

import kotlinx.serialization.KSerializer
import kotlinx.serialization.EncodeDefault
import kotlinx.serialization.ExperimentalSerializationApi
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.builtins.serializer
import kotlinx.serialization.encoding.Decoder
import kotlinx.serialization.encoding.Encoder
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject

val wire = Json {
    ignoreUnknownKeys = true
    encodeDefaults = true
}

@Serializable(with = PairCodec::class)
data class Pair2(val x: Double, val y: Double) {
    init {
        require(x.isFinite() && y.isFinite())
    }
}

object PairCodec : KSerializer<Pair2> {
    private val list = ListSerializer(Double.serializer())
    override val descriptor = list.descriptor

    override fun serialize(encoder: Encoder, value: Pair2) {
        list.serialize(encoder, listOf(value.x, value.y))
    }

    override fun deserialize(decoder: Decoder): Pair2 {
        val pair = list.deserialize(decoder)
        require(pair.size == 2)
        return Pair2(pair[0], pair[1])
    }
}

/** Longitude, latitude. Pixel and metric pairs reuse the wire codec only. */
typealias Coord = Pair2

@Serializable
data class Envelope<T>(val meta: Meta, val data: T)

@Serializable
data class Meta(
    val schemaVersion: String,
    val scenarioVersion: Int,
    val datasetVersion: String,
    val modelVersion: String,
    val units: Map<String, String>,
    val instantUtc: String,
    val zone: String,
    val source: String,
    val calculationId: String,
    val warnings: List<String>,
    val generatedAt: String,
    val cacheHit: Boolean,
)

@Serializable
data class Problem(val error: ErrorBody)

@Serializable
data class ErrorBody(val code: String, val message: String, val requestId: String)

@Serializable
data class Areas(val areas: List<Area>)

@Serializable
data class Area(
    val areaId: String,
    val name: String,
    val city: String,
    val center: Coord,
    val bounds: List<Double>,
    val datasetVersion: String,
    val zone: String,
    val places: List<Place>,
    val demo: Walk,
    val parcel: Edit,
    val inspection: Coord,
    val attribution: String,
    val estimatedPct: Double,
    val routingAvailable: Boolean? = null,
    val coverageNote: String? = null,
) {
    init {
        require(bounds.size == 4 && bounds.all(Double::isFinite))
        require(bounds[0] < bounds[2] && bounds[1] < bounds[3])
        require(areaId == demo.areaId && datasetVersion == demo.datasetVersion && zone == demo.zone)
    }

    fun contains(point: Coord): Boolean =
        point.x in bounds[0]..bounds[2] && point.y in bounds[1]..bounds[3]

    fun placeName(point: Coord) = places.firstOrNull { it.point == point }?.name

    val canRoute get() = routingAvailable != false
}

@Serializable
data class Place(val id: String, val name: String, val point: Coord, val kind: String)

@Serializable
data class Edit(
    val id: String,
    val center: Coord,
    val widthM: Double,
    val lengthM: Double,
    val heightM: Double,
    val rotationDeg: Double,
)

@Serializable
data class Weather(
    val cloudPct: Double,
    val windMps: Double,
    val humidityPct: Double,
    val airC: Double,
    val fogPct: Double,
)

@Serializable
data class Scene(
    val areaId: String,
    val datasetVersion: String,
    val departure: String,
    val zone: String,
    val edits: List<Edit>,
    val weather: Weather,
)

@Serializable
enum class Preference(val title: String) {
    @SerialName("fastest") Fastest("Fastest"),
    @SerialName("sunniest") Sunniest("Sunniest"),
    @SerialName("shaded") Shaded("Shaded"),
    @SerialName("balanced") Balanced("Balanced"),
}

@Serializable
data class Detour(val unit: String, val value: Double)

@Serializable
data class WinterWalk(val weatherScenario: String = "clear")

@Serializable
data class Walk(
    val areaId: String,
    val datasetVersion: String,
    val departure: String,
    val zone: String,
    val edits: List<Edit>,
    val weather: Weather,
    val origin: Coord,
    val destination: Coord,
    val speedMps: Double,
    val preference: Preference,
    val detour: Detour,
    val spacingM: Double,
    // Preserve the scenario across a web handoff without changing legacy requests.
    @OptIn(ExperimentalSerializationApi::class)
    @EncodeDefault(EncodeDefault.Mode.NEVER)
    val winterWalk: WinterWalk? = null,
) {
    fun scene() = Scene(areaId, datasetVersion, departure, zone, edits, weather)
}

@Serializable
data class Sun(
    val azimuthDeg: Double,
    val elevationDeg: Double,
    val vector: List<Double>,
    val sunrise: String,
    val sunset: String,
    val solarNoon: String,
    val daylightSeconds: Double,
    val daylight: Boolean,
    val shadowBearingDeg: Double? = null,
    val lengthMultiplier: Double? = null,
)

@Serializable
data class Shadows(val solar: Sun, val polygons: JsonObject, val shadedAreaM2: Double)

@Serializable
enum class Exposure(val title: String) {
    @SerialName("sun") Sun("Sun"),
    @SerialName("shade") Shade("Shade"),
    @SerialName("unknown") Unknown("Unknown"),
    @SerialName("night") Night("Night"),
}

@Serializable
data class Segment(
    val from: Coord,
    val to: Coord,
    val state: Exposure,
    val durationSeconds: Double,
    val distanceM: Double,
    val street: String,
)

@Serializable
data class Line(val type: String, val coordinates: List<Coord>)

@Serializable
data class Route(
    val id: String,
    val preference: Preference,
    val distanceM: Double,
    val durationSeconds: Double,
    val sunSeconds: Double,
    val shadeSeconds: Double,
    val unknownSeconds: Double,
    val sunPct: Double,
    val addedSeconds: Double,
    val gainedSunSeconds: Double,
    val geometry: Line,
    val segments: List<Segment>,
    val nightSeconds: Double = 0.0,
)

@Serializable
data class Comparison(
    val routes: List<Route>,
    val recommended: Preference,
    val candidateCount: Int,
    val budgetSeconds: Double,
    val daylight: Boolean,
    val explanation: String,
) {
    fun route(preference: Preference) = routes.firstOrNull { it.preference == preference } ?: routes.first()
}

@Serializable
data class PointRequest(val scene: Scene, val point: Coord)

@Serializable
data class PointResult(
    val point: Coord,
    val state: Exposure,
    val dailySunMinutes: Double,
    val nextSunMinutes: Double,
    val nextTransition: String? = null,
    val shadePct: Double,
    val cloudAdjustedMinutes: Double,
    val comfort: Double,
    val timeline: List<Interval>,
    val nearby: Nearby? = null,
)

@Serializable
data class Interval(val time: String, val state: Exposure)

@Serializable
data class Nearby(val point: Coord, val dailySunMinutes: Double)

@Serializable
data class GridRequest(val scene: Scene, val resolution: Int = 20)

@Serializable
data class Grid(val cells: List<Cell>, val bounds: List<Double>, val resolution: Int)

@Serializable
data class Cell(
    val point: Coord,
    val state: Exposure,
    val dailySunMinutes: Double,
    val nextSunMinutes: Double,
    val shadePct: Double,
    val comfort: Double,
    val cloudAdjustedMinutes: Double,
    val nextTransition: String? = null,
)

@Serializable
data class DiscoverRequest(val scene: Scene, val sort: String)

@Serializable
data class Discovery(val places: List<Spot>)

@Serializable
data class Spot(
    val id: String,
    val name: String,
    val point: Coord,
    val kind: String,
    val nextSunMinutes: Double,
    val dailySunMinutes: Double,
    val state: Exposure,
)

@Serializable
data class Control(val pixel: Pair2, val ground: Pair2)

@Serializable
data class Calibration(
    val base: Pair2,
    val tip: Pair2,
    val top: Pair2? = null,
    val controls: List<Control>,
    val northDeg: Double? = null,
    val check: Control? = null,
)

@Serializable
data class LensInput(
    val location: Coord,
    val date: String,
    val endDate: String? = null,
    val zone: String,
    val heightM: Double,
    val uncertaintyM: Double,
    val bearingToleranceDeg: Double,
    val lengthM: Double? = null,
    val bearingDeg: Double? = null,
    val calibration: Calibration? = null,
)

@Serializable
data class Candidate(
    val start: String,
    val end: String,
    val time: String,
    val shadowBearingDeg: Double,
    val elevationDeg: Double,
    val altitudeResidualDeg: Double,
    val bearingResidualDeg: Double? = null,
)

@Serializable
data class LensResult(
    val altitudeDeg: Double,
    val lengthM: Double,
    val bearingDeg: Double? = null,
    val reprojectionErrorPx: Double? = null,
    val checkErrorM: Double? = null,
    val candidates: List<Candidate>,
    val inArea: Boolean,
    val explanation: String,
)

@Serializable
data class Selection(val input: LensInput, val candidate: Candidate)

@Serializable
data class Viewport(val center: Coord, val zoom: Double, val pitch: Double, val bearing: Double)

@Serializable
data class Scenario(
    val walk: Walk,
    val point: Coord,
    val layer: String,
    val camera: Viewport,
    val lens: Selection? = null,
    @OptIn(ExperimentalSerializationApi::class)
    @EncodeDefault(EncodeDefault.Mode.NEVER)
    val winter: WinterInputs? = null,
)

@Serializable
data class Snapshot(
    val id: String,
    val scenario: Scenario,
    val comparison: Comparison,
    val modelVersion: String,
    val datasetVersion: String,
    val scenarioVersion: Int,
    val createdAt: String,
    val winterverse: WinterReport? = null,
)

@Serializable
data class NewSnapshot(val snapshot: Snapshot, val ownerKey: String)

@Serializable
data class NewShare(val shareId: String, val token: String, val url: String, val expiresAt: String)

@Serializable
data class ShareOptions(val ttlMinutes: Int = 60, val includeLocation: Boolean)

@Serializable
data class Token(val token: String)
