#include "pdsink.h"

#include "board.h"
#include "charger.h"

#define PD_ADDR 0x28u

/* STUSB4500 registers (UM2650) */
#define REG_PORT_STATUS_1 0x0E    /* bit0 ATTACH */
#define REG_TYPEC_STATUS 0x11     /* Type-C current advertised by the source when no PD contract */
#define REG_DPM_SNK_PDO1 0x85     /* 3 x 32-bit sink PDOs, little-endian */
#define REG_RDO_STATUS 0x91       /* 32-bit request data object of the active contract, little-endian */

static bool s_ok;
static volatile bool s_alert;
static uint32_t s_last;
static uint16_t s_mv, s_ma;

static bool rd(uint8_t reg, uint8_t *b, uint16_t n)
{
    return HAL_I2C_Mem_Read(&h_i2c_sys, PD_ADDR << 1, reg, 1, b, n, 5) == HAL_OK;
}

static uint32_t le32(const uint8_t *b)
{
    return (uint32_t)b[0] | (uint32_t)b[1] << 8 | (uint32_t)b[2] << 16 | (uint32_t)b[3] << 24;
}

bool pdsink_init(void)
{
    /* STUSB4500 is powered from VBUS (dead battery) or +3V3 (VSYS pin) - always reachable when the MCU runs */
    s_ok = HAL_I2C_IsDeviceReady(&h_i2c_sys, PD_ADDR << 1, 2, 5) == HAL_OK;
    s_alert = true;
    return s_ok;
}

bool pdsink_present(void) { return s_ok; }
uint16_t pdsink_contract_mv(void) { return s_mv; }
uint16_t pdsink_contract_ma(void) { return s_ma; }

void pdsink_on_alert(void)
{
    s_alert = true;
}

static void read_contract(void)
{
    uint8_t b[4], st;
    s_mv = s_ma = 0;
    if (!rd(REG_PORT_STATUS_1, &st, 1) || !(st & 0x01))
        return;                                    /* nothing attached */
    if (!rd(REG_RDO_STATUS, b, 4))
        return;
    uint32_t rdo = le32(b);
    uint8_t pos = (uint8_t)((rdo >> 28) & 0x7);  /* object position 1..3, 0 = no explicit contract */
    if (pos >= 1 && pos <= 3 && rd((uint8_t)(REG_DPM_SNK_PDO1 + 4 * (pos - 1)), b, 4)) {
        uint32_t pdo = le32(b);
        s_mv = (uint16_t)(((pdo >> 10) & 0x3FF) * 50);   /* fixed PDO voltage, 50 mV units */
        s_ma = (uint16_t)(((rdo >> 10) & 0x3FF) * 10);   /* operating current, 10 mA units */
    } else if (rd(REG_TYPEC_STATUS, &st, 1)) {
        /* no explicit contract: Type-C current advertisement, 0 default USB, 1 1.5 A, 2 3.0 A */
        static const uint16_t cur[4] = {500, 1500, 3000, 500};
        s_mv = 5000;
        s_ma = cur[st & 0x3];
    }
}

void pdsink_poll(void)
{
    if (!s_ok)
        return;
    if (!s_alert && HAL_GetTick() - s_last < 2000)
        return;
    s_alert = false;
    s_last = HAL_GetTick();
    read_contract();
    /* USB input limit follows the contract with a 5 % margin (the charger applies it while USB is the input) */
    charger_set_usb_limit_ma(s_ma ? (uint16_t)(s_ma * 95u / 100u) : 500);
}
