# 02 — Feature Set

Legend: **HW** = needs board hardware · **FW** = STM32/ESP32 firmware · **APP** = iOS/Android app.
Tier: ● core (v1) · ◆ advanced (v1, may land in later firmware) · ★ differentiator (not offered by current products, or not integrated this way)

## A. Radar core
| ID | Feature | Tier | Where | Notes |
|---|---|---|---|---|
| F-R1 | Software-defined SFCW, 35 MHz–4.4 GHz synthesis (antenna-limited 50 MHz–3 GHz) | ● | HW/FW | Two ADF4351 synthesizers (TX, LO). Low-IF heterodyne receiver at 200 kHz |
| F-R2 | VNA-style **reference channel** (MEAS/REF ratio every step) | ● | HW/FW | Cancels the random PLL phase on each relock and TX amplitude drift |
| F-R3 | 2 Tx × 2 Rx **switch matrix** (co-pol / cross-pol / dual-offset) | ◆ | HW/FW | 4 channel combinations, time-multiplexed per sweep |
| F-R4 | **Internal loop-back calibration path** | ● | HW/FW | Tracks time-zero and gain drift without the user doing anything |
| F-R5 | Programmable **Tx power** (31.5 dB DSA + PLL output level) and **Rx attenuation** (31.5 dB DSA) | ● | HW/FW | Keeps the direct wave out of compression and sets regulatory power |
| F-R6 | Profiles: *Utility* (50–1000 MHz), *Concrete* (400–3000 MHz), *Deep* (50–400 MHz), *Custom* | ● | FW/APP | Step count, dwell, averaging and band are chosen per profile |
| F-R7 | **Multi-band synthesis from one sweep**: shallow high-res and deep low-freq images fused per depth | ★ | FW/APP | SFCW version of dual-frequency "blend" |
| F-R8 | **RFI-aware stepping**: listen-before-transmit per step, skip or down-weight occupied bins, fill the gaps by interpolation | ★ | FW | Tx-off measurement uses the same receive chain |
| F-R9 | **Regulatory policy engine**: per-region exclusion bands (ILS, aeronautical, GNSS), maximum dwell, power cap, logged | ★ | FW | Table-driven so it can be updated OTA |
| F-R10 | **Hold-to-scan deadman** (FCC/ETSI 10 s rule) enforced in hardware (RF enable gate) and firmware | ● | HW/FW | |
| F-R11 | **Lift-off / ground-contact detection** from the direct-wave amplitude, auto-mutes Tx | ★ | FW | No extra sensor needed |
| F-R12 | Coherent averaging / stacking 1–256 | ● | FW | |

## B. Positioning and georeferencing
| ID | Feature | Tier | Where | Notes |
|---|---|---|---|---|
| F-P1 | Multi-band **RTK GNSS** (u-blox ZED-F9P), cm-level | ● | HW | L1/L2, 20 Hz |
| F-P2 | **Phone-as-NTRIP-client**: the app pulls RTCM3 corrections over cellular and relays them via Wi-Fi/BLE → ESP32 → ZED-F9P UART2 | ★ | APP/FW | No radio modem or second device needed |
| F-P3 | **Hardware trace timestamping**: every sweep pulses ZED-F9P EXTINT (TIM-TM2, ns resolution) and is captured against PPS | ★ | HW/FW | Trace-to-position alignment error below 1 ms |
| F-P4 | Survey **wheel encoder** input (quadrature, 5 V/OC compatible) | ● | HW | Distance-triggered sweeps |
| F-P5 | 6-DoF **IMU** (ISM330DHCX) + magnetometer (LIS2MDL) | ● | HW | |
| F-P6 | **EKF fusion: RTK + IMU + wheel**, with antenna **lever-arm and tilt compensation** | ★ | FW/APP | The GNSS antenna sits on a mast; the radar footprint position is what gets logged |
| F-P7 | Coast through GNSS outages (trees, buildings) on wheel + IMU dead reckoning, with ARKit/ARCore visual odometry from the phone as an optional extra input | ★ | APP | |
| F-P8 | Always-on backup rail for GNSS (V_BCKP) → hot start and fast RTK re-fix | ● | HW | |
| F-P9 | Grid, line and **free-path** survey modes | ● | APP | |

## C. Processing (on device and in the app)
| ID | Feature | Tier | Where |
|---|---|---|---|
| F-S1 | Real-time IFFT with windowing, calibration, and ratio to REF | ● | FW (STM32 FPU) |
| F-S2 | Dewow, time-zero, background removal (mean / median / windowed), band-pass | ● | FW/APP |
| F-S3 | Gain: SEC, AGC, user curve | ● | APP |
| F-S4 | **Automatic hyperbola detection → velocity/εr map**; depth shown ± confidence | ★ | APP |
| F-S5 | Migration: Kirchhoff (live, windowed), Stolt F-K (post) | ◆ | APP |
| F-S6 | **Polarimetric pipe-orientation estimate** from HH/HV/VV channels | ★ | APP |
| F-S7 | 3D volume, time/depth slices (Hilbert envelope), C-scan on a map | ◆ | APP |
| F-S8 | ML target classification (pipe / rebar / void / tank) with uncertainty, trained on gprMax synthetics plus field data | ★ | APP |
| F-S9 | **Expected-depth / soil prediction** from spectral attenuation and the surface reflection | ★ | APP |

## D. Data
| ID | Feature | Tier | Where |
|---|---|---|---|
| F-D1 | **Open raw format** (HDF5: complex spectra, REF, calibration, per-trace pose/covariance, RFI mask, processing history) | ★ | FW/APP |
| F-D2 | Export: SEG-Y, DZT, DT1, CSV, KML/GeoJSON/DXF targets, PDF report | ● | APP |
| F-D3 | microSD raw logging on the device (redundant to the phone) | ● | HW/FW |
| F-D4 | USB-C mass-storage / CDC offload | ◆ | HW/FW |
| F-D5 | Cloud project sync | ◆ | APP |

## E. App / UX
| ID | Feature | Tier |
|---|---|---|
| F-A1 | Live B-scan, A-scan and gain controls, with markers from the MARK button | ● |
| F-A2 | **AR view**: detected utilities drawn in the camera view, anchored by RTK + ARKit/ARCore, depth labels | ★ |
| F-A3 | Map view with the C-scan/targets on satellite imagery | ● |
| F-A4 | **In-app QA coach**: over-speed warning, coverage gaps, lift-off, RTK float/fix status | ★ |
| F-A5 | Photo, voice and text annotations tied to position | ● |
| F-A6 | Compliance log (operator, location, deadman events) for §15.525 | ★ |

## F. Platform
| ID | Feature | Tier | Where |
|---|---|---|---|
| F-H1 | Wi-Fi (≈1–3 MB/s live stream) + BLE (control, NTRIP fallback) via ESP32-S3 | ● | HW |
| F-H2 | **OTA updates for both MCUs**: the ESP32 flashes the STM32 through its ROM bootloader (USART1, BOOT0/NRST control) | ★ | HW/FW |
| F-H3 | **Smart antenna pods**: an I²C ID EEPROM in each pod stores the model, serial, phase centre, time-zero and calibration, and is auto-loaded | ★ | HW/FW | Implemented; the first pod (U500, 250-1200 MHz on soil) is in `antenna/` |
| F-H4 | 2S Li-ion, USB-C PD (45 W) + DC-jack charging with NVDC power path (scan while charging), cell balancing, reverse-battery protection, ship mode, 8+ h runtime | ● | HW |
| F-H8 | Fuel gauge (BQ34Z100-R2): true SOC/SOH and time-to-empty in the app | ● | HW/FW |
| F-H9 | **Array / cart expansion bus**: SPI, UART, I²C, 6 GPIO, 2 analog inputs, switched 1 A power, sync in/out and PPS out | ★ | HW/FW |
| F-H10 | **External reference in/out** (10/25 MHz): phase-coherent multi-unit arrays and GPSDO-locked operation | ★ | HW/FW |
| F-H11 | OCTOSPI memory add-on header (octal PSRAM / NOR) for on-device 3D processing and long buffers | ◆ | HW |
| F-H5 | Soft power button (press on, long-press off) | ● | HW |
| F-H6 | Status RGB LED, buzzer, haptic-like audio target tones | ● | HW |
| F-H7 | Accessory port (I²C + GPIO + 3V3) for sensors: temperature, a passive 50/60 Hz utility detector, or an EM locator | ◆ | HW |

## What is intentionally *not* in v1
* Tx→Rx analog cancellation loop. Better antennas plus the Rx DSA are cheaper. A footprint-level upgrade path is noted in the block design.
* A true simultaneous multichannel receiver. v1 time-multiplexes; a v2 option adds a third mixer and ADC channel.
* FPGA. The STM32H7's FPU handles 256-point FFTs at over 1 kHz, far more than the synthesizers can supply.
