/* SFCW sweep sequencer + trace post-processing. */
#ifndef SWEEP_H
#define SWEEP_H

#include <stdbool.h>
#include <stdint.h>

#include "dsp.h"
#include "freqplan.h"
#include "gpr_protocol.h"

typedef enum { SW_MODE_NORMAL = 0, SW_MODE_RFI, SW_MODE_LOOPBACK, SW_MODE_CAL_AIR, SW_MODE_CAL_PLATE } sw_mode_t;

typedef struct {
    cf32 bg[FP_MAX_STEPS];        /* air shot (direct coupling) to subtract, per channel 0 only */
    cf32 inv_sys[FP_MAX_STEPS];   /* 1 / system response (metal plate) */
    cf32 loop_ref[FP_MAX_STEPS];  /* loop-back at calibration time */
    cf32 loop_now[FP_MAX_STEPS];  /* latest loop-back (drift tracking) */
    uint8_t rfi_mask[FP_MAX_STEPS];
    bool have_bg, have_sys, have_loop_ref, have_loop_now, have_rfi;
    float time_zero_s;
    uint16_t n;                   /* plan size the calibration belongs to */
} sweep_cal_t;

void sweep_init(void);
bool sweep_configure(const gpr_config_t *cfg);   /* validates, clamps to regulatory policy, rebuilds the plan */
const gpr_config_t *sweep_config(void);
void sweep_arm(bool on);                          /* start/stop scanning (sweeps run while SCAN is held) */
bool sweep_request_cal(uint8_t kind);             /* GPR_CAL_* */
void sweep_poll(void);                            /* main loop: post-process finished sweeps, schedule next */
uint8_t sweep_state(void);                        /* gpr_radar_state */
uint16_t sweep_errors(void);
float sweep_rate(void);
uint32_t sweep_count(void);
void sweep_mark(void);                            /* flag the next trace (MARK button / app) */

/* ISR hooks (called from stm32h7xx_it.c / HAL callbacks) */
void sweep_on_settle_done(void);
void sweep_on_capture_done(void);
void sweep_on_trigger_edge(void);

#endif
