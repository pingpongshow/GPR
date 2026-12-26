# 13 — Operating the radar

How to run a survey and get a usable record out of it. This assumes a working unit that has been
through [12_bringup.md](12_bringup.md) and a pod that has been calibrated
([`antenna/docs/03_calibration.md`](../antenna/docs/03_calibration.md)).

## 1. Before you go out

* **Charge.** Roughly 12 h of scanning from the 2S pack. Charge over USB-C PD (up to 20 V / 45 W)
  or the DC jack; both charge while the radar runs.
* **Check the pod is the one you think it is.** The radar reads the pod's EEPROM on plug-in and
  the app shows its name and band. A pod with the wrong calibration silently puts every depth out.
* **Check the region setting.** The regulatory policy engine enforces exclusion bands, power and
  dwell limits per region. Set it once, correctly, in the app — it is not a formality, it is what
  keeps the unit legal to transmit.
* **Take the survey wheel** if you want distance-triggered traces, which is almost always what you
  want for anything you intend to interpret.

## 2. A survey, start to finish

1. **Power on.** Short press. Wait for the LED: blinking blue means running.
2. **Connect the app** (iOS or Android) over Wi-Fi to the `GPR-1-xxxx` access point, or put both on
   the same network and let mDNS find `gpr.local`.
3. **Set up the sweep.** Start and stop frequency, number of steps, transmit power. Defaults from
   the pod's EEPROM band are a sensible starting point; the trade is that more steps means better
   range resolution and a slower trace rate.
4. **Choose the trigger.** Wheel is the default for surveying; time-based is for stationary tests;
   manual and SYNC_IN exist for arrays.
5. **Set RTK going** if you need positions: the app's NTRIP client relays corrections to the
   receiver. Wait for a fixed solution (solid blue LED) before starting a line you care about.
6. **Arm.** LED blinks green.
7. **Scan.** Hold the SCAN trigger on the handle. The unit transmits only while it is held — this
   is a hardware deadman, required by FCC 15.509 and EN 302 066, not a convenience feature.
   Release it and transmission stops.
8. **Walk the line** at a steady pace, keeping the pod flat on the ground. Press MARK at features
   you want to find again; each mark is a beep and a tagged trace.
9. **Stop, and start the next line.** Keep lines parallel and note their direction; a grid of
   lines in alternating directions is much harder to interpret than a grid all run the same way.

## 3. Getting good data

* **Keep the pod on the ground.** Coupling into soil is everything. The firmware has lift-off
  detection and mutes the record when the pod leaves the surface, but a pod dragging over stones
  still loses signal.
* **Slow down.** The trace rate and your walking speed set the trace spacing. For a 500 MHz-class
  pod, aim for a trace every 20-50 mm.
* **Mind the direction of the dipoles.** The elements are cross-track: targets that are long and
  thin (pipes, cables) show up best when you cross them at right angles.
* **Run a calibration** at the start of a session and whenever the temperature has moved a long
  way. The unit corrects for drift, but it corrects from a reference it measured.
* **Watch for RFI.** The unit listens before transmitting and can notch out interference, but a
  strong nearby transmitter will still cost you dynamic range. The RFI map in the app shows what
  it found.
* **Record the soil.** Permittivity sets the velocity, and the velocity sets every depth. If you
  can, fit a hyperbola from a known target and use the derived εr rather than a textbook value —
  the app does this from a tap on a hyperbola.

## 4. What you get

Each trace carries the calibrated spectrum or its time-domain transform, a timestamp, a position
(RTK where available, otherwise dead reckoning from the wheel and IMU), and the marks.

* **On device**: raw frames to microSD, if logging is enabled.
* **In the app**: a live radargram with gain, dewow, background removal and colour maps; sessions
  saved in the `GPR1LOG` format; SEG-Y and CSV export.
* **On the desktop**:
  ```bash
  python3 tools/gpr_tool.py info   LOG.GPR              # what is in a log
  python3 tools/gpr_tool.py export LOG.GPR out.npz      # traces and positions for NumPy
  python3 tools/gpr_tool.py segy   LOG.GPR out.sgy      # SEG-Y rev 1 for anything else
  python3 tools/gpr_tool.py live   ws://gpr.local/ws    # live plot while surveying
  ```

## 5. Interpreting, briefly

This is not a manual on GPR interpretation, but three things catch everyone out:

* **Hyperbolas are targets, flat lines are layers.** A point target (a pipe in cross-section) makes
  a hyperbola because the radar sees it before and after it is overhead. The apex is the target;
  the limbs are geometry, not extra objects.
* **Depth is a velocity estimate, not a measurement.** Halve your assumed εr and your depths change
  by 40 %. Always say which εr a depth came from.
* **Multiples and ringing look like real reflectors.** A strong shallow reflector often repeats at
  twice and three times its depth. The resistive loading in the pod is there to keep the antenna's
  own ringing out of this picture, but the ground can still ring on its own.

## 6. Arrays and multiple units

The expansion connector carries a trigger and a reference clock so several units can run coherently:

* One unit is the **master**: reference clock out enabled, SYNC_OUT driving the others.
* The rest are **followers**: external reference selected, triggered from SYNC_IN.
* Set this in the app's Expansion section; the status view shows the measured reference frequency
  and the sync counts, which is how you confirm the chain is actually locked rather than free
  running.

If the external reference disappears, the clock security system falls back to the onboard
oscillator and raises the `reference lost` error rather than stopping — the record continues but
the units are no longer coherent.

## 7. Power and storage

* **Ship mode** disconnects the battery inside the unit for storage and transport. Wake it with the
  power button or by plugging in a charger. Use it if the unit is going in a box for a month.
* **Power off** is a 2 s press of the power button, or the app.
* The fuel gauge is only displayed in the app — there is no gauge on the unit itself, by design.
* A low-battery chirp every half second means under 6.2 V: stop, the pack is nearly flat.
