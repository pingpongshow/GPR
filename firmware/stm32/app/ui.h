/* User interface & power management: RGB LED, buzzer, buttons, soft-power latch, battery monitoring. */
#ifndef UI_H
#define UI_H

#include <stdbool.h>
#include <stdint.h>

void ui_init(void);
void ui_poll(void);               /* 1 kHz-ish from the main loop */
void ui_beep(uint16_t ms);
void ui_tone(uint16_t hz, uint16_t ms);
void ui_power_action(uint8_t action);   /* gpr_power_cmd_t.action */
uint16_t ui_vbat_mv(void);
uint8_t ui_soc(void);

/* ISR hooks */
void ui_on_mark(void);

#endif
