// swift-tools-version:5.9
// Platform-independent core of the iOS app (protocol, processing, recording/export, NTRIP), built and
// unit-tested on macOS with `swift test`. The Xcode app target compiles the same files.
import PackageDescription

let package = Package(
    name: "GPRCore",
    platforms: [.macOS(.v13), .iOS(.v17)],
    products: [.library(name: "GPRCore", targets: ["GPRCore"])],
    targets: [
        .target(name: "GPRCore", path: "GPR1/Core"),
        .testTarget(name: "GPRCoreTests", dependencies: ["GPRCore"], path: "Tests/GPRCoreTests"),
    ]
)
