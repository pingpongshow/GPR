# 02 — Electronics enclosure

Houses the main board and the battery, carries every external port, and keeps water and grit out
without stopping the ESP32 talking to a phone. Architecture and the envelope are fixed in
[01_design.md](01_design.md) §4; this document is how to actually make one, four ways.

## 1. The envelope

| | |
|---|---|
| Main board | 160 × 120 mm, on four M3 standoffs |
| Standoff positions | **(6, 6), (154, 6), (6, 114), (154, 114)** from the board's front-left corner |
| I/O panel board | 110 × 55 mm, on four M3 standoffs **under the lid**, components facing up |
| Panel standoff positions | (18, 6), (104, 6), (18, 49), (104, 49) from its front-left corner |
| Clearance over the board | 25 mm |
| Battery, 2S2P 18650 | **40 × 40 × 70 mm** as a 2×2 brick, with wrap and BMS |
| **Internal** | **200 × 140 × 60 mm** |
| External, typical | ~215 × 155 × 70 mm |
| Mounting to the cart | four M4 on a 180 × 120 mm rectangle |

215 × 155 mm is not an arbitrary number: it is what fits a 220 mm print bed with a margin, which is
what keeps route B a DIY job rather than a print-service job.

**The battery shape is load-bearing here, and it used to be wrong.** This table previously called
for a 2S2P pack built as four cells side by side — 80 × 70 × 22 mm. With the board in one corner
of a 200 × 140 floor, what is left is a 40 × 140 strip and a 160 × 20 strip, and an 80 × 70
footprint fits in neither. Stood on edge it fits the strip but stands 70 mm tall in a 60 mm box.

The same four cells built as a **2 × 2 brick** — 37 × 37 × 65 bare, about 40 × 40 × 70 with wrap
and BMS — lie in the 40 mm strip with 3 mm to spare and 20 mm of headroom. Same cells, same
capacity, same BMS; only the arrangement changes. Specify the brick.

**The panel board's left-hand standoffs are 18 mm in, not at the corners.** The ESP32's antenna
keep-out owns the first 12 mm of that board and nothing, not even a mounting hole, may sit in it
(`docs/18_io_panel.md` §2). The main board's four are a clean 148 × 108 rectangle.

The board sits on the floor of the box, battery beside it rather than above it — stacking them
would need 85 mm of depth and put a lithium pack directly over the charger, which is the one part
of this design that gets warm.

## 2. Shielding, and the hole in it

The board is a >110 dB dynamic-range receiver sharing a box with a 2.5 MHz buck converter, so the
enclosure should be conductive. But the ESP32-S3 module has a PCB antenna, and a metal box around
a PCB antenna is a Faraday cage around the only link to the operator.

**A conductive box with one non-conductive end panel.** The GNSS antenna is external on an SMA, so
it is not part of the problem — only the ESP32's own antenna is, and it sits at one end of the
board by design.

Applied per route:

* **A, off-the-shelf plastic** — the box is already transparent to RF. Shield the *RF section only*,
  with adhesive copper or aluminium tape on the inside of the lid over the synthesiser and receiver
  area, bonded to board ground at two or more points. Leave the ESP32 end bare.
* **B, 3D printed** — line the inside with adhesive aluminium tape or conductive paint, overlapping
  every seam, and stop 30 mm short of the ESP32 end. Bond the lining to board ground.
* **C, folded aluminium** — the body is the shield. The end wall over the ESP32 is a separate
  printed or acrylic panel in a rebate, sealed with the same gasket as the lid.

In all three, **the shield must be bonded to board ground at the connector end**, not left floating.
A floating shield is an antenna with a resonance in your band.

## 3. Port allocation

Grouped so the RF is on one face and everything a gloved hand touches is on the opposite one.

| Face | Ports | At (mm along the face) |
|---|---|---|
| Front, towards the pod | pod ID (JST GH 5) | 18 |
| | TX_A, TX_B SMA | 40, 56 |
| | RX_A, RX_B SMA | 88, 104 |
| | CLK_IN, CLK_OUT SMA | 126, 142 |
| Rear | microSD hatch | 19 |
| | USB-C | 42 |
| | DC jack | 64 |
| | GNSS SMA (on the RTK mezzanine, when fitted) | ~117 |
| Top (the lid) | POWER / SCAN / MARK, RGB LED, buzzer grille — **all on the I/O panel board, mounted to the lid itself** | see §3a |
| Left | survey wheel (JST GH 4) | 53 |
| | handle loom (JST GH 4) | 63 |
| Right | Expansion 2×14 | 70 |

### 3a. The lid

The five Top-face features are no longer on the main board 25 mm below the lid: they are on the
**I/O panel board**, which mounts to the lid's underside on four M3 standoffs with its components
facing up. That is what makes them reachable. The lid therefore needs:

| Feature | Cut-out | At (from the panel board's front-left corner) |
|---|---|---|
| POWER | 4 mm hole, silicone cap | (72, 14) |
| SCAN | 4 mm hole, silicone cap | (84, 14) |
| MARK | 4 mm hole, silicone cap | (96, 14) |
| RGB status LED | 3 mm window or light pipe | (60, 14) |
| Buzzer | grille of 1.5 mm holes, **not a slot** | (60, 40), 10 mm across |
| Four M3 bosses | tapped or heat-set | (18, 6), (104, 6), (18, 49), (104, 49) |

**The lid does not need an RF window.** The ESP32 sits at the panel board's left end with its
antenna overhanging that edge, so it radiates sideways through the same non-conductive left end
panel §2 already calls for — not upward through the lid. Keep the lid's conductive lining
continuous, and keep the left end panel non-conductive, exactly as before.

One assembly consequence: **the 40-way ribbon has to be unplugged before the lid comes fully
off.** Leave enough service loop to lift the lid 60 mm and rest it beside the box, and fit the
keyed header the right way round so it cannot go back wrong.

Three things changed when the main board was actually placed (`docs/17_pcb_layout.md`), and this
table is the corrected one:

* **The two clock SMAs** had no face allocated to them at all. They join the other four on the
  front face: all six RF ports on one face means one gasket line and one drilling pattern.
* **The GNSS SMA moved from the right face to the rear.** It lives on the RTK mezzanine, and the
  mast sits 660 mm behind the cart — a rear-facing SMA is the shorter cable, and the right face
  was already carrying the expansion ribbon.
* **The "end panel" row is gone.** It contradicted the rest of the table, which allocates ports to
  all four walls. What it was reaching for is in §2 and is still true: **the left panel must be
  non-conductive**, because the ESP32's antenna points out through it. The two small JST cut-outs
  in that panel do not change that.

Two rules for the cutouts, because the connectors are on the board and the panel has to clear them
rather than hold them:

* **+0.5 mm per side** on every through-panel connector, and a chamfer on the inside edge. The
  board is located by its standoffs, which have their own tolerance; a tight cutout turns a 0.3 mm
  board-position error into a bent connector.
* **The buzzer grille is holes, not a slot** — a slot long enough to be audible is long enough to
  be a waveguide into the box.

## 4. The four routes

### A — off-the-shelf box (recommended for the first build)

Buy a sealed polycarbonate box of at least 200 × 150 × 75 mm **internal** and machine it. Hammond's
1554/1555 families are IP68, UL listed, IK08, and span 33 sizes from 52 × 50 × 40 to
299 × 240 × 120 mm, so a member of that range fits — **check the internal dimensions against §1,
not the external ones**, which is where most of these choices go wrong.

Work: mark from two datum edges, step-drill the round holes, and cut the rectangular ones with a
nibbler or a router and a printed template. Polycarbonate machines cleanly; ABS chips if you rush.

Honest assessment: cheapest, fastest, and needs no tooling. You get a box that is stronger and
better sealed than anything you will print, at the cost of it not fitting quite as well and needing
its own internal shield.

### B — 3D printed

Two parts, body and lid, printed flat in ASA or PETG. Not PLA: a black box on grass in July reaches
60 °C and PLA creeps.

* Walls 3 mm, 4 perimeters, 30 % infill — strength here is perimeters, not infill.
* Gasket: a 3 × 2 mm groove around the lid face, filled with 3 mm silicone cord or poured RTV.
* Threads: M4 heat-set inserts, not printed threads. Printed threads in ASA survive about three
  assembly cycles.
* Print the body with the open face up, no supports needed if the port cutouts are on vertical walls
  and the overhangs are chamfered rather than square.
* Line it per §2 before fitting the board.

Honest assessment: the best fit, the most work, and the least robust to a drop onto a corner. Good
once the port positions are final; annoying while they are still moving, because each revision is
another eight-hour print.

### C — folded sheet metal

1.5 mm aluminium, base tray plus lid, powder coated. Send the flat pattern to a bend-to-order
service. **This is the one route that is not DIY** — a 155 mm box needs a press brake and accurate
bend allowances, and hand-folding aluminium gives you radii that do not close up at the corners.

Design notes if you go this way: use a K-factor of 0.33 for 1.5 mm aluminium with a standard die,
keep every hole at least 3 × material thickness from a bend line, and add relief notches at the
corners so the folds do not tear.

Honest assessment: the best enclosure — shielded, stiff, heat-sinks the charger, survives being
dropped. Roughly three to five times the cost of route A for a single unit, and a two-week loop if
a cutout is wrong.

### D — fibreglass

Do not make this box out of fibreglass. It is the wrong process for a rectangular part with twelve
accurate cutouts and a sealing face: you would build a plug, mould it, then machine every feature
anyway, having gained nothing over route A but a fortnight and a mess.

Fibreglass earns its place on the **cart's pod cradle**, where the shape is curved, the load needs
spreading, and there are no precise features — see [03_cart.md](03_cart.md) route D.

## 5. Assembly, any route

1. Fit the standoffs and check the board drops in without forcing.
2. Fit the shield (§2) and bond it to board ground before the board goes in for the last time.
3. Fit the board, then the battery and its retention — the pack must not be able to move in a drop;
   a foam block and a nylon strap is enough, a cable tie across the cells is not.
4. Route the internal looms away from the RF section and the charger inductors.
5. Gasket and lid last. Check the ESP32 end panel is the non-conductive one — it is an easy thing
   to assemble the wrong way round once both panels are painted.
