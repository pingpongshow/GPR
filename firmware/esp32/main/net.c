#include "net.h"

#include <stdio.h>
#include <string.h>

#include "esp_http_server.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_ota_ops.h"
#include "esp_partition.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "gpr_protocol.h"
#include "mdns.h"
#include "router.h"
#include "stm32_flash.h"
#include "stm_link.h"

static const char *TAG = "net";
static httpd_handle_t s_srv;
static volatile int s_clients;
static SemaphoreHandle_t s_tx_lock;

#define AP_PASS "gpr-radar"   /* change per unit (printed on the label); WPA2 */

/* ---------------------------------------------------------------- WebSocket */
typedef struct {
    uint8_t *buf;
    uint32_t len;
} ws_job_t;

static void ws_send_work(void *arg)
{
    ws_job_t *j = arg;
    size_t fds = 8;
    int client_fds[8];
    int n = 0;
    if (httpd_get_client_list(s_srv, &fds, client_fds) == ESP_OK) {
        for (size_t i = 0; i < fds; i++) {
            if (httpd_ws_get_fd_info(s_srv, client_fds[i]) != HTTPD_WS_CLIENT_WEBSOCKET)
                continue;
            httpd_ws_frame_t pkt = {.final = true, .type = HTTPD_WS_TYPE_BINARY, .payload = j->buf, .len = j->len};
            httpd_ws_send_frame_async(s_srv, client_fds[i], &pkt);
            n++;
        }
    }
    s_clients = n;
    free(j->buf);
    free(j);
}

int net_ws_clients(void)
{
    return s_clients;
}

void net_ws_broadcast(const uint8_t *f, uint32_t len)
{
    if (!s_srv)
        return;
    ws_job_t *j = malloc(sizeof(*j));
    if (!j)
        return;
    j->buf = malloc(len);
    if (!j->buf) {
        free(j);
        return;
    }
    memcpy(j->buf, f, len);
    j->len = len;
    if (httpd_queue_work(s_srv, ws_send_work, j) != ESP_OK) {
        free(j->buf);
        free(j);
    }
}

static esp_err_t ws_handler(httpd_req_t *req)
{
    if (req->method == HTTP_GET) {
        s_clients++;
        ESP_LOGI(TAG, "app connected (fd %d)", httpd_req_to_sockfd(req));
        return ESP_OK;
    }
    httpd_ws_frame_t pkt = {0};
    pkt.type = HTTPD_WS_TYPE_BINARY;
    esp_err_t r = httpd_ws_recv_frame(req, &pkt, 0);
    if (r != ESP_OK || pkt.len == 0 || pkt.len > GPR_HDR_SIZE + GPR_MAX_PAYLOAD + GPR_CRC_SIZE)
        return r;
    uint8_t *buf = malloc(pkt.len);
    if (!buf)
        return ESP_ERR_NO_MEM;
    pkt.payload = buf;
    r = httpd_ws_recv_frame(req, &pkt, pkt.len);
    if (r == ESP_OK && pkt.type == HTTPD_WS_TYPE_BINARY) {
        /* a WS message carries exactly one gpr frame; verify CRC before routing */
        static gpr_decoder_t d;
        gpr_decoder_init(&d);
        for (size_t i = 0; i < pkt.len; i++)
            if (gpr_decoder_push(&d, buf[i]))
                router_from_app(d.buf, GPR_HDR_SIZE + ((gpr_hdr_t *)d.buf)->len + GPR_CRC_SIZE);
    }
    free(buf);
    return r;
}

/* ---------------------------------------------------------------- HTTP API */
static esp_err_t info_handler(httpd_req_t *req)
{
    char js[256];
    const esp_app_desc_t *d = esp_app_get_description();
    snprintf(js, sizeof(js),
             "{\"device\":\"GPR-1\",\"gateway_fw\":\"%s\",\"proto\":%u,\"ws\":\"/ws\",\"clients\":%d,"
             "\"stm_frames\":%lu}",
             d->version, GPR_PROTO_VERSION, s_clients, (unsigned long)stm_link_frames_rx());
    httpd_resp_set_type(req, "application/json");
    return httpd_resp_sendstr(req, js);
}

static esp_err_t ota_esp_handler(httpd_req_t *req)
{
    const esp_partition_t *p = esp_ota_get_next_update_partition(NULL);
    esp_ota_handle_t h;
    if (!p || esp_ota_begin(p, OTA_WITH_SEQUENTIAL_WRITES, &h) != ESP_OK)
        return httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, "ota begin");
    char buf[2048];
    int remaining = req->content_len;
    while (remaining > 0) {
        int n = httpd_req_recv(req, buf, remaining < (int)sizeof(buf) ? remaining : (int)sizeof(buf));
        if (n == HTTPD_SOCK_ERR_TIMEOUT)
            continue;
        if (n <= 0 || esp_ota_write(h, buf, n) != ESP_OK) {
            esp_ota_abort(h);
            return httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, "ota write");
        }
        remaining -= n;
    }
    if (esp_ota_end(h) != ESP_OK || esp_ota_set_boot_partition(p) != ESP_OK)
        return httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, "ota end");
    httpd_resp_sendstr(req, "{\"ok\":true,\"reboot\":true}");
    vTaskDelay(pdMS_TO_TICKS(500));
    esp_restart();
    return ESP_OK;
}

static esp_err_t ota_stm_handler(httpd_req_t *req)
{
    /* store the STM32 image in the 'stmfw' partition, then program it through the ROM bootloader */
    const esp_partition_t *p = esp_partition_find_first(ESP_PARTITION_TYPE_DATA, (esp_partition_subtype_t)0x40, "stmfw");
    if (!p || req->content_len <= 0 || (size_t)req->content_len > p->size)
        return httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "image size");
    esp_partition_erase_range(p, 0, (req->content_len + 4095) & ~4095);
    char buf[2048];
    int off = 0, remaining = req->content_len;
    while (remaining > 0) {
        int n = httpd_req_recv(req, buf, remaining < (int)sizeof(buf) ? remaining : (int)sizeof(buf));
        if (n == HTTPD_SOCK_ERR_TIMEOUT)
            continue;
        if (n <= 0)
            return httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, "recv");
        esp_partition_write(p, off, buf, n);
        off += n;
        remaining -= n;
    }
    int r = stm32_flash_from_partition(p, (uint32_t)off);
    char js[96];
    snprintf(js, sizeof(js), "{\"ok\":%s,\"bytes\":%d,\"code\":%d}", r == 0 ? "true" : "false", off, r);
    return httpd_resp_sendstr(req, js);
}

static void start_http(void)
{
    httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
    cfg.max_open_sockets = 6;
    cfg.stack_size = 8192;
    cfg.lru_purge_enable = true;
    if (httpd_start(&s_srv, &cfg) != ESP_OK)
        return;
    httpd_uri_t ws = {.uri = "/ws", .method = HTTP_GET, .handler = ws_handler, .is_websocket = true};
    httpd_uri_t info = {.uri = "/api/info", .method = HTTP_GET, .handler = info_handler};
    httpd_uri_t ota_e = {.uri = "/api/ota/esp32", .method = HTTP_POST, .handler = ota_esp_handler};
    httpd_uri_t ota_s = {.uri = "/api/ota/stm32", .method = HTTP_POST, .handler = ota_stm_handler};
    httpd_register_uri_handler(s_srv, &ws);
    httpd_register_uri_handler(s_srv, &info);
    httpd_register_uri_handler(s_srv, &ota_e);
    httpd_register_uri_handler(s_srv, &ota_s);
}

/* ---------------------------------------------------------------- Wi-Fi + mDNS */
void net_init(void)
{
    s_tx_lock = xSemaphoreCreateMutex();
    ESP_ERROR_CHECK(esp_netif_init());
    esp_netif_create_default_wifi_ap();
    wifi_init_config_t wc = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&wc));
    uint8_t mac[6];
    esp_read_mac(mac, ESP_MAC_WIFI_SOFTAP);
    wifi_config_t ap = {0};
    snprintf((char *)ap.ap.ssid, sizeof(ap.ap.ssid), "GPR-1-%02X%02X", mac[4], mac[5]);
    ap.ap.ssid_len = (uint8_t)strlen((char *)ap.ap.ssid);
    strncpy((char *)ap.ap.password, AP_PASS, sizeof(ap.ap.password) - 1);
    ap.ap.channel = 6;
    ap.ap.max_connection = 4;
    ap.ap.authmode = WIFI_AUTH_WPA2_PSK;
    ap.ap.pmf_cfg.required = false;
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_AP));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_AP, &ap));
    ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE)); /* lowest latency for the live stream */
    ESP_ERROR_CHECK(esp_wifi_start());
    ESP_LOGI(TAG, "SoftAP %s up", ap.ap.ssid);

    if (mdns_init() == ESP_OK) {
        mdns_hostname_set("gpr");
        mdns_instance_name_set("GPR-1 ground penetrating radar");
        mdns_service_add(NULL, "_gpr", "_tcp", 80, NULL, 0);
    }
    start_http();
}
