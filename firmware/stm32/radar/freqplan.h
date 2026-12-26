/* Sweep frequency plan: uniform grid, regulatory exclusions, RFI masking, power caps. */
#ifndef FREQPLAN_H
#define FREQPLAN_H

#include <stdbool.h>
#include <stdint.h>

#define FP_MAX_STEPS 1024
#define FP_GRID_KHZ 200u

typedef struct {
    uint32_t lo_khz, hi_khz;
    const char *name;
} fp_band_t;

typedef struct {
    const char *name;
    int8_t max_conducted_dbm;   /* hard cap on the TX setting */
    uint16_t max_dwell_us;      /* max continuous time on one frequency */
    const fp_band_t *excl;      /* bands where TX is never enabled */
    uint8_t n_excl;
} fp_policy_t;

typedef struct {
    uint32_t f_khz[FP_MAX_STEPS];
    uint8_t tx_ok[FP_MAX_STEPS];     /* 0 = do not transmit (excluded / RFI) -> interpolated */
    uint16_t n;
    uint32_t f_start_khz;
    uint32_t f_step_khz;
    uint16_t n_skipped;
    int8_t tx_dbm_cap;
    uint16_t dwell_cap_us;
} fp_plan_t;

const fp_policy_t *fp_policy(uint8_t region);

/* Build a plan. Start/stop are snapped to the 200 kHz grid; step = (stop-start)/(n-1) snapped to the grid.
 * rfi_mask (optional, n entries, 1 = occupied) removes bins in addition to regulatory exclusions.
 * Returns false for invalid parameters. */
bool fp_build(fp_plan_t *p, uint32_t f_start_khz, uint32_t f_stop_khz, uint16_t n, uint8_t region,
              const uint8_t *rfi_mask);

#endif
