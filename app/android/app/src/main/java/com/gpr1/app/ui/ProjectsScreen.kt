package com.gpr1.app.ui

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.widget.Toast
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.gpr1.app.core.RecorderStats
import com.gpr1.app.core.SessionInfo
import com.gpr1.app.session.DeviceSession
import com.gpr1.app.session.ExportKind
import com.gpr1.app.ui.theme.StatusColors
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import java.io.File
import java.text.DateFormat
import java.util.Date

@Composable
fun ProjectsScreen(session: DeviceSession) {
    val sessions by session.sessions.collectAsStateWithLifecycle()
    val recording by session.recording.collectAsStateWithLifecycle()
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var busy by remember { mutableStateOf<String?>(null) }
    var toDelete by remember { mutableStateOf<SessionInfo?>(null) }

    LaunchedEffect(Unit) { session.refreshSessions() }

    fun share(info: SessionInfo, kind: ExportKind) {
        scope.launch {
            busy = "Preparing ${kind.label}…"
            try {
                shareFile(context, session.export(info, kind), kind.mime)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Toast.makeText(context, "Export failed: ${e.message}", Toast.LENGTH_LONG).show()
            } finally {
                busy = null
            }
        }
    }

    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(12.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        item { RecordingCard(recording, onStop = session::stopRecording, onStart = session::startRecording) }
        busy?.let { msg ->
            item {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp)
                    HSpace(12)
                    Text(msg)
                }
            }
        }
        if (sessions.isEmpty()) {
            item { Text("No recorded sessions.", style = MaterialTheme.typography.bodyMedium) }
        }
        items(sessions, key = { it.file.path }) { info ->
            SessionRow(
                info = info,
                active = recording.active && recording.name == info.name,
                onShare = { kind -> share(info, kind) },
                onDelete = { toDelete = info },
            )
        }
    }

    toDelete?.let { info ->
        ConfirmDialog(
            title = "Delete ${info.name}?",
            text = "The session file (${formatBytes(info.bytes)}) is removed from this device.",
            confirmLabel = "Delete",
            onConfirm = { session.deleteSession(info) },
            onDismiss = { toDelete = null },
        )
    }
}

private fun shareFile(context: Context, file: File, mime: String) {
    val uri = FileProvider.getUriForFile(context, "${context.packageName}.files", file)
    val send = Intent(Intent.ACTION_SEND).apply {
        type = mime
        putExtra(Intent.EXTRA_STREAM, uri)
        putExtra(Intent.EXTRA_SUBJECT, file.name)
        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    }
    try {
        context.startActivity(Intent.createChooser(send, "Share ${file.name}"))
    } catch (e: ActivityNotFoundException) {
        Toast.makeText(context, "No app can receive ${file.name}", Toast.LENGTH_LONG).show()
    }
}

@Composable
private fun RecordingCard(recording: RecorderStats, onStop: () -> Unit, onStart: () -> Unit) {
    SectionCard("Recording") {
        if (recording.active) {
            Text(
                "${recording.name}: ${recording.traces} traces, ${formatBytes(recording.bytes)}",
                color = StatusColors.Bad,
            )
            Button(onClick = onStop) { Text("Stop recording") }
        } else {
            Text(
                "Every received frame is stored verbatim (.gpr, same format as the microSD log).",
                style = MaterialTheme.typography.bodySmall,
            )
            Button(onClick = onStart) { Text("Start recording") }
        }
    }
}

@Composable
private fun SessionRow(info: SessionInfo, active: Boolean, onShare: (ExportKind) -> Unit, onDelete: () -> Unit) {
    var menu by remember { mutableStateOf(false) }
    Card(Modifier.fillMaxWidth()) {
        Row(Modifier.padding(start = 16.dp, top = 8.dp, bottom = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(info.name, style = MaterialTheme.typography.titleSmall)
                Text(
                    DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT).format(Date(info.createdMs)),
                    style = MaterialTheme.typography.bodySmall,
                )
                Text(
                    "${info.traces} traces · ${formatDuration(info.durationMs)} · ${formatBytes(info.bytes)}" +
                        if (active) " · recording" else "",
                    style = MaterialTheme.typography.bodySmall,
                )
            }
            Box {
                IconButton(onClick = { menu = true }, enabled = !active) {
                    Icon(Icons.Filled.Share, contentDescription = "Share")
                }
                DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                    ExportKind.entries.forEach { kind ->
                        DropdownMenuItem(
                            text = { Text(kind.label) },
                            onClick = {
                                menu = false
                                onShare(kind)
                            },
                        )
                    }
                }
            }
            IconButton(onClick = onDelete, enabled = !active) {
                Icon(Icons.Filled.Delete, contentDescription = "Delete")
            }
        }
    }
}
