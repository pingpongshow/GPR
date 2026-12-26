#include "router.h"

#include <string.h>

#include "ble.h"
#include "esp_log.h"
#include "gnss_rtcm.h"
#include "gpr_protocol.h"
#include "net.h"
#include "stm_link.h"

static const char *TAG = "router";
static volatile bool s_paused;
static uint32_t s_trace_count;

void router_init(void) {}

bool router_stm_paused(void) { return s_paused; }
void router_pause_stm(bool p) { s_paused = p; }

void router_from_stm(const uint8_t *f, uint32_t len)
{
    const gpr_hdr_t *h = (const gpr_hdr_t *)f;
    int ws_clients = net_ws_clients();
    if (ws_clients > 0)
        net_ws_broadcast(f, len);
    /* BLE: control/telemetry always; traces only when no Wi-Fi client, decimated to fit BLE throughput */
    bool small = h->type != GPR_MSG_TRACE && h->type != GPR_MSG_GNSS_RAW;
    if (small) {
        ble_notify_frame(f, len);
    } else if (h->type == GPR_MSG_TRACE && ws_clients == 0 && (s_trace_count++ % 4) == 0) {
        ble_notify_frame(f, len);
    }
}

void router_from_app(const uint8_t *f, uint32_t len)
{
    const gpr_hdr_t *h = (const gpr_hdr_t *)f;
    switch (h->type) {
    case GPR_CMD_RTCM:
        /* phone NTRIP client -> ZED-F9P UART2 directly (never touches the STM32) */
        gnss_rtcm_write(f + GPR_HDR_SIZE, h->len);
        break;
    default:
        if (!s_paused)
            stm_link_send(f, len);
        else
            ESP_LOGW(TAG, "STM32 busy (flashing), dropped cmd 0x%02x", h->type);
        break;
    }
}
