#include "ui.h"

#include <string.h>

#include "board.h"
#include "charger.h"
#include "gauge.h"
#include "gpr_protocol.h"
#include "link.h"
#include "sdlog.h"
#include "../nav/gnss.h"
#include "../radar/frontend.h"
#include "../radar/sweep.h"

static uint32_t s_beep_until;
static uint32_t s_btn_down_ms;
static bool s_btn_prev;
static volatile bool s_mark;
static uint32_t s_last_led;
static uint16_t s_vbat_mv = 7400;
static uint32_t s_trig_release_ms;

static void led(bool r, bool g, bool b)
{
    HAL_GPIO_WritePin(LED_R_PORT, LED_R_PIN, r ? GPIO_PIN_RESET : GPIO_PIN_SET); /* active low */
    HAL_GPIO_WritePin(LED_G_PORT, LED_G_PIN, g ? GPIO_PIN_RESET : GPIO_PIN_SET);
    HAL_GPIO_WritePin(LED_B_PORT, LED_B_PIN, b ? GPIO_PIN_RESET : GPIO_PIN_SET);
}

void ui_tone(uint16_t hz, uint16_t ms)
{
    if (hz < 200)
        hz = 200;
    uint32_t arr = 1000000u / hz - 1u;
    __HAL_TIM_SET_AUTORELOAD(&h_tim_buzz, arr);
    __HAL_TIM_SET_COMPARE(&h_tim_buzz, TIM_CHANNEL_1, arr / 2);
    HAL_TIM_PWM_Start(&h_tim_buzz, TIM_CHANNEL_1);
    s_beep_until = HAL_GetTick() + ms;
}

void ui_beep(uint16_t ms)
{
    ui_tone(4000, ms); /* CMT-8504 resonance ~4 kHz */
}

void ui_init(void)
{
    led(false, false, true);
    ui_beep(60);
}

void ui_on_mark(void)
{
    s_mark = true;
}

uint16_t ui_vbat_mv(void)
{
    return s_vbat_mv;
}

uint8_t ui_soc(void)
{
    if (gauge_present())
        return gauge_soc();
    /* fallback without the gauge: 2S open-circuit approximation, per cell 3.30 V = 0 %, 4.15 V = 100 % */
    int32_t mv = s_vbat_mv / 2;
    int32_t s = (mv - 3300) * 100 / 850;
    return (uint8_t)(s < 0 ? 0 : s > 100 ? 100 : s);
}

static void shutdown(void)
{
    sweep_arm(false);
    fe_power_down();
    sdlog_stop();
    led(false, false, false);
    ui_tone(2000, 150);
    HAL_Delay(200);
    PIN_CLR(PWR_HOLD); /* regulators drop once the button is released */
    for (;;) {
        HAL_Delay(10);
    }
}

void ui_power_action(uint8_t action)
{
    switch (action) {
    case 0:
        shutdown();
        break;
    case 1:
        sweep_arm(false);
        fe_power_down();
        break;
    case 2:
        NVIC_SystemReset();
        break;
    case 3:
        /* the ESP32 drives BOOT0 + NRST for STM32 flashing; nothing to do locally */
        break;
    case 4:
        /* ship mode: the charger opens its BATFET after the SDRV delay (10 s); wake = power button (/QON)
         * or plugging in a charger. Shut the system down cleanly first. */
        charger_ship_mode();
        shutdown();
        break;
    default:
        break;
    }
}

void ui_poll(void)
{
    uint32_t now = HAL_GetTick();
    if (s_beep_until && (int32_t)(now - s_beep_until) >= 0) {
        HAL_TIM_PWM_Stop(&h_tim_buzz, TIM_CHANNEL_1);
        s_beep_until = 0;
    }
    /* power button: long press (2 s) = off */
    bool btn = PIN_READ(PWR_BTN);
    if (btn && !s_btn_prev)
        s_btn_down_ms = now;
    if (btn && s_btn_down_ms && now - s_btn_down_ms > 2000 && now > 5000)
        shutdown();
    s_btn_prev = btn;
    /* MARK button */
    if (s_mark) {
        s_mark = false;
        sweep_mark();
        gpr_mark_t m = {sweep_count(), 0, 0, {0}};
        link_send(GPR_MSG_MARK, &m, sizeof(m));
        ui_beep(40);
    }
    /* deadman: stop sweeping when the trigger is released; warn if released for > 10 s while armed */
    if (!fe_trigger_held()) {
        if (!s_trig_release_ms)
            s_trig_release_ms = now;
    } else {
        s_trig_release_ms = 0;
    }
    /* status LED (4 Hz) */
    if (now - s_last_led >= 250) {
        s_last_led = now;
        bool blink = (now / 250) & 1;
        uint8_t st = sweep_state();
        uint16_t err = sweep_errors();
        if (err & (GPR_ERR_PLLT_UNLOCK | GPR_ERR_PLLL_UNLOCK | GPR_ERR_CHARGER))
            led(blink, false, false);
        else if (st == GPR_RS_SCANNING)
            led(false, true, false);
        else if (st == GPR_RS_ARMED)
            led(false, blink, false);
        else if (st == GPR_RS_CAL || st == GPR_RS_RFI)
            led(blink, false, blink);
        else
            led(false, false, gnss_fix() >= 6 ? true : blink && gnss_fix() >= 3);
        s_vbat_mv = charger_vbat_mv();
        if (s_vbat_mv && s_vbat_mv < 6200 && blink)
            ui_tone(2500, 30); /* low battery chirp */
    }
}
