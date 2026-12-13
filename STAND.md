# Status

Working plan and requirements: [UEBERGABE.md](UEBERGABE.md) (German). This
file is updated after every phase so a new session can continue seamlessly.

## Phase 1 – done

Foundation: config/options flow, action `senden` (without camera and without
critical repetition), history in a store, websocket API, card registered and
switched to the new data source, tests.

- Domain `notification_hub` checked: not used in Home Assistant Core nor in
  the HACS default list (closest: `notifier_hub`, `notification_center`).
- `custom_components/notification_hub/`
  - `__init__.py` – setup; services and websocket commands in `async_setup`;
    card served from `/notification_hub/frontend/` and added with
    `frontend.add_extra_js_url` (`?v=<version>`, `&legacy=1` if the option is on).
  - `config_flow.py` – single instance; user step and options flow
    (`OptionsFlowWithReload`) with all settings from UEBERGABE §7, plus
    `delete_admin_only` and `legacy_card_name` (see decisions below).
  - `services.py` / `services.yaml` – `senden` (all 10 fields in the documented
    order, `supports_response: optional`, legacy `kritisch: true`) and
    `loeschen` (`zeit` or `alle`, server-side admin check).
  - `hub.py` – recipient fallback (given → default → system; system message →
    system only), history entry, background delivery.
  - `sender.py` – device id / service name → `notify.mobile_app_*` (via the
    mobile_app config entry's registered `device_name`), push data per
    priority, guarded parallel delivery.
  - `store.py` – `NotificationHistory` (Store, newest first, limit, unique
    `zeit` keys with milliseconds, update/remove/clear, listeners).
  - `websocket.py` – `notification_hub/list`, `notification_hub/subscribe`
    (sends the full list initially and after every change).
  - `sensor.py` – entries count, last notification (timestamp), open critical.
  - `frontend/notification-hub-card.js` – reference card with only the data
    source replaced; German output is byte-identical to the reference
    (browser test); English texts added for non-German users.
- Tests: `python -m pytest` (33 tests), `npm test` (10 browser tests).
- Repo: `hacs.json`, `LICENSE` (MIT), `README.md`, workflows for hassfest,
  HACS validation, pytest and the card tests.

### Decisions taken in phase 1

- (Superseded: names were switched to English after phase 2, see below.)
  Code, comments and README are English.
- Card element `notification-hub-card`; the old name
  `benachrichtigungs-verlauf-card` is only registered when the option
  *Also register the legacy card name* is on (default off). Otherwise the
  integration would replace the running inline card during the test phase.
- Option *Deleting only for administrators* (default on): makes the card's
  `nur_admin: false` usable; with the option on, non-admin users get
  `Unauthorized` from `loeschen`. Calls without user (automations) are allowed.
- `zeit` keys use millisecond precision and are bumped by 1 ms on collision.
- `hacs.json` minimum version 2026.10.0: tests run against Home Assistant
  2026.10.4 (newest available for the test package at the time); target
  installation is 2026.12.
- (Superseded in phase 2: critical messages were only sent once in phase 1.)

### Not verified locally

- hassfest and HACS validation only run in GitHub Actions.
- Nothing has been installed on the reference installation.

## Phase 2 – done

Critical notifications incl. confirmation (app + card), resume after restart,
events, tests.

- `critical.py` – `CriticalManager` with one background task per open
  critical notification (any number in parallel). Sends happen in fixed slots
  counted from the start (`start + n × abstand_minuten`); the loop sleeps
  with `async_track_point_in_utc_time` until the next slot or a confirmation.
  After the last slot it waits one more interval, then fires
  `notification_hub_unbestaetigt`.
- Open jobs (`kennung`, `titel`, services, payload, interval, max, start,
  number sent) are persisted in the store `notification_hub.critical` and
  resumed in `async_setup_entry`. A slot that was already sent is not sent
  again (reload/restart within a slot), missed slots are skipped and the
  current one is sent once; past the window the notification ends
  unconfirmed.
- Confirmation: `mobile_app_notification_action` with
  `action == BESTAETIGT_<kennung>` only (tapping the push never confirms), or
  the action `bestaetigen` (all users). Then `clear_notification` with `tag`
  to all recipients, history `status: bestaetigt` + `status_zeit`, event
  `notification_hub_bestaetigt` (`kennung`, `titel`, `quelle` app/karte/aktion,
  `geraet` = `sourceDeviceName` from the app, `benutzer_id`).
- `bestaetigen` also works for an entry whose loop is gone but whose
  `offen_bis` is still in the future; unknown/expired ids raise a translated
  validation error (the card then re-enables its button).
- History entries of critical messages now get `offen_bis`
  (start + interval × repeats), so the card shows the confirm button.
- Sensor *open critical* re-evaluates every minute.
- Tests: 45 pytest (12 new in `tests/test_critical.py`, using freezegun),
  10 card tests unchanged and green.
- Version 0.2.0.

### Decisions in phase 2

- No wrapper script `script.benachrichtigung` (user decision): automations
  will be switched to `notification_hub.senden` directly in phase 4.
- `quelle` values: `app`, `karte` (action called with a user, i.e. from the
  UI/card), `aktion` (no user, e.g. automation).

## English names – done (before phase 3)

All public names were switched to English (user decision; no installation
uses them yet, so there is no migration):

| Before | Now |
|---|---|
| actions `senden` / `bestaetigen` / `loeschen` | `send` / `confirm` / `delete` |
| fields `titel`, `nachricht`, `empfaenger`, `kamera`, `video`, `prioritaet`, `systemnachricht`, `abstand_minuten`, `max_wiederholungen`, `im_verlauf` | `title`, `message`, `recipients`, `camera`, `video`, `priority`, `system_message`, `repeat_interval`, `max_repeats`, `save_to_history` |
| `kennung` / `zeit` / `alle` | `id` / `time` / `all` |
| priorities `leise`, `normal`, `dringend`, `kritisch` | `quiet`, `normal`, `urgent`, `critical` |
| entry fields `zeit`, `titel`, `text`, `bild`, `video`, `kamera`, `kritisch`, `system`, `prioritaet`, `kennung`, `offen_bis`, `status` (`bestaetigt`), `status_zeit` | `time`, `title`, `message`, `image`, `video`, `camera`, *(dropped)*, `system`, `priority`, `id`, `open_until`, `status` (`confirmed`), `status_time` |
| websocket payload `eintraege` | `entries` |
| ids `meldung_…`, push action `BESTAETIGT_<id>` | `notification_…`, `NOTIFICATION_HUB_CONFIRM_<id>` |
| events `notification_hub_bestaetigt` / `_unbestaetigt` with `kennung`, `titel`, `quelle` (`app`/`karte`/`aktion`), `geraet`, `benutzer_id` / `wiederholungen` | `notification_hub_confirmed` / `_unconfirmed` with `id`, `title`, `source` (`app`/`card`/`action`), `device`, `user_id` / `sends` |
| card options `titel`, `bild_tage`, `nur_admin` | `title`, `media_days`, `admin_only` (old keys still accepted) |

- Legacy service flag `kritisch: true` removed.
- The confirm button title in pushes follows the Home Assistant language
  (`Bestätigen` for German, otherwise `Confirm`).
- The card's internal JS identifiers and CSS classes stay as in the reference
  card, so its rendered HTML is still byte-identical (the test maps the data
  to the old field names for the reference card).
- The phase 4 import must map the old sensor's German fields to these names.

## Phase 3 – done

Camera: snapshot, video with later fill-in, protected media with signed
paths, cleanup, repair hint "preload stream".

- `media.py`
  - Files in `/config/notification_hub/media/`, names
    `YYYYMMDD_HHMMSS_<10 digits>.jpg|.mp4`; the id of a critical message is
    `notification_<same base>`.
  - Snapshot via `camera.async_get_image` (10 s timeout), written in the
    executor. A failed snapshot only drops the image.
  - Clip via the public action `camera.record` (`blocking=True`, duration and
    lookback from the options). The call returns once the file is written,
    which is the "recording complete" signal; then the file is checked
    (exists, size > 0). `camera.record` only writes to
    `allowlist_external_dirs`, so the media folder (only that) is added at
    runtime in `async_setup_entry`.
  - `MediaView` at `/api/notification_hub/media/{name}` (auth required, only
    names matching the pattern, `FileResponse` for range requests).
  - Push image: relative, unsigned path by default. The companion app
    prefixes the server URL it is currently connected with and authenticates
    itself (tested on iOS on 2026-12-13 over Wi-Fi and over VPN without
    Wi-Fi: relative path works, a relative *signed* path does not load). Only with the option `external_url` an
    absolute URL is sent, path signed with the content user, valid 24 h
    (critical: 24 h + rest of the repeat window). Android not tested yet.
  - `CardSigner`: websocket `list`/`subscribe` sign own media paths per
    connection (24 h) and reuse a signature until less than 12 h are left, so
    the card does not rebuild entries (running videos keep playing). The
    subscription re-sends the list every 6 h to hand out renewed signatures.
    Other paths (e.g. imported `/local/...`) are passed through unchanged;
    the store keeps unsigned paths.
  - Repair issue `preload_stream_<entity_id>` when a video is requested and
    the camera's "preload stream" is off (read from the camera preferences,
    never changed); deleted when it is on at the next video.
  - Daily cleanup at 03:17 (`async_track_time_change`), files older than
    `media_days`, file operations in the executor; history entries stay.
- `hub.py` – snapshot before the entry/push; the recording runs as a
  separate task in parallel; the clip is filled into the entry with the same
  `time` key when complete (`save_to_history: false` → nothing to fill in).
- Tests: 59 pytest (14 new in `tests/test_media.py`), card tests unchanged.
- Version 0.3.0; `requirements_test.txt` gained `PyTurboJPEG` (camera import).

### Notes / open points

- Deleting a history entry does not delete its files; the nightly cleanup
  does that after `media_days`.
- Not tested against a real camera stream (only the public APIs are used,
  with fakes in the tests). Worth a manual test with the reference
  installation's doorbell camera before phase 4.

## Next: phase 4

- Import from `sensor.benachrichtigungsverlauf` (attribute `eintraege`):
  map the German fields (`zeit`→`time`, `titel`→`title`, `text`→`message`,
  `bild`→`image`, `video`, `kamera`→`camera`, `prioritaet`→`priority` with
  values `leise/normal/dringend/kritisch`→`quiet/normal/urgent/critical`,
  `system`, `kennung`→`id`, `offen_bis`→`open_until`, `status`
  `bestaetigt`→`confirmed`, `status_zeit`→`status_time`). Keep
  `/local/snapshots/…` and `/local/clips/…` paths working, or move the files
  into the media folder.
- Done 2026-12-13: all automations of the reference installation that called
  `script.benachrichtigung` (15) now call `notification_hub.send` directly
  (fields renamed, priority values translated; triggers, conditions and
  texts unchanged). Live test of a critical notification on iOS passed
  (loud alert, repeat, confirm from the push). Dashboard card replaced by the
  user. Removed with the user's go-ahead: the four old scripts, the nightly
  cleanup automation and the inline card resource. The YAML parts (template
  sensor, recorder exclusion, `shell_command`) are removed by the user.
- Done: README screenshots. Open: HACS validation (repository topics),
  release `v1.0.0`.
