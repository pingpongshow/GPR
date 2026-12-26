# Hardware — GPR-1 main board (rev A)

Three projects. All generated — schematics by `tools/schgen/build_gpr.py`, `build_io.py` and
`build_rtk.py`, boards by `tools/pcbgen/build_pcb.py`.

| | What | Schematic | Board |
|---|---|---|---|
| `GPR-main` | the radar | 11 sheets, 498 parts, ERC clean, 429 rules | 160 × 120 mm, 6 layer, **placed, not routed** |
| `GPR-IO` | lid panel: ESP32, LED, buzzer, buttons | 1 sheet, 34 parts, ERC clean, 48 rules | 110 × 55 mm, 4 layer, **placed, not routed** |
| `GPR-RTK` | optional RTK GNSS mezzanine | 1 sheet, 18 parts, ERC clean | 46 × 36 mm, 4 layer, **placed, not routed** |

`GPR-IO` plugs into J701 on a 40-way ribbon; `GPR-RTK` plugs into J801. See
[`docs/18_io_panel.md`](../docs/18_io_panel.md) and [`docs/15_rtk_option.md`](../docs/15_rtk_option.md).

`GPR-main/` is a KiCad 10 project. It is **generated** by `tools/schgen/build_gpr.py`, so edit the Python and regenerate. If you edit in KiCad directly, the generator will overwrite those edits the next time it runs; after that point, treat the KiCad files as the master.

| Sheet | File | Content | Refs |
|---|---|---|---|
| Root | `GPR.kicad_sch` | Hierarchical block diagram, every inter-sheet net wired | — |
| Power | `sheets/power.kicad_sch` | Soft power (VBAT/VSYS OR, /QON wake FET; the button itself is on `GPR-IO`), 2× TPS62130 from VSYS, MCP1703 ×2, VBAT sense | 1xx |
| MCU | `sheets/mcu.kicad_sch` | STM32H723ZGT6 (LQFP-144), SWD, LSE, VCAP, deadman NOR gate, OSPI clock termination (A2 sheet) | 2xx |
| Synthesizers | `sheets/synth.kicad_sch` | 25 MHz XO, 74LVC2G157 reference mux (XO / external), 74LVC3G34 fan-out, ADF4351 TX/LO with loop filters and LDOs | 3xx |
| TX chain | `sheets/rf_tx.kicad_sch` | PE4312 DSA, TRF37A73 PA, loop-back tap, AS179 TX switch, SMA TX_A/TX_B, +3V3_RF LDO | 4xx |
| RX chain | `sheets/rf_rx.kicad_sch` | RX/cal switches, PE4312, TRF37A73 LNA, LT5560 MEAS + REF mixers | 5xx |
| IF / ADC | `sheets/if_adc.kicad_sch` | THS4521 ×2 FDA drivers, +3V3A LDO | 6xx |
| I/O panel | `sheets/panel.kicad_sch` | J701, the 40-way ribbon header to `GPR-IO`, and five 33 Ω series terminations | 7xx |
| Positioning | `sheets/gnss_imu.kicad_sch` | **RTK add-on header J801** (module moved to `GPR-RTK`), ISM330DHCX, LIS2MDL | 8xx |
| I/O | `sheets/io.kicad_sch` | microSD, wheel encoder, handle, pod/accessory port (LED, buzzer and buttons moved to `GPR-IO`) | 9xx |
| Power input | `sheets/charger.kicad_sch` | USB-C + STUSB4500 PD sink, DC jack, ACFET/RBFET input pairs, BQ25792 charger, reverse-battery P-FET, 10 mΩ shunt, BQ34Z100-R2 gauge, BQ29209 balancer (A2 sheet) | 10xx |
| Expansion | `sheets/expansion.kicad_sch` | Array connector with 33 Ω + TPD4E05U06 ESD, TPS259621 eFuse + TPS22919, SYNC/PPS buffers, TLV3501 reference input, reference output, memory add-on header (A2 sheet) | 11xx |

**Library.** Symbols are embedded in the schematic. `lib/GPR.kicad_sym` holds the custom symbols (PE4312, BQ34Z100-R2, BQ29209), registered in `sym-lib-table`. The BQ25792 uses the pin-identical stock BQ25798 symbol. Footprints come from the stock KiCad 10 libraries.

**Outputs** (`output/`):
* `GPR-schematic.pdf`
* `GPR-BOM.csv` (KiCad grouped BOM)
* `GPR-BOM-purchasing.csv` (MPNs, derived capacitor voltage ratings, cost estimate)
* `GPR.net`
* `GPR-placement.svg` (top view of the placed board)

**Board files.** `GPR.kicad_pcb` is generated from the netlist plus a floorplan; `GPR.kicad_pro`
carries the net classes and DRC constraints; `GPR.kicad_dru` carries the rules a net class cannot
express. `build/placement.md` lists every fixed part with the reason for its position, the zone
table with headroom figures, and every check's result.

**Wiring convention.** Parts are connected with real wires. Local labels are used only where a pin field is too dense to route readably (for example the mixer IN− bias node and the SD pull-up bank). Hierarchical labels are used only for inter-sheet signals. Power rails use global power symbols.

## PCB layout

Done for placement, not for routing. Full account in [`docs/17_pcb_layout.md`](../docs/17_pcb_layout.md).

```bash
python3 tools/pcbgen/build_pcb.py --render
```

Regenerates both boards plus the two pod boards, runs every placement check and `kicad-cli pcb
drc`, and exits non-zero if anything fails. It reads `output/GPR.net`, so **re-export the
schematic before re-placing** if the schematic has changed.

| | |
|---|---|
| Stack-up | JLC06161H-7628, 6 layer, 1.554 mm, 1 oz outer / 0.5 oz inner, ENIG |
| Panel / RTK boards | JLC04161H-7628, 4 layer, same L1–L2 prepreg so the same 50 Ω width |
| 50 Ω | 0.356 mm microstrip, or 0.306 mm CPWG with a 0.20 mm gap |
| Layers | F.Cu RF · In1 GND · In2 digital · In3 power · In4 GND · B.Cu signal |
| Floorplan | RF band across the front in three rows, digital half behind it |
| PLL separation | 49 mm (`docs/04_block_design.md` §12.3 asks for 15) |
| Assembly | JLCPCB Standard, single-sided; the mezzanine needs panelising |

**Still to do:** route it. The ten rules the routing pass has to follow are in
`docs/17_pcb_layout.md` §10. After routing, the `unconnected_items` count should fall from 499 to
zero.

Assign JLCPCB LCSC part numbers in the purchasing BOM for any passives you want JLC to source.

## Antenna pods
Resistively loaded, shielded bowtie pairs are recommended. Two pods cover the band: 100–900 MHz for utilities and 400 MHz–3 GHz for concrete.
* Each pod carries a 24AA025E48 EEPROM on the JST-GH 5-pin accessory cable (ID and calibration header, see `app/pod.c`).
* Each pod also carries up to 4 SMA leads: TX_A/TX_B/RX_A/RX_B, co- and cross-polarised.
* Program the pod header with `GPR_CMD_POD_WRITE`.
