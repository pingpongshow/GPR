package com.gpr1.app

import com.gpr1.app.core.C_M_PER_NS
import com.gpr1.app.core.Dsp
import com.gpr1.app.core.Fft
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.sin
import kotlin.math.sqrt

class ProcessingTest {
    @Test
    fun fftOfImpulseIsFlat() {
        val n = 64
        val re = FloatArray(n).also { it[0] = 1f }
        val im = FloatArray(n)
        Fft.transform(re, im, inverse = false)
        for (k in 0 until n) {
            assertEquals(1f, re[k], 1e-6f)
            assertEquals(0f, im[k], 1e-6f)
        }
        Fft.transform(re, im, inverse = true)
        assertEquals(1f, re[0], 1e-6f)
        for (k in 1 until n) assertEquals(0f, re[k], 1e-6f)
    }

    @Test
    fun fftOfShiftedImpulseHasLinearPhase() {
        val n = 32
        val re = FloatArray(n).also { it[3] = 1f }
        val im = FloatArray(n)
        Fft.transform(re, im, inverse = false)
        for (k in 0 until n) {
            assertEquals(cos(-2 * PI * 3 * k / n).toFloat(), re[k], 1e-5f)
            assertEquals(sin(-2 * PI * 3 * k / n).toFloat(), im[k], 1e-5f)
        }
    }

    @Test
    fun spectrumToTimeRecoversDelay() {
        val bins = 256
        val nTime = 1024
        val delaySamples = 100
        val fStepKhz = 10_000.0
        val re = FloatArray(bins)
        val im = FloatArray(bins)
        for (k in 0 until bins) {
            val phase = -2 * PI * k * delaySamples / nTime
            re[k] = cos(phase).toFloat()
            im[k] = sin(phase).toFloat()
        }
        val t = Dsp.spectrumToTime(re, im, nTime)
        assertEquals(nTime, t.size)
        val peak = t.indices.maxByOrNull { abs(t[it]) }!!
        assertEquals(delaySamples, peak)
        // dt = 1 / (N · f_step) = 1 / (1024 · 10 MHz) ≈ 97.66 ps
        assertEquals(0.09765625, Dsp.dtNs(nTime, fStepKhz), 1e-9)
    }

    @Test
    fun hyperbolaFitRecoversPermittivity() {
        val epsR = 9.0
        val v = C_M_PER_NS / sqrt(epsR)
        val x0 = 2.0
        val t0 = 12.0
        val x1 = 2.6
        val t1 = sqrt(t0 * t0 + (2 * (x1 - x0) / v) * (2 * (x1 - x0) / v))
        val fit = Dsp.fitHyperbola(x0, t0, x1, t1)
        assertNotNull(fit)
        assertEquals(epsR, fit!!.epsR, epsR * 0.01)
        assertEquals(v, fit.velocityMPerNs, v * 0.01)
        assertEquals(t1, fit.timeAt(x1), 1e-9)
        assertNull(Dsp.fitHyperbola(x0, t0, x0, t1))
        assertNull(Dsp.fitHyperbola(x0, t0, x1, t0 * 0.5))
    }

    @Test
    fun depthUsesTwoWayTime() {
        // 10 ns two-way in εr = 4: v = c/2, depth = v·t/2 ≈ 0.75 m.
        assertEquals(0.7495, Dsp.depthM(10.0, 4.0), 1e-4)
    }

    @Test
    fun dewowRemovesOffset() {
        val x = FloatArray(200) { 5f + if (it == 100) 1f else 0f }
        val y = Dsp.dewow(x, 31)
        assertEquals(0f, y[20], 1e-4f)
        assertEquals(1f - 1f / 31, y[100], 1e-4f)
    }
}
