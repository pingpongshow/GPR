#include "stm32_flash.h"

#include <string.h>

#include "driver/gpio.h"
#include "driver/uart.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "router.h"
#include "stm_link.h"

static const char *TAG = "stmflash";
#define ACK 0x79
#define NACK 0x1F
#define FLASH_BASE 0x08000000u

static int rx_byte(uint32_t timeout_ms)
{
    uint8_t b;
    int n = uart_read_bytes(STM_UART, &b, 1, pdMS_TO_TICKS(timeout_ms));
    return n == 1 ? b : -1;
}

static bool cmd(uint8_t c, uint32_t timeout_ms)
{
    uint8_t b[2] = {c, (uint8_t)~c};
    uart_write_bytes(STM_UART, b, 2);
    return rx_byte(timeout_ms) == ACK;
}

static bool send_with_xor(const uint8_t *d, uint32_t n, uint32_t timeout_ms)
{
    uint8_t x = 0;
    for (uint32_t i = 0; i < n; i++)
        x ^= d[i];
    uart_write_bytes(STM_UART, d, n);
    uart_write_bytes(STM_UART, &x, 1);
    return rx_byte(timeout_ms) == ACK;
}

static bool send_addr(uint32_t a)
{
    uint8_t b[4] = {(uint8_t)(a >> 24), (uint8_t)(a >> 16), (uint8_t)(a >> 8), (uint8_t)a};
    return send_with_xor(b, 4, 500);
}

static void enter_bootloader(void)
{
    uart_set_baudrate(STM_UART, 115200);
    uart_set_parity(STM_UART, UART_PARITY_EVEN);
    gpio_set_level(PIN_STM_BOOT0, 1);
    gpio_set_level(PIN_STM_NRST, 0);
    vTaskDelay(pdMS_TO_TICKS(20));
    gpio_set_level(PIN_STM_NRST, 1);
    vTaskDelay(pdMS_TO_TICKS(150));
    uart_flush_input(STM_UART);
}

static void leave_bootloader(void)
{
    gpio_set_level(PIN_STM_BOOT0, 0);
    gpio_set_level(PIN_STM_NRST, 0);
    vTaskDelay(pdMS_TO_TICKS(20));
    gpio_set_level(PIN_STM_NRST, 1);
    uart_set_parity(STM_UART, UART_PARITY_DISABLE);
    uart_set_baudrate(STM_UART, STM_UART_BAUD);
}

int stm32_flash_from_partition(const esp_partition_t *p, uint32_t len)
{
    int rc = 0;
    router_pause_stm(true);
    enter_bootloader();
    uint8_t sync = 0x7F;
    int r = -1;
    for (int i = 0; i < 5 && r != ACK; i++) {
        uart_write_bytes(STM_UART, &sync, 1);
        r = rx_byte(200);
    }
    if (r != ACK) {
        rc = -1;
        goto out;
    }
    /* extended erase, mass erase (0xFFFF). H7 needs several seconds. */
    if (!cmd(0x44, 500)) {
        rc = -2;
        goto out;
    }
    uint8_t me[2] = {0xFF, 0xFF};
    if (!send_with_xor(me, 2, 30000)) {
        rc = -3;
        goto out;
    }
    uint8_t blk[257];
    for (uint32_t off = 0; off < len; off += 256) {
        uint32_t n = len - off < 256 ? len - off : 256;
        memset(blk + 1, 0xFF, 256);
        esp_partition_read(p, off, blk + 1, n);
        n = (n + 31) & ~31u; /* whole 256-bit flash words */
        blk[0] = (uint8_t)(n - 1);
        if (!cmd(0x31, 500) || !send_addr(FLASH_BASE + off) || !send_with_xor(blk, n + 1, 1000)) {
            rc = -4;
            ESP_LOGE(TAG, "write failed at 0x%08lx", (unsigned long)(FLASH_BASE + off));
            goto out;
        }
        if ((off & 0xFFFF) == 0)
            ESP_LOGI(TAG, "%lu / %lu", (unsigned long)off, (unsigned long)len);
    }
    /* verify by reading back */
    for (uint32_t off = 0; off < len; off += 256) {
        uint32_t n = len - off < 256 ? len - off : 256;
        uint8_t want[256], got[256];
        esp_partition_read(p, off, want, n);
        uint8_t nb[1] = {(uint8_t)(n - 1)};
        if (!cmd(0x11, 500) || !send_addr(FLASH_BASE + off)) {
            rc = -5;
            goto out;
        }
        uint8_t x[2] = {nb[0], (uint8_t)~nb[0]};
        uart_write_bytes(STM_UART, x, 2);
        if (rx_byte(500) != ACK || uart_read_bytes(STM_UART, got, n, pdMS_TO_TICKS(500)) != (int)n ||
            memcmp(want, got, n) != 0) {
            rc = -6;
            goto out;
        }
    }
    ESP_LOGI(TAG, "STM32 programmed and verified (%lu bytes)", (unsigned long)len);
out:
    leave_bootloader();
    router_pause_stm(false);
    return rc;
}
