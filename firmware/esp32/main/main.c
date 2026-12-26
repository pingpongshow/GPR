/* GPR-1 wireless gateway (ESP32-S3):
 *   STM32 (SPI slave + UART) <-> router <-> Wi-Fi WebSocket / BLE GATT (phone app)
 *                                       -> ZED-F9P UART2 (RTCM3 from the phone's NTRIP client)
 *   OTA: ESP32 app partitions; STM32 image via ROM bootloader. */
#include "ble.h"
#include "esp_log.h"
#include "esp_event.h"
#include "gnss_rtcm.h"
#include "net.h"
#include "nvs_flash.h"
#include "router.h"
#include "stm_link.h"

void app_main(void)
{
    esp_err_t e = nvs_flash_init();
    if (e == ESP_ERR_NVS_NO_FREE_PAGES || e == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        nvs_flash_erase();
        nvs_flash_init();
    }
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    router_init();
    stm_link_init();
    gnss_rtcm_init();
    net_init();
    ble_init();
    ESP_LOGI("main", "GPR-1 gateway %d.%d running", GW_FW_VERSION >> 8, GW_FW_VERSION & 0xFF);
}
