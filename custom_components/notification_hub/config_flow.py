"""Config and options flow for Notification Hub."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector

from .const import (
    CONF_ALARM_CODE,
    CONF_ALARM_DELAY,
    CONF_ALARM_LIVE_UPDATE,
    CONF_ALARM_PANELS,
    CONF_ALARM_RECIPIENTS,
    CONF_ALARM_SECTION,
    CONF_ALARM_STATUS,
    CONF_CLIP_DURATION,
    CONF_CLIP_LOOKBACK,
    CONF_DEFAULT_RECIPIENTS,
    CONF_DELETE_ADMIN_ONLY,
    CONF_EXTERNAL_URL,
    CONF_INCLUDE_IN_BACKUP,
    CONF_MAX_ENTRIES,
    CONF_RETENTION_DAYS,
    CONF_SYSTEM_RECIPIENTS,
    CONF_TAP_URL,
    DEFAULT_CLIP_DURATION,
    DEFAULT_CLIP_LOOKBACK,
    DEFAULT_MAX_ENTRIES,
    DEFAULT_RETENTION_DAYS,
    DOMAIN,
)

DEFAULT_OPTIONS: dict[str, Any] = {
    CONF_DEFAULT_RECIPIENTS: [],
    CONF_SYSTEM_RECIPIENTS: [],
    CONF_TAP_URL: "",
    CONF_EXTERNAL_URL: "",
    CONF_MAX_ENTRIES: DEFAULT_MAX_ENTRIES,
    CONF_RETENTION_DAYS: DEFAULT_RETENTION_DAYS,
    CONF_CLIP_DURATION: DEFAULT_CLIP_DURATION,
    CONF_CLIP_LOOKBACK: DEFAULT_CLIP_LOOKBACK,
    CONF_DELETE_ADMIN_ONLY: True,
    CONF_INCLUDE_IN_BACKUP: True,
    CONF_ALARM_PANELS: [],
    CONF_ALARM_RECIPIENTS: [],
    CONF_ALARM_CODE: "",
    # Empty: the delay the panel reports, else DEFAULT_ALARM_DELAY
    CONF_ALARM_DELAY: None,
    CONF_ALARM_LIVE_UPDATE: False,
    CONF_ALARM_STATUS: True,
}

_DEVICES = selector.DeviceSelector(
    selector.DeviceSelectorConfig(
        multiple=True,
        filter=[selector.DeviceFilterSelectorConfig(integration="mobile_app")],
    )
)


def _number(minimum: int, maximum: int, unit: str) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=minimum,
            max=maximum,
            step=1,
            mode=selector.NumberSelectorMode.BOX,
            unit_of_measurement=unit,
        )
    )


def _flatten(values: dict[str, Any]) -> dict[str, Any]:
    """Return form input with the values of the alarm section on the top level."""
    flat = dict(values)
    flat.update(flat.pop(CONF_ALARM_SECTION, None) or {})
    return flat


def _alarm_section(v: dict[str, Any]) -> section:
    """Return the alarm section, collapsed while no alarm panel is chosen."""
    return section(
        vol.Schema(
            {
                vol.Optional(
                    CONF_ALARM_PANELS, default=v[CONF_ALARM_PANELS]
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(
                        domain="alarm_control_panel", multiple=True
                    )
                ),
                vol.Optional(
                    CONF_ALARM_RECIPIENTS, default=v[CONF_ALARM_RECIPIENTS]
                ): _DEVICES,
                vol.Optional(
                    CONF_ALARM_CODE, description={"suggested_value": v[CONF_ALARM_CODE]}
                ): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                ),
                vol.Optional(
                    CONF_ALARM_DELAY,
                    description={"suggested_value": v[CONF_ALARM_DELAY]},
                ): _number(1, 600, "s"),
                vol.Required(
                    CONF_ALARM_LIVE_UPDATE, default=v[CONF_ALARM_LIVE_UPDATE]
                ): selector.BooleanSelector(),
                vol.Required(
                    CONF_ALARM_STATUS, default=v[CONF_ALARM_STATUS]
                ): selector.BooleanSelector(),
            }
        ),
        {"collapsed": not v[CONF_ALARM_PANELS]},
    )


def _schema(values: dict[str, Any]) -> vol.Schema:
    """Return the settings form, pre-filled with the given values."""
    v = {**DEFAULT_OPTIONS, **_flatten(values)}
    return vol.Schema(
        {
            vol.Optional(
                CONF_DEFAULT_RECIPIENTS, default=v[CONF_DEFAULT_RECIPIENTS]
            ): _DEVICES,
            vol.Optional(
                CONF_SYSTEM_RECIPIENTS, default=v[CONF_SYSTEM_RECIPIENTS]
            ): _DEVICES,
            vol.Optional(
                CONF_TAP_URL, description={"suggested_value": v[CONF_TAP_URL]}
            ): selector.TextSelector(),
            vol.Optional(
                CONF_EXTERNAL_URL, description={"suggested_value": v[CONF_EXTERNAL_URL]}
            ): selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.URL)
            ),
            vol.Required(CONF_MAX_ENTRIES, default=v[CONF_MAX_ENTRIES]): _number(
                1, 500, ""
            ),
            vol.Required(CONF_RETENTION_DAYS, default=v[CONF_RETENTION_DAYS]): _number(
                1, 365, "d"
            ),
            vol.Required(CONF_CLIP_DURATION, default=v[CONF_CLIP_DURATION]): _number(
                1, 120, "s"
            ),
            vol.Required(CONF_CLIP_LOOKBACK, default=v[CONF_CLIP_LOOKBACK]): _number(
                0, 30, "s"
            ),
            vol.Required(
                CONF_DELETE_ADMIN_ONLY, default=v[CONF_DELETE_ADMIN_ONLY]
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_INCLUDE_IN_BACKUP, default=v[CONF_INCLUDE_IN_BACKUP]
            ): selector.BooleanSelector(),
            # No default here: the frontend would show it instead of the values
            # of the fields inside, and could not save required fields
            vol.Required(CONF_ALARM_SECTION): _alarm_section(v),
        }
    )


def _clean(user_input: dict[str, Any]) -> dict[str, Any]:
    """Normalize form input into stored options."""
    options = {**DEFAULT_OPTIONS, **_flatten(user_input)}
    for key in (
        CONF_MAX_ENTRIES,
        CONF_RETENTION_DAYS,
        CONF_CLIP_DURATION,
        CONF_CLIP_LOOKBACK,
    ):
        options[key] = int(options[key])
    if options.get(CONF_ALARM_DELAY) is not None:
        options[CONF_ALARM_DELAY] = int(options[CONF_ALARM_DELAY])
    options[CONF_TAP_URL] = (options.get(CONF_TAP_URL) or "").strip()
    options[CONF_EXTERNAL_URL] = (
        (options.get(CONF_EXTERNAL_URL) or "").strip().rstrip("/")
    )
    options[CONF_ALARM_CODE] = (options.get(CONF_ALARM_CODE) or "").strip()
    return options


def _errors(options: dict[str, Any]) -> dict[str, str]:
    """Return form errors for the normalized options."""
    errors: dict[str, str] = {}
    url = options[CONF_EXTERNAL_URL]
    if url:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            errors[CONF_EXTERNAL_URL] = "invalid_url"
    return errors


class NotificationHubConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up Notification Hub from the UI."""

    VERSION = 1
    MINOR_VERSION = 2

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the settings."""
        errors: dict[str, str] = {}
        if user_input is not None:
            options = _clean(user_input)
            if not (errors := _errors(options)):
                return self.async_create_entry(
                    title="Notification Hub", data={}, options=options
                )
        return self.async_show_form(
            step_id="user", data_schema=_schema(user_input or {}), errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> NotificationHubOptionsFlow:
        """Return the options flow."""
        return NotificationHubOptionsFlow()


class NotificationHubOptionsFlow(OptionsFlowWithReload):
    """Change the settings."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the settings form."""
        errors: dict[str, str] = {}
        if user_input is not None:
            options = _clean(user_input)
            if not (errors := _errors(options)):
                return self.async_create_entry(data=options)
        return self.async_show_form(
            step_id="init",
            data_schema=_schema(user_input or dict(self.config_entry.options)),
            errors=errors,
        )
