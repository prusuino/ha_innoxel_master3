from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfElectricPotential, UnitOfSpeed, UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN

# Read-only platform: the coordinators poll, the entities only read their data.
PARALLEL_UPDATES = 0

_WEATHER_SENSORS = [
    # (data_key, unique_id_suffix, device_class, unit)
    # names and icons: entity.sensor.weather_<unique_id_suffix> in the translations and in icons.json
    ("temperature_air",  "temperature",       SensorDeviceClass.TEMPERATURE,   UnitOfTemperature.CELSIUS),
    ("temperature_felt", "temperature_felt",  SensorDeviceClass.TEMPERATURE,   UnitOfTemperature.CELSIUS),
    # SOAP reports windSpeed in m/s (unit attribute in XML); HA converts the displayed state to km/h
    ("wind_ms",          "wind_ms",           SensorDeviceClass.WIND_SPEED,    UnitOfSpeed.METERS_PER_SECOND),
    ("sun_east",         "sun_east",          SensorDeviceClass.ILLUMINANCE,   "lx"),
    ("sun_south",        "sun_south",         SensorDeviceClass.ILLUMINANCE,   "lx"),
    ("sun_west",         "sun_west",          SensorDeviceClass.ILLUMINANCE,   "lx"),
    ("twilight_lux",     "twilight",          SensorDeviceClass.ILLUMINANCE,   "lx"),
]

_DEVICE_SENSORS = [
    # (data_key, device_class, unit, display_precision)
    # names and icons: entity.sensor.diag_<data_key> in the translations and in icons.json
    # Without an explicit suggested_display_precision, HA's device-class
    # defaults round voltages/durations to whole numbers in the UI (3 V
    # instead of 3.12 V) even though the state carries full precision.
    ("voltage_main",      SensorDeviceClass.VOLTAGE,     UnitOfElectricPotential.VOLT, 2),
    ("voltage_cpu",       SensorDeviceClass.VOLTAGE,     UnitOfElectricPotential.VOLT, 2),
    ("voltage_backup",    SensorDeviceClass.VOLTAGE,     UnitOfElectricPotential.VOLT, 2),
    ("voltage_keymatrix", SensorDeviceClass.VOLTAGE,     UnitOfElectricPotential.VOLT, 2),
    ("temp_cpu_base",     SensorDeviceClass.TEMPERATURE, UnitOfTemperature.CELSIUS,    1),
    ("temp_cpu_host",     SensorDeviceClass.TEMPERATURE, UnitOfTemperature.CELSIUS,    1),
    ("uptime_days",       SensorDeviceClass.DURATION,    UnitOfTime.DAYS,              1),
    ("serial_errors",     None,                          None,                         0),
]

# Internal readings of the master's electronics that hardly anyone watches:
# not enabled on a new installation. Entities that exist already stay enabled.
_DISABLED_BY_DEFAULT = {"voltage_cpu", "voltage_keymatrix", "temp_cpu_base", "temp_cpu_host"}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    data = entry.runtime_data
    coordinator = data["coordinator"]  # identity: which room climate modules exist
    slow = data["slow_coordinator"]  # data source of every sensor in this platform
    entities: list = [
        InnoxelWeatherSensor(slow, entry.entry_id, *row)
        for row in _WEATHER_SENSORS
    ]
    for idx, name in sorted(coordinator.room_climate_modules.items()):
        entities.append(InnoxelRoomClimateSensor(slow, entry.entry_id, idx, name, "actual_temp"))
        entities.append(InnoxelRoomClimateSensor(slow, entry.entry_id, idx, name, "set_temp"))
    entities.extend(
        InnoxelDeviceSensor(slow, entry.entry_id, *row)
        for row in _DEVICE_SENSORS
    )
    entities.append(InnoxelDeviceIdentitySensor(slow, entry.entry_id))
    async_add_entities(entities)


class InnoxelWeatherSensor(CoordinatorEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_has_entity_name = True

    def __init__(self, coordinator, entry_id, data_key, unique_suffix,
                 device_class, unit):
        super().__init__(coordinator)
        self._attr_device_info = coordinator.device_info
        self._data_key = data_key
        self._attr_translation_key = f"weather_{unique_suffix}"
        self._attr_unique_id = f"innoxel_{entry_id}_weather_{unique_suffix}"
        self._attr_device_class = device_class
        self._attr_native_unit_of_measurement = unit

    @property
    def native_value(self):
        weather = (self.coordinator.data or {}).get("weather", {})
        return weather.get(self._data_key)


class InnoxelDeviceSensor(CoordinatorEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_has_entity_name = True

    def __init__(self, coordinator, entry_id, data_key, device_class, unit, precision):
        super().__init__(coordinator)
        self._attr_device_info = coordinator.device_info
        self._data_key = data_key
        self._attr_translation_key = f"diag_{data_key}"
        self._attr_unique_id = f"innoxel_{entry_id}_diag_{data_key}"
        self._attr_device_class = device_class
        self._attr_native_unit_of_measurement = unit
        self._attr_suggested_display_precision = precision
        self._attr_entity_registry_enabled_default = data_key not in _DISABLED_BY_DEFAULT

    @property
    def available(self) -> bool:
        # Unavailable instead of stale values when getDeviceStateList keeps failing
        return super().available and self.coordinator.device_status_available

    @property
    def native_value(self):
        status = (self.coordinator.data or {}).get("devicestatus", {})
        return status.get(self._data_key)

    @property
    def extra_state_attributes(self):
        if self._data_key != "serial_errors":
            return None
        status = (self.coordinator.data or {}).get("devicestatus", {})
        return status.get("serial_errors_detail")


class InnoxelDeviceIdentitySensor(CoordinatorEntity, SensorEntity):
    """Static identity data from getDeviceIdentityList (state = location name)."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_has_entity_name = True
    _attr_translation_key = "diag_device_identity"

    def __init__(self, coordinator, entry_id):
        super().__init__(coordinator)
        self._attr_device_info = coordinator.device_info
        self._attr_unique_id = f"innoxel_{entry_id}_diag_device_identity"

    @property
    def native_value(self):
        d = self.coordinator.device_data
        return d.get("location") or d.get("model")

    @property
    def extra_state_attributes(self):
        d = self.coordinator.device_data
        return {
            "modell": d.get("model"),
            "hersteller": d.get("manufacturer"),
            "mac": d.get("mac"),
            "uuid": (d.get("uuid") or "").removeprefix("uuid:") or None,
            "standort": d.get("location"),
            "installation": d.get("location_details"),
            "firmware": d.get("sw_version"),
            "hardware": d.get("hw_version"),
        }


class InnoxelRoomClimateSensor(CoordinatorEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_has_entity_name = True

    def __init__(self, coordinator, entry_id, idx, room_name, data_key):
        super().__init__(coordinator)
        self._attr_device_info = coordinator.device_info
        self._idx = idx
        self._data_key = data_key
        # names and icons: entity.sensor.room_climate_<data_key> in the translations and in icons.json
        self._attr_translation_key = f"room_climate_{data_key}"
        self._attr_translation_placeholders = {"number": str(idx + 1)}
        self._attr_unique_id = f"innoxel_{entry_id}_rc_{idx}_{data_key}"

    @property
    def native_value(self):
        rc = (self.coordinator.data or {}).get("roomclimate", {})
        return rc.get(self._idx, {}).get(self._data_key)
