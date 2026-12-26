# Bill of materials - I/O panel board

Generated from the KiCad netlist by `tools/schgen/bom.py`; regenerate with
`python3 tools/schgen/build_io.py --verify --export`.

**32 placed parts in 23 orderable lines, about $18 of components per board at 1-10 pcs.** That is components only: the bare PCB, battery, enclosure and antenna pod are costed in the README.

Identical passives are merged into one line at the highest voltage rating any position needs, so each line is one thing to buy. Capacitor ratings come from the highest-voltage net the part touches with at least 2x margin for MLCC DC-bias derating; 0402 parts in the RF path should be C0G and thin-film. Test points, fiducials, mounting holes and net ties are not listed (2 placements).

## Cost by category

| Category | Lines | Parts | Est. $ |
|---|---|---|---|
| Processing and memory | 1 | 1 | 6.60 |
| Interface and protection | 4 | 6 | 2.55 |
| Connectors | 2 | 2 | 5.40 |
| Electromechanical | 5 | 5 | 3.10 |
| Passives | 11 | 18 | 0.70 |
| **Total** | **23** | **32** | **18.35** |

## Processing and memory

MCUs, wireless, storage

| Qty | Value | Spec | Manufacturer | MPN | Refs | Ext $ |
|---|---|---|---|---|---|---|
| 1 | ESP32-S3-WROOM-1-N16R8 |  | Espressif | ESP32-S3-WROOM-1-N16R8 | U101 | 6.60 |

## Interface and protection

logic, comparators, ESD, load switches

| Qty | Value | Spec | Manufacturer | MPN | Refs | Ext $ |
|---|---|---|---|---|---|---|
| 1 | 150141M173100 | RGB, common anode, Vf 2.0/3.2/3.2 V | Wuerth Elektronik | 150141M173100 | D101 | 1.20 |
| 3 | SN74LVC1G07DBVR | open drain, 5 V tolerant: sinks the LED from +5V_AUX | Texas Instruments | SN74LVC1G07DBVR | U102 U103 U104 | 1.05 |
| 1 | 2N7002 |  | Nexperia | 2N7002K,215 | Q101 | 0.15 |
| 1 | BAT54WS |  | Nexperia | BAT54WS,115 | D102 | 0.15 |

## Connectors

| Qty | Value | Spec | Manufacturer | MPN | Refs | Ext $ |
|---|---|---|---|---|---|---|
| 1 | IO_PANEL | same keyed header as J701; joined by an FFSD-20-D ribbon assembly | Samtec | FTSH-120-01-L-DV-K | J101 | 5.20 |
| 1 | ESP_PROG | Factory flashing (esptool) | Harwin/generic | 1x06 2.54 mm header (DNP in production) | J102 | 0.20 |

## Electromechanical

switches, buzzer, LEDs, crystals

| Qty | Value | Spec | Manufacturer | MPN | Refs | Ext $ |
|---|---|---|---|---|---|---|
| 1 | CMT-8504-100-SMT |  | CUI Devices | CMT-8504-100-SMT | BZ101 | 1.50 |
| 1 | BOOT |  | E-Switch | TL3342F160QG | SW101 | 0.40 |
| 1 | MARK |  | E-Switch | TL3342F160QG | SW104 | 0.40 |
| 1 | POWER |  | E-Switch | TL3342F160QG | SW102 | 0.40 |
| 1 | SCAN |  | E-Switch | TL3342F160QG | SW103 | 0.40 |

## Passives

resistors, capacitors, inductors, ferrites

| Qty | Value | Spec | Manufacturer | MPN | Refs | Ext $ |
|---|---|---|---|---|---|---|
| 2 | 1u | 0805 X7R 10 V | Murata/Samsung/TDK |  | C103 C106 | 0.24 |
| 1 | 22u | 1206 X5R/X7R 10 V | Murata/Samsung/TDK |  | C101 | 0.12 |
| 3 | 100n | 0402 X7R 16 V | Murata/Samsung/TDK |  | C102 C105 C107 | 0.09 |
| 4 | 33 | 0402 0.1% thin film - series termination for the panel ribbon |  |  | R101 R102 R103 R104 | 0.08 |
| 2 | 10k | 0805 1% | Yageo | RC0805FR-0710KL | R105 R106 | 0.04 |
| 1 | 10n | 0402 X7R 16 V | Murata/Samsung/TDK |  | C104 | 0.03 |
| 1 | 100 | 0805 1% | Yageo | RC0805FR-07100RL | R110 | 0.02 |
| 1 | 100k | 0805 1% | Yageo | RC0805FR-07100KL | R111 | 0.02 |
| 1 | 1k | 0805 1% | Yageo | RC0805FR-071KL | R108 | 0.02 |
| 1 | 560 | 0805 1% | Yageo | RC0805FR-07560RL | R107 | 0.02 |
| 1 | 680 | 0805 1% | Yageo | RC0805FR-07680RL | R109 | 0.02 |

