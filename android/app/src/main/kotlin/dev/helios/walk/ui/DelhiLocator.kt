package dev.helios.walk.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.semantics.*
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.SecureFlagPolicy
import dev.helios.walk.domain.*
import kotlinx.coroutines.launch
import kotlin.math.roundToInt

@Composable
internal fun DelhiLocator(state: StudioState, studio: Studio, connect: () -> Unit) {
    val choice = state.locator ?: return
    val city = state.directory
    Dialog(
        onDismissRequest = studio::closeLocator,
        properties = DialogProperties(
            usePlatformDefaultWidth = false, decorFitsSystemWindows = false,
            securePolicy = if (choice.origin.deviceFix || choice.destination?.deviceFix == true)
                SecureFlagPolicy.SecureOn else SecureFlagPolicy.Inherit,
        ),
    ) {
        Column(
            Modifier.fillMaxSize().background(Ink).safeDrawingPadding().imePadding(),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Row(
                Modifier.widthIn(max = 640.dp).fillMaxWidth().padding(horizontal = 6.dp, vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Tool(Glyph.Back, "Close Delhi search", onClick = studio::closeLocator)
                Text("Delhi NCT", Modifier.weight(1f), style = MaterialTheme.typography.headlineSmall)
                TextButton(onClick = { studio.reset() }) { Text("Reset demo") }
            }
            if (state.busy.any { it in setOf(Work.Directory, Work.Area, Work.Preview, Work.Load) }) {
                LinearProgressIndicator(Modifier.fillMaxWidth().height(2.dp))
            } else HorizontalDivider(color = Edge)
            val scroll = rememberScrollState()
            val scope = rememberCoroutineScope()
            Column(
                Modifier.widthIn(max = 640.dp).fillMaxWidth().verticalScroll(scroll).padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                if (!state.available) {
                    Note("Connect to open a neighbourhood or preview a walk across Delhi. The Connaught Place demo works offline.", Dawn)
                    state.issues[Work.Load]?.let { Note(it, Warning) }
                    Primary("Connect", enabled = Work.Load !in state.busy, onClick = connect)
                }
                if (city == null) {
                    val issue = state.issues[Work.Directory]
                    if (issue != null) {
                        Note(issue, Warning)
                        Primary("Retry Delhi search", enabled = state.available, onClick = studio::loadDirectory)
                    } else if (state.available) Note("Loading the Delhi outline and place names…")
                    return@Column
                }
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Choice("Local study", !choice.acrossCity) {
                        studio.updateLocator(choice.copy(target = Target.Inspect, preview = null, error = null))
                    }
                    Choice("Across Delhi", choice.acrossCity) {
                        if (!choice.acrossCity) studio.updateLocator(choice.copy(target = Target.Finish, error = null))
                    }
                }
                if (choice.acrossCity) {
                    CityEndpoints(choice, studio::updateLocator)
                }
                val search = remember(city.version) { DelhiSearch(city.places) }
                var query by remember { mutableStateOf("") }
                val focus = LocalFocusManager.current
                fun pick(pin: CityPin) {
                    focus.clearFocus()
                    query = ""
                    studio.pickCityPin(pin)
                    scope.launch { scroll.animateScrollTo(0) }
                }
                val prompt = when (choice.target) {
                    Target.Inspect -> "Search Delhi"
                    Target.Start -> "Search for a start"
                    Target.Finish -> "Search for a destination"
                }
                OutlinedTextField(
                    value = query, onValueChange = { query = it.take(100) }, singleLine = true,
                    modifier = Modifier.fillMaxWidth(), label = { Text(prompt) },
                    placeholder = { Text("Place or latitude, longitude") },
                    leadingIcon = { Mark(Glyph.Search, color = Gold) },
                    trailingIcon = if (query.isEmpty()) null else {
                        { Tool(Glyph.Close, "Clear search") { query = "" } }
                    },
                    shape = RoundedCornerShape(16.dp),
                )
                if (query.isNotBlank()) {
                    DelhiResults(query, search, ::pick)
                } else {
                    DelhiMap(city, search.popular, choice, ::pick)
                    if (choice.acrossCity) {
                        Tiny(if (choice.target == Target.Start) "Tap to move A, your start." else "Tap to set B, your destination.")
                    } else {
                        Column(Modifier.semantics { liveRegion = LiveRegionMode.Polite }) {
                            Text(choice.origin.label, style = MaterialTheme.typography.titleLarge, color = Dawn)
                            Tiny("${choice.origin.point.label()} · Tap the map to move the pin.")
                        }
                    }
                    val error = choice.error ?: state.issues[Work.Area] ?: state.issues[Work.Preview]
                    if (error != null) Note(error, Warning, Modifier.semantics { liveRegion = LiveRegionMode.Polite })
                    if (choice.acrossCity) {
                        PreviewPanel(state, choice, studio)
                    } else {
                        val opening = Work.Area in state.busy
                        Primary(
                            if (opening) "Opening neighbourhood…" else "Open neighbourhood",
                            Glyph.Pin, enabled = state.available && !opening && choice.error == null,
                            onClick = studio::openNeighbourhood,
                        )
                        Tiny("Open a local map and an outdoor study point near the pin. The service receives the area rounded to 0.001°.")
                    }
                    LocationAction(state, studio, start = true, onCityPoint = ::pick)
                    HorizontalDivider(color = Edge)
                    Text("Popular neighbourhoods", style = MaterialTheme.typography.titleMedium)
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        search.popular.take(8).forEach { place ->
                            Choice(place.name, place.point == choice.origin.point && !choice.acrossCity) {
                                pick(CityPin(place.point, place.name))
                            }
                        }
                    }
                    Tiny("${city.places.size} places · Search runs on this phone. Map data © OpenStreetMap contributors, ODbL 1.0.")
                }
            }
        }
    }
}

@Composable
private fun DelhiResults(query: String, search: DelhiSearch, pick: (CityPin) -> Unit) {
    val matches = remember(query, search) { search.matches(query) }
    val coordinates = parseCityPoint(query)
    if (coordinates != null) {
        Primary("Use ${coordinates.label()}", Glyph.Pin) { pick(CityPin(coordinates, "Entered coordinates")) }
    } else if (matches.isEmpty()) {
        Note("No matching place. Try a shorter name, enter latitude, longitude or clear the search to tap the map.")
    }
    for (place in matches) {
        Row(
            Modifier.fillMaxWidth().heightIn(min = 52.dp).clip(RoundedCornerShape(12.dp))
                .clickable(role = Role.Button) { pick(CityPin(place.point, place.name)) }
                .padding(horizontal = 10.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Mark(Glyph.Pin, color = Gold)
            Column(Modifier.weight(1f)) {
                Text(place.name, style = MaterialTheme.typography.titleMedium)
                Tiny("${place.kind.replace('_', ' ')} · ${place.point.label()}")
            }
            Mark(Glyph.Next, color = Muted)
        }
    }
}

@Composable
private fun CityEndpoints(choice: DelhiSelection, change: (DelhiSelection) -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            for (target in listOf(Target.Start, Target.Finish)) {
                val from = target == Target.Start
                val pin = if (from) choice.origin else choice.destination
                val active = choice.target == target
                Row(
                    Modifier.fillMaxWidth().heightIn(min = 48.dp).clip(RoundedCornerShape(12.dp))
                        .background(if (active) MaterialTheme.colorScheme.primaryContainer else Raised)
                        .semantics { selected = active }
                        .clickable(role = Role.Button) { change(choice.copy(target = target, error = null)) }
                        .padding(horizontal = 12.dp, vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    Text(if (from) "A" else "B", color = if (from) White else Gold, fontFamily = Measure)
                    Text(pin?.label ?: "Choose destination", Modifier.weight(1f), style = MaterialTheme.typography.titleSmall)
                    if (active) Mark(Glyph.Pin, Modifier.size(17.dp), Dawn)
                }
            }
        }
        if (choice.destination != null) Tool(Glyph.Swap, "Swap Delhi endpoints") { change(choice.swap()) }
    }
}

@Composable
private fun PreviewPanel(state: StudioState, choice: DelhiSelection, studio: Studio) {
    val preview = choice.preview
    if (preview != null) {
        val totalMinutes = (preview.durationSeconds / 60).roundToInt().coerceAtLeast(1)
        val duration = if (totalMinutes < 60) "$totalMinutes min"
        else "${totalMinutes / 60} h ${totalMinutes % 60} min"
        val length = if (preview.distanceM >= 1000) "${(preview.distanceM / 1000).fixed(2)} km"
        else "${preview.distanceM.fixed(0)} m"
        Column(
            Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(Raised)
                .semantics { liveRegion = LiveRegionMode.Polite }.padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Text("$length · $duration", style = MaterialTheme.typography.headlineSmall, color = Dawn)
            Tiny("Estimated at ${choice.speedMps.fixed(2)} m/s. Sidewalks and bridge access may be unmapped. Check actual access and crossings.", Dawn)
            Tiny("Distance to mapped paths · A ${preview.originSnapM.fixed(0)} m · B ${preview.destinationSnapM.fixed(0)} m")
            Tiny("Distance and walking time exclude gaps between your pins and the mapped paths.")
        }
    } else {
        if (choice.destination?.point == choice.origin.point) Note("Choose two different points.", Dawn)
        val loading = Work.Preview in state.busy
        Primary(
            if (loading) "Finding a walk…" else "Preview walk", Glyph.Route,
            enabled = state.available && !loading && choice.request() != null && choice.error == null,
            onClick = studio::previewCityWalk,
        )
        Tiny("Preview sends both points to HELIOS. Walking speed · ${choice.speedMps.fixed(2)} m/s.")
    }
    Tiny("This overview shows distance and walking time only. Open a local study for sunlight and Winterverse.")
}
