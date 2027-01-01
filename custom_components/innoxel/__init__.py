from datetime import timedelta
import logging
from typing import Any, cast
import re
import time
import unicodedata
from xml.etree import ElementTree as ET

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceEntry, DeviceInfo, format_mac
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    DEVICE_STATUS_STALE_AFTER,
    DOMAIN,
    SCAN_INTERVAL,
    SLOW_SCAN_INTERVAL,
    SOAP_NS,
)
from .issues import IssueReporter, async_clear_entry_issues
from .soap_client import InnoxelAuthError, InnoxelClientClosed, InnoxelSoapClient, is_no_answer

_LOGGER = logging.getLogger(__name__)
PLATFORMS = ["binary_sensor", "climate", "cover", "light", "number", "sensor", "switch"]
# Consecutive failed fast polls (one per second) before the master is
# reported as unreachable under Settings > Repairs.
UNREACHABLE_ISSUE_AFTER = 30

# Per-entry runtime data: the two coordinators and the SOAP client, read by
# every platform as entry.runtime_data["coordinator" | "slow_coordinator" | "client"].
type InnoxelConfigEntry = ConfigEntry[dict[str, Any]]


def _normalize_tokens(name: str) -> list[str]:
    name = unicodedata.normalize("NFD", name)
    name = "".join(c for c in name if unicodedata.category(c) != "Mn")
    name = re.sub(r"[^\w\s]", "", name.lower())
    name = re.sub(r"([a-z])(\d)", r"\1 \2", name)
    name = re.sub(r"(\d)([a-z])", r"\1 \2", name)
    return name.split()


def _fuzzy_match(out_base: str, in_base: str) -> float:
    out_tokens = _normalize_tokens(out_base)
    in_tokens = _normalize_tokens(in_base)
    if not out_tokens:
        return 0.0
    in_set = set(in_tokens)
    matched = 0.0
    for ot in out_tokens:
        if ot in in_set:
            matched += 1.0
            continue
        for it in in_tokens:
            if it.startswith(ot) or ot.startswith(it):
                matched += 0.8
                break
    return matched / len(out_tokens)


# A name has to match better than this to count as the same blind.
_MATCH_THRESHOLD = 0.65


def _numbers_conflict(out_tokens: list[str], in_tokens: list[str]) -> bool:
    """Both names carry numbers, and not the same ones ("Office 1" / "Office 2")."""
    out_numbers = {token for token in out_tokens if token.isdigit()}
    in_numbers = {token for token in in_tokens if token.isdigit()}
    return bool(out_numbers) and bool(in_numbers) and out_numbers != in_numbers


def _pair_covers(covers: list[tuple[Any, str]], in_bases: list[str]) -> dict[Any, tuple[str, float]]:
    """Pick the virtual input pair of every cover: cover key -> (input name, score).

    `covers` are (key, name) in the order of the configuration, `in_bases` the
    names of the input pairs. A pair that is wrong moves another blind, a
    missing one only costs the full travel (the cover is then pulsed on its
    outputs), so in doubt a cover gets none:

    - input keys with the name of the cover win over every similar name;
    - every input pair goes to one cover only: of two covers with the same
      name the first has it, of two with similar names the closer one;
    - names with different numbers are never the same blind;
    - a cover whose own or best pair went to another cover gets no other.
    """
    in_tokens = {base: _normalize_tokens(base) for base in in_bases}
    result: dict[Any, tuple[str, float]] = {}
    taken: set[str] = set()

    # Pass 1: the same name, first letter for letter, then after normalising.
    open_covers: list[tuple[Any, str]] = []
    for key, name in covers:
        tokens = _normalize_tokens(name)
        same = [name] if name in in_tokens else []
        same += [base for base, other in in_tokens.items() if tokens and other == tokens and base != name]
        if not same:
            open_covers.append((key, name))
            continue
        free = [base for base in same if base not in taken]
        if free:
            taken.add(free[0])
            result[key] = (free[0], 1.0)

    # Pass 2: similar names, among the input pairs that are still free.
    claims: dict[str, tuple[float, float, Any]] = {}
    for key, name in open_covers:
        tokens = _normalize_tokens(name)
        best_base, best = None, (_MATCH_THRESHOLD, 0.0)
        for base, other in in_tokens.items():
            if base in taken or _numbers_conflict(tokens, other):
                continue
            score = _fuzzy_match(name, base)
            if score <= _MATCH_THRESHOLD:
                continue
            # Equal scores: the input name with fewer words of its own is closer.
            rank = (score, _fuzzy_match(base, name))
            if rank > best:
                best, best_base = rank, base
        # Two covers want the same pair: the one whose name is closer both ways.
        closeness = best[0] + best[1]
        if best_base is not None and (best_base not in claims or closeness > claims[best_base][0]):
            claims[best_base] = (closeness, best[0], key)
    for base, (_closeness, score, key) in claims.items():
        result[key] = (base, score)
    return result


async def async_setup_entry(hass: HomeAssistant, entry: InnoxelConfigEntry) -> bool:
    client = InnoxelSoapClient(
        entry.data[CONF_HOST],
        entry.data[CONF_PORT],
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
    )
    coordinator = InnoxelCoordinator(hass, entry, client)
    slow_coordinator = InnoxelSlowCoordinator(hass, entry, client, coordinator)
    try:
        # The fast coordinator loads the identity (module lists) first; the
        # slow one needs it to know which room climate modules to query.
        await coordinator.async_config_entry_first_refresh()
        await slow_coordinator.async_config_entry_first_refresh()
    except Exception:
        # Setup is retried (or re-authentication started) by Home Assistant;
        # do not leave the worker threads of this attempt behind.
        await client.close()
        raise
    entry.runtime_data = {
        "coordinator": coordinator,
        "slow_coordinator": slow_coordinator,
        "client": client,
    }
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    async def _options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
        # Cooling entities are created conditionally — reload to apply
        await hass.config_entries.async_reload(entry.entry_id)

    entry.async_on_unload(entry.add_update_listener(_options_updated))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: InnoxelConfigEntry) -> bool:
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        data = entry.runtime_data
        await data["coordinator"].async_shutdown()
        await data["slow_coordinator"].async_shutdown()
        await data["client"].close()
        async_clear_entry_issues(hass, entry.entry_id)
    return unload_ok


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: InnoxelConfigEntry, device_entry: DeviceEntry
) -> bool:
    """Let the user delete a device of this entry that the master no longer provides.

    The integration has one device per entry, the master itself; it is never
    deleted automatically. A device is given free only when the entry is
    loaded, the configuration of the master has been read, and the device is
    not that master. In every other case the answer is no.
    """
    data = getattr(entry, "runtime_data", None)
    if not data or not data["coordinator"].module_info:
        return False
    return (DOMAIN, entry.entry_id) not in device_entry.identifiers


def _auth_failed(exc: Exception) -> ConfigEntryAuthFailed:
    return ConfigEntryAuthFailed(
        f"Innoxel rejected the credentials: {exc}",
        translation_domain=DOMAIN,
        translation_key="auth_failed",
        translation_placeholders={"error": str(exc)},
    )


class InnoxelCoordinator(DataUpdateCoordinator[dict[Any, Any]]):
    """Fast poll: output, dim and Motor G2 blind module state, every second.

    Also owns the identity data (module lists, device info) loaded once at
    startup. Nothing here waits for the slow coordinator.
    """

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: InnoxelSoapClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=SCAN_INTERVAL),
        )
        self.client = client
        self.entry_id = entry.entry_id
        self.issues = IssueReporter(hass, entry.entry_id, after=UNREACHABLE_ISSUE_AFTER)
        self._host = entry.data[CONF_HOST]
        self.device_data: dict[Any, Any] = {}
        self.module_info: dict[Any, Any] = {}
        # cover name -> its virtual input channels (shown in the diagnostics)
        self.input_channel_map: dict[Any, Any] = {}
        # (output module, pair) -> {"up" / "down": (input module, channel)}
        self.cover_input_channels: dict[tuple[int, int], dict[str, tuple[int, int]]] = {}
        self.blind_modules: dict[int, dict[str, Any]] = {}
        # bootId of the master; changes when a new configuration is loaded
        self._boot_id: str | None = None
        self._reload_scheduled = False
        self.time_switch_modules: dict[int, str] = {}
        self.room_climate_modules: dict[int, str] = {}
        # push-button units with a room temperature sensor: index -> name
        self.room_sensor_modules: dict[int, str] = {}

    async def _async_update_data(self) -> dict[Any, Any]:
        try:
            if not self.module_info:
                await self._load_identity()
            state = self._parse_state(
                await self.client.get_state(blind_modules=list(self.blind_modules))
            )
            self._check_boot_id(state.pop("boot_id", None))
            self.issues.clear("unreachable")
            return state
        except InnoxelAuthError as exc:
            # Starts the re-authentication flow instead of retrying forever
            raise _auth_failed(exc) from exc
        except Exception as exc:
            self.issues.failure("unreachable", {"host": self._host})
            raise UpdateFailed(
                f"Innoxel update failed: {exc}",
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(exc)},
            ) from exc

    def _check_boot_id(self, boot_id: str | None) -> None:
        """Reload the integration when the master loads a new configuration.

        The bootId in every getState response changes whenever the Innoxel
        master (re)loads its configuration — e.g. after an upload from the
        Setup software. Reloading re-reads the identity, so renamed, added
        or removed channels show up without a manual reload.
        """
        if not boot_id:
            return
        if self._boot_id is None:
            self._boot_id = boot_id
            return
        if boot_id != self._boot_id and not self._reload_scheduled:
            self._reload_scheduled = True
            _LOGGER.info(
                "Innoxel configuration changed (bootId %s -> %s), reloading integration",
                self._boot_id, boot_id,
            )
            self.hass.async_create_task(
                self.hass.config_entries.async_reload(self.entry_id)
            )

    @property
    def device_info(self) -> DeviceInfo:
        d = self.device_data
        # Collected as keywords and built in one go: device infos are
        # dataclasses from Home Assistant 2026.12 on and typed dicts before,
        # and setting a key afterwards is deprecated there.
        fields: dict[str, Any] = {
            "identifiers": {(DOMAIN, self.entry_id)},
            "name": d.get("friendly_name") or "INNOXEL Master 3",
            "manufacturer": d.get("manufacturer") or "ZidaTech AG",
            "model": d.get("model") or "INNOXEL Master 3",
        }
        if d.get("sw_version"):
            fields["sw_version"] = d["sw_version"]
        if d.get("hw_version"):
            fields["hw_version"] = d["hw_version"]
        if d.get("mac"):
            fields["connections"] = {(CONNECTION_NETWORK_MAC, format_mac(d["mac"]))}
        if d.get("configuration_url"):
            fields["configuration_url"] = d["configuration_url"]
        if d.get("uuid"):
            fields["serial_number"] = d["uuid"].removeprefix("uuid:")
        build: Any = DeviceInfo
        return cast(DeviceInfo, build(**fields))

    async def _load_device_data(self) -> None:
        ns = {"u": SOAP_NS}
        data: dict[Any, Any] = {}
        try:
            root = ET.fromstring(await self.client.get_device_version_list())
            resp = root.find(".//u:getDeviceVersionListResponse", ns)
            if resp is not None:
                host_fw = resp.findtext("u:hostFirmwareVersion", None, ns)
                base_fw = resp.findtext("u:baseFirmwareVersion", None, ns)
                if host_fw:
                    data["sw_version"] = (
                        f"{host_fw} (Base {base_fw})" if base_fw else host_fw
                    )
                hw = resp.findtext("u:baseHardwareVersion", None, ns)
                if hw:
                    data["hw_version"] = hw

            root = ET.fromstring(await self.client.get_device_identity_list())
            resp = root.find(".//u:getDeviceIdentityListResponse", ns)
            if resp is not None:
                for key, elem in (
                    ("model",             "deviceModelName"),
                    ("friendly_name",     "deviceModelFriendlyName"),
                    ("manufacturer",      "deviceManufacturer"),
                    ("mac",               "deviceMAC"),
                    ("uuid",              "deviceUUID"),
                    ("location",          "locationName"),
                    ("location_details",  "locationDescription"),
                ):
                    val = resp.findtext(f"u:{elem}", None, ns)
                    if val:
                        data[key] = val.strip()
        except InnoxelAuthError:
            raise
        except Exception as exc:
            # Device info is cosmetic — never block startup on it
            _LOGGER.warning("Device version/identity fetch failed: %s", exc)

        data["configuration_url"] = (
            self.client._url.rsplit("/", 1)[0] + "/webhome.html"
        )
        self.device_data = data

    async def _load_identity(self) -> None:
        await self._load_device_data()
        xml = await self.client.get_identity()
        root = ET.fromstring(xml)
        ns = {"u": SOAP_NS}

        # Pass 1: collect all module info and raw InModule auf/ab channels
        raw_in: dict[Any, Any] = {}
        sensor_units: dict[int, str] = {}
        for mod in root.findall(".//u:module", ns):
            mod_class = mod.get("class")
            mod_idx = int(cast(str, mod.get("index")))
            key = (mod_class, mod_idx)
            channels = {}
            for ch in mod.findall("u:channel", ns):
                ch_name = ch.get("name")
                if ch_name:
                    ch_idx = int(cast(str, ch.get("index")))
                    channels[ch_idx] = ch_name
                    if mod_class == "masterInModule":
                        ch_lower = ch_name.lower()
                        for suffix, direction in ((" auf", "up"), (" ab", "down")):
                            if ch_lower.endswith(suffix):
                                base = ch_lower[: -len(suffix)]
                                raw_in.setdefault(base, {})[direction] = (mod_idx, ch_idx)

            if mod_class == "masterTimeSwitchModule":
                name = mod.get("name", f"S{mod_idx + 1}: Zeitschaltuhr")
                if name:
                    self.time_switch_modules[mod_idx] = name
            else:
                self.module_info[key] = {
                    "name": mod.get("name", ""),
                    "description": mod.get("description", ""),
                    "channels": channels,
                }

            if mod_class == "masterInModule":
                sensor = mod.find("u:optionRoomTemperatureSensor", ns)
                if sensor is not None and sensor.get("onModule") == "enabled":
                    # named after the unit's first key, which names the room
                    first = channels[min(channels)] if channels else ""
                    sensor_units[mod_idx] = first or mod.get("name") or f"Taster {mod_idx}"

        # Pass 2: pair each OutModule cover with the InModule channels of its name
        covers: list[tuple[tuple[int, int], str]] = []
        for (mod_class, mod_idx), info in self.module_info.items():
            if mod_class != "masterOutModule" or "Motor" not in info["description"]:
                continue
            ch_names = info.get("channels", {})
            for pair in range(4):
                up_name = ch_names.get(pair * 2, "")
                if not up_name:
                    continue
                cover_base = up_name.lower()
                if cover_base.endswith(" auf"):
                    cover_base = cover_base[: -4]
                covers.append(((mod_idx, pair), cover_base))
        pairs = _pair_covers(covers, list(raw_in))
        in_map: dict[Any, Any] = {}
        cover_inputs: dict[tuple[int, int], dict[str, tuple[int, int]]] = {}
        for cover_key, cover_base in covers:
            if cover_key not in pairs:
                _LOGGER.debug("Cover '%s': no InModule match", cover_base)
                continue
            best_base, best_score = pairs[cover_key]
            cover_inputs[cover_key] = raw_in[best_base]
            # by name for the diagnostics; of two covers with one name the paired one
            in_map.setdefault(cover_base, raw_in[best_base])
            _LOGGER.debug(
                "Cover '%s' → InModule '%s' (%.2f)",
                cover_base, best_base, best_score,
            )

        self.cover_input_channels = cover_inputs
        self.input_channel_map = in_map

        # Pass 3: Motor G2 blind modules (masterBlindModule, firmware >= 1.5.1.0).
        # Separate request: older firmware faults on the unknown module class,
        # and installations without G2 hardware answer noxnetError 801.
        # As in the passes below, only an answer of the master means "not
        # there". A timeout fails the setup, which Home Assistant then
        # retries; the entities would otherwise be missing until a reload.
        try:
            blind_root = ET.fromstring(await self.client.get_blind_identity())
            for mod in blind_root.findall(".//u:module", ns):
                if mod.get("class") != "masterBlindModule":
                    continue
                if mod.find("u:noxnetError", ns) is not None:
                    continue  # 801 Module not found — no G2 modules installed
                mod_idx = int(mod.get("index", -1))
                if mod_idx < 0:
                    continue
                channels = {
                    int(cast(str, ch.get("index"))): cast(str, ch.get("name"))
                    for ch in mod.findall("u:channel", ns)
                    if ch.get("name")
                }
                if channels:
                    self.blind_modules[mod_idx] = {
                        "name": mod.get("name", ""),
                        "channels": channels,
                    }
        except InnoxelAuthError:
            raise
        except Exception as exc:
            if is_no_answer(exc):
                raise
            _LOGGER.debug("Blind module discovery skipped: %s", exc)

        # Pass 4: room climate modules via getState (getIdentity returns HTTP 500 on this firmware)
        try:
            rc_data = await self.client.get_room_climate_state(list(range(9)), discovery=True)
            for idx in rc_data:
                self.room_climate_modules[idx] = f"Raumklima {idx + 1}"
        except InnoxelAuthError:
            raise
        except Exception as exc:
            if is_no_answer(exc):
                raise
            _LOGGER.warning("RoomClimate discovery failed: %s", exc)

        # Pass 5: room sensors of the push-button units. Only those the master
        # answers with a calibration are kept (older firmware does not know it).
        if sensor_units:
            try:
                answered = await self.client.get_room_sensor_state(sorted(sensor_units))
                self.room_sensor_modules = {idx: sensor_units[idx] for idx in sorted(answered)}
            except InnoxelAuthError:
                raise
            except Exception as exc:
                if is_no_answer(exc):
                    raise
                _LOGGER.debug("Room sensor discovery skipped: %s", exc)

        _LOGGER.debug(
            "Identity loaded: %d modules, %d timeswitches, %d covers matched, %d roomclimate, %d blind",
            len(self.module_info), len(self.time_switch_modules), len(in_map),
            len(self.room_climate_modules), len(self.blind_modules),
        )

    @staticmethod
    def _parse_state(xml: str) -> dict[Any, Any]:
        root = ET.fromstring(xml)
        ns = {"u": SOAP_NS}
        state: dict[Any, Any] = {}
        boot_el = root.find(".//u:bootId", ns)
        if boot_el is not None and boot_el.text:
            state["boot_id"] = boot_el.text.strip()
        for mod in root.findall(".//u:module", ns):
            key = (mod.get("class"), int(cast(str, mod.get("index"))))
            channels: dict[Any, Any] = {}
            for ch in mod.findall("u:channel", ns):
                out = ch.get("outState")
                if out is not None:
                    channels[int(cast(str, ch.get("index")))] = out
                    continue
                pos = ch.get("relativePosition")
                if pos is not None:
                    # Motor G2 blind channels: raw scale 0-1000, -1 = unknown
                    try:
                        channels[int(cast(str, ch.get("index")))] = {
                            "position": int(pos),
                            "tilt": int(ch.get("relativeTilt", -1)),
                        }
                    except (TypeError, ValueError):
                        pass
            state[key] = {"module_state": mod.get("state"), "channels": channels}
        return state


class InnoxelSlowCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Slow poll: weather station, time switches, room climate, diagnostics.

    Runs on its own interval (SLOW_SCAN_INTERVAL) so that the room climate
    round trips and the diagnostics call never delay the one-second state
    poll. It reads the module lists from the fast coordinator, but never
    waits for it.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: InnoxelSoapClient,
        fast: InnoxelCoordinator,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} slow",
            update_interval=timedelta(seconds=SLOW_SCAN_INTERVAL),
        )
        self.client = client
        self._fast = fast
        self._cached_devicestatus: dict[Any, Any] = {}
        # time.monotonic() of the last successful getDeviceStateList read;
        # None until the first one succeeds
        self.device_status_updated: float | None = None
        self._device_status_failing = False

    @property
    def device_info(self) -> DeviceInfo:
        return self._fast.device_info

    @property
    def device_data(self) -> dict[Any, Any]:
        return self._fast.device_data

    @property
    def device_status_available(self) -> bool:
        """False when the diagnostics payload is missing or stale.

        Entities fed from getDeviceStateList report this as their
        availability, so stale voltages and temperatures are not shown as
        current values while the rest of the integration keeps working.
        """
        if self.device_status_updated is None:
            return False
        return time.monotonic() - self.device_status_updated < DEVICE_STATUS_STALE_AFTER

    async def _async_update_data(self) -> dict[Any, Any]:
        try:
            weather = self._parse_weather_state(await self.client.get_weather_state())
            timeswitch = self._parse_time_switch_state(
                await self.client.get_time_switch_state()
            )
            roomclimate: dict[Any, Any] = {}
            if self._fast.room_climate_modules:
                roomclimate = await self.client.get_room_climate_state(
                    list(self._fast.room_climate_modules)
                )
            roomsensors: dict[Any, Any] = {}
            if self._fast.room_sensor_modules:
                roomsensors = await self.client.get_room_sensor_state(
                    list(self._fast.room_sensor_modules)
                )
        except InnoxelAuthError as exc:
            raise _auth_failed(exc) from exc
        except InnoxelClientClosed:
            # close() landed while this cycle was running: the entry is
            # unloading (options change, re-authentication, bootId change).
            # Not an error - keep the previous data and let the unload finish.
            return self.data
        except Exception as exc:
            raise UpdateFailed(
                f"Innoxel slow update failed: {exc}",
                translation_domain=DOMAIN,
                translation_key="slow_update_failed",
                translation_placeholders={"error": str(exc)},
            ) from exc

        try:
            self._cached_devicestatus = self._parse_device_status(
                await self.client.get_device_state()
            )
            self.device_status_updated = time.monotonic()
            if self._device_status_failing:
                self._device_status_failing = False
                _LOGGER.info("Device status update recovered")
        except InnoxelAuthError as exc:
            raise _auth_failed(exc) from exc
        except InnoxelClientClosed:
            # Entry is unloading (see above): keep the previous data
            return self.data
        except Exception as exc:
            # Diagnostics are non-essential — never fail the whole update.
            # The last payload is kept; the entities fed from it go
            # unavailable once it is older than DEVICE_STATUS_STALE_AFTER.
            if not self._device_status_failing:
                self._device_status_failing = True
                _LOGGER.warning("Device status update failed: %s", exc)
            else:
                _LOGGER.debug("Device status update still failing: %s", exc)

        return {
            "weather": weather,
            "timeswitch": timeswitch,
            "roomclimate": roomclimate,
            "roomsensors": roomsensors,
            "devicestatus": self._cached_devicestatus,
        }

    @staticmethod
    def _parse_weather_state(xml: str) -> dict[Any, Any]:
        root = ET.fromstring(xml)
        ns = {"u": SOAP_NS}
        weather: dict[Any, Any] = {}
        mod = root.find(".//u:module[@class='masterWeatherModule']", ns)
        if mod is None:
            return weather

        for key, elem_name in (
            ("temperature_air",  "temperatureAir"),
            ("temperature_felt", "temperatureAirFelt"),
            ("wind_ms",          "windSpeed"),
            ("sun_east",         "sunBrightnessEast"),
            ("sun_south",        "sunBrightnessSouth"),
            ("sun_west",         "sunBrightnessWest"),
        ):
            el = mod.find(f"u:{elem_name}", ns)
            if el is not None:
                try:
                    weather[key] = float(cast(str, el.get("value")))
                except (TypeError, ValueError):
                    pass


        el = mod.find("u:sunTwilight", ns)
        if el is not None:
            try:
                weather["twilight_lux"] = float(cast(str, el.get("value")))
            except (TypeError, ValueError):
                pass
            weather["civil_twilight"] = el.get("isCivilTwilight", "").lower() in ("yes", "true")

        el = mod.find("u:precipitation", ns)
        if el is not None:
            raw = (el.get("value") or "").strip().lower()
            # Only "dry" has ever been observed live; the wet-side value was
            # never captured. Treat anything else as rain and expose the raw
            # value as a sensor attribute so the real wet-side value shows
            # up the next time it rains.
            weather["rain"] = raw not in ("", "dry")
            weather["rain_raw"] = raw

        # Health flags. These are ATTRIBUTES of the module element, not
        # child elements: the Master delivers
        #   <module class="masterWeatherModule" state="undefined"
        #           possibleAddressConflict="no" missingParameters="no"
        #           lonley="no">            (the typo is the firmware's)
        # Until 2026-08-14 this looked for a child <state> holding an
        # <error>, which the Master never sends - so sensor_error stayed
        # unset, the entity read "unknown" forever, and every consumer
        # testing for 'on' showed a permanent, meaningless OK.
        conflict = (mod.get("possibleAddressConflict") or "").lower()
        missing = (mod.get("missingParameters") or "").lower()
        lonely = (mod.get("lonley") or "").lower()
        mod_state = (mod.get("state") or "").lower()
        weather["sensor_error"] = (
            conflict == "yes"
            or missing == "yes"
            or lonely == "yes"
            or mod_state == "notconnected"
        )
        # Raw values as attributes: if the tile ever turns red, this says
        # which of the four flags did it.
        weather["module_state"] = mod.get("state")
        weather["address_conflict"] = mod.get("possibleAddressConflict")
        weather["missing_parameters"] = mod.get("missingParameters")
        weather["lonely"] = mod.get("lonley")
        # ⚠️ state="undefined" is deliberately NOT treated as a fault.
        # Measured 2026-08-14 across every module class: actuator and
        # input modules report "ready" (44x) or "notConnected" (111x),
        # and the weather module is the only one ever reporting
        # "undefined" - while delivering perfectly plausible readings.
        # It is a quirk of this module class, not a defect. Counting it
        # would pin the tile to red permanently, which is exactly as
        # useless as the permanent green it replaces.

        return weather

    @staticmethod
    def _parse_device_status(xml: str) -> dict[Any, Any]:
        root = ET.fromstring(xml)
        ns = {"u": SOAP_NS}
        resp = root.find(".//u:getDeviceStateResponse", ns)
        if resp is None:
            return {}
        status: dict[Any, Any] = {}

        for key, elem_name in (
            ("voltage_main",      "baseVoltageMain"),
            ("voltage_cpu",       "baseVoltageCPU"),
            ("voltage_backup",    "baseVoltageBackup"),
            ("voltage_keymatrix", "baseVoltageKeyMatrix"),
            ("temp_cpu_base",     "baseTemperatureCPU"),
            ("temp_cpu_host",     "hostTemperatureCPU"),
        ):
            el = resp.find(f"u:{elem_name}", ns)
            if el is not None and el.text:
                try:
                    status[key] = float(el.text)
                except ValueError:
                    pass

        for key, elem_name in (
            ("supply_can1",     "baseSupplyStateCAN1"),
            ("supply_can2",     "baseSupplyStateCAN2"),
            ("supply_com1_int", "baseSupplyStateCom1Internal"),
            ("supply_com2_int", "baseSupplyStateCom2Internal"),
            ("supply_com3_int", "baseSupplyStateCom3Internal"),
            ("supply_com3_ext", "baseSupplyStateCom3External"),
        ):
            el = resp.find(f"u:{elem_name}", ns)
            if el is not None and el.text:
                status[key] = el.text.strip()

        el = resp.find("u:statisticsTotalRunTime", ns)
        if el is not None and el.text:
            # Format "D:hh:mm:ss.ffffff", e.g. "45:22:18:57.7340000"
            try:
                d, h, m, s = el.text.strip().split(":")
                status["uptime_days"] = round(
                    int(d) + int(h) / 24 + int(m) / 1440 + float(s) / 86400, 2
                )
            except ValueError:
                pass

        el = resp.find("u:statisticsSerialRx", ns)
        if el is not None and el.text:
            # e.g. "46441376, Errors 0, CRC Errors 0, Violations 0"
            match = re.search(
                r"Errors (\d+), CRC Errors (\d+), Violations (\d+)", el.text
            )
            if match:
                errors, crc, violations = (int(g) for g in match.groups())
                status["serial_errors"] = errors + crc + violations
                status["serial_errors_detail"] = {
                    "errors": errors,
                    "crc_errors": crc,
                    "violations": violations,
                }

        return status

    @staticmethod
    def _parse_time_switch_state(xml: str) -> dict[Any, Any]:
        root = ET.fromstring(xml)
        ns = {"u": SOAP_NS}
        ts: dict[Any, Any] = {}
        for mod in root.findall(".//u:module", ns):
            if mod.get("class") != "masterTimeSwitchModule":
                continue
            try:
                idx = int(mod.get("index", -1))
            except (TypeError, ValueError):
                continue
            state_el = mod.find("u:state", ns)
            if state_el is not None:
                ts[idx] = state_el.get("operatingState", "disabled")
        return ts
