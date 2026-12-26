@file:OptIn(ExperimentalMaterial3Api::class)

package com.gpr1.app.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.BatteryChargingFull
import androidx.compose.material.icons.filled.BatteryFull
import androidx.compose.material.icons.filled.FiberManualRecord
import androidx.compose.material.icons.filled.Flag
import androidx.compose.material.icons.filled.GpsFixed
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material.icons.filled.Timeline
import androidx.compose.material.icons.filled.Tune
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.IconToggleButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.FilterQuality
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.gpr1.app.core.C_M_PER_NS
import com.gpr1.app.core.Dsp
import com.gpr1.app.core.Enums
import com.gpr1.app.core.HyperbolaFit
import com.gpr1.app.core.Nav
import com.gpr1.app.core.PowerInfo
import com.gpr1.app.core.ProcessingParams
import com.gpr1.app.core.Status
import com.gpr1.app.session.AScan
import com.gpr1.app.session.DeviceSession
import com.gpr1.app.session.MarkEntry
import com.gpr1.app.session.WaterfallImage
import com.gpr1.app.ui.theme.StatusColors
import kotlin.math.floor
import kotlin.math.log10
import kotlin.math.pow
import kotlin.math.sqrt

@Composable
fun ScanScreen(session: DeviceSession) {
    val status by session.status.collectAsStateWithLifecycle()
    val power by session.power.collectAsStateWithLifecycle()
    val nav by session.nav.collectAsStateWithLifecycle()
    val waterfall by session.waterfall.collectAsStateWithLifecycle()
    val params by session.processing.collectAsStateWithLifecycle()
    val recording by session.recording.collectAsStateWithLifecycle()
    val config by session.config.collectAsStateWithLifecycle()
    val channels by session.channels.collectAsStateWithLifecycle()
    val selected by session.selectedChannel.collectAsStateWithLifecycle()
    val marks by session.marks.collectAsStateWithLifecycle()
    var showProcessing by remember { mutableStateOf(false) }
    var hyperbolaMode by remember { mutableStateOf(false) }
    var pendingFit by remember { mutableStateOf<HyperbolaFit?>(null) }

    Column(Modifier.fillMaxSize()) {
        StatusBar(status, power, nav)
        val enabledChannels = config?.channelCount ?: channels.size
        if (enabledChannels > 1 && channels.size > 1) {
            Row(
                Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState())
                    .padding(horizontal = 8.dp),
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                channels.forEach { ch ->
                    FilterChip(
                        selected = ch == selected,
                        onClick = { session.selectChannel(ch) },
                        label = { Text(channelName(ch)) },
                    )
                }
            }
        }
        Box(
            Modifier
                .weight(1f)
                .fillMaxWidth(),
        ) {
            Waterfall(
                image = waterfall,
                params = params,
                marks = marks,
                hyperbolaMode = hyperbolaMode,
                onFit = { pendingFit = it },
                modifier = Modifier.fillMaxSize(),
            )
            if (waterfall == null) {
                Text(
                    "No traces yet. Start the radar and hold SCAN.",
                    modifier = Modifier.align(Alignment.Center),
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            if (hyperbolaMode) {
                Text(
                    "Hyperbola: tap the apex, then a point on a limb",
                    style = MaterialTheme.typography.labelMedium,
                    modifier = Modifier
                        .align(Alignment.TopCenter)
                        .padding(8.dp)
                        .background(MaterialTheme.colorScheme.surface.copy(alpha = 0.8f))
                        .padding(horizontal = 8.dp, vertical = 4.dp),
                )
            }
        }
        AScanPlot(
            waterfall?.ascan,
            params,
            Modifier
                .fillMaxWidth()
                .height(96.dp)
                .padding(horizontal = 8.dp),
        )
        ControlBar(
            scanning = status?.radarState.let { it == 1 || it == Status.RADAR_SCANNING },
            recording = recording.active,
            recordedTraces = recording.traces,
            hyperbolaMode = hyperbolaMode,
            onStartStop = { running -> if (running) session.stopScan() else session.startScan() },
            onMark = session::mark,
            onRecord = { if (recording.active) session.stopRecording() else session.startRecording() },
            onHyperbola = { hyperbolaMode = it },
            onProcessing = { showProcessing = true },
        )
    }

    if (showProcessing) {
        ProcessingSheet(params, session::setProcessing) { showProcessing = false }
    }

    pendingFit?.let { fit ->
        AlertDialog(
            onDismissRequest = { pendingFit = null },
            title = { Text("Hyperbola fit") },
            text = {
                Text(
                    fmt("εr = %.2f\nv = %.4f m/ns (%.1f %% of c)\nApex at %.1f ns (%.2f m deep)",
                        fit.epsR, fit.velocityMPerNs, 100 * fit.velocityMPerNs / C_M_PER_NS,
                        fit.t0Ns, fit.velocityMPerNs * fit.t0Ns / 2),
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    session.setProcessing(params.copy(epsR = fit.epsR.coerceIn(1.0, 81.0)))
                    pendingFit = null
                    hyperbolaMode = false
                }) { Text("Apply") }
            },
            dismissButton = { TextButton(onClick = { pendingFit = null }) { Text("Discard") } },
        )
    }
}

private fun channelName(bit: Int): String =
    Enums.label(Enums.channels, Integer.numberOfTrailingZeros(bit))

@Composable
private fun StatusBar(status: Status?, power: PowerInfo?, nav: Nav?) {
    Row(
        Modifier
            .fillMaxWidth()
            .horizontalScroll(rememberScrollState())
            .padding(8.dp),
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (status == null && power == null) {
            StatusChip("No device status", MaterialTheme.colorScheme.onSurfaceVariant)
            return@Row
        }
        val soc = power?.takeIf { it.hasGauge }?.socPct ?: status?.socPct
        val chargeState = power?.chargeState ?: status?.chargeState ?: 0
        val charging = chargeState in 1..3
        if (soc != null) {
            val source = power?.input?.takeIf { it != 0 }?.let { " · " + Enums.label(Enums.inputSource, it) } ?: ""
            val color = when {
                soc < 15 -> StatusColors.Bad
                soc < 30 -> StatusColors.Warn
                else -> StatusColors.Good
            }
            StatusChip("$soc %$source", color, if (charging) Icons.Filled.BatteryChargingFull else Icons.Filled.BatteryFull)
        }
        if (status != null) {
            val fix = status.gnssFix
            val fixColor = when (fix) {
                6 -> StatusColors.Good
                5, 4 -> StatusColors.Warn
                0 -> StatusColors.Bad
                else -> MaterialTheme.colorScheme.secondary
            }
            val acc = nav?.takeIf { it.hasPosition }?.let { fmt(" ±%.2f m", it.hAccMm / 1000.0) } ?: ""
            StatusChip("${Enums.gnssFix(fix)} · ${status.gnssSats} sv$acc", fixColor, Icons.Filled.GpsFixed)
            StatusChip(
                fmt("%.1f tr/s", status.traceRate) + " · " + Enums.label(Enums.radarState, status.radarState),
                MaterialTheme.colorScheme.secondary,
            )
            StatusChip(
                if (status.deadman) "SCAN held" else "SCAN released",
                if (status.deadman) StatusColors.Good else MaterialTheme.colorScheme.onSurfaceVariant,
            )
            if (status.errors != 0) {
                StatusChip(Enums.bits(Enums.errors, status.errors).joinToString(", "), StatusColors.Bad, Icons.Filled.Warning)
            }
        }
    }
}

@Composable
private fun ControlBar(
    scanning: Boolean,
    recording: Boolean,
    recordedTraces: Int,
    hyperbolaMode: Boolean,
    onStartStop: (Boolean) -> Unit,
    onMark: () -> Unit,
    onRecord: () -> Unit,
    onHyperbola: (Boolean) -> Unit,
    onProcessing: () -> Unit,
) {
    Row(
        Modifier
            .fillMaxWidth()
            .padding(horizontal = 8.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Button(onClick = { onStartStop(scanning) }) {
            Icon(if (scanning) Icons.Filled.Stop else Icons.Filled.PlayArrow, contentDescription = null)
            Text(if (scanning) "Stop" else "Start")
        }
        OutlinedButton(onClick = onMark) {
            Icon(Icons.Filled.Flag, contentDescription = null)
            Text("Mark")
        }
        FilledTonalButton(onClick = onRecord) {
            Icon(
                Icons.Filled.FiberManualRecord,
                contentDescription = null,
                tint = if (recording) StatusColors.Bad else MaterialTheme.colorScheme.onSecondaryContainer,
            )
            Text(if (recording) "$recordedTraces" else "Rec")
        }
        Box(Modifier.weight(1f))
        IconToggleButton(checked = hyperbolaMode, onCheckedChange = onHyperbola) {
            Icon(
                Icons.Filled.Timeline,
                contentDescription = "Hyperbola tool",
                tint = if (hyperbolaMode) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        IconButton(onClick = onProcessing) {
            Icon(Icons.Filled.Tune, contentDescription = "Processing")
        }
    }
}

/** A tapped point of the hyperbola tool, anchored to a trace so it survives scrolling. */
private class Pick(val traceIdx: Long, val xM: Double, val tNs: Double)

@Composable
private fun Waterfall(
    image: WaterfallImage?,
    params: ProcessingParams,
    marks: List<MarkEntry>,
    hyperbolaMode: Boolean,
    onFit: (HyperbolaFit) -> Unit,
    modifier: Modifier = Modifier,
) {
    val measurer = rememberTextMeasurer()
    val axisColor = MaterialTheme.colorScheme.onSurfaceVariant
    val labelStyle = TextStyle(color = axisColor, fontSize = 10.sp)
    val accent = MaterialTheme.colorScheme.primary
    val markColor = MaterialTheme.colorScheme.secondary
    var apex by remember { mutableStateOf<Pick?>(null) }
    var fit by remember { mutableStateOf<HyperbolaFit?>(null) }
    val currentImage by rememberUpdatedState(image)
    val currentOnFit by rememberUpdatedState(onFit)
    LaunchedEffect(hyperbolaMode) {
        if (!hyperbolaMode) {
            apex = null
            fit = null
        }
    }

    Canvas(
        modifier.pointerInput(hyperbolaMode) {
            if (!hyperbolaMode) return@pointerInput
            detectTapGestures { pos ->
                val img = currentImage ?: return@detectTapGestures
                val left = GUTTER.toPx()
                val plotW = size.width - 2 * left
                val column = floor((pos.x - left) / plotW * img.capacity).toInt() - (img.capacity - img.count)
                if (column !in 0 until img.count) return@detectTapGestures
                val tNs = pos.y / size.height * img.samples * img.dtNs
                val pick = Pick(img.traceIdx[column], img.xM[column], tNs)
                val a = apex
                if (a == null) {
                    apex = pick
                    fit = null
                } else {
                    val f = Dsp.fitHyperbola(a.xM, a.tNs, pick.xM, pick.tNs)
                    apex = null
                    if (f != null) {
                        fit = f
                        currentOnFit(f)
                    }
                }
            }
        },
    ) {
        val left = GUTTER.toPx()
        val plotW = size.width - 2 * left
        val plotH = size.height
        if (image == null || plotW <= 0f) return@Canvas
        drawImage(
            image.image,
            srcOffset = IntOffset.Zero,
            srcSize = IntSize(image.image.width, image.image.height),
            dstOffset = IntOffset(left.toInt(), 0),
            dstSize = IntSize(plotW.toInt(), plotH.toInt()),
            filterQuality = FilterQuality.Low,
        )
        val tMax = image.samples * image.dtNs
        val colW = plotW / image.capacity
        val firstCol = image.capacity - image.count
        fun columnX(c: Int) = left + (firstCol + c + 0.5f) * colW
        fun timeY(t: Double) = (t / tMax * plotH).toFloat()

        // Time axis (left, ns) and depth axis (right, m) for the current εr.
        val tStep = niceStep(tMax / 6)
        var t = 0.0
        while (t <= tMax) {
            val y = timeY(t)
            drawLine(axisColor, Offset(left - 6f, y), Offset(left, y))
            drawLabel(measurer, fmt("%.0f", t), Offset(2f, (y - 6f).coerceAtLeast(0f)), labelStyle)
            t += tStep
        }
        val dMax = Dsp.depthM(tMax, params.epsR)
        val dStep = niceStep(dMax / 6)
        val nsPerM = 2 * sqrt(params.epsR) / C_M_PER_NS
        var d = 0.0
        while (d <= dMax) {
            val y = timeY(d * nsPerM)
            drawLine(axisColor, Offset(left + plotW, y), Offset(left + plotW + 6f, y))
            drawLabel(measurer, formatDepth(d, dStep), Offset(left + plotW + 8f, (y - 6f).coerceAtLeast(0f)), labelStyle)
            d += dStep
        }
        drawLabel(measurer, "ns", Offset(2f, plotH - 14f), labelStyle)
        drawLabel(measurer, "m", Offset(left + plotW + 8f, plotH - 14f), labelStyle)

        if (marks.isNotEmpty()) {
            val first = image.traceIdx.first()
            val last = image.traceIdx.last()
            for (m in marks) {
                if (m.traceIdx < first || m.traceIdx > last) continue
                val c = image.traceIdx.indexOf(m.traceIdx)
                if (c >= 0) drawLine(markColor, Offset(columnX(c), 0f), Offset(columnX(c), plotH), strokeWidth = 2f)
            }
        }

        apex?.let { a ->
            val c = image.traceIdx.indexOf(a.traceIdx)
            if (c >= 0) drawCircle(accent, radius = 8f, center = Offset(columnX(c), timeY(a.tNs)), style = Stroke(3f))
        }
        fit?.let { f ->
            val path = Path()
            var started = false
            for (c in 0 until image.count) {
                val tc = f.timeAt(image.xM[c])
                if (tc > tMax) {
                    started = false
                    continue
                }
                val p = Offset(columnX(c), timeY(tc))
                if (started) path.lineTo(p.x, p.y) else path.moveTo(p.x, p.y)
                started = true
            }
            drawPath(path, accent, style = Stroke(3f))
        }
    }
}

private val GUTTER = 40.dp

private fun DrawScope.drawLabel(measurer: TextMeasurer, text: String, at: Offset, style: TextStyle) {
    drawText(measurer, text, topLeft = at, style = style)
}

private fun formatDepth(d: Double, step: Double): String = if (step < 0.1) fmt("%.2f", d) else fmt("%.1f", d)

/** 1, 2 or 5 × 10^k closest above [raw]. */
private fun niceStep(raw: Double): Double {
    if (raw <= 0.0 || raw.isNaN()) return 1.0
    val base = 10.0.pow(floor(log10(raw)))
    val f = raw / base
    return base * when {
        f <= 1.0 -> 1.0
        f <= 2.0 -> 2.0
        f <= 5.0 -> 5.0
        else -> 10.0
    }
}

@Composable
private fun AScanPlot(ascan: AScan?, params: ProcessingParams, modifier: Modifier) {
    val lineColor = MaterialTheme.colorScheme.primary
    val axisColor = MaterialTheme.colorScheme.outlineVariant
    Canvas(modifier.background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.4f))) {
        val mid = size.height / 2
        drawLine(axisColor, Offset(0f, mid), Offset(size.width, mid))
        val a = ascan ?: return@Canvas
        val s = a.processed
        if (s.size < 2) return@Canvas
        val scale = mid * 0.9f / (params.contrast * a.sigma).coerceAtLeast(1e-30f)
        val path = Path()
        for (i in s.indices) {
            val x = i * size.width / (s.size - 1)
            val y = (mid - s[i] * scale).coerceIn(0f, size.height)
            if (i == 0) path.moveTo(x, y) else path.lineTo(x, y)
        }
        drawPath(path, lineColor, style = Stroke(1.5f))
    }
}

@Composable
private fun ProcessingSheet(params: ProcessingParams, onChange: (ProcessingParams) -> Unit, onDismiss: () -> Unit) {
    ModalBottomSheet(onDismissRequest = onDismiss) {
        ProcessingControls(params, onChange)
    }
}
