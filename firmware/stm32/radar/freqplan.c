#include "freqplan.h"

/* Exclusion bands (kHz). Sources: FCC DA 25-645 conditions (ILS glideslope, aeronautical 960+),
 * 47 CFR 15.509(e) GNSS bands, ETSI EN 302 066 RNSS protection. Conservative superset. */
static const fp_band_t k_excl_fcc[] = {
    {328600, 335400, "ILS glideslope"},
    {960000, 1215000, "Aeronautical DME/TACAN, GNSS L5/E5"},
    {1215000, 1240000, "GNSS L2"},
    {1559000, 1610000, "GNSS L1/E1/B1"},
};
static const fp_band_t k_excl_etsi[] = {
    {328600, 335400, "ILS glideslope"},
    {1164000, 1300000, "RNSS L5/E5/L2/E6"},
    {1559000, 1610000, "RNSS L1/E1"},
};

static const fp_policy_t k_policies[] = {
    {"FCC", -10, 58, k_excl_fcc, sizeof(k_excl_fcc) / sizeof(k_excl_fcc[0])},
    {"ETSI", -10, 100, k_excl_etsi, sizeof(k_excl_etsi) / sizeof(k_excl_etsi[0])},
    {"LAB", 14, 1000, 0, 0}, /* shielded / cabled bench use only */
};

const fp_policy_t *fp_policy(uint8_t region)
{
    if (region >= sizeof(k_policies) / sizeof(k_policies[0]))
        region = 0;
    return &k_policies[region];
}

static uint32_t snap(uint32_t khz)
{
    return ((khz + FP_GRID_KHZ / 2) / FP_GRID_KHZ) * FP_GRID_KHZ;
}

bool fp_build(fp_plan_t *p, uint32_t f_start_khz, uint32_t f_stop_khz, uint16_t n, uint8_t region,
              const uint8_t *rfi_mask)
{
    if (n < 2 || n > FP_MAX_STEPS || f_stop_khz <= f_start_khz)
        return false;
    f_start_khz = snap(f_start_khz);
    uint32_t step = snap((f_stop_khz - f_start_khz) / (uint32_t)(n - 1));
    if (step < FP_GRID_KHZ)
        step = FP_GRID_KHZ;
    if (f_start_khz < 35000 || f_start_khz + step * (uint32_t)(n - 1) > 4400000)
        return false;
    const fp_policy_t *pol = fp_policy(region);
    p->n = n;
    p->f_start_khz = f_start_khz;
    p->f_step_khz = step;
    p->n_skipped = 0;
    p->tx_dbm_cap = pol->max_conducted_dbm;
    p->dwell_cap_us = pol->max_dwell_us;
    for (uint16_t i = 0; i < n; i++) {
        uint32_t f = f_start_khz + step * i;
        uint8_t ok = 1;
        for (uint8_t b = 0; b < pol->n_excl; b++)
            if (f >= pol->excl[b].lo_khz && f <= pol->excl[b].hi_khz)
                ok = 0;
        if (rfi_mask && rfi_mask[i])
            ok = 0;
        p->f_khz[i] = f;
        p->tx_ok[i] = ok;
        p->n_skipped += !ok;
    }
    return true;
}
