"""The Notification Hub integration."""

from __future__ import annotations

from datetime import datetime
import logging
from pathlib import Path

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import (
    CARD_FILENAME,
    CONF_LEGACY_CARD_NAME,
    CONF_MAX_ENTRIES,
    CONF_MEDIA_DAYS,
    DEFAULT_MAX_ENTRIES,
    DEFAULT_MEDIA_DAYS,
    DOMAIN,
    FRONTEND_URL_BASE,
)
from .hub import NotificationHub
from .media import MediaView, async_cleanup_media, async_prepare_media_dir
from .services import async_setup_services
from .store import NotificationHistory
from .websocket import async_setup_websocket

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.SENSOR]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

DATA_CARD_URL = f"{DOMAIN}_card_url"

# Daily removal of old snapshots and clips
CLEANUP_HOUR = 3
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
    history = NotificationHistory(
        hass, int(entry.options.get(CONF_MAX_ENTRIES, DEFAULT_MAX_ENTRIES))
    )
    await history.async_load()
    hub = NotificationHub(hass, entry, history)
    entry.runtime_data = hub
    await hub.critical.async_setup()
    await async_prepare_media_dir(hass)

    async def _async_daily_cleanup(_now: datetime) -> None:
        await async_cleanup_media(
            hass, int(entry.options.get(CONF_MEDIA_DAYS, DEFAULT_MEDIA_DAYS))
        )

    entry.async_on_unload(
        async_track_time_change(
            hass,
            _async_daily_cleanup,
            hour=CLEANUP_HOUR,
            minute=CLEANUP_MINUTE,
            second=0,
        )
    )

    await _async_register_card(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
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


async def _async_register_card(
    hass: HomeAssistant, entry: NotificationHubConfigEntry
) -> None:
    """Load the dashboard card on every frontend, no resource needed.

    The integration version in the URL busts browser caches after updates.
    The legacy card name is only registered when enabled in the options, so
    an existing card of that name keeps working during a test phase.
    """
    integration = await async_get_integration(hass, DOMAIN)
    url = f"{FRONTEND_URL_BASE}/{CARD_FILENAME}?v={integration.version}"
    if entry.options.get(CONF_LEGACY_CARD_NAME):
        url += "&legacy=1"
    frontend.add_extra_js_url(hass, url)
    hass.data[DATA_CARD_URL] = url
