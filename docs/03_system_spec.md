# 03 — System Specification (GPR-1, Rev A)

## 1. Concept
GPR-1 is a hand-held and cart-mountable **software-defined stepped-frequency CW (SFCW) ground-penetrating radar**. It pairs with an iOS/Android app over Wi-Fi and BLE. The electronics are a single 4-layer (recommended 6-layer) main board, built from catalogue parts, and assembled at JLCPCB with consigned parts from Mouser or DigiKey. Antennas are separate "pods" connected by SMA cables and an ID/calibration bus; the first pod, U500 (250-1200 MHz on soil), is designed in `antenna/`.

```
            ┌──────────── RF (left) ─────────────┐        ┌──────────── digital (right) ─────────────┐
 25 MHz XO ─┤ ADF4351 TX ─► DSA ─► PA ─► SW ─► TX_A/B    │ ESP32-S3 (Wi-Fi/BLE) ◄─► phone app        │
   │        │     └RFOUTB─► pad ─► LT5560 REF ─┐         │ ZED-F9P RTK ◄─ RTCM (phone NTRIP)         │
   │        │ ADF4351 LO ─┬──────────────────┐ │         │ ISM330DHCX + LIS2MDL (IMU/mag)            │
   │        │ RX_A/B ─► SW ─► CAL SW ─► DSA ─► LNA ─► LT5560 MEAS                                  │
   │        │           ▲ loop-back tap    IF 200 kHz ─► THS4521 x2 ─► STM32H723 ADC1+ADC2 (sync)  │
   └────────┴─────────── HSE ──────────────────────────────── STM32H723 (sequencer + DSP + fusion) │
                                                            │ microSD, wheel, handle, pod port, power │
```

## 2. Radar performance targets
| Parameter | Target | Basis |
|---|---|---|
| Synthesis range | 35 MHz – 4.4 GHz (hardware) | ADF4351 |
| Usable band | 50 MHz – 3.0 GHz (antenna-limited; per-pod profiles) | AS179 / TRF37A73 / PE4312 / LT5560 ranges |
| Frequency grid | 200 kHz steps; any start/stop/step on the grid | 25 MHz PFD, MOD = 125 |
| Steps per sweep | 16 – 1024 (typ. 128 / 256 / 512) | firmware |
| IF | 200 kHz (LO = TX + 200 kHz), sampled coherently at 2.0 MS/s (10 samples/cycle) | shared 25 MHz reference |
| Dwell per step | 16 – 512 µs (typ. 64 µs = 128 samples), plus 40–100 µs settling | regulatory dwell cap is configurable |
| Trace rate | ~24 traces/s at 256 steps (full band); ~60 traces/s at 128 steps (fast) | settling-limited |
| Receiver noise figure | ≈ 8 dB (DSA at 0 dB) | cascade, §04 |
| Noise floor per step | ≈ −124 dBm (ENBW 15.6 kHz after 128-sample integration) | §04 |
| Instantaneous input range | −124 … −14 dBm at 0 dB DSA; up to +17 dBm with 31.5 dB DSA | ADC and FDA headroom |
| System dynamic range | > 110 dB (per-step SNR plus 24 dB IFFT coherent gain at 256 steps) | calculation |
| Conducted TX power | −26 … +10 dBm recommended (+14 dBm max) | DSA + PLL level; regulatory policy caps it |
| Range resolution | 5 cm in air (2.95 GHz BW, before window); 1.7 cm at εr = 9 | c / 2B |
| Unambiguous range (256 steps, full band) | 13 m air / 4.3 m at εr = 9 | c / 2Δf |
| Channels | 2 Tx × 2 Rx switch matrix (4 combos, co- and cross-pol) + internal loop-back | AS179 ×3 |
| Calibration | MEAS/REF ratio on every step; loop-back cal on demand and periodic; air/plate cal in the app | |

## 3. Positioning
| Parameter | Target |
|---|---|
| GNSS | u-blox ZED-F9P (L1/L2, multi-constellation), RTK fixed ≈ 1 cm + 1 ppm CEP |
| Corrections | RTCM3 from the phone's NTRIP client → ESP32 → ZED-F9P UART2 |
| Nav rate | 10–20 Hz RTK, 1 PPS |
| Trace time-tag | TIM2 capture of PPS and TIM2-generated EXTINT per sweep (ZED TIM-TM2); < 1 µs |
| IMU | ISM330DHCX 6-axis at 416–833 Hz; LIS2MDL magnetometer at 50–100 Hz |
| Odometry | Quadrature survey wheel, 5 V / open collector, TIM3 encoder mode |
| Fusion | EKF (RTK + IMU + wheel) with antenna lever arm and tilt compensation; dead reckoning through GNSS outages |

## 4. Platform
| Item | Spec |
|---|---|
| MCU | STM32H723ZGT6 (LQFP-144, 114 I/O), 500 MHz Cortex-M7, 1 MB flash, 564 KB RAM, FPU/DSP |
| Wireless | ESP32-S3-WROOM-1-N16R8: Wi-Fi 4 SoftAP/STA (WebSocket stream), BLE 5 (control / NTRIP fallback) |
| Storage | microSD (SDMMC 4-bit), raw frame log; `tools/gpr_tool.py` exports NumPy / SEG-Y (see 05_protocol_and_app.md) |
| USB | USB-C PD sink (STUSB4500): 5 V/3 A, 15 V/3 A, 20 V/2.25 A (45 W); USB FS device (CDC + MSC) on the STM32 |
| Battery | 2S Li-ion (6.0–8.4 V), recommended 2S2P 18650 (7.2 V, 7 Ah, 50 Wh) with pack BMS and 10k NTC |
| Charging | BQ25792 buck-boost NVDC charger: dual input (USB-C PD or 5–18 V DC jack for carts/vehicles), system runs from VSYS while charging, up to 2.8 A charge, ship mode. BQ29209 automatic cell balancing + cell OVP. P-FET reverse-battery protection |
| Fuel gauge | BQ34Z100-R2 Impedance Track: SOC, SOH, remaining mAh, time-to-empty/full (10 mΩ shunt) |
| Power draw | ≈ 4.0 W scanning (0.5 A at 3.3 V digital + 0.5 A at 3.8 V RF, buck efficiency ≈ 90 %) |
| Runtime | ≈ 12 h (2S2P 7 Ah); ≈ 6 h (2S1P 3.5 Ah) |
| User I/O | Handle connector (SCAN deadman + MARK), on-board POWER/SCAN/MARK buttons, RGB LED, buzzer |
| Expansion | Antenna-pod / accessory port: switched 3V3, I²C (ID + calibration EEPROM), interrupt. **Array/cart connector** (2×14 1.27 mm): SPI5, USART6, I²C4, 6 GPIO, 2 ADC inputs, SYNC out/in, PPS out, VSYS 1 A eFuse + 3V3 300 mA, full ESD |
| Reference clock | Onboard 25 MHz XO or **external 10/25 MHz** (SMA in, auto-measured, CSS fallback); buffered **reference out** (SMA) for coherent multi-unit arrays |
| Memory add-on | 2×10 1.27 mm header on OCTOSPIM port 2 (8-bit, DQS) for octal PSRAM / NOR modules, ID EEPROM on SYS I²C |
| Debug | ARM 10-pin SWD, ESP32 UART header, test points |
| OTA | ESP32 native OTA; STM32 reflashed by the ESP32 through the ROM bootloader (USART1, BOOT0/NRST) |

## 5. Regulatory and safety features
* Hold-to-transmit **SCAN deadman** in hardware: the TX PLL RF output is muted unless both the MCU enables it and the trigger is held (74LVC1G02 NOR). Firmware also stops sweeping 10 s after release.
  > **What it does and does not guarantee.** The deadman reaches the ADF4351's `PDB_RF` pin, and the datasheet specifies **−40 dBm still present at the output with the mute asserted**: an attenuation state, not an RF kill. The SCAN trigger therefore also gates the PA power-down (`TXAMP_PD = TXAMP_PD_MCU OR TRIG_N`, 74LVC1G32), so releasing it powers the TRF37A73 down in hardware whatever the firmware is doing.
* Firmware **regulatory policy table** per region (FCC / ETSI / custom): max conducted power, max dwell per step, exclusion bands (ILS 328.6–335.4 MHz, aeronautical 960–1215 MHz, GNSS L5/L2/L1), and logging of every emission session.
* **Lift-off detection**: the direct-wave amplitude is monitored every sweep and TX is muted when the antenna leaves the ground.
* **RFI listen-before-transmit**: a periodic TX-off sweep builds an occupancy map; occupied bins are skipped or down-weighted.
* TX DSA powers up at 31.5 dB attenuation and the TX amplifier powers up disabled.
* SFCW GPR in the US needs an FCC waiver or a Part 5 experimental licence.

## 6. Environmental and mechanical (design intent)
* Operating temperature: −10 … +50 °C. Charging 0 … 45 °C (NTC window 0–60 °C, set in firmware).
* Enclosure IP65. The ESP32 PCB-antenna end sits behind a plastic window. The GNSS antenna is external on the mast (SMA).
* Board target size: 160 × 100 mm, 6-layer stack-up recommended (L2 and L5 solid GND), 50 Ω CPWG for RF.
