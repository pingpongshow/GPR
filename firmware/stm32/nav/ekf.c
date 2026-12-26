#include "ekf.h"

#include <math.h>
#include <string.h>

#define G0 9.80665f

static void rot(const float q[4], const float v[3], float o[3]) /* o = R(q) v, body -> earth */
{
    float w = q[0], x = q[1], y = q[2], z = q[3];
    o[0] = (1 - 2 * (y * y + z * z)) * v[0] + 2 * (x * y - w * z) * v[1] + 2 * (x * z + w * y) * v[2];
    o[1] = 2 * (x * y + w * z) * v[0] + (1 - 2 * (x * x + z * z)) * v[1] + 2 * (y * z - w * x) * v[2];
    o[2] = 2 * (x * z - w * y) * v[0] + 2 * (y * z + w * x) * v[1] + (1 - 2 * (x * x + y * y)) * v[2];
}

static void rot_t(const float q[4], const float v[3], float o[3]) /* o = R(q)^T v, earth -> body */
{
    float qc[4] = {q[0], -q[1], -q[2], -q[3]};
    rot(qc, v, o);
}

static void normalize(float *v, int n)
{
    float s = 0;
    for (int i = 0; i < n; i++)
        s += v[i] * v[i];
    s = sqrtf(s);
    if (s > 1e-12f)
        for (int i = 0; i < n; i++)
            v[i] /= s;
}

static void cross(const float a[3], const float b[3], float o[3])
{
    o[0] = a[1] * b[2] - a[2] * b[1];
    o[1] = a[2] * b[0] - a[0] * b[2];
    o[2] = a[0] * b[1] - a[1] * b[0];
}

void nav_init(nav_filter_t *f)
{
    memset(f, 0, sizeof(*f));
    f->q[0] = 1;
    f->kp = 1.0f;
    f->ki = 0.02f;
    f->acc_sigma = 0.5f;
    for (int i = 0; i < 6; i++)
        f->P[i][i] = i < 3 ? 100.0f : 10.0f;
    f->cfg.wheel_counts_per_m = 1000;
}

void nav_set_cfg(nav_filter_t *f, const nav_cfg_t *c)
{
    f->cfg = *c;
}

/* TRIAD initialisation from accelerometer (up) and magnetometer (north) */
static void triad(nav_filter_t *f, const float acc[3], const float mag[3])
{
    float up[3] = {acc[0], acc[1], acc[2]};
    normalize(up, 3);
    float d = mag[0] * up[0] + mag[1] * up[1] + mag[2] * up[2];
    float north[3] = {mag[0] - d * up[0], mag[1] - d * up[1], mag[2] - d * up[2]};
    normalize(north, 3);
    float east[3];
    cross(north, up, east);
    /* rows of R (body->ENU) are the earth axes expressed in body coordinates */
    float R[3][3] = {{east[0], east[1], east[2]}, {north[0], north[1], north[2]}, {up[0], up[1], up[2]}};
    float tr = R[0][0] + R[1][1] + R[2][2];
    float *q = f->q;
    if (tr > 0) {
        float s = sqrtf(tr + 1.0f) * 2;
        q[0] = 0.25f * s;
        q[1] = (R[2][1] - R[1][2]) / s;
        q[2] = (R[0][2] - R[2][0]) / s;
        q[3] = (R[1][0] - R[0][1]) / s;
    } else if (R[0][0] > R[1][1] && R[0][0] > R[2][2]) {
        float s = sqrtf(1.0f + R[0][0] - R[1][1] - R[2][2]) * 2;
        q[0] = (R[2][1] - R[1][2]) / s;
        q[1] = 0.25f * s;
        q[2] = (R[0][1] + R[1][0]) / s;
        q[3] = (R[0][2] + R[2][0]) / s;
    } else if (R[1][1] > R[2][2]) {
        float s = sqrtf(1.0f + R[1][1] - R[0][0] - R[2][2]) * 2;
        q[0] = (R[0][2] - R[2][0]) / s;
        q[1] = (R[0][1] + R[1][0]) / s;
        q[2] = 0.25f * s;
        q[3] = (R[1][2] + R[2][1]) / s;
    } else {
        float s = sqrtf(1.0f + R[2][2] - R[0][0] - R[1][1]) * 2;
        q[0] = (R[1][0] - R[0][1]) / s;
        q[1] = (R[0][2] + R[2][0]) / s;
        q[2] = (R[1][2] + R[2][1]) / s;
        q[3] = 0.25f * s;
    }
    normalize(q, 4);
    f->att_init = true;
}

static float g_last_acc[3] = {0, 0, G0};
static float g_mag_err[3];
static bool g_mag_fresh;

void nav_mag(nav_filter_t *f, const float mag[3])
{
    if (!f->att_init) {
        triad(f, g_last_acc, mag);
        return;
    }
    float m[3] = {mag[0], mag[1], mag[2]};
    normalize(m, 3);
    float h[3];
    rot(f->q, m, h);
    float b[3] = {0.0f, sqrtf(h[0] * h[0] + h[1] * h[1]), h[2]}; /* magnetic north = +y (ENU) */
    float w[3];
    rot_t(f->q, b, w);
    cross(m, w, g_mag_err);
    g_mag_fresh = true;
}

static void kf_predict(nav_filter_t *f, const float a[3], float dt)
{
    for (int i = 0; i < 3; i++) {
        f->x[i] += f->x[3 + i] * dt + 0.5f * a[i] * dt * dt;
        f->x[3 + i] += a[i] * dt;
    }
    /* P = F P F^T + Q, F = [I dt*I; 0 I] (per axis blocks) */
    float q = f->acc_sigma * f->acc_sigma;
    for (int i = 0; i < 3; i++) {
        int p = i, v = 3 + i;
        for (int k = 0; k < 6; k++) { /* rows: F * P */
            f->P[p][k] += dt * f->P[v][k];
        }
        for (int k = 0; k < 6; k++) { /* columns: (F P) * F^T */
            f->P[k][p] += dt * f->P[k][v];
        }
        f->P[p][p] += 0.25f * dt * dt * dt * dt * q;
        f->P[p][v] += 0.5f * dt * dt * dt * q;
        f->P[v][p] += 0.5f * dt * dt * dt * q;
        f->P[v][v] += dt * dt * q;
    }
}

static void kf_update(nav_filter_t *f, const float h[6], float z, float r)
{
    float ph[6], s = r, y = z;
    for (int i = 0; i < 6; i++) {
        ph[i] = 0;
        for (int k = 0; k < 6; k++)
            ph[i] += f->P[i][k] * h[k];
        s += h[i] * ph[i];
        y -= h[i] * f->x[i];
    }
    if (s <= 1e-12f)
        return;
    float kg[6];
    for (int i = 0; i < 6; i++) {
        kg[i] = ph[i] / s;
        f->x[i] += kg[i] * y;
    }
    for (int i = 0; i < 6; i++)
        for (int k = 0; k < 6; k++)
            f->P[i][k] -= kg[i] * ph[k];
}

void nav_imu(nav_filter_t *f, const float gyro[3], const float acc[3], float dt)
{
    memcpy(g_last_acc, acc, sizeof(g_last_acc));
    if (!f->att_init)
        return;
    /* --- Mahony attitude update */
    float a[3] = {acc[0], acc[1], acc[2]};
    float na = sqrtf(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]);
    float e[3] = {0, 0, 0};
    if (na > 0.5f * G0 && na < 1.5f * G0) { /* only trust gravity when not accelerating hard */
        normalize(a, 3);
        float up[3] = {0, 0, 1}, v[3];
        rot_t(f->q, up, v);
        cross(a, v, e);
    }
    if (g_mag_fresh) {
        for (int i = 0; i < 3; i++)
            e[i] += g_mag_err[i];
        g_mag_fresh = false;
    }
    float g[3];
    for (int i = 0; i < 3; i++) {
        f->ki_int[i] += f->ki * e[i] * dt;
        g[i] = gyro[i] + f->kp * e[i] + f->ki_int[i];
    }
    float *q = f->q;
    float qd[4] = {0.5f * (-q[1] * g[0] - q[2] * g[1] - q[3] * g[2]), 0.5f * (q[0] * g[0] + q[2] * g[2] - q[3] * g[1]),
                   0.5f * (q[0] * g[1] - q[1] * g[2] + q[3] * g[0]), 0.5f * (q[0] * g[2] + q[1] * g[1] - q[2] * g[0])};
    for (int i = 0; i < 4; i++)
        q[i] += qd[i] * dt;
    normalize(q, 4);
    /* --- translation predict with gravity-compensated acceleration in ENU */
    if (f->pos_init) {
        float ae[3];
        rot(f->q, acc, ae);
        ae[2] -= G0;
        kf_predict(f, ae, dt);
    }
}

void nav_gnss(nav_filter_t *f, const float pos[3], const float vel[3], float sp, float sv)
{
    if (!f->pos_init) {
        for (int i = 0; i < 3; i++) {
            f->x[i] = pos[i];
            f->x[3 + i] = vel ? vel[i] : 0;
        }
        f->pos_init = true;
        return;
    }
    for (int i = 0; i < 3; i++) {
        float h[6] = {0};
        h[i] = 1;
        kf_update(f, h, pos[i], sp * sp);
    }
    if (vel)
        for (int i = 0; i < 3; i++) {
            float h[6] = {0};
            h[3 + i] = 1;
            kf_update(f, h, vel[i], sv * sv);
        }
    f->n_gnss++;
}

void nav_wheel(nav_filter_t *f, float speed, float sigma)
{
    if (!f->pos_init || !f->att_init)
        return;
    float fwd_b[3] = {1, 0, 0}, fwd[3];
    rot(f->q, fwd_b, fwd);
    float hn = sqrtf(fwd[0] * fwd[0] + fwd[1] * fwd[1]);
    if (hn < 1e-3f)
        return;
    float h[6] = {0, 0, 0, fwd[0] / hn, fwd[1] / hn, 0};
    kf_update(f, h, speed, sigma * sigma);
    /* a wheel on the ground also implies zero vertical velocity */
    float hz[6] = {0, 0, 0, 0, 0, 1};
    kf_update(f, hz, 0.0f, 0.05f * 0.05f);
    f->n_wheel++;
}

void nav_footprint(const nav_filter_t *f, float out[3])
{
    float l[3];
    rot(f->q, f->cfg.lever_b, l);
    for (int i = 0; i < 3; i++)
        out[i] = f->x[i] - l[i];
}

void nav_euler(const nav_filter_t *f, float *roll, float *pitch, float *heading)
{
    const float *q = f->q;
    float fwd_b[3] = {1, 0, 0}, left_b[3] = {0, 1, 0}, fw[3], lf[3];
    rot(q, fwd_b, fw);
    rot(q, left_b, lf);
    *pitch = asinf(fmaxf(-1.0f, fminf(1.0f, fw[2])));
    *roll = asinf(fmaxf(-1.0f, fminf(1.0f, -lf[2])));
    float h = atan2f(fw[0], fw[1]); /* from north, clockwise */
    *heading = h < 0 ? h + 2.0f * 3.14159265f : h;
}

#define WGS_A 6378137.0
#define WGS_E2 6.69437999014e-3

void nav_llh_to_enu(double lat0, double lon0, double h0, double lat, double lon, double h, float enu[3])
{
    double d2r = 3.14159265358979323846 / 180.0;
    double s0 = sin(lat0 * d2r);
    double rn = WGS_A / sqrt(1 - WGS_E2 * s0 * s0);
    double rm = rn * (1 - WGS_E2) / (1 - WGS_E2 * s0 * s0);
    enu[0] = (float)((lon - lon0) * d2r * (rn + h0) * cos(lat0 * d2r));
    enu[1] = (float)((lat - lat0) * d2r * (rm + h0));
    enu[2] = (float)(h - h0);
}

void nav_enu_to_llh(double lat0, double lon0, double h0, const float enu[3], double *lat, double *lon, double *h)
{
    double d2r = 3.14159265358979323846 / 180.0;
    double s0 = sin(lat0 * d2r);
    double rn = WGS_A / sqrt(1 - WGS_E2 * s0 * s0);
    double rm = rn * (1 - WGS_E2) / (1 - WGS_E2 * s0 * s0);
    *lat = lat0 + enu[1] / (rm + h0) / d2r;
    *lon = lon0 + enu[0] / ((rn + h0) * cos(lat0 * d2r)) / d2r;
    *h = h0 + enu[2];
}
