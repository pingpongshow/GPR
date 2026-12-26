#include "navtask.h"

#include <math.h>
#include <string.h>

#include "board.h"
#include "ekf.h"
#include "gnss.h"
#include "../app/link.h"
#include "../app/timebase.h"

/* ---------------------------------------------------------------- ISM330DHCX (SPI2, mode 3) */
#define ISM_WHO_AM_I 0x0F
#define ISM_ID 0x6B
#define ISM_INT1_CTRL 0x0D
#define ISM_CTRL1_XL 0x10
#define ISM_CTRL2_G 0x11
#define ISM_CTRL3_C 0x12
#define ISM_CTRL4_C 0x13
#define ISM_OUTX_L_G 0x22
#define ISM_ACC_LSB (0.122e-3f * 9.80665f)      /* +-4 g */
#define ISM_GYR_LSB (17.5e-3f * 0.01745329252f) /* +-500 dps */

/* ---------------------------------------------------------------- LIS2MDL (I2C1, 0x1E) */
#define MAG_ADDR (0x1E << 1)
#define MAG_WHO_AM_I 0x4F
#define MAG_ID 0x40
#define MAG_CFG_A 0x60
#define MAG_CFG_B 0x61
#define MAG_CFG_C 0x62
#define MAG_OUTX_L 0x68
#define MAG_LSB 1.5e-3f /* gauss */

static nav_filter_t s_nav;
static volatile bool s_imu_drdy, s_mag_drdy;
static bool s_imu_ok, s_mag_ok;
static uint64_t s_imu_last;
static int32_t s_wheel_hi;
static uint16_t s_wheel_last;
static int32_t s_wheel_prev_counts;
static uint32_t s_wheel_prev_ms;
static float s_counts_per_m = 1000.0f;
static uint16_t s_seq;
static uint32_t s_last_nav_ms;
static bool s_origin_set;
static double s_lat0, s_lon0, s_h0;
static float s_mag_off[3];  /* hard-iron offset (set by the app's calibration) */

static uint8_t ism_rw(uint8_t reg, uint8_t *data, uint16_t n, bool read)
{
    uint8_t a = (uint8_t)(reg | (read ? 0x80 : 0x00));
    PIN_CLR(IMU_CS);
    HAL_SPI_Transmit(&h_spi_imu, &a, 1, 2);
    if (read)
        HAL_SPI_Receive(&h_spi_imu, data, n, 2);
    else
        HAL_SPI_Transmit(&h_spi_imu, data, n, 2);
    PIN_SET(IMU_CS);
    return data[0];
}

static void ism_wr(uint8_t reg, uint8_t v)
{
    ism_rw(reg, &v, 1, false);
}

static bool imu_init(void)
{
    uint8_t id = 0;
    ism_wr(ISM_CTRL4_C, 0x04);          /* I2C_disable: SPI only */
    ism_rw(ISM_WHO_AM_I, &id, 1, true);
    if (id != ISM_ID)
        return false;
    ism_wr(ISM_CTRL3_C, 0x44);          /* BDU, IF_INC */
    ism_wr(ISM_CTRL1_XL, 0x78);         /* 833 Hz, +-4 g */
    ism_wr(ISM_CTRL2_G, 0x74);          /* 833 Hz, 500 dps */
    ism_wr(ISM_INT1_CTRL, 0x01);        /* accel data-ready on INT1 */
    return true;
}

static bool mag_init(void)
{
    uint8_t id = 0;
    if (HAL_I2C_Mem_Read(&h_i2c_sys, MAG_ADDR, MAG_WHO_AM_I, 1, &id, 1, 5) != HAL_OK || id != MAG_ID)
        return false;
    uint8_t a = 0x8C, b = 0x02, c = 0x11; /* temp comp, 100 Hz continuous; offset cancel; BDU + DRDY pin */
    HAL_I2C_Mem_Write(&h_i2c_sys, MAG_ADDR, MAG_CFG_A, 1, &a, 1, 5);
    HAL_I2C_Mem_Write(&h_i2c_sys, MAG_ADDR, MAG_CFG_B, 1, &b, 1, 5);
    HAL_I2C_Mem_Write(&h_i2c_sys, MAG_ADDR, MAG_CFG_C, 1, &c, 1, 5);
    return true;
}

void navtask_init(void)
{
    nav_init(&s_nav);
    s_imu_ok = imu_init();
    s_mag_ok = mag_init();
    s_imu_last = timebase_ticks();
    s_wheel_last = (uint16_t)__HAL_TIM_GET_COUNTER(&h_tim_enc);
    PIN_SET(ENC_PWR_EN);
}

bool navtask_imu_ok(void)
{
    return s_imu_ok;
}

void navtask_on_imu_drdy(void) { s_imu_drdy = true; }
void navtask_on_mag_drdy(void) { s_mag_drdy = true; }

int32_t navtask_wheel_counts(void)
{
    uint16_t c = (uint16_t)__HAL_TIM_GET_COUNTER(&h_tim_enc);
    int16_t d = (int16_t)(c - s_wheel_last);
    s_wheel_last = c;
    s_wheel_hi += d;
    return s_wheel_hi;
}

float navtask_wheel_counts_per_m(void)
{
    return s_counts_per_m;
}

uint16_t navtask_seq(void)
{
    return s_seq;
}

void navtask_set_cfg(const gpr_nav_cfg_t *c)
{
    nav_cfg_t k;
    k.lever_b[0] = c->lever_x_mm * 1e-3f;
    k.lever_b[1] = c->lever_y_mm * 1e-3f;
    k.lever_b[2] = c->lever_z_mm * 1e-3f;
    k.wheel_counts_per_m = c->wheel_counts_per_m ? (float)c->wheel_counts_per_m : 1000.0f;
    s_counts_per_m = k.wheel_counts_per_m;
    nav_set_cfg(&s_nav, &k);
}

static void emit_nav(void)
{
    gpr_nav_t n;
    memset(&n, 0, sizeof(n));
    float fp[3], roll, pitch, hdg;
    nav_footprint(&s_nav, fp);
    nav_euler(&s_nav, &roll, &pitch, &hdg);
    n.t_gnss_ns = gnss_ticks_to_gnss_ns(timebase_ticks());
    if (s_origin_set) {
        double lat, lon, h;
        nav_enu_to_llh(s_lat0, s_lon0, s_h0, fp, &lat, &lon, &h);
        n.lat_e7 = (int32_t)llround(lat * 1e7);
        n.lon_e7 = (int32_t)llround(lon * 1e7);
        n.h_msl_mm = (int32_t)llround(h * 1e3);
    }
    const ubx_pvt_t *p = gnss_pvt();
    n.h_acc_mm = (uint16_t)(p->h_acc_mm > 65535 ? 65535 : p->h_acc_mm);
    n.v_acc_mm = (uint16_t)(p->v_acc_mm > 65535 ? 65535 : p->v_acc_mm);
    n.roll_cdeg = (int16_t)(roll * 5729.578f);
    n.pitch_cdeg = (int16_t)(pitch * 5729.578f);
    n.heading_cdeg = (uint16_t)(hdg * 5729.578f);
    n.speed_mms = (int16_t)(sqrtf(s_nav.x[3] * s_nav.x[3] + s_nav.x[4] * s_nav.x[4]) * 1000.0f);
    n.along_track_mm = (int32_t)(navtask_wheel_counts() / s_counts_per_m * 1000.0f);
    n.fix = p->fix;
    n.source = (uint8_t)((p->fix >= 3 ? 1 : 0) | (s_imu_ok ? 2 : 0) | 4);
    s_seq++;
    link_send(GPR_MSG_NAV, &n, sizeof(n));
}

void navtask_poll(void)
{
    /* IMU at 833 Hz */
    if (s_imu_drdy && s_imu_ok) {
        s_imu_drdy = false;
        uint8_t b[12];
        ism_rw(ISM_OUTX_L_G, b, 12, true);
        int16_t r[6];
        for (int i = 0; i < 6; i++)
            r[i] = (int16_t)(b[2 * i] | (b[2 * i + 1] << 8));
        /* sensor axes -> body FLU: board mounted with sensor X forward, Y left, Z up (adjust per enclosure) */
        float gyro[3] = {r[0] * ISM_GYR_LSB, r[1] * ISM_GYR_LSB, r[2] * ISM_GYR_LSB};
        float acc[3] = {r[3] * ISM_ACC_LSB, r[4] * ISM_ACC_LSB, r[5] * ISM_ACC_LSB};
        uint64_t now = timebase_ticks();
        float dt = (float)(now - s_imu_last) / 250e6f;
        s_imu_last = now;
        if (dt > 0 && dt < 0.05f)
            nav_imu(&s_nav, gyro, acc, dt);
    }
    if (s_mag_drdy && s_mag_ok) {
        s_mag_drdy = false;
        uint8_t b[6];
        if (HAL_I2C_Mem_Read(&h_i2c_sys, MAG_ADDR, MAG_OUTX_L, 1, b, 6, 3) == HAL_OK) {
            float m[3];
            for (int i = 0; i < 3; i++)
                m[i] = (int16_t)(b[2 * i] | (b[2 * i + 1] << 8)) * MAG_LSB - s_mag_off[i];
            nav_mag(&s_nav, m);
        }
    }
    /* GNSS */
    if (gnss_pvt_fresh()) {
        const ubx_pvt_t *p = gnss_pvt();
        if (p->fix >= 3) {
            double lat = p->lat_e7 * 1e-7, lon = p->lon_e7 * 1e-7, h = p->h_msl_mm * 1e-3;
            if (!s_origin_set) {
                s_lat0 = lat;
                s_lon0 = lon;
                s_h0 = h;
                s_origin_set = true;
            }
            float enu[3], vel[3] = {p->vel_e_mms * 1e-3f, p->vel_n_mms * 1e-3f, -p->vel_d_mms * 1e-3f};
            nav_llh_to_enu(s_lat0, s_lon0, s_h0, lat, lon, h, enu);
            float sp = p->h_acc_mm * 1e-3f, sv = p->s_acc_mms * 1e-3f;
            nav_gnss(&s_nav, enu, vel, sp < 0.01f ? 0.01f : sp, sv < 0.02f ? 0.02f : sv);
        }
    }
    /* wheel speed at 20 Hz */
    uint32_t now_ms = HAL_GetTick();
    if (now_ms - s_wheel_prev_ms >= 50) {
        int32_t w = navtask_wheel_counts();
        float v = (float)(w - s_wheel_prev_counts) / s_counts_per_m / ((now_ms - s_wheel_prev_ms) * 1e-3f);
        s_wheel_prev_counts = w;
        s_wheel_prev_ms = now_ms;
        nav_wheel(&s_nav, v, 0.03f);
    }
    if (now_ms - s_last_nav_ms >= 50) {
        s_last_nav_ms = now_ms;
        emit_nav();
    }
}
