# Changelog

## 1.11.5 — 2027-01-01

- **Fixed: a blind could be paired with the keys of a neighbour.** A blind without keys of its own name took the keys of a blind with a similar name ("Blind office 1" and "Blind office 2") and would have moved that one. Keys with exactly the name of the blind now win, names with different numbers never belong together, and one pair of keys goes to one blind only. Without safe keys the blind is driven on its outputs as before. Blinds whose keys carry their name are paired as they were.
- **Fixed: after a restart of the master the password could be asked for again.** Requests that were under way when the master renewed its login challenge could be taken for a wrong password; the integration then stopped until the password was entered again. The challenge is now renewed by one request at a time, and only a fresh one that is refused counts as a wrong password.

## 1.11.4 — 2026-12-27

- **Quality scale: Platinum.** The whole code is typed and checked by mypy in strict mode on every push (the last open rule, `strict-typing`). Nothing changes in what the integration does: control logic, entities, ids and settings are as before.

## 1.11.3 — 2026-12-22

- **Fixed: two "turn on" commands at almost the same moment**, or a wall button pressed just before, no longer leave the output in the wrong state. The state is read right before switching, and commands for the same output wait for each other.
- **Fixed: an output whose state the master does not report** shows "unknown" instead of "off", and is no longer switched blindly.
- **Fixed: Stop on a blind without a matching virtual input switched the motor output on;** it now releases it. The output is also always released when a script is stopped halfway or a request fails.
- **Fixed: room climate, sensor calibration and Motor G2 entities were missing when the master was slow to answer during startup;** the setup is retried.
- A command the master refuses now shows an error instead of being reported as done.
- The log no longer fills with an error every second while the master is unreachable; a room thermostat that stops answering is logged once.

## 1.11.2 — 2026-12-15

- **README rewritten.** Short highlights at the top, the features as chapters of their own before the installation, then automations and troubleshooting. All links are full links, so they also work where the README is shown outside GitHub.
- Nothing changes in how the integration works.

## 1.11.1 — 2026-12-11

- **No more deprecation warnings about the device info on Home Assistant 2026.12.** At every start the log named five places where the integration set a field of the device info after creating it (software and hardware version, network address, configuration link, serial number), which Home Assistant no longer wants from 2027.12 on. The device info is now built in one go, for current and for older Home Assistant alike. Nothing changes for the device and its entities.

## 1.11.0 — 2026-12-01

- **Quality scale: Gold.** The integration now meets the Silver and Gold rules of the Home Assistant integration quality scale (before: Bronze). The fixed entity names (weather station, room climate, diagnostics, sensor calibration) and all icons moved from the code to the translation files and `icons.json`; the messages for a failed poll, rejected credentials and a calibration a unit does not keep are translated; every platform declares its parallel updates; a device the master no longer provides can be deleted on its device page; and the tests now set up every platform against a faked master and cover 99 % of the code (the test workflow fails below 95 %).
- **New: the fixed names in English, French and Italian.** Until now the weather station, room climate, diagnostics and sensor calibration entities had German names in every language (*Wetterstation Temperatur*, *Raumklima 1 Nachtabsenkung*, *Diagnose Uptime*). They are now translated: *Weather station temperature*, *Station météo température*, *Stazione meteo temperatura*. **German is unchanged, character for character.** Names of channels, blinds, dimmers and time switches come from your Innoxel configuration as before.
- **Entity ids: existing installations keep theirs.** No entity id, unique id, value, attribute or history changes on an installation that exists, in any language. A **new** installation in English, French or Italian gets ids from the translated names (`sensor.innoxel_master_3_weather_station_temperature` instead of `sensor.innoxel_master_3_wetterstation_temperatur`, `climate.innoxel_master_3_room_climate_1` instead of `climate.innoxel_master_3_raumklima_1`); a new installation in German gets the same ids as before. The README lists them under *Entity ids*.
- **A failed command says what failed.** When the master does not take a command (unreachable, timeout, rejected login), switches, lights, covers, the room climate and the numbers now report *The command for … failed: …* in your language instead of an unknown error. Nothing changes in what is sent to the master or when.
- **Entities you renamed yourself show the device name in front.** Since Home Assistant 2026.11 a display name is built from the device name and the entity name. An entity renamed by hand before that release kept its old display name through a compatibility entry in Home Assistant; moving the integration to translated names removes that entry. After the update such an entity is shown as *‹device name› Living room* instead of *Living room* in the entity list, the history and the logbook. Entity ids, cards with a name of their own and Assist (the old name stays as an alias) are not affected, and entities you never renamed keep their name. Going back to 1.10.3 does not bring the old display name back.
- **What else you notice on an existing installation: nothing, except where an icon is read from the state.** Icons are the same, but they now come from the integration's icon file instead of an `icon` attribute on the state. On a **new** installation four diagnostics that hardly anyone watches are disabled by default: the CPU voltage, the key-matrix voltage and the two CPU temperatures. They can be enabled on the device page; where they exist already they stay enabled.

## 1.10.3 — 2026-11-30

- **Sensor calibration lands exactly on the value you set.** A push-button unit often ignores a change of only 0.1 K or lands 0.1 K beside the value asked for. The integration now reads the value back and asks for the remaining difference again until the unit shows exactly the wanted value (up to six times, a few seconds each). Only when that fails — below −5 K, or with a unit that keeps nothing — is an error reported.

## 1.10.2 — 2026-11-30

- **Sensor calibration: lower limit −5 K.** The push-button units keep −5 K when asked for less, so the number entities now end there instead of at −15 K.
- **Clearer message when a unit does not take a value.** Tried on a real installation, the units often ignore a change of only 0.1 K or land 0.1 K beside the value asked for, while a step of 0.5 K or more is taken exactly. The message now says so and no longer points at the Setup configuration first; the README describes it.

## 1.10.1 — 2026-11-30

- **A calibration the unit does not keep is reported.** The master acknowledges a new sensor calibration even when the push-button unit then keeps its old value (Innoxel names a wrong push-button type in the Setup configuration as the cause). The integration now reads the value back after writing and shows an error instead of staying silent.

## 1.10.0 — 2026-11-30

- **New: calibrate the room temperature sensors.** Every push-button unit with a built-in room temperature sensor gets a number entity *… Fühler-Kalibrierung* in the device's Configuration group: the correction in kelvin that the unit adds to what it measures, readable and adjustable in steps of 0.1 K, with the corrected temperature as an attribute. It is the same setting as *sensor calibration* in the master's web app and is stored in the unit itself. Nothing changes for existing entities. See *Calibrating the room sensors* in the README.

## 1.9.0 — 2026-11-22

- **Diagnostics download.** The entry's menu under *Settings → Devices & services* offers *Download diagnostics*: the versions of the master, the modules and channels read from its configuration, how covers were matched to their virtual input channels, what the two polls last returned and the entities with their current state. Host, user name, password, MAC address, UUID and the location stored in the master are redacted. The bug report form asks for the file.
- **Licence.** The source code is now under the GNU General Public License v3.0 (GPL-3.0). Versions up to and including 1.8.3 stay under the MIT License they were published with.

## 1.8.3 — 2026-11-22

- **Half the requests to the master.** The master asks every request for a login (HTTP digest). Until now the integration started that login anew each time: one request that was refused, then the same request again with the credentials. It now keeps the master's challenge and sends the credentials right away, so a request is a single round trip; only the first one, and one after the master has dropped the challenge, still take two. With the state poll once a second this halves the load on the master's web server. Nothing changes in what the integration reads or switches.
- Tests for the login: the worked example of RFC 2617, a renewed challenge, wrong credentials.

## 1.8.2 — 2026-11-19

- The Home Assistant Marketplace lists the integration under *Hubs & protocols → Building automation*, *Blinds & curtains* and *Lighting*. Nothing changes in how the integration works.

## 1.8.1 — 2026-11-09

- **Climate entities on the new Home Assistant API.** Room temperatures are reported through the `native_*` properties introduced in Home Assistant 2026.11, which removes the three deprecation warnings at start-up; older Home Assistant releases keep working with the previous names.

## 1.8.0 — 2026-11-09

- **Repair notice.** A master that has not answered for about half a minute raises a notice under Settings → Repairs; it withdraws itself with the next successful poll. No change to entities or configuration.

## 1.7.0 — 2026-11-09

- **Quality scale Bronze.** The integration keeps its coordinators and SOAP client in the config entry's runtime data, the README gained removal instructions and a quality-scale section, and the manifest declares the **bronze** tier. A test suite (config flow with credential check, rejected credentials, unreachable master, duplicate host, SSDP discovery and re-authentication; the output-to-input channel name matching) runs on every push. No change to entities or configuration.

## 1.6.3 — 2026-11-05

- **Maintenance release for the Home Assistant Marketplace.** Home Assistant 2026.11 replaces HACS with the built-in Marketplace (Settings → Marketplace); the README now describes installation and updates through it. The release ships the integration as a zip asset, which the Marketplace (and HACS) download in one piece.
- **Changed: the declared minimum Home Assistant version is 2025.4** (was 2025.2). The code itself needs nothing newer than before; this aligns the floor across the author's integrations to the version they are tested against.
- No functional changes. Existing entities, their ids and your configuration are unchanged.

## 1.6.2 — 2026-10-23

- **Fixed: the climate action now follows the valve.** `hvac_action` used to
  take the controller's `operatingState` at face value, but on the Master 3
  that field is the *mode* (heating or cooling season) and reads "heating"
  all winter long. A room whose set point is below the room temperature
  therefore kept showing *Heating* on the thermostat card although its
  valve was closed. The valve state now decides (open = heating/cooling
  according to the mode, closed = idle); the operating state is only used
  on firmwares that do not report a valve state. No entity ids change.

## 1.6.1 — 2026-10-18

- **Fixed: the options dialog no longer shows the stored password.** *Configure*
  on the integration card used to pre-fill the password into a plain text
  field, so anyone opening the dialog could read it. The field is now a masked
  password input that starts empty; leave it empty to keep the stored password,
  or type a new one to change it. The setup and re-authentication dialogs mask
  the password as well. Nothing else changes.

## 1.6.0 — 2026-08-29

Addresses the review feedback from the HACS default-repository submission.
Nothing changes for existing entities: unique ids, entity ids and names are
all kept, the one-second state poll stays a one-second poll.

- **Minimum Home Assistant version is now 2025.2.0** (`hacs.json`). The
  config flow imports `SsdpServiceInfo` from
  `homeassistant.helpers.service_info.ssdp`, which only exists since
  2025.2.0, and because the manifest declares SSDP discovery the module is
  loaded on every start. 1.5.3 already required it in practice; the floor
  now says so.
- **Re-authentication.** When the master rejects the credentials (HTTP 401,
  e.g. after the password was changed on the master), the integration no
  longer treats it like an outage and retries every second. It stops
  polling and Home Assistant shows a *Re-authenticate* prompt on the
  integration card; the new username/password are verified against the
  master, stored, and the integration reloads. The setup and options
  dialogs now also distinguish *Invalid credentials* from *Failed to
  connect*.
- **Diagnostics no longer freeze.** The eight diagnostic sensors (voltages,
  CPU temperatures, uptime, serial errors) and the six bus supply sensors
  used to keep showing their last values indefinitely when
  `getDeviceStateList` kept failing. They now show the last successful
  reading for up to 60 seconds (six slow polls) and then become
  *unavailable* until the read succeeds again. A failing diagnostics call
  still never breaks the other updates.
- **Entity ids come from the entity registry.** The platforms no longer
  suggest entity ids themselves. **Existing installations keep every
  entity id they have** (`sensor.innoxel_weather_temperature`,
  `climate.innoxel_rc00`, `sensor.innoxel_diag_uptime_days`, ...): the
  registry owns them, and the unique ids they are keyed on are unchanged.
  Entity names are unchanged too. `has_entity_name` is deliberately not
  enabled: it would prefix every existing friendly name with the device
  name ("INNOXEL Master 3 Wetterstation Temperatur" instead of
  "Wetterstation Temperatur"), i.e. rename every existing entity. New
  installations get ids derived from the entity name, the same way
  switches, lights and covers always did — e.g.
  `sensor.wetterstation_temperatur`, `climate.raumklima_1`,
  `sensor.raumklima_1_ist_temp`, `number.raumklima_1_nachtabsenkung`,
  `binary_sensor.o45_2_<name>`, `cover.b01_0_<name>`,
  `sensor.diagnose_uptime`.
- **Shutter covers declare `STOP`.** `InnoxelCover` always implemented
  `stop_cover` but did not advertise it, so the stop button was missing and
  the `cover.stop_cover` service was refused. Stop sends a pulse in the
  direction last commanded from Home Assistant while that move is younger
  than 65 seconds, and sends nothing otherwise — the same logic as before.
- **Two poll intervals instead of one.** Weather station, time switches,
  room climate and hardware diagnostics moved off the one-second tick into a
  second coordinator with its own 30-second schedule (previously 10 s for
  weather/time switches/room climate and 60 s for diagnostics, all executed
  inside the one-second poll). The one-second poll now only reads the
  output/dim/blind module state and never waits for the slow calls. Entities
  keep their unique ids and platforms; only their data source changed. The
  intervals are documented in `const.py` and the README. A user command
  (switch, cover, dimmer) no longer queues behind the slow calls either:
  each entry has its own small thread pool with a worker for the fast poll,
  one for the slow poll and one for commands.
- **Cleanup.** The SOAP client's `close()` now actually releases its worker
  threads when the entry unloads (or after a connection test in the setup
  dialog) instead of leaving them behind on every reload; the threads are
  per entry, not module-global. A slow poll that is still running when the
  entry unloads (reload after an options change, re-authentication or a
  configuration change on the master) now ends quietly with its previous
  data instead of logging an error about the closed client. The SOAP debug
  log no longer includes the Innoxel username, only the action name. The
  README entity table now lists the "Diagnose Geräteinfo" sensor and
  describes the output status binary sensors correctly (In 8 / Out 8
  modules at any index, other output modules from index 45 on), and the
  cover source comment matches the actual 65-second move timeout.

## 1.5.3 — 2026-08-29

- The minimum supported Home Assistant version is now declared correctly as 2024.12.0. The options dialog has always required it (it relies on `OptionsFlow.config_entry`, which older versions do not provide), but `hacs.json` still claimed 2024.1.0, where the dialog would have failed. No functional changes.

## 1.5.2 — 2026-08-14

- **Fixed the weather station fault sensor** (`binary_sensor` "Wetterstation
  Sensor Fehler"): it had never reported a value. The parser looked for a
  child `<state>` element containing an `<error>` — the master never sends
  either. The health flags are **attributes of the module element**
  (`state`, `possibleAddressConflict`, `missingParameters`, `lonley` — the
  typo is the firmware's). The sensor therefore stayed `unknown` forever,
  and any dashboard testing for `on` showed a permanent, meaningless OK.
- The sensor now reports a fault when `possibleAddressConflict`,
  `missingParameters` or `lonley` is `yes`, or `state` is `notConnected`.
  All four raw values are exposed as attributes, so when the sensor does
  trip you can see which flag caused it.
- `state="undefined"` is deliberately **not** treated as a fault: surveyed
  across every module class, actuator and input modules report `ready` or
  `notConnected`, while the weather module is the only one reporting
  `undefined` — all while delivering perfectly plausible readings. It is a
  quirk of this module class, not a defect.
- (1.5.0, previously unreleased) "In 8 / Out 8" modules: their out
  channels are LED/status indicators, never loads — they are now exposed
  as read-only binary sensors instead of switches, at any module index.
- (1.5.1 was an experiment with movement sensors for shutter actuators,
  reverted before release: the master does not deliver relay states for
  motor channels.)

## 1.4.3 — 2026-08-07

- Shutter covers (`InnoxelCover`) now always report an unknown state, so
  both the open and the close button stay enabled at all times. The
  Innoxel SOAP API exposes neither a position nor a running relay state
  for motor channels (`outState` is always "off" there) — the previous
  assumed state was merely the last command sent from Home Assistant and
  went stale as soon as the shutter was moved by its wall switch, a scene
  or a shading automation. Home Assistant greys out the button matching
  the assumed end position, which left one direction unreachable until
  the other had been pressed. Motor G2 blinds (`masterBlindModule`) are
  unaffected; they have real position feedback.

## 1.4.2 — 2026-07-24

- Diagnostic sensors now display with proper precision: voltages with two
  decimals (e.g. 3.12 V instead of 3 V), CPU temperatures and uptime with one
  decimal. The underlying states always carried full precision; Home
  Assistant's device-class defaults were rounding the displayed value to whole
  numbers.
- Documented what the uptime sensor actually measures: the master's
  `statisticsTotalRunTime` counts since the last complete power interruption
  (cold start); warm restarts such as configuration uploads from INNOXEL Setup
  do not reset it. The SOAP protocol exposes no time-since-last-boot value.

## 1.4.1 — 2026-07-23

- Automatic reload on configuration changes: the state poll now watches the
  master's `bootId`, which changes whenever the master loads a new
  configuration (e.g. an upload from the INNOXEL Setup software). The
  integration then reloads itself once, so renamed, added, or removed
  channels appear in Home Assistant without a manual reload. No reload is
  triggered while the master is unreachable, and a guard prevents reload
  loops.

## 1.4.0 — 2026-07-23

- **Experimental:** support for INNOXEL Motor G2 modules (`masterBlindModule`,
  firmware 1.5.1.0 or newer). Blinds driven by a Motor 4 x 230 VAC G2 /
  Motor 4 x 24 VDC G2 get a cover entity with real position and slat-tilt
  feedback from the module's built-in position tracker: set position, set tilt,
  stop, and live readback (raw values exposed as attributes). Installations
  without G2 hardware are unaffected — discovery is tolerant and simply creates
  no entities.
  **Note:** implemented from the INNOXEL WebApp SOAP protocol without G2
  hardware available for testing. The position scale direction (0 = fully
  open) is an assumption — feedback from Motor G2 owners is very welcome,
  please open a GitHub issue.

## 1.3.0 — 2026-07-23

- Options dialog (Configure): the connection settings — IP address, port,
  username, password — are now shown pre-filled and can be viewed and changed
  after setup, without removing and re-adding the integration. Changes are
  verified against the device before being applied; the integration then
  reloads automatically
- Room climate: night setback and absence setback temperatures as adjustable
  `number` entities per room
- Room climate: optional cooling controls (cooling setpoint + cooling
  setbacks) — off by default, enable during setup or later via the
  integration's Configure dialog
- Room climate: `hvac_action` now uses the firmware-reported operating state
  (heating/cooling/idle) instead of deriving it from the valve
- Room climate: thermostat alarm state as a diagnostic problem sensor per room
- French and Italian translations for the config dialog

## 1.2.1

- Refreshed brand icon set (new icons, dark logo variant) and README header image

## 1.2.0 — 2026-07-21

- Added: all entities are now attached to a device in the Home Assistant device registry ("INNOXEL Master 3"). The device page groups entities into Controls / Sensors / Diagnostic sections and shows manufacturer, model, firmware version (`getDeviceVersionList`), hardware version, MAC address, serial number (UPnP UUID) and a link to the master's web interface.
- Added: SSDP auto-discovery. Home Assistant now discovers an Innoxel Master 3 on the network and suggests setting up the integration; the discovered host and port are pre-filled in the config flow. Already-configured hosts are not re-suggested.
- Added: device identity diagnostic sensor (state = configured location name) exposing model, manufacturer, MAC, UUID, location, installation date and versions as attributes (`getDeviceIdentityList`).
- Added: `translations/en.json` (English config flow texts) and discovery flow title.

## 1.1.0 — 2026-07-20

- Added: hardware diagnostic entities for the Innoxel Master itself, read via the SOAP `getDeviceStateList` action (polled every 60 seconds; diagnostics failures never break the regular state updates). All entities use `entity_category: diagnostic`, so they appear in the Diagnostic section of the device page:
  - Sensors: main supply voltage, CPU voltage, backup battery voltage, key matrix voltage, base CPU temperature, host CPU temperature, uptime (days), and a serial error counter (sum of errors, CRC errors, and violations, with the individual counters as attributes)
  - Binary sensors (problem class, on = not OK): CAN1/CAN2 bus supply, Com1–Com3 internal, Com3 external — each with the raw reported state as a `raw_state` attribute

## 1.0.2 — 2026-07-20

- Fixed: the twilight binary sensor (`binary_sensor.*_weather_dawn`) was always off, so automations triggering on dusk never fired. The Innoxel controller reports the `isCivilTwilight` attribute as `yes`/`no`, but the parser compared it against `true`. Same bug class as the 1.0.1 rain fix — Innoxel SOAP boolean attributes are always `yes`/`no`.

## 1.0.1 — 2026-07-18

- Fixed: the rain binary sensor could stay off during rain. The weather station's precipitation element had only ever been observed reporting `dry`; the wet-side value was assumed to be `wet` but had never been captured live. The sensor now treats anything other than `dry` as rain, and exposes the station's raw precipitation value as a `raw_value` attribute for diagnosis.

## 1.0.0 — 2026-07-15

Initial public release.

- Native SOAP integration for the Innoxel Master 3 home automation controller
- Platforms: `cover`, `switch`, `light`, `binary_sensor`, `sensor`, `climate`
- Covers use the Innoxel virtual InModule channels for full-travel movement (`autoImpulse`) when a matching input channel is found (fuzzy name matching against the configured output channel name), falling back to a short output pulse otherwise
- Weather station sensors (temperature, wind, sun brightness per direction, twilight, rain, sensor error) via `masterWeatherModule`
- Time switch (`masterTimeSwitchModule`) exposed as switches
- Room climate (`masterRoomClimateModule`) exposed as `climate` entities plus actual/target temperature sensors and valve binary sensors
- All entity names, rooms, and channel labels are read live from your own Innoxel controller via SOAP `getIdentity` — nothing is hardcoded
- Config flow for host/port/username/password; digest authentication
