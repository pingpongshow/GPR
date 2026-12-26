@file:OptIn(ExperimentalMaterial3Api::class)

package com.gpr1.app.ui

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Bluetooth
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.gpr1.app.core.Enums
import com.gpr1.app.core.Hello
import com.gpr1.app.session.DeviceSession
import com.gpr1.app.transport.LinkState

private fun blePermissions(): Array<String> =
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
        arrayOf(Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT)
    } else {
        arrayOf(Manifest.permission.ACCESS_FINE_LOCATION)
    }

private fun hasPermissions(context: Context): Boolean = blePermissions().all {
    ContextCompat.checkSelfPermission(context, it) == PackageManager.PERMISSION_GRANTED
}

@Composable
fun ConnectSheet(session: DeviceSession, onDismiss: () -> Unit) {
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
    ) {
        Column(
            Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp)
                .navigationBarsPadding(),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            ConnectContent(session, onDismiss)
        }
    }
}

@Composable
private fun ConnectContent(session: DeviceSession, onDismiss: () -> Unit) {
    val context = LocalContext.current
    val link by session.link.collectAsStateWithLifecycle()
    val hello by session.hello.collectAsStateWithLifecycle()
    val devices by session.bleScanner.devices.collectAsStateWithLifecycle()
    val scanning by session.bleScanner.scanning.collectAsStateWithLifecycle()
    val scanError by session.bleScanner.error.collectAsStateWithLifecycle()
    var host by remember { mutableStateOf(session.wifiHost) }
    var permissionDenied by remember { mutableStateOf(false) }

    val permissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions(),
    ) { result ->
        permissionDenied = !result.values.all { it }
        if (!permissionDenied) session.bleScanner.start()
    }

    Text("Connect to GPR-1", style = MaterialTheme.typography.titleLarge)

    val state = link.state
    when {
        link.connected -> {
            Text("Connected over ${link.kind?.label} to ${link.peer}", style = MaterialTheme.typography.bodyMedium)
            hello?.let { HelloCard(it) }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = { session.disconnect() }) { Text("Disconnect") }
                Button(onClick = onDismiss) { Text("Done") }
            }
        }
        link.kind != null -> {
            Row(verticalAlignment = Alignment.CenterVertically) {
                CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp)
                HSpace(12)
                Text(
                    if (state is LinkState.Failed) "Link lost (${state.reason}); retrying…" else "Connecting to ${link.peer}…",
                    modifier = Modifier.weight(1f),
                )
            }
            OutlinedButton(onClick = { session.disconnect() }) { Text("Cancel") }
        }
    }

    HorizontalDivider()
    Text("Wi-Fi", style = MaterialTheme.typography.titleMedium)
    Text(
        "Join the unit's network (GPR-1-xxxx) or a shared network, then connect to gpr.local or 192.168.4.1. " +
            "Wi-Fi carries full-rate traces and firmware updates.",
        style = MaterialTheme.typography.bodySmall,
    )
    Row(verticalAlignment = Alignment.CenterVertically) {
        OutlinedTextField(
            value = host,
            onValueChange = { host = it },
            label = { Text("Host") },
            singleLine = true,
            modifier = Modifier.weight(1f),
        )
        HSpace()
        Button(onClick = { session.connectWifi(host) }) { Text("Connect") }
    }

    HorizontalDivider()
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text("Bluetooth", style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
        if (scanning) {
            CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp)
            HSpace()
            OutlinedButton(onClick = { session.bleScanner.stop() }) { Text("Stop") }
        } else {
            OutlinedButton(
                enabled = session.bleScanner.isAvailable,
                onClick = {
                    if (hasPermissions(context)) {
                        session.bleScanner.start()
                    } else {
                        permissionLauncher.launch(blePermissions())
                    }
                },
            ) { Text("Scan") }
        }
    }
    Text(
        "Bluetooth is for control, status and NTRIP corrections; traces are decimated.",
        style = MaterialTheme.typography.bodySmall,
    )
    if (permissionDenied) {
        Text("Bluetooth permission was denied. Grant it in system settings to scan.", color = MaterialTheme.colorScheme.error)
    }
    scanError?.let { Text(it, color = MaterialTheme.colorScheme.error) }
    if (!scanning && devices.isEmpty()) {
        Text("No devices found yet.", style = MaterialTheme.typography.bodySmall)
    }
    devices.forEach { d ->
        Row(
            Modifier
                .fillMaxWidth()
                .clickable { session.connectBle(d.address, d.name) }
                .padding(vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(Icons.Filled.Bluetooth, contentDescription = null)
            HSpace(12)
            Column(Modifier.weight(1f)) {
                Text(d.name, style = MaterialTheme.typography.bodyLarge)
                Text(d.address, style = MaterialTheme.typography.bodySmall)
            }
            Text("${d.rssi} dBm", style = MaterialTheme.typography.bodySmall)
        }
    }
}

@Composable
fun HelloCard(h: Hello) {
    SectionCard(h.name.ifEmpty { "GPR-1" }) {
        KeyValue("Serial", "%08X".format(h.serial))
        KeyValue("Board revision", if (h.boardRev in 0x20..0x7E) h.boardRev.toChar().toString() else h.boardRev.toString())
        KeyValue("Protocol", "v${h.protoVersion}")
        KeyValue("STM32 firmware", Enums.firmware(h.fwStm32))
        KeyValue("ESP32 firmware", Enums.firmware(h.fwEsp32))
        Text(
            Enums.bits(Enums.capabilities, h.capabilities.toInt()).joinToString(" · "),
            style = MaterialTheme.typography.bodySmall,
        )
    }
}
