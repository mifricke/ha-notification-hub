"""Sensors summarizing the notification history."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from . import NotificationHubConfigEntry
from .const import (
    DOMAIN,
    E_ID,
    E_TIME,
    SIGNAL_CRITICAL_CHANGED,
    SIGNAL_HISTORY_CHANGED,
)
from .hub import NotificationHub
from .store import is_unconfirmed

PARALLEL_UPDATES = 0


def _count(hub: NotificationHub) -> int:
    return len(hub.history.entries)


def _last(hub: NotificationHub) -> datetime | None:
    entries = hub.history.entries
    return dt_util.parse_datetime(entries[0][E_TIME]) if entries else None


def _oldest_age(hub: NotificationHub) -> float | None:
    # Days since the oldest entry; shows whether the age limit works
    entries = hub.history.entries
    oldest = dt_util.parse_datetime(entries[-1][E_TIME]) if entries else None
    if oldest is None:
        return None
    return round((dt_util.now() - oldest).total_seconds() / 86400, 2)


def _open_critical(hub: NotificationHub) -> int:
    # Like the card: unconfirmed entries, also after the repeats have ended,
    # plus running repeats of notifications that are not kept in the history
    unconfirmed = {e[E_ID] for e in hub.history.entries if is_unconfirmed(e)}
    return len(unconfirmed | set(hub.critical.open_ids))


@dataclass(frozen=True, kw_only=True)
class HubSensorDescription(SensorEntityDescription):
    """Describes a history sensor."""

    value_fn: Callable[[NotificationHub], Any]
    signals: tuple[str, ...] = (SIGNAL_HISTORY_CHANGED,)
    # For values that change with time alone, not only with the history
    interval: timedelta | None = None


SENSORS: tuple[HubSensorDescription, ...] = (
    HubSensorDescription(
        key="entries",
        translation_key="entries",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_count,
    ),
    HubSensorDescription(
        key="oldest_entry_age",
        translation_key="oldest_entry_age",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.DAYS,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_oldest_age,
        interval=timedelta(minutes=10),
    ),
    HubSensorDescription(
        key="last_notification",
        translation_key="last_notification",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_last,
    ),
    HubSensorDescription(
        key="open_critical",
        translation_key="open_critical",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_open_critical,
        signals=(SIGNAL_HISTORY_CHANGED, SIGNAL_CRITICAL_CHANGED),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NotificationHubConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the history sensors."""
    async_add_entities(HubSensor(entry, description) for description in SENSORS)


class HubSensor(SensorEntity):
    """Sensor derived from the notification history."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    entity_description: HubSensorDescription

    def __init__(
        self, entry: NotificationHubConfigEntry, description: HubSensorDescription
    ) -> None:
        """Initialize the sensor."""
        self.entity_description = description
        self._hub = entry.runtime_data
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            entry_type=DeviceEntryType.SERVICE,
            translation_key="hub",
        )
        self._attr_native_value = description.value_fn(self._hub)

    async def async_added_to_hass(self) -> None:
        """Follow changes of the history or of the open critical notifications."""
        for signal in self.entity_description.signals:
            self.async_on_remove(
                async_dispatcher_connect(self.hass, signal, self._handle_change)
            )
        if (interval := self.entity_description.interval) is not None:
            self.async_on_remove(
                async_track_time_interval(self.hass, self._handle_tick, interval)
            )

    @callback
    def _handle_tick(self, _now: datetime) -> None:
        self._handle_change()

    @callback
    def _handle_change(self) -> None:
        self._attr_native_value = self.entity_description.value_fn(self._hub)
        self.async_write_ha_state()
