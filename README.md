# Notification Hub for Home Assistant

Push notifications to the Home Assistant companion apps that show what
happened: a camera snapshot right in the push, a short video clip that starts
seconds *before* the trigger, and a dashboard card where you can play, scrub
and download every clip. Critical alerts ring through silent mode until someone
confirms them, and quiet hours or a privacy mode are one switch away – all set
up from the UI, without YAML.

![Dashboard card in light and dark mode](docs/images/card.png)

![Pushes on iOS: a normal notification and an urgent one with camera snapshot](docs/images/push.png)

<sub>Screenshots use demo data and drawn camera images; the push screenshot comes from an iPhone set to German.</sub>

## Features

- **One action** `notification_hub.send` that is fully editable in the
  automation editor (no YAML needed): title, message, icon, recipients
  (companion app devices), priority, system message, store in history.
- **Priorities** for iOS and Android:

  | Priority | iPhone | Android |
  |---|---|---|
  | Quiet (`quiet`) | No sound, screen stays off, lands silently in Notification Center | Channel *Notification Hub quiet* with low importance (no sound) |
  | Normal (`normal`) | Sound and banner; vibration only when silenced, muted in Focus | Default channel of the app |
  | Urgent (`urgent`) | Like Normal, but also breaks through Focus/Do Not Disturb | Channel *Notification Hub urgent* with high importance, delivered immediately |
  | Critical (`critical`) | Rings even when silenced and in Focus, repeated until “Confirm” | Channel `alarm_stream` (rings like an alarm, also in Do Not Disturb), repeated until “Confirm” |

- **Robust delivery:** recipients are resolved from devices or notify service
  names, unknown ones are skipped with a warning, duplicates removed, and an
  error at one recipient never stops the others.
- **Critical notifications** are repeated every few minutes until someone
  taps *Confirm* in the push (or in the dashboard card). Confirming removes the
  notification from all devices. Tapping the push itself only opens the
  configured view and does not confirm. Open critical notifications survive a
  restart of Home Assistant and continue on their original schedule.
- **Alarm delay of alarm panels** (e.g. Alarmo): while the delay counts down,
  the recipients get a push with a countdown and a *Cancel alarm* button that
  works on an unlocked phone, and the dashboard card pins the delay on top with
  a cancel button. Optionally also a push when the panel is armed, disarmed,
  triggered or fails to arm, replacing your own automations for that. See
  [Alarm delay of alarm panels](#alarm-delay-of-alarm-panels).
- **Default and system recipients** configured in the integration options.
- **History** stored in Home Assistant's storage (no template sensor, no
  recorder exclusion, no 16 KB attribute limit), newest first, limited by a
  maximum age and a maximum number of entries (see *History limits*).
- **Sensors:** time of the last notification and number of open critical
  notifications (unconfirmed, also after the repetitions have ended, like the
  card counts them); as diagnostic sensors the number of history entries and the
  age of the oldest entry in days (shows whether the history limits work).
- **Do not disturb** switch: holds back every push except critical ones.
  Notifications are still recorded in the history.
- **Privacy mode** switch: suppresses push, history entry and camera snapshot
  of every notification except critical ones.
- **Maintenance mode** switch: every push, also critical ones and entry
  delays, only goes to the system recipients, e.g. while testing automations.
  It turns itself off after an hour.
- **Dashboard card** `custom:notification-hub-card`, loaded automatically by the
  integration (no dashboard resource needed): day headings, icons and badges per
  priority (or an icon given when sending), two-tap delete, video player, download button, confirm button for critical
  notifications, countdown with cancel button for alarm delays. German and English.
- **Camera snapshots and clips:** attach a snapshot to the push and the
  history; optionally record a short clip (by default 5 s before and 10 s
  after the trigger). The push and the history entry appear right away with
  the image; the clip replaces the image in the card as soon as the recording
  is complete.
- **Protected media:** snapshots and clips are stored in
  `/config/notification_hub/media/` (not under `www`; see *Backups* for the
  other place) and are only served to
  logged-in users. Deleting a history entry deletes its files right away. Pushes carry a relative image path; the companion app
  prefixes the server URL it is currently connected with and authenticates
  itself, so images load at home, on the road and through a VPN alike.
  Entries removed by the history limits take their files with them.
- **Server-side admin check** for deleting history entries (can be turned off).
- **Diagnostics** for bug reports: settings and counts, without texts,
  addresses or device names.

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
| Maximum number of entries | 50 | The oldest entries above this number are deleted with their snapshots and clips (see *History limits*) |
| Maximum age of entries | 30 days | Older entries are deleted every hour with their snapshots and clips (see *History limits*) |
| Recording time after trigger | 10 s | Seconds recorded after the trigger |
| Lookback before trigger | 5 s | Seconds before the trigger, placed in front of the clip automatically (needs *Preload stream*); the clip is about 10 s + 5 s = 15 s long |
| Deleting only for administrators | on | Checked on the server for the delete action |
| Include history in backups | on | Off: history, snapshots and clips are kept out of backups, see [Backups](#backups) |

The section *Alarm panel* holds the settings of
[Alarm delay of alarm panels](#alarm-delay-of-alarm-panels) and
[Status messages of alarm panels](#status-messages-of-alarm-panels):

| Setting | Default | Meaning |
|---|---|---|
| Alarm panels | – | Alarm panels to follow: alarm delay and status messages. Empty: off |
| Recipients | – | Devices that get the push. Empty: the default recipients |
| Code for disarming | empty | Used when cancelling from the push or the card. Stored unencrypted in the Home Assistant configuration |
| Alarm delay | empty | Only for panels that do not report the remaining time (Alarmo reports it, leave it empty there). Empty: 30 s |
| Live Activity / Live Update | off | Countdown as Live Activity (iOS) or Live Update (Android 16+), see below |
| Status messages | on | Push when a panel is armed, disarmed, triggered or fails to arm |

### History limits

The history has two limits, set in the integration options. Whichever is
reached first deletes first:

- **Maximum number of entries:** when a new entry exceeds it, the oldest
  entries are deleted.
- **Maximum age of entries:** older entries are deleted every hour (at minute
  17) and once after Home Assistant starts.

Both delete the whole entry together with its snapshot and clip. Critical
notifications that nobody has confirmed are never deleted by a limit; they
still count towards the number, so other entries go in their place. Once
confirmed, the next cleanup removes them like any other entry. They can be
deleted by hand (card or `notification_hub.delete`) only once they are
confirmed.

The dashboard card's `max_entries` option is independent of this: it only
limits how many of the stored entries the card shows before *Show older*.

### Backups

The option *Include history in backups* (on by default) decides where the
history, the state of open critical notifications and the snapshots and clips
are stored:

| Option | History and critical state | Snapshots and clips | In backups |
|---|---|---|---|
| On | `/config/.storage/notification_hub.*` | `/config/notification_hub/media/` | yes |
| Off | `/config/.cache/notification_hub/` | `/config/.cache/notification_hub/media/` | no |

Home Assistant leaves `.cache` out of every backup, with and without
Supervisor, so backups stay small even with many clips; after restoring one
the history starts empty. Switching the option moves the existing data to the
other place.

Entries whose snapshot or clip is missing, e.g. after restoring a backup made
before or after files were deleted by hand, are removed at the next cleanup
(after start and every hour). Unconfirmed critical notifications stay and only
lose the missing image or video.

## Actions

### `notification_hub.send`

| Field | Description | Default |
|---|---|---|
| `title` | Title (required) | |
| `message` | Message (required) | |
| `icon` | Material Design Icon such as `mdi:garage-open`, shown in the card instead of the automatic one and sent with the push; other icon sets are refused because the companion apps cannot show them. The colour in the card stays by priority. Without it the push carries the automatic icon of the card (by priority, camera or system message), so push and history always show the same symbol | automatic |
| `recipients` | Companion app devices or notify services (`mobile_app_x` / `notify.mobile_app_x`). Empty = default recipients | |
| `camera` | Camera whose snapshot is attached | |
| `video` | Camera only: also record a clip that replaces the image in the history (the push always carries the image). Always shown in the action editor, switched on for new actions | off when left out |
| `priority` | `quiet`, `normal`, `urgent`, `critical` | `normal` |
| `system_message` | Send to the system recipients only | off |
| `repeat_interval` | Critical: repeat every … minutes (1–30) | 2 |
| `max_repeats` | Critical: maximum number of sends (1–50) | 10 |
| `save_to_history` | Record in the history | on |

A critical notification is sent right away and then every `repeat_interval`
minutes until it is confirmed, at most `max_repeats` times. After the last
repetition it stays unconfirmed in the history and can still be confirmed
there (card button, action or the push's button); no further push is sent. If
no recipient is left after resolving, it is only recorded in the history and
not repeated.

With a camera, a normal push waits up to 3 seconds for the snapshot, a
critical one at most 2 seconds; without a snapshot the push goes out without
image.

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
(`all: true`). Critical notifications can only be deleted once they are
confirmed, and running alarm delays not at all: `all` keeps both, and naming
one of them fails with a readable message.

### `notification_hub.cancel_alarm`

Cancels a running alarm delay by its `id` (`alarm_…`), exactly like *Cancel
alarm* in the push: disarms the alarm panel with `code`, or with the code
stored in the settings. Every user may call it; the disarm action itself
checks the user's permissions on the panel. It fails with a readable message
if the panel is still in its delay afterwards (wrong or missing code).

## Alarm delay of alarm panels

Choose alarm panels in the settings (section *Alarm panel*). As
soon as one of them changes to `pending`, the integration

- sends a push to the alarm recipients (else the default recipients), titled
  *Alarm about to go off*, with the panel's name, the time of the alarm and a
  *Cancel alarm* button. The button only works on an
  unlocked phone (`authenticationRequired`, Android 12+ and iOS). On Android
  the push counts down on its own (`chronometer`); it rings once with high
  importance in the channel *Notification Hub alarm*, on iOS as *Time
  Sensitive*;
- adds a history entry that the card pins on top with the remaining time, a
  bar that runs out and a *Cancel alarm* button. Without a stored code and
  with a panel that needs one, the card asks for the code.

Cancelling disarms the panel. When the delay ends, the push is removed from
all devices and the entry, titled with the panel's name again, tells how it
ended: *Disarmed by …* (device or user
that cancelled, or Alarmo's user), *Alarm triggered* or *Alarm delay ended*
(e.g. armed again). With [Status messages](#status-messages-of-alarm-panels)
on (the default), the entry disappears instead and the message of the new
state follows, e.g. *Alarm triggered!*.

- **Remaining time:** Alarmo reports the remaining delay in its `delay`
  attribute, also when a second sensor shortens it; the push and the card then
  follow quietly. Other panels use the setting *Alarm delay*.
- **Code:** with a stored code, cancelling from the push and the card works
  without typing it. Without one, cancelling from the push only works if the
  panel disarms without a code. Alarmo does not raise an error for a wrong
  code; the integration notices that the panel is still pending, says so in
  the push and shows the error in the card.
- **Live Activity / Live Update:** with this setting the push is sent with
  `live_update`: on Android 16+ it is pinned to the top, the lock screen and
  the always-on display; on iOS 17.2+ it is a Live Activity on the lock screen
  and in the Dynamic Island (an app Labs feature, it must be allowed in the
  app). The Dynamic Island and the Android status bar chip show *Alarm* with
  the countdown. A Live Activity offers no *Cancel alarm* button: tap it and cancel in
  the card (set the *Tap target* to the view with the card).
- **Restarts:** a delay that runs while Home Assistant restarts or the
  integration reloads continues with the same entry; entries of delays that
  ended in the meantime are closed with the panel's state.
- *Do not disturb* and *Privacy mode* do not apply: an alarm delay is about
  the security of the home.

## Status messages of alarm panels

With the setting *Status messages* (on by default) the integration also
reports the state of the chosen alarm panels to the alarm recipients (else the
default recipients), so automations for that are no longer needed:

| Event | Priority | Title | Message |
|---|---|---|---|
| Armed (away, home, night, vacation, custom) | normal | *Alarm armed* | Mode and bypassed sensors (Alarmo's `bypassed_sensors`) |
| Disarmed | normal | *Alarm disarmed* | Who disarmed (device or user that cancelled, or Alarmo's `changed_by`) |
| Triggered | critical | *Alarm triggered!* | The open sensors (Alarmo's `open_sensors`) |
| Failed to arm (Alarmo event `alarmo_failed_to_arm` with open sensors) | critical | *Arming failed!* | The open sensors |

- **One message for a cancelled alarm:** when an alarm delay ends, its push
  and its history entry disappear and the message of the new state follows:
  *Alarm cancelled by …* after cancelling, *Alarm triggered!* when the time
  is up. Without status messages the entry of the delay stays and tells how
  it ended.
- Critical messages are repeated every minute until confirmed (triggered: up
  to 30 times, failed to arm: up to 50 times). The normal ones follow *Do not
  disturb* and *Privacy mode* like any other notification.
- Only a change of the state is reported: arming (exit delay), changed
  attributes and a panel that comes back after a restart are not. A panel
  that is briefly unavailable during an alarm delay is still reported when it
  comes back, e.g. as triggered.
- With more than one panel the message starts with the panel's name.

## Do not disturb and privacy mode

Two switches hold back notifications without changing any automation. Both
keep their state across restarts and can be switched by automations, e.g. at
night, while on holiday or while guests are there. **Critical notifications
are never held back:** they are pushed, recorded and repeated until confirmed.

| | Push | History entry | Camera snapshot and clip |
|---|---|---|---|
| *Do not disturb* (*Nicht stören*) | no | yes | yes |
| *Privacy mode* (*Privatsphäre-Modus*) | no | no | no |

This applies to quiet, normal and urgent notifications and to system messages.
In an English setup the switches are `switch.notification_hub_do_not_disturb`
and `switch.notification_hub_privacy_mode`. A notification suppressed by the
privacy mode returns an empty `id` and `time`.

### Maintenance mode

While `switch.notification_hub_maintenance_mode` (*Wartungsmodus*) is on,
every push goes to the **system recipients only**: messages with their own
recipients, critical notifications (including their repetitions and the
removal after confirming) and alarm delays of alarm panels. The history is
kept as usual. Use it while testing automations, so the rest of the
household gets nothing.

The mode turns itself off **one hour** after it was turned on; turning it on
again while it is on starts the hour anew. The attribute `ends_at` tells
when it ends. After a restart it stays on only until that time. Critical
notifications that started before keep their recipients. With *Do not
disturb* or *Privacy mode* on as well, those still apply.

## Events

| Event | Data | When |
|---|---|---|
| `notification_hub_confirmed` | `id`, `title`, `source` (`app`; `card` = action called by a user; `action` = called without user, e.g. by an automation), `device` (device name reported by the app), `user_id` | A critical notification was confirmed |
| `notification_hub_unconfirmed` | `id`, `title`, `sends` | All repetitions passed without confirmation |

Example: turn off a siren when the water alarm is confirmed, and escalate if
nobody confirms it.

```yaml
triggers:
  - trigger: event
    event_type: notification_hub_confirmed
    event_data:
      title: Water alarm
    id: confirmed
  - trigger: event
    event_type: notification_hub_unconfirmed
    event_data:
      title: Water alarm
    id: unconfirmed
actions:
  - choose:
      - conditions:
          - condition: trigger
            id: confirmed
        sequence:
          - action: siren.turn_off
            target:
              entity_id: siren.basement
      - conditions:
          - condition: trigger
            id: unconfirmed
        sequence:
          - action: notification_hub.send
            data:
              title: Water alarm not confirmed
              message: "Nobody confirmed the water alarm after {{ trigger.event.data.sends }} pushes."
              priority: urgent
              system_message: true
```

## Dashboard card

```yaml
type: custom:notification-hub-card
title: Notifications           # optional
max_entries: 10                # optional: entries shown before "Show older" (default: all)
show_filters: true             # filter chips All / Camera / Critical / System (default: true)
compact_older: true            # small previews for older days (default: true)
show_download_button: true     # download button on snapshots and clips (default: true)
allow_delete: admins           # who may delete entries: admins (default), all, none
```

The card can also be added and configured from the card picker. How long
entries, images and videos are kept is set in the integration; the card only
decides how many of them it shows at first; *Show older* below the list shows
the rest. Texts are German or English; dates and times follow the user's
language and 12/24 hour setting.

- **Open critical notifications** stay pinned on top with a large *Confirm*
  button until someone confirms them; the header counts them (“1 open”).
  Confirmed ones move into the list with a green tick.
- **Alarm delays of alarm panels** are pinned above them with the remaining
  time, a bar that runs out and a *Cancel alarm* button (with a code field if
  the integration has no code and the panel needs one; Enter cancels as well).
  Afterwards the entry moves into the list and tells how the delay ended.
- **Filter chips** show only the camera, critical or system entries. A chip
  appears only when such entries exist.
- **Media** shows the camera name and, for clips, their length. From
  yesterday on, entries with media show a small preview; a tap opens the full
  image or clip (`compact_older: false` always shows them in full).
- **Times** within the last hour are relative (“5 min ago”), otherwise the
  clock time below the day heading; hovering shows the full date.
- **Deleting**: on touch screens swipe an entry to the left and tap *Delete*;
  with a mouse a delete button appears while the pointer is over the entry
  (two clicks delete). `allow_delete` decides for whom; whether a user may
  delete is checked again by the integration (option *Deleting only for
  administrators*). Older names of the option still work and are replaced when
  the card is edited: `admin_only` (up to 1.5, `true` = `admins`, `false` =
  `all`) and `show_delete_button` (1.6). Pinned entries (unconfirmed critical
  notifications, running alarm delays) have no delete button.
- **Download**: a small button in the top right corner of the media saves the
  clip if the entry has one, otherwise the snapshot. The file is named after
  the title and time of the entry, e.g. `front-door_2026-12-14_18-42.mp4`.
  While a clip plays, the button is hidden; `show_download_button: false` (or
  the switch in the card editor) removes it. In the companion apps, whether a
  download is offered depends on the app.

### Websocket API

The card reads the history over the websocket API; other frontends can do
the same (authenticated connection, image and video paths come signed):

| Command | Result |
|---|---|
| `notification_hub/list` | `{"entries": [...]}`, newest first |
| `notification_hub/subscribe` | The same list right away and after every change |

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

## Android notes

- The companion app creates the channels *Notification Hub quiet* and
  *Notification Hub urgent* on the first push of that priority. Their sound
  and importance can then be changed in the Android settings of the app;
  Android keeps the first setting of a channel.
- Critical pushes use the app's `alarm_stream` channel, which plays the alarm
  sound even in Do Not Disturb. The *Confirm* button works like on iOS.
- Every push carries the icon of its history entry as small notification
  icon (`notification_icon`): the one given when sending, or the card's
  automatic one.
- Alarm delays of alarm panels use the channel *Notification Hub alarm* with
  high importance and count down in the notification.
- The Android support is built from the companion app documentation and has
  not been tested on a device yet. Feedback is welcome.

## Troubleshooting

| Problem | What to check |
|---|---|
| Push without image | The push carries a relative image path that the companion app loads over its current connection. Check that the app can reach Home Assistant (open it once) and that its server URLs are set. |
| Critical push does not ring on iOS | Critical Alerts must be allowed for the Home Assistant app (see iOS notes). |
| “Custom element not found: notification-hub-card” | Reload the page once after installing or updating; check that the integration is set up. |
| Clip starts only at the trigger | Turn on *Preload stream* for the camera (a repair hint points this out). |
| No push arrives, but the history has the entry | Check whether *Do not disturb* is on. |
| Neither push nor history entry | Check whether *Privacy mode* is on. |
| No recipient | The log names skipped recipients; set default and system recipients in the settings. |
| Anything else | Download the diagnostics (*Settings → Devices & services → Notification Hub → ⋮ → Download diagnostics*) and attach them to an issue. |

## Development

```bash
pip install -r requirements_test.txt
python -m pytest --cov=custom_components.notification_hub
ruff check . && ruff format --check .
```

```bash
npm install && npx playwright install chromium
npm test
```

Changes are listed in the [changelog](CHANGELOG.md) under *Unreleased*. For a
release, raise `version` in `manifest.json`, turn *Unreleased* into the
version's entry (`## [<version>] - <date>`) and push to `main`. Once the
*Tests* and *Validate* workflows of that commit have passed, the *Publish
release* workflow tags the commit with the plain version (e.g. `1.3.0`) and
publishes a GitHub release whose text is the version's changelog entry. A push
without a new version publishes nothing. A release created by hand is checked
by the *Release check* workflow.

## License

[MIT](LICENSE)
