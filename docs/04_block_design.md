# 04 — Block Design Documentation

This document explains the design decisions behind every schematic sheet. Sheet numbers match the reference designators: power `1xx`, MCU `2xx`, synth `3xx`, TX `4xx`, RX `5xx`, IF `6xx`, wireless `7xx`, GNSS/IMU `8xx`, I/O `9xx`. The schematic is generated from `tools/schgen/` (see `hardware/README.md`). Values quoted here are the ones the design-rule checker verifies (`07_verification.md`).

---

## 1. Architecture: why SFCW with a reference channel
* **Two synthesizers.** One ADF4351 is the transmitter (**TX**, frequency f). The other is the local oscillator (**LO**, f + 200 kHz). Both share one reference (the onboard 25 MHz XO, or an external 10/25 MHz reference selected by a mux), so the 200 kHz IF is exact and coherent with the ADC sample clock: the STM32 HSE is driven by the same mux output.
* **Reference channel.** A fractional-N PLL comes up with a random phase every time it relocks. The **REF mixer** therefore sees the TX signal (RFOUTB of the TX PLL, the same output divider as RFOUTA) mixed with the same LO. The complex ratio **MEAS/REF** at each step cancels:
  - the TX and LO relock phase,
  - PLL output-level drift,
  - most of the synthesizer phase noise.

  This is the VNA technique. It is what makes a cheap-PLL SFCW radar coherent.
* **Low IF, not zero IF.** 200 kHz avoids DC offsets and 1/f noise and needs no IQ mixer. At 2 MS/s there are exactly 10 samples per IF cycle. A single-bin DFT (Goertzel) gives I/Q. With many IF cycles per dwell, it rejects IF harmonics, which alias to other bins.
* **Harmonics.** The ADF4351 outputs are square-ish. Products from TX harmonic k with LO harmonic k fall at k × 200 kHz, not at the IF, so the single-bin demodulator rejects them. The 470 kHz IF bandwidth and the 1 nF/47 Ω RC before the ADC attenuate them further before aliasing.

## 2. Sheet 3 — Reference clock & synthesizers
| Block | Design |
|---|---|
| Clock | ECS-2520MV-250 25 MHz CMOS XO on its own TPS7A2033 (+3V3_CLK) → 22 Ω → **74LVC2G157 reference mux** (A = XO, B = CLK_EXT from the expansion sheet, select = CLK_SEL with 10 k pull-down so the XO is the default) → 74LVC3G34 (3 buffers) → 33 Ω source terminations → TX REFIN, LO REFIN (1 nF AC-coupled), STM32 PH0 (HSE bypass). The mux output also leaves as CLK_REF for the CLK_OUT driver. |
| PLL supply | One TPS7A2033 per PLL (+3V3_PLLT, +3V3_PLLL) from +3V8_RF, enabled by the MCU (PLLT_EN / PLLL_EN, 100 k pull-downs). There is one 100 n at each supply pin, 10 p at each VVCO pin, and 10 µ bulk. VP, VVCO, DVDD and SDVDD all equal AVDD (datasheet). |
| Loop filter | EV-ADF4351EB1Z values for 25 MHz PFD: C1 2.7 nF, R1 360 Ω + C2 47 nF, R2 1 kΩ, C3 680 pF. With ICP 2.5 mA and RSET 4.7 kΩ this gives ≈ 35 kHz loop bandwidth. |
| Outputs | Open-collector outputs biased by 51 Ω to VVCO with 1 nF DC blocks, which is broadband down to 35 MHz (inductor chokes would limit the low end). Unused complementary outputs get an identical 51 Ω load for balance. |
| TX PLL | RFOUTA+ → TX chain. RFOUTB+ → REF mixer. **PDBRF is driven by the hardware deadman** (TX_RF_GATE). |
| LO PLL | RFOUTA+ → MEAS mixer LO. RFOUTB+ → REF mixer LO. Using both outputs saves a 6 dB splitter. |
| Control | Shared RF_SCK/RF_MOSI (330 Ω series at the MCU, which also limits back-powering an unpowered PLL) plus individual LE lines. CE is tied high because power gating is done by the LDO. LD goes to the MCU, MUXOUT to a test point. |

**Register plan (firmware):**
* PFD 25 MHz (R = 1, no doubler), MOD = 125, giving 200 kHz VCO resolution. Output divider D = 1…64 keeps the VCO in 2.2–4.4 GHz.
* Prescaler 8/9 above 3.6 GHz.
* Band-select clock divider 50 in high mode (R3 DB23 = 1), so band select takes 20 µs.
* Digital lock detect on LD (R5 = 01).
* ICP code 7 (2.5 mA).
* ABP 6 ns, LDF/LDP fractional settings.
* Writes go R5…R0 at init, then R4 (divider) → R1 → R0 per step.

## 3. Sheet 4 — TX chain
TX_RF → **PE4312** DSA (0–31.5 dB in 0.5 dB steps, serial; powers up at 31.5 dB because all parallel bits are tied high) → 1 nF → **TRF37A73** gain block (12 dB, OP1dB 14.5 dBm, PWDN pulled high so it is off by default) → 1 nF → tap node → 1 nF → **AS179** SPDT → 1 nF → PGB1010603 ESD → edge SMA **TX_A / TX_B**.

* **Bias tee on the gain block.** It uses a 100 nH high-SRF 0603 inductor in series with a 1 µH 0805. The two chokes together stay above 300 Ω from 50 MHz to 3 GHz; one 100 nH choke is only 31 Ω at 50 MHz.
* **Loop-back tap.** 1 kΩ series into a 10 dB π pad (95.3/71.5/95.3 Ω) gives about −36 dB coupling into RX_CAL. The internal calibration path tracks time-zero and gain drift of PA + LNA + mixers with temperature.
* **+3V3_RF LDO** (TPS7A2033, RF_EN) feeds all front-end parts, about 140 mA.

### TX level plan
| Stage | Gain / loss | Output at max | Output at min |
|---|---|---|---|
| ADF4351 RFOUTA (51 Ω bias, 50 Ω load) | +5 / −4 dBm programmable | +5 dBm | −4 dBm |
| DC blocks + trace | −0.3 dB | +4.7 | −4.3 |
| PE4312 | −1.5 dB IL, 0…−31.5 dB | +3.2 | −37.3 |
| TRF37A73 | +12 dB (P1dB 14.5) | +15.2 (compressed) | −25.3 |
| Tap + AS179 + ESD + SMA | −0.8 dB | **+14.4 dBm** | **−26.1 dBm** |

Recommended operating maximum is +10 dBm (≥ 4 dB back-off for harmonics). The regulatory policy caps the setting per region.

> **Correction (2026-09-19).** The flat 10.5 dB SSB noise figure assumed below at a 200 kHz IF is
> not supported by any datasheet reviewed, including the LT5560's own: its Table 8 gives 11.6 dB DSB
> from a 200 MHz input but **22 dB from 90 MHz** for the 450 kHz IF circuit. Mixer noise figure rises
> steeply as the RF approaches the IF, so the sensitivity figure in `03_system_spec.md` §2
> (-124 dBm/step) is optimistic at the bottom of the band. Treat the budget below as valid in the
> mid-band and measure the low end on the first board. See `docs/16_mixer_alternatives.md` §7.

## 4. Sheet 5 — RX chain & mixers
RX_A / RX_B (ESD, 1 nF) → AS179 **antenna select** → 1 nF → AS179 **cal select** (antenna path or RX_CAL loop-back) → 1 nF → **PE4312** RX DSA (powers up at 0 dB) → 1 nF → **TRF37A73 LNA** → 1 nF → **LT5560 MEAS mixer** IN+.

**LT5560 low-IF configuration** (datasheet Fig. 21/22):
* **VCC:** 3.3 V (2.7–5.3 V allowed).
* **EN:** from MIX_EN. EN ≤ VCC + 0.3 V, so 3.3 V logic only.
* **RF input:** driven single-ended into IN+ with IN− AC-grounded (10 n + 100 p).
  - IN− returns to GND through 3 Ω. This is the datasheet R1, and it sets ≈ 10 mA total.
  - IN+ gets its DC return to the same bias node through BLM18HE601 + 680 nH. The pair is broadband high-Z: the ferrite covers above 100 MHz, the inductor covers below.
* **LO:** single-ended into LO+ through 1 nF, with 75 Ω shunt on the source side. LO− gets 1 nF + 75 Ω to GND for equal DC loading and lowest LO leakage.
* **IF outputs:** 200 Ω pull-ups to 3.3 V (the resistor-load interface the datasheet recommends below 1 MHz). Each output sits at about 2.4 V DC and is AC-coupled into the IF amplifier.
* **REF mixer:** identical, fed from TX PLL RFOUTB through a 10 dB π pad (isolation and level control).

### RX level plan and noise figure (DSA = 0 dB)
| Stage | Gain | NF | Cumulative NF |
|---|---|---|---|
| ESD + 2× AS179 + DC blocks | −0.9 dB | 0.9 dB | 0.9 dB |
| PE4312 at 0 dB | −1.5 dB | 1.5 dB | 2.4 dB |
| TRF37A73 | +12 dB | 4.5 dB | 6.9 dB |
| LT5560 (SSB) | +2.5 dB | 10.5 dB | 7.9 dB |
| THS4521 IF (G = 10) | +20 dB | ≈ 10 dB | **≈ 8.2 dB** |

* **Noise floor:** −174 dBm/Hz + 10·log(15.6 kHz) + 8.2 dB ≈ **−124 dBm per step**. The ENBW is set by 128 coherent samples at 2 MS/s.
* **ADC clip point:** ≈ −14 dBm at the RX input with the DSA at 0 dB.
* **Direct Tx→Rx coupling:** the firmware auto-ranges the RX DSA so the direct wave sits 6 dB below clip.

## 5. Sheet 6 — IF amplifiers & ADC drivers
Two identical **THS4521** fully differential amplifiers:
* **Coupling and gain:**
  - 1 µF AC coupling.
  - Rg 330 Ω; the mixer source adds ≈ 170 Ω.
  - Rf 4.99 kΩ ∥ Cf 68 pF gives **G ≈ 10 V/V** with a **470 kHz** single-pole low-pass.
* **Output network:** 47 Ω + 1 nF to GND on each output. This filters and isolates the ADC sample-and-hold kickback.
* **Common mode:**
  - VOCM uses the internal mid-supply divider. Since VS+ = VREF+ = +3V3A, VOCM equals VREF+/2 exactly, as the STM32 differential ADC expects.
  - VOCM has a 220 nF bypass. PD is tied high.
* **ADC mapping:** MEAS goes to ADC2 ch5 (PB1+/PB0−). REF goes to ADC1 ch4 (PC4+/PC5−). The two run in dual regular simultaneous mode, 16-bit, triggered by TIM at 2.000 MS/s.
* **+3V3A** comes from a dedicated TPS7A2033 and also feeds STM32 VDDA and VREF+.

## 6. Sheet 2 — MCU (STM32H723ZGT6, LQFP-144)
* The 144-pin part (same die, flash and RAM as the 100-pin VGT6, about $1 more) adds ports F and G: 32 extra I/O. All 114 I/O are now assigned. The extra pins carry the expansion bus, sync, the reference-clock controls and the memory add-on.
* LDO supply mode. VCAP 2 × 2.2 µF. PDR_ON tied to VDD. VDD33USB on +3V3 (FS PHY).
* **Decoupling:** 100 nF on each of the 11 VDD pins and on VDD33USB, 4.7 µF bulk, 1 µF at VDD33USB.
* **Clock.** HSE bypass on PH0 from the reference mux. PLL1 and PLL2 always divide down to 5 MHz (M = 5 for 25 MHz, M = 2 for 10 MHz), so SYSCLK stays 500 MHz and every kernel clock is unchanged whichever reference is selected.
  - `HSE_VALUE` is a run-time variable (`board_hse_hz`), so HAL clock arithmetic stays correct.
  - The clock security system catches loss of an external reference and falls back to the XO.
* LSE 32.768 kHz with VBAT on the always-on rail, so the RTC keeps time for log names.
* BOOT0 10 k pull-down. NRST 100 nF. The ESP32 can drive NRST and BOOT0 (OTA through the USART1 ROM bootloader).
* **Hardware deadman.** A 74LVC1G02 NOR produces TX_RF_GATE = NOT(TX_EN_N OR TRIG_N).
  - TX_EN_N (PE6) has a 10 k pull-up, so RF is off during reset or boot.
  - RF appears only while firmware enables it **and** the SCAN trigger is held.
* **New peripherals on ports F/G:**

  | Peripheral | Use |
  |---|---|
  | OCTOSPIM port 2 (OCTOSPI1) | Memory add-on header (8-bit, DQS) |
  | SPI5, I2C4, USART6 | Expansion bus |
  | TIM23_CH2 | SYNC_OUT |
  | TIM24_CH1 | SYNC_IN capture |
  | TIM8_ETR | External-reference frequency check |
  | ADC3 INP0/INP1 | Two expansion analog inputs |

* Every alternate function was checked against ST's pin database (`tools/schgen/data/STM32H723ZGTx.xml`): 69/69 OK. The AF numbers used by firmware come from ST's GPIO mode database. OCTOSPIM P2 uses AF9, except PG10 and PG12, which use AF3.

### MCU pin map (generated from the netlist)
| Pin | Port | Net | Function |
|---|---|---|---|
| 1 | PE2 | RXSW_V1 | GPIO |
| 2 | PE3 | RXSW_V2 | GPIO |
| 3 | PE4 | CALSW_V1 | GPIO |
| 4 | PE5 | CALSW_V2 | GPIO |
| 5 | PE6 | TX_EN_N (to deadman NOR) | GPIO |
| 7 | PC13 | PWR_BTN | GPIO |
| 8 | PC14 | LSE 32.768 kHz | RCC_OSC32_IN |
| 9 | PC15 | LSE 32.768 kHz | RCC_OSC32_OUT |
| 10 | PF0 | OSPI_IO0 | OCTOSPIM_P2_IO0 |
| 11 | PF1 | OSPI_IO1 | OCTOSPIM_P2_IO1 |
| 12 | PF2 | OSPI_IO2 | OCTOSPIM_P2_IO2 |
| 13 | PF3 | OSPI_IO3 | OCTOSPIM_P2_IO3 |
| 14 | PF4 | OSPI_CLK (via 22R) | OCTOSPIM_P2_CLK |
| 15 | PF5 | EXP_IO2 | ADC3_INP4 |
| 18 | PF6 | EXP_CS0 | SPI5_NSS |
| 19 | PF7 | EXP_SCK | SPI5_SCK |
| 20 | PF8 | EXP_MISO | SPI5_MISO |
| 21 | PF9 | EXP_MOSI | SPI5_MOSI |
| 22 | PF10 | EXP_CS1 | GPIO (SPI5 CS1) |
| 23 | PH0 | CLK_25M_MCU | RCC_OSC_IN |
| 24 | PH1 | PWR_HOLD | GPIO |
| 26 | PC0 | VBAT_SENSE | ADC1_INP10 |
| 27 | PC1 | ENC_PWR_EN | GPIO |
| 28 | PC2_C | EXP_AIN0 | ADC3_INP0 |
| 29 | PC3_C | EXP_AIN1 | ADC3_INP1 |
| 34 | PA0 | GNSS_PPS | TIM2_CH1 |
| 35 | PA1 | GNSS_EXTINT | TIM2_CH2 |
| 36 | PA2 | GNSS_RXD | USART2_TX |
| 37 | PA3 | GNSS_TXD | USART2_RX |
| 40 | PA4 | PLLT_LE | GPIO |
| 41 | PA5 | RF_SCK (via 330R) | SPI1_SCK |
| 42 | PA6 | PLLL_LE | GPIO |
| 43 | PA7 | RF_MOSI (via 330R) | SPI1_MOSI |
| 44 | PC4 | ADC_REF_P | ADC1_INP4 |
| 45 | PC5 | ADC_REF_N | ADC1_INN4 |
| 46 | PB0 | ADC_MEAS_N | ADC2_INN5 |
| 47 | PB1 | ADC_MEAS_P | ADC2_INP5 |
| 48 | PB2 | DSAT_LE | GPIO |
| 49 | PF11 | SYNC_IN | TIM24_CH1 |
| 50 | PF12 | EXP_IO0 | TIM24_CH2 |
| 53 | PF13 | EXP_IO1 | TIM24_CH3 |
| 54 | PF14 | EXP_SCL | I2C4_SCL |
| 55 | PF15 | EXP_SDA | I2C4_SDA |
| 56 | PG0 | OSPI_IO4 | OCTOSPIM_P2_IO4 |
| 57 | PG1 | OSPI_IO5 | OCTOSPIM_P2_IO5 |
| 58 | PE7 | DSAR_LE | GPIO |
| 59 | PE8 | PLLT_LD | GPIO |
| 60 | PE9 | PLLL_LD | GPIO |
| 63 | PE10 | ACC_PWR_EN | GPIO |
| 64 | PE11 | ESP_CS | SPI4_NSS |
| 65 | PE12 | ESP_SCK | SPI4_SCK |
| 66 | PE13 | ESP_MISO | SPI4_MISO |
| 67 | PE14 | ESP_MOSI | SPI4_MOSI |
| 68 | PE15 | ESP_HS | EXTI15 |
| 69 | PB10 | ACC_SCL | I2C2_SCL |
| 70 | PB11 | ACC_SDA | I2C2_SDA |
| 73 | PB12 | IMU_CS | SPI2_NSS |
| 74 | PB13 | IMU_SCK | SPI2_SCK |
| 75 | PB14 | IMU_MISO | SPI2_MISO |
| 76 | PB15 | IMU_MOSI | SPI2_MOSI |
| 77 | PD8 | PLLT_EN | GPIO |
| 78 | PD9 | PLLL_EN | GPIO |
| 79 | PD10 | RF_EN | GPIO |
| 80 | PD11 | MIX_EN | GPIO |
| 81 | PD12 | CHG_INT_N | EXTI12 |
| 82 | PD13 | PD_INT_N | EXTI13 |
| 85 | PD14 | TXAMP_PD | GPIO |
| 86 | PD15 | LNA_PD | GPIO |
| 87 | PG2 | CLK_OUT_EN_N | GPIO |
| 88 | PG3 | EXP_PWR_EN | GPIO |
| 89 | PG4 | EXP_IO3 | GPIO |
| 90 | PG5 | CLK_SEL | GPIO |
| 91 | PG6 | EXP_IO4 | GPIO |
| 92 | PG7 | EXP_IO5 | GPIO |
| 93 | PG8 | CLK_EXT_MON | TIM8_ETR |
| 96 | PC6 | ENC_A | TIM3_CH1 |
| 97 | PC7 | ENC_B | TIM3_CH2 |
| 98 | PC8 | SD_D0 | SDMMC1_D0 |
| 99 | PC9 | SD_D1 | SDMMC1_D1 |
| 100 | PA8 | BUZZER | TIM1_CH1 |
| 101 | PA9 | ESP_RXD | USART1_TX |
| 102 | PA10 | ESP_TXD | USART1_RX |
| 103 | PA11 | USB_DM | USB_OTG_HS_DM |
| 104 | PA12 | USB_DP | USB_OTG_HS_DP |
| 105 | PA13 | SWDIO | DEBUG_JTMS-SWDIO |
| 109 | PA14 | SWCLK | DEBUG_JTCK-SWCLK |
| 110 | PA15 | LED_R | GPIO |
| 111 | PC10 | SD_D2 | SDMMC1_D2 |
| 112 | PC11 | SD_D3 | SDMMC1_D3 |
| 113 | PC12 | SD_CLK | SDMMC1_CK |
| 114 | PD0 | ESP_EN | GPIO |
| 115 | PD1 | SD_DET | GPIO |
| 116 | PD2 | SD_CMD | SDMMC1_CMD |
| 117 | PD3 | TRIG_N | EXTI3 |
| 118 | PD4 | MARK_N | EXTI4 |
| 119 | PD5 | GNSS_RST_N | GPIO |
| 122 | PD6 | GNSS_RTK | GPIO |
| 123 | PD7 | ACC_INT | EXTI7 |
| 124 | PG9 | EXP_RX | USART6_RX |
| 125 | PG10 | OSPI_IO6 | OCTOSPIM_P2_IO6 |
| 126 | PG11 | OSPI_IO7 | OCTOSPIM_P2_IO7 |
| 127 | PG12 | OSPI_NCS | OCTOSPIM_P2_NCS |
| 128 | PG13 | SYNC_OUT | TIM23_CH2 |
| 129 | PG14 | EXP_TX | USART6_TX |
| 132 | PG15 | OSPI_DQS | OCTOSPIM_P2_DQS |
| 133 | PB3 | SWO | DEBUG_JTDO-SWO |
| 134 | PB4 | LED_G | GPIO |
| 135 | PB5 | LED_B | GPIO |
| 136 | PB6 | SYS_SCL | I2C1_SCL |
| 137 | PB7 | SYS_SDA | I2C1_SDA |
| 139 | PB8 | IMU_INT1 | EXTI8 |
| 140 | PB9 | MAG_DRDY | EXTI9 |
| 141 | PE0 | TXSW_V1 | GPIO |
| 142 | PE1 | TXSW_V2 | GPIO |

## 7. Sheet 7 — Wireless (ESP32-S3-WROOM-1-N16R8)

> **Moved, 2026-09-20.** The ESP32 and the operator controls are now on a separate lid-mounted
> panel board, `hardware/GPR-IO`; sheet 7 is the 40-way ribbon header J701 that connects to it,
> plus five 33 Ω series terminations. Nothing electrical below changes — the same signals reach
> the same module pins, through a cable. See [`18_io_panel.md`](18_io_panel.md).
* **Role.** The ESP32 is the phone gateway:
  - Wi-Fi SoftAP (or STA) serves a WebSocket stream of traces and a JSON/CBOR control API.
  - BLE carries control plus an RTCM fallback.
  - It is also the **OTA master** for both MCUs.
* **Links:**
  - SPI slave on FSPI IO10–13 (from STM32 SPI4, 20 MHz) plus an IO14 handshake.
  - UART1 IO17/18 ↔ STM32 USART1: control, console, and the ROM bootloader.
  - UART2 IO6/7 ↔ ZED-F9P UART2 (RTCM3 in, NMEA out).
  - IO4 → STM32 NRST (open-drain). IO5 → BOOT0.
* **Straps:** EN has 10 k/1 µF RC. IO0 has a 10 k pull-up and a BOOT button. IO3, IO45 and IO46 are left at their defaults. IO35–37 are reserved for the octal PSRAM.
* **Layout:** the module antenna must overhang the board edge or sit over a copper keep-out, behind a plastic window.

## 8. Sheet 8 — Positioning
* **ZED-F9P-05B:**
  - VCC comes from its own TPS7A2033 (+3V3_GNSS), with **no ferrite** (integration manual requirement).
  - V_BCKP is on +3V3_AON (hot start). V_USB is grounded because USB is unused.
  - UART1 goes to STM32 USART2 (UBX 460 800 Bd). UART2 goes to the ESP32 (RTCM).
  - TIMEPULSE → PA0 (TIM2 input capture). PA1 (TIM2 output compare) → EXTINT generates a precisely known pulse per sweep, and UBX-TIM-TM2 time-stamps it in GNSS time.
  - RESET_N comes from PD5. RTK_STAT → PD6 and a green LED.
* **Active antenna feed** (u-blox reference): VCC_RF → 10 Ω (short-circuit limit) → 100 nF → BLM15HB121 → 47 nH → RF line. RF_IN is fed through a 47 pF block, with PGB1010603 ESD at the SMA.
* **ISM330DHCX** on SPI2 (10 MHz max). SDx/SCx are tied to GND. INT1 → PB8.
* **LIS2MDL** on I²C1 at 0x1E. CS is tied high. C1 is 220 nF. DRDY → PB9. Keep it at least 20 mm from inductors and battery wiring (the buzzer is on the panel board now). Hard- and soft-iron calibration is done in the app.

## 9. Sheet 9 — User I/O, storage
| Block | Design |
|---|---|
| microSD | SDMMC1 4-bit. 47 k pull-ups on CMD/DAT0-3, 10 k on card-detect, 22 Ω on CLK, 10 µ + 100 n on VDD |
| Survey wheel | JST-GH 4 (5 V, A, B, GND). 5 V comes from a TPS2051C 0.5 A current-limited switch (ENC_PWR_EN) fed by MCP1703-5.0. Each channel: ESD → 1 kΩ → 4.7 kΩ pull-up (open-collector support) + 1 nF → 74LVC2G17 Schmitt buffer (5 V tolerant) → TIM3 encoder |
| Handle / buttons | JST-GH 4: SCAN, MARK, GND, 3V3 (100 Ω). On-board SCAN and MARK buttons in parallel. Each input has 10 k pull-up, 100 nF debounce and ESD |
| Accessory / pod port | JST-GH 5: +3V3_ACC (TPS22919 load switch with 100 Ω quick discharge), I²C2 (4.7 k to +3V3_ACC), INT (10 k), GND. ESD on every signal |
| Status | Common-anode RGB LED on PA15/PB4/PB5, active low (on the panel board, via J701.26/28/30) |
| Buzzer | CUI CMT-8504 magnetic transducer from +3V3, 2N7002 low-side switch, BAT54WS flyback, TIM1_CH1 PWM |

**Antenna pod ID.** Each pod carries a 24AA025E48 EEPROM (unique ID and 256 B) plus an optional temperature sensor. It stores the pod model, Tx/Rx polarisation mapping, phase centre (mm), antenna separation, time-zero, usable band, and a compressed calibration spectrum. Firmware reads it at power-up and on hot-plug (ACC_INT).

## 10. Sheets 10 and 1 — Power input, charger, battery and regulators
```
USB-C ─ SMF20A ─ VIN_USB ─┬─ STUSB4500 (PD sink: 5 V/3 A, 15 V/3 A, 20 V/2.25 A; I2C 0x28)
                          └─ ACFET1/RBFET1 (CSD17581Q3A ×2, gates on ACDRV1) ─┐
DC jack 5-18 V ─ SMF18A + 2.2 Ω/2.2 µF ─ VIN_DC ─ ACFET2/RBFET2 ───────────────┴─ VBUS ─► BQ25792 (buck-boost, 750 kHz, NVDC)
                                                                                           │SYS            │BAT (integrated BATFET = ship mode)
2S pack ─ 3 A PTC ─ DMP3013 P-FET (reverse battery) ───────────────────────────────────────┼───────────────┴─ VBAT (6.0-8.4 V)
   │ BAT- ─ 10 mΩ shunt ─ GND   (BQ34Z100-R2 gauge on SRP/SRN, BQ29209 balancer on VC1/VC2)  │
                                                               VSYS (7.0-8.4 V) ◄───────────┘
VSYS ─┬─ TPS62130 → +3V3 (3 A)  ─┬─ MCU, ESP32, sensors, SD
      │                          ├─ TPS22919 → +3V3_ACC (pod)
      │                          └─ TPS22919 → +3V3_EXP (expansion, 300 mA)
      ├─ TPS62130 → +3V8_PRE → FB+22µ → +3V8_RF ─┬─ TPS7A2033 → +3V3_PLLT / +3V3_PLLL / +3V3_RF / +3V3_CLK / +3V3A / +3V3_GNSS
      ├─ TPS259621 eFuse (1.0 A, 13.8 V clamp) → VSYS_EXP (expansion connector)
      └─ MCP1703-5.0 → +5V_AUX → TPS2051 → +5V_ENC (wheel)
VBAT ── MCP1703-3.3 → +3V3_AON (RTC, GNSS backup, fuel gauge; alive in ship mode)
```
**USB-C PD (STUSB4500):**
* CC1DB/CC2DB are tied to CC1/CC2, so the Rd terminations are present on a flat battery.
* VDD comes from VBUS. VSYS comes from +3V3, so the part stays readable on I²C while the unit is on.
* VBUS_VS_DISCH has a 470 Ω series resistor, as the datasheet requires to limit the discharge current. RESET, ADDR0 and ADDR1 are grounded (address 0x28).
* The NVM PDOs are programmed once. ALERT → PD13. Firmware reads the contract and sets the charger's USB input limit.
* The charger's ACFET1/RBFET1 pair is the VBUS switch, so VBUS_EN_SNK is unused.

**Charger (BQ25792):**
* **Inputs:** dual input, USB-C on VAC1 and the DC jack on VAC2. Each input has its own back-to-back N-FET pair (datasheet 9.3.5.4), which gives reverse blocking on both.
* **PROG** is 8.2 kΩ: 750 kHz switching and 2S defaults (8.4 V, 2 A, VSYSMIN 7 V). The inductor is a 2.2 µH XAL5030.
* **ILIM_HIZ** divider 47 k/100 k from REGN = 3.40 V, a 3.0 A hardware cap. Firmware lowers IINDPM to 95 % of the PD contract while on USB.
* **Capacitors** per datasheet: VBUS 2 × 10 µF, PMID 3 × 10 µF, SYS 5 × 10 µF, BAT 2 × 10 µF, each bank with 100 nF. REGN 4.7 µF, bootstraps 47 nF, SDRV 1 nF (no external ship FET).
* **TS:** 5.23 k/30.1 k for the pack 103AT NTC (0-60 °C window).
* **/CE:** 10 k pull-down, so charging is enabled. The BQ29209 OUT drives it high through 22 k on a cell over-voltage, a hardware secondary protection.
* **/QON:** a BSS138 on the power button pulls it low. This exits ship mode; holding past tRST resets the system power.
* **Power path:** the system runs from VSYS (NVDC), so the unit works with a flat or missing pack while an input is connected.

**Battery:**
* The keyed JST-XH is followed by a 3 A polyfuse and a DMP3013SFV P-FET. The drain is on the pack side, the gate goes to GND through 100 k, and the channel conducts both ways once enhanced.
* A reversed pack leaves the body diode reverse-biased and Vgs = 0, so the FET stays off.
* The midpoint and NTC lines are current-limited by 360 Ω and ≥ 5 kΩ respectively.

**Fuel gauge (BQ34Z100-R2):**
* REGIN is on +3V3_AON (2.7-4.5 V).
* The BAT divider is 165 k/16.5 k (0.1 %). A full pack (8.4 V) gives 0.76 V, and the 0.9 V full scale corresponds to 9.9 V.
* The shunt is 10 mΩ. SRP and SRN each go through 100 Ω with 100 nF differential, taken from net-tie Kelvin taps. 5 A gives 50 mV, inside the ±125 mV range.
* An on-board 103AT NTC sits at the connector.
* The chem-ID, "Voltage Divider = 9900 mV" and design capacity are programmed once.

**Cell balancer / OVP (BQ29209):**
* 360 Ω RIN/RCB and 100 nF CIN give about 6 mA of automatic balancing above 30 mV imbalance.
* CD is 330 nF, a 3 s OVP delay.
* Its GND is BAT_N (cell negative), so the shunt drop does not bias cell 1. The balance current bypasses the gauge shunt, which is negligible.

**Soft power:**
* The POWER button is fed from VBAT or VSYS through a BAT54C. It works with a flat pack on a charger, and in ship mode.
* The button pulls PWR_EN (100 k pull-down) through 47 k and one BAT54C anode, which gives 5.4 V at a full pack and starts both bucks.
* The MCU then asserts PWR_HOLD through the other anode.
* A long press is read on PWR_BTN (100 k/47 k divider, ≤ 2.7 V), and firmware releases PWR_HOLD to power off. App command POWER 4 enters ship mode.

**Buck regulators (TPS62130):**
* VIN is VSYS. 2.5 MHz switching frequency with 2.2 µH XAL4020 inductors, 2 × 22 µF output, and 3.3 nF soft-start.
* +3V3 uses a 499 k/160 k feedback divider (3.295 V).
* +3V8 uses 374 k/100 k (3.792 V), which leaves 0.49 V headroom for the TPS7A20 LDOs (0.2 V max dropout).

### Power budget (scanning)
| Rail | Load | Current |
|---|---|---|
| +3V3 | STM32 @500 MHz + ADC (150 mA), ESP32 Wi-Fi TX avg (200 mA, 500 mA peak), SD write (50 mA), IMU/mag/LED (15 mA) | ≈ 0.42 A |
| +3V3_GNSS | ZED-F9P + active antenna | ≈ 0.10 A |
| +3V3_PLLT / PLLL | ADF4351 each (VCO + outputs + dividers) | 2 × 0.15 A |
| +3V3_RF | TX amp, LNA, 2 mixers, DSAs, switches | ≈ 0.14 A |
| +3V3_CLK, +3V3A | XO + mux + buffers + comparator, 2 FDAs + VDDA | ≈ 0.04 A |
| **Battery** | (3.3 V × 0.42 + 3.8 V × 0.58) / 0.9 | **≈ 4.0 W → 12 h from 50 Wh** |
| Expansion (optional) | VSYS_EXP ≤ 1 A (≈ 8 W), +3V3_EXP ≤ 300 mA | budgeted separately |
| Memory add-on (optional) | +3V3, ≤ 500 mA peak (octal PSRAM/NOR ≈ 60 mA typ.) | ≈ +0.2 W |

Charging: up to 45 W from USB-C PD (20 V/2.25 A) or 3 A from the DC jack. ICHG is capped at 2.8 A by firmware (pack polyfuse), which charges a 6.8 Ah pack in about 2.5 h while scanning continues.

## 11. Sheet 11 — Expansion, sync & reference clock
| Block | Design |
|---|---|
| Expansion connector | Samtec FTSH-114 (2 × 14, 1.27 mm, keyed). Pins 1-2 VSYS_EXP, 3 +3V3_EXP, SPI5 (SCK/MISO/MOSI/CS0/CS1), USART6 TX/RX, I²C4 (4.7 k pull-ups), GPIO ×6 (two with TIM24 channels and ADC), SYNC_OUT, SYNC_IN, PPS_OUT, AIN ×2 (ADC3 via 1 k + 10 nF), 6 GND |
| Protection | 33 Ω series on every MCU-driven line, TPD4E05U06 (0.5 pF) ESD on all 20 signals |
| Accessory power | TPS259621 eFuse: 909 Ω → 1.0 A limit, OVCSEL open → 13.8 V clamp, 3.3 nF dV/dt, auto-retry. +3V3_EXP from a TPS22919. Both are enabled by EXP_PWR_EN (PG3, 100 k pull-down) |
| SYNC_OUT / PPS_OUT | 74LVC1G125 line drivers (24 mA) with 33 Ω back-termination. SYNC_OUT is a 10 µs TIM23 one-pulse at every sweep start (array master). PPS_OUT is the ZED-F9P time pulse |
| SYNC_IN | 1 k + ESD + 10 k pull-up (open-collector friendly) + 100 pF → 74LVC1G17 (5 V tolerant) → TIM24_CH1 capture. Followers use trigger mode SYNC_IN |
| Reference in | SMA, 49.9 Ω termination, ESD9B5.0, 100 nF → TLV3501 (4.5 ns, 6 mV hysteresis). IN− and the input bias sit at mid-supply; a 1 MΩ offset keeps the output low without a signal. Output → 33 Ω → CLK_EXT (mux) and 100 Ω → CLK_EXT_MON (TIM8_ETR) |
| Reference out | CLK_REF (mux output) → 74LVC1G125 (OE = CLK_OUT_EN_N, 10 k pull-up = off) → 33 Ω → SMA, ESD |
| Memory add-on | Samtec FTSH-110 (2 × 10, 1.27 mm): OCTOSPIM P2 CLK (22 Ω at the MCU), NCS, DQS, IO0-7, +3V3 ×2, 6 GND, SYS I²C (module ID EEPROM). 10 µF + 100 nF at the header |

**Reference switching (firmware `refclk.c`):**
1. Measure CLK_IN for 10 ms on TIM8_ETR against the XO time base.
2. Accept 10 or 25 MHz within ±100 ppm.
3. Switch SYSCLK to HSI and set CLK_SEL.
4. Re-lock PLL1/PLL2 with M = f/5 MHz, then return. On a lock failure, fall back to the XO.
5. Reprogram both ADF4351s: MOD = f/200 kHz (50 or 125) and band-select divider f/500 kHz.

The 200 kHz frequency grid and the coherent ADC are identical for both references.

**Arrays.**
* One unit is the master: it outputs SYNC_OUT and CLK_OUT. Followers take SYNC_IN and CLK_IN.
* All units then sweep phase-coherently from one reference, with a common trigger.
* PPS_OUT and the GNSS time-mark of each sweep let arrays be time-aligned in post-processing even without the sync cable.

## 12. PCB layout guidelines (for the layout phase)

> **Placement is done.** See [`17_pcb_layout.md`](17_pcb_layout.md) for the stack-up as built, the
> net classes, the JLCPCB rules and the floorplan. Every numbered item below was honoured, with
> three things worth knowing:
>
> * Item 3's 15 mm PLL separation was beaten comfortably — the two ADF4351s are **49 mm** apart —
>   because the floorplan puts each PLL directly behind what it drives.
> * Item 7's "CLK_IN/CLK_OUT SMAs near the synthesizer section" was traded away. Both clock SMAs
>   are on the **front face** with the other four, and the buffered 25 MHz reference runs ~80 mm
>   across the board on In2.Cu to reach the source mux. The alternative put the LO PLL 50 mm from
>   the mixers, and 50 mm of 3 GHz LO is a far worse thing to own than 80 mm of 25 MHz logic.
> * The memory header landed **20.6 mm** from the MCU against item 7's 25 mm.
>
> Item 1's stitching pitch, item 3's shield cans, items 4–6 and item 8's magnetometer keep-out are
> all now either checked automatically or carried into §10 of that document as routing rules.

1. **Stack-up.** 6-layer 1.6 mm (JLC06161H-7628 or similar):
   - L1 RF and signals.
   - L2 solid GND.
   - L3 signals.
   - L4 power.
   - L5 solid GND.
   - L6 signals.

   Use 50 Ω grounded CPWG on L1 and stitch vias along it at ≤ λ/20 at 3 GHz (≈ 2.5 mm).
2. **Floorplan.** RF on one half, digital on the other, with the GND plane unbroken:
   - SMA edge connectors on one edge.
   - The ESP32 antenna on the opposite corner.
   - The GNSS SMA near the mast mount.
3. **PLLs:**
   - Keep the loop filters within 3 mm of CPout/VTUNE.
   - Place each 100 n + 10 p at its pin, with vias straight to L2.
   - Separate the TX and LO PLLs by at least 15 mm.
   - Fit a shield can footprint over each PLL and over the mixers/LNA.
4. **RF paths.**
   - Keep all 0402 DC blocks and pads inline with the 50 Ω trace; do not stub them.
   - Put the loop-back tap resistor right at the line.
   - Keep the AS179 control lines away from RF, and bypass them with 100 pF at the switch if needed.
5. **IF and ADC.**
   - Route IF lines as tightly coupled differential pairs.
   - Keep the THS4521 feedback components on the pins.
   - Put the 47 Ω/1 nF network right at the STM32 pins.
   - Keep VREF+ and VDDA decoupling on the pins.
6. **Switching regulators.** Keep the bucks and the BQ25792 switching loops tiny (SW1/SW2 and the PMID/SYS caps on the IC), away from the RF side, with an unbroken GND under them. Route the shunt Kelvin taps (SNS_P/SNS_N, via the net ties) as a pair to the gauge.
7. **Expansion and memory headers.** Keep the memory header within 25 mm of the MCU, with a length-matched OCTOSPI bus (±2 mm) over solid GND. The TPD4E05U06 arrays go at the expansion connector. The CLK_IN/CLK_OUT SMAs go near the synthesizer section.
8. **Magnetometer.** Keep it at least 20 mm from inductors, the buzzer and battery current paths.
9. **Assembly (JLCPCB).** Use consigned parts from Mouser/DigiKey for ICs, and JLC basic parts for generic passives where the values match.
