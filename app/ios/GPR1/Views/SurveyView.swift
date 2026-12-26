import SwiftUI

struct SurveyProfile: Identifiable {
    let id: String
    let fStartMHz: Double
    let fStopMHz: Double
    let steps: UInt16
    let stacks: UInt8
    let note: String

    static let all = [
        SurveyProfile(id: "Utility", fStartMHz: 100, fStopMHz: 1600, steps: 256, stacks: 1,
                      note: "Pipes and cables to ~3 m in typical soil"),
        SurveyProfile(id: "Concrete", fStartMHz: 500, fStopMHz: 3000, steps: 512, stacks: 2,
                      note: "Rebar, conduits and voids in slabs; high resolution"),
        SurveyProfile(id: "Deep", fStartMHz: 50, fStopMHz: 800, steps: 256, stacks: 4,
                      note: "Geology, bedrock and water table; maximum depth"),
    ]
}

struct SurveyView: View {
    @EnvironmentObject var session: DeviceSession
    @State private var cfg = GPRConfig()
    @State private var rxAuto = true
    @State private var loaded = false

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    NavigationLink {
                        CalibrateView()
                    } label: {
                        Label("Calibration", systemImage: "scope")
                    }
                }
                Section("Profile") {
                    ForEach(SurveyProfile.all) { p in
                        Button {
                            apply(p)
                        } label: {
                            VStack(alignment: .leading) {
                                Text(p.id).font(.headline)
                                Text("\(Int(p.fStartMHz))–\(Int(p.fStopMHz)) MHz · \(p.steps) steps · \(p.note)")
                                    .font(.footnote).foregroundStyle(.secondary)
                            }
                        }
                    }
                }
                Section("Sweep") {
                    mhzField("Start", value: $cfg.fStartKHz)
                    mhzField("Stop", value: $cfg.fStopKHz)
                    Picker("Steps", selection: $cfg.nSteps) {
                        ForEach([64, 128, 256, 512, 1024] as [UInt16], id: \.self) { Text("\($0)").tag($0) }
                    }
                    Stepper("Stacks \(cfg.stacks)", value: $cfg.stacks, in: 1...64)
                    Stepper("Dwell \(cfg.dwellSamples) samples", value: $cfg.dwellSamples, in: 32...1024, step: 8)
                    Stepper("PLL settle \(cfg.settleUs) µs", value: $cfg.settleUs, in: 20...500, step: 10)
                    derived
                }
                Section("Transmit / receive") {
                    Stepper("TX power \(cfg.txPowerDbm) dBm", value: $cfg.txPowerDbm, in: -40...14)
                    Toggle("RX attenuation auto", isOn: $rxAuto)
                    if !rxAuto {
                        Stepper(String(format: "RX attenuation %.1f dB", Double(min(cfg.rxAttHalfDb, 63)) / 2),
                                value: $cfg.rxAttHalfDb, in: 0...63)
                    }
                    channelToggle("Tx A → Rx A", bit: 0)
                    channelToggle("Tx A → Rx B (cross-pol)", bit: 1)
                    channelToggle("Tx B → Rx A (cross-pol)", bit: 2)
                    channelToggle("Tx B → Rx B", bit: 3)
                    channelToggle("Internal loop-back", bit: 4)
                }
                Section("Trigger") {
                    Picker("Source", selection: $cfg.trigger) {
                        Text("Time").tag(UInt8(0))
                        Text("Survey wheel").tag(UInt8(1))
                        Text("Manual").tag(UInt8(2))
                        Text("SYNC_IN (array follower)").tag(UInt8(3))
                    }
                    if cfg.trigger == 0 {
                        Stepper(cfg.tracePeriodMs == 0 ? "As fast as possible" : "Every \(cfg.tracePeriodMs) ms",
                                value: $cfg.tracePeriodMs, in: 0...2000, step: 10)
                    } else if cfg.trigger == 1 {
                        Stepper("Every \(cfg.traceSpacingMm) mm", value: $cfg.traceSpacingMm, in: 2...500, step: 2)
                    }
                }
                Section("Output") {
                    Picker("Region", selection: $cfg.region) {
                        Text("FCC").tag(UInt8(0))
                        Text("ETSI").tag(UInt8(1))
                        Text("Lab (shielded only)").tag(UInt8(2))
                    }
                    Picker("Format", selection: $cfg.outFmt) {
                        Text("Time trace (int16)").tag(UInt8(1))
                        Text("Calibrated spectrum (int16)").tag(UInt8(0))
                        Text("Spectrum (float)").tag(UInt8(2))
                    }
                    Picker("Window", selection: $cfg.window) {
                        Text("Rectangular").tag(UInt8(0))
                        Text("Hann").tag(UInt8(1))
                        Text("Blackman-Harris").tag(UInt8(2))
                        Text("Kaiser 6").tag(UInt8(3))
                    }
                    Picker("Time samples", selection: $cfg.timeSamples) {
                        ForEach([256, 512, 1024, 2048, 4096] as [UInt16], id: \.self) { Text("\($0)").tag($0) }
                    }
                    Toggle("Avoid RFI bins (listen before talk)", isOn: $cfg.rfiAvoid)
                    Toggle("Mute TX on lift-off", isOn: $cfg.liftoffMute)
                    Toggle("Log to microSD", isOn: $cfg.logSD)
                }
                Section {
                    Button("Send to device") {
                        cfg.rxAttHalfDb = rxAuto ? 0xFF : min(cfg.rxAttHalfDb, 63)
                        session.sendConfig(cfg)
                    }
                    .disabled(!session.isConnected)
                    if let e = session.effectiveConfig, e != cfg {
                        Button("Load device settings (policy-clamped)") { load(e) }
                    }
                } footer: {
                    if let e = session.effectiveConfig {
                        Text("Device: \(e.fStartKHz / 1000)–\(e.fStopKHz / 1000) MHz, \(e.nSteps) steps, TX \(e.txPowerDbm) dBm")
                    }
                }
            }
            .navigationTitle("Survey")
            .onAppear {
                if !loaded {
                    load(session.effectiveConfig ?? session.surveyConfig)
                    loaded = true
                }
            }
        }
    }

    private var derived: some View {
        let bw = Double(cfg.fStopKHz > cfg.fStartKHz ? cfg.fStopKHz - cfg.fStartKHz : 1) * 1e3
        let step = bw / Double(max(Int(cfg.nSteps) - 1, 1))
        let eps = session.processing.epsR
        let v = speedOfLightMPerNs / sqrt(eps) * 1e9
        return VStack(alignment: .leading, spacing: 2) {
            Text(String(format: "Resolution %.1f cm · max range %.1f m (εr %.0f)", v / (2 * bw) * 100,
                        v / (2 * step), eps))
            Text(String(format: "Frequency step %.2f MHz", step / 1e6))
        }
        .font(.footnote)
        .foregroundStyle(.secondary)
    }

    private func mhzField(_ title: String, value: Binding<UInt32>) -> some View {
        HStack {
            Text(title)
            Spacer()
            TextField("MHz", value: Binding(get: { Double(value.wrappedValue) / 1000 },
                                            set: { value.wrappedValue = UInt32(max(35, min(4400, $0)) * 1000) }),
                      format: .number.precision(.fractionLength(0...1)))
                .keyboardType(.decimalPad)
                .multilineTextAlignment(.trailing)
                .frame(width: 100)
            Text("MHz").foregroundStyle(.secondary)
        }
    }

    private func channelToggle(_ title: String, bit: UInt8) -> some View {
        Toggle(title, isOn: Binding(get: { cfg.channels & (1 << bit) != 0 },
                                    set: { on in
                                        cfg.channels = on ? cfg.channels | (1 << bit) : cfg.channels & ~(1 << bit)
                                        if cfg.channels == 0 { cfg.channels = 1 }
                                    }))
    }

    private func apply(_ p: SurveyProfile) {
        cfg.fStartKHz = UInt32(p.fStartMHz * 1000)
        cfg.fStopKHz = UInt32(p.fStopMHz * 1000)
        cfg.nSteps = p.steps
        cfg.stacks = p.stacks
    }

    private func load(_ c: GPRConfig) {
        cfg = c
        rxAuto = c.rxAttHalfDb == 0xFF
    }
}
