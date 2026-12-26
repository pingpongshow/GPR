idf_component_register(
    SRCS "main.c" "stm_link.c" "net.c" "ble.c" "gnss_rtcm.c" "stm32_flash.c" "router.c"
    INCLUDE_DIRS "." "../../common"
    REQUIRES driver esp_wifi esp_netif esp_event nvs_flash esp_http_server app_update bt esp_partition esp_timer)
