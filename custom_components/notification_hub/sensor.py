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
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from . import NotificationHubConfigEntry
from .const import DOMAIN, E_ID, E_OPEN_UNTIL, E_STATUS, E_TIME

PARALLEL_UPDATES = 0


def _count(entries: list[dict[str, Any]]) -> int:
    return len(entries)


def _last(entries: list[dict[str, Any]]) -> datetime | None:
    return dt_util.parse_datetime(entries[0][E_TIME]) if entries else None


def _open_critical(entries: list[dict[str, Any]]) -> int:
    now = dt_util.now()
    count = 0
    for entry in entries:
        if not entry.get(E_ID) or entry.get(E_STATUS):
            continue
        until = dt_util.parse_datetime(entry.get(E_OPEN_UNTIL) or "")
        if until is not None and until > now:
            count += 1
    return count


@dataclass(frozen=True, kw_only=True)
class HubSensorDescription(SensorEntityDescription):
    """Describes a history sensor."""

    value_fn: Callable[[list[dict[str, Any]]], Any]
    time_dependent: bool = False


SENSORS: tuple[HubSensorDescription, ...] = (
    HubSensorDescription(
        key="entries",
        translation_key="entries",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_count,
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
        time_dependent=True,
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
        self._history = entry.runtime_data.history
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            entry_type=DeviceEntryType.SERVICE,
            translation_key="hub",
        )
        self._attr_native_value = description.value_fn(self._history.entries)

    async def async_added_to_hass(self) -> None:
        """Follow history changes."""
        self.async_on_remove(self._history.async_subscribe(self._handle_change))
        if self.entity_description.time_dependent:
            # Open critical notifications expire without a history change
            self.async_on_remove(
                async_track_time_interval(
                    self.hass,
                    self._handle_tick,
                    timedelta(minutes=1),
                )
            )

    @callback
    def _handle_tick(self, _now: datetime) -> None:
        self._handle_change(self._history.entries)

    @callback
    def _handle_change(self, entries: list[dict[str, Any]]) -> None:
        self._attr_native_value = self.entity_description.value_fn(entries)
        self.async_write_ha_state()
