# Notification Hub for Home Assistant

Push notifications to the Home Assistant companion apps, with priorities, a
notification history and a dashboard card – set up entirely from the UI.

> **Status: work in progress (phase 3 of 4).** Sending, history, settings, the
> dashboard card, critical notifications (repeat until confirmed) and camera
> snapshots/videos work. The import of an existing history and the first
> release follow in the last phase. See [STAND.md](STAND.md) for the current state.

German name in the UI: *Benachrichtigungszentrale*.

![Dashboard card in light and dark mode](docs/images/card.png)

![Pushes on iOS: a normal notification and an urgent one with camera snapshot](docs/images/push.png)

<sub>Screenshots use demo data and drawn camera images; the push screenshot comes from an iPhone set to German.</sub>

## Features

- **One action** `notification_hub.send` that is fully editable in the
  automation editor (no YAML needed): title, message, recipients (companion app
  devices), priority, system message, store in history.
- **Priorities** mapped to iOS interruption levels:

  | Priority | Behaviour on the iPhone |
  |---|---|
  | Quiet (`quiet`) | No sound, screen stays off, lands silently in Notification Center |
  | Normal (`normal`) | Sound and banner; vibration only when silenced, muted in Focus |
  | Urgent (`urgent`) | Like Normal, but also breaks through Focus/Do Not Disturb |
  | Critical (`critical`) | Rings even when silenced and in Focus, repeated until “Confirm” |

- **Robust delivery:** recipients are resolved from devices or notify service
  names, unknown ones are skipped with a warning, duplicates removed, and an
  error at one recipient never stops the others.
- **Critical notifications** are repeated every few minutes until someone
  taps *Confirm* in the push (or in the dashboard card). Confirming removes the
  notification from all devices. Tapping the push itself only opens the
  configured view and does not confirm. Open critical notifications survive a
  restart of Home Assistant and continue on their original schedule.
- **Default and system recipients** configured in the integration options.
- **History** stored in Home Assistant's storage (no template sensor, no
  recorder exclusion, no 16 KB attribute limit), newest first, limited to a
  configurable number of entries.
- **Sensors:** number of history entries, time of the last notification, number
  of open critical notifications.
- **Dashboard card** `custom:notification-hub-card`, loaded automatically by the
  integration (no dashboard resource needed): day headings, icons and badges per
  priority, two-tap delete, video player, confirm button for critical
  notifications. German and English.
- **Camera snapshots and clips:** attach a snapshot to the push and the
  history; optionally record a short clip (by default 5 s before and 10 s
  after the trigger). The push and the history entry appear right away with
  the image; the clip replaces the image in the card as soon as the recording
  is complete.
- **Protected media:** snapshots and clips are stored in
  `/config/notification_hub/media/` (not under `www`) and are only served to
  logged-in users. Pushes carry a relative image path; the companion app
  prefixes the server URL it is currently connected with and authenticates
  itself, so images load at home, on the road and through a VPN alike. If an
  external base URL is configured, pushes get an absolute signed link instead
  (valid for 24 hours, or for the whole repeat window of a critical
  notification).
  Old files are deleted every night at 03:17.
- **Server-side admin check** for deleting history entries (can be turned off).

## Installation

### HACS (custom repository)

1. HACS → three-dot menu → *Custom repositories*.
2. Add `https://github.com/mifricke/ha-notification-hub` with category
   *Integration*.
3. Install *Notification Hub* and restart Home Assistant.

### Manual

Copy `custom_components/notification_hub` into the `custom_components` folder
of your Home Assistant configuration and restart.

### Set up

*Settings → Devices & services → Add integration → Notification Hub.*
Only one instance can be set up.

## Settings

All settings are changed later via *Settings → Devices & services → Notification Hub → Configure*.

<img src="docs/images/options.png" alt="Options dialog" width="420">

| Setting | Default | Meaning |
|---|---|---|
| Default recipients | – | Companion app devices that get a message when the action names no recipient |
| System recipients | – | Devices for system messages and the last fallback if no other recipient is left |
| Tap target | – | View opened when tapping the push, e.g. `/dashboard-home/messages` |
| External base URL | empty | Only needed if images in pushes stay empty: pushes then carry an absolute signed URL with this address instead of a relative path |
| Maximum history entries | 50 | Older entries are removed |
| Keep images and videos | 30 days | Older snapshots and clips are deleted nightly; history entries stay |
| Recording time after trigger | 10 s | Seconds recorded after the trigger |
| Lookback before trigger | 5 s | Seconds before the trigger, placed in front of the clip automatically (needs *Preload stream*); the clip is about 10 s + 5 s = 15 s long |
| Deleting only for administrators | on | Checked on the server for the delete action |
| Also register the legacy card name | off | Makes the card also available as `custom:benachrichtigungs-verlauf-card` |

## Actions

### `notification_hub.send`

| Field | Description | Default |
|---|---|---|
| `title` | Title (required) | |
| `message` | Message (required) | |
| `recipients` | Companion app devices or notify services (`mobile_app_x` / `notify.mobile_app_x`). Empty = default recipients | |
| `camera` | Camera whose snapshot is attached | |
| `video` | Camera only: additionally record a clip that replaces the image in the history | off |
| `priority` | `quiet`, `normal`, `urgent`, `critical` | `normal` |
| `system_message` | Send to the system recipients only | off |
| `repeat_interval` | Critical: repeat every … minutes (1–30) | 2 |
| `max_repeats` | Critical: maximum number of sends (1–50) | 10 |
| `save_to_history` | Record in the history | on |

A critical notification is sent right away and then every `repeat_interval`
minutes until it is confirmed, at most `max_repeats` times. It can be confirmed
until `repeat_interval × max_repeats` after the start.

The action can return a response:

```yaml
action: notification_hub.send
data:
  title: Front door
  message: Someone rang the bell
  priority: urgent
response_variable: result   # result.id (critical only), result.time
```

### `notification_hub.confirm`

Confirms a critical notification by its `id`, exactly like the *Confirm*
button in the push. Every user may call it (the card shows the button to all
users).

### `notification_hub.delete`

Deletes one history entry (`time`: the entry's time stamp) or all entries
(`all: true`).

## Events

| Event | Data | When |
|---|---|---|
| `notification_hub_confirmed` | `id`, `title`, `source` (`app`; `card` = action called by a user; `action` = called without user, e.g. by an automation), `device` (device name reported by the app), `user_id` | A critical notification was confirmed |
| `notification_hub_unconfirmed` | `id`, `title`, `sends` | All repetitions passed without confirmation |

## Dashboard card

```yaml
type: custom:notification-hub-card
title: Notifications      # optional
media_days: 30            # show images/videos for entries younger than this
admin_only: true          # show the delete button to administrators only
```

The card can also be added and configured from the card picker. The option
names of the original card (`titel`, `bild_tage`, `nur_admin`) are still
accepted.

## Cameras

- The snapshot is taken through Home Assistant's camera integration; any
  camera entity works.
- For the seconds *before* the trigger, the camera's stream must already be
  running: turn on **Preload stream** in the camera entity's settings. The
  integration never changes this setting; it shows a repair hint when a video
  was requested from a camera without it.
- To let `camera.record` write the clips, the integration adds its own media
  folder (and only that) to Home Assistant's allowed folders at runtime.

## iOS notes

- *Urgent* and *Critical* must be allowed in the iOS notification settings of
  the Home Assistant app (Settings → Notifications → Home Assistant →
  Time Sensitive / Critical Alerts).
- Images in pushes are sometimes not shown by the companion app (a known app
  issue). The image is still sent.

## Development

```bash
pip install -r requirements_test.txt
python -m pytest
```

```bash
npm install && npx playwright install chromium
npm test
```

The original card this integration is based on is kept for reference in
[`referenz/message-history-card.js`](referenz/message-history-card.js); a
browser test checks that the new card renders exactly the same HTML.

## License

[MIT](LICENSE)
