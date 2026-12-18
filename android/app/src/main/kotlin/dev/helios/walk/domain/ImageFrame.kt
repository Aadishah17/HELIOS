package dev.helios.walk.domain

/** Annotation coordinates always refer to the original decoded raster, before EXIF and user turns. */
data class ImageFrame(
    val width: Int,
    val height: Int,
    val viewWidth: Double,
    val viewHeight: Double,
    val turns: Int = 0,
    val mirror: Boolean = false,
    val zoom: Double = 1.0,
    val pan: Pair2 = Pair2(0.0, 0.0),
) {
    init {
        require(width > 0 && height > 0 && viewWidth > 0 && viewHeight > 0)
        require(turns in 0..3 && zoom in 1.0..8.0)
    }

    private val swapped = turns % 2 != 0
    private val scale = minOf(
        viewWidth / if (swapped) height else width,
        viewHeight / if (swapped) width else height,
    ) * zoom
    private val mirrorSign = if (mirror) -1.0 else 1.0
    private val cx = viewWidth / 2 + pan.x
    private val cy = viewHeight / 2 + pan.y

    fun toScreen(original: Pair2): Pair2 {
        val x = (original.x - width / 2.0) * mirrorSign * scale
        val y = (original.y - height / 2.0) * scale
        return when (turns) {
            1 -> Pair2(cx - y, cy + x)
            2 -> Pair2(cx - x, cy - y)
            3 -> Pair2(cx + y, cy - x)
            else -> Pair2(cx + x, cy + y)
        }
    }

    fun toOriginal(screen: Pair2): Pair2? {
        val dx = (screen.x - cx) / scale
        val dy = (screen.y - cy) / scale
        val (a, b) = when (turns) {
            1 -> dy to -dx
            2 -> -dx to -dy
            3 -> -dy to dx
            else -> dx to dy
        }
        val x = width / 2.0 + a * mirrorSign
        val y = height / 2.0 + b
        return if (x in 0.0..width.toDouble() && y in 0.0..height.toDouble()) Pair2(x, y) else null
    }
}
