"""A faked Innoxel master for the platform tests.

`FakeClient` stands in for `InnoxelSoapClient`: it answers the read requests
from XML built here (shaped like the answers of a Master 3) and records every
command instead of sending it. No test opens a network connection; the host
name of the entry is from the reserved `.invalid` domain.
"""
from __future__ import annotations

import io
import urllib.error
from contextlib import contextmanager
from email.message import Message
from typing import Any
from unittest.mock import patch

from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.innoxel.const import CONF_ENABLE_COOLING, DOMAIN
from custom_components.innoxel.soap_client import InnoxelAuthError

ENTRY_ID = "innoxeltestentry"
HOST = "master.invalid"
DATA = {CONF_HOST: HOST, CONF_PORT: 5001, CONF_USERNAME: "user", CONF_PASSWORD: "secret"}
NS = "urn:innoxel-ch:service:noxnetRemote:1"


def envelope(action: str, inner: str) -> str:
    return (
        '<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
        f'<u:{action}Response xmlns:u="{NS}">{inner}</u:{action}Response></s:Body></s:Envelope>'
    )


def module(cls: str, index: int, channels: dict[int, str] | None = None, inner: str = "", **attrs: str) -> str:
    """One <module> of an identity answer."""
    extra = "".join(f' {key}="{value}"' for key, value in attrs.items())
    chans = "".join(f'<u:channel index="{idx}" name="{name}"/>' for idx, name in (channels or {}).items())
    return f'<u:module class="{cls}" index="{index}"{extra}>{chans}{inner}</u:module>'


ROOM_SENSOR = '<u:optionRoomTemperatureSensor onModule="enabled"/>'

# Every kind of entity the integration creates comes out of this identity.
IDENTITY_MODULES = [
    # blinds on a motor module: pair 0 has a virtual input pair, pair 1 has none
    module("masterOutModule", 2, {0: "Stube Süd auf", 1: "Stube Süd ab", 2: "Küche auf", 3: "Küche ab"},
           name="Motor 1", description="Motor 4 x 230 VAC"),
    # switches: a physical switch module (one channel without a name) and a virtual one
    module("masterOutModule", 10, {0: "Licht Küche", 1: "", 2: "Steckdose Büro"},
           name="Switch 1", description="Switch 8 x 230 VAC"),
    module("masterOutModule", 21, {0: "Szene Abend"}, name="Virtuell 1", description="Virtuell"),
    # status outputs: an In 8 / Out 8 module and a module above index 45
    module("masterOutModule", 12, {0: "LED Eingang", 1: " "}, name="IO 1", description="In 8 / Out 8"),
    module("masterOutModule", 50, {3: "Meldung Garage"}, name="Out 50", description="Out 8"),
    # neither switch nor status output: below index 45 and no known description
    module("masterOutModule", 30, {0: "Reserve"}, name="Out 30", description="Out 8"),
    # switch module above index 45: switches, no status outputs
    module("masterOutModule", 47, {0: "Pumpe"}, name="Switch 2", description="Switch 8 x 230 VAC"),
    module("masterDimModule", 1, {0: "Esstisch", 2: "Stube"}, name="Dim 1", description="Dim 4"),
    module("masterInModule", 174, {0: "Stube Süd auf", 1: "Stube Süd ab"}, name="Virtuell", description="Virtuell"),
    # push-button units: one with a room sensor, one whose sensor the master does not answer for
    module("masterInModule", 54, {0: "Büro Licht"}, ROOM_SENSOR, name="Taster Büro", description="Taster"),
    module("masterInModule", 55, {0: "Bad Licht"}, ROOM_SENSOR, name="Taster Bad", description="Taster"),
    module("masterTimeSwitchModule", 0, name="S1: Garten"),
    module("masterTimeSwitchModule", 1),
    # a time switch with an empty name is left out
    module("masterTimeSwitchModule", 2, name=""),
]
BLIND_MODULES = [module("masterBlindModule", 3, {0: "Lamellen Büro", 1: ""}, name="Motor G2")]
NO_BLIND_MODULES = [
    '<u:module class="masterBlindModule" index="-1"><u:noxnetError><u:errorCode>801</u:errorCode></u:noxnetError></u:module>'
]

VERSIONS = envelope(
    "getDeviceVersionList",
    "<u:hostFirmwareVersion>1.11.0.0</u:hostFirmwareVersion><u:baseFirmwareVersion>1.4.0.0</u:baseFirmwareVersion>"
    "<u:baseHardwareVersion>2.0</u:baseHardwareVersion>",
)
DEVICE_IDENTITY = envelope(
    "getDeviceIdentityList",
    "<u:deviceModelName>Master 3</u:deviceModelName><u:deviceModelFriendlyName>INNOXEL Master 3</u:deviceModelFriendlyName>"
    "<u:deviceManufacturer>INNOXEL</u:deviceManufacturer><u:deviceMAC>00:11:22:33:44:55</u:deviceMAC>"
    "<u:deviceUUID>uuid:innoxel-test</u:deviceUUID><u:locationName>Example house</u:locationName>"
    "<u:locationDescription>Example street</u:locationDescription>",
)
WEATHER = envelope(
    "getState",
    '<u:moduleList><u:module class="masterWeatherModule" index="0" state="undefined" possibleAddressConflict="no" '
    'missingParameters="no" lonley="no">'
    '<u:temperatureAir unit="°C" value="12.5"/><u:temperatureAirFelt unit="°C" value="11.0"/>'
    '<u:windSpeed unit="m/s" value="3.0"/><u:sunBrightnessEast value="1000"/><u:sunBrightnessSouth value="2000"/>'
    '<u:sunBrightnessWest value="bright"/><u:sunTwilight value="150" isCivilTwilight="yes"/>'
    '<u:precipitation value="dry"/></u:module></u:moduleList>',
)
TIME_SWITCHES = envelope(
    "getState",
    '<u:moduleList><u:module class="masterTimeSwitchModule" index="0"><u:state operatingState="enabled"/></u:module>'
    '<u:module class="masterTimeSwitchModule" index="1"><u:state operatingState="disabled"/></u:module>'
    '<u:module class="masterTimeSwitchModule" index="x"><u:state operatingState="enabled"/></u:module>'
    '<u:module class="masterTimeSwitchModule" index="5"/>'
    '<u:module class="masterOutModule" index="0"/></u:moduleList>',
)
DEVICE_STATE = envelope(
    "getDeviceState",
    "<u:baseVoltageMain>24.1</u:baseVoltageMain><u:baseVoltageCPU>3.31</u:baseVoltageCPU>"
    "<u:baseVoltageBackup>3.05</u:baseVoltageBackup><u:baseVoltageKeyMatrix>high</u:baseVoltageKeyMatrix>"
    "<u:baseTemperatureCPU>41.5</u:baseTemperatureCPU><u:hostTemperatureCPU>48.0</u:hostTemperatureCPU>"
    "<u:baseSupplyStateCAN1>OK</u:baseSupplyStateCAN1><u:baseSupplyStateCAN2> Overload </u:baseSupplyStateCAN2>"
    "<u:statisticsTotalRunTime>45:12:00:00.0000000</u:statisticsTotalRunTime>"
    "<u:statisticsSerialRx>46441376, Errors 1, CRC Errors 2, Violations 3</u:statisticsSerialRx>",
)


def room_climate(index: int) -> dict[str, Any]:
    return {
        "actual_temp": 21.0 + index,
        "set_temp": 22.0,
        "set_temp_cooling": 25.0,
        "night_setback_heating": 2.0,
        "night_setback_cooling": 1.5,
        "absence_setback_heating": 4.0,
        "absence_setback_cooling": 3.0,
        "valve_open": index == 0,
        "operating_state": "heating",
        "alarm": "nothing" if index == 0 else "sensorFailure",
    }


class FakeClient:
    """Answers like a master and records the commands it is given."""

    def __init__(self) -> None:
        self._url = f"http://{HOST}:5001/control"
        self.calls: list[tuple] = []
        self.closed = False
        self.identity_modules = list(IDENTITY_MODULES)
        self.blind_modules = list(BLIND_MODULES)
        self.boot_id = "boot-1"
        # (module class, index) -> {channel: outState / dim value / (position, tilt)}
        self.outputs: dict[tuple[str, int], dict[int, Any]] = {
            ("masterOutModule", 10): {0: "on", 2: "off"},
            ("masterOutModule", 12): {0: "on"},
            ("masterOutModule", 50): {3: "off"},
            ("masterOutModule", 47): {0: "off"},
            ("masterDimModule", 1): {0: "50", 2: "0"},
            ("masterBlindModule", 3): {0: (250, 1000)},
        }
        self.room_climate: dict[int, dict] = {0: room_climate(0), 1: room_climate(1)}
        self.room_sensors: dict[int, dict] = {54: {"temperature": 21.3, "calibration": -3.0}}
        self.weather = WEATHER
        self.time_switches = TIME_SWITCHES
        self.device_state: str | Exception = DEVICE_STATE
        # method name -> exception raised instead of an answer
        self.fail: dict[str, Exception] = {}

    def _check(self, name: str) -> None:
        if name in self.fail:
            raise self.fail[name]

    async def get_device_version_list(self) -> str:
        self._check("get_device_version_list")
        return VERSIONS

    async def get_device_identity_list(self) -> str:
        self._check("get_device_identity_list")
        return DEVICE_IDENTITY

    async def get_identity(self) -> str:
        self._check("get_identity")
        return envelope("getIdentity", "<u:moduleList>" + "".join(self.identity_modules) + "</u:moduleList>")

    async def get_blind_identity(self) -> str:
        self._check("get_blind_identity")
        return envelope("getIdentity", "<u:moduleList>" + "".join(self.blind_modules) + "</u:moduleList>")

    async def get_state(self, blind_modules: list[int] | None = None) -> str:
        self._check("get_state")
        self.calls.append(("get_state", tuple(blind_modules or ())))
        modules = []
        for (cls, index), channels in self.outputs.items():
            chans = ""
            for ch, value in channels.items():
                if cls == "masterBlindModule":
                    chans += f'<u:channel index="{ch}" relativePosition="{value[0]}" relativeTilt="{value[1]}"/>'
                else:
                    chans += f'<u:channel index="{ch}" outState="{value}"/>'
            modules.append(f'<u:module class="{cls}" index="{index}" state="ready">{chans}</u:module>')
        return envelope(
            "getState", f"<u:bootId>{self.boot_id}</u:bootId><u:moduleList>" + "".join(modules) + "</u:moduleList>"
        )

    async def get_weather_state(self) -> str:
        self._check("get_weather_state")
        return self.weather

    async def get_time_switch_state(self) -> str:
        self._check("get_time_switch_state")
        return self.time_switches

    async def get_room_climate_state(self, indices: list[int], discovery: bool = False) -> dict:
        self._check("get_room_climate_state")
        return {i: dict(self.room_climate[i]) for i in indices if i in self.room_climate}

    async def get_room_sensor_state(self, indices: list[int]) -> dict:
        self._check("get_room_sensor_state")
        return {i: dict(self.room_sensors[i]) for i in indices if i in self.room_sensors}

    async def get_device_state(self) -> str:
        if isinstance(self.device_state, Exception):
            raise self.device_state
        return self.device_state

    # --- commands: recorded, never sent ---------------------------------
    def _command(self, name: str, *args: Any) -> None:
        # recorded first: a test sees what was asked for even when the master refuses it
        self.calls.append((name, *args))
        self._check(name)

    def commands(self) -> list[tuple]:
        """The commands given so far, without the state polls."""
        return [call for call in self.calls if call[0] != "get_state"]

    async def trigger_out_module(self, module_index: int, channel_index: int, event: str = "toggle") -> None:
        self._command("trigger_out_module", module_index, channel_index, event)
        channels = self.outputs.get(("masterOutModule", module_index), {})
        if event == "toggle" and channel_index in channels:
            channels[channel_index] = "off" if channels[channel_index] == "on" else "on"

    async def trigger_in_module(self, module_index: int, channel_index: int, event: str = "autoImpulse") -> None:
        self._command("trigger_in_module", module_index, channel_index, event)

    async def set_dim_value(self, module_index: int, channel_index: int, value: int) -> None:
        self._command("set_dim_value", module_index, channel_index, value)

    async def set_blind_position(self, module_index, channel_index, position=None, tilt=None) -> None:
        self._command("set_blind_position", module_index, channel_index, position, tilt)

    async def halt_blind(self, module_index: int, channel_index: int) -> None:
        self._command("halt_blind", module_index, channel_index)

    async def set_time_switch_state(self, index: int, enabled: bool) -> None:
        self._command("set_time_switch_state", index, enabled)

    async def set_room_climate_temperature(self, index: int, temperature: float) -> None:
        self._command("set_room_climate_temperature", index, temperature)

    async def set_room_climate_value(self, index: int, field: str, temperature: float) -> None:
        self._command("set_room_climate_value", index, field, temperature)

    async def set_room_sensor_calibration(self, index: int, offset: float) -> None:
        self._command("set_room_sensor_calibration", index, offset)

    async def close(self) -> None:
        self.closed = True


def http_error(code: int = 500) -> urllib.error.HTTPError:
    """How the master refuses a module class or a module it does not have (500)."""
    return urllib.error.HTTPError(f"http://{HOST}/control", code, "Error", Message(), io.BytesIO(b"fault"))


def auth_error() -> InnoxelAuthError:
    return InnoxelAuthError("HTTP 401 on getState")


@contextmanager
def faked_master(client: FakeClient | None = None):
    """Every client the integration creates is the given fake."""
    client = client or FakeClient()
    with patch("custom_components.innoxel.InnoxelSoapClient", return_value=client):
        yield client


def make_entry(hass: HomeAssistant, *, cooling: bool = True, options: dict | None = None) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id=ENTRY_ID,
        unique_id="uuid:innoxel-test",
        title="Innoxel",
        data={**DATA, CONF_ENABLE_COOLING: cooling},
        options=options or {},
    )
    entry.add_to_hass(hass)
    return entry


async def setup_master(
    hass: HomeAssistant, client: FakeClient | None = None, *, cooling: bool = True, language: str = "de"
) -> tuple[MockConfigEntry, FakeClient]:
    """Set up an entry against a faked master. The patch covers the setup only:
    reloads inside a test need `faked_master` around them.

    Home Assistant runs in German unless a test asks for another language: the
    entity ids of a new installation follow the language of the instance, and
    German gives the ids that existing installations have.
    """
    hass.config.language = language
    entry = make_entry(hass, cooling=cooling)
    with faked_master(client) as fake:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry, fake


async def call(hass: HomeAssistant, domain: str, service: str, entity_id: str, **data: Any) -> None:
    await hass.services.async_call(domain, service, {"entity_id": entity_id, **data}, blocking=True)
    await hass.async_block_till_done()


async def refresh(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """One fast and one slow poll, as the timers would do them."""
    await entry.runtime_data["coordinator"].async_refresh()
    await entry.runtime_data["slow_coordinator"].async_refresh()
    await hass.async_block_till_done()


def get_entity(hass: HomeAssistant, entity_id: str):
    """The entity object behind an entity id."""
    from homeassistant.helpers import entity_platform

    for platform in entity_platform.async_get_platforms(hass, DOMAIN):
        if entity_id in platform.entities:
            return platform.entities[entity_id]
    raise KeyError(entity_id)


def master_device(hass: HomeAssistant):
    """The device of the test entry, None if it has none."""
    from homeassistant.helpers import device_registry as dr

    for device in dr.async_entries_for_config_entry(dr.async_get(hass), ENTRY_ID):
        if (DOMAIN, ENTRY_ID) in device.identifiers:
            return device
    return None
