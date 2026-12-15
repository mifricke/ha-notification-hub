"""Alarm delays of alarm panels: a live push and a pinned card entry to cancel.

While a selected alarm panel is ``pending`` (alarm delay), the recipients get
a push with a countdown and a "Cancel alarm" button, and the history gets an
entry that the card pins on top with a cancel button. Cancelling disarms the
panel, with the stored code or one entered in the card. When the delay ends
(disarmed, triggered or otherwise), the push is removed and the entry tells
how it ended.

With the option "Status messages" the recipients also get a push when a panel
is armed, disarmed or triggered, or fails to arm (Alarmo). An alarm delay then
leaves no entry of its own: when it ends, its push and entry disappear and the
message of the new state follows, so a cancelled alarm is reported once.

The remaining time comes from the panel's ``delay`` attribute (Alarmo, in
seconds, counted from the moment it was set), otherwise from the option
"Alarm delay". Do not disturb and privacy mode do not apply: an alarm delay
is about the security of the home.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
import secrets
from typing import TYPE_CHECKING, Any

from homeassistant.const import (
    ATTR_CODE,
    ATTR_ENTITY_ID,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import (
    Context,
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util

from .const import (
    ALARM_CANCEL_ACTION_PREFIX,
    ALARM_ID_PREFIX,
    CONF_ALARM_CODE,
    CONF_ALARM_DELAY,
    CONF_ALARM_LIVE_UPDATE,
    CONF_ALARM_PANELS,
    CONF_ALARM_RECIPIENTS,
    CONF_ALARM_STATUS,
    CONF_TAP_URL,
    DEFAULT_ALARM_DELAY,
    DOMAIN,
    E_CODE_NEEDED,
    E_ENTITY,
    E_ICON,
    E_ID,
    E_KIND,
    E_MESSAGE,
    E_OPEN_UNTIL,
    E_STATUS,
    E_STATUS_BY,
    E_STATUS_TIME,
    E_TITLE,
    KIND_ALARM,
    MOBILE_APP_ACTION_EVENT,
    PRIORITY_CRITICAL,
    PRIORITY_NORMAL,
    PRIORITY_URGENT,
    STATUS_DISARMED,
    STATUS_ENDED,
    STATUS_TRIGGERED,
)
from .media import file_stamp
from .sender import async_send_all
from .store import new_entry

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

    from .store import NotificationHistory

_LOGGER = logging.getLogger(__name__)

ALARM_DOMAIN = "alarm_control_panel"
STATE_PENDING = "pending"
STATE_DISARMED = "disarmed"
STATE_TRIGGERED = "triggered"
# Attributes of the panel: remaining alarm delay in seconds (Alarmo), the code
# format (set if disarming needs a code) and who changed the state (Alarmo)
ATTR_DELAY = "delay"
ATTR_CODE_FORMAT = "code_format"
ATTR_CHANGED_BY = "changed_by"
# Alarmo: sensors that are open (trigger, failed to arm) or bypassed when armed
ATTR_OPEN_SENSORS = "open_sensors"
ATTR_BYPASSED_SENSORS = "bypassed_sensors"
# Fired by Alarmo when arming fails; reason "open_sensors" with "sensors"
EVENT_ALARMO_FAILED_TO_ARM = "alarmo_failed_to_arm"
REASON_OPEN_SENSORS = "open_sensors"
ARMED_STATES = (
    "armed_away",
    "armed_home",
    "armed_night",
    "armed_vacation",
    "armed_custom_bypass",
)
STATUS_FAILED = "failed"
# Repeats of the critical messages, every minute until confirmed
STATUS_REPEAT_MINUTES = 1
STATUS_MAX_REPEATS = {STATE_TRIGGERED: 30, STATUS_FAILED: 50}
STATUS_ICONS = {
    "armed": "mdi:shield-lock",
    STATE_DISARMED: "mdi:shield-off-outline",
    STATE_TRIGGERED: "mdi:alarm-light",
    STATUS_FAILED: "mdi:shield-alert-outline",
}

CLEAR_MESSAGE = "clear_notification"
# Android channel of alarm delay pushes, created by the app on first use
ANDROID_CHANNEL_ALARM = "Notification Hub alarm"
ALARM_COLOR = "#db4437"
# Android removes the push by itself this long after the delay has ended, in
# case the message that removes it does not arrive
PUSH_TIMEOUT_MARGIN = 120
# A changed delay of less than this is no new countdown (rounding of seconds)
UNTIL_TOLERANCE = timedelta(seconds=2)

ICONS = {
    "": "mdi:shield-alert",
    STATUS_DISARMED: "mdi:shield-off-outline",
    STATUS_TRIGGERED: "mdi:alarm-light",
    STATUS_ENDED: "mdi:shield-outline",
}

# Texts of the push and the history entry, by Home Assistant language
ALARM_TEXTS: dict[str, dict[str, str]] = {
    "de": {
        "title": "Alarm wird gleich ausgelöst",
        "short": "Alarm",
        "running": "{panel}: Alarm um {t}, falls nicht abgebrochen.",
        "cancel": "Alarm abbrechen",
        "cancel_failed": "{panel}: Abbrechen fehlgeschlagen, Alarm um {t}.",
        "disarmed_by": "Unscharf geschaltet von {by} um {t}",
        "disarmed": "Unscharf geschaltet um {t}",
        "triggered": "Alarm ausgelöst um {t}",
        "ended": "Alarmverzögerung beendet um {t}",
        "armed_title": "Alarm scharf geschaltet",
        "armed": "Modus: {mode}\nIgnorierte Sensoren: {sensors}",
        "armed_away": "Abwesend",
        "armed_home": "Zuhause",
        "armed_night": "Nacht",
        "armed_vacation": "Urlaub",
        "armed_custom_bypass": "Benutzerdefiniert",
        "no_sensors": "keine",
        "disarmed_title": "Alarm unscharf geschaltet",
        "status_disarmed_by": "Unscharf geschaltet von {by}.",
        "status_disarmed": "Unscharf geschaltet.",
        "status_cancelled_by": "Alarm abgebrochen von {by}.",
        "status_cancelled": "Alarm abgebrochen.",
        "triggered_title": "Alarm ausgelöst!",
        "failed_title": "Scharfschaltung fehlgeschlagen!",
        "reason": "Grund: {sensors}.",
        "unknown": "unbekannt",
    },
    "en": {
        "title": "Alarm about to go off",
        "short": "Alarm",
        "running": "{panel}: alarm at {t} unless cancelled.",
        "cancel": "Cancel alarm",
        "cancel_failed": "{panel}: cancelling failed, alarm at {t}.",
        "disarmed_by": "Disarmed by {by} at {t}",
        "disarmed": "Disarmed at {t}",
        "triggered": "Alarm triggered at {t}",
        "ended": "Alarm delay ended at {t}",
        "armed_title": "Alarm armed",
        "armed": "Mode: {mode}\nBypassed sensors: {sensors}",
        "armed_away": "Away",
        "armed_home": "Home",
        "armed_night": "Night",
        "armed_vacation": "Vacation",
        "armed_custom_bypass": "Custom",
        "no_sensors": "none",
        "disarmed_title": "Alarm disarmed",
        "status_disarmed_by": "Disarmed by {by}.",
        "status_disarmed": "Disarmed.",
        "status_cancelled_by": "Alarm cancelled by {by}.",
        "status_cancelled": "Alarm cancelled.",
        "triggered_title": "Alarm triggered!",
        "failed_title": "Arming failed!",
        "reason": "Reason: {sensors}.",
        "unknown": "unknown",
    },
}


def alarm_texts(language: str | None) -> dict[str, str]:
    """Return the texts for the given language, English if unknown."""
    return ALARM_TEXTS.get((language or "en").split("-")[0].lower(), ALARM_TEXTS["en"])


def _clock(moment: datetime) -> str:
    return dt_util.as_local(moment).strftime("%H:%M:%S")


def _reported_delay(state: State) -> int | None:
    """Return the remaining delay the panel reports, in seconds."""
    delay = state.attributes.get(ATTR_DELAY)
    if isinstance(delay, bool) or not isinstance(delay, int | float) or delay <= 0:
        return None
    return int(delay)


@dataclass(slots=True)
class Countdown:
    """A running alarm delay of one alarm panel."""

    entity_id: str
    notification_id: str
    until: datetime
    # Delay reported by the panel when ``until`` was set; None: from the option
    delay: int | None
    services: list[str]


class AlarmManager:
    """Follows the selected alarm panels and handles their alarm delays."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        history: NotificationHistory,
        resolve_services: Callable[[list[str]], list[str]],
        send_status: Callable[[str, str, str, str, int], Awaitable[Any]],
    ) -> None:
        """Initialize the manager."""
        self.hass = hass
        self.entry = entry
        self.history = history
        self._resolve_services = resolve_services
        # Sends a status message like the send action: title, message,
        # priority, icon, max repeats of a critical one
        self._send_status = send_status
        self._active: dict[str, Countdown] = {}
        # Entries of delays that were running before a restart or reload, by
        # panel, until the panel reports its state again
        self._stale: dict[str, str] = {}
        # Who cancelled, by notification id, until the panel reports disarmed
        self._cancelled_by: dict[str, str] = {}

    @property
    def panels(self) -> list[str]:
        """Return the alarm panels that are followed."""
        return [p for p in self.entry.options.get(CONF_ALARM_PANELS) or [] if p]

    @property
    def status_enabled(self) -> bool:
        """Return whether status messages are sent.

        On unless switched off, also for entries saved before the option existed.
        """
        return bool(self.entry.options.get(CONF_ALARM_STATUS, True))

    @property
    def _texts(self) -> dict[str, str]:
        return alarm_texts(self.hass.config.language)

    @property
    def _code(self) -> str:
        return str(self.entry.options.get(CONF_ALARM_CODE) or "")

    @property
    def running_ids(self) -> list[str]:
        """Return the ids of all running alarm delays."""
        return [c.notification_id for c in self._active.values()]

    async def async_setup(self) -> None:
        """Follow the panels and pick up delays that were running before."""
        self.entry.async_on_unload(
            self.hass.bus.async_listen(MOBILE_APP_ACTION_EVENT, self._handle_app_action)
        )
        panels = self.panels
        for e in self.history.entries:
            if e.get(E_KIND) != KIND_ALARM or e.get(E_STATUS):
                continue
            if e.get(E_ENTITY) in panels and e[E_ENTITY] not in self._stale:
                self._stale[e[E_ENTITY]] = e[E_ID]
            else:
                # Panel no longer followed, or a second entry of the same panel
                self._end_entry(e[E_ID], STATUS_ENDED, "")
        if not panels:
            return
        self.entry.async_on_unload(
            async_track_state_change_event(self.hass, panels, self._state_changed)
        )
        if self.status_enabled:
            self.entry.async_on_unload(
                self.hass.bus.async_listen(
                    EVENT_ALARMO_FAILED_TO_ARM, self._failed_to_arm
                )
            )
        for entity_id in panels:
            self._apply(entity_id, self.hass.states.get(entity_id))

    @callback
    def _state_changed(self, event: Event[EventStateChangedData]) -> None:
        entity_id = event.data["entity_id"]
        old, new = event.data["old_state"], event.data["new_state"]
        active = self._active.get(entity_id)
        by = self._cancelled_by.get(active.notification_id, "") if active else ""
        self._apply(entity_id, new)
        if (
            self.status_enabled
            and new is not None
            and old is not None
            # Not when the panel comes back after a restart, but when it was
            # briefly unavailable during an alarm delay: the delay's entry is
            # gone, so the message of the new state must follow
            and (
                old.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)
                or active is not None
            )
            and old.state != new.state
        ):
            self._status(entity_id, new, by, ended_delay=active is not None)

    @callback
    def _apply(self, entity_id: str, state: State | None) -> None:
        """Start, update or end the countdown of a panel for its new state."""
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            # E.g. while the panel is set up again after a restart
            return
        active = self._active.get(entity_id)
        if state.state == STATE_PENDING:
            if active is not None:
                self._update(active, state)
            elif (notification_id := self._stale.pop(entity_id, None)) is not None:
                self._resume(entity_id, notification_id, state)
            else:
                self._start(entity_id, state)
            return
        if active is not None:
            del self._active[entity_id]
            status, by = self._outcome(active.notification_id, state)
            if self.status_enabled:
                # The message of the new state follows instead
                self.history.async_remove_matching(
                    lambda e: e[E_ID] == active.notification_id
                )
                _LOGGER.info(
                    "Alarm delay %s ended: %s %s", active.notification_id, status, by
                )
            else:
                self._end_entry(active.notification_id, status, by)
            self._clear(active)
        elif (notification_id := self._stale.pop(entity_id, None)) is not None:
            status, by = self._outcome(notification_id, state)
            self._end_entry(notification_id, status, by)

    def _until(self, delay: int | None, since: datetime) -> datetime:
        seconds = delay
        if seconds is None:
            seconds = int(
                self.entry.options.get(CONF_ALARM_DELAY) or DEFAULT_ALARM_DELAY
            )
        return since + timedelta(seconds=seconds)

    @callback
    def _start(self, entity_id: str, state: State) -> None:
        now = dt_util.now()
        delay = _reported_delay(state)
        until = self._until(delay, state.last_changed)
        notification_id = (
            f"{ALARM_ID_PREFIX}{file_stamp(now)}_{secrets.randbelow(10**10):010d}"
        )
        self.history.async_add(
            new_entry(
                time=self.history.unique_time(now),
                # While it runs the entry says what is about to happen; when it
                # ends, the name of the panel becomes the title
                title=self._texts["title"],
                message=self._running_text(entity_id, until),
                icon=ICONS[""],
                priority=PRIORITY_URGENT,
                notification_id=notification_id,
                open_until=dt_util.as_local(until).isoformat(timespec="seconds"),
                kind=KIND_ALARM,
                entity_id=entity_id,
                code_needed=bool(state.attributes.get(ATTR_CODE_FORMAT))
                and not self._code,
            )
        )
        countdown = Countdown(
            entity_id=entity_id,
            notification_id=notification_id,
            until=until,
            delay=delay,
            services=self._services(),
        )
        self._active[entity_id] = countdown
        _LOGGER.info("Alarm delay of %s until %s", entity_id, _clock(until))
        self._push(countdown)

    @callback
    def _resume(self, entity_id: str, notification_id: str, state: State) -> None:
        """Take over the entry of a delay that ran before a restart or reload."""
        entry = next(
            (e for e in self.history.entries if e[E_ID] == notification_id), None
        )
        until = dt_util.parse_datetime(entry[E_OPEN_UNTIL]) if entry else None
        if until is None:
            self._end_entry(notification_id, STATUS_ENDED, "")
            self._start(entity_id, state)
            return
        countdown = Countdown(
            entity_id=entity_id,
            notification_id=notification_id,
            until=until,
            delay=_reported_delay(state),
            services=self._services(),
        )
        self._active[entity_id] = countdown
        # The panel may have started its delay anew (Alarmo does after a restart)
        self._update(countdown, state, since=state.last_changed)

    @callback
    def _update(
        self, countdown: Countdown, state: State, since: datetime | None = None
    ) -> None:
        """Follow a changed delay, e.g. when Alarmo shortens it for a sensor."""
        delay = _reported_delay(state)
        if delay is None or (delay == countdown.delay and since is None):
            return
        until = self._until(delay, since or state.last_updated)
        countdown.delay = delay
        if abs(until - countdown.until) < UNTIL_TOLERANCE:
            return
        countdown.until = until
        self.history.async_update(
            lambda e: e[E_ID] == countdown.notification_id,
            {
                E_OPEN_UNTIL: dt_util.as_local(until).isoformat(timespec="seconds"),
                E_MESSAGE: self._running_text(countdown.entity_id, until),
            },
        )
        self._push(countdown, quiet=True)

    def _outcome(self, notification_id: str, state: State) -> tuple[str, str]:
        """Return how a delay ended and who ended it."""
        by = self._cancelled_by.pop(notification_id, "")
        if state.state == STATE_DISARMED:
            return STATUS_DISARMED, by or str(
                state.attributes.get(ATTR_CHANGED_BY) or ""
            )
        if state.state == STATE_TRIGGERED:
            return STATUS_TRIGGERED, ""
        return STATUS_ENDED, ""

    def _name(self, entity_id: str) -> str:
        """Return the name of an alarm panel."""
        state = self.hass.states.get(entity_id)
        return state.name if state else entity_id

    def _running_text(
        self, entity_id: str, until: datetime, key: str = "running"
    ) -> str:
        return self._texts[key].format(panel=self._name(entity_id), t=_clock(until))

    @callback
    def _end_entry(self, notification_id: str, status: str, by: str) -> None:
        now = dt_util.now()
        key = "disarmed_by" if status == STATUS_DISARMED and by else status
        entity_id = next(
            (
                e.get(E_ENTITY) or ""
                for e in self.history.entries
                if e[E_ID] == notification_id
            ),
            "",
        )
        self.history.async_update(
            lambda e: e[E_ID] == notification_id,
            {
                E_TITLE: self._name(entity_id) if entity_id else self._texts["short"],
                E_STATUS: status,
                E_STATUS_TIME: now.isoformat(timespec="seconds"),
                E_STATUS_BY: by,
                E_MESSAGE: self._texts[key].format(t=_clock(now), by=by),
                E_ICON: ICONS[status],
                E_CODE_NEEDED: False,
            },
        )
        _LOGGER.info("Alarm delay %s ended: %s %s", notification_id, status, by)

    def _sensor_names(self, sensors: Any) -> str:
        """Return the names of Alarmo's sensors (a dict or a list of entities)."""
        names = [
            state.name if (state := self.hass.states.get(str(e))) else str(e)
            for e in (sensors or [])
        ]
        return ", ".join(names)

    def _prefix(self, entity_id: str) -> str:
        """Name the panel in the message if more than one is followed."""
        return f"{self._name(entity_id)}: " if len(self.panels) > 1 else ""

    @callback
    def _status(
        self, entity_id: str, state: State, by: str, *, ended_delay: bool
    ) -> None:
        """Send the status message of a panel's new state."""
        texts = self._texts
        if state.state in ARMED_STATES:
            sensors = self._sensor_names(state.attributes.get(ATTR_BYPASSED_SENSORS))
            self._send(
                texts["armed_title"],
                self._prefix(entity_id)
                + texts["armed"].format(
                    mode=texts[state.state], sensors=sensors or texts["no_sensors"]
                ),
                PRIORITY_NORMAL,
                STATUS_ICONS["armed"],
            )
        elif state.state == STATE_DISARMED:
            by = by or str(state.attributes.get(ATTR_CHANGED_BY) or "")
            key = "status_cancelled" if ended_delay else "status_disarmed"
            self._send(
                texts["disarmed_title"],
                self._prefix(entity_id)
                + texts[f"{key}_by" if by else key].format(by=by),
                PRIORITY_NORMAL,
                STATUS_ICONS[STATE_DISARMED],
            )
        elif state.state == STATE_TRIGGERED:
            sensors = self._sensor_names(state.attributes.get(ATTR_OPEN_SENSORS))
            self._send(
                texts["triggered_title"],
                self._prefix(entity_id)
                + texts["reason"].format(sensors=sensors or texts["unknown"]),
                PRIORITY_CRITICAL,
                STATUS_ICONS[STATE_TRIGGERED],
                STATUS_MAX_REPEATS[STATE_TRIGGERED],
            )

    @callback
    def _failed_to_arm(self, event: Event) -> None:
        """Report that Alarmo could not arm because of open sensors."""
        entity_id = str(event.data.get(ATTR_ENTITY_ID) or "")
        if (
            event.data.get("reason") != REASON_OPEN_SENSORS
            or entity_id not in self.panels
        ):
            return
        state = self.hass.states.get(entity_id)
        sensors = self._sensor_names(
            event.data.get("sensors")
            or (state.attributes.get(ATTR_OPEN_SENSORS) if state else None)
        )
        texts = self._texts
        self._send(
            texts["failed_title"],
            self._prefix(entity_id)
            + texts["reason"].format(sensors=sensors or texts["unknown"]),
            PRIORITY_CRITICAL,
            STATUS_ICONS[STATUS_FAILED],
            STATUS_MAX_REPEATS[STATUS_FAILED],
        )

    @callback
    def _send(
        self, title: str, message: str, priority: str, icon: str, max_repeats: int = 0
    ) -> None:
        self.entry.async_create_task(
            self.hass,
            self._send_status(title, message, priority, icon, max_repeats),
            f"notification_hub alarm status {title}",
        )

    def _services(self) -> list[str]:
        return self._resolve_services(
            list(self.entry.options.get(CONF_ALARM_RECIPIENTS) or [])
        )

    def _payload(
        self, countdown: Countdown, *, quiet: bool = False, failed: bool = False
    ) -> dict[str, Any]:
        """Return the push of a running delay.

        Android counts down to ``when`` on its own (chronometer), iOS shows the
        time in the text, or counts down as Live Activity. The cancel button
        only works on an unlocked phone (Android 12+, iOS).
        """
        texts = self._texts
        remaining = max(0, int((countdown.until - dt_util.utcnow()).total_seconds()))
        data: dict[str, Any] = {
            "tag": countdown.notification_id,
            "notification_icon": ICONS[""],
            # Live Activity / Live Update: shown in the Dynamic Island and the
            # status bar chip
            "critical_text": texts["short"],
            "push": {"interruption-level": "passive" if quiet else "time-sensitive"},
            "channel": ANDROID_CHANNEL_ALARM,
            "importance": "high",
            "priority": "high",
            "ttl": 0,
            "chronometer": True,
            "when": int(countdown.until.timestamp()),
            "timeout": remaining + PUSH_TIMEOUT_MARGIN,
            "actions": [
                {
                    "action": f"{ALARM_CANCEL_ACTION_PREFIX}{countdown.notification_id}",
                    "title": texts["cancel"],
                    "authenticationRequired": True,
                    "destructive": True,
                }
            ],
        }
        if quiet:
            data["alert_once"] = True
        if tap_url := self.entry.options.get(CONF_TAP_URL):
            data["url"] = tap_url
            data["clickAction"] = tap_url
        if self.entry.options.get(CONF_ALARM_LIVE_UPDATE):
            data["live_update"] = True
            data["color"] = ALARM_COLOR
            data["notification_icon_color"] = ALARM_COLOR
            if quiet:
                data["silent"] = True
        # The title says what is about to happen: a Live Activity shows the
        # countdown instead of the message, so the title is all it shows
        return {
            "title": texts["title"],
            "message": self._running_text(
                countdown.entity_id,
                countdown.until,
                "cancel_failed" if failed else "running",
            ),
            "data": data,
        }

    @callback
    def _push(
        self, countdown: Countdown, *, quiet: bool = False, failed: bool = False
    ) -> None:
        if not countdown.services:
            _LOGGER.warning(
                "No recipient for the alarm delay of %s: configure alarm, default "
                "or system recipients in the Notification Hub options",
                countdown.entity_id,
            )
            return
        self.entry.async_create_task(
            self.hass,
            async_send_all(
                self.hass,
                countdown.services,
                self._payload(countdown, quiet=quiet, failed=failed),
            ),
            f"notification_hub alarm {countdown.notification_id}",
        )

    @callback
    def _clear(self, countdown: Countdown) -> None:
        if not countdown.services:
            return
        self.entry.async_create_task(
            self.hass,
            async_send_all(
                self.hass,
                countdown.services,
                {"message": CLEAR_MESSAGE, "data": {"tag": countdown.notification_id}},
            ),
            f"notification_hub alarm clear {countdown.notification_id}",
        )

    def _find(self, notification_id: str) -> Countdown | None:
        return next(
            (c for c in self._active.values() if c.notification_id == notification_id),
            None,
        )

    async def async_cancel(
        self,
        notification_id: str,
        *,
        code: str | None = None,
        by: str = "",
        context: Context | None = None,
    ) -> None:
        """Disarm the panel of a running alarm delay.

        Uses the given code, else the stored one. Raises if the delay is
        unknown or the panel is still pending afterwards (e.g. wrong code:
        Alarmo only logs it).
        """
        countdown = self._find(notification_id)
        if countdown is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_alarm",
                translation_placeholders={"id": notification_id},
            )
        data: dict[str, Any] = {ATTR_ENTITY_ID: countdown.entity_id}
        if code := code or self._code:
            data[ATTR_CODE] = code
        self._cancelled_by[notification_id] = by
        try:
            await self.hass.services.async_call(
                ALARM_DOMAIN, "alarm_disarm", data, blocking=True, context=context
            )
        except HomeAssistantError:
            self._cancelled_by.pop(notification_id, None)
            raise
        state = self.hass.states.get(countdown.entity_id)
        if state is not None and state.state == STATE_PENDING:
            self._cancelled_by.pop(notification_id, None)
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="cancel_failed",
                translation_placeholders={"entity_id": countdown.entity_id},
            )

    @callback
    def _handle_app_action(self, event: Event) -> None:
        action = str(event.data.get("action") or "")
        if not action.startswith(ALARM_CANCEL_ACTION_PREFIX):
            return
        notification_id = action.removeprefix(ALARM_CANCEL_ACTION_PREFIX)
        if self._find(notification_id) is None:
            return
        self.entry.async_create_background_task(
            self.hass,
            self._async_cancel_from_app(notification_id, event),
            f"notification_hub alarm cancel {notification_id}",
        )

    async def _async_cancel_from_app(self, notification_id: str, event: Event) -> None:
        by = str(event.data.get("sourceDeviceName") or "")
        if not by and (user_id := event.context.user_id):
            user = await self.hass.auth.async_get_user(user_id)
            by = user.name if user and user.name else ""
        try:
            await self.async_cancel(
                notification_id,
                by=by,
                context=Context(user_id=event.context.user_id),
            )
        except HomeAssistantError as err:
            _LOGGER.warning(
                "Cancelling alarm delay %s failed: %s", notification_id, err
            )
            if (countdown := self._find(notification_id)) is not None:
                # The push says so; the countdown stays
                self._push(countdown, failed=True)
