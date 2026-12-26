package com.gpr1.app.ui

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.gpr1.app.core.Enums
import com.gpr1.app.core.GprConfig
import com.gpr1.app.core.PodInfo
import com.gpr1.app.session.DeviceSession
import com.gpr1.app.ui.theme.StatusColors
import kotlin.math.roundToLong

private enum class Profile(val label: String, val fStartKhz: Long, val fStopKhz: Long, val steps: Int) {
    UTILITY("Utility", 100_000, 1_600_000, 256),
    CONCRETE("Concrete", 500_000, 3_000_000, 512),
    DEEP("Deep", 50_000, 800_000, 256),
    CUSTOM("Custom", 0, 0, 0),
}

private const val F_GRID_KHZ = 200L
private val TIME_SAMPLE_OPTIONS = listOf(256, 512, 1024, 2048, 4096)

private fun profileOf(c: GprConfig): Profile =
    Profile.entries.firstOrNull { it.steps == c.nSteps && it.fStartKhz == c.fStartKhz && it.fStopKhz == c.fStopKhz }
        ?: Profile.CUSTOM

private fun mhzToGridKhz(mhz: Double): Long = (mhz * 1000.0 / F_GRID_KHZ).roundToLong() * F_GRID_KHZ

@Composable
fun SurveyScreen(session: DeviceSession) {
    val draft by session.draftConfig.collectAsStateWithLifecycle()
    val effective by session.config.collectAsStateWithLifecycle()
    val pod by session.podInfo.collectAsStateWithLifecycle()
    val link by session.link.collectAsStateWithLifecycle()
    val update: (GprConfig) -> Unit = session::updateDraft
    val c = draft

    Column(
        Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        SectionCard("Profile") {
            val current = profileOf(c)
            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Profile.entries.forEach { p ->
                    FilterChip(
                        selected = current == p,
                        onClick = {
                            if (p != Profile.CUSTOM) update(c.copy(fStartKhz = p.fStartKhz, fStopKhz = p.fStopKhz, nSteps = p.steps))
                        },
                        label = { Text(p.label) },
                    )
                }
            }
            Text(
                fmt("Step %.3f MHz · unambiguous window %.0f ns", c.fStepKhz / 1000, if (c.fStepKhz > 0) 1e6 / c.fStepKhz else 0.0),
                style = MaterialTheme.typography.bodySmall,
            )
        }

        SectionCard("Sweep") {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                DecimalField(
                    "Start", c.fStartKhz / 1000.0, { update(c.copy(fStartKhz = mhzToGridKhz(it))) },
                    Modifier.weight(1f), range = 10.0..6000.0, suffix = "MHz",
                )
                DecimalField(
                    "Stop", c.fStopKhz / 1000.0, { update(c.copy(fStopKhz = mhzToGridKhz(it))) },
                    Modifier.weight(1f), range = 10.0..6000.0, suffix = "MHz",
                )
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                IntField("Steps", c.nSteps, { update(c.copy(nSteps = it)) }, Modifier.weight(1f), 16..1024)
                IntField("Stacks", c.stacks, { update(c.copy(stacks = it)) }, Modifier.weight(1f), 1..64)
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                IntField("Dwell", c.dwellSamples, { update(c.copy(dwellSamples = it)) }, Modifier.weight(1f), 32..1024, suffix = "samples")
                IntField("Settle", c.settleUs, { update(c.copy(settleUs = it)) }, Modifier.weight(1f), 0..5000, suffix = "µs")
            }
            IntField("TX power", c.txPowerDbm, { update(c.copy(txPowerDbm = it)) }, range = -40..20, suffix = "dBm")
            val auto = c.rxAttHalfDb == GprConfig.RX_ATT_AUTO
            SwitchRow("RX attenuation auto", auto, { on -> update(c.copy(rxAttHalfDb = if (on) GprConfig.RX_ATT_AUTO else 0)) })
            if (!auto) {
                IntField(
                    "RX attenuation", c.rxAttHalfDb, { update(c.copy(rxAttHalfDb = it)) },
                    range = 0..63, suffix = fmt("× 0.5 dB = %.1f dB", c.rxAttHalfDb / 2.0),
                )
            }
        }

        SectionCard("Trigger") {
            Dropdown("Trigger", Enums.trigger.indices.toList(), c.trigger, { Enums.label(Enums.trigger, it) }, { update(c.copy(trigger = it)) })
            when (c.trigger) {
                1 -> IntField("Trace spacing", c.traceSpacingMm, { update(c.copy(traceSpacingMm = it)) }, range = 1..1000, suffix = "mm")
                0 -> IntField(
                    "Trace period (0 = as fast as possible)", c.tracePeriodMs, { update(c.copy(tracePeriodMs = it)) },
                    range = 0..60_000, suffix = "ms",
                )
                3 -> Text("Sweeps start on each SYNC_IN edge (set the sync role on the Device screen).", style = MaterialTheme.typography.bodySmall)
                else -> Text("Sweeps start on the MARK button or the app.", style = MaterialTheme.typography.bodySmall)
            }
        }

        SectionCard("Channels") {
            Enums.channels.forEachIndexed { bit, name ->
                val mask = 1 shl bit
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Checkbox(
                        checked = c.channels and mask != 0,
                        onCheckedChange = { on ->
                            val next = if (on) c.channels or mask else c.channels and mask.inv()
                            if (next != 0) update(c.copy(channels = next))
                        },
                    )
                    Text(name)
                }
            }
        }

        SectionCard("Output and policy") {
            Dropdown("Region", Enums.region.indices.toList(), c.region, { Enums.label(Enums.region, it) }, { update(c.copy(region = it)) })
            Dropdown("Output format", Enums.outFmt.indices.toList(), c.outFmt, { Enums.label(Enums.outFmt, it) }, { update(c.copy(outFmt = it)) })
            Dropdown("Window", Enums.window.indices.toList(), c.window, { Enums.label(Enums.window, it) }, { update(c.copy(window = it)) })
            Dropdown(
                "Time samples (IFFT length)", TIME_SAMPLE_OPTIONS, c.timeSamples, { it.toString() },
                { update(c.copy(timeSamples = it)) },
            )
            SwitchRow("RFI avoidance", c.rfiAvoid, { update(c.copy(rfiAvoid = it)) })
            SwitchRow("Lift-off TX mute", c.liftoffMute, { update(c.copy(liftoffMute = it)) })
            SwitchRow("Log to microSD", c.logSd, { update(c.copy(logSd = it)) })
        }

        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = { session.sendConfig(c) }, enabled = link.connected && c.fStopKhz > c.fStartKhz) {
                Text("Send")
            }
            OutlinedButton(onClick = { session.requestConfig() }, enabled = link.connected) { Text("Read back") }
            effective?.let { e ->
                OutlinedButton(onClick = { update(e) }) { Text("Use effective") }
            }
        }

        SectionCard("Effective configuration") {
            val e = effective
            if (e == null) {
                Text("Not received yet. Connect, then Send or Read back.", style = MaterialTheme.typography.bodySmall)
            } else {
                EffectiveConfig(e, c)
            }
        }

        pod?.let { PodCard(it) }
    }
}

@Composable
private fun ConfigRow(label: String, value: String, changed: Boolean) =
    KeyValue(label, if (changed) "$value (clamped)" else value, if (changed) StatusColors.Warn else Color.Unspecified)

/** The device's echo of SET_CONFIG; fields the device changed (policy clamping) are highlighted. */
@Composable
private fun EffectiveConfig(e: GprConfig, draft: GprConfig) {
    ConfigRow("Band", fmt("%.1f – %.1f MHz", e.fStartKhz / 1000.0, e.fStopKhz / 1000.0), e.fStartKhz != draft.fStartKhz || e.fStopKhz != draft.fStopKhz)
    ConfigRow("Steps × stacks", "${e.nSteps} × ${e.stacks}", e.nSteps != draft.nSteps || e.stacks != draft.stacks)
    ConfigRow("Dwell / settle", "${e.dwellSamples} samples / ${e.settleUs} µs", e.dwellSamples != draft.dwellSamples || e.settleUs != draft.settleUs)
    ConfigRow("TX power", "${e.txPowerDbm} dBm", e.txPowerDbm != draft.txPowerDbm)
    ConfigRow(
        "RX attenuation",
        if (e.rxAttHalfDb == GprConfig.RX_ATT_AUTO) "auto" else fmt("%.1f dB", e.rxAttHalfDb / 2.0),
        e.rxAttHalfDb != draft.rxAttHalfDb,
    )
    ConfigRow("Trigger", Enums.label(Enums.trigger, e.trigger), e.trigger != draft.trigger)
    ConfigRow("Spacing / period", "${e.traceSpacingMm} mm / ${e.tracePeriodMs} ms", e.traceSpacingMm != draft.traceSpacingMm || e.tracePeriodMs != draft.tracePeriodMs)
    ConfigRow(
        "Channels",
        Enums.bits(Enums.channels, e.channels).joinToString(", "),
        e.channels != draft.channels,
    )
    ConfigRow("Region", Enums.label(Enums.region, e.region), e.region != draft.region)
    ConfigRow("Output", Enums.label(Enums.outFmt, e.outFmt), e.outFmt != draft.outFmt)
    ConfigRow("Window", Enums.label(Enums.window, e.window), e.window != draft.window)
    ConfigRow("Time samples", e.timeSamples.toString(), e.timeSamples != draft.timeSamples)
    ConfigRow(
        "RFI avoid / lift-off mute / SD log",
        listOf(e.rfiAvoid, e.liftoffMute, e.logSd).joinToString(" / ") { if (it) "on" else "off" },
        e.rfiAvoid != draft.rfiAvoid || e.liftoffMute != draft.liftoffMute || e.logSd != draft.logSd,
    )
}

@Composable
private fun PodCard(p: PodInfo) {
    SectionCard("Antenna pod") {
        KeyValue("Name", p.name.ifEmpty { "—" })
        KeyValue("Model", "0x%04X".format(p.model))
        KeyValue("EUI-48", p.eui48)
        KeyValue("Band", fmt("%.0f – %.0f MHz", p.fMinKhz / 1000.0, p.fMaxKhz / 1000.0))
        KeyValue("Tx–Rx separation", "${p.separationMm} mm")
        KeyValue("Phase centre", "${p.phaseCenterMm} mm")
        KeyValue("Time zero", "${p.timeZeroPs} ps")
        KeyValue("Polarisation A / B", "${pol(p.polA)} / ${pol(p.polB)}")
    }
}

private fun pol(v: Int) = if (v == 0) "along track" else "cross track"
