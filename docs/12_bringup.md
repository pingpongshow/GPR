# 12 — Bringup and firmware flashing

Staged power-up of a newly assembled main board, and how to get firmware onto both processors.
Work through the stages in order; each one assumes the previous one passed. Assembly stops at the
same stage boundaries — see [11_assembly.md](11_assembly.md) §2.1.

Throughout: power the board from a **bench supply with the current limit set**, not from a battery.
A battery will happily deliver 20 A into a fault. Use the DC jack (J1002, 5-18 V, centre positive)
with the limit at **200 mA** for the first stage and 1 A thereafter.

## Stage 1 — Rails

Populated: power section only.

1. Set the supply to 12 V, limit 200 mA. Connect to J1002. **Watch the current, not the meter.**
   Expect tens of milliamps. If it hits the limit, stop and find the short.
2. Measure, in this order: VSYS (≈ the input, minus a little), then +3V3, +3V3A, +5V.
3. Check ripple on +3V3 with a scope if you have one: the TPS62130s should be quiet, a few tens of
   mV at most. Broadband hash usually means a bad ground return under the inductor.
4. Fit a battery on J1003 and confirm the charger starts: D1003 (CHG) should light, and the current
   drawn from the supply should rise to the programmed input limit.
5. Unplug the DC input and confirm the board runs from the battery, then that plugging the input
   back in switches over without a glitch. This is the NVDC power path doing its job.

**Do not proceed** until the rails are correct with no load. Everything downstream assumes them.

## Stage 2 — MCU alive

Populated: + STM32 and support.

1. Power up. Current should rise by a few tens of mA.
2. Connect a debug probe (ST-Link, J-Link or a CMSIS-DAP) to J201. It is a standard ARM 10-pin
   1.27 mm header.
3. Confirm the probe sees the target and reads the device ID. If it does not:
   * check NRST is not being held low,
   * check VCAP has its capacitors and is sitting near 1.2 V,
   * check the LSE is not required for connection (it is not) before blaming the crystal.
4. Build and flash the firmware (see §5 below) and watch the RGB LED. A running, unarmed radar with
   no GNSS fix blinks **blue** at 2 Hz. That single blink is the "everything essential is working"
   signal: clocks configured, main loop running, timers alive.
5. Press the power button for 2 s — the board should shut down cleanly. Press again to wake.

## Stage 3 — Link and wireless

Populated: + the I/O panel board (`GPR-IO`) on its ribbon, + microSD on the main board.

1. Flash the ESP32 over **J102 on the panel board** with esptool (§5.2). This is the only time a
   cable is needed; after this it updates over the air. (J701 is the ribbon header on the *main*
   board — a different connector.)
2. Power-cycle. The ESP32 brings up a Wi-Fi access point named **`GPR-1-xxxx`** (the suffix is from
   its MAC).
3. Join it and confirm `http://gpr.local/` responds. mDNS advertises `_gpr._tcp` on port 80.
4. Run the host tool against it:
   ```bash
   python3 tools/gpr_tool.py status ws://gpr.local/ws
   ```
   You should get firmware versions, rail voltages and a radar state. If the WebSocket connects but
   the fields are empty or stale, the ESP32 is up but the SPI link to the STM32 is not — check the
   link pins before anything else.
5. Insert a microSD card and confirm the reported free space is sensible.

## Stage 4 — Synthesis

Populated: + XO, reference mux, both ADF4351s.

1. Confirm the 25 MHz XO is running: scope it, or trust the next step.
2. Ask for a sweep and read the status flags:
   ```bash
   python3 tools/gpr_tool.py status ws://gpr.local/ws
   ```
   The error field must not report `PLLT_UNLOCK` or `PLLL_UNLOCK`. The status LED goes **red,
   blinking** if either PLL is unlocked, so you can see this across the bench.
3. If a PLL will not lock:
   * verify the reference actually reaches the part (the mux and the fan-out buffer are in the way),
   * check the loop filter components — wrong values here give an unlocked or very noisy PLL,
   * check the charge-pump supply LDO.
4. With both locked, check the LO/TX offset: the design keeps the LO exactly 200 kHz above the TX
   at every step. If you have a spectrum analyser, this is the moment to confirm it.

## Stage 5 — RF chain

Populated: + TX, RX, IF.

1. Use the **internal loop-back** path before connecting any antenna. It routes the TX tap into the
   receiver so you can exercise the whole chain with nothing attached. Trigger a loop-back
   calibration from the app's Calibrate screen, then watch the result stream:
   ```bash
   python3 tools/gpr_tool.py live ws://gpr.local/ws
   ```
   (`gpr_tool.py selftest` is a host-side codec test and does not talk to the device.)
2. Sweep the attenuators across their range and confirm the measured amplitude tracks. A chain that
   works but does not respond to the DSAs means an SPI or latch problem, not an RF problem.
3. Check the IF: 200 kHz, clean, within the ADC's range and not clipping at maximum gain.
4. Only now connect the antenna pod. Confirm the pod is detected — the radar re-probes the EEPROM
   on plug-in and reports its name and band.

## Stage 6 — Positioning

Populated: + ZED-F9P, IMU, magnetometer.

1. Connect an active L1/L2 antenna with a clear sky view. Confirm the antenna bias is present and
   that the module reports satellites within a minute or two.
2. Confirm PPS is arriving at the MCU — the firmware uses it for time transfer, and a missing PPS
   silently degrades every trace's timestamp.
3. Feed RTK corrections from the app's NTRIP client and watch for a fixed solution. D801 (RTK)
   indicates fix status, and the status LED goes **solid blue** at fix type 6.
4. Confirm the IMU and magnetometer respond to movement.

## Stage 7 — Full system

1. Put the pod on the ground, arm, and hold the SCAN trigger. The LED goes **solid green** while
   scanning; releasing the trigger stops the sweep (this is the regulatory deadman, not a
   convenience).
2. Record a short line over a known target — a buried pipe, a rebar mat, even a metal tray at
   200 mm. Confirm the hyperbola appears where it should.
3. Check the record on the app and via `gpr_tool.py`, and export it.

## 5. Firmware flashing

### 5.1 STM32

**Build** (Arm GNU Toolchain 13+, CMake, Ninja; the HAL, CMSIS and FatFs are fetched at pinned
tags):

```bash
cd firmware/stm32
cmake -B build -G Ninja -DCMAKE_TOOLCHAIN_FILE=cmake/gcc-arm-none-eabi.cmake -DCMAKE_BUILD_TYPE=Release
cmake --build build
```

**Flash, over SWD** (first time, or if the board is bricked):

```bash
STM32_Programmer_CLI -c port=SWD -w build/gpr_stm32.bin 0x08000000 -rst
# or: openocd -f interface/stlink.cfg -f target/stm32h7x.cfg -c "program build/gpr_stm32.bin 0x08000000 verify reset exit"
```

**Flash, over Wi-Fi** (normal route once the ESP32 is running):

```bash
curl --data-binary @build/gpr_stm32.bin http://gpr.local/api/ota/stm32
```

The ESP32 drives BOOT0 and NRST, talks to the STM32's ROM bootloader, programs and verifies. The
mobile apps expose the same thing as "Update STM32 firmware".

### 5.2 ESP32-S3

**Build** (ESP-IDF 5.2+):

```bash
cd firmware/esp32
idf.py set-target esp32s3
idf.py build
```

**Flash, over the wire** (first time only, via J102 on the panel board):

```bash
idf.py -p /dev/tty.usbserial-XXXX flash monitor
```

Hold BOOT (SW701) while resetting if the module does not enter the bootloader by itself.

**Flash, over the air** (afterwards):

```bash
curl --data-binary @build/gpr_esp32.bin http://gpr.local/api/ota/esp32
```

### 5.3 Which firmware is running

```bash
python3 tools/gpr_tool.py status ws://gpr.local/ws
```

reports both versions, and so does the Device screen in the apps. Check this after every OTA:
a failed OTA rolls back, and the only way you will know is the version.

## 6. What "working" looks like

> The status LED is a common-anode RGB part (Würth 150141M173100) on +5V_AUX. If the colours come out
> swapped, check its pin order first: the stock KiCad `LED_ARGB` symbol does not match this part, so
> the project library carries its own.

| Indication | Meaning |
|---|---|
| LED blue, blinking | idle, no GNSS fix |
| LED blue, solid | idle, RTK fixed |
| LED green, blinking | armed, waiting for the trigger |
| LED green, solid | scanning |
| LED magenta, blinking | calibrating or doing an RFI scan |
| LED red, blinking | PLL unlocked or charger fault — check the status flags |
| Short chirp every 500 ms | battery below 6.2 V; stop and charge |
| Buzzer on MARK | a mark was recorded |

## 7. Without hardware

The whole host and app side can be exercised against the emulator:

```bash
python3 tools/gpr_sim.py                                    # WebSocket device emulator
python3 tools/gpr_tool.py status ws://localhost:8080/ws
```

The iOS and Android apps connect to it in exactly the same way as to a real unit. This is how the
apps were developed and how the screenshots in `images/` were taken.
