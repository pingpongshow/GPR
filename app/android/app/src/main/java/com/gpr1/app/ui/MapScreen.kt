package com.gpr1.app.ui

import android.content.Context
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.DeleteSweep
import androidx.compose.material.icons.filled.ExpandLess
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material.icons.filled.MyLocation
import androidx.compose.material.icons.filled.Satellite
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SmallFloatingActionButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.gpr1.app.R
import com.gpr1.app.core.Enums
import com.gpr1.app.core.Nav
import com.gpr1.app.core.NavConfig
import com.gpr1.app.core.NtripState
import com.gpr1.app.session.DeviceSession
import com.gpr1.app.session.MarkEntry
import com.gpr1.app.session.TrackPoint
import org.osmdroid.tileprovider.tilesource.TileSourceFactory
import org.osmdroid.util.GeoPoint
import org.osmdroid.views.MapView
import org.osmdroid.views.overlay.Marker
import org.osmdroid.views.overlay.Polygon
import org.osmdroid.views.overlay.Polyline
import kotlin.math.max

@Composable
fun MapScreen(session: DeviceSession, onOpenNtrip: () -> Unit) {
    val track by session.track.collectAsStateWithLifecycle()
    val marks by session.marks.collectAsStateWithLifecycle()
    val nav by session.nav.collectAsStateWithLifecycle()
    val status by session.status.collectAsStateWithLifecycle()
    val ntrip by session.ntripStats.collectAsStateWithLifecycle()
    val navConfig by session.navConfig.collectAsStateWithLifecycle()
    val link by session.link.collectAsStateWithLifecycle()
    var follow by rememberSaveable { mutableStateOf(true) }
    var showSetup by rememberSaveable { mutableStateOf(false) }

    Column(Modifier.fillMaxSize()) {
        Box(
            Modifier
                .weight(1f)
                .fillMaxWidth(),
        ) {
            OsmMap(track, marks, nav, follow, Modifier.fillMaxSize())
            Card(
                Modifier
                    .align(Alignment.TopStart)
                    .padding(8.dp),
            ) {
                Column(Modifier.padding(horizontal = 12.dp, vertical = 8.dp)) {
                    val n = nav
                    val fixLabel = Enums.gnssFix(n?.fix ?: status?.gnssFix ?: 0)
                    Text("$fixLabel · ${status?.gnssSats ?: 0} satellites", style = MaterialTheme.typography.labelLarge)
                    if (n != null && n.hasPosition) {
                        Text(fmt("%.7f, %.7f  h %.2f m", n.lat, n.lon, n.heightM), style = MaterialTheme.typography.bodySmall)
                        Text(
                            fmt("±%.3f m horiz · ±%.3f m vert", n.hAccMm / 1000.0, n.vAccMm / 1000.0),
                            style = MaterialTheme.typography.bodySmall,
                        )
                        Text(
                            fmt("%.2f m/s · heading %.1f° · along %.2f m", n.speedMms / 1000.0, n.headingCdeg / 100.0, n.alongTrackMm / 1000.0),
                            style = MaterialTheme.typography.bodySmall,
                        )
                    }
                    Text(
                        when (ntrip.state) {
                            NtripState.IDLE -> "NTRIP off"
                            NtripState.STREAMING -> fmt("NTRIP %.0f B/s", ntrip.bytesPerSecond)
                            else -> "NTRIP connecting…"
                        },
                        style = MaterialTheme.typography.bodySmall,
                    )
                }
            }
            Column(
                Modifier
                    .align(Alignment.TopEnd)
                    .padding(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                SmallFloatingActionButton(onClick = { follow = !follow }) {
                    Icon(
                        Icons.Filled.MyLocation,
                        contentDescription = "Follow position",
                        tint = if (follow) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                SmallFloatingActionButton(onClick = onOpenNtrip) {
                    Icon(Icons.Filled.Satellite, contentDescription = "Positioning / NTRIP")
                }
                SmallFloatingActionButton(onClick = { session.clearTrack() }) {
                    Icon(Icons.Filled.DeleteSweep, contentDescription = "Clear track")
                }
            }
        }
        NavSetup(
            expanded = showSetup,
            onToggle = { showSetup = !showSetup },
            config = navConfig,
            connected = link.connected,
            onSend = session::setNav,
        )
    }
}

@Composable
private fun NavSetup(
    expanded: Boolean,
    onToggle: () -> Unit,
    config: NavConfig,
    connected: Boolean,
    onSend: (NavConfig) -> Unit,
) {
    var draft by remember(config) { mutableStateOf(config) }
    Card(
        Modifier
            .fillMaxWidth()
            .padding(8.dp),
    ) {
        Column(Modifier.padding(horizontal = 12.dp, vertical = 4.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Lever arm and wheel", style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f))
                IconButton(onClick = onToggle) {
                    Icon(if (expanded) Icons.Filled.ExpandMore else Icons.Filled.ExpandLess, contentDescription = null)
                }
            }
            if (expanded) {
                Column(
                    Modifier.verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Text(
                        "GNSS antenna phase centre relative to the radar footprint, body frame (x forward, y right, z down).",
                        style = MaterialTheme.typography.bodySmall,
                    )
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        IntField("X", draft.leverXMm, { draft = draft.copy(leverXMm = it) }, Modifier.weight(1f), -5000..5000, suffix = "mm")
                        IntField("Y", draft.leverYMm, { draft = draft.copy(leverYMm = it) }, Modifier.weight(1f), -5000..5000, suffix = "mm")
                        IntField("Z", draft.leverZMm, { draft = draft.copy(leverZMm = it) }, Modifier.weight(1f), -5000..5000, suffix = "mm")
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        IntField(
                            "Wheel counts per metre", draft.wheelCountsPerM, { draft = draft.copy(wheelCountsPerM = it) },
                            Modifier.weight(1f), 0..65535,
                        )
                        IntField("IMU mount code", draft.imuMount, { draft = draft.copy(imuMount = it) }, Modifier.weight(1f), 0..255)
                    }
                    Button(onClick = { onSend(draft) }, enabled = connected, modifier = Modifier.padding(bottom = 8.dp)) {
                        Text("Send SET_NAV")
                    }
                }
            }
        }
    }
}

@Composable
private fun OsmMap(track: List<TrackPoint>, marks: List<MarkEntry>, nav: Nav?, follow: Boolean, modifier: Modifier) {
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val holder = remember { MapHolder(context) }
    DisposableEffect(lifecycle, holder) {
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_RESUME -> holder.map.onResume()
                Lifecycle.Event.ON_PAUSE -> holder.map.onPause()
                else -> Unit
            }
        }
        lifecycle.addObserver(observer)
        onDispose {
            lifecycle.removeObserver(observer)
            holder.map.onDetach()
        }
    }
    AndroidView(factory = { holder.map }, modifier = modifier, update = { holder.update(track, marks, nav, follow) })
}

/** Owns the MapView and its overlays; updates are incremental so 20 Hz NAV stays cheap. */
private class MapHolder(context: Context) {
    val map = MapView(context).apply {
        setTileSource(TileSourceFactory.MAPNIK)
        setMultiTouchControls(true)
        isTilesScaledToDpi = true
        controller.setZoom(18.0)
    }
    private val trackLine = Polyline(map).apply {
        outlinePaint.color = 0xFFFFB74D.toInt()
        outlinePaint.strokeWidth = 8f
    }
    private val accuracy = Polygon(map).apply {
        fillPaint.color = 0x331E88E5
        outlinePaint.color = 0xFF1E88E5.toInt()
        outlinePaint.strokeWidth = 2f
    }
    private val position = Marker(map).apply {
        setAnchor(Marker.ANCHOR_CENTER, Marker.ANCHOR_CENTER)
        icon = ContextCompat.getDrawable(context, R.drawable.ic_position)
        title = "Radar footprint"
    }
    private val markOverlays = ArrayList<Marker>()
    private var lastTrack: List<TrackPoint>? = null
    private var centered = false

    init {
        map.overlays.add(trackLine)
        map.overlays.add(accuracy)
    }

    fun update(track: List<TrackPoint>, marks: List<MarkEntry>, nav: Nav?, follow: Boolean) {
        if (track !== lastTrack) {
            trackLine.setPoints(track.map { GeoPoint(it.lat, it.lon) })
            lastTrack = track
        }
        syncMarks(marks)
        if (nav != null && nav.hasPosition) {
            val p = GeoPoint(nav.lat, nav.lon)
            accuracy.setPoints(Polygon.pointsAsCircle(p, max(nav.hAccMm / 1000.0, 0.02)))
            position.position = p
            if (!map.overlays.contains(position)) map.overlays.add(position)
            if (follow || !centered) {
                map.controller.setCenter(p)
                centered = true
            }
        }
        map.invalidate()
    }

    private fun syncMarks(marks: List<MarkEntry>) {
        val placed = marks.filter { it.lat != null && it.lon != null }
        if (placed.size == markOverlays.size) return
        map.overlays.removeAll(markOverlays.toSet())
        markOverlays.clear()
        placed.forEachIndexed { i, m ->
            val marker = Marker(map).apply {
                position = GeoPoint(m.lat ?: 0.0, m.lon ?: 0.0)
                setAnchor(Marker.ANCHOR_CENTER, Marker.ANCHOR_BOTTOM)
                title = "Mark ${i + 1} · trace ${m.traceIdx}"
            }
            markOverlays.add(marker)
        }
        map.overlays.addAll(markOverlays)
    }
}
