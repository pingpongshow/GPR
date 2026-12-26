# Antenna pod U500 - electrical design

The GPR-1 ships with no antenna of its own: the radar is a stepped-frequency transceiver with an
SMA port for transmit and one for receive, and everything that decides how deep it sees and how
clean the record looks lives in the pod. This document is the design of the first pod, "U500":
a bistatic pair of resistively loaded bow-tie dipoles in a shared absorber-lined cavity, usable
from roughly **250 to 1200 MHz on soil**, which is the range where a hand-pulled cart can still
resolve a 50 mm pipe and still reach two or three metres in decent ground.

Everything below is produced by `tools/pod_design.py`, which builds the antenna as a wire model and
solves it with `tools/mom.py`. Re-run it with `python3 pod_design.py report` and the tables and
plots in `../out/` regenerate.

## 1. What the pod has to do

| Requirement | Value | Why |
| --- | --- | --- |
| Band on soil | 250-1200 MHz | 250 MHz sets the depth, 1200 MHz sets the resolution |
| Late-time ringing | better than -30 dB | ringing is indistinguishable from a real shallow reflector |
| Feed impedance | 50 ohm at the SMA | the radar's couplers and PA expect 50 ohm |
| Return loss | better than -10 dB across the band | a bad match costs dynamic range and moves with the ground |
| Size | fits a hand-pulled sled | roughly 300 x 350 mm of ground contact |
| Cost | a few hundred pounds, two PCBs | it is a field consumable; pods get dragged over rocks |

Ringing is the requirement that shapes the design. An unloaded dipole rings for tens of
nanoseconds after the pulse, because current reflects off the open ends and sloshes back and forth.
In a radargram that ringing lands on top of the first metre of ground - exactly where the targets
usually are. The fix, from Wu and King onwards, is to make the antenna deliberately lossy towards
its tips so the current is absorbed rather than reflected, and to accept the efficiency loss.

## 2. Element geometry

A bow-tie is a dipole whose arms are flared into triangles. The flare gives it a much flatter
impedance over frequency than a thin dipole, because the arm's characteristic impedance depends on
the flare angle rather than on the (frequency-dependent) thickness in wavelengths.

```
             <--------------- 274 mm tip to tip --------------->
    +-------------------------+   +-------------------------+   ^
     \                        |   |                        /    |
      \      arm A            |   |            arm B      /     | 155 mm
       \   (4 resistor cuts)  |   |  (4 resistor cuts)   /      |
        \______________       |   |       ______________/       |
                       \      |   |      /                      v
                        +-----+   +-----+
                          6 mm feed gap, balun below
```

| Parameter | Value | Where it comes from |
| --- | --- | --- |
| Arm length (apex to outer edge) | 134 mm | half-wave at the low end once the ground shortens it |
| Flare (full angle) | 60 deg | packaging: width = 2 x arm x tan(flare/2) = 155 mm |
| Tip to tip | 274 mm | |
| Feed gap | 6 mm | room for the balanced pads and the balun |
| Element board | 280 x 160 mm, 2-layer FR4 1.6 mm | 155 mm flare plus a 2.6 mm margin |
| Tx/Rx separation | 175 mm centre to centre | board height plus a 15 mm septum channel |

**Why the ground sets the length.** The pod works pressed against soil, so the antenna sees
neither free space nor soil but something in between. The usual first-order treatment is an
effective permittivity `eps_eff = (1 + eps_soil)/2`, which for the design soil (eps_r 9, damp sand
or glacial till) gives `eps_eff = 5`. Wavelengths shrink by sqrt(5) = 2.24, so a 134 mm arm behaves
on soil roughly as a 300 mm arm would in air. That is what puts a 274 mm antenna at the bottom of
a 250 MHz band.

**Why not a wider flare.** 90 and 120 degrees both model slightly better (see the `explore`
table), but width grows as tan(flare/2): a 120 degree flare would be 464 mm wide per element and
two of them would not fit in any sensible sled. 60 degrees is what the box allows.

## 3. Resistive loading

The copper of each arm is cut into five panels by four slots, and every slot is bridged by a row
of chip resistors. Reading outward from the feed, the resistance rises, following a Wu-King style
`1/(1 - z/h)` profile sampled at each cut. (The continuous Wu-King taper diverges at the tip -
which is precisely the part nobody can build - so the profile is sampled at the cut and multiplied
by the panel length it stands for.)

| Cut | Distance from apex | Arm width there | Resistance across the cut | Chips | Value each |
| --- | --- | --- | --- | --- | --- |
| 1 | 41.9 mm | 48.4 mm | 46.5 ohm | 3 | 130 R |
| 2 | 72.0 mm | 83.1 mm | 37.0 ohm | 6 | 220 R |
| 3 | 103.0 mm | 119.0 mm | 63.1 ohm | 8 | 510 R |
| 4 | 124.0 mm | 143.1 mm | 153.3 ohm | 10 | 1.5 k |

**300 ohm total per arm**, 27 chips per arm, 54 per element, 108 per pod. Rounding the chips to
E24 values lands the arm at 294 ohm rather than 300, which changes nothing that matters: re-running
the model with the values actually on the BOM gives worst-case S11 -15.9 dB (vs -16.5), 100 % of
the band matched, radiated ringing -39 dB and efficiency 47 % - identical to three significant
figures on everything except the return loss. The chips are spread
across the width on a roughly 15 mm pitch so the current crosses the cut evenly rather than
crowding through a couple of components; at 1200 MHz on soil that pitch is about a seventh of a
wavelength.

Worst-case dissipation in a single chip is **4.4 mW at 100 mW drive**, against an 0805 rating of
125 mW, so the resistors are thermally uninteresting even at full transmit. They are ordinary thick
film; nothing exotic is needed at these powers.

### Choosing the loading

`pod_design.py sweep` walks the total loading resistance and reports what it costs and buys:

| Total per arm | Efficiency mid-band | Radiated late-time | Worst S11 | Verdict |
| --- | --- | --- | --- | --- |
| 0 (unloaded) | 100 % | -25 dB | -7.6 dB | rings badly, unusable |
| 50 ohm | 69 % | -33 dB | -12.6 dB | still ringing |
| 120 ohm | 57 % | -29 dB | -16.0 dB | |
| 260 ohm | 48 % | -37 dB | -22.0 dB | |
| **300 ohm** | **47 %** | **-39 dB** | **-16.5 dB** | chosen |
| 400 ohm | 44 % | -44 dB | -21.4 dB | |
| 700 ohm | 42 % | -40 dB | -14.8 dB | diminishing returns, half the signal gone |

The knee is around 300-400 ohm. Below it, ringing rises fast; above it, efficiency keeps falling
for very little further improvement. 300 ohm gives about half the power radiated and late-time
energy about 39 dB below the main pulse.

Half the transmit power ending up as heat sounds alarming until you compare it with the
alternative: an unloaded element returns 25 dB of ringing, which does not merely waste power but
actively hides shallow targets. In a stepped-frequency system, sensitivity is bought back by
averaging (the radar already integrates many steps), whereas ringing cannot be averaged away
because it is perfectly repeatable.

## 4. Feed network

```
   SMA (50 ohm)  --microstrip 2.9 mm--  TCM2-43X+ 1:2  --2 x 4.7 nH--  bow-tie (100 ohm balanced)
```

The bow-tie on soil presents roughly **117 - j44 ohm**. That is conveniently close to 100 ohm, so
the balun is a plain 2:1: a Mini-Circuits TCM2-43X+ (10-4000 MHz, 0.4 W, 1.3 dB typical loss).
The residual capacitive reactance is tuned out with a small series inductance, split into two
4.7 nH parts so the feed stays symmetrical about the axis.

With that network the modelled return loss is better than **-16.5 dB across the whole band** and
under -10 dB everywhere. The choice of 100 ohm is not critical - 120 and 150 ohm model almost as
well - which is worth knowing, because it means an imperfect balun or a damp pod will not push the
match off a cliff.

The balanced run from balun to apexes is a pair of 2.0 mm coplanar strips on 2.54 mm centres with
no plane underneath, about 100 ohm differential, and only ~35 mm long. The 50 ohm side is a 2.9 mm
microstrip over a small B.Cu patch that stops short of the balun, necked to 1.5 mm where it meets
the connector so as to clear its ground pins. The SMA is a vertical jack fitted from the back of
the board, so the plug points into the cavity's dead air instead of fighting for room beside the
element - the mated envelope was the one thing that would not fit otherwise; there is deliberately **no ground
plane under the balanced section or anywhere else on the board**, because a plane there would short
out the very fields the antenna is trying to launch.

## 5. Modelled performance

| Quantity | Value | Plot |
| --- | --- | --- |
| Feed impedance on soil | 117 - j44 ohm mean | `out/pod_impedance.svg` |
| Return loss (with the feed network) | better than -16.5 dB, 100 % of band | `out/pod_s11.svg` |
| Radiation efficiency | 47 % mid-band | `out/pod_efficiency.svg` |
| Late-time radiated ringing | -39 dB | `out/pod_impulse.svg` |
| Late-time feed reflection | -44 dB | `out/pod_impulse.svg` |

### Sensitivity to the ground

The pod is used on whatever soil is there, not on the design soil. Same hardware, same feed
network, different ground:

| Soil eps_r | Feed R | Worst S11 | Efficiency | Radiated ringing |
| --- | --- | --- | --- | --- |
| 4 (dry sand) | 165 ohm | -12.7 dB | 44 % | -45 dB |
| 6 | 142 ohm | -16.4 dB | 46 % | -39 dB |
| 9 (design) | 119 ohm | -22.5 dB | 46 % | -39 dB |
| 12 | 103 ohm | -10.9 dB | 46 % | -37 dB |
| 16 (wet clay) | 82 ohm | -3.9 dB | 45 % | -27 dB |
| 25 (saturated) | 53 ohm | -1.5 dB | 48 % | -25 dB |

Dry through moderately damp ground is comfortable. Very wet, high-permittivity ground degrades the
match badly - the antenna's impedance falls roughly as 1/sqrt(eps) while the balun keeps presenting
100 ohm. That is inherent to a fixed-impedance ground-coupled antenna, not a flaw in this one; in
saturated clay the useful depth collapses from absorption long before the mismatch becomes the
limiting factor.

## 6. How much to trust these numbers

The model is a thin-wire method of moments code (`tools/mom.py`) with a cartesian wire-grid
approximation of the copper, validated against textbook dipole results (73 + j42 ohm for a thin
half-wave dipole, resonance at 0.47-0.48 lambda, matrix reciprocity to 1e-16, and independence from
the order the wires happen to be defined in). Run `python3 mom.py --selftest` to see them.

Two approximations dominate the error:

1. **Wire grid for solid copper.** Refining the mesh from 9 to 17 stations moves the feed
   resistance from 99 to 135 ohm and the ringing figure by several dB. The trend flattens but has
   not fully converged; treat impedance as **+-30 %** and the ringing number as "better than
   -30 dB", not as -39.0 dB.
2. **The half-space stands in for real ground.** `eps_eff = (1 + eps_soil)/2` with impedance scaled
   by sqrt(eps_eff) is a first-order substitute for a proper half-space Green's function. It
   captures how the ground loads the antenna; it does not capture the surface wave, losses, or the
   effect of the air gap when the sled rides over a stone.

Three things are **not modelled at all**, and it is worth being explicit about them:

* **The cavity and the absorber.** The model is one element radiating into a half space. In the pod
  it has a metal box 70 mm behind it, which at 1200 MHz is a quarter-wave away and would certainly
  react on the impedance if the absorber were not there. Two layers of carbon-loaded foam are what
  keeps that reaction small; how small is a measurement, not a prediction.
* **Tx-Rx coupling.** The two elements sit 175 mm apart either side of a septum. Direct coupling is the
  largest signal the receiver ever sees and it sets the usable dynamic range, but nothing here
  predicts it.
* **The second element's effect on the first.** Each is modelled alone.

Neither the approximations nor these omissions are a reason to model harder: the honest path from
here is to build one, measure it with a VNA on real ground, and write the measured numbers into the
pod's EEPROM (`03_calibration.md`). The model's job was to pick the geometry and the loading profile, and the
loading knee at 300 ohm is robust across every mesh density tried.

A NEC deck (`out/pod_U500.nec`) is emitted for anyone who wants to cross-check in 4nec2 or xnec2c.
Remember it is a free-space model at scaled frequencies: multiply real frequencies by 2.236 and
divide the resulting impedance by the same.

## 7. Files

| Path | What |
| --- | --- |
| `tools/mom.py` | the solver, with self-tests |
| `tools/pod_design.py` | geometry, loading, metrics, plots, NEC deck |
| `tools/gen_element_pcb.py` | element artwork -> `kicad/element/` |
| `tools/gen_idboard.py` | ID board -> `kicad/idboard/` |
| `tools/build_pod.py` | regenerates everything and runs DRC |
| `out/` | generated tables and plots |
