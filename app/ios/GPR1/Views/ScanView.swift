import CoreGraphics
import SwiftUI

/// Builds the waterfall bitmap: one column per trace, `rows` samples from the top of each column.
enum WaterfallRenderer {
    static func image(_ columns: [ChannelBuffer.Column], rows: Int, lut: [UInt32]) -> CGImage? {
        let w = columns.count
        guard w > 0, rows > 0 else { return nil }
        var px = [UInt32](repeating: lut[128], count: w * rows)
        for (x, c) in columns.enumerated() {
            let n = min(rows, c.display.count)
            for y in 0..<n {
                px[y * w + x] = lut[Int(c.display[y] * 255)]
            }
        }
        let data = px.withUnsafeBufferPointer { Data(buffer: $0) }
        guard let provider = CGDataProvider(data: data as CFData) else { return nil }
        return CGImage(width: w, height: rows, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: w * 4,
                       space: CGColorSpaceCreateDeviceRGB(),
                       bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),
                       provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent)
    }
}

struct ScanView: View {
    @EnvironmentObject var session: DeviceSession
    @Binding var showConnect: Bool
    @State private var showProcessing = false
    @State private var hyperbolaMode = false
    @State private var apex: (col: Int, row: Int)?
    @State private var fit: HyperbolaFit?

    private var buffer: ChannelBuffer? { session.currentBuffer }

    private var rows: Int {
        guard let c = buffer?.columns.last else { return 0 }
        return max(8, Int(Double(c.display.count) * session.processing.timeWindow))
    }

    private var scanning: Bool {
        guard let s = session.status else { return false }
        return s.radarState == RadarState.armed.rawValue || s.radarState == RadarState.scanning.rawValue
    }

    var body: some View {
        NavigationStack {
            VStack(spacing: 8) {
                StatusBar().padding(.horizontal)
                if session.channelsSeen.count > 1 {
                    Picker("Channel", selection: $session.selectedChannel) {
                        ForEach(session.channelsSeen, id: \.self) { ch in Text(channelName(ch)).tag(ch) }
                    }
                    .pickerStyle(.segmented)
                    .padding(.horizontal)
                }
                waterfall
                    .frame(maxHeight: .infinity)
                AScanView(column: buffer?.columns.last)
                    .frame(height: 90)
                    .padding(.horizontal)
                controls
            }
            .navigationTitle("Scan")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button { showConnect = true } label: { Image(systemName: "antenna.radiowaves.left.and.right") }
                }
                ToolbarItemGroup(placement: .topBarTrailing) {
                    Button {
                        hyperbolaMode.toggle()
                        apex = nil
                        fit = nil
                    } label: {
                        Image(systemName: hyperbolaMode ? "scope" : "point.topleft.down.to.point.bottomright.curvepath")
                    }
                    Button { showProcessing = true } label: { Image(systemName: "dial.medium") }
                }
            }
            .sheet(isPresented: $showProcessing) {
                ProcessingSheet()
                    .presentationDetents([.medium, .large])
            }
        }
    }

    private func channelName(_ ch: UInt8) -> String {
        ["TA-RA", "TA-RB", "TB-RA", "TB-RB", "Loop"].enumerated().first { ch & (1 << $0.offset) != 0 }?.element ?? "\(ch)"
    }

    // MARK: waterfall

    private var waterfall: some View {
        let _ = session.renderTick
        let cols = buffer?.columns ?? []
        let dt = cols.last?.dtNs ?? 0
        return GeometryReader { geo in
            ZStack(alignment: .topLeading) {
                Color.black
                if let img = WaterfallRenderer.image(cols, rows: rows, lut: session.processing.colorMap.lut) {
                    Image(decorative: img, scale: 1)
                        .resizable()
                        .interpolation(.none)
                        .frame(width: geo.size.width - 44, height: geo.size.height)
                        .offset(x: 44)
                        .contentShape(Rectangle())
                        .onTapGesture { p in tap(p, size: CGSize(width: geo.size.width - 44, height: geo.size.height), cols: cols) }
                } else {
                    Text(session.isConnected ? "Hold SCAN to transmit" : "Not connected")
                        .foregroundStyle(.secondary)
                        .frame(maxWidth: .infinity, maxHeight: .infinity)
                }
                DepthAxis(rows: rows, dtNs: dt, epsR: session.processing.epsR, height: geo.size.height)
                    .frame(width: 44)
                if let apex, cols.count > 0 {
                    let w = geo.size.width - 44
                    Circle().stroke(.yellow, lineWidth: 2).frame(width: 14, height: 14)
                        .position(x: 44 + CGFloat(apex.col) / CGFloat(cols.count) * w,
                                  y: CGFloat(apex.row) / CGFloat(rows) * geo.size.height)
                }
                if hyperbolaMode { hyperbolaBanner.padding(.leading, 52).padding(.top, 6) }
            }
        }
        .clipped()
    }

    private var hyperbolaBanner: some View {
        VStack(alignment: .leading, spacing: 6) {
            if let fit {
                Text(String(format: "εr %.1f · v %.3f m/ns · depth %.2f m", fit.epsR, fit.velocityMPerNs, fit.apexDepthM))
                HStack {
                    Button("Apply εr") {
                        session.processing.epsR = (fit.epsR * 10).rounded() / 10
                        hyperbolaMode = false
                        apex = nil
                        self.fit = nil
                    }
                    Button("Again") { apex = nil; self.fit = nil }
                }
            } else {
                Text(apex == nil ? "Tap the hyperbola apex" : "Tap a point on one limb")
            }
        }
        .font(.footnote.weight(.semibold))
        .padding(8)
        .background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 8))
    }

    private func tap(_ p: CGPoint, size: CGSize, cols: [ChannelBuffer.Column]) {
        guard hyperbolaMode, !cols.isEmpty else { return }
        let col = min(cols.count - 1, max(0, Int(p.x / size.width * CGFloat(cols.count))))
        let row = min(rows - 1, max(0, Int(p.y / size.height * CGFloat(rows))))
        guard let a = apex else {
            apex = (col, row)
            return
        }
        let dt = cols[col].dtNs
        fit = fitHyperbola(apex: (cols[a.col].x, Double(a.row) * dt), limb: (cols[col].x, Double(row) * dt))
        if fit == nil { apex = nil }
    }

    // MARK: controls

    private var controls: some View {
        HStack(spacing: 12) {
            Button {
                scanning ? session.stop() : session.start()
            } label: {
                Label(scanning ? "Stop" : "Arm", systemImage: scanning ? "stop.fill" : "play.fill")
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent)
            .tint(scanning ? .red : .accentColor)

            Button { session.addMark() } label: {
                Label("Mark", systemImage: "flag.fill").frame(maxWidth: .infinity)
            }
            .buttonStyle(.bordered)

            Button { session.toggleRecording() } label: {
                Label(session.recording ? "\(session.recordedTraces)" : "Record",
                      systemImage: session.recording ? "record.circle.fill" : "record.circle")
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(.bordered)
            .tint(session.recording ? .red : .primary)
        }
        .disabled(!session.isConnected)
        .padding([.horizontal, .bottom])
    }
}

struct DepthAxis: View {
    let rows: Int
    let dtNs: Double
    let epsR: Double
    let height: CGFloat

    var body: some View {
        let maxT = Double(rows) * dtNs
        let maxD = depthMeters(timeNs: maxT, epsR: epsR)
        let step = niceStep(maxD / 6)
        ZStack(alignment: .topLeading) {
            Color.black.opacity(0.6)
            if maxD > 0 && step > 0 {
                ForEach(Array(stride(from: 0.0, through: maxD, by: step)), id: \.self) { d in
                    Text(String(format: step < 0.1 ? "%.2f" : "%.1f", d))
                        .font(.caption2.monospacedDigit())
                        .foregroundStyle(.white)
                        .position(x: 22, y: min(max(CGFloat(d / maxD) * height, 6), height - 6))
                }
                Text("m").font(.caption2).foregroundStyle(.white.opacity(0.7)).position(x: 36, y: 8)
            }
        }
    }

    private func niceStep(_ x: Double) -> Double {
        guard x > 0 else { return 0 }
        let p = pow(10, floor(log10(x)))
        let m = x / p
        return (m < 1.5 ? 1 : m < 3.5 ? 2 : m < 7.5 ? 5 : 10) * p
    }
}

struct AScanView: View {
    let column: ChannelBuffer.Column?

    var body: some View {
        Canvas { ctx, size in
            ctx.fill(Path(CGRect(origin: .zero, size: size)), with: .color(Color(.secondarySystemBackground)))
            guard let y = column?.filtered, y.count > 1 else { return }
            let peak = max(y.map { abs($0) }.max() ?? 1, 1e-12)
            var path = Path()
            for (i, v) in y.enumerated() {
                let pt = CGPoint(x: CGFloat(i) / CGFloat(y.count - 1) * size.width,
                                 y: size.height / 2 - CGFloat(v / peak) * size.height / 2 * 0.95)
                i == 0 ? path.move(to: pt) : path.addLine(to: pt)
            }
            ctx.stroke(path, with: .color(.accentColor), lineWidth: 1)
        }
        .clipShape(RoundedRectangle(cornerRadius: 6))
    }
}

struct ProcessingSheet: View {
    @EnvironmentObject var session: DeviceSession

    var body: some View {
        NavigationStack {
            Form {
                Section("Display") {
                    Picker("Colour map", selection: $session.processing.colorMap) {
                        ForEach(ColorMapKind.allCases) { Text($0.label).tag($0) }
                    }
                    slider("Contrast", value: Binding(get: { Double(session.processing.contrast) },
                                                      set: { session.processing.contrast = Float($0) }),
                           range: 0.5...10, format: "%.1f σ")
                    slider("Time window", value: $session.processing.timeWindow, range: 0.1...1, format: "%.0f %%", scale: 100)
                    slider("Dielectric εr", value: $session.processing.epsR, range: 1...81, format: "%.1f")
                }
                Section("Filters") {
                    Stepper("Dewow window \(session.processing.dewowWindow)", value: $session.processing.dewowWindow,
                            in: 0...255, step: 2)
                    Stepper(session.processing.backgroundTraces == 0 ? "Background removal off"
                                : "Background \(session.processing.backgroundTraces) traces",
                            value: $session.processing.backgroundTraces, in: 0...512, step: 16)
                }
                Section("Gain") {
                    Picker("Mode", selection: $session.processing.gainMode) {
                        ForEach(GainMode.allCases) { Text($0.label).tag($0) }
                    }
                    if session.processing.gainMode == .sec {
                        slider("Linear", value: $session.processing.gainLinear, range: 0...0.5, format: "%.3f /ns")
                        slider("Exponential", value: $session.processing.gainExp, range: 0...0.1, format: "%.3f /ns")
                    } else if session.processing.gainMode == .agc {
                        Stepper("AGC window \(session.processing.agcWindow)", value: $session.processing.agcWindow,
                                in: 8...512, step: 8)
                    }
                }
                Section {
                    Button("Reset processing") { session.processing = ProcessingParams() }
                    Button("Clear display", role: .destructive) { session.clearTraces() }
                }
            }
            .navigationTitle("Processing")
            .navigationBarTitleDisplayMode(.inline)
        }
    }

    private func slider(_ title: String, value: Binding<Double>, range: ClosedRange<Double>, format: String,
                        scale: Double = 1) -> some View {
        VStack(alignment: .leading) {
            HStack {
                Text(title)
                Spacer()
                Text(String(format: format, value.wrappedValue * scale)).foregroundStyle(.secondary).monospacedDigit()
            }
            Slider(value: value, in: range)
        }
    }
}
