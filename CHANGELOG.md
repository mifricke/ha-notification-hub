# Changelog

All notable changes to this project are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.9.3] - 2026-12-28

### Changed

- Notification Hub is now part of the HACS default catalog: it can be found
  by searching in HACS, without adding a custom repository first.

## [1.9.2] - 2026-12-16

### Changed

- Critical notifications can only be deleted once they are confirmed.
  Deleting an unconfirmed one by its time stamp (`notification_hub.delete`)
  fails with a readable message, and `delete` with `all` keeps it; before,
  both removed it and its push. The card already offered no delete button
  for it.
- Every push now carries the icon its entry shows in the card: the `icon`
  given when sending, or else the card's automatic one (by priority, camera
  snapshot or system message, e.g. `mdi:bell-outline` for a normal message).
  Before, pushes without `icon` were sent without one.

### Added

- The card shows three pulsing dots while a clip loads after tapping play,
  and again while it buffers; before, the snapshot just stood still.

## [1.9.1] - 2026-12-15

### Fixed

- Deleting an unconfirmed critical notification (action
  `notification_hub.delete`) now stops its repetitions and removes its push
  from the devices; before, it went on being pushed, without its image.
- Running alarm delays are no longer deleted: `delete` with `all` keeps them,
  and deleting one by its time stamp fails with a readable message.
- A triggered alarm is reported also when the alarm panel was briefly
  unavailable during the alarm delay; before, the delay's entry disappeared
  and no *Alarm triggered!* followed.
- An alarm delay that is running when Home Assistant starts respects the
  maintenance mode from before the restart.

### Changed

- The sensor *Open critical notifications* counts like the card: every
  unconfirmed critical notification, also after its repetitions have ended.
- The field *Critical: maximum number of pushes* (before: *maximum
  repetitions*) says that the first push is counted.

- A push with a camera waits at most 3 seconds for the snapshot instead of 10,
  a critical one at most 2 instead of 4, so a slow or unreachable camera holds
  the push back less. Cameras usually deliver within well under a second.

### Removed

- Option *External base URL*. Pushes always carry the relative image path,
  which the companion app loads over its current connection, at home, on the
  road and through a VPN alike. A stored value is dropped on update.

## [1.9.0] - 2026-12-15

### Added

- Alarm delay of alarm panels (e.g. Alarmo), in the new settings section
  *Alarm panel*. While a chosen panel is `pending`, the recipients get a push
  *Alarm about to go off* with a countdown and a *Cancel alarm* button that
  only works on an unlocked phone, and the card pins the delay on top with the
  remaining time, a bar and a cancel button (with a code field if needed).
  Cancelling disarms the panel with the stored or the entered code. When the
  delay ends, the push is removed and the entry tells how it ended. Optional
  as Live Activity (iOS) or Live Update (Android 16+).
- Status messages of alarm panels (setting *Status messages*, on by default):
  a push when a panel is armed (mode, bypassed sensors), disarmed (by whom),
  triggered (critical, open sensors) or fails to arm (critical, Alarmo's
  `alarmo_failed_to_arm`). A cancelled alarm delay is reported once: its push
  and entry disappear and *Alarm cancelled by …* follows.
- Action `notification_hub.cancel_alarm`.
- Switch *Maintenance mode*: every push, also critical ones and alarm delays,
  only goes to the system recipients, e.g. while testing. It turns itself off
  after an hour.

## [1.8.0] - 2026-12-14

### Added

- Option *Include history in backups* (on by default). Off, the history, the
  state of open critical notifications and all snapshots and clips are stored
  in `/config/.cache/notification_hub`, which Home Assistant leaves out of
  backups. Switching moves the existing data.

### Changed

- Entries whose snapshot or clip is missing (e.g. after restoring a backup or
  deleting files by hand) are removed from the history at the next cleanup;
  before, only the missing image or video was cleared. Unconfirmed critical
  notifications stay.

## [1.7.2] - 2026-12-14

### Fixed

- Card: swiping an entry no longer shows it as a box over a red background;
  its content slides to the left and a rounded delete button grows in from
  the right, first with the icon, fully revealed with its label.

## [1.7.1] - 2026-12-14

### Fixed

- Card: entries are separated by space again instead of a line.

## [1.7.0] - 2026-12-14

### Added

- Card: new look. Open critical notifications are pinned on top with a large
  *Confirm* button and the reminder state; the header counts them. Filter
  chips (All, Camera, Critical, System), camera name and clip length on the
  media, small previews for entries of older days (`compact_older`), *Show
  older* below the list instead of a hard limit, relative times within the
  last hour and a green tick for confirmed critical notifications.
- Card: delete by swiping an entry to the left on touch screens; with a mouse
  the delete button appears while the pointer is over the entry.

### Changed

- Card option `show_delete_button` is renamed to `allow_delete` (same values
  `admins`, `all`, `none`); the old names keep working and are replaced when
  the card is edited.
- Card: `max_entries` sets how many entries are shown before *Show older*.

## [1.6.0] - 2026-12-14

### Added

- Card option *Show download button* (`show_download_button`, default on) to
  hide the download button.

### Changed

- `notification_hub.send`: `icon` only accepts Material Design Icons
  (`mdi:…`); the companion apps show these in pushes, icons of other sets not.
  Another icon stops the action with a translated message that names it.
  The note that iOS always shows the app icon is removed.
- Action editor: fields where "not set" equals a value are always shown with
  that value instead of behind a checkbox: *Record video clip* (on; only acts
  with a camera), *Priority* (Normal), *System message* (off), *Save in
  history* (on) and, for deleting, *All* (off). A call without them (e.g. in
  YAML) behaves as before; without `video` no clip is recorded.
- Card option `admin_only` is renamed to `show_delete_button` with the values
  `admins` (default), `all` and `none`; `none` hides the delete button for
  everyone. `admin_only: true/false` keeps working and is replaced when the
  card is edited.

## [1.5.0] - 2026-12-14

### Added

- Card: download button in the top right corner of the media. It saves the
  clip if there is one, otherwise the snapshot, named after the title and time
  of the entry.

## [1.4.0] - 2026-12-14

### Added

- Switch *Do not disturb* (*Nicht stören*): while on, only critical
  notifications are pushed. All others are still recorded in the history. The
  state survives restarts.
- Switch *Privacy mode* (*Privatsphäre-Modus*): while on, only critical
  notifications are pushed, recorded in the history and get a camera snapshot.
  All others are dropped completely. The state survives restarts.
- Diagnostic sensor *Age of oldest entry* (*Alter des ältesten Eintrags*):
  days since the oldest history entry, updated every 10 minutes.

### Changed

- The sensor *History entries* is now a diagnostic sensor.
- History limits: the maximum number of entries and the maximum age now work
  the same way. Whichever is reached first deletes the oldest entries together
  with their snapshots and clips. Unconfirmed critical notifications are never
  deleted by a limit; once confirmed, they are removed like any other entry.
  The settings are renamed to *Maximum number of entries* and *Maximum age of
  entries*.
- The age limit is applied every hour instead of once a night.
- Critical notifications can still be confirmed after their repetitions have
  ended; the card keeps the *Confirm* button next to the *Unconfirmed* badge.

## [1.3.0] - 2026-12-13

### Added

- Optional `icon` field in `notification_hub.send`: the card shows it instead
  of the automatic icon (the colour still follows the priority), and Android
  pushes use it as notification icon. iOS always shows the app icon.

### Changed

- Action editor: optional fields of `notification_hub.send` and
  `notification_hub.delete` are no longer pre-selected with their default
  values. Unset fields still use the defaults, which the field descriptions
  now name.

### Fixed

- Card: line breaks in the message are shown instead of being joined into one
  line.

### Development

- Releases are published automatically: a new version in `manifest.json` on
  `main` gets its tag and GitHub release once all checks have passed.

## [1.2.2] - 2026-12-13

### Changed

- Card: when a video has played to the end, the snapshot is shown again until
  the next tap starts the video from the beginning.

## [1.2.1] - 2026-12-13

### Fixed

- Card: tapping a video to play or pause it failed when the finger moved
  slightly. Taps now use the browser's click, which tolerates small movements
  and a starting scroll; seeking starts only after a clearly horizontal swipe
  of at least 16 pixels.
- The card file is loaded with a checksum of its content instead of the
  version number, so browsers and the companion apps pick up a changed card
  also when the integration is installed from the development branch.

## [1.2.0] - 2026-12-13

### Changed

- *Keep images and videos* became *Keep entries, images and videos*: the
  nightly cleanup deletes entries older than this together with their
  snapshots and clips; open critical notifications stay until their
  confirmation window has passed. The maximum number of entries stays as a
  second limit. The value of the old setting is taken over on update.
- Card: the option `media_days` was replaced by `max_entries`, the number of
  entries shown (default: all). Images and videos are shown as long as the
  integration keeps them; `media_days` in an existing card is ignored.

## [1.1.0] - 2026-12-13

### Added

- Android: each priority sets its own notification channel, importance and
  delivery priority; critical notifications use the companion app's
  `alarm_stream` channel. Tapping the push opens the tap target on Android too.
- Diagnostics (settings and counts, without texts, addresses or device names).
- The external base URL is checked in the settings form.
- Card: dates and times follow the user's language and 12/24 h setting.

### Changed

- Deleting a history entry, deleting all entries or entries dropping out
  because of the history limit delete their snapshots and clips right away.
- The nightly cleanup removes deleted files from the history entries (the
  entries stay, without image) and also runs once after Home Assistant starts.
- The card shows images and videos as long as the integration keeps them;
  the card option `media_days` is now an optional extra limit.
- Critical notifications wait at most 4 seconds for a camera snapshot.
- Clips are only recorded for notifications that are kept in the history.
- The sensor *Open critical notifications* counts the running repeats, also
  for critical notifications that are not kept in the history.

### Fixed

- Open dashboard cards stopped updating after the settings were changed until
  the page was reloaded.
- A critical notification without any recipient was repeated to nobody and
  stayed open in the history.

### Removed

- The option *Also register the legacy card name* and the old German card
  options (`titel`, `bild_tage`, `nur_admin`).

## [1.0.0] - 2026-12-13

First stable release.

[Unreleased]: https://github.com/mifricke/ha-notification-hub/compare/1.9.3...main
[1.9.3]: https://github.com/mifricke/ha-notification-hub/compare/1.9.2...1.9.3
[1.9.2]: https://github.com/mifricke/ha-notification-hub/compare/1.9.1...1.9.2
[1.9.1]: https://github.com/mifricke/ha-notification-hub/compare/1.9.0...1.9.1
[1.9.0]: https://github.com/mifricke/ha-notification-hub/compare/1.8.0...1.9.0
[1.8.0]: https://github.com/mifricke/ha-notification-hub/compare/1.7.2...1.8.0
[1.7.2]: https://github.com/mifricke/ha-notification-hub/compare/1.7.1...1.7.2
[1.7.1]: https://github.com/mifricke/ha-notification-hub/compare/1.7.0...1.7.1
[1.7.0]: https://github.com/mifricke/ha-notification-hub/compare/1.6.0...1.7.0
[1.6.0]: https://github.com/mifricke/ha-notification-hub/compare/1.5.0...1.6.0
[1.5.0]: https://github.com/mifricke/ha-notification-hub/compare/1.4.0...1.5.0
[1.4.0]: https://github.com/mifricke/ha-notification-hub/compare/1.3.0...1.4.0
[1.3.0]: https://github.com/mifricke/ha-notification-hub/compare/1.2.2...1.3.0
[1.2.2]: https://github.com/mifricke/ha-notification-hub/compare/1.2.1...1.2.2
[1.2.1]: https://github.com/mifricke/ha-notification-hub/compare/1.2.0...1.2.1
[1.2.0]: https://github.com/mifricke/ha-notification-hub/compare/1.1.0...1.2.0
[1.1.0]: https://github.com/mifricke/ha-notification-hub/compare/1.0.0...1.1.0
[1.0.0]: https://github.com/mifricke/ha-notification-hub/releases/tag/1.0.0
