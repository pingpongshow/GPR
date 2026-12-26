// Connection to one GPR-1: message dispatch, per-channel trace buffers, recording, NTRIP relay, OTA.
import Combine
import Foundation
import Security

struct LogLine: Identifiable {
    let id = UUID()
    let date: Date
    let text: String
}

/// Processed history of one Tx/Rx channel for the waterfall.
final class ChannelBuffer {
    struct Column {
        var raw: [Float]            // time trace as received / converted
        var dtNs: Double
        var x: Double               // along-track position (m)
        var index: UInt32
        var flags: TraceFlags
        var display: [Float]        // normalised 0...1
        var filtered: [Float]       // processed amplitude (A-scan)
    }

    let capacity: Int
    private(set) var columns: [Column] = []
    let processor: ColumnProcessor

    init(capacity: Int, params: ProcessingParams) {
        self.capacity = capacity
        processor = ColumnProcessor(params: params)
    }

    func append(raw: [Float], dtNs: Double, x: Double, index: UInt32, flags: TraceFlags) {
        let f = processor.filter(raw, dtNs: dtNs)
        columns.append(Column(raw: raw, dtNs: dtNs, x: x, index: index, flags: flags,
                              display: processor.normalise(f), filtered: f))
        if columns.count > capacity { columns.removeFirst(columns.count - capacity) }
    }

    func reprocess(_ p: ProcessingParams) {
        processor.update(p)
        processor.reset()
        for i in columns.indices {
            let f = processor.filter(columns[i].raw, dtNs: columns[i].dtNs)
            columns[i].filtered = f
            columns[i].display = processor.normalise(f)
        }
    }

    func clear() {
        columns.removeAll()
        processor.reset()
    }
}

/// Thread-safe holder for the latest GGA sentence (read on the NTRIP queue).
private final class GGACache {
    private let lock = NSLock()
    private var value: String?
    func set(_ s: String?) { lock.lock(); value = s; lock.unlock() }
    func get() -> String? { lock.lock(); defer { lock.unlock() }; return value }
}

enum Keychain {
    static func set(_ value: String, account: String) {
        let q: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrAccount as String: account]
        SecItemDelete(q as CFDictionary)
        var add = q
        add[kSecValueData as String] = Data(value.utf8)
        add[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlock
        SecItemAdd(add as CFDictionary, nil)
    }

    static func get(account: String) -> String {
        let q: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrAccount as String: account,
                                kSecReturnData as String: true, kSecMatchLimit as String: kSecMatchLimitOne]
        var out: AnyObject?
        guard SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess, let d = out as? Data else { return "" }
        return String(decoding: d, as: UTF8.self)
    }
}

/// UserDefaults-backed Codable value.
@propertyWrapper
struct Stored<T: Codable> {
    let key: String
    let initial: T
    var wrappedValue: T {
        get {
            guard let d = UserDefaults.standard.data(forKey: key), let v = try? JSONDecoder().decode(T.self, from: d) else {
                return initial
            }
            return v
        }
        set { UserDefaults.standard.set(try? JSONEncoder().encode(newValue), forKey: key) }
    }
}

@MainActor
final class DeviceSession: ObservableObject {
    // connection
    @Published private(set) var state = TransportState.disconnected
    @Published private(set) var transportKind: TransportKind?
    @Published private(set) var deviceName = ""
    // device state
    @Published private(set) var hello: Hello?
    @Published private(set) var status: Status?
    @Published private(set) var power: PowerInfo?
    @Published private(set) var expStatus: ExpStatus?
    @Published private(set) var effectiveConfig: GPRConfig?
    @Published private(set) var pod: PodInfo?
    @Published private(set) var calResult: CalResult?
    @Published private(set) var rfiMap: [UInt8] = []
    @Published private(set) var lastNav: Nav?
    @Published private(set) var track: [Nav] = []
    @Published private(set) var marks: [Mark] = []
    @Published private(set) var log: [LogLine] = []
    @Published private(set) var lastAck: Ack?
    // traces
    @Published private(set) var renderTick = 0
    @Published private(set) var channelsSeen: [UInt8] = []
    @Published var selectedChannel: UInt8 = 1
    @Published var processing: ProcessingParams { didSet { persistProcessing(); reprocessAll() } }
    // recording
    @Published private(set) var recording = false
    @Published private(set) var recordedTraces = 0
    // NTRIP
    @Published private(set) var ntripState = NtripClient.State.idle
    @Published private(set) var ntripBytes = 0
    @Published private(set) var ntripLastCorrection: Date?
    // OTA
    @Published private(set) var otaProgress: Double?
    @Published private(set) var otaMessage: String?

    @Stored(key: "wifiHost", initial: "gpr.local") var wifiHost: String
    @Stored(key: "surveyConfig", initial: GPRConfig()) var surveyConfig: GPRConfig
    @Stored(key: "navConfig", initial: NavConfig()) var navConfig: NavConfig
    @Stored(key: "ntripSettings", initial: NtripSettings()) var ntripSettings: NtripSettings

    let ble = BLECentral()
    let store = SessionStore()

    private var transport: GPRTransport?
    private var decoder = FrameDecoder()
    private var seq: UInt16 = 0
    private var buffers: [UInt8: ChannelBuffer] = [:]
    private let recorder = Recorder()
    private let ntrip = NtripClient()
    private let gga = GGACache()
    private var renderPending = false
    private var nmeaTail = ""
    private var bleCancellable: AnyCancellable?
    private var otaObservation: NSKeyValueObservation?
    private var reprocessWork: DispatchWorkItem?

    static let bufferColumns = 1200

    init() {
        processing = DeviceSession.loadProcessing()
        ntrip.onRTCM = { [weak self] d in self?.transport?.sendRTCM(d) }
        ntrip.onState = { [weak self] s in
            guard let self else { return }
            self.ntripState = s
            self.ntripBytes = self.ntrip.bytesReceived
            self.ntripLastCorrection = self.ntrip.lastCorrection
        }
        let cache = gga
        ntrip.ggaProvider = { cache.get() }
        bleCancellable = ble.objectWillChange.sink { [weak self] _ in self?.objectWillChange.send() }
        Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in
            Task { @MainActor in
                guard let self else { return }
                self.ntripBytes = self.ntrip.bytesReceived
                self.ntripLastCorrection = self.ntrip.lastCorrection
            }
        }
    }

    // MARK: connection

    var isConnected: Bool { state == .connected }

    func connectWiFi(host: String) {
        wifiHost = host
        attach(WebSocketTransport(host: host), name: host)
    }

    func connectBLE(_ d: DiscoveredDevice) {
        guard let t = ble.transport(for: d.id) else { return }
        attach(t, name: d.name)
    }

    func disconnect() {
        transport?.disconnect()
        transport = nil
        transportKind = nil
        state = .disconnected
    }

    private func attach(_ t: GPRTransport, name: String) {
        transport?.disconnect()
        decoder = FrameDecoder()
        transport = t
        transportKind = t.kind
        deviceName = name
        t.onBytes = { [weak self] d in self?.ingest(d) }
        t.onState = { [weak self] s in
            guard let self else { return }
            self.state = s
            if s == .connected { self.onConnected() }
        }
        t.connect()
    }

    private func onConnected() {
        addLog("Connected via \(transportKind?.rawValue ?? "?")")
        send(.ping)
        send(.getConfig)
        send(.expansion)
        sendNavConfig(navConfig)
    }

    // MARK: commands

    @discardableResult
    func send(_ type: MsgType, _ payload: Data = Data()) -> UInt16 {
        seq &+= 1
        let f = Frame(type: type.rawValue, flags: 0x80, seq: seq, payload: payload)
        transport?.send(frame: f.encoded())
        return seq
    }

    func sendConfig(_ c: GPRConfig) {
        surveyConfig = c
        send(.setConfig, c.encode())
    }

    func start() { send(.start) }
    func stop() { send(.stop) }
    func calibrate(_ k: CalKind) { send(.calibrate, Data([k.rawValue])) }
    func powerAction(_ a: PowerAction) { send(.power, Data([a.rawValue])) }
    func sdLog(_ on: Bool) { send(.log, Commands.log(start: on)) }
    func beep(_ ms: UInt16 = 100) { send(.beep, Commands.beep(ms: ms)) }
    func requestExpansionStatus() { send(.expansion) }
    func setExpansion(_ c: ExpConfig) { send(.expansion, c.encode()) }

    func sendNavConfig(_ c: NavConfig) {
        navConfig = c
        send(.setNav, c.encode())
    }

    /// App-side mark on the latest trace (stored in the recording; the MARK button on the handle is separate).
    func addMark() {
        let idx = buffers[selectedChannel]?.columns.last?.index ?? 0
        var w = ByteWriter()
        w.u32(idx)
        w.i64(lastNav?.tGnssNs ?? 0)
        w.u8(1)
        w.zeros(3)
        let f = Frame(type: MsgType.mark.rawValue, payload: w.data)
        recorder.append(f)
        if let m = Mark.decode(f.payload) { marks.append(m) }
        beep(40)
    }

    // MARK: incoming

    private func ingest(_ d: Data) {
        for f in decoder.push(d) { handle(f) }
    }

    private func handle(_ f: Frame) {
        if recording && f.type != MsgType.logText.rawValue {
            recorder.append(f)
            recordedTraces = recorder.traces
        }
        guard let t = f.msgType else { return }
        switch t {
        case .hello: hello = Hello.decode(f.payload)
        case .status: status = Status.decode(f.payload)
        case .powerInfo: power = PowerInfo.decode(f.payload)
        case .expStatus: expStatus = ExpStatus.decode(f.payload)
        case .getConfig, .setConfig: if let c = GPRConfig.decode(f.payload) { effectiveConfig = c }
        case .podInfo: pod = PodInfo.decode(f.payload)
        case .calResult:
            calResult = CalResult.decode(f.payload)
            if let c = calResult { addLog("Calibration \(CalKind(rawValue: c.kind)?.label ?? "?"): \(c.result == 0 ? "OK" : "failed")") }
        case .rfiMap: rfiMap = Commands.rfiMap(f.payload)
        case .mark: if let m = Mark.decode(f.payload) { marks.append(m) }
        case .nav: if let n = Nav.decode(f.payload) { handleNav(n) }
        case .trace: if let tr = Trace.decode(f.payload) { handleTrace(tr) }
        case .logText: addLog(String(decoding: f.payload, as: UTF8.self))
        case .gnssRaw: handleNMEA(f.payload)
        case .ack:
            lastAck = Ack.decode(f.payload)
            if let a = lastAck, a.code != 0 {
                addLog("Command 0x\(String(a.ackedType, radix: 16)) rejected: \(a.codeLabel)")
            }
        default: break
        }
    }

    private func handleNav(_ n: Nav) {
        lastNav = n
        if n.fix >= 2 {
            if let last = track.last, abs(last.lat - n.lat) < 1e-8 && abs(last.lon - n.lon) < 1e-8 {
                // stationary: do not grow the track
            } else {
                track.append(n)
                if track.count > 50_000 { track.removeFirst(10_000) }
            }
        }
        if nmeaTail.isEmpty && n.fix >= 2 {
            gga.set(NMEA.gga(lat: n.lat, lon: n.lon, altitude: n.hMsl, fix: n.fix, sats: status?.gnssSats ?? 0))
        }
    }

    private func handleNMEA(_ p: Data) {
        guard let text = String(data: p, encoding: .ascii), text.contains("$") else { return }
        if let s = NMEA.lastGGA(in: text) {
            nmeaTail = s
            gga.set(s)
        }
    }

    private func handleTrace(_ t: Trace) {
        let n = Int(effectiveConfig?.timeSamples ?? 1024)
        let (samples, dt) = timeSamples(of: t, timeSamples: n)
        let spacing = Double(effectiveConfig?.traceSpacingMm ?? 20) / 1000
        let buf = buffer(for: t.channel)
        let x = lastNav.map { $0.alongTrack } ?? Double(buf.columns.count) * spacing
        buf.append(raw: samples, dtNs: dt, x: x, index: t.index, flags: t.flags)
        if !channelsSeen.contains(t.channel) {
            channelsSeen.append(t.channel)
            channelsSeen.sort()
            if channelsSeen.count == 1 { selectedChannel = t.channel }
        }
        scheduleRender()
    }

    private func buffer(for ch: UInt8) -> ChannelBuffer {
        if let b = buffers[ch] { return b }
        let b = ChannelBuffer(capacity: DeviceSession.bufferColumns, params: processing)
        buffers[ch] = b
        return b
    }

    var currentBuffer: ChannelBuffer? { buffers[selectedChannel] }

    func clearTraces() {
        buffers.values.forEach { $0.clear() }
        scheduleRender()
    }

    private func scheduleRender() {
        guard !renderPending else { return }
        renderPending = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.05) { [weak self] in
            guard let self else { return }
            self.renderPending = false
            self.renderTick &+= 1
        }
    }

    /// Re-filters the stored history; debounced so slider drags do not re-process every tick.
    private func reprocessAll() {
        reprocessWork?.cancel()
        let work = DispatchWorkItem { [weak self] in
            guard let self else { return }
            self.buffers.values.forEach { $0.reprocess(self.processing) }
            self.scheduleRender()
        }
        reprocessWork = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.12, execute: work)
    }

    private func addLog(_ s: String) {
        log.append(LogLine(date: Date(), text: s))
        if log.count > 300 { log.removeFirst(log.count - 300) }
    }

    // MARK: recording

    func toggleRecording() {
        if recording {
            recorder.stop()
            recording = false
            addLog("Recording saved (\(recorder.traces) traces)")
        } else {
            do {
                try recorder.start(at: store.newURL())
                if let c = effectiveConfig { recorder.append(Frame(type: MsgType.getConfig.rawValue, payload: c.encode())) }
                recording = true
                recordedTraces = 0
            } catch {
                addLog("Cannot record: \(error.localizedDescription)")
            }
        }
    }

    // MARK: NTRIP

    var ntripPassword: String {
        get { Keychain.get(account: "ntrip") }
        set { Keychain.set(newValue, account: "ntrip") }
    }

    func startNtrip(_ s: NtripSettings, password: String) {
        ntripSettings = s
        ntripPassword = password
        ntrip.start(s, password: password)
    }

    func stopNtrip() { ntrip.stop() }

    // MARK: OTA (Wi-Fi only)

    enum OTATarget: String { case esp32, stm32 }

    func uploadFirmware(_ file: URL, target: OTATarget) {
        guard let ws = transport as? WebSocketTransport, let base = ws.baseURL else {
            otaMessage = "Firmware update needs the Wi-Fi connection"
            return
        }
        let access = file.startAccessingSecurityScopedResource()
        defer { if access { file.stopAccessingSecurityScopedResource() } }
        guard let body = try? Data(contentsOf: file), !body.isEmpty else {
            otaMessage = "Cannot read the firmware file"
            return
        }
        var req = URLRequest(url: base.appendingPathComponent("api/ota/\(target.rawValue)"))
        req.httpMethod = "POST"
        req.setValue("application/octet-stream", forHTTPHeaderField: "Content-Type")
        req.timeoutInterval = 120
        otaProgress = 0
        otaMessage = "Uploading \(body.count / 1024) KB to the \(target.rawValue.uppercased())…"
        let task = URLSession.shared.uploadTask(with: req, from: body) { [weak self] data, resp, err in
            Task { @MainActor in
                guard let self else { return }
                self.otaProgress = nil
                let code = (resp as? HTTPURLResponse)?.statusCode ?? 0
                if let err {
                    self.otaMessage = "Upload failed: \(err.localizedDescription)"
                } else if code == 200 {
                    self.otaMessage = "Update accepted; the \(target.rawValue.uppercased()) is restarting."
                } else {
                    self.otaMessage = "Update rejected (HTTP \(code)) \(String(decoding: data ?? Data(), as: UTF8.self))"
                }
            }
        }
        otaObservation = task.progress.observe(\.fractionCompleted) { [weak self] p, _ in
            let f = p.fractionCompleted
            Task { @MainActor in self?.otaProgress = f }
        }
        task.resume()
    }

    // MARK: persistence

    private static func loadProcessing() -> ProcessingParams {
        guard let d = UserDefaults.standard.data(forKey: "processing"),
              let p = try? JSONDecoder().decode(ProcessingParams.self, from: d) else { return ProcessingParams() }
        return p
    }

    private func persistProcessing() {
        UserDefaults.standard.set(try? JSONEncoder().encode(processing), forKey: "processing")
    }
}
