/* Navigation fusion: Mahony AHRS (gyro/accel/mag) + 6-state position/velocity Kalman filter in a local
 * ENU frame, fed by RTK GNSS (antenna position/velocity), IMU acceleration and the survey wheel.
 * Output: position of the radar footprint = antenna - R(q) * lever_arm (lever arm in body frame).
 * Body frame: x forward, y left, z up (FLU). */
#ifndef NAV_EKF_H
#define NAV_EKF_H

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    float lever_b[3];          /* GNSS antenna phase centre relative to the radar footprint, body frame, m */
    float wheel_counts_per_m;
} nav_cfg_t;

typedef struct {
    /* attitude */
    float q[4];                /* w x y z, body -> ENU */
    float ki_int[3];
    bool att_init;
    float kp, ki;
    /* translation */
    float x[6];                /* antenna pE pN pU vE vN vU */
    float P[6][6];
    bool pos_init;
    float acc_sigma;           /* m/s^2 process noise */
    nav_cfg_t cfg;
    /* diagnostics */
    uint32_t n_gnss, n_wheel;
} nav_filter_t;

void nav_init(nav_filter_t *f);
void nav_set_cfg(nav_filter_t *f, const nav_cfg_t *c);
/* gyro rad/s, acc m/s^2 (specific force, +g up when level), dt s */
void nav_imu(nav_filter_t *f, const float gyro[3], const float acc[3], float dt);
void nav_mag(nav_filter_t *f, const float mag[3]);
/* antenna position (ENU m, local origin) and velocity (m/s); sigmas 1-sigma */
void nav_gnss(nav_filter_t *f, const float pos[3], const float vel[3], float sigma_p, float sigma_v);
/* forward speed from the wheel (m/s) */
void nav_wheel(nav_filter_t *f, float speed, float sigma);
void nav_footprint(const nav_filter_t *f, float out[3]);
void nav_euler(const nav_filter_t *f, float *roll, float *pitch, float *heading_from_north);

/* WGS84 lat/lon/h -> local ENU relative to an origin (small-area tangent plane, double precision). */
void nav_llh_to_enu(double lat0, double lon0, double h0, double lat, double lon, double h, float enu[3]);
void nav_enu_to_llh(double lat0, double lon0, double h0, const float enu[3], double *lat, double *lon, double *h);

#endif
