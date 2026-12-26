# 06 - Bill of materials - main board

Generated from the KiCad netlist by `tools/schgen/bom.py`; regenerate with
`python3 tools/schgen/build_gpr.py --verify --export`.

**494 placed parts in 139 orderable lines, about $254 of components per board at 1-10 pcs.** That is components only: the bare PCB, battery, enclosure and antenna pod are costed in the README.

Identical passives are merged into one line at the highest voltage rating any position needs, so each line is one thing to buy. Capacitor ratings come from the highest-voltage net the part touches with at least 2x margin for MLCC DC-bias derating; 0402 parts in the RF path should be C0G and thin-film. Test points, fiducials, mounting holes and net ties are not listed (4 placements).

## Cost by category

| Category | Lines | Parts | Est. $ |
|---|---|---|---|
| RF and synthesis | 7 | 14 | 89.26 |
| Processing and memory | 1 | 1 | 12.20 |
| Positioning and sensing | 2 | 2 | 8.80 |
| Power | 11 | 22 | 22.60 |
| Interface and protection | 20 | 36 | 18.61 |
| Connectors | 18 | 18 | 77.50 |
| Electromechanical | 1 | 1 | 0.60 |
| Passives | 79 | 400 | 24.52 |
| **Total** | **139** | **494** | **254.09** |

## RF and synthesis

the signal chain: synthesisers, mixers, attenuators, amplifiers, switches

| Qty | Value | Spec | Manufacturer | MPN | Refs | Ext $ |
|---|---|---|---|---|---|---|
| 2 | ADF4351BCPZ |  | Analog Devices | ADF4351BCPZ | U304 U306 | 50.40 |
| 2 | LT5560EDD#PBF | tube SKU has stock, reel does not: forward-buy 50 (docs/16_mixer_alternatives.md) | Analog Devices | LT5560EDD#PBF | U505 U506 | 12.26 |
| 2 | PE4312C-Z |  | pSemi (Murata) | PE4312C-Z | U402 U503 | 12.20 |
| 2 | THS4521IDGK |  | Texas Instruments | THS4521IDGKR | U602 U603 | 7.60 |
| 2 | TRF37A73IDSGR |  | Texas Instruments | TRF37A73IDSGR | U403 U504 | 2.80 |
| 3 | AS179-92LF |  | Skyworks | AS179-92LF | U404 U501 U502 | 2.40 |
| 1 | ECS-2520MV-250-BN-TR | 25 MHz CMOS XO | ECS | ECS-2520MV-250-BN-TR | Y301 | 1.60 |

## Processing and memory

MCUs, wireless, storage

| Qty | Value | Spec | Manufacturer | MPN | Refs | Ext $ |
|---|---|---|---|---|---|---|
| 1 | STM32H723ZGT6 |  | STMicroelectronics | STM32H723ZGT6 | U201 | 12.20 |

## Positioning and sensing

GNSS, IMU, magnetometer

| Qty | Value | Spec | Manufacturer | MPN | Refs | Ext $ |
|---|---|---|---|---|---|---|
| 1 | ISM330DHCXTR |  | STMicroelectronics | ISM330DHCXTR | U801 | 6.00 |
| 1 | LIS2MDLTR |  | STMicroelectronics | LIS2MDLTR | U802 | 2.80 |

## Power

charging, regulation, protection, fuel gauge

| Qty | Value | Spec | Manufacturer | MPN | Refs | Ext $ |
|---|---|---|---|---|---|---|
| 2 | TPS62130RGTR |  | Texas Instruments | TPS62130RGTR | U101 U102 | 5.00 |
| 1 | BQ25792RQMR | pin-compatible with the BQ25798 library symbol (SLUSDG1C Table 7-1) | Texas Instruments | BQ25792RQMR | U1003 | 4.90 |
| 4 | CSD17581Q3A | ACFET (USB) 30 V 3.8 mOhm | Texas Instruments | CSD17581Q3AT | Q1001 Q1002 Q1003 Q1004 | 3.00 |
| 1 | STUSB4500QTR |  | STMicroelectronics | STUSB4500QTR | U1002 | 2.40 |
| 5 | TPS7A2033PDBVR |  | Texas Instruments | TPS7A2033PDBVR | U301 U305 U307 U401 U601 | 2.25 |
| 4 | PGB1010603MR |  | Littelfuse | PGB1010603MR | D401 D402 D501 D502 | 1.40 |
| 1 | BQ29209DRBR |  | Texas Instruments | BQ29209DRBR | U1005 | 1.30 |
| 1 | 3A hold |  | Littelfuse | 1812L300/16GR | F1001 | 0.60 |
| 1 | MCP1703AT-3302E/CB | always-on: STM32 VBAT/RTC, GNSS V_BCKP | Microchip | MCP1703AT-3302E/CB | U103 | 0.60 |
| 1 | MCP1703AT-5002E/CB | wheel encoder supply (from VSYS) | Microchip | MCP1703AT-5002E/CB | U104 | 0.60 |
| 1 | DMP3013SFV | P-ch 30 V 11 mOhm, reverse-battery FET | Diodes Inc | DMP3013SFV-7 | Q1005 | 0.55 |

## Interface and protection

logic, comparators, ESD, load switches

| Qty | Value | Spec | Manufacturer | MPN | Refs | Ext $ |
|---|---|---|---|---|---|---|
| 1 | BQ34Z100PWR-R2 |  | Texas Instruments | BQ34Z100PWR-R2 | U1004 | 5.20 |
| 1 | TLV3501AIDBVR |  | Texas Instruments | TLV3501AIDBVR | U1111 | 2.60 |
| 5 | TPD4E05U06DQAR |  | Texas Instruments | TPD4E05U06DQAR | U1101 U1102 U1103 U1104 U1105 | 2.25 |
| 1 | TPS259621DDAR |  | Texas Instruments | TPS259621DDAR | U1106 | 1.10 |
| 9 | ESD9B5.0ST5G |  | onsemi | ESD9B5.0ST5G | D901 D902 D903 D904 D905 D906 D907 D1101 D1102 | 1.08 |
| 3 | SN74LVC1G125DBVR |  | Texas Instruments | SN74LVC1G125DBVR | U1108 U1109 U1112 | 0.90 |
| 2 | TPS22919DCKR | load switch, quick discharge | Texas Instruments | TPS22919DCKR | U903 U1107 | 0.80 |
| 1 | TPS2051CDBVR | 0.5 A current-limited switch | Texas Instruments | TPS2051CDBVR | U901 | 0.70 |
| 1 | SN74LVC2G17DBVR |  | Texas Instruments | SN74LVC2G17DBVR | U902 | 0.56 |
| 1 | 74LVC3G34DCUR |  | Texas Instruments | SN74LVC3G34DCUR | U302 | 0.50 |
| 1 | SN74LVC2G157DCUR |  | Texas Instruments | SN74LVC2G157DCUR | U303 | 0.45 |
| 1 | USBLC6-2SC6 |  | STMicroelectronics | USBLC6-2SC6 | U1001 | 0.45 |
| 1 | SN74LVC1G02DBVR |  | Texas Instruments | SN74LVC1G02DBVR | U202 | 0.40 |
| 1 | SMF18A | 18 V standoff, 29 V clamp | Littelfuse | SMF18A | D1002 | 0.35 |
| 1 | SMF20A | 20 V standoff (PD 20 V), 32 V clamp | Littelfuse | SMF20A | D1001 | 0.35 |
| 2 | BAT54C |  | Nexperia | BAT54C,215 | D101 D102 | 0.30 |
| 1 | SN74LVC1G17DBVR |  | Texas Instruments | SN74LVC1G17DBVR | U1110 | 0.30 |
| 1 | CHG |  | Lite-On | LTST-C170KFKT (amber 0805) | D1003 | 0.20 |
| 1 | BSS138 |  | onsemi | BSS138 | Q101 | 0.12 |
| 1 | SN74LVC1G32DBVR | PA power-down = TXAMP_PD_MCU OR TRIG_N |  |  | U203 | 0.00 |

## Connectors

| Qty | Value | Spec | Manufacturer | MPN | Refs | Ext $ |
|---|---|---|---|---|---|---|
| 1 | CLK_IN | 10 or 25 MHz reference, 0 to +13 dBm | Amphenol RF | 132289 | J1102 | 8.70 |
| 1 | CLK_OUT | reference out, 3.3 V CMOS into 50 ohm | Amphenol RF | 132289 | J1103 | 8.70 |
| 1 | RX_A |  | Amphenol RF | 132289 | J501 | 8.70 |
| 1 | RX_B |  | Amphenol RF | 132289 | J502 | 8.70 |
| 1 | TX_A |  | Amphenol RF | 132289 | J401 | 8.70 |
| 1 | TX_B |  | Amphenol RF | 132289 | J402 | 8.70 |
| 1 | IO_PANEL | mates with J101 on GPR-IO via a 40-way 1.27 mm IDC ribbon | Samtec | FTSH-120-01-L-DV-K | J701 | 5.20 |
| 1 | EXPANSION | keyed 2x14 1.27 mm; array / cart / accessory bus | Samtec | FTSH-114-01-L-DV-K | J1101 | 4.20 |
| 1 | SWD | ARM Cortex 10-pin debug (Tag-Connect TC2050 alternative) | Samtec | FTSH-105-01-L-DV-K | J201 | 3.50 |
| 1 | MEM_ADDON | memory add-on, 1.27 mm | Samtec | FTSH-110-01-L-DV-K | J1104 | 3.40 |
| 1 | microSD |  | Hirose | DM3AT-SF-PEJM5 | J901 | 2.80 |
| 1 | RTK_ADDON | optional RTK GNSS mezzanine. Odd: 1 +3V8_RF, 5 +3V3_AON, rest GND. Even: 2 TXD 4 RXD 6 TXD2 8 RXD2 10 PPS 12 EXTINT 14 RST_N 16 RTK | Samtec | FTSH-108-01-L-DV-K | J801 | 2.20 |
| 1 | DC IN | 5.5 x 2.1 mm, centre +, 5-18 V | CUI Devices | PJ-036AH-SMT-TR | J1002 | 1.10 |
| 1 | USB-C | USB PD sink 5-20 V, up to 3 A | GCT | USB4105-GF-A | J1001 | 0.80 |
| 1 | ACC/POD | 1:3V3 2:SDA 3:SCL 4:INT 5:GND (antenna pod ID/cal EEPROM) | JST | SM05B-GHS-TB(LF)(SN) | J904 | 0.70 |
| 1 | HANDLE | 1:SCAN 2:MARK 3:GND 4:3V3 (LED) | JST | SM04B-GHS-TB(LF)(SN) | J903 | 0.60 |
| 1 | WHEEL | 1:+5V 2:A 3:B 4:GND | JST | SM04B-GHS-TB(LF)(SN) | J902 | 0.60 |
| 1 | BATTERY 2S | 1:BAT+ 2:MID 3:NTC 4:BAT-  (2S Li-ion pack with protection PCB) | JST | B4B-XH-A(LF)(SN) | J1003 | 0.20 |

## Electromechanical

switches, buzzer, LEDs, crystals

| Qty | Value | Spec | Manufacturer | MPN | Refs | Ext $ |
|---|---|---|---|---|---|---|
| 1 | 32.768kHz |  | Abracon | ABS07-32.768KHZ-7-T | Y201 | 0.60 |

## Passives

resistors, capacitors, inductors, ferrites

| Qty | Value | Spec | Manufacturer | MPN | Refs | Ext $ |
|---|---|---|---|---|---|---|
| 2 | 2.2u | XAL4020 inductor | Coilcraft | XAL4020-222MEC | L101 L102 | 3.80 |
| 26 | 1u | 0805 X7R 50 V | Murata/Samsung/TDK |  | C114...C1107 | 3.12 |
| 1 | 2.2u | XAL5030 inductor - 2.2 uH (750 kHz), Isat > 7 A | Coilcraft | XAL5030-222MEC | L1001 | 2.40 |
| 70 | 100n | 0402 X7R 25 V | Murata/Samsung/TDK |  | C101...C1117 | 2.10 |
| 15 | 10u | 1206 X7R 50 V | Murata/Samsung/TDK |  | C103...C1105 | 1.80 |
| 9 | 10u | 0805 X7R 10 V | Murata/Samsung/TDK |  | C308 C333 C402 C602 C605 C806 C901 C904 C1116 | 1.08 |
| 34 | 1n | 0402 C0G/NP0 50 V | Murata/Samsung/TDK |  | C317...C1009 | 1.02 |
| 2 | 680n | 0805 inductor | Coilcraft | 0805CS-681XJLC | L503 L504 | 0.70 |
| 2 | 100n | 0603 inductor | Coilcraft | 0603CS-R10XJLU | L401 L501 | 0.60 |
| 5 | 2.2u | 0805 X7R 10 V | Murata/Samsung/TDK |  | C203 C204 C302 C307 C332 | 0.60 |
| 5 | 22u | 0805 X5R/X7R 10 V | Murata/Samsung/TDK |  | C106 C107 C111 C112 C113 | 0.60 |
| 24 | 10k | 0402 1% | Yageo | RC0402FR-0710KL | R204...R1134 | 0.48 |
| 24 | 33 | 0402 0.1% thin film - series termination for the panel ribbon |  |  | R701...R1135 | 0.48 |
| 12 | 10p | 0402 C0G/NP0 50 V | Murata/Samsung/TDK |  | C225...C348 | 0.36 |
| 3 | 1u | 0402 X7R 10 V | Murata/Samsung/TDK |  | C1003 C1004 C1027 | 0.36 |
| 3 | 4.7u | 0805 X7R 25 V - PWR_EN hold-up: rides out an MCU reset (>= 200 ms) | Murata/Samsung/TDK |  | C102 C217 C1025 | 0.36 |
| 1 | 10m | 2512 1% - 1 %, 1 W; Kelvin-route SNS_P / SNS_N | Yageo | RC2512FK-0710mL | R1013 | 0.30 |
| 2 | 1u | 0805 inductor | Murata | LQM21PN1R0MC0D | L402 L502 | 0.30 |
| 12 | 51 | 0402 0.1% thin film - RF path: thin-film (e.g. Vishay FC0402/Susumu RG1005) |  |  | R310...R325 | 0.24 |
| 7 | 100n | 0805 X7R 50 V | Murata/Samsung/TDK |  | C303 C305 C1001 C1006 C1012 C1016 C1022 | 0.21 |
| 2 | BLM18HE601SN1 |  | Murata | BLM18HE601SN1D | FB501 FB502 | 0.20 |
| 8 | 4.7k | 0402 1% | Yageo | RC0402FR-074K7L | R909 R911 R916 R917 R1022 R1023 R1116 R1117 | 0.16 |
| 5 | 100p | 0402 C0G/NP0 50 V | Murata/Samsung/TDK |  | C404 C506 C517 C525 C1111 | 0.15 |
| 1 | BLM21PG221SN1 |  | Murata | BLM21PG221SN1D | FB101 | 0.15 |
| 7 | 100 | 0402 0.1% thin film - quick output discharge |  |  | R915 R1011 R1016 R1017 R1018 R1122 R1131 | 0.14 |
| 6 | 100k | 0805 1% | Yageo | RC0805FR-07100KL | R105 R106 R111 R306 R316 R401 | 0.12 |
| 4 | 10n | 0402 X7R 16 V | Murata/Samsung/TDK |  | C516 C524 C1101 C1102 | 0.12 |
| 6 | 1k | 0805 1% - fault limit on the panel ribbon: 8.4 mA worst case | Yageo | RC0805FR-071KL | R103 R205 R309 R319 R908 R910 | 0.12 |
| 4 | 1n | 0805 C0G/NP0 50 V | Murata/Samsung/TDK |  | C609 C612 C616 C619 | 0.12 |
| 1 | 2.2u | 1206 X7R 50 V | Murata/Samsung/TDK |  | C1005 | 0.12 |
| 6 | 330 | 0805 1% | Yageo | RC0805FR-07330RL | R201 R202 R601 R604 R607 R610 | 0.12 |
| 6 | 47k | 0402 1% | Yageo | RC0402FR-0747KL | R902 R903 R904 R905 R906 R1006 | 0.12 |
| 4 | 68p | 0805 C0G/NP0 50 V | Murata/Samsung/TDK |  | C608 C611 C615 C618 | 0.12 |
| 1 | 10k NTC | place at the battery connector | Murata | NCP18XH103F03RB | TH1001 | 0.10 |
| 3 | 3.3n | 0402 X7R 16 V | Murata/Samsung/TDK |  | C105 C110 C1104 | 0.09 |
| 4 | 1k | 0402 1% | Yageo | RC0402FR-071KL | R405 R1118 R1119 R1126 | 0.08 |
| 4 | 200 | 0402 0.1% thin film - RF path: thin-film (e.g. Vishay FC0402/Susumu RG1005) |  |  | R507 R508 R515 R516 | 0.08 |
| 4 | 4.99k | 0805 1% | Yageo | RC0805FR-074K99L | R602 R605 R608 R611 | 0.08 |
| 4 | 47 | 0805 1% | Yageo | RC0805FR-0747RL | R603 R606 R609 R612 | 0.08 |
| 4 | 75 | 0402 0.1% thin film - RF path: thin-film (e.g. Vishay FC0402/Susumu RG1005) |  |  | R505 R506 R513 R514 | 0.08 |
| 3 | 100k | 0402 1% | Yageo | RC0402FR-07100KL | R1005 R1012 R1120 | 0.06 |
| 2 | 2.7n | 0805 X7R 16 V | Murata/Samsung/TDK |  | C324 C349 | 0.06 |
| 2 | 220n | 0805 X7R 16 V | Murata/Samsung/TDK |  | C606 C613 | 0.06 |
| 3 | 33 | 0805 1% | Yageo | RC0805FR-0733RL | R303 R304 R305 | 0.06 |
| 3 | 360 | 0402 0.1% thin film - RCB (balance) |  |  | R1019 R1020 R1021 | 0.06 |
| 2 | 47n | 0805 X7R 16 V | Murata/Samsung/TDK |  | C325 C350 | 0.06 |
| 2 | 47n | 0402 X7R 50 V - bootstrap, >= 10 V across | Murata/Samsung/TDK |  | C1007 C1008 | 0.06 |
| 2 | 680p | 0805 C0G/NP0 50 V | Murata/Samsung/TDK |  | C326 C351 | 0.06 |
| 2 | 22 | 0805 1% | Yageo | RC0805FR-0722RL | R301 R901 | 0.04 |
| 2 | 3 | 0402 1% | Yageo | RC0402FR-073RL | R504 R512 | 0.04 |
| 2 | 360 | 0805 1% | Yageo | RC0805FR-07360RL | R308 R318 | 0.04 |
| 2 | 4.7k | 0805 1% | Yageo | RC0805FR-074K7L | R307 R317 | 0.04 |
| 2 | 47k | 0805 1% | Yageo | RC0805FR-0747KL | R104 R107 | 0.04 |
| 2 | 61.9 | 0402 0.1% thin film - RF path: thin-film (e.g. Vishay FC0402/Susumu RG1005) |  |  | R509 R511 | 0.04 |
| 2 | 95.3 | 0402 0.1% thin film - RF path: thin-film (e.g. Vishay FC0402/Susumu RG1005) |  |  | R406 R408 | 0.04 |
| 1 | 220n | 0402 X7R 16 V | Murata/Samsung/TDK |  | C804 | 0.03 |
| 1 | 330n | 0402 X7R 16 V - OVP delay ~3 s | Murata/Samsung/TDK |  | C1030 | 0.03 |
| 1 | 100 | 0805 1% | Yageo | RC0805FR-07100RL | R912 | 0.02 |
| 1 | 10k | 0805 1% | Yageo | RC0805FR-0710KL | R206 | 0.02 |
| 1 | 16.5k | 0402 1% - 0.1 % 25 ppm | Yageo | RC0402FR-0716K5L | R1015 | 0.02 |
| 1 | 160k | 0805 1% | Yageo | RC0805FR-07160KL | R109 | 0.02 |
| 1 | 165k | 0402 1% - 0.1 % 25 ppm | Yageo | RC0402FR-07165KL | R1014 | 0.02 |
| 1 | 1M | 0805 1% | Yageo | RC0805FR-071ML | R101 | 0.02 |
| 1 | 1M | 0402 1% - offset: idles low, no input | Yageo | RC0402FR-071ML | R1128 | 0.02 |
| 1 | 2.2 | 1206 1% - hot-plug RC snubber | Yageo | RC1206FR-072R2L | R1002 | 0.02 |
| 1 | 2.2k | 0805 1% | Yageo | RC0805FR-072K2L | R1010 | 0.02 |
| 1 | 22 | 0402 0.1% thin film - RF path: thin-film (e.g. Vishay FC0402/Susumu RG1005) |  |  | R203 | 0.02 |
| 1 | 22k | 0402 1% | Yageo | RC0402FR-0722KL | R1004 | 0.02 |
| 1 | 249 | 0402 0.1% thin film - RF path: thin-film (e.g. Vishay FC0402/Susumu RG1005) |  |  | R510 | 0.02 |
| 1 | 30.1k | 0402 1% | Yageo | RC0402FR-0730K1L | R1008 | 0.02 |
| 1 | 330k | 0805 1% | Yageo | RC0805FR-07330KL | R102 | 0.02 |
| 1 | 374k | 0805 1% | Yageo | RC0805FR-07374KL | R110 | 0.02 |
| 1 | 470 | 0805 1% - 0.25 W | Yageo | RC0805FR-07470RL | R1001 | 0.02 |
| 1 | 49.9 | 0402 0.1% thin film - 1 %, 50 ohm termination |  |  | R1127 | 0.02 |
| 1 | 499k | 0805 1% | Yageo | RC0805FR-07499KL | R108 | 0.02 |
| 1 | 5.23k | 0402 1% | Yageo | RC0402FR-075K23L | R1009 | 0.02 |
| 1 | 71.5 | 0402 0.1% thin film - RF path: thin-film (e.g. Vishay FC0402/Susumu RG1005) |  |  | R407 | 0.02 |
| 1 | 8.2k | 0402 1% - 1 % | Yageo | RC0402FR-078K2L | R1007 | 0.02 |
| 1 | 909 | 0402 0.1% thin film - 1 %: 1.0 A limit |  |  | R1121 | 0.02 |

