package dev.helios.walk.ui

import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Typeface
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.*
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import dev.helios.walk.domain.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.maplibre.android.camera.CameraPosition
import org.maplibre.android.camera.CameraUpdateFactory
import org.maplibre.android.geometry.LatLng
import org.maplibre.android.geometry.LatLngBounds
import org.maplibre.android.maps.MapLibreMap
import org.maplibre.android.maps.MapLibreMapOptions
import org.maplibre.android.maps.MapView
import org.maplibre.android.maps.Style
import org.maplibre.android.style.sources.GeoJsonSource

private fun Coord.latLng() = LatLng(y, x)
private fun LatLng.point() = Coord(longitude, latitude)
private fun List<Double>.region() = LatLngBounds.from(this[3], this[2], this[1], this[0])

private fun MapLibreMap.frame(state: StudioState, padding: Int, forceRoute: Boolean = false) {
    val scenario = state.scenario ?: return
    val view = scenario.camera
    val routes = state.comparison?.routes.orEmpty()
    val vertices = routes.flatMap { it.geometry.coordinates }.map { it.latLng() }
    if ((state.zoomRoute || forceRoute) && vertices.size > 1 && state.tab != Tab.Thermal) {
        val bounds = LatLngBounds.Builder().includes(vertices).build()
        // Leave the time badge and the top of the pin clear, even with larger text.
        val top = padding + padding * 2 / 3
        moveCamera(CameraUpdateFactory.newLatLngBounds(bounds, padding, top, padding, padding))
    } else if (state.tab == Tab.Thermal && (!state.shared || forceRoute)) {
        state.area?.let { moveCamera(CameraUpdateFactory.newLatLngBounds(it.bounds.region(), padding / 2)) }
    } else {
        moveCamera(
            CameraUpdateFactory.newCameraPosition(
                CameraPosition.Builder().target(view.center.latLng()).zoom(view.zoom)
                    .bearing(view.bearing).tilt(0.0).build(),
            ),
        )
    }
}

@Composable
fun CityMap(state: StudioState, studio: Studio, modifier: Modifier) {
    val area = state.area ?: return
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val mapView = remember(context) {
        MapView(
            context,
            MapLibreMapOptions.createFromAttributes(context)
                .logoEnabled(false).attributionEnabled(false).textureMode(true).compassEnabled(false),
        ).apply {
            onCreate(null)
            contentDescription = "Interactive walking map of ${area.name}. Use the controls below for a text alternative."
        }
    }
    val latest by rememberUpdatedState(state)
    var map by remember(mapView) { mutableStateOf<MapLibreMap?>(null) }
    var style by remember(mapView) { mutableStateOf<Style?>(null) }
    var failed by remember(mapView) { mutableStateOf(false) }
    val cameraTick = remember(mapView) { mutableIntStateOf(0) }
    val padding = with(androidx.compose.ui.platform.LocalDensity.current) { 49.dp.roundToPx() }
    val styleSource = remember { context.assets.open("neighbourhood.json").bufferedReader().use { it.readText() } }

    DisposableEffect(mapView, lifecycle) {
        var active = true
        var running = false
        var resumed = false
        fun pause() {
            if (resumed) mapView.onPause()
            resumed = false
        }
        fun stop() {
            pause()
            if (running) mapView.onStop()
            running = false
        }
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_START -> {
                    mapView.onStart()
                    running = true
                }
                Lifecycle.Event.ON_RESUME -> {
                    mapView.onResume()
                    resumed = true
                }
                Lifecycle.Event.ON_PAUSE -> pause()
                Lifecycle.Event.ON_STOP -> stop()
                else -> Unit
            }
        }
        lifecycle.addObserver(observer)
        mapView.addOnDidFailLoadingMapListener { if (active) failed = true }
        mapView.getMapAsync { engine ->
            if (active) {
                map = engine
                engine.setMinZoomPreference(13.7)
                engine.setMaxZoomPreference(20.8)
                engine.uiSettings.isTiltGesturesEnabled = false
                engine.setLatLngBoundsForCameraTarget(area.bounds.region())
                engine.addOnMapClickListener { location ->
                    if (active) studio.tap(location.point())
                    true
                }
                engine.addOnCameraMoveListener { if (active) cameraTick.intValue++ }
                engine.addOnCameraIdleListener {
                    if (active) {
                        cameraTick.intValue++
                        val camera = engine.cameraPosition
                        camera.target?.let {
                            val center = it.point()
                            if (area.contains(center)) {
                                studio.rememberCamera(Viewport(center, camera.zoom, 0.0, camera.bearing))
                            }
                        }
                    }
                }
                engine.setStyle(Style.Builder().fromJson(styleSource)) {
                    if (active) {
                        style = it
                        failed = false
                    }
                }
            }
        }
        onDispose {
            active = false
            lifecycle.removeObserver(observer)
            stop()
            mapView.onDestroy()
        }
    }

    val thermal = state.tab == Tab.Thermal
    val route = state.route?.takeUnless { thermal }
    val spots = if (thermal) state.discovery?.value?.data?.places.orEmpty() else emptyList()
    val areaMap = map
    LaunchedEffect(style, state.cameraRevision, thermal) {
        if (style != null && areaMap != null) {
            withFrameNanos { }
            areaMap.frame(latest, padding)
        }
    }

    val ready = style
    if (ready != null) {
        Source(ready, "paths", state.geography?.network) { state.geography?.network ?: EMPTY_GEOMETRY }
        Source(ready, "blocks", state.geography?.buildings) { state.geography?.buildings ?: EMPTY_GEOMETRY }
        val shadow = state.shadows?.value?.data?.polygons?.takeIf { state.showShadow }
        Source(ready, "shadow", shadow) { shadow?.toString() ?: EMPTY_GEOMETRY }
        val grid = state.grid?.value?.data?.takeIf { thermal && state.overlay }
        Source(ready, "heat", grid, state.heat.takeIf { grid != null }) { grid?.geoJson(state.heat) ?: EMPTY_GEOMETRY }
        val fastest = state.comparison?.routes?.firstOrNull()?.takeIf { route != null && it.id != route.id }
        Source(ready, "route", route, fastest) { routeGeometry(route, fastest) }
        Source(ready, "edits", state.walk?.edits) { editGeometry(state.walk?.edits.orEmpty()) }
        val inspected = state.point?.value?.data?.point ?: state.scenario?.point?.takeUnless { area.canRoute }
        val progress = state.progress.takeIf { state.tab == Tab.Route && it > 0 }
        val tracking = route.takeIf { progress != null }
        Source(ready, "points", spots, inspected, tracking, progress) {
            pointGeometry(spots, inspected, tracking?.steps()?.getOrNull(progress ?: 0)?.from)
        }
    }
    Box(modifier.background(Raised)) {
        AndroidView(factory = { mapView }, modifier = Modifier.fillMaxSize())
        if (failed) {
            GeometryStrip(state, Modifier.fillMaxSize().background(Panel))
        } else if (areaMap != null && ready != null) {
            val walk = state.walk
            if (walk != null) {
                MapNames(
                    areaMap, area, walk.origin, walk.destination,
                    route, thermal, spots, cameraTick, Modifier.fillMaxSize(),
                )
            }
            Column(
                Modifier.align(Alignment.CenterEnd).padding(end = 8.dp).clip(RoundedCornerShape(20.dp))
                    .background(Ink.copy(alpha = .91f)),
            ) {
                Tool(Glyph.Plus, "Zoom in") { areaMap.animateCamera(CameraUpdateFactory.zoomIn()) }
                Tool(Glyph.Minus, "Zoom out") { areaMap.animateCamera(CameraUpdateFactory.zoomOut()) }
                Tool(Glyph.Crosshair, "Frame route and reset north") {
                    areaMap.resetNorth()
                    areaMap.frame(latest, padding, true)
                }
            }
        } else {
            CircularProgressIndicator(Modifier.align(Alignment.Center))
        }
        Box(
            Modifier.align(Alignment.TopStart).padding(10.dp).clip(RoundedCornerShape(12.dp))
                .background(Ink.copy(alpha = .9f)).padding(horizontal = 11.dp, vertical = 7.dp),
        ) {
            Row(horizontalArrangement = Arrangement.spacedBy(7.dp), verticalAlignment = Alignment.CenterVertically) {
                if (Work.Shadow in state.busy || Work.Compare in state.busy || (thermal && Work.Grid in state.busy)) {
                    CircularProgressIndicator(Modifier.size(15.dp), strokeWidth = 2.dp)
                } else Mark(Glyph.Sun, Modifier.size(16.dp), Gold)
                val label = when (state.target) {
                    Target.Start -> "Tap the start"
                    Target.Finish -> "Tap the destination"
                    Target.Inspect -> if (thermal && state.overlay) state.heat.label
                    else if (state.walk?.edits?.isNotEmpty() == true) "Edited skyline"
                    else state.walk?.let { "${dayOf(it.departure)}  ${timeOf(it.departure)} IST" }.orEmpty()
                }
                Text(label, style = MaterialTheme.typography.labelSmall)
            }
        }
        Box(Modifier.align(Alignment.BottomStart).background(Ink.copy(alpha = .86f)).padding(horizontal = 6.dp, vertical = 3.dp)) {
            Tiny("© OpenStreetMap contributors", White)
        }
    }
}

@Composable
private fun Source(style: Style, name: String, vararg keys: Any?, build: () -> String) {
    LaunchedEffect(style, *keys) {
        val data = withContext(Dispatchers.Default) { build() }
        style.getSourceAs<GeoJsonSource>(name)?.setGeoJson(data)
    }
}

@Composable
private fun MapNames(
    map: MapLibreMap, area: Area, start: Coord, finish: Coord, route: Route?,
    thermal: Boolean, spots: List<Spot>, tick: IntState, modifier: Modifier,
) {
    val assets = LocalContext.current.assets
    val places = remember(area) {
        // Park entrances lie on the walking path. Use an interior label anchor for display only.
        val parks = runCatching {
            val version = assets.open("layers/network.version").bufferedReader().use { it.readText() }
            if (version == area.datasetVersion) {
                val labels = assets.open("layers/park-labels.json").bufferedReader().use { it.readText() }
                wire.decodeFromString<List<Place>>(labels).filter { area.contains(it.point) }
            } else emptyList()
        }.getOrDefault(emptyList())
        val priority = listOf("park", "street", "subway_entrance", "museum", "cinema")
        val streetNames = if (area.areaId == DEMO_AREA_ID) emptyList() else area.places.mapNotNull { place ->
            val name = place.name.substringBeforeLast(" · ")
            if (name == place.name || name.equals(place.kind.replace('_', ' '), ignoreCase = true)) null
            else place.copy(name = name, kind = "street")
        }
        (parks + area.places + streetNames).filter { it.kind in priority }.distinctBy { it.name }.sortedBy { priority.indexOf(it.kind) }.map { place ->
            val gate = "Rajiv Chowk Metro Gate No "
            if (place.name.startsWith(gate)) place.copy(name = "Gate ${place.name.removePrefix(gate)}")
            else if (place.name == "Rajiv Chowk Central Park") place.copy(name = "Central Park")
            else place
        }
    }
    val pen = remember { Paint(Paint.ANTI_ALIAS_FLAG) }
    val samples = remember(route) {
        route?.geometry?.coordinates.orEmpty().filterIndexed { index, _ -> index % 3 == 0 }
    }
    // Project the label and collision points together. MapLibre uses latitude first.
    val coordinates = remember(samples, spots, places) {
        val points = samples + spots.map { it.point } + places.map { it.point }
        DoubleArray(points.size * 2) { i -> if (i % 2 == 0) points[i / 2].y else points[i / 2].x }
    }
    val pixels = remember(coordinates) { DoubleArray(coordinates.size) }
    Canvas(modifier) {
        // Read in the draw phase so panning only invalidates this overlay.
        tick.intValue
        val canvas = drawContext.canvas.nativeCanvas
        val occupied = mutableListOf<RectF>()
        val margin = 6.dp.toPx()
        val projection = map.projection
        val zoom = map.cameraPosition.zoom
        if (coordinates.isNotEmpty()) projection.toScreenLocations(coordinates, pixels)
        val labelStart = samples.size + spots.size
        fun obstructed(box: RectF): Boolean = (0 until labelStart).any { index ->
            box.contains(pixels[index * 2].toFloat(), pixels[index * 2 + 1].toFloat())
        }
        fun pin(position: Coord, letter: String, color: Color) {
            val p = projection.toScreenLocation(position.latLng())
            val radius = 13.dp.toPx()
            val y = p.y - radius - 3.dp.toPx()
            val origin = Offset(p.x, y)
            drawCircle(Ink, radius + 3.dp.toPx(), origin)
            drawCircle(color, radius, origin)
            pen.typeface = Typeface.DEFAULT_BOLD
            pen.textAlign = Paint.Align.CENTER
            pen.style = Paint.Style.FILL
            pen.textSize = 13.sp.toPx().coerceAtMost(18.dp.toPx())
            pen.color = Ink.toArgb()
            canvas.drawText(letter, p.x, y - (pen.ascent() + pen.descent()) / 2f, pen)
            occupied += RectF(p.x - radius, y - radius, p.x + radius, p.y)
        }
        if (!thermal && area.canRoute) {
            pin(start, "A", White)
            pin(finish, "B", Gold)
        }
        pen.textAlign = Paint.Align.CENTER
        pen.typeface = Typeface.DEFAULT_BOLD
        pen.textSize = 11.sp.toPx().coerceAtMost(16.dp.toPx())
        for ((index, place) in places.withIndex()) {
            if (occupied.size >= 8) break
            if (place.name.length !in 3..28) continue
            if (place.name.startsWith("Gate ") && zoom < 16.4) continue
            val position = (labelStart + index) * 2
            val p = Offset(pixels[position].toFloat(), pixels[position + 1].toFloat())
            val half = pen.measureText(place.name) / 2 + 7.dp.toPx()
            val displace = if (place.kind == "park" || place.point == start || place.point == finish) {
                val gap = half + (if (thermal) 42.dp else 23.dp).toPx()
                listOf(0f, gap, -gap)
            } else listOf(0f)
            val rect = displace.map { offset ->
                RectF(p.x - half + offset, p.y - pen.textSize - 8.dp.toPx(), p.x + half + offset, p.y + 10.dp.toPx())
            }.firstOrNull { box ->
                box.left >= margin && box.right < size.width - 50.dp.toPx() &&
                    box.top >= 44.dp.toPx() && box.bottom < size.height - 24.dp.toPx() &&
                    occupied.none { RectF.intersects(box, it) } && !obstructed(box)
            } ?: continue
            occupied += rect
            pen.style = Paint.Style.STROKE
            pen.strokeJoin = Paint.Join.ROUND
            pen.strokeWidth = 3.dp.toPx()
            pen.color = Ink.copy(alpha = .77f).toArgb()
            canvas.drawText(place.name, rect.centerX(), p.y, pen)
            pen.style = Paint.Style.FILL
            pen.color = (if (place.kind == "park") Color(0xFFA6F7CE) else White).toArgb()
            canvas.drawText(place.name, rect.centerX(), p.y, pen)
        }
    }
}

@Composable
fun GeometryStrip(state: StudioState, modifier: Modifier) {
    val steps = remember(state.route) { state.route?.steps().orEmpty() }
    val points = steps.flatMap { it.coordinates }
    if (points.size < 2) {
        Box(modifier, contentAlignment = Alignment.Center) { Note("No route to draw. Choose two walking points.") }
        return
    }
    val west = points.minOf { it.x }
    val south = points.minOf { it.y }
    val dx = maxOf(1e-7, points.maxOf { it.x } - west)
    val dy = maxOf(1e-7, points.maxOf { it.y } - south)
    Canvas(modifier.semantics { contentDescription = "Offline route. The steps below give street and sunlight details." }.padding(28.dp)) {
        val k = minOf(size.width / dx, size.height / dy)
        fun pos(c: Coord) = Offset(
            ((c.x - west - dx / 2) * k).toFloat() + size.width / 2,
            ((south - c.y + dy / 2) * k).toFloat() + size.height / 2,
        )
        steps.forEach { step ->
            val path = Path()
            step.coordinates.forEachIndexed { index, point ->
                val translated = pos(point)
                if (index == 0) path.moveTo(translated.x, translated.y) else path.lineTo(translated.x, translated.y)
            }
            drawPath(path, step.state.color(), style = Stroke(5.dp.toPx(), cap = StrokeCap.Round))
        }
        drawCircle(White, 8.dp.toPx(), pos(points.first()))
        drawCircle(Gold, 8.dp.toPx(), pos(points.last()))
    }
}
