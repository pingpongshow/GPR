/*
 * gpr_protocol.h - GPR-1 wire protocol shared by the STM32 radar MCU, the ESP32-S3 gateway,
 * the mobile app and the desktop tools.  All multi-byte fields are little-endian, structs are packed.
 *
 * Framing (identical on SPI4, UART, WebSocket binary messages, BLE and the microSD log):
 *
 *   +--------+------+-------+-------+-------+----------------+--------+
 *   | 'G''P' | type | flags |  len  |  seq  | payload[len]   | crc16  |
 *   | u16    | u8   | u8    | u16   | u16   |                | u16    |
 *   +--------+------+-------+-------+-------+----------------+--------+
 *   crc16 = CRC-16/CCITT-FALSE over header+payload.
 */
#ifndef GPR_PROTOCOL_H
#define GPR_PROTOCOL_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define GPR_PROTO_VERSION 2u
#define GPR_MAGIC 0x5047u /* "GP" little-endian */
#define GPR_MAX_PAYLOAD 12288u
#define GPR_HDR_SIZE 8u
#define GPR_CRC_SIZE 2u

#if defined(__GNUC__)
#define GPR_PACKED __attribute__((packed))
#else
#define GPR_PACKED
#endif

typedef struct GPR_PACKED {
    uint16_t magic;
    uint8_t type;
    uint8_t flags;   /* GPR_FLAG_* */
    uint16_t len;    /* payload length */
    uint16_t seq;
} gpr_hdr_t;

enum gpr_flags {
    GPR_FLAG_ACK_REQ = 0x01,  /* sender wants an ACK */
    GPR_FLAG_FRAGMENT = 0x02, /* more fragments follow (BLE) */
    GPR_FLAG_FROM_APP = 0x80, /* direction marker for logs */
};

/* ------------------------------------------------------------------ message types */
enum gpr_msg {
    /* device -> app */
    GPR_MSG_HELLO = 0x01,
    GPR_MSG_STATUS = 0x02,
    GPR_MSG_LOG_TEXT = 0x03,
    GPR_MSG_TRACE = 0x10,
    GPR_MSG_NAV = 0x11,
    GPR_MSG_MARK = 0x12,
    GPR_MSG_RFI_MAP = 0x13,
    GPR_MSG_CAL_RESULT = 0x14,
    GPR_MSG_POD_INFO = 0x15,
    GPR_MSG_GNSS_RAW = 0x16,
    GPR_MSG_POWER_INFO = 0x17, /* charger / PD / fuel-gauge detail, 1 Hz */
    GPR_MSG_EXP_STATUS = 0x18, /* expansion bus, sync and reference-clock state (on change / request) */
    /* app -> device */
    GPR_CMD_SET_CONFIG = 0x20,
    GPR_CMD_START = 0x21,
    GPR_CMD_STOP = 0x22,
    GPR_CMD_CALIBRATE = 0x23,
    GPR_CMD_RTCM = 0x24,       /* RTCM3 bytes for the ZED-F9P (ESP32 forwards directly to UART2) */
    GPR_CMD_POWER = 0x25,
    GPR_CMD_LOG = 0x26,
    GPR_CMD_POD_WRITE = 0x27,
    GPR_CMD_SET_NAV = 0x28,    /* lever arm, mounting, wheel calibration */
    GPR_CMD_GET_CONFIG = 0x29,
    GPR_CMD_BEEP = 0x2A,
    GPR_CMD_EXPANSION = 0x2B,  /* gpr_exp_cfg_t: accessory power, sync role, reference clock, CLK_OUT */
    /* both */
    GPR_MSG_ACK = 0x30,
    GPR_MSG_PING = 0x31,
    /* STM32 <-> ESP32 internal */
    GPR_INT_ESP_STATUS = 0x40, /* ESP -> STM: link state, connected clients, rssi */
    GPR_INT_NOP = 0x4F,        /* filler on SPI */
};

/* ------------------------------------------------------------------ HELLO */
typedef struct GPR_PACKED {
    uint8_t proto_version;
    uint8_t board_rev;         /* 'A' */
    uint16_t fw_stm32;         /* major<<8 | minor */
    uint16_t fw_esp32;
    uint32_t serial;           /* STM32 UID hash */
    uint32_t capabilities;     /* GPR_CAP_* */
    char name[16];
} gpr_hello_t;

enum gpr_caps {
    GPR_CAP_RTK = 1u << 0,
    GPR_CAP_IMU = 1u << 1,
    GPR_CAP_WHEEL = 1u << 2,
    GPR_CAP_SD = 1u << 3,
    GPR_CAP_DUAL_TX = 1u << 4,
    GPR_CAP_DUAL_RX = 1u << 5,
    GPR_CAP_LOOPBACK = 1u << 6,
    GPR_CAP_EXPANSION = 1u << 7,   /* array / cart connector with sync in/out and PPS out */
    GPR_CAP_EXT_REF = 1u << 8,     /* external 10/25 MHz reference in + reference out */
    GPR_CAP_XMEM = 1u << 9,        /* memory add-on detected on the OCTOSPI header */
    GPR_CAP_FUEL_GAUGE = 1u << 10, /* BQ34Z100 state of charge / health */
    GPR_CAP_USB_PD = 1u << 11,     /* USB-C PD sink (up to 20 V) + DC input */
};

/* ------------------------------------------------------------------ STATUS (2 Hz) */
typedef struct GPR_PACKED {
    uint32_t uptime_ms;
    uint16_t vbat_mv;
    int16_t ibat_ma;           /* + charging */
    uint8_t soc_pct;
    uint8_t charge_state;      /* 0 none, 1 pre, 2 fast, 3 taper, 4 done, 5 fault */
    int8_t temp_board_c;
    uint8_t radar_state;       /* gpr_radar_state */
    uint8_t deadman;           /* 1 = SCAN held */
    uint8_t gnss_fix;          /* 0 none, 2 2D, 3 3D, 4 DGNSS, 5 RTK float, 6 RTK fixed */
    uint8_t gnss_sats;
    uint8_t pod_present;
    uint16_t errors;           /* GPR_ERR_* bitmap */
    uint16_t trace_rate_x10;   /* traces/s * 10 */
    uint32_t traces_total;
    uint32_t sd_free_mb;
} gpr_status_t;

enum gpr_radar_state { GPR_RS_IDLE = 0, GPR_RS_ARMED, GPR_RS_SCANNING, GPR_RS_CAL, GPR_RS_RFI, GPR_RS_FAULT };
enum gpr_errors {
    GPR_ERR_PLLT_UNLOCK = 1u << 0,
    GPR_ERR_PLLL_UNLOCK = 1u << 1,
    GPR_ERR_ADC_OVR = 1u << 2,
    GPR_ERR_CLIP = 1u << 3,
    GPR_ERR_SD = 1u << 4,
    GPR_ERR_GNSS = 1u << 5,
    GPR_ERR_IMU = 1u << 6,
    GPR_ERR_BATT_LOW = 1u << 7,
    GPR_ERR_LIFTOFF = 1u << 8,
    GPR_ERR_REGULATORY = 1u << 9,
    GPR_ERR_LINK = 1u << 10,
    GPR_ERR_CHARGER = 1u << 11,
    GPR_ERR_REFCLK = 1u << 12,     /* external reference lost (CSS) -> running on the onboard XO */
};

/* ------------------------------------------------------------------ CONFIG */
enum gpr_trigger { GPR_TRIG_TIME = 0, GPR_TRIG_WHEEL = 1, GPR_TRIG_MANUAL = 2, GPR_TRIG_SYNC_IN = 3 };
enum gpr_out_fmt {
    GPR_FMT_SPECTRUM_CI16 = 0, /* calibrated complex spectrum, int16 I/Q pairs, per step */
    GPR_FMT_TIME_I16 = 1,      /* windowed IFFT time trace, int16 real */
    GPR_FMT_SPECTRUM_CF32 = 2, /* complex float32 (engineering) */
};
enum gpr_region { GPR_REGION_FCC = 0, GPR_REGION_ETSI = 1, GPR_REGION_LAB = 2 };
enum gpr_chan {                /* bitmask of Tx/Rx combinations interleaved sweep-by-sweep */
    GPR_CH_TA_RA = 1u << 0,
    GPR_CH_TA_RB = 1u << 1,
    GPR_CH_TB_RA = 1u << 2,
    GPR_CH_TB_RB = 1u << 3,
    GPR_CH_LOOPBACK = 1u << 4,
};

typedef struct GPR_PACKED {
    uint32_t f_start_khz;      /* on the 200 kHz grid */
    uint32_t f_stop_khz;
    uint16_t n_steps;          /* 16..1024 */
    uint16_t dwell_samples;    /* ADC samples per step at 2 MS/s: 32..1024 */
    uint16_t settle_us;        /* PLL settle before sampling */
    int8_t tx_power_dbm;       /* requested conducted power, clipped by regulatory policy */
    uint8_t rx_att_halfdb;     /* 0..63 (0.5 dB), 0xFF = auto */
    uint8_t channels;          /* gpr_chan mask */
    uint8_t stacks;            /* coherent averages 1..64 */
    uint8_t trigger;           /* gpr_trigger */
    uint8_t out_fmt;           /* gpr_out_fmt */
    uint16_t trace_spacing_mm; /* wheel trigger distance */
    uint16_t trace_period_ms;  /* time trigger period (0 = as fast as possible) */
    uint8_t region;            /* gpr_region */
    uint8_t window;            /* 0 rect, 1 hann, 2 blackman-harris, 3 kaiser6 */
    uint16_t time_samples;     /* IFFT length for GPR_FMT_TIME_I16 (power of 2) */
    uint8_t rfi_avoid;         /* 1 = skip bins flagged by listen-before-talk */
    uint8_t liftoff_mute;      /* 1 = mute TX on lift-off */
    uint8_t log_sd;            /* 1 = record raw frames to microSD */
    uint8_t reserved;
} gpr_config_t;

/* ------------------------------------------------------------------ TRACE */
typedef struct GPR_PACKED {
    uint32_t trace_idx;
    int64_t t_gnss_ns;         /* GNSS time of the sweep start (TIM-TM2 aligned), 0 if unknown */
    uint32_t t_local_us;       /* MCU time of sweep start */
    int32_t wheel_counts;
    uint8_t channel;           /* one gpr_chan bit */
    uint8_t out_fmt;
    uint16_t n;                /* number of bins / samples */
    uint32_t f_start_khz;
    uint32_t f_step_khz;
    float scale;               /* multiply int16 by scale to get linear units (ratio or V) */
    uint16_t flags;            /* GPR_TF_* */
    uint8_t tx_att_halfdb;
    uint8_t rx_att_halfdb;
    uint16_t nav_seq;          /* seq of the NAV sample closest in time */
    uint16_t reserved;
    /* followed by payload: n x (int16 I, int16 Q) | n x int16 | n x (float I, float Q) */
} gpr_trace_hdr_t;

enum gpr_trace_flags {
    GPR_TF_CLIPPED = 1u << 0,
    GPR_TF_LIFTOFF = 1u << 1,
    GPR_TF_RFI_SKIPPED = 1u << 2,  /* some bins interpolated */
    GPR_TF_PLL_UNLOCK = 1u << 3,
    GPR_TF_CALIBRATED = 1u << 4,
    GPR_TF_MARK = 1u << 5,
};

/* ------------------------------------------------------------------ NAV (fused, 20 Hz) */
typedef struct GPR_PACKED {
    int64_t t_gnss_ns;
    int32_t lat_e7;            /* degrees * 1e7 of the radar footprint (lever-arm corrected) */
    int32_t lon_e7;
    int32_t h_msl_mm;
    uint16_t h_acc_mm;
    uint16_t v_acc_mm;
    int16_t roll_cdeg;
    int16_t pitch_cdeg;
    uint16_t heading_cdeg;
    int16_t speed_mms;
    int32_t along_track_mm;    /* distance along the survey line */
    uint8_t fix;               /* as status.gnss_fix */
    uint8_t source;            /* bit0 GNSS, bit1 IMU, bit2 wheel, bit3 visual (app) */
    uint16_t reserved;
} gpr_nav_t;

typedef struct GPR_PACKED {
    uint32_t trace_idx;
    int64_t t_gnss_ns;
    uint8_t kind;              /* 0 button, 1 app, 2 auto-detect */
    uint8_t reserved[3];
} gpr_mark_t;

/* ------------------------------------------------------------------ calibration / pod */
enum gpr_cal_kind { GPR_CAL_LOOPBACK = 0, GPR_CAL_AIR = 1, GPR_CAL_PLATE = 2, GPR_CAL_RFI = 3, GPR_CAL_RX_AUTO = 4 };

typedef struct GPR_PACKED {
    uint8_t kind;
    uint8_t result;            /* 0 ok */
    uint16_t n;
    float time_zero_ns;
    float direct_wave_dbfs;
    uint8_t rx_att_halfdb;
    uint8_t reserved[3];
} gpr_cal_result_t;

typedef struct GPR_PACKED {
    uint8_t eui48[6];
    uint16_t model;
    uint32_t f_min_khz;
    uint32_t f_max_khz;
    int16_t phase_center_mm;
    uint16_t separation_mm;    /* Tx-Rx feed spacing */
    int16_t time_zero_ps;
    uint8_t pol_a;             /* 0 = along track, 1 = cross track */
    uint8_t pol_b;
    char name[16];
} gpr_pod_info_t;

typedef struct GPR_PACKED {
    uint8_t action;            /* 0 off, 1 sleep radar, 2 reboot, 3 reboot to STM32 bootloader,
                                  4 ship mode (charger BATFET off; wake by power button or charger plug-in) */
} gpr_power_cmd_t;

/* ------------------------------------------------------------------ POWER_INFO (1 Hz) */
typedef struct GPR_PACKED {
    uint16_t vbus_mv;          /* charger input after the input selector */
    uint16_t ibus_ma;
    uint16_t vsys_mv;
    uint16_t vbat_mv;          /* charger ADC */
    int16_t ibat_ma;           /* + charging, - discharging */
    uint8_t input;             /* 0 none, 1 USB-C, 2 DC jack */
    uint8_t charge_state;      /* as status.charge_state */
    uint16_t pd_mv;            /* negotiated USB PD contract (0 = none / Type-C current only) */
    uint16_t pd_ma;
    uint8_t soc_pct;           /* fuel gauge (0xFF = gauge absent) */
    uint8_t soh_pct;
    uint16_t remaining_mah;
    uint16_t full_mah;
    uint16_t time_to_empty_min;/* 0xFFFF = not discharging */
    uint16_t time_to_full_min; /* 0xFFFF = not charging */
    int8_t pack_temp_c;
    int8_t charger_temp_c;
    uint16_t charger_faults;   /* REG20 << 8 | REG21 */
    uint16_t reserved;
} gpr_power_info_t;

/* ------------------------------------------------------------------ EXPANSION / SYNC / REFERENCE CLOCK */
enum gpr_sync_role { GPR_SYNC_OFF = 0, GPR_SYNC_MASTER = 1, GPR_SYNC_FOLLOWER = 2 };
enum gpr_ref_sel { GPR_REF_INTERNAL = 0, GPR_REF_EXTERNAL = 1 };

typedef struct GPR_PACKED {
    uint8_t acc_power;         /* 1 = VSYS_EXP (1 A) + +3V3_EXP on */
    uint8_t sync_role;         /* gpr_sync_role: master emits SYNC_OUT at every sweep start; follower sweeps
                                  on SYNC_IN (use trigger GPR_TRIG_SYNC_IN) */
    uint8_t sync_in_falling;   /* 1 = SYNC_IN active on the falling edge */
    uint8_t ref_sel;           /* gpr_ref_sel: external = measure CLK_IN (10 or 25 MHz) and switch */
    uint8_t clk_out;           /* 1 = drive the reference on CLK_OUT (daisy-chain units) */
    uint8_t reserved[3];
} gpr_exp_cfg_t;

typedef struct GPR_PACKED {
    gpr_exp_cfg_t cfg;         /* effective configuration */
    uint32_t ref_hz;           /* reference in use */
    uint32_t ext_measured_hz;  /* last CLK_IN measurement (0 = no signal) */
    uint32_t sync_in_count;
    uint32_t sync_out_count;
    uint32_t xmem_jedec_id;    /* memory add-on ID (0 = none) */
    uint32_t xmem_size_kb;
} gpr_exp_status_t;

typedef struct GPR_PACKED {
    uint8_t start;             /* 1 start, 0 stop */
    char name[31];             /* optional file name, empty = auto (RTC date/time) */
} gpr_log_cmd_t;

typedef struct GPR_PACKED {
    int16_t lever_x_mm;        /* GNSS antenna phase centre relative to radar footprint, body frame */
    int16_t lever_y_mm;
    int16_t lever_z_mm;
    uint16_t wheel_counts_per_m;
    uint8_t imu_mount;         /* rotation code */
    uint8_t reserved[3];
} gpr_nav_cfg_t;

typedef struct GPR_PACKED {
    uint8_t acked_type;
    uint8_t code;              /* 0 ok, 1 bad crc, 2 bad param, 3 busy, 4 refused (regulatory) */
    uint16_t acked_seq;
} gpr_ack_t;

/* ------------------------------------------------------------------ helpers (header-only) */
static inline uint16_t gpr_crc16(const uint8_t *d, uint32_t n, uint16_t crc)
{
    for (uint32_t i = 0; i < n; i++) {
        crc ^= (uint16_t)d[i] << 8;
        for (int b = 0; b < 8; b++)
            crc = (crc & 0x8000u) ? (uint16_t)((crc << 1) ^ 0x1021u) : (uint16_t)(crc << 1);
    }
    return crc;
}

/* Encode a frame into out (capacity cap). Returns total length or 0 on overflow. */
static inline uint32_t gpr_frame_encode(uint8_t *out, uint32_t cap, uint8_t type, uint8_t flags, uint16_t seq,
                                        const void *payload, uint16_t len)
{
    uint32_t total = GPR_HDR_SIZE + (uint32_t)len + GPR_CRC_SIZE;
    if (total > cap || len > GPR_MAX_PAYLOAD)
        return 0;
    gpr_hdr_t h = {GPR_MAGIC, type, flags, len, seq};
    const uint8_t *hp = (const uint8_t *)&h;
    for (uint32_t i = 0; i < GPR_HDR_SIZE; i++)
        out[i] = hp[i];
    const uint8_t *pp = (const uint8_t *)payload;
    for (uint32_t i = 0; i < len; i++)
        out[GPR_HDR_SIZE + i] = pp[i];
    uint16_t crc = gpr_crc16(out, GPR_HDR_SIZE + len, 0xFFFFu);
    out[GPR_HDR_SIZE + len] = (uint8_t)(crc & 0xFF);
    out[GPR_HDR_SIZE + len + 1] = (uint8_t)(crc >> 8);
    return total;
}

/* Streaming decoder (byte at a time) for UART/BLE/SD streams. */
typedef struct {
    uint8_t buf[GPR_HDR_SIZE + GPR_MAX_PAYLOAD + GPR_CRC_SIZE];
    uint32_t n;
    uint32_t need;
    uint32_t crc_errors;
} gpr_decoder_t;

static inline void gpr_decoder_init(gpr_decoder_t *d)
{
    d->n = 0;
    d->need = GPR_HDR_SIZE;
    d->crc_errors = 0;
}

/* Feed one byte. Returns 1 when a full valid frame is in d->buf (header at d->buf). */
static inline int gpr_decoder_push(gpr_decoder_t *d, uint8_t c)
{
    if (d->n == 0 && c != (GPR_MAGIC & 0xFF))
        return 0;
    if (d->n == 1 && c != (GPR_MAGIC >> 8)) {
        d->n = (c == (GPR_MAGIC & 0xFF)) ? 1 : 0;
        return 0;
    }
    d->buf[d->n++] = c;
    if (d->n == GPR_HDR_SIZE) {
        uint16_t len = (uint16_t)(d->buf[4] | (d->buf[5] << 8));
        if (len > GPR_MAX_PAYLOAD) {
            d->n = 0;
            return 0;
        }
        d->need = GPR_HDR_SIZE + len + GPR_CRC_SIZE;
    }
    if (d->n >= GPR_HDR_SIZE && d->n == d->need) {
        uint32_t len = d->need - GPR_CRC_SIZE;
        uint16_t crc = gpr_crc16(d->buf, len, 0xFFFFu);
        uint16_t got = (uint16_t)(d->buf[len] | (d->buf[len + 1] << 8));
        d->n = 0;
        d->need = GPR_HDR_SIZE;
        if (crc == got)
            return 1;
        d->crc_errors++;
    }
    return 0;
}

#ifdef __cplusplus
}
#endif
#endif /* GPR_PROTOCOL_H */
