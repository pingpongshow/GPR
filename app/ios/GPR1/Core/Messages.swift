// Typed GPR-1 messages (packed little-endian structs, sizes per docs/08_mobile_apps.md §3).
import Foundation

public struct Capabilities: OptionSet, Hashable {
    public let rawValue: UInt32
    public init(rawValue: UInt32) { self.rawValue = rawValue }
    public static let rtk = Capabilities(rawValue: 1 << 0)
    public static let imu = Capabilities(rawValue: 1 << 1)
    public static let wheel = Capabilities(rawValue: 1 << 2)
    public static let sd = Capabilities(rawValue: 1 << 3)
    public static let dualTx = Capabilities(rawValue: 1 << 4)
    public static let dualRx = Capabilities(rawValue: 1 << 5)
    public static let loopback = Capabilities(rawValue: 1 << 6)
    public static let expansion = Capabilities(rawValue: 1 << 7)
    public static let extRef = Capabilities(rawValue: 1 << 8)
    public static let xmem = Capabilities(rawValue: 1 << 9)
    public static let fuelGauge = Capabilities(rawValue: 1 << 10)
    public static let usbPD = Capabilities(rawValue: 1 << 11)

    public var names: [String] {
        let all: [(Capabilities, String)] = [(.rtk, "RTK"), (.imu, "IMU"), (.wheel, "Wheel"), (.sd, "SD"),
                                              (.dualTx, "2 Tx"), (.dualRx, "2 Rx"), (.loopback, "Loop-back"),
                                              (.expansion, "Expansion"), (.extRef, "Ext. ref"), (.xmem, "Memory add-on"),
                                              (.fuelGauge, "Fuel gauge"), (.usbPD, "USB PD")]
        return all.filter { contains($0.0) }.map { $0.1 }
    }
}

public let errorNames: [String] = ["TX PLL unlock", "LO PLL unlock", "ADC overrun", "Clipping", "SD card", "GNSS",
                                   "IMU", "Battery low", "Lift-off", "Regulatory", "Link", "Charger",
                                   "Reference lost"]

public func errorList(_ bits: UInt16) -> [String] {
    errorNames.enumerated().filter { bits & (1 << UInt16($0.offset)) != 0 }.map { $0.element }
}

// MARK: - device -> app

public struct Hello: Equatable {
    public var protoVersion: UInt8
    public var boardRev: Character
    public var fwSTM32: UInt16
    public var fwESP32: UInt16
    public var serial: UInt32
    public var capabilities: Capabilities
    public var name: String

    public static let size = 30

    public static func decode(_ p: Data) -> Hello? {
        guard p.count >= size else { return nil }
        var r = ByteReader(p)
        return Hello(protoVersion: r.u8(), boardRev: Character(UnicodeScalar(r.u8())), fwSTM32: r.u16(),
                     fwESP32: r.u16(), serial: r.u32(), capabilities: Capabilities(rawValue: r.u32()),
                     name: r.string(16))
    }

    public static func version(_ v: UInt16) -> String { "\(v >> 8).\(v & 0xFF)" }
}

public enum ChargeState: UInt8 {
    case none = 0, pre, fast, taper, done, fault
    public var label: String { ["Not charging", "Pre-charge", "Fast charge", "Taper (CV)", "Charged", "Fault"][Int(rawValue)] }
}

public enum RadarState: UInt8 {
    case idle = 0, armed, scanning, cal, rfi, fault
    public var label: String { ["Idle", "Armed", "Scanning", "Calibrating", "RFI scan", "Fault"][Int(rawValue)] }
}

public func fixLabel(_ f: UInt8) -> String {
    switch f {
    case 2: return "2D"
    case 3: return "3D"
    case 4: return "DGNSS"
    case 5: return "RTK float"
    case 6: return "RTK fixed"
    default: return "No fix"
    }
}

public struct Status: Equatable {
    public var uptimeMs: UInt32
    public var vbatMv: UInt16
    public var ibatMa: Int16
    public var socPct: UInt8
    public var chargeState: UInt8
    public var tempBoardC: Int8
    public var radarState: UInt8
    public var deadman: Bool
    public var gnssFix: UInt8
    public var gnssSats: UInt8
    public var podPresent: Bool
    public var errors: UInt16
    public var traceRate: Float
    public var tracesTotal: UInt32
    public var sdFreeMB: UInt32

    public static let size = 28

    public static func decode(_ p: Data) -> Status? {
        guard p.count >= size else { return nil }
        var r = ByteReader(p)
        return Status(uptimeMs: r.u32(), vbatMv: r.u16(), ibatMa: r.i16(), socPct: r.u8(), chargeState: r.u8(),
                      tempBoardC: r.i8(), radarState: r.u8(), deadman: r.u8() != 0, gnssFix: r.u8(),
                      gnssSats: r.u8(), podPresent: r.u8() != 0, errors: r.u16(), traceRate: Float(r.u16()) / 10,
                      tracesTotal: r.u32(), sdFreeMB: r.u32())
    }
}

public struct GPRConfig: Equatable, Codable {
    public var fStartKHz: UInt32 = 100_000
    public var fStopKHz: UInt32 = 2_600_000
    public var nSteps: UInt16 = 256
    public var dwellSamples: UInt16 = 120
    public var settleUs: UInt16 = 60
    public var txPowerDbm: Int8 = -10
    public var rxAttHalfDb: UInt8 = 0xFF          // 0xFF = auto
    public var channels: UInt8 = 1
    public var stacks: UInt8 = 1
    public var trigger: UInt8 = 0                  // 0 time, 1 wheel, 2 manual, 3 SYNC_IN
    public var outFmt: UInt8 = 1                   // 0 CI16 spectrum, 1 I16 time, 2 CF32 spectrum
    public var traceSpacingMm: UInt16 = 20
    public var tracePeriodMs: UInt16 = 0
    public var region: UInt8 = 0                   // 0 FCC, 1 ETSI, 2 LAB
    public var window: UInt8 = 1
    public var timeSamples: UInt16 = 1024
    public var rfiAvoid: Bool = true
    public var liftoffMute: Bool = true
    public var logSD: Bool = true

    public static let size = 32

    public init() {}

    public func encode() -> Data {
        var w = ByteWriter()
        w.u32(fStartKHz); w.u32(fStopKHz); w.u16(nSteps); w.u16(dwellSamples); w.u16(settleUs)
        w.i8(txPowerDbm); w.u8(rxAttHalfDb); w.u8(channels); w.u8(stacks); w.u8(trigger); w.u8(outFmt)
        w.u16(traceSpacingMm); w.u16(tracePeriodMs); w.u8(region); w.u8(window); w.u16(timeSamples)
        w.u8(rfiAvoid ? 1 : 0); w.u8(liftoffMute ? 1 : 0); w.u8(logSD ? 1 : 0); w.u8(0)
        return w.data
    }

    public static func decode(_ p: Data) -> GPRConfig? {
        guard p.count >= size else { return nil }
        var r = ByteReader(p)
        var c = GPRConfig()
        c.fStartKHz = r.u32(); c.fStopKHz = r.u32(); c.nSteps = r.u16(); c.dwellSamples = r.u16(); c.settleUs = r.u16()
        c.txPowerDbm = r.i8(); c.rxAttHalfDb = r.u8(); c.channels = r.u8(); c.stacks = r.u8(); c.trigger = r.u8()
        c.outFmt = r.u8(); c.traceSpacingMm = r.u16(); c.tracePeriodMs = r.u16(); c.region = r.u8(); c.window = r.u8()
        c.timeSamples = r.u16(); c.rfiAvoid = r.u8() != 0; c.liftoffMute = r.u8() != 0; c.logSD = r.u8() != 0
        return c
    }
}

public struct TraceFlags: OptionSet {
    public let rawValue: UInt16
    public init(rawValue: UInt16) { self.rawValue = rawValue }
    public static let clipped = TraceFlags(rawValue: 1 << 0)
    public static let liftoff = TraceFlags(rawValue: 1 << 1)
    public static let rfiInterpolated = TraceFlags(rawValue: 1 << 2)
    public static let pllUnlock = TraceFlags(rawValue: 1 << 3)
    public static let calibrated = TraceFlags(rawValue: 1 << 4)
    public static let marked = TraceFlags(rawValue: 1 << 5)
}

public struct Trace {
    public var index: UInt32
    public var tGnssNs: Int64
    public var tLocalUs: UInt32
    public var wheelCounts: Int32
    public var channel: UInt8
    public var outFmt: UInt8
    public var n: Int
    public var fStartKHz: UInt32
    public var fStepKHz: UInt32
    public var scale: Float
    public var flags: TraceFlags
    public var txAttHalfDb: UInt8
    public var rxAttHalfDb: UInt8
    public var navSeq: UInt16
    /// fmt 1: time samples. fmt 0/2: real parts of the spectrum.
    public var re: [Float]
    /// fmt 0/2: imaginary parts; empty for time traces.
    public var im: [Float]

    public static let headerSize = 44
    public var isSpectrum: Bool { outFmt != 1 }

    public static func decode(_ p: Data) -> Trace? {
        guard p.count >= headerSize else { return nil }
        var r = ByteReader(p)
        var t = Trace(index: r.u32(), tGnssNs: r.i64(), tLocalUs: r.u32(), wheelCounts: r.i32(), channel: r.u8(),
                      outFmt: r.u8(), n: Int(r.u16()), fStartKHz: r.u32(), fStepKHz: r.u32(), scale: r.f32(),
                      flags: TraceFlags(rawValue: r.u16()), txAttHalfDb: r.u8(), rxAttHalfDb: r.u8(),
                      navSeq: r.u16(), re: [], im: [])
        r.skip(2)
        switch t.outFmt {
        case 0:
            guard r.has(t.n * 4) else { return nil }
            t.re.reserveCapacity(t.n); t.im.reserveCapacity(t.n)
            for _ in 0..<t.n {
                t.re.append(Float(r.i16()) * t.scale)
                t.im.append(Float(r.i16()) * t.scale)
            }
        case 1:
            guard r.has(t.n * 2) else { return nil }
            t.re = (0..<t.n).map { _ in Float(r.i16()) * t.scale }
        case 2:
            guard r.has(t.n * 8) else { return nil }
            for _ in 0..<t.n {
                t.re.append(r.f32())
                t.im.append(r.f32())
            }
        default:
            return nil
        }
        return t
    }
}

public struct Nav: Equatable {
    public var tGnssNs: Int64
    public var lat: Double
    public var lon: Double
    public var hMsl: Double           // m
    public var hAcc: Double           // m
    public var vAcc: Double
    public var roll: Double           // degrees
    public var pitch: Double
    public var heading: Double
    public var speed: Double          // m/s
    public var alongTrack: Double     // m
    public var fix: UInt8
    public var source: UInt8

    public static let size = 40

    public static func decode(_ p: Data) -> Nav? {
        guard p.count >= size else { return nil }
        var r = ByteReader(p)
        let t = r.i64()
        let lat: Double = Double(r.i32()) * 1e-7
        let lon: Double = Double(r.i32()) * 1e-7
        let h: Double = Double(r.i32()) * 1e-3
        let hAcc: Double = Double(r.u16()) * 1e-3
        let vAcc: Double = Double(r.u16()) * 1e-3
        let roll: Double = Double(r.i16()) / 100
        let pitch: Double = Double(r.i16()) / 100
        let heading: Double = Double(r.u16()) / 100
        let speed: Double = Double(r.i16()) * 1e-3
        let along: Double = Double(r.i32()) * 1e-3
        let fix = r.u8(), source = r.u8()
        return Nav(tGnssNs: t, lat: lat, lon: lon, hMsl: h, hAcc: hAcc, vAcc: vAcc, roll: roll, pitch: pitch,
                   heading: heading, speed: speed, alongTrack: along, fix: fix, source: source)
    }
}

public struct Mark: Equatable {
    public var traceIndex: UInt32
    public var tGnssNs: Int64
    public var kind: UInt8            // 0 button, 1 app, 2 auto-detect

    public static func decode(_ p: Data) -> Mark? {
        guard p.count >= 16 else { return nil }
        var r = ByteReader(p)
        return Mark(traceIndex: r.u32(), tGnssNs: r.i64(), kind: r.u8())
    }
}

public enum CalKind: UInt8, CaseIterable, Identifiable {
    case loopback = 0, air, plate, rfi, rxAuto
    public var id: UInt8 { rawValue }
    public var label: String { ["Loop-back", "Air shot", "Metal plate", "RFI listen", "RX auto-range"][Int(rawValue)] }
    public var detail: String {
        ["Internal reference path; run after power-up and temperature changes.",
         "Antenna in free air, pointed away from objects: removes the direct wave and ringing.",
         "Antenna on a metal plate: sets time-zero and the reflection reference.",
         "Receive-only sweep: bins with interference are skipped (listen-before-talk).",
         "Selects the RX attenuation for the current ground."][Int(rawValue)]
    }
}

public struct CalResult: Equatable {
    public var kind: UInt8
    public var result: UInt8
    public var n: UInt16
    public var timeZeroNs: Float
    public var directWaveDbfs: Float
    public var rxAttHalfDb: UInt8

    public static func decode(_ p: Data) -> CalResult? {
        guard p.count >= 16 else { return nil }
        var r = ByteReader(p)
        return CalResult(kind: r.u8(), result: r.u8(), n: r.u16(), timeZeroNs: r.f32(), directWaveDbfs: r.f32(),
                         rxAttHalfDb: r.u8())
    }
}

public struct PodInfo: Equatable {
    public var eui48: [UInt8]
    public var model: UInt16
    public var fMinKHz: UInt32
    public var fMaxKHz: UInt32
    public var phaseCenterMm: Int16
    public var separationMm: UInt16
    public var timeZeroPs: Int16
    public var polA: UInt8
    public var polB: UInt8
    public var name: String

    public static func decode(_ p: Data) -> PodInfo? {
        guard p.count >= 40 else { return nil }
        var r = ByteReader(p)
        let eui = (0..<6).map { _ in r.u8() }
        return PodInfo(eui48: eui, model: r.u16(), fMinKHz: r.u32(), fMaxKHz: r.u32(), phaseCenterMm: r.i16(),
                       separationMm: r.u16(), timeZeroPs: r.i16(), polA: r.u8(), polB: r.u8(), name: r.string(16))
    }
}

/// Charger + USB PD + fuel gauge detail (the only place the battery gauge is shown is the app).
public struct PowerInfo: Equatable {
    public var vbusMv: UInt16
    public var ibusMa: UInt16
    public var vsysMv: UInt16
    public var vbatMv: UInt16
    public var ibatMa: Int16
    public var input: UInt8           // 0 none, 1 USB-C, 2 DC
    public var chargeState: UInt8
    public var pdMv: UInt16
    public var pdMa: UInt16
    public var socPct: UInt8          // 0xFF = gauge absent
    public var sohPct: UInt8
    public var remainingMah: UInt16
    public var fullMah: UInt16
    public var timeToEmptyMin: UInt16 // 0xFFFF = n/a
    public var timeToFullMin: UInt16
    public var packTempC: Int8
    public var chargerTempC: Int8
    public var chargerFaults: UInt16

    public static let size = 32

    public var gaugePresent: Bool { socPct != 0xFF }

    /// Charger fault names: REG20 (FAULT_Status_0) in the high byte, REG21 (FAULT_Status_1) in the low byte.
    public static let faultNames: [Int: String] = [
        2: "Thermal shutdown", 4: "OTG undervoltage", 5: "OTG overvoltage", 6: "VSYS overvoltage", 7: "VSYS short",
        8: "VAC1 overvoltage", 9: "VAC2 overvoltage", 10: "Converter overcurrent", 11: "Battery overcurrent",
        12: "Input overcurrent", 13: "Battery overvoltage", 14: "VBUS overvoltage", 15: "Battery current regulation",
    ]

    public var faults: [String] {
        PowerInfo.faultNames.keys.sorted().filter { chargerFaults & (1 << UInt16($0)) != 0 }.compactMap { PowerInfo.faultNames[$0] }
    }
    public var inputLabel: String { ["None", "USB-C", "DC jack"][Int(min(input, 2))] }
    public var charging: Bool { ibatMa > 20 }

    public static func decode(_ p: Data) -> PowerInfo? {
        guard p.count >= size else { return nil }
        var r = ByteReader(p)
        return PowerInfo(vbusMv: r.u16(), ibusMa: r.u16(), vsysMv: r.u16(), vbatMv: r.u16(), ibatMa: r.i16(),
                         input: r.u8(), chargeState: r.u8(), pdMv: r.u16(), pdMa: r.u16(), socPct: r.u8(),
                         sohPct: r.u8(), remainingMah: r.u16(), fullMah: r.u16(), timeToEmptyMin: r.u16(),
                         timeToFullMin: r.u16(), packTempC: r.i8(), chargerTempC: r.i8(), chargerFaults: r.u16())
    }
}

public enum SyncRole: UInt8, CaseIterable, Identifiable {
    case off = 0, master, follower
    public var id: UInt8 { rawValue }
    public var label: String { ["Off", "Master", "Follower"][Int(rawValue)] }
}

public struct ExpConfig: Equatable {
    public var accPower = false
    public var syncRole = SyncRole.off
    public var syncInFalling = false
    public var externalRef = false
    public var clkOut = false

    public static let size = 8

    public init() {}

    public func encode() -> Data {
        var w = ByteWriter()
        w.u8(accPower ? 1 : 0); w.u8(syncRole.rawValue); w.u8(syncInFalling ? 1 : 0); w.u8(externalRef ? 1 : 0)
        w.u8(clkOut ? 1 : 0); w.zeros(3)
        return w.data
    }

    static func read(_ r: inout ByteReader) -> ExpConfig {
        var c = ExpConfig()
        c.accPower = r.u8() != 0
        c.syncRole = SyncRole(rawValue: r.u8()) ?? .off
        c.syncInFalling = r.u8() != 0
        c.externalRef = r.u8() != 0
        c.clkOut = r.u8() != 0
        r.skip(3)
        return c
    }
}

public struct ExpStatus: Equatable {
    public var config: ExpConfig
    public var refHz: UInt32
    public var extMeasuredHz: UInt32
    public var syncInCount: UInt32
    public var syncOutCount: UInt32
    public var xmemJedecId: UInt32
    public var xmemSizeKB: UInt32

    public static let size = 32

    public static func decode(_ p: Data) -> ExpStatus? {
        guard p.count >= size else { return nil }
        var r = ByteReader(p)
        return ExpStatus(config: ExpConfig.read(&r), refHz: r.u32(), extMeasuredHz: r.u32(), syncInCount: r.u32(),
                         syncOutCount: r.u32(), xmemJedecId: r.u32(), xmemSizeKB: r.u32())
    }
}

public struct Ack: Equatable {
    public var ackedType: UInt8
    public var code: UInt8
    public var ackedSeq: UInt16

    public var codeLabel: String {
        ["OK", "Bad CRC", "Bad parameter", "Busy / refused", "Refused (regulatory)"][Int(min(code, 4))]
    }

    public static func decode(_ p: Data) -> Ack? {
        guard p.count >= 4 else { return nil }
        var r = ByteReader(p)
        return Ack(ackedType: r.u8(), code: r.u8(), ackedSeq: r.u16())
    }
}

// MARK: - app -> device payloads

public struct NavConfig: Equatable, Codable {
    public var leverXMm: Int16 = 0
    public var leverYMm: Int16 = 0
    public var leverZMm: Int16 = 1200
    public var wheelCountsPerM: UInt16 = 1000
    public var imuMount: UInt8 = 0

    public init() {}

    public func encode() -> Data {
        var w = ByteWriter()
        w.i16(leverXMm); w.i16(leverYMm); w.i16(leverZMm); w.u16(wheelCountsPerM); w.u8(imuMount); w.zeros(3)
        return w.data
    }
}

public enum PowerAction: UInt8 {
    case off = 0, radarSleep, reboot, bootloader, shipMode
}

public enum Commands {
    public static func log(start: Bool, name: String = "") -> Data {
        var w = ByteWriter()
        w.u8(start ? 1 : 0)
        w.string(name, size: 31)
        return w.data
    }

    public static func beep(ms: UInt16) -> Data {
        var w = ByteWriter()
        w.u16(ms)
        return w.data
    }

    public static func rfiMap(_ p: Data) -> [UInt8] {
        guard p.count >= 2 else { return [] }
        var r = ByteReader(p)
        let n = Int(r.u16())
        return [UInt8](r.rest().prefix(n))
    }
}
