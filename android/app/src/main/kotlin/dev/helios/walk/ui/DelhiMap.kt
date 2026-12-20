package dev.helios.walk.ui

import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Typeface
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.*
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.helios.walk.domain.*

@Composable
internal fun DelhiMap(city: Delhi, popular: List<Place>, selection: DelhiSelection, pick: (CityPin) -> Unit) {
    var view by remember(city.version) { mutableStateOf(DelhiView()) }
    val pen = remember { Paint(Paint.ANTI_ALIAS_FLAG).apply { typeface = Typeface.DEFAULT_BOLD } }
    val active = if (selection.target == Target.Finish) selection.destination else selection.origin
    val description = when (selection.target) {
        Target.Inspect -> "Choose a neighbourhood"
        Target.Start -> "Choose the start"
        Target.Finish -> "Choose the destination"
    }
    val latestPick by rememberUpdatedState(pick)
    LaunchedEffect(active, selection.preview) {
        if (selection.preview != null) view = DelhiView()
        else if (view.zoom > 1 && active != null) view = view.copy(focus = active.point)
    }
    fun zoom(factor: Double) {
        val scale = (view.zoom * factor).coerceIn(1.0, 32.0)
        view = if (scale == 1.0) DelhiView() else DelhiView(view.focus ?: active?.point, scale)
    }

    Box(Modifier.fillMaxWidth().height(268.dp).clip(RoundedCornerShape(18.dp)).background(Panel)) {
        Canvas(
            Modifier.fillMaxSize().padding(end = 46.dp).clipToBounds()
                .semantics {
                    contentDescription = "Delhi NCT map. $description by tapping, or type a place or coordinates above."
                }
                .pointerInput(city.version) {
                    detectTapGestures(
                        onDoubleTap = {
                            val frame = DelhiFrame(city.bounds, size.width.toDouble(), size.height.toDouble(), view)
                            view = frame.transform(it.x.toDouble(), it.y.toDouble(), 0.0, 0.0, 2.0)
                        },
                        onTap = {
                            val frame = DelhiFrame(city.bounds, size.width.toDouble(), size.height.toDouble(), view)
                            val point = frame.unproject(it.x.toDouble(), it.y.toDouble())
                            latestPick(CityPin(point, "Dropped pin"))
                        },
                    )
                }
                .pointerInput(city.version) {
                    detectTransformGestures { anchor, pan, factor, _ ->
                        val frame = DelhiFrame(city.bounds, size.width.toDouble(), size.height.toDouble(), view)
                        view = frame.transform(
                            anchor.x.toDouble(), anchor.y.toDouble(), pan.x.toDouble(), pan.y.toDouble(), factor.toDouble(),
                        )
                    }
                },
        ) {
            val frame = DelhiFrame(city.bounds, size.width.toDouble(), size.height.toDouble(), view)
            drawDelhi(city, popular, selection, frame, view.zoom, pen)
        }
        Column(
            Modifier.align(Alignment.CenterEnd).padding(end = 4.dp).clip(RoundedCornerShape(20.dp)).background(Ink),
        ) {
            Tool(Glyph.Plus, "Zoom Delhi in") { zoom(2.0) }
            Tool(Glyph.Minus, "Zoom Delhi out") { zoom(.5) }
            Tool(Glyph.Crosshair, "Show all Delhi") { view = DelhiView() }
        }
        Tiny("N ↑", White, Modifier.align(Alignment.TopEnd).padding(14.dp))
        Tiny("© OpenStreetMap contributors", Modifier.align(Alignment.BottomStart).background(Panel).padding(5.dp))
    }
}

private fun DrawScope.drawDelhi(
    city: Delhi, popular: List<Place>, selection: DelhiSelection, frame: DelhiFrame, zoom: Double, pen: Paint,
) {
    fun screen(point: Coord) = frame.project(point).let { Offset(it.x.toFloat(), it.y.toFloat()) }
    fun trace(points: List<Coord>): Path = Path().apply {
        points.forEachIndexed { index, coord ->
            val p = screen(coord)
            if (index == 0) moveTo(p.x, p.y) else lineTo(p.x, p.y)
        }
    }

    val spacing = 32.dp.toPx()
    var x = center.x % spacing
    while (x < size.width) {
        drawLine(Edge.copy(alpha = .42f), Offset(x, 0f), Offset(x, size.height))
        x += spacing
    }
    var y = center.y % spacing
    while (y < size.height) {
        drawLine(Edge.copy(alpha = .42f), Offset(0f, y), Offset(size.width, y))
        y += spacing
    }
    city.boundary.forEach { ring ->
        val path = trace(ring).apply { close() }
        drawPath(path, Elevated)
        drawPath(path, Blue, style = Stroke(1.4.dp.toPx(), join = StrokeJoin.Round))
    }
    val stride = (city.places.size / (1700 * zoom)).toInt().coerceAtLeast(1)
    for (i in city.places.indices step stride) {
        val p = screen(city.places[i].point)
        if (p.x in 0f..size.width && p.y in 0f..size.height) {
            drawCircle(Cyan.copy(alpha = .34f), if (zoom > 2) 1.4.dp.toPx() else .9.dp.toPx(), p)
        }
    }
    val route = selection.preview?.takeIf { selection.acrossCity }
    if (route != null) {
        val geometry = trace(route.line)
        drawPath(geometry, Ink, style = Stroke(6.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
        drawPath(geometry, Gold, style = Stroke(3.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
    }
    val labels = mutableListOf<RectF>()
    val canvas = drawContext.canvas.nativeCanvas
    pen.textAlign = Paint.Align.CENTER
    pen.textSize = 12.sp.toPx().coerceAtMost(17.dp.toPx())
    fun pin(pin: CityPin, letter: String, color: Color) {
        val p = screen(pin.point)
        val r = 10.dp.toPx()
        labels += RectF(p.x - r, p.y - r, p.x + r, p.y + r)
        drawCircle(Ink, r + 2.dp.toPx(), p)
        drawCircle(color, r, p)
        if (letter.isEmpty()) {
            drawCircle(Ink, 4.dp.toPx(), p)
            drawCircle(color.copy(alpha = .22f), 19.dp.toPx(), p)
        } else {
            pen.style = Paint.Style.FILL
            pen.color = Ink.toArgb()
            canvas.drawText(letter, p.x, p.y - (pen.ascent() + pen.descent()) / 2, pen)
        }
    }
    if (selection.acrossCity) {
        pin(selection.origin, "A", White)
        selection.destination?.let { pin(it, "B", Gold) }
    } else pin(selection.origin, "", Gold)

    pen.textSize = 11.sp.toPx().coerceAtMost(16.dp.toPx())
    val names = if (zoom <= 1.5) popular.asSequence() else popular.asSequence() + city.places.asSequence()
    val margin = 4.dp.toPx()
    for (place in names) {
        if (labels.size >= 10) break
        if (place.name.length !in 2..26) continue
        val p = screen(place.point)
        if (p.x !in 0f..size.width || p.y !in 0f..size.height) continue
        val half = pen.measureText(place.name) / 2 + margin
        val box = RectF(p.x - half, p.y - pen.textSize - margin * 2, p.x + half, p.y + margin)
        if (box.left < 0 || box.top < 0 || box.right > size.width || box.bottom > size.height - 20.dp.toPx()) continue
        if (labels.any { RectF.intersects(it, box) }) continue
        labels += box
        drawCircle(Cyan, 2.dp.toPx(), p)
        pen.style = Paint.Style.STROKE
        pen.strokeWidth = 3.dp.toPx()
        pen.strokeJoin = Paint.Join.ROUND
        pen.color = Ink.toArgb()
        canvas.drawText(place.name, p.x, p.y - margin, pen)
        pen.style = Paint.Style.FILL
        pen.color = White.toArgb()
        canvas.drawText(place.name, p.x, p.y - margin, pen)
    }
}
