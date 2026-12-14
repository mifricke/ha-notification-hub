"""Tests for the do-not-disturb and privacy mode switches."""

from __future__ import annotations

import asyncio
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    mock_restore_cache,
)

from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant, State

from custom_components.notification_hub.const import DOMAIN

SWITCH = "switch.notification_hub_do_not_disturb"
PRIVACY = "switch.notification_hub_privacy_mode"


async def _switch(hass: HomeAssistant, service: str, entity_id: str = SWITCH) -> None:
    await hass.services.async_call(
        "switch", service, {ATTR_ENTITY_ID: entity_id}, blocking=True
    )


async def _send(hass: HomeAssistant, **data) -> dict:
    response = await hass.services.async_call(
        DOMAIN,
        "send",
        {"title": "Haustür", "message": "Es hat geklingelt", **data},
        blocking=True,
        return_response=True,
    )
    for _ in range(5):
        await hass.async_block_till_done()
        await asyncio.sleep(0)
    return response


async def test_do_not_disturb_holds_back_all_but_critical(
    hass: HomeAssistant, phones, setup_entry
) -> None:
    """While on, only critical pushes go out; everything is still recorded."""
    assert hass.states.get(SWITCH).state == STATE_OFF
    await _switch(hass, "turn_on")
    assert hass.states.get(SWITCH).state == STATE_ON

    for priority in ("quiet", "normal", "urgent"):
        await _send(hass, priority=priority)
    await _send(hass, system_message=True)
    assert phones.calls == []
    assert len(setup_entry.runtime_data.history.entries) == 4

    response = await _send(hass, priority="critical")
    assert phones.sent_to() == ["mobile_app_phone_a"]
    assert response["id"]
    await hass.services.async_call(
        DOMAIN, "confirm", {"id": response["id"]}, blocking=True
    )

    # Confirming clears the critical push on the devices, also while on
    await hass.async_block_till_done()
    assert phones.calls[-1].data["message"] == "clear_notification"

    await _switch(hass, "turn_off")
    assert hass.states.get(SWITCH).state == STATE_OFF
    phones.calls.clear()
    await _send(hass)
    assert phones.sent_to() == ["mobile_app_phone_a"]


async def test_privacy_mode_suppresses_all_but_critical(
    hass: HomeAssistant, phones, setup_entry
) -> None:
    """While on, only critical notifications are pushed, recorded and captured."""
    history = setup_entry.runtime_data.history
    assert hass.states.get(PRIVACY).state == STATE_OFF
    await _switch(hass, "turn_on", PRIVACY)
    assert hass.states.get(PRIVACY).state == STATE_ON

    with patch(
        "custom_components.notification_hub.hub.async_save_snapshot",
        return_value=False,
    ) as snapshot:
        for priority in ("quiet", "normal", "urgent"):
            response = await _send(
                hass, priority=priority, camera="camera.door", video=True
            )
            assert response == {"id": "", "time": ""}
        await _send(hass, system_message=True)
        assert phones.calls == []
        assert history.entries == []
        snapshot.assert_not_called()

        response = await _send(hass, priority="critical", camera="camera.door")
        snapshot.assert_called_once()
    assert phones.sent_to() == ["mobile_app_phone_a"]
    assert [e["id"] for e in history.entries] == [response["id"]]
    await hass.services.async_call(
        DOMAIN, "confirm", {"id": response["id"]}, blocking=True
    )

    await hass.async_block_till_done()
    await _switch(hass, "turn_off", PRIVACY)
    phones.calls.clear()
    await _send(hass)
    assert phones.sent_to() == ["mobile_app_phone_a"]
    assert len(history.entries) == 2


@pytest.mark.parametrize(
    ("entity_id", "attribute"),
    [(SWITCH, "do_not_disturb"), (PRIVACY, "privacy_mode")],
)
async def test_switches_survive_restart(
    hass: HomeAssistant, phones, options, entity_id: str, attribute: str
) -> None:
    """The last state is restored when Home Assistant starts."""
    mock_restore_cache(hass, [State(entity_id, STATE_ON)])
    entry = MockConfigEntry(domain=DOMAIN, data={}, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get(entity_id).state == STATE_ON
    assert getattr(entry.runtime_data, attribute) is True
    await _send(hass)
    assert phones.calls == []
