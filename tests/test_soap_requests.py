"""The requests the SOAP client builds, and how it reads the answers.

`_post` is replaced: the tests see the action and the body that would be
sent, nothing leaves the machine. The bodies are the ones a Master 3 accepts;
they must not change.
"""
from __future__ import annotations

from http.client import IncompleteRead
from unittest.mock import AsyncMock, patch

import pytest

from custom_components.innoxel import soap_client
from custom_components.innoxel.soap_client import (
    InnoxelAuthError,
    InnoxelClientClosed,
    InnoxelCommandError,
    InnoxelSoapClient,
    _DigestAuth,
    _sync_soap_call,
)

from .common import envelope, http_error

OUT = '<u:module class="masterOutModule" index="-1"><u:channel index="-1"/></u:module>'
DIM = '<u:module class="masterDimModule" index="-1"><u:channel index="-1"/></u:module>'


@pytest.fixture
async def soap():
    client = InnoxelSoapClient("master.invalid", 5001, "user", "secret")
    with patch.object(client, "_post", AsyncMock(return_value="<ok/>")) as post:
        client.post = post
        yield client
    await client.close()


async def test_read_requests(soap) -> None:
    assert soap._url == "http://master.invalid:5001/control"
    await soap.get_identity()
    soap.post.assert_awaited_with(
        "getIdentity",
        f"<u:moduleList>{OUT}{DIM}"
        '<u:module class="masterInModule" index="-1"><u:channel index="-1"/></u:module>'
        '<u:module class="masterTimeSwitchModule" index="-1"/></u:moduleList>',
    )
    await soap.get_state()
    soap.post.assert_awaited_with("getState", f"<u:bootId/><u:moduleList>{OUT}{DIM}</u:moduleList>")
    await soap.get_state(blind_modules=[3])
    soap.post.assert_awaited_with(
        "getState",
        f"<u:bootId/><u:moduleList>{OUT}{DIM}"
        '<u:module class="masterBlindModule" index="3"><u:channel index="-1"/></u:module></u:moduleList>',
    )
    await soap.get_blind_identity()
    soap.post.assert_awaited_with(
        "getIdentity",
        '<u:moduleList><u:module class="masterBlindModule" index="-1"><u:channel index="-1"/></u:module></u:moduleList>',
    )
    await soap.get_weather_state()
    soap.post.assert_awaited_with("getState", '<u:moduleList><u:module class="masterWeatherModule" index="-1"/></u:moduleList>')
    await soap.get_time_switch_state()
    soap.post.assert_awaited_with("getState", '<u:moduleList><u:module class="masterTimeSwitchModule" index="-1"/></u:moduleList>')
    await soap.get_device_state()
    soap.post.assert_awaited_with("getDeviceStateList", "")
    await soap.get_device_version_list()
    soap.post.assert_awaited_with("getDeviceVersionList", "")
    await soap.get_device_identity_list()
    soap.post.assert_awaited_with("getDeviceIdentityList", "")


async def test_commands_for_outputs_inputs_and_dimmers(soap) -> None:
    await soap.trigger_out_module(10, 2)
    soap.post.assert_awaited_with(
        "setState",
        '<u:moduleList><u:module class="masterOutModule" index="10"><u:channel index="2" perform="toggle"/></u:module></u:moduleList>',
    )
    await soap.trigger_out_module(2, 0, "set")
    assert 'index="0" perform="set"' in soap.post.await_args.args[1]
    await soap.trigger_in_module(174, 1)
    soap.post.assert_awaited_with(
        "setState",
        '<u:moduleList><u:module class="masterInModule" index="174"><u:channel index="1" perform="autoImpulse"/></u:module></u:moduleList>',
    )
    await soap.set_dim_value(1, 2, 50)
    soap.post.assert_awaited_with(
        "setState",
        '<u:moduleList><u:module class="masterDimModule" index="1"><u:channel index="2" dimValue="50" dimSpeed="0"/></u:module></u:moduleList>',
    )
    await soap.set_time_switch_state(0, True)
    soap.post.assert_awaited_with(
        "setState",
        '<u:moduleList><u:module class="masterTimeSwitchModule" index="0"><u:state operatingState="enabled"/></u:module></u:moduleList>',
    )
    await soap.set_time_switch_state(4, False)
    assert '<u:module class="masterTimeSwitchModule" index="4"><u:state operatingState="disabled"/>' in soap.post.await_args.args[1]


async def test_commands_for_motor_g2_blinds(soap) -> None:
    channel = '<u:moduleList><u:module class="masterBlindModule" index="3"><u:channel index="0" class="masterBlindModuleChannel"'
    end = "/></u:module></u:moduleList>"
    await soap.set_blind_position(3, 0, position=700)
    soap.post.assert_awaited_with(
        "setState", f'{channel} command="autoPositionAndTilt" relativePosition="700" relativeTilt="-1"{end}'
    )
    # out of range is clipped, a value left out stays as it is
    await soap.set_blind_position(3, 0, position=1500, tilt=-20)
    assert 'relativePosition="1000" relativeTilt="0"' in soap.post.await_args.args[1]
    await soap.set_blind_position(3, 0, tilt=600)
    assert 'relativePosition="-1" relativeTilt="600"' in soap.post.await_args.args[1]
    await soap.halt_blind(3, 0)
    soap.post.assert_awaited_with("setState", f'{channel} command="halt" relativePosition="-1" relativeTilt="-1"{end}')


async def test_room_climate_temperatures_are_written_with_one_decimal(soap) -> None:
    await soap.set_room_climate_temperature(2, 21.56)
    soap.post.assert_awaited_with(
        "setState",
        '<u:moduleList><u:module class="masterRoomClimateModule" index="2"><u:thermostat>'
        '<u:setTemperatureHeating value="21.6"/></u:thermostat></u:module></u:moduleList>',
    )
    await soap.set_room_climate_value(0, "nightSetbackTemperatureCooling", 2)
    assert '<u:nightSetbackTemperatureCooling value="2.0"/>' in soap.post.await_args.args[1]
    soap.post.reset_mock()
    with pytest.raises(ValueError, match="Not a writable room climate field"):
        await soap.set_room_climate_value(0, "actualTemperatureMean", 20)
    soap.post.assert_not_awaited()


def _thermostat(inner: str, attrs: str = "", after: str = "") -> str:
    return envelope(
        "getState",
        f'<u:moduleList><u:module class="masterRoomClimateModule" index="0"><u:thermostat{attrs}>{inner}</u:thermostat>{after}'
        "</u:module></u:moduleList>",
    )


async def test_room_climate_is_read_one_module_at_a_time(soap) -> None:
    answers = [
        _thermostat(
            '<u:actualTemperatureMean value="21.4"/><u:setTemperatureHeating value="22.0"/>'
            '<u:setTemperatureCooling value="cold"/><u:nightSetbackTemperatureHeating/>',
            ' valveState="open" operatingState="heating"',
            "<u:alarmState> nothing </u:alarmState>",
        ),
        # a module the master does not have
        envelope("getState", "<u:moduleList/>"),
        OSError("HTTP 500"),
        _thermostat("", ' valveState="closed"', "<u:alarmState/>"),
        # firmware that reports neither valve nor alarm
        _thermostat('<u:actualTemperatureMean value="19.0"/>'),
    ]
    soap.post.side_effect = answers
    with patch.object(soap_client.asyncio, "sleep", AsyncMock()) as pause:
        result = await soap.get_room_climate_state([0, 1, 2, 3, 4])
    assert pause.await_count == 5
    assert result == {
        0: {"actual_temp": 21.4, "set_temp": 22.0, "valve_open": True, "operating_state": "heating", "alarm": "nothing"},
        3: {"valve_open": False, "operating_state": "", "alarm": ""},
        4: {"actual_temp": 19.0, "valve_open": None, "operating_state": "", "alarm": ""},
    }
    action, body = soap.post.await_args_list[2].args
    assert action == "getState"
    assert body.startswith('<u:moduleList><u:module class="masterRoomClimateModule" index="2"><u:thermostat><u:actualTemperatureMean/>')
    assert body.count("<u:") == 10  # module list, module, thermostat and the seven temperatures


async def test_room_climate_discovery_tells_a_missing_module_from_no_answer(soap) -> None:
    here = _thermostat('<u:actualTemperatureMean value="19.0"/>')
    with patch.object(soap_client.asyncio, "sleep", AsyncMock()):
        soap.post.side_effect = [here, http_error(), here]
        assert list(await soap.get_room_climate_state([0, 1, 2], discovery=True)) == [0, 2]
        for error in (TimeoutError("timed out"), http_error(503), IncompleteRead(b"")):
            soap.post.side_effect = [here, error, here]
            with pytest.raises(type(error)):
                await soap.get_room_climate_state([0, 1, 2], discovery=True)


async def test_a_room_that_stops_answering_is_logged_once(soap, caplog: pytest.LogCaptureFixture) -> None:
    here = _thermostat('<u:actualTemperatureMean value="19.0"/>')
    soap.post.side_effect = [TimeoutError("timed out"), TimeoutError("timed out"), here, TimeoutError("timed out")]
    with patch.object(soap_client.asyncio, "sleep", AsyncMock()):
        for warnings in (1, 1, 1, 2):
            await soap.get_room_climate_state([4])
            assert len([record for record in caplog.records if record.levelname == "WARNING"]) == warnings


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (
            envelope("setState", '<u:moduleList><u:module class="masterOutModule" index="99"><u:noxnetError><u:errorCode>801</u:errorCode>'
                     "<u:errorDescription>Module not found</u:errorDescription></u:noxnetError></u:module></u:moduleList>"),
            "801 Module not found",
        ),
        (envelope("setState", '<u:noxnetError code="807"/>'), "807"),
        (envelope("setState", "<u:noxnetError/>"), "no reason given"),
        (
            '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><s:Fault><faultstring>denied</faultstring>'
            "</s:Fault></s:Body></s:Envelope>",
            "denied",
        ),
    ],
)
async def test_an_error_in_the_answer_to_a_command_is_raised(soap, answer: str, reason: str) -> None:
    soap.post.return_value = answer
    for command in (
        soap.trigger_out_module(99, 0), soap.trigger_in_module(174, 0), soap.set_dim_value(1, 0, 50),
        soap.set_blind_position(3, 0, position=0), soap.halt_blind(3, 0), soap.set_time_switch_state(0, True),
        soap.set_room_climate_value(0, "setTemperatureHeating", 20), soap.set_room_sensor_calibration(54, -3.0),
    ):
        with pytest.raises(InnoxelCommandError, match=f"^the master refused the command: {reason}$"):
            await command


async def test_an_ordinary_answer_to_a_command_is_no_error(soap) -> None:
    for answer in (
        envelope("setState", '<u:moduleList><u:module class="masterInModule" index="54">'
                 '<u:roomTemperatureCalibration unit="K" value="-3.1"/></u:module></u:moduleList>'),
        "",
        "no xml",
    ):
        soap.post.return_value = answer
        await soap.trigger_out_module(10, 2)


@pytest.mark.parametrize("error", [InnoxelAuthError("401"), InnoxelClientClosed("closed")])
async def test_room_climate_stops_on_wrong_credentials_and_on_unload(soap, error: Exception) -> None:
    soap.post.side_effect = error
    with patch.object(soap_client.asyncio, "sleep", AsyncMock()), pytest.raises(type(error)):
        await soap.get_room_climate_state([0, 1])
    assert soap.post.await_count == 1


async def test_requests_run_on_the_worker_threads_until_the_client_is_closed() -> None:
    client = InnoxelSoapClient("master.invalid", 5001, "user", "secret")
    with patch.object(soap_client, "_sync_soap_call", return_value="<answer/>") as send:
        assert await client.get_device_state() == "<answer/>"
    send.assert_called_once_with("http://master.invalid:5001/control", client._auth, "getDeviceStateList", "")
    await client.close()
    await client.close()  # a second close does nothing
    with patch.object(soap_client, "_sync_soap_call") as send, pytest.raises(InnoxelClientClosed):
        await client.get_device_state()
    send.assert_not_called()


def test_a_request_that_cannot_be_sent_is_passed_on(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    def refuse(req, timeout=None):
        raise OSError("no route to host")

    monkeypatch.setattr(soap_client._OPENER, "open", refuse)
    with pytest.raises(OSError, match="no route to host"):
        _sync_soap_call("http://master.invalid:5001/control", _DigestAuth("user", "secret"), "getState", "")
    assert [record for record in caplog.records if record.levelname != "DEBUG"] == []


def test_digest_session_algorithm_and_a_challenge_that_cannot_be_parsed() -> None:
    auth = _DigestAuth("user", "secret")
    assert auth.update('Digest realm="noxnet", nonce="abc", qop="auth", algorithm=MD5-sess')
    header = auth.header("POST", "/control")
    assert header is not None and "algorithm=MD5-sess" in header and "cnonce=" in header
    assert _DigestAuth("user", "secret").update('Digest realm="noxnet", nonce') is False
