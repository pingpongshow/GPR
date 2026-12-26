/* ADF4351 register computation. Bit fields per ADF4351 datasheet Rev. A, Figures 24-29. */
#include "adf4351.h"

uint32_t adf4351_mod(uint32_t ref_hz)
{
    return ref_hz / ADF_GRID_HZ;
}

uint32_t adf4351_bs_div(uint32_t ref_hz)
{
    return (ref_hz + ADF_BS_CLK_MAX_HZ - 1) / ADF_BS_CLK_MAX_HZ;  /* round up: clock <= 500 kHz */
}

bool adf4351_compute(uint64_t f_out_hz, const adf_cfg_t *cfg, adf_regs_t *g)
{
    uint32_t ref = cfg->ref_hz ? cfg->ref_hz : ADF_REF_DEFAULT_HZ;
    uint32_t mod = adf4351_mod(ref);
    uint32_t bs = adf4351_bs_div(ref);
    if (f_out_hz < ADF_OUT_MIN_HZ || f_out_hz > ADF_OUT_MAX_HZ)
        return false;
    if (ref % ADF_GRID_HZ || mod < 2 || mod > 4095 || bs > 255)
        return false;
    /* choose output divider so the VCO runs in 2.2 - 4.4 GHz */
    uint8_t d = 0;
    while (d < 6 && (f_out_hz << d) < ADF_VCO_MIN_HZ)
        d++;
    uint64_t f_vco = f_out_hz << d;
    if (f_vco < ADF_VCO_MIN_HZ || f_vco > ADF_VCO_MAX_HZ)
        return false;
    /* N = f_vco / f_pfd, fundamental feedback */
    const uint64_t step = ADF_GRID_HZ;                     /* 200 kHz at the VCO */
    uint64_t n_steps = (f_vco + step / 2) / step;          /* round to grid */
    uint32_t int_val = (uint32_t)(n_steps / mod);
    uint32_t frac = (uint32_t)(n_steps % mod);
    bool p89 = f_vco > 3600000000ull;
    if (int_val < (p89 ? 75u : 23u) || int_val > 65535u)
        return false;

    g->int_val = (uint16_t)int_val;
    g->frac = (uint16_t)frac;
    g->div_log2 = d;
    g->prescaler_89 = p89;
    g->f_vco_hz = n_steps * step;
    g->f_out_hz = g->f_vco_hz >> d;

    /* R0: INT[30:15] FRAC[14:3] */
    g->r[0] = ((uint32_t)int_val << 15) | (frac << 3) | 0u;
    /* R1: prescaler[27], phase=1 [26:15], MOD[14:3] */
    g->r[1] = ((p89 ? 1u : 0u) << 27) | (1u << 15) | (mod << 3) | 1u;
    /* R2: low-noise mode, MUXOUT=110 (digital LD), no doubler/RDIV2, R=1, double buffer on,
     *     CP current, LDF=0/LDP=0 (frac-N), PD polarity positive */
    g->r[2] = (6u << 26) | (1u << 14) | (1u << 13) | ((uint32_t)(cfg->cp_current_code & 0xF) << 9) | (1u << 6) | 2u;
    /* R3: band-select clock high mode, ABP 6 ns, charge cancel off, CSR off, clock divider 150 (unused) */
    g->r[3] = (1u << 23) | (150u << 3) | 3u;
    /* R4: fundamental feedback, divider, band-select div, MTLD, aux select=divided, aux enable/power,
     *     RF enable, output power */
    g->r[4] = (1u << 23) | ((uint32_t)d << 20) | (bs << 12) |
              ((cfg->mute_till_lock ? 1u : 0u) << 10) | (0u << 9) | ((cfg->aux_enable ? 1u : 0u) << 8) |
              ((uint32_t)(cfg->aux_power & 3) << 6) | (1u << 5) | ((uint32_t)(cfg->main_power & 3) << 3) | 4u;
    /* R5: LD pin = digital lock detect (01), reserved bits 20:19 = 11 */
    g->r[5] = (1u << 22) | (3u << 19) | 5u;
    return true;
}

uint8_t adf4351_dirty(const adf_regs_t *prev, const adf_regs_t *next)
{
    uint8_t m = 1u; /* R0 always (starts band select + loads double-buffered fields) */
    for (int i = 1; i < 6; i++)
        if (!prev || prev->r[i] != next->r[i])
            m |= (uint8_t)(1u << i);
    return m;
}
