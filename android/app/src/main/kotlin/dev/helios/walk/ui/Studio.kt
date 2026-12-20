package dev.helios.walk.ui

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dev.helios.walk.BuildConfig
import dev.helios.walk.data.*
import dev.helios.walk.domain.*
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import java.io.IOException
import java.time.OffsetDateTime
import java.time.ZoneId

enum class Tab(val title: String) { Explore("Explore"), Route("Route"), Lens("Lens"), Thermal("Thermal") }
enum class Target { Inspect, Start, Finish }
enum class Work { Load, Map, Compare, Shadow, Grid, Places, Point, Lens, Share, Winter, Directory, Area, Preview }
data class Reading(val input: LensInput, val result: Envelope<LensResult>)

data class StudioState(
    val locations: Envelope<Areas>? = null,
    val geography: Geography? = null,
    val study: Study? = null,
    val scenario: Scenario? = null,
    val origin: Origin = Origin.Example,
    val online: Boolean = false,
    val busy: Set<Work> = emptySet(),
    val issues: Map<Work, String> = emptyMap(),
    val notice: String? = null,
    val shadows: Display<Envelope<Shadows>>? = null,
    val grid: Display<Envelope<Grid>>? = null,
    val point: Display<Envelope<PointResult>>? = null,
    val discovery: Display<Envelope<Discovery>>? = null,
    val heat: Heat = Heat.Direct,
    val longest: Boolean = false,
    val overlay: Boolean = true,
    val showShadow: Boolean = true,
    val focus: Preference? = null,
    val progress: Int = 0,
    val target: Target = Target.Inspect,
    val owners: List<Owner> = emptyList(),
    val outgoing: NewShare? = null,
    val reading: Reading? = null,
    val tab: Tab = Tab.Explore,
    val cameraRevision: Long = 0,
    val zoomRoute: Boolean = true,
    val storedOnly: Boolean = false,
    val requestTab: Tab? = null,
    val resetKey: Int = 0,
    val canUndo: Boolean = false,
    val canRedo: Boolean = false,
    val winterPanel: Boolean = false,
    val directory: Delhi? = null,
    val locator: DelhiSelection? = null,
) {
    val area get() = locations?.data?.areas?.firstOrNull()
    val comparison get() = study?.takeIf { it.scene.walk == scenario?.walk }?.comparison
    val route get() = comparison?.run { route(focus ?: recommended) }
    val shared get() = study?.sharedId != null && study.scene == scenario
    val available get() = online && !storedOnly
    val studySource get() = when (origin) {
        Origin.Cache -> if (study?.meta?.source == "aws") "Cached AWS result" else "Cached local result"
        Origin.Example -> "Demo fixture"
        Origin.Live -> if (study?.meta?.source == "aws") "AWS" else "Local service"
    }
    val walk get() = scenario?.walk
    val winter get() = study?.takeIf { it.scene == scenario }?.winterverse
    val readyToShare get() = available && comparison != null && (scenario?.winter == null || winter != null)
}

class Studio(
    private val repo: Repository,
    private val saved: SavedStateHandle,
    private val mayConnect: () -> Boolean,
) : ViewModel() {
    private val current = MutableStateFlow(StudioState(storedOnly = saved["storedOnly"] ?: false))
    val state = current.asStateFlow()
    private val jobs = mutableMapOf<Work, Job>()
    private var pendingToken: String? = null
    private var shareRevision = 0
    private val history = ArrayDeque<Scenario>()
    private val future = ArrayDeque<Scenario>()
    private var camera: Viewport? = null

    init {
        load()
    }

    private fun cancel(vararg tasks: Work) {
        tasks.forEach { jobs.remove(it)?.cancel() }
        current.update { it.copy(busy = it.busy - tasks.toSet(), issues = it.issues - tasks.toSet()) }
    }

    private fun launch(work: Work, block: suspend () -> Unit) {
        cancel(work)
        current.update { it.copy(busy = it.busy + work) }
        val job = viewModelScope.launch(start = CoroutineStart.LAZY) {
            try {
                block()
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (ex: Exception) {
                current.update {
                    it.copy(
                        issues = it.issues + (work to failureText(ex)),
                        online = if (ex is IOException && ex !is OfflineOnly && work in setOf(Work.Load, Work.Compare)) false else it.online,
                    )
                }
            } finally {
                if (jobs[work] === coroutineContext.job) {
                    current.update { it.copy(busy = it.busy - work) }
                    jobs.remove(work)
                }
            }
        }
        jobs[work] = job
        job.start()
    }

    private fun load() = launch(Work.Load) {
        val previous = safely { repo.lastWalk() }
        val choices = if (previous != null) {
            Triple(previous.catalog, previous.study, Origin.Cache)
        } else {
            safely { repo.demo() }?.let { Triple(it.first, it.second, Origin.Example) }
        }
        choices?.let { (areas, study, source) ->
            current.update { it.copy(locations = areas) }
            setStudy(study, source, preserveProgress = source == Origin.Cache)
            drawMap()
            overlays()
        }
        refreshOwners()
        if (!current.value.storedOnly && mayConnect()) connect(initial = true)
    }

    private suspend fun connect(initial: Boolean) {
        val live = repo.catalog(current.value.area?.areaId ?: DEMO_AREA_ID)
        val area = live.data.areas.first()
        val previous = current.value
        if (previous.study != null &&
            (previous.study.meta.datasetVersion != live.meta.datasetVersion ||
                previous.study.meta.modelVersion != live.meta.modelVersion)
        ) {
            if (previous.origin != Origin.Example) throw VersionMismatch()
        }
        val retained = previous.scenario?.takeIf { it.matches(area) }
        clearOverlays()
        current.update {
            it.copy(locations = live, scenario = retained ?: area.initialScenario(), online = true)
        }
        drawMap()
        if (current.value.locator != null) loadDirectory()
        val incoming = pendingToken
        when {
            incoming != null -> {
                pendingToken = null
                resolve(incoming)
            }
            previous.shared || (initial && previous.origin == Origin.Cache) -> {
                overlays()
                if (!previous.shared && previous.winter == null) calculateWinter()
            }
            else -> calculate()
        }
    }

    fun reconnect() {
        if (!mayConnect()) {
            note("Allow local network access to reach your computer.")
            return
        }
        saved["storedOnly"] = false
        current.update { it.copy(storedOnly = false, issues = emptyMap()) }
        launch(Work.Load) { connect(initial = false) }
    }

    fun offline() {
        closeLocator()
        cancel(Work.Load, Work.Compare, Work.Shadow, Work.Point, Work.Places, Work.Grid, Work.Lens, Work.Map, Work.Winter)
        pendingToken = null
        saved["storedOnly"] = true
        current.update {
            it.copy(storedOnly = true, online = false, origin = if (it.origin == Origin.Live) Origin.Cache else it.origin)
        }
        drawMap()
        overlays()
    }

    fun disconnected() {
        if (!current.value.online) return
        current.update { it.copy(online = false, origin = if (it.origin == Origin.Live) Origin.Cache else it.origin) }
    }

    fun openLocator(acrossCity: Boolean = false) {
        val area = current.value.area ?: return
        val pin = CityPin(area.center, area.name)
        val picker = DelhiSelection(
            pin, target = if (acrossCity) Target.Finish else Target.Inspect,
            speedMps = current.value.walk?.speedMps ?: 1.35,
        )
        current.update { it.copy(locator = picker) }
        loadDirectory()
    }

    fun closeLocator() {
        cancel(Work.Directory, Work.Area, Work.Preview)
        current.update { it.copy(locator = null) }
    }

    fun loadDirectory() {
        if (!current.value.available || current.value.directory != null) return
        launch(Work.Directory) {
            val index = repo.api.delhi()
            if (index.data.version != index.meta.datasetVersion) throw VersionMismatch()
            currentCoroutineContext().ensureActive()
            current.update { it.copy(directory = index.data) }
        }
    }

    fun updateLocator(selection: DelhiSelection) {
        if (current.value.locator == null) return
        cancel(Work.Area, Work.Preview)
        current.update { it.copy(locator = selection) }
    }

    fun pickCityPin(pin: CityPin) {
        val selection = current.value.locator ?: return
        val city = current.value.directory ?: return
        if (!city.contains(pin.point)) {
            updateLocator(selection.copy(error = "Choose a point inside the Delhi NCT outline."))
        } else updateLocator(selection.pick(pin))
    }

    fun previewCityWalk() {
        val request = current.value.locator?.request() ?: return
        val city = current.value.directory ?: return
        if (!current.value.available || !city.contains(request.origin) || !city.contains(request.destination)) return
        launch(Work.Preview) {
            val response = repo.api.cityWalk(request)
            currentCoroutineContext().ensureActive()
            if (response.meta.datasetVersion != city.version) throw VersionMismatch()
            current.update { state ->
                val picker = state.locator
                if (picker?.request() != request) state
                else state.copy(locator = picker.copy(preview = response.data, error = null))
            }
        }
    }

    fun openNeighbourhood() {
        val point = current.value.locator?.origin?.point ?: return
        if (!current.value.available || current.value.directory?.contains(point) != true) return
        launch(Work.Area) {
            // Preserve the current study and map until the replacement catalogue has been validated.
            val catalog = repo.catalog(point.delhiAreaId())
            currentCoroutineContext().ensureActive()
            val area = catalog.data.areas.single()
            switchCatalog(catalog)
            requestTab(Tab.Explore)
            drawMap()
            calculate()
            // Use the service's outdoor study point. A tapped roof cannot support a winter study.
            inspect(area.inspection)
        }
    }

    private fun switchCatalog(catalog: Envelope<Areas>) {
        cancel(Work.Load, Work.Map, Work.Compare, Work.Winter, Work.Lens, Work.Directory, Work.Preview)
        clearOverlays()
        clearHistory()
        clearOutgoing()
        saved.remove<Int>("step")
        saved.remove<String>("focus")
        saved.remove<String>("routeId")
        camera = null
        val area = catalog.data.areas.single()
        current.update {
            it.copy(
                locations = catalog, scenario = area.initialScenario(), study = null, origin = Origin.Live,
                geography = it.geography?.takeIf { map -> map.version == area.datasetVersion },
                locator = null, progress = 0, focus = null, target = Target.Inspect, winterPanel = false,
                reading = null, resetKey = it.resetKey + 1, cameraRevision = it.cameraRevision + 1,
                zoomRoute = true, notice = null, showShadow = true, heat = Heat.Direct, overlay = true, longest = false,
            )
        }
    }

    private fun drawMap() {
        val area = current.value.area ?: return
        if (current.value.geography?.version == area.datasetVersion || Work.Map in current.value.busy) return
        launch(Work.Map) {
            val map = repo.geography(area, current.value.available)
            currentCoroutineContext().ensureActive()
            current.update { if (it.area?.datasetVersion == map.version) it.copy(geography = map) else it }
        }
    }

    private fun setStudy(study: Study, source: Origin, preserveProgress: Boolean = false) {
        val focus = if (preserveProgress) saved.get<String>("focus")?.let { name ->
            Preference.entries.find { it.name == name }
        } else null
        val position = if (preserveProgress && study.comparison.route(focus ?: study.comparison.recommended).id ==
            saved.get<String>("routeId")) saved.get<Int>("step") ?: 0 else 0
        camera = null
        current.update {
            it.copy(
                study = study, scenario = study.scene, origin = source, progress = position, focus = focus,
                heat = Heat.forLayer(study.scene.layer) ?: it.heat,
                cameraRevision = it.cameraRevision + 1,
                zoomRoute = study.sharedId == null,
                target = Target.Inspect,
                outgoing = null,
            )
        }
    }

    private suspend fun persist(study: Study) {
        val catalog = current.value.locations ?: return
        if (safely { repo.rememberWalk(catalog, study) } == null) {
            note("This phone could not store the walk. Keep the app open to view this result.")
        }
    }

    fun calculateWinter(delayMs: Long = 0) {
        val state = current.value
        val scene = state.scenario ?: return
        val settings = scene.winter ?: return
        val comparison = state.comparison ?: return
        if (!state.available || state.shared) return
        launch(Work.Winter) {
            delay(delayMs)
            val result = repo.api.winterverse(WinterRequest(scene.walk, scene.point, settings))
            currentCoroutineContext().ensureActive()
            if (result.meta.datasetVersion != scene.walk.datasetVersion ||
                result.meta.modelVersion != state.locations?.meta?.modelVersion ||
                !result.data.matches(scene, comparison)
            ) throw VersionMismatch()
            val latest = current.value
            val stored = latest.study ?: return@launch
            if (latest.scenario != scene || latest.shared || latest.comparison != comparison) return@launch
            val complete = stored.copy(scene = scene, winterverse = result.data, winterMeta = result.meta)
            current.update { it.copy(study = complete) }
            persist(complete)
        }
    }

    fun calculate(delayMs: Long = 0) {
        val scene = current.value.scenario ?: return
        if (current.value.shared) return
        cancel(Work.Winter)
        if (current.value.area?.canRoute == false) {
            overlays(delayMs)
            return
        }
        launch(Work.Compare) {
            delay(delayMs)
            if (!current.value.available) throw OfflineOnly()
            val response = repo.api.compare(scene.walk)
            currentCoroutineContext().ensureActive()
            if (response.meta.datasetVersion != scene.walk.datasetVersion ||
                response.meta.modelVersion != current.value.locations?.meta?.modelVersion
            ) throw VersionMismatch()
            val latest = current.value.scenario?.takeIf { it.walk == scene.walk } ?: return@launch
            val study = Study(latest, response.data, response.meta)
            setStudy(study, Origin.Live)
            persist(study)
            calculateWinter()
        }
        overlays(delayMs)
    }

    fun editCopy(now: Boolean = false) {
        val source = current.value.scenario ?: return
        current.update { it.copy(study = it.study?.copy(sharedId = null), notice = "Editing a copy. The shared walk is unchanged.") }
        if (now) {
            val date = OffsetDateTime.now(ZoneId.of(source.walk.zone))
            change(source.walk.at(date.toLocalTime().toSecondOfDay() / 60, date.toLocalDate()), 0)
        }
    }

    fun change(
        walk: Walk, delayMs: Long = 320, selection: Selection? = null,
        settings: WinterInputs? = current.value.scenario?.winter,
    ) {
        val scene = current.value.scenario ?: return
        if (current.value.shared) {
            note("Choose Edit a copy to change this read-only walk.")
            return
        }
        val updated = scene.copy(
            walk = walk,
            lens = selection ?: scene.lens?.takeIf { it.candidate.time == walk.departure },
            layer = if (selection != null) "twin" else scene.layer,
            winter = settings ?: WinterInputs(),
        )
        if (updated != scene) {
            if (history.size == 16) history.removeFirst()
            history.addLast(scene)
            future.clear()
        }
        applyScene(scene, updated, delayMs)
    }

    private fun applyScene(scene: Scenario, updated: Scenario, delayMs: Long) {
        cancel(Work.Compare, Work.Winter)
        val changeTime = scene.walk.scene() != updated.walk.scene()
        if (changeTime) clearOverlays()
        current.update {
            it.copy(
                scenario = updated, progress = 0, focus = null, outgoing = null,
                canUndo = history.isNotEmpty(), canRedo = future.isNotEmpty(),
            )
        }
        if (scene.walk == updated.walk && current.value.comparison != null) calculateWinter(delayMs)
        else calculate(delayMs)
        if (changeTime && current.value.tab != Tab.Thermal) inspect(updated.point, delayMs)
    }

    fun undo(redo: Boolean = false) {
        val state = current.value
        val currentScene = state.scenario ?: return
        if (state.shared || !state.available) return
        val previous = (if (redo) future else history).removeLastOrNull() ?: return
        (if (redo) history else future).addLast(currentScene)
        applyScene(currentScene, previous, 0)
    }

    private fun clearHistory() {
        history.clear()
        future.clear()
        current.update { it.copy(canUndo = false, canRedo = false) }
    }

    fun focus(pref: Preference) {
        val state = current.value
        val walk = state.walk ?: return
        if (!state.shared && state.available && walk.preference != pref) {
            change(walk.copy(preference = pref), 0)
            return
        }
        current.update { it.copy(focus = pref, progress = 0) }
        saved["focus"] = pref.name
        progress(0)
    }

    fun progress(step: Int) {
        val route = current.value.route ?: return
        val bounded = step.coerceIn(0, route.steps().size)
        saved["step"] = bounded
        saved["routeId"] = route.id
        current.update { it.copy(progress = bounded) }
    }

    fun target(value: Target) = current.update { it.copy(target = value) }

    fun tap(point: Coord) {
        val area = current.value.area ?: return
        val scene = current.value.scenario ?: return
        if (!area.contains(point)) {
            note("Outside the mapped area. Tap a point inside ${area.name}.")
            return
        }
        when (current.value.target) {
            Target.Start -> change(scene.walk.copy(origin = point))
            Target.Finish -> change(scene.walk.copy(destination = point))
            Target.Inspect -> inspect(point)
        }
        target(Target.Inspect)
    }

    fun goTo(spot: Spot) {
        val walk = current.value.walk ?: return
        if (current.value.shared) editCopy()
        change(walk.copy(destination = spot.point), 0)
        requestTab(Tab.Route)
    }

    private fun clearOverlays() {
        cancel(Work.Point, Work.Grid, Work.Places, Work.Shadow)
        current.update { it.copy(shadows = null, point = null, grid = null, discovery = null) }
    }

    private suspend inline fun <reified T> exampleOverlay(name: String, meta: Meta): Display<Envelope<T>> {
        val example = repo.cache.fixture<Envelope<T>>("fixtures/$name.json")
        if (example.meta.datasetVersion != meta.datasetVersion || example.meta.modelVersion != meta.modelVersion) {
            throw VersionMismatch()
        }
        return Display(example, Origin.Example)
    }

    private fun overlays(delayMs: Long = 0) {
        val state = current.value
        val scene = state.walk?.scene() ?: return
        val meta = state.locations?.meta ?: return
        val useExample = !state.available && scene.areaId == DEMO_AREA_ID && scene == state.area?.demo?.scene()
        if (state.showShadow && state.shadows == null) launch(Work.Shadow) {
            delay(delayMs)
            val result = if (useExample) exampleOverlay<Shadows>("shadows", meta)
            else repo.overlay(cacheSlot(scene.areaId, "shadow"), scene, meta, state.available, repo.api::shadows)
            current.update { it.copy(shadows = result) }
        }
        if (state.tab == Tab.Thermal) {
            if (state.grid == null && state.overlay) launch(Work.Grid) {
                delay(delayMs)
                val result = if (useExample) exampleOverlay<Grid>("thermal", meta)
                else repo.overlay(cacheSlot(scene.areaId, "grid"), GridRequest(scene, 16), meta, state.available, repo.api::grid)
                current.update { it.copy(grid = result) }
            }
            if (state.discovery == null) launch(Work.Places) {
                delay(delayMs)
                val request = DiscoverRequest(scene, if (state.longest) "daily" else "next")
                val result = if (useExample && !state.longest) exampleOverlay<Discovery>("discover", meta)
                else repo.overlay(cacheSlot(scene.areaId, "places"), request, meta, state.available, repo.api::discover)
                current.update { it.copy(discovery = result) }
            }
            if (state.point == null) state.scenario?.point?.let { inspect(it, delayMs) }
        }
    }

    fun inspect(point: Coord, delayMs: Long = 0) {
        val state = current.value
        val input = PointRequest(state.walk?.scene() ?: return, point)
        val meta = state.locations?.meta ?: return
        current.update { it.copy(point = null) }
        launch(Work.Point) {
            delay(delayMs)
            val result = if (!state.available && input.scene.areaId == DEMO_AREA_ID &&
                input.scene == state.area?.demo?.scene() && input.point == state.area?.inspection) {
                exampleOverlay<PointResult>("point", meta)
            } else repo.overlay(cacheSlot(input.scene.areaId, "point"), input, meta, state.available, repo.api::point)
            val changed = !state.shared && state.scenario?.point != point && state.available
            current.update { latest ->
                latest.copy(
                    point = result,
                    scenario = if (changed) latest.scenario?.copy(point = point) else latest.scenario,
                )
            }
            if (changed) calculateWinter()
        }
    }

    fun setHeat(heat: Heat) = current.update { it.copy(heat = heat) }
    fun setOverlay(visible: Boolean) {
        current.update { it.copy(overlay = visible) }
        if (visible) overlays()
    }

    fun setShadow(visible: Boolean) {
        current.update { it.copy(showShadow = visible) }
        if (visible) overlays()
    }

    fun sortDaily(longest: Boolean) {
        current.update { it.copy(longest = longest, discovery = null) }
        overlays()
    }

    fun estimate(input: LensInput) {
        clearReading()
        launch(Work.Lens) {
            if (!current.value.available) throw OfflineOnly()
            val result = repo.api.estimate(input)
            current.update { it.copy(reading = Reading(input, result)) }
        }
    }

    fun clearReading() {
        cancel(Work.Lens)
        current.update { it.copy(reading = null) }
    }

    fun openCandidate(candidate: Candidate) {
        val reading = current.value.reading ?: return
        val scenario = current.value.scenario ?: return
        if (current.value.shared) editCopy()
        val choice = Selection(reading.input, candidate)
        showWinter(false)
        change(scenario.walk.copy(departure = candidate.time), 0, choice)
        if (reading.result.data.inArea) inspect(choice.input.location)
        requestTab(Tab.Explore)
    }

    fun snapshot(): Scenario? {
        val state = current.value
        val scene = state.scenario ?: return null
        val layer = when (state.tab) {
            Tab.Explore -> if (scene.lens == null) "explore" else "twin"
            Tab.Route -> "route"
            Tab.Thermal -> state.heat.key
            Tab.Lens -> if (scene.lens != null) "twin" else "lens"
        }
        return scene.copy(
            layer = layer,
            walk = scene.walk,
            camera = camera ?: scene.camera,
        )
    }

    fun rememberCamera(position: Viewport) { camera = position }

    fun clearOutgoing() {
        shareRevision++
        current.update { it.copy(outgoing = null) }
    }
    fun createShare(scene: Scenario, includeLocation: Boolean, includeMapCenter: Boolean) {
        if (Work.Share in current.value.busy) return
        val revision = ++shareRevision
        launch(Work.Share) {
            if (!current.value.available) throw OfflineOnly()
            val approved = scene.approved(requireNotNull(current.value.area), includeLocation, includeMapCenter)
            try {
                val result = repo.saveAndShare(approved, includeLocation || includeMapCenter)
                if (shareCode(result.url, BuildConfig.SHARE_HOST) != result.token) throw InvalidLink()
                if (revision == shareRevision) current.update { it.copy(outgoing = result) }
            } finally {
                refreshOwners()
            }
        }
    }

    fun forget(owner: Owner, delete: Boolean) {
        if (Work.Share in current.value.busy) return
        launch(Work.Share) {
            if (!current.value.available) throw OfflineOnly()
            repo.remove(owner, delete)
            clearOutgoing()
            refreshOwners()
        }
    }

    private suspend fun refreshOwners() {
        val records = safely { repo.cache.owners() } ?: return
        current.update { it.copy(owners = records) }
    }

    fun openCode(value: String, manual: Boolean = false): Boolean {
        val token = shareCode(value, BuildConfig.SHARE_HOST, manual)
        if (token == null) {
            note(failureText(InvalidLink()))
            return false
        }
        if (current.value.available) resolve(token) else {
            pendingToken = token
            if (current.value.storedOnly || !mayConnect()) note("Reconnect to open the shared snapshot.")
            else if (Work.Load !in current.value.busy) reconnect()
        }
        return true
    }

    private fun resolve(token: String) = launch(Work.Share) {
        val response = repo.api.resolve(Token(token))
        val snapshot = response.data
        val areaId = snapshot.scenario.walk.areaId
        val catalog = current.value.locations?.takeIf { it.data.areas.singleOrNull()?.areaId == areaId }
            ?: repo.catalog(areaId)
        currentCoroutineContext().ensureActive()
        if (!snapshot.compatible(catalog.data.areas.first(), catalog.meta)) throw VersionMismatch()
        cancel(Work.Area)
        switchCatalog(catalog)
        val study = Study(snapshot.scenario, snapshot.comparison, response.meta, snapshot.id, snapshot.winterverse, response.meta, snapshot.createdAt)
        setStudy(study, Origin.Live)
        drawMap()
        requestTab(
            when (snapshot.scenario.layer) {
                "route" -> Tab.Route
                "lens" -> Tab.Lens
                "explore", "twin" -> Tab.Explore
                else -> Tab.Thermal
            },
        )
        note("Opened the read-only snapshot. Its saved walk has not been recalculated.")
        overlays()
        persist(study)
    }

    fun restoreLast() {
        val study = current.value.study ?: return
        cancel(Work.Compare, Work.Winter)
        clearOverlays()
        setStudy(study, current.value.origin, preserveProgress = true)
        overlays()
    }

    fun reset(erase: Boolean = false) {
        closeLocator()
        cancel(Work.Load, Work.Compare, Work.Lens, Work.Map, Work.Winter)
        clearHistory()
        clearOverlays()
        pendingToken = null
        saved.remove<Int>("step")
        saved.remove<String>("focus")
        saved.remove<String>("routeId")
        current.update {
            it.copy(
                issues = emptyMap(), reading = null, resetKey = it.resetKey + 1, winterPanel = false,
                directory = if (erase) null else it.directory,
                geography = if (it.area?.areaId == DEMO_AREA_ID) it.geography else null,
                heat = Heat.Direct, longest = false, overlay = true, showShadow = true, notice = null,
            )
        }
        requestTab(Tab.Explore)
        launch(Work.Load) {
            if (erase) {
                repo.cache.clear()
                current.update { it.copy(online = false) }
            }
            val demo = safely { repo.demo() }
            if (demo != null) {
                current.update { it.copy(locations = demo.first) }
                setStudy(demo.second, Origin.Example)
                if (!erase) safely { repo.cache.write("latest-is-delhi", false) }
                drawMap()
            } else {
                val area = current.value.area ?: throw OfflineOnly()
                current.update { it.copy(study = null, scenario = area.initialScenario()) }
            }
            if (!current.value.storedOnly && !erase && mayConnect()) {
                if (!current.value.online) overlays()
                connect(initial = false)
            }
            else {
                drawMap()
                overlays()
            }
            if (erase) note("Cleared saved walks and overlays. Revocation keys are kept separately.")
        }
    }

    fun tab(tab: Tab) {
        current.update { it.copy(tab = tab, requestTab = null, target = Target.Inspect) }
        if (tab == Tab.Thermal) overlays()
    }

    fun requestTab(tab: Tab) = current.update { it.copy(requestTab = tab) }
    fun showWinter(show: Boolean) {
        current.update { it.copy(winterPanel = show) }
        if (show && current.value.tab != Tab.Explore) requestTab(Tab.Explore)
    }
    fun lensReference() = repo.cache.asset("lens-reference.json").let { wire.decodeFromString<LensInput>(it) }
    fun note(message: String?) = current.update { it.copy(notice = message) }
    fun dismiss(work: Work) = current.update { it.copy(issues = it.issues - work) }
}
