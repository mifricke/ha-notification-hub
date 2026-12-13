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

- Action and field names stay German (`senden`, `titel`, …) as specified, so
  the transition wrapper script keeps the same fields. Code, comments and
  README are English.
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
- Critical messages are sent once with full critical push data and get a
  `kennung`, but no `offen_bis` yet (so the card shows no confirm button
  until phase 2).

### Not verified locally

- hassfest and HACS validation only run in GitHub Actions.
- Nothing has been installed on the reference installation.

## Next: phase 2

Critical notifications incl. confirmation (app + card), resume after restart,
events, tests:

- Repeat loop per critical message (`abstand_minuten`, `max_wiederholungen`),
  waiting for `mobile_app_notification_action` with
  `action == BESTAETIGT_<kennung>`; tap alone must not confirm.
- On confirmation: `clear_notification` with `tag` to all recipients, history
  `status: bestaetigt` + `status_zeit`.
- Set `offen_bis` = start + interval × repeats.
- Action `bestaetigen` (all users) + `services.yaml`/translations/icon.
- Persist open critical messages in a store and resume in `async_setup_entry`.
- Events `notification_hub_bestaetigt`, `notification_hub_unbestaetigt`.
- Refresh the *open critical* sensor when `offen_bis` passes.

## Later

- Phase 3: camera snapshot, video with later fill-in (`camera.record` runs in
  parallel), protected media view with signed paths, daily cleanup, repair
  issue "preload stream".
- Phase 4: import from `sensor.benachrichtigungsverlauf`, wrapper script,
  README screenshots, HACS validation, release `v1.0.0`.
