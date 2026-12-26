#include "ubx.h"

#include <string.h>

static int32_t rd_i32(const uint8_t *p) { return (int32_t)((uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24); }
static uint32_t rd_u32(const uint8_t *p) { return (uint32_t)rd_i32(p); }
static uint16_t rd_u16(const uint8_t *p) { return (uint16_t)(p[0] | p[1] << 8); }

void ubx_init(ubx_parser_t *u)
{
    memset(u, 0, sizeof(*u));
}

static int decode(ubx_parser_t *u)
{
    const uint8_t *p = u->buf;
    if (u->cls == 0x01 && u->id == 0x07 && u->len >= 92) { /* NAV-PVT */
        ubx_pvt_t *v = &u->pvt;
        v->itow_ms = rd_u32(p);
        v->year = rd_u16(p + 4);
        v->month = p[6];
        v->day = p[7];
        v->hour = p[8];
        v->min = p[9];
        v->sec = p[10];
        v->valid = p[11];
        v->nano = rd_i32(p + 16);
        uint8_t fix_type = p[20], flags = p[21];
        uint8_t carr = (flags >> 6) & 3;
        if (!(flags & 1))
            v->fix = 0;
        else if (carr == 2)
            v->fix = 6;
        else if (carr == 1)
            v->fix = 5;
        else if (flags & 2)
            v->fix = 4;
        else
            v->fix = fix_type >= 3 ? 3 : fix_type;
        v->num_sv = p[23];
        v->lon_e7 = rd_i32(p + 24);
        v->lat_e7 = rd_i32(p + 28);
        v->h_ell_mm = rd_i32(p + 32);
        v->h_msl_mm = rd_i32(p + 36);
        v->h_acc_mm = rd_u32(p + 40);
        v->v_acc_mm = rd_u32(p + 44);
        v->vel_n_mms = rd_i32(p + 48);
        v->vel_e_mms = rd_i32(p + 52);
        v->vel_d_mms = rd_i32(p + 56);
        v->head_mot_e5 = rd_i32(p + 64);
        v->s_acc_mms = rd_u32(p + 68);
        return UBX_EV_PVT;
    }
    if (u->cls == 0x0D && u->id == 0x03 && u->len >= 28) { /* TIM-TM2 */
        ubx_tm2_t *t = &u->tm2;
        t->ch = p[0];
        t->flags = p[1];
        t->count = rd_u16(p + 2);
        t->wn_r = rd_u16(p + 4);
        t->tow_ms_r = rd_u32(p + 8);
        t->tow_sub_ns_r = rd_u32(p + 12);
        t->acc_ns = rd_u32(p + 24);
        t->t_gps_ns = (int64_t)t->wn_r * 604800LL * 1000000000LL + (int64_t)t->tow_ms_r * 1000000LL +
                      (int64_t)t->tow_sub_ns_r;
        return UBX_EV_TM2;
    }
    if (u->cls == 0x05 && u->len >= 2) { /* ACK-ACK / ACK-NAK */
        u->ack_cls = p[0];
        u->ack_id = p[1];
        return u->id == 0x01 ? UBX_EV_ACK : UBX_EV_NAK;
    }
    return 0;
}

int ubx_push(ubx_parser_t *u, uint8_t c)
{
    switch (u->state) {
    case 0:
        if (c == 0xB5)
            u->state = 1;
        return 0;
    case 1:
        u->state = (c == 0x62) ? 2 : (c == 0xB5 ? 1 : 0);
        return 0;
    case 2:
        u->cls = c;
        u->ck_a = c;
        u->ck_b = c;
        u->state = 3;
        return 0;
    case 3:
        u->id = c;
        u->ck_a += c;
        u->ck_b += u->ck_a;
        u->state = 4;
        return 0;
    case 4:
        u->len = c;
        u->ck_a += c;
        u->ck_b += u->ck_a;
        u->state = 5;
        return 0;
    case 5:
        u->len |= (uint16_t)c << 8;
        u->ck_a += c;
        u->ck_b += u->ck_a;
        u->idx = 0;
        u->state = u->len ? 6 : 7;
        return 0;
    case 6:
        if (u->idx < UBX_MAX_PAYLOAD)
            u->buf[u->idx] = c;
        u->idx++;
        u->ck_a += c;
        u->ck_b += u->ck_a;
        if (u->idx >= u->len)
            u->state = 7;
        return 0;
    case 7:
        u->state = (c == u->ck_a) ? 8 : 0;
        if (c != u->ck_a)
            u->errors++;
        return 0;
    case 8:
        u->state = 0;
        if (c != u->ck_b) {
            u->errors++;
            return 0;
        }
        if (u->len > UBX_MAX_PAYLOAD)
            return 0;
        return decode(u);
    }
    u->state = 0;
    return 0;
}

void ubx_finish(uint8_t *msg, uint16_t n)
{
    uint8_t a = 0, b = 0;
    for (uint16_t i = 2; i < 6 + n; i++) {
        a += msg[i];
        b += a;
    }
    msg[6 + n] = a;
    msg[7 + n] = b;
}

uint32_t ubx_valset_u32(uint8_t *out, uint32_t cap, uint32_t key, uint32_t value)
{
    static const uint8_t size_of_code[8] = {0, 1, 1, 2, 4, 8, 0, 0};
    uint8_t vs = size_of_code[(key >> 28) & 7];
    if (vs == 0 || vs > 4)
        return 0;
    uint16_t pl = (uint16_t)(4 + 4 + vs);
    if (cap < 8u + pl)
        return 0;
    out[0] = 0xB5;
    out[1] = 0x62;
    out[2] = 0x06;
    out[3] = 0x8A;
    out[4] = (uint8_t)pl;
    out[5] = 0;
    uint8_t *p = out + 6;
    p[0] = 0;    /* version */
    p[1] = 0x03; /* layers: RAM + BBR */
    p[2] = p[3] = 0;
    for (int i = 0; i < 4; i++)
        p[4 + i] = (uint8_t)(key >> (8 * i));
    for (int i = 0; i < vs; i++)
        p[8 + i] = (uint8_t)(value >> (8 * i));
    ubx_finish(out, pl);
    return 8u + pl;
}
