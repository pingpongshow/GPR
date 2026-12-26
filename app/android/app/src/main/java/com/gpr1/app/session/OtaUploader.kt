package com.gpr1.app.session

import android.content.ContentResolver
import android.net.Uri
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okio.BufferedSink
import java.io.IOException
import java.util.concurrent.TimeUnit

enum class OtaTarget(val path: String, val label: String) {
    ESP32("esp32", "ESP32 gateway"),
    STM32("stm32", "STM32 radar"),
}

sealed interface OtaState {
    data object Idle : OtaState
    data class Uploading(val target: OtaTarget, val sent: Long, val total: Long) : OtaState
    data class Done(val target: OtaTarget, val message: String) : OtaState
    data class Failed(val target: OtaTarget, val reason: String) : OtaState
}

/** POSTs a firmware image to `http://<host>/api/ota/<target>` as application/octet-stream. */
class OtaUploader(client: OkHttpClient, private val resolver: ContentResolver) {
    // The STM32 path programs through the ROM bootloader before replying, so allow a long wait.
    private val http = client.newBuilder()
        .writeTimeout(5, TimeUnit.MINUTES)
        .readTimeout(5, TimeUnit.MINUTES)
        .build()

    suspend fun upload(host: String, target: OtaTarget, uri: Uri, onProgress: (Long, Long) -> Unit): String =
        withContext(Dispatchers.IO) {
            val image = resolver.openInputStream(uri)?.use { it.readBytes() }
                ?: throw IOException("Cannot read the selected file")
            if (image.isEmpty()) throw IOException("The selected file is empty")
            val request = Request.Builder()
                .url("http://$host/api/ota/${target.path}")
                .post(ProgressBody(image, onProgress))
                .build()
            http.newCall(request).execute().use { response ->
                val text = response.body?.string().orEmpty().trim()
                if (!response.isSuccessful) throw IOException("HTTP ${response.code}: $text")
                text.ifEmpty { "Upload complete (${image.size} bytes)" }
            }
        }

    private class ProgressBody(
        private val data: ByteArray,
        private val onProgress: (Long, Long) -> Unit,
    ) : RequestBody() {
        override fun contentType(): MediaType = "application/octet-stream".toMediaType()
        override fun contentLength(): Long = data.size.toLong()

        override fun writeTo(sink: BufferedSink) {
            var off = 0
            while (off < data.size) {
                val n = minOf(CHUNK, data.size - off)
                sink.write(data, off, n)
                off += n
                onProgress(off.toLong(), data.size.toLong())
            }
        }

        private companion object {
            const val CHUNK = 16 * 1024
        }
    }
}
