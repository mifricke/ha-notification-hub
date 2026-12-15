"""Tests for the diagnostics."""

from __future__ import annotations

from homeassistant.core import HomeAssistant

from custom_components.notification_hub.const import CONF_EXTERNAL_URL, DOMAIN
from custom_components.notification_hub.diagnostics import (
    async_get_config_entry_diagnostics,
)


async def test_diagnostics_hide_private_data(
    hass: HomeAssistant, phones, setup_entry
) -> None:
    """Diagnostics show counts and settings, but no texts or addresses."""
    hass.config_entries.async_update_entry(
        setup_entry,
        options={
            **setup_entry.options,
            CONF_EXTERNAL_URL: "https://ha.example.org",
            "alarm_code": "secret-code-4711",
            "alarm_panels": ["alarm_control_panel.home"],
        },
    )
    await hass.async_block_till_done()
    entry = hass.config_entries.async_get_entry(setup_entry.entry_id)
    await hass.services.async_call(
        DOMAIN,
        "send",
        {"title": "Secret title", "message": "Secret text", "priority": "urgent"},
        blocking=True,
    )

    result = await async_get_config_entry_diagnostics(hass, entry)
    text = str(result)
    for private in ("Secret", "example.org", "dashboard-test", "Phone", "4711", "home"):
        assert private not in text
    assert result["options"][CONF_EXTERNAL_URL] == "**REDACTED**"
    assert result["options"]["default_recipients"] == 1
    assert result["recipients"] == {"default": 1, "system": 1}
    assert result["history"]["entries"] == 1
    assert result["history"]["by_priority"] == {"urgent": 1}
    assert result["open_critical"] == 0
    assert result["options"]["alarm_code"] == "**REDACTED**"
    assert result["options"]["alarm_panels"] == 1
    assert result["running_alarm_delays"] == 0
    assert result["do_not_disturb"] is False
    assert result["privacy_mode"] is False
