package dev.helios.walk.ui

import android.net.ConnectivityManager
import android.net.Network
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.ScrollState
import androidx.compose.foundation.background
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
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.SecureFlagPolicy
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import dev.helios.walk.LAN_PERMISSION
import dev.helios.walk.R
import dev.helios.walk.data.Origin
import dev.helios.walk.domain.*
import dev.helios.walk.permitsApi

private enum class Sheet { Info, Share, Receive }

private fun Modifier.scrollCue(scroll: ScrollState) = drawWithCache {
    val fadeHeight = 20.dp.toPx().coerceAtMost(size.height)
    val top = size.height - fadeHeight
    val fade = Brush.verticalGradient(listOf(Panel.copy(alpha = 0f), Panel), startY = top, endY = size.height)
    onDrawWithContent {
        drawContent()
        if (scroll.canScrollForward) {
            drawRect(fade, topLeft = Offset(0f, top), size = Size(size.width, fadeHeight))
        }
        if (scroll.maxValue > 0 && scroll.maxValue < Int.MAX_VALUE) {
            val track = (size.height - 28.dp.toPx()).coerceAtLeast(0f)
            val thumb = (track * size.height / (size.height + scroll.maxValue)).coerceAtLeast(18.dp.toPx()).coerceAtMost(track)
            val y = 14.dp.toPx() + (track - thumb) * scroll.value / scroll.maxValue
            drawRect(Muted.copy(alpha = .55f), Offset(size.width - 5.dp.toPx(), y), Size(2.dp.toPx(), thumb))
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Shell(studio: Studio) {
    val state by studio.state.collectAsStateWithLifecycle()
    val nav = rememberNavController()
    val entry by nav.currentBackStackEntryAsState()
    val tab = Tab.entries.firstOrNull { it.name == entry?.destination?.route } ?: Tab.Explore
    val context = LocalContext.current
    val notices = remember { SnackbarHostState() }
    var sheet by rememberSaveable { mutableStateOf<Sheet?>(null) }
    var showScanner by rememberSaveable { mutableStateOf(false) }
    val network = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) studio.reconnect() else studio.note("Local access denied. You can still view the offline demo.")
    }
    val connect: () -> Unit = {
        if (context.permitsApi()) studio.reconnect() else network.launch(LAN_PERMISSION)
    }
    fun navigate(destination: Tab) {
        if (tab != destination) {
            nav.navigate(destination.name) {
                popUpTo(Tab.Explore.name) { saveState = true }
                launchSingleTop = true
                restoreState = true
            }
        }
        studio.tab(destination)
    }

    LaunchedEffect(state.requestTab) { state.requestTab?.let { navigate(it) } }
    LaunchedEffect(tab) { if (tab != state.tab && state.requestTab == null) studio.tab(tab) }
    LaunchedEffect(state.notice) {
        state.notice?.let {
            notices.showSnackbar(it, duration = SnackbarDuration.Short)
            studio.note(null)
        }
    }
    DisposableEffect(context) {
        val manager = context.getSystemService(ConnectivityManager::class.java)
        val observer = object : ConnectivityManager.NetworkCallback() {
            override fun onLost(network: Network) {
                if (manager.activeNetwork == null) studio.disconnected()
            }
        }
        manager.registerDefaultNetworkCallback(observer)
        onDispose { manager.unregisterNetworkCallback(observer) }
    }

    Scaffold(
        topBar = {
            Column(Modifier.background(Ink).statusBarsPadding()) {
                BoxWithConstraints(Modifier.fillMaxWidth()) {
                    val showMark = maxWidth >= 384.dp && LocalDensity.current.fontScale < 1.3f
                    Row(
                        Modifier.fillMaxWidth().heightIn(min = 60.dp).padding(start = 14.dp, end = 2.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        if (showMark) {
                            Image(painterResource(R.drawable.mark), null, Modifier.size(36.dp))
                            Spacer(Modifier.width(9.dp))
                        }
                        Column(Modifier.weight(1f)) {
                            Text(
                                "HELIOS", fontFamily = Heading, fontSize = 21.sp, fontWeight = FontWeight.Bold,
                                lineHeight = 24.sp, maxLines = 1,
                            )
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                                val origin = if (tab == Tab.Thermal) {
                                    state.grid?.takeIf { state.overlay }?.origin ?: state.discovery?.origin ?: state.origin
                                } else state.origin
                                val status = when {
                                    state.storedOnly -> "Offline"
                                    !state.available && Work.Load in state.busy -> "Connecting"
                                    !state.available -> "Offline"
                                    origin == Origin.Cache -> "Cached"
                                    origin == Origin.Example && state.study != null -> "Demo"
                                    state.locations?.meta?.source == "aws" -> "AWS"
                                    else -> "Local"
                                }
                                val accent = if (state.available && origin == Origin.Live) Mint else Gold
                                Dot(accent)
                                Text(status, color = accent, style = MaterialTheme.typography.bodySmall, maxLines = 1)
                                state.area?.let {
                                    Text(
                                        "· ${it.name}", Modifier.weight(1f), color = Muted,
                                        style = MaterialTheme.typography.bodySmall, maxLines = 1, overflow = TextOverflow.Ellipsis,
                                    )
                                }
                            }
                        }
                        Tool(Glyph.Search, "Search Delhi", color = Gold) { studio.openLocator() }
                        Tool(Glyph.Qr, "Open shared snapshot") { sheet = Sheet.Receive }
                        Tool(Glyph.Share, "Share this walk", color = Dawn) { sheet = Sheet.Share }
                        Tool(Glyph.Menu, "Settings and diagnostics") { sheet = Sheet.Info }
                    }
                }
                if (!state.available && Work.Load !in state.busy) {
                    Row(
                        Modifier.fillMaxWidth().background(Panel).padding(horizontal = 14.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        val info = state.study?.meta
                        Tiny(
                            if (info == null) "Connect to calculate your walk."
                            else {
                                val stamp = state.study?.sharedCreatedAt ?: info.generatedAt
                                "${state.studySource} may be stale\n${dated(stamp, info.zone)} IST"
                            },
                            Dawn, Modifier.weight(1f),
                        )
                        TextButton(onClick = connect) { Text(if (context.permitsApi()) "Retry" else "Connect") }
                    }
                }
                if (state.busy.isNotEmpty()) {
                    LinearProgressIndicator(Modifier.fillMaxWidth().height(2.dp))
                } else Spacer(Modifier.height(2.dp))
            }
        },
        bottomBar = {
            NavigationBar(containerColor = Ink, tonalElevation = 0.dp) {
                Tab.entries.forEach { target ->
                    NavigationBarItem(
                        selected = tab == target, onClick = { navigate(target) },
                        icon = { Mark(Glyph.valueOf(target.name)) },
                        label = { Text(target.title, style = MaterialTheme.typography.labelSmall) },
                        colors = NavigationBarItemDefaults.colors(
                            selectedIconColor = Gold, selectedTextColor = Dawn,
                            indicatorColor = MaterialTheme.colorScheme.primaryContainer,
                            unselectedIconColor = Muted, unselectedTextColor = Muted,
                        ),
                    )
                }
            }
        },
        snackbarHost = { SnackbarHost(notices) },
    ) { padding ->
        BoxWithConstraints(Modifier.padding(padding).fillMaxSize().imePadding()) {
            val mapVisible = tab != Tab.Lens && state.area != null
            val sideBySide = mapVisible && maxWidth > 600.dp && maxWidth > maxHeight
            val mapHeight = (maxHeight * .45f).coerceAtMost(415.dp)
            val mapWidth = if (sideBySide) maxWidth * .46f else maxWidth
            val mapTop = if (mapVisible && !sideBySide && maxHeight >= 365.dp) mapHeight else 0.dp
            if (mapVisible && (sideBySide || mapTop > 0.dp)) {
                key(state.area?.datasetVersion) {
                    CityMap(state, studio, Modifier.width(mapWidth).height(if (sideBySide) maxHeight else mapHeight))
                }
            }
            NavHost(
                navController = nav, startDestination = Tab.Explore.name,
                modifier = Modifier.fillMaxSize()
                    .padding(start = if (sideBySide) mapWidth else 0.dp, top = mapTop)
                    .clip(RoundedCornerShape(topStart = 18.dp, topEnd = 18.dp)).background(Panel),
            ) {
                Tab.entries.forEach { destination ->
                    composable(destination.name) {
                        key(state.resetKey) {
                            val scrolling = rememberScrollState()
                            LaunchedEffect(state.winterPanel, state.scenario?.lens?.candidate?.time) {
                                if (destination == Tab.Explore) scrolling.scrollTo(0)
                            }
                            LaunchedEffect(state.study?.sharedId) {
                                if (state.shared) scrolling.scrollTo(0)
                            }
                            Column(Modifier.fillMaxSize().scrollCue(scrolling).verticalScroll(scrolling)) {
                                if (mapVisible && !sideBySide && mapTop == 0.dp) {
                                    CityMap(state, studio, Modifier.fillMaxWidth().height(220.dp))
                                }
                                if (state.shared) SharedBanner(state, studio)
                                Issues(state, studio, connect)
                                if (state.scenario == null) {
                                    Section {
                                        Heading("Find a sunnier walk")
                                        Note("Connect to compare routes in the prepared neighbourhood.")
                                        if (Work.Load !in state.busy) Primary("Connect", onClick = connect)
                                    }
                                } else {
                                    when (destination) {
                                        Tab.Explore -> Explore(state, studio) { sheet = Sheet.Share }
                                        Tab.Route -> RoutePanel(state, studio)
                                        Tab.Lens -> LensPanel(state, studio) { sheet = Sheet.Share }
                                        Tab.Thermal -> ThermalPanel(state, studio)
                                    }
                                }
                                Spacer(Modifier.height(24.dp))
                            }
                        }
                    }
                }
            }
        }
    }

    if (state.locator != null) DelhiLocator(state, studio, connect)
    if (sheet != null) {
        val close: () -> Unit = { sheet = null; studio.clearOutgoing() }
        ModalBottomSheet(
            onDismissRequest = close, containerColor = Panel,
            properties = ModalBottomSheetProperties(
                securePolicy = if (sheet == Sheet.Info) SecureFlagPolicy.Inherit else SecureFlagPolicy.SecureOn,
            ),
            sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        ) {
            Column(Modifier.verticalScroll(rememberScrollState()).navigationBarsPadding().imePadding()) {
                when (sheet) {
                    Sheet.Info -> Settings(state, studio, connect, close)
                    Sheet.Share -> SharePanel(state, studio, close)
                    Sheet.Receive -> Receive(studio, close) { showScanner = true; close() }
                    null -> Unit
                }
            }
        }
    }
    if (showScanner) {
        CameraDialog(scan = true, close = { showScanner = false; sheet = Sheet.Receive }, onCode = { value ->
            showScanner = false
            if (!studio.openCode(value)) sheet = Sheet.Receive
        })
    }
}

@Composable
private fun SharedBanner(state: StudioState, studio: Studio) {
    Column(Modifier.fillMaxWidth().background(Raised).padding(horizontal = 16.dp, vertical = 8.dp)) {
        Text("Read-only snapshot", color = Mint, style = MaterialTheme.typography.titleSmall)
        state.study?.let {
            Tiny("${dated(it.sharedCreatedAt ?: it.meta.generatedAt, it.meta.zone)} IST · ${it.meta.datasetVersion}")
        }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            TextButton(onClick = { studio.editCopy() }) { Text("Edit a copy") }
            TextButton(onClick = { studio.editCopy(now = true) }, enabled = state.available) { Text("Recalculate for now") }
        }
    }
}

@Composable
private fun Issues(state: StudioState, studio: Studio, retry: () -> Unit) {
    val problem = state.issues.entries.firstOrNull { entry ->
        if (entry.key in setOf(Work.Directory, Work.Area, Work.Preview)) return@firstOrNull false
        entry.key !in setOf(Work.Point, Work.Grid, Work.Places, Work.Shadow, Work.Lens, Work.Winter) ||
            (state.tab == Tab.Thermal && entry.key != Work.Lens) ||
            (state.tab == Tab.Explore && entry.key in setOf(Work.Point, Work.Shadow))
    } ?: return
    if (!state.available && state.study != null && problem.key == Work.Load && problem.value.startsWith("Cannot reach")) return
    if (!state.available && problem.key in setOf(Work.Shadow, Work.Grid, Work.Places, Work.Point)) return
    Column(Modifier.padding(start = 16.dp, end = 16.dp, top = 12.dp).semantics { liveRegion = LiveRegionMode.Polite }) {
        Note(problem.value, Warning)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            if (problem.key !in setOf(Work.Share, Work.Lens)) {
                TextButton(onClick = retry) { Text("Retry") }
            }
            if (state.study != null && state.comparison == null) {
                TextButton(onClick = studio::restoreLast) { Text("Restore last walk") }
            }
            TextButton(onClick = { studio.dismiss(problem.key) }) { Text("Dismiss") }
        }
    }
}
