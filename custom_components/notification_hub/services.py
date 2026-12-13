"""Actions of the Notification Hub integration."""

from __future__ import annotations

from typing import TYPE_CHECKING

import voluptuous as vol

from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError, Unauthorized
from homeassistant.helpers import config_validation as cv

from .const import (
    ATTR_ALL,
    ATTR_CAMERA,
    ATTR_CRITICAL_LEGACY,
    ATTR_ID,
    ATTR_INTERVAL,
    ATTR_MAX_REPEATS,
    ATTR_MESSAGE,
    ATTR_PRIORITY,
    ATTR_RECIPIENTS,
    ATTR_STORE,
    ATTR_SYSTEM,
    ATTR_TIME,
    ATTR_TITLE,
    ATTR_VIDEO,
    CONF_DELETE_ADMIN_ONLY,
    DEFAULT_INTERVAL,
    DEFAULT_MAX_REPEATS,
    DOMAIN,
    PRIORITIES,
    PRIORITY_CRITICAL,
    PRIORITY_NORMAL,
    SERVICE_CONFIRM,
    SERVICE_DELETE,
    SOURCE_ACTION,
    SOURCE_CARD,
    SERVICE_SEND,
)
from .hub import SendRequest

if TYPE_CHECKING:
    from .hub import NotificationHub

SEND_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_TITLE): cv.string,
        vol.Required(ATTR_MESSAGE): cv.string,
        vol.Optional(ATTR_RECIPIENTS, default=list): vol.All(
            cv.ensure_list, [cv.string]
        ),
        vol.Optional(ATTR_CAMERA): vol.Any(None, "", cv.entity_domain("camera")),
        vol.Optional(ATTR_VIDEO, default=False): cv.boolean,
        # No default here: an old call with only ``kritisch: true`` must still
        # end up as a critical message.
        vol.Optional(ATTR_PRIORITY): vol.In(PRIORITIES),
        vol.Optional(ATTR_SYSTEM, default=False): cv.boolean,
        vol.Optional(ATTR_INTERVAL, default=DEFAULT_INTERVAL): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=30)
        ),
        vol.Optional(ATTR_MAX_REPEATS, default=DEFAULT_MAX_REPEATS): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=50)
        ),
        vol.Optional(ATTR_STORE, default=True): cv.boolean,
        vol.Optional(ATTR_CRITICAL_LEGACY): cv.boolean,
    }
)

CONFIRM_SCHEMA = vol.Schema({vol.Required(ATTR_ID): cv.string})

DELETE_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_TIME): cv.string,
        vol.Optional(ATTR_ALL, default=False): cv.boolean,
    }
)


def _get_hub(hass: HomeAssistant) -> NotificationHub:
    """Return the hub of the loaded config entry."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="not_loaded"
        )
    return entries[0].runtime_data


def _priority(data: dict) -> str:
    if priority := data.get(ATTR_PRIORITY):
        return priority
    if data.get(ATTR_CRITICAL_LEGACY):
        return PRIORITY_CRITICAL
    return PRIORITY_NORMAL


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions of the integration."""

    async def async_send(call: ServiceCall) -> ServiceResponse:
        hub = _get_hub(hass)
        data = call.data
        request = SendRequest(
            title=data[ATTR_TITLE],
            message=data[ATTR_MESSAGE],
            recipients=[r for r in data[ATTR_RECIPIENTS] if r],
            priority=_priority(data),
            system=data[ATTR_SYSTEM],
            store=data[ATTR_STORE],
            camera=data.get(ATTR_CAMERA) or None,
            video=data[ATTR_VIDEO],
            interval_minutes=data[ATTR_INTERVAL],
            max_repeats=data[ATTR_MAX_REPEATS],
        )
        return await hub.async_send(request)

    async def async_confirm(call: ServiceCall) -> None:
        # Allowed for every user, like the confirm button in the push.
        hub = _get_hub(hass)
        kennung = call.data[ATTR_ID].strip()
        user_id = call.context.user_id
        if not hub.critical.async_confirm(
            kennung,
            source=SOURCE_CARD if user_id else SOURCE_ACTION,
            user_id=user_id,
        ):
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_id",
                translation_placeholders={"kennung": kennung},
            )

    async def async_delete(call: ServiceCall) -> None:
        hub = _get_hub(hass)
        if hub.entry.options.get(CONF_DELETE_ADMIN_ONLY, True) and (
            user_id := call.context.user_id
        ):
            user = await hass.auth.async_get_user(user_id)
            if user is None or not user.is_admin:
                raise Unauthorized(context=call.context)

        if call.data[ATTR_ALL]:
            hub.history.async_clear()
        elif time := call.data.get(ATTR_TIME):
            hub.history.async_remove(time)
        else:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="delete_nothing"
            )

    hass.services.async_register(
        DOMAIN,
        SERVICE_SEND,
        async_send,
        schema=SEND_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_CONFIRM, async_confirm, schema=CONFIRM_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_DELETE, async_delete, schema=DELETE_SCHEMA
    )
