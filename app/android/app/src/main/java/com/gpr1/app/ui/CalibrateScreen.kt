package com.gpr1.app.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.gpr1.app.core.CalResult
import com.gpr1.app.core.Enums
import com.gpr1.app.core.GprConfig
import com.gpr1.app.core.RfiMap
import com.gpr1.app.session.DeviceSession
import com.gpr1.app.ui.theme.StatusColors

private val CAL_HINTS = listOf(
    "Internal loop-back path: reference for phase and amplitude drift.",
    "Antenna pointed at open sky, away from objects: removes the direct coupling and sets time zero.",
    "Antenna on a flat metal plate: reference reflection for amplitude calibration.",
    "Receiver only, TX off: measures interference per frequency bin for RFI avoidance.",
    "Sets the receiver attenuation from the strongest return.",
)

@Composable
fun CalibrateScreen(session: DeviceSession) {
    val result by session.calResult.collectAsStateWithLifecycle()
    val rfi by session.rfiMap.collectAsStateWithLifecycle()
    val status by session.status.collectAsStateWithLifecycle()
    val config by session.config.collectAsStateWithLifecycle()
    val link by session.link.collectAsStateWithLifecycle()

    Column(
        Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        SectionCard("Calibration") {
            status?.let { Text("Radar: ${Enums.label(Enums.radarState, it.radarState)}", style = MaterialTheme.typography.bodyMedium) }
            Enums.calKind.forEachIndexed { kind, name ->
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        CAL_HINTS[kind],
                        style = MaterialTheme.typography.bodySmall,
                        modifier = Modifier
                            .weight(1f)
                            .padding(end = 8.dp),
                    )
                    FilledTonalButton(onClick = { session.calibrate(kind) }, enabled = link.connected) { Text(name) }
                }
            }
        }

        SectionCard("Last result") {
            val r = result
            if (r == null) Text("No calibration result yet.", style = MaterialTheme.typography.bodySmall) else CalResultView(r)
        }

        SectionCard("RFI map") {
            val map = rfi
            if (map == null || map.occupancy.isEmpty()) {
                Text("Run an RFI listen to see band occupancy.", style = MaterialTheme.typography.bodySmall)
            } else {
                RfiChart(map, config)
            }
        }
    }
}

@Composable
private fun CalResultView(r: CalResult) {
    KeyValue("Kind", Enums.label(Enums.calKind, r.kind))
    KeyValue("Result", if (r.result == 0) "OK" else "Failed (code ${r.result})", if (r.result == 0) StatusColors.Good else StatusColors.Bad)
    KeyValue("Points", r.n.toString())
    KeyValue("Time zero", fmt("%.3f ns", r.timeZeroNs))
    KeyValue("Direct wave", fmt("%.1f dBFS", r.directWaveDbfs))
    KeyValue("RX attenuation", fmt("%.1f dB", r.rxAttHalfDb / 2.0))
}

@Composable
private fun RfiChart(map: RfiMap, config: GprConfig?) {
    val occ = map.occupancy
    val busy = occ.count { it > 127 }
    Text(
        "${occ.size} bins, $busy occupied (> 50 %)",
        style = MaterialTheme.typography.bodySmall,
    )
    val low = MaterialTheme.colorScheme.secondary
    Canvas(
        Modifier
            .fillMaxWidth()
            .height(160.dp),
    ) {
        val barW = size.width / occ.size
        occ.forEachIndexed { i, v ->
            val frac = v / 255f
            val h = frac * size.height
            drawRect(
                color = lerp(low, StatusColors.Bad, frac),
                topLeft = Offset(i * barW, size.height - h),
                size = Size(barW.coerceAtLeast(1f), h),
            )
        }
    }
    if (config != null) {
        Row(Modifier.fillMaxWidth()) {
            Text(fmt("%.0f MHz", config.fStartKhz / 1000.0), style = MaterialTheme.typography.labelSmall, modifier = Modifier.weight(1f))
            Text(fmt("%.0f MHz", config.fStopKhz / 1000.0), style = MaterialTheme.typography.labelSmall)
        }
    }
}
