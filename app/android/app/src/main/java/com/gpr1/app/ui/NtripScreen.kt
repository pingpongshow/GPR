package com.gpr1.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material.icons.filled.VisibilityOff
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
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
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.gpr1.app.core.NtripState
import com.gpr1.app.core.NtripVersion
import com.gpr1.app.session.DeviceSession
import com.gpr1.app.transport.LinkKind
import com.gpr1.app.ui.theme.StatusColors

@Composable
fun NtripScreen(session: DeviceSession) {
    val saved by session.ntripSettings.collectAsStateWithLifecycle()
    val stats by session.ntripStats.collectAsStateWithLifecycle()
    val link by session.link.collectAsStateWithLifecycle()
    var draft by remember(saved) { mutableStateOf(saved) }
    var showPassword by remember { mutableStateOf(false) }
    val running = stats.state != NtripState.IDLE

    Column(
        Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        SectionCard("Caster") {
            OutlinedTextField(
                value = draft.host,
                onValueChange = { draft = draft.copy(host = it.trim()) },
                label = { Text("Host") },
                singleLine = true,
                enabled = !running,
                modifier = Modifier.fillMaxWidth(),
            )
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                IntField("Port", draft.port, { draft = draft.copy(port = it) }, Modifier.weight(1f), 1..65535, enabled = !running)
                OutlinedTextField(
                    value = draft.mountPoint,
                    onValueChange = { draft = draft.copy(mountPoint = it.trim()) },
                    label = { Text("Mount point") },
                    singleLine = true,
                    enabled = !running,
                    modifier = Modifier.weight(1f),
                )
            }
            OutlinedTextField(
                value = draft.user,
                onValueChange = { draft = draft.copy(user = it) },
                label = { Text("User") },
                singleLine = true,
                enabled = !running,
                modifier = Modifier.fillMaxWidth(),
            )
            OutlinedTextField(
                value = draft.password,
                onValueChange = { draft = draft.copy(password = it) },
                label = { Text("Password") },
                singleLine = true,
                enabled = !running,
                visualTransformation = if (showPassword) VisualTransformation.None else PasswordVisualTransformation(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                trailingIcon = {
                    IconButton(onClick = { showPassword = !showPassword }) {
                        Icon(
                            if (showPassword) Icons.Filled.VisibilityOff else Icons.Filled.Visibility,
                            contentDescription = if (showPassword) "Hide password" else "Show password",
                        )
                    }
                },
                modifier = Modifier.fillMaxWidth(),
            )
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                NtripVersion.entries.forEach { v ->
                    FilterChip(
                        selected = draft.version == v,
                        onClick = { draft = draft.copy(version = v) },
                        label = { Text(v.label) },
                        enabled = !running,
                    )
                }
            }
            Text(
                "Credentials are stored encrypted on this device.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (running) {
                    Button(onClick = { session.stopNtrip() }) { Text("Disconnect") }
                } else {
                    Button(onClick = { session.startNtrip(draft) }, enabled = draft.isComplete) { Text("Connect") }
                    OutlinedButton(onClick = { session.saveNtripSettings(draft) }, enabled = draft != saved) { Text("Save") }
                }
            }
        }

        SectionCard("Corrections") {
            val stateColor = when (stats.state) {
                NtripState.STREAMING -> StatusColors.Good
                NtripState.IDLE -> MaterialTheme.colorScheme.onSurfaceVariant
                else -> StatusColors.Warn
            }
            KeyValue("State", stats.state.name.lowercase().replaceFirstChar { it.uppercase() }, stateColor)
            KeyValue("Rate", fmt("%.0f B/s", stats.bytesPerSecond))
            KeyValue("Received", formatBytes(stats.totalBytes))
            val age = stats.correctionAgeS
            KeyValue(
                "Correction age",
                if (age == null) "—" else fmt("%.1f s", age),
                when {
                    age == null -> Color.Unspecified
                    age < 5 -> StatusColors.Good
                    age < 30 -> StatusColors.Warn
                    else -> StatusColors.Bad
                },
            )
            KeyValue("Relay", relayLabel(link.kind, link.connected))
            stats.lastGgaSent?.let {
                Text("Last GGA (every 10 s)", style = MaterialTheme.typography.labelMedium)
                Text(it, style = MaterialTheme.typography.bodySmall)
            }
            stats.error?.let { Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall) }
        }
    }
}

private fun relayLabel(kind: LinkKind?, connected: Boolean): String = when {
    !connected || kind == null -> "Not connected: corrections are dropped"
    kind == LinkKind.BLE -> "BLE RTCM characteristic"
    else -> "Wi-Fi RTCM frames"
}
