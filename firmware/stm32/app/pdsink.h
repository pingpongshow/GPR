/* STUSB4500 USB-C PD sink controller (I2C 0x28 on SYS_I2C). The NVM holds the sink PDOs
 * (5 V / 3 A, 15 V / 3 A, 20 V / 2.25 A) so the device negotiates without firmware; this driver reads
 * the contract and passes the current limit to the charger. Register addresses: ST UM2650 / STSW-STUSB003. */
#ifndef PDSINK_H
#define PDSINK_H

#include <stdbool.h>
#include <stdint.h>

bool pdsink_init(void);
void pdsink_poll(void);
void pdsink_on_alert(void);          /* PD_INT_N falling edge (ISR) */
bool pdsink_present(void);
uint16_t pdsink_contract_mv(void);   /* 0 = no explicit contract */
uint16_t pdsink_contract_ma(void);

#endif
