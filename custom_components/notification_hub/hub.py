"""Central object of a Notification Hub config entry."""

from __future__ import annotations

from dataclasses import dataclass
import logging
import secrets
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import (
    CONF_DEFAULT_RECIPIENTS,
    CONF_SYSTEM_RECIPIENTS,
    CONF_TAP_URL,
    ID_PREFIX,
    PRIORITY_CRITICAL,
)
from .critical import CriticalManager, open_until
from .sender import (
    async_send_all,
    build_push_data,
    confirm_title,
    resolve_recipients,
)
from .store import NotificationHistory, new_entry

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
    interval_minutes: int = 2
    max_repeats: int = 10


def new_notification_id() -> str:
    """Return an id like ``notification_20261213_081400_0123456789``."""
    stamp = dt_util.now().strftime("%Y%m%d_%H%M%S")
    return f"{ID_PREFIX}{stamp}_{secrets.randbelow(10**10):010d}"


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

    @property
    def options(self) -> dict[str, Any]:
        """Return the entry options."""
        return dict(self.entry.options)

    def resolve_services(self, recipients: list[str], system: bool) -> list[str]:
        """Return the notify services a message goes to.

        System messages go to the system recipients only. Otherwise the given
        recipients are used, or the default recipients if none were given. If
        nothing is left after resolution, the system recipients are the final
        fallback.
        """
        services: list[str] = []
        if not system:
            targets = recipients or self.options.get(CONF_DEFAULT_RECIPIENTS, [])
            services = resolve_recipients(self.hass, targets)
        if not services:
            services = resolve_recipients(
                self.hass, self.options.get(CONF_SYSTEM_RECIPIENTS, [])
            )
        return services

    async def async_send(self, request: SendRequest) -> dict[str, Any]:
        """Send a notification and record it in the history."""
        if request.camera:
            _LOGGER.warning(
                "Camera attachments are not supported yet; sending %s without image",
                request.camera,
            )

        services = self.resolve_services(request.recipients, request.system)
        if not services:
            _LOGGER.warning(
                "No recipient for notification '%s': configure default or system "
                "recipients in the Notification Hub options",
                request.title,
            )

        critical = request.priority == PRIORITY_CRITICAL
        notification_id = new_notification_id() if critical else ""
        started = dt_util.now()
        time = self.history.unique_time(started)
        until = (
            open_until(started, request.interval_minutes, request.max_repeats)
            if critical
            else None
        )

        if request.store:
            self.history.async_add(
                new_entry(
                    time=time,
                    title=request.title,
                    message=request.message,
                    priority=request.priority,
                    system=request.system,
                    notification_id=notification_id,
                    open_until=until.isoformat(timespec="seconds") if until else "",
                )
            )

        payload: dict[str, Any] = {
            "title": request.title,
            "message": request.message,
        }
        if data := build_push_data(
            request.priority,
            tap_url=self.options.get(CONF_TAP_URL) or None,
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
        elif services:
            # Deliver in the background so the action returns immediately,
            # like the original script started via script.turn_on.
            self.entry.async_create_task(
                self.hass,
                async_send_all(self.hass, services, payload),
                f"notification_hub send {time}",
            )

        return {"id": notification_id, "time": time}
