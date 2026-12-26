/* Program the STM32H723 through its system-memory bootloader (ST AN3155, USART1 8E1),
 * using BOOT0 (IO5) and NRST (IO4) driven by the ESP32. */
#pragma once
#include <stdint.h>
#include "esp_partition.h"

/* returns 0 on success, negative step code on failure */
int stm32_flash_from_partition(const esp_partition_t *p, uint32_t len);
