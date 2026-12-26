# GPR-1 antenna pod

The radar itself has no antenna: it has an SMA transmit port, an SMA receive port and an accessory
connector. This directory is the first pod to plug into them - **U500**, a bistatic pair of
resistively loaded bow-tie dipoles in an absorber-lined cavity, usable from about **250 to
1200 MHz on soil**.

| | |
| --- | --- |
| Band on soil (eps_r 9) | 250-1200 MHz |
| Element | resistively loaded bow-tie, 274 x 155 mm, 300 ohm Wu-King ladder per arm |
| Feed | TCM2-43X+ 1:2 balun + 2 x 4.7 nH, 50 ohm SMA |
| Return loss | better than -16 dB across the band (modelled) |
| Efficiency | ~47 % mid-band - the rest is heat in the loading resistors, on purpose |
| Late-time ringing | -39 dB radiated (modelled); treat as "better than -30 dB" |
| Pod size | 300 x 355 x 70 mm internal, two elements 175 mm apart |
| Cost | about $308 for the first pod, ~$230 for each one after |

## Start here

* `docs/01_design.md` - why this geometry and this loading, what was swept, and how far to trust
  the numbers.
* `docs/02_build.md` - building the cavity and assembling the pod.
* `docs/03_calibration.md` - measuring time zero and the frequency response, and writing them into
  the pod's EEPROM.
* `docs/bom.md`, `docs/bom_mechanical.md` - what to buy.

## Rebuilding everything

```bash
cd tools
python3 build_pod.py --fab
```

That re-runs the design study, regenerates both PCBs from source, runs KiCad's DRC on each (with
zones refilled first) and exports gerbers, drill files, placement files and renders. It exits
non-zero if anything fails, so it can gate a commit.

Individual pieces:

```bash
python3 mom.py --selftest        # validate the field solver against textbook dipole results
python3 pod_design.py explore    # arm length / flare study
python3 pod_design.py sweep      # loading resistance trade-off -> ../out/
python3 pod_design.py report     # final numbers, plots, NEC deck -> ../out/
```

## Layout

```
antenna/
  tools/
    mom.py               thin-wire method-of-moments solver (EFIE, triangular basis, Galerkin)
    pod_design.py        geometry, Wu-King loading, metrics, plots, NEC deck
    kipcb.py             minimal KiCad .kicad_pcb writer, embeds real library footprints
    gen_element_pcb.py   element artwork generator
    gen_idboard.py       ID board generator
    build_pod.py         regenerate + DRC + fab output
  kicad/
    element/             generated element PCB (two per pod, identical)
    idboard/             generated ID board PCB
    gpr_antenna.pretty/  footprints this project adds (the Mini-Circuits DB1627 balun case)
  cad/                   cavity and absorber drawings, and the script that makes them
  out/                   generated tables, plots and the NEC deck
  docs/                  design, build, calibration, BOMs
```

## The idea in one paragraph

A bare dipole is useless for GPR because it rings: current reflects off the open ends and sloshes
back and forth for tens of nanoseconds, landing on the radargram exactly where shallow targets
live. So the arms are deliberately made lossy towards the tips - the copper is cut into panels and
bridged by rows of chip resistors whose values rise towards the ends, following a Wu-King profile.
That buys a clean impulse response at the cost of about half the radiated power, which a
stepped-frequency radar can win back by averaging but could never win back from ringing, because
ringing is perfectly repeatable. The flare of the bow-tie keeps the impedance flat enough across
4:1 of bandwidth that a fixed 2:1 balun matches it everywhere, and the cavity with its absorber
stops the upward half of the radiation coming back as clutter.
