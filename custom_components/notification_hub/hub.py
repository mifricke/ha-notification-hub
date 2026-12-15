"""Central object of a Notification Hub config entry."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
import secrets
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .alarm import STATUS_REPEAT_MINUTES, AlarmManager
from .const import (
    CONF_ALARM_RECIPIENTS,
    CONF_CLIP_DURATION,
    CONF_CLIP_LOOKBACK,
    CONF_DEFAULT_RECIPIENTS,
    CONF_EXTERNAL_URL,
    CONF_RETENTION_DAYS,
    CONF_SYSTEM_RECIPIENTS,
    CONF_TAP_URL,
    DEFAULT_CLIP_DURATION,
    DEFAULT_CLIP_LOOKBACK,
    DEFAULT_RETENTION_DAYS,
    E_IMAGE,
    E_TIME,
    E_VIDEO,
    ID_PREFIX,
    PRIORITY_CRITICAL,
)
from .critical import CriticalManager, open_until
from .location import missing_files
from .media import (
    PUSH_SIGNATURE_LIFETIME,
    SNAPSHOT_TIMEOUT,
    SNAPSHOT_TIMEOUT_CRITICAL,
    async_check_preload_stream,
    async_cleanup_media,
    async_delete_media,
    async_record_clip,
    async_save_snapshot,
    external_base_url,
    file_stamp,
    media_dir,
    media_name,
    media_path,
    sign_for_push,
)
from .sender import (
    async_send_all,
    build_push_data,
    confirm_title,
    resolve_recipients,
)
from .store import NotificationHistory, is_unconfirmed, new_entry

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

_LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class SendRequest:
    """Validated input of the send action."""

    title: str
    message: str
    recipients: list[str]
    priority: str
    system: bool
    store: bool
    camera: str | None = None
    video: bool = False
    icon: str = ""
    interval_minutes: int = 2
    max_repeats: int = 10


def new_file_base(moment: datetime) -> str:
    """Return ``YYYYMMDD_HHMMSS_<10 random digits>``.

    It names the snapshot and clip files and is part of the notification id.
    """
    return f"{file_stamp(moment)}_{secrets.randbelow(10**10):010d}"


class NotificationHub:
    """Sends notifications and keeps the history of one config entry."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, history: NotificationHistory
    ) -> None:
        """Initialize the hub."""
        self.hass = hass
        self.entry = entry
        self.history = history
        self.critical = CriticalManager(hass, entry, history)
        # Alarm recipients, else the default recipients, else the system ones
        self.alarm = AlarmManager(
            hass,
            entry,
            history,
            lambda targets: self.resolve_services(targets, False),
            self._async_send_alarm_status,
        )
        # Set by the mode switches; critical notifications ignore both.
        # Do not disturb: no push. Privacy mode: no push and no history entry.
        self.do_not_disturb = False
        self.privacy_mode = False
        # Maintenance mode: every push only goes to the system recipients
        self.maintenance_mode = False
        history.on_removed = self._entries_removed

    @property
    def options(self) -> dict[str, Any]:
        """Return the entry options."""
        return dict(self.entry.options)

    def resolve_services(self, recipients: list[str], system: bool) -> list[str]:
        """Return the notify services a message goes to.

        System messages go to the system recipients only. Otherwise the given
        recipients are used, or the default recipients if none were given. If
        nothing is left after resolution, the system recipients are the final
        fallback. In maintenance mode every message goes to the system
        recipients only.
        """
        services: list[str] = []
        if self.maintenance_mode:
            # Also critical notifications and alarm delays, e.g. while testing
            return resolve_recipients(
                self.hass, self.options.get(CONF_SYSTEM_RECIPIENTS, [])
            )
        if not system:
            targets = recipients or self.options.get(CONF_DEFAULT_RECIPIENTS, [])
            services = resolve_recipients(self.hass, targets)
        if not services:
            services = resolve_recipients(
                self.hass, self.options.get(CONF_SYSTEM_RECIPIENTS, [])
            )
        return services

    async def _async_send_alarm_status(
        self, title: str, message: str, priority: str, icon: str, max_repeats: int
    ) -> None:
        """Send a status message of an alarm panel to the alarm recipients."""
        request = SendRequest(
            title=title,
            message=message,
            recipients=list(self.options.get(CONF_ALARM_RECIPIENTS) or []),
            priority=priority,
            system=False,
            store=True,
            icon=icon,
            interval_minutes=STATUS_REPEAT_MINUTES,
        )
        if max_repeats:
            request.max_repeats = max_repeats
        await self.async_send(request)

    async def async_send(self, request: SendRequest) -> dict[str, Any]:
        """Send a notification and record it in the history."""
        if self.privacy_mode and request.priority != PRIORITY_CRITICAL:
            # Nothing is pushed, recorded or captured from a camera
            _LOGGER.debug("Privacy mode is on, '%s' suppressed", request.title)
            return {"id": "", "time": ""}

        services = self.resolve_services(request.recipients, request.system)
        if not services:
            _LOGGER.warning(
                "No recipient for notification '%s': configure default or system "
                "recipients in the Notification Hub options",
                request.title,
            )

        # Without a recipient nobody could confirm, so nothing is repeated
        critical = request.priority == PRIORITY_CRITICAL and bool(services)
        started = dt_util.now()
        base = new_file_base(started)
        notification_id = f"{ID_PREFIX}{base}" if critical else ""
        time = self.history.unique_time(started)
        until = (
            open_until(started, request.interval_minutes, request.max_repeats)
            if critical
            else None
        )

        image_path = ""
        if request.camera and await async_save_snapshot(
            self.hass,
            request.camera,
            f"{base}.jpg",
            SNAPSHOT_TIMEOUT_CRITICAL
            if request.priority == PRIORITY_CRITICAL
            else SNAPSHOT_TIMEOUT,
        ):
            image_path = media_path(f"{base}.jpg")

        if request.store:
            self.history.async_add(
                new_entry(
                    time=time,
                    title=request.title,
                    message=request.message,
                    icon=request.icon,
                    priority=request.priority,
                    system=request.system,
                    image=image_path,
                    camera=request.camera or "",
                    notification_id=notification_id,
                    open_until=until.isoformat(timespec="seconds") if until else "",
                )
            )

        if request.camera and request.video and request.store:
            # The clip is only shown in the history, so it is only recorded
            # for notifications that are stored there.
            # camera.record blocks for the whole recording, so it runs in
            # parallel; the push goes out right away with the snapshot.
            self.entry.async_create_task(
                self.hass,
                self._async_record(request.camera, f"{base}.mp4", time),
                f"notification_hub record {time}",
            )

        payload: dict[str, Any] = {
            "title": request.title,
            "message": request.message,
        }
        if data := build_push_data(
            request.priority,
            tap_url=self.options.get(CONF_TAP_URL) or None,
            image_url=self._push_image_url(image_path, until),
            icon=request.icon or None,
            notification_id=notification_id or None,
            confirm_label=confirm_title(self.hass.config.language),
        ):
            payload["data"] = data

        if critical:
            # The manager sends the first push right away and repeats it
            # until it is confirmed.
            self.critical.async_start(
                notification_id=notification_id,
                title=request.title,
                services=services,
                payload=payload,
                interval_minutes=request.interval_minutes,
                max_repeats=request.max_repeats,
                started=started,
            )
        elif services and self.do_not_disturb:
            _LOGGER.debug("Do not disturb is on, push of '%s' held back", request.title)
        elif services:
            # Deliver in the background so the action returns immediately.
            self.entry.async_create_task(
                self.hass,
                async_send_all(self.hass, services, payload),
                f"notification_hub send {time}",
            )

        return {"id": notification_id, "time": time}

    def _push_image_url(self, image_path: str, until: datetime | None) -> str | None:
        """Return the snapshot URL for the push.

        By default the path stays relative: the companion app prefixes the
        server URL it is currently connected with and authenticates the
        request itself, so the image loads at home, on the road and through
        a VPN alike. A signed path is not used there, the app fails to load
        it. Only with a configured external base URL an absolute, signed URL
        is sent, for apps or setups that cannot resolve relative paths.
        """
        if not image_path:
            return None
        base = external_base_url(self.options.get(CONF_EXTERNAL_URL))
        if base is None:
            return image_path
        lifetime = PUSH_SIGNATURE_LIFETIME
        if until is not None:
            # Repeated critical pushes must still show the image at the end
            lifetime += until - dt_util.now()
        return f"{base}{sign_for_push(self.hass, image_path, lifetime)}"

    async def _async_record(self, camera: str, name: str, time: str) -> None:
        """Record the clip and add it to the history entry when complete."""
        await async_check_preload_stream(self.hass, camera)
        recorded = await async_record_clip(
            self.hass,
            camera,
            name,
            int(self.options.get(CONF_CLIP_DURATION, DEFAULT_CLIP_DURATION)),
            int(self.options.get(CONF_CLIP_LOOKBACK, DEFAULT_CLIP_LOOKBACK)),
        )
        if recorded and not self.history.async_update(
            lambda e: e[E_TIME] == time, {E_VIDEO: media_path(name)}
        ):
            # The entry was deleted while recording
            await async_delete_media(self.hass, [name])

    @callback
    def _entries_removed(self, entries: list[dict[str, Any]]) -> None:
        """Delete the snapshots and clips of entries that left the history."""
        names = [
            name
            for entry in entries
            for key in (E_IMAGE, E_VIDEO)
            if (name := media_name(entry.get(key) or ""))
        ]
        if names:
            self.entry.async_create_task(
                self.hass,
                async_delete_media(self.hass, names),
                "notification_hub delete media",
            )

    async def async_cleanup(self) -> None:
        """Apply the age and count limits to the history and the media files.

        Entries leave the history together with their files; unconfirmed
        critical entries stay with theirs. Files without an entry (e.g. of
        notifications not kept in the history) are deleted by age. Entries whose
        snapshot or clip is missing, e.g. after restoring a backup without the
        media or after files were deleted by hand, are removed too; unconfirmed
        critical entries only lose the missing image or video.
        """
        days = int(self.options.get(CONF_RETENTION_DAYS, DEFAULT_RETENTION_DAYS))
        self.history.async_remove_older(dt_util.now() - timedelta(days=days))
        self.history.async_trim()
        keep = {
            name
            for e in self.history.entries
            if is_unconfirmed(e)
            for key in (E_IMAGE, E_VIDEO)
            if (name := media_name(e.get(key) or ""))
        }
        await async_cleanup_media(self.hass, days, keep)
        await self._async_drop_missing_media()

    async def _async_drop_missing_media(self) -> None:
        """Remove entries whose snapshot or clip no longer exists."""
        names = {
            name
            for e in self.history.entries
            for key in (E_IMAGE, E_VIDEO)
            if (name := media_name(e.get(key) or ""))
        }
        if not names:
            return
        missing = await self.hass.async_add_executor_job(
            missing_files, media_dir(self.hass), names
        )
        if not missing:
            return

        def _lost(entry: dict[str, Any]) -> bool:
            return any(
                media_name(entry.get(k) or "") in missing for k in (E_IMAGE, E_VIDEO)
            )

        removed = self.history.async_remove_matching(
            lambda e: _lost(e) and not is_unconfirmed(e)
        )
        for key in (E_IMAGE, E_VIDEO):
            self.history.async_update(
                lambda e, key=key: media_name(e.get(key) or "") in missing, {key: ""}
            )
        _LOGGER.info(
            "Removed %s history entries whose snapshot or clip is missing", removed
        )
