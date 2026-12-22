"""A command the master does not take: the user gets one translated error
(`command_failed`) instead of the raw exception, and the request that failed
is exactly the one that was sent before. The faked master records a command
first and then refuses it.
"""
from __future__ import annotations

from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.innoxel.const import DOMAIN
from custom_components.innoxel.errors import command_errors
from custom_components.innoxel.soap_client import InnoxelClientClosed, InnoxelCommandError

from .common import FakeClient, auth_error, call, get_entity, setup_master

P = "innoxel_master_3_"
DEVICE = "INNOXEL Master 3"


async def failing(hass: HomeAssistant, client: FakeClient, method: str, domain: str, service: str, entity_id: str, name: str, **data):
    """Call a service whose request the master refuses; returns the commands sent."""
    client.calls.clear()
    client.fail[method] = OSError("no route to host")
    with pytest.raises(HomeAssistantError) as caught:
        await call(hass, domain, service, entity_id, **data)
    del client.fail[method]
    error = caught.value
    assert type(error) is HomeAssistantError
    assert isinstance(error.__cause__, OSError)
    assert str(error) == f"Innoxel command for {DEVICE} {name} failed: no route to host"
    assert (error.translation_domain, error.translation_key) == (DOMAIN, "command_failed")
    assert error.translation_placeholders == {"entity": f"{DEVICE} {name}", "error": "no route to host"}
    return client.commands()


async def test_switch(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)
    off, on = f"switch.{P}o10_2_steckdose_buro", f"switch.{P}o10_0_licht_kuche"
    sent = await failing(hass, client, "trigger_out_module", "switch", "turn_on", off, "[o10-2] Steckdose Büro")
    assert sent == [("trigger_out_module", 10, 2, "toggle")]
    sent = await failing(hass, client, "trigger_out_module", "switch", "turn_off", on, "[o10-0] Licht Küche")
    assert sent == [("trigger_out_module", 10, 0, "toggle")]
    garden = f"switch.{P}s1_garten"
    sent = await failing(hass, client, "set_time_switch_state", "switch", "turn_off", garden, "S1: Garten")
    assert sent == [("set_time_switch_state", 0, False)]
    sent = await failing(hass, client, "set_time_switch_state", "switch", "turn_on", garden, "S1: Garten")
    assert sent == [("set_time_switch_state", 0, True)]
    # nothing is swallowed: the state is what the master reports
    assert hass.states.get(off).state == "off"


async def test_light(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)
    room = f"light.{P}d01_2_stube"
    sent = await failing(hass, client, "set_dim_value", "light", "turn_on", room, "[d01-2] Stube", brightness=128)
    assert sent == [("set_dim_value", 1, 2, 50)]
    sent = await failing(hass, client, "set_dim_value", "light", "turn_off", room, "[d01-2] Stube")
    assert sent == [("set_dim_value", 1, 2, 0)]


async def test_cover_with_virtual_inputs(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)
    blind, name = f"cover.{P}o02_k0_stube_sud", "[o02-k0] Stube Süd"
    sent = await failing(hass, client, "trigger_in_module", "cover", "open_cover", blind, name)
    assert sent == [("trigger_in_module", 174, 0, "autoImpulse")]
    # the failed press is not remembered as a travel
    assert get_entity(hass, blind)._last_direction is None
    sent = await failing(hass, client, "trigger_in_module", "cover", "close_cover", blind, name)
    assert sent == [("trigger_in_module", 174, 1, "autoImpulse")]
    assert get_entity(hass, blind)._last_direction is None

    await call(hass, "cover", "close_cover", blind)
    sent = await failing(hass, client, "trigger_in_module", "cover", "stop_cover", blind, name)
    assert sent == [("trigger_in_module", 174, 1, "autoImpulse")]
    # the stop did not get through: the blind still counts as travelling down
    assert get_entity(hass, blind)._last_direction == "down"


async def test_cover_pulsed_on_its_outputs(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)
    blind, name = f"cover.{P}o02_k1_kuche", "[o02-k1] Küche"
    # the output is released all the same (tried twice): the failed "set" may have arrived
    sent = await failing(hass, client, "trigger_out_module", "cover", "open_cover", blind, name)
    assert sent == [("trigger_out_module", 2, 2, "set"), *[("trigger_out_module", 2, 2, "clear")] * 2]
    sent = await failing(hass, client, "trigger_out_module", "cover", "close_cover", blind, name)
    assert sent == [("trigger_out_module", 2, 3, "set"), *[("trigger_out_module", 2, 3, "clear")] * 2]
    await call(hass, "cover", "open_cover", blind)
    sent = await failing(hass, client, "trigger_out_module", "cover", "stop_cover", blind, name)
    assert sent == [("trigger_out_module", 2, 2, "clear")] * 2


async def test_motor_g2_blind(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)
    blind, name = f"cover.{P}b03_0_lamellen_buro", "[b03-0] Lamellen Büro"
    for service, data, sent_now in (
        ("open_cover", {}, ("set_blind_position", 3, 0, 0, None)),
        ("close_cover", {}, ("set_blind_position", 3, 0, 1000, None)),
        ("set_cover_position", {"position": 30}, ("set_blind_position", 3, 0, 700, None)),
        ("open_cover_tilt", {}, ("set_blind_position", 3, 0, None, 0)),
        ("close_cover_tilt", {}, ("set_blind_position", 3, 0, None, 1000)),
        ("set_cover_tilt_position", {"tilt_position": 40}, ("set_blind_position", 3, 0, None, 600)),
    ):
        assert await failing(hass, client, "set_blind_position", "cover", service, blind, name, **data) == [sent_now]
    for service in ("stop_cover", "stop_cover_tilt"):
        assert await failing(hass, client, "halt_blind", "cover", service, blind, name) == [("halt_blind", 3, 0)]


async def test_climate(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)
    sent = await failing(
        hass, client, "set_room_climate_temperature", "climate", "set_temperature", f"climate.{P}raumklima_1", "Raumklima 1",
        temperature=23.5,
    )
    assert sent == [("set_room_climate_temperature", 0, 23.5)]


async def test_number(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, client = await setup_master(hass)
    sent = await failing(
        hass, client, "set_room_climate_value", "number", "set_value", f"number.{P}raumklima_1_nachtabsenkung",
        "Raumklima 1 Nachtabsenkung", value=6.5,
    )
    assert sent == [("set_room_climate_value", 0, "nightSetbackTemperatureHeating", 6.5)]

    calibration, name = f"number.{P}buro_licht_fuhler_kalibrierung", "Büro Licht Fühler-Kalibrierung"
    with patch("custom_components.innoxel.number.CALIBRATION_SETTLE_SECONDS", 0):
        sent = await failing(hass, client, "set_room_sensor_calibration", "number", "set_value", calibration, name, value=-2.5)
        assert sent == [("set_room_sensor_calibration", 54, -2.5)]
        # written, but the value cannot be read back
        sent = await failing(hass, client, "get_room_sensor_state", "number", "set_value", calibration, name, value=-2.5)
        assert sent == [("set_room_sensor_calibration", 54, -2.5)]


@pytest.mark.parametrize("error", [auth_error(), InnoxelClientClosed("Innoxel SOAP client is closed"), InnoxelCommandError("the master refused the command: 801"), ValueError("Calibration out of range: 99")])
async def test_what_else_the_client_raises(hass: HomeAssistant, enable_custom_integrations, error: Exception) -> None:
    """Rejected credentials, a client closed by an unload, an error in the answer, a value the client refuses to send."""
    entry, client = await setup_master(hass)
    client.fail["set_dim_value"] = error
    with pytest.raises(HomeAssistantError) as caught:
        await call(hass, "light", "turn_off", f"light.{P}d01_0_esstisch")
    assert caught.value.translation_key == "command_failed"
    assert caught.value.__cause__ is error
    assert caught.value.translation_placeholders == {"entity": f"{DEVICE} [d01-0] Esstisch", "error": str(error)}


async def test_the_message_is_translated(hass: HomeAssistant, enable_custom_integrations) -> None:
    from homeassistant.helpers.translation import async_get_exception_message

    await setup_master(hass)
    placeholders = {"entity": "Stube", "error": "timed out"}
    # Home Assistant words the message of the exception itself in English; the frontend shows the user's language
    assert async_get_exception_message(DOMAIN, "command_failed", placeholders) == "The command for Stube failed: timed out"


class _Entity:
    """What the helper needs of an entity that is not added to Home Assistant."""

    hass = None
    entity_id = None
    unique_id = "innoxel_entry_switch_1_2"


def test_errors_of_home_assistant_and_unknown_errors_pass_through() -> None:
    entity = _Entity()
    validation = ServiceValidationError("not allowed")
    with pytest.raises(ServiceValidationError) as passed:
        with command_errors(entity):
            raise validation
    assert passed.value is validation
    own = HomeAssistantError("kept", translation_domain=DOMAIN, translation_key="calibration_not_kept")
    with pytest.raises(HomeAssistantError) as passed:
        with command_errors(entity):
            raise own
    assert passed.value is own
    # not an error of a request: a programming error stays what it is
    with pytest.raises(KeyError):
        with command_errors(entity):
            raise KeyError("bug")
    with command_errors(entity):
        pass


def test_an_entity_without_a_state_is_named_by_its_ids() -> None:
    entity = _Entity()
    with pytest.raises(HomeAssistantError) as caught:
        with command_errors(entity):
            raise TimeoutError("timed out")
    assert caught.value.translation_placeholders == {"entity": "innoxel_entry_switch_1_2", "error": "timed out"}
    entity.entity_id = "switch.o01_2_lamp"
    with pytest.raises(HomeAssistantError) as caught:
        with command_errors(entity):
            raise TimeoutError("timed out")
    assert caught.value.translation_placeholders["entity"] == "switch.o01_2_lamp"
