"""Setup, the two polls and what happens when the master does not answer.

Everything runs against the faked master of `common.py`.
"""
from __future__ import annotations

import logging
import time

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.innoxel import (
    InnoxelCoordinator,
    InnoxelSlowCoordinator,
    async_remove_config_entry_device,
)
from custom_components.innoxel.const import CONF_ENABLE_COOLING, DEVICE_STATUS_STALE_AFTER, DOMAIN
from custom_components.innoxel.soap_client import InnoxelClientClosed

from .common import (
    DEVICE_STATE,
    ENTRY_ID,
    NO_BLIND_MODULES,
    NS,
    ROOM_SENSOR,
    FakeClient,
    auth_error,
    envelope,
    faked_master,
    http_error,
    make_entry,
    master_device,
    module,
    refresh,
    setup_master,
)

P = "innoxel_master_3_"
SWITCH = f"switch.{P}o10_0_licht_kuche"
WEATHER = f"sensor.{P}wetterstation_temperatur"
SUPPLY = f"sensor.{P}diagnose_speisung"


async def test_setup_reads_the_configuration_of_the_master(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)
    assert entry.state is ConfigEntryState.LOADED
    fast = entry.runtime_data["coordinator"]
    assert entry.runtime_data["client"] is client

    assert fast.module_info[("masterOutModule", 10)] == {
        "name": "Switch 1",
        "description": "Switch 8 x 230 VAC",
        "channels": {0: "Licht Küche", 2: "Steckdose Büro"},
    }
    # time switches are kept apart; one without a name gets a label, one with an empty name is left out
    assert fast.time_switch_modules == {0: "S1: Garten", 1: "S2: Zeitschaltuhr"}
    assert not any(cls == "masterTimeSwitchModule" for cls, _ in fast.module_info)
    # the blind "Stube Süd" has a virtual input pair for the full travel, "Küche" has none
    assert fast.input_channel_map == {"stube süd": {"up": (174, 0), "down": (174, 1)}}
    assert fast.blind_modules == {3: {"name": "Motor G2", "channels": {0: "Lamellen Büro"}}}
    assert fast.room_climate_modules == {0: "Raumklima 1", 1: "Raumklima 2"}
    # only the unit the master answers for gets a calibration
    assert fast.room_sensor_modules == {54: "Büro Licht"}
    # the state poll asks for the blind module too
    assert ("get_state", (3,)) in client.calls

    device = master_device(hass)
    assert device is not None
    assert (device.name, device.manufacturer, device.model) == ("INNOXEL Master 3", "INNOXEL", "Master 3")
    assert (device.sw_version, device.hw_version) == ("1.11.0.0 (Base 1.4.0.0)", "2.0")
    assert device.serial_number == "innoxel-test"
    assert device.connections == {(dr.CONNECTION_NETWORK_MAC, "00:11:22:33:44:55")}
    assert device.configuration_url == "http://master.invalid:5001/webhome.html"
    assert entry.runtime_data["slow_coordinator"].device_info == fast.device_info
    assert entry.runtime_data["slow_coordinator"].device_data is fast.device_data


async def test_unload_closes_the_client_and_entities_turn_unavailable(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)
    assert hass.states.get(SWITCH).state == "on"
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert client.closed
    assert hass.states.get(SWITCH).state == "unavailable"


async def test_a_master_without_device_details_still_sets_up(hass: HomeAssistant, enable_custom_integrations) -> None:
    client = FakeClient()
    client.fail["get_device_version_list"] = OSError("no answer")
    entry, _ = await setup_master(hass, client)
    assert entry.state is ConfigEntryState.LOADED
    device = master_device(hass)
    assert (device.name, device.manufacturer, device.model) == ("INNOXEL Master 3", "ZidaTech AG", "INNOXEL Master 3")
    assert device.sw_version is None and device.connections == set()


async def test_firmware_without_base_version_and_empty_answers(hass: HomeAssistant, enable_custom_integrations) -> None:
    client = FakeClient()

    async def versions() -> str:
        return envelope("getDeviceVersionList", "<u:hostFirmwareVersion>1.5.0.0</u:hostFirmwareVersion>")

    async def identity() -> str:
        return "<nothing/>"

    client.get_device_version_list = versions
    client.get_device_identity_list = identity
    entry, _ = await setup_master(hass, client)
    data = entry.runtime_data["coordinator"].device_data
    assert data == {"sw_version": "1.5.0.0", "configuration_url": "http://master.invalid:5001/webhome.html"}

    async def no_versions() -> str:
        return "<nothing/>"

    client.get_device_version_list = no_versions
    await entry.runtime_data["coordinator"]._load_device_data()
    assert "sw_version" not in entry.runtime_data["coordinator"].device_data


async def test_optional_parts_of_the_configuration_may_fail(hass: HomeAssistant, enable_custom_integrations) -> None:
    """No Motor G2 modules, no room climate, no room sensors: the rest is set up."""
    client = FakeClient()
    client.fail["get_blind_identity"] = http_error()
    client.fail["get_room_climate_state"] = http_error()
    client.fail["get_room_sensor_state"] = http_error()
    entry, _ = await setup_master(hass, client)
    # the slow poll needs neither room climate nor room sensors
    assert entry.state is ConfigEntryState.LOADED
    fast = entry.runtime_data["coordinator"]
    assert fast.blind_modules == {} and fast.room_climate_modules == {} and fast.room_sensor_modules == {}
    assert entry.runtime_data["slow_coordinator"].data["roomclimate"] == {}
    assert hass.states.get(SWITCH).state == "on"
    assert hass.states.get(f"climate.{P}raumklima_1") is None


async def test_blind_modules_that_are_not_usable_are_left_out(hass: HomeAssistant, enable_custom_integrations) -> None:
    client = FakeClient()
    client.blind_modules = [
        *NO_BLIND_MODULES,
        module("masterOutModule", 4, {0: "not a blind module"}),
        '<u:module class="masterBlindModule"><u:channel index="0" name="without index"/></u:module>',
        module("masterBlindModule", 6, {0: ""}),
        module("masterBlindModule", 7, {1: "Lamellen Stube"}, name="G2"),
    ]
    entry, _ = await setup_master(hass, client)
    assert entry.runtime_data["coordinator"].blind_modules == {7: {"name": "G2", "channels": {1: "Lamellen Stube"}}}


async def test_a_room_sensor_unit_is_named_after_its_first_key_or_the_module(hass: HomeAssistant, enable_custom_integrations) -> None:
    client = FakeClient()
    client.identity_modules = [
        module("masterInModule", 60, {3: "Zweite Taste", 1: "Erste Taste"}, ROOM_SENSOR, name="Taster A"),
        module("masterInModule", 61, None, ROOM_SENSOR, name="Taster B"),
        module("masterInModule", 62, None, ROOM_SENSOR),
        module("masterInModule", 63, {0: "Ohne Fühler"}, '<u:optionRoomTemperatureSensor onModule="disabled"/>'),
    ]
    client.room_sensors = {idx: {"temperature": 20.0, "calibration": 0.0} for idx in (60, 61, 62, 63)}
    entry, _ = await setup_master(hass, client)
    assert entry.runtime_data["coordinator"].room_sensor_modules == {60: "Erste Taste", 61: "Taster B", 62: "Taster 62"}


@pytest.mark.parametrize(
    "method",
    ["get_device_version_list", "get_identity", "get_blind_identity", "get_room_climate_state", "get_room_sensor_state", "get_state"],
)
async def test_rejected_credentials_during_setup_start_the_reauthentication(
    hass: HomeAssistant, enable_custom_integrations, method: str
) -> None:
    client = FakeClient()
    client.fail[method] = auth_error()
    entry = make_entry(hass)
    with faked_master(client):
        assert not await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    # no worker threads of the failed attempt are left behind
    assert client.closed
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


# also for the optional parts: without an answer their entities would be missing until a reload
@pytest.mark.parametrize(
    "method",
    ["get_identity", "get_blind_identity", "get_room_climate_state", "get_room_sensor_state", "get_state", "get_weather_state"],
)
async def test_an_unreachable_master_during_setup_is_retried(hass: HomeAssistant, enable_custom_integrations, method: str) -> None:
    client = FakeClient()
    client.fail[method] = OSError("no route to host")
    entry = make_entry(hass)
    with faked_master(client):
        assert not await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert client.closed


async def test_a_failed_state_poll_makes_the_entities_unavailable(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)
    fast = entry.runtime_data["coordinator"]
    client.fail["get_state"] = OSError("no route to host")
    await refresh(hass, entry)
    assert hass.states.get(SWITCH).state == "unavailable"
    # the slow poll is independent of it
    assert hass.states.get(WEATHER).state == "12.5"
    error = fast.last_exception
    assert isinstance(error, UpdateFailed)
    assert str(error) == "Innoxel update failed: no route to host"
    assert (error.translation_domain, error.translation_key) == (DOMAIN, "update_failed")
    assert error.translation_placeholders == {"error": "no route to host"}

    del client.fail["get_state"]
    await refresh(hass, entry)
    assert hass.states.get(SWITCH).state == "on"


async def test_a_failed_slow_poll_makes_its_entities_unavailable(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)
    slow = entry.runtime_data["slow_coordinator"]
    client.fail["get_time_switch_state"] = OSError("timed out")
    await refresh(hass, entry)
    assert hass.states.get(WEATHER).state == "unavailable"
    assert hass.states.get(SWITCH).state == "on"
    error = slow.last_exception
    assert isinstance(error, UpdateFailed)
    assert str(error) == "Innoxel slow update failed: timed out"
    assert (error.translation_domain, error.translation_key) == (DOMAIN, "slow_update_failed")
    assert error.translation_placeholders == {"error": "timed out"}


@pytest.mark.parametrize("poll", ["fast", "slow", "device_state"])
async def test_rejected_credentials_while_running_start_the_reauthentication(
    hass: HomeAssistant, enable_custom_integrations, poll: str
) -> None:
    entry, client = await setup_master(hass)
    if poll == "fast":
        client.fail["get_state"] = auth_error()
        coordinator = entry.runtime_data["coordinator"]
    else:
        coordinator = entry.runtime_data["slow_coordinator"]
        if poll == "slow":
            client.fail["get_weather_state"] = auth_error()
        else:
            client.device_state = auth_error()
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    error = coordinator.last_exception
    assert isinstance(error, ConfigEntryAuthFailed)
    assert str(error) == "Innoxel rejected the credentials: HTTP 401 on getState"
    assert (error.translation_domain, error.translation_key) == (DOMAIN, "auth_failed")
    assert error.translation_placeholders == {"error": "HTTP 401 on getState"}
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_a_poll_cut_off_by_the_unload_keeps_the_data(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)
    slow = entry.runtime_data["slow_coordinator"]
    before = slow.data
    client.fail["get_weather_state"] = InnoxelClientClosed("closed")
    await slow.async_refresh()
    assert slow.last_update_success and slow.data is before
    del client.fail["get_weather_state"]
    client.device_state = InnoxelClientClosed("closed")
    await slow.async_refresh()
    assert slow.last_update_success and slow.data is before


async def test_failing_diagnostics_do_not_stop_the_other_values(hass: HomeAssistant, enable_custom_integrations, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    entry, client = await setup_master(hass)
    slow = entry.runtime_data["slow_coordinator"]
    assert hass.states.get(SUPPLY).state == "24.1"
    assert slow.device_status_available

    client.device_state = OSError("HTTP 500")
    await refresh(hass, entry)
    await refresh(hass, entry)
    assert caplog.text.count("Device status update failed: HTTP 500") == 1
    assert "Device status update still failing: HTTP 500" in caplog.text
    # weather keeps updating, and the last diagnostics are shown for a while
    assert slow.last_update_success
    assert hass.states.get(WEATHER).state == "12.5"
    assert hass.states.get(SUPPLY).state == "24.1"
    assert hass.states.get(f"binary_sensor.{P}diagnose_can2_versorgung").state == "on"

    # ... until they are too old
    slow.device_status_updated = time.monotonic() - DEVICE_STATUS_STALE_AFTER - 1
    await refresh(hass, entry)
    assert not slow.device_status_available
    assert hass.states.get(SUPPLY).state == "unavailable"
    assert hass.states.get(f"binary_sensor.{P}diagnose_can2_versorgung").state == "unavailable"
    assert hass.states.get(WEATHER).state == "12.5"

    client.device_state = DEVICE_STATE
    await refresh(hass, entry)
    assert "Device status update recovered" in caplog.text
    assert hass.states.get(SUPPLY).state == "24.1"


async def test_diagnostics_never_read_are_unavailable(hass: HomeAssistant, enable_custom_integrations) -> None:
    client = FakeClient()
    client.device_state = OSError("HTTP 500")
    entry, _ = await setup_master(hass, client)
    assert entry.runtime_data["slow_coordinator"].device_status_updated is None
    assert hass.states.get(SUPPLY).state == "unavailable"
    assert hass.states.get(WEATHER).state == "12.5"


async def test_a_new_configuration_on_the_master_adds_the_new_channels(hass: HomeAssistant, enable_custom_integrations) -> None:
    """The bootId of the state poll changes when a configuration is loaded:
    the integration reloads and creates the entities of new channels."""
    entry, client = await setup_master(hass)
    fast = entry.runtime_data["coordinator"]
    new = f"switch.{P}o11_4_licht_garage"
    assert hass.states.get(new) is None

    # the same bootId, or none at all: nothing happens
    await refresh(hass, entry)
    fast._check_boot_id(None)
    assert entry.runtime_data["coordinator"] is fast

    client.identity_modules.append(module("masterOutModule", 11, {4: "Licht Garage"}, description="Switch 8 x 230 VAC"))
    client.outputs[("masterOutModule", 11)] = {4: "on"}
    client.boot_id = "boot-2"
    with faked_master(client):
        await fast.async_refresh()
        # a second poll before the reload has run does not ask for another one
        fast._check_boot_id("boot-3")
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data["coordinator"] is not fast
    assert hass.states.get(new).state == "on"
    # what was there before keeps its entity id and unique id
    registry = er.async_get(hass)
    assert registry.async_get(SWITCH).unique_id == f"innoxel_{ENTRY_ID}_switch_10_0"
    assert registry.async_get(new).unique_id == f"innoxel_{ENTRY_ID}_switch_11_4"


async def test_changed_options_reload_the_entry(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)
    cooling = f"number.{P}raumklima_1_sollwert_kuhlen"
    assert hass.states.get(cooling).state == "25.0"
    fast = entry.runtime_data["coordinator"]
    with faked_master(client):
        hass.config_entries.async_update_entry(entry, options={CONF_ENABLE_COOLING: False})
        await hass.async_block_till_done()
    assert entry.runtime_data["coordinator"] is not fast
    assert hass.states.get(cooling).state == "unavailable"
    assert hass.states.get(f"number.{P}raumklima_1_nachtabsenkung").state == "2.0"


async def test_only_a_device_the_master_no_longer_provides_can_be_deleted(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry = make_entry(hass)
    devices = dr.async_get(hass)
    left_over = devices.async_get_or_create(config_entry_id=entry.entry_id, identifiers={(DOMAIN, "left-over")})
    # not loaded: nothing is known about the master, so nothing is given free
    assert not await async_remove_config_entry_device(hass, entry, left_over)

    client = FakeClient()
    with faked_master(client):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    master = master_device(hass)
    assert not await async_remove_config_entry_device(hass, entry, master)
    assert await async_remove_config_entry_device(hass, entry, left_over)
    # the configuration of the master is not known (any more): no again
    entry.runtime_data["coordinator"].module_info = {}
    assert not await async_remove_config_entry_device(hass, entry, left_over)


def test_state_answers_with_odd_values() -> None:
    state = InnoxelCoordinator._parse_state(
        envelope(
            "getState",
            "<u:bootId> 42 </u:bootId><u:moduleList>"
            '<u:module class="masterOutModule" index="1" state="ready"><u:channel index="0" outState="on"/>'
            '<u:channel index="1"/></u:module>'
            '<u:module class="masterBlindModule" index="2"><u:channel index="0" relativePosition="500"/>'
            '<u:channel index="1" relativePosition="half"/></u:module>'
            "</u:moduleList>",
        )
    )
    assert state == {
        "boot_id": "42",
        ("masterOutModule", 1): {"module_state": "ready", "channels": {0: "on"}},
        ("masterBlindModule", 2): {"module_state": None, "channels": {0: {"position": 500, "tilt": -1}}},
    }
    assert InnoxelCoordinator._parse_state(envelope("getState", "<u:bootId/>")) == {}


def test_weather_answers_with_odd_values() -> None:
    assert InnoxelSlowCoordinator._parse_weather_state(envelope("getState", "<u:moduleList/>")) == {}
    weather = InnoxelSlowCoordinator._parse_weather_state(
        envelope(
            "getState",
            '<u:moduleList><u:module class="masterWeatherModule" index="0" state="notConnected" lonley="yes">'
            '<u:temperatureAir/><u:sunTwilight value="dark"/><u:precipitation value="Rain"/></u:module></u:moduleList>',
        )
    )
    assert weather == {
        "civil_twilight": False,
        "rain": True,
        "rain_raw": "rain",
        "sensor_error": True,
        "module_state": "notConnected",
        "address_conflict": None,
        "missing_parameters": None,
        "lonely": "yes",
    }
    bare = InnoxelSlowCoordinator._parse_weather_state(
        envelope("getState", '<u:moduleList><u:module class="masterWeatherModule" index="0"/></u:moduleList>')
    )
    assert bare["sensor_error"] is False and "rain" not in bare and "civil_twilight" not in bare


def test_diagnostics_answers_with_odd_values() -> None:
    assert InnoxelSlowCoordinator._parse_device_status("<nothing/>") == {}
    status = InnoxelSlowCoordinator._parse_device_status(DEVICE_STATE)
    assert status == {
        "voltage_main": 24.1,
        "voltage_cpu": 3.31,
        "voltage_backup": 3.05,
        "temp_cpu_base": 41.5,
        "temp_cpu_host": 48.0,
        "supply_can1": "OK",
        "supply_can2": "Overload",
        "uptime_days": 45.5,
        "serial_errors": 6,
        "serial_errors_detail": {"errors": 1, "crc_errors": 2, "violations": 3},
    }
    odd = InnoxelSlowCoordinator._parse_device_status(
        envelope(
            "getDeviceState",
            "<u:statisticsTotalRunTime>three days</u:statisticsTotalRunTime>"
            "<u:statisticsSerialRx>12345</u:statisticsSerialRx><u:baseVoltageMain/>",
        )
    )
    assert odd == {}


def test_time_switch_answers() -> None:
    from .common import TIME_SWITCHES

    # a module without a state element and one with an unusable index are left out
    assert InnoxelSlowCoordinator._parse_time_switch_state(TIME_SWITCHES) == {0: "enabled", 1: "disabled"}
    assert NS in TIME_SWITCHES
