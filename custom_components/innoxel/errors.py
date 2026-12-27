"""A failed command of an entity as a translated Home Assistant error.

The platforms put `with command_errors(self):` around the requests of a
command. Nothing about the request changes: it is sent as before, and what
the SOAP client raises (the master unreachable, a timeout, an HTTP error,
rejected credentials, the client closed during an unload, a value it refuses
to send, an error in the answer of the master) reaches the user as one HomeAssistantError with a translated
message instead of the raw exception. Errors that are HomeAssistantError
already pass through unchanged.
"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from http.client import HTTPException
from xml.etree.ElementTree import ParseError

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .soap_client import InnoxelAuthError, InnoxelClientClosed, InnoxelCommandError

# What a request of the SOAP client can raise. OSError covers urllib's
# URLError and HTTPError, refused connections and timeouts.
_COMMAND_ERRORS = (
    OSError, HTTPException, InnoxelAuthError, InnoxelClientClosed, InnoxelCommandError, ValueError, ParseError,
)


def _label(entity: Entity) -> str:
    """The name the user knows the entity by, else its entity id or unique id."""
    hass = getattr(entity, "hass", None)
    entity_id = getattr(entity, "entity_id", None)
    if hass is not None and entity_id:
        state = hass.states.get(entity_id)
        if state is not None:
            name: str = state.name
            return name
    return entity_id or entity.unique_id or ""


@contextmanager
def command_errors(entity: Entity) -> Iterator[None]:
    """Report a failed request of this entity's command as a translated error."""
    try:
        yield
    except HomeAssistantError:
        raise
    except _COMMAND_ERRORS as err:
        label = _label(entity)
        raise HomeAssistantError(
            f"Innoxel command for {label} failed: {err}",
            translation_domain=DOMAIN,
            translation_key="command_failed",
            translation_placeholders={"entity": label, "error": str(err)},
        ) from err
