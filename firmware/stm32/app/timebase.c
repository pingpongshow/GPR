#include "timebase.h"

#include "board.h"

static volatile uint32_t s_hi;

void timebase_on_overflow(void)
{
    s_hi++;
}

uint64_t timebase_ticks(void)
{
    uint32_t hi, hi2, lo;
    do {
        hi = s_hi;
        lo = TIM2->CNT;
        hi2 = s_hi;
    } while (hi != hi2);
    /* an overflow may have happened but not been serviced yet (we are in a higher-priority context) */
    if ((TIM2->SR & TIM_SR_UIF) && lo < 0x80000000u)
        hi++;
    return ((uint64_t)hi << 32) | lo;
}

uint64_t timebase_extend(uint32_t cnt)
{
    uint64_t now = timebase_ticks();
    uint64_t t = (now & 0xFFFFFFFF00000000ull) | cnt;
    if (t > now)
        t -= 0x100000000ull; /* captured before the last wrap */
    return t;
}

uint32_t timebase_us(void)
{
    return (uint32_t)(timebase_ticks() / TB_TICKS_PER_US);
}
