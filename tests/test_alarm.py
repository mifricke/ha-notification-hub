"""Tests for the alarm delay of alarm panels."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    mock_restore_cache,
)

from homeassistant.core import Context, HomeAssistant, ServiceCall, State
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util

from custom_components.notification_hub.const import (
    ALARM_CANCEL_ACTION_PREFIX,
    CONF_ALARM_CODE,
    CONF_ALARM_DELAY,
    CONF_ALARM_LIVE_UPDATE,
    CONF_ALARM_PANELS,
    CONF_ALARM_RECIPIENTS,
    CONF_ALARM_STATUS,
    DOMAIN,
    KIND_ALARM,
    STATUS_DISARMED,
    STATUS_ENDED,
    STATUS_TRIGGERED,
)
from custom_components.notification_hub.store import is_unconfirmed, new_entry

PANEL = "alarm_control_panel.home"
NAME = "Home"


class FakePanel:
    """An alarm panel whose disarm action may succeed or keep it pending."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.calls: list[ServiceCall] = []
        self.accept = True
        hass.services.async_register(
            "alarm_control_panel", "alarm_disarm", self._disarm
        )

    def set(self, state: str, **attributes: Any) -> None:
        self.hass.states.async_set(PANEL, state, {"friendly_name": NAME, **attributes})

    async def _disarm(self, call: ServiceCall) -> None:
        self.calls.append(call)
        if self.accept:
            self.set("disarmed", changed_by="Keypad")


@pytest.fixture
def panel(hass: HomeAssistant) -> FakePanel:
    """Return a fake alarm panel, disarmed."""
    fake = FakePanel(hass)
    fake.set("disarmed")
    return fake


@pytest.fixture
def options(options: dict[str, Any]) -> dict[str, Any]:
    """Options following the fake panel, with a stored code.

    Without status messages, so the entry of a delay tells how it ended; see
    test_alarm_status.py for the status messages.
    """
    return {
        **options,
        CONF_ALARM_PANELS: [PANEL],
        CONF_ALARM_CODE: "1234",
        CONF_ALARM_STATUS: False,
    }


def _alarm_entries(entry: MockConfigEntry) -> list[dict[str, Any]]:
    return [e for e in entry.runtime_data.history.entries if e["kind"] == KIND_ALARM]


def _pushes(phones, tag: str) -> list[dict[str, Any]]:
    return [
        dict(c.data)
        for c in phones.calls
        if (c.data.get("data") or {}).get("tag") == tag
    ]


async def _start(hass: HomeAssistant, panel: FakePanel, **attributes: Any) -> None:
    panel.set("pending", **attributes)
    await hass.async_block_till_done()


async def test_alarm_delay_starts_push_and_entry(
    hass: HomeAssistant, panel: FakePanel, setup_entry, phones
) -> None:
    """Pending: a pinned entry and a push with countdown and cancel button."""
    await _start(hass, panel, delay=30, code_format="number")
    state = hass.states.get(PANEL)

    [entry] = _alarm_entries(setup_entry)
    until = dt_util.parse_datetime(entry["open_until"])
    assert abs(until - (state.last_changed + timedelta(seconds=30))) < timedelta(
        seconds=1
    )
    # While running the title says what is about to happen
    assert entry["title"] == "Alarm about to go off"
    assert entry["entity_id"] == PANEL
    assert entry["status"] == ""
    assert entry["id"].startswith("alarm_")
    assert entry["icon"] == "mdi:shield-alert"
    assert entry["message"].startswith(f"{NAME}: alarm at ")
    assert entry["message"].endswith(" unless cancelled.")
    # A code is stored, so the card does not ask for one
    assert entry["code_needed"] is False
    assert not is_unconfirmed(entry)
    assert setup_entry.runtime_data.alarm.running_ids == [entry["id"]]

    [push] = _pushes(phones, entry["id"])
    assert push["title"] == "Alarm about to go off"
    assert push["message"] == entry["message"]
    assert push["data"]["critical_text"] == "Alarm"
    data = push["data"]
    assert data["chronometer"] is True
    assert data["when"] == int(until.timestamp())
    assert data["push"] == {"interruption-level": "time-sensitive"}
    assert data["url"] == "/dashboard-test/messages"
    assert "live_update" not in data
    assert data["actions"] == [
        {
            "action": f"{ALARM_CANCEL_ACTION_PREFIX}{entry['id']}",
            "title": "Cancel alarm",
            "authenticationRequired": True,
            "destructive": True,
        }
    ]
    assert phones.sent_to() == ["mobile_app_phone_a"]


async def test_cancel_from_push(
    hass: HomeAssistant, panel: FakePanel, setup_entry, phones
) -> None:
    """The push button disarms with the stored code and removes the push."""
    await _start(hass, panel, delay=30)
    [entry] = _alarm_entries(setup_entry)

    hass.bus.async_fire(
        "mobile_app_notification_action",
        {
            "action": f"{ALARM_CANCEL_ACTION_PREFIX}{entry['id']}",
            "sourceDeviceName": "Phone A",
        },
    )
    await hass.async_block_till_done()

    [call] = panel.calls
    assert call.data == {"entity_id": [PANEL], "code": "1234"} or call.data == {
        "entity_id": PANEL,
        "code": "1234",
    }
    [entry] = _alarm_entries(setup_entry)
    assert entry["status"] == STATUS_DISARMED
    assert entry["status_by"] == "Phone A"
    # Over: the panel's name is the title again
    assert entry["title"] == NAME
    assert entry["message"].startswith("Disarmed by Phone A at")
    assert entry["icon"] == "mdi:shield-off-outline"
    assert setup_entry.runtime_data.alarm.running_ids == []
    clear = _pushes(phones, entry["id"])[-1]
    assert clear["message"] == "clear_notification"


async def test_cancel_from_push_by_user_name(
    hass: HomeAssistant, hass_admin_user, panel: FakePanel, setup_entry
) -> None:
    """Without a device name the user of the app is named."""
    await _start(hass, panel, delay=30)
    [entry] = _alarm_entries(setup_entry)
    hass.bus.async_fire(
        "mobile_app_notification_action",
        {"action": f"{ALARM_CANCEL_ACTION_PREFIX}{entry['id']}"},
        context=Context(user_id=hass_admin_user.id),
    )
    await hass.async_block_till_done()
    [entry] = _alarm_entries(setup_entry)
    assert entry["status_by"] == hass_admin_user.name
    assert panel.calls[0].context.user_id == hass_admin_user.id


async def test_failed_cancel_from_push_says_so(
    hass: HomeAssistant, panel: FakePanel, setup_entry, phones
) -> None:
    """A wrong code keeps the panel pending; the push tells and stays."""
    panel.accept = False
    await _start(hass, panel, delay=30)
    [entry] = _alarm_entries(setup_entry)
    hass.bus.async_fire(
        "mobile_app_notification_action",
        {"action": f"{ALARM_CANCEL_ACTION_PREFIX}{entry['id']}"},
    )
    await hass.async_block_till_done()

    pushes = _pushes(phones, entry["id"])
    assert len(pushes) == 2
    assert pushes[-1]["message"].startswith(f"{NAME}: cancelling failed, alarm at")
    [entry] = _alarm_entries(setup_entry)
    assert entry["status"] == ""


async def test_unknown_action_is_ignored(
    hass: HomeAssistant, panel: FakePanel, setup_entry
) -> None:
    """Other actions and ids of delays that are over do nothing."""
    await _start(hass, panel, delay=30)
    for action in ("SOMETHING_ELSE", f"{ALARM_CANCEL_ACTION_PREFIX}alarm_unknown"):
        hass.bus.async_fire("mobile_app_notification_action", {"action": action})
    await hass.async_block_till_done()
    assert panel.calls == []


async def test_cancel_action_from_card(
    hass: HomeAssistant, hass_admin_user, panel: FakePanel, setup_entry
) -> None:
    """The card's action disarms with an entered code and names the user."""
    await _start(hass, panel, delay=30)
    [entry] = _alarm_entries(setup_entry)
    await hass.services.async_call(
        DOMAIN,
        "cancel_alarm",
        {"id": entry["id"], "code": " 9876 "},
        blocking=True,
        context=Context(user_id=hass_admin_user.id),
    )
    assert panel.calls[0].data["code"] == "9876"
    [entry] = _alarm_entries(setup_entry)
    assert entry["status"] == STATUS_DISARMED
    assert entry["status_by"] == hass_admin_user.name


async def test_cancel_action_errors(
    hass: HomeAssistant, panel: FakePanel, setup_entry
) -> None:
    """Unknown ids and a panel that stays pending raise readable errors."""
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN, "cancel_alarm", {"id": "alarm_unknown"}, blocking=True
        )
    assert err.value.translation_key == "unknown_alarm"

    panel.accept = False
    await _start(hass, panel, delay=30)
    [entry] = _alarm_entries(setup_entry)
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN, "cancel_alarm", {"id": entry["id"]}, blocking=True
        )
    assert err.value.translation_key == "cancel_failed"
    # Disarmed later by someone else: not attributed to the failed attempt
    panel.set("disarmed", changed_by="Keypad")
    await hass.async_block_till_done()
    [entry] = _alarm_entries(setup_entry)
    assert entry["status_by"] == "Keypad"


async def test_disarm_action_error_is_raised(
    hass: HomeAssistant, panel: FakePanel, setup_entry
) -> None:
    """An error of the disarm action reaches the caller."""

    async def _fail(call: ServiceCall) -> None:
        raise ServiceValidationError("bad code format")

    hass.services.async_register("alarm_control_panel", "alarm_disarm", _fail)
    await _start(hass, panel, delay=30)
    [entry] = _alarm_entries(setup_entry)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "cancel_alarm", {"id": entry["id"]}, blocking=True
        )


async def test_triggered_and_other_ends(
    hass: HomeAssistant, panel: FakePanel, setup_entry, phones
) -> None:
    """Triggered and any other state end the delay and remove the push."""
    await _start(hass, panel, delay=30)
    panel.set("triggered")
    await hass.async_block_till_done()
    [entry] = _alarm_entries(setup_entry)
    assert entry["status"] == STATUS_TRIGGERED
    assert entry["icon"] == "mdi:alarm-light"
    assert entry["message"].startswith("Alarm triggered at")
    assert _pushes(phones, entry["id"])[-1]["message"] == "clear_notification"

    await _start(hass, panel, delay=30)
    panel.set("armed_away")
    await hass.async_block_till_done()
    second, first = _alarm_entries(setup_entry)
    assert first["status"] == STATUS_TRIGGERED
    assert second["status"] == STATUS_ENDED
    assert second["message"].startswith("Alarm delay ended at")


async def test_unavailable_panel_keeps_the_delay(
    hass: HomeAssistant, panel: FakePanel, setup_entry
) -> None:
    """A panel that is briefly unavailable does not end the delay."""
    await _start(hass, panel, delay=30)
    panel.set("unavailable")
    await hass.async_block_till_done()
    [entry] = _alarm_entries(setup_entry)
    assert entry["status"] == ""


async def test_running_delay_is_not_deleted(
    hass: HomeAssistant, panel: FakePanel, setup_entry
) -> None:
    """The entry of a running delay stays: the card cancels with it."""
    history = setup_entry.runtime_data.history
    history.async_add(new_entry(time=history.unique_time(), title="a", message=""))
    await _start(hass, panel, delay=30)
    [alarm] = _alarm_entries(setup_entry)
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN, "delete", {"time": alarm["time"]}, blocking=True
        )
    assert err.value.translation_key == "alarm_running"
    await hass.services.async_call(DOMAIN, "delete", {"all": True}, blocking=True)
    assert [e["id"] for e in history.entries] == [alarm["id"]]

    # Once it has ended, it can be deleted like any other entry
    panel.set("disarmed")
    await hass.async_block_till_done()
    await hass.services.async_call(
        DOMAIN, "delete", {"time": alarm["time"]}, blocking=True
    )
    assert history.entries == []


async def test_changed_delay_updates_quietly(
    hass: HomeAssistant, panel: FakePanel, setup_entry, phones
) -> None:
    """A shorter delay (Alarmo, another sensor) moves the alarm time quietly."""
    await _start(hass, panel, delay=30)
    [entry] = _alarm_entries(setup_entry)
    # Other attribute changes keep the time
    panel.set("pending", delay=30, open_sensors={"binary_sensor.door": "on"})
    await hass.async_block_till_done()
    assert len(_pushes(phones, entry["id"])) == 1

    panel.set("pending", delay=10)
    await hass.async_block_till_done()
    state = hass.states.get(PANEL)
    [entry] = _alarm_entries(setup_entry)
    until = dt_util.parse_datetime(entry["open_until"])
    assert abs(until - (state.last_updated + timedelta(seconds=10))) < timedelta(
        seconds=1
    )
    update = _pushes(phones, entry["id"])[-1]["data"]
    assert update["alert_once"] is True
    assert update["push"] == {"interruption-level": "passive"}
    assert update["when"] == int(until.timestamp())


async def test_delay_from_options(
    hass: HomeAssistant, panel: FakePanel, options: dict[str, Any], phones
) -> None:
    """Panels without a delay attribute use the option; live update is sent."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        options={
            **options,
            CONF_ALARM_DELAY: 45,
            CONF_ALARM_CODE: "",
            CONF_ALARM_LIVE_UPDATE: True,
            CONF_ALARM_RECIPIENTS: [phones.add("Phone C")],
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await _start(hass, panel, code_format="number")
    state = hass.states.get(PANEL)

    [alarm] = _alarm_entries(entry)
    until = dt_util.parse_datetime(alarm["open_until"])
    assert abs(until - (state.last_changed + timedelta(seconds=45))) < timedelta(
        seconds=1
    )
    # No code stored and the panel needs one: the card asks for it
    assert alarm["code_needed"] is True
    [push] = _pushes(phones, alarm["id"])
    assert push["data"]["live_update"] is True
    assert push["data"]["color"] == "#db4437"
    assert phones.sent_to() == ["mobile_app_phone_c"]

    # Without a code nothing is sent to the panel but the entity
    await hass.services.async_call(
        DOMAIN, "cancel_alarm", {"id": alarm["id"]}, blocking=True
    )
    assert panel.calls[-1].data == {"entity_id": [PANEL]} or panel.calls[-1].data == {
        "entity_id": PANEL
    }


async def test_reload_resumes_the_delay(
    hass: HomeAssistant, panel: FakePanel, setup_entry, phones
) -> None:
    """After a reload during the delay the same entry goes on, without a push."""
    await _start(hass, panel, delay=30)
    [entry] = _alarm_entries(setup_entry)
    assert await hass.config_entries.async_reload(setup_entry.entry_id)
    await hass.async_block_till_done()

    [resumed] = _alarm_entries(setup_entry)
    assert resumed["id"] == entry["id"]
    assert len(_pushes(phones, entry["id"])) == 1
    assert setup_entry.runtime_data.alarm.running_ids == [entry["id"]]
    panel.set("disarmed", changed_by="Keypad")
    await hass.async_block_till_done()
    [entry] = _alarm_entries(setup_entry)
    assert entry["status"] == STATUS_DISARMED
    assert entry["status_by"] == "Keypad"


async def test_delay_over_during_restart(
    hass: HomeAssistant, panel: FakePanel, options: dict[str, Any]
) -> None:
    """Entries of delays that ended while Home Assistant was down are closed."""
    entry = MockConfigEntry(domain=DOMAIN, data={}, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    history = entry.runtime_data.history
    for n, panel_id in enumerate((PANEL, "alarm_control_panel.gone", PANEL)):
        history.async_add(
            new_entry(
                time=history.unique_time(),
                title="Old",
                message="",
                notification_id=f"alarm_old_{n}",
                open_until=dt_util.now().isoformat(),
                kind=KIND_ALARM,
                entity_id=panel_id,
            )
        )
    panel.set("triggered")
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    status = {e["id"]: e["status"] for e in _alarm_entries(entry)}
    # The newest entry of the panel takes its state, older and foreign ones end
    assert status == {
        "alarm_old_2": STATUS_TRIGGERED,
        "alarm_old_1": STATUS_ENDED,
        "alarm_old_0": STATUS_ENDED,
    }


async def test_resume_with_new_delay_and_broken_entry(
    hass: HomeAssistant, panel: FakePanel, options: dict[str, Any], phones
) -> None:
    """A panel that starts its delay anew moves the time; broken entries restart."""
    entry = MockConfigEntry(domain=DOMAIN, data={}, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    history = entry.runtime_data.history
    history.async_add(
        new_entry(
            time=history.unique_time(),
            title="Old",
            message="",
            notification_id="alarm_old",
            open_until=(dt_util.now() - timedelta(minutes=5)).isoformat(),
            kind=KIND_ALARM,
            entity_id=PANEL,
        )
    )
    # Home Assistant down while the panel starts its delay
    assert await hass.config_entries.async_unload(entry.entry_id)
    panel.set("pending", delay=20)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    [resumed] = _alarm_entries(entry)
    until = dt_util.parse_datetime(resumed["open_until"])
    assert until > dt_util.now()
    assert len(_pushes(phones, "alarm_old")) == 1

    # An entry without a readable end is closed and a new delay starts
    entry.runtime_data.history.async_update(
        lambda e: e["id"] == "alarm_old", {"open_until": ""}
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    new, old = _alarm_entries(entry)
    assert old["status"] == STATUS_ENDED
    assert new["status"] == ""
    assert new["id"] != "alarm_old"


async def test_no_recipient_logs(
    hass: HomeAssistant, panel: FakePanel, options: dict[str, Any], caplog
) -> None:
    """Without any recipient the entry is still recorded."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        options={**options, "default_recipients": [], "system_recipients": []},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await _start(hass, panel, delay=30)
    panel.set("disarmed")
    await hass.async_block_till_done()
    assert "No recipient for the alarm delay" in caplog.text
    [alarm] = _alarm_entries(entry)
    assert alarm["status"] == STATUS_DISARMED
    assert alarm["status_by"] == ""
    assert alarm["message"].startswith("Disarmed at")


async def test_alarm_entries_are_not_confirmable(
    hass: HomeAssistant, panel: FakePanel, setup_entry
) -> None:
    """Confirming takes no alarm delay id."""
    await _start(hass, panel, delay=30)
    [entry] = _alarm_entries(setup_entry)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "confirm", {"id": entry["id"]}, blocking=True
        )


async def test_german_texts(
    hass: HomeAssistant, panel: FakePanel, setup_entry, phones
) -> None:
    """Push and entry follow the language of Home Assistant."""
    hass.config.language = "de"
    await _start(hass, panel, delay=30)
    [entry] = _alarm_entries(setup_entry)
    assert entry["title"] == "Alarm wird gleich ausgelöst"
    assert entry["message"].startswith(f"{NAME}: Alarm um ")
    assert entry["message"].endswith(", falls nicht abgebrochen.")
    [push] = _pushes(phones, entry["id"])
    assert push["data"]["actions"][0]["title"] == "Alarm abbrechen"


async def test_maintenance_mode_sends_alarm_delay_to_system_recipients(
    hass: HomeAssistant, panel: FakePanel, setup_entry, phones
) -> None:
    """In maintenance mode the alarm delay only reaches the system phone."""
    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": "switch.notification_hub_maintenance_mode"},
        blocking=True,
    )
    await _start(hass, panel, delay=30)
    panel.set("disarmed")
    await hass.async_block_till_done()
    assert set(phones.sent_to()) == {"mobile_app_admin_phone"}


async def test_maintenance_mode_restored_before_a_running_delay(
    hass: HomeAssistant, panel: FakePanel, options: dict[str, Any], phones
) -> None:
    """A delay running at start already sees the maintenance mode."""
    ends_at = (dt_util.utcnow() + timedelta(minutes=30)).isoformat()
    mock_restore_cache(
        hass,
        [State("switch.notification_hub_maintenance_mode", "on", {"ends_at": ends_at})],
    )
    panel.set("pending", delay=30)
    entry = MockConfigEntry(domain=DOMAIN, data={}, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.alarm.running_ids
    assert set(phones.sent_to()) == {"mobile_app_admin_phone"}
