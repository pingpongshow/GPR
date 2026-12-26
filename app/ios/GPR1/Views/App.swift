import SwiftUI

@main
struct GPR1App: App {
    @StateObject private var session = DeviceSession()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(session)
        }
    }
}

/// Developer launch arguments (Xcode scheme or `simctl launch`), e.g. against tools/gpr_sim.py:
///   -GPRAutoConnect 127.0.0.1:8765   connect over Wi-Fi at launch
///   -GPRAutoArm YES                  arm scanning once connected
///   -GPRTab 3                        initial tab (0 Scan, 1 Survey, 2 Map, 3 Device, 4 Projects)
enum LaunchOptions {
    static var autoConnect: String? { UserDefaults.standard.string(forKey: "GPRAutoConnect") }
    static var autoArm: Bool { UserDefaults.standard.bool(forKey: "GPRAutoArm") }
    static var tab: Int { UserDefaults.standard.integer(forKey: "GPRTab") }
}

struct ContentView: View {
    @EnvironmentObject var session: DeviceSession
    @State private var showConnect = LaunchOptions.autoConnect == nil
    @State private var tab = LaunchOptions.tab

    var body: some View {
        TabView(selection: $tab) {
            ScanView(showConnect: $showConnect)
                .tabItem { Label("Scan", systemImage: "waveform.path.ecg") }.tag(0)
            SurveyView()
                .tabItem { Label("Survey", systemImage: "slider.horizontal.3") }.tag(1)
            MapScreen()
                .tabItem { Label("Map", systemImage: "map") }.tag(2)
            DeviceView(showConnect: $showConnect)
                .tabItem { Label("Device", systemImage: "cpu") }.tag(3)
            ProjectsView()
                .tabItem { Label("Projects", systemImage: "folder") }.tag(4)
        }
        .sheet(isPresented: $showConnect) {
            ConnectView()
        }
        .onAppear {
            if let host = LaunchOptions.autoConnect { session.connectWiFi(host: host) }
        }
        .onChange(of: session.isConnected) { _, connected in
            if connected && LaunchOptions.autoArm { session.start() }
        }
    }
}

// MARK: - shared components

/// Battery from the on-board fuel gauge (POWER_INFO), falling back to the STATUS estimate.
struct BatteryBadge: View {
    @EnvironmentObject var session: DeviceSession

    var soc: Int? {
        if let p = session.power, p.gaugePresent { return Int(p.socPct) }
        return session.status.map { Int($0.socPct) }
    }

    var body: some View {
        let charging = session.power?.charging ?? false
        HStack(spacing: 3) {
            Image(systemName: symbol(soc ?? 0, charging: charging))
                .foregroundStyle(color(soc ?? 100))
            Text(soc.map { "\($0)%" } ?? "--")
                .monospacedDigit()
        }
        .font(.footnote.weight(.semibold))
        .accessibilityLabel("Battery \(soc ?? 0) percent\(charging ? ", charging" : "")")
    }

    private func symbol(_ s: Int, charging: Bool) -> String {
        if charging { return "battery.100.bolt" }
        switch s {
        case 88...: return "battery.100"
        case 63..<88: return "battery.75"
        case 38..<63: return "battery.50"
        case 13..<38: return "battery.25"
        default: return "battery.0"
        }
    }

    private func color(_ s: Int) -> Color { s <= 15 ? .red : s <= 30 ? .orange : .green }
}

struct StatusBar: View {
    @EnvironmentObject var session: DeviceSession

    var body: some View {
        HStack(spacing: 12) {
            Circle()
                .fill(session.isConnected ? Color.green : Color.red)
                .frame(width: 8, height: 8)
            BatteryBadge()
            if let s = session.status {
                Label(fixLabel(s.gnssFix), systemImage: "location.fill")
                    .foregroundStyle(s.gnssFix == 6 ? .green : s.gnssFix == 5 ? .yellow : .secondary)
                Text(String(format: "%.1f tr/s", s.traceRate)).monospacedDigit()
                if s.deadman {
                    Label("TX", systemImage: "dot.radiowaves.left.and.right").foregroundStyle(.orange)
                }
                if s.errors != 0 {
                    Label("\(errorList(s.errors).count)", systemImage: "exclamationmark.triangle.fill")
                        .foregroundStyle(.red)
                }
            } else {
                Text(session.state.label).foregroundStyle(.secondary)
            }
            Spacer(minLength: 0)
        }
        .font(.footnote)
        .labelStyle(.titleAndIcon)
    }
}

struct KeyValueRow: View {
    let key: String
    let value: String

    init(_ key: String, _ value: String) {
        self.key = key
        self.value = value
    }

    var body: some View {
        HStack {
            Text(key)
            Spacer()
            Text(value).foregroundStyle(.secondary).monospacedDigit()
        }
    }
}

// MARK: - connect

struct ConnectView: View {
    @EnvironmentObject var session: DeviceSession
    @Environment(\.dismiss) private var dismiss
    @State private var mode = 0
    @State private var host = ""

    var body: some View {
        NavigationStack {
            Form {
                Picker("Link", selection: $mode) {
                    Text("Bluetooth").tag(0)
                    Text("Wi-Fi").tag(1)
                }
                .pickerStyle(.segmented)

                if mode == 0 {
                    Section {
                        if !session.ble.poweredOn {
                            Text("Bluetooth is off or not permitted.").foregroundStyle(.secondary)
                        }
                        ForEach(session.ble.devices) { d in
                            Button {
                                session.connectBLE(d)
                            } label: {
                                HStack {
                                    Image(systemName: "antenna.radiowaves.left.and.right")
                                    Text(d.name)
                                    Spacer()
                                    Text("\(d.rssi) dBm").foregroundStyle(.secondary).font(.footnote)
                                }
                            }
                        }
                    } header: {
                        HStack {
                            Text("Nearby GPR-1 units")
                            Spacer()
                            if session.ble.scanning { ProgressView() }
                        }
                    } footer: {
                        Text("Bluetooth carries control, status, positioning and a reduced live view. Join the unit's Wi-Fi (GPR-1-xxxx) for the full-rate B-scan and firmware updates.")
                    }
                    Button(session.ble.scanning ? "Stop scanning" : "Scan") {
                        session.ble.scanning ? session.ble.stopScan() : session.ble.startScan()
                    }
                } else {
                    Section {
                        TextField("Host", text: $host)
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()
                            .keyboardType(.URL)
                        Button("Use gpr.local") { host = "gpr.local" }
                        Button("Use 192.168.4.1 (SoftAP)") { host = "192.168.4.1" }
                        Button("Connect") { session.connectWiFi(host: host) }
                            .disabled(host.isEmpty)
                    } footer: {
                        Text("Join the GPR-1-xxxx Wi-Fi network in Settings first.")
                    }
                }

                Section("Status") {
                    KeyValueRow("Link", session.transportKind?.rawValue ?? "—")
                    KeyValueRow("State", session.state.label)
                    if let h = session.hello {
                        KeyValueRow("Device", "\(h.name) rev \(h.boardRev)")
                        KeyValueRow("Serial", String(format: "%08X", h.serial))
                        KeyValueRow("Firmware", "STM32 \(Hello.version(h.fwSTM32)) · ESP32 \(Hello.version(h.fwESP32))")
                        Text(h.capabilities.names.joined(separator: " · ")).font(.footnote).foregroundStyle(.secondary)
                    }
                }
            }
            .navigationTitle("Connect")
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }
                }
            }
            .onAppear {
                host = session.wifiHost
                if session.ble.poweredOn && !session.isConnected { session.ble.startScan() }
            }
            .onChange(of: session.ble.poweredOn) { _, on in
                if on && !session.isConnected { session.ble.startScan() }
            }
            .onDisappear { session.ble.stopScan() }
            .onChange(of: session.isConnected) { _, connected in
                if connected { dismiss() }
            }
        }
    }
}
