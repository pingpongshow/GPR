#include "gnss.h"

#include <string.h>

#include "board.h"
#include "../app/link.h"
#include "../app/timebase.h"
#include "gpr_protocol.h"

#define RXBUF 2048u
DMA_BUF static uint8_t s_rx[RXBUF];
static uint16_t s_rd;
static ubx_parser_t s_ubx;
static bool s_fresh;

/* PPS time transfer: TIM2 tick of the latest PPS edge and the GNSS second it belongs to */
static volatile uint64_t s_pps_tick;
static volatile bool s_pps_new;
static int64_t s_pps_gnss_s;        /* GPS seconds (week*604800 + tow) at s_pps_tick */
static uint64_t s_pps_tick_used;
static double s_tick_hz = 250e6;    /* measured TIM2 rate (disciplined by PPS) */
static bool s_time_valid;
static uint64_t s_extint_tick;
static uint32_t s_extint_count;

static void send_ubx(const uint8_t *m, uint32_t n)
{
    HAL_UART_Transmit(&h_uart_gnss, (uint8_t *)m, (uint16_t)n, 50);
}

static void valset(uint32_t key, uint32_t val)
{
    uint8_t b[32];
    uint32_t n = ubx_valset_u32(b, sizeof(b), key, val);
    if (n)
        send_ubx(b, n);
    HAL_Delay(15);
}

void gnss_hard_reset(void)
{
    PIN_CLR(GNSS_RST_N);
    HAL_Delay(120); /* >= 100 ms -> cold start (integration manual: recovery only) */
    PIN_SET(GNSS_RST_N);
}

void gnss_init(void)
{
    ubx_init(&s_ubx);
    /* configure at the factory default 38400 Bd, then switch */
    valset(UBX_CFG_UART1OUTPROT_NMEA, 0);
    valset(UBX_CFG_UART1OUTPROT_UBX, 1);
    valset(UBX_CFG_UART2INPROT_RTCM3X, 1);            /* corrections from the ESP32 */
    valset(UBX_CFG_MSGOUT_NAV_PVT_UART1, 1);
    valset(UBX_CFG_MSGOUT_TIM_TM2_UART1, 1);
    valset(UBX_CFG_RATE_MEAS, 100);                   /* 10 Hz navigation */
    valset(UBX_CFG_NAVSPG_DYNMODEL, 3);               /* pedestrian */
    valset(UBX_CFG_UART1_BAUDRATE, 460800);
    HAL_Delay(20);
    HAL_UART_DeInit(&h_uart_gnss);
    h_uart_gnss.Init.BaudRate = 460800;
    HAL_UART_Init(&h_uart_gnss);
    HAL_UART_Receive_DMA(&h_uart_gnss, s_rx, RXBUF);
    __HAL_DMA_DISABLE_IT(&h_dma_gnss_rx, DMA_IT_HT | DMA_IT_TC);
    s_rd = 0;
    HAL_TIM_OC_Start(&h_tim_time, TIM_CHANNEL_2); /* enable the EXTINT output channel (forced levels) */
    gnss_extint_end();
}

void gnss_on_pps_capture(uint32_t ccr)
{
    s_pps_tick = timebase_extend(ccr);
    s_pps_new = true;
}

/* days from 1970-01-01 for a civil date (H. Hinnant's algorithm) */
static int64_t days_from_civil(int y, unsigned m, unsigned d)
{
    y -= m <= 2;
    const int64_t era = (y >= 0 ? y : y - 399) / 400;
    const unsigned yoe = (unsigned)(y - era * 400);
    const unsigned doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
    const unsigned doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + (int64_t)doe - 719468;
}

static void on_pvt(void)
{
    const ubx_pvt_t *p = &s_ubx.pvt;
    s_fresh = true;
    /* The NAV-PVT for the top of a second identifies the GPS second marked by the preceding PPS.
     * valid: bit0 date, bit1 time. GPS week from the UTC date (+18 s leap seconds, rounded). */
    if (s_pps_new && (p->valid & 0x03) == 0x03 && (p->itow_ms % 1000u) == 0u) {
        uint64_t tick = s_pps_tick;
        s_pps_new = false;
        int64_t tow = p->itow_ms / 1000;
        int64_t utc_s = (days_from_civil(p->year, p->month, p->day) - days_from_civil(1980, 1, 6)) * 86400 +
                        p->hour * 3600 + p->min * 60 + p->sec + 18;
        int64_t week = (utc_s - tow + 302400) / 604800;
        int64_t gps_s = week * 604800 + tow;
        if (s_time_valid && tick > s_pps_tick_used) {
            int64_t ds = gps_s - s_pps_gnss_s;
            if (ds > 0 && ds < 5)
                s_tick_hz = 0.9 * s_tick_hz + 0.1 * ((double)(tick - s_pps_tick_used) / (double)ds);
        }
        s_pps_gnss_s = gps_s;
        s_pps_tick_used = tick;
        s_time_valid = true;
    }
}

int64_t gnss_ticks_to_gnss_ns(uint64_t tick)
{
    if (!s_time_valid)
        return 0;
    double d = (double)((int64_t)(tick - s_pps_tick_used)) / s_tick_hz;
    return s_pps_gnss_s * 1000000000LL + (int64_t)(d * 1e9);
}

bool gnss_time_valid(void)
{
    return s_time_valid;
}

void gnss_extint_begin(void)
{
    /* OC2 forced active: rising edge now; ZED-F9P reports it in UBX-TIM-TM2 */
    TIM2->CCMR1 = (TIM2->CCMR1 & ~TIM_CCMR1_OC2M) | (TIM_CCMR1_OC2M_2 | TIM_CCMR1_OC2M_0);
    s_extint_tick = timebase_ticks();
    s_extint_count++;
}

void gnss_extint_end(void)
{
    TIM2->CCMR1 = (TIM2->CCMR1 & ~TIM_CCMR1_OC2M) | TIM_CCMR1_OC2M_2; /* forced inactive */
}

void gnss_poll(void)
{
    uint16_t pos = (uint16_t)(RXBUF - __HAL_DMA_GET_COUNTER(&h_dma_gnss_rx));
    pos &= (RXBUF - 1);   /* NDTR reloads through 0 in circular mode: pos == RXBUF would never be reached by s_rx_rd */
    while (s_rd != pos) {
        int ev = ubx_push(&s_ubx, s_rx[s_rd]);
        s_rd = (uint16_t)((s_rd + 1) % RXBUF);
        if (ev & UBX_EV_PVT)
            on_pvt();
        if (ev & UBX_EV_TM2) {
            /* verification record for post-processing: GNSS time of the last sweep mark */
            struct __attribute__((packed)) {
                uint64_t tick;
                int64_t t_gps_ns;
                uint32_t acc_ns;
                uint16_t count;
            } rec = {s_extint_tick, s_ubx.tm2.t_gps_ns, s_ubx.tm2.acc_ns, s_ubx.tm2.count};
            link_send(GPR_MSG_GNSS_RAW, &rec, sizeof(rec));
        }
    }
}

const ubx_pvt_t *gnss_pvt(void)
{
    return &s_ubx.pvt;
}

bool gnss_pvt_fresh(void)
{
    bool f = s_fresh;
    s_fresh = false;
    return f;
}

uint8_t gnss_fix(void)
{
    return s_ubx.pvt.fix;
}

void gnss_uart_restart(void)
{
    /* Called from HAL_UART_ErrorCallback after the HAL has torn reception down (B7). */
    s_rd = 0;
    ubx_init(&s_ubx);
    HAL_UART_Receive_DMA(&h_uart_gnss, s_rx, RXBUF);
}

