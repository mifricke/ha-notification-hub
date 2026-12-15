"""Diagnostics of the Notification Hub integration."""

from __future__ import annotations

from collections import Counter
from typing import Any

from homeassistant.core import HomeAssistant

from . import NotificationHubConfigEntry
from .const import (
    CONF_ALARM_CODE,
    CONF_ALARM_PANELS,
    CONF_ALARM_RECIPIENTS,
    CONF_DEFAULT_RECIPIENTS,
    CONF_EXTERNAL_URL,
    CONF_SYSTEM_RECIPIENTS,
    CONF_TAP_URL,
    E_IMAGE,
    E_PRIORITY,
    E_VIDEO,
)
from .media import media_dir


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: NotificationHubConfigEntry
) -> dict[str, Any]:
    """Return settings and counts, without texts, addresses or device names."""
    hub = entry.runtime_data
    options = dict(entry.options)
    for key in (CONF_EXTERNAL_URL, CONF_TAP_URL):
        options[key] = "**REDACTED**" if options.get(key) else ""
    if CONF_ALARM_CODE in options:
        options[CONF_ALARM_CODE] = "**REDACTED**" if options[CONF_ALARM_CODE] else ""
    for key in (
        CONF_DEFAULT_RECIPIENTS,
        CONF_SYSTEM_RECIPIENTS,
        CONF_ALARM_RECIPIENTS,
        CONF_ALARM_PANELS,
    ):
        options[key] = len(options.get(key) or [])

    entries = hub.history.entries

    def _media_files() -> int:
        folder = media_dir(hass)
        return sum(1 for p in folder.iterdir() if p.is_file()) if folder.is_dir() else 0

    return {
        "options": options,
        "recipients": {
            "default": len(hub.resolve_services([], system=False)),
            "system": len(hub.resolve_services([], system=True)),
        },
        "history": {
            "entries": len(entries),
            "max_entries": hub.history.max_entries,
            "by_priority": dict(Counter(e.get(E_PRIORITY) for e in entries)),
            "with_image": sum(1 for e in entries if e.get(E_IMAGE)),
            "with_video": sum(1 for e in entries if e.get(E_VIDEO)),
        },
        "open_critical": len(hub.critical.open_ids),
        "running_alarm_delays": len(hub.alarm.running_ids),
        "do_not_disturb": hub.do_not_disturb,
        "privacy_mode": hub.privacy_mode,
        "maintenance_mode": hub.maintenance_mode,
        "media_files": await hass.async_add_executor_job(_media_files),
    }
