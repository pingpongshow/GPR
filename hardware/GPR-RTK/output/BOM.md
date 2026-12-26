# Bill of materials - RTK GNSS mezzanine

Generated from the KiCad netlist by `tools/schgen/bom.py`; regenerate with
`python3 tools/schgen/build_rtk.py --verify --export`.

**17 placed parts in 15 orderable lines, about $141 of components per board at 1-10 pcs.** That is components only: the bare PCB, battery, enclosure and antenna pod are costed in the README.

Identical passives are merged into one line at the highest voltage rating any position needs, so each line is one thing to buy. Capacitor ratings come from the highest-voltage net the part touches with at least 2x margin for MLCC DC-bias derating; 0402 parts in the RF path should be C0G and thin-film. Test points, fiducials, mounting holes and net ties are not listed (1 placements).

## Cost by category

| Category | Lines | Parts | Est. $ |
|---|---|---|---|
| Positioning and sensing | 1 | 1 | 128.00 |
| Power | 2 | 2 | 0.80 |
| Interface and protection | 1 | 1 | 0.20 |
| Connectors | 2 | 2 | 11.20 |
| Passives | 9 | 11 | 0.81 |
| **Total** | **15** | **17** | **141.01** |

## Positioning and sensing

GNSS, IMU, magnetometer

| Qty | Value | Spec | Manufacturer | MPN | Refs | Ext $ |
|---|---|---|---|---|---|---|
| 1 | ZED-F9P-05B |  | u-blox | ZED-F9P-05B | U102 | 128.00 |

## Power

charging, regulation, protection, fuel gauge

| Qty | Value | Spec | Manufacturer | MPN | Refs | Ext $ |
|---|---|---|---|---|---|---|
| 1 | TPS7A2033PDBVR |  | Texas Instruments | TPS7A2033PDBVR | U101 | 0.45 |
| 1 | PGB1010603MR |  | Littelfuse | PGB1010603MR | D102 | 0.35 |

## Interface and protection

logic, comparators, ESD, load switches

| Qty | Value | Spec | Manufacturer | MPN | Refs | Ext $ |
|---|---|---|---|---|---|---|
| 1 | RTK |  | Lite-On | LTST-C170KGKT (green 0805) | D101 | 0.20 |

## Connectors

| Qty | Value | Spec | Manufacturer | MPN | Refs | Ext $ |
|---|---|---|---|---|---|---|
| 1 | GNSS_ANT | active L1/L2 antenna | Amphenol RF | 132289 | J102 | 8.70 |
| 1 | TO_MAIN | mates with J801 (FTSH-108-01-L-DV-K) on the main board | Samtec | CLP-108-02-L-D | J101 | 2.50 |

## Passives

resistors, capacitors, inductors, ferrites

| Qty | Value | Spec | Manufacturer | MPN | Refs | Ext $ |
|---|---|---|---|---|---|---|
| 2 | 1u | 0805 X7R 10 V | Murata/Samsung/TDK |  | C101 C103 | 0.24 |
| 1 | 10u | 0805 X7R 10 V | Murata/Samsung/TDK |  | C102 | 0.12 |
| 1 | 2.2u | 0805 X7R 10 V | Murata/Samsung/TDK |  | C105 | 0.12 |
| 1 | 47n | 0402 inductor | Murata | LQG15HS47NJ02D | L101 | 0.10 |
| 1 | BLM15HB121SH1 |  | Murata | BLM15HB121SH1D | FB101 | 0.10 |
| 2 | 100n | 0402 X7R 16 V | Murata/Samsung/TDK |  | C104 C107 | 0.06 |
| 1 | 47p | 0402 C0G/NP0 50 V - C0G, 50R line | Murata/Samsung/TDK |  | C106 | 0.03 |
| 1 | 10 | 0805 1% | Yageo | RC0805FR-0710RL | R102 | 0.02 |
| 1 | 1k | 0805 1% | Yageo | RC0805FR-071KL | R101 | 0.02 |

