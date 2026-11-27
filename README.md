# halo-chlor-go-mqtt

Bridge an AstralPool **Halo Chlor** chlorinator to Home Assistant over MQTT, with
both **monitoring and control**, by driving the Android **Halo Chlor GO** app
with Appium.

There is no public API for the Halo, and firmware 2.4+ needs a cloud
challenge/response before local Bluetooth is allowed, so direct-BLE projects stop
at firmware 2.3. Driving the app is the only route on newer firmware.

**Status: reading and pressing work on a real unit.** The Appium driver reads
and presses the Home and Lights screens of the Halo Chlor GO app on a Raspberry
Pi 4 (LineageOS 23.2, Android 16).

Entities (see `halo_mqtt/entities.py`): `pump_mode` (Off/Auto/On), `pool_spa`
(Pool/Spa, only while the pump is On), `light_mode` (Off/Auto/On), `light_colour`
(Blue, Magenta, Red, Orange, Green, Aqua, White, Rainbow, Ocean, Disco), and read-only
`unit_status`, `orp`, `ph`. Pump speed (Low/Medium/High) exists only while the
pump is On. Settings screens are out of scope.

What has been checked:

- Unit tests pass (`uv run pytest`), including the driver's navigation and
  tap logic against the real captured screens, and the selected-button pixel
  reader.
- **Live, read-only:** the driver opens the device, reads Home and Lights, and
  reports the right pump mode, valve position, light state, ORP, pH and status
  (confirmed against the owner's known state). A full read takes about 5 s
  once the session is warm; the first takes about 25-30 s.
- **Live presses:** lights On/Auto, all ten light colours, pump Auto, and pump On
  -> Low speed -> Auto, each confirmed by reading the app back (see the press
  log in docs/app-inventory.md). Not yet pressed live: Pool/Spa (moves the
  valves), pump Off, pump speed Medium/High, light Off, or a colour while the
  lights are Auto.
- **Live, end to end, read-only:** the service with the real driver published all
  entities and their discovery configs to a local pure-Python broker (amqtt).
- The MQTT adapter with the fake driver: command round trip with read-back,
  reconnect with backoff, last-will, ignoring retained commands.
- **Not yet checked:** Mosquitto itself; the entities appearing in a real Home
  Assistant; the service sending a command end to end through MQTT to the real
  unit (the live presses used the controller directly).

See [docs/app-inventory.md](docs/app-inventory.md) for what the app exposes and
[docs/appium-setup.md](docs/appium-setup.md) for the Appium environment.

## Architecture

```
Home Assistant <-> Mosquitto <-> halo-mqtt (Docker, Synology) --Appium/ADB--> Android on a Pi 4 <-BLE/Wi-Fi-> Halo
```

- `halo_mqtt/core.py`: `Controller`. One queue, one worker, one app connection
  (the Halo allows one connection at a time). Polls on an interval, runs commands
  one at a time, and always reads back and publishes the app's real state after a
  command. Knows nothing about MQTT.
- `halo_mqtt/mqtt_adapter.py`: Home Assistant MQTT discovery, retained state,
  command intake, last-will availability, reconnect with backoff.
- `halo_mqtt/driver.py`: the `HaloDriver` interface plus a `FakeDriver`.
- `halo_mqtt/entities.py`: the entities exposed. **Placeholders** until the app
  is inventoried.

### Topics (prefix defaults to `halo`)

| Topic | Direction | Retained |
|---|---|---|
| `halo/status` | service -> HA (`online`/`offline`, last-will) | yes |
| `halo/<key>/state` | service -> HA | yes |
| `halo/<key>/set` | HA -> service (command) | **no** |

Commands are absolute values ("set pump mode to Auto"), never toggles, so a
duplicate delivery is harmless. Retained commands are ignored so they can't
replay on reconnect.

## Run it (fake driver)

```
uv sync --extra dev
uv run pytest
MQTT_HOST=<broker> DRIVER=fake uv run python -m halo_mqtt
```

Watch and send commands with the Mosquitto clients:

```
mosquitto_sub -h <broker> -v -t 'halo/#'
mosquitto_pub -h <broker> -t halo/pump_mode/set -m Off
```

Copy `.env.example` to `.env` for Docker (`docker compose up --build`).

## Run it against the Pi

Needs an Appium server (see [docs/appium-setup.md](docs/appium-setup.md)) and the
Pi reachable over network ADB.

```
uv sync --extra dev --extra appium
MQTT_HOST=<broker> DRIVER=appium APPIUM_URL=http://127.0.0.1:4723 \
  ADB_ADDRESS=<pi-ip>:5555 uv run python -m halo_mqtt
```

Note the Halo allows one connection at a time: while this runs the service holds
it, so the phone app can't connect.

## Roadmap

1. ~~Android on a Pi 4 with the app installed and paired.~~ Done.
2. ~~Inventory the Home and Lights screens.~~ Done (docs/app-inventory.md).
3. ~~Appium driver, read path.~~ Done, checked live.
4. ~~Press buttons on the real unit.~~ Lights, pump Auto/On and Low speed done;
   Pool/Spa, pump Off and the remaining values not yet.
5. ~~Inventory and add pump speed.~~ Done.
6. Verify against Mosquitto and a real Home Assistant.
7. Containerise for the Synology (Appium server + service) and give the Pi a
   DHCP reservation.
8. Decide whether to disconnect from the chlorinator between polls so the phone
   app can be used.

## Safety

Controlling a pool chlorinator by UI automation is best-effort. Don't build
automations where a missed or late command matters, and keep the hardware's own
safeguards as the real protection.

## Licence

[The Unlicense](LICENSE): public domain. Written from scratch; not derived from
the GPL-3.0 Halo_Chlor_GO_Data_Extractor.
