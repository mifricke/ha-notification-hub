"""Tests for the history store, delete action, websocket API and sensors."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import hashlib
from http import HTTPStatus
from pathlib import Path

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from homeassistant.const import EntityCategory
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import ServiceValidationError, Unauthorized
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.notification_hub.const import (
    CONF_DELETE_ADMIN_ONLY,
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


async def test_count_limit_skips_unconfirmed_critical(hass: HomeAssistant) -> None:
    """The count limit drops the oldest other entries; confirmed ones go too."""
    history = NotificationHistory(hass, 3)
    await history.async_load()
    _entry(history, "critical", notification_id="notification_1", priority="critical")
    for i in range(4):
        _entry(history, f"n{i}")
    assert [e["title"] for e in history.entries] == ["n3", "n2", "critical"]

    # Only unconfirmed critical entries left: the newest entry still stays
    tight = NotificationHistory(hass, 1)
    await tight.async_load()
    _entry(tight, "c", notification_id="notification_2", priority="critical")
    _entry(tight, "n")
    assert [e["title"] for e in tight.entries] == ["n", "c"]

    history.async_update(lambda e: e["id"] == "notification_1", {"status": "confirmed"})
    assert history.async_trim() == 0
    _entry(history, "n4")
    assert [e["title"] for e in history.entries] == ["n4", "n3", "n2"]
    history.max_entries = 2
    assert history.async_trim() == 1
    assert [e["title"] for e in history.entries] == ["n4", "n3"]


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

    _entry(history, "a")
    _entry(history, "b")
    await hass.async_block_till_done()

    count = hass.states.get("sensor.notification_hub_history_entries")
    assert count.state == "2"
    assert "entries" not in count.attributes
    last = hass.states.get("sensor.notification_hub_last_notification")
    assert dt_util.parse_datetime(last.state) is not None
    open_critical = "sensor.notification_hub_open_critical_notifications"
    assert hass.states.get(open_critical).state == "0"


async def test_diagnostic_sensors(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, setup_entry
) -> None:
    """Count and age of the oldest entry are diagnostic and follow the time."""
    registry = er.async_get(hass)
    age_id = "sensor.notification_hub_age_of_oldest_entry"
    count_id = "sensor.notification_hub_history_entries"
    for entity_id in (age_id, count_id):
        assert (
            registry.async_get(entity_id).entity_category is EntityCategory.DIAGNOSTIC
        )
    assert hass.states.get(age_id).state == "unknown"

    history = setup_entry.runtime_data.history
    now = dt_util.now()
    history.async_add(
        new_entry(
            time=history.unique_time(now - timedelta(days=3)), title="old", message="m"
        )
    )
    _entry(history, "new")
    await hass.async_block_till_done()
    state = hass.states.get(age_id)
    assert float(state.state) == pytest.approx(3, abs=0.01)
    assert state.attributes["unit_of_measurement"] == "d"
    assert hass.states.get(count_id).state == "2"

    # The age grows without any change of the history
    freezer.tick(timedelta(hours=12))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert float(hass.states.get(age_id).state) == pytest.approx(3.5, abs=0.01)


async def test_open_critical_sensor_follows_repeats(
    hass: HomeAssistant, phones, setup_entry
) -> None:
    """Open critical notifications count even when not kept in the history."""
    open_critical = "sensor.notification_hub_open_critical_notifications"
    result = await hass.services.async_call(
        DOMAIN,
        "send",
        {
            "title": "Alarm",
            "message": "m",
            "priority": "critical",
            "save_to_history": False,
        },
        blocking=True,
        return_response=True,
    )
    await hass.async_block_till_done()
    assert hass.states.get(open_critical).state == "1"

    await hass.services.async_call(
        DOMAIN, "confirm", {"id": result["id"]}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get(open_critical).state == "0"


# --- frontend -----------------------------------------------------------------------


async def test_card_is_registered(
    hass: HomeAssistant, setup_entry, hass_client
) -> None:
    """The card script is served and added to the frontend."""
    from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL

    urls = [u for u in hass.data[DATA_EXTRA_MODULE_URL].urls if DOMAIN in u]
    assert len(urls) == 1
    # The URL carries a checksum of the card file, so changes bust caches
    card = Path(__file__).parents[1] / "custom_components" / DOMAIN / "frontend"
    content = (card / "notification-hub-card.js").read_bytes()
    assert urls[0].endswith(f"?v={hashlib.sha256(content).hexdigest()[:12]}")

    client = await hass_client()
    response = await client.get(urls[0])
    assert response.status == HTTPStatus.OK
    assert "notification-hub-card" in await response.text()

    await hass.config_entries.async_unload(setup_entry.entry_id)
    assert not [u for u in hass.data[DATA_EXTRA_MODULE_URL].urls if DOMAIN in u]


async def test_websocket_subscription_survives_reload(
    hass: HomeAssistant, setup_entry, hass_ws_client
) -> None:
    """Changing the options reloads the entry; open cards keep getting updates."""
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/subscribe"})
    assert (await client.receive_json())["success"]
    await client.receive_json()

    await hass.config_entries.async_reload(setup_entry.entry_id)
    await hass.async_block_till_done()
    # After the reload the current history is sent again
    msg = await asyncio.wait_for(client.receive_json(), 2)
    assert msg["event"]["entries"] == []

    _entry(setup_entry.runtime_data.history, "after reload")
    msg = await asyncio.wait_for(client.receive_json(), 2)
    assert [e["title"] for e in msg["event"]["entries"]] == ["after reload"]


async def test_stored_entries_are_completed(hass: HomeAssistant, hass_storage) -> None:
    """Entries with missing fields get defaults instead of breaking lookups."""
    hass_storage[STORAGE_KEY] = {
        "version": 1,
        "key": STORAGE_KEY,
        "data": {"entries": [{"time": "2026-12-13T08:00:00.000+01:00", "title": "x"}]},
    }
    history = NotificationHistory(hass, 10)
    await history.async_load()
    [entry] = history.entries
    assert entry["title"] == "x"
    assert entry["id"] == "" and entry["status"] == "" and entry["priority"] == "normal"
    assert entry["icon"] == ""
