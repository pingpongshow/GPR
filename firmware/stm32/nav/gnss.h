/* ZED-F9P driver: configuration, UBX stream parsing (USART2 DMA), PPS time transfer, EXTINT time marks. */
#ifndef GNSS_H
#define GNSS_H

#include <stdbool.h>
#include <stdint.h>

#include "ubx.h"

void gnss_init(void);
void gnss_poll(void);
const ubx_pvt_t *gnss_pvt(void);
bool gnss_pvt_fresh(void);           /* true once per new NAV-PVT */
uint8_t gnss_fix(void);
bool gnss_time_valid(void);
int64_t gnss_ticks_to_gnss_ns(uint64_t tick); /* TIM2 64-bit ticks -> GPS ns (0 if unknown) */

/* per-sweep time mark on EXTINT (TIM2 CH2): begin raises the pin and records TIM2, end lowers it */
void gnss_extint_begin(void);
void gnss_extint_end(void);

/* ISR hook: TIM2 CH1 input capture of TIMEPULSE */
void gnss_on_pps_capture(uint32_t ccr);
void gnss_hard_reset(void);


/* Restart DMA reception after a UART error (see B7 in the firmware review). */
void gnss_uart_restart(void);

#endif
