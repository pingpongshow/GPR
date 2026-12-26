package com.gpr1.app.core

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import java.io.BufferedInputStream
import java.io.IOException
import java.io.InputStream
import java.io.OutputStream
import java.net.InetSocketAddress
import java.net.Socket
import java.util.Base64
import java.util.Calendar
import java.util.Locale
import java.util.TimeZone
import kotlin.math.abs
import kotlin.math.min

enum class NtripVersion(val label: String) { V1("NTRIP 1.0"), V2("NTRIP 2.0") }

data class NtripSettings(
    val host: String = "",
    val port: Int = 2101,
    val mountPoint: String = "",
    val user: String = "",
    val password: String = "",
    val version: NtripVersion = NtripVersion.V2,
) {
    val isComplete: Boolean get() = host.isNotBlank() && mountPoint.isNotBlank() && port in 1..65535
}

enum class NtripState { IDLE, CONNECTING, STREAMING, RETRYING }

data class NtripStats(
    val state: NtripState = NtripState.IDLE,
    val bytesPerSecond: Double = 0.0,
    val totalBytes: Long = 0,
    /** Seconds since the last RTCM bytes arrived; null before the first. */
    val correctionAgeS: Double? = null,
    val lastGgaSent: String? = null,
    val error: String? = null,
)

/**
 * NTRIP v1/v2 client. RTCM bytes go to [onRtcm]; [ggaSupplier] provides the GGA sentence sent right
 * after connecting and every 10 s (VRS casters need it). Reconnects with exponential backoff.
 */
class NtripClient(
    private val scope: CoroutineScope,
    private val onRtcm: (ByteArray) -> Unit,
    private val ggaSupplier: () -> String?,
) {
    private val _stats = MutableStateFlow(NtripStats())
    val stats: StateFlow<NtripStats> = _stats.asStateFlow()

    private var job: Job? = null

    @Volatile
    private var socket: Socket? = null

    @Volatile
    private var lastDataMs = 0L

    fun start(settings: NtripSettings) {
        stop()
        lastDataMs = 0L
        _stats.value = NtripStats(state = NtripState.CONNECTING)
        job = scope.launch(Dispatchers.IO) {
            launch { tickStats() }
            var backoffMs = 1_000L
            while (isActive) {
                val dataBefore = lastDataMs
                _stats.update { it.copy(state = NtripState.CONNECTING) }
                val error = try {
                    session(settings)
                    "Caster closed the stream"
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    e.message ?: e.javaClass.simpleName
                }
                if (!isActive) break
                if (lastDataMs != dataBefore) backoffMs = 1_000L
                _stats.update { it.copy(state = NtripState.RETRYING, bytesPerSecond = 0.0, error = error) }
                delay(backoffMs)
                backoffMs = min(backoffMs * 2, 60_000L)
            }
        }
    }

    fun stop() {
        job?.cancel()
        job = null
        closeSocket()
        _stats.update { it.copy(state = NtripState.IDLE, bytesPerSecond = 0.0) }
    }

    /** Unblocks a pending socket read; the session coroutine then winds down. */
    private fun closeSocket() {
        runCatching { socket?.close() }
    }

    private suspend fun tickStats() {
        var lastTotal = _stats.value.totalBytes
        var lastMs = System.currentTimeMillis()
        while (true) {
            delay(1_000)
            val now = System.currentTimeMillis()
            val s = _stats.value
            val rate = (s.totalBytes - lastTotal) * 1000.0 / (now - lastMs).coerceAtLeast(1)
            lastTotal = s.totalBytes
            lastMs = now
            val age = if (lastDataMs > 0) (now - lastDataMs) / 1000.0 else null
            _stats.update { it.copy(bytesPerSecond = rate, correctionAgeS = age) }
        }
    }

    private suspend fun session(s: NtripSettings) {
        val sock = Socket()
        socket = sock
        try {
            stream(sock, s)
        } finally {
            runCatching { sock.close() }
            if (socket === sock) socket = null
        }
    }

    private suspend fun stream(sock: Socket, s: NtripSettings) = coroutineScope {
        sock.connect(InetSocketAddress(s.host, s.port), 10_000)
        sock.soTimeout = 30_000
        val out = sock.getOutputStream()
        val input = BufferedInputStream(sock.getInputStream(), 8192)
        out.write(buildRequest(s, ggaSupplier()).toByteArray(Charsets.ISO_8859_1))
        out.flush()

        val chunked = readResponseHead(input)
        _stats.update { it.copy(state = NtripState.STREAMING, error = null) }

        val ggaJob = launch {
            while (isActive) {
                sendGga(out)
                delay(10_000)
            }
        }
        try {
            val body: InputStream = if (chunked) ChunkedInputStream(input) else input
            val buf = ByteArray(4096)
            while (isActive) {
                val n = body.read(buf)
                if (n < 0) break
                if (n == 0) continue
                lastDataMs = System.currentTimeMillis()
                _stats.update { it.copy(totalBytes = it.totalBytes + n) }
                onRtcm(buf.copyOf(n))
            }
        } finally {
            ggaJob.cancel()
        }
    }

    private fun sendGga(out: OutputStream) {
        val gga = ggaSupplier() ?: return
        synchronized(out) {
            out.write((gga.trimEnd() + "\r\n").toByteArray(Charsets.US_ASCII))
            out.flush()
        }
        _stats.update { it.copy(lastGgaSent = gga.trimEnd()) }
    }

    companion object {
        const val USER_AGENT = "NTRIP GPR1/1.0"

        fun buildRequest(s: NtripSettings, gga: String?): String {
            val mount = s.mountPoint.trim().removePrefix("/")
            val auth = if (s.user.isNotEmpty()) {
                val token = Base64.getEncoder().encodeToString("${s.user}:${s.password}".toByteArray(Charsets.UTF_8))
                "Authorization: Basic $token\r\n"
            } else {
                ""
            }
            return when (s.version) {
                NtripVersion.V1 ->
                    "GET /$mount HTTP/1.0\r\n" +
                        "User-Agent: $USER_AGENT\r\n" +
                        "Accept: */*\r\n" +
                        auth +
                        "Connection: close\r\n\r\n"
                NtripVersion.V2 ->
                    "GET /$mount HTTP/1.1\r\n" +
                        "Host: ${s.host}:${s.port}\r\n" +
                        "Ntrip-Version: Ntrip/2.0\r\n" +
                        "User-Agent: $USER_AGENT\r\n" +
                        (if (gga != null) "Ntrip-GGA: ${gga.trimEnd()}\r\n" else "") +
                        auth +
                        "Connection: close\r\n\r\n"
            }
        }

        /** Validates the caster's reply. Returns true when the body uses chunked transfer encoding. */
        fun readResponseHead(input: BufferedInputStream): Boolean {
            val status = readLine(input) ?: throw IOException("No response from caster")
            when {
                status.startsWith("ICY 200") -> {
                    // v1 casters may start RTCM right after the status line, with or without a blank line.
                    input.mark(2)
                    val a = input.read()
                    val b = input.read()
                    if (a != '\r'.code || b != '\n'.code) input.reset()
                    return false
                }
                status.startsWith("SOURCETABLE") -> throw IOException("Mount point not found (caster sent its source table)")
                !status.matches(Regex("^HTTP/1\\.[01] 200.*")) -> throw IOException("Caster refused: $status")
            }
            var chunked = false
            while (true) {
                val line = readLine(input) ?: throw IOException("Truncated response header")
                if (line.isEmpty()) break
                val colon = line.indexOf(':')
                if (colon > 0 &&
                    line.substring(0, colon).trim().equals("Transfer-Encoding", ignoreCase = true) &&
                    line.substring(colon + 1).contains("chunked", ignoreCase = true)
                ) {
                    chunked = true
                }
            }
            return chunked
        }

        /** Reads one CRLF/LF-terminated header line (ISO-8859-1); null at end of stream. */
        internal fun readLine(input: InputStream): String? {
            val sb = StringBuilder()
            while (true) {
                val c = input.read()
                if (c < 0) return if (sb.isEmpty()) null else sb.toString()
                if (c == '\n'.code) return sb.toString().trimEnd('\r')
                if (sb.length > 8192) throw IOException("Header line too long")
                sb.append(c.toChar())
            }
        }
    }
}

/** HTTP/1.1 chunked transfer decoding for NTRIP v2 streams. */
class ChunkedInputStream(private val input: InputStream) : InputStream() {
    private var remaining = 0
    private var finished = false

    override fun read(): Int {
        val one = ByteArray(1)
        return if (read(one, 0, 1) < 0) -1 else one[0].toInt() and 0xFF
    }

    override fun read(b: ByteArray, off: Int, len: Int): Int {
        if (finished) return -1
        if (remaining == 0) {
            val line = NtripClient.readLine(input) ?: return -1.also { finished = true }
            val sizeText = line.substringBefore(';').trim()
            if (sizeText.isEmpty()) return 0
            remaining = sizeText.toIntOrNull(16) ?: throw IOException("Bad chunk size '$line'")
            if (remaining == 0) {
                finished = true
                return -1
            }
        }
        val n = input.read(b, off, min(len, remaining))
        if (n < 0) return -1
        remaining -= n
        if (remaining == 0) NtripClient.readLine(input)
        return n
    }
}

/** NMEA helpers for GGA upload. */
object Nmea {
    fun checksum(body: String): String {
        var cs = 0
        for (ch in body) cs = cs xor ch.code
        return "%02X".format(cs)
    }

    /** Synthesises a GGA sentence from a NAV sample, with the current UTC time. */
    fun ggaFromNav(nav: Nav, satellites: Int, nowMs: Long = System.currentTimeMillis()): String? {
        if (!nav.hasPosition) return null
        val cal = Calendar.getInstance(TimeZone.getTimeZone("UTC"))
        cal.timeInMillis = nowMs
        val time = String.format(
            Locale.US, "%02d%02d%02d.%02d",
            cal.get(Calendar.HOUR_OF_DAY), cal.get(Calendar.MINUTE), cal.get(Calendar.SECOND),
            cal.get(Calendar.MILLISECOND) / 10,
        )
        val quality = when (nav.fix) {
            2, 3 -> 1
            4 -> 2
            5 -> 5
            6 -> 4
            else -> 0
        }
        val body = String.format(
            Locale.US, "GPGGA,%s,%s,%s,%d,%02d,%.1f,%.1f,M,0.0,M,,",
            time, coord(nav.lat, 2, "N", "S"), coord(nav.lon, 3, "E", "W"), quality,
            satellites.coerceIn(0, 99), 1.0, nav.heightM,
        )
        return "\$" + body + "*" + checksum(body)
    }

    private fun coord(deg: Double, degDigits: Int, pos: String, neg: String): String {
        val a = abs(deg)
        val d = a.toInt()
        val m = (a - d) * 60.0
        val fmt = "%0${degDigits}d%08.5f,%s"
        return String.format(Locale.US, fmt, d, m, if (deg >= 0) pos else neg)
    }
}
