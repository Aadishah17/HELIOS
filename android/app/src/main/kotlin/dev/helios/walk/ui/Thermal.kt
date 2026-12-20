package dev.helios.walk.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import dev.helios.walk.data.Origin
import dev.helios.walk.domain.*

@Composable
fun ThermalPanel(state: StudioState, studio: Studio) {
    val scene = state.walk ?: return
    val cells = state.grid?.value?.data?.cells
    val places = state.discovery?.value?.data?.places
    Section {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text("Find winter sun", Modifier.weight(1f), style = MaterialTheme.typography.headlineSmall)
            Switch(state.overlay, studio::setOverlay, Modifier.semantics { contentDescription = "Show sunlight overlay" })
        }
        Tiny("Simulated ${scene.weather.airC.fixed()}°C · wind ${scene.weather.windMps.fixed()} m/s · ${scene.weather.cloudPct.fixed(0)}% cloud · ${scene.weather.fogPct.fixed(0)}% fog")
        if (state.overlay) {
            val legend = if (state.heat == Heat.Daily && cells != null) {
                "Today • 0–${(cells.maxOfOrNull { it.dailySunMinutes } ?: 0.0).fixed(0)} sun minutes"
            } else state.heat.legend
            Box(
                Modifier.fillMaxWidth().height(9.dp).clip(RoundedCornerShape(10.dp))
                    .background(Brush.horizontalGradient(listOf(Color(0xFF38BDF8), Color(0xFFFFE395), Color(0xFFFF7043)))),
            )
            Tiny(legend)
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Heat.entries.chunked(2).forEach { pair ->
                    Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        pair.forEach { layer ->
                            Choice(layer.label, layer == state.heat, Modifier.weight(1f).fillMaxHeight()) {
                                studio.setHeat(layer)
                            }
                        }
                    }
                }
            }
            if (cells == null) {
                Note(if (Work.Grid in state.busy) "Calculating sunlight across the neighbourhood…" else "No overlay saved for this time.")
            } else {
                val source = when (state.grid.origin) {
                    Origin.Cache -> "Cached"
                    Origin.Example -> "Bundled demo"
                    Origin.Live -> "Modelled"
                }
                Tiny("$source across ${cells.size} outdoor points. Tap the map for exact point details.")
            }
            if (state.heat == Heat.Comfort) {
                val weather = scene.weather
                Note("Relative index only. Simulated ${weather.airC.fixed()}°C air, ${weather.windMps.fixed()} m/s wind, ${weather.humidityPct.fixed(0)}% humidity and ${weather.cloudPct.fixed(0)}% cloud.")
            } else {
                Tiny("Direct sun is geometric. Shade includes only building shadows. Night and unknown time are excluded from confirmed shade.")
            }
        }
    }
    HorizontalDivider(color = Edge)
    Section {
        state.area?.let { if (it.canRoute) WinterLink(state, studio) else CoverageMessage(it) }
        Heading("Public spaces")
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Choice("Next 30 minutes", !state.longest) { studio.sortDaily(false) }
            Choice("Longest daily sun", state.longest) { studio.sortDaily(true) }
        }
        when {
            Work.Places in state.busy -> Note("Checking public benches and parks…")
            places == null -> Note("No saved public-space ranking. Connect to load this time.")
            places.isEmpty() -> Note("No suitable public spot found for this time. Try another departure.")
            else -> {
                places.forEach { spot ->
                    Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
                        Text(spot.name, style = MaterialTheme.typography.titleMedium)
                        Note("${spot.state.title} now · ${spot.nextSunMinutes.fixed(0)} min sun ahead · ${spot.dailySunMinutes.fixed(0)} min today")
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            TextButton(onClick = { studio.inspect(spot.point) }, enabled = state.available) { Text("Inspect") }
                            if (state.area?.canRoute == true) OutlinedButton(
                                onClick = { studio.goTo(spot) }, enabled = state.available,
                                modifier = Modifier.heightIn(min = 48.dp),
                            ) {
                                Text(if (state.shared) "Route in a copy" else "Walk here")
                            }
                        }
                    }
                    HorizontalDivider(color = Edge)
                }
            }
        }
        if (state.point == null) {
            Note(if (Work.Point in state.busy) "Checking this point…" else "Tap an outdoor point or inspect a listed place.")
        } else {
            PointReadout(state.point.value.data)
        }
        state.grid?.value?.meta?.warnings?.forEach { Tiny(it, Dawn) }
        state.discovery?.value?.meta?.warnings?.forEach { Tiny(it, Dawn) }
    }
}

@Composable
fun PointReadout(result: PointResult) {
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(Raised).padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text("Selected ground point", style = MaterialTheme.typography.titleMedium)
        Tiny(result.point.label())
        LineItem("Now", result.state.title, result.state.color())
        LineItem("Next change", result.nextTransition?.let(::timeOf) ?: "None today")
        LineItem("Sun in next 30 min", "${result.nextSunMinutes.fixed()} min", Dawn)
        LineItem("With simulated cloud", "${result.cloudAdjustedMinutes.fixed()} min")
        LineItem("Shade in next 30 min", "${result.shadePct.fixed()}%", Blue)
        LineItem("Daily sun", "${result.dailySunMinutes.fixed(0)} min")
        result.nearby?.let { LineItem("Nearby daily sun", "${it.dailySunMinutes.fixed(0)} min") }
        LineItem("Relative comfort", "${result.comfort.fixed(0)} / 100")
        Tiny("Geometric estimates. Real conditions may differ.")
        if (result.timeline.isNotEmpty()) {
            val samples = result.timeline
            Row(Modifier.fillMaxWidth().height(9.dp).clip(RoundedCornerShape(5.dp))) {
                samples.forEach { Spacer(Modifier.weight(1f).fillMaxHeight().background(it.state.color())) }
            }
            Tiny("${timeOf(samples.first().time)} to ${timeOf(samples.last().time)} IST. Gold shows sunlight and blue shows shade.")
        }
    }
}
