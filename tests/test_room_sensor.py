"""The room temperature sensors of the push-button units and their calibration.

The answers are shaped like those of a Master 3 with firmware 1.11; no master
is contacted.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.innoxel.number import InnoxelRoomSensorCalibration
from custom_components.innoxel.soap_client import InnoxelSoapClient

ENVELOPE = (
    '<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
    '<u:getStateResponse xmlns:u="urn:innoxel-ch:service:noxnetRemote:1"><u:moduleList>{modules}</u:moduleList>'
    "</u:getStateResponse></s:Body></s:Envelope>"
)
UNUSED = "<u:noxnetError><u:errorCode>807</u:errorCode><u:errorDescription>Item is unused</u:errorDescription></u:noxnetError>"
STATE = ENVELOPE.format(
    modules=(
        '<u:module index="54" class="masterInModule" state="ready">'
        '<u:roomTemperature unit="°C" value="21.3" /><u:roomTemperatureCalibration unit="K" value="-3.0" /></u:module>'
        # a unit whose sensor is switched off answers with an error instead of a value
        f'<u:module index="5" class="masterInModule" state="ready"><u:roomTemperature>{UNUSED}</u:roomTemperature>'
        '<u:roomTemperatureCalibration unit="K" value="0.0" /></u:module>'
        '<u:module index="50" class="masterInModule" state="ready">'
        '<u:roomTemperature unit="°C" value="21.0" /><u:roomTemperatureCalibration unit="K" value="-1.4" /></u:module>'
        '<u:module index="7" class="masterInModule" state="ready">'
        '<u:roomTemperature unit="°C" value="warm" /><u:roomTemperatureCalibration unit="K" value="0.0" /></u:module>'
        '<u:module index="x" class="masterInModule"><u:roomTemperature unit="°C" value="20.0" />'
        '<u:roomTemperatureCalibration unit="K" value="0.0" /></u:module>'
        '<u:module index="2" class="masterRoomClimateModule" />'
    )
)


def client() -> InnoxelSoapClient:
    return InnoxelSoapClient("192.0.2.10", 5001, "user", "secret")


async def test_sensors_and_their_calibration_are_read_in_one_request() -> None:
    soap = client()
    with patch.object(soap, "_post", AsyncMock(return_value=STATE)) as post:
        sensors = await soap.get_room_sensor_state([54, 5, 50, 7])
    assert sensors == {54: {"temperature": 21.3, "calibration": -3.0}, 50: {"temperature": 21.0, "calibration": -1.4}}
    action, body = post.await_args.args
    assert action == "getState"
    assert body.count('class="masterInModule"') == 4
    assert '<u:module class="masterInModule" index="54"><u:roomTemperature/><u:roomTemperatureCalibration/></u:module>' in body


async def test_nothing_is_asked_without_sensors() -> None:
    soap = client()
    with patch.object(soap, "_post", AsyncMock()) as post:
        assert await soap.get_room_sensor_state([]) == {}
    post.assert_not_awaited()


async def test_the_calibration_is_written_as_the_web_app_writes_it() -> None:
    soap = client()
    with patch.object(soap, "_post", AsyncMock(return_value="<ok/>")) as post:
        await soap.set_room_sensor_calibration(54, -3.94)
    post.assert_awaited_once_with(
        "setState",
        '<u:moduleList><u:module class="masterInModule" index="54">'
        '<u:roomTemperatureCalibration unit="K" value="-3.9"/></u:module></u:moduleList>',
    )


@pytest.mark.parametrize("offset", [-5.1, 15.1, 40.0])
async def test_a_calibration_out_of_range_is_not_sent(offset: float) -> None:
    soap = client()
    with patch.object(soap, "_post", AsyncMock()) as post, pytest.raises(ValueError):
        await soap.set_room_sensor_calibration(54, offset)
    post.assert_not_awaited()


@pytest.mark.parametrize("answer", [{54: {"temperature": 21.3, "calibration": -3.0}}, {}])
async def test_a_value_the_unit_does_not_keep_is_reported(answer: dict) -> None:
    """The master acknowledges the request, the unit keeps its old value."""
    coordinator = _Coordinator({"roomsensors": {54: {"temperature": 21.3, "calibration": -3.0}}})
    soap = client()
    entity = InnoxelRoomSensorCalibration(coordinator, soap, "entry1", 54, "Room")
    with (
        patch.object(soap, "set_room_sensor_calibration", AsyncMock()),
        patch.object(soap, "get_room_sensor_state", AsyncMock(return_value=answer)),
        patch("custom_components.innoxel.number.asyncio.sleep", AsyncMock()),
        pytest.raises(HomeAssistantError, match="did not keep the calibration"),
    ):
        await entity.async_set_native_value(-3.9)
    # the entity shows what the unit really holds
    coordinator.async_request_refresh.assert_awaited_once()


async def test_the_calibration_is_corrected_until_the_unit_shows_it() -> None:
    """A unit lands beside a small step; the difference is asked for again.

    The answers are those of a real unit going from -3.3 to -3.2.
    """
    coordinator = _Coordinator({"roomsensors": {16: {"temperature": 20.5, "calibration": -3.3}}})
    soap = client()
    entity = InnoxelRoomSensorCalibration(coordinator, soap, "entry1", 16, "Room")
    answers = [{16: {"temperature": 20.5, "calibration": value}} for value in (-3.3, -3.1, -3.1, -3.2)]
    with (
        patch.object(soap, "set_room_sensor_calibration", AsyncMock()) as write,
        patch.object(soap, "get_room_sensor_state", AsyncMock(side_effect=answers)),
        patch("custom_components.innoxel.number.asyncio.sleep", AsyncMock()),
    ):
        await entity.async_set_native_value(-3.2)
    assert [call.args for call in write.await_args_list] == [(16, -3.2), (16, -3.1), (16, -3.2), (16, -3.3)]
    coordinator.async_request_refresh.assert_awaited_once()


async def test_the_correction_gives_up_after_a_few_attempts() -> None:
    coordinator = _Coordinator({"roomsensors": {16: {"temperature": 20.5, "calibration": 0.0}}})
    soap = client()
    entity = InnoxelRoomSensorCalibration(coordinator, soap, "entry1", 16, "Room")
    with (
        patch.object(soap, "set_room_sensor_calibration", AsyncMock()) as write,
        patch.object(soap, "get_room_sensor_state", AsyncMock(return_value={16: {"temperature": 20.5, "calibration": 0.0}})),
        patch("custom_components.innoxel.number.asyncio.sleep", AsyncMock()),
        pytest.raises(HomeAssistantError, match="shows 0.0 K instead of 0.1 K"),
    ):
        await entity.async_set_native_value(0.1)
    assert write.await_count == 6


async def test_a_value_the_unit_keeps_differently_is_reported() -> None:
    """Asked for a value the unit lands beside: it says what it kept."""
    coordinator = _Coordinator({"roomsensors": {43: {"temperature": 20.7, "calibration": -4.4}}})
    soap = client()
    entity = InnoxelRoomSensorCalibration(coordinator, soap, "entry1", 43, "Room")
    with (
        patch.object(soap, "set_room_sensor_calibration", AsyncMock()),
        patch.object(soap, "get_room_sensor_state", AsyncMock(return_value={43: {"temperature": 20.1, "calibration": -4.8}})),
        patch("custom_components.innoxel.number.asyncio.sleep", AsyncMock()),
        pytest.raises(HomeAssistantError, match="shows -4.8 K instead of -5.0 K"),
    ):
        await entity.async_set_native_value(-5.0)
    coordinator.async_request_refresh.assert_awaited_once()


class _Coordinator:
    """What the entity needs of the slow coordinator."""

    device_info = None
    last_update_success = True

    def __init__(self, data: dict) -> None:
        self.data = data
        self.async_request_refresh = AsyncMock()

    def async_add_listener(self, *_args):  # pragma: no cover - not used here
        return lambda: None


async def test_the_number_shows_and_sets_the_calibration() -> None:
    coordinator = _Coordinator({"roomsensors": {54: {"temperature": 21.3, "calibration": -3.0}}})
    soap = client()
    entity = InnoxelRoomSensorCalibration(coordinator, soap, "entry1", 54, "OG Zimmer 2 Thermo geregelt")
    # the name is "{unit} Fühler-Kalibrierung" from the translations (see test_entity_table.py)
    assert entity.translation_key == "room_sensor_calibration"
    assert entity.translation_placeholders == {"unit": "OG Zimmer 2 Thermo geregelt"}
    assert entity.unique_id == "innoxel_entry1_in_54_room_temperature_calibration"
    assert entity.available and entity.native_value == -3.0
    assert entity.extra_state_attributes == {"temperature": 21.3, "module": 54}
    assert (entity.native_min_value, entity.native_max_value, entity.native_step, entity.native_unit_of_measurement) == (-5.0, 15.0, 0.1, "K")

    kept = AsyncMock(return_value={54: {"temperature": 20.4, "calibration": -3.9}})
    with (
        patch.object(soap, "set_room_sensor_calibration", AsyncMock()) as write,
        patch.object(soap, "get_room_sensor_state", kept),
        patch("custom_components.innoxel.number.asyncio.sleep", AsyncMock()),
    ):
        await entity.async_set_native_value(-3.94)
    write.assert_awaited_once_with(54, -3.9)
    kept.assert_awaited_once_with([54])
    coordinator.async_request_refresh.assert_awaited_once()

    # a unit that no longer answers: unavailable instead of an old value
    coordinator.data = {"roomsensors": {}}
    assert not entity.available and entity.native_value is None
    coordinator.data = None
    assert not entity.available
