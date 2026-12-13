# Changelog

All notable changes to this project are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions follow
[Semantic Versioning](https://semver.org/).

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
- *Keep images and videos* became *Keep entries, images and videos*: the
  nightly cleanup deletes entries older than this together with their files
  (open critical notifications stay until their window has passed) and also
  runs once after Home Assistant starts. The setting is taken over on update.
- Card: the option `media_days` was replaced by `max_entries`, the number of
  entries shown (default: all). Images and videos are shown as long as the
  integration keeps them.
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

[1.1.0]: https://github.com/mifricke/ha-notification-hub/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/mifricke/ha-notification-hub/releases/tag/v1.0.0
