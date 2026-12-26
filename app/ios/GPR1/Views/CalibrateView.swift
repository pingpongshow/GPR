import Charts
import SwiftUI

struct CalibrateView: View {
    @EnvironmentObject var session: DeviceSession

    var body: some View {
        List {
            Section {
                ForEach(CalKind.allCases) { k in
                    Button {
                        session.calibrate(k)
                    } label: {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(k.label).font(.headline)
                            Text(k.detail).font(.footnote).foregroundStyle(.secondary)
                        }
                    }
                    .disabled(!session.isConnected)
                }
            } footer: {
                Text("Air shot and plate calibrations transmit: hold SCAN while they run.")
            }
            if let c = session.calResult {
                Section("Last result") {
                    KeyValueRow("Calibration", CalKind(rawValue: c.kind)?.label ?? "\(c.kind)")
                    KeyValueRow("Result", c.result == 0 ? "OK" : "Failed (\(c.result))")
                    KeyValueRow("Time zero", String(format: "%.3f ns", c.timeZeroNs))
                    KeyValueRow("Direct wave", String(format: "%.1f dBFS", c.directWaveDbfs))
                    KeyValueRow("RX attenuation", String(format: "%.1f dB", Double(c.rxAttHalfDb) / 2))
                }
            }
            if !session.rfiMap.isEmpty {
                Section("RFI occupancy") {
                    Chart {
                        ForEach(Array(session.rfiMap.enumerated()), id: \.offset) { i, v in
                            BarMark(x: .value("Bin", i), y: .value("Occupancy", Int(v)))
                                .foregroundStyle(v > 128 ? Color.red : Color.accentColor)
                        }
                    }
                    .chartXAxisLabel("Frequency bin")
                    .frame(height: 160)
                    let busy = session.rfiMap.filter { $0 > 128 }.count
                    Text("\(busy) of \(session.rfiMap.count) bins occupied; they are skipped and interpolated.")
                        .font(.footnote).foregroundStyle(.secondary)
                }
            }
        }
        .navigationTitle("Calibrate")
    }
}
