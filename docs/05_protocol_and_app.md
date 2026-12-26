# 05 — Device Protocol & App Interface

The single source of truth is `firmware/common/gpr_protocol.h`. The STM32, the ESP32, the desktop tool (`tools/gpr_tool.py`) and the mobile app all share it.

## 1. Transport map
```
 STM32H723 ──SPI4 4 KB DMA transfers (frames, 15.6 MHz)──► ESP32-S3 ──► Wi-Fi WebSocket  ws://gpr.local/ws  (binary, 1 frame per message)
     ▲                                                          │  └──► BLE GATT notify  (EVT characteristic, stream of frame bytes)
     └────────USART1 921600 Bd (frames: commands)◄──────────────┘◄── app commands (WS / BLE CMD)
 ZED-F9P UART2 ◄── RTCM3 (GPR_CMD_RTCM over WS, or raw bytes on the BLE RTCM characteristic)
 microSD ◄── every frame the STM32 emits (raw log, /GPR/Ryyyymmdd_hhmmss.GPR)
```

## 2. Framing
| Offset | Size | Field |
|---|---|---|
| 0 | 2 | magic `0x5047` ("GP", little-endian) |
| 2 | 1 | type (below) |
| 3 | 1 | flags: bit0 ACK requested, bit1 fragment, bit7 from-app |
| 4 | 2 | payload length (≤ 12288) |
| 6 | 2 | sequence number |
| 8 | n | payload (packed little-endian structs) |
| 8+n | 2 | CRC-16/CCITT-FALSE over header + payload |

Receivers stream-decode: resynchronise on the magic, validate the length, check the CRC.

## 3. Messages
| Type | Name | Dir | Payload | Rate |
|---|---|---|---|---|
| 0x01 | HELLO | dev→app | `gpr_hello_t`: versions, serial, capabilities | on connect / PING |
| 0x02 | STATUS | dev→app | `gpr_status_t`: battery, charge, radar state, deadman, fix, errors, trace rate, SD free | 2 Hz |
| 0x03 | LOG_TEXT | dev→app | UTF-8 text | as needed |
| 0x10 | TRACE | dev→app | `gpr_trace_hdr_t` (44 B) + data: complex int16 spectrum, int16 time trace, or float32 spectrum | per sweep |
| 0x11 | NAV | dev→app | `gpr_nav_t` (40 B): fused footprint lat/lon/h, accuracy, attitude, speed, along-track, fix | 20 Hz |
| 0x12 | MARK | dev→app | trace index + GNSS time (MARK button, app or auto) | event |
| 0x13 | RFI_MAP | dev→app | n (u16) + per-bin occupancy | after an RFI scan |
| 0x14 | CAL_RESULT | dev→app | `gpr_cal_result_t`: kind, time-zero, RX attenuation | after a calibration |
| 0x15 | POD_INFO | dev→app | `gpr_pod_info_t`: EUI-48, model, band, phase centre, separation, time-zero, polarisation | on plug-in |
| 0x16 | GNSS_RAW | dev→app | TIM-TM2 time-mark records (STM32) or NMEA sentences from ZED UART2 (ESP32; GGA feeds VRS casters) | event |
| 0x17 | POWER_INFO | dev→app | `gpr_power_info_t` (32 B): VBUS/IBUS/VSYS/VBAT/IBAT, input source (USB-C / DC), PD contract, gauge SOC/SOH, remaining/full mAh, time-to-empty/full, pack and charger temperature, charger faults | 1 Hz |
| 0x18 | EXP_STATUS | dev→app | `gpr_exp_status_t` (32 B): effective expansion config, reference in use, measured CLK_IN, sync in/out counters, memory add-on JEDEC ID and size | on change / request |
| 0x20 | SET_CONFIG | app→dev | `gpr_config_t` (32 B). The device replies ACK plus the effective config (0x29) after policy clamping. | — |
| 0x21 / 0x22 | START / STOP | app→dev | — (sweeps only run while SCAN is held) | — |
| 0x23 | CALIBRATE | app→dev | u8 kind: 0 loop-back, 1 air, 2 plate, 3 RFI listen, 4 RX auto-range | — |
| 0x24 | RTCM | app→dev | RTCM3 bytes → ZED-F9P (handled by the ESP32) | ~1 Hz |
| 0x25 | POWER | app→dev | 0 off, 1 radar sleep, 2 reboot, 3 bootloader, 4 ship mode (battery disconnected; wake with the power button or a charger) | — |
| 0x26 | LOG | app→dev | start/stop + optional file name | — |
| 0x27 | POD_WRITE | app→dev | offset + bytes (pod EEPROM, user area < 0x80) | — |

> **Gap:** there is no `POD_READ`. `POD_INFO` (0x15) returns only the 40-byte identity block, so
> the calibration record at 0x2E-0x7F can be written but never read back over the link.
> `tools/gpr_tool.py pod verify` works around it by comparing against a local image of what it
> wrote. Adding a read command is the proper fix and needs a protocol version bump.

| 0x28 | SET_NAV | app→dev | lever arm (mm, body frame), wheel counts/m, IMU mount code | — |
| 0x29 | GET_CONFIG | both | request / reply `gpr_config_t` | — |
| 0x2A | BEEP | app→dev | u16 ms | — |
| 0x2B | EXPANSION | app→dev | `gpr_exp_cfg_t` (8 B): accessory power, sync role (0 off, 1 master, 2 follower), SYNC_IN edge, reference (0 onboard, 1 external: measured, must be 10 or 25 MHz ±100 ppm), CLK_OUT enable. An empty payload requests EXP_STATUS. ACK code 3 = refused (scanning, or no valid reference) | — |
| 0x30 | ACK | dev→app | acked type, code (0 ok, 1 CRC, 2 param, 3 busy, 4 regulatory), seq | — |
| 0x31 | PING | app→dev | — (answered by HELLO) | — |

### Trace formats
| `out_fmt` | Payload | Notes |
|---|---|---|
| 0 | `n × (int16 I, int16 Q) × scale` | Calibrated complex spectrum `S(f_start + k·f_step)`. Best for app-side processing and multi-band synthesis. |
| 1 | `n × int16 × scale` | Windowed IFFT time trace. Sample period `dt = 1/(n·f_step)`. Default for the live B-scan. |
| 2 | `n × (float I, float Q)` | Engineering / raw. |

Trace flags:

| Bit | Meaning |
|---|---|
| 0 | Clipped |
| 1 | Lift-off |
| 2 | Bins interpolated (regulatory / RFI) |
| 3 | PLL unlock |
| 4 | Calibrated |
| 5 | Marked |

### Protocol version 2 additions
* HELLO capability bits:

  | Bit | Capability |
  |---|---|
  | 7 | EXPANSION |
  | 8 | EXT_REF |
  | 9 | XMEM |
  | 10 | FUEL_GAUGE |
  | 11 | USB_PD |

* STATUS error bit 12 is `GPR_ERR_REFCLK`: the external reference was lost and the unit is running on the onboard XO.
* SET_CONFIG trigger 3 is `SYNC_IN`: a follower unit sweeps on each edge from the array master's SYNC_OUT.
* **Array recipe:**
  1. Master: `EXPANSION{sync_role=1, clk_out=1}` plus the time or wheel trigger.
  2. Followers: `EXPANSION{sync_role=2, ref_sel=1}` plus trigger `SYNC_IN`.
  3. Daisy-chain CLK_OUT to CLK_IN and SYNC_OUT to SYNC_IN.

## 4. Wi-Fi / HTTP (ESP32)
* **Network.**
  - SoftAP `GPR-1-xxxx`, WPA2. The default key is `gpr-radar`; change it per unit.
  - Host name `gpr.local` (mDNS, service `_gpr._tcp`).
* **Endpoints:**

  | Endpoint | Purpose |
  |---|---|
  | `GET /ws` | WebSocket. Binary messages each carry exactly one frame, in both directions. |
  | `GET /api/info` | JSON: gateway version, protocol, clients, frame counter |
  | `POST /api/ota/esp32` | Raw app image. Written to the next OTA slot, then the unit reboots. |
  | `POST /api/ota/stm32` | Raw `.bin`. Stored in the `stmfw` partition, then programmed and verified through the STM32 ROM bootloader (AN3155). |

## 5. BLE (NimBLE)
Service `4750522d-0001-4a8e-9c3d-7a1b2c3d4e5f`:

| Characteristic | UUID | Properties | Content |
|---|---|---|---|
| CMD | `4750522d-0002-…` | write, write-no-rsp | Frame bytes (may be split across writes) |
| EVT | `4750522d-0003-…` | notify | Frame byte stream (MTU-sized chunks). Status, nav, acks; traces decimated when no Wi-Fi client is connected. |
| RTCM | `4750522d-0004-…` | write-no-rsp | Raw RTCM3 → ZED-F9P |

## 6. microSD log format
The file starts with a 16-byte header: `"GPR1LOG\0"`, version (u8), then reserved bytes. After that, raw frames are concatenated. `tools/gpr_tool.py` provides:
* `info`: summary
* `export`: NumPy with trace positions interpolated from NAV by GNSS time
* `segy`: SEG-Y rev 1 with coordinates

HDF5 export (complex spectra, calibration and pose per trace) is a planned app/desktop feature, F-D1.

## 7. Mobile app (iOS / Android) — functional specification
Implemented natively: **iOS** in SwiftUI (`app/ios`) and **Android** in Kotlin/Jetpack Compose (`app/android`). Both follow the shared specification in `docs/08_mobile_apps.md`. The table below is the full functional scope; items marked in 08 as planned (AR overlay, ML auto-detection, migration) come after the v1 apps.

| Screen / module | Function |
|---|---|
| Connect | BLE scan (service UUID) → optional Wi-Fi join → HELLO / version check → OTA offer |
| Live scan | B-scan waterfall, A-scan, gain curve (SEC/AGC), background removal, dewow, colour maps, MARK, depth axis from εr, trace-rate / over-speed / lift-off / RTK status bar |
| Survey setup | Profile (Utility / Concrete / Deep / Custom → `gpr_config_t`), trigger by wheel or time, channels (co-/cross-pol), region policy, antenna pod info |
| Positioning | NTRIP client (caster, mount point, credentials, sends GGA from the NMEA stream) → RTCM relay; lever-arm setup; fix / accuracy display; map with track |
| Calibration | Loop-back, air shot, metal plate, RFI scan, wheel calibration (known distance), magnetometer calibration (figure-8) |
| Processing | Migration (Kirchhoff live window, Stolt F-K post), hyperbola picking → velocity/εr with confidence, auto-detection (ML), polarimetric orientation from HH/HV/VV |
| 3D / map | Grid and free-path surveys, time/depth slices (Hilbert envelope) over satellite imagery, target list with coordinates |
| AR | Targets drawn in the camera view (RTK + ARKit/ARCore anchors), depth labels, virtual paint marks |
| Projects | Sessions, photos, voice and text notes, export (SEG-Y, DZT, CSV, KML/GeoJSON/DXF, PDF report), cloud sync |
| Device | Battery (gauge SOC/SOH, time-to-empty, charge source and PD contract), charge state, ship mode, firmware versions, OTA (ESP32 + STM32), SD log control, compliance log (operator, location, deadman events) |
| Expansion / arrays | Accessory power, sync role, reference-clock source and status, memory add-on info; array setup wizard (master/follower) |
