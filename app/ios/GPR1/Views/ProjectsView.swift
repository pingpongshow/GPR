import SwiftUI

struct ProjectsView: View {
    @EnvironmentObject var session: DeviceSession
    @State private var sessions: [SessionInfo] = []

    var body: some View {
        NavigationStack {
            List {
                if sessions.isEmpty {
                    Text("No recordings yet. Use Record on the Scan tab.").foregroundStyle(.secondary)
                }
                ForEach(sessions) { s in
                    NavigationLink {
                        SessionDetailView(info: s)
                    } label: {
                        VStack(alignment: .leading) {
                            Text(s.name).font(.headline)
                            Text("\(s.created.formatted(date: .abbreviated, time: .shortened)) · " +
                                 ByteCountFormatter.string(fromByteCount: Int64(s.bytes), countStyle: .file))
                                .font(.footnote).foregroundStyle(.secondary)
                        }
                    }
                }
                .onDelete { idx in
                    idx.map { sessions[$0] }.forEach(session.store.delete)
                    refresh()
                }
            }
            .navigationTitle("Projects")
            .toolbar { EditButton() }
            .onAppear(perform: refresh)
            .onChange(of: session.recording) { _, _ in refresh() }
            .refreshable { refresh() }
        }
    }

    private func refresh() { sessions = session.store.list() }
}

struct SessionDetailView: View {
    let info: SessionInfo
    @State private var data: SessionData?
    @State private var preview: CGImage?
    @State private var exports: [URL] = []
    @State private var error: String?

    var body: some View {
        List {
            Section {
                if let preview {
                    Image(decorative: preview, scale: 1)
                        .resizable()
                        .interpolation(.none)
                        .frame(height: 220)
                        .listRowInsets(EdgeInsets())
                } else if data == nil {
                    ProgressView()
                }
            }
            if let d = data {
                Section("Contents") {
                    KeyValueRow("Traces", "\(d.traces.count)")
                    KeyValueRow("Channels", Set(d.traces.map(\.channel)).sorted().map(String.init).joined(separator: ", "))
                    KeyValueRow("Positions", "\(d.navs.count)")
                    KeyValueRow("Marks", "\(d.marks.count)")
                    if let c = d.config {
                        KeyValueRow("Sweep", "\(c.fStartKHz / 1000)–\(c.fStopKHz / 1000) MHz · \(c.nSteps) steps")
                    }
                    if let first = d.navs.first(where: { $0.fix >= 2 }) {
                        KeyValueRow("Start position", String(format: "%.6f, %.6f", first.lat, first.lon))
                    }
                }
                Section("Share") {
                    ShareLink(item: info.url) { Label("Raw session (.gpr)", systemImage: "doc") }
                    if exports.isEmpty {
                        Button("Export SEG-Y and CSV track") { export(d) }
                    }
                    ForEach(exports, id: \.self) { u in
                        ShareLink(item: u) { Label(u.lastPathComponent, systemImage: "square.and.arrow.up") }
                    }
                }
            }
            if let error { Text(error).foregroundStyle(.red) }
        }
        .navigationTitle(info.name)
        .navigationBarTitleDisplayMode(.inline)
        .task { await load() }
    }

    private func load() async {
        let url = info.url
        let result = await Task.detached(priority: .userInitiated) { () -> (SessionData?, CGImage?, String?) in
            do {
                let d = try SessionReader.read(url)
                return (d, SessionDetailView.render(d), nil)
            } catch {
                return (nil, nil, error.localizedDescription)
            }
        }.value
        data = result.0
        preview = result.1
        error = result.2
    }

    /// Default-processed B-scan of the first channel.
    nonisolated static func render(_ d: SessionData) -> CGImage? {
        guard let ch = d.traces.first?.channel else { return nil }
        let params = ProcessingParams()
        let buf = ChannelBuffer(capacity: 4000, params: params)
        let n = Int(d.config?.timeSamples ?? 1024)
        for t in d.traces where t.channel == ch {
            let (s, dt) = timeSamples(of: t, timeSamples: n)
            buf.append(raw: s, dtNs: dt, x: 0, index: t.index, flags: t.flags)
        }
        let rows = Int(Double(buf.columns.last?.display.count ?? 0) * params.timeWindow)
        return WaterfallRenderer.image(buf.columns, rows: rows, lut: params.colorMap.lut)
    }

    private func export(_ d: SessionData) {
        let dir = FileManager.default.temporaryDirectory
        let segy = dir.appendingPathComponent("\(info.name).sgy")
        let csv = dir.appendingPathComponent("\(info.name)_track.csv")
        do {
            let ch = d.traces.first?.channel
            try Exporter.segy(d, channel: ch, timeSamplesCount: Int(d.config?.timeSamples ?? 1024)).write(to: segy)
            try Exporter.csvTrack(d).write(to: csv, atomically: true, encoding: .utf8)
            exports = [segy, csv]
        } catch {
            self.error = error.localizedDescription
        }
    }
}
