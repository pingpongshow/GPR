/* BQ25792 1-4S buck-boost NVDC charger, dual input (VAC1 = USB-C, VAC2 = DC jack), I2C 0x6B on SYS_I2C.
 * Register map: TI SLUSDG1C section 9.5 (16-bit registers are big-endian: MSB at the lower address). */
#ifndef CHARGER_H
#define CHARGER_H

#include <stdbool.h>
#include <stdint.h>

#include "gpr_protocol.h"

#define CHG_VREG_MV 8400u        /* 2S, 4.20 V/cell */
#define CHG_ICHG_MAX_MA 2800u    /* below the 3 A pack polyfuse hold current */
#define CHG_IINDPM_MAX_MA 3000u  /* matches the ILIM_HIZ hardware cap */

bool charger_init(void);
void charger_poll(void);
bool charger_present(void);
uint16_t charger_vbat_mv(void);
int16_t charger_ibat_ma(void);
uint8_t charger_state(void);                 /* gpr_status_t.charge_state */
void charger_set_usb_limit_ma(uint16_t ma);  /* from the PD contract; applied while USB-C is the input.
                                                The DC jack always gets CHG_IINDPM_MAX_MA. */
void charger_set_charge_current_ma(uint16_t ma);
void charger_ship_mode(void);                /* BATFET off after the SDRV delay; wake by /QON or input plug-in */
void charger_fill_power_info(gpr_power_info_t *p);

#endif
