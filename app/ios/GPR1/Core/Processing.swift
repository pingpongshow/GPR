// Trace processing for display: spectrum -> time, dewow, background removal, gain, clipping, colour maps,
// depth axis and hyperbola velocity fitting (definitions in docs/08_mobile_apps.md §4).
import Foundation

public let speedOfLightMPerNs = 0.299792458

// MARK: - FFT

/// In-place iterative radix-2 complex FFT. `inverse` applies the 1/N scale.
public func fft(_ re: inout [Double], _ im: inout [Double], inverse: Bool = false) {
    let n = re.count
    precondition(n > 0 && n & (n - 1) == 0 && im.count == n, "FFT length must be a power of two")
    var j = 0
    for i in 1..<n {
        var bit = n >> 1
        while j & bit != 0 {
            j ^= bit
            bit >>= 1
        }
        j |= bit
        if i < j {
            re.swapAt(i, j)
            im.swapAt(i, j)
        }
    }
    var len = 2
    while len <= n {
        let ang = 2 * Double.pi / Double(len) * (inverse ? 1 : -1)
        let wr = cos(ang), wi = sin(ang)
        var i = 0
        while i < n {
            var cr = 1.0, ci = 0.0
            for k in 0..<len / 2 {
                let a = i + k, b = i + k + len / 2
                let xr = re[b] * cr - im[b] * ci
                let xi = re[b] * ci + im[b] * cr
                re[b] = re[a] - xr; im[b] = im[a] - xi
                re[a] += xr; im[a] += xi
                let t = cr * wr - ci * wi
                ci = cr * wi + ci * wr
                cr = t
            }
            i += len
        }
        len <<= 1
    }
    if inverse {
        let s = 1.0 / Double(n)
        for k in 0..<n {
            re[k] *= s
            im[k] *= s
        }
    }
}

/// Stepped-frequency spectrum -> time trace. Bin k sits at index k (f_start + k*f_step); Hann window over the
/// valid bins, zero pad to `timeSamples`, inverse FFT, real part. Returns samples and dt (ns).
public func spectrumToTime(re: [Float], im: [Float], timeSamples: Int, fStepKHz: UInt32) -> (samples: [Float], dtNs: Double) {
    var n = max(timeSamples, 16)
    if n & (n - 1) != 0 { n = 1 << Int(ceil(log2(Double(n)))) }
    while n < re.count { n <<= 1 }
    var r = [Double](repeating: 0, count: n), i = [Double](repeating: 0, count: n)
    let m = re.count
    for k in 0..<m {
        let w = m > 1 ? 0.5 - 0.5 * cos(2 * Double.pi * Double(k) / Double(m - 1)) : 1
        r[k] = Double(re[k]) * w
        i[k] = Double(im[k]) * w
    }
    fft(&r, &i, inverse: true)
    let dt = 1e9 / (Double(n) * Double(fStepKHz) * 1e3)
    return (r.map { Float($0 * 2) }, dt)
}

// MARK: - column filters

public func dewow(_ x: [Float], window: Int) -> [Float] {
    guard window > 1, x.count > 2 else { return x }
    let h = window / 2
    var prefix = [Double](repeating: 0, count: x.count + 1)
    for k in 0..<x.count { prefix[k + 1] = prefix[k] + Double(x[k]) }
    return x.indices.map { k in
        let a = max(0, k - h), b = min(x.count, k + h + 1)
        return x[k] - Float((prefix[b] - prefix[a]) / Double(b - a))
    }
}

/// Subtracts the running mean of the last `depth` traces (per channel instance).
public final class BackgroundRemover {
    public var depth: Int
    private var history: [[Float]] = []
    private var sum: [Double] = []

    public init(depth: Int) { self.depth = depth }

    public func reset() {
        history.removeAll()
        sum.removeAll()
    }

    public func apply(_ x: [Float]) -> [Float] {
        guard depth > 0 else { return x }
        if sum.count != x.count { reset(); sum = [Double](repeating: 0, count: x.count) }
        history.append(x)
        for k in x.indices { sum[k] += Double(x[k]) }
        while history.count > depth {
            let old = history.removeFirst()
            for k in old.indices { sum[k] -= Double(old[k]) }
        }
        let n = Double(history.count)
        return x.indices.map { x[$0] - Float(sum[$0] / n) }
    }
}

public enum GainMode: String, CaseIterable, Codable, Identifiable {
    case none, sec, agc
    public var id: String { rawValue }
    public var label: String { ["Off", "Linear + exp (SEC)", "AGC"][GainMode.allCases.firstIndex(of: self)!] }
}

/// SEC gain g(t) = (1 + a t) exp(b t) with t in ns, or AGC (divide by sliding RMS).
public func applyGain(_ x: [Float], dtNs: Double, mode: GainMode, linear a: Double, exponential b: Double,
                      agcWindow: Int) -> [Float] {
    switch mode {
    case .none:
        return x
    case .sec:
        return x.indices.map { k in
            let t = Double(k) * dtNs
            return x[k] * Float((1 + a * t) * exp(b * t))
        }
    case .agc:
        let h = max(agcWindow / 2, 1)
        var prefix = [Double](repeating: 0, count: x.count + 1)
        for k in x.indices { prefix[k + 1] = prefix[k] + Double(x[k] * x[k]) }
        return x.indices.map { k in
            let lo = max(0, k - h), hi = min(x.count, k + h + 1)
            let rms = sqrt((prefix[hi] - prefix[lo]) / Double(hi - lo))
            return rms > 1e-12 ? x[k] / Float(rms) : 0
        }
    }
}

/// Robust scale (1.4826 x median absolute deviation) used for display clipping.
public func robustSigma(_ x: [Float]) -> Float {
    guard !x.isEmpty else { return 1 }
    let sorted = x.sorted()
    let med = sorted[sorted.count / 2]
    let dev = x.map { abs($0 - med) }.sorted()
    let mad = dev[dev.count / 2]
    return max(1.4826 * mad, 1e-12)
}

// MARK: - colour maps (256-entry RGBA, packed 0xAABBGGRR little-endian for CGImage)

public enum ColorMapKind: String, CaseIterable, Codable, Identifiable {
    case gray, seismic, viridis
    public var id: String { rawValue }
    public var label: String { rawValue.capitalized }

    public var lut: [UInt32] { ColorMapKind.tables[self]! }

    private static let tables: [ColorMapKind: [UInt32]] = {
        func pack(_ r: Double, _ g: Double, _ b: Double) -> UInt32 {
            let c = { (v: Double) in UInt32(max(0, min(255, (v * 255).rounded()))) }
            return 0xFF00_0000 | c(b) << 16 | c(g) << 8 | c(r)
        }
        let gray = (0..<256).map { i -> UInt32 in let v = Double(i) / 255; return pack(v, v, v) }
        let seismic = (0..<256).map { i -> UInt32 in
            let v = Double(i) / 255
            return v < 0.5 ? pack(v * 2, v * 2, 1) : pack(1, (1 - v) * 2, (1 - v) * 2)
        }
        // viridis anchors (matplotlib), linear interpolation
        let anchors: [(Double, Double, Double)] = [(0.267, 0.005, 0.329), (0.283, 0.141, 0.458), (0.254, 0.265, 0.530),
                                                   (0.207, 0.372, 0.553), (0.164, 0.471, 0.558), (0.128, 0.567, 0.551),
                                                   (0.135, 0.659, 0.518), (0.267, 0.749, 0.441), (0.478, 0.821, 0.318),
                                                   (0.741, 0.873, 0.150), (0.993, 0.906, 0.144)]
        let viridis = (0..<256).map { i -> UInt32 in
            let x = Double(i) / 255 * Double(anchors.count - 1)
            let k = min(Int(x), anchors.count - 2), f = x - Double(k)
            let a = anchors[k], b = anchors[k + 1]
            return pack(a.0 + (b.0 - a.0) * f, a.1 + (b.1 - a.1) * f, a.2 + (b.2 - a.2) * f)
        }
        return [.gray: gray, .seismic: seismic, .viridis: viridis]
    }()
}

// MARK: - depth and velocity

public func depthMeters(timeNs: Double, epsR: Double) -> Double {
    speedOfLightMPerNs * timeNs / (2 * sqrt(max(epsR, 1)))
}

public struct HyperbolaFit: Equatable {
    public var velocityMPerNs: Double
    public var epsR: Double
    public var apexDepthM: Double
}

/// Two-way time t(x) = sqrt(t0^2 + (2x/v)^2): from the apex (x0, t0) and one limb point (x1, t1).
public func fitHyperbola(apex: (x: Double, t: Double), limb: (x: Double, t: Double)) -> HyperbolaFit? {
    let dx = abs(limb.x - apex.x)
    let dt2 = limb.t * limb.t - apex.t * apex.t
    guard dx > 1e-6, dt2 > 1e-9 else { return nil }
    let v = 2 * dx / sqrt(dt2)
    guard v > 0.01, v <= speedOfLightMPerNs * 1.05 else { return nil }
    let eps = pow(speedOfLightMPerNs / v, 2)
    return HyperbolaFit(velocityMPerNs: v, epsR: eps, apexDepthM: v * apex.t / 2)
}

// MARK: - display pipeline

public struct ProcessingParams: Equatable, Codable {
    public var dewowWindow = 31
    public var backgroundTraces = 64
    public var gainMode = GainMode.sec
    public var gainLinear = 0.05          // per ns
    public var gainExp = 0.01             // per ns
    public var agcWindow = 64
    public var contrast: Float = 3        // clip at +-contrast * robust sigma
    public var colorMap = ColorMapKind.gray
    public var epsR = 9.0
    public var timeWindow = 0.5            // fraction of the unambiguous time range shown

    public init() {}
}

/// Stateful per-channel display processor: time trace -> normalised column in [0, 1].
public final class ColumnProcessor {
    public private(set) var params: ProcessingParams
    private let background: BackgroundRemover

    public init(params: ProcessingParams) {
        self.params = params
        background = BackgroundRemover(depth: params.backgroundTraces)
    }

    public func update(_ p: ProcessingParams) {
        if p.backgroundTraces != params.backgroundTraces {
            background.depth = p.backgroundTraces
            background.reset()
        }
        params = p
    }

    public func reset() { background.reset() }

    /// Filtered (unclipped) trace.
    public func filter(_ x: [Float], dtNs: Double) -> [Float] {
        var y = dewow(x, window: params.dewowWindow)
        y = background.apply(y)
        return applyGain(y, dtNs: dtNs, mode: params.gainMode, linear: params.gainLinear, exponential: params.gainExp,
                         agcWindow: params.agcWindow)
    }

    /// Map a filtered trace to [0, 1] with symmetric robust clipping.
    public func normalise(_ y: [Float]) -> [Float] {
        let lim = params.contrast * robustSigma(y)
        return y.map { min(max(($0 / lim + 1) / 2, 0), 1) }
    }
}
