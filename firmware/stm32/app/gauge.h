/* BQ34Z100-R2 Impedance Track fuel gauge (I2C 0x55 on SYS_I2C), 2S pack via 165k/16.5k divider,
 * 10 mOhm low-side shunt. Standard commands: TI SLUSF37 / BQ34Z100-R2 TRM. The chemistry ID, divider
 * calibration and design capacity live in the gauge data flash (written once at production, see
 * docs/07_verification.md); this driver only reads the standard commands. */
#ifndef GAUGE_H
#define GAUGE_H

#include <stdbool.h>
#include <stdint.h>

#include "gpr_protocol.h"

bool gauge_init(void);
void gauge_poll(void);
bool gauge_present(void);
uint8_t gauge_soc(void);          /* 0-100 %, 0xFF if absent */
void gauge_fill_power_info(gpr_power_info_t *p);

#endif
