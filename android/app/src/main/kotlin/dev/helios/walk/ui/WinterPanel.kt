package dev.helios.walk.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.helios.walk.data.Origin
import dev.helios.walk.domain.*
import kotlin.math.roundToInt

@Composable
fun WinterLink(state: StudioState, studio: Studio) {
    val weather = state.walk?.weather ?: return
    val text = if (Work.Winter in state.busy) "Calculating 24 hours…"
    else "Simulated ${weather.airC.fixed(0)}°C · ${weather.fogPct.fixed(0)}% fog · 24 h"
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(Raised)
            .clickable(role = Role.Button) { studio.showWinter(true) }.padding(13.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Mark(Glyph.Layers, color = Cyan)
        Column(Modifier.weight(1f)) {
            Text("Winterverse", style = MaterialTheme.typography.titleMedium)
            Tiny(text)
        }
        Mark(Glyph.Next, color = Muted)
    }
}

private enum class View(val label: String) { Results("Outcomes"), Study("Conditions"), Notes("Assumptions") }

@Composable
fun WinterPanel(state: StudioState, studio: Studio) {
    val scene = state.scenario ?: return
    val report = state.winter
    var view by rememberSaveable { mutableStateOf(View.Results) }
    BackHandler { studio.showWinter(false) }
    Section {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Tool(Glyph.Back, "Back to walk") { studio.showWinter(false) }
            Text("Winterverse", style = MaterialTheme.typography.headlineSmall, modifier = Modifier.weight(1f))
            Tiny("SIMULATED", Cyan)
        }
        val weather = scene.walk.weather
        val edits = scene.walk.edits
        val buildings = when {
            edits.isEmpty() -> "original skyline"
            edits.size == 1 -> "${edits.first().heightM.fixed(0)} m tower"
            else -> "${edits.size} buildings"
        }
        Note("${timeOf(scene.walk.departure)} IST · ${weather.airC.fixed(1)}°C · ${weather.fogPct.fixed(0)}% fog · $buildings")
        FlowRow(horizontalArrangement = Arrangement.spacedBy(7.dp)) {
            View.entries.forEach { item -> Choice(item.label, view == item) { view = item } }
        }
        when (view) {
            View.Results -> if (report != null) {
                WinterOutcomes(report, state, studio)
            } else {
                when {
                    Work.Winter in state.busy || Work.Compare in state.busy ->
                        Note("Calculating the reference, weather and skyline for the next 24 hours…", Dawn)
                    state.shared -> {
                        Note("This older snapshot has no hourly study. Calculate one in a separate copy.")
                        Primary("Study a copy", enabled = state.available) {
                            studio.editCopy()
                            studio.change(scene.walk, 0)
                        }
                    }
                    !state.available -> Note("No hourly study is cached for this walk. Reconnect to calculate it.")
                    else -> {
                        Note(state.issues[Work.Winter] ?: "Run a study for the current walk.", Dawn)
                        Primary("Calculate Winterverse") {
                            if (state.comparison == null) studio.calculate() else studio.change(scene.walk, 0)
                        }
                    }
                }
            }
            View.Study -> WinterConditions(state, studio) { view = View.Results }
            View.Notes -> Assumptions(scene, report)
        }
    }
}

@Composable
private fun WinterConditions(state: StudioState, studio: Studio, results: () -> Unit) {
    val area = state.area ?: return
    val scene = state.scenario ?: return
    val walk = scene.walk
    val settings = scene.winter ?: WinterInputs()
    val locked = state.shared || !state.available
    var edit by rememberSaveable { mutableStateOf(false) }
    if (locked) {
        Note(if (state.shared) "This simulation is frozen. Edit a copy to change it." else "Reconnect to change the study.", Dawn)
        Assumptions(scene, state.winter)
        return
    }
    Text("Simulated weather", style = MaterialTheme.typography.titleMedium)
    FlowRow(horizontalArrangement = Arrangement.spacedBy(7.dp)) {
        WinterPreset.entries.forEach { item ->
            val preset = item.conditions(settings.baselineC)
            Choice(item.label(settings.baselineC), walk.weather == preset) {
                studio.change(walk.copy(weather = preset), 0, settings = settings)
            }
        }
    }
    Tiny("The event lasts ${settings.durationHours} h. Conditions move back to the reference over the next three hours. Cloud reduces received light. Fog only affects vehicle travel.")
    Text("Shadow study", style = MaterialTheme.typography.titleMedium)
    FlowRow(horizontalArrangement = Arrangement.spacedBy(7.dp)) {
        Choice("Original", walk.edits.isEmpty()) { studio.change(walk.copy(edits = emptyList()), 0) }
        val demo = listOf(area.parcel)
        Choice("${area.parcel.heightM.fixed(0)} m", walk.edits == demo) { studio.change(walk.copy(edits = demo), 0) }
        val highRise = listOf(area.parcel.copy(heightM = 160.0))
        Choice("50 storeys", walk.edits == highRise) { studio.change(walk.copy(edits = highRise), 0) }
    }
    Tiny("The 50-storey study uses 3.2 m per floor, 160 m in total. The footprint stays on the demo parcel. Paths stay open in this simulation.")
    FlowRow(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        TextButton({ studio.undo() }, enabled = state.canUndo) { Text("Undo") }
        TextButton({ studio.undo(redo = true) }, enabled = state.canRedo) { Text("Redo") }
        TextButton({ studio.change(walk.copy(weather = WinterPreset.Reference.weather), 0, settings = WinterInputs()) }) {
            Text("Reset conditions")
        }
        TextButton({ studio.reset() }) { Text("Launch demo") }
    }
    HorizontalDivider(color = Edge)
    TimeControls(state, studio)
    OutlinedButton({ edit = true }, Modifier.fillMaxWidth().heightIn(min = 48.dp)) {
        Text("Weather, capacity and demand")
    }
    Primary("See simulated outcomes", Glyph.Layers, onClick = results)
    if (edit) InputDialog(walk.weather, settings, close = { edit = false }) { weather, winter ->
        studio.change(walk.copy(weather = weather), 0, settings = winter)
        edit = false
        results()
    }
}

@Composable
private fun InputDialog(
    weather: Weather,
    winter: WinterInputs,
    close: () -> Unit,
    apply: (Weather, WinterInputs) -> Unit,
) {
    val fields = WinterField.entries
    var values by rememberSaveable(weather, winter) {
        mutableStateOf<List<String>>(WinterField.valuesFor(weather, winter).values.toList())
    }
    var error by rememberSaveable { mutableStateOf<String?>(null) }
    AlertDialog(
        onDismissRequest = close,
        title = { Text("Simulated inputs", style = MaterialTheme.typography.titleLarge) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                error?.let { Note(it, Warning, Modifier.semantics { liveRegion = LiveRegionMode.Polite }) }
                Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    fields.forEachIndexed { index, field ->
                        val heading = when (field) {
                            WinterField.Air -> "Weather"
                            WinterField.Baseline -> "Reference and heating"
                            WinterField.Capacity -> "Shelter"
                            WinterField.Trip -> "Vehicle journeys"
                            else -> null
                        }
                        if (heading != null) Text(heading, style = MaterialTheme.typography.titleMedium, color = Dawn)
                        Field(field.label, values[index], Modifier.fillMaxWidth(), when {
                            field.min < 0 -> KeyboardType.Text
                            field.whole -> KeyboardType.Number
                            else -> KeyboardType.Decimal
                        }) {
                            error = null
                            val text = it
                            values = values.mapIndexed { current, value -> if (current == index) text else value }
                        }
                    }
                }
            }
        },
        confirmButton = {
            TextButton({
                val input = try {
                    WinterField.parse(fields.zip(values).toMap())
                } catch (ex: IllegalArgumentException) {
                    error = ex.message
                    return@TextButton
                }
                apply(input.first, input.second)
            }) { Text("Apply to study") }
        },
        dismissButton = { TextButton(close) { Text("Cancel") } },
    )
}

@Composable
private fun Assumptions(scene: Scenario, report: WinterReport?) {
    Tiny("SIMULATED · No live electricity, weather, shelter or traffic feeds. This study cannot establish real shelter availability.", Dawn)
    report?.let {
        Tiny(it.modelVersion)
        it.assumptions.forEach { assumption -> Note(assumption) }
    }
    val settings = scene.winter
    if (settings != null) {
        HorizontalDivider(color = Edge)
        Text("Inputs and limits", style = MaterialTheme.typography.titleMedium)
        WinterField.valuesFor(scene.walk.weather, settings).forEach { (field, value) -> LineItem(field.label, value) }
    }
}

private enum class Topic(
    val title: String, val metric: String, val unit: String, val color: Color, val read: (WinterHour) -> Double,
) {
    Heat("Heating", "Heat demand", "kWh heat", Coral, { it.heatDemandKwh }),
    Power("Electricity", "Electricity used", "kWh", Gold, { it.electricityKwh }),
    People("Shelter", "Occupancy", "people", Mint, { it.occupancy }),
    Travel("Traffic", "Delay per trip", "min", Cyan, { it.delayMinutes }),
    Sun("Sunlight", "Sunlit walls", "%", Dawn, { it.facadeSunPct }),
}

@Composable
private fun WinterOutcomes(report: WinterReport, state: StudioState, studio: Studio) {
    var topic by rememberSaveable { mutableStateOf(Topic.Heat) }
    var hour by rememberSaveable { mutableIntStateOf(0) }
    val totals = report.scenario.totals
    val baseline = report.baseline.totals
    val weather = report.weatherOnly.totals
    val settings = report.settings
    val source = when {
        state.shared -> "Frozen"
        state.origin == Origin.Example -> "Bundled demo"
        state.origin == Origin.Cache -> "Cached"
        else -> "Calculated"
    }
    val metadata = state.study?.winterMeta
    val createdAt = state.study?.sharedCreatedAt ?: metadata?.generatedAt
    Tiny(listOfNotNull("$source · 24 h", createdAt?.let { dated(it, "Asia/Kolkata") }, report.modelVersion).joinToString(" · "))
    Column(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(Raised).padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(7.dp),
    ) {
        LineItem("Heat needed", "${totals.heatDemandKwh.fixed()} kWh heat", Coral)
        LineItem("Electricity used", "${totals.electricityKwh.fixed()} kWh", Gold)
        LineItem("Peak shelter use", "${totals.peakOccupancy.fixed()} / ${settings.shelterCapacity}", Mint)
        LineItem("Max vehicle delay", "${totals.maxDelayMinutes.fixed()} min", Cyan)
    }
    Tiny("Illustrative simulation only. No real occupancy, utility or traffic data.", Dawn)
    Text("What changes over time?", style = MaterialTheme.typography.titleMedium)
    Note(report.explanation)
    FlowRow(horizontalArrangement = Arrangement.spacedBy(7.dp)) {
        Topic.entries.forEach { item -> Choice(item.title, topic == item) { topic = item } }
    }
    val current = report.scenario.hours[hour]
    val reference = report.baseline.hours[hour]
    val noBuilding = report.weatherOnly.hours[hour]
    val unit = topic.unit
    val value = topic.read(current)
    Text(topic.metric, style = MaterialTheme.typography.titleMedium)
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween, modifier = Modifier.fillMaxWidth()) {
        Text("${value.fixed(2)} $unit", color = topic.color, fontFamily = Measure, fontSize = 17.sp, modifier = Modifier.weight(1f))
        Tiny("${dayOf(current.time)} · ${timeOf(current.time)}")
    }
    HourChart(report, topic, hour)
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Tool(Glyph.Back, "Previous simulation hour") { hour = (hour - 1).coerceAtLeast(0) }
        Slider(
            hour.toFloat(), { hour = it.roundToInt() }, Modifier.weight(1f).semantics {
                contentDescription = "Simulation hour"
                stateDescription = "Hour ${hour + 1} of 24, ${timeOf(current.time)}, ${value.fixed(2)} $unit"
            }, valueRange = 0f..23f, steps = 22,
        )
        Tool(Glyph.Next, "Next simulation hour") { hour = (hour + 1).coerceAtMost(23) }
    }
    Tiny("Hour ${hour + 1} of 24 · ${current.airC.fixed()}°C · ${current.fogPct.fixed()}% fog. All times IST.")
    LineItem("Reference · clear", "${topic.read(reference).fixed(2)} $unit", Blue)
    LineItem("Weather only", "${topic.read(noBuilding).fixed(2)} $unit", White)
    LineItem("Weather + skyline", "${value.fixed(2)} $unit", topic.color)
    LineItem("Skyline difference", "${value.changeFrom(topic.read(noBuilding), 2)} $unit")
    HorizontalDivider(color = Edge)
    Text("Hour ${hour + 1} · simulated details", style = MaterialTheme.typography.titleMedium)
    HourDetails(topic, current, report)
    HorizontalDivider(color = Edge)
    Text("24-hour comparison", style = MaterialTheme.typography.titleMedium)
    val readTotal: (WinterTotals) -> Double = when (topic) {
        Topic.Heat -> { entry -> entry.heatDemandKwh }
        Topic.Power -> { entry -> entry.electricityKwh }
        Topic.People -> { entry -> entry.requests }
        Topic.Travel -> { entry -> entry.vehicleDelayHours }
        Topic.Sun -> { entry -> entry.solarGainKwh }
    }
    val metric = when (topic) {
        Topic.Heat -> "Total demand · kWh heat"
        Topic.Power -> "Energy used · kWh electricity"
        Topic.People -> "Expected shelter requests · people"
        Topic.Travel -> "Accumulated delay · vehicle-hours"
        Topic.Sun -> "Available solar gains · kWh heat"
    }
    Tiny(metric)
    LineItem("Reference", readTotal(baseline).fixed(2), Blue)
    LineItem("Weather only", readTotal(weather).fixed(2))
    LineItem("Weather + skyline", readTotal(totals).fixed(2), topic.color)
    LineItem("Weather effect", readTotal(weather).changeFrom(readTotal(baseline), 2))
    LineItem("Skyline effect", readTotal(totals).changeFrom(readTotal(weather), 2))
    TotalDetails(topic, report)
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        TextButton({ studio.requestTab(Tab.Route) }) { Text("Compare walks") }
        TextButton({ studio.requestTab(Tab.Thermal) }) { Text("Inspect public spaces") }
    }
    Tiny("All three scenarios begin at the same instant. Reference uses ${settings.baselineC.fixed()}°C, clear skies and the original skyline. Weather only keeps that skyline.")
}

@Composable
private fun HourChart(report: WinterReport, topic: Topic, hour: Int) {
    val series = remember(report, topic) {
        listOf(report.baseline, report.weatherOnly, report.scenario).map { run -> run.hours.map(topic.read) }
    }
    val max = remember(series) { maxOf(series.maxOf { it.max() }, 1.0) }
    Canvas(
        Modifier.fillMaxWidth().height(110.dp).clip(RoundedCornerShape(12.dp)).background(Ink)
            .padding(12.dp).semantics {
                contentDescription = "24 simulated hourly values. Bars show the selected study. The lines show the reference and weather alone. Use the slider to read exact values."
            },
    ) {
        val step = size.width / 24f
        fun y(value: Double) = size.height * (1 - value / max).toFloat()
        for (i in 0..23) {
            val bar = y(series.last()[i])
            drawRect(
                if (hour == i) topic.color else topic.color.copy(alpha = .38f),
                Offset(step * (i + .14f), bar), Size(step * .72f, size.height - bar),
            )
        }
        for (index in 0..1) {
            val values = series[index]
            val path = Path()
            values.forEachIndexed { i, value ->
                val x = step * (i + .5f)
                if (i == 0) path.moveTo(x, y(value)) else path.lineTo(x, y(value))
            }
            drawPath(path, if (index == 0) Blue else White, style = Stroke(if (index == 0) 2.dp.toPx() else 1.dp.toPx()))
        }
        val x = step * (hour + .5f)
        drawLine(topic.color, Offset(x, 0f), Offset(x, size.height), 1.dp.toPx())
        drawCircle(topic.color, 4.dp.toPx(), Offset(x, y(series.last()[hour])))
    }
}

@Composable
private fun HourDetails(topic: Topic, hour: WinterHour, report: WinterReport) {
    when (topic) {
        Topic.Heat -> {
            LineItem("Heat delivered", "${hour.deliveredHeatKwh.fixed(2)} kWh heat")
            LineItem("Unmet demand", "${hour.unmetHeatKwh.fixed(2)} kWh heat", Coral)
            LineItem("Available solar gain", "${hour.solarGainKwh.fixed(2)} kWh heat")
            Tiny("Cold air, wind and lower solar gains increase heating demand. Unmet heat can increase shelter requests one hour later.")
        }
        Topic.Power -> {
            LineItem("Base use", "${hour.baseElectricityKwh.fixed(2)} kWh")
            LineItem("Electric heating", "${hour.heatingElectricityKwh.fixed(2)} kWh")
            LineItem("Shortfall", "${hour.shortfallKwh.fixed(2)} kWh", Coral)
            Tiny("Base loads have priority. Heating supplies ${report.settings.cop.fixed(2)} kWh of useful heat per kWh of electricity.")
        }
        Topic.People -> {
            LineItem("Requests", hour.requests.fixed(2))
            LineItem("Arrivals", hour.arrivals.fixed(2))
            LineItem("Departures", hour.departures.fixed(2))
            LineItem("In transit", hour.inTransit.fixed(2))
            LineItem("Waiting", hour.waiting.fixed(2))
            LineItem("Places", report.settings.shelterCapacity.toString())
            Tiny("Expected people can be fractional. Arrivals wait if all simulated places are occupied. No live shelter information.")
        }
        Topic.Travel -> {
            LineItem("Clear trip", "${report.settings.clearTripMinutes.fixed()} min")
            LineItem("Delay this hour", "${hour.vehicleDelayHours.fixed(2)} vehicle-h")
            LineItem("Travelling to shelter", "${hour.inTransit.fixed()} people")
            Tiny("The fog proxy slows vehicles. Requests arrive across later intervals. Walking times stay independent.")
        }
        Topic.Sun -> {
            LineItem("Facade samples", report.facadeCount.toString())
            LineItem("Available solar gain", "${hour.solarGainKwh.fixed(2)} kWh heat")
            Tiny("First-storey exterior shading approximates useful solar gains. Real windows and indoor temperatures are unknown.")
        }
    }
}

@Composable
private fun TotalDetails(topic: Topic, report: WinterReport) {
    val totals = report.scenario.totals
    when (topic) {
        Topic.Heat -> {
            LineItem("Heat delivered", "${totals.deliveredHeatKwh.fixed()} kWh heat")
            LineItem("Unmet heat", "${totals.unmetHeatKwh.fixed()} kWh heat")
        }
        Topic.Power -> {
            LineItem("Base consumption", "${totals.baseElectricityKwh.fixed()} kWh")
            LineItem("Heating input", "${totals.heatingElectricityKwh.fixed()} kWh")
            LineItem("Peak / limit", "${totals.peakKw.fixed()} / ${report.settings.gridLimitKw.fixed()} kW")
            LineItem("Shortfall", "${totals.shortfallKwh.fixed()} kWh")
            LineItem("Supply constrained", "${totals.constrainedHours} h")
        }
        Topic.People -> {
            LineItem("Peak occupancy", "${totals.peakOccupancy.fixed()} people")
            LineItem("Peak waiting", "${totals.peakWaiting.fixed()} people")
            LineItem("Waiting at end", "${report.scenario.hours.last().waiting.fixed()} people")
        }
        Topic.Travel -> {
            LineItem("Vehicle demand", "${report.settings.tripsPerHour} trips/h")
            LineItem("Peak trip delay", "${totals.maxDelayMinutes.fixed()} min")
        }
        Topic.Sun -> {
            LineItem("Point comfort", "${report.pointComfort.fixed()} / 100")
            LineItem("Walk comfort", "${report.routeComfort.fixed()} / 100")
            LineItem("Cloud-adjusted walk sun", report.routeAdjustedSunSeconds.duration())
            Tiny("Mean park sunlight before and after the skyline study. Outdoor points at 12 m intervals, sampled every five minutes.")
            report.parkChanges.forEach {
                Text(it.name, style = MaterialTheme.typography.titleSmall)
                LineItem("${it.sampleCount} points", "${it.beforeMinutes.fixed(2)} → ${it.afterMinutes.fixed(2)} min")
            }
        }
    }
}
