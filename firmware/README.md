# Firmware

## STM32H723ZGT6 radar controller (`stm32/`)
**Build** (Arm GNU Toolchain 13+ and CMake/Ninja; STM32Cube HAL, CMSIS and FatFs are fetched at the pinned tags):
```bash
cd firmware/stm32
cmake -B build -G Ninja -DCMAKE_TOOLCHAIN_FILE=cmake/gcc-arm-none-eabi.cmake -DCMAKE_BUILD_TYPE=Release
cmake --build build          # gpr_stm32.elf/.bin/.hex
```

**Flash:**
* Over SWD with STM32CubeProgrammer, OpenOCD or a J-Link on the 10-pin header, or
* over Wi-Fi: `curl --data-binary @build/gpr_stm32.bin http://gpr.local/api/ota/stm32`. The ESP32 programs and verifies the STM32 through the ROM bootloader.

| Module | Role |
|---|---|
| `radar/adf4351.*` | Register computation (200 kHz grid, exact 200 kHz IF; MOD 125 at 25 MHz or 50 with an external 10 MHz reference) |
| `radar/freqplan.*` | Sweep plan, regulatory policy per region (exclusion bands, power and dwell caps), RFI mask |
| `radar/dsp.*` | Coherent IF demodulation, MEAS/REF ratio, Burg-AR notch filling, calibration, windowed IFFT, metrics |
| `radar/frontend.*` | Power sequencing, PLL/DSA SPI, TX power mapping, switch matrix, TX enable |
| `radar/sweep.*` | ISR-driven sequencer (retune → settle TIM7 → TIM6-triggered dual-ADC DMA → demodulate). Post-processing: stacking, drift and calibration correction, lift-off, auto-ranging, trace emission, calibrations. |
| `nav/ubx.*`, `nav/gnss.*` | ZED-F9P config, NAV-PVT/TIM-TM2 parsing, PPS time transfer, per-sweep EXTINT marks |
| `nav/ekf.*`, `nav/navtask.*` | Mahony AHRS + position/velocity KF (RTK, IMU, wheel), lever arm, 20 Hz NAV |
| `app/link.*` | SPI4 DMA stream to the ESP32, UART command RX |
| `app/cmd.*` | Command handling |
| `app/ui.*` | LED, buzzer, buttons, soft power |
| `app/charger.*` | BQ25792 NVDC charger: ADC telemetry, input limit per source (PD contract / DC jack), ship mode |
| `app/pdsink.*` | STUSB4500 PD contract readout → charger USB input limit |
| `app/gauge.*` | BQ34Z100-R2 SOC / SOH / remaining capacity / time-to-empty |
| `app/refclk.*` | External 10/25 MHz reference: measure on TIM8_ETR, switch the mux and PLLs via HSI, CSS fallback, CLK_OUT |
| `app/expansion.*` | Accessory power, SYNC_OUT (TIM23 one-pulse per sweep), SYNC_IN (TIM24 capture → follower trigger), status |
| `app/xmem.*` | Memory add-on probe over OCTOSPIM port 2 (JEDEC ID, size) |
| `app/pod.*` | Antenna pod EEPROM |
| `app/sdlog.*` + FatFs | Raw frame logging |

**Tests:**
```bash
make -C tests run            # 42 host tests incl. a full SFCW simulation with random PLL phases
tools/syntax_check.sh        # clang cross type-check against the real HAL headers
```

**Not yet implemented:**
* USB device class (CDC/MSC) on the STM32. The USB-C data lines are wired to PA11/PA12.
* A persistent calibration store in flash. Calibrations currently live in RAM and are repeated per session.
* Device drivers for specific memory add-on modules (octal DTR / memory-mapped mode) and expansion accessories. The bus, probe and handles are in place.
* One-time programming helpers for the STUSB4500 NVM and the BQ34Z100 data flash (done with the vendor tools at bring-up).

**Clock note.** `HSE_VALUE` is the run-time variable `board_hse_hz`, force-included into every file via `Core/Inc/board_hse.h`, so HAL clock maths stays correct on an external 10 MHz reference.

## ESP32-S3 gateway (`esp32/`)
```bash
cd firmware/esp32
idf.py set-target esp32s3
idf.py build flash monitor   # ESP-IDF 5.2+, mdns fetched via the component manager
```

| File | Role |
|---|---|
| `stm_link.*` | SPI slave (4 KB DMA, handshake IO14) + UART1 to the STM32 |
| `router.*` | Frame fan-out: WebSocket clients, BLE notify, RTCM → ZED |
| `net.*` | SoftAP `GPR-1-xxxx`, mDNS `gpr.local`, `/ws`, `/api/info`, `/api/ota/esp32`, `/api/ota/stm32` |
| `ble.*` | NimBLE GATT service (CMD / EVT / RTCM) |
| `gnss_rtcm.*` | ZED-F9P UART2: RTCM in, NMEA out |
| `stm32_flash.*` | AN3155 bootloader programming with read-back verify |

The protocol is in `common/gpr_protocol.h`; see `docs/05_protocol_and_app.md`.
