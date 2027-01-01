"""The entities of every platform: what they show for the answers of the faked
master, and which request every command becomes. Nothing is switched: the
fake only records the commands.
"""
from __future__ import annotations

import asyncio
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.innoxel import cover as cover_module
from custom_components.innoxel import switch as switch_module
from custom_components.innoxel.const import DOMAIN

from .common import ENTRY_ID, FakeClient, call, faked_master, get_entity, make_entry, module, refresh, setup_master

P = "innoxel_master_3_"


# --- switch ---------------------------------------------------------------

async def test_switches_toggle_only_when_the_state_differs(hass: HomeAssistant, enable_custom_integrations) -> None:
    """An output is switched with a toggle: sent only if the wanted state is not there yet."""
    entry, client = await setup_master(hass)
    on, off, virtual = f"switch.{P}o10_0_licht_kuche", f"switch.{P}o10_2_steckdose_buro", f"switch.{P}o21_0_szene_abend"
    assert hass.states.get(on).state == "on"
    assert hass.states.get(off).state == "off"
    # the master reports no state for this module: not known, rather than off
    assert hass.states.get(virtual).state == "unknown"
    # the channel without a name and the module that is neither switch nor status output have no entity
    registry = er.async_get(hass)
    unique_ids = {item.unique_id for item in er.async_entries_for_config_entry(registry, entry.entry_id)}
    assert f"innoxel_{ENTRY_ID}_switch_10_1" not in unique_ids
    assert not any("_30_" in unique_id for unique_id in unique_ids)

    await call(hass, "switch", "turn_on", on)
    await call(hass, "switch", "turn_off", off)
    assert client.commands() == []

    await call(hass, "switch", "turn_on", off)
    assert client.commands() == [("trigger_out_module", 10, 2, "toggle")]
    assert hass.states.get(off).state == "on"
    await call(hass, "switch", "turn_off", off)
    assert client.commands()[1:] == [("trigger_out_module", 10, 2, "toggle")]
    # every command is followed by a state poll
    assert client.calls[-1][0] == "get_state"


async def test_two_commands_at_once_toggle_once(hass: HomeAssistant, enable_custom_integrations) -> None:
    """Two automations switch the same output on: the second toggle would switch it off again."""
    entry, client = await setup_master(hass)
    off = f"switch.{P}o10_2_steckdose_buro"
    await asyncio.gather(*(call(hass, "switch", "turn_on", off) for _ in range(3)))
    assert client.commands() == [("trigger_out_module", 10, 2, "toggle")]
    assert hass.states.get(off).state == "on"


async def test_a_switch_reads_the_state_before_it_toggles(hass: HomeAssistant, enable_custom_integrations) -> None:
    """The wall button was pressed after the last poll: the output is on already."""
    entry, client = await setup_master(hass)
    off = f"switch.{P}o10_2_steckdose_buro"
    client.outputs[("masterOutModule", 10)][2] = "on"
    assert hass.states.get(off).state == "off"
    await call(hass, "switch", "turn_on", off)
    assert client.commands() == []
    assert hass.states.get(off).state == "on"


async def test_a_switch_waits_until_the_output_follows(hass: HomeAssistant, enable_custom_integrations) -> None:
    """The next command must not see the state from before the toggle."""
    entry, client = await setup_master(hass)
    off = f"switch.{P}o10_2_steckdose_buro"
    channels = client.outputs[("masterOutModule", 10)]
    reads = 0
    read = client.get_state

    async def slow_output(event_module: int, channel: int, event: str = "toggle") -> None:
        client.calls.append(("trigger_out_module", event_module, channel, event))

    async def late_state(blind_modules=None) -> str:
        nonlocal reads
        if client.commands():
            reads += 1
            if reads == 3:
                channels[2] = "on"
        return await read(blind_modules)

    with (
        patch.object(client, "trigger_out_module", slow_output),
        patch.object(client, "get_state", late_state),
        patch.object(switch_module, "_SETTLE_STEP", 0),
    ):
        await asyncio.gather(call(hass, "switch", "turn_on", off), call(hass, "switch", "turn_on", off))
    assert client.commands() == [("trigger_out_module", 10, 2, "toggle")]


async def test_an_output_that_never_follows_does_not_block(hass: HomeAssistant, enable_custom_integrations) -> None:
    """E.g. a virtual output that resets itself at once."""
    entry, client = await setup_master(hass)
    off = f"switch.{P}o10_2_steckdose_buro"

    async def nothing_happens(*args) -> None:
        client.calls.append(("trigger_out_module", *args, "toggle"))

    client.calls.clear()
    with patch.object(client, "trigger_out_module", nothing_happens), patch.object(switch_module, "_SETTLE_STEP", 0):
        await call(hass, "switch", "turn_on", off)
    assert client.commands() == [("trigger_out_module", 10, 2, "toggle")]
    assert len(client.calls) == 1 + 1 + 1 + switch_module._SETTLE_TRIES


async def test_a_switch_command_stopped_halfway_is_finished_first(hass: HomeAssistant, enable_custom_integrations) -> None:
    """A script in restart mode is cancelled while its toggle is on the way, then switches on again."""
    entry, client = await setup_master(hass)
    off = f"switch.{P}o10_2_steckdose_buro"
    entity = get_entity(hass, off)
    toggle, sent, arrive = client.trigger_out_module, asyncio.Event(), asyncio.Event()

    async def arrive_late(*args) -> None:
        await arrive.wait()
        await toggle(*args)

    async def under_way(*args) -> None:
        # as on the worker thread: the request goes out even if nobody waits for it any more
        sent.set()
        await asyncio.shield(hass.async_create_task(arrive_late(*args)))

    with patch.object(client, "trigger_out_module", under_way):
        first = asyncio.create_task(entity.async_turn_on())
        await sent.wait()
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        second = asyncio.create_task(entity.async_turn_on())
        for _ in range(5):
            await asyncio.sleep(0)
        arrive.set()
        await second
        await hass.async_block_till_done()
    assert client.commands() == [("trigger_out_module", 10, 2, "toggle")]
    assert client.outputs[("masterOutModule", 10)][2] == "on"


async def test_nothing_is_switched_without_a_state(hass: HomeAssistant, enable_custom_integrations) -> None:
    """The channel is missing from the answer, or the read before the toggle fails."""
    entry, client = await setup_master(hass)
    on = f"switch.{P}o10_0_licht_kuche"
    for service in ("turn_on", "turn_off"):
        with pytest.raises(HomeAssistantError) as caught:
            await call(hass, "switch", service, f"switch.{P}o21_0_szene_abend")
        assert caught.value.translation_key == "output_state_unknown"
        assert caught.value.translation_placeholders == {"entity": "[o21-0] Szene Abend"}
    client.fail["get_state"] = OSError("timed out")
    with pytest.raises(HomeAssistantError) as caught:
        await call(hass, "switch", "turn_off", on)
    assert caught.value.translation_key == "output_state_unknown"
    assert client.commands() == []


async def test_time_switches_are_enabled_and_disabled(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)
    garden, unnamed = f"switch.{P}s1_garten", f"switch.{P}s2_zeitschaltuhr"
    assert hass.states.get(garden).state == "on"
    assert hass.states.get(unnamed).state == "off"
    await call(hass, "switch", "turn_off", garden)
    await call(hass, "switch", "turn_on", unnamed)
    assert client.commands() == [("set_time_switch_state", 0, False), ("set_time_switch_state", 1, True)]


# --- light ----------------------------------------------------------------

async def test_dimmers_show_and_set_the_brightness_in_percent(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)
    table, room = f"light.{P}d01_0_esstisch", f"light.{P}d01_2_stube"
    state = hass.states.get(table)
    assert state.state == "on"
    assert state.attributes["brightness"] == 128  # 50 %
    assert state.attributes["bezeichnung"] == "Esstisch"
    assert hass.states.get(room).state == "off"

    await call(hass, "light", "turn_on", room)
    await call(hass, "light", "turn_on", room, brightness=128)
    await call(hass, "light", "turn_on", room, brightness=1)  # never 0: that would switch off
    await call(hass, "light", "turn_off", table)
    assert client.commands() == [
        ("set_dim_value", 1, 2, 100),
        ("set_dim_value", 1, 2, 50),
        ("set_dim_value", 1, 2, 1),
        ("set_dim_value", 1, 0, 0),
    ]

    client.outputs[("masterDimModule", 1)] = {0: "dim", 2: "100"}
    await refresh(hass, entry)
    assert hass.states.get(table).state == "off"  # a value that is no number
    assert hass.states.get(room).attributes["brightness"] == 255
    assert get_entity(hass, room).extra_state_attributes == {"bezeichnung": "Stube"}
    get_entity(hass, room)._description = ""
    assert get_entity(hass, room).extra_state_attributes == {}


# --- cover ----------------------------------------------------------------

async def test_a_blind_with_a_virtual_input_pair_travels_fully(hass: HomeAssistant, enable_custom_integrations) -> None:
    """Open, close and stop are short presses of the virtual keys."""
    entry, client = await setup_master(hass)
    blind = f"cover.{P}o02_k0_stube_sud"
    state = hass.states.get(blind)
    # the master reports neither position nor movement
    assert state.state == "unknown"
    assert state.attributes["bezeichnung"] == "Stube Süd"

    await call(hass, "cover", "open_cover", blind)
    assert client.commands() == [("trigger_in_module", 174, 0, "autoImpulse")]
    # the same direction again while it travels: the press stops it, and stop then has nothing to do
    await call(hass, "cover", "open_cover", blind)
    await call(hass, "cover", "stop_cover", blind)
    assert client.commands() == [("trigger_in_module", 174, 0, "autoImpulse")] * 2

    client.calls.clear()
    await call(hass, "cover", "close_cover", blind)
    await call(hass, "cover", "stop_cover", blind)
    assert client.commands() == [("trigger_in_module", 174, 1, "autoImpulse")] * 2
    await call(hass, "cover", "close_cover", blind)
    await call(hass, "cover", "close_cover", blind)
    await call(hass, "cover", "stop_cover", blind)
    assert client.commands() == [("trigger_in_module", 174, 1, "autoImpulse")] * 4

    client.calls.clear()
    await call(hass, "cover", "open_cover", blind)
    await call(hass, "cover", "stop_cover", blind)
    assert client.commands() == [("trigger_in_module", 174, 0, "autoImpulse")] * 2


async def test_stop_long_after_the_start_sends_nothing(hass: HomeAssistant, enable_custom_integrations) -> None:
    """After the travel time a press would start the blind again instead of stopping it."""
    entry, client = await setup_master(hass)
    blind = f"cover.{P}o02_k0_stube_sud"
    entity = get_entity(hass, blind)
    await call(hass, "cover", "close_cover", blind)
    entity._last_move_ts -= cover_module._MOVE_TIMEOUT + 5
    await call(hass, "cover", "stop_cover", blind)
    assert client.commands() == [("trigger_in_module", 174, 1, "autoImpulse")]
    # and the same direction again is a new travel, not a stop
    entity._last_direction = "down"
    entity._last_move_ts = cover_module.time.monotonic() - cover_module._MOVE_TIMEOUT - 5
    await call(hass, "cover", "close_cover", blind)
    assert client.commands() == [("trigger_in_module", 174, 1, "autoImpulse")] * 2
    assert get_entity(hass, blind)._last_direction == "down"
    assert get_entity(hass, blind)._channels() == {}


async def test_a_blind_without_virtual_inputs_is_pulsed_on_its_outputs(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)
    blind = f"cover.{P}o02_k1_kuche"
    await call(hass, "cover", "open_cover", blind)
    assert client.commands() == [("trigger_out_module", 2, 2, "set"), ("trigger_out_module", 2, 2, "clear")]
    await call(hass, "cover", "stop_cover", blind)
    assert client.commands()[2:] == [("trigger_out_module", 2, 2, "clear")]
    client.calls.clear()
    await call(hass, "cover", "close_cover", blind)
    assert client.commands() == [("trigger_out_module", 2, 3, "set"), ("trigger_out_module", 2, 3, "clear")]
    await call(hass, "cover", "stop_cover", blind)
    assert client.commands()[2:] == [("trigger_out_module", 2, 3, "clear")]
    get_entity(hass, blind)._description = ""
    assert get_entity(hass, blind).extra_state_attributes == {}


async def test_a_pulsed_output_is_always_released(hass: HomeAssistant, enable_custom_integrations) -> None:
    """An output left set is a held key: the blind would run on."""
    entry, client = await setup_master(hass)
    blind = f"cover.{P}o02_k1_kuche"
    entity = get_entity(hass, blind)

    # the script is stopped while the output is set
    pulse = asyncio.create_task(entity.async_open_cover())
    while not client.commands():
        await asyncio.sleep(0)
    pulse.cancel()
    with pytest.raises(asyncio.CancelledError):
        await pulse
    await hass.async_block_till_done()
    assert client.commands() == [("trigger_out_module", 2, 2, "set"), ("trigger_out_module", 2, 2, "clear")]

    # the first "clear" does not get through
    client.calls.clear()
    send, failed = client.trigger_out_module, []

    async def one_clear_fails(module_index: int, channel: int, event: str) -> None:
        await send(module_index, channel, event)
        if event == "clear" and not failed:
            failed.append(event)
            raise TimeoutError("timed out")

    with patch.object(client, "trigger_out_module", one_clear_fails):
        await call(hass, "cover", "close_cover", blind)
    assert client.commands() == [
        ("trigger_out_module", 2, 3, "set"), ("trigger_out_module", 2, 3, "clear"), ("trigger_out_module", 2, 3, "clear"),
    ]


async def test_motor_g2_blinds_have_position_and_tilt(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)
    blind = f"cover.{P}b03_0_lamellen_buro"
    state = hass.states.get(blind)
    assert state.state == "open"
    assert state.attributes["current_position"] == 75  # raw 250 of 1000, 0 = open
    assert state.attributes["current_tilt_position"] == 0
    assert (state.attributes["raw_position"], state.attributes["raw_tilt"]) == (250, 1000)

    await call(hass, "cover", "open_cover", blind)
    await call(hass, "cover", "close_cover", blind)
    await call(hass, "cover", "set_cover_position", blind, position=30)
    await call(hass, "cover", "open_cover_tilt", blind)
    await call(hass, "cover", "close_cover_tilt", blind)
    await call(hass, "cover", "set_cover_tilt_position", blind, tilt_position=40)
    await call(hass, "cover", "stop_cover", blind)
    await call(hass, "cover", "stop_cover_tilt", blind)
    assert client.commands() == [
        ("set_blind_position", 3, 0, 0, None),
        ("set_blind_position", 3, 0, 1000, None),
        ("set_blind_position", 3, 0, 700, None),
        ("set_blind_position", 3, 0, None, 0),
        ("set_blind_position", 3, 0, None, 1000),
        ("set_blind_position", 3, 0, None, 600),
        ("halt_blind", 3, 0),
        ("halt_blind", 3, 0),
    ]

    client.outputs[("masterBlindModule", 3)] = {0: (1000, -1)}
    await refresh(hass, entry)
    state = hass.states.get(blind)
    assert state.state == "closed"
    assert state.attributes["current_position"] == 0
    assert "current_tilt_position" not in state.attributes or state.attributes["current_tilt_position"] is None

    # position unknown, e.g. after the blind was moved by hand
    client.outputs[("masterBlindModule", 3)] = {0: (-1, -1)}
    await refresh(hass, entry)
    assert hass.states.get(blind).state == "unknown"
    client.outputs[("masterBlindModule", 3)] = {}
    await refresh(hass, entry)
    assert hass.states.get(blind).state == "unknown"
    assert get_entity(hass, blind).extra_state_attributes == {"raw_position": None, "raw_tilt": None}


# --- climate --------------------------------------------------------------

async def test_room_climate_shows_temperatures_and_what_the_valve_does(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)
    first, second = f"climate.{P}raumklima_1", f"climate.{P}raumklima_2"
    state = hass.states.get(first)
    assert state.state == "heat"
    assert state.attributes["current_temperature"] == 21.0
    assert state.attributes["temperature"] == 22.0
    assert (state.attributes["min_temp"], state.attributes["max_temp"]) == (5.0, 28.0)
    assert state.attributes["hvac_action"] == "heating"
    # valve closed: idle, although the controller is in heating mode
    assert hass.states.get(second).attributes["hvac_action"] == "idle"

    for valve, operating, action in (
        (True, "cooling", "cooling"),
        (True, "", "heating"),
        (None, "heating", "heating"),  # firmware without a valve state
        (None, "Cooling", "cooling"),
        (None, "", "idle"),
        (None, None, "idle"),
        (False, "cooling", "idle"),
    ):
        client.room_climate[0].update(valve_open=valve, operating_state=operating)
        await refresh(hass, entry)
        assert hass.states.get(first).attributes["hvac_action"] == action, (valve, operating)

    await call(hass, "climate", "set_temperature", first, temperature=23.5)
    assert client.commands() == [("set_room_climate_temperature", 0, 23.5)]
    # without a temperature nothing is sent
    await get_entity(hass, first).async_set_temperature()
    assert client.commands() == [("set_room_climate_temperature", 0, 23.5)]

    # a thermostat that stops answering: no values, the entity stays
    del client.room_climate[0]
    await refresh(hass, entry)
    assert hass.states.get(first).attributes["current_temperature"] is None


# --- number ---------------------------------------------------------------

async def test_setback_temperatures_are_numbers(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)
    night = f"number.{P}raumklima_1_nachtabsenkung"
    state = hass.states.get(night)
    assert state.state == "2.0"
    assert (state.attributes["min"], state.attributes["max"], state.attributes["step"]) == (5.0, 28.0, 0.5)
    assert hass.states.get(f"number.{P}raumklima_2_abwesenheit_kuhlen").state == "3.0"

    await call(hass, "number", "set_value", night, value=6.5)
    await call(hass, "number", "set_value", f"number.{P}raumklima_2_sollwert_kuhlen", value=26)
    assert client.commands() == [
        ("set_room_climate_value", 0, "nightSetbackTemperatureHeating", 6.5),
        ("set_room_climate_value", 1, "setTemperatureCooling", 26.0),
    ]


async def test_without_cooling_there_are_no_cooling_numbers(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, _ = await setup_master(hass, cooling=False)
    registry = er.async_get(hass)
    numbers = sorted(
        item.entity_id for item in er.async_entries_for_config_entry(registry, entry.entry_id) if item.domain == "number"
    )
    assert numbers == [
        f"number.{P}buro_licht_fuhler_kalibrierung",
        f"number.{P}raumklima_1_abwesenheit",
        f"number.{P}raumklima_1_nachtabsenkung",
        f"number.{P}raumklima_2_abwesenheit",
        f"number.{P}raumklima_2_nachtabsenkung",
    ]


async def test_the_sensor_calibration_of_a_push_button_unit(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)
    calibration = f"number.{P}buro_licht_fuhler_kalibrierung"
    state = hass.states.get(calibration)
    assert state.state == "-3.0"
    assert (state.attributes["temperature"], state.attributes["module"]) == (21.3, 54)
    assert state.attributes["unit_of_measurement"] == "K"

    # the unit keeps the value at once
    client.room_sensors[54]["calibration"] = -2.5
    with patch("custom_components.innoxel.number.CALIBRATION_SETTLE_SECONDS", 0):
        await call(hass, "number", "set_value", calibration, value=-2.5)
    assert client.commands() == [("set_room_sensor_calibration", 54, -2.5)]

    # the unit keeps another value: reported with a translated message
    with (
        patch("custom_components.innoxel.number.CALIBRATION_SETTLE_SECONDS", 0),
        patch("custom_components.innoxel.number.CALIBRATION_ATTEMPTS", 2),
        pytest.raises(HomeAssistantError) as caught,
    ):
        await call(hass, "number", "set_value", calibration, value=-5.0)
    error = caught.value
    assert str(error).startswith("The push-button unit did not keep the calibration: it shows -2.5 K instead of -5.0 K.")
    assert (error.translation_domain, error.translation_key) == (DOMAIN, "calibration_not_kept")
    assert error.translation_placeholders == {"stored": "-2.5", "wanted": "-5.0", "minimum": "-5"}

    # a unit that no longer answers: unavailable
    client.room_sensors.clear()
    await refresh(hass, entry)
    assert hass.states.get(calibration).state == "unavailable"


# --- sensor ---------------------------------------------------------------

async def test_weather_room_and_diagnostic_sensors(
    hass: HomeAssistant, enable_custom_integrations, all_entities_enabled
) -> None:
    entry, client = await setup_master(hass)

    def value(name: str) -> str:
        return hass.states.get(f"sensor.{P}{name}").state

    assert value("wetterstation_temperatur") == "12.5"
    assert value("wetterstation_gefuhlte_temperatur") == "11.0"
    assert float(value("wetterstation_wind")) == pytest.approx(10.8)  # 3 m/s, shown in km/h
    assert (value("wetterstation_sonne_ost"), value("wetterstation_sonne_sud")) == ("1000.0", "2000.0")
    assert value("wetterstation_sonne_west") == "unknown"  # no number in the answer
    assert value("wetterstation_dammerung_lux") == "150.0"

    assert (value("raumklima_1_ist_temp"), value("raumklima_2_ist_temp")) == ("21.0", "22.0")
    assert value("raumklima_1_soll_temp") == "22.0"

    assert (value("diagnose_speisung"), value("diagnose_spannung_cpu")) == ("24.1", "3.31")
    assert value("diagnose_spannung_backup_batterie") == "3.05"
    assert value("diagnose_spannung_tastenmatrix") == "unknown"
    assert (value("diagnose_temperatur_basis_cpu"), value("diagnose_temperatur_host_cpu")) == ("41.5", "48.0")
    assert value("diagnose_uptime") == "45.5"
    errors = hass.states.get(f"sensor.{P}diagnose_can_serielle_fehler")
    assert errors.state == "6"
    assert (errors.attributes["errors"], errors.attributes["crc_errors"], errors.attributes["violations"]) == (1, 2, 3)
    assert "errors" not in hass.states.get(f"sensor.{P}diagnose_uptime").attributes

    info = hass.states.get(f"sensor.{P}diagnose_gerateinfo")
    assert info.state == "Example house"
    assert {key: info.attributes[key] for key in ("modell", "hersteller", "mac", "uuid", "standort", "installation", "firmware", "hardware")} == {
        "modell": "Master 3",
        "hersteller": "INNOXEL",
        "mac": "00:11:22:33:44:55",
        "uuid": "innoxel-test",
        "standort": "Example house",
        "installation": "Example street",
        "firmware": "1.11.0.0 (Base 1.4.0.0)",
        "hardware": "2.0",
    }


async def test_secondary_diagnostics_are_disabled_on_a_new_installation(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, _ = await setup_master(hass)
    registry = er.async_get(hass)
    disabled = sorted(
        item.entity_id for item in er.async_entries_for_config_entry(registry, entry.entry_id) if item.disabled_by is not None
    )
    assert disabled == [
        f"sensor.{P}diagnose_spannung_cpu",
        f"sensor.{P}diagnose_spannung_tastenmatrix",
        f"sensor.{P}diagnose_temperatur_basis_cpu",
        f"sensor.{P}diagnose_temperatur_host_cpu",
    ]
    assert all(registry.async_get(entity_id).disabled_by is er.RegistryEntryDisabler.INTEGRATION for entity_id in disabled)
    assert hass.states.get(disabled[0]) is None


async def test_an_entity_that_exists_already_stays_enabled(hass: HomeAssistant, enable_custom_integrations) -> None:
    """Disabled by default concerns new installations only."""
    hass.config.language = "de"
    entry = make_entry(hass)
    registry = er.async_get(hass)
    existing = registry.async_get_or_create(
        "sensor", DOMAIN, f"innoxel_{ENTRY_ID}_diag_temp_cpu_host", config_entry=entry,
        suggested_object_id="innoxel_diag_temp_cpu_host",
    )
    assert existing.disabled_by is None
    with faked_master(FakeClient()):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert registry.async_get(existing.entity_id).disabled_by is None
    # the entity id from an older version is kept
    assert hass.states.get("sensor.innoxel_diag_temp_cpu_host").state == "48.0"


async def test_a_master_without_a_location_shows_its_model(hass: HomeAssistant, enable_custom_integrations) -> None:
    client = FakeClient()
    client.fail["get_device_identity_list"] = OSError("no answer")
    await setup_master(hass, client)
    info = hass.states.get(f"sensor.{P}diagnose_gerateinfo")
    assert info.state == "unknown"
    assert info.attributes["uuid"] is None and info.attributes["standort"] is None


# --- binary sensor --------------------------------------------------------

async def test_status_outputs_valves_alarms_weather_and_bus_supply(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)

    def state(name: str):
        return hass.states.get(f"binary_sensor.{P}{name}")

    # outputs of an In 8 / Out 8 module and of a module above index 45
    assert state("o12_0_led_eingang").state == "on"
    assert state("o50_3_meldung_garage").state == "off"
    # a channel named with a blank, and the switch module above index 45, are no status outputs
    registry = er.async_get(hass)
    unique_ids = {item.unique_id for item in er.async_entries_for_config_entry(registry, entry.entry_id)}
    assert f"innoxel_{ENTRY_ID}_binary_12_1" not in unique_ids
    assert f"innoxel_{ENTRY_ID}_binary_47_0" not in unique_ids and f"innoxel_{ENTRY_ID}_switch_47_0" in unique_ids

    assert (state("raumklima_1_ventil").state, state("raumklima_2_ventil").state) == ("on", "off")
    assert state("raumklima_1_alarm").state == "off"
    alarm = state("raumklima_2_alarm")
    assert alarm.state == "on" and alarm.attributes["alarm_state"] == "sensorFailure"

    rain = state("wetterstation_regen")
    assert rain.state == "off" and rain.attributes["raw_value"] == "dry"
    assert state("wetterstation_dammerung").state == "on"
    error = state("wetterstation_sensor_fehler")
    assert error.state == "off"
    assert {key: error.attributes[key] for key in ("module_state", "address_conflict", "missing_parameters", "lonely")} == {
        "module_state": "undefined", "address_conflict": "no", "missing_parameters": "no", "lonely": "no",
    }

    assert state("diagnose_can1_versorgung").state == "off"
    supply = state("diagnose_can2_versorgung")
    assert supply.state == "on" and supply.attributes["raw_state"] == "Overload"
    # the master did not report this one
    assert state("diagnose_com1_intern").state == "unknown"

    client.outputs[("masterOutModule", 12)] = {}
    client.weather = client.weather.replace('value="dry"', 'value="rain"').replace('lonley="no"', 'lonley="yes"')
    del client.room_climate[1]
    await refresh(hass, entry)
    assert state("o12_0_led_eingang").state == "unknown"
    assert state("wetterstation_regen").state == "on"
    assert state("wetterstation_sensor_fehler").state == "on"
    assert state("raumklima_2_alarm").state == "unknown"
    assert state("raumklima_2_ventil").state == "unknown"


# --- cover: pairing with the virtual input channels -------------------------

def _motor(index: int, *names: str) -> str:
    channels = {}
    for pair, name in enumerate(names):
        channels[pair * 2] = f"{name} auf"
        channels[pair * 2 + 1] = f"{name} ab"
    return module("masterOutModule", index, channels, name=f"Motor {index}", description="Motor 4 x 230 VAC")


def _virtual(index: int, *names: str) -> str:
    channels = {}
    for pair, name in enumerate(names):
        channels[pair * 2] = f"{name} auf"
        channels[pair * 2 + 1] = f"{name} ab"
    return module("masterInModule", index, channels, name="Virtuell", description="Virtuell")


async def _setup_blinds(hass: HomeAssistant, *modules: str) -> FakeClient:
    client = FakeClient()
    client.identity_modules = list(modules)
    await setup_master(hass, client)
    client.calls.clear()
    return client


async def test_a_blind_is_not_paired_with_the_keys_of_its_neighbour(hass: HomeAssistant, enable_custom_integrations) -> None:
    """"Storen Büro 1" has no keys of its own: the keys of "Storen Büro 2" would move the wrong blind."""
    client = await _setup_blinds(hass, _motor(2, "Storen Büro 1", "Storen Büro 2"), _virtual(174, "Storen Büro 2"))
    await call(hass, "cover", "open_cover", f"cover.{P}o02_k0_storen_buro_1")
    assert client.commands() == [("trigger_out_module", 2, 0, "set"), ("trigger_out_module", 2, 0, "clear")]
    client.calls.clear()
    await call(hass, "cover", "open_cover", f"cover.{P}o02_k1_storen_buro_2")
    assert client.commands() == [("trigger_in_module", 174, 0, "autoImpulse")]


async def test_a_blind_is_not_paired_with_keys_of_another_number(hass: HomeAssistant, enable_custom_integrations) -> None:
    """Also when the other blind is not on a motor module of its own."""
    client = await _setup_blinds(hass, _motor(2, "Storen Büro 1"), _virtual(174, "Storen Büro 2"))
    await call(hass, "cover", "close_cover", f"cover.{P}o02_k0_storen_buro_1")
    assert client.commands() == [("trigger_out_module", 2, 1, "set"), ("trigger_out_module", 2, 1, "clear")]


async def test_keys_with_exactly_the_name_of_the_blind_win(hass: HomeAssistant, enable_custom_integrations) -> None:
    """"Bad OG" contains every word of "Bad" too, and comes first in the configuration."""
    client = await _setup_blinds(hass, _motor(2, "Bad"), _virtual(174, "Bad OG", "Bad"))
    await call(hass, "cover", "open_cover", f"cover.{P}o02_k0_bad")
    assert client.commands() == [("trigger_in_module", 174, 2, "autoImpulse")]


async def test_two_blinds_of_the_same_name_do_not_share_the_keys(hass: HomeAssistant, enable_custom_integrations) -> None:
    client = await _setup_blinds(hass, _motor(2, "Storen Büro"), _motor(3, "Storen Büro"), _virtual(174, "Storen Büro"))
    await call(hass, "cover", "open_cover", f"cover.{P}o02_k0_storen_buro")
    assert client.commands() == [("trigger_in_module", 174, 0, "autoImpulse")]
    client.calls.clear()
    await call(hass, "cover", "open_cover", f"cover.{P}o03_k0_storen_buro")
    assert client.commands() == [("trigger_out_module", 3, 0, "set"), ("trigger_out_module", 3, 0, "clear")]


# --- cover: what is remembered of a travel -----------------------------------

async def test_the_other_direction_after_the_travel_time_starts_a_travel(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)
    blind = f"cover.{P}o02_k0_stube_sud"
    entity = get_entity(hass, blind)
    await call(hass, "cover", "open_cover", blind)
    entity._last_move_ts -= cover_module._MOVE_TIMEOUT + 5
    await call(hass, "cover", "close_cover", blind)
    assert entity._last_direction == "down"
    await call(hass, "cover", "stop_cover", blind)
    assert client.commands() == [
        ("trigger_in_module", 174, 0, "autoImpulse"), ("trigger_in_module", 174, 1, "autoImpulse"),
        ("trigger_in_module", 174, 1, "autoImpulse"),
    ]
