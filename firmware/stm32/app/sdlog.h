/* Raw frame logger on microSD: every frame sent to the app (and TRACE frames) is appended to
 * /GPR/Ryyyymmdd_hhmmss.GPR. File = 16-byte header "GPR1LOG\0" + version + then raw gpr frames.
 * tools/gpr_convert.py converts logs to HDF5 / SEG-Y / CSV. */
#ifndef SDLOG_H
#define SDLOG_H

#include <stdbool.h>
#include <stdint.h>

void sdlog_init(void);
bool sdlog_start(const char *name);
void sdlog_stop(void);
bool sdlog_active(void);
void sdlog_write(const uint8_t *data, uint32_t len);  /* ring-buffered, never blocks */
void sdlog_poll(void);                                /* flushes to the card in 16 KB chunks */
uint32_t sdlog_free_mb(void);

#endif
