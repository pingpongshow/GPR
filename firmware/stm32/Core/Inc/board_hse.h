/* board_hse.h - force-included into every translation unit (CMake: -include board_hse.h).
 * Makes HSE_VALUE a run-time quantity so HAL clock arithmetic stays correct when the reference mux
 * selects an external 10 MHz source. HAL/CMSIS only use HSE_VALUE arithmetically (checked: v1.11.6). */
#ifndef BOARD_HSE_H
#define BOARD_HSE_H
#include <stdint.h>
extern uint32_t board_hse_hz;
#define HSE_VALUE board_hse_hz
#endif
