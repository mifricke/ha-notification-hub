"""Recipient resolution, push payloads and delivery."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.util import slugify

from .const import (
    CONFIRM_ACTION_PREFIX,
    PRIORITY_CRITICAL,
    PRIORITY_QUIET,
    PRIORITY_URGENT,
)

_LOGGER = logging.getLogger(__name__)

NOTIFY_DOMAIN = "notify"
MOBILE_APP_DOMAIN = "mobile_app"
# Key under which mobile_app keeps the device name given at registration
MOBILE_APP_DEVICE_NAME = "device_name"

# Title of the confirm button in critical pushes, by Home Assistant language
CONFIRM_TITLES = {"de": "Bestätigen", "en": "Confirm"}


def confirm_title(language: str | None) -> str:
    """Return the confirm button title for the given language."""
    return CONFIRM_TITLES.get((language or "en").split("-")[0].lower(), "Confirm")


def resolve_recipient(hass: HomeAssistant, target: str) -> str | None:
    """Translate a device id or notify service name into a notify service name.

    Returns the service name without the ``notify.`` prefix, or None if the
    target cannot be resolved to an existing notify service.
    """
    target = str(target).strip()
    if not target:
        return None

    name = target.removeprefix(f"{NOTIFY_DOMAIN}.")
    if hass.services.has_service(NOTIFY_DOMAIN, name):
        return name

    if device := dr.async_get(hass).async_get(target):
        candidates: list[str] = []
        # The mobile_app notify service is named after the device name the app
        # sent at registration, not after the (possibly renamed) device.
        if (entry_id := device.config_entry_id) is not None:
            entry = hass.config_entries.async_get_entry(entry_id)
            if (
                entry is not None
                and entry.domain == MOBILE_APP_DOMAIN
                and (device_name := entry.data.get(MOBILE_APP_DEVICE_NAME))
            ):
                candidates.append(f"{MOBILE_APP_DOMAIN}_{slugify(device_name)}")
        if device.name:
            candidates.append(f"{MOBILE_APP_DOMAIN}_{slugify(device.name)}")
        for candidate in candidates:
            if hass.services.has_service(NOTIFY_DOMAIN, candidate):
                return candidate
        _LOGGER.warning(
            "Skipping recipient %s: no notify service found for device %s",
            target,
            device.name_by_user or device.name,
        )
        return None

    _LOGGER.warning(
        "Skipping recipient %s: neither a known device nor a notify service", target
    )
    return None


def resolve_recipients(hass: HomeAssistant, targets: Iterable[str]) -> list[str]:
    """Resolve several targets, skipping unknown ones and removing duplicates."""
    services: list[str] = []
    for target in targets:
        if (service := resolve_recipient(hass, target)) and service not in services:
            services.append(service)
    return services


# Android notification channels per priority. The companion app creates a
# channel on first use with the given importance; "alarm_stream" is the
# app's special channel that rings like an alarm, even in Do Not Disturb.
ANDROID_CHANNEL_QUIET = "Notification Hub quiet"
ANDROID_CHANNEL_URGENT = "Notification Hub urgent"
ANDROID_CHANNEL_CRITICAL = "alarm_stream"


# Symbols the dashboard card shows for an entry without its own icon; kept in
# step with ``_icon`` in frontend/notification-hub-card.js so the push shows the
# same symbol as the history
AUTO_ICON_CRITICAL = "mdi:alert-octagon"
AUTO_ICON_MEDIA = "mdi:cctv"
AUTO_ICON_URGENT = "mdi:alert-circle-outline"
AUTO_ICON_SYSTEM = "mdi:cog-outline"
AUTO_ICON_QUIET = "mdi:bell-sleep-outline"
AUTO_ICON_NORMAL = "mdi:bell-outline"


def auto_icon(priority: str, *, system: bool = False, media: bool = False) -> str:
    """Return the symbol the card shows for an entry without its own icon."""
    if priority == PRIORITY_CRITICAL:
        return AUTO_ICON_CRITICAL
    if media:
        return AUTO_ICON_MEDIA
    if priority == PRIORITY_URGENT:
        return AUTO_ICON_URGENT
    if system:
        return AUTO_ICON_SYSTEM
    if priority == PRIORITY_QUIET:
        return AUTO_ICON_QUIET
    return AUTO_ICON_NORMAL


def build_push_data(
    priority: str,
    *,
    tap_url: str | None = None,
    image_url: str | None = None,
    icon: str | None = None,
    notification_id: str | None = None,
    confirm_label: str = "Confirm",
) -> dict[str, Any]:
    """Build the ``data`` part of the push for the given priority.

    The payload carries the fields of both apps; each app ignores the keys
    of the other platform (``push`` and ``url`` are iOS, ``channel``,
    ``importance``, ``priority``, ``ttl`` and ``clickAction`` are Android;
    ``notification_icon`` takes an mdi icon and is shown by both apps).
    """
    data: dict[str, Any] = {}
    if tap_url:
        data["url"] = tap_url
        data["clickAction"] = tap_url
    if image_url:
        data["image"] = image_url
    if icon:
        data["notification_icon"] = icon
    if priority == PRIORITY_QUIET:
        data["push"] = {"interruption-level": "passive"}
        data["channel"] = ANDROID_CHANNEL_QUIET
        data["importance"] = "low"
    elif priority == PRIORITY_URGENT:
        data["push"] = {"interruption-level": "time-sensitive"}
        data["channel"] = ANDROID_CHANNEL_URGENT
        data["importance"] = "high"
        data["priority"] = "high"
        data["ttl"] = 0
    elif priority == PRIORITY_CRITICAL:
        data["tag"] = notification_id
        data["push"] = {
            "sound": {"name": "default", "critical": 1, "volume": 1.0},
            "interruption-level": "critical",
        }
        data["channel"] = ANDROID_CHANNEL_CRITICAL
        data["priority"] = "high"
        data["ttl"] = 0
        data["actions"] = [
            {
                "action": f"{CONFIRM_ACTION_PREFIX}{notification_id}",
                "title": confirm_label,
            }
        ]
    return data


async def async_send_one(
    hass: HomeAssistant, service: str, payload: dict[str, Any]
) -> bool:
    """Send to a single notify service; errors are logged, never raised."""
    try:
        await hass.services.async_call(NOTIFY_DOMAIN, service, payload, blocking=True)
    except Exception:
        _LOGGER.exception("Sending notification via notify.%s failed", service)
        return False
    return True


async def async_send_all(
    hass: HomeAssistant, services: Iterable[str], payload: dict[str, Any]
) -> dict[str, bool]:
    """Send the same payload to all services, each guarded on its own."""
    services = list(services)
    results = await asyncio.gather(
        *(async_send_one(hass, service, payload) for service in services)
    )
    return dict(zip(services, results, strict=True))
