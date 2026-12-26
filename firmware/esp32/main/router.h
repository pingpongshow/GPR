/* Frame routing between the STM32 (radar), the app clients (WebSocket / BLE) and the ZED-F9P. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

#define GW_FW_VERSION 0x0009 /* 0.9 */

void router_init(void);
/* complete, CRC-checked frame from the STM32 */
void router_from_stm(const uint8_t *frame, uint32_t len);
/* complete, CRC-checked frame from an app client */
void router_from_app(const uint8_t *frame, uint32_t len);
bool router_stm_paused(void);
void router_pause_stm(bool pause);   /* while flashing the STM32 */
