"""The options dialog: connection settings checked against the master before
they are stored, and the switch for the cooling numbers. Also the corners of
discovery and re-authentication. The SOAP client is faked."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.ssdp import SsdpServiceInfo
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.innoxel.const import CONF_ENABLE_COOLING, DOMAIN
from custom_components.innoxel.soap_client import InnoxelAuthError

FLOW = "custom_components.innoxel.config_flow."
STORED = {CONF_HOST: "master.invalid", CONF_PORT: 5001, CONF_USERNAME: "user", CONF_PASSWORD: "secret", CONF_ENABLE_COOLING: False}


@pytest.fixture
def fake_master():
    with (
        patch(FLOW + "InnoxelSoapClient") as client,
        patch("custom_components.innoxel.async_setup_entry", return_value=True),
    ):
        client.return_value.get_identity = AsyncMock(return_value="<identity/>")
        client.return_value.close = AsyncMock()
        yield client


async def test_options_show_the_stored_connection_without_the_password(hass: HomeAssistant, enable_custom_integrations, fake_master) -> None:
    entry = MockConfigEntry(domain=DOMAIN, title="Innoxel", data=STORED, options={CONF_ENABLE_COOLING: True})
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "init"
    defaults = result["data_schema"]({})
    assert defaults == {
        CONF_HOST: "master.invalid", CONF_PORT: 5001, CONF_USERNAME: "user", CONF_PASSWORD: "", CONF_ENABLE_COOLING: True,
    }


async def test_a_new_address_is_checked_and_stored_and_an_empty_password_keeps_the_old_one(
    hass: HomeAssistant, enable_custom_integrations, fake_master
) -> None:
    entry = MockConfigEntry(domain=DOMAIN, title="Innoxel", data=STORED)
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_HOST: "new-master.invalid", CONF_PORT: 5002, CONF_USERNAME: "user", CONF_PASSWORD: "", CONF_ENABLE_COOLING: True},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_ENABLE_COOLING: True}
    fake_master.assert_called_once_with("new-master.invalid", 5002, "user", "secret")
    assert entry.data == {**STORED, CONF_HOST: "new-master.invalid", CONF_PORT: 5002}
    assert entry.options == {CONF_ENABLE_COOLING: True}


async def test_unchanged_connection_only_stores_the_cooling_switch(hass: HomeAssistant, enable_custom_integrations, fake_master) -> None:
    entry = MockConfigEntry(domain=DOMAIN, title="Innoxel", data=STORED)
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    with patch.object(hass.config_entries, "async_update_entry", wraps=hass.config_entries.async_update_entry) as update:
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {CONF_HOST: "master.invalid", CONF_PORT: 5001, CONF_USERNAME: "user", CONF_PASSWORD: "secret", CONF_ENABLE_COOLING: True},
        )
        assert result["type"] is FlowResultType.CREATE_ENTRY
        # the connection data was not written again, only the options
        assert all("data" not in call.kwargs for call in update.call_args_list)
    assert entry.data == STORED
    assert entry.options == {CONF_ENABLE_COOLING: True}


async def test_a_connection_that_does_not_work_is_not_stored(hass: HomeAssistant, enable_custom_integrations, fake_master) -> None:
    entry = MockConfigEntry(domain=DOMAIN, title="Innoxel", data=STORED)
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    attempt = {CONF_HOST: "other.invalid", CONF_PORT: 5001, CONF_USERNAME: "user", CONF_PASSWORD: "wrong", CONF_ENABLE_COOLING: True}
    fake_master.return_value.get_identity.side_effect = InnoxelAuthError("401")
    result = await hass.config_entries.options.async_configure(result["flow_id"], attempt)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}
    # the form keeps what was typed, except the password
    assert result["data_schema"]({})[CONF_HOST] == "other.invalid"
    assert result["data_schema"]({})[CONF_ENABLE_COOLING] is True
    assert result["data_schema"]({})[CONF_PASSWORD] == ""
    fake_master.return_value.get_identity.side_effect = OSError("no route")
    result = await hass.config_entries.options.async_configure(result["flow_id"], attempt)
    assert result["errors"] == {"base": "cannot_connect"}
    assert entry.data == STORED and entry.options == {}


async def test_discovery_without_address_or_identifier(hass: HomeAssistant, enable_custom_integrations, fake_master) -> None:
    info = SsdpServiceInfo(ssdp_usn="uuid:x", ssdp_st="urn:schemas-upnp-org:device:InnoxelMaster:1", ssdp_location=None, upnp={})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_SSDP}, data=info)
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "cannot_connect"

    # no UDN: the form is shown, with the default port
    info = SsdpServiceInfo(
        ssdp_usn="uuid:x", ssdp_st="urn:schemas-upnp-org:device:InnoxelMaster:1",
        ssdp_location="http://master.invalid:49152/description.xml", upnp={},
    )
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_SSDP}, data=info)
    assert result["type"] is FlowResultType.FORM
    defaults = result["data_schema"]({CONF_USERNAME: "user", CONF_PASSWORD: "x"})
    assert (defaults[CONF_HOST], defaults[CONF_PORT]) == ("master.invalid", 5001)


async def test_reauthentication_with_credentials_that_are_still_wrong(hass: HomeAssistant, enable_custom_integrations, fake_master) -> None:
    entry = MockConfigEntry(domain=DOMAIN, title="Innoxel", data=STORED)
    entry.add_to_hass(hass)
    result = await entry.start_reauth_flow(hass)
    fake_master.return_value.get_identity.side_effect = InnoxelAuthError("401")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_USERNAME: "user", CONF_PASSWORD: "wrong"})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}
    assert entry.data[CONF_PASSWORD] == "secret"
