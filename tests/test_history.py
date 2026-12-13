"""Tests for the history store, delete action, websocket API and sensors."""

from __future__ import annotations

from datetime import timedelta
from http import HTTPStatus

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import ServiceValidationError, Unauthorized
from homeassistant.util import dt as dt_util

from custom_components.notification_hub.const import (
    CONF_DELETE_ADMIN_ONLY,
    CONF_LEGACY_CARD_NAME,
    CONF_MAX_ENTRIES,
    DOMAIN,
    STORAGE_KEY,
)
from custom_components.notification_hub.store import NotificationHistory, new_entry


def _entry(history: NotificationHistory, title: str, **kwargs) -> dict:
    return history.async_add(
        new_entry(time=history.unique_time(), title=title, message="t", **kwargs)
    )


async def test_add_limit_update_remove(hass: HomeAssistant) -> None:
    """Entries are newest first, limited, updatable and removable."""
    history = NotificationHistory(hass, 3)
    await history.async_load()
    seen: list[list[dict]] = []
    unsub = history.async_subscribe(seen.append)

    for i in range(5):
        _entry(history, f"n{i}")
    assert [e["title"] for e in history.entries] == ["n4", "n3", "n2"]
    assert len(seen) == 5

    # Keys are unique even within the same millisecond
    assert len({e["time"] for e in history.entries}) == 3

    # Fill in a video later, like the camera recording will do
    target = history.entries[1]
    assert (
        history.async_update(
            lambda e: e["time"] == target["time"], {"video": "/clip.mp4"}
        )
        == 1
    )
    assert history.get(target["time"])["video"] == "/clip.mp4"
    assert history.async_update(lambda e: False, {"video": "x"}) == 0

    # Status of a confirmed critical entry
    history.async_update(
        lambda e: e["title"] == "n4",
        {"status": "confirmed", "status_time": "2026-12-13T08:00:00+01:00"},
    )
    assert history.entries[0]["status"] == "confirmed"

    assert history.async_remove(target["time"]) is True
    assert history.async_remove(target["time"]) is False
    assert [e["title"] for e in history.entries] == ["n4", "n2"]

    history.async_clear()
    assert history.entries == []

    unsub()
    _entry(history, "after")
    assert seen[-1] == []


async def test_entries_are_copies(hass: HomeAssistant) -> None:
    """Callers cannot change stored entries by accident."""
    history = NotificationHistory(hass, 5)
    _entry(history, "a")
    history.entries[0]["title"] = "changed"
    assert history.entries[0]["title"] == "a"


async def test_unique_time_is_iso_with_timezone(hass: HomeAssistant) -> None:
    """Time keys are ISO time stamps with time zone."""
    history = NotificationHistory(hass, 5)
    key = history.unique_time()
    parsed = dt_util.parse_datetime(key)
    assert parsed is not None and parsed.tzinfo is not None


async def test_persisted_and_trimmed(hass: HomeAssistant, hass_storage) -> None:
    """The history survives a restart and is trimmed to the limit on load."""
    history = NotificationHistory(hass, 10)
    for i in range(4):
        _entry(history, f"n{i}")
    await history.async_flush()
    assert len(hass_storage[STORAGE_KEY]["data"]["entries"]) == 4

    reloaded = NotificationHistory(hass, 2)
    await reloaded.async_load()
    assert [e["title"] for e in reloaded.entries] == ["n3", "n2"]


async def test_history_survives_reload(
    hass: HomeAssistant, phones, setup_entry
) -> None:
    """Entries written through the action are still there after a reload."""
    await hass.services.async_call(
        DOMAIN, "send", {"title": "a", "message": "b"}, blocking=True
    )
    await hass.config_entries.async_reload(setup_entry.entry_id)
    await hass.async_block_till_done()
    assert [e["title"] for e in setup_entry.runtime_data.history.entries] == ["a"]


# --- delete action and admin check ------------------------------------------------


async def test_delete_single_and_all(
    hass: HomeAssistant, setup_entry, hass_admin_user
) -> None:
    """Entries can be deleted one by one or all at once."""
    history = setup_entry.runtime_data.history
    a = _entry(history, "a")
    _entry(history, "b")
    ctx = Context(user_id=hass_admin_user.id)
    await hass.services.async_call(
        DOMAIN, "delete", {"time": a["time"]}, blocking=True, context=ctx
    )
    assert [e["title"] for e in history.entries] == ["b"]
    await hass.services.async_call(
        DOMAIN, "delete", {"all": True}, blocking=True, context=ctx
    )
    assert history.entries == []
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "delete", {}, blocking=True, context=ctx)


async def test_delete_requires_admin(
    hass: HomeAssistant, setup_entry, hass_read_only_user
) -> None:
    """Non-admin users cannot delete; automations (no user) can."""
    history = setup_entry.runtime_data.history
    a = _entry(history, "a")
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN,
            "delete",
            {"time": a["time"]},
            blocking=True,
            context=Context(user_id=hass_read_only_user.id),
        )
    assert len(history.entries) == 1
    await hass.services.async_call(DOMAIN, "delete", {"time": a["time"]}, blocking=True)
    assert history.entries == []


async def test_delete_admin_check_can_be_disabled(
    hass: HomeAssistant, setup_entry, hass_read_only_user
) -> None:
    """With the option off, every user may delete."""
    hass.config_entries.async_update_entry(
        setup_entry, options={**setup_entry.options, CONF_DELETE_ADMIN_ONLY: False}
    )
    history = setup_entry.runtime_data.history
    a = _entry(history, "a")
    await hass.services.async_call(
        DOMAIN,
        "delete",
        {"time": a["time"]},
        blocking=True,
        context=Context(user_id=hass_read_only_user.id),
    )
    assert history.entries == []


# --- websocket ---------------------------------------------------------------------


async def test_websocket_list_and_subscribe(
    hass: HomeAssistant, setup_entry, hass_ws_client
) -> None:
    """The card can list and subscribe to the history."""
    history = setup_entry.runtime_data.history
    _entry(history, "a")
    client = await hass_ws_client(hass)

    await client.send_json_auto_id({"type": f"{DOMAIN}/list"})
    msg = await client.receive_json()
    assert msg["success"]
    assert [e["title"] for e in msg["result"]["entries"]] == ["a"]

    await client.send_json_auto_id({"type": f"{DOMAIN}/subscribe"})
    msg = await client.receive_json()
    assert msg["success"]
    msg = await client.receive_json()
    assert msg["type"] == "event"
    assert [e["title"] for e in msg["event"]["entries"]] == ["a"]

    _entry(history, "b")
    msg = await client.receive_json()
    assert [e["title"] for e in msg["event"]["entries"]] == ["b", "a"]


async def test_websocket_not_loaded(
    hass: HomeAssistant, setup_entry, hass_ws_client
) -> None:
    """A clear error is returned when the entry is not loaded."""
    await hass.config_entries.async_unload(setup_entry.entry_id)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/subscribe"})
    msg = await client.receive_json()
    assert not msg["success"]
    assert msg["error"]["code"] == "not_loaded"


# --- sensors -------------------------------------------------------------------------


async def test_sensors(hass: HomeAssistant, setup_entry) -> None:
    """The sensors summarize the history without exposing entries."""
    history = setup_entry.runtime_data.history
    assert hass.states.get("sensor.notification_hub_history_entries").state == "0"
    assert (
        hass.states.get("sensor.notification_hub_last_notification").state == "unknown"
    )

    now = dt_util.now()
    _entry(history, "a")
    _entry(
        history,
        "crit",
        priority="critical",
        notification_id="notification_x",
        open_until=(now + timedelta(minutes=5)).isoformat(),
    )
    _entry(
        history,
        "old crit",
        priority="critical",
        notification_id="notification_y",
        open_until=(now - timedelta(minutes=5)).isoformat(),
    )
    await hass.async_block_till_done()

    count = hass.states.get("sensor.notification_hub_history_entries")
    assert count.state == "3"
    assert "entries" not in count.attributes
    last = hass.states.get("sensor.notification_hub_last_notification")
    assert dt_util.parse_datetime(last.state) is not None
    assert (
        hass.states.get("sensor.notification_hub_open_critical_notifications").state
        == "1"
    )


# --- frontend -----------------------------------------------------------------------


async def test_card_is_registered(
    hass: HomeAssistant, setup_entry, hass_client
) -> None:
    """The card script is served and added to the frontend."""
    from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL

    urls = [u for u in hass.data[DATA_EXTRA_MODULE_URL].urls if DOMAIN in u]
    assert len(urls) == 1
    assert "?v=" in urls[0] and "legacy=1" not in urls[0]

    client = await hass_client()
    response = await client.get(urls[0])
    assert response.status == HTTPStatus.OK
    assert "notification-hub-card" in await response.text()

    await hass.config_entries.async_unload(setup_entry.entry_id)
    assert not [u for u in hass.data[DATA_EXTRA_MODULE_URL].urls if DOMAIN in u]


async def test_card_legacy_name_option(hass: HomeAssistant, options) -> None:
    """The legacy card name is only requested when enabled."""
    from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL

    entry = MockConfigEntry(
        domain=DOMAIN,
        options={**options, CONF_LEGACY_CARD_NAME: True, CONF_MAX_ENTRIES: 5},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    urls = [u for u in hass.data[DATA_EXTRA_MODULE_URL].urls if DOMAIN in u]
    assert urls and urls[0].endswith("&legacy=1")
