"""The Notification Hub integration."""

from __future__ import annotations

from datetime import datetime
import hashlib
import logging
from pathlib import Path

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.typing import ConfigType

from .const import (
    CARD_FILENAME,
    CONF_EXTERNAL_URL_OLD,
    CONF_INCLUDE_IN_BACKUP,
    CONF_MAX_ENTRIES,
    CONF_MEDIA_DAYS_OLD,
    CONF_RETENTION_DAYS,
    DEFAULT_MAX_ENTRIES,
    DOMAIN,
    FRONTEND_URL_BASE,
    SIGNAL_HISTORY_CHANGED,
)
from .hub import NotificationHub
from .location import async_use_location
from .media import MediaView, async_remove_stale_issues
from .services import async_setup_services
from .store import NotificationHistory
from .websocket import async_setup_websocket

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.SWITCH]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

DATA_CARD_URL = f"{DOMAIN}_card_url"

# The age and count limits are applied every hour at this minute
CLEANUP_MINUTE = 17

type NotificationHubConfigEntry = ConfigEntry[NotificationHub]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the parts that live as long as Home Assistant runs."""
    async_setup_services(hass)
    async_setup_websocket(hass)
    hass.http.register_view(MediaView(hass))
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                FRONTEND_URL_BASE, str(Path(__file__).parent / "frontend"), True
            )
        ]
    )
    return True


async def async_setup_entry(
    hass: HomeAssistant, entry: NotificationHubConfigEntry
) -> bool:
    """Set up Notification Hub from a config entry."""
    # Stores and media in or outside of backups; data of the other place is moved
    await async_use_location(
        hass, bool(entry.options.get(CONF_INCLUDE_IN_BACKUP, True))
    )
    history = NotificationHistory(
        hass, int(entry.options.get(CONF_MAX_ENTRIES, DEFAULT_MAX_ENTRIES))
    )
    # The hub is created first: it deletes the media of entries trimmed on load
    hub = NotificationHub(hass, entry, history)
    await history.async_load()
    entry.runtime_data = hub
    await hub.critical.async_setup()
    async_remove_stale_issues(hass)

    async def _async_cleanup(_now: datetime | None = None) -> None:
        await hub.async_cleanup()

    entry.async_on_unload(
        async_track_time_change(hass, _async_cleanup, minute=CLEANUP_MINUTE, second=0)
    )
    # Also clean up once after start, e.g. after the limits were changed
    entry.async_create_background_task(
        hass, _async_cleanup(), "notification_hub media cleanup"
    )

    await _async_register_card(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # After the switches: a delay running at start must see the restored
    # maintenance mode before its first push
    await hub.alarm.async_setup()
    # Open dashboard cards show the (reloaded) history again
    async_dispatcher_send(hass, SIGNAL_HISTORY_CHANGED)
    return True


async def async_migrate_entry(
    hass: HomeAssistant, entry: NotificationHubConfigEntry
) -> bool:
    """Migrate options of older versions."""
    if entry.version > 1:
        return False
    if entry.minor_version < 2:
        # 1.2: "keep images and videos" became the retention of entries and files
        options = dict(entry.options)
        if CONF_MEDIA_DAYS_OLD in options:
            options[CONF_RETENTION_DAYS] = options.pop(CONF_MEDIA_DAYS_OLD)
        options.pop("legacy_card_name", None)
        hass.config_entries.async_update_entry(entry, options=options, minor_version=2)
    if entry.minor_version < 3:
        # 1.3: the external base URL for push images was removed
        options = dict(entry.options)
        options.pop(CONF_EXTERNAL_URL_OLD, None)
        hass.config_entries.async_update_entry(entry, options=options, minor_version=3)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: NotificationHubConfigEntry
) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        if url := hass.data.pop(DATA_CARD_URL, None):
            frontend.remove_extra_js_url(hass, url)
        await entry.runtime_data.history.async_flush()
        await entry.runtime_data.critical.async_flush()
    return unloaded


async def _async_register_card(hass: HomeAssistant) -> None:
    """Load the dashboard card on every frontend, no resource needed.

    A checksum of the card file in the URL makes browsers and the companion
    apps load the card anew whenever its content changes, also for an
    installation from the development branch without a new version number.
    """
    card = Path(__file__).parent / "frontend" / CARD_FILENAME

    def _checksum() -> str:
        return hashlib.sha256(card.read_bytes()).hexdigest()[:12]

    url = f"{FRONTEND_URL_BASE}/{CARD_FILENAME}?v={await hass.async_add_executor_job(_checksum)}"
    frontend.add_extra_js_url(hass, url)
    hass.data[DATA_CARD_URL] = url
