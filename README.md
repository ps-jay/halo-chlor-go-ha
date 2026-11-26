# halo-chlor-go-mqtt

Bridge an AstralPool **Halo Chlor** chlorinator to Home Assistant over MQTT, with
both **monitoring and control**, by driving the Android **Halo Chlor GO** app
with Appium.

There is no public API for the Halo, and firmware 2.4+ needs a cloud
challenge/response before local Bluetooth is allowed, so direct-BLE projects stop
at firmware 2.3. Driving the app is the only route on newer firmware.

**Status: early scaffold.** The MQTT side and command queue work against a fake
driver. The real Appium driver is not written yet; that needs the app's screens
inventoried first (see Roadmap).

What has been checked so far:

- Unit tests pass under pytest (`uv run pytest`).
- The adapter has been run against a local pure-Python MQTT broker (amqtt) with
  the fake driver: discovery configs, retained state, a command round trip with
  read-back, reconnect with backoff, last-will (`offline` on a hard kill), and
  ignoring a retained command.
- **Not yet checked:** against Mosquitto itself, or with the entities appearing
  in a real Home Assistant.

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

## Roadmap

1. Get Android (LineageOS) running on a Raspberry Pi 4; install Halo Chlor GO;
   pair over Bluetooth.
2. Enable network ADB; `adb connect <pi-ip>:5555` from the Mac.
3. Inventory every screen with Appium Inspector: elements, `content-desc`
   values, which controls exist, any confirmation dialogs.
4. Write the Appium driver (UiAutomator2) behind `HaloDriver`.
5. Replace the placeholder entities with the real set.
6. Verify end to end against Home Assistant; run in Docker on the Synology.

## Safety

Controlling a pool chlorinator by UI automation is best-effort. Don't build
automations where a missed or late command matters, and keep the hardware's own
safeguards as the real protection.

## Licence

[The Unlicense](LICENSE): public domain. Written from scratch; not derived from
the GPL-3.0 Halo_Chlor_GO_Data_Extractor.
