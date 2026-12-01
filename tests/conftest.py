"""Shared notes and fixtures for the Innoxel Master 3 tests.

Tests that need a Home Assistant instance request `hass` and
`enable_custom_integrations`; the SOAP client is patched per test, no master is contacted.
"""
from __future__ import annotations

from collections.abc import Iterator
from unittest.mock import PropertyMock, patch

import pytest


@pytest.fixture
def all_entities_enabled() -> Iterator[None]:
    """Also create the entities that are disabled by default on a new installation."""
    with patch(
        "homeassistant.helpers.entity.Entity.entity_registry_enabled_default",
        new_callable=PropertyMock(return_value=True),
    ):
        yield
