package com.gpr1.app.core

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlin.math.sqrt

/** Speed of light in m/ns. */
const val C_M_PER_NS = 0.2998

object Fft {
    fun isPowerOfTwo(n: Int): Boolean = n > 0 && (n and (n - 1)) == 0

    fun nextPowerOfTwo(n: Int): Int {
        var p = 1
        while (p < n) p = p shl 1
        return p
    }

    /** In-place iterative radix-2 FFT. The inverse includes the 1/N factor. */
    fun transform(re: FloatArray, im: FloatArray, inverse: Boolean) {
        val n = re.size
        require(im.size == n && isPowerOfTwo(n)) { "FFT length must be a power of two" }
        var j = 0
        for (i in 1 until n) {
            var bit = n shr 1
            while (j and bit != 0) {
                j = j xor bit
                bit = bit shr 1
            }
            j = j xor bit
            if (i < j) {
                val tr = re[i]; re[i] = re[j]; re[j] = tr
                val ti = im[i]; im[i] = im[j]; im[j] = ti
            }
        }
        val sign = if (inverse) 1.0 else -1.0
        var len = 2
        while (len <= n) {
            val half = len / 2
            val step = sign * 2.0 * PI / len
            for (k in 0 until half) {
                val wr = cos(step * k)
                val wi = sin(step * k)
                var a = k
                while (a < n) {
                    val b = a + half
                    val xr = re[b] * wr - im[b] * wi
                    val xi = re[b] * wi + im[b] * wr
                    re[b] = (re[a] - xr).toFloat()
                    im[b] = (im[a] - xi).toFloat()
                    re[a] = (re[a] + xr).toFloat()
                    im[a] = (im[a] + xi).toFloat()
                    a += len
                }
            }
            len = len shl 1
        }
        if (inverse) {
            val s = 1f / n
            for (i in 0 until n) {
                re[i] *= s
                im[i] *= s
            }
        }
    }
}

/** A time-domain trace with its sample period. */
class TimeTrace(val samples: FloatArray, val dtNs: Double)

object Dsp {
    /**
     * Spectrum -> time (docs/08 §4): bin k at index k, Hann window over the n valid bins, zero-pad to
     * N (a power of two, at least n), inverse FFT, real part.
     */
    fun spectrumToTime(re: FloatArray, im: FloatArray, timeSamples: Int): FloatArray {
        val n = re.size
        val nOut = Fft.nextPowerOfTwo(max(timeSamples, n))
        val xr = FloatArray(nOut)
        val xi = FloatArray(nOut)
        for (k in 0 until n) {
            val w = if (n > 1) 0.5 - 0.5 * cos(2.0 * PI * k / (n - 1)) else 1.0
            xr[k] = (re[k] * w).toFloat()
            xi[k] = (im[k] * w).toFloat()
        }
        Fft.transform(xr, xi, inverse = true)
        return xr
    }

    /** Sample period of an N-point time trace synthesised from bins spaced fStepKhz apart. */
    fun dtNs(nTime: Int, fStepKhz: Double): Double = 1e6 / (nTime * max(fStepKhz, 1e-3))

    fun toTime(trace: Trace, timeSamples: Int): TimeTrace {
        val h = trace.header
        val im = trace.im
        return if (im == null) {
            TimeTrace(trace.re, dtNs(h.n, h.fStepKhz.toDouble()))
        } else {
            val t = spectrumToTime(trace.re, im, timeSamples)
            TimeTrace(t, dtNs(t.size, h.fStepKhz.toDouble()))
        }
    }

    /** Subtracts a centred running mean over [window] samples (truncated at the edges). */
    fun dewow(x: FloatArray, window: Int): FloatArray {
        val n = x.size
        if (n == 0 || window < 2) return x.copyOf()
        val prefix = DoubleArray(n + 1)
        for (i in 0 until n) prefix[i + 1] = prefix[i] + x[i]
        val half = window / 2
        return FloatArray(n) { i ->
            val lo = max(0, i - half)
            val hi = min(n, i + half + 1)
            (x[i] - (prefix[hi] - prefix[lo]) / (hi - lo)).toFloat()
        }
    }

    /** g(t) = (1 + a·t) · exp(b·t), t in ns. */
    fun secGain(x: FloatArray, dtNs: Double, a: Double, b: Double): FloatArray =
        FloatArray(x.size) { i ->
            val t = i * dtNs
            (x[i] * (1.0 + a * t) * exp(b * t)).toFloat()
        }

    /** Divides every sample by the RMS in a centred window of [window] samples. */
    fun agc(x: FloatArray, window: Int): FloatArray {
        val n = x.size
        if (n == 0) return x.copyOf()
        val prefix = DoubleArray(n + 1)
        for (i in 0 until n) prefix[i + 1] = prefix[i] + x[i].toDouble() * x[i]
        val half = max(1, window / 2)
        return FloatArray(n) { i ->
            val lo = max(0, i - half)
            val hi = min(n, i + half + 1)
            val rms = sqrt((prefix[hi] - prefix[lo]) / (hi - lo))
            if (rms > 1e-20) (x[i] / rms).toFloat() else 0f
        }
    }

    /** 1.4826 · median(|x − median(x)|); falls back to the RMS when the MAD is zero. */
    fun robustSigma(x: FloatArray): Float {
        if (x.isEmpty()) return 1f
        val sorted = x.copyOf()
        sorted.sort()
        val med = median(sorted)
        val dev = FloatArray(x.size) { abs(x[it] - med) }
        dev.sort()
        val mad = 1.4826f * median(dev)
        if (mad > 0f) return mad
        var ss = 0.0
        for (v in x) ss += v.toDouble() * v
        val rms = sqrt(ss / x.size).toFloat()
        return if (rms > 0f) rms else 1f
    }

    private fun median(sorted: FloatArray): Float {
        val n = sorted.size
        return if (n % 2 == 1) sorted[n / 2] else 0.5f * (sorted[n / 2 - 1] + sorted[n / 2])
    }

    /** d = c·t / (2·√εr), two-way time t in ns, depth in m. */
    fun depthM(tNs: Double, epsR: Double): Double = C_M_PER_NS * tNs / (2.0 * sqrt(max(epsR, 1.0)))

    /**
     * Hyperbola through the apex (x0, t0) and a limb point (x1, t1), two-way time
     * t(x) = √(t0² + (2(x − x0)/v)²). Returns null when the points do not describe a hyperbola.
     */
    fun fitHyperbola(x0: Double, t0Ns: Double, x1: Double, t1Ns: Double): HyperbolaFit? {
        val dt2 = t1Ns * t1Ns - t0Ns * t0Ns
        val dx = abs(x1 - x0)
        if (dt2 <= 0.0 || dx <= 0.0 || t0Ns < 0.0) return null
        val v = 2.0 * dx / sqrt(dt2)
        return HyperbolaFit(x0, t0Ns, v, (C_M_PER_NS / v) * (C_M_PER_NS / v))
    }
}

data class HyperbolaFit(val x0: Double, val t0Ns: Double, val velocityMPerNs: Double, val epsR: Double) {
    fun timeAt(x: Double): Double {
        val u = 2.0 * (x - x0) / velocityMPerNs
        return sqrt(t0Ns * t0Ns + u * u)
    }
}

/** Per-channel running mean over the last [depth] traces; 0 disables. */
class BackgroundRemover(depth: Int) {
    private val rings = HashMap<Int, Ring>()

    var depth: Int = depth
        set(value) {
            if (value != field) {
                field = value
                rings.clear()
            }
        }

    fun reset() = rings.clear()

    fun apply(channel: Int, x: FloatArray): FloatArray {
        if (depth <= 0) return x
        val existing = rings[channel]
        val ring = if (existing != null && existing.length == x.size) {
            existing
        } else {
            Ring(depth, x.size).also { rings[channel] = it }
        }
        ring.add(x)
        val inv = 1.0 / ring.count
        return FloatArray(x.size) { (x[it] - ring.sum[it] * inv).toFloat() }
    }

    private class Ring(val capacity: Int, val length: Int) {
        val traces = arrayOfNulls<FloatArray>(capacity)
        val sum = DoubleArray(length)
        var count = 0
        var head = 0

        fun add(x: FloatArray) {
            val old = traces[head]
            if (old != null) {
                for (i in 0 until length) sum[i] -= old[i]
            } else {
                count++
            }
            val copy = x.copyOf()
            traces[head] = copy
            for (i in 0 until length) sum[i] += copy[i]
            head = (head + 1) % capacity
        }
    }
}

enum class GainMode(val label: String) { OFF("Off"), SEC("Linear + exp"), AGC("AGC") }

enum class ColorMap(val label: String) {
    GRAY("Gray"), SEISMIC("Seismic"), VIRIDIS("Viridis");

    /** 256-entry ARGB lookup table, index 0 = most negative. */
    val lut: IntArray by lazy {
        when (this) {
            GRAY -> interpolate(intArrayOf(0x000000, 0xFFFFFF))
            SEISMIC -> interpolate(intArrayOf(0x00004D, 0x0000FF, 0xFFFFFF, 0xFF0000, 0x800000))
            VIRIDIS -> interpolate(intArrayOf(0x440154, 0x3B528B, 0x21908C, 0x5DC963, 0xFDE725))
        }
    }

    private companion object {
        fun interpolate(anchors: IntArray): IntArray = IntArray(256) { i ->
            val pos = i / 255.0 * (anchors.size - 1)
            val k = min(pos.toInt(), anchors.size - 2)
            val f = pos - k
            val a = anchors[k]
            val b = anchors[k + 1]
            fun ch(shift: Int): Int {
                val ca = (a shr shift) and 0xFF
                val cb = (b shr shift) and 0xFF
                return (ca + (cb - ca) * f).roundToInt().coerceIn(0, 255)
            }
            (0xFF shl 24) or (ch(16) shl 16) or (ch(8) shl 8) or ch(0)
        }
    }
}

data class ProcessingParams(
    val dewow: Boolean = true,
    val dewowWindow: Int = 31,
    val backgroundTraces: Int = 64,
    val gainMode: GainMode = GainMode.SEC,
    /** a in g(t) = (1 + a·t)·exp(b·t), per ns. */
    val gainLinear: Float = 0.05f,
    /** b in g(t), per ns. */
    val gainExp: Float = 0.01f,
    val agcWindow: Int = 64,
    val contrast: Float = 3f,
    val colorMap: ColorMap = ColorMap.GRAY,
    val epsR: Double = 6.0,
) {
    /** The subset that changes processed samples (as opposed to display-only settings). */
    fun pipelineKey(): ProcessingParams = copy(contrast = 1f, colorMap = ColorMap.GRAY, epsR = 1.0)
}

/** A processed display column: samples plus the robust σ used for display clipping. */
class ProcessedTrace(val samples: FloatArray, val dtNs: Double, val sigma: Float)

/** Stateful display pipeline: dewow → background removal → gain → robust σ. */
class TraceProcessor {
    private val background = BackgroundRemover(0)

    fun reset() = background.reset()

    fun process(channel: Int, time: TimeTrace, p: ProcessingParams): ProcessedTrace {
        background.depth = p.backgroundTraces
        var x = if (p.dewow) Dsp.dewow(time.samples, p.dewowWindow) else time.samples
        x = background.apply(channel, x)
        x = when (p.gainMode) {
            GainMode.OFF -> x
            GainMode.SEC -> Dsp.secGain(x, time.dtNs, p.gainLinear.toDouble(), p.gainExp.toDouble())
            GainMode.AGC -> Dsp.agc(x, p.agcWindow)
        }
        return ProcessedTrace(x, time.dtNs, Dsp.robustSigma(x))
    }
}
