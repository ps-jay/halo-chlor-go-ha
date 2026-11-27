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

## Display

The app is portrait-only; on a 1920x1080 display it is letterboxed into a
560x1080 window. Setting the Pi's display to that window removes the letterbox
and makes screenshots about 29% faster (about 555 ms instead of 780 ms each; a
warm read drops from about 5.0 s to about 4.3 s):

```
adb -s <pi-ip>:5555 shell wm size 560x1080
adb -s <pi-ip>:5555 shell wm density 240
```

**Set the density as well as the size.** Changing the size alone left Android
choosing 160 dpi, which makes the app lay out at 560 dp wide instead of 373 dp,
so every control renders about two thirds the size and the pixel measurements
(selected buttons, colour fills, the colour swatch tap point) no longer apply.
`wm size reset` and `wm density reset` undo both.

The driver checks the size and density when it opens a session and logs a
warning with these commands if they differ. It only warns; it never changes the
device. Whether the setting survives a reboot has not been tested.

Measured with the display at 560x1080 / 240 dpi: the reader results were
identical to before (selected buttons 6.0-10.4% orange, unselected 0%; the Colour
button matched Aqua at distance 0.0). The controls moved a few pixels vertically
(the tablet-style taskbar is gone), which makes no difference to lookups by name.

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
- The app is portrait-only. Use `content-desc` or text selectors, never
  coordinates. See "Display" below.
- The Pi's SELinux is permissive and its ADB port is rooted: keep it on a trusted
  network.
