#include "gnss_rtcm.h"

#include "driver/uart.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "gpr_protocol.h"
#include "router.h"

static uint32_t s_bytes;

void gnss_rtcm_write(const uint8_t *d, uint32_t n)
{
    uart_write_bytes(ZED_UART, d, n);
    s_bytes += n;
}

uint32_t gnss_rtcm_bytes(void)
{
    return s_bytes;
}

/* forward ZED UART2 NMEA sentences to the app (GGA is what NTRIP casters need for VRS networks) */
static void rx_task(void *arg)
{
    static char line[128];
    int n = 0;
    uint8_t b[64];
    for (;;) {
        int got = uart_read_bytes(ZED_UART, b, sizeof(b), pdMS_TO_TICKS(100));
        for (int i = 0; i < got; i++) {
            char c = (char)b[i];
            if (c == '$')
                n = 0;
            if (n < (int)sizeof(line) - 1)
                line[n++] = c;
            if (c == '\n' && n > 6) {
                uint8_t f[160];
                uint32_t len = gpr_frame_encode(f, sizeof(f), GPR_MSG_GNSS_RAW, 0, 0, line, (uint16_t)n);
                if (len)
                    router_from_stm(f, len); /* same fan-out path as radar frames */
                n = 0;
            }
        }
    }
}

void gnss_rtcm_init(void)
{
    uart_config_t uc = {
        .baud_rate = ZED_UART2_BAUD, .data_bits = UART_DATA_8_BITS, .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1, .flow_ctrl = UART_HW_FLOWCTRL_DISABLE, .source_clk = UART_SCLK_DEFAULT,
    };
    ESP_ERROR_CHECK(uart_driver_install(ZED_UART, 2048, 4096, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(ZED_UART, &uc));
    ESP_ERROR_CHECK(uart_set_pin(ZED_UART, PIN_ZED_TX, PIN_ZED_RX, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE));
    xTaskCreate(rx_task, "zed_rx", 3072, NULL, 4, NULL);
}
