#include "sweep.h"

#include <math.h>
#include <string.h>

#include "board.h"
#include "frontend.h"
#include "../app/expansion.h"
#include "../app/link.h"
#include "../app/timebase.h"
#include "../nav/gnss.h"
#include "../nav/navtask.h"

#define MAX_SAMPLES 1024
#define NFFT_METRIC 512

enum { ST_IDLE = 0, ST_SETTLE, ST_CAPTURE };

DMA_BUF static uint32_t s_adc[MAX_SAMPLES];

static struct {
    gpr_config_t cfg;
    fp_plan_t plan;
    sweep_cal_t cal;
    /* acquisition (ISR side) */
    cf32 acq[2][FP_MAX_STEPS];
    uint8_t acq_valid[2][FP_MAX_STEPS];
    volatile uint8_t buf;             /* buffer being filled */
    volatile uint16_t step;
    volatile uint8_t state;
    volatile bool done;
    volatile uint8_t done_buf;
    volatile int32_t peak;
    volatile bool unlock;
    uint16_t nsamp;
    sw_mode_t mode, done_mode;
    uint8_t chan, done_chan;
    /* scheduling */
    bool armed;
    uint8_t chans[5], n_chans, chan_i;
    uint64_t t_start_tick, done_t_start_tick;
    int32_t wheel_start, done_wheel, last_trig_wheel;
    uint32_t last_start_ms;
    uint8_t pending_cal;              /* 0xFF none */
    /* post-processing */
    cf32 stack[FP_MAX_STEPS];
    uint8_t stack_n;
    uint32_t trace_idx;
    uint32_t last_loop_idx;   /* trace_idx when the periodic loop-back last ran (B2) */
    uint16_t errors;
    bool mark_next;
    float liftoff_base;
    uint16_t liftoff_n;
    bool lifted;
    uint8_t rx_att_auto;
    uint32_t rate_t0_ms, rate_count;
    float rate;
} S;

FAST_RAM static cf32 s_work[4096];   /* DTCM scratch */
FAST_RAM static float s_trace[4096];
static uint8_t s_frame[GPR_HDR_SIZE + GPR_MAX_PAYLOAD + GPR_CRC_SIZE];
static uint8_t s_payload[GPR_MAX_PAYLOAD];

/* ---------------------------------------------------------------- config */
static const gpr_config_t k_default = {
    .f_start_khz = 100000, .f_stop_khz = 2600000, .n_steps = 256, .dwell_samples = 120, .settle_us = 60,
    .tx_power_dbm = -10, .rx_att_halfdb = 0xFF, .channels = GPR_CH_TA_RA, .stacks = 1,
    .trigger = GPR_TRIG_TIME, .out_fmt = GPR_FMT_TIME_I16, .trace_spacing_mm = 20, .trace_period_ms = 0,
    .region = GPR_REGION_FCC, .window = DSP_WIN_HANN, .time_samples = 1024, .rfi_avoid = 1, .liftoff_mute = 1,
    .log_sd = 1,
};

void sweep_init(void)
{
    memset(&S, 0, sizeof(S));
    S.pending_cal = 0xFF;
    sweep_configure(&k_default);
}

const gpr_config_t *sweep_config(void)
{
    return &S.cfg;
}

bool sweep_configure(const gpr_config_t *in)
{
    gpr_config_t c = *in;
    if (c.n_steps < 16 || c.n_steps > FP_MAX_STEPS)
        return false;
    c.dwell_samples = (uint16_t)((c.dwell_samples / 10u) * 10u); /* whole IF cycles */
    if (c.dwell_samples < 30)
        c.dwell_samples = 30;
    if (c.dwell_samples > MAX_SAMPLES)
        c.dwell_samples = MAX_SAMPLES;
    if (c.settle_us < 20)
        c.settle_us = 20;
    if (c.stacks == 0)
        c.stacks = 1;
    if (c.time_samples < 256 || c.time_samples > 4096 || (c.time_samples & (c.time_samples - 1)))
        c.time_samples = 1024;
    if (!(c.channels & 0x0F))
        c.channels = GPR_CH_TA_RA;
    fp_plan_t p;
    if (!fp_build(&p, c.f_start_khz, c.f_stop_khz, c.n_steps, c.region, (c.rfi_avoid && S.cal.have_rfi) ? S.cal.rfi_mask : NULL))
        return false;
    /* regulatory clamps: conducted power and time on one frequency (settle after lock + dwell) */
    if (c.tx_power_dbm > p.tx_dbm_cap)
        c.tx_power_dbm = p.tx_dbm_cap;
    uint32_t dwell_us = c.dwell_samples / 2u;
    if (dwell_us + 20u > p.dwell_cap_us) {
        uint32_t allowed = p.dwell_cap_us > 35u ? p.dwell_cap_us - 20u : 15u;
        c.dwell_samples = (uint16_t)((allowed * 2u / 10u) * 10u);
        if (c.dwell_samples < 30)
            c.dwell_samples = 30;
        S.errors |= GPR_ERR_REGULATORY; /* informational: dwell reduced by policy */
    }
    bool running = S.armed;
    S.armed = false;
    /* Bounded: an unbounded wait here took the whole super-loop down with the sweep engine if a
     * capture ever failed to complete. 50 ms is far longer than the longest legal step. */
    uint32_t t0 = HAL_GetTick();
    while (S.state != ST_IDLE) {
        if (HAL_GetTick() - t0 > 50u) {
            S.state = ST_IDLE;                 /* abandon the stuck sweep rather than hang */
            S.errors |= GPR_ERR_ADC_OVR;
            break;
        }
    }
    S.cfg = c;
    S.plan = p;
    S.nsamp = c.dwell_samples;
    S.n_chans = 0;
    for (uint8_t b = 0; b < 4; b++)
        if (c.channels & (1u << b))
            S.chans[S.n_chans++] = (uint8_t)(1u << b);
    S.chan_i = 0;
    S.stack_n = 0;
    if (S.cal.n != p.n) { /* calibration belongs to another plan */
        S.cal.have_bg = S.cal.have_sys = S.cal.have_loop_ref = S.cal.have_loop_now = false;
        S.cal.n = p.n;
    }
    S.rx_att_auto = 0;
    if (g_fe.powered) {
        fe_set_tx_power(c.tx_power_dbm);
        fe_set_rx_att(c.rx_att_halfdb == 0xFF ? S.rx_att_auto : c.rx_att_halfdb);
    }
    S.armed = running;
    return true;
}

/* ---------------------------------------------------------------- acquisition (ISR driven) */
static void settle_start(uint16_t us)
{
    __HAL_TIM_SET_AUTORELOAD(&h_tim_settle, us);
    __HAL_TIM_SET_COUNTER(&h_tim_settle, 0);
    __HAL_TIM_CLEAR_FLAG(&h_tim_settle, TIM_FLAG_UPDATE);
    HAL_TIM_Base_Start_IT(&h_tim_settle);
}

static void step_start(void)
{
    /* skip bins where TX is not allowed (regulatory / RFI) - interpolated later */
    while (S.step < S.plan.n && !S.plan.tx_ok[S.step] && S.mode != SW_MODE_RFI) {
        S.acq_valid[S.buf][S.step] = 0;
        S.step++;
    }
    if (S.step >= S.plan.n) {
        fe_tx_enable(false);
        S.done_buf = S.buf;
        S.done_mode = S.mode;
        S.done_chan = S.chan;
        S.done_t_start_tick = S.t_start_tick;
        S.done_wheel = S.wheel_start;
        S.buf ^= 1;
        S.state = ST_IDLE;
        S.done = true;
        return;
    }
    fe_tune((uint64_t)S.plan.f_khz[S.step] * 1000ull);
    S.state = ST_SETTLE;
    settle_start(S.cfg.settle_us);
}

void sweep_on_settle_done(void)
{
    HAL_TIM_Base_Stop_IT(&h_tim_settle);
    gnss_extint_end();                         /* end of the per-sweep time-mark pulse */
    if (S.state != ST_SETTLE)
        return;
    if (!fe_locked())
        S.unlock = true;
    S.state = ST_CAPTURE;
    if (HAL_ADCEx_MultiModeStart_DMA(&h_adc1, s_adc, S.nsamp) != HAL_OK) {
        /* No DMA completion will ever arrive, so ST_CAPTURE would never be left and sweep_poll()
         * would return early forever. Fault out instead and let the host see it. */
        S.state = ST_IDLE;
        S.armed = false;
        S.errors |= GPR_ERR_ADC_OVR;
        return;
    }
    __HAL_TIM_SET_COUNTER(&h_tim_adc, 0);
    HAL_TIM_Base_Start(&h_tim_adc);
}

void sweep_on_capture_done(void)
{
    HAL_TIM_Base_Stop(&h_tim_adc);
    HAL_ADCEx_MultiModeStop_DMA(&h_adc1);
    if (S.state != ST_CAPTURE)
        return;
    cf32 ref, meas;
    int32_t pk;
    dsp_demod_step(s_adc, S.nsamp, &ref, &meas, &pk);
    if (pk > S.peak)
        S.peak = pk;
    S.acq[S.buf][S.step] = (S.mode == SW_MODE_RFI) ? meas : dsp_ratio(meas, ref);
    S.acq_valid[S.buf][S.step] = 1;
    S.step++;
    if (S.mode != SW_MODE_RFI && !fe_trigger_held()) {
        /* deadman released mid-sweep: abort (hardware already muted RF) */
        fe_tx_enable(false);
        S.state = ST_IDLE;
        return;
    }
    step_start();
}

void sweep_on_trigger_edge(void)
{
    if (!fe_trigger_held())
        fe_tx_enable(false); /* immediate, in addition to the hardware gate */
}

static bool sweep_begin(sw_mode_t mode, uint8_t chan)
{
    if (S.state != ST_IDLE || !g_fe.powered)
        return false;
    S.mode = mode;
    S.chan = chan;
    fe_set_channel(mode == SW_MODE_LOOPBACK ? GPR_CH_LOOPBACK : chan);
    S.step = 0;
    S.peak = 0;
    S.unlock = false;
    S.t_start_tick = timebase_ticks();
    S.wheel_start = navtask_wheel_counts();
    gnss_extint_begin(); /* time-mark pulse to the ZED-F9P; TIM-TM2 returns its GNSS time */
    if (mode == SW_MODE_NORMAL)
        exp_sync_out_pulse(); /* array master: followers start on this edge */
    if (mode == SW_MODE_RFI) {
        fe_tx_enable(false);
    } else {
        if (!fe_trigger_held())
            return false;
        fe_tx_enable(true);
    }
    step_start();
    return true;
}

/* ---------------------------------------------------------------- control */
void sweep_arm(bool on)
{
    S.armed = on;
    if (on) {
        fe_power_up();
        fe_set_tx_power(S.cfg.tx_power_dbm);
        fe_set_rx_att(S.cfg.rx_att_halfdb == 0xFF ? S.rx_att_auto : S.cfg.rx_att_halfdb);
        S.last_trig_wheel = navtask_wheel_counts();
        S.liftoff_n = 0;
        S.lifted = false;
    } else {
        fe_tx_enable(false);
    }
}

bool sweep_request_cal(uint8_t kind)
{
    if (kind > GPR_CAL_RX_AUTO)
        return false;
    S.pending_cal = kind;
    return true;
}

void sweep_mark(void)
{
    S.mark_next = true;
}

uint8_t sweep_state(void)
{
    if (S.pending_cal != 0xFF || S.mode == SW_MODE_LOOPBACK)
        return GPR_RS_CAL;
    if (S.mode == SW_MODE_RFI && S.state != ST_IDLE)
        return GPR_RS_RFI;
    if (!S.armed)
        return GPR_RS_IDLE;
    return fe_trigger_held() ? GPR_RS_SCANNING : GPR_RS_ARMED;
}

uint16_t sweep_errors(void) { return S.errors; }
float sweep_rate(void) { return S.rate; }
uint32_t sweep_count(void) { return S.trace_idx; }

/* ---------------------------------------------------------------- post-processing */
static void emit_trace(const cf32 *spec, uint8_t chan, uint16_t flags)
{
    gpr_trace_hdr_t *h = (gpr_trace_hdr_t *)s_payload;
    uint8_t *data = s_payload + sizeof(gpr_trace_hdr_t);
    uint16_t n = S.plan.n;
    memset(h, 0, sizeof(*h));
    h->trace_idx = S.trace_idx++;
    h->t_local_us = (uint32_t)(S.done_t_start_tick / TB_TICKS_PER_US);
    h->t_gnss_ns = gnss_ticks_to_gnss_ns(S.done_t_start_tick);
    h->wheel_counts = S.done_wheel;
    h->channel = chan;
    h->out_fmt = S.cfg.out_fmt;
    h->f_start_khz = S.plan.f_start_khz;
    h->f_step_khz = S.plan.f_step_khz;
    h->flags = flags;
    h->tx_att_halfdb = g_fe.tx_att_halfdb;
    h->rx_att_halfdb = g_fe.rx_att_halfdb;
    h->nav_seq = navtask_seq();
    uint32_t bytes;
    if (S.cfg.out_fmt == GPR_FMT_SPECTRUM_CI16) {
        h->n = n;
        h->scale = dsp_c_to_i16(spec, n, (int16_t *)data);
        bytes = 4u * n;
    } else if (S.cfg.out_fmt == GPR_FMT_SPECTRUM_CF32 && 8u * n + sizeof(*h) <= GPR_MAX_PAYLOAD) {
        h->n = n;
        h->scale = 1.0f;
        memcpy(data, spec, 8u * n);
        bytes = 8u * n;
    } else {
        uint32_t nfft = S.cfg.time_samples;
        dsp_time_trace(spec, n, S.plan.f_start_khz * 1e3, S.plan.f_step_khz * 1e3, S.cfg.window, nfft, s_trace, s_work);
        h->out_fmt = GPR_FMT_TIME_I16;
        h->n = (uint16_t)nfft;
        h->scale = dsp_to_i16(s_trace, nfft, (int16_t *)data);
        bytes = 2u * nfft;
    }
    uint32_t len = gpr_frame_encode(s_frame, sizeof(s_frame), GPR_MSG_TRACE, 0, (uint16_t)h->trace_idx, s_payload,
                                    (uint16_t)(sizeof(*h) + bytes));
    if (len) {
        link_send_raw(s_frame, len);
        if (S.cfg.log_sd)
            link_log_raw(s_frame, len);
    }
}

static void auto_range(int32_t peak)
{
    if (S.cfg.rx_att_halfdb != 0xFF)
        return;
    uint8_t a = S.rx_att_auto;
    if (peak > (int32_t)(0.85f * 32767) && a < 63)
        a = (uint8_t)(a + 12 > 63 ? 63 : a + 12);           /* +6 dB */
    else if (peak < (int32_t)(0.2f * 32767) && a > 0)
        a = (uint8_t)(a >= 6 ? a - 6 : 0);                    /* -3 dB */
    if (a != S.rx_att_auto) {
        S.rx_att_auto = a;
        fe_set_rx_att(a);
    }
}

/* lift-off: energy of the ground reflection window relative to the in-contact baseline */
static bool liftoff_check(const cf32 *spec)
{
    float dt = dsp_time_trace(spec, S.plan.n, S.plan.f_start_khz * 1e3, S.plan.f_step_khz * 1e3, DSP_WIN_HANN,
                              NFFT_METRIC, s_trace, s_work);
    float t0 = S.cal.time_zero_s;
    float e = dsp_window_energy(s_trace, NFFT_METRIC, dt, t0 + 0.3e-9f, t0 + 3.0e-9f);
    if (S.liftoff_n < 16) { /* learn the baseline at the start of a scan */
        S.liftoff_base = S.liftoff_n ? 0.9f * S.liftoff_base + 0.1f * e : e;
        S.liftoff_n++;
        return false;
    }
    bool lifted = e < 0.1f * S.liftoff_base; /* ground reflection gone: > 10 dB drop */
    if (!lifted)
        S.liftoff_base = 0.98f * S.liftoff_base + 0.02f * e;
    return lifted;
}

static void finish_cal(uint8_t kind, const cf32 *spec, const uint8_t *valid)
{
    gpr_cal_result_t r = {0};
    uint16_t n = S.plan.n;
    r.kind = kind;
    r.n = n;
    r.rx_att_halfdb = g_fe.rx_att_halfdb;
    switch (kind) {
    case GPR_CAL_LOOPBACK:
        memcpy(S.cal.loop_now, spec, sizeof(cf32) * n);
        if (!S.cal.have_loop_ref) {
            memcpy(S.cal.loop_ref, spec, sizeof(cf32) * n);
            S.cal.have_loop_ref = true;
        }
        S.cal.have_loop_now = true;
        {
            float dt = dsp_time_trace(spec, n, S.plan.f_start_khz * 1e3, S.plan.f_step_khz * 1e3, DSP_WIN_HANN,
                                      NFFT_METRIC, s_trace, s_work);
            uint32_t k = 0;
            for (uint32_t i = 0; i < NFFT_METRIC / 2; i++)
                if (fabsf(s_trace[i]) > fabsf(s_trace[k]))
                    k = i;
            r.time_zero_ns = k * dt * 1e9f;
        }
        break;
    case GPR_CAL_AIR:
        memcpy(S.cal.bg, spec, sizeof(cf32) * n);
        S.cal.have_bg = true;
        break;
    case GPR_CAL_PLATE:
        dsp_make_inverse(spec, S.cal.inv_sys, n, 1e-2f);
        S.cal.have_sys = true;
        break;
    case GPR_CAL_RFI: {
        float noise = 0;
        uint16_t cnt = 0;
        for (uint16_t i = 0; i < n; i++)
            if (valid[i]) {
                noise += sqrtf(cabs2(spec[i]));
                cnt++;
            }
        noise = cnt ? noise / cnt : 1.0f;
        uint16_t occupied = dsp_rfi_mask(spec, n, 4.0f * noise, S.cal.rfi_mask); /* > 12 dB over mean */
        S.cal.have_rfi = true;
        r.direct_wave_dbfs = (float)occupied;
        uint8_t mask_payload[FP_MAX_STEPS + 2];
        mask_payload[0] = (uint8_t)n;
        mask_payload[1] = (uint8_t)(n >> 8);
        memcpy(mask_payload + 2, S.cal.rfi_mask, n);
        link_send(GPR_MSG_RFI_MAP, mask_payload, (uint16_t)(n + 2));
        sweep_configure(&S.cfg); /* rebuild plan with the new mask */
        break;
    }
    default:
        break;
    }
    if (kind == GPR_CAL_LOOPBACK)
        S.cal.time_zero_s = r.time_zero_ns * 1e-9f;
    link_send(GPR_MSG_CAL_RESULT, &r, sizeof(r));
}

void sweep_poll(void)
{
    uint32_t now = HAL_GetTick();
    if (S.done) {
        S.done = false;
        uint8_t b = S.done_buf;
        cf32 *spec = S.acq[b];
        uint8_t *valid = S.acq_valid[b];
        uint16_t n = S.plan.n;
        uint16_t flags = 0;
        if (S.unlock) {
            flags |= GPR_TF_PLL_UNLOCK;
            S.errors |= GPR_ERR_PLLT_UNLOCK;
        }
        if (S.peak > DSP_ADC_CLIP) {
            flags |= GPR_TF_CLIPPED;
            S.errors |= GPR_ERR_CLIP;
        }
        auto_range(S.peak);
        if (S.done_mode == SW_MODE_RFI) {
            finish_cal(GPR_CAL_RFI, spec, valid);
        } else {
            uint8_t skipped = 0;
            for (uint16_t i = 0; i < n; i++)
                skipped |= !valid[i];
            if (skipped) {
                dsp_fill_gaps(spec, valid, n);
                flags |= GPR_TF_RFI_SKIPPED;
            }
            if (S.done_mode == SW_MODE_LOOPBACK) {
                finish_cal(GPR_CAL_LOOPBACK, spec, valid);
            } else if (S.done_mode == SW_MODE_CAL_AIR) {
                finish_cal(GPR_CAL_AIR, spec, valid);
            } else if (S.done_mode == SW_MODE_CAL_PLATE) {
                finish_cal(GPR_CAL_PLATE, spec, valid);
            } else {
                /* coherent stacking */
                if (S.cfg.stacks > 1) {
                    for (uint16_t i = 0; i < n; i++)
                        S.stack[i] = S.stack_n ? cadd(S.stack[i], spec[i]) : spec[i];
                    if (++S.stack_n < S.cfg.stacks)
                        goto schedule;
                    for (uint16_t i = 0; i < n; i++)
                        spec[i] = cscale(S.stack[i], 1.0f / S.stack_n);
                    S.stack_n = 0;
                }
                /* drift correction from the internal loop-back, then air/plate calibration */
                if (S.cal.have_loop_ref && S.cal.have_loop_now)
                    for (uint16_t i = 0; i < n; i++)
                        spec[i] = cmul(spec[i], cdiv(S.cal.loop_ref[i], S.cal.loop_now[i]));
                dsp_apply_cal(spec, S.cal.have_bg ? S.cal.bg : NULL, S.cal.have_sys ? S.cal.inv_sys : NULL, n);
                if (S.cal.have_bg || S.cal.have_sys)
                    flags |= GPR_TF_CALIBRATED;
                if (S.cfg.liftoff_mute) {
                    bool lifted = liftoff_check(spec);
                    if (lifted != S.lifted) {
                        S.lifted = lifted;
                        /* probe at minimum power while lifted; restore on contact */
                        if (lifted)
                            fe_set_tx_att(63);
                        else
                            fe_set_tx_power(S.cfg.tx_power_dbm);
                    }
                    if (lifted) {
                        flags |= GPR_TF_LIFTOFF;
                        S.errors |= GPR_ERR_LIFTOFF;
                    } else {
                        S.errors &= (uint16_t)~GPR_ERR_LIFTOFF;
                    }
                }
                if (S.mark_next) {
                    flags |= GPR_TF_MARK;
                    S.mark_next = false;
                }
                emit_trace(spec, S.done_chan, flags);
                S.rate_count++;
            }
        }
    }
schedule:
    if (now - S.rate_t0_ms >= 1000) {
        S.rate = S.rate_count * 1000.0f / (float)(now - S.rate_t0_ms);
        S.rate_count = 0;
        S.rate_t0_ms = now;
    }
    if (S.state != ST_IDLE || S.done)
        return;
    /* calibrations requested by the app */
    if (S.pending_cal != 0xFF) {
        uint8_t k = S.pending_cal;
        if (!g_fe.powered)
            fe_power_up();
        bool ok = false;
        if (k == GPR_CAL_RFI)
            ok = sweep_begin(SW_MODE_RFI, S.chans[0]);
        else if (k == GPR_CAL_LOOPBACK)
            ok = sweep_begin(SW_MODE_LOOPBACK, S.chans[0]);
        else if (k == GPR_CAL_AIR)
            ok = sweep_begin(SW_MODE_CAL_AIR, S.chans[0]);
        else if (k == GPR_CAL_PLATE)
            ok = sweep_begin(SW_MODE_CAL_PLATE, S.chans[0]);
        else if (k == GPR_CAL_RX_AUTO) {
            S.rx_att_auto = 0;
            ok = true;
        }
        if (ok)
            S.pending_cal = 0xFF;
        return;
    }
    if (!S.armed || !fe_trigger_held())
        return;
    /* Periodic loop-back (every 64 traces) keeps the drift reference fresh. This has to be edge
     * triggered on trace_idx: the loop-back path finishes in finish_cal() and never reaches
     * emit_trace(), so trace_idx does not advance across it. Testing the level would re-enter the
     * loop-back forever and the instrument would stop producing traces. */
    if (S.cal.have_loop_ref && (uint32_t)(S.trace_idx - S.last_loop_idx) >= 64u && S.chan_i == 0) {
        S.last_loop_idx = S.trace_idx;
        sweep_begin(SW_MODE_LOOPBACK, S.chans[0]);
        return;
    }
    bool go = false;
    if (S.cfg.trigger == GPR_TRIG_TIME) {
        go = (now - S.last_start_ms) >= S.cfg.trace_period_ms;
    } else if (S.cfg.trigger == GPR_TRIG_SYNC_IN) {
        go = exp_take_sync_in();
    } else if (S.cfg.trigger == GPR_TRIG_WHEEL) {
        int32_t w = navtask_wheel_counts();
        int32_t need = (int32_t)(S.cfg.trace_spacing_mm * navtask_wheel_counts_per_m() / 1000.0f);
        if (need < 1)
            need = 1;
        if (w - S.last_trig_wheel >= need || S.last_trig_wheel - w >= need) {
            go = true;
            S.last_trig_wheel = w;
        }
    }
    if (go) {
        uint8_t ch = S.chans[S.chan_i];
        if (sweep_begin(SW_MODE_NORMAL, ch)) {
            S.last_start_ms = now;
            S.chan_i = (uint8_t)((S.chan_i + 1) % S.n_chans);
        }
    }
}
