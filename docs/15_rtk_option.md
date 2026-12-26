# 15 — RTK GNSS as an option

The ZED-F9P and everything serving it used to sit on the main board. It is now an optional
mezzanine, `hardware/GPR-RTK`, that plugs into **J801**. This document is why, what you lose by
leaving it off, and how to decide.

## 1. Why it moved

It was **$138 of a $397 board** — the module at $128 plus its dedicated LDO, the SMA, the bias tee
and the RF ESD — and nothing in the radar depends on it:

* Range timing comes from the 25 MHz XO and the two ADF4351s.
* Coherence between units in an array comes from the external 10/25 MHz reference.
* Along-line position comes from the survey wheel, at 0.26 mm per count.

GNSS provides **georeferencing**, not radar function. Making every unit pay for centimetre
georeferencing it may never use was the wrong default.

Main board component cost is now **$260.37**, down from $396.60 — the header adds $2.20 back.
The add-on itself is **$141.01** (`hardware/GPR-RTK/output/BOM.md`, generated the same way).

## 2. What RTK is actually for

Position accuracy only helps up to the point where it matches the radar's own resolution. In
εr 9 soil the wave travels 100 m/µs, and with 950 MHz of bandwidth the range resolution is **53 mm**:

| | Accuracy | Against 53 mm |
|---|---|---|
| Survey wheel, along the line | 0.26 mm | 200× finer |
| Standalone GNSS | ~2.5 m | **48× coarser** |
| RTK | 10–20 mm | 3.5× finer — matched |

So:

* **Utility locating and marking on the ground** — fit nothing. The wheel does the work and you
  mark the find with paint.
* **Small grids, 3D volumes** — a string grid and the wheel is the traditional method and costs
  nothing.
* **GIS deliverables, large areas, archaeology** — fit the add-on. This is what it is for.

## 3. Why a plain GPS plus the phone's NTRIP client does not work

This is worth stating plainly because it sounds like it should.

**NTRIP is only a transport.** The phone's client fetches RTCM3 from a caster and relays it to the
radar; the RTK solution is computed *inside the receiver*, from its own carrier-phase observables
combined with those corrections. A standard GPS module has no carrier-phase engine, cannot use
RTCM3, and will sit at ~2.5 m no matter what you feed it.

(Some receivers accept legacy RTCM 2.x pseudorange DGPS for sub-metre, and SBAS gives about a metre
for free. Neither is centimetres.)

The NTRIP client in the app is already just a relay to the module. With no module fitted there is
nothing at the far end of it, and the app shows no RTK status.

## 4. What fits

The add-on as drawn carries a ZED-F9P, but the header is a plain UART plus PPS and control, so
anything of that shape will do:

| Tier | Module | Cost | Gets you |
|---|---|---|---|
| 0 | none | $0 | wheel + IMU. Locating, marking, string grids |
| 1 | u-blox MAX-M10S | ~$15 | ~2 m — "which field", not imaging |
| 2 | Quectel LC29H(DA) | ~$30–60 | cm RTK, **L1+L5** |
| 3 | **ZED-F9P** (as drawn) | $128 | cm RTK, **L1+L2**, raw observables for PPK |

A caveat on the LC29H: it is L1+**L5**, while most established NTRIP networks were built around
L1/**L2**. Modern MSM streams usually carry what it needs, but check your caster before assuming.
That is why the F9P remains the drawn option rather than the LC29H simply winning on price.

## 5. The interface

*(This header was called J802 throughout an earlier draft of this document. The reference
designator the generator actually assigns, and the one that will be on the silkscreen, is
**J801**. Everything below is the same connector.)*

J801 is a 2×8 1.27 mm header (Samtec FTSH-108-01-L-DV-K, mating CLP-108-02-L-D). Odd pins are
power and ground, even pins are signals, so every signal has a ground beside it.

| Pin | | Pin | |
|---|---|---|---|
| 1 | +3V8_RF (LDO input for the add-on) | 2 | GNSS_TXD → MCU |
| 3 | GND | 4 | GNSS_RXD ← MCU |
| 5 | +3V3_AON (backup, hot start) | 6 | GNSS_TXD2 → ESP32 |
| 7 | GND | 8 | GNSS_RXD2 ← ESP32 (RTCM3) |
| 9 | GND | 10 | GNSS_PPS → MCU (TIM2_CH1) |
| 11 | GND | 12 | GNSS_EXTINT ← MCU (TIM2_CH2) |
| 13 | GND | 14 | GNSS_RST_N ← MCU |
| 15 | GND | 16 | GNSS_RTK → MCU |

The **clean LDO lives on the add-on**, next to the module, so the quiet rail is never carried across
a connector. The SMA, the bias tee and the RF ESD go with it, which also keeps the whole RF path on
one board and leaves the main board with no GNSS stub.

Every module→host line has a **pull on the main board** — 10 k to +3V3 on the two UART receive
lines and on RTK_STAT, 10 k to ground on PPS — so that with no add-on fitted the UART receivers see
a proper idle high and the timer capture input cannot collect phantom pulses. This is checked
automatically: `design_check.py` fails if any of those four pulls goes missing.

## 6. No firmware change

Deliberately. The MCU pins and their peripherals are untouched — the same signals simply land on
J801 instead of on the module itself — so the same binary runs with or without the add-on
fitted. (U802 on the main board is now the magnetometer; the ZED-F9P is U102 on the mezzanine.)

With no module present:

* `gnss_ticks_to_gnss_ns()` returns 0 because `s_time_valid` is never set, so traces carry no GNSS
  time and nothing divides by a stale one.
* `gnss_extint_begin()` toggles a timer output compare into an unconnected pin. Harmless.
* Configuration is fire-and-forget with fixed delays and no unbounded wait on a reply, so start-up
  is not blocked by an absent module.
* `gnss_fix()` stays 0, the status LED shows the no-fix pattern, and the EKF dead-reckons on wheel
  and IMU — the path it already uses through GNSS outages.

## 7. Building it

```bash
python3 tools/schgen/build_rtk.py --verify --export
```

Generates `hardware/GPR-RTK/`, runs ERC and exports the PDF and netlist, exactly like the main
board. The main board is unchanged in its own build:

```bash
python3 tools/schgen/build_gpr.py --verify --export
```

## 8. Fitting one

1. Plug the mezzanine into J801. It is keyed; it only goes in one way.
2. Line the add-on's SMA up with the enclosure's GNSS cutout — see
   [`cart/docs/02_enclosure.md`](../cart/docs/02_enclosure.md) §3.
3. Fit an active L1/L2 antenna on the mast. The bias tee supplies it through a 10 Ω limit.
4. Power up and check `gpr_tool.py status` reports satellites within a minute or two.
5. Point the app's NTRIP client at your caster and wait for a fixed solution.

Nothing needs reconfiguring on the main board: the firmware finds the module or it does not.
