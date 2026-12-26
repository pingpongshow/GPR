#include "dsp.h"

#include <math.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

/* cos/sin of 2*pi*k/10 */
static const float k_cos10[10] = {1.0f, 0.809016994f, 0.309016994f, -0.309016994f, -0.809016994f,
                                  -1.0f, -0.809016994f, -0.309016994f, 0.309016994f, 0.809016994f};
static const float k_sin10[10] = {0.0f, 0.587785252f, 0.951056516f, 0.951056516f, 0.587785252f,
                                  0.0f, -0.587785252f, -0.951056516f, -0.951056516f, -0.587785252f};

cf32 cdiv(cf32 a, cf32 b)
{
    float d = cabs2(b);
    if (d < 1e-30f)
        return cf(0, 0);
    return cf((a.re * b.re + a.im * b.im) / d, (a.im * b.re - a.re * b.im) / d);
}

void dsp_demod_step(const uint32_t *w, uint32_t n, cf32 *ref, cf32 *meas, int32_t *peak)
{
    float ri = 0, rq = 0, mi = 0, mq = 0;
    int32_t pk = 0;
    uint32_t k = 0;
    for (uint32_t i = 0; i < n; i++) {
        int32_t a = (int32_t)(w[i] & 0xFFFFu) - DSP_ADC_MID;
        int32_t b = (int32_t)(w[i] >> 16) - DSP_ADC_MID;
        int32_t aa = a < 0 ? -a : a, bb = b < 0 ? -b : b;
        if (aa > pk)
            pk = aa;
        if (bb > pk)
            pk = bb;
        float c = k_cos10[k], s = k_sin10[k];
        ri += (float)a * c;
        rq -= (float)a * s;
        mi += (float)b * c;
        mq -= (float)b * s;
        if (++k == 10)
            k = 0;
    }
    float g = 2.0f / (float)n; /* amplitude in ADC codes */
    *ref = cf(ri * g, rq * g);
    *meas = cf(mi * g, mq * g);
    if (peak)
        *peak = pk;
}

/* Complex Burg AR estimation: returns order p coefficients a[1..p] (a[0] = 1) of x[0..n-1]. */
static int burg(const cf32 *x, int n, int p, cf32 *a)
{
    static cf32 f[256], b[256], an[33];
    if (n > 256)
        n = 256; /* caller passes at most 256 samples */
    if (p > 32)
        p = 32;
    if (p >= n)
        p = n - 1;
    if (p < 1)
        return 0;
    for (int i = 0; i < n; i++)
        f[i] = b[i] = x[i];
    for (int i = 0; i <= p; i++)
        a[i] = cf(0, 0);
    a[0] = cf(1, 0);
    for (int m = 1; m <= p; m++) {
        cf32 num = cf(0, 0);
        float den = 0;
        for (int k = m; k < n; k++) {
            cf32 bc = cf(b[k - 1].re, -b[k - 1].im);
            num = cadd(num, cmul(f[k], bc));
            den += cabs2(f[k]) + cabs2(b[k - 1]);
        }
        if (den <= 1e-30f)
            return m - 1;
        cf32 km = cscale(num, -2.0f / den);
        for (int i = 0; i <= m; i++) {
            cf32 ac = cf(a[m - i].re, -a[m - i].im);
            an[i] = cadd(a[i], cmul(km, ac));
        }
        for (int i = 0; i <= m; i++)
            a[i] = an[i];
        for (int k = n - 1; k >= m; k--) {
            cf32 fk = f[k], bk = b[k - 1];
            f[k] = cadd(fk, cmul(km, bk));
            b[k] = cadd(bk, cmul(cf(km.re, -km.im), fk));
        }
    }
    return p;
}

/* Predict 'cnt' samples forward from history h[0..n-1] (most recent last) using AR coefficients. */
static void ar_predict(const cf32 *h, int n, const cf32 *a, int p, cf32 *out, int cnt)
{
    static cf32 buf[256 + 1024];
    int m = n < 256 ? n : 256;
    for (int i = 0; i < m; i++)
        buf[i] = h[n - m + i];
    for (int j = 0; j < cnt; j++) {
        cf32 acc = cf(0, 0);
        for (int i = 1; i <= p; i++)
            acc = csub(acc, cmul(a[i], buf[m + j - i]));
        buf[m + j] = acc;
        out[j] = acc;
    }
}

void dsp_fill_gaps(cf32 *s, const uint8_t *valid, uint16_t n)
{
    static cf32 seg[256], fwd[1024], bwd[1024], coef[33];
    int i = 0;
    int any = 0;
    for (int k = 0; k < (int)n; k++)
        any |= valid[k];
    if (!any) {
        for (int k = 0; k < (int)n; k++)
            s[k] = cf(0, 0);
        return;
    }
    while (i < (int)n) {
        if (valid[i]) {
            i++;
            continue;
        }
        int g0 = i;
        while (i < (int)n && !valid[i])
            i++;
        int g1 = i; /* gap = [g0, g1) */
        int len = g1 - g0;
        /* contiguous valid segments either side */
        int l0 = g0;
        while (l0 > 0 && valid[l0 - 1] && g0 - l0 < 256)
            l0--;
        int r1 = g1;
        while (r1 < (int)n && valid[r1] && r1 - g1 < 256)
            r1++;
        int nl = g0 - l0, nr = r1 - g1;
        int have_f = 0, have_b = 0;
        if (nl >= 8) {
            int p = nl / 3 < 16 ? nl / 3 : 16;
            p = burg(s + l0, nl, p, coef);
            if (p > 0) {
                ar_predict(s + l0, nl, coef, p, fwd, len);
                have_f = 1;
            }
        }
        if (nr >= 8) {
            for (int k = 0; k < nr; k++) /* time-reverse + conjugate -> forward prediction */
                seg[k] = cf(s[r1 - 1 - k].re, -s[r1 - 1 - k].im);
            int p = nr / 3 < 16 ? nr / 3 : 16;
            p = burg(seg, nr, p, coef);
            if (p > 0) {
                ar_predict(seg, nr, coef, p, bwd, len);
                for (int k = 0; k < len; k++) /* bwd[k] predicts s[g1-1-k] */
                    bwd[k] = cf(bwd[k].re, -bwd[k].im);
                have_b = 1;
            }
        }
        for (int k = 0; k < len; k++) {
            cf32 v;
            if (have_f && have_b) {
                float w = (float)(k + 1) / (float)(len + 1);
                v = cadd(cscale(fwd[k], 1.0f - w), cscale(bwd[len - 1 - k], w));
            } else if (have_f) {
                v = fwd[k];
            } else if (have_b) {
                v = bwd[len - 1 - k];
            } else {
                /* short segments: linear interpolation of the neighbours */
                cf32 a = g0 > 0 ? s[g0 - 1] : (g1 < (int)n ? s[g1] : cf(0, 0));
                cf32 b = g1 < (int)n ? s[g1] : a;
                float w = (float)(k + 1) / (float)(len + 1);
                v = cadd(cscale(a, 1.0f - w), cscale(b, w));
            }
            s[g0 + k] = v;
        }
    }
}

void dsp_apply_cal(cf32 *s, const cf32 *bg, const cf32 *inv_sys, uint16_t n)
{
    for (uint16_t i = 0; i < n; i++) {
        cf32 v = s[i];
        if (bg)
            v = csub(v, bg[i]);
        if (inv_sys)
            v = cmul(v, inv_sys[i]);
        s[i] = v;
    }
}

void dsp_make_inverse(const cf32 *h, cf32 *inv, uint16_t n, float reg_rel)
{
    float mx = 0;
    for (uint16_t i = 0; i < n; i++)
        if (cabs2(h[i]) > mx)
            mx = cabs2(h[i]);
    float eps = mx * reg_rel * reg_rel;
    for (uint16_t i = 0; i < n; i++) {
        float d = cabs2(h[i]) + eps; /* Wiener-style: conj(h) / (|h|^2 + eps) */
        inv[i] = d > 0 ? cf(h[i].re / d, -h[i].im / d) : cf(0, 0);
    }
}

void dsp_fft(cf32 *x, uint32_t n, bool inverse)
{
    /* bit reversal */
    for (uint32_t i = 1, j = 0; i < n; i++) {
        uint32_t bit = n >> 1;
        for (; j & bit; bit >>= 1)
            j ^= bit;
        j ^= bit;
        if (i < j) {
            cf32 t = x[i];
            x[i] = x[j];
            x[j] = t;
        }
    }
    for (uint32_t len = 2; len <= n; len <<= 1) {
        double ang = 2.0 * M_PI / (double)len * (inverse ? 1.0 : -1.0);
        cf32 wl = cf((float)cos(ang), (float)sin(ang));
        for (uint32_t i = 0; i < n; i += len) {
            cf32 w = cf(1, 0);
            for (uint32_t k = 0; k < len / 2; k++) {
                cf32 u = x[i + k];
                cf32 v = cmul(x[i + k + len / 2], w);
                x[i + k] = cadd(u, v);
                x[i + k + len / 2] = csub(u, v);
                w = cmul(w, wl);
            }
        }
    }
}

static float window_coef(uint8_t win, uint16_t i, uint16_t n)
{
    if (n < 2)
        return 1.0f;
    double x = (double)i / (double)(n - 1);
    switch (win) {
    case DSP_WIN_HANN:
        return (float)(0.5 - 0.5 * cos(2 * M_PI * x));
    case DSP_WIN_BH4:
        return (float)(0.35875 - 0.48829 * cos(2 * M_PI * x) + 0.14128 * cos(4 * M_PI * x) -
                       0.01168 * cos(6 * M_PI * x));
    case DSP_WIN_KAISER6: {
        /* Kaiser beta = 6 via series expansion of I0 */
        double beta = 6.0, r = 2.0 * x - 1.0, arg = beta * sqrt(1.0 - r * r);
        double i0a = 1, t = 1, i0b = 1, tb = 1;
        for (int k = 1; k < 25; k++) {
            t *= (arg / (2.0 * k)) * (arg / (2.0 * k));
            i0a += t;
            tb *= (beta / (2.0 * k)) * (beta / (2.0 * k));
            i0b += tb;
        }
        return (float)(i0a / i0b);
    }
    default:
        return 1.0f;
    }
}

float dsp_time_trace(const cf32 *s, uint16_t n, double f_start_hz, double f_step_hz, uint8_t window,
                     uint32_t nfft, float *out, cf32 *work)
{
    /* The radix-2 kernel below is only valid for a power-of-two length. Clamping to n was wrong:
     * a legal config (n_steps 300, time_samples 256) produced a 300-point "FFT" whose bit reversal
     * and butterfly stages are both incorrect, and the resulting trace put a 6 ns target at 19 ns
     * in a frame that looked entirely self-consistent. Round up instead. */
    uint32_t pow2 = 1;
    while (pow2 < n)
        pow2 <<= 1;
    if (nfft < pow2)
        nfft = pow2;
    float wsum = 0;
    for (uint32_t i = 0; i < nfft; i++)
        work[i] = cf(0, 0);
    for (uint16_t i = 0; i < n; i++) {
        float w = window_coef(window, i, n);
        wsum += w;
        work[i] = cscale(s[i], w);
    }
    dsp_fft(work, nfft, true); /* x[k] = sum S_i e^{+j 2 pi i k / nfft} */
    double dt = 1.0 / ((double)nfft * f_step_hz);
    float norm = wsum > 0 ? 2.0f / wsum : 1.0f;
    for (uint32_t k = 0; k < nfft; k++) {
        /* shift the baseband response up to the true band: multiply by e^{j 2 pi f_start t} */
        double ph = 2.0 * M_PI * f_start_hz * dt * (double)k;
        ph -= 2.0 * M_PI * floor(ph / (2.0 * M_PI));
        cf32 c = cf((float)cos(ph), (float)sin(ph));
        out[k] = cmul(work[k], c).re * norm;
    }
    return (float)dt;
}

float dsp_window_energy(const float *tr, uint32_t nfft, float dt, float t0, float t1)
{
    uint32_t a = (uint32_t)(t0 / dt), b = (uint32_t)(t1 / dt);
    if (b > nfft)
        b = nfft;
    float e = 0;
    for (uint32_t k = a; k < b; k++)
        e += tr[k] * tr[k];
    return e;
}

uint16_t dsp_rfi_mask(const cf32 *m, uint16_t n, float thresh, uint8_t *mask)
{
    uint16_t c = 0;
    float t2 = thresh * thresh;
    for (uint16_t i = 0; i < n; i++) {
        mask[i] = cabs2(m[i]) > t2;
        c += mask[i];
    }
    return c;
}

float dsp_to_i16(const float *in, uint32_t n, int16_t *out)
{
    float mx = 1e-20f;
    for (uint32_t i = 0; i < n; i++)
        if (fabsf(in[i]) > mx)
            mx = fabsf(in[i]);
    float sc = mx / 32767.0f;
    for (uint32_t i = 0; i < n; i++)
        out[i] = (int16_t)lrintf(in[i] / sc);
    return sc;
}

float dsp_c_to_i16(const cf32 *in, uint32_t n, int16_t *out)
{
    float mx = 1e-20f;
    for (uint32_t i = 0; i < n; i++) {
        if (fabsf(in[i].re) > mx)
            mx = fabsf(in[i].re);
        if (fabsf(in[i].im) > mx)
            mx = fabsf(in[i].im);
    }
    float sc = mx / 32767.0f;
    for (uint32_t i = 0; i < n; i++) {
        out[2 * i] = (int16_t)lrintf(in[i].re / sc);
        out[2 * i + 1] = (int16_t)lrintf(in[i].im / sc);
    }
    return sc;
}
