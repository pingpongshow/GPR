/* RF front-end control: power sequencing, synthesizers, attenuators, switch matrix, TX gate. */
#ifndef FRONTEND_H
#define FRONTEND_H

#include <stdbool.h>
#include <stdint.h>

#include "adf4351.h"

typedef enum { FE_PLL_TX = 0, FE_PLL_LO = 1 } fe_pll_t;

typedef struct {
    adf_regs_t last[2];
    bool valid[2];
    uint8_t tx_att_halfdb;
    uint8_t rx_att_halfdb;
    adf_power_t tx_pll_power;
    uint8_t channel;         /* gpr_chan bit */
    bool powered;
    bool tx_enabled;
} fe_state_t;

extern fe_state_t g_fe;

void fe_power_up(void);          /* LDOs, mixers, LNA; PLLs initialised; TX off */
void fe_power_down(void);
/* Program both synthesizers for f_tx (Hz); LO = f_tx + IF. Uses the minimum register writes. */
bool fe_tune(uint64_t f_tx_hz);
bool fe_locked(void);
/* conducted power request (dBm) -> PLL level + TX DSA setting (returns the achieved estimate) */
int8_t fe_set_tx_power(int8_t dbm);
void fe_set_tx_att(uint8_t halfdb);
void fe_set_rx_att(uint8_t halfdb);
void fe_set_channel(uint8_t chan_bit); /* GPR_CH_* single bit */
/* TX_EN_N low + TX amp on. The RF output additionally needs the SCAN trigger (hardware NOR). */
void fe_tx_enable(bool on);
bool fe_trigger_held(void);

#define FE_IF_HZ 200000ull
#define FE_TX_GAIN_DB 12.0f        /* TRF37A73 */
#define FE_TX_LOSS_DB 2.6f         /* DSA insertion + blocks + switch + ESD */


/* Count of RF control-bus writes the HAL refused (should stay 0; see B3 in the firmware review). */
uint32_t fe_bus_faults(void);

#endif
