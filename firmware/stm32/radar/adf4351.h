/* ADF4351 register computation (hardware independent) and bus helpers. */
#ifndef ADF4351_H
#define ADF4351_H

#include <stdbool.h>
#include <stdint.h>

#define ADF_REF_DEFAULT_HZ 25000000u /* onboard XO; an external 10 MHz reference is also supported */
#define ADF_GRID_HZ 200000u      /* VCO resolution: MOD = f_PFD / 200 kHz (125 at 25 MHz, 50 at 10 MHz) */
#define ADF_BS_CLK_MAX_HZ 500000u /* band-select clock limit (high mode) */
#define ADF_VCO_MIN_HZ 2200000000ull
#define ADF_VCO_MAX_HZ 4400000000ull
#define ADF_OUT_MIN_HZ 34375000ull
#define ADF_OUT_MAX_HZ 4400000000ull

typedef enum { ADF_PWR_M4 = 0, ADF_PWR_M1 = 1, ADF_PWR_P2 = 2, ADF_PWR_P5 = 3 } adf_power_t;

typedef struct {
    adf_power_t main_power;      /* RFOUTA level */
    adf_power_t aux_power;       /* RFOUTB level */
    bool aux_enable;             /* RFOUTB = divided output (same divider as A) */
    uint8_t cp_current_code;     /* 0..15, 7 = 2.5 mA @ RSET 5.1k (2.7 mA @ 4.7k) */
    bool mute_till_lock;
    uint32_t ref_hz;             /* REFIN = f_PFD (R = 1, no doubler); 0 = ADF_REF_DEFAULT_HZ. Must be a
                                    multiple of 200 kHz and 10-250 MHz */
} adf_cfg_t;

/* MOD and band-select divider for a reference (exposed for tests) */
uint32_t adf4351_mod(uint32_t ref_hz);
uint32_t adf4351_bs_div(uint32_t ref_hz);

typedef struct {
    uint32_t r[6];               /* R0..R5 */
    uint16_t int_val;
    uint16_t frac;
    uint8_t div_log2;            /* 0..6 -> /1 .. /64 */
    bool prescaler_89;
    uint64_t f_vco_hz;
    uint64_t f_out_hz;           /* exact synthesized frequency */
} adf_regs_t;

/* Compute all six registers for f_out (Hz). Returns false if out of range.
 * f_out is rounded to the nearest synthesizable frequency; the exact value is in regs->f_out_hz. */
bool adf4351_compute(uint64_t f_out_hz, const adf_cfg_t *cfg, adf_regs_t *regs);

/* Which registers must be rewritten to move from 'prev' to 'next' (bit i = Ri). R0 is always written last. */
uint8_t adf4351_dirty(const adf_regs_t *prev, const adf_regs_t *next);

#endif
