/* SFCW signal processing (hardware independent, float32, suitable for Cortex-M7 FPU and host tests). */
#ifndef GPR_DSP_H
#define GPR_DSP_H

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    float re, im;
} cf32;

#define DSP_IF_SAMPLES_PER_CYCLE 10  /* 200 kHz IF at 2 MS/s */
#define DSP_ADC_MID 32768            /* differential mode, offset binary */
#define DSP_ADC_CLIP 31000           /* |code - mid| above this = clipping */

enum dsp_window { DSP_WIN_RECT = 0, DSP_WIN_HANN = 1, DSP_WIN_BH4 = 2, DSP_WIN_KAISER6 = 3 };

static inline cf32 cf(float r, float i) { cf32 c = {r, i}; return c; }
static inline cf32 cadd(cf32 a, cf32 b) { return cf(a.re + b.re, a.im + b.im); }
static inline cf32 csub(cf32 a, cf32 b) { return cf(a.re - b.re, a.im - b.im); }
static inline cf32 cmul(cf32 a, cf32 b) { return cf(a.re * b.re - a.im * b.im, a.re * b.im + a.im * b.re); }
static inline cf32 cscale(cf32 a, float s) { return cf(a.re * s, a.im * s); }
static inline float cabs2(cf32 a) { return a.re * a.re + a.im * a.im; }
cf32 cdiv(cf32 a, cf32 b);

/* Channel ratio for one step. LO is high-side (f_LO = f_TX + IF), which conjugates the phase of the
 * down-converted signal; the conjugate restores the standard S(f) = e^{-j 2 pi f tau} convention. */
static inline cf32 dsp_ratio(cf32 meas, cf32 ref)
{
    cf32 r = cdiv(meas, ref);
    r.im = -r.im;
    return r;
}

/* Demodulate one step: n dual-ADC words (low 16 bits = ADC1/REF, high 16 = ADC2/MEAS).
 * n must be a multiple of 10. Returns the IF phasors (amplitude scaled to ADC codes) and the peak
 * |code - mid| seen on either channel (for clip / auto-ranging). */
void dsp_demod_step(const uint32_t *words, uint32_t n, cf32 *ref, cf32 *meas, int32_t *peak);

/* Fill bins with valid[i] == 0 (regulatory notches / RFI) by complex Burg AR prediction from the
 * valid spectrum on both sides of each gap (cross-faded); short context falls back to interpolation. */
void dsp_fill_gaps(cf32 *s, const uint8_t *valid, uint16_t n);

/* s = (s - bg) * inv_sys  (either pointer may be NULL) */
void dsp_apply_cal(cf32 *s, const cf32 *bg, const cf32 *inv_sys, uint16_t n);

/* Build 1/H from a measured reference response h (loop-back or metal plate), with regularisation. */
void dsp_make_inverse(const cf32 *h, cf32 *inv, uint16_t n, float reg_rel);

/* In-place radix-2 complex FFT (n power of two). inverse = true computes the unscaled inverse. */
void dsp_fft(cf32 *x, uint32_t n, bool inverse);

/* Synthesise a real time-domain trace from the calibrated spectrum s[0..n-1] at
 * f_start + i*f_step. Output has nfft samples, sample period dt = 1/(nfft*f_step).
 * work must hold nfft cf32. Returns dt in seconds. */
float dsp_time_trace(const cf32 *s, uint16_t n, double f_start_hz, double f_step_hz, uint8_t window,
                     uint32_t nfft, float *out, cf32 *work);

/* Energy of the early-time window (direct coupling + ground reflection), used for lift-off detection
 * and RX auto-ranging. t0/t1 in seconds. */
float dsp_window_energy(const float *trace, uint32_t nfft, float dt, float t0, float t1);

/* RFI: per-bin occupancy from a TX-off sweep (|meas| above threshold, in ADC codes). */
uint16_t dsp_rfi_mask(const cf32 *meas_txoff, uint16_t n, float thresh, uint8_t *mask);

/* Scale floats to int16 with a common scale; returns the scale (value = code * scale). */
float dsp_to_i16(const float *in, uint32_t n, int16_t *out);
float dsp_c_to_i16(const cf32 *in, uint32_t n, int16_t *out_iq);

#endif
