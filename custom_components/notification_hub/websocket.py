"""Websocket API used by the dashboard card."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_track_time_interval

from .const import DOMAIN, SIGNAL_HISTORY_CHANGED, WS_LIST, WS_SUBSCRIBE
from .media import CARD_SIGNATURE_LIFETIME, CardSigner
from .store import NotificationHistory

SIGNATURE_REFRESH = CARD_SIGNATURE_LIFETIME / 4


@callback
def async_setup_websocket(hass: HomeAssistant) -> None:
    """Register the websocket commands."""
    websocket_api.async_register_command(hass, ws_list)
    websocket_api.async_register_command(hass, ws_subscribe)


def _history(hass: HomeAssistant) -> NotificationHistory | None:
    # Also accepted while the entry is still being set up: the history is
    # loaded before the entry announces it to open subscriptions.
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state in (
            ConfigEntryState.LOADED,
            ConfigEntryState.SETUP_IN_PROGRESS,
        ) and (hub := getattr(entry, "runtime_data", None)):
            return hub.history
    return None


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
    if _history(hass) is None:
        connection.send_error(msg["id"], "not_loaded", "Notification Hub is not set up")
        return

    msg_id = msg["id"]
    signer = CardSigner(hass, connection.refresh_token_id)

    @callback
    def _forward() -> None:
        # Look the history up anew: after a reload of the config entry it is
        # a new object. While the entry is not loaded nothing is sent.
        if (current := _history(hass)) is None:
            return
        connection.send_message(
            websocket_api.event_message(
                msg_id, {"entries": signer.sign_entries(current.entries)}
            )
        )

    @callback
    def _refresh(_now: datetime) -> None:
        # Hand out renewed media signatures before the old ones expire
        _forward()

    unsub_history = async_dispatcher_connect(hass, SIGNAL_HISTORY_CHANGED, _forward)
    unsub_timer = async_track_time_interval(hass, _refresh, SIGNATURE_REFRESH)

    @callback
    def _unsubscribe() -> None:
        unsub_history()
        unsub_timer()

    connection.subscriptions[msg_id] = _unsubscribe
    connection.send_result(msg_id)
    _forward()
