"""Critical notifications: repeat until confirmed, survive restarts."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field, fields
from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.util import dt as dt_util

from .const import (
    CONFIRM_ACTION_PREFIX,
    E_ID,
    E_STATUS,
    E_STATUS_TIME,
    E_TITLE,
    EVENT_CONFIRMED,
    EVENT_UNCONFIRMED,
    MOBILE_APP_ACTION_EVENT,
    SIGNAL_CRITICAL_CHANGED,
    SOURCE_APP,
    STATUS_CONFIRMED,
    STORAGE_KEY_CRITICAL,
    STORAGE_VERSION,
)
from .location import DataStore, current_location
from .sender import async_send_all
from .store import is_unconfirmed

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

    from .store import NotificationHistory

_LOGGER = logging.getLogger(__name__)

CLEAR_MESSAGE = "clear_notification"


@dataclass(slots=True)
class CriticalJob:
    """State of one open critical notification, persisted across restarts."""

    notification_id: str
    title: str
    services: list[str]
    payload: dict[str, Any]
    interval_minutes: int
    max_repeats: int
    started: str
    sent: int = 0
    # Runtime only
    wake: asyncio.Event = field(default_factory=asyncio.Event, repr=False)
    confirmed: bool = False

    @property
    def start_time(self) -> datetime:
        """Return the start as datetime."""
        return dt_util.parse_datetime(self.started) or dt_util.utcnow()

    @property
    def interval(self) -> timedelta:
        """Return the repeat interval."""
        return timedelta(minutes=self.interval_minutes)

    @property
    def deadline(self) -> datetime:
        """Return the end of the confirmation window."""
        return self.start_time + self.interval * self.max_repeats

    def to_store(self) -> dict[str, Any]:
        """Return the persisted fields."""
        return {
            f.name: getattr(self, f.name)
            for f in fields(self)
            if f.name not in ("wake", "confirmed")
        }


def open_until(start: datetime, interval_minutes: int, max_repeats: int) -> datetime:
    """Return the end of the confirmation window of a critical notification."""
    return start + timedelta(minutes=interval_minutes) * max_repeats


class CriticalManager:
    """Runs the repeat loops of all open critical notifications in parallel."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, history: NotificationHistory
    ) -> None:
        """Initialize the manager."""
        self.hass = hass
        self.entry = entry
        self.history = history
        self._store = DataStore(
            hass, STORAGE_VERSION, STORAGE_KEY_CRITICAL, current_location(hass).critical
        )
        self._jobs: dict[str, CriticalJob] = {}

    @property
    def open_ids(self) -> list[str]:
        """Return the ids of all open critical notifications."""
        return list(self._jobs)

    async def async_setup(self) -> None:
        """Listen for confirmations and resume open notifications."""
        self.entry.async_on_unload(
            self.hass.bus.async_listen(MOBILE_APP_ACTION_EVENT, self._handle_app_action)
        )
        data = await self._store.async_load() or {}
        for raw in data.get("jobs", []):
            try:
                job = CriticalJob(**raw)
            except TypeError:
                _LOGGER.warning(
                    "Dropping unreadable stored critical notification %s", raw
                )
                continue
            _LOGGER.debug("Resuming critical notification %s", job.notification_id)
            self._start(job)

    @callback
    def async_start(
        self,
        *,
        notification_id: str,
        title: str,
        services: list[str],
        payload: dict[str, Any],
        interval_minutes: int,
        max_repeats: int,
        started: datetime,
    ) -> None:
        """Start repeating a new critical notification."""
        job = CriticalJob(
            notification_id=notification_id,
            title=title,
            services=services,
            payload=payload,
            interval_minutes=interval_minutes,
            max_repeats=max_repeats,
            started=dt_util.as_utc(started).isoformat(),
        )
        self._start(job)
        self._save()

    @callback
    def _start(self, job: CriticalJob) -> None:
        self._jobs[job.notification_id] = job
        self.entry.async_create_background_task(
            self.hass,
            self._run(job),
            f"notification_hub critical {job.notification_id}",
        )

    async def _run(self, job: CriticalJob) -> None:
        """Send in fixed slots until confirmed or the window has passed.

        Slots are counted from the start time, so after a restart a slot that
        was already sent is not sent again and missed slots are skipped.
        """
        unsub: CALLBACK_TYPE | None = None
        try:
            while not job.confirmed:
                now = dt_util.utcnow()
                if now >= job.deadline:
                    self._finish_unconfirmed(job)
                    return
                slot = int((now - job.start_time) / job.interval)
                if job.sent <= slot:
                    job.sent = slot + 1
                    self._save()
                    await async_send_all(self.hass, job.services, job.payload)
                    if job.confirmed:
                        return
                wake_at = min(job.start_time + job.interval * job.sent, job.deadline)
                job.wake.clear()

                @callback
                def _wake(_now: datetime, _job: CriticalJob = job) -> None:
                    _job.wake.set()

                unsub = async_track_point_in_utc_time(self.hass, _wake, wake_at)
                await job.wake.wait()
                unsub()
                unsub = None
        finally:
            if unsub is not None:
                unsub()

    @callback
    def _finish_unconfirmed(self, job: CriticalJob) -> None:
        self._jobs.pop(job.notification_id, None)
        self._save()
        _LOGGER.info(
            "Critical notification %s ('%s') was not confirmed after %s sends",
            job.notification_id,
            job.title,
            job.sent,
        )
        self.hass.bus.async_fire(
            EVENT_UNCONFIRMED,
            {"id": job.notification_id, "title": job.title, "sends": job.sent},
        )

    @callback
    def _handle_app_action(self, event: Event) -> None:
        action = str(event.data.get("action") or "")
        if not action.startswith(CONFIRM_ACTION_PREFIX):
            return
        notification_id = action.removeprefix(CONFIRM_ACTION_PREFIX)
        if notification_id not in self._jobs and not self._history_open(
            notification_id
        ):
            return
        self.async_confirm(
            notification_id,
            source=SOURCE_APP,
            device=str(event.data.get("sourceDeviceName") or ""),
            user_id=event.context.user_id,
        )

    def _history_open(self, notification_id: str) -> bool:
        """Return whether the history has this id unconfirmed.

        Also after the repeat window has passed: such entries stay until they
        are confirmed, so confirming must remain possible.
        """
        return any(
            e[E_ID] == notification_id and is_unconfirmed(e)
            for e in self.history.entries
        )

    def can_confirm(self, notification_id: str) -> bool:
        """Return whether the id belongs to an open critical notification."""
        return notification_id in self._jobs or self._history_open(notification_id)

    @callback
    def async_confirm(
        self,
        notification_id: str,
        *,
        source: str,
        device: str = "",
        user_id: str | None = None,
    ) -> bool:
        """Confirm a critical notification; return False if it is unknown."""
        job = self._jobs.pop(notification_id, None)
        if job is None and not self._history_open(notification_id):
            return False

        title = job.title if job else ""
        if job is not None:
            job.confirmed = True
            job.wake.set()
            self._save()
            # Remove the notification from all devices it was sent to
            self.entry.async_create_task(
                self.hass,
                async_send_all(
                    self.hass,
                    job.services,
                    {"message": CLEAR_MESSAGE, "data": {"tag": notification_id}},
                ),
                f"notification_hub clear {notification_id}",
            )

        now = dt_util.now().isoformat(timespec="seconds")
        for entry in self.history.entries:
            if entry[E_ID] == notification_id:
                title = title or entry.get(E_TITLE, "")
        self.history.async_update(
            lambda e: e[E_ID] == notification_id,
            {E_STATUS: STATUS_CONFIRMED, E_STATUS_TIME: now},
        )
        _LOGGER.info(
            "Critical notification %s confirmed via %s", notification_id, source
        )
        self.hass.bus.async_fire(
            EVENT_CONFIRMED,
            {
                "id": notification_id,
                "title": title,
                "source": source,
                "device": device,
                "user_id": user_id,
            },
        )
        return True

    @callback
    def async_discard(self, notification_id: str) -> bool:
        """Stop a critical notification whose history entry was deleted.

        No more pushes are sent and the push is removed from all devices, but
        it does not count as confirmed: no event is fired.
        """
        job = self._jobs.pop(notification_id, None)
        if job is None:
            return False
        job.confirmed = True
        job.wake.set()
        self._save()
        self.entry.async_create_task(
            self.hass,
            async_send_all(
                self.hass,
                job.services,
                {"message": CLEAR_MESSAGE, "data": {"tag": notification_id}},
            ),
            f"notification_hub clear {notification_id}",
        )
        _LOGGER.info(
            "Critical notification %s deleted before it was confirmed",
            notification_id,
        )
        return True

    @callback
    def _save(self) -> None:
        self._store.async_delay_save(self._data_to_save, 1)
        async_dispatcher_send(self.hass, SIGNAL_CRITICAL_CHANGED)

    @callback
    def _data_to_save(self) -> dict[str, Any]:
        return {"jobs": [job.to_store() for job in self._jobs.values()]}

    async def async_flush(self) -> None:
        """Write the open notifications to disk now."""
        await self._store.async_save(self._data_to_save())
