/* GPR-1 radar controller firmware - STM32H723ZGT6.
 *
 * Super-loop + interrupt architecture:
 *   ISR level  : sweep sequencer (TIM7 settle -> ADC DMA capture -> demodulate -> retune), PPS capture,
 *                sensor data-ready flags, SCAN deadman edge, ESP32 SPI completion.
 *   main loop  : trace post-processing + streaming, navigation fusion, GNSS parsing, link, SD logging, UI.
 */
#include "board.h"
#include "gpr_protocol.h"
#include "../../app/charger.h"
#include "../../app/cmd.h"
#include "../../app/expansion.h"
#include "../../app/gauge.h"
#include "../../app/link.h"
#include "../../app/pdsink.h"
#include "../../app/pod.h"
#include "../../app/refclk.h"
#include "../../app/sdlog.h"
#include "../../app/timebase.h"
#include "../../app/ui.h"
#include "../../nav/gnss.h"
#include "../../nav/navtask.h"
#include "../../radar/frontend.h"
#include "../../radar/sweep.h"

static void send_status(void)
{
    gpr_status_t s = {0};
    s.uptime_ms = HAL_GetTick();
    s.vbat_mv = ui_vbat_mv();
    s.ibat_ma = charger_ibat_ma();
    s.soc_pct = ui_soc();
    s.charge_state = charger_state();
    s.radar_state = sweep_state();
    s.deadman = fe_trigger_held();
    s.gnss_fix = gnss_fix();
    s.gnss_sats = gnss_pvt()->num_sv;
    s.pod_present = pod_info() != 0;
    s.errors = sweep_errors();
    if (!navtask_imu_ok())
        s.errors |= GPR_ERR_IMU;
    if (!charger_present())
        s.errors |= GPR_ERR_CHARGER;
    if (!link_esp_connected())
        s.errors |= GPR_ERR_LINK;
    s.errors |= exp_errors();
    s.trace_rate_x10 = (uint16_t)(sweep_rate() * 10.0f);
    s.traces_total = sweep_count();
    s.sd_free_mb = sdlog_free_mb();
    link_send(GPR_MSG_STATUS, &s, sizeof(s));
}

static void send_power_info(void)
{
    gpr_power_info_t p = {0};
    charger_fill_power_info(&p);
    gauge_fill_power_info(&p);
    p.pd_mv = pdsink_contract_mv();
    p.pd_ma = pdsink_contract_ma();
    link_send(GPR_MSG_POWER_INFO, &p, sizeof(p));
}

int main(void)
{
    board_init();
    ui_init();
    link_init();
    charger_init();
    pdsink_init();
    gauge_init();
    exp_init();
    navtask_init();
    gnss_init();
    sdlog_init();
    pod_probe();
    sweep_init();
    cmd_send_hello();
    link_printf("GPR-1 fw %d.%d ready", FW_VERSION_MAJOR, FW_VERSION_MINOR);

    uint32_t last_status = 0, last_power = 0;
    board_watchdog_init();
    for (;;) {
        board_watchdog_kick();
        sweep_poll();
        navtask_poll();
        gnss_poll();
        link_poll();
        sdlog_poll();
        charger_poll();
        pdsink_poll();
        gauge_poll();
        refclk_poll();
        pod_poll();
        ui_poll();
        uint32_t now = HAL_GetTick();
        if (now - last_status >= 500) {
            last_status = now;
            send_status();
        }
        if (now - last_power >= 1000) {
            last_power = now;
            send_power_info();
        }
    }
}
