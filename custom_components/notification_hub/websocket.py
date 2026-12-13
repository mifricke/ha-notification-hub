"""Websocket API used by the dashboard card."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN, WS_LIST, WS_SUBSCRIBE


@callback
def async_setup_websocket(hass: HomeAssistant) -> None:
    """Register the websocket commands."""
    websocket_api.async_register_command(hass, ws_list)
    websocket_api.async_register_command(hass, ws_subscribe)


def _history(hass: HomeAssistant):
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries[0].runtime_data.history if entries else None


@websocket_api.websocket_command({vol.Required("type"): WS_LIST})
@callback
def ws_list(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return all history entries, newest first."""
    if (history := _history(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Notification Hub is not set up")
        return
    connection.send_result(msg["id"], {"eintraege": history.entries})


@websocket_api.websocket_command({vol.Required("type"): WS_SUBSCRIBE})
@callback
def ws_subscribe(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Send the full history now and again after every change."""
    if (history := _history(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Notification Hub is not set up")
        return

    msg_id = msg["id"]

    @callback
    def _forward(entries: list[dict[str, Any]]) -> None:
        connection.send_message(
            websocket_api.event_message(msg_id, {"eintraege": entries})
        )

    connection.subscriptions[msg_id] = history.async_subscribe(_forward)
    connection.send_result(msg_id)
    _forward(history.entries)
