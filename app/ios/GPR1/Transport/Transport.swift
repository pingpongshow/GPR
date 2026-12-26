// Byte pipes to the GPR-1 gateway. Frames go out whole; incoming bytes are a stream for the FrameDecoder.
import Foundation

enum TransportState: Equatable {
    case disconnected, connecting, connected, failed(String)

    var label: String {
        switch self {
        case .disconnected: return "Disconnected"
        case .connecting: return "Connecting…"
        case .connected: return "Connected"
        case .failed(let m): return m
        }
    }
}

enum TransportKind: String {
    case wifi = "Wi-Fi", ble = "Bluetooth"
}

protocol GPRTransport: AnyObject {
    var kind: TransportKind { get }
    /// Called on the main queue.
    var onBytes: ((Data) -> Void)? { get set }
    var onState: ((TransportState) -> Void)? { get set }
    func connect()
    func disconnect()
    func send(frame: Data)
    /// Raw RTCM3 for the GNSS receiver (BLE: RTCM characteristic; Wi-Fi: wrapped in RTCM frames).
    func sendRTCM(_ bytes: Data)
}
