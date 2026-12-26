# GPR-1 Android app

Native Android app (Kotlin, Jetpack Compose, Material 3) for the GPR-1 SFCW ground-penetrating radar. It is the
Android half of the app specification in [`docs/08_mobile_apps.md`](../../docs/08_mobile_apps.md). The wire protocol
is defined in [`firmware/common/gpr_protocol.h`](../../firmware/common/gpr_protocol.h), and the file formats match
[`tools/gpr_tool.py`](../../tools/gpr_tool.py).

> **First build:** this project was written on a machine with no Android SDK, Gradle or Kotlin compiler, so it has
> never been compiled. Expect to fix a small number of compile issues on the first build. The unit tests
> (`./gradlew test`) cover the codec test vectors, struct sizes and processing maths, so run them first.

## Build

Requirements: JDK 17 and Android Studio Koala (2024.1) or newer, or a command-line Android SDK with platform 35.

* **Android Studio:** *File → Open* this `app/android` directory. Studio downloads Gradle 8.9 (see
  `gradle/wrapper/gradle-wrapper.properties`), generates the wrapper and syncs.
* **Command line:** the wrapper JAR and scripts are not checked in. Generate them once with a local Gradle 8.9+:

  ```sh
  cd app/android
  gradle wrapper --gradle-version 8.9
  ./gradlew assembleDebug test
  ```

  The APK is written to `app/build/outputs/apk/debug/app-debug.apk`. Set `sdk.dir` in `local.properties` or set
  `ANDROID_HOME` if Gradle cannot find the SDK.

Toolchain: AGP 8.5.2, Kotlin 2.0.20 with the Compose compiler plugin, compileSdk/targetSdk 35, minSdk 26 and
Java 17. Versions are in `gradle/libs.versions.toml`. Release builds are not minified. Before enabling R8, add keep
rules for osmdroid and Tink (used by security-crypto) and test the release APK.

## Permissions

| Permission | Why |
|---|---|
| `INTERNET`, `ACCESS_NETWORK_STATE` | WebSocket `ws://<host>/ws`, OTA upload over HTTP, NTRIP caster, map tiles |
| `BLUETOOTH_SCAN` (`neverForLocation`), `BLUETOOTH_CONNECT` | BLE scan and GATT on Android 12 and later |
| `BLUETOOTH`, `BLUETOOTH_ADMIN`, `ACCESS_FINE_LOCATION` (max SDK 30) | BLE on Android 8–11 |

The Connect sheet asks for the runtime permissions when you tap *Scan*. `usesCleartextTraffic` is enabled because
the gateway serves plain `ws://` and `http://` on its own network. Exports are shared through a `FileProvider`
(`${applicationId}.files`).

## Features

* **Connect:** Wi-Fi by host (`gpr.local` or `192.168.4.1`), or BLE scan filtered on the GPR-1 service UUID. The
  link reconnects automatically. After connecting the app sends PING, GET_CONFIG and an EXPANSION status request, and
  the sheet shows the HELLO data.
* **Scan:**
  * Live B-scan waterfall per channel (a channel selector appears when more than one channel is enabled).
  * A-scan of the last trace, and time and depth axes from εr.
  * Status bar: fuel-gauge SOC (falls back to the STATUS SOC), charging bolt and input source, GNSS/RTK fix and
    accuracy, trace rate, radar state, SCAN deadman and errors.
  * Start/Stop, Mark (local and written into the recording) and Record.
  * Processing drawer: dewow, background removal, gain (linear + exponential or AGC), contrast, colour map and εr.
  * Hyperbola tool: tap the apex, then a limb point. The app fits εr and offers *Apply*.
* **Survey:** Utility, Concrete, Deep and Custom profiles, plus every `gpr_config_t` field. *Send* issues
  SET_CONFIG. The effective config echoed by the device is shown, with clamped fields highlighted.
* **Map:** OpenStreetMap through osmdroid (no API key). Shows the NAV footprint track, marks, the accuracy circle,
  fix type, and a lever-arm and wheel-calibration form that sends SET_NAV.
* **Positioning / NTRIP** (from the Map or Device screen):
  * NTRIP v1 or v2 client with Basic auth and chunked transfer.
  * GGA is sent every 10 s. It comes from GNSS_RAW if available, otherwise it is synthesised from NAV.
  * RTCM is relayed through the active link: the RTCM characteristic on BLE, or 0x24 frames on Wi-Fi.
  * Credentials are stored in EncryptedSharedPreferences.
* **Calibrate:** loop-back, air shot, metal plate, RFI listen and RX auto-range. Shows CAL_RESULT and an RFI
  occupancy bar chart.
* **Device:**
  * Battery: SOC, SOH, mAh, time to empty and full, and temperatures.
  * Charging: input, PD contract, VBUS/IBUS/VSYS/VBAT/IBAT, charge state and BQ25792 fault bits.
  * Power actions. Power off and ship mode ask for confirmation.
  * Firmware versions and OTA upload to `/api/ota/esp32|stm32` (Wi-Fi only).
  * SD log start/stop.
  * Expansion: accessory power, sync role and edge, reference, CLK_OUT, and the EXP_STATUS readout.
  * Console.
* **Projects:** recorded `.gpr` sessions (the microSD log format, readable by `gpr_tool.py`). Each can be shared as
  the raw file, as SEG-Y rev 1 (the same layout as `gpr_tool.py segy`, with spectra converted by the processing
  IFFT) or as a CSV track (`idx,t_gnss_ns,lat,lon,h_m,channel,flags`). Sessions can be deleted.

## Layout

```
app/src/main/java/com/gpr1/app/
  core/       Protocol (CRC, framing, streaming decoder), Messages, Processing, Recorder, Export, Ntrip, Bytes
  transport/  Transport interface, WebSocketTransport (OkHttp), BleTransport (+ BleScanner)
  session/    DeviceSession (ViewModel), TraceStore + WaterfallRenderer, OtaUploader, Preferences
  ui/         MainActivity, GprApp (navigation), one file per screen, shared components, theme/
app/src/test/java/com/gpr1/app/
  ProtocolTest, MessagesTest, ProcessingTest
```

`core/` has no Android dependencies apart from `org.json` in the session index, so it runs under plain JVM unit
tests.
