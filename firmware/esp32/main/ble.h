/* BLE GATT service (NimBLE):
 *   service  4750522d-0001-4a8e-9c3d-7a1b2c3d4e5f
 *   CMD   ...0002  write / write-no-rsp : gpr frames from the app (may be fragmented; stream-decoded)
 *   EVT   ...0003  notify               : gpr frames to the app (status, nav, acks, decimated traces)
 *   RTCM  ...0004  write-no-rsp         : raw RTCM3 bytes -> ZED-F9P (NTRIP relay without Wi-Fi) */
#pragma once
#include <stdint.h>

void ble_init(void);
void ble_notify_frame(const uint8_t *frame, uint32_t len);
