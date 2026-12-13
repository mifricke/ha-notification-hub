"""Constants for the Notification Hub integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "notification_hub"

# Storage
STORAGE_KEY: Final = f"{DOMAIN}.history"
STORAGE_VERSION: Final = 1
STORAGE_KEY_CRITICAL: Final = f"{DOMAIN}.critical"

# Options (config entry options)
CONF_DEFAULT_RECIPIENTS: Final = "default_recipients"
CONF_SYSTEM_RECIPIENTS: Final = "system_recipients"
CONF_TAP_URL: Final = "tap_url"
CONF_EXTERNAL_URL: Final = "external_url"
CONF_MAX_ENTRIES: Final = "max_entries"
CONF_MEDIA_DAYS: Final = "media_days"
CONF_CLIP_DURATION: Final = "clip_duration"
CONF_CLIP_LOOKBACK: Final = "clip_lookback"
CONF_DELETE_ADMIN_ONLY: Final = "delete_admin_only"
CONF_LEGACY_CARD_NAME: Final = "legacy_card_name"

DEFAULT_MAX_ENTRIES: Final = 50
DEFAULT_MEDIA_DAYS: Final = 30
DEFAULT_CLIP_DURATION: Final = 10
DEFAULT_CLIP_LOOKBACK: Final = 5

# Services (action names and field names are part of the public contract and
# mirror the original script, so existing automations can switch over easily)
SERVICE_SEND: Final = "senden"
SERVICE_CONFIRM: Final = "bestaetigen"
SERVICE_DELETE: Final = "loeschen"

ATTR_TITLE: Final = "titel"
ATTR_MESSAGE: Final = "nachricht"
ATTR_RECIPIENTS: Final = "empfaenger"
ATTR_CAMERA: Final = "kamera"
ATTR_VIDEO: Final = "video"
ATTR_PRIORITY: Final = "prioritaet"
ATTR_SYSTEM: Final = "systemnachricht"
ATTR_INTERVAL: Final = "abstand_minuten"
ATTR_MAX_REPEATS: Final = "max_wiederholungen"
ATTR_STORE: Final = "im_verlauf"
ATTR_CRITICAL_LEGACY: Final = "kritisch"
ATTR_ID: Final = "kennung"
ATTR_TIME: Final = "zeit"
ATTR_ALL: Final = "alle"

DEFAULT_INTERVAL: Final = 2
DEFAULT_MAX_REPEATS: Final = 10

# Priorities
PRIORITY_QUIET: Final = "leise"
PRIORITY_NORMAL: Final = "normal"
PRIORITY_URGENT: Final = "dringend"
PRIORITY_CRITICAL: Final = "kritisch"
PRIORITIES: Final = [PRIORITY_QUIET, PRIORITY_NORMAL, PRIORITY_URGENT, PRIORITY_CRITICAL]

# Events
MOBILE_APP_ACTION_EVENT: Final = "mobile_app_notification_action"
EVENT_CONFIRMED: Final = f"{DOMAIN}_bestaetigt"
EVENT_UNCONFIRMED: Final = f"{DOMAIN}_unbestaetigt"

# Sources of a confirmation (field ``quelle`` of the confirmed event)
SOURCE_APP: Final = "app"
SOURCE_CARD: Final = "karte"
SOURCE_ACTION: Final = "aktion"

# Action identifier prefix of the "confirm" button in critical pushes
CONFIRM_ACTION_PREFIX: Final = "BESTAETIGT_"

# History entry fields (kept identical to the original template sensor so the
# card works unchanged)
E_TIME: Final = "zeit"
E_TITLE: Final = "titel"
E_TEXT: Final = "text"
E_IMAGE: Final = "bild"
E_VIDEO: Final = "video"
E_CAMERA: Final = "kamera"
E_CRITICAL: Final = "kritisch"
E_SYSTEM: Final = "system"
E_PRIORITY: Final = "prioritaet"
E_ID: Final = "kennung"
E_OPEN_UNTIL: Final = "offen_bis"
E_STATUS: Final = "status"
E_STATUS_TIME: Final = "status_zeit"

STATUS_CONFIRMED: Final = "bestaetigt"

# Frontend
FRONTEND_URL_BASE: Final = f"/{DOMAIN}/frontend"
CARD_FILENAME: Final = "notification-hub-card.js"

# Websocket commands
WS_LIST: Final = f"{DOMAIN}/list"
WS_SUBSCRIBE: Final = f"{DOMAIN}/subscribe"
