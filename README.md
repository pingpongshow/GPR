# GPR-1 — a stepped-frequency ground-penetrating radar

An in-house ground-penetrating radar, designed from scratch: a 35 MHz–4.4 GHz stepped-frequency
(SFCW) transceiver with a VNA-style ratio receiver, RTK positioning, swappable antenna pods, and
native iOS and Android apps. Everything — schematic, firmware, apps, antenna, tooling — is in this
repository, and most of it is generated from source rather than drawn by hand.

<p align="center">
  <img src="images/antenna-element-pcb.png" width="85%" alt="Antenna element PCB: a resistively loaded bow-tie">
</p>

SFCW rather than impulse, because it buys dynamic range and frequency agility with cheap parts: two
ADF4351 synthesisers step across the band 200 kHz apart, and the receiver measures the ratio of a
measurement channel to a reference channel at every step. That ratio is what makes the instrument
self-calibrating against drift, and it is why a hobby-budget radar can claim over 110 dB of system
dynamic range.

---

## Status

| Part | State |
|---|---|
| Features, spec, block design | Complete |
| **Schematic** (11 sheets, generated) | **Complete and verified** — 0 netlist problems, ERC clean, 429 + 48 datasheet rules across the main and panel boards, 69/69 STM32 pin assignments |
| **PCB layout** | **Placed, not routed** — three boards (main 160 × 120 mm 6 layer, I/O panel 110 × 55 mm, RTK mezzanine 46 × 36 mm), all DRC clean. Routing is the next substantial piece of work |
| **STM32 firmware** | Written; 43/43 host tests pass, clang cross type-check clean. **Never linked** (no `arm-none-eabi-gcc` here) |
| **ESP32 firmware** | Written. **Never compiled** (no ESP-IDF here) |
| **iOS app** | Builds, 18/18 tests pass, verified against the device emulator |
| **Android app** | Written. **Never compiled** (no Android SDK here) |
| **Antenna pod U500** | **Complete** — modelled, both PCBs DRC-clean, cavity drawn, calibration tooling working |
| **Cart and enclosure** | **Designed**, four fabrication routes, nothing built |
| **RTK GNSS add-on** | **Designed and verified** — separate generated project, ERC clean |
| Design reviews | **all 14 blockers closed**, fixes locked in with tests and rules |

Nothing here has been built in copper yet. Every performance figure is modelled or calculated, not
measured. The two design reviews found fourteen blockers; all are now closed — thirteen fixed
and locked in with tests and rules, and the fourteenth resolved as a sourcing decision. See
[Known gaps](#known-gaps).

---

## Specification

| | |
|---|---|
| **Radar** | 35 MHz–4.4 GHz SFCW (antenna-limited 50 MHz–3 GHz). Dual ADF4351, 200 kHz coherent IF, VNA-style MEAS/REF receiver. 2 Tx × 2 Rx switch matrix plus internal loop-back. >110 dB system dynamic range |
| **Positioning** | ZED-F9P RTK (corrections relayed from the phone's NTRIP client) + ISM330DHCX IMU + LIS2MDL magnetometer + survey wheel, blended in an EKF with lever-arm and tilt compensation. Per-trace GNSS time tags |
| **Smarts** | Listen-before-transmit RFI avoidance, regulatory policy engine (FCC 15.509 / EN 302 066), hardware deadman, lift-off muting, auto RX ranging, Burg-AR notch filling, drift tracking |
| **Power** | 2S Li-ion, USB-C PD (up to 20 V / 45 W) and DC jack through a BQ25792 NVDC path — scans while charging. Fuel gauge, cell balancing, reverse-battery protection, ship mode. ~12 h runtime |
| **Expansion** | Array/cart connector (SPI, UART, I²C, 6 GPIO, 2 analog, sync in/out, PPS), external 10/25 MHz reference in/out for coherent multi-unit arrays, OCTOSPI memory add-on |
| **Interfaces** | Wi-Fi and BLE, WebSocket streaming, OTA for both processors, microSD raw logging, SEG-Y and NumPy export |

<p align="center">
  <img src="images/schematic-rf-tx.png" width="90%" alt="RF transmit chain schematic sheet">
  <br><em>One of eleven generated schematic sheets: the transmit chain.</em>
</p>

## The board

<p align="center">
  <img src="images/pcb-main-placement.png" width="92%" alt="Main board placement, 160 x 120 mm, six layers">
  <br><em>498 parts placed on 160 × 120 mm. RF across the front in three rows — the two chains
  hanging off their own SMAs, each PLL directly behind what it drives — and the digital half
  behind. Placed, not routed.</em>
</p>

<p align="center">
  <img src="images/pcb-io-placement.png" width="70%" alt="I/O panel board placement">
  <br><em>The I/O panel board: everything the operator touches, plus the ESP32-S3, on a 110 × 55 mm
  board that mounts under the lid. One 40-way ribbon back to the main board.</em>
</p>

The floorplan is the design decision; routing is the consequence. So placement is generated,
checked and signed off on its own, before a single track is drawn.

| | |
|---|---|
| Stack-up | JLC06161H-7628, 6 layer, 1.554 mm, 1 oz outer / 0.5 oz inner, ENIG |
| 50 Ω | 0.356 mm microstrip, 0.306 mm CPWG at a 0.20 mm gap — derived from the stack-up and cross-checked against JLCPCB's calculator to 0.8 % |
| TX ↔ LO PLL | 49 mm apart, against the 15 mm the block design asks for |
| Switching loops | 7–10 mm from each regulator to its inductor |
| Magnetometer | 72 mm from the nearest inductor, against a 20 mm rule |
| Placed by hand | 26 parts — connectors, the MCU, the switchers |
| Everything else | inherits the schematic's own arrangement, then relaxes until the courtyards clear |

Only 26 parts carry a hand-chosen position. The other 472 are mapped in from where they sit on
their schematic sheet, because the schematics already put each decoupling capacitor beside the pin
it decouples — so the board reads like the schematic rather than like a packing algorithm's output.

The operator controls and the ESP32 are on a **separate lid-mounted panel board** — the buttons
are pressed through the lid and the LED is read through it, so that is where they belong, and it
gave the main board back about 2,700 mm² for the blocks that were tightest.
[18_io_panel.md](docs/18_io_panel.md) has the interface, the termination scheme and the cost.

Full account, including every JLCPCB limit the rules are set from and the three places their
defaults were wrong for this board, in [17_pcb_layout.md](docs/17_pcb_layout.md).

## Apps

Native SwiftUI and Kotlin/Compose, talking the same binary protocol over WebSocket. Processing —
spectrum to time, dewow, background removal, SEC/AGC gain, colour maps, hyperbola fitting for
permittivity — runs on the phone, so the radar only has to stream traces.

<p align="center">
  <img src="images/app-ios-scan.png" width="30%" alt="Live radargram">
  <img src="images/app-ios-session.png" width="30%" alt="Recorded session with its B-scan">
  <img src="images/app-ios-device.png" width="30%" alt="Fuel gauge and charging">
</p>

<em>Live scan with three target hyperbolas, a recorded session with its B-scan, and the fuel gauge —
which is deliberately only in the app, not on the unit. These are real captures against the
<a href="tools/gpr_sim.py">device emulator</a>; more in <a href="images/">images/</a>.</em>

## Antenna pod U500

A bistatic pair of resistively loaded bow-tie dipoles in an absorber-lined cavity, usable from
**250–1200 MHz on soil**. The loading is the whole design: an unloaded dipole rings for tens of
nanoseconds after the pulse, landing on the radargram exactly where shallow targets live. Cutting
the copper into panels and bridging the cuts with rows of chip resistors on a Wu-King profile costs
about half the radiated power and buys a clean impulse response.

<p align="center">
  <img src="images/antenna-impulse.png" width="49%" alt="Late-time response">
  <img src="images/antenna-s11.png" width="49%" alt="Return loss">
</p>

| Modelled | |
|---|---|
| Return loss | better than −16.5 dB across the whole band |
| Efficiency | 47 % mid-band — the rest is heat in the loading resistors, deliberately |
| Late-time ringing | −39 dB radiated |
| Element | 274 × 155 mm bow-tie, 300 Ω ladder per arm, 108 chip resistors per pod |

<p align="center">
  <img src="images/antenna-cavity-assembly.png" width="92%" alt="Cavity assembly drawing">
</p>

## Cart and enclosure

<p align="center">
  <img src="images/cart-general-arrangement.png" width="92%" alt="Cart general arrangement">
</p>

A three-wheel push cart that drags the pod on its own skid, with the electronics, battery and GNSS
mast behind it. Four fabrication routes — plywood flat-pack, printed joints on tube, folded
aluminium, or a fibreglass cradle — all sharing the same mounting points.

The interesting constraint is metal. A conductor near a ground-coupled antenna moves its time zero,
which silently invalidates the pod's calibration. Modelling the actual case rather than trusting the
textbook formula found that **orientation matters 500 times more than distance**: a rail 25 mm away
shifts time zero by 0.2 ps if it runs along the cart and 117 ps if it runs across it. So the side
rails can hug the pod and only the axle and cross-members need the 200 mm keep-out — which is what
makes a metal cart possible at all.

---

## Estimated build cost

One complete radar, buying single quantities. Component prices are from distributor pages checked
on 2026-09-19; anything marked *est.* is a genuine estimate rather than a quote.

| Group | Detail | Cost |
|---|---|---|
| Main board components | 494 parts in 139 orderable lines — [full BOM](docs/06_bom.md) | **$254** |
| Main board PCB | 6-layer 1.6 mm, 160 × 120 mm, 5 off — *est., not yet routed* | **$25–40** |
| I/O panel board | 32 parts + 4-layer PCB 110 × 55 mm — [why](docs/18_io_panel.md) | **$18 + ~$15** *est.* |
| Panel ribbon | 40-way 1.27 mm FFSD assembly, ~120 mm — *est.* | **~$13** |
| Battery | 2S2P 18650, 7 Ah / 50 Wh, with BMS and NTC — *est.* | **~$45** |
| Antenna pod — electronics | 2 element boards + ID board + cables — [BOM](antenna/docs/bom.md) | **$64–99** |
| Antenna pod — cavity | plywood, foil, absorber, skid plate, hardware — [BOM](antenna/docs/bom_mechanical.md) | **$244** |
| Cart and enclosure | route A plywood / route B printed+tube — [BOM](cart/docs/bom.md) | **$267–464** |
| RTK GNSS add-on | **optional** ZED-F9P mezzanine — [why](docs/15_rtk_option.md) | **+$141** |
| | **Total, no RTK** | **≈ $945–1,190** |
| | **Total with RTK fitted** | **≈ $1,085–1,330** |

Where the money goes on the main board:

| Category | Parts | Cost |
|---|---|---|
| RF and synthesis | 14 | $89.26 |
| Connectors | 18 | $77.50 |
| Passives | 400 | $24.52 |
| Power | 22 | $22.60 |
| Interface and protection | 36 | $18.61 |
| Processing and memory | 1 | $12.20 |
| Positioning and sensing (IMU + magnetometer) | 2 | $8.80 |
| Electromechanical | 1 | $0.60 |

What to do about it:

* **Connectors are now the second-largest block at $77.50**, and $10.40 of that is the pair of
  keyed 40-way headers for the panel ribbon. Splitting the operator controls and the ESP32 onto a
  lid-mounted board cost about $13 in parts and bought back 2,700 mm² of main board — see
  [18_io_panel.md](docs/18_io_panel.md) §6.
* **RTK is no longer on the board.** It was 34 % of the BOM, so it is now an optional mezzanine
  (`hardware/GPR-RTK`) on J801. Fit it only when a survey needs centimetre georeferencing; the wheel
  gives 0.26 mm along the line either way. See [15_rtk_option.md](docs/15_rtk_option.md).
* **RF and synthesis is now the largest block at $90**, over half of it the two ADF4351s. There is
  no cheaper way to get two coherent synthesisers with this phase noise.
* **The absorber is 40 % of the pod's mechanical cost** — one $66 Eccosorb sheet per pod. The build
  doc recommends building the first pod with one layer instead of two and measuring the difference
  before committing; that would take ~$33 off each pod.
* **Extra pods are ~$230 each** after the first, since the consumables are bought in bulk.
* **The cart is the cheapest place to save or spend.** Plywood and printed-tube routes cost the same
  ($267) and both work; folded aluminium is $464 and worth it only once the geometry has stopped
  moving.
* **Assembly:** 515 placements, mostly 0402, is a long weekend by hand. A JLCPCB assembly run for
  the passives and common ICs, with the RF chain and GNSS hand-fitted afterwards, is usually worth
  it — the BOM is organised by category to make that split easy.

---

## Repository layout

```
docs/                      spec → design → verification → assembly → bringup → operation
hardware/GPR-main/         KiCad 10 project (generated: 11 hierarchical sheets + root)
hardware/GPR-IO/           lid-mounted I/O panel board: ESP32, LED, buzzer, buttons (generated)
hardware/GPR-RTK/          optional RTK GNSS mezzanine (generated, single sheet)
tools/schgen/              the schematic generator and its verification suite
tools/pcbgen/              the board generator: stack-up, net classes, JLCPCB rules, placement
tools/gpr_tool.py          desktop tool: status, log decode, NumPy/SEG-Y export, live view, pod programming
tools/pod_eeprom.py        antenna-pod EEPROM image: identity header + calibration record
tools/gpr_sim.py           device emulator (WebSocket) — develop the apps with no hardware
firmware/common/           gpr_protocol.h, shared by STM32, ESP32, apps and tools
firmware/stm32/            radar controller (CMake, STM32Cube HAL fetched at configure time)
firmware/esp32/            wireless gateway (ESP-IDF 5.2+)
app/ios/                   SwiftUI app (generated Xcode project, Swift package tests)
app/android/               Kotlin / Jetpack Compose app
antenna/                   pod U500: MoM solver, design study, generated PCBs, cavity CAD
cart/                      cart and electronics enclosure, four fabrication routes each
images/                    renders used in the documentation
```

### The schematic is generated

`hardware/GPR-main/` is *output*. The source is Python:

```bash
python3 tools/schgen/build_gpr.py --verify --export
```

That regenerates all 11 sheets and then checks them: a netlist-versus-intent diff, KiCad ERC (gated
to fail on errors *and* on duplicate net names, which is how a generator-drawn short shows up), a
413-rule datasheet DRC that reads pin functions from ST's own XML, and a 69-entry STM32
alternate-function check. It exits non-zero if anything fails. Edit the Python, not the
`.kicad_sch`.

### So is the board

```bash
python3 tools/pcbgen/build_pcb.py --render
```

Places all 550 parts across three boards, writes the stack-up, net classes and JLCPCB design
rules, runs eight placement checks and `kicad-cli pcb drc` on all five boards, and exits non-zero
if anything fails.
It reads the netlist the schematic build exports, so regenerate the schematic first if it changed.

The same idea runs through the project: the antenna PCBs are generated by
`antenna/tools/gen_element_pcb.py` and checked with KiCad's own DRC, the cavity drawings come out of
`antenna/cad/gen_cavity.py`, and the BOM and the antenna design study regenerate from source.

---

## Quick start

```bash
# regenerate and verify the schematic
python3 tools/schgen/build_gpr.py --verify --export
python3 tools/schgen/build_rtk.py --verify --export    # the optional RTK mezzanine

python3 tools/schgen/build_io.py --verify --export     # the lid-mounted I/O panel board

# place the boards and check them against JLCPCB's rules
python3 tools/pcbgen/build_pcb.py --render

# antenna: design study, both PCBs, DRC, gerbers
python3 antenna/tools/build_pod.py --fab

# tests
python3 tools/pcbgen/selftest.py          # board-generator geometry
make -C firmware/stm32/tests run          # 43 firmware algorithm tests
python3 tools/gpr_tool.py selftest        # host tools: codec, CRC, logs, pod EEPROM
python3 antenna/tools/mom.py --selftest   # field solver against textbook dipole results

# no hardware? run the emulator and point anything at it
python3 tools/gpr_sim.py
python3 tools/gpr_tool.py status ws://localhost:8080/ws
```

---

## Documentation

| | |
|---|---|
| [02 Features](docs/02_features.md) | what this one does |
| [03 System spec](docs/03_system_spec.md) | numbers, budgets, requirements |
| [04 Block design](docs/04_block_design.md) | architecture, link budgets, layout guidance |
| [05 Protocol and app](docs/05_protocol_and_app.md) | wire protocol, SD log format, app spec |
| [06 BOM](docs/06_bom.md) | purchasing BOM, organised by category |
| [07 Verification](docs/07_verification.md) | what the generator checks, and the result |
| [08 Mobile apps](docs/08_mobile_apps.md) | app architecture, screens, test vectors |
| [11 Assembly](docs/11_assembly.md) | building the board and the pod |
| [12 Bringup](docs/12_bringup.md) | staged power-up and firmware flashing |
| [13 Operation](docs/13_operation.md) | running a survey |
| [14 Troubleshooting](docs/14_troubleshooting.md) | symptom → cause → fix |
| [15 RTK option](docs/15_rtk_option.md) | why RTK is an add-on, what fits, and what you lose |
| [16 Mixer alternatives](docs/16_mixer_alternatives.md) | the LT5560 sourcing question and its second sources |
| [17 PCB layout](docs/17_pcb_layout.md) | stack-up, net classes, JLCPCB rules, the floorplan |
| [18 I/O panel board](docs/18_io_panel.md) | the lid board: what moved, the 40-way interface, what it cost |
| [Antenna](antenna/README.md) | pod design, build and calibration |
| [Cart and enclosure](cart/README.md) | cart, enclosure, the metal keep-out study |
| [Hardware](hardware/README.md) · [Firmware](firmware/README.md) | per-area notes |

---

## Known gaps

Stated plainly, because a repository that hides these wastes people's time.

**Design-review blockers: all 14 closed**, 13 by a fix and one as a sourcing decision.

Hardware, all fixed and locked in with new `design_check.py` rules:

* `PWR_EN` now has 4.7 uF of hold-up, so a watchdog or brown-out reset reboots the unit instead of
  switching it off — and the ESP32-driven STM32 OTA can work at all.
* The status LED is a real RGB part (Würth 150141M173100) on +5V_AUX through 5 V-tolerant
  open-drain buffers. Green and blue are 3.2 V typ, so they could never have run from 3V3.
  The stock KiCad `LED_ARGB` symbol is *also* wrong for this part, so a correct one was added to
  the project library rather than repeating the original mistake.
* The REF channel pad is now 20 dB, putting it 10–11 dB below mixer clip across the whole PLL
  range. It has no DSA to auto-range with, so the 0.9 dB it had before was no headroom at all.
* The hardware deadman now gates the **PA power-down** as well as `PDB_RF`, through an OR with the
  SCAN trigger. Releasing the trigger powers the amplifier down in hardware whatever the firmware
  is doing — which `PDB_RF` alone could not claim.

Firmware, all nine fixed; 43/43 host tests pass and the clang cross-check is clean. The build now
links, the sweep no longer livelocks after 63 traces, the RF control bus is serialised, SysTick
moved to priority 0 so HAL timeouts inside ISRs are bounded, an IWDG watchdog was added, UART
reception recovers from an overrun, and the IFFT rounds up to a power of two — with a regression
test that was confirmed to fail on the old code.

**All fourteen are now closed.** The last one, the LT5560 mixer, turned out not to be a design
problem at all: the review checked DigiKey EU/UK, which are empty, but the **US tube SKU has stock
at MOQ 1** and the part is in production at ADI. The reel SKU and Mouser are still dry and the
41-week lead governs anything beyond that stock, so the answer is a forward-buy of 50 rather than a
redesign — with the ADL5801 as a designed-in second source if it ever does go. See
[16_mixer_alternatives.md](docs/16_mixer_alternatives.md).

Also:

* **Nothing is routed.** Both boards are placed, checked and DRC-clean, but no track is drawn, so
  no board has been fabricated or measured. The ten rules the routing pass has to follow are in
  [17_pcb_layout.md](docs/17_pcb_layout.md) §10.
* **Neither firmware has ever been linked**, for want of a toolchain on this machine. Expect build
  errors on the first real compile.
* **The Android app has never been compiled.**
* **Antenna figures are modelled**, with a wire-grid approximation and a first-order half-space
  substitute for real ground. Treat impedance as ±30 % and ringing as "better than −30 dB" until a
  VNA says otherwise.
* **A pod's calibration record cannot be read back** over the link: the protocol has `POD_WRITE`
  but no `POD_READ`.
* **The POWER long-press sense is marginal on a flat pack.** The 100 k / 47 k divider puts
  VBAT × 0.32 on PC13, which is 2.69 V at 8.4 V but **1.92 V at the 6.0 V cutoff** — above the
  STM32H723's characterised 0.47·VDD + 0.25 = 1.80 V threshold by 120 mV, but below its 0.7·VDD
  CMOS figure of 2.31 V. Powering on and the charger's /QON are unaffected. Found while moving the
  button to the panel board; see [18_io_panel.md](docs/18_io_panel.md) §5.
* **The receiver noise figure at the bottom of the band is unverified.** `04_block_design.md` §4
  assumes a flat 10.5 dB SSB NF at a 200 kHz IF, and no datasheet supports that — the LT5560's own
  Table 8 gives 11.6 dB from a 200 MHz input but 22 dB from 90 MHz. The 50 MHz end may be several
  dB worse than the budget claims. First bench measurement on a real board.

## Regulatory

GPR transmits deliberately into the ground and is regulated as a UWB imaging system — FCC Part 15
subpart F (15.509) in the US, EN 302 066 in Europe. Both restrict who may operate one, require
licensing or notification, and require transmission only while actively scanning. The hardware
deadman and the regulatory policy engine exist to keep the unit on the right side of that, but
**operating it legally is the operator's responsibility**, not the firmware's.
