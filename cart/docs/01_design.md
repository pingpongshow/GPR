# Cart and enclosure — architecture and the rules everything else follows

The radar is a board and a battery; the pod is a shielded cavity with a skid plate. This directory
is everything that holds them: the electronics enclosure, the cart that carries the pod over the
ground, the handle, the survey wheel and the GNSS mast.

Each part is offered in several fabrication routes — 3D print, folded sheet metal, fibreglass, or
plain sheet goods — because the right answer depends on what you own. The routes are electrically
and dimensionally interchangeable: they bolt to the same points and clear the same keep-outs.

## 1. The one rule that shapes everything: metal orientation, not just distance

A ground-coupled antenna is detuned by conductors in its reactive near field. Metal there does not
merely block signal — it shifts the feed impedance and moves time zero, so the pod's calibration
(`antenna/docs/03_calibration.md`) stops being true and every depth in the survey is wrong by an
amount nobody can see in the record.

The textbook starting point, for the pod's aperture D = 0.274 m:

| Band edge | λ | Reactive near field 0.62·√(D³/λ) | Far field 2D²/λ |
|---|---|---|---|
| 250 MHz | 1.199 m | 0.081 m | 0.125 m |
| 1200 MHz | 0.250 m | **0.178 m** | 0.601 m |

That suggests a blanket 200 mm keep-out. **It is the wrong rule**, and `antenna/tools/keepout_study.py`
shows why: it puts a 25 mm conducting rail near the modelled pod and measures what actually changes.

| 25 mm rail, 400 mm long | Standoff | Time-zero shift | Impedance shift |
|---|---|---|---|
| **Transverse** — across the cart, parallel to the dipole axis | 25 mm | **+117 ps** | 4.4 % |
| | 50 mm | +72 ps | 3.5 % |
| | 100 mm | −77 ps | 2.4 % |
| | 200 mm | +16 ps | 1.5 % |
| | 300 mm | +4 ps | 1.1 % |
| **Longitudinal** — along the travel direction, beside the pod | **25 mm** | **−0.2 ps** | 3.5 % |
| | 50 mm | −0.5 ps | 2.1 % |
| | 100 mm | −0.0 ps | 1.0 % |
| Longitudinal, passing over the aperture | 50 mm | +3.3 ps | 1.9 % |

**A rail 25 mm away perturbs time zero 500 times less if it runs along the cart than across it.**
The elements are cross-track dipoles, so a longitudinal rail is perpendicular to the current and
barely couples, while a transverse rail is parallel to it and couples hard. Impedance moves either
way, but impedance is not what breaks the calibration — delay is, and the pod's record stores time
zero to 1 ps.

Note also that the transverse column does not decay smoothly: it changes sign between 50 and
100 mm. A 400 mm conductor in this soil resonates at 168 MHz and again at 335 and 503 MHz, so
several of its resonances sit inside the 250–1200 MHz band and the coupling is resonant rather than
monotonic. That is the argument against "far enough is fine" for transverse metal — **get the
orientation right and the distance stops mattering.**

### The rules

* **Transverse metal — anything running across the cart, parallel to the dipoles — stays 200 mm
  clear** of the pod's aperture plane and its fore and aft edges. At 200 mm the residual is 16 ps,
  about 0.8 mm of depth error in εr 9 soil; at 300 mm it is 4 ps. Cross-members, axles and the
  front of the electronics box all live here.
* **Longitudinal metal — side rails running along the travel direction — may come as close as
  25 mm.** This is what makes a metal-framed cart possible at all.
* **Fasteners inside 200 mm are nylon or A4 stainless**, and kept short: a bolt is a short
  conductor and a short conductor of any orientation is far less efficient than a 400 mm rail.
* **Behind the pod** the cavity's own back is a shield, so conductors there are largely invisible.
  Battery, electronics and wheel metalwork belong here regardless of orientation.

The practical consequence is a cart with **longitudinal side rails that can hug the pod**, and
**transverse structure pushed fore and aft to 200 mm**. That is a much easier cart to build than
the all-plastic cradle a blanket keep-out would have forced, and it is why this study was worth
running before any metal was cut.

Second rule, smaller but real: **keep the GNSS antenna 300 mm above and behind the pod**, on its
own small ground plane, and keep the ESP32's own antenna out of any metal box (see §4).

## 2. Mass budget

Computed from the pod's own geometry and material densities:

| Item | Mass |
|---|---|
| Pod: plywood box, skid, elements, absorber, septum, sundries | **2.47 kg** |
| Electronics: board, 2S2P pack, enclosure, cabling | **1.15 kg** |
| **Payload the cart must carry** | **3.62 kg** |
| Cart frame target | ≤ 4 kg |
| **All-up target** | **≤ 8 kg** |

Eight kilograms is the number at which a one-handed lift into a car boot stays pleasant, and it is
achievable in every route below. It is a target, not a constraint — a plywood cart that comes in at
9 kg is still perfectly usable.

## 3. Cart architecture

A **three-wheel push cart in drag mode**:

Side view, travelling left to right; the dipoles run across the page (into it):

```
                                       handle, SCAN/MARK triggers
                                            /
              GNSS mast                    /
                 |                        /
               [ant]   [electronics box] /
                 |            |         /
     ____________|____________|________/          <- transverse cross-member, 200 mm clear
    |                                   |
    |  longitudinal side rails, may     O  main wheels (2, outboard)
    |  come within 25 mm of the pod     |
    |___________________________________|
      [==== POD on its own skid ====]
      <-- no transverse metal here -->
```

Decisions and why:

* **Drag, not suspended.** The pod is ground-coupled; an air gap costs coupling and moves time
  zero. It already has a 3 mm HDPE skid plate designed to be dragged. The cradle therefore lets the
  pod rest on the ground with the cart taking only part of its weight, and the ride height is
  adjustable so it can be lifted clear for transport and rough ground.
* **The encoder is on a main wheel**, not a separate trailing wheel. Fewer parts, and a loaded
  driven wheel keeps contact where a light trailing wheel skips. A 200 mm wheel gives a 628 mm
  circumference; with a 600 CPR quadrature encoder that is **1.05 mm per count**, comfortably finer
  than any trace spacing you would survey at.
* **Two wheels, not four.** Three points define a plane; a four-wheel cart rocks on uneven ground
  and needs suspension to keep the pod down.
* **Everything heavy goes behind the pod** — Zone 3 — which also puts the mass over the wheels
  rather than on the operator's wrists.

## 4. Enclosure architecture

The enclosure has a conflict to resolve: the board wants a shielded box (a 2.5 MHz buck and a
receiver claiming >110 dB of dynamic range in the same volume), but the ESP32-S3 module has a PCB
antenna that has to radiate.

**Resolution: a conductive enclosure with a non-conductive end panel over the ESP32.** The GNSS
antenna is external on an SMA anyway, so it is not part of the problem. Every route below
implements the same split:

* sheet metal — aluminium body, printed or acrylic end panel;
* 3D print — printed body with conductive paint or adhesive foil inside, left bare at the ESP32 end;
* off-the-shelf plastic — shielding can or foil over the RF section only.

Internal volume is set by the board and the pack:

| | |
|---|---|
| Main board | **160 × 120 mm** — this document *defines* that outline, since the layout has not been done. Treat it as a layout constraint. |
| Clearance over the board | 25 mm (tallest parts are the electrolytics, the SMA bodies and the module) |
| Battery, 2S2P 18650 | 80 × 70 × 22 mm including wrap and BMS |
| **Internal envelope** | **200 × 140 × 60 mm** |
| External, typical | ~215 × 155 × 70 mm |

That external size matters: **215 × 155 mm fits a 220 mm print bed**, which is what makes the 3D
printed route DIY rather than a service job.

### Port allocation

Ports are grouped so that one face carries all the RF and the opposite face carries everything a
user touches in the field.

| Face | Carries |
|---|---|
| Front (towards the pod) | TX_A, TX_B, RX_A, RX_B SMA; pod ID (JST GH 5) |
| Rear | USB-C, DC jack, microSD access hatch |
| Top | POWER / SCAN / MARK buttons, RGB LED, buzzer grille |
| Left | Handle loom (JST GH 4), survey wheel (JST GH 4) |
| Right | Expansion 2×14, GNSS SMA |
| End panel (non-conductive) | nothing — it is the Wi-Fi window |

## 5. Fabrication routes

| Route | Enclosure | Cart frame | DIY? | Relative cost |
|---|---|---|---|---|
| **A — sheet goods** | off-the-shelf IP65 box, drilled | plywood + HDPE, flat-pack | fully DIY | lowest |
| **B — 3D printed** | printed body + panel, foil lined | printed joints + GRP/aluminium tube | DIY if bed ≥ 220 mm | low |
| **C — folded sheet metal** | folded aluminium, powder coated | folded aluminium rear frame | **not DIY** — bend-to-order | highest |
| **D — fibreglass** | not recommended (poor for precise cutouts) | moulded pod cradle and fairing | DIY, messy | medium |

Route D is listed honestly: fibreglass is the wrong way to make a rectangular box with twelve
accurate cutouts, and the right way to make a curved cradle that spreads load into the pod without
a hard point. It is offered for the cradle, not the enclosure.

Detailed drawings, flat patterns and per-route BOMs are in the documents beside this one.

## 6. What is fixed across all routes

So the routes stay interchangeable, these are frozen:

* The **pod cradle mounting pattern**: four M6 points on a 300 × 250 mm rectangle, centred on the
  pod. Nylon or A4 stainless fasteners only.
* The **enclosure mounting pattern**: four M4 points on a 180 × 120 mm rectangle.
* The **handle interface**: 25 mm OD tube, clamped.
* The **axle**: 12 mm, with the encoder wheel on the left.
* The **orientation rule** of §1: longitudinal metal may hug the pod, transverse metal stays
  200 mm clear, fasteners near the pod are nylon or A4 stainless and short.
