/* STM32 link: SPI slave (STM32 -> ESP32 bulk frames, handshake on IO14) + UART1 (ESP32 -> STM32 commands). */
#pragma once
#include <stdint.h>

#define PIN_STM_SCK 12
#define PIN_STM_MOSI 11
#define PIN_STM_MISO 13
#define PIN_STM_CS 10
#define PIN_STM_HS 14
#define PIN_STM_UART_TX 17   /* -> STM32 PA10 (USART1 RX) */
#define PIN_STM_UART_RX 18   /* <- STM32 PA9  (USART1 TX) */
#define PIN_STM_NRST 4       /* open-drain */
#define PIN_STM_BOOT0 5
#define STM_UART UART_NUM_1
#define STM_UART_BAUD 921600
#define STM_XFER 4096

void stm_link_init(void);
void stm_link_send(const uint8_t *frame, uint32_t len);
void stm_link_reset_stm32(void);
uint32_t stm_link_frames_rx(void);
