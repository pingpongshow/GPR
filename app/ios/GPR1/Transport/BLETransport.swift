// Bluetooth LE link (ESP32 NimBLE GATT): CMD write, EVT notify (frame byte stream), RTCM write-no-response.
import CoreBluetooth
import Foundation

enum GPRUUID {
    static let service = CBUUID(string: "4750522d-0001-4a8e-9c3d-7a1b2c3d4e5f")
    static let cmd = CBUUID(string: "4750522d-0002-4a8e-9c3d-7a1b2c3d4e5f")
    static let evt = CBUUID(string: "4750522d-0003-4a8e-9c3d-7a1b2c3d4e5f")
    static let rtcm = CBUUID(string: "4750522d-0004-4a8e-9c3d-7a1b2c3d4e5f")
}

struct DiscoveredDevice: Identifiable, Equatable {
    let id: UUID
    let name: String
    let rssi: Int
}

/// Owns the central manager: scanning and connection callbacks are routed to the active BLETransport.
final class BLECentral: NSObject, ObservableObject, CBCentralManagerDelegate {
    @Published private(set) var devices: [DiscoveredDevice] = []
    @Published private(set) var poweredOn = false
    @Published private(set) var scanning = false

    private var central: CBCentralManager!
    private var peripherals: [UUID: CBPeripheral] = [:]
    fileprivate weak var active: BLETransport?

    override init() {
        super.init()
        central = CBCentralManager(delegate: self, queue: .main)
    }

    func startScan() {
        guard poweredOn else { return }
        devices.removeAll()
        scanning = true
        central.scanForPeripherals(withServices: [GPRUUID.service], options: [CBCentralManagerScanOptionAllowDuplicatesKey: false])
    }

    func stopScan() {
        central.stopScan()
        scanning = false
    }

    func transport(for id: UUID) -> BLETransport? {
        guard let p = peripherals[id] else { return nil }
        return BLETransport(central: self, peripheral: p)
    }

    fileprivate func connect(_ t: BLETransport) {
        active = t
        stopScan()
        central.connect(t.peripheral, options: nil)
    }

    fileprivate func cancel(_ t: BLETransport) {
        central.cancelPeripheralConnection(t.peripheral)
    }

    func centralManagerDidUpdateState(_ c: CBCentralManager) {
        poweredOn = c.state == .poweredOn
        if !poweredOn { scanning = false }
    }

    func centralManager(_ c: CBCentralManager, didDiscover p: CBPeripheral, advertisementData: [String: Any], rssi: NSNumber) {
        peripherals[p.identifier] = p
        let name = (advertisementData[CBAdvertisementDataLocalNameKey] as? String) ?? p.name ?? "GPR-1"
        let d = DiscoveredDevice(id: p.identifier, name: name, rssi: rssi.intValue)
        if let i = devices.firstIndex(where: { $0.id == d.id }) { devices[i] = d } else { devices.append(d) }
    }

    func centralManager(_ c: CBCentralManager, didConnect p: CBPeripheral) {
        active?.didConnect()
    }

    func centralManager(_ c: CBCentralManager, didFailToConnect p: CBPeripheral, error: Error?) {
        active?.failed(error?.localizedDescription ?? "Connection failed")
    }

    func centralManager(_ c: CBCentralManager, didDisconnectPeripheral p: CBPeripheral, error: Error?) {
        active?.failed(error?.localizedDescription ?? "Disconnected")
    }
}

final class BLETransport: NSObject, GPRTransport, CBPeripheralDelegate {
    let kind = TransportKind.ble
    var onBytes: ((Data) -> Void)?
    var onState: ((TransportState) -> Void)?

    fileprivate let peripheral: CBPeripheral
    private weak var central: BLECentral?
    private var cmd: CBCharacteristic?
    private var evt: CBCharacteristic?
    private var rtcm: CBCharacteristic?
    private var queue: [(Data, CBCharacteristic, CBCharacteristicWriteType)] = []
    private var writing = false
    private var userClosed = false

    fileprivate init(central: BLECentral, peripheral: CBPeripheral) {
        self.central = central
        self.peripheral = peripheral
        super.init()
        peripheral.delegate = self
    }

    var name: String { peripheral.name ?? "GPR-1" }

    func connect() {
        userClosed = false
        onState?(.connecting)
        central?.connect(self)
    }

    func disconnect() {
        userClosed = true
        queue.removeAll()
        central?.cancel(self)
        onState?(.disconnected)
    }

    func send(frame: Data) {
        guard let cmd else { return }
        enqueue(frame, cmd, .withResponse)
    }

    func sendRTCM(_ bytes: Data) {
        guard let rtcm else { return }
        enqueue(bytes, rtcm, .withoutResponse)
    }

    fileprivate func didConnect() {
        peripheral.discoverServices([GPRUUID.service])
    }

    fileprivate func failed(_ msg: String) {
        cmd = nil; evt = nil; rtcm = nil
        queue.removeAll()
        writing = false
        if !userClosed { onState?(.failed(msg)) }
    }

    /// Split into ATT-sized chunks (the gateway reassembles frames from the byte stream).
    private func enqueue(_ data: Data, _ ch: CBCharacteristic, _ type: CBCharacteristicWriteType) {
        let mtu = max(20, peripheral.maximumWriteValueLength(for: type))
        var off = 0
        while off < data.count {
            let n = min(mtu, data.count - off)
            queue.append((data.subdata(in: off..<off + n), ch, type))
            off += n
        }
        pump()
    }

    private func pump() {
        while !writing, let (d, ch, type) = queue.first {
            if type == .withoutResponse {
                guard peripheral.canSendWriteWithoutResponse else { return }
                queue.removeFirst()
                peripheral.writeValue(d, for: ch, type: .withoutResponse)
            } else {
                queue.removeFirst()
                writing = true
                peripheral.writeValue(d, for: ch, type: .withResponse)
            }
        }
    }

    func peripheral(_ p: CBPeripheral, didDiscoverServices error: Error?) {
        guard let s = p.services?.first(where: { $0.uuid == GPRUUID.service }) else {
            failed("GPR service not found")
            return
        }
        p.discoverCharacteristics([GPRUUID.cmd, GPRUUID.evt, GPRUUID.rtcm], for: s)
    }

    func peripheral(_ p: CBPeripheral, didDiscoverCharacteristicsFor s: CBService, error: Error?) {
        for c in s.characteristics ?? [] {
            switch c.uuid {
            case GPRUUID.cmd: cmd = c
            case GPRUUID.evt: evt = c
            case GPRUUID.rtcm: rtcm = c
            default: break
            }
        }
        guard let evt, cmd != nil else {
            failed("GPR characteristics missing")
            return
        }
        p.setNotifyValue(true, for: evt)
    }

    func peripheral(_ p: CBPeripheral, didUpdateNotificationStateFor c: CBCharacteristic, error: Error?) {
        if c.uuid == GPRUUID.evt {
            if let error { failed(error.localizedDescription) } else { onState?(.connected) }
        }
    }

    func peripheral(_ p: CBPeripheral, didUpdateValueFor c: CBCharacteristic, error: Error?) {
        if c.uuid == GPRUUID.evt, let v = c.value { onBytes?(v) }
    }

    func peripheral(_ p: CBPeripheral, didWriteValueFor c: CBCharacteristic, error: Error?) {
        writing = false
        pump()
    }

    func peripheralIsReady(toSendWriteWithoutResponse p: CBPeripheral) {
        pump()
    }
}
