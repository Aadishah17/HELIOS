package dev.helios.walk.ui

import android.app.DatePickerDialog
import android.app.TimePickerDialog
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.relocation.BringIntoViewRequester
import androidx.compose.foundation.relocation.bringIntoViewRequester
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.helios.walk.data.Origin
import dev.helios.walk.domain.*
import java.time.LocalDate
import java.time.OffsetDateTime
import java.time.ZoneId
import kotlin.math.abs
import kotlin.math.roundToInt

@Composable
fun Explore(state: StudioState, studio: Studio, share: () -> Unit) {
    val area = state.area ?: return
    val scenario = state.scenario ?: return
    val walk = scenario.walk
    val sun = state.shadows?.value?.data?.solar
    if (state.winterPanel) {
        WinterPanel(state, studio)
        return
    }
    Section {
        if (scenario.lens != null) {
            val selection = scenario.lens
            Heading("Shadow reconstruction")
            Note("${timeOf(selection.candidate.time)} IST from Lens. Shadow ${selection.candidate.shadowBearingDeg.fixed()}° from true north.")
            if (!area.contains(selection.input.location)) {
                Note("Reference scene outside the map. The neighbourhood shows the same time in Delhi.", Dawn)
            }
            ShadowDial(selection)
            Primary("Share result back", Glyph.Share, enabled = state.readyToShare, onClick = share)
            HorizontalDivider(color = Edge)
        }
        if (area.canRoute) {
            ComparisonSummary(state)
            Primary(
                if (state.available && !state.shared) "Compare walks" else "View walking steps",
                Glyph.Route, enabled = state.comparison != null || state.available,
            ) {
                if (state.available && !state.shared && Work.Compare !in state.busy && state.comparison == null) studio.calculate()
                studio.requestTab(Tab.Route)
            }
            WinterLink(state, studio)
        } else {
            CoverageMessage(area)
            Primary("Explore thermal map", Glyph.Thermal) { studio.requestTab(Tab.Thermal) }
        }
        NeighbourhoodLink(area, studio)
        if (area.canRoute) area.coverageNote?.takeIf { it.isNotBlank() }?.let { Tiny(it, Dawn) }
    }
    HorizontalDivider(color = Edge)
    Section {
        TimeControls(state, studio)
        if (sun != null) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Tiny("Sunrise ${timeOf(sun.sunrise)}")
                Tiny("Noon ${timeOf(sun.solarNoon)}")
                Tiny("Sunset ${timeOf(sun.sunset)}")
            }
            LineItem("Sun altitude", "${sun.elevationDeg.fixed()}°")
            LineItem("Azimuth from true north", "${sun.azimuthDeg.fixed()}°")
            sun.shadowBearingDeg?.let { LineItem("Shadow bearing", "${it.fixed()}°") }
            val shadow = state.shadows.value.data
            if (sun.daylight) LineItem("Shaded ground", "${shadow.shadedAreaM2.fixed(0)} m²")
        } else if (!state.available) Note("No matching shadow overlay stored for this time. Reconnect to calculate.")
        SwitchRow("Show modelled shadows", state.showShadow, studio::setShadow)
        if (walk.edits.isNotEmpty()) {
            Text("Virtual skyline", style = MaterialTheme.typography.titleMedium)
            walk.edits.forEachIndexed { index, edit ->
                LineItem("Building ${index + 1}", "${edit.heightM.fixed(0)} m tall · ${edit.rotationDeg.fixed(0)}°")
                Tiny("${edit.widthM.fixed()} × ${edit.lengthM.fixed()} m at ${edit.center.label()}")
            }
            Note("Orange footprints are shadow studies. Walking paths stay the same.")
        }
        if (!state.shared && state.available) {
            OutlinedButton(
                onClick = { studio.change(walk.copy(edits = if (walk.edits.isEmpty()) listOf(area.parcel) else emptyList()), 0) },
                modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp),
            ) {
                Text(if (walk.edits.isEmpty()) "Try the ${area.parcel.heightM.fixed(0)} m tower" else "Restore original skyline")
            }
        }
        if (state.point != null) PointReadout(state.point.value.data)
        else Note("Tap an outdoor point for daily sun and the next change.")
        Tiny("${area.estimatedPct.fixed(0)}% of building heights estimated. Modelled daylight excludes trees and traffic.")
        state.shadows?.value?.meta?.warnings?.forEach { Tiny(it, Dawn) }
    }
}

@Composable
private fun NeighbourhoodLink(area: Area, studio: Studio) {
    Row(
        Modifier.fillMaxWidth().heightIn(min = 56.dp).clip(RoundedCornerShape(14.dp))
            .clickable(role = Role.Button) { studio.openLocator() }.padding(horizontal = 12.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Mark(Glyph.Search, color = Gold)
        Column(Modifier.weight(1f)) {
            Text("Explore Delhi", style = MaterialTheme.typography.titleMedium)
            Tiny("Current area · ${area.name}")
        }
        Mark(Glyph.Next, color = Muted)
    }
}

@Composable
internal fun CoverageMessage(area: Area) {
    Heading("No connected walk here")
    area.coverageNote?.takeIf { it.isNotBlank() }?.let { Note(it, Dawn) }
    Note("You can still inspect sunlight, shadows and outdoor points. Route comparisons and Winterverse need a connected walking path.")
}

@Composable
private fun ComparisonSummary(state: StudioState) {
    val walk = state.walk ?: return
    val comparison = state.comparison
    val route = state.route
    if (comparison == null || route == null) {
        Heading(if (Work.Compare in state.busy) "Comparing walks…" else "Choose a walk")
        Note("Waiting for a matching route for ${timeOf(walk.departure)} IST.")
        return
    }
    val fastest = comparison.routes.first()
    val alternative = if (route.preference == Preference.Fastest)
        comparison.routes.find { it.preference == Preference.Sunniest } ?: route else route
    val gain = alternative.gainedSunSeconds
    val text = when {
        !comparison.daylight -> "Night walk"
        alternative.id == fastest.id -> "Fastest also wins"
        abs(gain) < .5 -> "Same sun time"
        gain > 0 -> "${gain.duration()} more sun"
        else -> "${(-gain).duration()} less sun"
    }
    Column(Modifier.semantics { liveRegion = LiveRegionMode.Polite }, verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(text, color = Dawn, style = MaterialTheme.typography.headlineMedium)
        Note(when {
            !comparison.daylight -> "Sunlight routing is unavailable. Showing the fastest option."
            alternative.id == fastest.id -> "No extra walk needed for the best ${alternative.preference.title.lowercase()} option found."
            else -> {
                val added = if (alternative.addedSeconds < .5) "No extra walking" else "${alternative.addedSeconds.duration()} extra walking"
                "$added for the ${alternative.preference.title.lowercase()} route. Limit ${comparison.budgetSeconds.duration()}."
            }
        })
    }
    ExposureBar(fastest)
    if (alternative.id != fastest.id) ExposureBar(alternative)
    if (state.origin != Origin.Live && state.study != null && state.available) {
        Tiny("${state.studySource} · ${dated(state.study.meta.generatedAt, walk.zone)} IST", Dawn)
    }
}

@Composable
private fun ExposureBar(route: Route) {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        FlowRow(
            Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween,
            verticalArrangement = Arrangement.spacedBy(3.dp),
        ) {
            Row(
                Modifier.padding(end = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Dot(route.preference.color())
                Text(route.preference.title, style = MaterialTheme.typography.titleSmall)
                Text("${route.distanceM.fixed(0)} m", color = Muted, fontFamily = Measure, fontSize = 13.sp)
            }
            FlowRow(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("${route.sunSeconds.duration()} sun", color = Dawn, fontFamily = Measure, fontSize = 13.sp)
                Text(route.durationSeconds.duration(), color = White, fontFamily = Measure, fontSize = 13.sp)
            }
        }
        // Render one strip instead of measuring a separate layout node per street section.
        // Round cumulative boundaries so short segments cannot shift the rest of the walk.
        val steps = remember(route) { route.steps() }
        Canvas(Modifier.fillMaxWidth().height(7.dp).clip(RoundedCornerShape(12.dp)).background(Edge)) {
            if (route.durationSeconds <= 0) return@Canvas
            var elapsed = 0.0
            var start = 0f
            steps.forEach { step ->
                elapsed += step.duration
                val end = (size.width * elapsed / route.durationSeconds).roundToInt().toFloat()
                if (end > start) drawRect(step.state.color(), Offset(start, 0f), Size(end - start, size.height))
                start = end
            }
        }
    }
}

@Composable
internal fun TimeControls(state: StudioState, studio: Studio) {
    val walk = state.walk ?: return
    val context = LocalContext.current
    val date = OffsetDateTime.parse(walk.departure)
    val locked = state.shared || !state.available
    var minute by remember(walk.departure) { mutableFloatStateOf(walk.minutesOfDay().toFloat()) }
    val current = minute.roundToInt()
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
        TextButton(onClick = {
            DatePickerDialog(
                context,
                { _, year, month, day ->
                    if (year in 2000..2100) studio.change(walk.at(current, LocalDate.of(year, month + 1, day)), 0)
                    else studio.note("Choose a date between 2000 and 2100.")
                }, date.year, date.monthValue - 1, date.dayOfMonth,
            ).show()
        }, enabled = !locked) {
            Mark(Glyph.Calendar, color = Muted)
            Spacer(Modifier.width(8.dp))
            Text("${dayOf(walk.departure)} ${date.year}", color = White, style = MaterialTheme.typography.titleSmall)
        }
        TextButton(onClick = {
            TimePickerDialog(context, { _, hour, min -> studio.change(walk.at(hour * 60 + min), 0) },
                date.hour, date.minute, true).show()
        }, enabled = !locked) {
            Text("%02d:%02d IST".format(java.util.Locale.ENGLISH, current / 60, current % 60), fontFamily = Measure, color = Dawn)
        }
    }
    Row(verticalAlignment = Alignment.CenterVertically) {
        Tool(Glyph.Back, "One hour earlier", color = if (locked) Edge else Muted) {
            if (!locked) studio.change(walk.at((current - 60).coerceAtLeast(0)))
        }
        Slider(
            minute, { minute = it }, valueRange = 0f..1439f, enabled = !locked,
            modifier = Modifier.weight(1f).semantics {
                contentDescription = "Departure time in India"
                stateDescription = "${current / 60} hours ${current % 60} minutes"
            },
            onValueChangeFinished = { studio.change(walk.at(minute.roundToInt())) },
        )
        Tool(Glyph.Next, "One hour later", color = if (locked) Edge else Muted) {
            if (!locked) studio.change(walk.at((current + 60).coerceAtMost(1439)))
        }
    }
    if (!locked) {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf("Morning" to 540, "Afternoon" to 900, "Evening" to 1110).forEach { (label, time) ->
                Choice(label, current == time) { studio.change(walk.at(time), 0) }
            }
            TextButton(onClick = {
                val now = OffsetDateTime.now(ZoneId.of(walk.zone))
                studio.change(walk.at(now.hour * 60 + now.minute, now.toLocalDate()), 0)
            }) { Text("Now") }
        }
    }
}

@Composable
fun RoutePanel(state: StudioState, studio: Studio) {
    val area = state.area ?: return
    val walk = state.walk ?: return
    if (!area.canRoute) {
        Section {
            CoverageMessage(area)
            Primary("Choose another area", Glyph.Search) { studio.openLocator() }
            TextButton(onClick = { studio.openLocator(acrossCity = true) }) { Text("Preview a walk across Delhi") }
        }
        return
    }
    var choose by rememberSaveable { mutableStateOf<Target?>(null) }
    var options by rememberSaveable { mutableStateOf(false) }
    var following by rememberSaveable { mutableStateOf(false) }
    val route = state.route
    val locked = !state.available || state.shared

    Section {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Endpoint("A", area.placeName(walk.origin) ?: walk.origin.label(), !locked) { choose = Target.Start }
                Endpoint("B", area.placeName(walk.destination) ?: walk.destination.label(), !locked) { choose = Target.Finish }
            }
            if (!locked) Tool(Glyph.Swap, "Swap endpoints") {
                studio.change(walk.copy(origin = walk.destination, destination = walk.origin))
            }
        }
        ComparisonSummary(state)
        if (state.comparison != null) {
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                state.comparison?.routes?.forEach { choice ->
                    Choice(choice.preference.title, route?.preference == choice.preference) { studio.focus(choice.preference) }
                }
            }
        }
        if (!locked) {
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                LocationAction(state, studio, start = true)
                TextButton(onClick = { options = !options }) { Text(if (options) "Hide settings" else "Walk settings") }
                TextButton(onClick = { studio.openLocator(acrossCity = true) }) { Text("Preview a walk across Delhi") }
            }
        }
        if (options && !locked) WalkSettings(state, studio)
        if (route != null) RouteDetails(route, state)
        if (route != null) {
            Primary(if (following) "Hide steps" else "Follow walk", Glyph.Route) { following = !following }
        }
    }
    if (route != null && following) Steps(route, state, studio)
    if (choose != null) PlaceDialog(area, requireNotNull(choose), onPoint = { point ->
        if (point == null) studio.target(requireNotNull(choose))
        else studio.change(if (choose == Target.Start) walk.copy(origin = point) else walk.copy(destination = point), 0)
        choose = null
    }, close = { choose = null })
}

@Composable
private fun WalkSettings(state: StudioState, studio: Studio) {
    val walk = state.walk ?: return
    var speed by remember(walk.speedMps) { mutableFloatStateOf(walk.speedMps.toFloat()) }
    var detour by remember(walk.detour) { mutableFloatStateOf(walk.detour.value.toFloat()) }
    val minutes = walk.detour.unit == "minutes"
    TimeControls(state, studio)
    LineItem("Walking speed", "${speed.toDouble().fixed()} m/s")
    Slider(
        speed, { speed = it }, valueRange = .6f..2.5f, steps = 18, modifier = Modifier.semantics { contentDescription = "Walking speed" },
        onValueChangeFinished = { studio.change(walk.copy(speedMps = (speed * 10).roundToInt() / 10.0)) },
    )
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Choice("3 min", minutes && detour == 3f) { studio.change(walk.copy(detour = Detour("minutes", 3.0))) }
        Choice("25%", !minutes && detour == 25f) { studio.change(walk.copy(detour = Detour("percent", 25.0))) }
        Choice("No detour", detour == 0f) { studio.change(walk.copy(detour = Detour("minutes", 0.0))) }
    }
    LineItem("Maximum detour", "${detour.roundToInt()}${if (minutes) " min" else "%"}")
    Slider(
        detour, { detour = it }, valueRange = 0f..(if (minutes) 15f else 100f),
        steps = if (minutes) 14 else 99, modifier = Modifier.semantics { contentDescription = "Maximum detour" },
        onValueChangeFinished = { studio.change(walk.copy(detour = walk.detour.copy(value = detour.roundToInt().toDouble()))) },
    )
    Note("Prefer this walk when recalculating")
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Preference.entries.forEach { pref ->
            Choice(pref.title, walk.preference == pref) { studio.change(walk.copy(preference = pref)) }
        }
    }
    Primary("Compare walks", enabled = Work.Compare !in state.busy) { studio.calculate() }
}

@Composable
private fun Endpoint(marker: String, name: String, enabled: Boolean, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().heightIn(min = 48.dp).clip(RoundedCornerShape(12.dp)).background(Raised)
            .clickable(enabled = enabled, role = Role.Button, onClick = onClick).padding(horizontal = 12.dp, vertical = 8.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(marker, color = if (marker == "A") White else Dawn, fontFamily = Measure, fontWeight = FontWeight.Bold)
        Text(name, Modifier.weight(1f), style = MaterialTheme.typography.titleSmall)
        if (enabled) Mark(Glyph.Next, Modifier.size(16.dp), Muted)
    }
}

@Composable
private fun PlaceDialog(area: Area, target: Target, onPoint: (Coord?) -> Unit, close: () -> Unit) {
    var search by rememberSaveable { mutableStateOf("") }
    val choices = remember(area, search) { area.places.filter { it.name.contains(search.trim(), ignoreCase = true) } }
    AlertDialog(
        onDismissRequest = close,
        title = { Text(if (target == Target.Start) "Start from" else "Walk to") },
        text = {
            Column {
                OutlinedTextField(search, { search = it.take(100) }, Modifier.fillMaxWidth(), singleLine = true, label = { Text("Search places") })
                TextButton(onClick = { onPoint(null) }) { Text("Choose on map") }
                LazyColumn(Modifier.heightIn(max = 330.dp)) {
                    if (choices.isEmpty()) item { Note("No matches here. Try another place or tap the map.") }
                    items(choices) { place ->
                        Column(Modifier.fillMaxWidth().clickable(role = Role.Button) { onPoint(place.point) }.padding(vertical = 12.dp)) {
                            Text(place.name)
                            Tiny(place.kind)
                        }
                        HorizontalDivider(color = Edge)
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = close) { Text("Cancel") } },
    )
}

@Composable
private fun RouteDetails(route: Route, state: StudioState) {
    val response = state.comparison ?: return
    Text("${route.preference.title} · ${route.distanceM.fixed(0)} m", style = MaterialTheme.typography.titleMedium)
    LineItem("Walk time", route.durationSeconds.duration())
    LineItem("Sunlight", "${route.sunSeconds.duration()} · ${route.sunPct.fixed()}%", Dawn)
    LineItem("Shade", route.shadeSeconds.duration(), Blue)
    if (route.unknownSeconds > 0) LineItem("Unknown", route.unknownSeconds.duration())
    if (route.nightSeconds > 0) LineItem("Night", route.nightSeconds.duration(), Exposure.Night.color())
    val report = state.winter
    if (report != null && report.routeId == route.id) {
        LineItem("Cloud-adjusted sun", report.routeAdjustedSunSeconds.duration(), Dawn)
        LineItem("Simulated comfort", "${report.routeComfort.fixed()} / 100")
        Tiny("Simulated ${state.walk?.weather?.airC?.fixed()}°C · ${state.walk?.weather?.cloudPct?.fixed(0)}% cloud. Vehicle delays never change walking time.")
    }
    Tiny("Share of full walking time. Gold marks sun, striped blue marks shade, dotted grey marks gaps. Dashed blue traces the fastest alternative.")
    Note(response.explanation)
    Tiny("Best found among ${response.candidateCount} candidates. Route ${route.id}")
    state.study?.meta?.warnings?.forEach { Tiny(it, Dawn) }
}

@Composable
private fun Steps(route: Route, state: StudioState, studio: Studio) {
    val steps = remember(route) { route.steps() }
    val index = state.progress.coerceIn(0, steps.size)
    val remaining = steps.remaining(index)
    val bring = remember { BringIntoViewRequester() }
    LaunchedEffect(route.id) { withFrameNanos { }; bring.bringIntoView() }
    HorizontalDivider(color = Edge)
    Section {
        Column(Modifier.bringIntoViewRequester(bring).heightIn(min = 125.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Heading(if (remaining.duration > 0) "Walking steps" else "Walk complete")
            Note("${remaining.distance.fixed(0)} m left · ${remaining.duration.duration()} walking · ${remaining.sun.duration()} sun", Dawn)
            val step = steps.getOrNull(index)
            if (step != null) {
                Text("${index + 1} of ${steps.size}  ${step.street}", style = MaterialTheme.typography.titleMedium)
                LineItem("${step.state.title} ahead", "${step.distance.fixed(0)} m · ${step.duration.duration()}", step.state.color())
                Primary("Next step", Glyph.Next) { studio.progress(index + 1) }
            }
        }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            LocationAction(state, studio, start = false)
            TextButton(onClick = { studio.progress(0) }) { Text("Start over") }
        }
        Tiny("Remaining time starts at the selected step. Use your location for a one-time match, or select the step manually.")
        if (!state.available) GeometryStrip(state, Modifier.fillMaxWidth().height(200.dp))
        steps.forEachIndexed { i, item ->
            Row(
                Modifier.fillMaxWidth().heightIn(min = 48.dp).clip(RoundedCornerShape(10.dp))
                    .background(if (i == index) Raised else Panel)
                    .clickable { studio.progress(i) }.padding(10.dp),
                verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Tiny((i + 1).toString())
                Dot(item.state.color())
                Column(Modifier.weight(1f)) {
                    Text(item.street, style = MaterialTheme.typography.titleSmall)
                    Tiny("${item.state.title} · ${item.distance.fixed(0)} m")
                }
                Text(item.duration.duration(), fontFamily = Measure, fontSize = 13.sp)
            }
        }
    }
}
