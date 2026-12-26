package com.gpr1.app.core

import java.nio.ByteBuffer
import java.nio.ByteOrder

/** Sequential little-endian reader over a byte range. Unsigned values are widened to Int/Long. */
class LeReader(bytes: ByteArray, offset: Int = 0, length: Int = bytes.size - offset) {
    private val buf: ByteBuffer = ByteBuffer.wrap(bytes, offset, length).slice().order(ByteOrder.LITTLE_ENDIAN)

    val remaining: Int get() = buf.remaining()

    fun u8(): Int = buf.get().toInt() and 0xFF
    fun i8(): Int = buf.get().toInt()
    fun u16(): Int = buf.getShort().toInt() and 0xFFFF
    fun i16(): Int = buf.getShort().toInt()
    fun u32(): Long = buf.getInt().toLong() and 0xFFFFFFFFL
    fun i32(): Int = buf.getInt()
    fun i64(): Long = buf.getLong()
    fun f32(): Float = buf.getFloat()

    fun bytes(n: Int): ByteArray {
        val out = ByteArray(n)
        buf.get(out)
        return out
    }

    fun skip(n: Int) {
        buf.position(buf.position() + n)
    }

    /** Fixed-size, NUL-padded C string. */
    fun cString(n: Int): String {
        val raw = bytes(n)
        var end = raw.indexOf(0.toByte())
        if (end < 0) end = n
        return String(raw, 0, end, Charsets.UTF_8)
    }
}

/** Fixed-size little-endian writer. Values are truncated to the field width. */
class LeWriter(size: Int) {
    private val buf: ByteBuffer = ByteBuffer.allocate(size).order(ByteOrder.LITTLE_ENDIAN)

    fun u8(v: Int): LeWriter = apply { buf.put(v.toByte()) }
    fun i8(v: Int): LeWriter = apply { buf.put(v.toByte()) }
    fun u16(v: Int): LeWriter = apply { buf.putShort(v.toShort()) }
    fun i16(v: Int): LeWriter = apply { buf.putShort(v.toShort()) }
    fun u32(v: Long): LeWriter = apply { buf.putInt(v.toInt()) }
    fun i32(v: Int): LeWriter = apply { buf.putInt(v) }
    fun i64(v: Long): LeWriter = apply { buf.putLong(v) }
    fun f32(v: Float): LeWriter = apply { buf.putFloat(v) }
    fun zeros(n: Int): LeWriter = apply { repeat(n) { buf.put(ZERO) } }

    /** Writes [s] as UTF-8 into an n-byte field, truncated so it is always NUL-terminated. */
    fun cString(s: String, n: Int): LeWriter = apply {
        val raw = s.toByteArray(Charsets.UTF_8)
        val len = minOf(raw.size, n - 1)
        buf.put(raw, 0, len)
        zeros(n - len)
    }

    fun toByteArray(): ByteArray = buf.array()
}

private const val ZERO: Byte = 0
