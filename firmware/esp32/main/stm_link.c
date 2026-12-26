#include "stm_link.h"

#include <string.h>

#include "driver/gpio.h"
#include "driver/spi_slave.h"
#include "driver/uart.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "gpr_protocol.h"
#include "router.h"

static const char *TAG = "stm_link";
static uint8_t *s_rx[2];
static gpr_decoder_t s_dec;
static uint32_t s_frames;

/* handshake: high while a transaction is queued and armed, so the STM32 only clocks when we are ready */
static void IRAM_ATTR post_setup(spi_slave_transaction_t *t) { gpio_set_level(PIN_STM_HS, 1); }
static void IRAM_ATTR post_trans(spi_slave_transaction_t *t) { gpio_set_level(PIN_STM_HS, 0); }

static void spi_task(void *arg)
{
    spi_slave_transaction_t t[2];
    for (int i = 0; i < 2; i++) {
        memset(&t[i], 0, sizeof(t[i]));
        t[i].length = STM_XFER * 8;
        t[i].rx_buffer = s_rx[i];
        spi_slave_queue_trans(SPI2_HOST, &t[i], portMAX_DELAY);
    }
    for (;;) {
        spi_slave_transaction_t *done;
        if (spi_slave_get_trans_result(SPI2_HOST, &done, portMAX_DELAY) != ESP_OK)
            continue;
        const uint8_t *b = done->rx_buffer;
        size_t n = done->trans_len / 8;
        for (size_t i = 0; i < n; i++)
            if (gpr_decoder_push(&s_dec, b[i])) {
                const gpr_hdr_t *h = (const gpr_hdr_t *)s_dec.buf;
                s_frames++;
                router_from_stm(s_dec.buf, GPR_HDR_SIZE + h->len + GPR_CRC_SIZE);
            }
        done->length = STM_XFER * 8;
        spi_slave_queue_trans(SPI2_HOST, done, portMAX_DELAY);
    }
}

static void status_task(void *arg)
{
    for (;;) {
        uint8_t f[32];
        uint16_t v = GW_FW_VERSION;
        uint32_t n = gpr_frame_encode(f, sizeof(f), GPR_INT_ESP_STATUS, 0, 0, &v, sizeof(v));
        if (!router_stm_paused())
            uart_write_bytes(STM_UART, f, n);
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

void stm_link_send(const uint8_t *frame, uint32_t len)
{
    uart_write_bytes(STM_UART, frame, len);
}

uint32_t stm_link_frames_rx(void)
{
    return s_frames;
}

void stm_link_reset_stm32(void)
{
    gpio_set_level(PIN_STM_BOOT0, 0);
    gpio_set_level(PIN_STM_NRST, 0);
    vTaskDelay(pdMS_TO_TICKS(20));
    gpio_set_level(PIN_STM_NRST, 1);
}

void stm_link_init(void)
{
    gpr_decoder_init(&s_dec);
    gpio_config_t io = {.pin_bit_mask = 1ULL << PIN_STM_HS, .mode = GPIO_MODE_OUTPUT};
    gpio_config(&io);
    gpio_set_level(PIN_STM_HS, 0);
    gpio_config_t od = {.pin_bit_mask = 1ULL << PIN_STM_NRST, .mode = GPIO_MODE_OUTPUT_OD};
    gpio_config(&od);
    gpio_set_level(PIN_STM_NRST, 1);
    gpio_config_t b0 = {.pin_bit_mask = 1ULL << PIN_STM_BOOT0, .mode = GPIO_MODE_OUTPUT};
    gpio_config(&b0);
    gpio_set_level(PIN_STM_BOOT0, 0);

    spi_bus_config_t bus = {
        .mosi_io_num = PIN_STM_MOSI, .miso_io_num = PIN_STM_MISO, .sclk_io_num = PIN_STM_SCK,
        .quadwp_io_num = -1, .quadhd_io_num = -1, .max_transfer_sz = STM_XFER,
    };
    spi_slave_interface_config_t slv = {
        .mode = 0, .spics_io_num = PIN_STM_CS, .queue_size = 2, .flags = 0,
        .post_setup_cb = post_setup, .post_trans_cb = post_trans,
    };
    gpio_set_pull_mode(PIN_STM_CS, GPIO_PULLUP_ONLY);
    ESP_ERROR_CHECK(spi_slave_initialize(SPI2_HOST, &bus, &slv, SPI_DMA_CH_AUTO));
    for (int i = 0; i < 2; i++)
        s_rx[i] = heap_caps_aligned_alloc(4, STM_XFER, MALLOC_CAP_DMA | MALLOC_CAP_INTERNAL);

    uart_config_t uc = {
        .baud_rate = STM_UART_BAUD, .data_bits = UART_DATA_8_BITS, .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1, .flow_ctrl = UART_HW_FLOWCTRL_DISABLE, .source_clk = UART_SCLK_DEFAULT,
    };
    ESP_ERROR_CHECK(uart_driver_install(STM_UART, 4096, 8192, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(STM_UART, &uc));
    ESP_ERROR_CHECK(uart_set_pin(STM_UART, PIN_STM_UART_TX, PIN_STM_UART_RX, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE));

    xTaskCreatePinnedToCore(spi_task, "stm_spi", 6144, NULL, 12, NULL, 1);
    xTaskCreate(status_task, "stm_status", 3072, NULL, 3, NULL);
    ESP_LOGI(TAG, "STM32 link up (SPI slave %d B, UART %d Bd)", STM_XFER, STM_UART_BAUD);
}
