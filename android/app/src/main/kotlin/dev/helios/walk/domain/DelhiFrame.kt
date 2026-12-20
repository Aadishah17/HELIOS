package dev.helios.walk.domain

import kotlin.math.cos

/** A north-up local display projection. Analysis and routing stay on the service. */
data class DelhiView(val focus: Coord? = null, val zoom: Double = 1.0)

class DelhiFrame(
    private val bounds: List<Double>,
    private val width: Double,
    private val height: Double,
    private val view: DelhiView,
) {
    private val centre = Coord((bounds[0] + bounds[2]) / 2, (bounds[1] + bounds[3]) / 2)
    private val focus = view.focus ?: centre
    private val aspect = cos(Math.toRadians(centre.y))
    private val scale = .88 * view.zoom * minOf(
        width / ((bounds[2] - bounds[0]) * aspect),
        height / (bounds[3] - bounds[1]),
    )

    fun project(point: Coord) = Pair2(
        width / 2 + (point.x - focus.x) * scale * aspect,
        height / 2 - (point.y - focus.y) * scale,
    )

    fun unproject(x: Double, y: Double) = Coord(
        focus.x + (x - width / 2) / (scale * aspect),
        focus.y - (y - height / 2) / scale,
    )

    /** Keep the point under the fingers stationary during a pinch. */
    fun transform(x: Double, y: Double, dx: Double, dy: Double, factor: Double): DelhiView {
        val zoom = (view.zoom * factor).coerceIn(1.0, 32.0)
        if (zoom == 1.0) return DelhiView()
        val anchor = unproject(x, y)
        val newScale = scale * zoom / view.zoom
        val lon = anchor.x - (x + dx - width / 2) / (newScale * aspect)
        val lat = anchor.y + (y + dy - height / 2) / newScale
        return DelhiView(Coord(lon.coerceIn(bounds[0], bounds[2]), lat.coerceIn(bounds[1], bounds[3])), zoom)
    }
}
