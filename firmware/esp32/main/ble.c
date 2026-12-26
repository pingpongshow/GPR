#include "ble.h"

#include <string.h>

#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "gnss_rtcm.h"
#include "gpr_protocol.h"
#include "host/ble_hs.h"
#include "host/util/util.h"
#include "nimble/nimble_port.h"
#include "nimble/nimble_port_freertos.h"
#include "router.h"
#include "services/gap/ble_svc_gap.h"
#include "services/gatt/ble_svc_gatt.h"

static const char *TAG = "ble";

/* 128-bit UUIDs, little-endian byte order as required by BLE_UUID128_INIT */
#define GPR_UUID(last) \
    BLE_UUID128_INIT(0x5f, 0x4e, 0x3d, 0x2c, 0x1b, 0x7a, 0x3d, 0x9c, 0x8e, 0x4a, last, 0x00, 0x2d, 0x52, 0x50, 0x47)
static const ble_uuid128_t k_svc = GPR_UUID(0x01);
static const ble_uuid128_t k_cmd = GPR_UUID(0x02);
static const ble_uuid128_t k_evt = GPR_UUID(0x03);
static const ble_uuid128_t k_rtcm = GPR_UUID(0x04);

static uint16_t s_evt_handle;
static uint16_t s_conn = BLE_HS_CONN_HANDLE_NONE;
static bool s_notify;
static uint16_t s_mtu = 23;
static uint8_t s_own_addr_type;
static gpr_decoder_t s_dec;
static SemaphoreHandle_t s_lock;

static void advertise(void);

static int access_cb(uint16_t conn, uint16_t attr, struct ble_gatt_access_ctxt *ctxt, void *arg)
{
    if (ctxt->op != BLE_GATT_ACCESS_OP_WRITE_CHR)
        return BLE_ATT_ERR_UNLIKELY;
    uint8_t buf[512];
    uint16_t n = 0;
    if (ble_hs_mbuf_to_flat(ctxt->om, buf, sizeof(buf), &n) != 0)
        return BLE_ATT_ERR_INVALID_ATTR_VALUE_LEN;
    if (ble_uuid_cmp(ctxt->chr->uuid, &k_rtcm.u) == 0) {
        gnss_rtcm_write(buf, n);
        return 0;
    }
    for (uint16_t i = 0; i < n; i++)
        if (gpr_decoder_push(&s_dec, buf[i]))
            router_from_app(s_dec.buf, GPR_HDR_SIZE + ((gpr_hdr_t *)s_dec.buf)->len + GPR_CRC_SIZE);
    return 0;
}

static const struct ble_gatt_svc_def k_svcs[] = {
    {
        .type = BLE_GATT_SVC_TYPE_PRIMARY,
        .uuid = &k_svc.u,
        .characteristics =
            (struct ble_gatt_chr_def[]){
                {.uuid = &k_cmd.u, .access_cb = access_cb, .flags = BLE_GATT_CHR_F_WRITE | BLE_GATT_CHR_F_WRITE_NO_RSP},
                {.uuid = &k_evt.u, .access_cb = access_cb, .flags = BLE_GATT_CHR_F_NOTIFY, .val_handle = &s_evt_handle},
                {.uuid = &k_rtcm.u, .access_cb = access_cb, .flags = BLE_GATT_CHR_F_WRITE_NO_RSP},
                {0},
            },
    },
    {0},
};

static int gap_event(struct ble_gap_event *ev, void *arg)
{
    switch (ev->type) {
    case BLE_GAP_EVENT_CONNECT:
        if (ev->connect.status == 0) {
            s_conn = ev->connect.conn_handle;
            ESP_LOGI(TAG, "connected");
        } else {
            advertise();
        }
        break;
    case BLE_GAP_EVENT_DISCONNECT:
        s_conn = BLE_HS_CONN_HANDLE_NONE;
        s_notify = false;
        s_mtu = 23;
        advertise();
        break;
    case BLE_GAP_EVENT_SUBSCRIBE:
        if (ev->subscribe.attr_handle == s_evt_handle)
            s_notify = ev->subscribe.cur_notify;
        break;
    case BLE_GAP_EVENT_MTU:
        s_mtu = ev->mtu.value;
        break;
    case BLE_GAP_EVENT_ADV_COMPLETE:
        advertise();
        break;
    default:
        break;
    }
    return 0;
}

static void advertise(void)
{
    struct ble_hs_adv_fields f = {0};
    const char *name = ble_svc_gap_device_name();
    f.flags = BLE_HS_ADV_F_DISC_GEN | BLE_HS_ADV_F_BREDR_UNSUP;
    f.name = (const uint8_t *)name;
    f.name_len = (uint8_t)strlen(name);
    f.name_is_complete = 1;
    f.uuids128 = &k_svc;
    f.num_uuids128 = 1;
    f.uuids128_is_complete = 1;
    if (ble_gap_adv_set_fields(&f) != 0)
        return;
    struct ble_gap_adv_params p = {0};
    p.conn_mode = BLE_GAP_CONN_MODE_UND;
    p.disc_mode = BLE_GAP_DISC_MODE_GEN;
    ble_gap_adv_start(s_own_addr_type, NULL, BLE_HS_FOREVER, &p, gap_event, NULL);
}

static void on_sync(void)
{
    ble_hs_util_ensure_addr(0);
    ble_hs_id_infer_auto(0, &s_own_addr_type);
    advertise();
}

static void host_task(void *param)
{
    nimble_port_run();
    nimble_port_freertos_deinit();
}

void ble_notify_frame(const uint8_t *f, uint32_t len)
{
    if (s_conn == BLE_HS_CONN_HANDLE_NONE || !s_notify)
        return;
    if (xSemaphoreTake(s_lock, pdMS_TO_TICKS(20)) != pdTRUE)
        return;
    uint16_t chunk = s_mtu > 3 ? (uint16_t)(s_mtu - 3) : 20;
    for (uint32_t off = 0; off < len; off += chunk) {
        uint16_t n = (uint16_t)((len - off) < chunk ? (len - off) : chunk);
        struct os_mbuf *om = ble_hs_mbuf_from_flat(f + off, n);
        if (!om || ble_gatts_notify_custom(s_conn, s_evt_handle, om) != 0)
            break; /* congestion: drop the rest of this frame; the app decoder resynchronises */
    }
    xSemaphoreGive(s_lock);
}

void ble_init(void)
{
    s_lock = xSemaphoreCreateMutex();
    gpr_decoder_init(&s_dec);
    if (nimble_port_init() != ESP_OK) {
        ESP_LOGE(TAG, "nimble init failed");
        return;
    }
    ble_hs_cfg.sync_cb = on_sync;
    ble_svc_gap_init();
    ble_svc_gatt_init();
    ble_gatts_count_cfg(k_svcs);
    ble_gatts_add_svcs(k_svcs);
    ble_svc_gap_device_name_set("GPR-1");
    nimble_port_freertos_init(host_task);
}
