from __future__ import annotations
import logging
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import InnoxelCoordinator, InnoxelSlowCoordinator
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# Read-only platform: the coordinators poll, the entities only read their data.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    data = entry.runtime_data
    coordinator = data["coordinator"]  # fast: output module state
    slow = data["slow_coordinator"]  # weather, room climate, diagnostics

    entities: list[BinarySensorEntity] = []
    for (mod_class, mod_index), info in coordinator.module_info.items():
        if mod_class != "masterOutModule":
            continue
        desc = info.get("description", "")
        # "In 8 / Out 8" modules: their out channels are LED/status
        # indicators, never loads - expose them as read-only binary
        # sensors instead of switches (any module index).
        in8out8 = "In 8 / Out 8" in desc
        if not in8out8:
            if mod_index < 45:
                continue
            if "Switch" in desc or "Virtuell" in desc:
                continue  # handled by switch.py
        ch_names = info.get("channels", {})
        for ch_idx, ch_name in sorted(ch_names.items()):
            if not ch_name.strip():
                continue
            display_name = f"[o{mod_index:02d}-{ch_idx}] {ch_name}"
            entities.append(
                InnoxelBinarySensor(
                    coordinator,
                    entry.entry_id,
                    mod_index,
                    ch_idx,
                    display_name,
                )
            )

    # Room climate valve and alarm sensors
    for idx, name in sorted(coordinator.room_climate_modules.items()):
        entities.append(InnoxelRoomClimateValve(slow, entry.entry_id, idx, name))
        entities.append(InnoxelRoomClimateAlarm(slow, entry.entry_id, idx, name))

    # Weather binary sensors
    weather_entities: list[BinarySensorEntity] = [
        # names and icons: entity.binary_sensor.weather_<key> in the translations and in icons.json
        InnoxelWeatherBinarySensor(slow, entry.entry_id, "rain",           BinarySensorDeviceClass.MOISTURE),
        InnoxelWeatherBinarySensor(slow, entry.entry_id, "civil_twilight", None),
        InnoxelWeatherBinarySensor(slow, entry.entry_id, "sensor_error",   BinarySensorDeviceClass.PROBLEM),
    ]
    # Bus supply state diagnostics (on = problem, i.e. anything but "OK")
    supply_entities: list[BinarySensorEntity] = [
        # names and icons: entity.binary_sensor.<key> in the translations and in icons.json
        InnoxelSupplyBinarySensor(slow, entry.entry_id, key)
        for key in (
            "supply_can1",
            "supply_can2",
            "supply_com1_int",
            "supply_com2_int",
            "supply_com3_int",
            "supply_com3_ext",
        )
    ]
    async_add_entities(entities + weather_entities + supply_entities)


class InnoxelBinarySensor(CoordinatorEntity[InnoxelCoordinator], BinarySensorEntity):
    # the name is the channel name from the Innoxel configuration
    _attr_has_entity_name = True

    def __init__(self, coordinator: InnoxelCoordinator, entry_id: str, mod_index: int, channel: int, name: str) -> None:
        super().__init__(coordinator)
        self._attr_device_info = coordinator.device_info
        self._mod_index = mod_index
        self._channel = channel
        self._attr_name = name
        self._attr_unique_id = f"innoxel_{entry_id}_binary_{mod_index}_{channel}"

    @property
    def is_on(self) -> bool | None:
        state = self.coordinator.data or {}
        channels = state.get(("masterOutModule", self._mod_index), {}).get("channels", {})
        val = channels.get(self._channel)
        if val is None:
            return None
        return bool(val == "on")


class InnoxelRoomClimateValve(CoordinatorEntity[InnoxelSlowCoordinator], BinarySensorEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "room_climate_valve"

    def __init__(self, coordinator: InnoxelSlowCoordinator, entry_id: str, idx: int, room_name: str) -> None:
        super().__init__(coordinator)
        self._attr_device_info = coordinator.device_info
        self._idx = idx
        self._attr_translation_placeholders = {"number": str(idx + 1)}
        self._attr_unique_id = f"innoxel_{entry_id}_rc_{idx}_valve"
        self._attr_device_class = BinarySensorDeviceClass.OPENING

    @property
    def is_on(self) -> bool | None:
        rc = (self.coordinator.data or {}).get("roomclimate", {})
        valve_open: bool | None = rc.get(self._idx, {}).get("valve_open")
        return valve_open


class InnoxelRoomClimateAlarm(CoordinatorEntity[InnoxelSlowCoordinator], BinarySensorEntity):
    """Thermostat alarm state ("nothing" = OK, anything else = problem)."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_has_entity_name = True
    _attr_translation_key = "room_climate_alarm"

    def __init__(self, coordinator: InnoxelSlowCoordinator, entry_id: str, idx: int, room_name: str) -> None:
        super().__init__(coordinator)
        self._attr_device_info = coordinator.device_info
        self._idx = idx
        self._attr_translation_placeholders = {"number": str(idx + 1)}
        self._attr_unique_id = f"innoxel_{entry_id}_rc_{idx}_alarm"

    def _alarm(self) -> str | None:
        rc = (self.coordinator.data or {}).get("roomclimate", {})
        alarm: str | None = rc.get(self._idx, {}).get("alarm")
        return alarm

    @property
    def is_on(self) -> bool | None:
        alarm = self._alarm()
        if alarm is None:
            return None
        return alarm not in ("", "nothing")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"alarm_state": self._alarm()}


class InnoxelSupplyBinarySensor(CoordinatorEntity[InnoxelSlowCoordinator], BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_has_entity_name = True

    def __init__(self, coordinator: InnoxelSlowCoordinator, entry_id: str, data_key: str) -> None:
        super().__init__(coordinator)
        self._attr_device_info = coordinator.device_info
        self._data_key = data_key
        self._attr_translation_key = data_key
        self._attr_unique_id = f"innoxel_{entry_id}_diag_{data_key}"

    @property
    def available(self) -> bool:
        # Unavailable instead of stale values when getDeviceStateList keeps failing
        return super().available and self.coordinator.device_status_available

    @property
    def is_on(self) -> bool | None:
        status = (self.coordinator.data or {}).get("devicestatus", {})
        raw = status.get(self._data_key)
        if raw is None:
            return None
        return bool(raw != "OK")

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        status = (self.coordinator.data or {}).get("devicestatus", {})
        return {"raw_state": status.get(self._data_key)}


class InnoxelWeatherBinarySensor(CoordinatorEntity[InnoxelSlowCoordinator], BinarySensorEntity):
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: InnoxelSlowCoordinator,
        entry_id: str,
        key: str,
        device_class: BinarySensorDeviceClass | None,
    ) -> None:
        super().__init__(coordinator)
        self._attr_device_info = coordinator.device_info
        self._key = key
        self._attr_translation_key = f"weather_{key}"
        self._attr_unique_id = f"innoxel_{entry_id}_weather_{key}"
        self._attr_device_class = device_class

    @property
    def is_on(self) -> bool | None:
        weather = (self.coordinator.data or {}).get("weather", {})
        value: bool | None = weather.get(self._key)
        return value

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        weather = (self.coordinator.data or {}).get("weather", {})
        if self._key == "rain":
            # Raw precipitation value from the station — the wet-side value
            # has never been captured live, so this makes it visible for
            # diagnosis.
            return {"raw_value": weather.get("rain_raw")}
        if self._key == "sensor_error":
            # The four module health flags this sensor is derived from.
            # If the tile ever goes red, these say which one did it.
            return {
                "module_state": weather.get("module_state"),
                "address_conflict": weather.get("address_conflict"),
                "missing_parameters": weather.get("missing_parameters"),
                "lonely": weather.get("lonely"),
            }
        return None
