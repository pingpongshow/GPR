#include "cmd.h"

#include <string.h>

#include "board.h"
#include "expansion.h"
#include "gauge.h"
#include "pdsink.h"
#include "xmem.h"
#include "gpr_protocol.h"
#include "link.h"
#include "pod.h"
#include "sdlog.h"
#include "ui.h"
#include "../nav/navtask.h"
#include "../radar/sweep.h"

static uint16_t s_esp_fw;

static void ack(uint8_t type, uint16_t seq, uint8_t code)
{
    gpr_ack_t a = {type, code, seq};
    link_send(GPR_MSG_ACK, &a, sizeof(a));
}

void cmd_send_hello(void)
{
    gpr_hello_t h;
    memset(&h, 0, sizeof(h));
    h.proto_version = GPR_PROTO_VERSION;
    h.board_rev = BOARD_REV;
    h.fw_stm32 = (FW_VERSION_MAJOR << 8) | FW_VERSION_MINOR;
    h.fw_esp32 = s_esp_fw;
    h.serial = board_uid_hash();
    h.capabilities = GPR_CAP_RTK | GPR_CAP_IMU | GPR_CAP_WHEEL | GPR_CAP_SD | GPR_CAP_DUAL_TX | GPR_CAP_DUAL_RX |
                     GPR_CAP_LOOPBACK | GPR_CAP_EXPANSION | GPR_CAP_EXT_REF;
    if (xmem_jedec_id())
        h.capabilities |= GPR_CAP_XMEM;
    if (gauge_present())
        h.capabilities |= GPR_CAP_FUEL_GAUGE;
    if (pdsink_present())
        h.capabilities |= GPR_CAP_USB_PD;
    strncpy(h.name, "GPR-1", sizeof(h.name) - 1);
    link_send(GPR_MSG_HELLO, &h, sizeof(h));
}

void cmd_handle(uint8_t type, uint16_t seq, const uint8_t *p, uint16_t len)
{
    switch (type) {
    case GPR_MSG_PING:
        ack(type, seq, 0);
        cmd_send_hello();
        break;
    case GPR_CMD_SET_CONFIG:
        if (len < sizeof(gpr_config_t)) {
            ack(type, seq, 2);
            break;
        }
        {
            gpr_config_t c;
            memcpy(&c, p, sizeof(c));
            bool ok = sweep_configure(&c);
            ack(type, seq, ok ? 0 : 2);
            if (ok) /* echo the effective (policy-clamped) configuration */
                link_send(GPR_CMD_GET_CONFIG, sweep_config(), sizeof(gpr_config_t));
        }
        break;
    case GPR_CMD_GET_CONFIG:
        link_send(GPR_CMD_GET_CONFIG, sweep_config(), sizeof(gpr_config_t));
        break;
    case GPR_CMD_START:
        sweep_arm(true);
        ack(type, seq, 0);
        break;
    case GPR_CMD_STOP:
        sweep_arm(false);
        ack(type, seq, 0);
        break;
    case GPR_CMD_CALIBRATE:
        ack(type, seq, (len >= 1 && sweep_request_cal(p[0])) ? 0 : 2);
        break;
    case GPR_CMD_POWER:
        if (len >= 1) {
            ack(type, seq, 0);
            ui_power_action(p[0]);
        }
        break;
    case GPR_CMD_LOG:
        if (len >= 1) {
            const gpr_log_cmd_t *l = (const gpr_log_cmd_t *)p;
            bool ok = l->start ? sdlog_start(len > 1 ? l->name : "") : (sdlog_stop(), true);
            ack(type, seq, ok ? 0 : 3);
        }
        break;
    case GPR_CMD_SET_NAV:
        if (len >= sizeof(gpr_nav_cfg_t)) {
            gpr_nav_cfg_t c;
            memcpy(&c, p, sizeof(c));
            navtask_set_cfg(&c);
            ack(type, seq, 0);
        }
        break;
    case GPR_CMD_POD_WRITE:
        ack(type, seq, pod_write(p, len) ? 0 : 3);
        break;
    case GPR_CMD_EXPANSION:
        if (len >= sizeof(gpr_exp_cfg_t)) {
            gpr_exp_cfg_t c;
            memcpy(&c, p, sizeof(c));
            ack(type, seq, exp_configure(&c) ? 0 : 3);
        } else if (len == 0) {
            exp_send_status();          /* empty payload = status request */
            ack(type, seq, 0);
        } else {
            ack(type, seq, 2);
        }
        break;
    case GPR_CMD_BEEP:
        ui_beep(len >= 2 ? (uint16_t)(p[0] | p[1] << 8) : 100);
        ack(type, seq, 0);
        break;
    case GPR_INT_ESP_STATUS:
        if (len >= 2)
            s_esp_fw = (uint16_t)(p[0] | p[1] << 8);
        break;
    default:
        ack(type, seq, 2);
        break;
    }
}
