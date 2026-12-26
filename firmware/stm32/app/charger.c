#include "charger.h"

#include "board.h"

#define BQ_ADDR 0x6Bu

/* register offsets (SLUSDG1C Table 9-12) */
#define REG_VSYSMIN 0x00
#define REG_VREG 0x01           /* 16-bit, 10 mV/LSB */
#define REG_ICHG 0x03           /* 16-bit, 10 mA/LSB */
#define REG_IINDPM 0x06         /* 16-bit, 10 mA/LSB */
#define REG_CTRL0 0x0F          /* EN_CHG bit5, EN_HIZ bit2 */
#define REG_CTRL1 0x10          /* WATCHDOG[2:0] */
#define REG_CTRL2 0x11          /* SDRV_CTRL[2:1], SDRV_DLY bit0 */
#define REG_CTRL5 0x14          /* EN_IBAT bit5 */
#define REG_STAT0 0x1B          /* AC2_PRESENT bit2, AC1_PRESENT bit1, VBUS_PRESENT bit0 */
#define REG_STAT1 0x1C          /* CHG_STAT[7:5] */
#define REG_FAULT0 0x20
#define REG_FAULT1 0x21
#define REG_ADC_CTRL 0x2E       /* ADC_EN bit7, ADC_RATE bit6, ADC_SAMPLE[5:4] */
#define REG_IBUS_ADC 0x31       /* 16-bit ADC results, 1 mV / 1 mA per LSB, TDIE 0.5 C */
#define REG_IBAT_ADC 0x33
#define REG_VBUS_ADC 0x35
#define REG_VBAT_ADC 0x3B
#define REG_VSYS_ADC 0x3D
#define REG_TDIE_ADC 0x41

static bool s_ok;
static uint32_t s_last;
static uint16_t s_usb_limit = 500;   /* USB default until the PD / Type-C contract is read */
static uint16_t s_applied;
static struct {
    uint16_t vbus, ibus, vsys, vbat;
    int16_t ibat;
    uint8_t stat0, stat1, f0, f1, state;
    int8_t tdie;
} s;

static bool rd(uint8_t reg, uint8_t *b, uint16_t n)
{
    return HAL_I2C_Mem_Read(&h_i2c_sys, BQ_ADDR << 1, reg, 1, b, n, 5) == HAL_OK;
}

static bool wr(uint8_t reg, uint8_t v)
{
    return HAL_I2C_Mem_Write(&h_i2c_sys, BQ_ADDR << 1, reg, 1, &v, 1, 5) == HAL_OK;
}

static bool wr16(uint8_t reg, uint16_t v)
{
    uint8_t b[2] = {(uint8_t)(v >> 8), (uint8_t)v};
    return HAL_I2C_Mem_Write(&h_i2c_sys, BQ_ADDR << 1, reg, 1, b, 2, 5) == HAL_OK;
}

static bool rd16(uint8_t reg, uint16_t *v)
{
    uint8_t b[2];
    if (!rd(reg, b, 2))
        return false;
    *v = (uint16_t)(b[0] << 8 | b[1]);
    return true;
}

static bool modify(uint8_t reg, uint8_t clear, uint8_t set)
{
    uint8_t v;
    return rd(reg, &v, 1) && wr(reg, (uint8_t)((v & ~clear) | set));
}

bool charger_init(void)
{
    s_ok = HAL_I2C_IsDeviceReady(&h_i2c_sys, BQ_ADDR << 1, 2, 5) == HAL_OK;
    if (!s_ok)
        return false;
    modify(REG_CTRL1, 0x07, 0x00);             /* I2C watchdog off: host settings persist */
    wr16(REG_VREG, CHG_VREG_MV / 10);           /* 8.40 V (PROG default, re-asserted) */
    wr16(REG_ICHG, CHG_ICHG_MAX_MA / 10);
    wr16(REG_IINDPM, s_usb_limit / 10);         /* conservative until the input and contract are known */
    s_applied = s_usb_limit;
    modify(REG_CTRL5, 0x00, 0x20);              /* EN_IBAT: discharge current visible in the ADC */
    wr(REG_ADC_CTRL, 0x80);                     /* ADC on, continuous, 15-bit */
    return true;
}

bool charger_present(void)
{
    return s_ok;
}

void charger_set_usb_limit_ma(uint16_t ma)
{
    s_usb_limit = ma < 100 ? 100 : ma;
}

static void apply_input_limit(void)
{
    uint8_t input = (s.stat0 & 0x02) ? 1 : (s.stat0 & 0x04) ? 2 : 0;
    uint16_t want = input == 2 ? CHG_IINDPM_MAX_MA : s_usb_limit;
    if (want > CHG_IINDPM_MAX_MA)
        want = CHG_IINDPM_MAX_MA;
    if (input && want != s_applied && wr16(REG_IINDPM, want / 10))
        s_applied = want;
}

void charger_set_charge_current_ma(uint16_t ma)
{
    if (ma > CHG_ICHG_MAX_MA)
        ma = CHG_ICHG_MAX_MA;
    if (ma < 50)
        ma = 50;
    if (s_ok)
        wr16(REG_ICHG, ma / 10);
}

void charger_ship_mode(void)
{
    if (s_ok)
        modify(REG_CTRL2, 0x07, (2u << 1) | 1u); /* SDRV_CTRL = ship mode, with the 10 s SDRV_DLY */
}

void charger_poll(void)
{
    if (!s_ok || HAL_GetTick() - s_last < 500)
        return;
    s_last = HAL_GetTick();
    uint16_t v;
    if (rd16(REG_VBUS_ADC, &v)) s.vbus = v;
    if (rd16(REG_IBUS_ADC, &v)) s.ibus = v;
    if (rd16(REG_VSYS_ADC, &v)) s.vsys = v;
    if (rd16(REG_VBAT_ADC, &v)) s.vbat = v;
    if (rd16(REG_IBAT_ADC, &v)) s.ibat = (int16_t)v;           /* two's complement, + = charging */
    if (rd16(REG_TDIE_ADC, &v)) s.tdie = (int8_t)((int16_t)v / 2);
    rd(REG_STAT0, &s.stat0, 1);
    rd(REG_FAULT0, &s.f0, 1);
    rd(REG_FAULT1, &s.f1, 1);
    if (rd(REG_STAT1, &s.stat1, 1)) {
        /* CHG_STAT: 0 idle, 1 trickle, 2 pre, 3 fast CC, 4 taper CV, 6 top-off, 7 done -> gpr charge_state */
        static const uint8_t map[8] = {0, 1, 1, 2, 3, 0, 3, 4};
        s.state = (s.f0 | s.f1) ? 5 : map[s.stat1 >> 5];
    }
    apply_input_limit();
}

uint16_t charger_vbat_mv(void) { return s.vbat; }
int16_t charger_ibat_ma(void) { return s.ibat; }
uint8_t charger_state(void) { return s.state; }

void charger_fill_power_info(gpr_power_info_t *p)
{
    p->vbus_mv = s.vbus;
    p->ibus_ma = s.ibus;
    p->vsys_mv = s.vsys;
    p->vbat_mv = s.vbat;
    p->ibat_ma = s.ibat;
    p->input = (s.stat0 & 0x02) ? 1 : (s.stat0 & 0x04) ? 2 : 0;  /* AC1 = USB-C, AC2 = DC jack */
    p->charge_state = s.state;
    p->charger_temp_c = s.tdie;
    p->charger_faults = (uint16_t)(s.f0 << 8 | s.f1);
}
