# Notification Hub for Home Assistant

Push notifications to the Home Assistant companion apps, with priorities, a
notification history and a dashboard card – set up entirely from the UI.

> **Status: work in progress (phase 2 of 4).** Sending, history, settings, the
> dashboard card and critical notifications (repeat until confirmed) work.
> Camera snapshots/videos and the import of an existing history follow in the
> next phases. See [STAND.md](STAND.md) for the current state.

German name in the UI: *Benachrichtigungszentrale*.

## Features

- **One action** `notification_hub.senden` that is fully editable in the
  automation editor (no YAML needed): title, message, recipients (companion app
  devices), priority, system message, store in history.
- **Priorities** mapped to iOS interruption levels:

  | Priority | Behaviour on the iPhone |
  |---|---|
  | Quiet (`leise`) | No sound, screen stays off, lands silently in Notification Center |
  | Normal (`normal`) | Sound and banner; vibration only when silenced, muted in Focus |
  | Urgent (`dringend`) | Like Normal, but also breaks through Focus/Do Not Disturb |
  | Critical (`kritisch`) | Rings even when silenced and in Focus, repeated until “Confirm” |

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

| Setting | Default | Meaning |
|---|---|---|
| Default recipients | – | Companion app devices that get a message when the action names no recipient |
| System recipients | – | Devices for system messages and the last fallback if no other recipient is left |
| Tap target | – | View opened when tapping the push, e.g. `/dashboard-home/messages` |
| External base URL | automatic | Address under which images in pushes are reachable from outside *(phase 3)* |
| Maximum history entries | 50 | Older entries are removed |
| Keep images and videos | 30 days | *(phase 3)* |
| Clip length / lookback | 10 s / 5 s | *(phase 3)* |
| Deleting only for administrators | on | Checked on the server for the delete action |
| Also register the legacy card name | off | Makes the card also available as `custom:benachrichtigungs-verlauf-card` |

## Actions

### `notification_hub.senden`

| Field | Description | Default |
|---|---|---|
| `titel` | Title (required) | |
| `nachricht` | Message (required) | |
| `empfaenger` | Companion app devices or notify services (`mobile_app_x` / `notify.mobile_app_x`). Empty = default recipients | |
| `kamera` | Camera for a snapshot *(phase 3)* | |
| `video` | Record a clip instead of only an image *(phase 3)* | off |
| `prioritaet` | `leise`, `normal`, `dringend`, `kritisch` | `normal` |
| `systemnachricht` | Send to the system recipients only | off |
| `abstand_minuten` | Critical: repeat every … minutes (1–30) | 2 |
| `max_wiederholungen` | Critical: maximum number of sends (1–50) | 10 |
| `im_verlauf` | Record in the history | on |

The old flag `kritisch: true` is still understood as priority critical.

A critical notification is sent right away and then every `abstand_minuten`
until it is confirmed, at most `max_wiederholungen` times. It can be confirmed
until `abstand_minuten × max_wiederholungen` after the start.

The action can return a response:

```yaml
action: notification_hub.senden
data:
  titel: Front door
  nachricht: Someone rang the bell
  prioritaet: dringend
response_variable: result   # result.kennung, result.zeit
```

### `notification_hub.bestaetigen`

Confirms a critical notification by its `kennung`, exactly like the *Confirm*
button in the push. Every user may call it (the card shows the button to all
users).

### `notification_hub.loeschen`

Deletes one history entry (`zeit`: the entry's time stamp) or all entries
(`alle: true`).

## Events

| Event | Data | When |
|---|---|---|
| `notification_hub_bestaetigt` | `kennung`, `titel`, `quelle` (`app`, `karte` = called by a user, `aktion` = called without user, e.g. by an automation), `geraet` (device name reported by the app), `benutzer_id` | A critical notification was confirmed |
| `notification_hub_unbestaetigt` | `kennung`, `titel`, `wiederholungen` | All repetitions passed without confirmation |

## Dashboard card

```yaml
type: custom:notification-hub-card
titel: Notifications      # optional
bild_tage: 30             # show images/videos for entries younger than this
nur_admin: true           # show the delete button to administrators only
```

The card can also be added and configured from the card picker.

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
