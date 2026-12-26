# images/

(The Map tab screenshot listed in an earlier draft was not produced; the RTK fix state is
visible in the Scan tab status bar instead.)

Renders used in the documentation.

The `antenna-*.png` and `schematic-*.png` files come from the antenna and schematic
generators (`antenna/tools`, `tools/schgen`). The `pcb-*.png` files come from the board
generator:

```bash
python3 tools/pcbgen/build_pcb.py --render
rsvg-convert -w 2000 -b white hardware/GPR-main/output/GPR-placement.svg \
    -o images/pcb-main-placement.png
rsvg-convert -w 1300 -b white hardware/GPR-RTK/output/GPR-RTK-placement.svg \
    -o images/pcb-rtk-placement.png
rsvg-convert -w 1600 -b white hardware/GPR-IO/output/GPR-IO-placement.svg \
    -o images/pcb-io-placement.png
```

They show F.Cu, F.SilkS, F.CrtYd, Edge.Cuts and the documentation layers — the zone boxes and
their labels are on Cmts.User, and the stack-up legend below the board is on Dwgs.User. The `app-ios-*.png` files are iOS
simulator screenshots of `app/ios`, captured against the `tools/gpr_sim.py` device
emulator; how to regenerate them is below.

## App screenshots

All 552 × 1200, iPhone 17 Pro (iOS 26.2) simulator, light mode, live emulator data.

| File | Shows |
|---|---|
| `app-ios-scan.png` | Scan tab: live radargram with three target hyperbolas, depth axis, A-scan of the last trace, status bar (81 %, RTK fixed, 25 tr/s, TX), Stop / Mark / Record. |
| `app-ios-survey.png` | Survey tab: calibration link, the Utility / Concrete / Deep profiles and the start of the sweep parameters (100–2600 MHz, 256 steps). |
| `app-ios-calibrate.png` | Calibrate screen after an RFI-listen run: last result (time zero 0.840 ns, direct wave −12.5 dBFS, RX att 12.0 dB) and the RFI occupancy chart with 3 of 64 bins busy. |
| `app-ios-device.png` | Device tab: BQ34Z100 fuel gauge (74 %, health 97 %, 5052 / 6800 mAh, 10 h 53 min, pack 27 °C) and the charging section. The unit has no gauge display of its own. |
| `app-ios-console.png` | Device → Console: the device log (connection, calibration results). |
| `app-ios-projects.png` | Projects tab: three recorded sessions with timestamps and sizes. |
| `app-ios-session.png` | A recorded session: default-processed B-scan preview plus contents (217 traces, 108 positions, 1 mark, sweep, start position). |
| `app-ios-processing.png` | Scan → processing sheet: colour map, contrast, time window, dielectric εr, dewow / background filters and gain. |

## Regenerating

Requires Xcode and a booted simulator. Run from the repository root.

```bash
# 1. device emulator (leave running)
python3 tools/gpr_sim.py --port 8765 &

# 2. build for the simulator
xcodebuild -project app/ios/GPR1.xcodeproj -scheme GPR1 -configuration Debug \
  -sdk iphonesimulator -destination 'platform=iOS Simulator,name=iPhone 17 Pro' \
  -derivedDataPath /tmp/gpr-dd CODE_SIGNING_ALLOWED=NO build

# 3. boot, pin a tidy status bar, install
UDID=$(xcrun simctl list devices available | awk -F'[()]' '/iPhone 17 Pro \(/{print $2; exit}')
xcrun simctl boot "$UDID"; xcrun simctl bootstatus "$UDID" -b
xcrun simctl ui "$UDID" appearance light
xcrun simctl status_bar "$UDID" override --time "9:41" \
  --batteryState charged --batteryLevel 100 \
  --cellularMode active --cellularBars 4 --wifiMode active --wifiBars 3
xcrun simctl install "$UDID" /tmp/gpr-dd/Build/Products/Debug-iphonesimulator/GPR1.app

# 4. launch already connected and armed, on a chosen tab
#    -GPRTab 0 Scan, 1 Survey, 2 Map, 3 Device, 4 Projects
xcrun simctl launch "$UDID" com.gpr1.app \
  -GPRAutoConnect 127.0.0.1:8765 -GPRAutoArm YES -GPRTab 0

# 5. let the radargram fill, then capture and scale to README size
sleep 25
xcrun simctl io "$UDID" screenshot /tmp/shot.png
sips -Z 1200 /tmp/shot.png --out images/app-ios-scan.png
```

Repeat step 4–5 with `-GPRTab 1/2/3/4` for Survey, Map, Device and Projects.

The screens that are not a tab root were reached by tapping in the Simulator window
and then captured the same way with `xcrun simctl io … screenshot`:

* `app-ios-calibrate.png` — Survey → **Calibration** → **RFI listen** (the emulator
  answers a `CALIBRATE` of kind 3 with a CAL_RESULT and a 64-bin RFI map), scrolled down.
* `app-ios-console.png` — Device → scroll to the bottom → **Console**.
* `app-ios-processing.png` — Scan → the dial button in the navigation bar, sheet dragged
  to the large detent.
* `app-ios-projects.png` / `app-ios-session.png` — on the Scan tab press **Record**, let it
  run, press **Mark**, press **Record** again to stop (repeat for more entries), then open
  the Projects tab and tap a session.
