/* Expansion connector (J1101): switched accessory power, multi-unit sweep synchronisation (SYNC_OUT on
 * TIM23_CH2, SYNC_IN on TIM24_CH1), buffered GNSS PPS out (hardware), and the configuration / status
 * messages for the expansion, reference clock and memory add-on. SPI5 / I2C4 / USART6 / GPIO are left to
 * accessory drivers (handles h_spi_exp, h_i2c_exp, h_uart_exp in board.h). */
#ifndef EXPANSION_H
#define EXPANSION_H

#include <stdbool.h>
#include <stdint.h>

#include "gpr_protocol.h"

void exp_init(void);
bool exp_configure(const gpr_exp_cfg_t *c);  /* false = refused (e.g. reference switch while scanning) */
const gpr_exp_cfg_t *exp_config(void);
void exp_send_status(void);

void exp_sync_out_pulse(void);        /* sweep start (master role): 10 us pulse on SYNC_OUT */
void exp_on_sync_in(uint32_t cnt);    /* TIM24 capture (ISR) */
bool exp_take_sync_in(void);          /* follower: a SYNC_IN edge is pending -> start a sweep */
uint16_t exp_errors(void);            /* GPR_ERR_REFCLK */

#endif
