"""Tests for the send action, recipient resolution and push payloads."""

from __future__ import annotations

import logging

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError

from custom_components.notification_hub.const import DOMAIN, PRIORITIES
from custom_components.notification_hub.sender import (
    auto_icon,
    build_push_data,
    resolve_recipient,
    resolve_recipients,
)

TAP = "/dashboard-test/messages"


async def _send(hass: HomeAssistant, **data):
    data = {"title": "Haustür", "message": "Es hat geklingelt", **data}
    response = await hass.services.async_call(
        DOMAIN, "send", data, blocking=True, return_response=True
    )
    await hass.async_block_till_done()
    return response


def _history(entry):
    return entry.runtime_data.history.entries


# --- recipient resolution ---------------------------------------------------


async def test_resolve_device_uses_registered_name(hass: HomeAssistant, phones) -> None:
    """A renamed device still maps to the service of its registration name."""
    device_id = phones.add("Ursprünglicher Name", renamed="Neuer Name")
    assert resolve_recipient(hass, device_id) == "mobile_app_ursprunglicher_name"


async def test_resolve_service_names(hass: HomeAssistant, phones) -> None:
    """Service names are accepted with and without the notify prefix."""
    phones.add_service("mobile_app_xyz")
    assert resolve_recipient(hass, "mobile_app_xyz") == "mobile_app_xyz"
    assert resolve_recipient(hass, "notify.mobile_app_xyz") == "mobile_app_xyz"


async def test_resolve_unknown_is_skipped(
    hass: HomeAssistant, phones, caplog: pytest.LogCaptureFixture
) -> None:
    """Unknown devices and services are skipped with a warning."""
    without_service = phones.add("No Push", service=False)
    phones.add_service("mobile_app_ok")
    caplog.set_level(logging.WARNING)
    result = resolve_recipients(
        hass,
        [
            "does-not-exist",
            without_service,
            "notify.mobile_app_ok",
            "mobile_app_ok",
            "notify.missing",
        ],
    )
    assert result == ["mobile_app_ok"]
    assert "does-not-exist" in caplog.text
    assert "No Push" in caplog.text
    assert "notify.missing" in caplog.text


# --- push payloads ------------------------------------------------------------


def test_push_data_per_priority() -> None:
    """Each priority produces the documented push data for iOS and Android."""
    assert build_push_data("normal") == {}
    assert build_push_data("normal", tap_url=TAP) == {"url": TAP, "clickAction": TAP}
    assert build_push_data("quiet") == {
        "push": {"interruption-level": "passive"},
        "channel": "Notification Hub quiet",
        "importance": "low",
    }
    assert build_push_data("urgent") == {
        "push": {"interruption-level": "time-sensitive"},
        "channel": "Notification Hub urgent",
        "importance": "high",
        "priority": "high",
        "ttl": 0,
    }
    assert build_push_data(
        "critical", tap_url=TAP, notification_id="notification_1"
    ) == {
        "url": TAP,
        "clickAction": TAP,
        "tag": "notification_1",
        "push": {
            "sound": {"name": "default", "critical": 1, "volume": 1.0},
            "interruption-level": "critical",
        },
        "channel": "alarm_stream",
        "priority": "high",
        "ttl": 0,
        "actions": [
            {"action": "NOTIFICATION_HUB_CONFIRM_notification_1", "title": "Confirm"}
        ],
    }
    assert build_push_data("normal", image_url="https://x/y.jpg") == {
        "image": "https://x/y.jpg"
    }
    assert build_push_data("normal", icon="mdi:garage-open") == {
        "notification_icon": "mdi:garage-open"
    }


def test_auto_icon_like_the_card() -> None:
    """The push gets the symbol the card shows for an entry without icon."""
    assert auto_icon("normal") == "mdi:bell-outline"
    assert auto_icon("quiet") == "mdi:bell-sleep-outline"
    assert auto_icon("urgent") == "mdi:alert-circle-outline"
    assert auto_icon("critical") == "mdi:alert-octagon"
    assert auto_icon("normal", system=True) == "mdi:cog-outline"
    assert auto_icon("quiet", system=True) == "mdi:cog-outline"
    assert auto_icon("urgent", system=True) == "mdi:alert-circle-outline"
    assert auto_icon("urgent", media=True) == "mdi:cctv"
    assert auto_icon("normal", system=True, media=True) == "mdi:cctv"
    assert auto_icon("critical", media=True) == "mdi:alert-octagon"


# --- the action -----------------------------------------------------------------


async def test_send_to_default_recipient(
    hass: HomeAssistant, phones, setup_entry
) -> None:
    """Without recipients the default recipients get the push."""
    response = await _send(hass)
    assert phones.sent_to() == ["mobile_app_phone_a"]
    call = phones.calls[0]
    assert call.data == {
        "title": "Haustür",
        "message": "Es hat geklingelt",
        "data": {
            "url": TAP,
            "clickAction": TAP,
            "notification_icon": "mdi:bell-outline",
        },
    }
    entries = _history(setup_entry)
    assert len(entries) == 1
    entry = entries[0]
    assert entry["title"] == "Haustür"
    assert entry["message"] == "Es hat geklingelt"
    assert entry["priority"] == "normal"
    assert entry["system"] is False
    assert entry["image"] == entry["video"] == entry["camera"] == entry["icon"] == ""
    assert entry["id"] == entry["open_until"] == entry["status"] == ""
    assert response == {"id": "", "time": entry["time"]}


async def test_send_to_given_recipients_deduplicated(
    hass: HomeAssistant, phones, setup_entry
) -> None:
    """Given recipients replace the defaults, duplicates are removed."""
    b = phones.add("Phone B")
    await _send(hass, recipients=[b, "notify.mobile_app_phone_b", "unknown-device"])
    assert phones.sent_to() == ["mobile_app_phone_b"]


async def test_unknown_recipients_fall_back_to_system(
    hass: HomeAssistant, phones, setup_entry
) -> None:
    """If no given recipient can be resolved, the system recipient is used."""
    await _send(hass, recipients=["unknown-device"])
    assert phones.sent_to() == ["mobile_app_admin_phone"]


async def test_system_message(hass: HomeAssistant, phones, setup_entry) -> None:
    """System messages ignore the recipients and are marked in the history."""
    b = phones.add("Phone B")
    await _send(hass, recipients=[b], system_message=True)
    assert phones.sent_to() == ["mobile_app_admin_phone"]
    assert _history(setup_entry)[0]["system"] is True
    assert phones.calls[0].data["data"]["notification_icon"] == "mdi:cog-outline"


async def test_failing_recipient_does_not_stop_others(
    hass: HomeAssistant, phones, setup_entry, caplog: pytest.LogCaptureFixture
) -> None:
    """An error at one recipient is logged; the others still get the push."""
    b = phones.add("Phone B")
    c = phones.add("Phone C")
    phones.failing.add("mobile_app_phone_b")
    await _send(hass, recipients=[b, c])
    assert phones.sent_to() == ["mobile_app_phone_c"]
    assert "notify.mobile_app_phone_b failed" in caplog.text


@pytest.mark.parametrize("priority", PRIORITIES)
async def test_priority_in_push_and_history(
    hass: HomeAssistant, phones, setup_entry, priority: str
) -> None:
    """The priority ends up in push data and history."""
    response = await _send(hass, priority=priority)
    entry = _history(setup_entry)[0]
    assert entry["priority"] == priority
    data = phones.calls[0].data["data"]
    expected = build_push_data(
        priority,
        tap_url=TAP,
        icon=auto_icon(priority),
        notification_id=entry["id"] or None,
    )
    assert data == expected
    if priority == "critical":
        assert entry["id"].startswith("notification_")
        assert response["id"] == entry["id"]


async def test_confirm_label_follows_language(
    hass: HomeAssistant, phones, setup_entry
) -> None:
    """The confirm button title follows the Home Assistant language."""
    hass.config.language = "de"
    await _send(hass, priority="critical")
    assert phones.calls[-1].data["data"]["actions"][0]["title"] == "Bestätigen"
    hass.config.language = "en"
    await _send(hass, priority="critical")
    assert phones.calls[-1].data["data"]["actions"][0]["title"] == "Confirm"


async def test_icon_in_push_and_history(
    hass: HomeAssistant, phones, setup_entry
) -> None:
    """A given icon goes into the history entry and the Android push."""
    await _send(hass, icon="mdi:garage-open")
    assert phones.calls[0].data["data"]["notification_icon"] == "mdi:garage-open"
    assert _history(setup_entry)[0]["icon"] == "mdi:garage-open"

    # Without one the push gets the symbol the card picks; the entry stays
    # empty so the card keeps choosing it
    await _send(hass, icon="")
    assert phones.calls[1].data["data"]["notification_icon"] == "mdi:bell-outline"
    assert _history(setup_entry)[0]["icon"] == ""


async def test_only_mdi_icons(hass: HomeAssistant, phones, setup_entry) -> None:
    """Only Material Design Icons are accepted."""
    for icon in ("garage", "phu:bell", "MDI:garage", "mdi:Garage", "mdi:"):
        with pytest.raises(ServiceValidationError) as err:
            await _send(hass, icon=icon)
        assert err.value.translation_key == "invalid_icon"
        assert err.value.translation_placeholders == {"icon": icon}
    assert phones.calls == []
    assert _history(setup_entry) == []
    await _send(hass, icon="")
    await _send(hass, icon="mdi:numeric-1-box")
    assert phones.calls[0].data["data"]["notification_icon"] == "mdi:bell-outline"
    assert phones.calls[-1].data["data"]["notification_icon"] == "mdi:numeric-1-box"


async def test_without_history(hass: HomeAssistant, phones, setup_entry) -> None:
    """``im_verlauf: false`` only sends the push."""
    await _send(hass, save_to_history=False)
    assert phones.sent_to() == ["mobile_app_phone_a"]
    assert _history(setup_entry) == []


async def test_no_tap_url(hass: HomeAssistant, phones, setup_entry) -> None:
    """Without tap target there is no url in the push."""
    hass.config_entries.async_update_entry(
        setup_entry, options={**setup_entry.options, "tap_url": ""}
    )
    await hass.async_block_till_done()
    await _send(hass)
    data = phones.calls[-1].data["data"]
    assert "url" not in data
    assert "clickAction" not in data


async def test_send_requires_loaded_entry(hass: HomeAssistant, setup_entry) -> None:
    """The action fails cleanly when the entry is not loaded."""
    await hass.config_entries.async_unload(setup_entry.entry_id)
    with pytest.raises(ServiceValidationError):
        await _send(hass)
