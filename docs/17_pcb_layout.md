# 17 — PCB layout

Five boards, all generated: the main board, the I/O panel board, the RTK mezzanine, and the two
pod boards.

The main board, the panel board and the mezzanine are **placed, not routed**. Every part is positioned, oriented
and netted; no track is drawn. That split is deliberate — placement is the decision that matters
and routing is the consequence, so placement is checked and signed off on its own.

```bash
python3 tools/pcbgen/build_pcb.py --render
```

Regenerates all five, runs every check and `kicad-cli pcb drc`, writes `build/placement.md` per
board and exits non-zero if anything fails. It reads the netlists that `build_gpr.py --export`,
`build_io.py --export` and `build_rtk.py --export` produce, so if a schematic changes, re-export
before re-placing.

| | Main board | I/O panel | RTK mezzanine | Pod element | Pod ID |
|---|---|---|---|---|---|
| Outline | 160 × 120 mm | 110 × 55 mm | 46 × 36 mm | 280 × 160 mm | 40 × 24 mm |
| Layers | 6 | 4 | 4 | 2 | 2 |
| Stack-up | JLC06161H-7628 | JLC04161H-7628 | JLC04161H-7628 | standard | standard |
| Controlled impedance | yes | yes | yes | no | no |
| Parts | 498 | 34 | 18 | 54 R + 10 panels | 6 |
| State | placed | placed | placed | routed | routed |
| DRC | clean | clean | clean | clean | clean |

The panel board has its own document — [`18_io_panel.md`](18_io_panel.md) — because the split is
an architectural decision, not a layout one.

---

## 1. Stack-up

Six layers, 1.6 mm nominal, JLC's **JLC06161H-7628** — one of the stack-ups they publish
thicknesses and Dk for, which is the whole reason for choosing a named one.

| Layer | Copper | Role | Below it |
|---|---|---|---|
| F.Cu | 1 oz | RF and component-side signal | 0.2104 mm 7628 prepreg, Dk 4.4 |
| In1.Cu | 0.5 oz | **GND — solid reference for F.Cu** | 0.4 mm core, Dk 4.6 |
| In2.Cu | 0.5 oz | signal, digital | 0.2028 mm 7628 prepreg |
| In3.Cu | 0.5 oz | power planes | 0.4 mm core |
| In4.Cu | 0.5 oz | **GND — solid reference for B.Cu** | 0.2104 mm 7628 prepreg |
| B.Cu | 1 oz | signal and ground pour | — |

Total 1.554 mm. Two solid ground planes, each 0.21 mm from an outer layer: every RF trace on F.Cu
has an unbroken reference 0.21 mm below it, and the digital signal layer In2.Cu is sandwiched
between In1 and In3 so its return path is never in doubt.

The panel board and the mezzanine are four layers, **JLC04161H-7628**. Its L1–L2 prepreg is the
same 0.2104 mm of 7628, so **the 50 Ω trace width is identical on all three** — one geometry,
three boards.

### The 50 Ω width, and where it comes from

`tools/pcbgen/jlcpcb.py` computes it from the stack-up with the Hammerstad–Jensen microstrip model
rather than copying a number out of a calculator, so changing the stack-up changes the width. The
self-test cross-checks it against JLCPCB's own calculator:

| | Width |
|---|---|
| Hammerstad–Jensen, this stack-up | 0.356 mm |
| JLCPCB impedance calculator | 0.3586 mm |
| Agreement | −0.8 % |

Drawn as grounded coplanar waveguide with a 0.20 mm gap it narrows to **0.3058 mm**; 100 Ω
differential is **0.1826 mm / 0.15 mm**. The DRC rule holds RF tracks to ±15 % of the microstrip
width, which keeps the line inside roughly ±4 Ω.

**One caveat worth carrying into the routing phase.** JLCPCB publishes Dk 4.4 for 7628 prepreg but
quotes **no test frequency**. Treat it as a low-frequency figure: real FR-4 drifts towards ~4.2 by
a few GHz, so a line drawn for 50 Ω at DC runs slightly high at the top of this radar's band. If
that matters, buy the ±10 % impedance-tolerance option and let JLC adjust the width.

---

## 2. Net classes

Assignment is resolved in Python and written into `.kicad_pro` as explicit per-net patterns, so
what KiCad shows is exactly what the generator decided — no globbing against sheet-path prefixes.

| Class | Track | Clearance | Via | Nets |
|---|---|---|---|---|
| Default | 0.20 | 0.20 | 0.6/0.3 | everything else |
| **RF** | **0.356** | 0.20 (the coplanar gap) | 0.6/0.3 | **36 nets, declared by port** — see below |
| **IF** | 0.25 | 0.25 | 0.6/0.3 | `IF_*`, `ADC_IN*` — 100 Ω pair at 0.183/0.15 |
| **Clock** | 0.20 | **0.30** | 0.6/0.3 | `REF_25M*`, `CLK_IN*`, `SYNC*`, `PPS*` |
| **USB** | 0.20 | 0.20 | 0.6/0.3 | `USB_D*`, `CC1`, `CC2` — 90 Ω pair |
| **Power** | 0.50 | 0.25 | 0.8/0.4 | `+3V3*`, `+5V*`, `VVCO*`, `VDDA*` |
| **PowerBulk** | 1.50 | 0.30 | 0.9/0.5 | `VSYS`, `VBAT*`, `VBUS`, `SW1`, `SW2`, `BAT_*` |
| **Ground** | 0.50 | 0.20 | 0.6/0.3 | `GND*` — poured, not routed |

0.50 mm carries 1 A at a 10 °C rise on 1 oz outer copper; no rail in the Power class draws more
than 500 mA. 1.50 mm carries 3 A, which covers the charger and buck paths — widen further where
the space allows.

The Clock class gets extra clearance rather than a special width: the risk from the reference
distribution is coupling into what runs beside it, not its own impedance.

### RF is declared by port, not by net name

Name patterns cannot do this job, and the first attempt at it was wrong in both directions.

Most of the 50 Ω nets have no name of their own — they are the ones KiCad auto-names, like
`Net-(U403-RFOUT)` and `Net-(U404-J1)`. No pattern reaches them. Meanwhile a pattern broad enough
to try, `*_RF`, swallowed the **+3V3_RF and +3V8_RF supply rails**, and `RF_*` swallowed
**RF_SCK and RF_MOSI** — the SPI bus that programs the attenuators. That combination would have
routed two power rails as 0.356 mm controlled-impedance lines and left the actual transmit path
at the 0.20 mm default.

So each board's floorplan declares its RF **ports** — (reference, pin function) — and the net on
each of those pins joins the class:

```python
p.port('RF',
       ('J401', 'In'), ('J402', 'In'), ('J501', 'In'), ('J502', 'In'), …
       ('U403', 'RFIN'), ('U403', 'RFOUT'),
       ('U404', 'J1'), ('U404', 'J2'), ('U404', 'J3'),
       ('U505', 'IN+'), ('U505', 'LO+'), ('U505', 'LO-'), …)
```

That list *is* the transmission-line path through the radar, stated once, in the terms the
datasheets use. The build fails if any declared pin does not exist, so a renamed pin cannot
quietly drop a trace out of the class. It resolves to **36 nets on the main board and 2 on the
mezzanine**; the four deliberately named ones (`TX_RF`, `REF_RF`, `LO_MEAS`, `LO_REF`) are still
matched by name, and `TX_RF_GATE` is not, because those four are exact matches rather than globs.

---

## 3. Design rules, and what JLCPCB actually allows

`tools/pcbgen/jlcpcb.py` holds two sets of numbers: `FAB` is what the fab can build, `DESIGN` is
what these boards are drawn to. They are deliberately different.

| | JLC limit | Drawn to | Why the gap |
|---|---|---|---|
| Track width | 0.09 | **0.20** | JLC's width tolerance is ±20 %; a 0.09 mm track can arrive at 0.072 |
| Clearance | 0.09 | **0.20** | same, and it leaves room for a mask dam |
| Via drill | 0.15 | **0.30** | below 0.20 costs more |
| Via diameter | 0.25 | **0.60** | a 0.20–0.25 hole with a pad under 0.45 attracts a surcharge |
| Annular ring | 0.15 | **0.15** | at the limit; only the footprints' own thermal vias reach it |
| Copper to edge | 0.20 | **0.30** | routing tolerance is ±0.20 |
| Hole to edge | 0.60 | 0.60 | at the limit |
| Silk width / height | 0.15 / 1.00 | 0.15 / 1.00 | at the limit |

These are checked in two places: the board-setup constraints in `.kicad_pro`, and a generated
`.kicad_dru` for the rules a net class cannot express.

### Verification status of the numbers

Every figure above was read off JLCPCB's live capability pages and their impedance calculator on
2026-09-19, including running the calculator against `JLC06161H-7628`. Two things a casual reading
gets wrong, and which are right in the constants:

* The component-to-component assembly spacing for 0603↔0603 is **0.18 mm**, not 0.25.
* The published 6-layer stack-up's middle prepreg is **0.2028 mm**, not the 0.2104 mm of the
  outer two — the stack is very slightly asymmetric.

One number is *not* verified: JLC publishes no separate inner-layer edge clearance. The 0.30 mm
outer figure is applied throughout, which is conservative.

### Three rules that exist because the default was wrong

**Package land patterns.** An LGA-12 on a 0.5 mm pitch has 0.14 mm between its own pads and a
USB-C receptacle's shield hole sits 0.19 mm from its own pad. Those are the manufacturer's land
patterns, not routing decisions, and JLC builds them every day. A rule relaxes clearance to 0.1 mm
and hole clearance to 0.15 mm **within a single footprint**; the board rule stands everywhere else.

**Vias versus pad holes.** The 0.30 mm via floor applies to vias. The thermal-via arrays inside a
QFN's exposed pad are 0.20 mm — and at six layers and above, epoxy-filled capped via-in-pad is
JLC's *default* process, so those cost nothing. A second rule holds pad holes to the 0.15 mm fab
floor instead.

**RF clearance applies to tracks, not pins.** The PE4312's RF pin has its own neighbours 0.25 mm
away because the package is on a 0.5 mm pitch. The 0.5 mm RF-to-everything rule is scoped to what
a router draws.

Each of these is written into the `.kicad_dru` with its reason, so a waiver is visible in the file
rather than hidden in a placement script.

---

## 4. The main board floorplan

### Orientation

```
                     y = 0   FRONT — faces the pod
        ┌──────────────────────────────────────────────┐
  x = 0 │  pod ID │ TX_A TX_B │ RX_A RX_B │ CLK_IN OUT │ x = 160
  LEFT  │            RF band, y 5..58                  │  RIGHT
  panel │  ─────────────────────────────────────────   │  expansion
  ribbon│            digital half, y 58..118           │  ribbon
  looms │                                              │
        └──────────────────────────────────────────────┘
           y = 120  REAR — microSD, USB-C, DC, battery, GNSS
```

KiCad draws +y downwards, so the front edge appears at the *top* of the layout. Silkscreen legends
name all four edges on the board itself so this cannot be misread at assembly.

The 160 × 120 outline comes from `cart/docs/02_enclosure.md`. The port allocation follows its §3,
with two additions that document is being updated for: the two clock SMAs join the other four on
the front face, and the GNSS SMA moved to the rear face with the mezzanine.

### Mechanical

Four M3 standoffs at the corners of a **148 × 108 rectangle**: (6, 6), (154, 6), (6, 114),
(154, 114). The rear-left one had been pulled 10 mm inboard to clear the ESP32's antenna keep-out;
with the module on the panel board it went back to the corner.

Three fiducials at (29, 7), (152, 36), (100, 90), non-collinear, for JLC's Standard assembly.

### The RF band, and why it is three rows deep

| Row | y | Left | Centre | Right |
|---|---|---|---|---|
| A | 5–24 | TX chain | RX front end | clock I/O |
| B | 26–40 | TX PLL | mixers | IF / ADC drivers |
| C | 42–56 | reference | LO PLL | *(IF continues)* |

Each chain hangs off its own SMAs on the front edge. Each PLL sits directly behind what it drives:
the TX PLL 18.5 mm from the TX chain's DSA, the LO PLL 14.4 mm from the nearer mixer. They are
**49 mm apart** against the 15 mm `04_block_design.md` §12.3 asks for.

The reason for this arrangement rather than a simpler two-row one is the IF path. The mixers sit
in row B centre and the IF drivers immediately to their right in row B/C; the MCU's ADC pins are
directly below. So the IF pair runs mixer → driver → ADC without ever crossing a synthesiser, and
a check asserts that neither ADF4351 falls inside the box those five parts span.

The 25 MHz reference runs about 80 mm from the clock I/O block at the front-right to the source mux
at the front-left. That is the one long run in the design and it is a deliberate trade: putting the
reference next to the clock SMAs would have put the LO PLL 50 mm from the mixers instead, and 50 mm
of 3 GHz LO is a far worse thing to own than 80 mm of buffered 25 MHz logic. **Route it on In2.Cu,
between the In1 and In3 planes.**

### The digital half

| Zone | Rect | Contents | Headroom |
|---|---|---|---|
| pod port | 2,5 – 26,46 | antenna-pod ID bus: switched 3V3, I²C, ESD | 21× |
| panel ribbon | 6,50 – 26,84 | J701, the 40-way header to the lid board | — |
| wheel / handle | 28,60 – 50,86 | encoder supply, Schmitt buffer, trigger conditioning | 9.7× |
| regulators | 50,60 – 86,86 | two TPS62130 bucks, two LDOs | 4.0× |
| MCU | 88,58 – 136,88 | STM32H723, decoupling, the five ribbon terminations | 5.6× |
| expansion | 138,58 – 158,88 | 2×14 ribbon, five ESD arrays, eFuse, load switch | 5.9× |
| microSD | 2,88 – 30,118 | card socket and its pull-up bank | 22× |
| charger | 32,88 – 104,118 | PD sink, BQ25792, gauge, balancer, shunt | 3.1× |
| IMU / RTK | 106,90 – 138,118 | ISM330DHCX, LIS2MDL, mezzanine pulls | 20× |

The whole left-hand strip used to be the ESP32 and the operator controls. Moving them to the panel
board released about 2,700 mm², which went to the blocks that were tightest: the charger, the MCU
and the expansion block. Nothing on this board is now under 3×.

### How the rest of the parts got where they are

Only 26 parts are placed by hand — connectors, the module, the MCU, the switchers and anything
whose orientation the enclosure dictates. The other 472 **inherit the schematic's arrangement**:
each zone takes its members' schematic coordinates, scales them into its rectangle and drops them
there, then a relaxation pass separates the courtyards using JLC's package-to-package spacing
matrix, with the fixed parts and the zone walls immovable.

That is why the board reads like the schematic: the schematics already put each decoupling
capacitor beside the pin it decouples, and that relationship is worth more than any heuristic.
Where relaxation deadlocks — a fixed connector in the middle of a zone makes the free area
non-convex — a repair pass moves the few remaining parts to the nearest free grid position.

Zone headroom (free area ÷ courtyard area) runs 3.1× to 22×, tightest in the charger block at
3.1× and the LO PLL at 3.4×.

---

## 5. Connector orientation

The failure this design most needed to avoid is a port that opens into the middle of the board.
It is made checkable rather than eyeballed: each fixed connector declares its mating face as
*(outward normal at rotation 0, distance from the footprint origin)*, read off the library
footprint, plus the board edge it is assigned to. `checks.py` rotates that normal by the placement
and asserts it points at the right edge and lands on it.

The normals were derived from the footprints, not from memory:

| Footprint family | Opens towards at rot 0 | Evidence |
|---|---|---|
| SMA edge mount (Amphenol 132289) | **+X** | pads span x −2.54…2.54, body and barrel run out to x 13.97 |
| JST GH horizontal | +Y | signal pads at y −1.85, housing body y −1.60…2.45 |
| USB-C (GCT USB4105) | +Y | the footprint carries a `PCB Edge` marker at y = 3.1 |
| Barrel jack (CUI PJ-036AH) | +Y | tip contact deepest at y −5.8, body out to y +10 |
| microSD (Hirose DM3AT) | +Y | card contacts at y −7.72, card outline to y +13.72 |

Two connectors are deliberately recessed rather than flush. The JST GH housings sit 0.6 mm inside
the edge because their mounting lugs would otherwise reach the board outline and break the 0.3 mm
copper-to-edge rule; the SMAs sit so their pads stop 0.3 mm short for the same reason. The
enclosure cut-outs are +0.5 mm per side with a chamfer, so neither costs anything.

---

## 6. The ESP32 antenna keep-out

The module is on the panel board now, but the problem it caused is worth recording because it cost
the most time and because the same trap is waiting in any footprint with a rule area in it.

The `ESP32-S3-WROOM-1` library footprint has a **48 × 41 mm courtyard** — it encloses Espressif's
whole antenna keep-out, not the module's 18 × 25.5 mm body. It also carries that keep-out as a
real rule area *inside the footprint*.

That rule area is stored in **board** coordinates, unlike a footprint's pads and graphics, which
are stored in the footprint's own frame. Embedding a library footprint verbatim therefore leaves
its keep-out sitting at the board origin — which is how the microSD slot's keep-out ended up
forbidding the mounting hole in the opposite corner of the board. `kipcb.py` now transforms them,
and `selftest.py` checks that it does.

The 48 × 41 courtyard is *not* enforced as a courtyard on either board. A documented rule in the
`.kicad_dru` waives courtyard clearance for that one reference, because the real constraint is the
keep-out area DRC does enforce, and treating the advisory box as a mechanical outline would
sterilise a quarter of the board for nothing.

On the panel board the module sits at x = 19 rotated 90°, antenna overhanging the left edge; the
keep-out lands as a strip covering x 0…12, and the two left-hand M3 standoffs are 18 mm in because
of it.

## 7. The mezzanine interface

The RTK board sits over the main board's rear-right corner:

```
mezzanine (0, 0)           == main board (106, 84)
J101 at mezzanine (33, 10) mates with J801 at main board (139, 94)
the mezzanine covers       main board x 106..152, y 84..120
```

Its GNSS SMA is on the **rear** face, not the right one: the GNSS mast sits 660 mm behind the cart
(`cart/docs/03_cart.md` §1), so a rear-facing SMA is the shorter cable, and the right face already
carries the expansion ribbon.

Nothing over about 3 mm tall may sit inside that rectangle. Height is not in the netlist, so the
check names the parts that are actually tall — connectors, switches, the buzzer, the power
inductors, the module — and asserts none of them is inside it. What *is* under there is the MCU's
rear-right corner (1.6 mm), the IMU zone, the eFuse and the right-hand end of the charger block.
The rear-right standoff clears it by 2 mm and the expansion header by 0.6 mm.

Two M2.5 standoffs at (42, 5) and (42, 31) carry the cantilever. A mezzanine held only by its
1.27 mm socket works loose in a season of being pushed across a field.

---

## 8. Assembly

**JLCPCB Standard PCBA, single-sided placement.** Standard rather than Economic because the
impedance-controlled stack-up is only available with Standard — Economic is limited to their
standard stack-ups. That choice carries consequences:

* **Edge rails and fiducials are required.** Three fiducials are on the board; JLC adds the rails
  outside the outline and they break off, so the delivered board is still 160 × 120.
* **Minimum board size is 70 × 70 mm.** The main board clears it, and the panel board clears it in
  one axis only (110 × 55). **Both the panel board and the RTK mezzanine have to be panelised** --
  conveniently, they share a stack-up, so they panelise together.
* Double-sided placement is available if it is ever needed. It is not: every part fits on top, at
  3.0× headroom in the tightest zone.

The two pod boards stay on **Economic**: two layers, standard stack-up, no controlled impedance —
and nothing on either is a transmission line. The element board's feed is a balanced feed into an
antenna arm, where a microstrip width rule would be meaningless, so the RF net class is not applied
to a stack-up that is not impedance-controlled.

Component-to-component spacing follows JLC's published matrix (0.15 mm chip-to-chip up to 1.5 mm
around BGAs), with a uniform **0.20 mm floor** applied on top: one number for DRC to enforce, and
it costs almost nothing at 0402 sizes.

---

## 9. What the checks assert

`kicad-cli pcb drc` is the authority on the file. These cover what DRC cannot know, and each one
exists because getting it wrong produces a board that passes DRC and is still useless.

| Check | What it catches |
|---|---|
| every part placed | a netlist part with no position, or a floorplan ref that is not in the netlist |
| parts inside the board | anything breaking the 2 mm body-to-edge margin, except the deliberate overhangs |
| no courtyard overlaps | two parts closer than JLC's assembly line can place them |
| **connectors open outward** | a port facing into the middle of the board |
| parts clear of mounting holes | a part under an M3 washer |
| RF zones hold only RF | something digital inside a zone that will get a shield can |
| every symbol pin lands on a pad | a symbol pin with no matching footprint pad — the barrel jack's `MP` lug needed an alias |
| floorplan layout rules | the distances below |

Measured on the current placement:

| Rule | Limit | As built |
|---|---|---|
| TX ↔ LO PLL separation | ≥ 15 mm | **49.1 mm** |
| LO PLL → nearer mixer | ≤ 35 mm | 15.2 mm |
| TX PLL → TX chain | ≤ 45 mm | 18.5 mm |
| OCTOSPI memory bus | ≤ 25 mm | 22.8 mm |
| +5 V buck switching loop | ≤ 14 mm | 10.0 mm |
| +3V3 buck switching loop | ≤ 14 mm | 10.0 mm |
| charger switching loop | ≤ 14 mm | 7.0 mm |
| magnetometer to nearest inductor | ≥ 20 mm | 53.8 mm |
| magnetometer to battery connector | ≥ 20 mm | 48.1 mm |
| panel ribbon terminations → MCU | ≤ 30 mm | 13.7 – 18.6 mm |
| IF path clear of both synthesisers | — | passes |
| mezzanine footprint clear of tall parts | — | passes |

The panel board's own rules — bulk capacitor at the ribbon end, buzzer coil away from the antenna,
operator controls clear of the keep-out — are in `hardware/GPR-IO/build/placement.md`.

---

## 10. What is left: routing

Nothing is routed. The rules the routing pass has to follow, beyond the net classes:

1. **In1.Cu stays solid under the whole RF band.** No signal may cross it there.
2. **50 Ω CPWG on F.Cu** for every RF net, 0.3058 mm wide with a 0.20 mm coplanar gap, stitched
   with ground vias at ≤ 2.5 mm (λ/20 at 3 GHz) along both sides.
3. **Loop filters within 3 mm of CPout/VTUNE**; each 100 n + 10 p at its pin with a via straight
   to In1.Cu.
4. **Shield cans** over the TX PLL, the LO PLL, the reference, the mixers and the LNA. The zones
   are already marked on Eco1.User with their footprints.
5. **IF as a tightly coupled differential pair**, 0.183/0.15 mm, length-matched, over solid ground.
6. **Reference distribution on In2.Cu**, between planes, for the 80 mm run described in §4. The
   same applies to the panel ribbon's SPI4 group between the MCU and J701 — 95 mm on an inner
   layer, terminated at the MCU end.
7. **OCTOSPI length-matched ±2 mm** over solid ground for the 20.6 mm run to the memory header.
8. **Keep the buck and BQ25792 switching loops tiny** — the ICs and their inductors are already
   placed 7–10 mm apart; the loop area is now a routing decision.
9. **Kelvin taps** from the 10 mΩ shunt to the gauge routed as a pair, via the net ties.
10. **No copper in the ESP32 antenna keep-out**, including ground pour. DRC enforces this.

After routing, re-run `build_pcb.py`; the `unconnected_items` count should fall from 499 to zero.

The board file is already structurally sound for fabrication — `kicad-cli pcb export` produces all
six copper gerbers, the drill files and a 514-line pick-and-place position file from it without
complaint. What it does not yet have is any copper joining the pads.

---

## 11. Files

```
tools/pcbgen/
  jlcpcb.py          fab and assembly limits, stack-ups, net classes, impedance model, DRU text
  kipcb.py           the .kicad_pcb writer: layers, stack-up, footprints, keep-outs
  design.py          reads the netlist and each symbol's position on its sheet
  place.py           zones, fixed parts, the relaxation and repair passes
  checks.py          the assertions in section 9
  floorplan_main.py  the main board floorplan — the actual design decisions
  floorplan_io.py    the lid panel board floorplan and the interface to J701
  floorplan_rtk.py   the mezzanine floorplan and the interface to J801
  build_pcb.py       the driver

hardware/GPR-main/   GPR.kicad_pcb, GPR.kicad_pro, GPR.kicad_dru, build/placement.md
hardware/GPR-IO/     the lid panel board, same set
hardware/GPR-RTK/    GPR-RTK.kicad_pcb, .kicad_pro, .kicad_dru, build/placement.md
antenna/kicad/*/     the pod boards, now with project files and the same rules
```

`tools/pcbgen/kipcb.py` supersedes `antenna/tools/kipcb.py`, which stays as it is: it generates
artwork boards, a different job, and it works.
