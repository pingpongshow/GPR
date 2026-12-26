#include "refclk.h"

#include "board.h"
#include "link.h"
#include "timebase.h"
#include "../radar/frontend.h"
#include "../radar/sweep.h"

#define GATE_MS 10u
#define ETR_PRESC 8u
#define PPM_TOL 100u

static const uint32_t k_valid_hz[] = {10000000u, 25000000u};
static bool s_ext, s_lost, s_out;
static volatile bool s_css;
static uint32_t s_measured;

uint32_t refclk_measure_hz(void)
{
    /* TIM8 counts CLK_IN / 8 on ETR; gate against the TIM2 time base (from the current HSE) */
    __HAL_TIM_SET_COUNTER(&h_tim_clkmon, 0);
    HAL_TIM_Base_Start(&h_tim_clkmon);
    uint64_t t0 = timebase_ticks();
    uint64_t t1 = t0;
    while (t1 - t0 < (uint64_t)GATE_MS * 1000u * TB_TICKS_PER_US)
        t1 = timebase_ticks();
    uint32_t n = __HAL_TIM_GET_COUNTER(&h_tim_clkmon);
    HAL_TIM_Base_Stop(&h_tim_clkmon);
    /* 25 MHz / 8 over 10 ms = 31250 counts: fits the 16-bit counter with margin */
    uint64_t hz = (uint64_t)n * ETR_PRESC * 1000000ull * TB_TICKS_PER_US / (t1 - t0);
    s_measured = (uint32_t)hz;
    return s_measured;
}

static uint32_t snap_valid(uint32_t hz)
{
    for (unsigned i = 0; i < sizeof(k_valid_hz) / sizeof(k_valid_hz[0]); i++) {
        uint32_t f = k_valid_hz[i];
        uint32_t d = hz > f ? hz - f : f - hz;
        /* +-100 ppm plus the +-1 count gate quantisation (256 ppm at 10 MHz) */
        if (d <= f / 1000000u * PPM_TOL + ETR_PRESC * 1000u / GATE_MS * 3u)
            return f;
    }
    return 0;
}

static void retune_frontend(void)
{
    /* the PLL MOD / band-select divider depend on the reference: reprogram everything */
    if (g_fe.powered) {
        fe_power_down();
        fe_power_up();
    }
}

bool refclk_select(bool external)
{
    if (sweep_state() == GPR_RS_SCANNING || sweep_state() == GPR_RS_CAL)
        return false;
    uint32_t f = 25000000u;
    if (external) {
        f = snap_valid(refclk_measure_hz());
        if (!f)
            return false;
    }
    bool ok = board_clock_reconfigure(f, external);
    s_ext = ok && external;
    s_lost = false;
    retune_frontend();
    link_printf("reference: %s %lu Hz%s", s_ext ? "external" : "onboard XO", (unsigned long)board_hse_hz,
                ok ? "" : " (external PLL lock failed)");
    return ok;
}

bool refclk_external(void) { return s_ext; }
uint32_t refclk_hz(void) { return board_hse_hz; }
uint32_t refclk_last_measured_hz(void) { return s_measured; }
bool refclk_lost(void) { return s_lost; }
bool refclk_output(void) { return s_out; }

void refclk_set_output(bool on)
{
    s_out = on;
    HAL_GPIO_WritePin(CLK_OUT_EN_N_PORT, CLK_OUT_EN_N_PIN, on ? GPIO_PIN_RESET : GPIO_PIN_SET);
}

void refclk_on_css(void)
{
    s_css = true;
}

void refclk_poll(void)
{
    if (!s_css)
        return;
    s_css = false;
    /* hardware already switched SYSCLK to HSI: rebuild the clock tree on the onboard XO */
    sweep_arm(false);
    board_clock_reconfigure(25000000u, false);
    s_lost = s_ext;
    s_ext = false;
    retune_frontend();
    link_printf("reference lost: running on the onboard XO");
}
