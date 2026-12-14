"""Switches that hold back notifications; critical ones always go out.

* Do not disturb: no push, the notification is still recorded in the history.
* Privacy mode: no push, no history entry and no camera snapshot or clip.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import NotificationHubConfigEntry
from .const import DOMAIN

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class HubSwitchDescription(SwitchEntityDescription):
    """Describes a mode switch by the hub attribute it sets."""

    attribute: str


SWITCHES: tuple[HubSwitchDescription, ...] = (
    HubSwitchDescription(
        key="do_not_disturb",
        translation_key="do_not_disturb",
        attribute="do_not_disturb",
    ),
    HubSwitchDescription(
        key="privacy_mode",
        translation_key="privacy_mode",
        attribute="privacy_mode",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NotificationHubConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the mode switches."""
    async_add_entities(HubSwitch(entry, description) for description in SWITCHES)


class HubSwitch(SwitchEntity, RestoreEntity):
    """Mode switch of the hub; its state survives restarts."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    entity_description: HubSwitchDescription

    def __init__(
        self, entry: NotificationHubConfigEntry, description: HubSwitchDescription
    ) -> None:
        """Initialize the switch."""
        self.entity_description = description
        self._hub = entry.runtime_data
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            entry_type=DeviceEntryType.SERVICE,
            translation_key="hub",
        )

    @property
    def is_on(self) -> bool:
        """Return whether the mode is on."""
        return bool(getattr(self._hub, self.entity_description.attribute))

    async def async_added_to_hass(self) -> None:
        """Restore the state from before the restart."""
        if (state := await self.async_get_last_state()) is not None:
            self._set(state.state == STATE_ON)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the mode on."""
        self._set(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the mode off."""
        self._set(False)
        self.async_write_ha_state()

    def _set(self, value: bool) -> None:
        setattr(self._hub, self.entity_description.attribute, value)
