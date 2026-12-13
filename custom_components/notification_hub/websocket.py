"""Websocket API used by the dashboard card."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval

from .const import DOMAIN, WS_LIST, WS_SUBSCRIBE
from .media import CARD_SIGNATURE_LIFETIME, CardSigner

SIGNATURE_REFRESH = CARD_SIGNATURE_LIFETIME / 4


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
    signer = CardSigner(hass, connection.refresh_token_id)
    connection.send_result(msg["id"], {"entries": signer.sign_entries(history.entries)})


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
    signer = CardSigner(hass, connection.refresh_token_id)

    @callback
    def _forward(entries: list[dict[str, Any]]) -> None:
        connection.send_message(
            websocket_api.event_message(
                msg_id, {"entries": signer.sign_entries(entries)}
            )
        )

    @callback
    def _refresh(_now: datetime) -> None:
        # Hand out renewed media signatures before the old ones expire
        _forward(history.entries)

    unsub_history = history.async_subscribe(_forward)
    unsub_timer = async_track_time_interval(hass, _refresh, SIGNATURE_REFRESH)

    @callback
    def _unsubscribe() -> None:
        unsub_history()
        unsub_timer()

    connection.subscriptions[msg_id] = _unsubscribe
    connection.send_result(msg_id)
    _forward(history.entries)
