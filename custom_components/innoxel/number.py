from __future__ import annotations

import asyncio

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .soap_client import ROOM_SENSOR_CALIBRATION_MAX, ROOM_SENSOR_CALIBRATION_MIN
from .const import (
    CONF_ENABLE_COOLING,
    DOMAIN,
    RC_FIELD_ABSENCE_COOLING,
    RC_FIELD_ABSENCE_HEATING,
    RC_FIELD_NIGHT_COOLING,
    RC_FIELD_NIGHT_HEATING,
    RC_FIELD_SET_COOLING,
)

# (data key, SOAP field, name suffix, cooling-only)
_SETPOINTS = [
    ("night_setback_heating", RC_FIELD_NIGHT_HEATING, "Nachtabsenkung", False),
    ("absence_setback_heating", RC_FIELD_ABSENCE_HEATING, "Abwesenheit", False),
    ("set_temp_cooling", RC_FIELD_SET_COOLING, "Sollwert Kühlen", True),
    ("night_setback_cooling", RC_FIELD_NIGHT_COOLING, "Nachtabsenkung Kühlen", True),
    ("absence_setback_cooling", RC_FIELD_ABSENCE_COOLING, "Abwesenheit Kühlen", True),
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
    entities = [
        InnoxelRoomClimateSetpoint(slow, client, entry.entry_id, idx, name, spec)
        for idx, name in sorted(coordinator.room_climate_modules.items())
        for spec in _SETPOINTS
        if cooling or not spec[3]
    ]
    entities += [
        InnoxelRoomSensorCalibration(slow, client, entry.entry_id, idx, name)
        for idx, name in sorted(coordinator.room_sensor_modules.items())
    ]
    async_add_entities(entities)


class InnoxelRoomClimateSetpoint(CoordinatorEntity, NumberEntity):
    """One writable thermostat temperature (night/absence setback, cooling setpoints)."""

    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = 5.0
    _attr_native_max_value = 28.0
    _attr_native_step = 0.5
    _attr_mode = NumberMode.BOX
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, client, entry_id, idx, room_name, spec):
        super().__init__(coordinator)
        data_key, soap_field, name_suffix, _ = spec
        self._attr_device_info = coordinator.device_info
        self._idx = idx
        self._client = client
        self._data_key = data_key
        self._soap_field = soap_field
        self._attr_name = f"{room_name} {name_suffix}"
        self._attr_unique_id = f"innoxel_{entry_id}_rc_{idx}_{data_key}"

    @property
    def native_value(self) -> float | None:
        rc = (self.coordinator.data or {}).get("roomclimate", {})
        return rc.get(self._idx, {}).get(self._data_key)

    async def async_set_native_value(self, value: float) -> None:
        await self._client.set_room_climate_value(self._idx, self._soap_field, value)
        await self.coordinator.async_request_refresh()


# Seconds between writing a calibration and reading it back.
CALIBRATION_SETTLE_SECONDS = 4


class InnoxelRoomSensorCalibration(CoordinatorEntity, NumberEntity):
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
    _attr_icon = "mdi:thermometer-check"

    def __init__(self, coordinator, client, entry_id, idx, room_name):
        super().__init__(coordinator)
        self._attr_device_info = coordinator.device_info
        self._idx = idx
        self._client = client
        self._attr_name = f"{room_name} Fühler-Kalibrierung"
        self._attr_unique_id = f"innoxel_{entry_id}_in_{idx}_room_temperature_calibration"

    def _sensor(self) -> dict:
        return (self.coordinator.data or {}).get("roomsensors", {}).get(self._idx, {})

    @property
    def available(self) -> bool:
        return super().available and "calibration" in self._sensor()

    @property
    def native_value(self) -> float | None:
        return self._sensor().get("calibration")

    @property
    def extra_state_attributes(self) -> dict:
        """What the sensor shows with this calibration, and which unit it is."""
        return {"temperature": self._sensor().get("temperature"), "module": self._idx}

    async def async_set_native_value(self, value: float) -> None:
        wanted = round(value, 1)
        await self._client.set_room_sensor_calibration(self._idx, wanted)
        # the unit takes a moment to store the value and measure with it
        await asyncio.sleep(CALIBRATION_SETTLE_SECONDS)
        stored = (await self._client.get_room_sensor_state([self._idx])).get(self._idx, {}).get("calibration")
        await self.coordinator.async_request_refresh()
        if stored is None or abs(stored - wanted) > 0.05:
            # The master acknowledges the request and the unit then keeps its
            # old value: Innoxel names a wrong push-button type in the Setup
            # configuration as the cause; a login without the right to
            # calibrate looks the same.
            raise HomeAssistantError(
                f"The push-button unit did not keep the calibration: it shows {stored} K instead of {wanted} K. "
                "Innoxel names a wrong push-button type in the Setup configuration as the cause of a value that "
                "jumps back; also check that the Home Assistant login on the master may change settings."
            )

