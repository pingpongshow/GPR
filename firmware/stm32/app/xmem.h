/* Memory add-on (J1104): OCTOSPI1 routed through OCTOSPIM port 2. Probe reads the JEDEC ID in 1-line SPI
 * mode (every NOR / PSRAM module answers 0x9F), so any module can be identified before a device-specific
 * driver switches it to octal DTR and memory-mapped mode. */
#ifndef XMEM_H
#define XMEM_H

#include <stdbool.h>
#include <stdint.h>

bool xmem_probe(void);           /* true = a device answered (ID not 0x000000 / 0xFFFFFF) */
uint32_t xmem_jedec_id(void);    /* manufacturer << 16 | type << 8 | capacity */
uint32_t xmem_size_kb(void);     /* from the JEDEC capacity byte (2^n bytes) */

#endif
