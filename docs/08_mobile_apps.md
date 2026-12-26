# 08 — Mobile Apps (iOS SwiftUI · Android Kotlin/Compose)

Two native apps that talk to the GPR-1 through the ESP32 gateway: **Wi-Fi WebSocket** (`ws://gpr.local/ws`, or `ws://192.168.4.1/ws` on the SoftAP) for live traces, and **BLE** for control, status and the NTRIP fallback. Both apps implement the same modules with the same names, so behaviour and file formats are identical.

Battery information comes from the on-board BQ34Z100 fuel gauge (POWER_INFO frames). It is shown **only in the app**: in the scan status bar and on the Device screen. The unit itself has no gauge display. Its only indicator is the RGB status LED.

## 1. Architecture
| Module | iOS (`app/ios/GPR1/`) | Android (`app/android/app/src/main/java/com/gpr1/app/`) | Responsibility |
|---|---|---|---|
| Protocol | `Core/Protocol.swift`, `Core/Messages.swift` | `core/Protocol.kt`, `core/Messages.kt` | CRC-16/CCITT-FALSE, frame encode, streaming decoder, typed decode/encode of every message |
| Processing | `Core/Processing.swift` | `core/Processing.kt` | FFT/IFFT, spectrum → time trace, dewow, background removal, gain (linear/exp/AGC), colour maps, depth axis, hyperbola velocity fit |
| Recorder / export | `Core/Recorder.swift`, `Core/Export.swift` | `core/Recorder.kt`, `core/Export.kt` | Session files in the SD log format (`GPR1LOG`), SEG-Y rev 1 export, CSV track export |
| NTRIP | `Core/Ntrip.swift` | `core/Ntrip.kt` | NTRIP v1/v2 client, chunked transfer, periodic GGA upload, RTCM relay |
| Transport | `Transport/WebSocketTransport.swift`, `Transport/BLETransport.swift` | `transport/WebSocketTransport.kt`, `transport/BleTransport.kt` | Byte pipes; BLE writes chunked to the MTU; RTCM goes to the RTCM characteristic on BLE and as `RTCM` frames on Wi-Fi |
| Session | `Session/DeviceSession.swift` | `session/DeviceSession.kt` | Connection state, sequence numbers, latest HELLO/STATUS/POWER/EXP/config, trace ring buffers per channel, nav track, marks, log |
| UI | `Views/*.swift` | `ui/*.kt` | Tabs below |

## 2. Screens
1. **Connect** (sheet at launch, re-openable): BLE scan filtered on the service UUID; "Wi-Fi" connect by host. Shows HELLO (serial, firmware, capabilities) once connected.
2. **Scan**:
   * Live B-scan waterfall. The channel selector only appears when more than one channel is enabled.
   * A-scan of the last trace.
   * Status bar: battery % from the fuel gauge, with a charging bolt and the input source; RTK fix; trace rate; SCAN deadman; errors.
   * Buttons: Start/Stop, Mark, Record.
   * Processing drawer: dewow, background removal, gain type and amount, contrast, colour map, dielectric constant εr (sets the depth axis).
   * Hyperbola tool: tap the apex, then a point on a limb. The app fits εr and offers "apply".
3. **Survey**:
   * Profiles: Utility (100–1600 MHz, 256 steps), Concrete (500–3000 MHz, 512 steps), Deep (50–800 MHz, 256 steps), Custom.
   * Frequency range, steps, stacks, dwell, TX power, RX attenuation (auto).
   * Trigger: time, wheel or SYNC_IN; spacing or period.
   * Channels, region (FCC/ETSI/LAB), output format, window, RFI avoid, lift-off mute, SD log.
   * Send = SET_CONFIG. The effective config echoed back is displayed.
4. **Map**: GNSS track from NAV (footprint position), marks, current accuracy and fix type, lever arm / wheel calibration (SET_NAV). Map provider: MapKit (iOS) and osmdroid/OpenStreetMap (Android, no API key).
5. **Positioning / NTRIP**:
   * Caster host, port, mount point, user, password (Keychain / EncryptedSharedPreferences), and an NTRIP version selector.
   * Connect/disconnect, with bytes/s shown and the age of corrections.
   * GGA is sent every 10 s. It is the latest GGA sentence from GNSS_RAW if one has arrived, otherwise synthesized from NAV.
6. **Calibrate**: loop-back, air shot, metal plate, RFI listen, RX auto-range → CALIBRATE; shows CAL_RESULT; RFI map bar chart.
7. **Device**:
   * **Battery** (fuel gauge):
     * SOC %, SOH %, remaining and full mAh, time to empty and time to full.
     * Pack and charger temperatures.
   * **Charging:**
     * Input source (USB-C / DC) and the PD contract (V/A).
     * VBUS/IBUS/VSYS/VBAT/IBAT, charge state and fault bits.
   * **Power:** radar sleep, reboot, power off, ship mode. Power off and ship mode need confirmation.
   * **Firmware:** STM32/ESP32 versions and OTA upload (file picker → HTTP POST to `/api/ota/esp32` or `/api/ota/stm32`; Wi-Fi only).
   * **SD log** start/stop.
   * **Expansion:**
     * Accessory power.
     * Sync role (off/master/follower) and SYNC_IN edge.
     * Reference (onboard/external) and CLK_OUT.
     * EXP_STATUS: reference in use, measured CLK_IN, sync counters, memory add-on ID and size.
   * **Console:** LOG_TEXT messages.
8. **Projects**: recorded sessions (name, date, traces, duration); share raw `.gpr`, SEG-Y (`.sgy`, time-domain traces with coordinates) and CSV track (`idx,t_gnss_ns,lat,lon,h_m,channel,flags`); delete.

## 3. Protocol reference (packed, little-endian; sizes checked against the C header)
Frame: `u16 magic 0x5047 | u8 type | u8 flags | u16 len | u16 seq | payload | u16 crc` where crc = CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF, no reflection, no xor-out) over header + payload, stored little-endian. Max payload 12288.

| Struct (bytes) | Fields in order |
|---|---|
| HELLO 0x01 (30) | u8 proto_version, u8 board_rev, u16 fw_stm32, u16 fw_esp32, u32 serial, u32 capabilities, char name[16] |
| STATUS 0x02 (28) | u32 uptime_ms, u16 vbat_mv, i16 ibat_ma, u8 soc_pct, u8 charge_state, i8 temp_board_c, u8 radar_state, u8 deadman, u8 gnss_fix, u8 gnss_sats, u8 pod_present, u16 errors, u16 trace_rate_x10, u32 traces_total, u32 sd_free_mb |
| CONFIG 0x20/0x29 (32) | u32 f_start_khz, u32 f_stop_khz, u16 n_steps, u16 dwell_samples, u16 settle_us, i8 tx_power_dbm, u8 rx_att_halfdb (0xFF auto), u8 channels, u8 stacks, u8 trigger, u8 out_fmt, u16 trace_spacing_mm, u16 trace_period_ms, u8 region, u8 window, u16 time_samples, u8 rfi_avoid, u8 liftoff_mute, u8 log_sd, u8 reserved |
| TRACE 0x10 header (44) | u32 trace_idx, i64 t_gnss_ns, u32 t_local_us, i32 wheel_counts, u8 channel, u8 out_fmt, u16 n, u32 f_start_khz, u32 f_step_khz, f32 scale, u16 flags, u8 tx_att_halfdb, u8 rx_att_halfdb, u16 nav_seq, u16 reserved; then fmt 0: n×(i16 I, i16 Q)×scale, fmt 1: n×i16×scale (time trace, dt = 1/(n·f_step)), fmt 2: n×(f32 I, f32 Q) |
| NAV 0x11 (40) | i64 t_gnss_ns, i32 lat_e7, i32 lon_e7, i32 h_msl_mm, u16 h_acc_mm, u16 v_acc_mm, i16 roll_cdeg, i16 pitch_cdeg, u16 heading_cdeg, i16 speed_mms, i32 along_track_mm, u8 fix, u8 source, u16 reserved |
| MARK 0x12 (16) | u32 trace_idx, i64 t_gnss_ns, u8 kind, u8 reserved[3] |
| RFI_MAP 0x13 | u16 n, then n × u8 occupancy |
| CAL_RESULT 0x14 (16) | u8 kind, u8 result, u16 n, f32 time_zero_ns, f32 direct_wave_dbfs, u8 rx_att_halfdb, u8 reserved[3] |
| POD_INFO 0x15 (40) | u8 eui48[6], u16 model, u32 f_min_khz, u32 f_max_khz, i16 phase_center_mm, u16 separation_mm, i16 time_zero_ps, u8 pol_a, u8 pol_b, char name[16] |
| GNSS_RAW 0x16 | ASCII NMEA lines or TIM-TM2 records |
| POWER_INFO 0x17 (32) | u16 vbus_mv, u16 ibus_ma, u16 vsys_mv, u16 vbat_mv, i16 ibat_ma, u8 input (0 none, 1 USB-C, 2 DC), u8 charge_state, u16 pd_mv, u16 pd_ma, u8 soc_pct (0xFF = no gauge), u8 soh_pct, u16 remaining_mah, u16 full_mah, u16 time_to_empty_min (0xFFFF = n/a), u16 time_to_full_min, i8 pack_temp_c, i8 charger_temp_c, u16 charger_faults, u16 reserved |
| EXP_STATUS 0x18 (32) | EXP_CFG (8), u32 ref_hz, u32 ext_measured_hz, u32 sync_in_count, u32 sync_out_count, u32 xmem_jedec_id, u32 xmem_size_kb |
| EXPANSION 0x2B cfg (8) | u8 acc_power, u8 sync_role, u8 sync_in_falling, u8 ref_sel, u8 clk_out, u8 reserved[3]; empty payload = status request |
| CALIBRATE 0x23 | u8 kind: 0 loop-back, 1 air, 2 plate, 3 RFI, 4 RX auto |
| POWER 0x25 | u8 action: 0 off, 1 radar sleep, 2 reboot, 3 bootloader, 4 ship mode |
| LOG 0x26 (32) | u8 start, char name[31] |
| SET_NAV 0x28 (12) | i16 lever_x_mm, i16 lever_y_mm, i16 lever_z_mm, u16 wheel_counts_per_m, u8 imu_mount, u8 reserved[3] |
| BEEP 0x2A | u16 ms |
| ACK 0x30 (4) | u8 acked_type, u8 code (0 ok, 1 crc, 2 param, 3 busy, 4 regulatory), u16 acked_seq |
| START 0x21, STOP 0x22, PING 0x31, GET_CONFIG 0x29 | empty |
| RTCM 0x24 | raw RTCM3 bytes (≤ 1024 per frame) |

Enumerations:

| Enumeration | Values |
|---|---|
| charge_state | 0 none, 1 pre, 2 fast, 3 taper, 4 done, 5 fault |
| radar_state | 0 idle, 1 armed, 2 scanning, 3 cal, 4 RFI, 5 fault |
| gnss_fix | 0 none, 2 2D, 3 3D, 4 DGNSS, 5 RTK float, 6 RTK fixed |
| channels | bit0 TA-RA, bit1 TA-RB, bit2 TB-RA, bit3 TB-RB, bit4 loop-back |
| trigger | 0 time, 1 wheel, 2 manual, 3 SYNC_IN |
| out_fmt | 0 CI16 spectrum, 1 I16 time, 2 CF32 spectrum |
| region | 0 FCC, 1 ETSI, 2 LAB |

Capability bits: RTK 0, IMU 1, WHEEL 2, SD 3, DUAL_TX 4, DUAL_RX 5, LOOPBACK 6, EXPANSION 7, EXT_REF 8, XMEM 9, FUEL_GAUGE 10, USB_PD 11.

Error bits:

| Bit | Error |
|---|---|
| 0 | PLLT unlock |
| 1 | PLLL unlock |
| 2 | ADC overrun |
| 3 | clip |
| 4 | SD |
| 5 | GNSS |
| 6 | IMU |
| 7 | battery low |
| 8 | lift-off |
| 9 | regulatory |
| 10 | link |
| 11 | charger |
| 12 | reference clock lost |

Trace flags: bit0 clipped, bit1 lift-off, bit2 RFI-interpolated, bit3 PLL unlock, bit4 calibrated, bit5 marked.

BLE (service `4750522d-0001-4a8e-9c3d-7a1b2c3d4e5f`):

| Characteristic | UUID | Use |
|---|---|---|
| CMD | `4750522d-0002-4a8e-9c3d-7a1b2c3d4e5f` | write |
| EVT | `4750522d-0003-4a8e-9c3d-7a1b2c3d4e5f` | notify; frame byte stream |
| RTCM | `4750522d-0004-4a8e-9c3d-7a1b2c3d4e5f` | write without response; raw RTCM |

Request MTU 247 and split writes to MTU − 3.

### Test vectors (from `tools/gpr_tool.py`)
| Case | Bytes (hex) |
|---|---|
| CRC of ASCII `123456789` | `0x29B1` |
| PING, seq 1, empty | `47503100000001007cb3` |
| EXPANSION, seq 0x1234, cfg (1,1,0,1,1) | `47502b00080034120101000101000000f1bc` |
| SET_CONFIG, seq 7, `gpr_tool.default_config()` | `4750200020000700a086010040ac2700000178003c00f6ff0101000114000000000100040101010000bf` |

## 4. Processing definitions (both apps)
* **Spectrum → time:**
  * The time length N = `time_samples` (default 1024) must be a power of two.
  * Place bin k at index k, apply a Hann window over the n valid bins, zero-pad to N, and take the inverse FFT.
  * Take the real part. Sample period dt = 1 / (N · f_step).
* **Dewow:** subtract a centred running mean, window W samples (default 31).
* **Background removal:** subtract the mean of the last B traces of the same channel (default 64; 0 = off).
* **Gain:** g(t) = (1 + a·t_ns) · exp(b·t_ns), with a linear and b exponential. AGC: divide by the RMS in a sliding window of W_agc samples.
* **Display:**
  * Symmetric clip at ±(contrast × robust σ), where σ = 1.4826·MAD of the column.
  * Map to the colour map: gray, seismic (blue-white-red) or viridis-like.
* **Depth:** d = c·t / (2·√εr), c = 0.2998 m/ns.
* **Hyperbola fit:** two-way time t(x) = √(t0² + (2x/v)²). From the apex (x0, t0) and a limb point (x1, t1), v = 2|x1 − x0| / √(t1² − t0²) and εr = (c/v)². x comes from NAV along-track distance, or trace spacing when unavailable.

## 5. Files
* `.gpr` session:
  * The first 16 bytes are `"GPR1LOG\0"`, version 1, then 7 reserved bytes.
  * After that, every received frame is stored verbatim (same format as the microSD log).
  * `tools/gpr_tool.py` reads the file directly.
* **SEG-Y:**
  * Rev 1, big-endian. 3200-byte EBCDIC-free ASCII text header and a 400-byte binary header (sample interval in ps/1000, format 5 IEEE float).
  * 240-byte trace headers: X/Y = lon/lat × 1e4 with scalar −10000, coordinate units 2.
  * Only time-domain traces are exported; spectra are converted with the processing IFFT first.

## 6. Scope of v1 and planned additions
**Implemented in both apps:**
* Connect (BLE and Wi-Fi).
* Live B-scan and A-scan with processing, depth axis and hyperbola εr fit.
* Survey configuration and profiles; calibrations and RFI map.
* Map with RTK track and marks; NTRIP relay with GGA; lever arm and wheel calibration.
* Fuel gauge and charging detail; power actions including ship mode; OTA; SD logging.
* Expansion, array sync and reference clock; console.
* Session recording, SEG-Y and CSV export.

**Planned** (from the functional spec in 05, not in v1):
* Migration: live Kirchhoff and Stolt F-K.
* Time and depth slices, and 3D grids.
* ML auto-detection.
* AR overlay (ARKit/ARCore).
* Photos and voice notes; DXF, KML and PDF reports.
* Cloud sync.
