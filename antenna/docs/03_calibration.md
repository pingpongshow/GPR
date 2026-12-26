# Calibrating a pod and writing it into the EEPROM

Every pod carries a small ID board with a 24AA025E48 EEPROM. It holds what the pod *is* (identity)
and what it *does* (calibration), so the radar and the phone app can process a record correctly
without anyone typing numbers into a settings screen. The firmware reads it on plug-in
(`firmware/stm32/app/pod.c`) and announces it as `POD_INFO`.

Two things are being measured here:

* **Time zero.** The instant the wave actually leaves the antenna, relative to the radar's own
  timing reference. Get it wrong and every depth in the survey is wrong by the same offset. This is
  the single most valuable number in the record.
* **Frequency response.** How the pod's magnitude and phase vary across the band. Dividing it out
  sharpens the reconstructed pulse; leaving it in smears targets.

Everything else in the EEPROM is bookkeeping: name, band, Tx-Rx separation, polarisation, and a
factory EUI-48 that gives each pod a unique serial number nobody has to allocate.

## 1. What you need

* A VNA covering 200-1500 MHz (a NanoVNA-H4 or better is fine; calibrate it at the cable ends with
  its own SOLT kit before starting).
* A flat metal sheet at least 600 x 600 mm - the reference reflector.
* A non-metallic spacer of known thickness (50 mm of dry expanded polystyrene works).
* The assembled pod, and the radar with `tools/gpr_tool.py` able to reach it.
* Somewhere with nothing metallic within about 1.5 m of the pod.

## 2. Bench measurements

### 2.1 Return loss, as a sanity check

Connect the VNA to the Tx element's SMA with the pod sitting on the ground (not on a bench - a
bench full of metal will give a meaningless answer). Sweep 200-1500 MHz.

Expect better than -10 dB across 250-1200 MHz, and roughly 117 - j44 ohm before the matching
network. If instead you see something close to an open or a short, stop and check the balun
orientation and the resistor rows before going further - see `02_build.md`.

Record the result; it is the "as-built" evidence that this pod matches the design.

### 2.2 Time zero by metal-sheet reflection

This is the standard two-position method, and it works because it cancels the unknown cable and
electronics delay by differencing two measurements.

1. Put the pod face down on the metal sheet, elements parallel to it. Measure S21 (Tx port to Rx
   port) across the band.
2. Lift the pod by the spacer thickness `d` (50 mm) and measure again.
3. Transform both to the time domain (the VNA's own transform, or `numpy.fft.irfft` on the saved
   s2p) and read the arrival time of the sheet reflection in each: `t1` and `t2`.
4. The extra path in the second measurement is `2d`, so the time-per-metre scale checks out as
   `(t2 - t1) = 2d/c = 333 ps` for d = 50 mm. If it does not come out near that, the transform
   window is wrong.
5. Extrapolate back to zero separation: `t_zero = t1 - 2 * d_1 / c`, where `d_1` is the distance
   from the element plane to the sheet in position 1 (the skid plate thickness plus any standoff,
   ~11 mm for this pod).

`t_zero` is the delay through cables, balun and element that the firmware must subtract. Typical
values land in the region of 700-1200 ps for this pod; anything wildly outside that range usually
means the time-domain window caught the direct Tx-Rx coupling rather than the sheet reflection.

Two practical warnings. The direct coupling between Tx and Rx arrives *before* the sheet reflection
and is often larger - identify it by lifting the pod well away from everything and re-measuring;
whatever stays put is coupling. And use the same VNA calibration for both positions; re-calibrating
between them reintroduces exactly the delay you are trying to cancel.

### 2.3 Frequency response

From the same S21 measurement at a fixed known separation, take magnitude and phase at 50 MHz
intervals from 250 to 1200 MHz (20 points - which is exactly what the EEPROM record holds).

Store them as **deviations from flat**: subtract the mean magnitude, and subtract the linear phase
corresponding to `t_zero` so what remains is the pod's own dispersion, not its bulk delay. The host
corrects a measured spectrum by subtracting these values.

### 2.4 Phase centre

The phase centre is where the wave behaves as if it left from, measured from the element plane. For
a loaded bow-tie it drifts with frequency (the effective radiating region moves in towards the feed
as frequency rises). Fit a straight line to the measured phase across the band and take the
equivalent distance; a few millimetres is normal, and a large value usually means the loading is
wrong on one arm.

If you are not chasing the last centimetre of accuracy, record 0 and move on - the number matters
for migration and for array work, not for a first survey.

## 3. Writing it to the pod

The record is built by `tools/pod_eeprom.py` and moved over the link by `tools/gpr_tool.py`.
Layouts and the reasoning behind them are in that module's docstring; the short version is that the
identity header occupies 0x00-0x2D and the calibration record 0x2E-0x7F, each with its own
CRC-16/CCITT-FALSE, and the firmware refuses any write that would reach 0x80.

### 3.1 Identity, once per pod

```bash
python3 tools/gpr_tool.py pod write --name U500-001 --model 1 --f-min 250 --f-max 1200 --separation 175 --time-zero 0 --pol-a 1 --pol-b 1
```

`--pol-a 1 --pol-b 1` records that both elements are cross-track polarised (the usual broadside
arrangement). `--time-zero` is left at 0 until it has been measured.

### 3.2 Calibration, whenever it is re-measured

Write the bench results into a JSON file and load it:

```bash
python3 tools/gpr_tool.py pod cal pod-001-cal.json --sync-header
```

`--sync-header` is what copies the freshly measured time-zero into the identity header, where the
firmware actually reads it. Without it, the measurement is stored but not used - which is
deliberate: re-calibrating should not silently rewrite a pod's identity unless you say so.

### 3.3 Check it

```bash
python3 tools/gpr_tool.py pod read --probe
python3 tools/gpr_tool.py pod verify --expect pod-001.img
```

`--probe` cycles accessory power so the firmware re-probes and re-announces the pod.

A known gap, worth stating plainly: **the protocol has a `POD_WRITE` command but no `POD_READ`.**
The radar announces the 40-byte identity block, so a good `POD_INFO` proves the header and its CRC
are intact, but bytes 0x2E-0x7F - the calibration record - cannot be read back over the link. The
tool works around it by keeping a local image of exactly what it wrote and verifying against that,
which catches mistakes in what you *intended* but not corruption on the pod itself. Adding a
`POD_READ` to the protocol is the proper fix and is on the list.

## 4. How often

* **Once per pod at build time**: identity, time zero, frequency response.
* **After any repair** that touches the feed - a replaced balun or connector changes time zero by
  tens of picoseconds.
* **Not routinely.** The loading resistors and the geometry do not drift. Temperature moves time
  zero slightly (the FR4 and the cable both change), but for GPR work that is far below the noise.

Keep the JSON and the `.img` file for every pod you build, named by EUI-48. The EEPROM is the
working copy; the repository is the archive.
