"""Persistent notification history."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    E_CAMERA,
    E_ICON,
    E_ID,
    E_IMAGE,
    E_MESSAGE,
    E_OPEN_UNTIL,
    E_PRIORITY,
    E_STATUS,
    E_STATUS_TIME,
    E_SYSTEM,
    E_TIME,
    E_TITLE,
    E_VIDEO,
    PRIORITY_NORMAL,
    SIGNAL_HISTORY_CHANGED,
    STORAGE_KEY,
    STORAGE_VERSION,
)

_LOGGER = logging.getLogger(__name__)

SAVE_DELAY = 2

type HistoryListener = Callable[[list[dict[str, Any]]], None]
type RemovedListener = Callable[[list[dict[str, Any]]], None]


def new_entry(
    *,
    time: str,
    title: str,
    message: str,
    icon: str = "",
    priority: str = PRIORITY_NORMAL,
    system: bool = False,
    image: str = "",
    video: str = "",
    camera: str = "",
    notification_id: str = "",
    open_until: str = "",
) -> dict[str, Any]:
    """Build a history entry with every field the card expects."""
    return {
        E_TIME: time,
        E_TITLE: title,
        E_MESSAGE: message,
        E_ICON: icon,
        E_IMAGE: image,
        E_VIDEO: video,
        E_CAMERA: camera,
        E_SYSTEM: system,
        E_PRIORITY: priority,
        E_ID: notification_id,
        E_OPEN_UNTIL: open_until,
        E_STATUS: "",
        E_STATUS_TIME: "",
    }


def normalize_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """Return the entry with every field present, as stored or by default."""
    defaults = new_entry(time=str(entry.get(E_TIME, "")), title="", message="")
    return {**defaults, **entry}


class NotificationHistory:
    """Notification history kept in a Home Assistant store, newest first."""

    def __init__(self, hass: HomeAssistant, max_entries: int) -> None:
        """Initialize the history."""
        self.hass = hass
        self.max_entries = max_entries
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._entries: list[dict[str, Any]] = []
        self._listeners: list[HistoryListener] = []
        # Called with entries that left the history (deleted or trimmed)
        self.on_removed: RemovedListener | None = None

    async def async_load(self) -> None:
        """Load the history from disk."""
        data = await self._store.async_load()
        entries = data.get("entries", []) if isinstance(data, dict) else []
        self._entries = [
            normalize_entry(e) for e in entries if isinstance(e, dict) and e.get(E_TIME)
        ]
        if len(self._entries) > self.max_entries:
            self._removed(self._entries[self.max_entries :])
            del self._entries[self.max_entries :]
            self._schedule_save()

    async def async_flush(self) -> None:
        """Write pending changes to disk immediately."""
        await self._store.async_save(self._data_to_save())

    @property
    def entries(self) -> list[dict[str, Any]]:
        """Return a copy of all entries, newest first."""
        return [dict(e) for e in self._entries]

    def get(self, time: str) -> dict[str, Any] | None:
        """Return a copy of the entry with the given time key."""
        for entry in self._entries:
            if entry[E_TIME] == time:
                return dict(entry)
        return None

    def unique_time(self, moment: datetime | None = None) -> str:
        """Return an ISO time stamp that is not yet used as a key.

        The time stamp doubles as the entry's unique key, so two notifications
        in the same millisecond get keys one millisecond apart.
        """
        moment = dt_util.as_local(moment or dt_util.now())
        used = {e[E_TIME] for e in self._entries}
        while (key := moment.isoformat(timespec="milliseconds")) in used:
            moment += timedelta(milliseconds=1)
        return key

    @callback
    def async_add(self, entry: dict[str, Any]) -> dict[str, Any]:
        """Insert a new entry at the top and trim the list."""
        self._entries.insert(0, dict(entry))
        self._removed(self._entries[self.max_entries :])
        del self._entries[self.max_entries :]
        self._changed()
        return dict(entry)

    @callback
    def async_update(
        self, predicate: Callable[[dict[str, Any]], bool], changes: dict[str, Any]
    ) -> int:
        """Apply changes to all entries matching the predicate."""
        count = 0
        for entry in self._entries:
            if predicate(entry):
                entry.update(changes)
                count += 1
        if count:
            self._changed()
        return count

    @callback
    def async_remove(self, time: str) -> bool:
        """Remove the entry with the given time key."""
        removed = [e for e in self._entries if e[E_TIME] == time]
        if not removed:
            return False
        self._entries = [e for e in self._entries if e[E_TIME] != time]
        self._removed(removed)
        self._changed()
        return True

    @callback
    def async_remove_older(self, cutoff: datetime) -> int:
        """Remove entries older than the cutoff, except open critical ones."""
        now = dt_util.now()

        def _expired(entry: dict[str, Any]) -> bool:
            time = dt_util.parse_datetime(entry[E_TIME])
            if time is None or time >= cutoff:
                return False
            until = dt_util.parse_datetime(entry.get(E_OPEN_UNTIL) or "")
            return not (until and until > now and not entry.get(E_STATUS))

        removed = [e for e in self._entries if _expired(e)]
        if not removed:
            return 0
        self._entries = [e for e in self._entries if not _expired(e)]
        self._removed(removed)
        self._changed()
        return len(removed)

    @callback
    def async_clear(self) -> None:
        """Remove all entries."""
        removed, self._entries = self._entries, []
        self._removed(removed)
        self._changed()

    @callback
    def async_subscribe(self, listener: HistoryListener) -> CALLBACK_TYPE:
        """Call the listener with the full list after every change."""
        self._listeners.append(listener)

        @callback
        def _unsubscribe() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return _unsubscribe

    @callback
    def _removed(self, entries: list[dict[str, Any]]) -> None:
        if entries and self.on_removed is not None:
            self.on_removed([dict(e) for e in entries])

    @callback
    def _changed(self) -> None:
        self._schedule_save()
        entries = self.entries
        for listener in list(self._listeners):
            try:
                listener(entries)
            except Exception:
                _LOGGER.exception("Error in notification history listener")
        # Websocket subscriptions follow the signal, so they keep working when
        # the config entry is reloaded and a new history object is created.
        async_dispatcher_send(self.hass, SIGNAL_HISTORY_CHANGED)

    @callback
    def _schedule_save(self) -> None:
        self._store.async_delay_save(self._data_to_save, SAVE_DELAY)

    @callback
    def _data_to_save(self) -> dict[str, Any]:
        return {"entries": self._entries}
