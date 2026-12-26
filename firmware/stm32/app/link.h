/* Link to the ESP32-S3 gateway:
 *   STM32 -> ESP32 : SPI4 master (DMA), 4 KB transfers carrying concatenated gpr frames, gated by ESP_HS
 *   ESP32 -> STM32 : USART1 921600 Bd, gpr frames (commands, RTCM status)
 * Also fans frames out to the microSD logger. */
#ifndef LINK_H
#define LINK_H

#include <stdbool.h>
#include <stdint.h>

#define LINK_SPI_XFER 4096u

void link_init(void);
void link_poll(void);
/* queue a frame (encodes header+crc) */
bool link_send(uint8_t type, const void *payload, uint16_t len);
/* queue an already-encoded frame */
bool link_send_raw(const uint8_t *frame, uint32_t len);
/* copy an encoded frame to the SD log (if logging) */
void link_log_raw(const uint8_t *frame, uint32_t len);
void link_printf(const char *fmt, ...);
bool link_esp_connected(void);

/* ISR hooks */
void link_on_hs_rising(void);
void link_on_spi_done(void);
void link_on_uart_rx_event(uint16_t pos);


/* Restart DMA reception after a UART error (see B7 in the firmware review). */
void link_uart_restart(void);

#endif
