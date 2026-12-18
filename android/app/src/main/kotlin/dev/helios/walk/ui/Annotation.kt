package dev.helios.walk.ui

import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.Typeface
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.drawIntoCanvas
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import dev.helios.walk.domain.*

private fun Pair2.offset() = Offset(x.toFloat(), y.toFloat())

private fun ImageFrame.matrix(photo: LocalPhoto): Matrix {
    val a = toScreen(Pair2(0.0, 0.0))
    val b = toScreen(Pair2(width.toDouble(), 0.0))
    val c = toScreen(Pair2(0.0, height.toDouble()))
    return Matrix().apply {
        setPolyToPoly(
            floatArrayOf(0f, 0f, photo.bitmap.width.toFloat(), 0f, 0f, photo.bitmap.height.toFloat()), 0,
            floatArrayOf(a.x.toFloat(), a.y.toFloat(), b.x.toFloat(), b.y.toFloat(), c.x.toFloat(), c.y.toFloat()), 0, 3,
        )
    }
}

@Composable
fun Annotation(
    photo: LocalPhoto,
    form: Measurements,
    rendered: Boolean,
    update: (Measurements) -> Unit,
    remove: () -> Unit,
) {
    var selected by rememberSaveable { mutableStateOf(Anchor.Base) }
    var extra by rememberSaveable { mutableStateOf(false) }
    var turns by rememberSaveable { mutableIntStateOf(photo.turns) }
    var zoom by remember { mutableDoubleStateOf(1.0) }
    var pan by remember { mutableStateOf(Pair2(0.0, 0.0)) }
    var size by remember { mutableStateOf(IntSize(1, 1)) }
    val mark = form.marks[selected] ?: Marking()
    val frame = ImageFrame(
        photo.width, photo.height, size.width.coerceAtLeast(1).toDouble(), size.height.coerceAtLeast(1).toDouble(),
        turns, photo.mirrored, zoom, pan,
    )
    val latestFrame by rememberUpdatedState(frame)
    val imagePaint = remember { Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG) }
    val text = remember { Paint(Paint.ANTI_ALIAS_FLAG).apply {
        typeface = Typeface.DEFAULT_BOLD
        textAlign = Paint.Align.CENTER
        color = Ink.toArgb()
    } }
    fun center() { zoom = 1.0; pan = Pair2(0.0, 0.0) }
    fun adjust(factor: Double, offset: Offset = Offset.Zero, center: Offset? = null) {
        val previous = zoom
        zoom = (zoom * factor).coerceIn(1.0, 8.0)
        val ratio = zoom / previous
        val cx = (center?.x ?: size.width / 2f) - size.width / 2f
        val cy = (center?.y ?: size.height / 2f) - size.height / 2f
        val limitX = size.width * (zoom - 1) / 2
        val limitY = size.height * (zoom - 1) / 2
        pan = Pair2(
            ((pan.x - cx) * ratio + cx + offset.x).coerceIn(-limitX, limitX),
            ((pan.y - cy) * ratio + cy + offset.y).coerceIn(-limitY, limitY),
        )
    }
    fun edit(value: Marking) = update(form.mark(selected, value))
    if (rendered) {
        Note("Rendered example · 1.2 m rod on a level 5.3 × 3.8 m mat. All marks are editable.", Dawn)
    }
    Canvas(
        Modifier.fillMaxWidth().aspectRatio(1.38f).clip(RoundedCornerShape(14.dp)).background(Ink)
            .onSizeChanged { size = it }
            .semantics { contentDescription = "Photo preview. Select a point below, then tap or edit image coordinates." }
            .pointerInput(photo, form, selected) {
                detectTapGestures { tap ->
                    latestFrame.toOriginal(Pair2(tap.x.toDouble(), tap.y.toDouble()))?.let { edit(mark.pixel(it)) }
                }
            }
            .pointerInput(photo) {
                detectTransformGestures { centroid, offset, factor, _ -> adjust(factor.toDouble(), offset, centroid) }
            },
    ) {
        drawIntoCanvas { it.nativeCanvas.drawBitmap(photo.bitmap, frame.matrix(photo), imagePaint) }
        val points = form.marks.mapValues { (_, m) ->
            m.point()?.takeIf { it.x in 0.0..photo.width.toDouble() && it.y in 0.0..photo.height.toDouble() }
                ?.let { frame.toScreen(it).offset() }
        }
        listOf(Anchor.Top to Anchor.Base, Anchor.Base to Anchor.Tip).forEach { (a, b) ->
            val start = points[a]
            val end = points[b]
            if (start != null && end != null) {
                drawLine(Ink, start, end, 3.5.dp.toPx())
                drawLine(if (b == Anchor.Tip) Cyan else Gold, start, end, 1.5.dp.toPx())
            }
        }
        points.forEach { (key, position) ->
            if (position == null) return@forEach
            val color = when (key) {
                Anchor.Base, Anchor.Top -> Gold
                Anchor.Tip -> Cyan
                Anchor.Check -> Mint
                else -> White
            }
            if (selected == key) drawCircle(Gold, 14.dp.toPx(), position, style = Stroke(2.dp.toPx()))
            drawCircle(Ink, 10.dp.toPx(), position)
            drawCircle(color, 8.5.dp.toPx(), position)
            text.textSize = 11.dp.toPx()
            drawIntoCanvas {
                it.nativeCanvas.drawText(key.key, position.x, position.y - (text.ascent() + text.descent()) / 2, text)
            }
        }
    }
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
        Tool(Glyph.Minus, "Zoom photo out") { adjust(.67) }
        Tiny("${zoom.fixed()}×")
        Tool(Glyph.Plus, "Zoom photo in") { adjust(1.5) }
        Tool(Glyph.Rotate, "Rotate photo clockwise") { turns = (turns + 1) % 4; center() }
        Tool(Glyph.Crosshair, "Reset photo view") { turns = photo.turns; center() }
        TextButton(remove) { Text("Delete", color = Warning) }
    }
    Note("Tap the photo to mark ${selected.title.lowercase()}. Pinch to zoom and drag to pan.")
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Anchor.entries.forEach { key ->
            val status = if (form.marks[key]?.point() != null) "✓ " else ""
            Choice(status + key.title, key == selected) { selected = key }
        }
    }
    if (selected.ground) {
        Tiny(if (selected == Anchor.Check) "Optional fifth point. Its independently measured position checks accuracy."
            else "Use well-spaced points on level ground. For a rectangle, mark corners clockwise from upper left. Supply each X and Y in the same metre grid.")
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Field("Ground X (m)", mark.x, Modifier.weight(1f)) { edit(mark.copy(x = it)) }
            Field("Ground Y (m)", mark.y, Modifier.weight(1f)) { edit(mark.copy(y = it)) }
        }
    } else if (selected == Anchor.Top) {
        Tiny("Optional top marker shows vertical alignment. Object height must be measured separately.")
    }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        TextButton({ extra = !extra }) { Text(if (extra) "Hide coordinates" else "Edit pixels") }
        TextButton({ edit(Marking()) }, enabled = !mark.empty()) { Text("Clear point") }
        TextButton({ update(form.copy(marks = emptyMap())) }) { Text("Reset marks") }
    }
    if (extra) {
        Tiny("Original raster · ${photo.width} × ${photo.height} px. Origin at top left.")
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Field("Pixel X", mark.u, Modifier.weight(1f)) { edit(mark.copy(u = it)) }
            Field("Pixel Y", mark.v, Modifier.weight(1f)) { edit(mark.copy(v = it)) }
        }
    }
    Note("Four fitted points alone cannot establish accuracy. Include a separate check point when possible.")
}
