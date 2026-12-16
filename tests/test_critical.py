"""Tests for critical notifications: repetition, confirmation, resume."""

from __future__ import annotations

import asyncio
from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import (
    async_capture_events,
    async_fire_time_changed,
)

from homeassistant.core import Context, Event, HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util

from custom_components.notification_hub.const import DOMAIN, STORAGE_KEY_CRITICAL


async def _settle(hass: HomeAssistant) -> None:
    for _ in range(5):
        await hass.async_block_till_done()
        await asyncio.sleep(0)


async def _advance(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, minutes: float
) -> None:
    freezer.tick(timedelta(minutes=minutes))
    async_fire_time_changed(hass)
    await _settle(hass)


async def _send_critical(hass: HomeAssistant, **data) -> str:
    response = await hass.services.async_call(
        DOMAIN,
        "send",
        {
            "title": "Wasser",
            "message": "Wassermelder Keller",
            "priority": "critical",
            **data,
        },
        blocking=True,
        return_response=True,
    )
    await _settle(hass)
    return response["id"]


def _pushes(phones, service: str | None = None) -> list:
    return [
        c
        for c in phones.calls
        if c.data["message"] != "clear_notification"
        and (service is None or c.service == service)
    ]


def _clears(phones) -> list:
    return [c for c in phones.calls if c.data["message"] == "clear_notification"]


def _app_confirm(
    hass: HomeAssistant, notification_id: str, device: str = "Phone A"
) -> None:
    hass.bus.async_fire(
        "mobile_app_notification_action",
        {
            "action": f"NOTIFICATION_HUB_CONFIRM_{notification_id}",
            "sourceDeviceName": device,
        },
    )


async def test_critical_push_and_history(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, phones, setup_entry
) -> None:
    """The first push goes out right away with critical data; the entry is open."""
    start = dt_util.now()
    notification_id = await _send_critical(hass, repeat_interval=3, max_repeats=4)
    assert notification_id.startswith("notification_")

    [push] = _pushes(phones)
    assert push.data["data"]["tag"] == notification_id
    assert push.data["data"]["push"]["interruption-level"] == "critical"
    assert push.data["data"]["actions"] == [
        {"action": f"NOTIFICATION_HUB_CONFIRM_{notification_id}", "title": "Confirm"}
    ]

    entry = setup_entry.runtime_data.history.entries[0]
    assert entry["id"] == notification_id
    assert dt_util.parse_datetime(entry["open_until"]) == (
        start + timedelta(minutes=12)
    ).replace(microsecond=0)
    assert (
        hass.states.get("sensor.notification_hub_open_critical_notifications").state
        == "1"
    )


async def test_repeats_until_max_then_unconfirmed(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, phones, setup_entry
) -> None:
    """Without confirmation the push is repeated max times, then an event fires."""
    unconfirmed = async_capture_events(hass, "notification_hub_unconfirmed")
    notification_id = await _send_critical(hass, repeat_interval=2, max_repeats=3)
    assert len(_pushes(phones)) == 1

    await _advance(hass, freezer, 1)
    assert len(_pushes(phones)) == 1
    await _advance(hass, freezer, 1)
    assert len(_pushes(phones)) == 2
    await _advance(hass, freezer, 2)
    assert len(_pushes(phones)) == 3
    assert unconfirmed == []

    await _advance(hass, freezer, 2)
    assert len(_pushes(phones)) == 3
    assert len(unconfirmed) == 1
    assert unconfirmed[0].data == {"id": notification_id, "title": "Wasser", "sends": 3}

    await _advance(hass, freezer, 10)
    assert len(_pushes(phones)) == 3
    assert setup_entry.runtime_data.history.entries[0]["status"] == ""
    # Still open, like in the card, until someone confirms it
    open_critical = "sensor.notification_hub_open_critical_notifications"
    assert hass.states.get(open_critical).state == "1"
    await hass.services.async_call(
        DOMAIN, "confirm", {"id": notification_id}, blocking=True
    )
    await _settle(hass)
    assert hass.states.get(open_critical).state == "0"


async def test_unconfirmed_is_not_deleted(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, phones, setup_entry
) -> None:
    """An unconfirmed critical notification stays until it is confirmed."""
    notification_id = await _send_critical(hass, repeat_interval=2, max_repeats=5)
    hub = setup_entry.runtime_data
    [entry] = hub.history.entries
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN, "delete", {"time": entry["time"]}, blocking=True
        )
    assert err.value.translation_key == "critical_unconfirmed"
    await hass.services.async_call(DOMAIN, "delete", {"all": True}, blocking=True)
    await _settle(hass)
    assert [e["id"] for e in hub.history.entries] == [notification_id]
    assert hub.critical.open_ids == [notification_id]
    assert _clears(phones) == []

    # Also after the repeat window it stays until confirmed
    await _advance(hass, freezer, 20)
    await hass.services.async_call(DOMAIN, "delete", {"all": True}, blocking=True)
    assert [e["id"] for e in hub.history.entries] == [notification_id]

    await hass.services.async_call(
        DOMAIN, "confirm", {"id": notification_id}, blocking=True
    )
    await hass.services.async_call(
        DOMAIN, "delete", {"time": entry["time"]}, blocking=True
    )
    assert hub.history.entries == []


async def test_confirm_via_app(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, phones, setup_entry
) -> None:
    """The confirm button stops repeating, clears all devices and is recorded."""
    confirmed = async_capture_events(hass, "notification_hub_confirmed")
    b = phones.add("Phone B")
    notification_id = await _send_critical(
        hass, recipients=[setup_entry.options["default_recipients"][0], b]
    )
    assert len(_pushes(phones)) == 2

    _app_confirm(hass, notification_id, device="Phone B")
    await _settle(hass)

    assert sorted(c.service for c in _clears(phones)) == [
        "mobile_app_phone_a",
        "mobile_app_phone_b",
    ]
    assert _clears(phones)[0].data == {
        "message": "clear_notification",
        "data": {"tag": notification_id},
    }
    entry = setup_entry.runtime_data.history.entries[0]
    assert entry["status"] == "confirmed"
    assert dt_util.parse_datetime(entry["status_time"]) is not None
    assert len(confirmed) == 1
    assert confirmed[0].data["id"] == notification_id
    assert confirmed[0].data["title"] == "Wasser"
    assert confirmed[0].data["source"] == "app"
    assert confirmed[0].data["device"] == "Phone B"

    await _advance(hass, freezer, 30)
    assert len(_pushes(phones)) == 2
    assert setup_entry.runtime_data.critical.open_ids == []
    assert (
        hass.states.get("sensor.notification_hub_open_critical_notifications").state
        == "0"
    )

    # A second confirmation does nothing
    _app_confirm(hass, notification_id)
    await _settle(hass)
    assert len(confirmed) == 1


async def test_other_actions_do_not_confirm(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, phones, setup_entry
) -> None:
    """Tapping the push or other actions never confirm."""
    notification_id = await _send_critical(hass)
    hass.bus.async_fire("mobile_app_notification_action", {"action": "URI"})
    hass.bus.async_fire(
        "mobile_app_notification_action", {"action": f"OTHER_{notification_id}"}
    )
    hass.bus.async_fire(
        "mobile_app_notification_action",
        {"action": "NOTIFICATION_HUB_CONFIRM_notification_unknown"},
    )
    await _settle(hass)
    assert setup_entry.runtime_data.critical.open_ids == [notification_id]
    await _advance(hass, freezer, 2)
    assert len(_pushes(phones)) == 2


async def test_confirm_action_from_card(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    phones,
    setup_entry,
    hass_read_only_user,
) -> None:
    """Every user may confirm via the action; unknown ids are rejected."""
    confirmed = async_capture_events(hass, "notification_hub_confirmed")
    notification_id = await _send_critical(hass)
    await hass.services.async_call(
        DOMAIN,
        "confirm",
        {"id": notification_id},
        blocking=True,
        context=Context(user_id=hass_read_only_user.id),
    )
    await _settle(hass)
    assert confirmed[0].data["source"] == "card"
    assert confirmed[0].data["user_id"] == hass_read_only_user.id
    assert len(_clears(phones)) == 1

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "confirm", {"id": notification_id}, blocking=True
        )
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "confirm", {"id": "notification_x"}, blocking=True
        )


async def test_confirm_action_from_automation(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, phones, setup_entry
) -> None:
    """Without a user the source is the action itself."""
    confirmed = async_capture_events(hass, "notification_hub_confirmed")
    notification_id = await _send_critical(hass)
    await hass.services.async_call(
        DOMAIN, "confirm", {"id": notification_id}, blocking=True
    )
    assert confirmed[0].data["source"] == "action"


async def test_parallel_and_independent(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, phones, setup_entry
) -> None:
    """Several critical notifications run independently."""
    first = await _send_critical(hass, title="Rauch")
    second = await _send_critical(hass, title="Wasser")
    assert first != second
    _app_confirm(hass, first)
    await _settle(hass)
    await _advance(hass, freezer, 2)
    tags = [c.data["data"]["tag"] for c in _pushes(phones)]
    assert tags == [first, second, second]
    assert setup_entry.runtime_data.critical.open_ids == [second]


async def test_failing_recipient_keeps_repeating(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, phones, setup_entry
) -> None:
    """A failing recipient neither stops the others nor the repetitions."""
    b = phones.add("Phone B")
    phones.failing.add("mobile_app_phone_b")
    await _send_critical(
        hass, recipients=[b, setup_entry.options["default_recipients"][0]]
    )
    await _advance(hass, freezer, 2)
    assert [c.service for c in _pushes(phones)] == [
        "mobile_app_phone_a",
        "mobile_app_phone_a",
    ]


async def test_without_history_still_repeats(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, phones, setup_entry
) -> None:
    """``im_verlauf: false`` only skips the entry; repetition and confirm work."""
    confirmed = async_capture_events(hass, "notification_hub_confirmed")
    notification_id = await _send_critical(hass, save_to_history=False)
    assert setup_entry.runtime_data.history.entries == []
    await _advance(hass, freezer, 2)
    assert len(_pushes(phones)) == 2
    _app_confirm(hass, notification_id)
    await _settle(hass)
    assert len(confirmed) == 1 and len(_clears(phones)) == 1


async def test_resume_after_restart(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    phones,
    setup_entry,
    hass_storage,
) -> None:
    """Open critical notifications are stored and continue after a restart."""
    notification_id = await _send_critical(hass, repeat_interval=2, max_repeats=5)
    await _advance(hass, freezer, 2)
    assert len(_pushes(phones)) == 2

    # "Restart": unload stops the loop, the state is on disk
    await hass.config_entries.async_unload(setup_entry.entry_id)
    await _settle(hass)
    [job] = hass_storage[STORAGE_KEY_CRITICAL]["data"]["jobs"]
    assert job["notification_id"] == notification_id and job["sent"] == 2

    # Down for 3 minutes: slot 3 (minute 4) was missed and is sent on start
    await _advance(hass, freezer, 3)
    assert len(_pushes(phones)) == 2
    assert await hass.config_entries.async_setup(setup_entry.entry_id)
    await _settle(hass)
    assert len(_pushes(phones)) == 3
    assert setup_entry.runtime_data.critical.open_ids == [notification_id]

    # The schedule keeps its original slots (minute 6)
    await _advance(hass, freezer, 0.5)
    assert len(_pushes(phones)) == 3
    await _advance(hass, freezer, 0.5)
    assert len(_pushes(phones)) == 4

    _app_confirm(hass, notification_id)
    await _settle(hass)
    assert setup_entry.runtime_data.history.entries[0]["status"] == "confirmed"
    await _advance(hass, freezer, 10)
    assert len(_pushes(phones)) == 4


async def test_reload_does_not_resend(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, phones, setup_entry
) -> None:
    """Reloading within a slot (e.g. changed options) sends nothing extra."""
    await _send_critical(hass)
    await hass.config_entries.async_reload(setup_entry.entry_id)
    await _settle(hass)
    assert len(_pushes(phones)) == 1


async def test_resume_after_window_passed(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, phones, setup_entry
) -> None:
    """If Home Assistant was down past the window, the notification ends unconfirmed."""
    unconfirmed: list[Event] = async_capture_events(
        hass, "notification_hub_unconfirmed"
    )
    notification_id = await _send_critical(hass, repeat_interval=1, max_repeats=2)
    await hass.config_entries.async_unload(setup_entry.entry_id)
    await _settle(hass)
    await _advance(hass, freezer, 30)
    assert await hass.config_entries.async_setup(setup_entry.entry_id)
    await _settle(hass)
    assert len(_pushes(phones)) == 1
    assert [e.data["id"] for e in unconfirmed] == [notification_id]
    assert setup_entry.runtime_data.critical.open_ids == []


async def test_critical_without_recipient_is_not_repeated(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, phones, setup_entry
) -> None:
    """Nobody could confirm, so nothing repeats and nothing stays open."""
    hass.config_entries.async_update_entry(
        setup_entry,
        options={
            **setup_entry.options,
            "default_recipients": [],
            "system_recipients": [],
        },
    )
    await _settle(hass)
    entry = hass.config_entries.async_get_entry(setup_entry.entry_id)
    notification_id = await _send_critical(hass)
    assert notification_id == ""
    assert entry.runtime_data.critical.open_ids == []
    [stored] = entry.runtime_data.history.entries
    assert stored["priority"] == "critical" and stored["open_until"] == ""
    await _advance(hass, freezer, 5)
    assert phones.calls == []
