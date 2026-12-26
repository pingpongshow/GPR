// GPR-1 wire protocol: framing, CRC, streaming decoder, little-endian byte helpers.
// Source of truth: firmware/common/gpr_protocol.h (see docs/08_mobile_apps.md §3).
import Foundation

public enum GPRWire {
    public static let magic: UInt16 = 0x5047          // "GP"
    public static let headerSize = 8
    public static let crcSize = 2
    public static let maxPayload = 12288
    public static let protocolVersion: UInt8 = 2
}

public enum MsgType: UInt8 {
    case hello = 0x01, status = 0x02, logText = 0x03
    case trace = 0x10, nav = 0x11, mark = 0x12, rfiMap = 0x13, calResult = 0x14, podInfo = 0x15, gnssRaw = 0x16
    case powerInfo = 0x17, expStatus = 0x18
    case setConfig = 0x20, start = 0x21, stop = 0x22, calibrate = 0x23, rtcm = 0x24, power = 0x25, log = 0x26
    case podWrite = 0x27, setNav = 0x28, getConfig = 0x29, beep = 0x2A, expansion = 0x2B
    case ack = 0x30, ping = 0x31
    case espStatus = 0x40, nop = 0x4F
}

/// CRC-16/CCITT-FALSE: poly 0x1021, init 0xFFFF, no reflection, no final xor.
public func gprCRC16<C: Collection>(_ data: C, crc initial: UInt16 = 0xFFFF) -> UInt16 where C.Element == UInt8 {
    var crc = initial
    for b in data {
        crc ^= UInt16(b) << 8
        for _ in 0..<8 {
            crc = (crc & 0x8000) != 0 ? (crc << 1) ^ 0x1021 : crc << 1
        }
    }
    return crc
}

public struct Frame: Equatable {
    public var type: UInt8
    public var flags: UInt8
    public var seq: UInt16
    public var payload: Data

    public init(type: UInt8, flags: UInt8 = 0, seq: UInt16 = 0, payload: Data = Data()) {
        self.type = type
        self.flags = flags
        self.seq = seq
        self.payload = payload
    }

    public var msgType: MsgType? { MsgType(rawValue: type) }

    /// Serialised frame: header + payload + CRC (little-endian).
    public func encoded() -> Data {
        precondition(payload.count <= GPRWire.maxPayload, "payload too large")
        var w = ByteWriter()
        w.u16(GPRWire.magic)
        w.u8(type)
        w.u8(flags)
        w.u16(UInt16(payload.count))
        w.u16(seq)
        w.bytes(payload)
        let crc = gprCRC16(w.data)
        w.u16(crc)
        return w.data
    }
}

/// Byte-stream decoder: resynchronises on the magic, validates length and CRC (mirrors gpr_decoder_push).
public struct FrameDecoder {
    private var buf: [UInt8] = []
    private var need = GPRWire.headerSize
    public private(set) var crcErrors = 0

    public init() {}

    public mutating func push<C: Sequence>(_ bytes: C) -> [Frame] where C.Element == UInt8 {
        var out: [Frame] = []
        for c in bytes {
            if let f = push(byte: c) { out.append(f) }
        }
        return out
    }

    public mutating func push(byte c: UInt8) -> Frame? {
        let lo = UInt8(GPRWire.magic & 0xFF), hi = UInt8(GPRWire.magic >> 8)
        if buf.isEmpty && c != lo { return nil }
        if buf.count == 1 && c != hi {
            buf = c == lo ? [c] : []
            return nil
        }
        buf.append(c)
        if buf.count == GPRWire.headerSize {
            let len = Int(buf[4]) | Int(buf[5]) << 8
            if len > GPRWire.maxPayload {
                reset()
                return nil
            }
            need = GPRWire.headerSize + len + GPRWire.crcSize
        }
        guard buf.count >= GPRWire.headerSize, buf.count == need else { return nil }
        let len = need - GPRWire.crcSize
        let crc = gprCRC16(buf[0..<len])
        let got = UInt16(buf[len]) | UInt16(buf[len + 1]) << 8
        defer { reset() }
        guard crc == got else {
            crcErrors += 1
            return nil
        }
        return Frame(type: buf[2], flags: buf[3], seq: UInt16(buf[6]) | UInt16(buf[7]) << 8,
                     payload: Data(buf[GPRWire.headerSize..<len]))
    }

    private mutating func reset() {
        buf.removeAll(keepingCapacity: true)
        need = GPRWire.headerSize
    }
}

// MARK: - little-endian helpers

public struct ByteReader {
    private let d: [UInt8]
    public private(set) var offset = 0

    public init(_ data: Data) { d = [UInt8](data) }

    public var remaining: Int { d.count - offset }

    public mutating func has(_ n: Int) -> Bool { remaining >= n }

    public mutating func u8() -> UInt8 {
        defer { offset += 1 }
        return d[offset]
    }

    public mutating func i8() -> Int8 { Int8(bitPattern: u8()) }

    public mutating func u16() -> UInt16 {
        defer { offset += 2 }
        return UInt16(d[offset]) | UInt16(d[offset + 1]) << 8
    }

    public mutating func i16() -> Int16 { Int16(bitPattern: u16()) }

    public mutating func u32() -> UInt32 {
        defer { offset += 4 }
        return UInt32(d[offset]) | UInt32(d[offset + 1]) << 8 | UInt32(d[offset + 2]) << 16 | UInt32(d[offset + 3]) << 24
    }

    public mutating func i32() -> Int32 { Int32(bitPattern: u32()) }

    public mutating func u64() -> UInt64 { UInt64(u32()) | UInt64(u32()) << 32 }

    public mutating func i64() -> Int64 { Int64(bitPattern: u64()) }

    public mutating func f32() -> Float { Float(bitPattern: u32()) }

    public mutating func skip(_ n: Int) { offset += n }

    /// Fixed-size, NUL-padded ASCII string.
    public mutating func string(_ n: Int) -> String {
        let raw = d[offset..<offset + n]
        offset += n
        let trimmed = raw.prefix { $0 != 0 }
        return String(decoding: trimmed, as: UTF8.self)
    }

    public mutating func rest() -> Data {
        defer { offset = d.count }
        return Data(d[offset...])
    }
}

public struct ByteWriter {
    public private(set) var data = Data()

    public init() {}

    public mutating func u8(_ v: UInt8) { data.append(v) }
    public mutating func i8(_ v: Int8) { u8(UInt8(bitPattern: v)) }
    public mutating func u16(_ v: UInt16) { data.append(UInt8(v & 0xFF)); data.append(UInt8(v >> 8)) }
    public mutating func i16(_ v: Int16) { u16(UInt16(bitPattern: v)) }
    public mutating func u32(_ v: UInt32) { for s in stride(from: 0, to: 32, by: 8) { data.append(UInt8((v >> UInt32(s)) & 0xFF)) } }
    public mutating func i32(_ v: Int32) { u32(UInt32(bitPattern: v)) }
    public mutating func i64(_ v: Int64) { u32(UInt32(truncatingIfNeeded: v)); u32(UInt32(truncatingIfNeeded: v >> 32)) }
    public mutating func f32(_ v: Float) { u32(v.bitPattern) }
    public mutating func bytes(_ b: Data) { data.append(b) }
    public mutating func zeros(_ n: Int) { data.append(contentsOf: [UInt8](repeating: 0, count: n)) }

    public mutating func string(_ s: String, size: Int) {
        var b = Array(s.utf8.prefix(size - 1))
        b.append(contentsOf: [UInt8](repeating: 0, count: size - b.count))
        data.append(contentsOf: b)
    }
}
