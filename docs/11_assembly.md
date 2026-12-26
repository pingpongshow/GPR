# 11 — Assembly

How to get from a pile of parts to a radar you can switch on. Read [12_bringup.md](12_bringup.md)
before you apply power for the first time: bringup is deliberately staged, and there are three
points in this document where you should stop and go and do a bringup step before fitting anything
further.

> **Status check before you start.** The main board's **PCB layout does not exist yet** — the
> repository contains a generated and verified schematic, not a board. Everything in §2 applies
> once that layout is done and fabricated. The antenna pod (§3) and the pod ID board are complete
> and fabricable today. See the README's status table.

## 1. What you need

**Tools.** Temperature-controlled iron with a fine tip and a 2-3 mm chisel tip, hot air or a
reflow plate, tweezers, flux, solder wick, 0.5 mm solder, isopropanol, a magnifier or microscope
(the QFN parts are not inspectable with the naked eye), a multimeter, and a bench supply with an
adjustable current limit. A VNA covering 200 MHz-1.5 GHz is needed for the antenna and strongly
advised for the RF chain.

**Skills.** The main board has three QFN/VQFN parts (BQ25792, ADF4351 ×2) and an LQFP-144 with
0.5 mm pitch. If you have not reflowed a QFN before, practise on something cheap first: an ADF4351
is $25 and the pads are underneath.

**Consider not doing it yourself.** With 515 placements, most of them 0402, assembly by hand is a
long weekend and an eye test. JLCPCB will place the passives and the common ICs for well under the
value of your time; the parts they do not stock (ZED-F9P, ADF4351, the RF chain) can be hand-fitted
afterwards. The BOM in [06_bom.md](06_bom.md) is organised to make that split easy.

## 2. Main board

### 2.1 Order of work

Assemble in this order, and stop where the document says stop. The point is that each stage is
testable: if you fit everything and it does not work, you have 515 suspects.

1. **Power section first, nothing else.** Charger (BQ25792), input FET pairs, both TPS62130 bucks,
   both MCP1703 LDOs, the reverse-battery P-FET, the fuse, the input connectors. Leave the fuel
   gauge, the balancer and the load side unpopulated.
   → **Stop. Do bringup step 1 (rails).**
2. **MCU and its support.** STM32H723, decoupling, VCAP capacitors, the LSE crystal, SWD header,
   boot strapping, and J701 (the 40-way panel header).
   → **Stop. Do bringup step 2 (MCU alive).**
3. **The I/O panel board and storage.** Build `GPR-IO` complete — ESP32-S3 module, its programming
   header, the RGB LED and its three buffers, the buzzer, POWER / SCAN / MARK — and fit the microSD
   socket on the main board. Plug the panel board in with its 40-way ribbon; it is keyed.
   → **Stop. Do bringup step 3 (link and flashing).**
4. **Clock and synthesis.** 25 MHz XO, reference mux and fan-out, both ADF4351s with their loop
   filters and LDOs.
   → **Stop. Do bringup step 4 (PLL lock).** Do not fit the RF chain until both PLLs lock:
   diagnosing a dead mixer is much harder than diagnosing a dead synthesiser.
5. **RF chain.** TX: PE4312, TRF37A73, AS179 switches, SMA connectors. RX: switches, PE4312,
   TRF37A73, both LT5560 mixers. Then the IF: both THS4521 FDAs and the anti-alias networks.
6. **Positioning.** ZED-F9P, antenna bias network, IMU, magnetometer.
7. **Everything else.** Fuel gauge, balancer, expansion connector, eFuse, reference in/out,
   buttons, wheel and handle connectors, the pod port.

### 2.2 Things that are easy to get wrong

* **Polarity and pin 1** on the QFNs. The ADF4351's exposed pad is the RF ground and must be
  soldered — not just tacked — or the phase noise will be poor and the part will run hot.
* **The 10 mΩ shunt** for the fuel gauge is a 2512 part. Kelvin-connect it as drawn; soldering it
  with a blob of solder across the sense traces will make the gauge read nonsense.
* **The NTC** (TH1001) belongs at the battery connector, not next to the charger. It measures pack
  temperature, and on the board it will measure the charger.
* **MLCC ratings.** The BOM already derates for DC bias. Do not substitute a 16 V part into a 50 V
  position because it is what is in the drawer; capacitance falls off a cliff near the rating.
* **RF passives.** The 0402 parts in the RF path are specified as C0G/thin-film. Thick-film
  resistors and X7R capacitors there will cost you noise figure and flatness.
* **The ESP_PROG header** is a factory fixture. Fit it for the first flash, then it can be left
  off production boards; after that, firmware goes over the air.

### 2.3 Inspection before first power

With the board assembled and **no power connected**:

* Check VBAT, VSYS, +3V3, +3V3A, +3V3_RF and +5V to ground with a meter on the diode range. A few
  ohms means a solder bridge; a few hundred ohms or more is the normal impedance of a decoupled
  rail. Anything under ~5 Ω, find it before you power up.
* Look along the LQFP-144 edges at a shallow angle under magnification. Bridges hide between the
  pins nearest the corners.
* Confirm the polarity of every tantalum/electrolytic and of D1003/D801.
* Confirm the battery connector's pinout against J1003 (1: BAT+, 2: MID, 3: NTC, 4: BAT−). Getting
  this wrong is the one mistake that will destroy parts: the reverse-battery FET protects against
  reversal, not against a cell tap on the wrong pin.

## 3. Antenna pod

The pod is a separate, self-contained build and is documented in its own directory. Follow
[`antenna/docs/02_build.md`](../antenna/docs/02_build.md) for the cavity, and the summary here for
the boards.

Each pod needs **two identical element boards** (one Tx, one Rx) and **one ID board**.

### 3.1 Element boards

* 108 chip resistors per pod, in four rows per arm. The values differ per row and increase towards
  the tips — fit them row by row and check each row's value against the silkscreen before moving
  on. A row fitted with the wrong value will not be obvious later.
* Fit the resistors before the balun and the connector; it is easier to work across a bare board.
* **The balun is polarised.** Pin 1 is marked by a dot on the top hat, matching the silkscreen
  circle. Fitted 180° out, the primary and secondary swap and the antenna looks like a short.
* **The SMA is fitted from the back of the board**, so its body points away from the copper. Fitted
  from the front it will foul the skid plate and the antenna will sit proud of the ground.
* The two boards are identical, but they are **handed in the pod**: the Rx board is fitted rotated
  180°. This does not change the polarisation — the dipole axis is unchanged — so do not "correct"
  it.

### 3.2 ID board

Five parts. The EEPROM must be the **24AA025E48**, not a plain 24LC02: the whole point is the
factory-programmed EUI-48 that gives the pod a serial number. Write the pod's name on the
silkscreen box with a fine permanent marker as soon as it is built, before it gets confused with
the next one.

Program it before it goes into the cavity — it is much easier to reach on the bench. See
[`antenna/docs/03_calibration.md`](../antenna/docs/03_calibration.md).

### 3.3 Cables

Keep the two coax jumpers **identical in length**. A difference between the Tx and Rx runs appears
directly as a time-zero error; matched jumpers make it cancel.

## 4. Final assembly

1. Fit the main board into the enclosure on standoffs, with the SMA ports accessible.
2. Fit the battery with its protection PCM, and route the pack away from the RF section.
3. Connect the pod: two coax jumpers to TX_A and RX_A, and the JST GH cable to the ACC/POD port.
4. Fit the survey wheel and handle looms if used.
5. Before closing the case, do the whole of [12_bringup.md](12_bringup.md) — several steps need
   probe access.
