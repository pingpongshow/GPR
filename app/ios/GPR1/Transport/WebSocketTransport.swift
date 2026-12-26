// Wi-Fi link: ws://<host>/ws on the ESP32 SoftAP (gpr.local or 192.168.4.1). One frame per binary message.
import Foundation

final class WebSocketTransport: NSObject, GPRTransport, URLSessionWebSocketDelegate {
    let kind = TransportKind.wifi
    let host: String
    var onBytes: ((Data) -> Void)?
    var onState: ((TransportState) -> Void)?

    private var session: URLSession?
    private var task: URLSessionWebSocketTask?
    private var rtcmSeq: UInt16 = 0

    init(host: String) {
        self.host = host
    }

    var baseURL: URL? { URL(string: "http://\(host)") }

    func connect() {
        guard let url = URL(string: "ws://\(host)/ws") else {
            emit(.failed("Invalid host"))
            return
        }
        emit(.connecting)
        let cfg = URLSessionConfiguration.default
        cfg.timeoutIntervalForRequest = 8
        cfg.waitsForConnectivity = false
        let s = URLSession(configuration: cfg, delegate: self, delegateQueue: .main)
        session = s
        let t = s.webSocketTask(with: url)
        t.maximumMessageSize = 1 << 20
        task = t
        t.resume()
        receive()
    }

    func disconnect() {
        task?.cancel(with: .goingAway, reason: nil)
        task = nil
        session?.invalidateAndCancel()
        session = nil
        emit(.disconnected)
    }

    func send(frame: Data) {
        task?.send(.data(frame)) { [weak self] err in
            if let err { DispatchQueue.main.async { self?.emit(.failed(err.localizedDescription)) } }
        }
    }

    func sendRTCM(_ bytes: Data) {
        var off = 0
        while off < bytes.count {
            let n = min(1024, bytes.count - off)
            rtcmSeq &+= 1
            send(frame: Frame(type: MsgType.rtcm.rawValue, seq: rtcmSeq, payload: bytes.subdata(in: off..<off + n)).encoded())
            off += n
        }
    }

    private func receive() {
        task?.receive { [weak self] result in
            guard let self else { return }
            switch result {
            case .success(let msg):
                switch msg {
                case .data(let d): self.onBytes?(d)
                case .string(let s): self.onBytes?(Data(s.utf8))
                @unknown default: break
                }
                self.receive()
            case .failure(let err):
                if self.task != nil { self.emit(.failed(err.localizedDescription)) }
            }
        }
    }

    private func emit(_ s: TransportState) { onState?(s) }

    func urlSession(_ session: URLSession, webSocketTask: URLSessionWebSocketTask, didOpenWithProtocol protocol: String?) {
        emit(.connected)
    }

    func urlSession(_ session: URLSession, webSocketTask: URLSessionWebSocketTask,
                    didCloseWith closeCode: URLSessionWebSocketTask.CloseCode, reason: Data?) {
        if task != nil { emit(.failed("Connection closed")) }
    }
}
