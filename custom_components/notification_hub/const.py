"""Constants for the Notification Hub integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "notification_hub"

# Storage. The keys contain "/" so Home Assistant's storage cache, which only
# knows files in .storage, is never used: the files can live elsewhere (see
# location.py). The file names are the ones used before.
STORAGE_KEY: Final = f"{DOMAIN}/history"
STORAGE_KEY_CRITICAL: Final = f"{DOMAIN}/critical"
STORAGE_VERSION: Final = 1
HISTORY_FILE: Final = f"{DOMAIN}.history"
CRITICAL_FILE: Final = f"{DOMAIN}.critical"

# Options (config entry options)
CONF_DEFAULT_RECIPIENTS: Final = "default_recipients"
CONF_SYSTEM_RECIPIENTS: Final = "system_recipients"
CONF_TAP_URL: Final = "tap_url"
# Option removed after 1.9.0; dropped from stored options (config entry 1.3)
CONF_EXTERNAL_URL_OLD: Final = "external_url"
CONF_MAX_ENTRIES: Final = "max_entries"
CONF_RETENTION_DAYS: Final = "retention_days"
# Option name up to 1.0.x, migrated to CONF_RETENTION_DAYS
CONF_MEDIA_DAYS_OLD: Final = "media_days"
CONF_CLIP_DURATION: Final = "clip_duration"
CONF_CLIP_LOOKBACK: Final = "clip_lookback"
CONF_DELETE_ADMIN_ONLY: Final = "delete_admin_only"
CONF_INCLUDE_IN_BACKUP: Final = "include_in_backup"
# Alarm delay of alarm panels; the settings form shows them in this section
CONF_ALARM_SECTION: Final = "alarm"
CONF_ALARM_PANELS: Final = "alarm_panels"
CONF_ALARM_RECIPIENTS: Final = "alarm_recipients"
CONF_ALARM_CODE: Final = "alarm_code"
CONF_ALARM_DELAY: Final = "alarm_delay"
CONF_ALARM_LIVE_UPDATE: Final = "alarm_live_update"
# Push on armed, disarmed, triggered and failed to arm
CONF_ALARM_STATUS: Final = "alarm_status"

DEFAULT_MAX_ENTRIES: Final = 50
DEFAULT_RETENTION_DAYS: Final = 30
DEFAULT_CLIP_DURATION: Final = 10
DEFAULT_CLIP_LOOKBACK: Final = 5
DEFAULT_ALARM_DELAY: Final = 30

# Services
SERVICE_SEND: Final = "send"
SERVICE_CONFIRM: Final = "confirm"
SERVICE_DELETE: Final = "delete"
SERVICE_CANCEL_ALARM: Final = "cancel_alarm"

ATTR_TITLE: Final = "title"
ATTR_MESSAGE: Final = "message"
ATTR_ICON: Final = "icon"
ATTR_RECIPIENTS: Final = "recipients"
ATTR_CAMERA: Final = "camera"
ATTR_VIDEO: Final = "video"
ATTR_PRIORITY: Final = "priority"
ATTR_SYSTEM: Final = "system_message"
ATTR_INTERVAL: Final = "repeat_interval"
ATTR_MAX_REPEATS: Final = "max_repeats"
ATTR_STORE: Final = "save_to_history"
ATTR_ID: Final = "id"
ATTR_TIME: Final = "time"
ATTR_ALL: Final = "all"
ATTR_CODE: Final = "code"

DEFAULT_INTERVAL: Final = 2
DEFAULT_MAX_REPEATS: Final = 10

# Priorities
PRIORITY_QUIET: Final = "quiet"
PRIORITY_NORMAL: Final = "normal"
PRIORITY_URGENT: Final = "urgent"
PRIORITY_CRITICAL: Final = "critical"
PRIORITIES: Final = [
    PRIORITY_QUIET,
    PRIORITY_NORMAL,
    PRIORITY_URGENT,
    PRIORITY_CRITICAL,
]

# Events
MOBILE_APP_ACTION_EVENT: Final = "mobile_app_notification_action"
EVENT_CONFIRMED: Final = f"{DOMAIN}_confirmed"
EVENT_UNCONFIRMED: Final = f"{DOMAIN}_unconfirmed"

# Sources of a confirmation (field ``source`` of the confirmed event)
SOURCE_APP: Final = "app"
SOURCE_CARD: Final = "card"
SOURCE_ACTION: Final = "action"

# Prefixes of notification ids and of the "confirm" button action
ID_PREFIX: Final = "notification_"
CONFIRM_ACTION_PREFIX: Final = "NOTIFICATION_HUB_CONFIRM_"
# Prefixes of alarm delay ids and of the "cancel alarm" button action
ALARM_ID_PREFIX: Final = "alarm_"
ALARM_CANCEL_ACTION_PREFIX: Final = "NOTIFICATION_HUB_ALARM_CANCEL_"

# History entry fields
E_TIME: Final = "time"
E_TITLE: Final = "title"
E_MESSAGE: Final = "message"
E_ICON: Final = "icon"
E_IMAGE: Final = "image"
E_VIDEO: Final = "video"
E_CAMERA: Final = "camera"
E_SYSTEM: Final = "system"
E_PRIORITY: Final = "priority"
E_ID: Final = "id"
E_OPEN_UNTIL: Final = "open_until"
E_STATUS: Final = "status"
E_STATUS_TIME: Final = "status_time"
# Alarm delays of alarm panels: kind "alarm", the panel, who ended the delay and
# whether the card has to ask for the code (no code stored, the panel needs one)
E_KIND: Final = "kind"
E_ENTITY: Final = "entity_id"
E_STATUS_BY: Final = "status_by"
E_CODE_NEEDED: Final = "code_needed"

KIND_ALARM: Final = "alarm"

STATUS_CONFIRMED: Final = "confirmed"
# End of an alarm delay: disarmed in time, alarm triggered, ended otherwise
STATUS_DISARMED: Final = "disarmed"
STATUS_TRIGGERED: Final = "triggered"
STATUS_ENDED: Final = "ended"

# Frontend
FRONTEND_URL_BASE: Final = f"/{DOMAIN}/frontend"
CARD_FILENAME: Final = "notification-hub-card.js"

# Dispatcher signals
SIGNAL_HISTORY_CHANGED: Final = f"{DOMAIN}_history_changed"
SIGNAL_CRITICAL_CHANGED: Final = f"{DOMAIN}_critical_changed"

# Websocket commands
WS_LIST: Final = f"{DOMAIN}/list"
WS_SUBSCRIBE: Final = f"{DOMAIN}/subscribe"
