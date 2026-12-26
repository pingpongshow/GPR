/* Navigation task: IMU (ISM330DHCX), magnetometer (LIS2MDL), wheel (TIM3), GNSS -> fusion -> NAV frames. */
#ifndef NAVTASK_H
#define NAVTASK_H

#include <stdbool.h>
#include <stdint.h>

#include "gpr_protocol.h"

void navtask_init(void);
void navtask_poll(void);
int32_t navtask_wheel_counts(void);
float navtask_wheel_counts_per_m(void);
uint16_t navtask_seq(void);
void navtask_set_cfg(const gpr_nav_cfg_t *c);
bool navtask_imu_ok(void);

/* ISR hooks */
void navtask_on_imu_drdy(void);
void navtask_on_mag_drdy(void);

#endif
