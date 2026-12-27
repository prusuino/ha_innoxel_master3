from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import InnoxelSlowCoordinator
from .const import DOMAIN
from .errors import command_errors
from .soap_client import InnoxelSoapClient

# Home Assistant 2026.11 moved the climate temperatures to ``native_*``
# properties (the core converts them into the user's unit system) and
# deprecates the old names for 2027.11. Older releases only know the old
# names, so the entity declares whichever set the running core expects.
_NATIVE_TEMPERATURES = hasattr(ClimateEntity, "native_current_temperature")

# No limit, as before: the SOAP client queues the requests on its own worker threads.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    data = entry.runtime_data
    coordinator = data["coordinator"]  # identity: which room climate modules exist
    slow = data["slow_coordinator"]  # room climate data
    client = data["client"]
    entities = [
        InnoxelRoomClimate(slow, client, entry.entry_id, idx, name)
        for idx, name in sorted(coordinator.room_climate_modules.items())
    ]
    async_add_entities(entities)


class InnoxelRoomClimate(CoordinatorEntity[InnoxelSlowCoordinator], ClimateEntity):
    _attr_hvac_modes = [HVACMode.HEAT]
    _attr_hvac_mode = HVACMode.HEAT
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE
    if _NATIVE_TEMPERATURES:
        _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    else:
        _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_min_temp = 5.0
    _attr_max_temp = 28.0
    _attr_target_temperature_step = 0.5
    _attr_has_entity_name = True
    _attr_translation_key = "room_climate"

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
        self._attr_translation_placeholders = {"number": str(idx + 1)}
        self._attr_unique_id = f"innoxel_{entry_id}_rc_{idx}_climate"

    def _rc(self) -> dict[str, Any]:
        climate: dict[str, Any] = (self.coordinator.data or {}).get("roomclimate", {}).get(self._idx, {})
        return climate

    def _current_temperature(self) -> float | None:
        return self._rc().get("actual_temp")

    def _target_temperature(self) -> float | None:
        return self._rc().get("set_temp")

    if _NATIVE_TEMPERATURES:
        native_current_temperature = property(_current_temperature)
        native_target_temperature = property(_target_temperature)
    else:
        current_temperature = property(_current_temperature)
        target_temperature = property(_target_temperature)

    @property
    def hvac_action(self) -> HVACAction:
        # ``operatingState`` is the room controller's *mode* (heating or
        # cooling season), not whether energy is flowing right now: on a
        # Master 3 it reads "heating" all winter long, even with the valve
        # closed. The valve state is the actual demand, so it decides;
        # the operating state only selects heating vs. cooling.
        rc = self._rc()
        valve_open = rc.get("valve_open")
        if valve_open is None:
            # Firmware without valve state: the operating state is all we have.
            operating = (rc.get("operating_state") or "").lower()
            if operating == "heating":
                return HVACAction.HEATING
            if operating == "cooling":
                return HVACAction.COOLING
            return HVACAction.IDLE
        if not valve_open:
            return HVACAction.IDLE
        operating = (rc.get("operating_state") or "").lower()
        if operating == "cooling":
            return HVACAction.COOLING
        return HVACAction.HEATING

    async def async_set_temperature(self, **kwargs: Any) -> None:
        temp = kwargs.get("temperature")
        if temp is None:
            return
        with command_errors(self):
            await self._client.set_room_climate_temperature(self._idx, temp)
        await self.coordinator.async_request_refresh()
