"""Switches that hold back notifications; critical ones always go out.

* Do not disturb: no push, the notification is still recorded in the history.
* Privacy mode: no push, no history entry and no camera snapshot or clip.
* Maintenance mode: every push, also critical ones and alarm delays, only goes
  to the system recipients, e.g. while testing automations. It turns itself
  off after an hour.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import STATE_ON
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from . import NotificationHubConfigEntry
from .const import DOMAIN

PARALLEL_UPDATES = 0

# The maintenance mode turns itself off after this time
MAINTENANCE_DURATION = timedelta(hours=1)
ATTR_ENDS_AT = "ends_at"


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
    async_add_entities(
        [
            *(HubSwitch(entry, description) for description in SWITCHES),
            MaintenanceSwitch(entry, MAINTENANCE),
        ]
    )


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


MAINTENANCE = HubSwitchDescription(
    key="maintenance_mode",
    translation_key="maintenance_mode",
    attribute="maintenance_mode",
)


class MaintenanceSwitch(HubSwitch):
    """Maintenance mode: on for an hour at most, also across restarts.

    Turning it on again while it is on starts the hour anew.
    """

    def __init__(
        self, entry: NotificationHubConfigEntry, description: HubSwitchDescription
    ) -> None:
        """Initialize the switch."""
        super().__init__(entry, description)
        self._ends_at: datetime | None = None
        self._unsub_timer: CALLBACK_TYPE | None = None
        self.async_on_remove(self._cancel_timer)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return when the mode turns itself off."""
        return {ATTR_ENDS_AT: self._ends_at.isoformat() if self._ends_at else None}

    async def async_added_to_hass(self) -> None:
        """Restore the mode if its hour has not passed yet."""
        state = await self.async_get_last_state()
        ends_at = (
            dt_util.parse_datetime(str(state.attributes.get(ATTR_ENDS_AT) or ""))
            if state is not None and state.state == STATE_ON
            else None
        )
        if ends_at is not None and ends_at > dt_util.utcnow():
            self._start(ends_at)
        else:
            self._set(False)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the mode on for an hour."""
        self._start(dt_util.utcnow() + MAINTENANCE_DURATION)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the mode off."""
        self._stop()
        self.async_write_ha_state()

    @callback
    def _start(self, ends_at: datetime) -> None:
        self._cancel_timer()
        self._set(True)
        self._ends_at = dt_util.as_utc(ends_at)
        self._unsub_timer = async_track_point_in_utc_time(
            self.hass, self._expired, self._ends_at
        )

    @callback
    def _stop(self) -> None:
        self._cancel_timer()
        self._set(False)
        self._ends_at = None

    @callback
    def _expired(self, _now: datetime) -> None:
        self._unsub_timer = None
        self._stop()
        self.async_write_ha_state()

    @callback
    def _cancel_timer(self) -> None:
        if self._unsub_timer is not None:
            self._unsub_timer()
            self._unsub_timer = None
