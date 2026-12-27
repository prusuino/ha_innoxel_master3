from collections.abc import Mapping
from typing import Any
from urllib.parse import urlparse

try:  # Home Assistant 2026.10 and newer validate with probatio
    import probatio as vol
except ImportError:  # pragma: no cover - older Home Assistant
    import voluptuous as vol  # type: ignore[no-redef]

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.service_info.ssdp import SsdpServiceInfo

from .const import CONF_ENABLE_COOLING, DEFAULT_PORT, DOMAIN
from .soap_client import InnoxelAuthError, InnoxelSoapClient

# Password fields are masked in the dialogs; the options dialog never
# pre-fills the stored password (leaving the field empty keeps it).
_PASSWORD_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


async def _async_validate(host: str, port: int, username: str, password: str) -> str | None:
    """Try the credentials against the master.

    Returns the error key for the form ("invalid_auth" / "cannot_connect")
    or None when the master answered.
    """
    client = InnoxelSoapClient(host, port, username, password)
    try:
        await client.get_identity()
    except InnoxelAuthError:
        return "invalid_auth"
    except Exception:
        return "cannot_connect"
    finally:
        await client.close()
    return None


class InnoxelConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry) -> "InnoxelOptionsFlow":
        return InnoxelOptionsFlow()

    def __init__(self) -> None:
        self._discovered_host: str | None = None
        self._discovered_port: int = DEFAULT_PORT

    async def async_step_ssdp(self, discovery_info: SsdpServiceInfo) -> config_entries.ConfigFlowResult:
        host = urlparse(discovery_info.ssdp_location or "").hostname
        if not host:
            return self.async_abort(reason="cannot_connect")

        udn = discovery_info.upnp.get("UDN")
        if udn:
            await self.async_set_unique_id(udn)
            self._abort_if_unique_id_configured(updates={CONF_HOST: host})
        # Entries created before unique IDs existed match on host only
        self._async_abort_entries_match({CONF_HOST: host})

        # The SOAP endpoint lives on the web server port (presentationURL),
        # not on the UPnP description port from ssdp_location.
        presentation = discovery_info.upnp.get("presentationURL", "")
        port = urlparse(presentation).port or DEFAULT_PORT

        self._discovered_host = host
        self._discovered_port = port
        self.context["title_placeholders"] = {"host": host}
        return await self.async_step_user()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> config_entries.ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            error = await _async_validate(
                user_input[CONF_HOST],
                user_input[CONF_PORT],
                user_input[CONF_USERNAME],
                user_input[CONF_PASSWORD],
            )
            if error:
                errors["base"] = error
            else:
                self._async_abort_entries_match({CONF_HOST: user_input[CONF_HOST]})
                return self.async_create_entry(
                    title=f"Innoxel {user_input[CONF_HOST]}",
                    data=user_input,
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=self._discovered_host or vol.UNDEFINED): str,
                vol.Optional(CONF_PORT, default=self._discovered_port): int,
                vol.Required(CONF_USERNAME): str,
                vol.Required(CONF_PASSWORD): _PASSWORD_SELECTOR,
                vol.Optional(CONF_ENABLE_COOLING, default=False): bool,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> config_entries.ConfigFlowResult:
        """The master rejected the stored credentials (e.g. after a password change)."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> config_entries.ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            error = await _async_validate(
                entry.data[CONF_HOST],
                entry.data.get(CONF_PORT, DEFAULT_PORT),
                user_input[CONF_USERNAME],
                user_input[CONF_PASSWORD],
            )
            if error:
                errors["base"] = error
            else:
                # Stores the new credentials and reloads the entry
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={
                        CONF_USERNAME: user_input[CONF_USERNAME],
                        CONF_PASSWORD: user_input[CONF_PASSWORD],
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_USERNAME, default=entry.data.get(CONF_USERNAME, "")): str,
                vol.Required(CONF_PASSWORD): _PASSWORD_SELECTOR,
            }
        )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=schema,
            errors=errors,
            description_placeholders={"host": entry.data[CONF_HOST]},
        )


class InnoxelOptionsFlow(config_entries.OptionsFlow):
    """View/change connection settings and toggle cooling controls without re-adding."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> config_entries.ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self.config_entry

        if user_input is not None:
            connection = {
                CONF_HOST: user_input[CONF_HOST],
                CONF_PORT: user_input[CONF_PORT],
                CONF_USERNAME: user_input[CONF_USERNAME],
                CONF_PASSWORD: user_input.get(CONF_PASSWORD) or entry.data[CONF_PASSWORD],
            }
            error = await _async_validate(
                connection[CONF_HOST],
                connection[CONF_PORT],
                connection[CONF_USERNAME],
                connection[CONF_PASSWORD],
            )
            if error:
                errors["base"] = error

            if not errors:
                if connection != {k: entry.data.get(k) for k in connection}:
                    self.hass.config_entries.async_update_entry(
                        entry, data={**entry.data, **connection}
                    )
                return self.async_create_entry(
                    title="",
                    data={CONF_ENABLE_COOLING: user_input[CONF_ENABLE_COOLING]},
                )

        source = user_input or entry.data
        cooling = (
            user_input[CONF_ENABLE_COOLING]
            if user_input is not None
            else entry.options.get(
                CONF_ENABLE_COOLING, entry.data.get(CONF_ENABLE_COOLING, False)
            )
        )
        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=source.get(CONF_HOST, "")): str,
                vol.Optional(CONF_PORT, default=source.get(CONF_PORT, DEFAULT_PORT)): int,
                vol.Required(CONF_USERNAME, default=source.get(CONF_USERNAME, "")): str,
                vol.Optional(CONF_PASSWORD, default=""): _PASSWORD_SELECTOR,
                vol.Optional(CONF_ENABLE_COOLING, default=cooling): bool,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
