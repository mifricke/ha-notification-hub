"""Do-not-disturb switch: holds back every push except critical ones."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import NotificationHubConfigEntry
from .const import DOMAIN

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NotificationHubConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the do-not-disturb switch."""
    async_add_entities([DoNotDisturbSwitch(entry)])


class DoNotDisturbSwitch(SwitchEntity, RestoreEntity):
    """While on, only critical notifications are pushed.

    Other notifications are still recorded in the history; only their push
    is held back. The state survives restarts.
    """

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "do_not_disturb"

    def __init__(self, entry: NotificationHubConfigEntry) -> None:
        """Initialize the switch."""
        self._hub = entry.runtime_data
        self._attr_unique_id = f"{entry.entry_id}_do_not_disturb"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            entry_type=DeviceEntryType.SERVICE,
            translation_key="hub",
        )

    @property
    def is_on(self) -> bool:
        """Return whether pushes are held back."""
        return self._hub.do_not_disturb

    async def async_added_to_hass(self) -> None:
        """Restore the state from before the restart."""
        if (state := await self.async_get_last_state()) is not None:
            self._hub.do_not_disturb = state.state == STATE_ON

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Hold back all pushes except critical ones."""
        self._hub.do_not_disturb = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Send pushes again."""
        self._hub.do_not_disturb = False
        self.async_write_ha_state()
