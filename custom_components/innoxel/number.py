from __future__ import annotations

import asyncio
from typing import Any

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import InnoxelSlowCoordinator
from .errors import command_errors
from .soap_client import ROOM_SENSOR_CALIBRATION_MAX, ROOM_SENSOR_CALIBRATION_MIN, InnoxelSoapClient
from .const import (
    CONF_ENABLE_COOLING,
    DOMAIN,
    RC_FIELD_ABSENCE_COOLING,
    RC_FIELD_ABSENCE_HEATING,
    RC_FIELD_NIGHT_COOLING,
    RC_FIELD_NIGHT_HEATING,
    RC_FIELD_SET_COOLING,
)

# No limit, as before: the SOAP client queues the requests on its own worker
# threads, and a calibration that takes several attempts does not hold up the
# other numbers.
PARALLEL_UPDATES = 0

# (data key, SOAP field, cooling-only); names: entity.number.room_climate_<data key> in the translations
_SETPOINTS = [
    ("night_setback_heating", RC_FIELD_NIGHT_HEATING, False),
    ("absence_setback_heating", RC_FIELD_ABSENCE_HEATING, False),
    ("set_temp_cooling", RC_FIELD_SET_COOLING, True),
    ("night_setback_cooling", RC_FIELD_NIGHT_COOLING, True),
    ("absence_setback_cooling", RC_FIELD_ABSENCE_COOLING, True),
]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    data = entry.runtime_data
    coordinator = data["coordinator"]  # identity: which room climate modules exist
    slow = data["slow_coordinator"]  # room climate data
    client = data["client"]
    cooling = entry.options.get(
        CONF_ENABLE_COOLING, entry.data.get(CONF_ENABLE_COOLING, False)
    )
    entities: list[NumberEntity] = [
        InnoxelRoomClimateSetpoint(slow, client, entry.entry_id, idx, name, spec)
        for idx, name in sorted(coordinator.room_climate_modules.items())
        for spec in _SETPOINTS
        if cooling or not spec[2]
    ]
    entities += [
        InnoxelRoomSensorCalibration(slow, client, entry.entry_id, idx, name)
        for idx, name in sorted(coordinator.room_sensor_modules.items())
    ]
    async_add_entities(entities)


class InnoxelRoomClimateSetpoint(CoordinatorEntity[InnoxelSlowCoordinator], NumberEntity):
    """One writable thermostat temperature (night/absence setback, cooling setpoints)."""

    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = 5.0
    _attr_native_max_value = 28.0
    _attr_native_step = 0.5
    _attr_mode = NumberMode.BOX
    _attr_entity_category = EntityCategory.CONFIG
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: InnoxelSlowCoordinator,
        client: InnoxelSoapClient,
        entry_id: str,
        idx: int,
        room_name: str,
        spec: tuple[str, str, bool],
    ) -> None:
        super().__init__(coordinator)
        data_key, soap_field, _ = spec
        self._attr_device_info = coordinator.device_info
        self._idx = idx
        self._client = client
        self._data_key = data_key
        self._soap_field = soap_field
        self._attr_translation_key = f"room_climate_{data_key}"
        self._attr_translation_placeholders = {"number": str(idx + 1)}
        self._attr_unique_id = f"innoxel_{entry_id}_rc_{idx}_{data_key}"

    @property
    def native_value(self) -> float | None:
        rc = (self.coordinator.data or {}).get("roomclimate", {})
        value: float | None = rc.get(self._idx, {}).get(self._data_key)
        return value

    async def async_set_native_value(self, value: float) -> None:
        with command_errors(self):
            await self._client.set_room_climate_value(self._idx, self._soap_field, value)
        await self.coordinator.async_request_refresh()


# Seconds between writing a calibration and reading it back.
CALIBRATION_SETTLE_SECONDS = 4
# How often a calibration is written until the unit shows the wanted value.
CALIBRATION_ATTEMPTS = 6


class InnoxelRoomSensorCalibration(CoordinatorEntity[InnoxelSlowCoordinator], NumberEntity):
    """Calibration of the room temperature sensor in a push-button unit.

    The value is added to what the sensor measures: -3.0 makes the unit show
    three kelvin less. It is stored in the unit itself, as when it is set in
    the master's web app (list of bus devices, In modules, sensor calibration).
    """

    _attr_native_unit_of_measurement = "K"
    _attr_native_min_value = ROOM_SENSOR_CALIBRATION_MIN
    _attr_native_max_value = ROOM_SENSOR_CALIBRATION_MAX
    _attr_native_step = 0.1
    _attr_mode = NumberMode.BOX
    _attr_entity_category = EntityCategory.CONFIG
    _attr_has_entity_name = True
    _attr_translation_key = "room_sensor_calibration"

    def __init__(
        self,
        coordinator: InnoxelSlowCoordinator,
        client: InnoxelSoapClient,
        entry_id: str,
        idx: int,
        room_name: str,
    ) -> None:
        super().__init__(coordinator)
        self._attr_device_info = coordinator.device_info
        self._idx = idx
        self._client = client
        # the unit is named after its first key in the Innoxel configuration
        self._attr_translation_placeholders = {"unit": room_name}
        self._attr_unique_id = f"innoxel_{entry_id}_in_{idx}_room_temperature_calibration"

    def _sensor(self) -> dict[str, Any]:
        sensor: dict[str, Any] = (self.coordinator.data or {}).get("roomsensors", {}).get(self._idx, {})
        return sensor

    @property
    def available(self) -> bool:
        return super().available and "calibration" in self._sensor()

    @property
    def native_value(self) -> float | None:
        return self._sensor().get("calibration")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """What the sensor shows with this calibration, and which unit it is."""
        return {"temperature": self._sensor().get("temperature"), "module": self._idx}

    async def async_set_native_value(self, value: float) -> None:
        """Write the calibration and correct it until the unit shows it.

        The master acknowledges every request, but a unit often lands 0.1 K
        beside the value asked for or ignores a change of 0.1 K. So the value
        is read back and the remaining difference asked for again, a few times.
        """
        wanted = round(value, 1)
        ask = wanted
        stored = None
        for _ in range(CALIBRATION_ATTEMPTS):
            with command_errors(self):
                await self._client.set_room_sensor_calibration(self._idx, ask)
                # the unit takes a moment to store the value and measure with it
                await asyncio.sleep(CALIBRATION_SETTLE_SECONDS)
                stored = (await self._client.get_room_sensor_state([self._idx])).get(self._idx, {}).get("calibration")
            if stored is None or abs(stored - wanted) <= 0.05:
                break
            ask = round(ask + wanted - stored, 1)
            if not ROOM_SENSOR_CALIBRATION_MIN <= ask <= ROOM_SENSOR_CALIBRATION_MAX:
                break
        await self.coordinator.async_request_refresh()
        if stored is not None and abs(stored - wanted) <= 0.05:
            return
        raise HomeAssistantError(
            f"The push-button unit did not keep the calibration: it shows {stored} K instead of {wanted} K. "
            f"Units do not go below {ROOM_SENSOR_CALIBRATION_MIN:.0f} K. If no value is kept at all, Innoxel names "
            "a wrong push-button type in the Setup configuration as the cause; also check that the Home Assistant "
            "login on the master may change settings.",
            translation_domain=DOMAIN,
            translation_key="calibration_not_kept",
            translation_placeholders={
                "stored": str(stored),
                "wanted": str(wanted),
                "minimum": f"{ROOM_SENSOR_CALIBRATION_MIN:.0f}",
            },
        )

