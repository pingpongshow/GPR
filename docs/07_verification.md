# 07 — Verification Report

Everything below is reproducible with the commands in the last section. Run date: 2026-09-19
(schematic checks re-run unchanged; the antenna pod and its tooling were added on that date).

> **Superseded in part, 2026-09-20.** The ESP32 and the operator controls moved to a lid-mounted
> panel board (`hardware/GPR-IO`), so the main board's rule count is now **429 passing** with a
> further **48 on the panel board**, and the MCU-to-ESP32 rows in section 6 now read as
> MCU-to-J701 with a series resistor in between. The current output is regenerated into
> `hardware/GPR-main/build/design_check.md` and `hardware/GPR-IO/build/design_check.md` by
> `--verify`. See [`18_io_panel.md`](18_io_panel.md).

## 1. Summary
Revision A+ adds the following to the board:
* STM32H723ZGT6 (LQFP-144).
* USB-C PD with a dual-input BQ25792 NVDC charger.
* BQ34Z100-R2 fuel gauge.
* BQ29209 balancer.
* Reverse-battery P-FET.
* Expansion / array connector with sync, PPS and switched power.
* External reference in/out.
* OCTOSPI memory add-on header.

| Check | Tool | Result |
|---|---|---|
| Schematic geometry = design intent (every wire/label/pin) | `tools/schgen/verify.py`: KiCad netlist export compared against the generator's intended connectivity | **0 mismatches**, 434 nets |
| Electrical rules | `kicad-cli sch erc`, all severities | **0 errors**, 1 warning (see §2) |
| Datasheet design rules (pins, straps, values, computed operating points) | `tools/schgen/design_check.py` | **426 / 426 pass** |
| STM32 alternate functions vs ST pin database | `tools/schgen/stm32_pincheck.py` + `data/STM32H723ZGTx.xml` | **69 / 69 valid** |
| Footprints resolve in the KiCad 10 libraries | build script | **60 / 60 found**; no symbol without a footprint |
| Firmware algorithms (ADF4351 registers incl. 10 MHz reference, frequency plan, SFCW demodulation → ratio → Burg gap fill → IFFT, calibration, protocol codec and wire sizes, UBX parser, navigation filter) | `firmware/stm32/tests` (host C) | **43 / 43 pass** (includes a regression test for the non-power-of-two IFFT) |
| STM32 firmware type-checks against the ST HAL v1.11.6 / CMSIS 5.9.0 headers for Cortex-M7 | `firmware/stm32/tools/syntax_check.sh` (clang cross) | **PASS**, 26 files, `-Wall -Wextra` clean |
| Desktop tool codec / log parser / message structs / pod EEPROM image | `tools/gpr_tool.py selftest` | **PASS** |
| Antenna field solver against textbook dipole results (73 + j42 Ω half-wave, resonance at 0.47-0.48 λ, reciprocity to 1e-16, independence from wire ordering) | `antenna/tools/mom.py --selftest` | **7 / 7 pass** |
| Antenna element PCB and pod ID PCB, copper and connectivity | `kicad-cli pcb drc --refill-zones`, via `antenna/tools/build_pod.py` | **0 violations, 0 unconnected** on both |
| Antenna design re-checked with the E24 resistor values actually on the BOM | `antenna/tools/pod_design.py report` | worst S11 −15.9 dB, 100 % of band matched |
| Purchasing BOM regenerates from the netlist | `tools/schgen/bom.py` | **515 parts, 153 lines, $396.60** |

## 2. ERC notes
* **1 warning:** `pin_to_pin` between ISM330DHCX SDx (pin 2, bidirectional) and a GND PWR_FLAG. It is intentional: the datasheet says to tie SDx/SCx to GND when the auxiliary I²C master is unused.
* Hidden "Reserved" pins on the ZED-F9P are no-connect by design (u-blox: leave open).
* **Short-circuit guard.** An ERC `multiple_net_names` warning is treated as a failure. The netlist compare cannot catch a short that the generator itself drew, because intent and geometry agree. ERC caught exactly that during this revision: the TS row touched the ILIM resistor ground, and it was fixed before release.

## 3. What the SFCW simulation proves
`test_sfcw_chain` builds the FCC frequency plan (100–2650 MHz, 256 steps). That plan has 36 bins notched for GNSS/aeronautical bands. The test then:
1. Simulates the real signal chain per step: TX and LO PLLs relocking with **random phases every step**, a REF path, two targets at 6.0 ns and 21.5 ns (amplitude ratio 14 dB), and ADC noise.
2. Runs the firmware functions exactly as the STM32 does: `dsp_demod_step`, `dsp_ratio`, `dsp_fill_gaps` (Burg AR), `dsp_time_trace`.
3. Recovers the targets at **6.006 ns and 21.509 ns**, with the relative amplitude within 1.5 dB.

This confirms three things:
* The VNA-style REF ratio removes the PLL relock phase.
* The high-side-LO phase convention is correct.
* Regulatory notches do not destroy the image.

## 4. Items to verify at bring-up (not provable on paper)
| # | Item | Why | How |
|---|---|---|---|
| 1 | BQ25792 register map and ADC scaling | Taken from SLUSDG1C §9.5 (16-bit registers, MSB first) | Read REG48 PART_INFO; compare VBAT_ADC with a DMM |
| 2 | PE4312 exposed-pad land pattern | The generic KiCad QFN-20 4×4 footprint (EP 2.5 mm) was used | Compare with the pSemi package drawing before layout |
| 3 | ADF4351 loop filter at the 4.7 kΩ RSET | EV-board values; ICP code 7 ≈ 2.7 mA | Measure lock time and phase noise, tune ICP |
| 4 | LT5560 IF output headroom at 3.3 V | The datasheet low-IF example uses 5 V | Check that OUT± stays ≥ 1.8 V under maximum RF input; the fallback is a 5 V pull-up rail |
| 5 | TRF37A73 bias-tee chokes (100 nH + 1 µH) | Broadband choice made by analysis | VNA S21 from 50 MHz to 3 GHz |
| 6 | Direct-coupling level vs RX DSA auto-ranging | Depends on the antenna pod | First air shot |
| 7 | IMU/magnetometer axis orientation in the enclosure | Depends on mechanics | Set `imu_mount` in `SET_NAV` |
| 8 | ESP32 firmware build | ESP-IDF is not installed on this machine, so the code was reviewed but **not compiled** | `idf.py build` |
| 9 | STM32 firmware link/size | No `arm-none-eabi-gcc` here; type-checked only | `cmake --build build` (the linker prints memory usage) |
| 10 | Regulatory | SFCW GPR needs an FCC waiver or Part 5 licence in the US | Confirm the licence route before field use |
| 11 | STUSB4500 NVM (PDO2 15 V/3 A, PDO3 20 V/2.25 A) | Factory NVM defaults differ | Program once with ST's GUI or the I²C NVM sequence (UM2650), then read RDO_STATUS |
| 12 | BQ34Z100-R2 data flash | The chem-ID, VOLSEL, 2 cells, Voltage Divider 9900 mV, design capacity and CC gain (10 mΩ) must be written once | bqStudio + EV2400, or a firmware golden-image write; then run one learning cycle |
| 13 | External reference switch | The HSI → PLL relock sequence and the CSS fallback need a hardware test | Feed 10 MHz from a GPSDO, switch while idle, compare the ADF lock and the IF bin; pull the cable to test CSS |
| 14 | OCTOSPI memory add-on timing | Bus is limited by the header stack | Probe JEDEC ID at 25 MHz, then raise the prescaler with a memory test |
| 15 | Reverse-battery path | The P-FET protects the power path only | Apply a reversed pack through a current-limited supply; the MID/NTC lines rely on their series resistance |

## 5. Reproduce
```bash
# hardware: regenerate schematic + run all checks + export PDF/BOM/netlist
python3 tools/schgen/build_gpr.py --verify --export
# firmware host tests
make -C firmware/stm32/tests run
# firmware cross type-check (fetches ST packages into firmware/stm32/.deps)
firmware/stm32/tools/syntax_check.sh
# desktop tool
python3 tools/gpr_tool.py selftest
```

---
## Appendix A — datasheet design-rule check (generated)
Netlist: `netlist.net` exported by kicad-cli from the generated schematic.

**426 passed, 0 failed** out of 426 checks (13 new rules lock in the design-review fixes).

## Computed operating points

| Item | Value |
|---|---|
| BQ25792 hardware input limit | V(ILIM) = 5.0 x 100/147 = 3.40 V -> 3.00 A (VILIM = 1 V + 0.8 ohm x IINDPM) |
| /CE on cell OV | 8.4 V x 10/32 = 2.62 V (> VIH 1.3 V); OUT low -> 0 V |
| Shunt at 5 A | 50 mV (< 125 mV gauge range), 0.25 W in a 1 W 2512 |
| Gauge BAT input | 8.4 V -> 0.764 V; full scale (0.9 V) at 9.90 V |
| U101 output (+3V3) | 3.295 V (0.8 V x (1 + 499k/160k)) |
| U102 output (Net-(U102-VOS)) | 3.792 V (0.8 V x (1 + 374k/100k)) |
| TPS7A20 headroom | 3.79 V in -> 3.30 V out: 0.49 V vs 0.2 V max dropout at 300 mA |
| QON FET gate | 1.92 V at 6.0 V pack (BSS138 Vth max 1.5 V) |
| PWR_EN from button | 5.41 V at 8.4 V (47k/100k, BAT54C), 3.78 V at 6.0 V; TPS62130 EN VIH 0.9 V |
| PWR_BTN sense | 2.69 V max at MCU PC13 |
| VBAT_SENSE | ratio 0.248; 8.4 V -> 2.08 V; divider draw 6.3 uA |
| U602 IF bandwidth | 469 kHz (Rf 4.99k || Cf 68p) |
| U602 differential gain | 10.0 V/V (Rf / (Rg + mixer 200R||1.2k source)) |
| U603 IF bandwidth | 469 kHz (Rf 4.99k || Cf 68p) |
| U603 differential gain | 10.0 V/V (Rf / (Rg + mixer 200R||1.2k source)) |

## Checks

| Result | Check | Detail |
|---|---|---|
| PASS | BQ25792 VBUS (2) on the post-FET input bus |  |
| PASS | BQ25792 VBUS (3) tied to pin 2 |  |
| PASS | BQ25792 VAC1 senses the USB-C input (before ACFET1) |  |
| PASS | BQ25792 VAC2 senses the DC-jack input (before ACFET2) |  |
| PASS | BQ25792 SYS = VSYS (NVDC system rail) |  |
| PASS | BQ25792 BAT (22) = pack side VBAT |  |
| PASS | BQ25792 BAT (23) = pack side VBAT |  |
| PASS | BATP 100R to the battery (Table 7-1) |  |
| PASS | PROG 8.2k = 750 kHz / 2S (Table 9-1) |  |
| PASS | ILIM_HIZ upper 47k from REGN |  |
| PASS | ILIM_HIZ lower 100k |  |
| PASS | TS: 5.23k REGN -> TS (Figure 10-1) |  |
| PASS | TS: 30.1k TS -> GND |  |
| PASS | TS node wired to the pack 103AT NTC |  |
| PASS | REGN net |  |
| PASS | REGN 4.7 uF (Table 7-1) |  |
| PASS | BTST1 47 nF to SW1 |  |
| PASS | BTST2 47 nF to SW2 |  |
| PASS | SW1-SW2 inductor 2.2 uH (750 kHz, 10.2.2.1) |  |
| PASS | SDRV 1 nF to GND (no ship FET) |  |
| PASS | VBUS >= 2x10 uF (10.2.2) |  |
| PASS | PMID >= 3x10 uF (10.2.2) |  |
| PASS | SYS >= 5x10 uF (10.2.2) |  |
| PASS | BAT >= 2x10 uF (10.2.2) |  |
| PASS | PMID net (bank placed at pin 29) |  |
| PASS | /CE 10k pull-down (charge enabled) |  |
| PASS | /CE <- 22k <- BQ29209 OUT |  |
| PASS | /QON from the power-button FET (ship-mode exit) |  |
| PASS | Four input FETs (two ACFET/RBFET pairs) |  |
| PASS | ACDRV1: gates of an VIN_USB/VBUS pair |  |
| PASS | ACDRV1 pair: common source (back-to-back) |  |
| PASS | ACDRV2: gates of an VIN_DC/VBUS pair |  |
| PASS | ACDRV2 pair: common source (back-to-back) |  |
| PASS | ACDRV1 pin |  |
| PASS | ACDRV2 pin |  |
| PASS | USB-C CC1 -> STUSB4500 CC1 |  |
| PASS | USB-C CC2 -> STUSB4500 CC2 |  |
| PASS | CC1DB tied to CC1 (dead-battery Rd) |  |
| PASS | CC2DB tied to CC2 (dead-battery Rd) |  |
| PASS | STUSB4500 VDD from VBUS |  |
| PASS | STUSB4500 VSYS from +3V3 |  |
| PASS | VBUS_VS_DISCH 470R series (50 mA discharge limit) |  |
| PASS | STUSB4500 pin 21 regulator 1 uF |  |
| PASS | STUSB4500 pin 23 regulator 1 uF |  |
| PASS | STUSB4500 pin 6 (RESET/ADDR) grounded -> I2C 0x28 |  |
| PASS | STUSB4500 pin 12 (RESET/ADDR) grounded -> I2C 0x28 |  |
| PASS | STUSB4500 pin 13 (RESET/ADDR) grounded -> I2C 0x28 |  |
| PASS | STUSB4500 ALERT -> PD_INT_N |  |
| PASS | USB-C VBUS = VIN_USB |  |
| PASS | VIN_USB TVS SMF20A (20 V PD) |  |
| PASS | VIN_DC TVS SMF18A |  |
| PASS | Reverse-battery P-FET source = VBAT |  |
| PASS | P-FET drain -> polyfuse -> pack + |  |
| PASS | P-FET gate 100k to GND |  |
| PASS | Pack - on BAT_N (cell side of the shunt) |  |
| PASS | Pack midpoint |  |
| PASS | Pack NTC |  |
| PASS | 10 mOhm shunt BAT_N -> GND |  |
| PASS | BQ34Z100 REGIN from +3V3_AON (2.7-4.5 V) |  |
| PASS | BQ34Z100 CE high |  |
| PASS | REG25 1 uF |  |
| PASS | REGIN 100 nF |  |
| PASS | BAT divider top 165k |  |
| PASS | BAT divider bottom 16.5k |  |
| PASS | SRP 100R to the cell-side Kelvin tap |  |
| PASS | SRN 100R to the system-side Kelvin tap |  |
| PASS | SRP-SRN 100 nF differential filter |  |
| PASS | NT1001 Kelvin tie ['BAT_N', 'SNS_P'] |  |
| PASS | NT1002 Kelvin tie ['GND', 'SNS_N'] |  |
| PASS | BQ34Z100 SDA |  |
| PASS | BQ34Z100 SCL |  |
| PASS | BQ29209 GND on BAT_N (cell negative) |  |
| PASS | CB_EN low = automatic balancing |  |
| PASS | OUT -> BAL_OVP |  |
| PASS | VDD RVD 100R (7.6) |  |
| PASS | VC2 360R from the top cell (RIN 100-1k, RCB 100-4.7k) |  |
| PASS | VC1 360R from the midpoint |  |
| PASS | VC1_CB 360R from the midpoint |  |
| PASS | CIN VC2-VC1 |  |
| PASS | CIN VC1-GND |  |
| PASS | CD 330 nF (~3 s OV delay) |  |
| PASS | U101 VIN on VSYS (charger NVDC output) |  |
| PASS | U101 EN = PWR_EN |  |
| PASS | U101 FSW low = 2.5 MHz |  |
| PASS | U101 DEF low = nominal Vout |  |
| PASS | U101 feedback divider present |  |
| PASS | U101 +3V3 within 1.5 % |  |
| PASS | U101 soft-start 3.3 nF |  |
| PASS | U101 2.2 uH inductor SW->VOUT |  |
| PASS | U102 VIN on VSYS (charger NVDC output) |  |
| PASS | U102 EN = PWR_EN |  |
| PASS | U102 FSW low = 2.5 MHz |  |
| PASS | U102 DEF low = nominal Vout |  |
| PASS | U102 feedback divider present |  |
| PASS | U102 RF pre-regulator 3.7-3.9 V (LDO headroom) |  |
| PASS | U102 soft-start 3.3 nF |  |
| PASS | U102 2.2 uH inductor SW->VOUT |  |
| PASS | U301 TPS7A20 input from +3V8_RF |  |
| PASS | U301 (+3V3_CLK) output cap >= 1 uF |  |
| PASS | U305 TPS7A20 input from +3V8_RF |  |
| PASS | U305 (+3V3_PLLT) output cap >= 1 uF |  |
| PASS | U307 TPS7A20 input from +3V8_RF |  |
| PASS | U307 (+3V3_PLLL) output cap >= 1 uF |  |
| PASS | U401 TPS7A20 input from +3V8_RF |  |
| PASS | U401 (+3V3_RF) output cap >= 1 uF |  |
| PASS | U601 TPS7A20 input from +3V8_RF |  |
| PASS | U601 (+3V3A) output cap >= 1 uF |  |
| PASS | U801 TPS7A20 input from +3V8_RF |  |
| PASS | U801 (+3V3_GNSS) output cap >= 1 uF |  |
| PASS | +3V3_AON LDO fed from VBAT (alive in ship mode) |  |
| PASS | +5V_AUX LDO fed from VSYS |  |
| PASS | Power button fed from VBAT OR VSYS (BAT54C) |  |
| PASS | BSS138 drain -> charger /QON |  |
| PASS | BSS138 gate on the button sense node |  |
| PASS | STM32 VDD pin 17 |  |
| PASS | STM32 VDD pin 30 |  |
| PASS | STM32 VDD pin 39 |  |
| PASS | STM32 VDD pin 52 |  |
| PASS | STM32 VDD pin 62 |  |
| PASS | STM32 VDD pin 72 |  |
| PASS | STM32 VDD pin 84 |  |
| PASS | STM32 VDD pin 108 |  |
| PASS | STM32 VDD pin 121 |  |
| PASS | STM32 VDD pin 131 |  |
| PASS | STM32 VDD pin 144 |  |
| PASS | STM32 VDD33USB (95) |  |
| PASS | STM32 PDR_ON high (143) |  |
| PASS | STM32 VSS/VSSA pin 16 |  |
| PASS | STM32 VSS/VSSA pin 38 |  |
| PASS | STM32 VSS/VSSA pin 51 |  |
| PASS | STM32 VSS/VSSA pin 61 |  |
| PASS | STM32 VSS/VSSA pin 83 |  |
| PASS | STM32 VSS/VSSA pin 94 |  |
| PASS | STM32 VSS/VSSA pin 107 |  |
| PASS | STM32 VSS/VSSA pin 120 |  |
| PASS | STM32 VSS/VSSA pin 130 |  |
| PASS | STM32 VSS/VSSA pin 31 |  |
| PASS | STM32 VDDA on analog LDO |  |
| PASS | STM32 VREF+ on analog LDO (= FDA VOCM x2) |  |
| PASS | STM32 VBAT on always-on rail |  |
| PASS | VCAP pin 71: 2.2 uF |  |
| PASS | VCAP pin 106: 2.2 uF |  |
| PASS | BOOT0 10k pull-down |  |
| PASS | NRST 100 nF |  |
| PASS | LSE crystal across PC14/PC15 |  |
| PASS | HSE bypass clock on PH0 |  |
| PASS | SPI1 SCK (PA5) -> 330R -> RF_SCK |  |
| PASS | SPI1 MOSI (PA7) -> 330R -> RF_MOSI |  |
| PASS | OCTOSPIM P2 CLK (PF4) -> 22R -> OSPI_CLK |  |
| PASS | MCU: 100 nF per VDD pin (11) + VDD33USB |  |
| PASS | USART1_TX (PA9) -> ESP32 IO18 (UART1 RX) |  |
| PASS | USART1_RX (PA10) <- ESP32 IO17 (UART1 TX) |  |
| PASS | SPI4_SCK (PE12) -> ESP32 IO12 (FSPICLK) |  |
| PASS | SPI4_MOSI (PE14) -> ESP32 IO11 (FSPID) |  |
| PASS | SPI4_MISO (PE13) <- ESP32 IO13 (FSPIQ) |  |
| PASS | SPI4_NSS (PE11) -> ESP32 IO10 (FSPICS0) |  |
| PASS | ESP handshake IO14 -> PE15 (EXTI) |  |
| PASS | ESP32 IO4 -> STM32 NRST (OTA) |  |
| PASS | ESP32 IO5 -> STM32 BOOT0 (OTA) |  |
| PASS | STM32 PD0 -> ESP32 EN |  |
| PASS | USART2_TX (PA2) -> ZED RXD (UART1) |  |
| PASS | USART2_RX (PA3) <- ZED TXD (UART1) |  |
| PASS | ZED TIMEPULSE -> PA0 (TIM2_CH1 capture) |  |
| PASS | PA1 (TIM2_CH2 compare) -> ZED EXTINT |  |
| PASS | PD5 -> ZED RESET_N |  |
| PASS | ZED RTK_STAT -> PD6 |  |
| PASS | SPI2_SCK (PB13) -> IMU SPC |  |
| PASS | SPI2_MOSI (PB15) -> IMU SDI |  |
| PASS | SPI2_MISO (PB14) <- IMU SDO |  |
| PASS | PB12 -> IMU CS |  |
| PASS | IMU INT1 -> PB8 |  |
| PASS | I2C1_SCL (PB6) -> LIS2MDL SCL |  |
| PASS | I2C1_SDA (PB7) <-> LIS2MDL SDA |  |
| PASS | I2C1_SCL -> BQ25792 SCL |  |
| PASS | I2C1_SDA <-> BQ25792 SDA |  |
| PASS | I2C1_SCL -> STUSB4500 SCL |  |
| PASS | I2C1_SDA <-> STUSB4500 SDA |  |
| PASS | I2C1_SCL -> BQ34Z100 SCL |  |
| PASS | I2C1_SDA <-> BQ34Z100 SDA |  |
| PASS | LIS2MDL DRDY -> PB9 |  |
| PASS | SDMMC1_D0 (PC8) <-> DAT0 |  |
| PASS | SDMMC1_D1 (PC9) <-> DAT1 |  |
| PASS | SDMMC1_D2 (PC10) <-> DAT2 |  |
| PASS | SDMMC1_D3 (PC11) <-> DAT3 |  |
| PASS | SDMMC1_CMD (PD2) <-> CMD |  |
| PASS | card detect -> PD1 |  |
| PASS | BQ25792 /INT -> PD12 |  |
| PASS | STUSB4500 ALERT -> PD13 |  |
| PASS | SDMMC1_CK (PC12) -> 22R -> card CLK |  |
| PASS | USB DM (PA11) via USBLC6 |  |
| PASS | USB DP (PA12) via USBLC6 |  |
| PASS | USB-C D- (A7/B7) to USBLC6 I/O1 |  |
| PASS | USB-C D+ (A6/B6) to USBLC6 I/O2 |  |
| PASS | BQ25792 D- on the protected USB pair (BC1.2) |  |
| PASS | BQ25792 D+ on the protected USB pair (BC1.2) |  |
| PASS | USBLC6 VBUS reference on +3V3 (VBUS reaches 20 V) |  |
| PASS | Expansion pin 5 <- 33R <- PF7 |  |
| PASS | Expansion pin 6 <- 33R <- PF8 |  |
| PASS | Expansion pin 7 <- 33R <- PF9 |  |
| PASS | Expansion pin 9 <- 33R <- PF6 |  |
| PASS | Expansion pin 11 <- 33R <- PF10 |  |
| PASS | Expansion pin 13 <- 33R <- PF14 |  |
| PASS | Expansion pin 14 <- 33R <- PF15 |  |
| PASS | Expansion pin 8 <- 33R <- PG9 |  |
| PASS | Expansion pin 10 <- 33R <- PG14 |  |
| PASS | Expansion pin 17 <- 33R <- PF12 |  |
| PASS | Expansion pin 18 <- 33R <- PF13 |  |
| PASS | Expansion pin 19 <- 33R <- PF5 |  |
| PASS | Expansion pin 20 <- 33R <- PG4 |  |
| PASS | Expansion pin 21 <- 33R <- PG6 |  |
| PASS | Expansion pin 22 <- 33R <- PG7 |  |
| PASS | Expansion pin 1 = VSYS_EXP |  |
| PASS | Expansion pin 2 = VSYS_EXP |  |
| PASS | Expansion pin 3 = +3V3_EXP |  |
| PASS | Every expansion signal pin has a TPD4E05U06 channel |  |
| PASS | AIN pin 27 -> 1k -> PC2_C |  |
| PASS | AIN pin 28 -> 1k -> PC3_C |  |
| PASS | eFuse input on VSYS |  |
| PASS | eFuse output = VSYS_EXP |  |
| PASS | ILM 909R = 1.0 A (SLVSET8A) |  |
| PASS | eFuse EN from PG3 (EXP_PWR_EN) |  |
| PASS | +3V3_EXP load switch shares EXP_PWR_EN |  |
| PASS | SYNC_OUT buffer driven by PG13 (TIM23_CH2) |  |
| PASS | PPS_OUT buffer driven by the ZED-F9P time pulse |  |
| PASS | SYNC_IN Schmitt output -> PF11 (TIM24_CH1) |  |
| PASS | TLV3501 SHDN low = enabled |  |
| PASS | TLV3501 on the clean clock rail |  |
| PASS | Reference mux B = squared external clock |  |
| PASS | Reference mux select from PG5 (CLK_SEL) |  |
| PASS | CLK_SEL 10k pull-down: onboard XO by default |  |
| PASS | Mux /G low (enabled) |  |
| PASS | XO -> 22R -> mux A |  |
| PASS | Mux Y drives the 3-way reference buffer |  |
| PASS | CLK_EXT_MON -> PG8 (TIM8_ETR) via 100R |  |
| PASS | Memory header pin 7 = PG12 (OCTOSPIM P2) |  |
| PASS | Memory header pin 8 = PG15 (OCTOSPIM P2) |  |
| PASS | Memory header pin 9 = PF0 (OCTOSPIM P2) |  |
| PASS | Memory header pin 10 = PF1 (OCTOSPIM P2) |  |
| PASS | Memory header pin 11 = PF2 (OCTOSPIM P2) |  |
| PASS | Memory header pin 12 = PF3 (OCTOSPIM P2) |  |
| PASS | Memory header pin 15 = PG0 (OCTOSPIM P2) |  |
| PASS | Memory header pin 16 = PG1 (OCTOSPIM P2) |  |
| PASS | Memory header pin 17 = PG10 (OCTOSPIM P2) |  |
| PASS | Memory header pin 18 = PG11 (OCTOSPIM P2) |  |
| PASS | Memory header CLK |  |
| PASS | Memory header pin 1 +3V3 |  |
| PASS | Memory header pin 2 +3V3 |  |
| PASS | U602 VS+ = +3V3A (VOCM default = VREF+/2) |  |
| PASS | U602 VS- = GND |  |
| PASS | U602 PD high = enabled |  |
| PASS | U602 Rf OUT- -> IN+ |  |
| PASS | U602 Rf OUT+ -> IN- |  |
| PASS | U603 VS+ = +3V3A (VOCM default = VREF+/2) |  |
| PASS | U603 VS- = GND |  |
| PASS | U603 PD high = enabled |  |
| PASS | U603 Rf OUT- -> IN+ |  |
| PASS | U603 Rf OUT+ -> IN- |  |
| PASS | STM32 PC4 = ADC_REF_P (ADC differential pair) |  |
| PASS | STM32 PC5 = ADC_REF_N (ADC differential pair) |  |
| PASS | STM32 PB1 = ADC_MEAS_P (ADC differential pair) |  |
| PASS | STM32 PB0 = ADC_MEAS_N (ADC differential pair) |  |
| PASS | U602 OUT+ -> 47R -> ADC P input |  |
| PASS | U603 OUT+ -> 47R -> ADC P input |  |
| PASS | U304 pin 6 on +3V3_PLLT (VP/VVCO/DVDD/SDVDD = AVDD) |  |
| PASS | U304 pin 16 on +3V3_PLLT (VP/VVCO/DVDD/SDVDD = AVDD) |  |
| PASS | U304 pin 17 on +3V3_PLLT (VP/VVCO/DVDD/SDVDD = AVDD) |  |
| PASS | U304 pin 28 on +3V3_PLLT (VP/VVCO/DVDD/SDVDD = AVDD) |  |
| PASS | U304 pin 32 on +3V3_PLLT (VP/VVCO/DVDD/SDVDD = AVDD) |  |
| PASS | U304 ground pin 8 |  |
| PASS | U304 ground pin 9 |  |
| PASS | U304 ground pin 11 |  |
| PASS | U304 ground pin 18 |  |
| PASS | U304 ground pin 21 |  |
| PASS | U304 ground pin 27 |  |
| PASS | U304 ground pin 31 |  |
| PASS | U304 ground pin 33 |  |
| PASS | U304 RSET 4.7k (ICP 5.4 mA full scale) |  |
| PASS | U304 CE high |  |
| PASS | U304 loop filter C1 2.7 nF |  |
| PASS | U304 loop filter R2 1k |  |
| PASS | U304 loop filter C3 680 pF |  |
| PASS | U304 loop filter R1 360R (+C2 47 nF) |  |
| PASS | U304 RFOUT pin 12: 51R pull-up to VVCO rail |  |
| PASS | U304 RFOUT pin 12: 1 nF DC block |  |
| PASS | U304 RFOUT pin 13: 51R pull-up to VVCO rail |  |
| PASS | U304 RFOUT pin 13: 1 nF DC block |  |
| PASS | U304 RFOUT pin 14: 51R pull-up to VVCO rail |  |
| PASS | U304 RFOUT pin 14: 1 nF DC block |  |
| PASS | U304 RFOUT pin 15: 51R pull-up to VVCO rail |  |
| PASS | U304 RFOUT pin 15: 1 nF DC block |  |
| PASS | U304 REFIN AC-coupled 1 nF |  |
| PASS | U304 pin 19 100 nF decoupling |  |
| PASS | U304 pin 23 100 nF decoupling |  |
| PASS | U304 pin 24 100 nF decoupling |  |
| PASS | U306 pin 6 on +3V3_PLLL (VP/VVCO/DVDD/SDVDD = AVDD) |  |
| PASS | U306 pin 16 on +3V3_PLLL (VP/VVCO/DVDD/SDVDD = AVDD) |  |
| PASS | U306 pin 17 on +3V3_PLLL (VP/VVCO/DVDD/SDVDD = AVDD) |  |
| PASS | U306 pin 28 on +3V3_PLLL (VP/VVCO/DVDD/SDVDD = AVDD) |  |
| PASS | U306 pin 32 on +3V3_PLLL (VP/VVCO/DVDD/SDVDD = AVDD) |  |
| PASS | U306 ground pin 8 |  |
| PASS | U306 ground pin 9 |  |
| PASS | U306 ground pin 11 |  |
| PASS | U306 ground pin 18 |  |
| PASS | U306 ground pin 21 |  |
| PASS | U306 ground pin 27 |  |
| PASS | U306 ground pin 31 |  |
| PASS | U306 ground pin 33 |  |
| PASS | U306 RSET 4.7k (ICP 5.4 mA full scale) |  |
| PASS | U306 CE high |  |
| PASS | U306 loop filter C1 2.7 nF |  |
| PASS | U306 loop filter R2 1k |  |
| PASS | U306 loop filter C3 680 pF |  |
| PASS | U306 loop filter R1 360R (+C2 47 nF) |  |
| PASS | U306 RFOUT pin 12: 51R pull-up to VVCO rail |  |
| PASS | U306 RFOUT pin 12: 1 nF DC block |  |
| PASS | U306 RFOUT pin 13: 51R pull-up to VVCO rail |  |
| PASS | U306 RFOUT pin 13: 1 nF DC block |  |
| PASS | U306 RFOUT pin 14: 51R pull-up to VVCO rail |  |
| PASS | U306 RFOUT pin 14: 1 nF DC block |  |
| PASS | U306 RFOUT pin 15: 51R pull-up to VVCO rail |  |
| PASS | U306 RFOUT pin 15: 1 nF DC block |  |
| PASS | U306 REFIN AC-coupled 1 nF |  |
| PASS | U306 pin 19 100 nF decoupling |  |
| PASS | U306 pin 23 100 nF decoupling |  |
| PASS | U306 pin 24 100 nF decoupling |  |
| PASS | TX PLL PDBRF gated by hardware deadman |  |
| PASS | Deadman NOR input A = PE6 (TX_EN_N) |  |
| PASS | Deadman NOR input B = SCAN trigger |  |
| PASS | Deadman output -> 1k -> TX_RF_GATE |  |
| PASS | TX_EN_N pulled up (TX off during MCU reset) |  |
| PASS | U402 VDD pins tied |  |
| PASS | U402 P/S high = serial mode |  |
| PASS | U402 VSS_EXT grounded (internal negative supply) |  |
| PASS | U402 DATA 10k series (datasheet) |  |
| PASS | U402 C16 10k series (datasheet) |  |
| PASS | U503 VDD pins tied |  |
| PASS | U503 P/S high = serial mode |  |
| PASS | U503 VSS_EXT grounded (internal negative supply) |  |
| PASS | U503 DATA 10k series (datasheet) |  |
| PASS | U503 C16 10k series (datasheet) |  |
| PASS | TX DSA powers up at max attenuation (bits high) |  |
| PASS | RX DSA powers up at 0 dB |  |
| PASS | U403 VCC 3.3 V |  |
| PASS | U403 pin 3 grounded (NC pins tied to GND per datasheet) |  |
| PASS | U403 pin 4 grounded (NC pins tied to GND per datasheet) |  |
| PASS | U403 pin 6 grounded (NC pins tied to GND per datasheet) |  |
| PASS | U403 pin 8 grounded (NC pins tied to GND per datasheet) |  |
| PASS | U403 pin 9 grounded (NC pins tied to GND per datasheet) |  |
| PASS | U403 PWDN pulled high (off by default) |  |
| PASS | U403 RFOUT bias choke |  |
| PASS | U403 RFIN DC block |  |
| PASS | U504 VCC 3.3 V |  |
| PASS | U504 pin 3 grounded (NC pins tied to GND per datasheet) |  |
| PASS | U504 pin 4 grounded (NC pins tied to GND per datasheet) |  |
| PASS | U504 pin 6 grounded (NC pins tied to GND per datasheet) |  |
| PASS | U504 pin 8 grounded (NC pins tied to GND per datasheet) |  |
| PASS | U504 pin 9 grounded (NC pins tied to GND per datasheet) |  |
| PASS | U504 PWDN pulled high (off by default) |  |
| PASS | U504 RFOUT bias choke |  |
| PASS | U504 RFIN DC block |  |
| PASS | U404 GND |  |
| PASS | U404 V1/V2 driven by separate (complementary) lines |  |
| PASS | U404 RF port pin 1 DC-blocked |  |
| PASS | U404 RF port pin 3 DC-blocked |  |
| PASS | U404 RF port pin 5 DC-blocked |  |
| PASS | U501 GND |  |
| PASS | U501 V1/V2 driven by separate (complementary) lines |  |
| PASS | U501 RF port pin 1 DC-blocked |  |
| PASS | U501 RF port pin 3 DC-blocked |  |
| PASS | U501 RF port pin 5 DC-blocked |  |
| PASS | U502 GND |  |
| PASS | U502 V1/V2 driven by separate (complementary) lines |  |
| PASS | U502 RF port pin 1 DC-blocked |  |
| PASS | U502 RF port pin 3 DC-blocked |  |
| PASS | U502 RF port pin 5 DC-blocked |  |
| PASS | U505 VCC |  |
| PASS | U505 EN from MCU |  |
| PASS | U505 exposed pad GND |  |
| PASS | U505 IN- bias return 3R (sets ~10 mA) |  |
| PASS | U505 IN+ DC return via ferrite + inductor |  |
| PASS | U505 OUT pin 5: 200R pull-up (low-IF load) |  |
| PASS | U505 OUT pin 6: 200R pull-up (low-IF load) |  |
| PASS | U505 LO+ DC block |  |
| PASS | U505 LO- DC block |  |
| PASS | U506 VCC |  |
| PASS | U506 EN from MCU |  |
| PASS | U506 exposed pad GND |  |
| PASS | U506 IN- bias return 3R (sets ~10 mA) |  |
| PASS | U506 IN+ DC return via ferrite + inductor |  |
| PASS | U506 OUT pin 5: 200R pull-up (low-IF load) |  |
| PASS | U506 OUT pin 6: 200R pull-up (low-IF load) |  |
| PASS | U506 LO+ DC block |  |
| PASS | U506 LO- DC block |  |
| PASS | ZED-F9P VCC from dedicated LDO (no ferrite) |  |
| PASS | ZED-F9P V_BCKP from always-on rail |  |
| PASS | ZED-F9P V_USB grounded (USB unused, integration manual) |  |
| PASS | VCC_RF 10R current limit to antenna bias |  |
| PASS | RF_IN DC block 47 pF |  |
| PASS | ISM330DHCX CS driven (SPI mode) |  |
| PASS | ISM330DHCX SDx tied (datasheet) |  |
| PASS | ISM330DHCX SCx tied (datasheet) |  |
| PASS | LIS2MDL CS high = I2C |  |
| PASS | LIS2MDL C1 220 nF |  |
| PASS | ESP32 3V3 |  |
| PASS | ESP32 EN 10k pull-up |  |
| PASS | ESP32 EN 1 uF RC |  |
| PASS | ESP32 IO0 pull-up |  |
| PASS | ESP32 strap pin 16 left at default |  |
| PASS | ESP32 strap pin 26 left at default |  |
| PASS | ESP32 strap pin 15 left at default |  |
| PASS | ESP32 IO35 (octal PSRAM) unused |  |
| PASS | ESP32 IO36 (octal PSRAM) unused |  |
| PASS | ESP32 IO37 (octal PSRAM) unused |  |
