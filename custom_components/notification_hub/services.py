"""Actions of the Notification Hub integration."""

from __future__ import annotations

import re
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
    ATTR_CODE,
    ATTR_ICON,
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
    E_ID,
    PRIORITIES,
    PRIORITY_NORMAL,
    SERVICE_CANCEL_ALARM,
    SERVICE_CONFIRM,
    SERVICE_DELETE,
    SERVICE_SEND,
    SOURCE_ACTION,
    SOURCE_CARD,
)
from .hub import SendRequest
from .store import is_unconfirmed

if TYPE_CHECKING:
    from .hub import NotificationHub

SEND_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_TITLE): cv.string,
        vol.Required(ATTR_MESSAGE): cv.string,
        # Checked in the action itself, so a wrong icon gets a translated
        # message instead of a schema error
        vol.Optional(ATTR_ICON): vol.Any(None, cv.string),
        vol.Optional(ATTR_RECIPIENTS, default=list): vol.All(
            cv.ensure_list, [cv.string]
        ),
        vol.Optional(ATTR_CAMERA): vol.Any(None, "", cv.entity_domain("camera")),
        # The editor always sets it (on by default); a call without it, e.g.
        # from YAML, records no clip
        vol.Optional(ATTR_VIDEO, default=False): cv.boolean,
        vol.Optional(ATTR_PRIORITY, default=PRIORITY_NORMAL): vol.In(PRIORITIES),
        vol.Optional(ATTR_SYSTEM, default=False): cv.boolean,
        vol.Optional(ATTR_INTERVAL, default=DEFAULT_INTERVAL): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=30)
        ),
        vol.Optional(ATTR_MAX_REPEATS, default=DEFAULT_MAX_REPEATS): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=50)
        ),
        vol.Optional(ATTR_STORE, default=True): cv.boolean,
    }
)

CONFIRM_SCHEMA = vol.Schema({vol.Required(ATTR_ID): cv.string})

CANCEL_ALARM_SCHEMA = vol.Schema(
    {vol.Required(ATTR_ID): cv.string, vol.Optional(ATTR_CODE): cv.string}
)

DELETE_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_TIME): cv.string,
        vol.Optional(ATTR_ALL, default=False): cv.boolean,
    }
)


# Only Material Design Icons: the companion apps know all of them, icons of
# other sets are not shown in pushes
_MDI_ICON = re.compile(r"mdi:[a-z0-9]+(-[a-z0-9]+)*")


def _mdi_icon(icon: str | None) -> str:
    """Return the icon, or raise a readable error if it is no mdi icon."""
    icon = (icon or "").strip()
    if icon and not _MDI_ICON.fullmatch(icon):
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="invalid_icon",
            translation_placeholders={"icon": icon},
        )
    return icon


def _get_hub(hass: HomeAssistant) -> NotificationHub:
    """Return the hub of the loaded config entry."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="not_loaded"
        )
    return entries[0].runtime_data


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions of the integration."""

    async def async_send(call: ServiceCall) -> ServiceResponse:
        hub = _get_hub(hass)
        data = call.data
        request = SendRequest(
            title=data[ATTR_TITLE],
            message=data[ATTR_MESSAGE],
            icon=_mdi_icon(data.get(ATTR_ICON)),
            recipients=[r for r in data[ATTR_RECIPIENTS] if r],
            priority=data[ATTR_PRIORITY],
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
        notification_id = call.data[ATTR_ID].strip()
        user_id = call.context.user_id
        if not hub.critical.async_confirm(
            notification_id,
            source=SOURCE_CARD if user_id else SOURCE_ACTION,
            user_id=user_id,
        ):
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_id",
                translation_placeholders={"id": notification_id},
            )

    async def async_cancel_alarm(call: ServiceCall) -> None:
        # Allowed for every user, like the cancel button in the push; the
        # disarm action checks the user's permissions on the alarm panel.
        hub = _get_hub(hass)
        by = ""
        if user_id := call.context.user_id:
            user = await hass.auth.async_get_user(user_id)
            by = user.name if user and user.name else ""
        await hub.alarm.async_cancel(
            call.data[ATTR_ID].strip(),
            code=(call.data.get(ATTR_CODE) or "").strip() or None,
            by=by,
            context=call.context,
        )

    async def async_delete(call: ServiceCall) -> None:
        hub = _get_hub(hass)
        if hub.entry.options.get(CONF_DELETE_ADMIN_ONLY, True) and (
            user_id := call.context.user_id
        ):
            user = await hass.auth.async_get_user(user_id)
            if user is None or not user.is_admin:
                raise Unauthorized(context=call.context)

        # Running alarm delays stay: their entry is how the card cancels them.
        # Critical notifications stay until somebody has confirmed them.
        running = set(hub.alarm.running_ids)
        if call.data[ATTR_ALL]:
            hub.history.async_remove_matching(
                lambda e: e[E_ID] not in running and not is_unconfirmed(e)
            )
        elif time := call.data.get(ATTR_TIME):
            entry = hub.history.get(time)
            if entry is not None and entry[E_ID] and entry[E_ID] in running:
                raise ServiceValidationError(
                    translation_domain=DOMAIN, translation_key="alarm_running"
                )
            if entry is not None and is_unconfirmed(entry):
                raise ServiceValidationError(
                    translation_domain=DOMAIN, translation_key="critical_unconfirmed"
                )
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
    hass.services.async_register(
        DOMAIN, SERVICE_CANCEL_ALARM, async_cancel_alarm, schema=CANCEL_ALARM_SCHEMA
    )
