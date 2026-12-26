// NTRIP v1/v2 client: fetches RTCM3 corrections from a caster for the ZED-F9P (relayed through the
// session transport) and uploads the rover position (GGA) every 10 s for VRS / nearest-base casters.
import Foundation
import Network

public struct NtripSettings: Codable, Equatable {
    public var host = ""
    public var port: UInt16 = 2101
    public var mountpoint = ""
    public var username = ""
    public var version2 = true

    public init() {}

    public var isComplete: Bool { !host.isEmpty && !mountpoint.isEmpty }
}

public enum NMEA {
    public static func checksum(_ body: String) -> String {
        String(format: "%02X", body.utf8.reduce(UInt8(0), ^))
    }

    /// $GPGGA from a fused position (used when no GGA sentence has arrived from the receiver).
    public static func gga(lat: Double, lon: Double, altitude: Double, fix: UInt8, sats: UInt8, date: Date = Date()) -> String {
        let c = Calendar(identifier: .gregorian)
        let d = c.dateComponents(in: TimeZone(identifier: "UTC")!, from: date)
        let time = String(format: "%02d%02d%02d.00", d.hour ?? 0, d.minute ?? 0, d.second ?? 0)
        func dm(_ v: Double, _ degDigits: Int) -> String {
            let a = abs(v), deg = floor(a), min = (a - deg) * 60
            return String(format: "%0\(degDigits)d%07.4f", Int(deg), min)
        }
        let quality: Int
        switch fix {
        case 6: quality = 4
        case 5: quality = 5
        case 4: quality = 2
        case 2, 3: quality = 1
        default: quality = 0
        }
        let body = "GPGGA,\(time),\(dm(lat, 2)),\(lat >= 0 ? "N" : "S"),\(dm(lon, 3)),\(lon >= 0 ? "E" : "W")," +
            "\(quality),\(String(format: "%02d", Int(sats))),1.0,\(String(format: "%.1f", altitude)),M,0.0,M,,"
        return "$\(body)*\(checksum(body))"
    }

    /// Latest GGA sentence contained in a block of NMEA text, if any.
    public static func lastGGA(in text: String) -> String? {
        text.split(whereSeparator: \.isNewline).last { $0.hasPrefix("$") && $0.dropFirst(3).hasPrefix("GGA") }
            .map(String.init)
    }
}

/// Decoder for HTTP chunked transfer encoding (NTRIP v2 casters).
public struct ChunkedDecoder {
    private enum Phase { case size, data(Int), dataEnd, done }
    private var phase = Phase.size
    private var line = [UInt8]()

    public init() {}

    public mutating func push(_ bytes: Data) -> Data {
        var out = Data()
        var i = bytes.startIndex
        while i < bytes.endIndex {
            switch phase {
            case .size:
                let b = bytes[i]; i += 1
                if b == 0x0A {
                    let s = String(decoding: line, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
                    line.removeAll()
                    let hex = s.split(separator: ";").first.map(String.init) ?? ""
                    let n = Int(hex, radix: 16) ?? 0
                    phase = n == 0 ? .done : .data(n)
                } else {
                    line.append(b)
                }
            case .data(let n):
                let take = min(n, bytes.endIndex - i)
                out.append(bytes[i..<i + take])
                i += take
                phase = n - take == 0 ? .dataEnd : .data(n - take)
            case .dataEnd:
                let b = bytes[i]; i += 1
                if b == 0x0A { phase = .size }
            case .done:
                return out
            }
        }
        return out
    }
}

public final class NtripClient {
    public enum State: Equatable {
        case idle, connecting, streaming, failed(String)

        public var label: String {
            switch self {
            case .idle: return "Disconnected"
            case .connecting: return "Connecting"
            case .streaming: return "Receiving corrections"
            case .failed(let m): return "Error: \(m)"
            }
        }
    }

    /// Corrections to forward to the receiver (called on the main queue).
    public var onRTCM: ((Data) -> Void)?
    public var onState: ((State) -> Void)?
    /// Current GGA sentence to upload (nil = none available yet).
    public var ggaProvider: (() -> String?)?

    public private(set) var state = State.idle { didSet { let s = state; DispatchQueue.main.async { self.onState?(s) } } }
    public private(set) var bytesReceived = 0
    public private(set) var lastCorrection: Date?

    private let queue = DispatchQueue(label: "gpr.ntrip")
    private var conn: NWConnection?
    private var settings = NtripSettings()
    private var password = ""
    private var headerDone = false
    private var headerBuf = Data()
    private var chunked: ChunkedDecoder?
    private var ggaTimer: DispatchSourceTimer?
    private var wanted = false
    private var retry = 0

    public init() {}

    public func start(_ s: NtripSettings, password: String) {
        queue.async {
            self.settings = s
            self.password = password
            self.wanted = true
            self.retry = 0
            self.open()
        }
    }

    public func stop() {
        queue.async {
            self.wanted = false
            self.close()
            self.state = .idle
        }
    }

    private func open() {
        close()
        guard let port = NWEndpoint.Port(rawValue: settings.port) else {
            state = .failed("bad port")
            return
        }
        state = .connecting
        headerDone = false
        headerBuf.removeAll()
        chunked = nil
        let c = NWConnection(host: NWEndpoint.Host(settings.host), port: port, using: .tcp)
        conn = c
        c.stateUpdateHandler = { [weak self] st in
            guard let self else { return }
            switch st {
            case .ready:
                self.sendRequest()
                self.receive()
            case .failed(let e):
                self.fail(e.localizedDescription)
            case .waiting(let e):
                self.fail(e.localizedDescription)
            default:
                break
            }
        }
        c.start(queue: queue)
    }

    private func close() {
        ggaTimer?.cancel()
        ggaTimer = nil
        conn?.cancel()
        conn = nil
    }

    private func fail(_ msg: String) {
        close()
        state = .failed(msg)
        guard wanted else { return }
        retry += 1
        let delay = min(30.0, pow(2.0, Double(min(retry, 5))))
        queue.asyncAfter(deadline: .now() + delay) { [weak self] in
            guard let self, self.wanted else { return }
            self.open()
        }
    }

    private func sendRequest() {
        let auth = Data("\(settings.username):\(password)".utf8).base64EncodedString()
        var req: String
        if settings.version2 {
            req = "GET /\(settings.mountpoint) HTTP/1.1\r\nHost: \(settings.host)\r\nNtrip-Version: Ntrip/2.0\r\n"
        } else {
            req = "GET /\(settings.mountpoint) HTTP/1.0\r\n"
        }
        req += "User-Agent: NTRIP GPR1/1.0\r\n"
        if !settings.username.isEmpty { req += "Authorization: Basic \(auth)\r\n" }
        if let gga = ggaProvider?() { req += "Ntrip-GGA: \(gga)\r\n" }
        req += "Connection: close\r\n\r\n"
        conn?.send(content: Data(req.utf8), completion: .contentProcessed { _ in })
    }

    private func receive() {
        conn?.receive(minimumIncompleteLength: 1, maximumLength: 16384) { [weak self] data, _, done, err in
            guard let self else { return }
            if let data, !data.isEmpty { self.handle(data) }
            if let err {
                self.fail(err.localizedDescription)
            } else if done {
                self.fail("caster closed the connection")
            } else {
                self.receive()
            }
        }
    }

    private func handle(_ data: Data) {
        var body = data
        if !headerDone {
            headerBuf.append(data)
            let text = String(decoding: headerBuf.prefix(512), as: UTF8.self)
            if text.hasPrefix("ICY 200 OK") {
                // NTRIP v1: "ICY 200 OK\r\n" (sometimes followed by a blank line), then raw RTCM
                var start = headerBuf.firstRange(of: Data("\r\n".utf8))?.upperBound ?? headerBuf.endIndex
                if headerBuf[start...].starts(with: Data("\r\n".utf8)) { start += 2 }
                body = headerBuf[start...]
            } else if let end = headerBuf.firstRange(of: Data("\r\n\r\n".utf8)) {
                let head = String(decoding: headerBuf[..<end.lowerBound], as: UTF8.self)
                guard head.hasPrefix("HTTP/1.") && head.split(separator: " ").dropFirst().first == "200" else {
                    let first = head.split(separator: "\r\n").first.map(String.init) ?? "bad response"
                    wanted = first.contains("401") ? false : wanted   // wrong credentials: do not retry
                    fail(first.contains("SOURCETABLE") ? "unknown mount point" : first)
                    return
                }
                if head.lowercased().contains("transfer-encoding: chunked") { chunked = ChunkedDecoder() }
                body = headerBuf[end.upperBound...]
            } else if headerBuf.count > 4096 {
                fail("no NTRIP response")
                return
            } else {
                return
            }
            headerDone = true
            headerBuf.removeAll()
            retry = 0
            state = .streaming
            startGGA()
        }
        if chunked != nil { body = chunked!.push(Data(body)) }
        guard !body.isEmpty else { return }
        bytesReceived += body.count
        lastCorrection = Date()
        let payload = Data(body)
        DispatchQueue.main.async { self.onRTCM?(payload) }
    }

    private func startGGA() {
        let t = DispatchSource.makeTimerSource(queue: queue)
        t.schedule(deadline: .now() + 1, repeating: 10)
        t.setEventHandler { [weak self] in
            guard let self, let gga = self.ggaProvider?() else { return }
            self.conn?.send(content: Data((gga + "\r\n").utf8), completion: .contentProcessed { _ in })
        }
        t.resume()
        ggaTimer = t
    }
}
