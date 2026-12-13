"""Fixtures for Notification Hub tests."""

from __future__ import annotations

from typing import Any

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import device_registry as dr

from custom_components.notification_hub.config_flow import DEFAULT_OPTIONS
from custom_components.notification_hub.const import (
    CONF_DEFAULT_RECIPIENTS,
    CONF_SYSTEM_RECIPIENTS,
    CONF_TAP_URL,
    DOMAIN,
)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable loading the integration from custom_components."""


class FakePhones:
    """Fake companion app devices with mocked notify services."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.calls: list[ServiceCall] = []
        self.failing: set[str] = set()
        self.devices: dict[str, str] = {}

    def add(
        self, registered_name: str, *, renamed: str | None = None, service: bool = True
    ) -> str:
        """Add a mobile_app device and return its device id."""
        entry = MockConfigEntry(
            domain="mobile_app", data={"device_name": registered_name}
        )
        entry.add_to_hass(self.hass)
        device = dr.async_get(self.hass).async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={("mobile_app", registered_name)},
            name=registered_name,
        )
        if renamed:
            dr.async_get(self.hass).async_update_device(device.id, name_by_user=renamed)
        if service:
            from homeassistant.util import slugify

            self.add_service(f"mobile_app_{slugify(registered_name)}")
        self.devices[registered_name] = device.id
        return device.id

    def add_service(self, name: str) -> None:
        """Register a fake notify service."""

        async def _handle(call: ServiceCall) -> None:
            if call.service in self.failing:
                raise RuntimeError("push failed")
            self.calls.append(call)

        self.hass.services.async_register("notify", name, _handle)

    def sent_to(self) -> list[str]:
        return [c.service for c in self.calls]


@pytest.fixture
def phones(hass: HomeAssistant) -> FakePhones:
    """Return the fake phone helper."""
    return FakePhones(hass)


@pytest.fixture
def options(phones: FakePhones) -> dict[str, Any]:
    """Default options with one default and one system recipient."""
    return {
        **DEFAULT_OPTIONS,
        CONF_DEFAULT_RECIPIENTS: [phones.add("Phone A")],
        CONF_SYSTEM_RECIPIENTS: [phones.add("Admin Phone")],
        CONF_TAP_URL: "/dashboard-test/messages",
    }


@pytest.fixture
async def setup_entry(hass: HomeAssistant, options: dict[str, Any]) -> MockConfigEntry:
    """Set up the integration with the default options."""
    entry = MockConfigEntry(
        domain=DOMAIN, data={}, options=options, title="Notification Hub"
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
