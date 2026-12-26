#include "gauge.h"

#include "board.h"

#define GG_ADDR 0x55u

/* standard commands (little-endian 16-bit, SOC / SOH are 8-bit) */
#define CMD_SOC 0x02              /* StateOfCharge, % */
#define CMD_RM 0x04               /* RemainingCapacity, mAh */
#define CMD_FCC 0x06              /* FullChargeCapacity, mAh */
#define CMD_TEMP 0x0C             /* Temperature, 0.1 K */
#define CMD_ATTE 0x18             /* AverageTimeToEmpty, min (65535 = not discharging) */
#define CMD_ATTF 0x1A             /* AverageTimeToFull, min */
#define CMD_SOH 0x2E              /* StateOfHealth, % */

static bool s_ok;
static uint32_t s_last;
static struct {
    uint8_t soc, soh;
    uint16_t rm, fcc, tte, ttf;
    int8_t temp;
} s = {0xFF, 0xFF, 0, 0, 0xFFFF, 0xFFFF, 0};

static bool rd16(uint8_t cmd, uint16_t *v)
{
    uint8_t b[2];
    if (HAL_I2C_Mem_Read(&h_i2c_sys, GG_ADDR << 1, cmd, 1, b, 2, 5) != HAL_OK)
        return false;
    *v = (uint16_t)(b[0] | b[1] << 8);
    return true;
}

bool gauge_init(void)
{
    s_ok = HAL_I2C_IsDeviceReady(&h_i2c_sys, GG_ADDR << 1, 2, 5) == HAL_OK;
    return s_ok;
}

bool gauge_present(void) { return s_ok; }
uint8_t gauge_soc(void) { return s_ok ? s.soc : 0xFF; }

void gauge_poll(void)
{
    /* the gauge updates once per second; it clock-stretches while busy, so keep the rate low */
    if (!s_ok || HAL_GetTick() - s_last < 1000)
        return;
    s_last = HAL_GetTick();
    uint16_t v;
    if (rd16(CMD_SOC, &v)) s.soc = (uint8_t)(v > 100 ? 100 : v);
    if (rd16(CMD_SOH, &v)) s.soh = (uint8_t)(v & 0xFF);
    if (rd16(CMD_RM, &v)) s.rm = v;
    if (rd16(CMD_FCC, &v)) s.fcc = v;
    if (rd16(CMD_ATTE, &v)) s.tte = v;
    if (rd16(CMD_ATTF, &v)) s.ttf = v;
    if (rd16(CMD_TEMP, &v)) s.temp = (int8_t)(((int32_t)v - 2732) / 10);
}

void gauge_fill_power_info(gpr_power_info_t *p)
{
    p->soc_pct = gauge_soc();
    p->soh_pct = s_ok ? s.soh : 0xFF;
    p->remaining_mah = s.rm;
    p->full_mah = s.fcc;
    p->time_to_empty_min = s.tte;
    p->time_to_full_min = s.ttf;
    p->pack_temp_c = s.temp;
}
