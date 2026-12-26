# 18 — The I/O panel board

Everything the operator touches or looks at, plus the ESP32-S3, now lives on a separate board that
mounts under the enclosure lid. One 40-way ribbon connects it to the main board.

```bash
python3 tools/schgen/build_io.py --verify --export   # schematic, ERC, 48 design rules, BOM
python3 tools/pcbgen/build_pcb.py --board io         # placement + DRC
```

| | |
|---|---|
| Outline | 110 × 55 mm, 4 layer, JLC04161H-7628 |
| Parts | 34, DRC clean, **placed not routed** |
| Cost | **$18.35** of components |
| Mounts | underside of the lid, four M3 standoffs, components facing up |
| Interface | 40-way 1.27 mm ribbon to J701 on the main board, ~120 mm |

## 1. What moved, and what did not

| Moved to the panel board | Stayed on the main board |
|---|---|
| ESP32-S3-WROOM-1 and its support | microSD (SDMMC at 50 MHz belongs at the MCU) |
| ESP_PROG header, BOOT button | survey wheel and handle looms, and their conditioning |
| RGB status LED + three open-drain buffers | pod / accessory port |
| Buzzer + its FET, gate resistor and flyback | the ESD clamps, debounce caps and pull-ups on TRIG_N and MARK_N |
| POWER, SCAN, MARK buttons | the whole soft-power latch, less its button |

The dividing line is not "the I/O sheet": it is **what belongs behind a panel**. The status LED is
read through the lid, the buttons are pressed through it, and the buzzer sounds through its grille
— `cart/docs/02_enclosure.md` §3 had already allocated all five of those to the Top face, 25 mm
above where they actually were. The microSD, the looms and the pod port are cable entries, and
their protection belongs where the cable lands, so they did not move.

The ESP32 went with them for two reasons. It has a PCB antenna, so it wants to be as far from a
110 dB receiver and from the cart's metalwork as the box allows, and it was the single largest
consumer of main-board area: its library courtyard is a 48 × 41 mm antenna keep-out.

## 2. Why the lid, and why the antenna still faces left

The board mounts to the **underside of the lid**, components facing up. The three tactile switches
press through 4 mm holes with silicone caps, the RGB LED sits under a window or light pipe, and the
buzzer sits over a grille of holes — not a slot, for the reason `02_enclosure.md` §3 gives.

The ESP32 sits hard against the board's **left end** with its antenna overhanging that edge. That
matters: the lid is metallised in enclosure routes B and C, so an antenna radiating *upward* would
be pointing into a ground plane 3 mm away. Radiating *sideways* it uses the same non-conductive
left end panel it used from the main board, 25 mm higher and further from the cart frame.

**So nothing about the enclosure's shielding scheme changes.** The lid stays conductive; the left
end panel stays the RF window. It is the same window, serving the same antenna, from a better
height.

Consequences for the enclosure that *do* need picking up are in `cart/docs/02_enclosure.md`:
the lid gains four M3 standoff bosses, five panel features, and the ribbon has to be unplugged
before the lid comes fully off.

## 3. The interface

40 ways, 1.27 mm, **odd pins power and ground, even pins signals**. Every signal therefore has a
ground conductor beside it the whole way down the cable — which is what makes a ribbon usable for
a 15.6 MHz SPI bus.

| Pin | | Pin | | Pin | | Pin | |
|---|---|---|---|---|---|---|---|
| 1 | +3V3 | 2 | ESP_SCK | 21 | GND | 22 | GNSS_TXD2 |
| 3 | GND | 4 | ESP_MOSI | 23 | GND | 24 | GNSS_RXD2 |
| 5 | GND | 6 | ESP_MISO | 25 | GND | 26 | LED_R |
| 7 | GND | 8 | ESP_CS | 27 | **+5V_AUX** | 28 | LED_G |
| 9 | GND | 10 | ESP_HS | 29 | GND | 30 | LED_B |
| 11 | GND | 12 | ESP_TXD | 31 | GND | 32 | BUZZER |
| 13 | GND | 14 | ESP_RXD | 33 | GND | 34 | TRIG_N |
| 15 | GND | 16 | ESP_EN | 35 | GND | 36 | MARK_N |
| 17 | **+3V3** | 18 | NRST | 37 | GND | 38 | PWR_BTN_HI |
| 19 | GND | 20 | BOOT0 | 39 | GND | 40 | PWR_BTN_LO |

+3V3 gets two pins because the ESP32 pulls about 350 mA in transmit bursts; +5V_AUX gets one,
for the RGB LED's anode. The other seventeen odd pins are ground.

Both ends are the same keyed header — Samtec **FTSH-120-01-L-DV-K**, $5.20 each — joined by an
FFSD-20-D ribbon assembly. Keyed, because pin 38 is the only thing on the cable that could do any
damage and §5 explains what was done about that.

### Series termination

SPI4 runs at **15.6 MHz** (`board.c`: 125 MHz ÷ 8). Over 120 mm of ribbon plus 95 mm of board
trace, the round trip is comparable to an STM32 GPIO's edge rate, so the fast lines are series
terminated with 33 Ω **at whichever board drives them**:

| Terminated on the main board | Terminated on the panel board |
|---|---|
| ESP_SCK, ESP_MOSI, ESP_CS, ESP_RXD, GNSS_TXD2 | ESP_MISO, ESP_HS, ESP_TXD, GNSS_RXD2 |

The five main-board resistors are placed in the **MCU's** zone, not beside J701, because series
termination only damps a reflection if it sits close to the driver. At a 2 ns edge and ~150 mm/ns
on an inner layer the critical distance is about 50 mm; they are within 30 mm, and the run on to
J701 is ordinary controlled-impedance trace over solid ground.

NRST, BOOT0 and ESP_EN are deliberately not terminated: they are slow OTA control lines, and
ESP_EN already has a 1 µF RC on the panel board.

## 4. Where the connector sits, and why it is on the left

J701 is at **(14, 66)** on the main board — the left-hand side, about 95 mm from the MCU, rather
than tucked in beside it.

That is deliberate. The panel board's ESP32 end is at the left of the lid, so a ribbon leaving from
the left of the main board goes straight up the side of the box. A connector beside the MCU would
have put a 40-way cable in an arc **over the RF band**, a few centimetres above the synthesisers
and the mixers, carrying a 15.6 MHz clock. The extra 95 mm of inner-layer trace is free by
comparison.

## 5. The power button, and the one thing on the cable that could bite

The POWER button is part of the soft-power latch: it feeds (VBAT | VSYS) through a 47 kΩ into the
BAT54C that raises PWR_EN, and the MCU reads a divider off the same node for long-press-off. Moving
the switch means two of those wires cross the ribbon, and one of them was at raw battery potential.

A crushed or mis-seated ribbon would then have shorted the pack through the BAT54C. The fix is one
resistor: a **1 kΩ in the feed, on the main board, ahead of the connector**. It limits a dead short
to 8.4 mA, and because it sits in series with 147 kΩ of divider it moves every voltage in that
network by under 1 %. `design_check.py` asserts it is there.

The return line, PWR_BTN_LO, floats through 147 kΩ when the button is open, so the panel board puts
10 nF on it — a metre of ribbon on a 147 kΩ node is otherwise an aerial.

### A pre-existing margin worth knowing about

While tracing that circuit: the long-press sense divider is 100 k / 47 k, so PC13 sees
**VBAT × 0.3197**. At a full 8.4 V pack that is 2.69 V. At the 6.0 V end-of-discharge cutoff it is
**1.92 V**, and the STM32H723 datasheet quotes *two* input-high thresholds for a 3.3 V supply:

| | VIH at VDD = 3.3 V | 1.92 V against it |
|---|---|---|
| CMOS requirement, 0.7·VDD | 2.31 V | **fails by 0.39 V** |
| Characterised figure, 0.47·VDD + 0.25 | 1.80 V | passes by 0.12 V |

So the long-press-off function does not fail outright on a flat pack — it falls back on the looser
of the two specs with about 120 mV of margin, unverified over temperature. The 1 kΩ added above
takes another 15 mV off it (1.92 → 1.905 V).

This is not something the move caused, and it is not something the move should quietly fix: the
window between "high enough at 6.0 V" and "no more than VDD + 0.3 at 8.4 V" is narrow enough that
a value change needs a Schottky clamp to +3V3 alongside it, which is a change to a reviewed power
path and deserves its own pass. Recorded here and in the README's known gaps. Note that the button
still powers the instrument up and still pulls the charger's /QON at any pack voltage; only the
MCU's reading of a long press is marginal.

## 6. What it cost, and what it bought

| | Before | After |
|---|---|---|
| Main board components | $259.41 | **$254.09** |
| Panel board components | — | **$18.35** |
| Total | $259.41 | **$272.44** |

Of the $13.03 increase, **$10.40 is the two FTSH-120 headers** and $2.25 is the RGB LED and its
three buffers — which turn out to have been sitting at $0.00 in the main-board estimate because
they were never in the price table. Splitting the boards is what put them on a BOM small enough to
notice. Add a ribbon assembly and a second bare PCB on top.

What it bought:

* **About 2,700 mm² of main-board area**, which went to the blocks that were tightest. The charger
  went from 3.0× to 3.1× headroom on a larger footprint, the MCU from 5.0× to 5.6×, and the
  expansion block from 3.8× to 5.9×.
* **The rear-left mounting hole went back to the corner.** It had been pulled 10 mm inboard to
  clear the ESP32's antenna keep-out; the standoffs are a clean 148 × 108 rectangle again.
* **The buzzer left the magnetometer's neighbourhood.** That keep-out is now limited only by the
  charger inductor.
* The operator controls are finally behind the panel they are operated through.

## 7. Files

```
tools/schgen/build_io.py          the panel board's schematic generator
tools/schgen/sheets/panel.py      the main board's end: J701 and its terminations
tools/pcbgen/floorplan_io.py      the panel board's floorplan
hardware/GPR-IO/                  the generated project, BOM and placement report
```

Design rules: 429 on the main board (`design_check.run`), 48 on this one
(`design_check.run_io`). The ESP32 and RGB LED rules moved with their parts rather than being
deleted — the RGB LED blocker from the hardware review was found by exactly that check.
