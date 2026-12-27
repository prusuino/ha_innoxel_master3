from __future__ import annotations
import asyncio
import logging
from typing import Any, cast

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import InnoxelCoordinator, InnoxelSlowCoordinator
from .const import DOMAIN
from .errors import command_errors
from .soap_client import InnoxelSoapClient

_LOGGER = logging.getLogger(__name__)

# No limit, as before: the SOAP client queues the requests on its own worker threads.
# Commands for the same output wait for one another (see InnoxelSwitch._set).
PARALLEL_UPDATES = 0

# After a toggle the state is read until the output shows the change: at most
# this many further reads, this many seconds apart.
_SETTLE_TRIES = 10
_SETTLE_STEP = 0.1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    data = entry.runtime_data
    coordinator = data["coordinator"]  # fast: output module state
    slow = data["slow_coordinator"]  # time switch states
    client = data["client"]

    entities: list[SwitchEntity] = []

    # Physical/virtual output switches (description-based, no index limit)
    for (mod_class, mod_index), info in coordinator.module_info.items():
        if mod_class != "masterOutModule":
            continue
        desc = info.get("description", "")
        if "Switch" not in desc and "Virtuell" not in desc:
            continue
        ch_names = info.get("channels", {})
        for ch_idx, ch_name in sorted(ch_names.items()):
            if not ch_name:
                continue
            entities.append(
                InnoxelSwitch(
                    coordinator, client, entry.entry_id,
                    mod_index, ch_idx, ch_name,
                )
            )

    # Timeswitch modules
    for ts_index, ts_name in coordinator.time_switch_modules.items():
        entities.append(
            InnoxelTimeSwitchSwitch(slow, client, entry.entry_id, ts_index, ts_name)
        )

    async_add_entities(entities)


class InnoxelSwitch(CoordinatorEntity[InnoxelCoordinator], SwitchEntity):
    # the name is the channel name from the Innoxel configuration
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: InnoxelCoordinator,
        client: InnoxelSoapClient,
        entry_id: str,
        mod_index: int,
        channel: int,
        ch_name: str,
    ) -> None:
        super().__init__(coordinator)
        self._attr_device_info = coordinator.device_info
        self._client = client
        self._mod_index = mod_index
        self._channel = channel
        self._attr_name = f"[o{mod_index:02d}-{channel}] {ch_name}"
        self._attr_unique_id = f"innoxel_{entry_id}_switch_{mod_index}_{channel}"
        self._command_lock = asyncio.Lock()

    @property
    def is_on(self) -> bool | None:
        state = self.coordinator.data or {}
        channels = state.get(("masterOutModule", self._mod_index), {}).get("channels", {})
        value = channels.get(self._channel)
        # A channel missing from the answer is unknown, not off: a toggle
        # decided on "off" could switch a running load off.
        return None if value is None else value == "on"

    async def _set(self, on: bool) -> None:
        """Bring the output into the wanted state.

        The master only knows a toggle, so it is sent only if the output is in
        the other state. That state is read fresh (somebody may have pressed
        the wall button since the last poll), and under a lock: of two "on"
        commands at the same time the second one waits, then sees the output
        on and sends nothing.
        """
        async with self._command_lock:
            await self.coordinator.async_refresh()
            if not self.coordinator.last_update_success or self.is_on is None:
                raise HomeAssistantError(
                    f"The master did not report the state of {self.entity_id}, nothing was switched",
                    translation_domain=DOMAIN,
                    translation_key="output_state_unknown",
                    translation_placeholders={"entity": cast(str, self.name)},
                )
            if self.is_on == on:
                return
            with command_errors(self):
                await self._client.trigger_out_module(self._mod_index, self._channel)
            await self.coordinator.async_refresh()
            for _ in range(_SETTLE_TRIES):
                if self.is_on == on or not self.coordinator.last_update_success:
                    return
                await asyncio.sleep(_SETTLE_STEP)
                await self.coordinator.async_refresh()

    async def _run(self, on: bool) -> None:
        # In a task of its own: a script restarted in the middle of a command
        # must not let the next one read the state before the toggle arrived.
        await asyncio.shield(self.hass.async_create_task(self._set(on)))

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._run(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._run(False)


class InnoxelTimeSwitchSwitch(CoordinatorEntity[InnoxelSlowCoordinator], SwitchEntity):
    # the name is the name of the time switch in the Innoxel configuration
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: InnoxelSlowCoordinator,
        client: InnoxelSoapClient,
        entry_id: str,
        index: int,
        name: str,
    ) -> None:
        super().__init__(coordinator)
        self._attr_device_info = coordinator.device_info
        self._client = client
        self._index = index
        self._attr_name = name
        self._attr_unique_id = f"innoxel_{entry_id}_ts_{index}"

    @property
    def is_on(self) -> bool | None:
        ts = (self.coordinator.data or {}).get("timeswitch", {})
        return bool(ts.get(self._index) == "enabled")

    async def async_turn_on(self, **kwargs: Any) -> None:
        with command_errors(self):
            await self._client.set_time_switch_state(self._index, True)
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        with command_errors(self):
            await self._client.set_time_switch_state(self._index, False)
        await self.coordinator.async_request_refresh()
