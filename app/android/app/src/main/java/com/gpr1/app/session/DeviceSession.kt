package com.gpr1.app.session

import android.app.Application
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.gpr1.app.core.Ack
import com.gpr1.app.core.CalResult
import com.gpr1.app.core.Commands
import com.gpr1.app.core.Dsp
import com.gpr1.app.core.Enums
import com.gpr1.app.core.ExpCfg
import com.gpr1.app.core.ExpStatus
import com.gpr1.app.core.Export
import com.gpr1.app.core.Frame
import com.gpr1.app.core.GnssRaw
import com.gpr1.app.core.GprConfig
import com.gpr1.app.core.Hello
import com.gpr1.app.core.LogText
import com.gpr1.app.core.Mark
import com.gpr1.app.core.Messages
import com.gpr1.app.core.MsgType
import com.gpr1.app.core.Nav
import com.gpr1.app.core.NavConfig
import com.gpr1.app.core.Nmea
import com.gpr1.app.core.NtripClient
import com.gpr1.app.core.NtripSettings
import com.gpr1.app.core.NtripStats
import com.gpr1.app.core.PodInfo
import com.gpr1.app.core.PowerInfo
import com.gpr1.app.core.ProcessingParams
import com.gpr1.app.core.Protocol
import com.gpr1.app.core.FrameDecoder
import com.gpr1.app.core.RecorderStats
import com.gpr1.app.core.RfiMap
import com.gpr1.app.core.SeqCounter
import com.gpr1.app.core.SessionIndex
import com.gpr1.app.core.SessionInfo
import com.gpr1.app.core.SessionRecorder
import com.gpr1.app.core.Status
import com.gpr1.app.core.Trace
import com.gpr1.app.transport.BleScanner
import com.gpr1.app.transport.BleTransport
import com.gpr1.app.transport.LinkKind
import com.gpr1.app.transport.LinkState
import com.gpr1.app.transport.Transport
import com.gpr1.app.transport.WebSocketTransport
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import java.io.File
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.TimeUnit
import kotlin.math.cos
import kotlin.math.sqrt

data class LinkInfo(
    val kind: LinkKind? = null,
    val peer: String = "",
    val state: LinkState = LinkState.Disconnected,
) {
    val connected: Boolean get() = state == LinkState.Connected
}

data class DecoderStats(val crcErrors: Long = 0, val bytesDropped: Long = 0)

data class LogLine(val timeMs: Long, val source: String, val text: String)

data class TrackPoint(val lat: Double, val lon: Double, val fix: Int)

data class MarkEntry(val traceIdx: Long, val kind: Int, val lat: Double?, val lon: Double?, val timeMs: Long)

enum class ExportKind(val label: String, val extension: String, val mime: String) {
    GPR("Raw session (.gpr)", "gpr", "application/octet-stream"),
    SEGY("SEG-Y (.sgy)", "sgy", "application/octet-stream"),
    CSV("CSV track (.csv)", "csv", "text/csv"),
}

/**
 * The single source of truth for one GPR-1 connection: link, decoded device state, trace buffers,
 * recording, NTRIP relay and OTA. Screens observe the StateFlows and call the command methods.
 */
class DeviceSession(app: Application) : AndroidViewModel(app) {
    private val prefs = AppPreferences(app)
    private val ntripStore = NtripSettingsStore(app)
    private val http = OkHttpClient.Builder()
        .connectTimeout(5, TimeUnit.SECONDS)
        .pingInterval(10, TimeUnit.SECONDS)
        .build()
    private val otaUploader = OtaUploader(http, app.contentResolver)
    private val seq = SeqCounter()
    private val decoder = FrameDecoder()
    private val inbox = Channel<ByteArray>(Channel.UNLIMITED)
    private val sessionsDir = File(app.filesDir, "sessions")
    private val exportsDir = File(app.cacheDir, "exports")
    private val recorder = SessionRecorder(sessionsDir)
    private val traceStore = TraceStore()
    private val renderer = WaterfallRenderer()
    private val preambleFrames = ConcurrentHashMap<Int, ByteArray>()

    @Volatile
    private var transport: Transport? = null
    private var linkJob: Job? = null

    @Volatile
    private var lastTrace: Trace? = null

    @Volatile
    private var lastGga: String? = null

    @Volatile
    private var lastGgaMs = 0L

    @Volatile
    private var lastNavMs = 0L

    val bleScanner = BleScanner(app)

    private val _link = MutableStateFlow(LinkInfo())
    val link: StateFlow<LinkInfo> = _link.asStateFlow()

    private val _hello = MutableStateFlow<Hello?>(null)
    val hello: StateFlow<Hello?> = _hello.asStateFlow()

    private val _status = MutableStateFlow<Status?>(null)
    val status: StateFlow<Status?> = _status.asStateFlow()

    private val _power = MutableStateFlow<PowerInfo?>(null)
    val power: StateFlow<PowerInfo?> = _power.asStateFlow()

    private val _expStatus = MutableStateFlow<ExpStatus?>(null)
    val expStatus: StateFlow<ExpStatus?> = _expStatus.asStateFlow()

    private val _config = MutableStateFlow<GprConfig?>(null)

    /** Effective configuration echoed by the device (after regulatory clamping). */
    val config: StateFlow<GprConfig?> = _config.asStateFlow()

    private val _podInfo = MutableStateFlow<PodInfo?>(null)
    val podInfo: StateFlow<PodInfo?> = _podInfo.asStateFlow()

    private val _calResult = MutableStateFlow<CalResult?>(null)
    val calResult: StateFlow<CalResult?> = _calResult.asStateFlow()

    private val _rfiMap = MutableStateFlow<RfiMap?>(null)
    val rfiMap: StateFlow<RfiMap?> = _rfiMap.asStateFlow()

    private val _nav = MutableStateFlow<Nav?>(null)
    val nav: StateFlow<Nav?> = _nav.asStateFlow()

    private val _track = MutableStateFlow<List<TrackPoint>>(emptyList())
    val track: StateFlow<List<TrackPoint>> = _track.asStateFlow()

    private val _marks = MutableStateFlow<List<MarkEntry>>(emptyList())
    val marks: StateFlow<List<MarkEntry>> = _marks.asStateFlow()

    private val _log = MutableStateFlow<List<LogLine>>(emptyList())
    val log: StateFlow<List<LogLine>> = _log.asStateFlow()

    private val _events = MutableSharedFlow<String>(extraBufferCapacity = 16)

    /** One-shot user notifications (command refused, upload finished…). */
    val events: SharedFlow<String> = _events.asSharedFlow()

    private val _processing = MutableStateFlow(prefs.processing)
    val processing: StateFlow<ProcessingParams> = _processing.asStateFlow()

    private val _channels = MutableStateFlow<List<Int>>(emptyList())

    /** Channel bits seen in received traces, ascending. */
    val channels: StateFlow<List<Int>> = _channels.asStateFlow()

    private val _selectedChannel = MutableStateFlow(1)
    val selectedChannel: StateFlow<Int> = _selectedChannel.asStateFlow()

    private val _waterfall = MutableStateFlow<WaterfallImage?>(null)
    val waterfall: StateFlow<WaterfallImage?> = _waterfall.asStateFlow()

    private val _recording = MutableStateFlow(RecorderStats(false))
    val recording: StateFlow<RecorderStats> = _recording.asStateFlow()

    private val _sessions = MutableStateFlow<List<SessionInfo>>(emptyList())
    val sessions: StateFlow<List<SessionInfo>> = _sessions.asStateFlow()

    private val _draftConfig = MutableStateFlow(prefs.draftConfig)

    /** The Survey screen's editable configuration (persisted, not yet sent). */
    val draftConfig: StateFlow<GprConfig> = _draftConfig.asStateFlow()

    private val _navConfig = MutableStateFlow(prefs.navConfig)
    val navConfig: StateFlow<NavConfig> = _navConfig.asStateFlow()

    private val _ntripSettings = MutableStateFlow(ntripStore.load())
    val ntripSettings: StateFlow<NtripSettings> = _ntripSettings.asStateFlow()

    private val ntrip = NtripClient(
        scope = viewModelScope,
        onRtcm = { bytes -> transport?.sendRtcm(bytes) },
        ggaSupplier = { currentGga() },
    )
    val ntripStats: StateFlow<NtripStats> = ntrip.stats

    private val _ota = MutableStateFlow<OtaState>(OtaState.Idle)
    val ota: StateFlow<OtaState> = _ota.asStateFlow()

    private val _decoderStats = MutableStateFlow(DecoderStats())

    /** Frame-level link health: CRC failures and bytes skipped while resynchronising. */
    val decoderStats: StateFlow<DecoderStats> = _decoderStats.asStateFlow()

    val wifiHost: String get() = prefs.wifiHost

    init {
        viewModelScope.launch(Dispatchers.Default) {
            for (chunk in inbox) {
                if (chunk === RESET) {
                    decoder.reset()
                    continue
                }
                decoder.push(chunk) { onFrame(it) }
                _decoderStats.value = DecoderStats(decoder.crcErrors, decoder.bytesDropped)
            }
        }
        viewModelScope.launch(Dispatchers.Default) {
            _processing.map { it.pipelineKey() }.distinctUntilChanged().collect {
                traceStore.reprocess(_processing.value)
            }
        }
        viewModelScope.launch(Dispatchers.Default) { renderLoop() }
        refreshSessions()
    }

    // ------------------------------------------------------------------ connection

    fun connectWifi(host: String) {
        val h = host.trim().ifEmpty { AppPreferences.DEFAULT_HOST }
        prefs.wifiHost = h
        attach(WebSocketTransport(http, h, seq, this::onBytes), h)
    }

    fun connectBle(address: String, name: String) {
        val device = bleScanner.device(address) ?: return
        bleScanner.stop()
        attach(BleTransport(getApplication<Application>(), device, this::onBytes), name)
    }

    fun disconnect() {
        linkJob?.cancel()
        linkJob = null
        transport?.disconnect()
        transport = null
        _link.value = LinkInfo()
    }

    private fun attach(t: Transport, label: String) {
        disconnect()
        inbox.trySend(RESET)
        transport = t
        linkJob = viewModelScope.launch {
            t.state.collect { state ->
                _link.value = LinkInfo(t.kind, label, state)
                when (state) {
                    LinkState.Connected -> onConnected()
                    is LinkState.Failed -> {
                        addLog("app", "${t.kind.label} link lost: ${state.reason}")
                        delay(RECONNECT_DELAY_MS)
                        if (transport === t) t.connect()
                    }
                    else -> Unit
                }
            }
        }
        t.connect()
    }

    private fun onBytes(bytes: ByteArray) {
        inbox.trySend(bytes)
    }

    private fun onConnected() {
        addLog("app", "Connected")
        send(MsgType.PING)
        send(MsgType.GET_CONFIG)
        send(MsgType.EXPANSION)
    }

    // ------------------------------------------------------------------ receive path

    private fun onFrame(frame: Frame) {
        recorder.write(frame)
        when (frame.type) {
            MsgType.HELLO, MsgType.GET_CONFIG, MsgType.POD_INFO, MsgType.EXP_STATUS ->
                preambleFrames[frame.type] = frame.raw
        }
        when (val m = Messages.decode(frame)) {
            is Hello -> _hello.value = m
            is Status -> _status.value = m
            is PowerInfo -> _power.value = m
            is ExpStatus -> _expStatus.value = m
            is GprConfig -> _config.value = m
            is PodInfo -> _podInfo.value = m
            is CalResult -> onCalResult(m)
            is RfiMap -> _rfiMap.value = m
            is Trace -> onTrace(m)
            is Nav -> onNav(m)
            is Mark -> addMark(m)
            is Ack -> onAck(m)
            is LogText -> addLog("device", m.text)
            is GnssRaw -> m.ggaSentences().lastOrNull()?.let {
                lastGga = it
                lastGgaMs = System.currentTimeMillis()
            }
            null -> Unit
        }
    }

    private fun onTrace(trace: Trace) {
        val h = trace.header
        val time = Dsp.toTime(trace, _config.value?.timeSamples ?: DEFAULT_TIME_SAMPLES)
        traceStore.add(h.channel, h, time, alongTrackM(h.traceIdx), _processing.value)
        lastTrace = trace
        if (h.channel !in _channels.value) {
            _channels.update { (it + h.channel).sorted() }
            if (_selectedChannel.value !in _channels.value) _selectedChannel.value = h.channel
        }
    }

    /** NAV along-track distance when a recent NAV exists, otherwise trace index × spacing. */
    private fun alongTrackM(traceIdx: Long): Double {
        val nav = _nav.value
        if (nav != null && System.currentTimeMillis() - lastNavMs < NAV_STALE_MS && nav.source != 0) {
            return nav.alongTrackMm / 1000.0
        }
        val spacingMm = (_config.value ?: _draftConfig.value).traceSpacingMm
        return traceIdx * spacingMm / 1000.0
    }

    private fun onNav(nav: Nav) {
        _nav.value = nav
        lastNavMs = System.currentTimeMillis()
        if (!nav.hasPosition) return
        val point = TrackPoint(nav.lat, nav.lon, nav.fix)
        val last = _track.value.lastOrNull()
        if (last == null || distanceM(last.lat, last.lon, point.lat, point.lon) >= TRACK_MIN_STEP_M) {
            _track.update { (if (it.size >= TRACK_MAX_POINTS) it.drop(it.size - TRACK_MAX_POINTS + 1) else it) + point }
        }
    }

    private fun onCalResult(c: CalResult) {
        _calResult.value = c
        val what = Enums.label(Enums.calKind, c.kind)
        addLog("device", "$what: ${if (c.result == 0) "ok" else "failed (${c.result})"}")
    }

    private fun onAck(ack: Ack) {
        val what = MsgType.name(ack.ackedType)
        if (!ack.ok) {
            val msg = "$what refused: ${Enums.label(Enums.ackCode, ack.code)}"
            addLog("device", msg)
            _events.tryEmit(msg)
        } else if (ack.ackedType == MsgType.SET_CONFIG) {
            _events.tryEmit("Configuration accepted")
        }
    }

    private fun addMark(m: Mark) {
        val nav = _nav.value?.takeIf { it.hasPosition }
        val entry = MarkEntry(m.traceIdx, m.kind, nav?.lat, nav?.lon, System.currentTimeMillis())
        _marks.update { it + entry }
    }

    private fun addLog(source: String, text: String) {
        val line = LogLine(System.currentTimeMillis(), source, text)
        _log.update { (it + line).takeLast(LOG_LINES) }
    }

    private suspend fun renderLoop() {
        var lastVersion = -1L
        var lastParams: ProcessingParams? = null
        var lastChannel = -1
        while (viewModelScope.isActive) {
            val version = traceStore.version
            val params = _processing.value
            val channel = _selectedChannel.value
            if (version != lastVersion || params != lastParams || channel != lastChannel) {
                _waterfall.value = renderer.render(traceStore, channel, params)
                lastVersion = version
                lastParams = params
                lastChannel = channel
            }
            if (recorder.isRecording()) _recording.value = recorder.stats()
            delay(RENDER_INTERVAL_MS)
        }
    }

    // ------------------------------------------------------------------ commands

    private fun send(type: Int, payload: ByteArray = ByteArray(0)): Boolean {
        val t = transport
        if (t == null || !_link.value.connected) {
            _events.tryEmit("Not connected")
            return false
        }
        val ok = t.send(Protocol.encode(type, payload, seq.next()))
        if (!ok) _events.tryEmit("${MsgType.name(type)} could not be sent")
        return ok
    }

    fun updateDraft(cfg: GprConfig) {
        _draftConfig.value = cfg
        prefs.draftConfig = cfg
    }

    fun sendConfig(cfg: GprConfig) {
        updateDraft(cfg)
        send(MsgType.SET_CONFIG, cfg.encode())
    }

    fun requestConfig() = send(MsgType.GET_CONFIG)
    fun startScan() = send(MsgType.START)
    fun stopScan() = send(MsgType.STOP)
    fun calibrate(kind: Int) = send(MsgType.CALIBRATE, Commands.calibrate(kind))
    fun power(action: Int) = send(MsgType.POWER, Commands.power(action))
    fun beep(ms: Int = 300) = send(MsgType.BEEP, Commands.beep(ms))
    fun sdLog(start: Boolean, name: String = "") = send(MsgType.LOG, Commands.log(start, name))
    fun setExpansion(cfg: ExpCfg) = send(MsgType.EXPANSION, cfg.encode())
    fun requestExpansionStatus() = send(MsgType.EXPANSION)

    fun setNav(cfg: NavConfig) {
        _navConfig.value = cfg
        prefs.navConfig = cfg
        send(MsgType.SET_NAV, cfg.encode())
    }

    /** App mark: kept locally and, while recording, written into the session as a MARK frame. */
    fun mark() {
        val t = lastTrace?.header
        val m = Mark(t?.traceIdx ?: 0L, t?.tGnssNs ?: (_nav.value?.tGnssNs ?: 0L), Mark.KIND_APP)
        addMark(m)
        if (recorder.isRecording()) {
            recorder.writeLocal(Protocol.encode(MsgType.MARK, m.encode(), seq.next(), Protocol.FLAG_FROM_APP))
        }
    }

    fun clearTrack() {
        _track.value = emptyList()
    }

    // ------------------------------------------------------------------ processing / display

    fun setProcessing(p: ProcessingParams) {
        _processing.value = p
        prefs.processing = p
    }

    fun selectChannel(channel: Int) {
        _selectedChannel.value = channel
    }

    // ------------------------------------------------------------------ recording / projects

    fun startRecording() {
        val preamble = listOf(MsgType.HELLO, MsgType.GET_CONFIG, MsgType.POD_INFO, MsgType.EXP_STATUS)
            .mapNotNull { preambleFrames[it] }
        val file = recorder.start(preamble)
        _recording.value = recorder.stats()
        addLog("app", "Recording to ${file.name}")
    }

    fun stopRecording() {
        val info = recorder.stop()
        _recording.value = recorder.stats()
        if (info != null) addLog("app", "Saved ${info.name}: ${info.traces} traces")
        refreshSessions()
    }

    fun refreshSessions() {
        viewModelScope.launch(Dispatchers.IO) { _sessions.value = SessionIndex.list(sessionsDir) }
    }

    fun deleteSession(info: SessionInfo) {
        viewModelScope.launch(Dispatchers.IO) {
            SessionIndex.delete(info)
            _sessions.value = SessionIndex.list(sessionsDir)
        }
    }

    /** Produces the file to share for [kind]; raw sessions are shared as-is. */
    suspend fun export(info: SessionInfo, kind: ExportKind): File = withContext(Dispatchers.IO) {
        exportsDir.mkdirs()
        val out = File(exportsDir, "${info.name}.${kind.extension}")
        when (kind) {
            ExportKind.GPR -> info.file
            ExportKind.SEGY -> {
                val timeSamples = (_config.value ?: _draftConfig.value).timeSamples
                val r = Export.segy(info.file, out, timeSamples)
                if (r.traces == 0) throw IllegalStateException("No traces to export")
                out
            }
            ExportKind.CSV -> Export.csv(info.file, out).file
        }
    }

    // ------------------------------------------------------------------ NTRIP

    fun startNtrip(settings: NtripSettings) {
        ntripStore.save(settings)
        _ntripSettings.value = settings
        ntrip.start(settings)
        addLog("app", "NTRIP ${settings.host}:${settings.port}/${settings.mountPoint}")
    }

    fun stopNtrip() = ntrip.stop()

    fun saveNtripSettings(settings: NtripSettings) {
        ntripStore.save(settings)
        _ntripSettings.value = settings
    }

    /** Latest GGA from the receiver (≤ 30 s old), otherwise synthesised from NAV. */
    private fun currentGga(): String? {
        val gga = lastGga
        if (gga != null && System.currentTimeMillis() - lastGgaMs < GGA_MAX_AGE_MS) return gga
        val nav = _nav.value ?: return null
        return Nmea.ggaFromNav(nav, _status.value?.gnssSats ?: 0)
    }

    // ------------------------------------------------------------------ OTA

    fun uploadOta(target: OtaTarget, uri: Uri) {
        val t = transport as? WebSocketTransport
        if (t == null || !_link.value.connected) {
            _ota.value = OtaState.Failed(target, "Firmware upload needs a Wi-Fi connection")
            return
        }
        if (_ota.value is OtaState.Uploading) return
        viewModelScope.launch {
            _ota.value = OtaState.Uploading(target, 0, 0)
            _ota.value = try {
                val msg = otaUploader.upload(t.host, target, uri) { sent, total ->
                    _ota.value = OtaState.Uploading(target, sent, total)
                }
                addLog("app", "${target.label} OTA: $msg")
                OtaState.Done(target, msg)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                OtaState.Failed(target, e.message ?: e.javaClass.simpleName)
            }
        }
    }

    override fun onCleared() {
        ntrip.stop()
        recorder.stop()
        bleScanner.stop()
        disconnect()
        inbox.close()
        super.onCleared()
    }

    private companion object {
        val RESET = ByteArray(0)
        const val DEFAULT_TIME_SAMPLES = 1024
        const val LOG_LINES = 200
        const val TRACK_MAX_POINTS = 20_000
        const val TRACK_MIN_STEP_M = 0.2
        const val NAV_STALE_MS = 2_000L
        const val GGA_MAX_AGE_MS = 30_000L
        const val RENDER_INTERVAL_MS = 66L
        const val RECONNECT_DELAY_MS = 3_000L

        /** Equirectangular approximation; accurate to well under 1 % over track-point spacings. */
        fun distanceM(lat1: Double, lon1: Double, lat2: Double, lon2: Double): Double {
            val k = Math.toRadians(1.0) * 6_371_000.0
            val dy = (lat2 - lat1) * k
            val dx = (lon2 - lon1) * k * cos(Math.toRadians((lat1 + lat2) / 2))
            return sqrt(dx * dx + dy * dy)
        }
    }
}
