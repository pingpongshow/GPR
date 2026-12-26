package com.gpr1.app.core

import java.io.BufferedOutputStream
import java.io.DataOutputStream
import java.io.File
import java.io.FileOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.Locale
import kotlin.math.max
import kotlin.math.roundToInt
import kotlin.math.roundToLong

data class ExportResult(val file: File, val traces: Int, val skipped: Int)

/**
 * Positions for traces: linear interpolation of the NAV track by GNSS time (clamped at the ends),
 * falling back to the NAV sample whose sequence number is nearest to the trace's nav_seq.
 */
class PositionInterpolator(navs: List<Nav>) {
    private val all = navs.filter { it.hasPosition }
    private val timed = all.filter { it.tGnssNs > 0 }.sortedBy { it.tGnssNs }

    /** Returns (lat, lon, h) or null if the session has no position fixes. */
    fun at(tGnssNs: Long, navSeq: Int): DoubleArray? {
        if (tGnssNs != 0L && timed.isNotEmpty()) return interpolate(tGnssNs)
        if (all.isEmpty()) return null
        val nearest = all.minBy { seqDistance(it.seq, navSeq) }
        return doubleArrayOf(nearest.lat, nearest.lon, nearest.heightM)
    }

    private fun interpolate(t: Long): DoubleArray {
        if (t <= timed.first().tGnssNs) return timed.first().let { doubleArrayOf(it.lat, it.lon, it.heightM) }
        if (t >= timed.last().tGnssNs) return timed.last().let { doubleArrayOf(it.lat, it.lon, it.heightM) }
        var lo = 0
        var hi = timed.size - 1
        while (hi - lo > 1) {
            val mid = (lo + hi) ushr 1
            if (timed[mid].tGnssNs <= t) lo = mid else hi = mid
        }
        val a = timed[lo]
        val b = timed[hi]
        val span = (b.tGnssNs - a.tGnssNs).toDouble()
        val f = if (span > 0) (t - a.tGnssNs) / span else 0.0
        return doubleArrayOf(
            a.lat + (b.lat - a.lat) * f,
            a.lon + (b.lon - a.lon) * f,
            a.heightM + (b.heightM - a.heightM) * f,
        )
    }

    private fun seqDistance(a: Int, b: Int): Int = Math.abs(((a - b + 32768) and 0xFFFF) - 32768)
}

object Export {
    /** All NAV samples of a session, in file order. */
    fun readNav(session: File): List<Nav> {
        val navs = ArrayList<Nav>()
        SessionFile.forEachFrame(session) { f ->
            if (f.type == MsgType.NAV) Nav.decode(f.payload, f.seq)?.let { navs.add(it) }
        }
        return navs
    }

    /**
     * SEG-Y rev 1 (big-endian, IEEE float), laid out like `tools/gpr_tool.py segy`. Spectrum traces are
     * converted to time traces with the processing IFFT ([timeSamples] points). The first exported trace
     * fixes the sample count; traces of a different length are skipped.
     */
    fun segy(session: File, out: File, timeSamples: Int): ExportResult {
        val positions = PositionInterpolator(readNav(session))
        var ns = 0
        var dtPs = 0L
        var written = 0
        var skipped = 0
        DataOutputStream(BufferedOutputStream(FileOutputStream(out), 1 shl 16)).use { os ->
            SessionFile.forEachFrame(session) { frame ->
                if (frame.type != MsgType.TRACE) return@forEachFrame
                val trace = Trace.decode(frame.payload) ?: return@forEachFrame
                val time = Dsp.toTime(trace, timeSamples)
                if (ns == 0) {
                    ns = time.samples.size
                    dtPs = (time.dtNs * 1000.0).roundToLong()
                    writeSegyHeaders(os, ns, dtPs)
                }
                if (time.samples.size != ns) {
                    skipped++
                    return@forEachFrame
                }
                val pos = positions.at(trace.header.tGnssNs, trace.header.navSeq)
                os.write(segyTraceHeader(written + 1, ns, dtPs, pos))
                for (v in time.samples) os.writeFloat(v)
                written++
            }
        }
        if (written == 0) out.delete()
        return ExportResult(out, written, skipped)
    }

    private fun writeSegyHeaders(os: DataOutputStream, ns: Int, dtPs: Long) {
        val text = StringBuilder("C 1 GPR-1 SFCW GPR".padEnd(80))
        for (i in 2..40) text.append(String.format(Locale.US, "C%2d", i).padEnd(80))
        os.write(text.toString().toByteArray(Charsets.US_ASCII))
        val bh = ByteBuffer.allocate(400).order(ByteOrder.BIG_ENDIAN)
        bh.putShort(16, sampleIntervalField(dtPs))
        bh.putShort(20, ns.toShort())
        bh.putShort(24, 5)
        bh.putShort(300, 0x0100)
        bh.putShort(302, 1)
        os.write(bh.array())
    }

    private fun segyTraceHeader(seq: Int, ns: Int, dtPs: Long, pos: DoubleArray?): ByteArray {
        val th = ByteBuffer.allocate(240).order(ByteOrder.BIG_ENDIAN)
        th.putInt(0, seq)
        th.putShort(70, (-10000).toShort())
        th.putShort(88, 2)
        if (pos != null) {
            th.putInt(72, (pos[1] * 1e4).roundToInt())
            th.putInt(76, (pos[0] * 1e4).roundToInt())
        }
        th.putShort(114, ns.toShort())
        th.putShort(116, sampleIntervalField(dtPs))
        return th.array()
    }

    /** gpr_tool.py stores ps/1000 in the microsecond field (GPR convention). */
    private fun sampleIntervalField(dtPs: Long): Short = max(1L, dtPs / 1000).toInt().toShort()

    /** CSV track: one row per trace, `idx,t_gnss_ns,lat,lon,h_m,channel,flags`. */
    fun csv(session: File, out: File): ExportResult {
        val positions = PositionInterpolator(readNav(session))
        var rows = 0
        out.bufferedWriter().use { w ->
            w.write("idx,t_gnss_ns,lat,lon,h_m,channel,flags\n")
            SessionFile.forEachFrame(session) { frame ->
                if (frame.type != MsgType.TRACE || frame.payload.size < TraceHeader.SIZE) return@forEachFrame
                val h = TraceHeader.decode(LeReader(frame.payload))
                val pos = positions.at(h.tGnssNs, h.navSeq)
                val coords = if (pos != null) {
                    String.format(Locale.US, "%.8f,%.8f,%.3f", pos[0], pos[1], pos[2])
                } else {
                    ",,"
                }
                w.write("${h.traceIdx},${h.tGnssNs},$coords,${h.channel},${h.flags}\n")
                rows++
            }
        }
        return ExportResult(out, rows, 0)
    }
}
