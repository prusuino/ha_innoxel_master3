# Innoxel Master 3 — Home Assistant Integration

![Innoxel Master 3](assets/readme_header.png)

[![marketplace_badge](https://img.shields.io/badge/Marketplace-Default-41BDF5.svg)](https://hacs.xyz/docs/marketplace/)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://github.com/prusuino/ha_innoxel_master3/blob/main/LICENSE)
[![Release](https://img.shields.io/github/v/release/prusuino/ha_innoxel_master3)](https://github.com/prusuino/ha_innoxel_master3/releases)
[![Validate](https://github.com/prusuino/ha_innoxel_master3/actions/workflows/validate.yml/badge.svg)](https://github.com/prusuino/ha_innoxel_master3/actions/workflows/validate.yml)
[![Tests](https://github.com/prusuino/ha_innoxel_master3/actions/workflows/tests.yml/badge.svg)](https://github.com/prusuino/ha_innoxel_master3/actions/workflows/tests.yml)
[![Home Assistant](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fprusuino%2Fha_innoxel_master3%2Fmain%2Fhacs.json&query=%24.homeassistant&label=Home%20Assistant&suffix=%2B&color=41BDF5)](https://www.home-assistant.io/)
[![Quality scale](https://img.shields.io/badge/Quality%20Scale-Platinum-e5e4e2.svg)](https://developers.home-assistant.io/docs/core/integration-quality-scale/)
[![Downloads](https://img.shields.io/github/downloads/prusuino/ha_innoxel_master3/total?label=Downloads&color=brightgreen)](https://github.com/prusuino/ha_innoxel_master3/releases)
<a href="https://www.buymeacoffee.com/prusuino"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me a Coffee" height="20"></a>

A native Home Assistant custom integration for the **Innoxel Master 3** home automation controller, talking directly to its SOAP API — no cloud, no MQTT bridge, no separate gateway.

> This is an independent, community-built integration. It is **not affiliated with or endorsed by Innoxel**, and does not use any Innoxel trademarks or branding.

## Highlights

- **Blinds that travel all the way**: one command is a full run to the end position, not a short jog
- **Nothing to map by hand**: channels, names and rooms are read from the master's own configuration
- **Local and direct**: SOAP to the master on your own network, no cloud and no gateway
- **Switches, time switches and dimmers**: the outputs are polled every second
- **Room climate**: a climate entity per room, with the setback temperatures and the sensor calibration as numbers
- **Weather station**: temperature, wind, sun brightness east/south/west, twilight and rain
- **Master diagnostics**: voltages, CPU temperatures, uptime and bus supply states
- **Set up in a minute**: the master is found on the network, you only add the credentials

[![Open in Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=prusuino&repository=ha_innoxel_master3&category=integration)

A new upload from the INNOXEL Setup software is picked up automatically, and an entity keeps the id it was created with. The setup dialogs and the fixed entity names are available in English, German, French and Italian.

## Why this exists

The Innoxel Master 3 only exposes a SOAP interface and has no official Home Assistant integration. This project talks to that SOAP API directly and maps your configured modules (covers, switches, dimmers, sensors, room climate, time switches) to native Home Assistant entities — automatically, based on how you've already named and described things in your Innoxel configuration. No YAML mapping, no manual entity setup.

Protocol details were informed by the community reference project [matthsc/innoxel-soap](https://github.com/matthsc/innoxel-soap) — credit to its author for documenting the SOAP interface.

## What it provides

| Platform | Source | Notes |
|---|---|---|
| `cover` | `masterOutModule` with `"Motor"` in the description | Full-travel movement via matching virtual `masterInModule` channel (`autoImpulse`) when found; otherwise falls back to a short output pulse. See [Cover behavior](https://github.com/prusuino/ha_innoxel_master3#cover-behavior) below. |
| `cover` (Motor G2, **experimental**) | `masterBlindModule` | Blinds on INNOXEL Motor G2 modules with real position + slat-tilt feedback: set position, set tilt, stop. See [Motor G2 modules](https://github.com/prusuino/ha_innoxel_master3#motor-g2-modules-experimental) below. |
| `switch` | `masterOutModule` with `"Switch"` or `"Virtuell"` in the description | Toggle-based: the state is read right before, and the toggle is only sent when the output is in the other state |
| `switch` (time switch) | `masterTimeSwitchModule` | Enable/disable a schedule |
| `light` | `masterDimModule` | Brightness only |
| `sensor` (weather) | `masterWeatherModule` | Temperature (actual + felt), wind speed, sun brightness (east/south/west), twilight lux |
| `binary_sensor` (weather) | `masterWeatherModule` | Rain, civil twilight (dawn), sensor error |
| `binary_sensor` | `masterOutModule` — every `"In 8 / Out 8"` module at any index (their out channels are status LEDs), plus other output modules from index 45 on whose description contains neither `"Switch"` nor `"Virtuell"` | Physical output status, read-only |
| `climate` + `sensor` + `binary_sensor` | `masterRoomClimateModule` | Target/actual temperature, valve open state, firmware-reported heating/cooling action, thermostat alarm (diagnostic) |
| `number` | `masterRoomClimateModule` | Adjustable night-setback and absence-setback temperatures per room; optional cooling setpoint and cooling setbacks (enable via the integration options if your system actively cools) |
| `number` | `masterInModule` | **Sensor calibration**: one number per push-button unit with a built-in room temperature sensor — the correction in kelvin that the unit adds to what it measures. See [Calibrating the room sensors](https://github.com/prusuino/ha_innoxel_master3#calibrating-the-room-sensors) |
| `sensor` + `binary_sensor` (diagnostics) | `getDeviceStateList` | Master hardware health: supply/CPU/backup-battery/key-matrix voltages, CPU temperatures, uptime, serial error counters, CAN/Com bus supply states (as problem sensors). These entities become unavailable when the diagnostics read keeps failing, see [Polling](https://github.com/prusuino/ha_innoxel_master3#polling). **Disabled by default** on a new installation: the CPU voltage, the key-matrix voltage and the two CPU temperatures (*Diagnostics CPU voltage*, *Diagnostics key matrix voltage*, *Diagnostics base CPU temperature*, *Diagnostics host CPU temperature*; in German *Diagnose Spannung CPU*, *Diagnose Spannung Tastenmatrix*, *Diagnose Temperatur Basis-CPU*, *Diagnose Temperatur Host-CPU*) — enable them on the device page if you want them; entities that exist already stay enabled |
| `sensor` (diagnostics, "Diagnostics device info" / "Diagnose Geräteinfo") | `getDeviceIdentityList` + `getDeviceVersionList` | Master identity, read once at startup: state is the location name (falls back to the model); attributes carry model, manufacturer, MAC address, UUID, location, installation details, firmware and hardware version |

**Note on the uptime sensor:** it reports the master's `statisticsTotalRunTime`, which counts operating time since the last complete power interruption (cold start). Warm restarts — e.g. a configuration upload from the INNOXEL Setup software — do **not** reset it, so it can show more days than the "runtime" visible in INNOXEL Setup after an upload. The SOAP protocol exposes no time-since-last-boot value.

All entity names, room labels, and channel descriptions are read live from your own Innoxel controller via SOAP `getIdentity` at startup — **nothing is hardcoded**. Whatever you've named your channels in the Innoxel configuration is what shows up in Home Assistant.

### Entity ids

The entity id of a new entity is derived once, when the entity is first created, by Home Assistant's entity registry: from the device name (`innoxel_master_3` unless your master reports another name) followed by the entity's name. Entities that exist already keep the id they have, whatever version or language created them.

- **Channels** take their name from your Innoxel configuration, in every language: an OutModule switch channel named `Kitchen light` on module 1, channel 3 becomes `switch.innoxel_master_3_o01_3_kitchen_light`; a cover pair becomes `cover.innoxel_master_3_o02_k0_<name>` (the up channel's name without its ` auf` suffix); a dimmer channel becomes `light.innoxel_master_3_d01_2_<name>`; a physical output status becomes `binary_sensor.innoxel_master_3_o45_2_<name>`; a Motor G2 blind becomes `cover.innoxel_master_3_b01_0_<name>`; a time switch takes its name from the Innoxel configuration.
- **Weather station, room climate, diagnostics and sensor calibration** have fixed names, translated into English, German, French and Italian. A new entity gets its id from the name in the language of your Home Assistant:

| Entity | Home Assistant in English | Home Assistant in German |
|---|---|---|
| Room climate | `climate.innoxel_master_3_room_climate_1` | `climate.innoxel_master_3_raumklima_1` |
| Actual / target temperature | `sensor.innoxel_master_3_room_climate_1_actual_temperature`, `…_target_temperature` | `sensor.innoxel_master_3_raumklima_1_ist_temp`, `…_soll_temp` |
| Night setback | `number.innoxel_master_3_room_climate_1_night_setback` | `number.innoxel_master_3_raumklima_1_nachtabsenkung` |
| Outside temperature | `sensor.innoxel_master_3_weather_station_temperature` | `sensor.innoxel_master_3_wetterstation_temperatur` |
| Rain | `binary_sensor.innoxel_master_3_weather_station_rain` | `binary_sensor.innoxel_master_3_wetterstation_regen` |
| Uptime | `sensor.innoxel_master_3_diagnostics_uptime` | `sensor.innoxel_master_3_diagnose_uptime` |
| CAN1 supply | `binary_sensor.innoxel_master_3_diagnostics_can1_supply` | `binary_sensor.innoxel_master_3_diagnose_can1_versorgung` |
| Sensor calibration | `number.innoxel_master_3_<first key>_sensor_calibration` | `number.innoxel_master_3_<first key>_fuhler_kalibrierung` |

French and Italian work the same way (`sensor.innoxel_master_3_station_meteo_temperature`, `sensor.innoxel_master_3_stazione_meteo_temperatura`). Up to version 1.10.3 the fixed names were the German ones in every language, so an English, French or Italian installation made before has German-based ids and keeps them; only the displayed names are translated now. Renaming a channel in INNOXEL Setup later updates the displayed name but keeps the id, and any entity can be renamed in its settings at any time.

Installations set up with version 1.5.x or older keep the ids they already have (`sensor.innoxel_weather_temperature`, `climate.innoxel_rc00`, `sensor.innoxel_diag_uptime_days`, `switch.innoxel_ts_0`, `cover.innoxel_b01_0`, ...): the entity registry owns them, and the unique ids they are keyed on have not changed.

## Cover behavior

Innoxel distinguishes two ways to drive a motorized cover:

- **Short button press (`autoImpulse` on a virtual InModule channel)** → full travel to the end position
- **Long press (`set`/`clear` on the OutModule channel)** → jog/wipe only while held

This integration always aims for full-travel behavior. On startup, it fuzzy-matches each cover's OutModule channel name (e.g. `"Living Room Blind auf"`) against your InModule channel names to find the matching virtual input pair. If a confident match is found, `open_cover`/`close_cover` trigger `autoImpulse` on that virtual input. If no match is found, it falls back to a brief `set` + `clear` pulse on the OutModule channel (**not** `toggle` — a `toggle` on a motor channel leaves the relay permanently engaged, since motor channels always report `outState="off"` regardless of actual relay state). *Stop* on such a cover sends a `clear` on the output.

Pressing the same direction again while a cover is mid-travel sends a stop command (native Innoxel `autoImpulse` stop behavior). Cover state is always `unknown` — the SOAP API exposes neither a position nor real relay state for motor channels, and any assumed state would go stale as soon as the cover is moved by its wall switch, a scene or an automation. As a result, both the open and the close button stay enabled at all times.

**For a matching pair to be found, your OutModule and InModule channel names in the Innoxel configuration must correspond** — e.g. OutModule channel `"Kitchen Blind auf"` should have a same-named (or closely matching) pair of InModule channels.

### Motor G2 modules (experimental)

INNOXEL Motor 4 x 230 VAC G2 / Motor 4 x 24 VDC G2 modules (with INNOXEL Master 3 firmware 1.5.1.0 or newer) have a built-in position tracker, and the SOAP API exposes them as a separate `masterBlindModule` class. For each G2 blind channel the integration creates a cover entity with:

- **Real position and slat-tilt readback** (`current_cover_position`, `current_cover_tilt_position`; the raw 0–1000 values are exposed as `raw_position` / `raw_tilt` attributes, `-1` meaning the tracker position is currently unknown)
- **Set position / set tilt** — the blind drives to the requested position (`autoPositionAndTilt` command)
- **Stop** (`halt` command)

Discovery is tolerant: installations without G2 hardware (or with older firmware) simply get no such entities, nothing else changes. If the master does not answer at all during the setup, Home Assistant retries the setup instead.

**This feature is experimental.** It was implemented from the INNOXEL WebApp SOAP protocol without G2 hardware available for testing. In particular the position scale direction (raw `0` = fully open) is an assumption. If you own Motor G2 modules, feedback is very welcome — please [open an issue](https://github.com/prusuino/ha_innoxel_master3/issues) and mention whether position, tilt, and direction behave correctly.

## Options

The **Configure** dialog (**Settings → Devices & Services → Innoxel Master 3 → Configure**) shows the connection settings — IP address, port and username pre-filled, the password field empty — so you can review or change them at any time after setup, e.g. after changing the Innoxel user's password or the master's IP address. Leave the password field empty to keep the stored password. Changes are verified against the device before being applied; the integration then reloads automatically.

If the master rejects the stored credentials (for example after the password was changed on the master first), the integration stops polling and Home Assistant shows a **Re-authenticate** prompt on the integration card. Enter the current username and password there — they are verified against the master, stored, and the integration reloads. Nothing else needs to be re-added.

Cooling controls (cooling setpoint, cooling night/absence setbacks) are **off by default**, since most Innoxel installations only heat. Enable them in the setup dialog or later via the same Configure dialog — the entities appear/disappear automatically.

## Calibrating the room sensors

The room temperature is measured by a sensor inside an Innoxel push-button unit. Depending on where the unit is mounted, the sensor reads too high or too low: the electronics warm it, and the wall behind it has a temperature of its own. Innoxel therefore lets you calibrate each sensor — a correction in kelvin that the unit adds to its measurement. The master's web app has this under *List of bus devices → In modules → sensor calibration* ([Innoxel's instructions](https://quibion.freshdesk.com/support/solutions/articles/47001280941-temperaturf%C3%BChler-kalibrieren)).

The integration finds the push-button units with an active room temperature sensor and adds a number entity for each, named after the unit's first key (which usually names the room) followed by *sensor calibration* (*Fühler-Kalibrierung* in German). It shows the correction stored in the unit and writes a new one, in steps of 0.1 K; the attribute `temperature` shows what the sensor reports with it. The entities are in the device's *Configuration* group.

How to use it: put a reference thermometer next to the unit (Innoxel recommends about 10 cm away at the same height, and five minutes of patience), compare it with the attribute `temperature`, and change the number by the difference. A sensor that shows 21.3 °C where the reference shows 20.4 °C needs 0.9 K less: from −3.0 to −3.9. The unit takes a few seconds to store the value.

The units are not exact about it, seen on a Master 3 with firmware 1.11: a change of only 0.1 K is often ignored or lands 0.1 K beside the value asked for. The integration takes care of that — it reads the value back and asks for the remaining difference again until the unit shows exactly what you set, which can take up to half a minute. A unit does not go below −5 K. If a unit keeps no value at all, the integration reports an error; Innoxel names a wrong push-button type in the Setup configuration as the cause.

The value is written into the unit, exactly as the web app does it — it changes what the Innoxel system itself measures and regulates with, not only what Home Assistant shows. Units whose sensor is switched off in the configuration get no entity. Humidity sensors can be calibrated in the web app only.

## Polling

Two independent pollers talk to the master (`SCAN_INTERVAL` and `SLOW_SCAN_INTERVAL` in `const.py`):

- **Fast, every second:** output, dim and Motor G2 blind module state — switches, lights, covers and output status binary sensors. Fast enough for responsive UI feedback on physical button presses elsewhere in the house.
- **Slow, every 10 seconds:** weather station, time switches, room climate (one request per thermostat), the room sensors of the push-button units (one request for all) and the hardware diagnostics (`getDeviceStateList`). The slow poll runs on its own schedule; the one-second poll never waits for it.

A failing diagnostics call never breaks the other updates: weather, time switch and room climate entities keep updating. The diagnostics entities themselves (voltages, CPU temperatures, uptime, serial errors, bus supply states) show the last successful reading for up to 60 seconds (six slow polls) and then become **unavailable** instead of presenting stale values; they come back with the next successful read.

The state poll also watches the master's `bootId`, which changes whenever the master loads a new configuration (e.g. an upload from the INNOXEL Setup software). When that happens, the integration reloads itself once automatically, so renamed, added, or removed channels show up in Home Assistant without a manual reload. Registry entries of deleted channels remain and can be removed by hand. While the master is unreachable, no reload is triggered — entities just become unavailable until it returns.

## Installation

Requires Home Assistant **2025.4** or newer.

### Home Assistant Marketplace (recommended)

1. Open **Settings → Marketplace** (Home Assistant 2026.11 or newer; on older versions open **HACS**), search for **"Innoxel Master 3"** and download it — or use the button, which opens the integration directly in your Marketplace:

   [![Open in Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=prusuino&repository=ha_innoxel_master3&category=integration)

2. Restart Home Assistant.

The integration is listed in the Marketplace default catalog (formerly the HACS default store), so no custom repository is needed.

### Manual

1. Copy the `custom_components/innoxel` folder into your Home Assistant `config/custom_components/` directory.
2. Restart Home Assistant.

## Setup

Home Assistant discovers an Innoxel Master 3 on your network automatically (SSDP) and suggests setting it up — the host and port come pre-filled, you only add the credentials. Manual setup works too:

1. Go to **Settings → Devices & Services → Add Integration**.
2. Search for **"Innoxel Master 3"**.
3. Enter:
   - **IP address** of your Innoxel Master 3
   - **Port** (default `5001`)
   - **Username** / **Password** — a user account configured on the Innoxel Master 3 itself. If you haven't created one yet, open the master's built-in web interface at `http://<innoxel-ip>:5001/maintenance/users.html` and add a user there — those are the credentials the integration needs. Authentication is HTTP Digest, handled automatically.
4. On success, all discovered entities are created immediately based on your existing Innoxel configuration.

All entities are attached to a single **INNOXEL Master 3** device. Its device page groups them into Controls / Sensors / Diagnostic sections and shows the model, firmware and hardware versions, MAC address, serial number and a link to the master's web interface.

## FAQ: access to the Master 3

**The integration does not find the master, or port 5001 is closed.**
The HTML port of the Master 3 is always enabled; it cannot be switched off, only
its number can be changed (factory default 5001). Source: *Master 3
Benutzerdokumentation*, chapter 2.4 step 6, page 9, maintenance page *Netzwerk →
Dienste*: "HTML-Port: 5001 (immer aktiviert), UPnP-Port: 5002 (deaktiviert),
MOXA-Port: 5003 (aktiviert)". If a port scan shows 5001 closed, the installer has
moved the port to another number, or a firewall or VLAN sits between Home
Assistant and the master. The current port is shown on the master's display,
which cycles through the IP address and the HTML, UPnP and MOXA port numbers
(same manual, chapter 1.2, page 4). Enter that port in the setup dialog.
Automatic discovery uses UPnP/SSDP and only works in the same network segment.

**I have no login for the master.**
The integration needs a normal user account on the Master 3, not an administrator.
Accounts are managed on the maintenance page *Benutzer* of the master's web
interface (`http://<ip>:<port>/maintenance/users.html`), which requires an
administrator login (manual, chapter 3.1 "Benutzerrechte erfassen und
verwalten", page 14). Password protection cannot be disabled and also covers the
SOAP interface (chapter 3 "Passwortschutz", page 13: "Der Passwortschutz ist
auch für sämtliche Prozeduren des SOAP-Interfaces aktiv"). This is the
manufacturer's standard way of connecting third-party systems: Innoxel's own
RTI-IP driver (`INNOXEL-RTI-IP-Treiber-1.11.0.rtidriver`, section *Connection*)
uses the same HTML port ("IP Port, default 5001: Port number of the INNOXEL
Master 3 HTML port (1024...65535)") and explicitly asks for a non-administrator
account ("Important: Do not use a administrator username to connect to the
INNOXEL Master 3."). If your installer set up the system without giving you an
administrator login, ask for one; it is needed for any external system, not only
for Home Assistant.

**Which login does a new or untouched master have?**
The factory default is documented in the Master 3 user manual, chapter 2.4
step 2 (page 8) and chapter 3.1 (page 14): username `administrator`, password
`password`. The manual asks you to change it at first commissioning (chapter 3,
page 13: "Wir empfehlen dringend, das werkseitig eingestellte Standardpasswort
zu ändern, sobald Sie Ihren INNOXEL Master 3 erstmals in Betrieb nehmen"). If
nobody did, log in at `http://<ip>:<port>/webmaintenance.html` with these
credentials, set your own administrator password and create a normal user for
Home Assistant.

**The installer refuses to hand over the administrator password.**
The manual describes an owner-side recovery (chapter 3.2 "Notverfahren für den
Fall eines Passwortverlustes", pages 16–17): hold the *T2* button on the master
for about 10 seconds until the display shows "Rescue code: …", send that code to
ZidaTech AG, and you receive a temporary password for the user `rescue` (valid
for 24 operating hours) with which you can set a new administrator password on
the *Benutzer* page. The procedure requires physical access to the device, so
only the owner can start it.

**Sources**
- INNOXEL Master 3 Benutzerdokumentation, Rev. 1.9, 18 May 2020 (document
  `INNOXEL_Master_3_User_Manual_Rev_1_9`), ZidaTech AG:
  https://www.innoxel.ch/wp-content/uploads/Master-3-Benutzerdokumentation.pdf
  (listed at https://www.innoxel.ch/datenblaetter-schemas-anleitungen/)
- INNOXEL RTI-IP driver 1.11.0, contained in the public package
  "INNOXEL System 14.101 / 1.11.0" (Setup Komfort, Master 3 firmware, RTI-IP
  driver): https://www.innoxel.ch/wp-content/uploads/INNOXEL_System_14.101_1.11.0.zip
  (listed at https://www.innoxel.ch/software/)

## Removal

1. **Settings → Devices & services → Innoxel Master 3**, open the entry's menu (⋮) and choose **Delete**. The entities, their history and the devices go with the entry; the master itself is not changed, it simply stops being polled.
2. Remove the integration itself in the **Marketplace** (or HACS), then restart Home Assistant. With a manual installation, delete `custom_components/innoxel` instead.

## Troubleshooting

- **The master is not found, or setup cannot connect.** The HTML port may have been moved away from 5001, or a firewall or VLAN sits between Home Assistant and the master; automatic discovery only works in the same network segment. See [FAQ: access to the Master 3](https://github.com/prusuino/ha_innoxel_master3#faq-access-to-the-master-3).
- **A Re-authenticate prompt appears on the integration card.** The master rejected the stored credentials, for example after the password was changed on the master. Enter the current username and password in the prompt (see [Options](https://github.com/prusuino/ha_innoxel_master3#options)).
- **All entities are unavailable.** The master does not answer. After about half a minute a notice under **Settings → Repairs** names the host (see [Repairs](https://github.com/prusuino/ha_innoxel_master3#repairs)); the entities come back on their own when the master answers again. If the master has a new IP address, enter it in the **Configure** dialog (see [Options](https://github.com/prusuino/ha_innoxel_master3#options)).
- **Only the diagnostics entities are unavailable.** The diagnostics read keeps failing while everything else still updates; they come back with the next successful read (see [Polling](https://github.com/prusuino/ha_innoxel_master3#polling)).
- **A blind only moves a short bit instead of travelling to the end position.** No matching virtual input channel was found for it, so the integration falls back to a short output pulse. Make the names of the output and input channels correspond (see [Cover behavior](https://github.com/prusuino/ha_innoxel_master3#cover-behavior)); the diagnostics file shows how each cover was matched.
- **A cover always shows "unknown" and both buttons stay enabled.** That is intended: the master reports neither a position nor the relay state of a motor channel (see [Cover behavior](https://github.com/prusuino/ha_innoxel_master3#cover-behavior)).
- **An entity I expect is missing.** Four of the master's diagnostics are created disabled (see [What it provides](https://github.com/prusuino/ha_innoxel_master3#what-it-provides)), the cooling numbers only exist when cooling is enabled (see [Options](https://github.com/prusuino/ha_innoxel_master3#options)), and a push-button unit whose sensor is switched off gets no calibration number (see [Calibrating the room sensors](https://github.com/prusuino/ha_innoxel_master3#calibrating-the-room-sensors)).
- **Something else.** Attach the entry's [diagnostics](https://github.com/prusuino/ha_innoxel_master3#diagnostics) file to an [issue](https://github.com/prusuino/ha_innoxel_master3/issues).

## Repairs

When the master has not answered the one-second poll for about half a minute, a notice appears under **Settings → Repairs** naming the host; it disappears on its own with the next successful poll. Rejected credentials start the re-authentication dialog instead.

## Diagnostics

**Download diagnostics** in the entry's menu (⋮) under **Settings → Devices & services → Innoxel Master 3** gives one file with the versions of the master, the modules and channels read from its configuration, how covers were matched to their virtual input channels, what the two polls last returned, and the entities with their current state. Host, user name, password, MAC address, UUID and the location stored in the master are redacted; the names of your modules and channels stay readable. Attach the file to a bug report.

## Quality scale

The integration declares **Platinum** on the [Home Assistant integration quality scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/). Bronze: a config flow with tests, unique ids for every entity, brand images, installation and removal instructions, a connection check before an entry is created, no duplicate entries, runtime data on the config entry. Silver on top of it: entities turn unavailable when the master cannot be read and that is logged once, rejected credentials start a re-authentication dialog, entries unload cleanly, every setup and options parameter is documented, a command the master does not take is reported as a translated error, parallel updates are declared, and the tests cover more than 95 % of the code against a faked master (the test workflow fails below that). Gold on top of that: one device for the master, found on the network by itself (SSDP) and followed when its address changes, channels of a new configuration added without a manual reload, a device the master no longer provides can be deleted, a diagnostics download, a repair notice, the fixed entity names, the icons and the error messages from the translation files in English, German, French and Italian, rarely needed diagnostics disabled by default, and documentation of the data updates, use cases, examples, known limitations and troubleshooting. Platinum on top of that: there is no dependency, the blocking requests to the master run in worker threads, and the whole code is typed and checked by mypy in strict mode on every push. The tier is self-assessed, as it is for every custom integration; the per-rule status is in `custom_components/innoxel/quality_scale.yaml`.

## Known limitations

- Room climate module discovery queries `getState` individually per module index (0–8) rather than via `getIdentity`, because `getIdentity` returns an HTTP 500 for `masterRoomClimateModule` on current firmware.
- The SOAP API does not report actual relay state for motor-driven cover channels — cover state is therefore always `unknown` (Motor G2 blinds excepted, which have real position feedback).

## Disclaimer

This integration is provided **as-is, without any warranty**. It controls real hardware — covers/blinds, lights, heating. Use it at your own risk. The author(s) accept **no responsibility or liability** for any damage, malfunction, incorrect behavior, data loss, or other issues arising from using this integration, whether it stops working, behaves unexpectedly, or never worked correctly for your setup in the first place. Test thoroughly in your own environment before relying on it for anything safety- or property-relevant.

## License

Copyright (C) 2026 prusuino

Source code: GNU General Public License v3.0 (GPL-3.0) — see [LICENSE](https://github.com/prusuino/ha_innoxel_master3/blob/main/LICENSE). You may use, change and share it; if you pass it on, changed or built into something else, that has to be under the same licence and with its source code. It comes without any warranty. Not affiliated with Innoxel.

## Related integrations

More Home Assistant integrations from the same author:

- [Swiss Waters](https://github.com/prusuino/ha_swiss_waters) — live water temperature, water level, discharge and flood danger levels of Swiss rivers and lakes
- [Swiss Charging Stations](https://github.com/prusuino/ha_swiss_charging_stations) — real-time availability and prices of public EV charging stations in Switzerland
- [Austrian Charging Stations](https://github.com/prusuino/ha_austrian_charging_stations) — real-time availability of public EV charging stations in Austria
- [Swiss Transport](https://github.com/prusuino/ha_swiss_transport) — live public-transport departure boards and saved connections
- [Swiss Parking](https://github.com/prusuino/ha_swiss_parking) — live free parking spaces in Swiss cities
- [Swiss Electricity Price](https://github.com/prusuino/ha_swiss_electricity_price) — electricity tariffs of any Swiss grid operator (ElCom)
- [Swiss Solar Reference Price](https://github.com/prusuino/ha_swiss_solar_reference_price) — the Swiss solar reference market price (SFOE)
- [Swiss Earthquakes](https://github.com/prusuino/ha_swiss_earthquakes) — recent Swiss earthquakes on the built-in map
- [Swiss Public Alerts](https://github.com/prusuino/ha_swiss_public_alerts) — official Swiss public alerts (Alertswiss) with home-location matching
- [Swiss Avalanche Bulletin](https://github.com/prusuino/ha_swiss_avalanche_bulletin) — the official SLF avalanche bulletin for your location
- [Swiss Hail Protection](https://github.com/prusuino/ha_swiss_hail_protection) — Swiss hail warnings for your blinds: the official VKF hail-protection signal or the MeteoSwiss hail radar around your location
- [Swiss Lottery](https://github.com/prusuino/ha_swiss_lottery) — the latest Swiss Lotto, EuroMillions and EuroDreams draws from Swisslos, your tickets checked against every draw, with a dashboard card
- [Swiss Meteo](https://github.com/prusuino/ha_swiss_meteo) — MeteoSwiss open data: local forecast, live station values, official warnings, pollen, station history and dashboard cards
- [Swiss Solar Forecast](https://github.com/prusuino/ha_swiss_solar_forecast) — PV production forecast from the MeteoSwiss local forecast and the Sonnendach solar cadastre
- [Marstek Venus Surplus Control](https://github.com/prusuino/ha_venus_surplus_control) — runs a Marstek Venus battery from PV surplus, also next to an inverter battery
- [Swiss Shared Mobility](https://github.com/prusuino/ha_swiss_shared_mobility) — shared bikes, e-scooters and cars available near you in Switzerland
- [RD30 Digital Interface](https://github.com/prusuino/ha_rd30) — 30 contact inputs of an AK MODUL-BUS RD30 over a serial device server
- [Swiss Webcams](https://github.com/prusuino/ha_swiss_webcams) — the weather cameras of MeteoSwiss and any webcam of your own, with a card for panoramas

## Support

If this integration is useful to you, you can support its development:

<a href="https://www.buymeacoffee.com/prusuino"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me A Coffee" height="41"></a>
