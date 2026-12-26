/* 64-bit time base from TIM2 (250 MHz, 32-bit) extended by overflow counting. */
#ifndef TIMEBASE_H
#define TIMEBASE_H

#include <stdint.h>

void timebase_on_overflow(void);        /* TIM2 update interrupt */
uint64_t timebase_ticks(void);          /* 250 MHz ticks since boot */
uint64_t timebase_extend(uint32_t cnt); /* extend a captured 32-bit TIM2 value (captured within the last 17 s) */
uint32_t timebase_us(void);             /* microseconds since boot (wraps after 71 min) */

#define TB_TICKS_PER_US 250u

#endif
