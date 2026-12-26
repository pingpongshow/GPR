import SwiftUI
import UniformTypeIdentifiers

struct DeviceView: View {
    @EnvironmentObject var session: DeviceSession
    @Binding var showConnect: Bool
    @State private var confirm: PowerAction?
    @State private var otaTarget: DeviceSession.OTATarget?
    @State private var exp = ExpConfig()
    @State private var sdLogging = false

    var body: some View {
        NavigationStack {
            List {
                batterySection
                chargingSection
                deviceSection
                expansionSection
                powerSection
                Section {
                    NavigationLink("Console") { ConsoleView() }
                    NavigationLink("RTK corrections (NTRIP)") { NtripView() }
                    Button("Connection…") { showConnect = true }
                    if session.isConnected {
                        Button("Disconnect", role: .destructive) { session.disconnect() }
                    }
                }
            }
            .navigationTitle("Device")
            .confirmationDialog(confirmTitle, isPresented: Binding(get: { confirm != nil }, set: { if !$0 { confirm = nil } }),
                                titleVisibility: .visible) {
                if let a = confirm {
                    Button(confirmButton(a), role: .destructive) { session.powerAction(a) }
                }
            } message: {
                Text(confirmMessage)
            }
            .fileImporter(isPresented: Binding(get: { otaTarget != nil }, set: { if !$0 { otaTarget = nil } }),
                          allowedContentTypes: [.data]) { result in
                if case .success(let url) = result, let t = otaTarget { session.uploadFirmware(url, target: t) }
                otaTarget = nil
            }
            .onChange(of: session.expStatus) { _, s in if let s { exp = s.config } }
            .onAppear { if let s = session.expStatus { exp = s.config } }
        }
    }

    // MARK: battery (fuel gauge: shown only here and in the scan status bar)

    private var batterySection: some View {
        Section("Battery") {
            if let p = session.power, p.gaugePresent {
                HStack(alignment: .firstTextBaseline) {
                    Text("\(p.socPct)%").font(.system(size: 44, weight: .bold, design: .rounded))
                    VStack(alignment: .leading) {
                        Text(p.charging ? "Charging" : "On battery").font(.headline)
                        Text("Health \(p.sohPct)%").foregroundStyle(.secondary)
                    }
                    Spacer()
                    BatteryBadge().font(.title2)
                }
                ProgressView(value: Double(p.socPct), total: 100)
                    .tint(p.socPct <= 15 ? .red : p.socPct <= 30 ? .orange : .green)
                KeyValueRow("Remaining", "\(p.remainingMah) / \(p.fullMah) mAh")
                if p.timeToEmptyMin != 0xFFFF && !p.charging { KeyValueRow("Time to empty", duration(p.timeToEmptyMin)) }
                if p.timeToFullMin != 0xFFFF && p.charging { KeyValueRow("Time to full", duration(p.timeToFullMin)) }
                KeyValueRow("Pack temperature", "\(p.packTempC) °C")
            } else if let s = session.status {
                KeyValueRow("Charge (voltage estimate)", "\(s.socPct)%")
                KeyValueRow("Pack voltage", String(format: "%.2f V", Double(s.vbatMv) / 1000))
                Text("Fuel gauge not reporting").font(.footnote).foregroundStyle(.secondary)
            } else {
                Text("Not connected").foregroundStyle(.secondary)
            }
        }
    }

    private var chargingSection: some View {
        Section("Charging") {
            if let p = session.power {
                KeyValueRow("Input", p.inputLabel)
                if p.input == 1 {
                    KeyValueRow("USB PD contract", p.pdMv == 0 ? "Type-C current only"
                                    : String(format: "%.1f V · %.2f A", Double(p.pdMv) / 1000, Double(p.pdMa) / 1000))
                }
                KeyValueRow("State", ChargeState(rawValue: p.chargeState)?.label ?? "—")
                KeyValueRow("Input bus", String(format: "%.2f V · %.2f A", Double(p.vbusMv) / 1000, Double(p.ibusMa) / 1000))
                KeyValueRow("System rail", String(format: "%.2f V", Double(p.vsysMv) / 1000))
                KeyValueRow("Battery", String(format: "%.2f V · %+.2f A", Double(p.vbatMv) / 1000, Double(p.ibatMa) / 1000))
                KeyValueRow("Charger temperature", "\(p.chargerTempC) °C")
                ForEach(p.faults, id: \.self) { f in
                    Label(f, systemImage: "exclamationmark.triangle.fill").foregroundStyle(.red)
                }
            } else {
                Text("No charger data").foregroundStyle(.secondary)
            }
        }
    }

    // MARK: device / firmware / SD

    private var deviceSection: some View {
        Section("Device") {
            if let h = session.hello {
                KeyValueRow("Name", "\(h.name) rev \(h.boardRev)")
                KeyValueRow("Serial", String(format: "%08X", h.serial))
                KeyValueRow("STM32 firmware", Hello.version(h.fwSTM32))
                KeyValueRow("ESP32 firmware", Hello.version(h.fwESP32))
            }
            if let s = session.status {
                KeyValueRow("Radar", RadarState(rawValue: s.radarState)?.label ?? "—")
                KeyValueRow("Board temperature", "\(s.tempBoardC) °C")
                KeyValueRow("Traces", "\(s.tracesTotal)")
                KeyValueRow("microSD free", "\(s.sdFreeMB) MB")
                ForEach(errorList(s.errors), id: \.self) { e in
                    Label(e, systemImage: "exclamationmark.triangle.fill").foregroundStyle(.red)
                }
                Toggle("Log raw data to microSD", isOn: Binding(get: { sdLogging }, set: {
                    sdLogging = $0
                    session.sdLog($0)
                }))
            }
            if let pod = session.pod {
                KeyValueRow("Antenna pod", "\(pod.name) (\(pod.fMinKHz / 1000)–\(pod.fMaxKHz / 1000) MHz)")
            }
            Button("Update ESP32 firmware…") { otaTarget = .esp32 }
            Button("Update STM32 firmware…") { otaTarget = .stm32 }
            if let p = session.otaProgress { ProgressView(value: p) }
            if let m = session.otaMessage { Text(m).font(.footnote).foregroundStyle(.secondary) }
        }
        .disabled(!session.isConnected)
    }

    // MARK: expansion / arrays / reference clock

    private var expansionSection: some View {
        Section {
            Toggle("Accessory power (VSYS 1 A + 3.3 V)", isOn: $exp.accPower)
            Picker("Array sync", selection: $exp.syncRole) {
                ForEach(SyncRole.allCases) { Text($0.label).tag($0) }
            }
            if exp.syncRole == .follower {
                Toggle("SYNC_IN falling edge", isOn: $exp.syncInFalling)
            }
            Toggle("External reference (CLK_IN)", isOn: $exp.externalRef)
            Toggle("Reference output (CLK_OUT)", isOn: $exp.clkOut)
            Button("Apply") { session.setExpansion(exp) }
            if let s = session.expStatus {
                KeyValueRow("Reference", String(format: "%@ %.3f MHz", s.config.externalRef ? "external" : "onboard",
                                                Double(s.refHz) / 1e6))
                KeyValueRow("CLK_IN measured", s.extMeasuredHz == 0 ? "no signal" : String(format: "%.6f MHz", Double(s.extMeasuredHz) / 1e6))
                KeyValueRow("Sync in / out", "\(s.syncInCount) / \(s.syncOutCount)")
                KeyValueRow("Memory add-on", s.xmemJedecId == 0 ? "none"
                                : String(format: "ID %06X · %d MB", s.xmemJedecId, s.xmemSizeKB / 1024))
            }
        } header: {
            Text("Expansion & arrays")
        } footer: {
            Text("Arrays: set one unit to Master with CLK_OUT on; followers use Follower, External reference and the SYNC_IN trigger (Survey tab).")
        }
        .disabled(!session.isConnected)
    }

    // MARK: power

    private var powerSection: some View {
        Section("Power") {
            Button("Radar sleep") { session.powerAction(.radarSleep) }
            Button("Reboot") { confirm = .reboot }
            Button("Power off", role: .destructive) { confirm = .off }
            Button("Ship mode (storage)", role: .destructive) { confirm = .shipMode }
        }
        .disabled(!session.isConnected)
    }

    private var confirmTitle: String {
        switch confirm {
        case .off: return "Power off the GPR?"
        case .reboot: return "Reboot the GPR?"
        case .shipMode: return "Enter ship mode?"
        default: return ""
        }
    }

    private var confirmMessage: String {
        confirm == .shipMode
            ? "The battery is disconnected inside the unit for storage and shipping. Wake it with the power button or by plugging in a charger."
            : "Any recording in progress on the device is closed first."
    }

    private func confirmButton(_ a: PowerAction) -> String {
        switch a {
        case .off: return "Power off"
        case .reboot: return "Reboot"
        case .shipMode: return "Ship mode"
        default: return "OK"
        }
    }

    private func duration(_ min: UInt16) -> String {
        min >= 60 ? "\(min / 60) h \(min % 60) min" : "\(min) min"
    }
}

struct ConsoleView: View {
    @EnvironmentObject var session: DeviceSession

    var body: some View {
        List(session.log.reversed()) { l in
            VStack(alignment: .leading, spacing: 2) {
                Text(l.date, style: .time).font(.caption2).foregroundStyle(.secondary)
                Text(l.text).font(.footnote.monospaced())
            }
        }
        .navigationTitle("Console")
    }
}
