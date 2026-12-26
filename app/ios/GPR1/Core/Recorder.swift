// Session recording in the microSD log format ("GPR1LOG\0", version, reserved, then raw frames), so
// tools/gpr_tool.py reads phone recordings and card logs the same way.
import Foundation

public enum SessionFormat {
    public static let magic = Array("GPR1LOG".utf8) + [0]
    public static let headerSize = 16
    public static let fileExtension = "gpr"

    public static func header() -> Data {
        var d = Data(magic)
        d.append(1)                                   // version
        d.append(contentsOf: [UInt8](repeating: 0, count: headerSize - magic.count - 1))
        return d
    }
}

public struct SessionInfo: Identifiable, Hashable {
    public var url: URL
    public var name: String { url.deletingPathExtension().lastPathComponent }
    public var created: Date
    public var bytes: Int
    public var id: URL { url }
}

/// Directory of recorded sessions (Documents/Sessions, visible in the Files app).
public final class SessionStore {
    public let directory: URL

    public init(directory: URL? = nil) {
        let docs = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
        self.directory = directory ?? docs.appendingPathComponent("Sessions", isDirectory: true)
        try? FileManager.default.createDirectory(at: self.directory, withIntermediateDirectories: true)
    }

    public func list() -> [SessionInfo] {
        let keys: [URLResourceKey] = [.creationDateKey, .fileSizeKey]
        let urls = (try? FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: keys)) ?? []
        return urls.filter { $0.pathExtension == SessionFormat.fileExtension }.map { u in
            let v = try? u.resourceValues(forKeys: Set(keys))
            return SessionInfo(url: u, created: v?.creationDate ?? .distantPast, bytes: v?.fileSize ?? 0)
        }.sorted { $0.created > $1.created }
    }

    public func delete(_ s: SessionInfo) {
        try? FileManager.default.removeItem(at: s.url)
    }

    public func newURL(prefix: String = "GPR") -> URL {
        let f = DateFormatter()
        f.dateFormat = "yyyyMMdd_HHmmss"
        f.locale = Locale(identifier: "en_US_POSIX")
        return directory.appendingPathComponent("\(prefix)_\(f.string(from: Date())).\(SessionFormat.fileExtension)")
    }
}

/// Appends raw frames to a session file. Writes are buffered and flushed every 64 KB and on stop.
public final class Recorder {
    public private(set) var url: URL?
    public private(set) var bytesWritten = 0
    public private(set) var traces = 0
    private var handle: FileHandle?
    private var pending = Data()

    public init() {}

    public var isRecording: Bool { handle != nil }

    public func start(at url: URL) throws {
        stop()
        FileManager.default.createFile(atPath: url.path, contents: SessionFormat.header())
        handle = try FileHandle(forWritingTo: url)
        handle?.seekToEndOfFile()
        self.url = url
        bytesWritten = SessionFormat.headerSize
        traces = 0
    }

    public func append(_ frame: Frame) {
        guard handle != nil else { return }
        let bytes = frame.encoded()
        pending.append(bytes)
        bytesWritten += bytes.count
        if frame.type == MsgType.trace.rawValue { traces += 1 }
        if pending.count >= 64 * 1024 { flush() }
    }

    public func stop() {
        flush()
        try? handle?.close()
        handle = nil
    }

    private func flush() {
        guard let h = handle, !pending.isEmpty else { return }
        h.write(pending)
        pending.removeAll(keepingCapacity: true)
    }
}
