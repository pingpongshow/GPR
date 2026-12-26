/* Wi-Fi SoftAP "GPR-1-xxxx", mDNS gpr.local, HTTP API + WebSocket stream (ws://gpr.local/ws). */
#pragma once
#include <stdint.h>

void net_init(void);
int net_ws_clients(void);
void net_ws_broadcast(const uint8_t *frame, uint32_t len);
