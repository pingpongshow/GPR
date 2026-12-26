/* Host unit tests for the hardware-independent radar/nav/protocol code.
 * Build & run:  make -C firmware/stm32/tests            (clang or gcc) */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../../common/gpr_protocol.h"
#include "../nav/ekf.h"
#include "../nav/ubx.h"
#include "../radar/adf4351.h"
#include "../radar/dsp.h"
#include "../radar/freqplan.h"

static int g_fail, g_pass;
#define CHECK(c, ...)                                                                                              \
    do {                                                                                                           \
        if (c) {                                                                                                   \
            g_pass++;                                                                                              \
        } else {                                                                                                   \
            g_fail++;                                                                                              \
            printf("FAIL %s:%d: ", __FILE__, __LINE__);                                                            \
            printf(__VA_ARGS__);                                                                                   \
            printf("\n");                                                                                          \
        }                                                                                                          \
    } while (0)

static double urand(void) { return (double)rand() / RAND_MAX; }
static double grand(void)
{
    double u = urand() + 1e-12, v = urand();
    return sqrt(-2 * log(u)) * cos(2 * M_PI * v);
}

/* ------------------------------------------------------------------ ADF4351 */
static void test_adf4351(void)
{
    adf_cfg_t cfg = {ADF_PWR_P5, ADF_PWR_M4, true, 7, true, 0};
    adf_regs_t r;
    CHECK(adf4351_compute(2000000000ull, &cfg, &r), "2 GHz computes");
    CHECK(r.div_log2 == 1 && r.int_val == 160 && r.frac == 0, "2 GHz: /2, INT 160, FRAC 0 (got d=%u int=%u frac=%u)",
          r.div_log2, r.int_val, r.frac);
    CHECK(r.r[0] == 0x00500000u, "R0 for 2 GHz = 0x00500000 (got 0x%08X)", r.r[0]);
    CHECK(r.prescaler_89, "VCO 4 GHz needs 8/9 prescaler");
    CHECK(r.r[5] == 0x00580005u, "R5 = 0x00580005 (got 0x%08X)", r.r[5]);
    CHECK((r.r[1] & 7) == 1 && (r.r[2] & 7) == 2 && (r.r[3] & 7) == 3 && (r.r[4] & 7) == 4, "control bits");
    CHECK(((r.r[1] >> 3) & 0xFFF) == 125 && adf4351_mod(25000000u) == 125, "MOD field 125 at 25 MHz");
    CHECK(((r.r[4] >> 12) & 0xFF) == 50, "band-select divider 50 at 25 MHz (500 kHz)");
    /* every 200 kHz grid point from 35 MHz to 4.4 GHz must be exact, LO = TX + 200 kHz too */
    int bad = 0;
    for (uint64_t f = 35000000ull; f <= 4400000000ull - 200000ull; f += 7400000ull) {
        adf_regs_t a, b;
        if (!adf4351_compute(f, &cfg, &a) || !adf4351_compute(f + 200000ull, &cfg, &b) || a.f_out_hz != f ||
            b.f_out_hz != f + 200000ull || b.f_out_hz - a.f_out_hz != 200000ull)
            bad++;
    }
    CHECK(bad == 0, "grid frequencies exact with exact 200 kHz IF (%d bad)", bad);
    CHECK(adf4351_compute(50000000ull, &cfg, &r) && r.div_log2 == 6, "50 MHz uses /64 (got /%u)", 1u << r.div_log2);
    CHECK(!adf4351_compute(20000000ull, &cfg, &r), "20 MHz rejected");
    adf_regs_t r2;
    adf4351_compute(1000000000ull, &cfg, &r);
    adf4351_compute(1011600000ull, &cfg, &r2);
    CHECK(adf4351_dirty(&r, &r2) == 0x01, "small step touches only R0 (mask 0x%02X)", adf4351_dirty(&r, &r2));

    /* external 10 MHz reference: MOD 50, band select 20 (500 kHz), same 200 kHz grid */
    adf_cfg_t c10 = cfg;
    c10.ref_hz = 10000000u;
    CHECK(adf4351_compute(2000000000ull, &c10, &r) && r.int_val == 400 && r.frac == 0,
          "10 MHz ref: 2 GHz -> INT 400 FRAC 0 (got %u/%u)", r.int_val, r.frac);
    CHECK(((r.r[1] >> 3) & 0xFFF) == 50 && ((r.r[4] >> 12) & 0xFF) == 20, "10 MHz ref: MOD 50, BS div 20");
    bad = 0;
    for (uint64_t f = 35000000ull; f <= 4400000000ull - 200000ull; f += 7400000ull) {
        adf_regs_t a, b;
        if (!adf4351_compute(f, &c10, &a) || !adf4351_compute(f + 200000ull, &c10, &b) || a.f_out_hz != f ||
            b.f_out_hz - a.f_out_hz != 200000ull)
            bad++;
    }
    CHECK(bad == 0, "10 MHz ref: grid exact with a 200 kHz IF (%d bad)", bad);
    adf4351_compute(1000000000ull, &cfg, &r);
    adf4351_compute(1000000000ull, &c10, &r2);
    CHECK(adf4351_dirty(&r, &r2) & 0x12, "reference change rewrites R1 (MOD) and R4 (band select)");
    c10.ref_hz = 10100000u;
    CHECK(!adf4351_compute(1000000000ull, &c10, &r), "reference off the 200 kHz grid rejected");
}

/* ------------------------------------------------------------------ frequency plan */
static void test_freqplan(void)
{
    fp_plan_t p;
    CHECK(fp_build(&p, 50000, 3000000, 256, GPR_REGION_FCC, NULL), "FCC plan builds");
    CHECK(p.f_start_khz == 50000 && p.f_step_khz % 200 == 0, "grid snapped (step %u kHz)", p.f_step_khz);
    int in_gnss = 0;
    for (int i = 0; i < p.n; i++)
        if (p.tx_ok[i] && p.f_khz[i] >= 1559000 && p.f_khz[i] <= 1610000)
            in_gnss++;
    CHECK(in_gnss == 0 && p.n_skipped > 0, "GNSS L1 excluded, %u bins skipped", p.n_skipped);
    CHECK(p.tx_dbm_cap == -10, "FCC power cap");
    CHECK(fp_build(&p, 50000, 3000000, 256, GPR_REGION_LAB, NULL) && p.n_skipped == 0, "LAB: no exclusions");
    CHECK(!fp_build(&p, 10000, 3000000, 256, 0, NULL), "below 35 MHz rejected");
}

/* ------------------------------------------------------------------ full SFCW chain */
#define NSTEP 256
#define NSAMP 128
static void simulate_sweep(const fp_plan_t *p, const double *tau, const double *amp, int ntgt, double noise,
                           cf32 *spec)
{
    static uint32_t words[NSAMP];
    for (int i = 0; i < p->n; i++) {
        double f = p->f_khz[i] * 1e3;
        double phi_t = 2 * M_PI * urand(), phi_l = 2 * M_PI * urand(); /* random relock phases */
        double ref_amp = 9000, ref_ph = phi_l - phi_t + 0.3;           /* REF path */
        for (int n = 0; n < NSAMP; n++) {
            double wt = 2 * M_PI * n / 10.0;
            double r = ref_amp * cos(wt + ref_ph);
            double m = 0;
            for (int k = 0; k < ntgt; k++) /* MEAS: delayed copy, high-side LO flips the sign of 2 pi f tau */
                m += amp[k] * cos(wt + phi_l - phi_t + 0.3 + 2 * M_PI * f * tau[k]);
            r += noise * grand();
            m += noise * grand();
            uint32_t a = (uint32_t)lround(DSP_ADC_MID + r), b = (uint32_t)lround(DSP_ADC_MID + m);
            words[n] = (b << 16) | (a & 0xFFFF);
        }
        cf32 ref, meas;
        int32_t pk;
        dsp_demod_step(words, NSAMP, &ref, &meas, &pk);
        spec[i] = dsp_ratio(meas, ref);
    }
}

static void test_sfcw_chain(void)
{
    fp_plan_t p;
    fp_build(&p, 100000, 2650000, NSTEP, GPR_REGION_FCC, NULL);
    static cf32 spec[NSTEP], work[4096];
    static float tr[4096];
    double tau[2] = {6.0e-9, 21.5e-9}, amp[2] = {4000, 800};
    simulate_sweep(&p, tau, amp, 2, 30.0, spec);
    dsp_fill_gaps(spec, p.tx_ok, p.n);
    float dt = dsp_time_trace(spec, p.n, p.f_start_khz * 1e3, p.f_step_khz * 1e3, DSP_WIN_HANN, 4096, tr, work);
    /* find the two strongest separated peaks */
    int k1 = 0;
    for (int k = 0; k < 4096; k++)
        if (tr[k] > tr[k1])
            k1 = k;
    int k2 = -1; /* strongest local maximum in the first half of the unambiguous window, away from k1 */
    for (int k = 1; k < 2048; k++)
        if (abs(k - k1) > (int)(2e-9 / dt) && tr[k] > tr[k - 1] && tr[k] >= tr[k + 1] && (k2 < 0 || tr[k] > tr[k2]))
            k2 = k;
    double t1 = k1 * dt, t2 = k2 * dt;
    CHECK(fabs(t1 - tau[0]) < 0.1e-9, "strong target at %.2f ns (expected %.2f)", t1 * 1e9, tau[0] * 1e9);
    CHECK(fabs(t2 - tau[1]) < 0.1e-9, "weak target at %.2f ns (expected %.2f)", t2 * 1e9, tau[1] * 1e9);
    double ratio_db = 20 * log10(tr[k1] / tr[k2]);
    CHECK(fabs(ratio_db - 20 * log10(amp[0] / amp[1])) < 1.5, "relative amplitude %.1f dB (expected %.1f)", ratio_db,
          20 * log10(amp[0] / amp[1]));
    printf("  SFCW sim: dt=%.1f ps, peaks at %.3f / %.3f ns, %u bins interpolated (regulatory)\n", dt * 1e12,
           t1 * 1e9, t2 * 1e9, p.n_skipped);

    /* calibration: dividing by a loop-back response removes a system transfer function */
    static cf32 sys[NSTEP], inv[NSTEP], meas2[NSTEP];
    for (int i = 0; i < NSTEP; i++) {
        double f = p.f_khz[i] * 1e3;
        sys[i] = cf((float)cos(-2 * M_PI * f * 2.0e-9) * (0.5f + i / 512.0f),
                    (float)sin(-2 * M_PI * f * 2.0e-9) * (0.5f + i / 512.0f));
        meas2[i] = cmul(spec[i], sys[i]);
    }
    dsp_make_inverse(sys, inv, NSTEP, 1e-3f);
    dsp_apply_cal(meas2, NULL, inv, NSTEP);
    float err = 0;
    for (int i = 0; i < NSTEP; i++)
        err += cabs2(csub(meas2[i], spec[i])) / (cabs2(spec[i]) + 1e-12f);
    CHECK(err / NSTEP < 1e-4, "system-response deconvolution (rel err %.2e)", err / NSTEP);
}

static void test_demod_accuracy(void)
{
    uint32_t w[200];
    double A = 12345, ph = 1.1;
    for (int n = 0; n < 200; n++) {
        double x = A * cos(2 * M_PI * n / 10 + ph);
        double y = 0.5 * A * cos(2 * M_PI * n / 10 + ph - 0.7) + 700 * cos(2 * M_PI * n / 5); /* 2nd harmonic */
        w[n] = ((uint32_t)lround(32768 + y) << 16) | (uint32_t)lround(32768 + x + 50); /* +DC offset */
    }
    cf32 r, m;
    int32_t pk;
    dsp_demod_step(w, 200, &r, &m, &pk);
    CHECK(fabs(sqrt(cabs2(r)) - A) < 1.0 && fabs(atan2(r.im, r.re) - ph) < 1e-4, "REF amplitude/phase");
    cf32 q = cdiv(m, r);
    CHECK(fabs(sqrt(cabs2(q)) - 0.5) < 1e-4 && fabs(atan2(q.im, q.re) + 0.7) < 1e-4,
          "harmonic + DC rejected, ratio 0.5 @ -0.7 rad");
}

static void test_fill_gaps(void)
{
    /* two complex exponentials, 30-bin notch in the middle: AR prediction must reconstruct it */
    cf32 s[120], ref[120];
    uint8_t v[120];
    for (int i = 0; i < 120; i++) {
        ref[i] = cadd(cf((float)cos(0.37 * i), (float)sin(0.37 * i)), cscale(cf((float)cos(-1.3 * i), (float)sin(-1.3 * i)), 0.3f));
        s[i] = ref[i];
        v[i] = !(i >= 50 && i < 80);
    }
    for (int i = 50; i < 80; i++)
        s[i] = cf(0, 0);
    dsp_fill_gaps(s, v, 120);
    float err = 0, pw = 0;
    for (int i = 50; i < 80; i++) {
        err += cabs2(csub(s[i], ref[i]));
        pw += cabs2(ref[i]);
    }
    CHECK(err / pw < 1e-3, "AR gap fill of a 30-bin notch (rel err %.2e)", err / pw);
    uint8_t v2[120];
    for (int i = 0; i < 120; i++)
        v2[i] = i < 110;
    dsp_fill_gaps(s, v2, 120);
    CHECK(cabs2(csub(s[115], ref[115])) < 1e-2, "trailing gap extrapolated");
}

/* ------------------------------------------------------------------ protocol */
/* Regression for B8: a legal config can ask for an IFFT shorter than the step count. The radix-2
 * kernel is only valid for a power-of-two length, and clamping nfft to n instead of rounding up
 * put a 6 ns target at 19 ns in a frame that looked entirely self-consistent - nothing downstream
 * could have caught it. */
static void test_ifft_length_not_power_of_two(void)
{
    enum { N = 300, NFFT_REQ = 256, NFFT = 512 };
    static cf32 spec[N], work[NFFT];
    static float tr[NFFT];
    const double f_start = 100e6, f_step = 9.8e6, tau = 6.0e-9;
    for (int i = 0; i < N; i++) {           /* one ideal target: S(f) = exp(-j 2 pi f tau) */
        double ph = -2.0 * M_PI * (f_start + i * f_step) * tau;
        spec[i].re = (float)cos(ph);
        spec[i].im = (float)sin(ph);
    }
    float dt = dsp_time_trace(spec, N, f_start, f_step, DSP_WIN_HANN, NFFT_REQ, tr, work);
    int pk = 0;
    for (int k = 1; k < NFFT; k++)
        if (tr[k] > tr[pk])
            pk = k;
    double t = pk * dt;
    CHECK(fabs(t - tau) < 2.0 * dt, "IFFT rounds up to a power of two: peak %.3f ns, expected %.3f",
          t * 1e9, tau * 1e9);
}

static void test_protocol(void)
{
    uint8_t buf[256];
    gpr_status_t st;
    memset(&st, 0, sizeof st);
    st.vbat_mv = 7400;
    st.gnss_fix = 6;
    uint32_t n = gpr_frame_encode(buf, sizeof buf, GPR_MSG_STATUS, 0, 77, &st, sizeof st);
    CHECK(n == GPR_HDR_SIZE + sizeof st + 2, "frame length");
    static gpr_decoder_t d;
    gpr_decoder_init(&d);
    int got = 0;
    gpr_decoder_push(&d, 0x00); /* garbage before */
    gpr_decoder_push(&d, 0x47);
    for (uint32_t i = 0; i < n; i++)
        got |= gpr_decoder_push(&d, buf[i]);
    const gpr_hdr_t *h = (const gpr_hdr_t *)d.buf;
    CHECK(got && h->type == GPR_MSG_STATUS && h->seq == 77, "decode after garbage");
    CHECK(((const gpr_status_t *)(d.buf + GPR_HDR_SIZE))->vbat_mv == 7400, "payload intact");
    buf[10] ^= 0x55;
    got = 0;
    for (uint32_t i = 0; i < n; i++)
        got |= gpr_decoder_push(&d, buf[i]);
    CHECK(!got && d.crc_errors == 1, "CRC error detected");
    CHECK(sizeof(gpr_trace_hdr_t) == 44 && sizeof(gpr_nav_t) == 40 && sizeof(gpr_config_t) == 32,
          "wire sizes trace=%zu nav=%zu cfg=%zu", sizeof(gpr_trace_hdr_t), sizeof(gpr_nav_t), sizeof(gpr_config_t));
    CHECK(sizeof(gpr_power_info_t) == 32 && sizeof(gpr_exp_cfg_t) == 8 && sizeof(gpr_exp_status_t) == 32,
          "wire sizes power=%zu exp_cfg=%zu exp_status=%zu", sizeof(gpr_power_info_t), sizeof(gpr_exp_cfg_t),
          sizeof(gpr_exp_status_t));
}

/* ------------------------------------------------------------------ UBX */
static void test_ubx(void)
{
    uint8_t msg[8 + 92];
    memset(msg, 0, sizeof msg);
    uint8_t *pl = msg + 6;
    msg[0] = 0xB5; msg[1] = 0x62; msg[2] = 0x01; msg[3] = 0x07; msg[4] = 92; msg[5] = 0;
    int32_t lat = 473977420, lon = 85455940; /* Zurich-ish */
    pl[20] = 3;                              /* fixType 3D */
    pl[21] = 0x01 | (2 << 6);                /* gnssFixOK, carrSoln fixed */
    pl[23] = 21;
    memcpy(pl + 24, &lon, 4);
    memcpy(pl + 28, &lat, 4);
    uint32_t hacc = 14;
    memcpy(pl + 40, &hacc, 4);
    ubx_parser_t u;
    ubx_init(&u);
    ubx_finish(msg, 92); /* fill checksum */
    int ev = 0;
    for (int i = 0; i < 100; i++)
        ev |= ubx_push(&u, msg[i]);
    CHECK(ev & UBX_EV_PVT, "NAV-PVT parsed");
    CHECK(u.pvt.lat_e7 == lat && u.pvt.lon_e7 == lon && u.pvt.fix == 6 && u.pvt.num_sv == 21,
          "PVT fields (fix=%d)", u.pvt.fix);
    uint8_t cfg[64];
    uint32_t len = ubx_valset_u32(cfg, sizeof cfg, 0x40520001u, 460800u);
    CHECK(len == 6 + 4 + 8 + 2 && cfg[2] == 0x06 && cfg[3] == 0x8A, "CFG-VALSET frame");
}

/* ------------------------------------------------------------------ navigation filter */
static void test_ekf(void)
{
    nav_filter_t f;
    nav_init(&f);
    nav_cfg_t cfg = {{0.0f, 0.0f, 1.2f}, 1000.0f}; /* antenna 1.2 m above the footprint */
    nav_set_cfg(&f, &cfg);
    /* walk east at 1 m/s, level, heading 90 deg, RTK every 0.1 s, IMU at 400 Hz */
    double t = 0;
    for (int i = 0; i < 4000; i++) {
        float gyro[3] = {0, 0, 0}, acc[3] = {0, 0, 9.80665f}, mag[3] = {0.0f, 0.2f, -0.45f};
        nav_imu(&f, gyro, acc, 0.0025f);
        if (i % 40 == 0)
            nav_mag(&f, mag);
        t += 0.0025;
        if (i % 40 == 0) {
            double e = 1.0 * t;
            float pos[3] = {(float)e, 0.0f, 1.2f}, vel[3] = {1.0f, 0.0f, 0.0f};
            nav_gnss(&f, pos, vel, 0.02f, 0.05f);
        }
    }
    float p[3];
    nav_footprint(&f, p);
    CHECK(fabs(p[0] - 10.0) < 0.1 && fabs(p[1]) < 0.1 && fabs(p[2]) < 0.1,
          "footprint at (%.2f, %.2f, %.2f), expected (10, 0, 0)", p[0], p[1], p[2]);
    /* 3 s GNSS outage: dead reckoning with the wheel */
    for (int i = 0; i < 1200; i++) {
        float gyro[3] = {0, 0, 0}, acc[3] = {0, 0, 9.80665f};
        nav_imu(&f, gyro, acc, 0.0025f);
        if (i % 20 == 0)
            nav_wheel(&f, 1.0f, 0.05f);
    }
    nav_footprint(&f, p);
    CHECK(fabs(p[0] - 13.0) < 0.3, "dead reckoning after 3 s outage: E=%.2f (expected 13.0)", p[0]);
}

int main(void)
{
    srand(1234);
    test_adf4351();
    test_freqplan();
    test_demod_accuracy();
    test_fill_gaps();
    test_sfcw_chain();
    test_ifft_length_not_power_of_two();
    test_protocol();
    test_ubx();
    test_ekf();
    printf("%d passed, %d failed\n", g_pass, g_fail);
    return g_fail != 0;
}
