# Appium environment

What was needed to drive the Halo Chlor GO app on a Raspberry Pi 4 (LineageOS
23.2, Android 16) from another machine. Worked with the versions below; nothing
here is specific to one operating system.

| Piece | Version used |
|---|---|
| Appium server | 3.x (reported itself as 4.0.1 in `/status`) |
| UiAutomator2 driver | 10.4.0 (installs UiAutomator2 server 11.6.1 on the device) |
| Node.js | 22 |
| JDK | 17 (Temurin). Needed by Appium to sign the server APKs it installs. |
| adb | platform-tools 36 |
| Appium-Python-Client | >= 4 (`uv sync --extra appium`) |

## Steps

1. **Network ADB on the Pi.** Enabled in the Pi's own settings (see the install
   notes in the README roadmap). From the machine running Appium:
   `adb connect <pi-ip>:5555`. The first connection shows "Allow USB debugging?"
   on the Pi's screen: tick *Always allow* and tap *Allow*. Until then `adb
   devices` shows `unauthorized`. The key you approve gets a shell on the Pi.
2. **Install Appium and the driver.**
   ```
   npm install appium
   APPIUM_HOME=$PWD/home npx appium driver install uiautomator2
   ```
3. **Point Appium at adb and the JDK**, then start it:
   ```
   export ANDROID_HOME=<dir containing platform-tools/adb>
   export JAVA_HOME=<jdk 17>
   export APPIUM_HOME=$PWD/home
   npx appium --address 127.0.0.1 --port 4723
   ```
   Check `curl localhost:4723/status`.
4. **Run the service**, see "Run it against the Pi" in the README.

## Things that bit

- **`adb shell uiautomator dump` crashes** with `Illegal character (U+0)`: the
  app puts NUL characters in some strings (the device name is null-padded).
  Appium's UiAutomator2 sanitises them (to `?`), so use it instead.
- The first Appium session on a fresh device installs the server APKs and takes
  about a minute. Later sessions start in a few seconds. The driver keeps one
  session open and only rebuilds it after an error.
- Closing the Appium session does **not** disconnect the app from the
  chlorinator. The app keeps holding the Halo's single connection until
  *Disconnect* is tapped.
- The app is portrait-only and is letterboxed on a landscape display. Use
  `content-desc` or text selectors, never coordinates.
- The Pi's SELinux is permissive and its ADB port is rooted: keep it on a trusted
  network.
