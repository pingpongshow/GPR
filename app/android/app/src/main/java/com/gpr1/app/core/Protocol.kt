package com.gpr1.app.core

import java.util.concurrent.atomic.AtomicInteger

/** Message type codes (firmware/common/gpr_protocol.h, enum gpr_msg). */
object MsgType {
    const val HELLO = 0x01
    const val STATUS = 0x02
    const val LOG_TEXT = 0x03
    const val TRACE = 0x10
    const val NAV = 0x11
    const val MARK = 0x12
    const val RFI_MAP = 0x13
    const val CAL_RESULT = 0x14
    const val POD_INFO = 0x15
    const val GNSS_RAW = 0x16
    const val POWER_INFO = 0x17
    const val EXP_STATUS = 0x18
    const val SET_CONFIG = 0x20
    const val START = 0x21
    const val STOP = 0x22
    const val CALIBRATE = 0x23
    const val RTCM = 0x24
    const val POWER = 0x25
    const val LOG = 0x26
    const val POD_WRITE = 0x27
    const val SET_NAV = 0x28
    const val GET_CONFIG = 0x29
    const val BEEP = 0x2A
    const val EXPANSION = 0x2B
    const val ACK = 0x30
    const val PING = 0x31

    fun name(type: Int): String = when (type) {
        HELLO -> "HELLO"
        STATUS -> "STATUS"
        LOG_TEXT -> "LOG_TEXT"
        TRACE -> "TRACE"
        NAV -> "NAV"
        MARK -> "MARK"
        RFI_MAP -> "RFI_MAP"
        CAL_RESULT -> "CAL_RESULT"
        POD_INFO -> "POD_INFO"
        GNSS_RAW -> "GNSS_RAW"
        POWER_INFO -> "POWER_INFO"
        EXP_STATUS -> "EXP_STATUS"
        SET_CONFIG -> "SET_CONFIG"
        START -> "START"
        STOP -> "STOP"
        CALIBRATE -> "CALIBRATE"
        RTCM -> "RTCM"
        POWER -> "POWER"
        LOG -> "LOG"
        POD_WRITE -> "POD_WRITE"
        SET_NAV -> "SET_NAV"
        GET_CONFIG -> "CONFIG"
        BEEP -> "BEEP"
        EXPANSION -> "EXPANSION"
        ACK -> "ACK"
        PING -> "PING"
        else -> "0x%02X".format(type)
    }
}

object Protocol {
    const val MAGIC = 0x5047
    const val HDR_SIZE = 8
    const val CRC_SIZE = 2
    const val MAX_PAYLOAD = 12288
    const val MAX_RTCM_PER_FRAME = 1024

    const val FLAG_ACK_REQ = 0x01
    const val FLAG_FRAGMENT = 0x02
    const val FLAG_FROM_APP = 0x80

    private val CRC_TABLE = IntArray(256) { i ->
        var crc = i shl 8
        repeat(8) { crc = if (crc and 0x8000 != 0) (crc shl 1) xor 0x1021 else crc shl 1 }
        crc and 0xFFFF
    }

    /** CRC-16/CCITT-FALSE: poly 0x1021, init 0xFFFF, no reflection, no final xor. */
    fun crc16(data: ByteArray, offset: Int = 0, length: Int = data.size - offset, init: Int = 0xFFFF): Int {
        var crc = init
        for (i in offset until offset + length) {
            val idx = ((crc ushr 8) xor data[i].toInt()) and 0xFF
            crc = ((crc shl 8) xor CRC_TABLE[idx]) and 0xFFFF
        }
        return crc
    }

    fun encode(type: Int, payload: ByteArray = ByteArray(0), seq: Int = 0, flags: Int = 0): ByteArray {
        require(payload.size <= MAX_PAYLOAD) { "payload too large: ${payload.size}" }
        val out = ByteArray(HDR_SIZE + payload.size + CRC_SIZE)
        out[0] = (MAGIC and 0xFF).toByte()
        out[1] = (MAGIC ushr 8).toByte()
        out[2] = type.toByte()
        out[3] = flags.toByte()
        out[4] = (payload.size and 0xFF).toByte()
        out[5] = (payload.size ushr 8).toByte()
        out[6] = (seq and 0xFF).toByte()
        out[7] = ((seq ushr 8) and 0xFF).toByte()
        System.arraycopy(payload, 0, out, HDR_SIZE, payload.size)
        val crc = crc16(out, 0, HDR_SIZE + payload.size)
        out[HDR_SIZE + payload.size] = (crc and 0xFF).toByte()
        out[HDR_SIZE + payload.size + 1] = (crc ushr 8).toByte()
        return out
    }
}

/** One validated frame. [raw] is the complete wire image (header, payload, CRC). */
class Frame(val type: Int, val flags: Int, val seq: Int, val payload: ByteArray, val raw: ByteArray)

/** 16-bit wrapping sequence counter shared by everything that sends on one link. */
class SeqCounter {
    private val value = AtomicInteger(0)
    fun next(): Int = value.getAndIncrement() and 0xFFFF
}

/**
 * Streaming frame decoder. Bytes may arrive in arbitrary chunks (BLE notifications, SD log reads).
 * On a bad length or CRC it drops one byte and searches for the next magic, so a corrupted frame
 * never hides a valid one that starts inside it.
 */
class FrameDecoder(private val maxPayload: Int = Protocol.MAX_PAYLOAD) {
    private var buf = ByteArray(4096)
    private var len = 0

    var crcErrors = 0L
        private set
    var bytesDropped = 0L
        private set

    fun reset() {
        len = 0
    }

    fun push(data: ByteArray, offset: Int = 0, length: Int = data.size - offset, onFrame: (Frame) -> Unit) {
        if (length <= 0) return
        ensureCapacity(len + length)
        System.arraycopy(data, offset, buf, len, length)
        len += length

        var i = 0
        while (true) {
            while (i < len && !isMagicAt(i)) {
                i++
                bytesDropped++
            }
            if (len - i < Protocol.HDR_SIZE) break
            val plen = (buf[i + 4].toInt() and 0xFF) or ((buf[i + 5].toInt() and 0xFF) shl 8)
            if (plen > maxPayload) {
                i++
                bytesDropped++
                continue
            }
            val total = Protocol.HDR_SIZE + plen + Protocol.CRC_SIZE
            if (len - i < total) break
            val crcPos = i + Protocol.HDR_SIZE + plen
            val got = (buf[crcPos].toInt() and 0xFF) or ((buf[crcPos + 1].toInt() and 0xFF) shl 8)
            if (Protocol.crc16(buf, i, Protocol.HDR_SIZE + plen) == got) {
                val raw = buf.copyOfRange(i, i + total)
                val frame = Frame(
                    type = raw[2].toInt() and 0xFF,
                    flags = raw[3].toInt() and 0xFF,
                    seq = (raw[6].toInt() and 0xFF) or ((raw[7].toInt() and 0xFF) shl 8),
                    payload = raw.copyOfRange(Protocol.HDR_SIZE, Protocol.HDR_SIZE + plen),
                    raw = raw,
                )
                i += total
                onFrame(frame)
            } else {
                crcErrors++
                bytesDropped++
                i++
            }
        }
        if (i > 0) {
            System.arraycopy(buf, i, buf, 0, len - i)
            len -= i
        }
    }

    /** Convenience for tests and file parsing. */
    fun feed(data: ByteArray): List<Frame> {
        val out = ArrayList<Frame>()
        push(data) { out.add(it) }
        return out
    }

    // A lone 0x47 at the very end is kept: its 0x50 may arrive in the next chunk.
    private fun isMagicAt(i: Int): Boolean =
        buf[i] == MAGIC_LO && (i + 1 >= len || buf[i + 1] == MAGIC_HI)

    private fun ensureCapacity(n: Int) {
        if (n <= buf.size) return
        var cap = buf.size
        while (cap < n) cap *= 2
        buf = buf.copyOf(cap)
    }

    private companion object {
        const val MAGIC_LO: Byte = 0x47
        const val MAGIC_HI: Byte = 0x50
    }
}
