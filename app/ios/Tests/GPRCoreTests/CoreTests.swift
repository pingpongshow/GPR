import Foundation
import XCTest

@testable import GPRCore

private func hex(_ d: Data) -> String { d.map { String(format: "%02x", $0) }.joined() }
private func unhex(_ s: String) -> Data {
    var d = Data()
    var i = s.startIndex
    while i < s.endIndex {
        let j = s.index(i, offsetBy: 2)
        d.append(UInt8(s[i..<j], radix: 16)!)
        i = j
    }
    return d
}

final class ProtocolTests: XCTestCase {
    // vectors from tools/gpr_tool.py (docs/08_mobile_apps.md §3)
    func testCRC() {
        XCTAssertEqual(gprCRC16(Array("123456789".utf8)), 0x29B1)
    }

    func testPingVector() {
        XCTAssertEqual(hex(Frame(type: MsgType.ping.rawValue, seq: 1).encoded()), "47503100000001007cb3")
    }

    func testExpansionVector() {
        var c = ExpConfig()
        c.accPower = true; c.syncRole = .master; c.externalRef = true; c.clkOut = true
        let f = Frame(type: MsgType.expansion.rawValue, seq: 0x1234, payload: c.encode())
        XCTAssertEqual(hex(f.encoded()), "47502b00080034120101000101000000f1bc")
    }

    func testConfigVector() {
        let f = Frame(type: MsgType.setConfig.rawValue, seq: 7, payload: GPRConfig().encode())
        XCTAssertEqual(hex(f.encoded()),
                       "4750200020000700a086010040ac2700000178003c00f6ff0101000114000000000100040101010000bf")
    }

    func testDecoderResyncAndCRC() {
        let a = Frame(type: MsgType.ping.rawValue, seq: 1).encoded()
        let b = Frame(type: MsgType.beep.rawValue, seq: 2, payload: Commands.beep(ms: 100)).encoded()
        var bad = b
        bad[bad.count - 1] ^= 0xFF
        var stream = Data([0x00, 0x47, 0x47, 0x13])
        stream.append(a); stream.append(Data([0x50, 0x47])); stream.append(bad); stream.append(b)
        var d = FrameDecoder()
        let frames = d.push(stream)
        XCTAssertEqual(frames.map { $0.seq }, [1, 2])
        XCTAssertEqual(frames[1].payload, Commands.beep(ms: 100))
        XCTAssertEqual(d.crcErrors, 1)
    }

    func testDecoderByteAtATime() {
        let f = Frame(type: MsgType.setConfig.rawValue, seq: 9, payload: GPRConfig().encode())
        var d = FrameDecoder()
        var got: [Frame] = []
        for b in f.encoded() { if let x = d.push(byte: b) { got.append(x) } }
        XCTAssertEqual(got, [f])
    }
}

final class MessageTests: XCTestCase {
    func testConfigRoundTrip() {
        var c = GPRConfig()
        c.fStartKHz = 50_000; c.fStopKHz = 3_000_000; c.nSteps = 512; c.txPowerDbm = -3; c.trigger = 3; c.region = 1
        c.rfiAvoid = false
        XCTAssertEqual(c.encode().count, GPRConfig.size)
        XCTAssertEqual(GPRConfig.decode(c.encode()), c)
    }

    func testPowerInfoLayout() {
        var w = ByteWriter()
        w.u16(20000); w.u16(2100); w.u16(8100); w.u16(8000); w.i16(1500); w.u8(1); w.u8(2); w.u16(20000); w.u16(2250)
        w.u8(57); w.u8(98); w.u16(3100); w.u16(5400); w.u16(0xFFFF); w.u16(95); w.i8(26); w.i8(41); w.u16(0x0102)
        w.u16(0)
        XCTAssertEqual(w.data.count, PowerInfo.size)
        let p = PowerInfo.decode(w.data)!
        XCTAssertEqual(p.socPct, 57)
        XCTAssertEqual(p.inputLabel, "USB-C")
        XCTAssertEqual(p.pdMa, 2250)
        XCTAssertEqual(p.timeToFullMin, 95)
        XCTAssertEqual(p.chargerFaults, 0x0102)
        XCTAssertEqual(p.faults, ["VAC1 overvoltage"])
        XCTAssertTrue(p.charging)
    }

    func testStatusAndTrace() {
        var w = ByteWriter()
        w.u32(1000); w.u16(7900); w.i16(-400); w.u8(80); w.u8(0); w.i8(30); w.u8(2); w.u8(1); w.u8(6); w.u8(21)
        w.u8(1); w.u16(1 << 12); w.u16(237); w.u32(55); w.u32(1000)
        XCTAssertEqual(w.data.count, Status.size)
        let s = Status.decode(w.data)!
        XCTAssertEqual(s.traceRate, 23.7, accuracy: 1e-4)
        XCTAssertEqual(errorList(s.errors), ["Reference lost"])

        var t = ByteWriter()
        t.u32(5); t.i32(0); t.i32(0); t.u32(1000); t.i32(12); t.u8(1); t.u8(1); t.u16(4); t.u32(100_000); t.u32(10_000)
        t.f32(0.5); t.u16(0x20); t.u8(0); t.u8(0); t.u16(3); t.u16(0)
        XCTAssertEqual(t.data.count, Trace.headerSize)
        for v: Int16 in [1, -2, 3, -4] { t.i16(v) }
        let tr = Trace.decode(t.data)!
        XCTAssertEqual(tr.re, [0.5, -1, 1.5, -2])
        XCTAssertTrue(tr.flags.contains(.marked))
    }

    func testExpStatus() {
        var w = ByteWriter()
        var c = ExpConfig()
        c.syncRole = .follower
        w.bytes(c.encode()); w.u32(10_000_000); w.u32(9_999_990); w.u32(7); w.u32(0); w.u32(0xC22539); w.u32(65536)
        let s = ExpStatus.decode(w.data)!
        XCTAssertEqual(w.data.count, ExpStatus.size)
        XCTAssertEqual(s.config.syncRole, .follower)
        XCTAssertEqual(s.xmemSizeKB, 65536)
    }
}

final class ProcessingTests: XCTestCase {
    func testFFTImpulse() {
        var re = [Double](repeating: 0, count: 16), im = re
        re[0] = 1
        fft(&re, &im)
        XCTAssertTrue(re.allSatisfy { abs($0 - 1) < 1e-12 })
        fft(&re, &im, inverse: true)
        XCTAssertEqual(re[0], 1, accuracy: 1e-12)
        XCTAssertEqual(re[5], 0, accuracy: 1e-12)
    }

    func testSpectrumToTimeRecoversDelay() {
        // reflector at 20 ns: S(f_k) = exp(-j 2 pi f_k tau), 256 steps of 10 MHz
        let n = 256, step: UInt32 = 10_000, tau = 20.0
        var re = [Float](), im = [Float]()
        for k in 0..<n {
            let f = 100e6 + Double(k) * Double(step) * 1e3
            let ph = -2 * Double.pi * f * tau * 1e-9
            re.append(Float(cos(ph))); im.append(Float(sin(ph)))
        }
        let (x, dt) = spectrumToTime(re: re, im: im, timeSamples: 1024, fStepKHz: step)
        let peak = x.indices.max { abs(x[$0]) < abs(x[$1]) }!
        XCTAssertEqual(Double(peak) * dt, tau, accuracy: dt)
    }

    func testHyperbolaFit() {
        let eps = 9.0, v = speedOfLightMPerNs / sqrt(eps), depth = 0.8
        let t0 = 2 * depth / v
        let x1 = 0.6
        let t1 = sqrt(t0 * t0 + pow(2 * x1 / v, 2))
        let fit = fitHyperbola(apex: (0, t0), limb: (x1, t1))!
        XCTAssertEqual(fit.epsR, eps, accuracy: eps * 0.01)
        XCTAssertEqual(fit.apexDepthM, depth, accuracy: 0.01)
        XCTAssertEqual(depthMeters(timeNs: t0, epsR: eps), depth, accuracy: 1e-9)
    }

    func testDewowAndBackground() {
        let x = [Float](repeating: 3, count: 100)
        XCTAssertTrue(dewow(x, window: 11).allSatisfy { abs($0) < 1e-6 })
        let bg = BackgroundRemover(depth: 4)
        _ = bg.apply(x)
        XCTAssertTrue(bg.apply(x).allSatisfy { abs($0) < 1e-6 })
    }

    func testColorMaps() {
        for m in ColorMapKind.allCases { XCTAssertEqual(m.lut.count, 256) }
        XCTAssertEqual(ColorMapKind.gray.lut[0], 0xFF00_0000)
        XCTAssertEqual(ColorMapKind.gray.lut[255], 0xFFFF_FFFF)
    }
}

final class NtripTests: XCTestCase {
    func testChunked() {
        var d = ChunkedDecoder()
        let a = d.push(Data("4\r\nRTCM\r\n3\r\nabc".utf8))
        let b = d.push(Data("\r\n0\r\n\r\n".utf8))
        XCTAssertEqual(String(decoding: a + b, as: UTF8.self), "RTCMabc")
    }

    func testGGA() {
        let s = NMEA.gga(lat: 47.5, lon: -122.25, altitude: 12.3, fix: 6, sats: 18,
                         date: Date(timeIntervalSince1970: 3600 + 120 + 3))
        XCTAssertTrue(s.hasPrefix("$GPGGA,010203.00,4730.0000,N,12215.0000,W,4,18,1.0,12.3,M,0.0,M,,*"), s)
        let body = s.dropFirst().split(separator: "*")[0]
        XCTAssertEqual(String(s.suffix(2)), NMEA.checksum(String(body)))
        XCTAssertEqual(NMEA.lastGGA(in: "$GNRMC,x\r\n\(s)\r\n$GNGSA,y\r\n"), s)
    }
}

final class RecorderTests: XCTestCase {
    func testRoundTripAndSegy() throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let store = SessionStore(directory: dir)
        let rec = Recorder()
        let url = store.newURL()
        try rec.start(at: url)
        var nav = ByteWriter()
        nav.i32(0); nav.i32(0); nav.i32(475_000_000); nav.i32(-1_222_500_000); nav.i32(12_000); nav.u16(10); nav.u16(20)
        nav.i16(0); nav.i16(0); nav.u16(0); nav.i16(0); nav.i32(0); nav.u8(6); nav.u8(1); nav.u16(0)
        rec.append(Frame(type: MsgType.nav.rawValue, payload: nav.data))
        for k in 0..<3 {
            var t = ByteWriter()
            t.u32(UInt32(k)); t.i32(0); t.i32(0); t.u32(0); t.i32(0); t.u8(1); t.u8(1); t.u16(8); t.u32(100_000)
            t.u32(10_000); t.f32(1); t.u16(0); t.u8(0); t.u8(0); t.u16(0); t.u16(0)
            for v in 0..<8 { t.i16(Int16(v * k)) }
            rec.append(Frame(type: MsgType.trace.rawValue, payload: t.data))
        }
        rec.stop()
        XCTAssertEqual(rec.traces, 3)
        XCTAssertEqual(store.list().count, 1)
        let s = try SessionReader.read(url)
        XCTAssertEqual(s.traces.count, 3)
        XCTAssertEqual(s.navs.first?.lat ?? 0, 47.5, accuracy: 1e-9)
        let sgy = Exporter.segy(s)
        XCTAssertEqual(sgy.count, 3200 + 400 + 3 * (240 + 8 * 4))
        let csv = Exporter.csvTrack(s).split(separator: "\n")
        XCTAssertEqual(csv.count, 4)
        XCTAssertTrue(csv[1].contains("47.50000000,-122.25000000"))
        try? FileManager.default.removeItem(at: dir)
    }
}
