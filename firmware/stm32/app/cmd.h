#ifndef CMD_H
#define CMD_H

#include <stdint.h>

void cmd_handle(uint8_t type, uint16_t seq, const uint8_t *payload, uint16_t len);
void cmd_send_hello(void);

#endif
