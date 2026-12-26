// Session file reading and exports: SEG-Y rev 1 (time-domain traces with coordinates) and CSV track.
// SEG-Y layout matches tools/gpr_tool.py `segy`.
import Foundation

public struct SessionData {
    public var traces: [Trace] = []
    public var navs: [Nav] = []
    public var marks: [Mark] = []
    public var config: GPRConfig?
}

public enum SessionReader {
    public static func read(_ url: URL) throws -> SessionData {
        var data = try Data(contentsOf: url)
        if data.count >= SessionFormat.headerSize && Array(data.prefix(7)) == Array(SessionFormat.magic.prefix(7)) {
            data = data.dropFirst(SessionFormat.headerSize)
        }
        var dec = FrameDecoder()
        var s = SessionData()
        for f in dec.push(data) {
            switch f.msgType {
            case .trace: if let t = Trace.decode(f.payload) { s.traces.append(t) }
            case .nav: if let n = Nav.decode(f.payload) { s.navs.append(n) }
            case .mark: if let m = Mark.decode(f.payload) { s.marks.append(m) }
            case .getConfig, .setConfig: if let c = GPRConfig.decode(f.payload) { s.config = c }
            default: break
            }
        }
        return s
    }
}

public struct TracePosition: Equatable {
    public var lat: Double
    public var lon: Double
    public var h: Double
}

/// Position of each trace, interpolated from NAV samples by GNSS time (nearest NAV when times are missing).
public func tracePositions(_ traces: [Trace], navs: [Nav]) -> [TracePosition?] {
    let nav = navs.filter { $0.fix >= 2 }.sorted { $0.tGnssNs < $1.tGnssNs }
    guard !nav.isEmpty else { return traces.map { _ in nil } }
    return traces.map { tr in
        let t = tr.tGnssNs
        if t == 0 || nav.count == 1 { return TracePosition(lat: nav[0].lat, lon: nav[0].lon, h: nav[0].hMsl) }
        var lo = 0, hi = nav.count - 1
        if t <= nav[lo].tGnssNs { return TracePosition(lat: nav[lo].lat, lon: nav[lo].lon, h: nav[lo].hMsl) }
        if t >= nav[hi].tGnssNs { return TracePosition(lat: nav[hi].lat, lon: nav[hi].lon, h: nav[hi].hMsl) }
        while hi - lo > 1 {
            let mid = (lo + hi) / 2
            if nav[mid].tGnssNs <= t { lo = mid } else { hi = mid }
        }
        let a = nav[lo], b = nav[hi]
        let f = Double(t - a.tGnssNs) / Double(max(b.tGnssNs - a.tGnssNs, 1))
        return TracePosition(lat: a.lat + (b.lat - a.lat) * f, lon: a.lon + (b.lon - a.lon) * f,
                             h: a.hMsl + (b.hMsl - a.hMsl) * f)
    }
}

/// Time-domain samples of a trace (spectra are converted with the display IFFT).
public func timeSamples(of t: Trace, timeSamples n: Int) -> (samples: [Float], dtNs: Double) {
    if !t.isSpectrum {
        return (t.re, 1e9 / (Double(t.n) * Double(t.fStepKHz) * 1e3))
    }
    return spectrumToTime(re: t.re, im: t.im, timeSamples: n, fStepKHz: t.fStepKHz)
}

public enum Exporter {
    /// SEG-Y rev 1, IEEE float, fixed trace length. Channel `channel` only (traces of one geometry).
    public static func segy(_ s: SessionData, channel: UInt8? = nil, timeSamplesCount: Int = 1024) -> Data {
        let traces = s.traces.filter { channel == nil || $0.channel == channel! }
        let conv = traces.map { timeSamples(of: $0, timeSamples: timeSamplesCount) }
        let ns = conv.map { $0.samples.count }.max() ?? 0
        let dtPs = Int((conv.first?.dtNs ?? 0) * 1000)
        let pos = tracePositions(traces, navs: s.navs)
        var out = Data()
        var text = "C 1 GPR-1 SFCW GPR".padding(toLength: 80, withPad: " ", startingAt: 0)
        for i in 2...40 { text += "C\(String(format: "%2d", i))".padding(toLength: 80, withPad: " ", startingAt: 0) }
        out.append(text.data(using: .ascii)!)
        var bh = [UInt8](repeating: 0, count: 400)
        func be16(_ b: inout [UInt8], _ off: Int, _ v: Int) {
            let u = UInt16(truncatingIfNeeded: v)
            b[off] = UInt8(u >> 8); b[off + 1] = UInt8(u & 0xFF)
        }
        func be32(_ b: inout [UInt8], _ off: Int, _ v: Int) {
            let u = UInt32(truncatingIfNeeded: v)
            for k in 0..<4 { b[off + k] = UInt8((u >> UInt32(24 - 8 * k)) & 0xFF) }
        }
        be16(&bh, 16, max(1, dtPs / 1000))
        be16(&bh, 20, ns)
        be16(&bh, 24, 5)
        be16(&bh, 300, 0x0100)
        be16(&bh, 302, 1)
        out.append(contentsOf: bh)
        for (i, c) in conv.enumerated() {
            var th = [UInt8](repeating: 0, count: 240)
            be32(&th, 0, i + 1)
            be16(&th, 70, -10000)
            be16(&th, 88, 2)
            if let p = pos[i] {
                be32(&th, 72, Int((p.lon * 1e4).rounded()))
                be32(&th, 76, Int((p.lat * 1e4).rounded()))
            }
            be16(&th, 114, ns)
            be16(&th, 116, max(1, dtPs / 1000))
            out.append(contentsOf: th)
            var samples = c.samples
            samples.append(contentsOf: [Float](repeating: 0, count: ns - samples.count))
            for v in samples {
                let u = v.bitPattern.bigEndian
                withUnsafeBytes(of: u) { out.append(contentsOf: $0) }
            }
        }
        return out
    }

    public static func csvTrack(_ s: SessionData) -> String {
        let pos = tracePositions(s.traces, navs: s.navs)
        var lines = ["idx,t_gnss_ns,lat,lon,h_m,channel,flags"]
        for (t, p) in zip(s.traces, pos) {
            let ll = p.map { String(format: "%.8f,%.8f,%.3f", $0.lat, $0.lon, $0.h) } ?? ",,"
            lines.append("\(t.index),\(t.tGnssNs),\(ll),\(t.channel),\(t.flags.rawValue)")
        }
        return lines.joined(separator: "\n") + "\n"
    }
}
