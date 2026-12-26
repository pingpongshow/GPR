# GPR-1 cart and enclosure

Everything that holds the radar together in the field: the box the electronics live in, the cart
that drags the pod over the ground, the handle, the survey wheel and the GNSS mast.

| | |
|---|---|
| Cart | three-wheel push cart, drag mode, 426 × 1100 × 950 mm |
| Enclosure | 215 × 155 × 70 mm, conductive with a Wi-Fi window |
| Payload | 3.62 kg (pod 2.47 + electronics 1.15) |
| All-up | 6.5–8.0 kg depending on route |
| Push force | 13.7 N on grass, 6.7 N on tarmac |
| Odometry | 0.26 mm per count, 200 mm wheel + 600 PPR encoder ×4 |
| Cost | $267–464 depending on route |

## The rule that shapes it

Metal near a ground-coupled antenna moves its time zero, which silently invalidates the pod's
calibration and puts every depth in the survey out. The obvious response is a blanket keep-out —
and that turns out to be the wrong rule.

`antenna/tools/keepout_study.py` puts a conducting rail near the modelled pod and measures what
actually changes:

| 25 mm rail, 25 mm from the pod | Time-zero shift |
|---|---|
| Running **across** the cart, parallel to the dipoles | **+117 ps** |
| Running **along** the cart, perpendicular to them | **−0.2 ps** |

A factor of 500, from orientation alone. So the rule is **transverse metal stays 200 mm clear;
longitudinal metal may come within 25 mm** — which is what makes a metal-framed cart possible at
all, and why the axle is 200 mm behind the pod while the side rails hug it.

## Routes

Four ways to build it, interchangeable at the same mounting points.

| | Cost | Frame | DIY | |
|---|---|---|---|---|
| **A** plywood and HDPE flat-pack | $268 | 4.4 kg | yes | build this first |
| **B** printed joints + tube | $267 | 2.9 kg | with a 250 mm printer | best if you can |
| **C** folded aluminium | $464 | 3.4 kg | no — press brake | buy once the design settles |
| **D** fibreglass cradle | +$94 | −0.2 kg | yes, messy | an upgrade, not a route |

## Layout

```
cart/
  tools/gen_cart.py    parametric generator: GA drawing, panel nesting, self-checks
  cad/                 cart_ga.svg (A3 general arrangement), cart_panels.dxf (route A nesting)
  docs/01_design.md    architecture, the keep-out study, mass budget, frozen interfaces
       02_enclosure.md the box, four ways
       03_cart.md      the cart, four ways, statics and the zone audit
       bom.md          per-route bills of materials
```

## Regenerating

```bash
python3 tools/gen_cart.py
```

Re-runs every clearance and statics assertion, redraws the general arrangement and re-nests the
cutting layout, and validates the DXF it writes. It fails loudly rather than drawing something that
cannot be built:

```
  axle (transverse metal) behind the pod           200.00  >= 200
  side rail clearance to the pod                    25.00  >= 20, may be close
  parked: forward vs rearward moment (Nm)           15.42  > 0
  handle force to lift the pod clear (N)            18.89  < 40
  odometry, 600 CPR x4 (mm/count)                    0.26  < 2
```

To re-run the study the keep-out rule rests on:

```bash
python3 ../antenna/tools/keepout_study.py
```

## Status

Designed and self-consistent, **nothing built**. The geometry is checked against the pod's real
drawing and the statics work on paper; no part of this has been cut, printed or pushed across a
field. The prices in `docs/bom.md` are mostly considered estimates rather than live quotes, and are
marked as such.
