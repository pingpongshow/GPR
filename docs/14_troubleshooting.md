# 14 — Troubleshooting

Symptom first, then the likely causes in the order worth checking. Start every investigation with:

```bash
python3 tools/gpr_tool.py status ws://gpr.local/ws
```

which prints firmware versions, rails, radar state, navigation, storage and the error bitmap in one
shot. Most of the table below is really "read the error flags and believe them".

## Power

| Symptom | Check |
|---|---|
| Nothing happens on the power button | Pack flat, or the unit is in ship mode. Plug in a charger — that wakes it from ship mode. If it still does nothing with an input connected, the fault is upstream of the soft-power circuit. |
| Runs from the DC jack but not the battery | Battery connector pinout (1: BAT+, 2: MID, 3: NTC, 4: BAT−), the pack's own protection board latched off, or the reverse-battery FET. |
| Will not charge, CHG LED dark | No valid input (check the PD contract in the app — a cable or supply that will not negotiate gives 5 V at low current, and the charger may refuse), or the NTC is out of range. A pack that is too cold or too hot will not charge, by design. |
| Charges slowly from USB-C | The PD contract is what it is: the app shows the negotiated voltage and current. Many chargers and most cheap cables only offer 5 V. Use the DC jack if you need speed. |
| Low-battery chirp | Under 6.2 V. Stop and charge; 2S Li-ion below about 6 V is being damaged. |
| Runs hot around the charger | Normal at 45 W in. The charger reports its own temperature in the app; sustained above about 85 °C means the thermal path to the board is inadequate. |

## Connectivity

| Symptom | Check |
|---|---|
| No `GPR-1-xxxx` access point | The ESP32 is not running. If the STM32 is alive (LED blinking) the link is up but the wireless is not — reflash the ESP32 over J102 on the panel board. |
| Access point appears, `gpr.local` does not resolve | mDNS is blocked or the client does not do it. Use the IP directly; the ESP32 is at the gateway address of its own AP. |
| App connects but all fields are empty or frozen | The ESP32 is running but the SPI link to the STM32 is down. `status` will print the HELLO warning. Check the link pins and that the STM32 is actually out of reset. |
| Link drops when scanning | Wi-Fi congestion, or you have walked out of range. Traces are logged to microSD independently of the link if logging is on — turn it on for anything that matters. |
| OTA update fails | Check the reported versions afterwards: a failed update rolls back, so an unchanged version means it did not take. Retry on a stable link; do not power-cycle mid-update. |

## Radar

| Symptom | Check |
|---|---|
| LED red, blinking | A PLL has lost lock or the charger has faulted. The error flags say which. |
| `TX PLL unlocked` / `LO PLL unlocked` | Reference not reaching the synthesiser (mux, fan-out buffer), loop filter values, or the charge-pump LDO. If it appeared after switching to an external reference, the external source is wrong-level, wrong-frequency or absent. |
| `reference lost` | The external 10/25 MHz input disappeared and the clock security system fell back to the onboard oscillator. The unit keeps working but is no longer coherent with anything else. Check the cable and the source's level. |
| `ADC overrun` | The processor is not keeping up. Usually means an unrealistic combination of steps and trace rate; reduce one. |
| `clipping` | The receiver is saturated. Reduce transmit power or let auto-ranging do its job. Common when the pod is on metal. |
| No traces at all while armed | The SCAN trigger is not held — that is the deadman and it is working. `status` shows `SCAN held` when it is. |
| Traces, but nothing but noise | Antenna not connected, connected to the wrong ports (TX_A and RX_A), or a pod fault. Run the internal loop-back selftest: if that is clean, the fault is in the pod or its cables. |
| Record is all one flat band | Pod is off the ground, or lift-off muting is active. |
| Strong repeating horizontal bands | Ringing. If it is in the loop-back test too, it is the instrument; if only with the pod, check the pod's resistor rows — a row fitted with the wrong value, or a cracked chip, breaks the loading profile and the antenna rings. |
| Everything is shallower or deeper than it should be | Wrong εr, or wrong time-zero. Re-derive εr from a hyperbola over a known target; re-check the pod's calibration. |

## Positioning

| Symptom | Check |
|---|---|
| No GNSS fix | Antenna bias, sky view, or the antenna itself. A passive antenna on an active input gets nowhere. |
| Fix, but never RTK | Corrections are not arriving. The app's NTRIP screen shows the connection and the last message; check the mountpoint, credentials and that a GGA is being sent upstream. |
| RTK float, never fixed | Normal under trees or near buildings; give it time and open sky. |
| Position jumps between traces | Multipath, or a wheel/IMU disagreement. The EKF blends them; large disagreements show as jitter. |
| Distances wrong with the wheel | The wheel calibration is per-wheel and per-surface. Calibrate it over a measured 10 m. |

## Storage and export

| Symptom | Check |
|---|---|
| `microSD` error flag | Card missing, not FAT-formatted, or too slow. Use a decent card, formatted FAT32. |
| Log file will not decode | Truncated by a power cut mid-write. `gpr_tool.py info` reports what it could read; the traces before the cut are usually recoverable. |
| SEG-Y opens but traces look wrong | Check the sample interval and whether your package expects IBM rather than IEEE floats. The exporter writes IEEE, rev 1. |

## Antenna pod

| Symptom | Check |
|---|---|
| Pod not detected | The ID cable, the pod EEPROM, or accessory power. The radar re-probes on plug-in because INT is pulled low by the pod; if that pull-down is missing, plugging in does not trigger a probe — cycle accessory power from the app. |
| Pod detected as "unprogrammed" | The EEPROM's magic or CRC did not check out. Programme it: `gpr_tool.py pod write ...`. |
| Poor return loss on the bench | Balun fitted 180° out (the antenna will look like a short), a missing or wrong-value resistor row, or you are measuring it on a metal bench instead of on the ground. |
| One element much worse than the other | Compare the two boards row by row. It is almost always a resistor row, a cracked chip or a cold joint on the balun. |

## When it is the software

* Host tools: `python3 tools/gpr_tool.py selftest` exercises the frame codec, CRC, log parsing and
  the pod EEPROM image.
* Firmware algorithms: `make -C firmware/stm32/tests run`.
* Whole system without hardware: `python3 tools/gpr_sim.py` and point the app or `gpr_tool.py` at
  it. If a bug reproduces against the emulator, it is in the host or app code, not the radar.

## Known gaps

These are limitations, not faults, and they will not be fixed by more probing:

* **The main board has no PCB layout yet**, so there is no hardware to troubleshoot. See the
  README's status table.
* **A pod's calibration record cannot be read back over the link** — the protocol has `POD_WRITE`
  but no `POD_READ`. `pod verify` compares against a local image of what was written, which catches
  a mistake in what you intended but not corruption on the pod.
* **The firmware has never been linked** on this machine (no `arm-none-eabi-gcc`) and the ESP32
  firmware has never been compiled (no ESP-IDF). Expect to fix build errors before your first
  flash.
