from __future__ import annotations
import asyncio
import logging
import time
from typing import Any

from homeassistant.components.cover import CoverDeviceClass, CoverEntity, CoverEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import InnoxelCoordinator
from .const import DOMAIN
from .errors import command_errors
from .soap_client import InnoxelSoapClient

_LOGGER = logging.getLogger(__name__)

# Max seconds after a move command during which stop is allowed via last_direction fallback.
# An Innoxel full travel typically takes 20-60 s; 65 s leaves a small margin for slow shutters.
_MOVE_TIMEOUT = 65.0

# No limit, as before: the SOAP client queues the requests on its own worker
# threads, and blinds moved together do not wait for one another.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    data = entry.runtime_data
    coordinator = data["coordinator"]
    client = data["client"]
    cover_inputs = coordinator.cover_input_channels

    entities: list[CoverEntity] = []
    for (mod_class, mod_index), info in coordinator.module_info.items():
        if mod_class != "masterOutModule" or "Motor" not in info["description"]:
            continue
        ch_names = info.get("channels", {})
        for pair in range(4):
            ch_up = pair * 2
            ch_down = pair * 2 + 1
            up_name = ch_names.get(ch_up, "")
            if not up_name:
                continue
            cover_base = up_name
            for suffix in (" auf", " Auf", " AUF"):
                if cover_base.endswith(suffix):
                    cover_base = cover_base[: -len(suffix)]
                    break
            in_entry = cover_inputs.get((mod_index, pair), {})
            in_up = in_entry.get("up")
            in_down = in_entry.get("down")
            entities.append(
                InnoxelCover(
                    coordinator, client, entry.entry_id,
                    mod_index, pair, ch_up, ch_down,
                    cover_base, in_up, in_down,
                )
            )

    # Motor G2 blind modules (masterBlindModule): native position/tilt support.
    # EXPERIMENTAL — implemented from the Innoxel WebApp SOAP protocol without
    # G2 hardware available; scale direction assumptions need field feedback.
    for mod_index, info in sorted(coordinator.blind_modules.items()):
        for ch_idx, ch_name in sorted(info["channels"].items()):
            entities.append(
                InnoxelBlindCover(
                    coordinator, client, entry.entry_id, mod_index, ch_idx, ch_name
                )
            )
    async_add_entities(entities)


class InnoxelCover(CoordinatorEntity[InnoxelCoordinator], CoverEntity):
    _attr_device_class = CoverDeviceClass.SHUTTER
    _attr_supported_features = (
        CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE | CoverEntityFeature.STOP
    )
    # the name is the channel name from the Innoxel configuration
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: InnoxelCoordinator,
        client: InnoxelSoapClient,
        entry_id: str,
        mod_index: int,
        pair: int,
        ch_up: int,
        ch_down: int,
        description: str,
        in_up: tuple[int, int] | None,
        in_down: tuple[int, int] | None,
    ) -> None:
        super().__init__(coordinator)
        self._attr_device_info = coordinator.device_info
        self._client = client
        self._mod_index = mod_index
        self._ch_up = ch_up
        self._ch_down = ch_down
        self._in_up = in_up
        self._in_down = in_down
        self._description = description
        self._attr_name = f"[o{mod_index:02d}-k{pair}] {description}"
        self._attr_unique_id = f"innoxel_{entry_id}_cover_{mod_index}_{pair}"
        # Last direction commanded by HA ("up"/"down"), with its start timestamp.
        # Used as fallback in stop when the Innoxel SOAP API returns no relay state.
        # The Innoxel masterOutModule.outState is ALWAYS "off" for motor channels —
        # the API does not expose running relay state for CAN-bus motor modules.
        self._last_direction: str | None = None
        self._last_move_ts: float = 0.0

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"bezeichnung": self._description} if self._description else {}

    @property
    def is_closed(self) -> bool | None:
        # Always unknown. These covers are driven by relay pulses on a
        # masterOutModule (or virtual masterInModule) channel — the Innoxel
        # SOAP API exposes NO position and NO running relay state for motor
        # channels (outState is always "off" there). Anything else would be
        # a guess based on the last command sent, which goes stale as soon
        # as the shutter is moved by its wall switch, a scene or the shading
        # automation.
        # Practical effect in the UI: open and close stay enabled at all
        # times. Home Assistant greys out the button matching the assumed
        # end position, so a guessed state left one direction unreachable
        # until the other was pressed.
        return None

    def _within_move_timeout(self) -> bool:
        return (
            self._last_direction is not None
            and (time.monotonic() - self._last_move_ts) <= _MOVE_TIMEOUT
        )

    async def _pulse_output(self, channel: int) -> None:
        """Set and clear a motor output, like a key held for a moment.

        In a task of its own: a script that is stopped in between must not
        leave the output set, the blind would run on as with a held key.
        """
        await asyncio.shield(self.hass.async_create_task(self._set_and_clear(channel)))

    async def _set_and_clear(self, channel: int) -> None:
        try:
            await self._client.trigger_out_module(self._mod_index, channel, "set")
            await asyncio.sleep(0.15)
        finally:
            # Also after a failed "set": it may have arrived all the same.
            await self._clear_output(channel)

    async def _clear_output(self, channel: int) -> None:
        """Release a motor output, with a second attempt if the first fails."""
        try:
            await self._client.trigger_out_module(self._mod_index, channel, "clear")
        except Exception as exc:
            _LOGGER.debug("Cover '%s': clear failed, trying again: %s", self.name, exc)
            await self._client.trigger_out_module(self._mod_index, channel, "clear")

    async def _pulse_up(self) -> None:
        with command_errors(self):
            if self._in_up:
                await self._client.trigger_in_module(*self._in_up)
            else:
                await self._pulse_output(self._ch_up)

    async def _pulse_down(self) -> None:
        with command_errors(self):
            if self._in_down:
                await self._client.trigger_in_module(*self._in_down)
            else:
                await self._pulse_output(self._ch_down)

    async def async_open_cover(self, **kwargs: Any) -> None:
        if self._within_move_timeout() and self._last_direction == "up":
            # Second press in same direction while moving → stop
            await self._pulse_up()
            self._last_direction = None
            self._last_move_ts = 0.0
        else:
            await self._pulse_up()
            self._last_direction = "up"
            self._last_move_ts = time.monotonic()
        self.async_write_ha_state()

    async def async_close_cover(self, **kwargs: Any) -> None:
        if self._within_move_timeout() and self._last_direction == "down":
            # Second press in same direction while moving → stop
            await self._pulse_down()
            self._last_direction = None
            self._last_move_ts = 0.0
        else:
            await self._pulse_down()
            self._last_direction = "down"
            self._last_move_ts = time.monotonic()
        self.async_write_ha_state()

    async def async_stop_cover(self, **kwargs: Any) -> None:
        # Determine which direction signal to send.
        # outState is always "off" for Innoxel motor modules — use _last_direction
        # as fallback, but only if the move was started recently (within _MOVE_TIMEOUT).
        direction = self._last_direction
        if direction and (time.monotonic() - self._last_move_ts) > _MOVE_TIMEOUT:
            _LOGGER.debug("Cover '%s': move timeout expired, discarding last_direction", self.name)
            direction = None

        if direction == "up":
            with command_errors(self):
                if self._in_up:
                    await self._client.trigger_in_module(*self._in_up)
                else:
                    # never a toggle: that would switch the output on for good
                    await self._clear_output(self._ch_up)
        elif direction == "down":
            with command_errors(self):
                if self._in_down:
                    await self._client.trigger_in_module(*self._in_down)
                else:
                    await self._clear_output(self._ch_down)
        else:
            _LOGGER.debug("Cover '%s': stop called with no active direction — nothing sent", self.name)

        self._last_direction = None
        self._last_move_ts = 0.0

    def _channels(self) -> dict[int, Any]:
        state = self.coordinator.data or {}
        channels: dict[int, Any] = state.get(("masterOutModule", self._mod_index), {}).get("channels", {})
        return channels


class InnoxelBlindCover(CoordinatorEntity[InnoxelCoordinator], CoverEntity):
    """Motor G2 blind channel (masterBlindModule) with real position feedback.

    Innoxel raw scale is 0-1000 for both position and tilt, -1 = position
    unknown (e.g. after manual override, before the position tracker resynced).
    Assumed direction (needs confirmation from G2 hardware): raw position 0 =
    fully open (top end position), raw 1000 = fully closed. Tilt is mapped the
    way the Innoxel WebApp displays it (raw 1000 = slider 0%).
    """

    _attr_device_class = CoverDeviceClass.BLIND
    _attr_supported_features = (
        CoverEntityFeature.OPEN
        | CoverEntityFeature.CLOSE
        | CoverEntityFeature.STOP
        | CoverEntityFeature.SET_POSITION
        | CoverEntityFeature.OPEN_TILT
        | CoverEntityFeature.CLOSE_TILT
        | CoverEntityFeature.STOP_TILT
        | CoverEntityFeature.SET_TILT_POSITION
    )
    # the name is the channel name from the Innoxel configuration
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: InnoxelCoordinator,
        client: InnoxelSoapClient,
        entry_id: str,
        mod_index: int,
        channel: int,
        name: str,
    ) -> None:
        super().__init__(coordinator)
        self._attr_device_info = coordinator.device_info
        self._client = client
        self._mod_index = mod_index
        self._channel = channel
        self._attr_name = f"[b{mod_index:02d}-{channel}] {name}"
        self._attr_unique_id = f"innoxel_{entry_id}_blind_{mod_index}_{channel}"

    def _raw(self) -> dict[str, Any]:
        state = self.coordinator.data or {}
        channels = state.get(("masterBlindModule", self._mod_index), {}).get("channels", {})
        val = channels.get(self._channel)
        return val if isinstance(val, dict) else {}

    @property
    def current_cover_position(self) -> int | None:
        pos = self._raw().get("position", -1)
        if pos < 0:
            return None
        return max(0, min(100, 100 - round(pos / 10)))

    @property
    def current_cover_tilt_position(self) -> int | None:
        tilt = self._raw().get("tilt", -1)
        if tilt < 0:
            return None
        return max(0, min(100, 100 - round(tilt / 10)))

    @property
    def is_closed(self) -> bool | None:
        pos = self.current_cover_position
        if pos is None:
            return None
        return pos == 0

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        raw = self._raw()
        return {
            "raw_position": raw.get("position"),
            "raw_tilt": raw.get("tilt"),
        }

    async def async_open_cover(self, **kwargs: Any) -> None:
        with command_errors(self):
            await self._client.set_blind_position(self._mod_index, self._channel, position=0)

    async def async_close_cover(self, **kwargs: Any) -> None:
        with command_errors(self):
            await self._client.set_blind_position(self._mod_index, self._channel, position=1000)

    async def async_set_cover_position(self, **kwargs: Any) -> None:
        ha_pos = kwargs["position"]
        with command_errors(self):
            await self._client.set_blind_position(
                self._mod_index, self._channel, position=(100 - ha_pos) * 10
            )

    async def async_open_cover_tilt(self, **kwargs: Any) -> None:
        with command_errors(self):
            await self._client.set_blind_position(self._mod_index, self._channel, tilt=0)

    async def async_close_cover_tilt(self, **kwargs: Any) -> None:
        with command_errors(self):
            await self._client.set_blind_position(self._mod_index, self._channel, tilt=1000)

    async def async_set_cover_tilt_position(self, **kwargs: Any) -> None:
        ha_tilt = kwargs["tilt_position"]
        with command_errors(self):
            await self._client.set_blind_position(
                self._mod_index, self._channel, tilt=(100 - ha_tilt) * 10
            )

    async def async_stop_cover(self, **kwargs: Any) -> None:
        with command_errors(self):
            await self._client.halt_blind(self._mod_index, self._channel)

    async def async_stop_cover_tilt(self, **kwargs: Any) -> None:
        with command_errors(self):
            await self._client.halt_blind(self._mod_index, self._channel)
