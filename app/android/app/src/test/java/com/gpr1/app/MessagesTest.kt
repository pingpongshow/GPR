package com.gpr1.app

import com.gpr1.app.core.ExpStatus
import com.gpr1.app.core.GprConfig
import com.gpr1.app.core.LeWriter
import com.gpr1.app.core.Nav
import com.gpr1.app.core.PowerInfo
import com.gpr1.app.core.Status
import com.gpr1.app.core.Trace
import com.gpr1.app.core.TraceHeader
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

class MessagesTest {
    @Test
    fun configRoundTrip() {
        val cfg = GprConfig(
            fStartKhz = 500_000, fStopKhz = 3_000_000, nSteps = 512, dwellSamples = 64, settleUs = 40,
            txPowerDbm = -3, rxAttHalfDb = 12, channels = 0x13, stacks = 8, trigger = 1, outFmt = 0,
            traceSpacingMm = 25, tracePeriodMs = 100, region = 1, window = 2, timeSamples = 2048,
            rfiAvoid = false, liftoffMute = true, logSd = false,
        )
        val bytes = cfg.encode()
        assertEquals(GprConfig.SIZE, bytes.size)
        assertEquals(cfg, GprConfig.decode(bytes))
    }

    @Test
    fun structSizes() {
        assertEquals(28, Status.SIZE)
        assertEquals(32, PowerInfo.SIZE)
        assertEquals(32, ExpStatus.SIZE)
        assertEquals(44, TraceHeader.SIZE)
        assertEquals(40, Nav.SIZE)
        assertEquals(32, GprConfig.SIZE)

        assertNotNull(Status.decode(ByteArray(28)))
        assertNull(Status.decode(ByteArray(27)))
        assertNotNull(PowerInfo.decode(ByteArray(32)))
        assertNull(PowerInfo.decode(ByteArray(31)))
        assertNotNull(ExpStatus.decode(ByteArray(32)))
        assertNull(ExpStatus.decode(ByteArray(31)))
        assertNotNull(Nav.decode(ByteArray(40), 0))
        assertNull(Nav.decode(ByteArray(39), 0))
    }

    @Test
    fun powerInfoFieldOrder() {
        // Same values as the gpr_tool.py self-test.
        val p = LeWriter(32)
            .u16(5000).u16(900).u16(8000).u16(7900).i16(1500).u8(1).u8(2).u16(20000).u16(2250)
            .u8(55).u8(98).u16(3000).u16(5400).u16(0xFFFF).u16(80).i8(25).i8(41).u16(0).u16(0)
            .toByteArray()
        val info = PowerInfo.decode(p)!!
        assertEquals(1, info.input)
        assertEquals(1500, info.ibatMa)
        assertEquals(20000, info.pdMv)
        assertEquals(55, info.socPct)
        assertEquals(PowerInfo.TIME_NA, info.timeToEmptyMin)
        assertEquals(41, info.chargerTempC)
    }

    @Test
    fun timeTraceDecode() {
        val n = 4
        val header = LeWriter(TraceHeader.SIZE)
            .u32(5).i64(123_456_789L).u32(1000).i32(-7).u8(1).u8(TraceHeader.FMT_TIME_I16).u16(n)
            .u32(100_000).u32(10_000).f32(0.001f).u16(0x10).u8(0).u8(12).u16(42).u16(0)
            .toByteArray()
        val body = LeWriter(2 * n).i16(1000).i16(-1000).i16(0).i16(32767).toByteArray()
        val trace = Trace.decode(header + body)!!
        assertEquals(5L, trace.header.traceIdx)
        assertEquals(-7, trace.header.wheelCounts)
        assertEquals(42, trace.header.navSeq)
        assertNull(trace.im)
        assertEquals(1.0f, trace.re[0], 1e-6f)
        assertEquals(-1.0f, trace.re[1], 1e-6f)
        assertEquals(32.767f, trace.re[3], 1e-4f)
        assertNull(Trace.decode(header + body.copyOf(2 * n - 1)))
    }
}
