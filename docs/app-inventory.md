# Halo Chlor GO app inventory

What the app exposes to UI automation. Captured with Appium (UiAutomator2) on
the Raspberry Pi, app **v1.5.5** (`au.com.fabtronics.halochlorgo`), chlorinator
firmware **v2.7**.

Status: **partial, by design**. Captured read-only (navigation taps only, no
setting changed). Scope is the **Home** and **Lights** screens, the only ones the
project will press buttons on. Settings and its sub-screens were looked at (the
read-only ones) but are out of scope and the rest are deliberately left alone.
See [Not yet inventoried](#not-yet-inventoried).

Semantics confirmed by the owner:

- **Orange = selected.** Checked against a known state (Spa, Auto, light Off):
  pixel read-back agrees on all three.
- **Off / Auto / On** (Home) is the **pump mode**: *Off* = no pumping; *Auto* =
  the unit chooses pump speed and pool/spa; *On* = the user chooses pump speed
  and pool/spa.
- **Pool / Spa** is where the actuated valves point. It is only the user's to
  change when the pump is On.
- **Pump speed buttons appear only when the pump is On.** Inventoried (see
  Device Home). Pressing On starts the pump on **High**.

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
| App is portrait-only. Its window is **560x1080 px at 240 dpi** (373x720 dp). The captures here were taken with it letterboxed in a 1920x1080 display (x 680-1240); the Pi's display is now set to 560x1080 at 240 dpi so nothing is letterboxed (see docs/appium-setup.md). | Never use fixed coordinates. Select by text or `content-desc`. Keep the density at 240: it sets the app's layout, and the pixel measurements depend on it. |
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

Measured on real screenshots: a selected button is 2.6-12% orange pixels (the
small speed buttons are at the low end) with a dark fill; an unselected one is
exactly 0% orange with a silver fill. `halo_mqtt/screens.py` uses "at least 1%
orange" and returns nothing, rather than a guess, unless exactly one button
qualifies. A
command is only "done" when this read-back agrees.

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
| Status | `TextView`, large | Seen: `Standby` (pump Auto, outside the schedule), `OFF` (pump Off), `Sanitising` (pump On, High), `Low Speed No Chlorinating` (pump On, Low). Free text: don't assume a fixed set. |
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

Pump speed buttons, **on screen only while the pump is On** (same visual-only
selection; the pump starts on High):

| desc | Label |
|---|---|
| `Low Speed Button. Tap to change pump speed to low` | Low |
| `Medium Speed Button. Tap to change pump speed to medium` | Medium |
| `High Speed Button. Tap to change pump speed to high` | High |

They are small (60x60 px), sitting above the Off/Auto/On row. The selected one
shows 2.6% (Low) to 12% (High) orange pixels.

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
current colour: it read exactly `(0, 255, 255)`, the same as the menu's **Aqua**
swatch, and was unchanged after opening and closing the menu.

#### Colour menu (tap the Colour button)

Opens a modal titled `Choose color for Pool And Spa zone...` (the dialog's own
spelling). `identify()` reports it as `MODAL` because it has a `CLOSE` button.
Options are plain `TextView` labels (no `content-desc`); the swatches are
unlabelled images next to them, and nothing in the dialog shows which colour is
current:

| Row | Options |
|---|---|
| 1 | Blue, Magenta, Red |
| 2 | Orange, Green, Aqua |
| 3 | White, Custom Colour (a colour picker, presumably), Custom Pattern |
| 4 | Rainbow, Ocean, Disco |

Buttons: `SYNC CURRENT COLOUR` and `CLOSE` (both `android.widget.Button`).
Pressing **CLOSE** changes nothing.

Live results (lights On, 15 s between changes):

- **Tapping the text label does nothing.** The menu stays open and the colour
  does not change.
- **Tapping the swatch image above the label works.** The swatch is not in the
  accessibility tree, so the tap point is derived from the label's bounds (about
  40 px above its top edge, in its horizontal centre). Select by label text to
  find it; never use fixed screen coordinates.
- **The menu closes itself** after a swatch is tapped. No confirmation dialog.
- **The Colour button's fill follows the choice**, exactly:

| Colour | Colour button fill (RGB) |
|---|---|
| Blue | 0, 0, 255 |
| Magenta | 255, 0, 255 |
| Red | 255, 0, 0 |
| Orange | 255, 165, 0 |
| Green | 144, 238, 144 (light green) |
| Aqua | 0, 255, 255 |

White and the animated options also work the same way. Their fills are static
images (three frames two seconds apart were identical): White is solid white,
Rainbow a horizontal rainbow gradient, Ocean a blue gradient, Disco the glitter
photo shown in the menu. The driver recognises all ten by the mean colour of a
3x3 grid over the Colour button (`halo_mqtt/screens.py`); the two most alike
(Blue and Ocean) differ by 38.8 per value, a match is accepted within 15, and a
fill that matches none (e.g. a custom colour) is reported as unknown.

**Choosing a colour while the lights are Off turns them On** (reported by the
owner, not measured by the driver). Not yet tried while the lights are Auto.

Each change takes about 7 s. Not tried: Custom Colour, Custom Pattern and
`SYNC CURRENT COLOUR`. The driver only checks the app's display, but the owner
confirmed by eye that the physical lights changed colour as commanded during the
ten-colour live run, so the Colour button's fill is a trustworthy read-back.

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

- Any confirmation dialog after pressing a Home or Lights button.
- Whether choosing a colour while the lights are **Auto** changes them to On
  (while Off it does). Custom Colour and Custom Pattern sub-screens.
- Out of scope, left alone on purpose: `Firmware Update`, `Push Notifications`,
  `User`, `Date & Time`, and the `Sanitise` and `Acid Dosing Off` sub-screens.
- Home while the cell is actually chlorinating: the status text, whether the
  "was" prefix goes away, and whether cell output %, salt level or temperature
  appear.
- The meaning of the two coloured dots on the device row, and the blue dot in the
  header.
- Behaviour on connection loss or when the phone/cloud holds the connection.
- Whether a command shows a transient dialog, spinner or error.

## Entities (implemented)

See `halo_mqtt/entities.py` and `halo_mqtt/screens.py`.

| Entity | Source | Read | Write |
|---|---|---|---|
| `pump_mode` Off/Auto/On | Home buttons | pixels | tap the button; skipped if already selected |
| `pool_spa` Pool/Spa | Home buttons | pixels | only while `pump_mode` is On (refused otherwise) |
| `pump_speed` Low/Medium/High | Home speed buttons | pixels; absent unless the pump is On (published as unknown) | only while `pump_mode` is On |
| `light_mode` Off/Auto/On | Lights buttons | pixels | go to Lights, tap, return to Home |
| `light_colour` Blue, Magenta, Red, Orange, Green, Aqua, White, Rainbow, Ocean, Disco | Colour button's fill (3x3 grid of mean colours) | pixels; unknown if it matches none | open the colour menu, tap above the label; choosing one while Off turns the lights On |
| `unit_status` | Home large text | text | no |
| `orp` (mV) | Home text `ORP [was] <n>` | text | no |
| `ph` | Home text `PH [was] <n>` | text | no |

Not implemented: Custom Colour / Custom Pattern / Sync, and anything on Settings
screens.

## Live press log

Presses made on the real unit through the driver, each confirmed by reading the
app back afterwards:

| Press | Result |
|---|---|
| Lights Auto | light Off -> Auto |
| Pump Auto | pump Off -> Auto, status OFF -> Standby |
| Pump On, wait, Low speed, then Auto | On -> status Sanitising, speed High; Low -> status `Low Speed No Chlorinating`, speed Low; Auto -> Standby. All read back correctly. |

| Lights On, then colours Blue/Magenta/Red/Orange/Green/Aqua, then Auto | All read back correctly (see the colour menu section) |
| `light_colour` through the Controller: lights On, then all ten colours (incl. White, Rainbow, Ocean, Disco) 15 s apart, then Aqua, then Auto | Every command's read-back matched. About 12-16 s per colour including the read-back. |

Not yet pressed live: Pool/Spa (it moves the actuated valves), pump Off, pump
speed Medium/High, light Off.
