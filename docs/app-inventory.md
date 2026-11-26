# Halo Chlor GO app inventory

What the app exposes to UI automation. Captured with Appium (UiAutomator2) on
the Raspberry Pi, app **v1.5.5** (`au.com.fabtronics.halochlorgo`), chlorinator
firmware **v2.7**.

Status: **partial**. Captured read-only (navigation taps only, no setting
changed). See [Not yet inventoried](#not-yet-inventoried).

Raw page-source XML and screenshots are kept locally in `inventory-raw/`
(gitignored: they contain the device ID and pool details).

## Environment findings

| Finding | Consequence |
|---|---|
| Stock `uiautomator dump` crashes (`IllegalArgumentException: Illegal character (U+0)`). | Use Appium's UiAutomator2, which sanitises invalid XML characters. |
| Appium turns each NUL (`\x00`) into a literal `?`. The device name is null-padded: `Halo Chlor??????`. | Strip trailing `?` from names. Don't treat `?` as meaningful. |
| Appium 3 + UiAutomator2 driver 10.4 (server 11.6.1) works on Android 16 (LineageOS 23.2) on a Pi 4, over network ADB. | The early "does Appium work on Android 16" risk is retired. |
| First session on a fresh device takes ~1 min (installs the UiAutomator2 server APKs on the Pi). Later sessions are faster. | Keep one long-lived session; don't create one per poll. |
| Appium needs a JDK (APK signing) and `ANDROID_HOME` pointing at an SDK that contains `platform-tools/adb`. | Include both in the Docker image. |
| App is portrait-only; the Pi's display is 1920x1080, so it is letterboxed into x 680-1240. | Never use fixed coordinates. Select by text or `content-desc`. |
| Opening a device makes the app take the chlorinator's single connection (~5 s). **Disconnect** releases it. | The driver should disconnect when idle if the phone app needs access. |

## The main problem: selected state is visual only

On the Home and Lights screens, the mode buttons (Pool/Spa, Off/Auto/On) carry
only the *action* in their `content-desc` ("Tap to change to auto"). None of
`selected`, `checked`, `focused` or any other attribute differs between the
active and inactive button, and each button's only child is an unlabelled
`ImageView`.

The selected button is drawn **dark with an orange icon/label**; unselected ones
are **silver with a dark icon**. So read-back must either:

1. sample screenshot pixels inside each button's `bounds` (selected = darker
   average, orange label), or
2. find another element or screen that states the mode in text. Not found yet.

Orange meaning "selected" is inferred (the active bottom-nav tab is also orange),
not confirmed against a known state. Calibrate it against a state you can
verify at the chlorinator before trusting it. A command is only "done" when
this read-back agrees.

The bottom navigation is the exception: the active tab's label has
`resource-id=...:id/navigation_bar_item_large_label_view` and its container is
`clickable=false`; the inactive tab uses `..._small_label_view` and is
`clickable=true`.

## Screens

All elements below are `android.widget.*`. Selector shorthand: `desc` =
`content-desc`, `text` = `text`.

### Device list (app start)

| Element | Selector | Notes |
|---|---|---|
| Device row | `TextView` text starts with `Halo Chlor` | Not flagged clickable; tapping the text works. Null-padded. Two coloured dots to its left (meaning unknown). |
| Add chlorinator | desc `Add Chlorinator Button. Tap to add new chlorinator` | Don't touch. |
| Help | desc `Help Button. Tap for help info` | |
| App version | text `App v1.5.5` | |

### Device Home (after opening the device)

Header: `Disconnect` (desc `Disconnect Button. Tap disconnect from the
chlorinator`), clock text `hh:mm AM`, a blue connection dot (no desc),
`Favourites` (desc `Favourite Button. Tap for favourite`), `Settings` (desc
`Settings Button. Tap for settings`).

| Reading | Where | Format |
|---|---|---|
| Status | `TextView`, large | `Standby` seen. Other values not yet observed. |
| ORP | `TextView` | `ORP was 654`. "was" appears to mean last measured, not live (in Standby). |
| pH | `TextView` | `PH was 7.5` |

Controls (all `ViewGroup`, desc = action, selection visual only):

| Group | desc | Label |
|---|---|---|
| Mode | `Pool Mode Button. Tap to change to pool mode` | Pool |
| Mode | `Spa Mode Button. Tap to change to spa mode` | Spa |
| Pump/output | `Off Button. Tap to change to off` | Off |
| Pump/output | `Auto Button. Tap to change to auto` | Auto |
| Pump/output | `On Button. Tap to change to on` | On |

Bottom nav: desc `Home`, desc `Lights`.

### Favourites (modal over Home)

One-tap presets that change several settings at once. Plain `TextView`s (no desc):
`All Off`, `All Auto`, `Pool Favourite`, `Spa Favourite`, `Favourite 1`,
`Favourite 2`. Closed with `Button` text `CLOSE`. No confirmation dialog was
seen because none was tapped.

### Lights tab

Zone heading `Pool And Spa` (more zones may exist on other installs).

| Control | desc |
|---|---|
| Off | `Off Button. Tap to change light of this zone to off` |
| Auto | `Auto Button. Tap to change light of this zone to auto` |
| On | `On Button. Tap to change light of this zone to on` |
| Colour | `Light Colour Button. Tap to change light colour of this zone` |

Selection is visual only (same as Home). The Colour button's own fill shows the
current colour. The colour picker was not opened.

### Settings menu

Back = `ImageButton` (no desc, first element). Rows are clickable
`LinearLayout`s; select by their `TextView` text: `Date & Time`, `Setpoints`,
`Maintenance`, `Stats`, `User`, `Device Information`, `Push Notifications`,
`Firmware Update`.

### Settings > Setpoints (read-write)

| Setting | Range | Notes |
|---|---|---|
| ORP Setpoint | 200-800 | current value is the bold centre `TextView` |
| PH Level | 4-10 | current value is the bold centre `TextView` |

Each has a `SeekBar` and unlabelled -/+ buttons (no desc, not flagged
clickable). The `SeekBar`'s `text` is a **raw internal position** (e.g.
`816.0`), not the setpoint. Read the centre label instead. The -/+ step size is
unknown. Never drag the slider to set a value.

### Settings > Stats (read-only)

Label / value pairs as `TextView`s:

| Label | Value format |
|---|---|
| Cell Output | `<n> % yesterday` |
| Filter Pump | `<n> mins today` |
| Dosing Pump | `<n> ml today` |
| Low Salt Time | `<n> hrs` |
| Cell Running Time | `<n> hrs` |
| Reversal Count | `<n>` |
| Power Board Run Time | `<n> hrs` |

### Settings > Device Information (read-only)

Label / value pairs: Dosing Capable, Cell Size, Salt Mode, Acid Pump Size
(`<n> mL/min`), Pool Volume, Spa Volume, Reversal Period, Lighting Enabled,
Lighting Model, Firmware Version (`v2.7`), Device ID. The Device ID is a
device-unique identifier: do not publish it or expose it as an HA entity
without thinking.

### Settings > Maintenance

Two rows, not opened: `Sanitise` and `Acid Dosing Off`. Both look like actions
that change what the chlorinator is doing.

## Not yet inventoried

- `Firmware Update`, `Push Notifications`, `User`, `Date & Time` (left alone on
  purpose; opening Firmware Update in particular might start something).
- `Sanitise` and `Acid Dosing Off` sub-screens, and any confirmation dialogs.
- The Lights colour picker.
- Home while the cell is actually chlorinating: the status text, whether the
  "was" prefix goes away, and whether cell output %, salt level or temperature
  appear.
- The meaning of the two coloured dots on the device row, and the blue dot in the
  header.
- Behaviour on connection loss or when the phone/cloud holds the connection.
- Whether a command shows a transient dialog, spinner or error.

## What this means for the entities

Candidates, in rough order of confidence that they can be read reliably:

| Entity | Source | Read | Write |
|---|---|---|---|
| ORP | Home text `ORP [was] <n>` | text | no |
| pH | Home text `PH [was] <n>` | text | no |
| Status | Home large text | text | no |
| ORP setpoint | Settings > Setpoints centre label | text | -/+ buttons, read back after each tap |
| pH setpoint | same | text | same |
| Stats (cell output, pump minutes, ...) | Settings > Stats | text | no |
| Pool/Spa mode | Home buttons | pixels only | tap, verify by pixels |
| Off/Auto/On | Home buttons | pixels only | tap, verify by pixels |
| Light Off/Auto/On | Lights buttons | pixels only | tap, verify by pixels |

The existing placeholder entities (`pump_mode`, `pump_speed`, `cell_output`) do
not match this: there is no pump speed, and "Off/Auto/On" is not documented as
pump mode (it may be the chlorinator output). That needs confirming at the
device before naming entities.
