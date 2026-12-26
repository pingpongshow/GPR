/* ZED-F9P UART2: RTCM3 corrections in (from the phone's NTRIP client), NMEA out (forwarded to the app). */
#pragma once
#include <stdint.h>

#define PIN_ZED_TX 6    /* ESP32 TX -> ZED RXD2 */
#define PIN_ZED_RX 7    /* ESP32 RX <- ZED TXD2 */
#define ZED_UART UART_NUM_2
#define ZED_UART2_BAUD 38400   /* ZED-F9P UART2 factory default */

void gnss_rtcm_init(void);
void gnss_rtcm_write(const uint8_t *data, uint32_t len);
uint32_t gnss_rtcm_bytes(void);
