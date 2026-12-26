import MapKit
import SwiftUI

struct MapScreen: View {
    @EnvironmentObject var session: DeviceSession
    @State private var camera = MapCameraPosition.automatic
    @State private var showNav = false

    private var coords: [CLLocationCoordinate2D] {
        session.track.map { CLLocationCoordinate2D(latitude: $0.lat, longitude: $0.lon) }
    }

    /// Mark positions: NAV sample closest in GNSS time (marks without time use the latest position).
    private var markCoords: [(Int, CLLocationCoordinate2D)] {
        guard !session.track.isEmpty else { return [] }
        return session.marks.enumerated().map { i, m in
            let n = session.track.min { abs($0.tGnssNs - m.tGnssNs) < abs($1.tGnssNs - m.tGnssNs) } ?? session.track.last!
            return (i, CLLocationCoordinate2D(latitude: n.lat, longitude: n.lon))
        }
    }

    var body: some View {
        NavigationStack {
            ZStack(alignment: .bottom) {
                Map(position: $camera) {
                    if coords.count > 1 {
                        MapPolyline(coordinates: coords).stroke(.orange, lineWidth: 4)
                    }
                    ForEach(markCoords, id: \.0) { i, c in
                        Marker("Mark \(i + 1)", systemImage: "flag.fill", coordinate: c).tint(.red)
                    }
                    if let n = session.lastNav, n.fix >= 2 {
                        Annotation("GPR", coordinate: CLLocationCoordinate2D(latitude: n.lat, longitude: n.lon)) {
                            Image(systemName: "location.north.circle.fill")
                                .font(.title)
                                .foregroundStyle(.white, .blue)
                                .rotationEffect(.degrees(n.heading))
                        }
                    }
                }
                .mapStyle(.hybrid(elevation: .flat))
                .mapControls { MapCompass(); MapScaleView() }
                infoCard.padding()
            }
            .navigationTitle("Map")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItemGroup(placement: .topBarTrailing) {
                    NavigationLink { NtripView() } label: { Image(systemName: "dot.radiowaves.up.forward") }
                    Button { showNav = true } label: { Image(systemName: "ruler") }
                    Button {
                        if let n = session.lastNav {
                            camera = .region(MKCoordinateRegion(center: CLLocationCoordinate2D(latitude: n.lat, longitude: n.lon),
                                                                latitudinalMeters: 60, longitudinalMeters: 60))
                        }
                    } label: { Image(systemName: "scope") }
                }
            }
            .sheet(isPresented: $showNav) { NavSettingsView() }
        }
    }

    private var infoCard: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text(session.lastNav.map { fixLabel($0.fix) } ?? "No position").font(.headline)
                Spacer()
                Label(session.ntripState == .streaming ? "NTRIP on" : "NTRIP off", systemImage: "dot.radiowaves.up.forward")
                    .font(.footnote)
                    .foregroundStyle(session.ntripState == .streaming ? .green : .secondary)
            }
            if let n = session.lastNav {
                Text(String(format: "%.7f, %.7f  ·  %.2f m", n.lat, n.lon, n.hMsl))
                    .font(.footnote.monospacedDigit())
                Text(String(format: "±%.2f m H  ±%.2f m V  ·  %.1f km/h  ·  %.1f m along",
                            n.hAcc, n.vAcc, n.speed * 3.6, n.alongTrack))
                    .font(.footnote)
                    .foregroundStyle(.secondary)
            }
        }
        .lineLimit(1)
        .minimumScaleFactor(0.8)
        .padding(12)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 12))
    }
}

struct NtripView: View {
    @EnvironmentObject var session: DeviceSession
    @State private var s = NtripSettings()
    @State private var password = ""

    var body: some View {
        Form {
            Section {
                TextField("Caster host", text: $s.host).textInputAutocapitalization(.never).autocorrectionDisabled()
                TextField("Port", value: $s.port, format: .number.grouping(.never)).keyboardType(.numberPad)
                TextField("Mount point", text: $s.mountpoint).textInputAutocapitalization(.never).autocorrectionDisabled()
                TextField("User", text: $s.username).textInputAutocapitalization(.never).autocorrectionDisabled()
                SecureField("Password", text: $password)
                Toggle("NTRIP 2.0", isOn: $s.version2)
            } header: {
                Text("Caster")
            } footer: {
                Text("Corrections are relayed to the ZED-F9P over the active link. The rover position (GGA) is sent every 10 s for network (VRS) mount points.")
            }
            Section("Status") {
                KeyValueRow("State", session.ntripState.label)
                KeyValueRow("Received", ByteCountFormatter.string(fromByteCount: Int64(session.ntripBytes), countStyle: .binary))
                if let t = session.ntripLastCorrection {
                    TimelineView(.periodic(from: .now, by: 1)) { ctx in
                        KeyValueRow("Correction age", String(format: "%.0f s", ctx.date.timeIntervalSince(t)))
                    }
                }
                if let n = session.lastNav { KeyValueRow("Fix", fixLabel(n.fix)) }
            }
            Section {
                if session.ntripState == .idle {
                    Button("Connect") { session.startNtrip(s, password: password) }
                        .disabled(!s.isComplete)
                } else {
                    Button("Disconnect", role: .destructive) { session.stopNtrip() }
                }
            }
        }
        .navigationTitle("RTK corrections")
        .onAppear {
            s = session.ntripSettings
            password = session.ntripPassword
        }
    }
}

struct NavSettingsView: View {
    @EnvironmentObject var session: DeviceSession
    @Environment(\.dismiss) private var dismiss
    @State private var c = NavConfig()

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Stepper("Forward \(c.leverXMm) mm", value: $c.leverXMm, in: -3000...3000, step: 10)
                    Stepper("Right \(c.leverYMm) mm", value: $c.leverYMm, in: -3000...3000, step: 10)
                    Stepper("Up \(c.leverZMm) mm", value: $c.leverZMm, in: 0...4000, step: 10)
                } header: {
                    Text("GNSS antenna offset from the radar footprint")
                } footer: {
                    Text("Body frame. The position of every trace is corrected for antenna tilt with the IMU attitude.")
                }
                Section {
                    Stepper("\(c.wheelCountsPerM) counts per metre", value: $c.wheelCountsPerM, in: 10...20000, step: 10)
                } header: {
                    Text("Survey wheel")
                } footer: {
                    Text("Calibrate by pushing the wheel over a measured 10 m and dividing the count by 10.")
                }
                Section("IMU mounting") {
                    Picker("Rotation", selection: $c.imuMount) {
                        Text("Standard").tag(UInt8(0))
                        Text("Rotated 90°").tag(UInt8(1))
                        Text("Rotated 180°").tag(UInt8(2))
                        Text("Rotated 270°").tag(UInt8(3))
                    }
                }
            }
            .navigationTitle("Positioning")
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") {
                        session.sendNavConfig(c)
                        dismiss()
                    }
                }
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
            }
            .onAppear { c = session.navConfig }
        }
    }
}
