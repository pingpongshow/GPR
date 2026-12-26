/* Reference clock management: onboard 25 MHz XO or an external 10/25 MHz reference on CLK_IN (squared by
 * a TLV3501, selected by the 74LVC2G157 mux). The mux output clocks both ADF4351s and the MCU (HSE bypass),
 * so switching keeps the ADC sampling coherent with the IF. Loss of the external clock is caught by the
 * clock security system and the unit falls back to the XO. */
#ifndef REFCLK_H
#define REFCLK_H

#include <stdbool.h>
#include <stdint.h>

uint32_t refclk_measure_hz(void);     /* CLK_IN frequency over a 10 ms gate (0 = no signal) */
bool refclk_select(bool external);     /* measure, validate (10 or 25 MHz +-100 ppm) and switch; false = refused */
bool refclk_external(void);
uint32_t refclk_hz(void);
uint32_t refclk_last_measured_hz(void);
bool refclk_lost(void);                /* external reference dropped out since it was selected */
void refclk_set_output(bool on);       /* CLK_OUT SMA driver */
bool refclk_output(void);
void refclk_on_css(void);              /* NMI / clock security system (ISR) */
void refclk_poll(void);

#endif
