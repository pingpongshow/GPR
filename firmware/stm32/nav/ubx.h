/* u-blox UBX protocol: streaming parser (NAV-PVT, TIM-TM2, ACK) and CFG-VALSET builder. */
#ifndef UBX_H
#define UBX_H

#include <stdint.h>

#define UBX_MAX_PAYLOAD 256

enum { UBX_EV_PVT = 1, UBX_EV_TM2 = 2, UBX_EV_ACK = 4, UBX_EV_NAK = 8 };

typedef struct {
    uint32_t itow_ms;
    uint16_t year;
    uint8_t month, day, hour, min, sec, valid;
    int32_t nano;
    uint8_t fix;          /* 0 none, 2 2D, 3 3D, 4 DGNSS, 5 RTK float, 6 RTK fixed */
    uint8_t num_sv;
    int32_t lat_e7, lon_e7, h_msl_mm, h_ell_mm;
    uint32_t h_acc_mm, v_acc_mm, s_acc_mms;
    int32_t vel_n_mms, vel_e_mms, vel_d_mms;
    int32_t head_mot_e5;
} ubx_pvt_t;

typedef struct {
    uint8_t ch, flags;
    uint16_t count, wn_r;
    uint32_t tow_ms_r, tow_sub_ns_r, acc_ns;
    int64_t t_gps_ns;     /* week*604800e9 + tow (rising edge) */
} ubx_tm2_t;

typedef struct {
    uint8_t state;
    uint8_t cls, id;
    uint16_t len, idx;
    uint8_t ck_a, ck_b;
    uint8_t buf[UBX_MAX_PAYLOAD];
    ubx_pvt_t pvt;
    ubx_tm2_t tm2;
    uint8_t ack_cls, ack_id;
    uint32_t errors;
} ubx_parser_t;

void ubx_init(ubx_parser_t *u);
/* Feed one byte; returns a UBX_EV_* bitmask when a message completes. */
int ubx_push(ubx_parser_t *u, uint8_t c);
/* Compute and append the checksum for a message whose 6-byte header+payload are in msg. */
void ubx_finish(uint8_t *msg, uint16_t payload_len);
/* Build CFG-VALSET (RAM + BBR layers) for one key; value size is taken from the key ID. Returns length. */
uint32_t ubx_valset_u32(uint8_t *out, uint32_t cap, uint32_t key, uint32_t value);

/* Configuration keys used by the firmware (u-blox F9 HPG interface description) */
#define UBX_CFG_UART1_BAUDRATE 0x40520001u
#define UBX_CFG_UART1OUTPROT_UBX 0x10740001u
#define UBX_CFG_UART1OUTPROT_NMEA 0x10740002u
#define UBX_CFG_UART2INPROT_RTCM3X 0x10750004u
#define UBX_CFG_MSGOUT_NAV_PVT_UART1 0x20910007u
#define UBX_CFG_MSGOUT_TIM_TM2_UART1 0x20910179u
#define UBX_CFG_RATE_MEAS 0x30210001u
#define UBX_CFG_NAVSPG_DYNMODEL 0x20110021u

#endif
