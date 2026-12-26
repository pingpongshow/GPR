@file:OptIn(ExperimentalMaterial3Api::class)

package com.gpr1.app.ui

import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Bluetooth
import androidx.compose.material.icons.filled.Build
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.LinkOff
import androidx.compose.material.icons.filled.Map
import androidx.compose.material.icons.filled.Memory
import androidx.compose.material.icons.filled.Waves
import androidx.compose.material.icons.filled.Sync
import androidx.compose.material.icons.filled.Tune
import androidx.compose.material.icons.filled.Wifi
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.gpr1.app.session.DeviceSession
import com.gpr1.app.session.LinkInfo
import com.gpr1.app.transport.LinkKind
import com.gpr1.app.transport.LinkState

private enum class Tab(val route: String, val label: String, val icon: ImageVector) {
    SCAN("scan", "Scan", Icons.Filled.Waves),
    SURVEY("survey", "Survey", Icons.Filled.Tune),
    MAP("map", "Map", Icons.Filled.Map),
    CALIBRATE("calibrate", "Calibrate", Icons.Filled.Build),
    DEVICE("device", "Device", Icons.Filled.Memory),
    PROJECTS("projects", "Projects", Icons.Filled.Folder),
}

private const val ROUTE_NTRIP = "ntrip"

@Composable
fun GprApp(session: DeviceSession = viewModel()) {
    val nav = rememberNavController()
    val backStack by nav.currentBackStackEntryAsState()
    val route = backStack?.destination?.route ?: Tab.SCAN.route
    val link by session.link.collectAsStateWithLifecycle()
    var showConnect by rememberSaveable { mutableStateOf(true) }
    val snackbar = remember { SnackbarHostState() }

    LaunchedEffect(session) {
        session.events.collect { snackbar.showSnackbar(it) }
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(if (route == ROUTE_NTRIP) "Positioning / NTRIP" else Tab.entries.firstOrNull { it.route == route }?.label ?: "GPR-1") },
                navigationIcon = {
                    if (route == ROUTE_NTRIP) {
                        IconButton(onClick = { nav.popBackStack() }) {
                            Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back")
                        }
                    }
                },
                actions = { LinkButton(link) { showConnect = true } },
            )
        },
        bottomBar = {
            NavigationBar {
                Tab.entries.forEach { tab ->
                    NavigationBarItem(
                        selected = route == tab.route,
                        onClick = { nav.navigateToTab(tab.route) },
                        icon = { Icon(tab.icon, contentDescription = tab.label) },
                        label = { Text(tab.label, maxLines = 1) },
                    )
                }
            }
        },
        snackbarHost = { SnackbarHost(snackbar) },
    ) { padding ->
        NavHost(nav, startDestination = Tab.SCAN.route, modifier = Modifier.padding(padding)) {
            composable(Tab.SCAN.route) { ScanScreen(session) }
            composable(Tab.SURVEY.route) { SurveyScreen(session) }
            composable(Tab.MAP.route) { MapScreen(session, onOpenNtrip = { nav.navigate(ROUTE_NTRIP) }) }
            composable(Tab.CALIBRATE.route) { CalibrateScreen(session) }
            composable(Tab.DEVICE.route) { DeviceScreen(session, onOpenNtrip = { nav.navigate(ROUTE_NTRIP) }) }
            composable(Tab.PROJECTS.route) { ProjectsScreen(session) }
            composable(ROUTE_NTRIP) { NtripScreen(session) }
        }
    }

    if (showConnect) {
        ConnectSheet(session, onDismiss = { showConnect = false })
    }
}

private fun NavHostController.navigateToTab(route: String) {
    navigate(route) {
        popUpTo(graph.findStartDestination().id) { saveState = true }
        launchSingleTop = true
        restoreState = true
    }
}

@Composable
private fun LinkButton(link: LinkInfo, onClick: () -> Unit) {
    val icon = when {
        link.kind == null -> Icons.Filled.LinkOff
        link.state == LinkState.Connecting || link.state is LinkState.Failed -> Icons.Filled.Sync
        link.kind == LinkKind.BLE -> Icons.Filled.Bluetooth
        else -> Icons.Filled.Wifi
    }
    val label = when (link.state) {
        LinkState.Connected -> link.peer
        LinkState.Connecting -> "Connecting…"
        is LinkState.Failed -> "Reconnecting…"
        LinkState.Disconnected -> "Connect"
    }
    TextButton(onClick = onClick) {
        Icon(icon, contentDescription = null)
        HSpace(6)
        Text(label, maxLines = 1)
    }
}
