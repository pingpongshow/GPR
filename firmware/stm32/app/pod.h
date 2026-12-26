/* Antenna pod / accessory port: switched 3V3, I2C2 ID + calibration EEPROM (24AA025E48 @ 0x50). */
#ifndef POD_H
#define POD_H

#include <stdbool.h>
#include <stdint.h>

#include "gpr_protocol.h"

bool pod_probe(void);                     /* power the port and read the pod header */
const gpr_pod_info_t *pod_info(void);     /* NULL if no pod */
bool pod_write(const uint8_t *data, uint16_t len); /* [offset u8][bytes...] */
void pod_on_int(void);
void pod_poll(void);

#endif
