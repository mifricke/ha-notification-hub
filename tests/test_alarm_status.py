"""Tests for the status messages of alarm panels."""

from __future__ import annotations

from typing import Any

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant, ServiceCall

from custom_components.notification_hub.const import (
    ALARM_CANCEL_ACTION_PREFIX,
    CONF_ALARM_CODE,
    CONF_ALARM_PANELS,
    CONF_ALARM_STATUS,
    KIND_ALARM,
)

PANEL = "alarm_control_panel.home"
NAME = "Home"
DOOR = "binary_sensor.door"
WINDOW = "binary_sensor.window"


class Panel:
    """A fake alarm panel that disarms when asked."""

    def __init__(self, hass: HomeAssistant, entity_id: str = PANEL) -> None:
        self.hass = hass
        self.entity_id = entity_id
        hass.services.async_register(
            "alarm_control_panel", "alarm_disarm", self._disarm
        )

    def set(self, state: str, **attributes: Any) -> None:
        name = NAME if self.entity_id == PANEL else "Garage"
        self.hass.states.async_set(
            self.entity_id, state, {"friendly_name": name, **attributes}
        )

    async def _disarm(self, call: ServiceCall) -> None:
        self.set("disarmed", changed_by="Keypad")


@pytest.fixture
def panel(hass: HomeAssistant) -> Panel:
    """Return a fake alarm panel, disarmed, and two named sensors."""
    hass.states.async_set(DOOR, "on", {"friendly_name": "Front door"})
    hass.states.async_set(WINDOW, "off", {"friendly_name": "Kitchen window"})
    fake = Panel(hass)
    fake.set("disarmed")
    return fake


@pytest.fixture
def options(options: dict[str, Any]) -> dict[str, Any]:
    """Options following the fake panel, with status messages (the default)."""
    assert options[CONF_ALARM_STATUS] is True
    return {**options, CONF_ALARM_PANELS: [PANEL], CONF_ALARM_CODE: "1234"}


def _entries(entry: MockConfigEntry) -> list[dict[str, Any]]:
    """Return the history entries, oldest first."""
    return sorted(entry.runtime_data.history.entries, key=lambda e: e["time"])


def _messages(phones) -> list[tuple[str, str]]:
    """Return title and message of the pushes, without countdowns and clears."""
    return [
        (c.data.get("title", ""), c.data["message"])
        for c in phones.calls
        if c.data["message"] != "clear_notification"
        and not (c.data.get("data") or {}).get("chronometer")
    ]


async def _set(hass: HomeAssistant, panel: Panel, state: str, **attributes) -> None:
    panel.set(state, **attributes)
    await hass.async_block_till_done()


async def test_armed(hass: HomeAssistant, panel: Panel, setup_entry, phones) -> None:
    """Armed: mode and bypassed sensors; arming itself is no message."""
    await _set(hass, panel, "arming")
    assert _messages(phones) == []

    await _set(hass, panel, "armed_away", bypassed_sensors=[WINDOW])
    assert _messages(phones) == [
        ("Alarm armed", "Mode: Away\nBypassed sensors: Kitchen window")
    ]
    [entry] = _entries(setup_entry)
    assert entry["priority"] == "normal"
    assert entry["icon"] == "mdi:shield-lock"
    assert phones.sent_to() == ["mobile_app_phone_a"]

    # Only a change of the state counts, not of its attributes
    await _set(hass, panel, "armed_away", bypassed_sensors=None)
    await _set(hass, panel, "armed_night")
    assert _messages(phones)[-1] == (
        "Alarm armed",
        "Mode: Night\nBypassed sensors: none",
    )
    assert len(_messages(phones)) == 2


async def test_disarmed(hass: HomeAssistant, panel: Panel, setup_entry, phones) -> None:
    """Disarmed: who did it, if the panel says so."""
    await _set(hass, panel, "armed_home")
    await _set(hass, panel, "disarmed", changed_by="Anna")
    await _set(hass, panel, "armed_home")
    await _set(hass, panel, "disarmed", changed_by=None)
    assert _messages(phones)[1] == ("Alarm disarmed", "Disarmed by Anna.")
    assert _messages(phones)[3] == ("Alarm disarmed", "Disarmed.")


async def test_cancelled_delay_is_one_message(
    hass: HomeAssistant, panel: Panel, setup_entry, phones
) -> None:
    """A cancelled delay leaves no entry: only the disarmed message stays."""
    await _set(hass, panel, "armed_away")
    phones.calls.clear()
    await _set(hass, panel, "pending", delay=30)
    [delay] = [e for e in _entries(setup_entry) if e["kind"] == KIND_ALARM]

    hass.bus.async_fire(
        "mobile_app_notification_action",
        {
            "action": f"{ALARM_CANCEL_ACTION_PREFIX}{delay['id']}",
            "sourceDeviceName": "Phone A",
        },
    )
    await hass.async_block_till_done()

    entries = _entries(setup_entry)
    assert [e["kind"] for e in entries] == ["", ""]
    assert entries[-1]["title"] == "Alarm disarmed"
    assert entries[-1]["message"] == "Alarm cancelled by Phone A."
    # The countdown push is removed, then the one message follows
    assert [c.data["message"] for c in phones.calls][1:] == [
        "clear_notification",
        "Alarm cancelled by Phone A.",
    ]
    assert setup_entry.runtime_data.alarm.running_ids == []


async def test_triggered_is_critical(
    hass: HomeAssistant, panel: Panel, setup_entry, phones
) -> None:
    """Triggered after the delay: critical message with the open sensors."""
    await _set(hass, panel, "armed_away")
    await _set(hass, panel, "pending", delay=30)
    await _set(hass, panel, "triggered", open_sensors={DOOR: "on"})

    [armed, alarm] = _entries(setup_entry)
    assert armed["title"] == "Alarm armed"
    assert alarm["title"] == "Alarm triggered!"
    assert alarm["message"] == "Reason: Front door."
    assert alarm["priority"] == "critical"
    assert alarm["icon"] == "mdi:alarm-light"
    assert alarm["id"]
    # Repeated every minute, up to 30 times, until confirmed
    job = setup_entry.runtime_data.critical._jobs[alarm["id"]]
    assert (job.interval_minutes, job.max_repeats) == (1, 30)
    assert ("Alarm triggered!", "Reason: Front door.") in _messages(phones)


async def test_triggered_after_unavailable_panel(
    hass: HomeAssistant, panel: Panel, setup_entry, phones
) -> None:
    """A panel briefly unavailable during the delay still reports the alarm."""
    await _set(hass, panel, "armed_away")
    await _set(hass, panel, "pending", delay=30)
    await _set(hass, panel, "unavailable")
    await _set(hass, panel, "triggered", open_sensors={DOOR: "on"})

    [_armed, alarm] = _entries(setup_entry)
    assert alarm["title"] == "Alarm triggered!"
    assert alarm["priority"] == "critical"
    assert ("Alarm triggered!", "Reason: Front door.") in _messages(phones)


async def test_triggered_without_sensors(
    hass: HomeAssistant, panel: Panel, setup_entry
) -> None:
    """A trigger without open sensors names no reason."""
    await _set(hass, panel, "armed_away")
    await _set(hass, panel, "triggered")
    assert _entries(setup_entry)[-1]["message"] == "Reason: unknown."


async def test_failed_to_arm(
    hass: HomeAssistant, panel: Panel, setup_entry, phones
) -> None:
    """Alarmo's failed_to_arm event with open sensors is a critical message."""
    hass.bus.async_fire(
        "alarmo_failed_to_arm",
        {"entity_id": PANEL, "reason": "open_sensors", "sensors": [DOOR, WINDOW]},
    )
    # Not for other reasons (e.g. a wrong code) or other panels
    hass.bus.async_fire(
        "alarmo_failed_to_arm", {"entity_id": PANEL, "reason": "invalid_code"}
    )
    hass.bus.async_fire(
        "alarmo_failed_to_arm",
        {"entity_id": "alarm_control_panel.other", "reason": "open_sensors"},
    )
    await hass.async_block_till_done()

    [entry] = _entries(setup_entry)
    assert entry["title"] == "Arming failed!"
    assert entry["message"] == "Reason: Front door, Kitchen window."
    assert entry["priority"] == "critical"
    assert entry["icon"] == "mdi:shield-alert-outline"


async def test_failed_to_arm_sensors_from_panel(
    hass: HomeAssistant, panel: Panel, setup_entry
) -> None:
    """Without sensors in the event, the panel's open sensors are named."""
    panel.set("disarmed", open_sensors={DOOR: "on"})
    hass.bus.async_fire(
        "alarmo_failed_to_arm", {"entity_id": PANEL, "reason": "open_sensors"}
    )
    await hass.async_block_till_done()
    assert _entries(setup_entry)[-1]["message"] == "Reason: Front door."


async def test_no_message_after_restart(
    hass: HomeAssistant, panel: Panel, setup_entry, phones
) -> None:
    """A panel that comes back after a restart reports nothing."""
    await _set(hass, panel, "unavailable")
    await _set(hass, panel, "armed_away")
    await _set(hass, panel, "unknown")
    await _set(hass, panel, "disarmed")
    assert _messages(phones) == []
    assert _entries(setup_entry) == []


async def test_off(
    hass: HomeAssistant, panel: Panel, options: dict[str, Any], phones
) -> None:
    """Without the option a delay's entry tells how it ended, nothing else."""
    entry = MockConfigEntry(
        domain="notification_hub",
        data={},
        options={**options, CONF_ALARM_STATUS: False},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    await _set(hass, panel, "armed_away")
    await _set(hass, panel, "pending", delay=30)
    await _set(hass, panel, "disarmed", changed_by="Anna")
    hass.bus.async_fire(
        "alarmo_failed_to_arm", {"entity_id": PANEL, "reason": "open_sensors"}
    )
    await hass.async_block_till_done()

    assert _messages(phones) == []
    [delay] = _entries(entry)
    assert delay["kind"] == KIND_ALARM
    assert delay["status"] == "disarmed"


async def test_two_panels_named(
    hass: HomeAssistant, panel: Panel, options: dict[str, Any], phones
) -> None:
    """With more than one panel the message names it."""
    garage = Panel(hass, "alarm_control_panel.garage")
    garage.set("disarmed")
    entry = MockConfigEntry(
        domain="notification_hub",
        data={},
        options={**options, CONF_ALARM_PANELS: [PANEL, garage.entity_id]},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    await _set(hass, garage, "armed_home")
    assert _messages(phones) == [
        ("Alarm armed", "Garage: Mode: Home\nBypassed sensors: none")
    ]


async def test_german(
    hass: HomeAssistant, panel: Panel, options: dict[str, Any], phones
) -> None:
    """German texts."""
    hass.config.language = "de"
    entry = MockConfigEntry(domain="notification_hub", data={}, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    await _set(hass, panel, "armed_vacation")
    await _set(hass, panel, "pending", delay=30)
    await _set(hass, panel, "disarmed", changed_by="Anna")
    await _set(hass, panel, "triggered")
    assert _messages(phones) == [
        ("Alarm scharf geschaltet", "Modus: Urlaub\nIgnorierte Sensoren: keine"),
        ("Alarm unscharf geschaltet", "Alarm abgebrochen von Anna."),
        ("Alarm ausgelöst!", "Grund: unbekannt."),
    ]


async def test_on_for_older_entries(
    hass: HomeAssistant, panel: Panel, options: dict[str, Any], phones
) -> None:
    """Options saved before the setting existed have status messages on."""
    older = {k: v for k, v in options.items() if k != CONF_ALARM_STATUS}
    entry = MockConfigEntry(domain="notification_hub", data={}, options=older)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    await _set(hass, panel, "armed_home")
    assert _messages(phones) == [("Alarm armed", "Mode: Home\nBypassed sensors: none")]
