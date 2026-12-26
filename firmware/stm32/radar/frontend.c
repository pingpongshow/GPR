#include "frontend.h"

#include "board.h"
#include "gpr_protocol.h"

fe_state_t g_fe;

static void delay_us(uint32_t us)
{
    uint32_t t0 = TIM2->CNT, n = us * (TIMCLK_HZ / 1000000u);
    while ((uint32_t)(TIM2->CNT - t0) < n) {
    }
}

/* ---------------------------------------------------------------- RF SPI bus (SPI1 TX-only + LE lines) */
/* SPI1 is shared between the sweep ISR (DMA2_Stream0 and TIM7, preempt priority 2) and the main
 * loop (refclk CSS recovery, ui_power_action, sweep_arm). HAL_SPI_Transmit returns HAL_BUSY
 * *without transmitting* when the handle is already in use, and no caller checked it - so a
 * collision silently dropped a PLL or attenuator write and the step was then sampled at the wrong
 * frequency but still marked valid. Mask everything at or below the sweep ISR's priority for the
 * duration of a transfer; inside the ISR this is a no-op because it already runs at that level. */
#define RF_BUS_PRIO 2u

static uint32_t s_bus_faults;

static inline uint32_t rf_bus_lock(void)
{
    uint32_t prev = __get_BASEPRI();
    __set_BASEPRI(RF_BUS_PRIO << (8u - __NVIC_PRIO_BITS));
    __DSB();
    __ISB();
    return prev;
}

static inline void rf_bus_unlock(uint32_t prev)
{
    __set_BASEPRI(prev);
}

uint32_t fe_bus_faults(void)
{
    return s_bus_faults;
}
static void le_pulse(GPIO_TypeDef *port, uint16_t pin)
{
    /* ADF4351: t6 >= 20 ns LE setup; PE4312: >= 30 ns LE pulse. A couple of GPIO writes is plenty. */
    HAL_GPIO_WritePin(port, pin, GPIO_PIN_SET);
    __NOP(); __NOP(); __NOP(); __NOP(); __NOP(); __NOP(); __NOP(); __NOP();
    HAL_GPIO_WritePin(port, pin, GPIO_PIN_RESET);
}

static void adf_write(fe_pll_t which, uint32_t reg)
{
    uint8_t b[4] = {(uint8_t)(reg >> 24), (uint8_t)(reg >> 16), (uint8_t)(reg >> 8), (uint8_t)reg};
    uint32_t lock = rf_bus_lock();
    if (HAL_SPI_Transmit(&h_spi_rf, b, 4, 2) != HAL_OK)
        s_bus_faults++;
    if (which == FE_PLL_TX)
        le_pulse(PLLT_LE_PORT, PLLT_LE_PIN);
    else
        le_pulse(PLLL_LE_PORT, PLLL_LE_PIN);
    rf_bus_unlock(lock);
}

static void dsa_write(bool tx, uint8_t halfdb)
{
    /* PE4312 serial word: 6 bits C16..C0.5 MSB first; leading bits of the byte shift out */
    uint8_t w = (uint8_t)(halfdb & 0x3F);
    uint32_t lock = rf_bus_lock();
    if (HAL_SPI_Transmit(&h_spi_rf, &w, 1, 2) != HAL_OK)
        s_bus_faults++;
    if (tx)
        le_pulse(DSAT_LE_PORT, DSAT_LE_PIN);
    else
        le_pulse(DSAR_LE_PORT, DSAR_LE_PIN);
    rf_bus_unlock(lock);
}

static adf_cfg_t pll_cfg(fe_pll_t which)
{
    adf_cfg_t c;
    c.main_power = which == FE_PLL_TX ? g_fe.tx_pll_power : ADF_PWR_M1; /* LO drive ~ -2 dBm at the mixer */
    c.aux_power = which == FE_PLL_TX ? ADF_PWR_M4 : ADF_PWR_M1;         /* TX: REF sample; LO: REF mixer LO */
    c.aux_enable = true;
    c.cp_current_code = 7;
    c.mute_till_lock = true;
    c.ref_hz = board_hse_hz;   /* the PLLs and the MCU share the reference-mux output */
    return c;
}

static bool pll_program(fe_pll_t which, uint64_t f_hz, bool force_all)
{
    adf_cfg_t cfg = pll_cfg(which);
    adf_regs_t r;
    if (!adf4351_compute(f_hz, &cfg, &r))
        return false;
    uint8_t mask = force_all || !g_fe.valid[which] ? 0x3F : adf4351_dirty(&g_fe.last[which], &r);
    for (int i = 5; i >= 0; i--) /* R5..R0 order; R0 last starts band select */
        if (mask & (1u << i))
            adf_write(which, r.r[i]);
    g_fe.last[which] = r;
    g_fe.valid[which] = true;
    return true;
}

/* ---------------------------------------------------------------- power */
void fe_power_up(void)
{
    if (g_fe.powered)
        return;
    fe_tx_enable(false);
    PIN_SET(RF_EN);          /* +3V3_RF: amps, mixers, DSAs, switches */
    PIN_SET(PLLT_EN);
    PIN_SET(PLLL_EN);
    HAL_Delay(3);            /* LDO soft start + ADF4351 power-on */
    g_fe.valid[0] = g_fe.valid[1] = false;
    g_fe.tx_pll_power = ADF_PWR_P5;
    dsa_write(true, 63);     /* max TX attenuation until configured */
    dsa_write(false, 0);
    g_fe.tx_att_halfdb = 63;
    g_fe.rx_att_halfdb = 0;
    PIN_SET(MIX_EN);
    PIN_CLR(LNA_PD);         /* LNA on */
    pll_program(FE_PLL_TX, 1000000000ull, true);
    pll_program(FE_PLL_LO, 1000000000ull + FE_IF_HZ, true);
    fe_set_channel(GPR_CH_TA_RA);
    g_fe.powered = true;
}

void fe_power_down(void)
{
    fe_tx_enable(false);
    PIN_CLR(MIX_EN);
    PIN_SET(LNA_PD);
    /* drive the RF bus low before removing the PLL supplies (no back-powering) */
    HAL_GPIO_WritePin(PLLT_LE_PORT, PLLT_LE_PIN, GPIO_PIN_RESET);
    HAL_GPIO_WritePin(PLLL_LE_PORT, PLLL_LE_PIN, GPIO_PIN_RESET);
    PIN_CLR(PLLT_EN);
    PIN_CLR(PLLL_EN);
    PIN_CLR(RF_EN);
    g_fe.powered = false;
    g_fe.valid[0] = g_fe.valid[1] = false;
}

bool fe_tune(uint64_t f_tx_hz)
{
    bool ok = pll_program(FE_PLL_TX, f_tx_hz, false);
    ok &= pll_program(FE_PLL_LO, f_tx_hz + FE_IF_HZ, false);
    return ok;
}

bool fe_locked(void)
{
    return PIN_READ(PLLT_LD) && PIN_READ(PLLL_LD);
}

/* ---------------------------------------------------------------- gain */
void fe_set_tx_att(uint8_t halfdb)
{
    if (halfdb > 63)
        halfdb = 63;
    if (halfdb != g_fe.tx_att_halfdb)
        dsa_write(true, halfdb);
    g_fe.tx_att_halfdb = halfdb;
}

void fe_set_rx_att(uint8_t halfdb)
{
    if (halfdb > 63)
        halfdb = 63;
    if (halfdb != g_fe.rx_att_halfdb)
        dsa_write(false, halfdb);
    g_fe.rx_att_halfdb = halfdb;
}

int8_t fe_set_tx_power(int8_t dbm)
{
    /* chain: PLL level -> DSA -> +12 dB -> -2.6 dB. Prefer the highest PLL level (best SNR at the REF tap). */
    static const float pll_dbm[4] = {-4.0f, -1.0f, 2.0f, 5.0f};
    int lvl = 3;
    float att = pll_dbm[lvl] + FE_TX_GAIN_DB - FE_TX_LOSS_DB - (float)dbm;
    while (att > 31.5f && lvl > 0) {
        lvl--;
        att = pll_dbm[lvl] + FE_TX_GAIN_DB - FE_TX_LOSS_DB - (float)dbm;
    }
    if (att < 0)
        att = 0;
    if (att > 31.5f)
        att = 31.5f;
    if ((adf_power_t)lvl != g_fe.tx_pll_power) {
        g_fe.tx_pll_power = (adf_power_t)lvl;
        g_fe.valid[FE_PLL_TX] = false; /* rewrite R4 on next tune */
    }
    fe_set_tx_att((uint8_t)(att * 2.0f + 0.5f));
    return (int8_t)(pll_dbm[lvl] + FE_TX_GAIN_DB - FE_TX_LOSS_DB - g_fe.tx_att_halfdb * 0.5f);
}

/* ---------------------------------------------------------------- switch matrix
 * AS179: V1=H,V2=L -> J1-J3 ; V1=L,V2=H -> J1-J2.  TX: J2 = TX_A, J3 = TX_B.
 * RX select: J2 = RX_A, J3 = RX_B.  CAL select: J2 = antenna path, J3 = loop-back. */
static void sw_set(GPIO_TypeDef *p1, uint16_t v1, GPIO_TypeDef *p2, uint16_t v2, bool j3)
{
    /* break-before-make: both low (undefined but harmless) is avoided by writing the new high first */
    if (j3) {
        HAL_GPIO_WritePin(p1, v1, GPIO_PIN_SET);
        HAL_GPIO_WritePin(p2, v2, GPIO_PIN_RESET);
    } else {
        HAL_GPIO_WritePin(p2, v2, GPIO_PIN_SET);
        HAL_GPIO_WritePin(p1, v1, GPIO_PIN_RESET);
    }
}

void fe_set_channel(uint8_t ch)
{
    bool loop = ch == GPR_CH_LOOPBACK;
    bool tx_b = ch == GPR_CH_TB_RA || ch == GPR_CH_TB_RB;
    bool rx_b = ch == GPR_CH_TA_RB || ch == GPR_CH_TB_RB;
    sw_set(TXSW_V1_PORT, TXSW_V1_PIN, TXSW_V2_PORT, TXSW_V2_PIN, tx_b);
    sw_set(RXSW_V1_PORT, RXSW_V1_PIN, RXSW_V2_PORT, RXSW_V2_PIN, rx_b);
    sw_set(CALSW_V1_PORT, CALSW_V1_PIN, CALSW_V2_PORT, CALSW_V2_PIN, loop);
    g_fe.channel = ch;
    delay_us(1); /* AS179 switching 100 ns */
}

void fe_tx_enable(bool on)
{
    if (on) {
        PIN_CLR(TXAMP_PD);   /* amp on */
        PIN_CLR(TX_EN_N);    /* hardware NOR: RF only while SCAN is also held */
    } else {
        PIN_SET(TX_EN_N);
        PIN_SET(TXAMP_PD);
    }
    g_fe.tx_enabled = on;
}

bool fe_trigger_held(void)
{
    return !PIN_READ(TRIG_N);
}
