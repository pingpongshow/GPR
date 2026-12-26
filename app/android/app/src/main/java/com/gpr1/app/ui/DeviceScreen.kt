package com.gpr1.app.ui

import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.gpr1.app.core.Commands
import com.gpr1.app.core.Enums
import com.gpr1.app.core.ExpCfg
import com.gpr1.app.core.ExpStatus
import com.gpr1.app.core.Hello
import com.gpr1.app.core.PowerInfo
import com.gpr1.app.core.Status
import com.gpr1.app.session.DeviceSession
import com.gpr1.app.session.OtaState
import com.gpr1.app.session.OtaTarget
import com.gpr1.app.transport.LinkKind
import com.gpr1.app.ui.theme.StatusColors
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

@Composable
fun DeviceScreen(session: DeviceSession, onOpenNtrip: () -> Unit) {
    val status by session.status.collectAsStateWithLifecycle()
    val power by session.power.collectAsStateWithLifecycle()
    val hello by session.hello.collectAsStateWithLifecycle()
    val exp by session.expStatus.collectAsStateWithLifecycle()
    val ota by session.ota.collectAsStateWithLifecycle()
    val log by session.log.collectAsStateWithLifecycle()
    val link by session.link.collectAsStateWithLifecycle()
    val decoderStats by session.decoderStats.collectAsStateWithLifecycle()
    val timeFormat = remember { SimpleDateFormat("HH:mm:ss", Locale.US) }

    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item { BatteryCard(power, status) }
        item { ChargingCard(power) }
        item { PowerCard(link.connected, session::power) }
        item {
            FirmwareCard(
                hello = hello,
                ota = ota,
                wifi = link.connected && link.kind == LinkKind.WIFI,
                connected = link.connected,
                onUpload = session::uploadOta,
                onBeep = { session.beep() },
            )
        }
        item { SdLogCard(status, link.connected, session::sdLog) }
        item {
            ExpansionCard(
                exp = exp,
                connected = link.connected,
                onApply = session::setExpansion,
                onRefresh = { session.requestExpansionStatus() },
            )
        }
        item {
            SectionCard("Positioning") {
                Text("NTRIP client, RTCM relay and GGA upload.", style = MaterialTheme.typography.bodySmall)
                OutlinedButton(onClick = onOpenNtrip) { Text("Open Positioning / NTRIP") }
            }
        }
        item {
            SectionCard("Console") {
                Text(
                    "Link: ${link.kind?.label ?: "none"} · CRC errors: ${decoderStats.crcErrors} · " +
                        "bytes skipped: ${decoderStats.bytesDropped}",
                    style = MaterialTheme.typography.bodySmall,
                )
                if (log.isEmpty()) Text("No messages.", style = MaterialTheme.typography.bodySmall)
            }
        }
        items(log.asReversed()) { line ->
            Text(
                "${timeFormat.format(Date(line.timeMs))} ${line.source}: ${line.text}",
                style = MaterialTheme.typography.bodySmall,
                fontFamily = FontFamily.Monospace,
                modifier = Modifier.padding(horizontal = 4.dp),
            )
        }
    }
}

@Composable
private fun BatteryCard(power: PowerInfo?, status: Status?) {
    SectionCard("Battery") {
        val p = power
        when {
            p != null && p.hasGauge -> {
                Text("${p.socPct} %", style = MaterialTheme.typography.displaySmall)
                LinearProgressIndicator(
                    progress = { p.socPct.coerceIn(0, 100) / 100f },
                    modifier = Modifier.fillMaxWidth(),
                    color = when {
                        p.socPct < 15 -> StatusColors.Bad
                        p.socPct < 30 -> StatusColors.Warn
                        else -> StatusColors.Good
                    },
                )
                KeyValue("State of health", "${p.sohPct} %")
                KeyValue("Remaining / full", "${p.remainingMah} / ${p.fullMah} mAh")
                KeyValue("Time to empty", minutesOrNa(p.timeToEmptyMin))
                KeyValue("Time to full", minutesOrNa(p.timeToFullMin))
                KeyValue("Pack temperature", "${p.packTempC} °C")
                KeyValue("Charger temperature", "${p.chargerTempC} °C")
            }
            p != null -> {
                Text("No fuel gauge detected.", style = MaterialTheme.typography.bodyMedium)
                KeyValue("Charger temperature", "${p.chargerTempC} °C")
            }
            status != null -> Text("Waiting for POWER_INFO…", style = MaterialTheme.typography.bodySmall)
            else -> Text("Not connected.", style = MaterialTheme.typography.bodySmall)
        }
        status?.let {
            KeyValue("Battery voltage (status)", fmt("%.2f V", it.vbatMv / 1000.0))
            KeyValue("Board temperature", "${it.tempBoardC} °C")
        }
    }
}

private fun minutesOrNa(min: Int): String = if (min == PowerInfo.TIME_NA) "—" else formatMinutes(min)

@Composable
private fun ChargingCard(power: PowerInfo?) {
    SectionCard("Charging") {
        val p = power
        if (p == null) {
            Text("No data.", style = MaterialTheme.typography.bodySmall)
            return@SectionCard
        }
        KeyValue("Input", Enums.label(Enums.inputSource, p.input))
        KeyValue("USB PD contract", if (p.pdMv == 0) "none" else fmt("%.1f V / %.2f A", p.pdMv / 1000.0, p.pdMa / 1000.0))
        KeyValue("Charge state", Enums.label(Enums.chargeState, p.chargeState), if (p.chargeState == 5) StatusColors.Bad else Color.Unspecified)
        KeyValue("VBUS / IBUS", fmt("%.2f V / %d mA", p.vbusMv / 1000.0, p.ibusMa))
        KeyValue("VSYS", fmt("%.2f V", p.vsysMv / 1000.0))
        KeyValue("VBAT / IBAT", fmt("%.2f V / %+d mA", p.vbatMv / 1000.0, p.ibatMa))
        val faults = Enums.bits(Enums.chargerFaults, p.chargerFaults)
        KeyValue(
            "Faults",
            if (faults.isEmpty()) "none" else faults.joinToString(", ") + fmt(" (0x%04X)", p.chargerFaults),
            if (faults.isEmpty()) StatusColors.Good else StatusColors.Bad,
        )
    }
}

private enum class PowerAction(val code: Int, val label: String, val confirm: String?) {
    SLEEP(Commands.POWER_RADAR_SLEEP, "Radar sleep", null),
    REBOOT(Commands.POWER_REBOOT, "Reboot", null),
    OFF(Commands.POWER_OFF, "Power off", "The unit switches off. Press the power button to start it again."),
    SHIP(
        Commands.POWER_SHIP_MODE,
        "Ship mode",
        "The battery is disconnected for storage or shipping. Wake the unit with the power button or by plugging in a charger.",
    ),
}

@Composable
private fun PowerCard(connected: Boolean, onPower: (Int) -> Boolean) {
    var confirm by remember { mutableStateOf<PowerAction?>(null) }
    SectionCard("Power") {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            PowerAction.entries.take(2).forEach { a ->
                FilledTonalButton(onClick = { onPower(a.code) }, enabled = connected) { Text(a.label) }
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            PowerAction.entries.drop(2).forEach { a ->
                OutlinedButton(onClick = { confirm = a }, enabled = connected) { Text(a.label) }
            }
        }
    }
    confirm?.let { a ->
        ConfirmDialog(
            title = "${a.label}?",
            text = a.confirm.orEmpty(),
            confirmLabel = a.label,
            onConfirm = { onPower(a.code) },
            onDismiss = { confirm = null },
        )
    }
}

@Composable
private fun FirmwareCard(
    hello: Hello?,
    ota: OtaState,
    wifi: Boolean,
    connected: Boolean,
    onUpload: (OtaTarget, Uri) -> Unit,
    onBeep: () -> Unit,
) {
    var pending by remember { mutableStateOf<Pair<OtaTarget, Uri>?>(null) }
    var picking by remember { mutableStateOf(OtaTarget.ESP32) }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) pending = picking to uri
    }

    SectionCard("Firmware") {
        if (hello == null) {
            Text("Connect to read versions.", style = MaterialTheme.typography.bodySmall)
        } else {
            KeyValue("Unit", hello.name.ifEmpty { "GPR-1" })
            KeyValue("Serial", "%08X".format(hello.serial))
            KeyValue("STM32 radar", Enums.firmware(hello.fwStm32))
            KeyValue("ESP32 gateway", Enums.firmware(hello.fwEsp32))
            KeyValue("Protocol", "v${hello.protoVersion}")
            Text(Enums.bits(Enums.capabilities, hello.capabilities.toInt()).joinToString(" · "), style = MaterialTheme.typography.bodySmall)
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OtaTarget.entries.forEach { t ->
                FilledTonalButton(
                    onClick = {
                        picking = t
                        picker.launch("*/*")
                    },
                    enabled = wifi && ota !is OtaState.Uploading,
                ) { Text("Update ${t.path.uppercase()}") }
            }
        }
        if (!wifi) Text("Firmware updates need a Wi-Fi connection.", style = MaterialTheme.typography.bodySmall)
        when (ota) {
            is OtaState.Uploading -> {
                Text("Uploading to ${ota.target.label}…", style = MaterialTheme.typography.bodySmall)
                if (ota.total > 0) {
                    LinearProgressIndicator(progress = { ota.sent.toFloat() / ota.total }, modifier = Modifier.fillMaxWidth())
                } else {
                    LinearProgressIndicator(Modifier.fillMaxWidth())
                }
            }
            is OtaState.Done -> Text("${ota.target.label}: ${ota.message}", color = StatusColors.Good, style = MaterialTheme.typography.bodySmall)
            is OtaState.Failed -> Text("${ota.target.label}: ${ota.reason}", color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
            OtaState.Idle -> Unit
        }
        OutlinedButton(onClick = onBeep, enabled = connected) { Text("Locate (beep)") }
    }

    pending?.let { (target, uri) ->
        ConfirmDialog(
            title = "Update ${target.label}?",
            text = "Upload ${uri.lastPathSegment ?: "the selected file"} to ${target.label}. The unit reboots when the update is " +
                "complete. Keep it powered and within Wi-Fi range.",
            confirmLabel = "Upload",
            onConfirm = { onUpload(target, uri) },
            onDismiss = { pending = null },
        )
    }
}

@Composable
private fun SdLogCard(status: Status?, connected: Boolean, onLog: (Boolean, String) -> Boolean) {
    var name by remember { mutableStateOf("") }
    SectionCard("microSD log") {
        status?.let { KeyValue("Free space", "${it.sdFreeMb} MB") }
        OutlinedTextField(
            value = name,
            onValueChange = { name = it.take(30) },
            label = { Text("File name (empty = date/time)") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = { onLog(true, name.trim()) }, enabled = connected) { Text("Start log") }
            OutlinedButton(onClick = { onLog(false, "") }, enabled = connected) { Text("Stop log") }
        }
    }
}

@Composable
private fun ExpansionCard(exp: ExpStatus?, connected: Boolean, onApply: (ExpCfg) -> Boolean, onRefresh: () -> Unit) {
    var draft by remember(exp?.cfg) { mutableStateOf(exp?.cfg ?: ExpCfg()) }
    SectionCard("Expansion") {
        SwitchRow("Accessory power", draft.accPower, { draft = draft.copy(accPower = it) })
        Dropdown(
            "Sync role", Enums.syncRole.indices.toList(), draft.syncRole, { Enums.label(Enums.syncRole, it) },
            { draft = draft.copy(syncRole = it) },
        )
        SwitchRow("SYNC_IN on falling edge", draft.syncInFalling, { draft = draft.copy(syncInFalling = it) })
        Dropdown(
            "Reference clock", listOf(false, true), draft.refExternal, { if (it) "External (CLK_IN)" else "Onboard" },
            { draft = draft.copy(refExternal = it) },
        )
        SwitchRow("Drive CLK_OUT", draft.clkOut, { draft = draft.copy(clkOut = it) })
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = { onApply(draft) }, enabled = connected) { Text("Apply") }
            OutlinedButton(onClick = onRefresh, enabled = connected) { Text("Refresh") }
        }
        if (exp == null) {
            Text("No EXP_STATUS received.", style = MaterialTheme.typography.bodySmall)
        } else {
            KeyValue("Reference in use", fmt("%.6f MHz", exp.refHz / 1e6))
            KeyValue("Measured CLK_IN", if (exp.extMeasuredHz == 0L) "no signal" else fmt("%.6f MHz", exp.extMeasuredHz / 1e6))
            KeyValue("SYNC in / out", "${exp.syncInCount} / ${exp.syncOutCount}")
            KeyValue(
                "Memory add-on",
                if (exp.xmemJedecId == 0L) "none" else fmt("JEDEC 0x%06X · %d kB", exp.xmemJedecId, exp.xmemSizeKb),
            )
            KeyValue("Effective", "${Enums.label(Enums.syncRole, exp.cfg.syncRole)} · ${if (exp.cfg.refExternal) "external" else "onboard"} ref")
        }
    }
}
