"""Tests for the config and options flow."""

from __future__ import annotations

from typing import Any

import pytest

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.notification_hub.const import (
    CONF_ALARM_CODE,
    CONF_ALARM_DELAY,
    CONF_ALARM_LIVE_UPDATE,
    CONF_ALARM_PANELS,
    CONF_ALARM_RECIPIENTS,
    CONF_ALARM_SECTION,
    CONF_DEFAULT_RECIPIENTS,
    CONF_EXTERNAL_URL,
    CONF_MAX_ENTRIES,
    CONF_SYSTEM_RECIPIENTS,
    CONF_TAP_URL,
    DOMAIN,
)

ALARM_KEYS = (
    CONF_ALARM_PANELS,
    CONF_ALARM_RECIPIENTS,
    CONF_ALARM_CODE,
    CONF_ALARM_DELAY,
    CONF_ALARM_LIVE_UPDATE,
)


def form(options: dict[str, Any], **changes: Any) -> dict[str, Any]:
    """Return options as the form sends them: alarm options in their section."""
    values = {**options, **changes}
    alarm = {k: values.pop(k) for k in ALARM_KEYS if k in values}
    # Like the frontend: empty optional fields are left out
    alarm = {k: v for k, v in alarm.items() if v is not None}
    return {**values, CONF_ALARM_SECTION: alarm}


async def test_user_flow_creates_entry(hass: HomeAssistant, phones) -> None:
    """The user step stores the settings as options."""
    phone = phones.add("Phone A")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_DEFAULT_RECIPIENTS: [phone],
            CONF_SYSTEM_RECIPIENTS: [phone],
            CONF_TAP_URL: " /dashboard-x/messages ",
            CONF_EXTERNAL_URL: "https://example.org/",
            CONF_MAX_ENTRIES: 20.0,
        },
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    assert entry.data == {}
    assert entry.options[CONF_DEFAULT_RECIPIENTS] == [phone]
    assert entry.options[CONF_TAP_URL] == "/dashboard-x/messages"
    assert entry.options[CONF_EXTERNAL_URL] == "https://example.org"
    assert entry.options[CONF_MAX_ENTRIES] == 20
    # Without the alarm section its defaults are stored
    assert entry.options[CONF_ALARM_PANELS] == []
    assert entry.options[CONF_ALARM_DELAY] is None
    assert CONF_ALARM_SECTION not in entry.options


async def test_alarm_section_is_stored_flat(
    hass: HomeAssistant, setup_entry, phones
) -> None:
    """The alarm section is stored on the top level, the code without spaces."""
    phone = phones.add("Phone B")
    result = await hass.config_entries.options.async_init(setup_entry.entry_id)
    schema = result["data_schema"].schema
    assert CONF_ALARM_SECTION in schema
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        form(
            setup_entry.options,
            alarm_panels=["alarm_control_panel.home"],
            alarm_recipients=[phone],
            alarm_code=" 1234 ",
            alarm_delay=45.0,
            alarm_live_update=True,
        ),
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert setup_entry.options[CONF_ALARM_PANELS] == ["alarm_control_panel.home"]
    assert setup_entry.options[CONF_ALARM_RECIPIENTS] == [phone]
    assert setup_entry.options[CONF_ALARM_CODE] == "1234"
    assert setup_entry.options[CONF_ALARM_DELAY] == 45
    assert setup_entry.options[CONF_ALARM_LIVE_UPDATE] is True
    assert CONF_ALARM_SECTION not in setup_entry.options


async def test_single_instance(hass: HomeAssistant, setup_entry) -> None:
    """Only one instance can be set up."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_options_flow(hass: HomeAssistant, setup_entry) -> None:
    """Options can be changed and the entry is reloaded."""
    result = await hass.config_entries.options.async_init(setup_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], form(setup_entry.options, max_entries=5)
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert setup_entry.options[CONF_MAX_ENTRIES] == 5
    assert setup_entry.runtime_data.history.max_entries == 5


@pytest.mark.parametrize("url", ["ha.example.org", "ftp://ha.example.org", "https://"])
async def test_invalid_external_url(hass: HomeAssistant, setup_entry, url: str) -> None:
    """The external URL must be a full http(s) address."""
    result = await hass.config_entries.options.async_init(setup_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], form(setup_entry.options, external_url=url)
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_EXTERNAL_URL: "invalid_url"}

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        form(setup_entry.options, external_url="http://192.0.2.10:8123/"),
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert setup_entry.options[CONF_EXTERNAL_URL] == "http://192.0.2.10:8123"


async def test_invalid_url_in_user_step(hass: HomeAssistant) -> None:
    """The first setup checks the URL as well."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_EXTERNAL_URL: "example.org"}
    )
    assert result["errors"] == {CONF_EXTERNAL_URL: "invalid_url"}


async def test_migrate_media_days_to_retention(hass: HomeAssistant) -> None:
    """Options of 1.0/1.1 are moved to the new names on update."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        minor_version=1,
        options={"media_days": 14, "legacy_card_name": False, CONF_MAX_ENTRIES: 50},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.minor_version == 2
    assert entry.options == {"retention_days": 14, CONF_MAX_ENTRIES: 50}


async def test_alarm_delay_can_be_left_empty(hass: HomeAssistant, setup_entry) -> None:
    """The entry delay is optional: a cleared field stores no value."""
    options = form(setup_entry.options, alarm_delay=20.0)
    result = await hass.config_entries.options.async_init(setup_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], options
    )
    await hass.async_block_till_done()
    assert setup_entry.options[CONF_ALARM_DELAY] == 20

    del options[CONF_ALARM_SECTION][CONF_ALARM_DELAY]
    result = await hass.config_entries.options.async_init(setup_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], options
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert setup_entry.options[CONF_ALARM_DELAY] is None
