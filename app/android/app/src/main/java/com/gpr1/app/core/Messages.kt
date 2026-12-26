package com.gpr1.app.core

/** A decoded device -> app message. */
sealed interface Message

/** Human-readable labels for the protocol enumerations. */
object Enums {
    val chargeState = listOf("none", "pre-charge", "fast", "taper", "done", "fault")
    val radarState = listOf("idle", "armed", "scanning", "calibrating", "RFI listen", "fault")
    val trigger = listOf("Time", "Wheel", "Manual", "SYNC_IN")
    val outFmt = listOf("CI16 spectrum", "I16 time", "CF32 spectrum")
    val region = listOf("FCC", "ETSI", "LAB")
    val window = listOf("Rectangular", "Hann", "Blackman-Harris", "Kaiser 6")
    val inputSource = listOf("none", "USB-C", "DC")
    val syncRole = listOf("Off", "Master", "Follower")
    val calKind = listOf("Loop-back", "Air shot", "Metal plate", "RFI listen", "RX auto-range")
    val channels = listOf("TA-RA", "TA-RB", "TB-RA", "TB-RB", "Loop-back")
    val capabilities = listOf(
        "RTK", "IMU", "Wheel", "SD", "Dual TX", "Dual RX", "Loop-back",
        "Expansion", "Ext ref", "XMEM", "Fuel gauge", "USB PD",
    )
    val errors = listOf(
        "PLL-T unlock", "PLL-L unlock", "ADC overrun", "Clip", "SD", "GNSS", "IMU",
        "Battery low", "Lift-off", "Regulatory", "Link", "Charger", "Ref clock lost",
    )
    val ackCode = listOf("ok", "bad CRC", "bad parameter", "busy / refused", "regulatory refusal")

    /** BQ25792 REG20 (high byte) and REG21 (low byte) fault bits, LSB first; null = reserved. */
    val chargerFaults: List<String?> = listOf(
        null, null, "TSHUT", null, "OTG UVP", "OTG OVP", "VSYS OVP", "VSYS short",
        "VAC1 OVP", "VAC2 OVP", "Converter OCP", "IBAT OCP", "IBUS OCP", "VBAT OVP", "VBUS OVP", "IBAT regulation",
    )

    fun gnssFix(v: Int): String = when (v) {
        0 -> "No fix"
        2 -> "2D"
        3 -> "3D"
        4 -> "DGNSS"
        5 -> "RTK float"
        6 -> "RTK fixed"
        else -> "fix $v"
    }

    fun label(list: List<String>, v: Int): String = list.getOrNull(v) ?: v.toString()

    fun bits(list: List<String?>, mask: Int): List<String> =
        list.indices.filter { mask and (1 shl it) != 0 }.mapNotNull { list[it] }

    fun firmware(v: Int): String = "${v ushr 8}.${v and 0xFF}"
}

data class Hello(
    val protoVersion: Int,
    val boardRev: Int,
    val fwStm32: Int,
    val fwEsp32: Int,
    val serial: Long,
    val capabilities: Long,
    val name: String,
) : Message {
    companion object {
        const val SIZE = 30

        fun decode(p: ByteArray): Hello? {
            if (p.size < SIZE) return null
            val r = LeReader(p)
            return Hello(r.u8(), r.u8(), r.u16(), r.u16(), r.u32(), r.u32(), r.cString(16))
        }
    }
}

data class Status(
    val uptimeMs: Long,
    val vbatMv: Int,
    val ibatMa: Int,
    val socPct: Int,
    val chargeState: Int,
    val tempBoardC: Int,
    val radarState: Int,
    val deadman: Boolean,
    val gnssFix: Int,
    val gnssSats: Int,
    val podPresent: Boolean,
    val errors: Int,
    val traceRateX10: Int,
    val tracesTotal: Long,
    val sdFreeMb: Long,
) : Message {
    val traceRate: Float get() = traceRateX10 / 10f

    companion object {
        const val SIZE = 28
        const val RADAR_SCANNING = 2

        fun decode(p: ByteArray): Status? {
            if (p.size < SIZE) return null
            val r = LeReader(p)
            return Status(
                uptimeMs = r.u32(), vbatMv = r.u16(), ibatMa = r.i16(), socPct = r.u8(), chargeState = r.u8(),
                tempBoardC = r.i8(), radarState = r.u8(), deadman = r.u8() != 0, gnssFix = r.u8(),
                gnssSats = r.u8(), podPresent = r.u8() != 0, errors = r.u16(), traceRateX10 = r.u16(),
                tracesTotal = r.u32(), sdFreeMb = r.u32(),
            )
        }
    }
}

/** gpr_config_t. Sent as SET_CONFIG (0x20); the device echoes the effective config as 0x29. */
data class GprConfig(
    val fStartKhz: Long = 100_000,
    val fStopKhz: Long = 2_600_000,
    val nSteps: Int = 256,
    val dwellSamples: Int = 120,
    val settleUs: Int = 60,
    val txPowerDbm: Int = -10,
    val rxAttHalfDb: Int = RX_ATT_AUTO,
    val channels: Int = 1,
    val stacks: Int = 1,
    val trigger: Int = 0,
    val outFmt: Int = 1,
    val traceSpacingMm: Int = 20,
    val tracePeriodMs: Int = 0,
    val region: Int = 0,
    val window: Int = 1,
    val timeSamples: Int = 1024,
    val rfiAvoid: Boolean = true,
    val liftoffMute: Boolean = true,
    val logSd: Boolean = true,
) : Message {
    val fStepKhz: Double get() = if (nSteps > 1) (fStopKhz - fStartKhz).toDouble() / (nSteps - 1) else 0.0
    val channelCount: Int get() = Integer.bitCount(channels and 0x1F)

    fun encode(): ByteArray = LeWriter(SIZE)
        .u32(fStartKhz).u32(fStopKhz).u16(nSteps).u16(dwellSamples).u16(settleUs)
        .i8(txPowerDbm).u8(rxAttHalfDb).u8(channels).u8(stacks).u8(trigger).u8(outFmt)
        .u16(traceSpacingMm).u16(tracePeriodMs).u8(region).u8(window).u16(timeSamples)
        .u8(if (rfiAvoid) 1 else 0).u8(if (liftoffMute) 1 else 0).u8(if (logSd) 1 else 0).u8(0)
        .toByteArray()

    companion object {
        const val SIZE = 32
        const val RX_ATT_AUTO = 0xFF

        fun decode(p: ByteArray): GprConfig? {
            if (p.size < SIZE) return null
            val r = LeReader(p)
            return GprConfig(
                fStartKhz = r.u32(), fStopKhz = r.u32(), nSteps = r.u16(), dwellSamples = r.u16(),
                settleUs = r.u16(), txPowerDbm = r.i8(), rxAttHalfDb = r.u8(), channels = r.u8(),
                stacks = r.u8(), trigger = r.u8(), outFmt = r.u8(), traceSpacingMm = r.u16(),
                tracePeriodMs = r.u16(), region = r.u8(), window = r.u8(), timeSamples = r.u16(),
                rfiAvoid = r.u8() != 0, liftoffMute = r.u8() != 0, logSd = r.u8() != 0,
            )
        }
    }
}

data class TraceHeader(
    val traceIdx: Long,
    val tGnssNs: Long,
    val tLocalUs: Long,
    val wheelCounts: Int,
    val channel: Int,
    val outFmt: Int,
    val n: Int,
    val fStartKhz: Long,
    val fStepKhz: Long,
    val scale: Float,
    val flags: Int,
    val txAttHalfDb: Int,
    val rxAttHalfDb: Int,
    val navSeq: Int,
) {
    companion object {
        const val SIZE = 44
        const val FMT_CI16 = 0
        const val FMT_TIME_I16 = 1
        const val FMT_CF32 = 2

        fun decode(r: LeReader): TraceHeader {
            val h = TraceHeader(
                traceIdx = r.u32(), tGnssNs = r.i64(), tLocalUs = r.u32(), wheelCounts = r.i32(),
                channel = r.u8(), outFmt = r.u8(), n = r.u16(), fStartKhz = r.u32(), fStepKhz = r.u32(),
                scale = r.f32(), flags = r.u16(), txAttHalfDb = r.u8(), rxAttHalfDb = r.u8(), navSeq = r.u16(),
            )
            r.skip(2)
            return h
        }
    }
}

/**
 * A TRACE frame. Time traces (fmt 1) fill [re] only; spectra (fmt 0/2) fill [re] and [im] per bin.
 * Values are already multiplied by the header scale.
 */
class Trace(val header: TraceHeader, val re: FloatArray, val im: FloatArray?) : Message {
    companion object {
        fun decode(p: ByteArray): Trace? {
            if (p.size < TraceHeader.SIZE) return null
            val r = LeReader(p)
            val h = TraceHeader.decode(r)
            val n = h.n
            return when (h.outFmt) {
                TraceHeader.FMT_TIME_I16 -> {
                    if (r.remaining < n * 2) return null
                    Trace(h, FloatArray(n) { r.i16() * h.scale }, null)
                }
                TraceHeader.FMT_CI16 -> {
                    if (r.remaining < n * 4) return null
                    val re = FloatArray(n)
                    val im = FloatArray(n)
                    for (k in 0 until n) {
                        re[k] = r.i16() * h.scale
                        im[k] = r.i16() * h.scale
                    }
                    Trace(h, re, im)
                }
                TraceHeader.FMT_CF32 -> {
                    if (r.remaining < n * 8) return null
                    val re = FloatArray(n)
                    val im = FloatArray(n)
                    for (k in 0 until n) {
                        re[k] = r.f32()
                        im[k] = r.f32()
                    }
                    Trace(h, re, im)
                }
                else -> null
            }
        }
    }
}

data class Nav(
    val seq: Int,
    val tGnssNs: Long,
    val latE7: Int,
    val lonE7: Int,
    val hMslMm: Int,
    val hAccMm: Int,
    val vAccMm: Int,
    val rollCdeg: Int,
    val pitchCdeg: Int,
    val headingCdeg: Int,
    val speedMms: Int,
    val alongTrackMm: Int,
    val fix: Int,
    val source: Int,
) : Message {
    val lat: Double get() = latE7 * 1e-7
    val lon: Double get() = lonE7 * 1e-7
    val heightM: Double get() = hMslMm * 1e-3
    val hasPosition: Boolean get() = fix >= 2 && (latE7 != 0 || lonE7 != 0)

    companion object {
        const val SIZE = 40

        fun decode(p: ByteArray, seq: Int): Nav? {
            if (p.size < SIZE) return null
            val r = LeReader(p)
            return Nav(
                seq = seq, tGnssNs = r.i64(), latE7 = r.i32(), lonE7 = r.i32(), hMslMm = r.i32(),
                hAccMm = r.u16(), vAccMm = r.u16(), rollCdeg = r.i16(), pitchCdeg = r.i16(),
                headingCdeg = r.u16(), speedMms = r.i16(), alongTrackMm = r.i32(), fix = r.u8(), source = r.u8(),
            )
        }
    }
}

data class Mark(val traceIdx: Long, val tGnssNs: Long, val kind: Int) : Message {
    fun encode(): ByteArray = LeWriter(SIZE).u32(traceIdx).i64(tGnssNs).u8(kind).zeros(3).toByteArray()

    companion object {
        const val SIZE = 16
        const val KIND_APP = 1

        fun decode(p: ByteArray): Mark? {
            if (p.size < SIZE) return null
            val r = LeReader(p)
            return Mark(r.u32(), r.i64(), r.u8())
        }
    }
}

class RfiMap(val occupancy: IntArray) : Message {
    companion object {
        fun decode(p: ByteArray): RfiMap? {
            if (p.size < 2) return null
            val r = LeReader(p)
            val n = minOf(r.u16(), r.remaining)
            return RfiMap(IntArray(n) { r.u8() })
        }
    }
}

data class CalResult(
    val kind: Int,
    val result: Int,
    val n: Int,
    val timeZeroNs: Float,
    val directWaveDbfs: Float,
    val rxAttHalfDb: Int,
) : Message {
    companion object {
        const val SIZE = 16

        fun decode(p: ByteArray): CalResult? {
            if (p.size < SIZE) return null
            val r = LeReader(p)
            return CalResult(r.u8(), r.u8(), r.u16(), r.f32(), r.f32(), r.u8())
        }
    }
}

data class PodInfo(
    val eui48: String,
    val model: Int,
    val fMinKhz: Long,
    val fMaxKhz: Long,
    val phaseCenterMm: Int,
    val separationMm: Int,
    val timeZeroPs: Int,
    val polA: Int,
    val polB: Int,
    val name: String,
) : Message {
    companion object {
        const val SIZE = 40

        fun decode(p: ByteArray): PodInfo? {
            if (p.size < SIZE) return null
            val r = LeReader(p)
            val eui = r.bytes(6).joinToString(":") { "%02X".format(it.toInt() and 0xFF) }
            return PodInfo(
                eui48 = eui, model = r.u16(), fMinKhz = r.u32(), fMaxKhz = r.u32(), phaseCenterMm = r.i16(),
                separationMm = r.u16(), timeZeroPs = r.i16(), polA = r.u8(), polB = r.u8(), name = r.cString(16),
            )
        }
    }
}

data class PowerInfo(
    val vbusMv: Int,
    val ibusMa: Int,
    val vsysMv: Int,
    val vbatMv: Int,
    val ibatMa: Int,
    val input: Int,
    val chargeState: Int,
    val pdMv: Int,
    val pdMa: Int,
    val socPct: Int,
    val sohPct: Int,
    val remainingMah: Int,
    val fullMah: Int,
    val timeToEmptyMin: Int,
    val timeToFullMin: Int,
    val packTempC: Int,
    val chargerTempC: Int,
    val chargerFaults: Int,
) : Message {
    val hasGauge: Boolean get() = socPct != NO_GAUGE

    companion object {
        const val SIZE = 32
        const val NO_GAUGE = 0xFF
        const val TIME_NA = 0xFFFF

        fun decode(p: ByteArray): PowerInfo? {
            if (p.size < SIZE) return null
            val r = LeReader(p)
            return PowerInfo(
                vbusMv = r.u16(), ibusMa = r.u16(), vsysMv = r.u16(), vbatMv = r.u16(), ibatMa = r.i16(),
                input = r.u8(), chargeState = r.u8(), pdMv = r.u16(), pdMa = r.u16(), socPct = r.u8(),
                sohPct = r.u8(), remainingMah = r.u16(), fullMah = r.u16(), timeToEmptyMin = r.u16(),
                timeToFullMin = r.u16(), packTempC = r.i8(), chargerTempC = r.i8(), chargerFaults = r.u16(),
            )
        }
    }
}

/** gpr_exp_cfg_t (payload of EXPANSION 0x2B and first 8 bytes of EXP_STATUS). */
data class ExpCfg(
    val accPower: Boolean = false,
    val syncRole: Int = 0,
    val syncInFalling: Boolean = false,
    val refExternal: Boolean = false,
    val clkOut: Boolean = false,
) {
    fun encode(): ByteArray = LeWriter(SIZE)
        .u8(if (accPower) 1 else 0).u8(syncRole).u8(if (syncInFalling) 1 else 0)
        .u8(if (refExternal) 1 else 0).u8(if (clkOut) 1 else 0).zeros(3)
        .toByteArray()

    companion object {
        const val SIZE = 8

        fun decode(r: LeReader): ExpCfg {
            val c = ExpCfg(r.u8() != 0, r.u8(), r.u8() != 0, r.u8() != 0, r.u8() != 0)
            r.skip(3)
            return c
        }
    }
}

data class ExpStatus(
    val cfg: ExpCfg,
    val refHz: Long,
    val extMeasuredHz: Long,
    val syncInCount: Long,
    val syncOutCount: Long,
    val xmemJedecId: Long,
    val xmemSizeKb: Long,
) : Message {
    companion object {
        const val SIZE = 32

        fun decode(p: ByteArray): ExpStatus? {
            if (p.size < SIZE) return null
            val r = LeReader(p)
            return ExpStatus(ExpCfg.decode(r), r.u32(), r.u32(), r.u32(), r.u32(), r.u32(), r.u32())
        }
    }
}

data class Ack(val ackedType: Int, val code: Int, val ackedSeq: Int) : Message {
    val ok: Boolean get() = code == 0

    companion object {
        const val SIZE = 4

        fun decode(p: ByteArray): Ack? {
            if (p.size < SIZE) return null
            val r = LeReader(p)
            return Ack(r.u8(), r.u8(), r.u16())
        }
    }
}

data class LogText(val text: String) : Message

/** GNSS_RAW: NMEA sentences (from the ESP32) or binary TIM-TM2 records (from the STM32). */
data class GnssRaw(val bytes: ByteArray) : Message {
    /** Complete GGA sentences contained in the payload, in order. */
    fun ggaSentences(): List<String> {
        if (bytes.isEmpty() || bytes[0] != '$'.code.toByte()) return emptyList()
        return String(bytes, Charsets.US_ASCII)
            .split('\n')
            .map { it.trim() }
            .filter { it.length > 7 && it.startsWith("$") && it.substring(3, 6) == "GGA" && it.contains('*') }
    }

    override fun equals(other: Any?): Boolean = other is GnssRaw && other.bytes.contentEquals(bytes)
    override fun hashCode(): Int = bytes.contentHashCode()
}

/** gpr_nav_cfg_t for SET_NAV (0x28). */
data class NavConfig(
    val leverXMm: Int = 0,
    val leverYMm: Int = 0,
    val leverZMm: Int = 0,
    val wheelCountsPerM: Int = 0,
    val imuMount: Int = 0,
) {
    fun encode(): ByteArray = LeWriter(SIZE)
        .i16(leverXMm).i16(leverYMm).i16(leverZMm).u16(wheelCountsPerM).u8(imuMount).zeros(3)
        .toByteArray()

    companion object {
        const val SIZE = 12
    }
}

/** Payload builders for the simple commands. */
object Commands {
    const val POWER_OFF = 0
    const val POWER_RADAR_SLEEP = 1
    const val POWER_REBOOT = 2
    const val POWER_BOOTLOADER = 3
    const val POWER_SHIP_MODE = 4

    fun calibrate(kind: Int): ByteArray = byteArrayOf(kind.toByte())
    fun power(action: Int): ByteArray = byteArrayOf(action.toByte())
    fun beep(ms: Int): ByteArray = LeWriter(2).u16(ms).toByteArray()
    fun log(start: Boolean, name: String = ""): ByteArray =
        LeWriter(32).u8(if (start) 1 else 0).cString(name, 31).toByteArray()
}

object Messages {
    fun decode(frame: Frame): Message? {
        val p = frame.payload
        return when (frame.type) {
            MsgType.HELLO -> Hello.decode(p)
            MsgType.STATUS -> Status.decode(p)
            MsgType.LOG_TEXT -> LogText(String(p, Charsets.UTF_8).trimEnd(NUL, '\n', '\r'))
            MsgType.TRACE -> Trace.decode(p)
            MsgType.NAV -> Nav.decode(p, frame.seq)
            MsgType.MARK -> Mark.decode(p)
            MsgType.RFI_MAP -> RfiMap.decode(p)
            MsgType.CAL_RESULT -> CalResult.decode(p)
            MsgType.POD_INFO -> PodInfo.decode(p)
            MsgType.GNSS_RAW -> GnssRaw(p)
            MsgType.POWER_INFO -> PowerInfo.decode(p)
            MsgType.EXP_STATUS -> ExpStatus.decode(p)
            MsgType.GET_CONFIG, MsgType.SET_CONFIG -> GprConfig.decode(p)
            MsgType.ACK -> Ack.decode(p)
            else -> null
        }
    }
}

private const val NUL = '\u0000'
