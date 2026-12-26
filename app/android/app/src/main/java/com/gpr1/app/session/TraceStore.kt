package com.gpr1.app.session

import android.graphics.Bitmap
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import com.gpr1.app.core.ProcessedTrace
import com.gpr1.app.core.ProcessingParams
import com.gpr1.app.core.TimeTrace
import com.gpr1.app.core.TraceHeader
import com.gpr1.app.core.TraceProcessor
import java.util.concurrent.atomic.AtomicLong

/** Latest trace of the selected channel, for the A-scan. */
class AScan(val raw: FloatArray, val processed: FloatArray, val dtNs: Double, val sigma: Float)

/**
 * A rendered B-scan. Columns are right-aligned: the newest trace is the last column of a
 * [capacity]-wide image, so the first [capacity] − [count] columns are empty.
 */
class WaterfallImage(
    val image: ImageBitmap,
    val capacity: Int,
    val count: Int,
    val samples: Int,
    val dtNs: Double,
    /** Along-track position (m) of each filled column, oldest first. */
    val xM: DoubleArray,
    val traceIdx: LongArray,
    val ascan: AScan,
)

/** Per-channel ring buffers of the last [capacity] traces, reprocessable when the pipeline changes. */
class TraceStore(val capacity: Int = 1024) {
    private val lock = Any()
    private val rings = HashMap<Int, ArrayDeque<Column>>()
    private val processor = TraceProcessor()
    private val versionCounter = AtomicLong()

    /** Increments whenever any ring changes. */
    val version: Long get() = versionCounter.get()

    fun add(channel: Int, header: TraceHeader, time: TimeTrace, xM: Double, params: ProcessingParams) {
        synchronized(lock) {
            val ring = rings.getOrPut(channel) { ArrayDeque() }
            // A new sample count (config change) makes the old columns incomparable.
            if (ring.isNotEmpty() && ring.last().raw.samples.size != time.samples.size) ring.clear()
            val processed = processor.process(channel, time, params)
            ring.addLast(Column(time, processed, header.traceIdx, xM))
            while (ring.size > capacity) ring.removeFirst()
        }
        versionCounter.incrementAndGet()
    }

    /** Re-runs the processing pipeline over every stored trace, oldest first. */
    fun reprocess(params: ProcessingParams) {
        synchronized(lock) {
            processor.reset()
            for ((channel, ring) in rings) {
                for (col in ring) col.processed = processor.process(channel, col.raw, params)
            }
        }
        versionCounter.incrementAndGet()
    }

    internal fun <T> withChannel(channel: Int, block: (List<ColumnView>) -> T): T? = synchronized(lock) {
        val ring = rings[channel]
        if (ring.isNullOrEmpty()) null else block(ring.map { ColumnView(it.raw, it.processed, it.traceIdx, it.xM) })
    }

    /** One waterfall column: the unprocessed time trace, its processed version and its position. */
    private class Column(
        val raw: TimeTrace,
        var processed: ProcessedTrace,
        val traceIdx: Long,
        val xM: Double,
    )

    internal class ColumnView(val raw: TimeTrace, val processed: ProcessedTrace, val traceIdx: Long, val xM: Double)
}

/**
 * Renders a channel into a reused ARGB bitmap (double-buffered so the UI never draws a bitmap that is
 * being written). Rows are decimated to at most [maxRows].
 */
class WaterfallRenderer(private val maxRows: Int = 512) {
    private val buffers = arrayOfNulls<Bitmap>(2)
    private var front = 0
    private var pixels = IntArray(0)

    fun render(store: TraceStore, channel: Int, params: ProcessingParams): WaterfallImage? =
        store.withChannel(channel) { cols -> draw(cols, store.capacity, params) }

    private fun draw(cols: List<TraceStore.ColumnView>, capacity: Int, params: ProcessingParams): WaterfallImage {
        val last = cols.last()
        val samples = last.processed.samples.size
        val rows = minOf(samples, maxRows).coerceAtLeast(1)
        val width = capacity
        if (pixels.size != width * rows) pixels = IntArray(width * rows)
        val lut = params.colorMap.lut
        val background = lut[128]
        pixels.fill(background)

        val offset = width - cols.size
        val xM = DoubleArray(cols.size)
        val idx = LongArray(cols.size)
        for ((c, col) in cols.withIndex()) {
            xM[c] = col.xM
            idx[c] = col.traceIdx
            val s = col.processed.samples
            if (s.size != samples) continue
            val scale = 127.5f / (params.contrast * col.processed.sigma).coerceAtLeast(1e-30f)
            val x = offset + c
            for (r in 0 until rows) {
                val v = s[(r.toLong() * samples / rows).toInt()]
                val li = (127.5f + v * scale).toInt().coerceIn(0, 255)
                pixels[r * width + x] = lut[li]
            }
        }

        val next = 1 - front
        val existing = buffers[next]
        val bmp = if (existing != null && existing.width == width && existing.height == rows) {
            existing
        } else {
            Bitmap.createBitmap(width, rows, Bitmap.Config.ARGB_8888).also { buffers[next] = it }
        }
        bmp.setPixels(pixels, 0, width, 0, 0, width, rows)
        front = next

        return WaterfallImage(
            image = bmp.asImageBitmap(),
            capacity = capacity,
            count = cols.size,
            samples = samples,
            dtNs = last.processed.dtNs,
            xM = xM,
            traceIdx = idx,
            ascan = AScan(last.raw.samples, last.processed.samples, last.processed.dtNs, last.processed.sigma),
        )
    }
}
