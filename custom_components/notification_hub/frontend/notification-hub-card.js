// Notification Hub card: shows the notification history of the Notification Hub integration
// and allows deleting single entries, confirming critical notifications and cancelling
// the alarm delay of an alarm panel.
// On changes only the affected entry is rebuilt, so a playing video keeps running.
const NH_DOMAIN = 'notification_hub';

// Texts of the card. Dates and times are formatted with Intl in the user's language;
// languages without texts here fall back to English. {n} and {t} are replaced.
const NH_TEXTS = {
  de: {
    critical: 'Kritisch', urgent: 'Dringend', quiet: 'Leise', system: 'System',
    confirmed: 'Bestätigt', unconfirmed: 'Unbestätigt',
    confirm: 'Bestätigen', confirming: 'Wird bestätigt …',
    delete: 'Löschen', delete_title: 'Eintrag löschen', delete_question: 'Löschen?', download: 'Herunterladen',
    empty: 'Noch keine Benachrichtigungen.', error: 'Die Benachrichtigungszentrale ist nicht eingerichtet.',
    open_count: '{n} offen', more: 'Ältere anzeigen ({n})', show_media: 'Bild anzeigen',
    reminding_until: 'Erinnert bis {t}', reminders_over: 'Keine weiteren Erinnerungen',
    filter_all: 'Alle', filter_camera: 'Kamera', filter_critical: 'Kritisch', filter_system: 'System',
    title: 'Titel', max_entries: 'Einträge vor „Ältere anzeigen“ (leer: alle)',
    show_filters: 'Filter anzeigen', compact_older: 'Bilder älterer Tage verkleinern',
    show_download_button: 'Download-Knopf anzeigen',
    allow_delete: 'Löschen erlauben für', delete_admins: 'Administratoren', delete_all: 'Alle Benutzer', delete_none: 'Niemanden',
    stub_title: 'Benachrichtigungen',
    cancel_alarm: 'Alarm abbrechen', cancelling: 'Wird abgebrochen …', cancel_failed: 'Abbrechen fehlgeschlagen',
    code: 'Code', until_alarm: 'bis zum Alarm', alarm_due: 'Alarm wird ausgelöst',
  },
  en: {
    critical: 'Critical', urgent: 'Urgent', quiet: 'Quiet', system: 'System',
    confirmed: 'Confirmed', unconfirmed: 'Unconfirmed',
    confirm: 'Confirm', confirming: 'Confirming …',
    delete: 'Delete', delete_title: 'Delete entry', delete_question: 'Delete?', download: 'Download',
    empty: 'No notifications yet.', error: 'Notification Hub is not set up.',
    open_count: '{n} open', more: 'Show older ({n})', show_media: 'Show media',
    reminding_until: 'Reminding until {t}', reminders_over: 'No more reminders',
    filter_all: 'All', filter_camera: 'Camera', filter_critical: 'Critical', filter_system: 'System',
    title: 'Title', max_entries: 'Entries before “Show older” (empty: all)',
    show_filters: 'Show filters', compact_older: 'Shrink media of older days',
    show_download_button: 'Show download button',
    allow_delete: 'Allow deleting for', delete_admins: 'Administrators', delete_all: 'All users', delete_none: 'Nobody',
    stub_title: 'Notifications',
    cancel_alarm: 'Cancel alarm', cancelling: 'Cancelling …', cancel_failed: 'Cancelling failed',
    code: 'Code', until_alarm: 'until the alarm', alarm_due: 'Alarm is being triggered',
  },
};

// Values of allow_delete
const NH_DELETE_OPTIONS = ['admins', 'all', 'none'];

// Filter chips: key, icon and test of an entry
const NH_FILTERS = [
  ['camera', 'mdi:cctv', (e) => !!(e.image || e.video)],
  ['critical', 'mdi:alert-outline', (e) => e.priority === 'critical'],
  ['system', 'mdi:cog-outline', (e) => nhBool(e.system)],
];

function nhConfig(config) {
  const cfg = Object.assign({}, config || {});
  // Older names of the delete option: "admin_only: true/false" (up to 1.5) and
  // "show_delete_button" (1.6)
  if (!('allow_delete' in cfg)) {
    if ('show_delete_button' in cfg) cfg.allow_delete = cfg.show_delete_button;
    else if ('admin_only' in cfg) cfg.allow_delete = nhBool(cfg.admin_only) ? 'admins' : 'all';
  }
  delete cfg.admin_only;
  delete cfg.show_delete_button;
  if (!NH_DELETE_OPTIONS.includes(cfg.allow_delete)) cfg.allow_delete = 'admins';
  return Object.assign({ show_filters: true, compact_older: true, show_download_button: true }, cfg);
}
function nhLanguage(hass) {
  return String((hass && ((hass.locale && hass.locale.language) || hass.language)) || navigator.language || 'en');
}
function nhTexts(hass) {
  return NH_TEXTS[nhLanguage(hass).toLowerCase().split('-')[0]] || NH_TEXTS.en;
}
function nhFormat(text, values) {
  return text.replace(/\{(\w)\}/g, (m, k) => (k in values ? values[k] : m));
}
// 12/24 hour clock as chosen in the user profile; undefined follows the language.
function nhHour12(hass) {
  const format = hass && hass.locale && hass.locale.time_format;
  return format === '12' ? true : format === '24' ? false : undefined;
}
// File name for downloads: title and local time of the entry instead of the
// internal file name, e.g. "front-door_2026-12-14_18-42.mp4".
function nhFileName(e, url) {
  const ext = (String(url).split('?')[0].match(/\.([a-z0-9]+)$/i) || [null, 'bin'])[1].toLowerCase();
  const base = String(e.title || '').toLowerCase()
    .replace(/ä/g, 'ae').replace(/ö/g, 'oe').replace(/ü/g, 'ue').replace(/ß/g, 'ss')
    .normalize('NFKD').replace(/[̀-ͯ]/g, '')
    .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40) || 'notification';
  const time = String(e.time || '').slice(0, 16).replace('T', '_').replace(':', '-');
  return time ? `${base}_${time}.${ext}` : `${base}.${ext}`;
}
// Clip length as m:ss
function nhDuration(s) {
  const t = Math.round(s);
  return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, '0')}`;
}

function nhCapitalize(s) {
  return s ? s.charAt(0).toLocaleUpperCase() + s.slice(1) : s;
}

// Colours come from the theme where it has them; tints are mixed from them.
const NH_STYLE = `
:host {
  display: block;
  --nh-red: var(--error-color, #db4437); --nh-orange: var(--warning-color, #ff9800); --nh-green: var(--success-color, #43a047);
  --nh-line: var(--divider-color, rgba(0, 0, 0, 0.12));
  --nh-chip: color-mix(in srgb, var(--primary-text-color, #212121) 7%, transparent);
  --nh-bg: var(--ha-card-background, var(--card-background-color, #fff));
}
ha-card { padding: 16px 16px 6px; overflow: hidden; }
.head { display: flex; align-items: center; gap: 10px; margin: 0 0 12px; }
.head[hidden], .filters[hidden], .more[hidden], .pill[hidden] { display: none; }
.header { flex: 1 1 auto; min-width: 0; font-size: var(--ha-card-header-font-size, 24px); line-height: 32px; font-weight: 400; color: var(--ha-card-header-color, var(--primary-text-color)); overflow-wrap: anywhere; }
.pill { flex: 0 0 auto; display: inline-flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 600; padding: 4px 10px; border-radius: 999px; white-space: nowrap; background: color-mix(in srgb, var(--nh-red) 14%, transparent); color: var(--nh-red); }
.pill::before { content: ''; width: 7px; height: 7px; border-radius: 50%; background: var(--nh-red); }
.filters { display: flex; gap: 6px; margin: 0 0 14px; overflow-x: auto; scrollbar-width: none; }
.filters::-webkit-scrollbar { display: none; }
.chip { font: inherit; font-size: 13px; font-weight: 500; display: inline-flex; align-items: center; gap: 5px; padding: 6px 12px; border: 0; border-radius: 999px; background: var(--nh-chip); color: var(--secondary-text-color); white-space: nowrap; cursor: pointer; --mdc-icon-size: 15px; }
.chip.on { background: var(--primary-color); color: var(--text-primary-color, #fff); }
.chip b { font-weight: 600; opacity: 0.75; }
/* Open critical notifications stay pinned on top until they are confirmed. */
.alert { border-radius: 16px; padding: 14px; margin: 0 0 14px; background: linear-gradient(135deg, color-mix(in srgb, var(--nh-red) 13%, transparent), color-mix(in srgb, var(--nh-red) 5%, transparent)); border: 1px solid color-mix(in srgb, var(--nh-red) 30%, transparent); }
.alert .row { padding: 0; background: none; touch-action: auto; }
.alert .icon { background: var(--nh-red); color: #fff; box-shadow: 0 0 0 5px color-mix(in srgb, var(--nh-red) 16%, transparent); }
.alert .message { color: var(--primary-text-color); }
.alert .media { margin: 12px 0 0; }
.meta { display: flex; align-items: center; gap: 5px; margin-top: 6px; font-size: 12px; color: var(--secondary-text-color); --mdc-icon-size: 14px; }
.confirm { font: inherit; font-size: 14px; font-weight: 600; width: 100%; display: flex; align-items: center; justify-content: center; gap: 6px; margin-top: 12px; padding: 11px; border: 0; border-radius: 12px; background: var(--nh-red); color: #fff; cursor: pointer; --mdc-icon-size: 18px; }
.confirm[disabled] { opacity: 0.5; cursor: default; }
/* Running alarm delay of an alarm panel: countdown, optional code and cancel button. */
.countdown { margin-top: 12px; }
.remain { display: flex; align-items: baseline; gap: 8px; }
.remain b { font-size: 28px; line-height: 34px; font-weight: 700; font-variant-numeric: tabular-nums; color: var(--nh-red); }
.remain span { font-size: 13px; color: var(--secondary-text-color); }
.bar { height: 6px; margin-top: 6px; border-radius: 3px; overflow: hidden; background: color-mix(in srgb, var(--nh-red) 15%, transparent); }
.fill { height: 100%; width: 100%; border-radius: 3px; background: var(--nh-red); transition: width 1s linear; }
.cancel-row { display: flex; gap: 8px; margin-top: 12px; }
.cancel-row .confirm { margin-top: 0; flex: 1 1 auto; }
.code { font: inherit; font-size: 15px; letter-spacing: 0.15em; flex: 0 0 auto; width: 7.5em; box-sizing: border-box; padding: 0 12px; border: 1px solid color-mix(in srgb, var(--nh-red) 30%, transparent); border-radius: 12px; background: var(--nh-bg); color: var(--primary-text-color); }
.code:focus { outline: 2px solid var(--nh-red); outline-offset: 1px; }
.nh-error { margin-top: 8px; font-size: 13px; color: var(--nh-red); }
.nh-error[hidden] { display: none; }
.i-alarm { animation: nh-pulse 1.4s ease-in-out infinite; }
@keyframes nh-pulse { 50% { box-shadow: 0 0 0 10px color-mix(in srgb, var(--nh-red) 0%, transparent); } }
@media (prefers-reduced-motion: reduce) { .i-alarm { animation: none; } .fill { transition: none; } .loader i { animation-duration: 2.4s; } }
h3 { display: flex; align-items: center; gap: 10px; font-size: 12px; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: var(--secondary-text-color); margin: 6px 2px 2px; }
h3::after { content: ''; flex: 1; height: 1px; background: var(--nh-line); }
.list .entry { margin: 0 0 10px; }
.entry.removing { opacity: 0.35; pointer-events: none; }
/* Touch: swiping a row to the left slides its content away and lets a delete button
   grow in from the right; --nh-reveal is its width, --nh-p the progress 0..1. */
.swipe { position: relative; overflow: hidden; margin: 2px 0; --nh-reveal: 0px; --nh-p: 0; }
.swipe-del { position: absolute; right: 0; top: 6px; bottom: 6px; width: var(--nh-reveal); overflow: hidden; border-radius: 12px; opacity: calc(0.35 + var(--nh-p) * 0.65); transform: scale(calc(0.9 + var(--nh-p) * 0.1)); transform-origin: right center; pointer-events: none; transition: width 0.2s ease, opacity 0.2s ease, transform 0.2s ease; }
.swipe.open .swipe-del { pointer-events: auto; }
.swipe-btn { font: inherit; font-size: 13px; font-weight: 600; width: 100%; height: 100%; display: flex; align-items: center; justify-content: center; gap: 6px; padding: 0; border: 0; border-radius: 12px; background: var(--nh-red); color: #fff; white-space: nowrap; cursor: pointer; --mdc-icon-size: 18px; }
.swipe-btn span { display: none; }
.swipe.full .swipe-btn span { display: inline; }
.row { position: relative; display: flex; gap: 12px; align-items: flex-start; padding: 10px 2px; touch-action: pan-y; transition: transform 0.2s ease; }
.swipe.dragging .row, .swipe.dragging .swipe-del { transition: none; }
.icon { flex: 0 0 38px; width: 38px; height: 38px; border-radius: 12px; display: flex; align-items: center; justify-content: center; --mdc-icon-size: 20px; }
.i-camera { background: color-mix(in srgb, var(--primary-color) 14%, transparent); color: var(--primary-color); }
.i-normal { background: rgba(255, 193, 7, 0.18); color: #b28704; }
.i-critical { background: color-mix(in srgb, var(--nh-red) 14%, transparent); color: var(--nh-red); }
.i-urgent { background: color-mix(in srgb, var(--nh-orange) 16%, transparent); color: var(--nh-orange); }
.i-ok { background: color-mix(in srgb, var(--nh-green) 15%, transparent); color: var(--nh-green); }
.i-system, .i-quiet { background: var(--nh-chip); color: var(--secondary-text-color); }
.content { flex: 1 1 auto; min-width: 0; font-size: 14px; line-height: 1.35; overflow-wrap: anywhere; }
.headline { display: flex; flex-wrap: wrap; align-items: center; gap: 3px 6px; }
.title { font-size: 15px; font-weight: 600; }
/* Line breaks of the message are kept, runs of spaces still collapse. */
.message { white-space: pre-line; color: var(--secondary-text-color); margin-top: 1px; }
.badge { font-size: 10.5px; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; padding: 2px 6px; border-radius: 6px; }
.b-critical { background: color-mix(in srgb, var(--nh-red) 14%, transparent); color: var(--nh-red); }
.b-urgent { background: color-mix(in srgb, var(--nh-orange) 16%, transparent); color: var(--nh-orange); }
.b-confirmed { background: color-mix(in srgb, var(--nh-green) 15%, transparent); color: var(--nh-green); }
.b-quiet, .b-system, .b-unconfirmed { background: var(--nh-chip); color: var(--secondary-text-color); }
.side { flex: 0 0 auto; display: flex; flex-direction: column; align-items: flex-end; gap: 4px; }
.time { white-space: nowrap; color: var(--secondary-text-color); font-size: 12px; line-height: 20px; }
/* Mouse: the delete button shows while the pointer is over the entry; two clicks delete. */
.when { position: relative; display: flex; align-items: center; }
.delete { position: absolute; right: 100%; top: 50%; transform: translateY(-50%); margin-right: 4px; font: inherit; font-size: 12px; font-weight: 700; display: flex; align-items: center; gap: 4px; padding: 3px 5px; border: 0; border-radius: 8px; background: var(--nh-bg); white-space: nowrap; color: var(--secondary-text-color); cursor: pointer; --mdc-icon-size: 18px; opacity: 0; transition: opacity 0.15s; }
.entry:hover .delete, .delete:focus-visible { opacity: 0.8; }
.delete span { display: none; }
.delete.armed { background: color-mix(in srgb, var(--nh-red) 14%, var(--nh-bg)); color: var(--nh-red); opacity: 1; }
.delete.armed span { display: inline; }
@media (hover: none), (pointer: coarse) { .delete:not(.armed) { display: none; } }
/* Older days: a small preview that opens the full image or clip. */
.thumb { position: relative; display: block; width: 64px; height: 40px; padding: 0; border: 0; border-radius: 8px; overflow: hidden; background: #000; color: #fff; cursor: pointer; --mdc-icon-size: 18px; }
.thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
.thumb .mini { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; background: rgba(0, 0, 0, 0.25); }
.media { display: block; position: relative; margin: 0 2px 12px 52px; border-radius: 14px; overflow: hidden; }
.media .open { display: block; }
.media img, .media video { width: 100%; aspect-ratio: 16 / 9; object-fit: cover; display: block; }
.media video { background: #000; }
.shade { position: absolute; left: 0; right: 0; bottom: 0; height: 45%; background: linear-gradient(transparent, rgba(0, 0, 0, 0.55)); pointer-events: none; }
.cap { position: absolute; left: 10px; right: 10px; bottom: 8px; display: flex; justify-content: space-between; align-items: center; gap: 8px; color: #fff; font-size: 12px; font-weight: 500; pointer-events: none; --mdc-icon-size: 14px; }
.cap span { display: inline-flex; align-items: center; gap: 5px; min-width: 0; }
.dur { padding: 3px 7px; border-radius: 8px; background: rgba(0, 0, 0, 0.45); }
.dur:empty { display: none; }
/* Glass buttons on the media */
.download, .play span, .loader { color: #fff; background: rgba(0, 0, 0, 0.3); border: 1px solid rgba(255, 255, 255, 0.3); -webkit-backdrop-filter: blur(10px); backdrop-filter: blur(10px); }
/* Download button in the top right corner of a snapshot or clip; hidden while a clip plays. */
.download { position: absolute; top: 8px; right: 8px; z-index: 2; width: 32px; height: 32px; box-sizing: border-box; border-radius: 10px; display: flex; align-items: center; justify-content: center; --mdc-icon-size: 18px; -webkit-tap-highlight-color: transparent; }
.video.playing .download, .video.seeking .download { display: none; }
.video.playing .cap, .video.seeking .cap, .video.playing .shade, .video.seeking .shade { display: none; }
.video { position: relative; cursor: pointer; -webkit-tap-highlight-color: transparent; touch-action: pan-y; user-select: none; -webkit-user-select: none; -webkit-touch-callout: none; }
.play { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; pointer-events: none; }
.play span { width: 56px; height: 56px; box-sizing: border-box; border-radius: 50%; display: flex; align-items: center; justify-content: center; --mdc-icon-size: 32px; }
.video.playing .play, .video.seeking .play { display: none; }
/* Three pulsing dots while the clip loads or buffers; shown after a short delay so fast clips do not flash it. */
.loader { position: absolute; top: 50%; left: 50%; transform: translate(-50%, -50%); display: none; align-items: center; gap: 7px; height: 36px; padding: 0 16px; box-sizing: border-box; border-radius: 999px; pointer-events: none; }
.video.loading .loader { display: flex; animation: nh-show 0.2s 0.3s both; }
.loader i { width: 8px; height: 8px; border-radius: 50%; background: #fff; animation: nh-dot 1.2s ease-in-out infinite; }
.loader i:nth-child(2) { animation-delay: 0.15s; }
.loader i:nth-child(3) { animation-delay: 0.3s; }
@keyframes nh-show { from { opacity: 0; } to { opacity: 1; } }
@keyframes nh-dot { 0%, 80%, 100% { opacity: 0.35; transform: translateY(0) scale(0.85); } 40% { opacity: 1; transform: translateY(-4px) scale(1); } }
.video.seeking .loader { display: none; }
.video .preview { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; pointer-events: none; }
.video.started .preview { display: none; }
.track { position: absolute; left: 0; right: 0; bottom: 0; height: 3px; background: rgba(255, 255, 255, 0.18); opacity: 0; transition: opacity 0.2s, height 0.15s; pointer-events: none; }
.progress { position: absolute; left: 0; top: 0; bottom: 0; width: 0; background: rgba(255, 255, 255, 0.6); }
.video.playing .track, .video.seeking .track { opacity: 1; }
.video.seeking .track { height: 6px; }
.more { font: inherit; font-size: 13px; font-weight: 600; display: block; width: 100%; padding: 10px 0; border: 0; background: none; color: var(--primary-color); cursor: pointer; }
.empty { color: var(--secondary-text-color); padding: 4px 2px 12px; }
`;

// Horizontal movement in CSS pixels before a touch on the video counts as seeking
const NH_SEEK_THRESHOLD = 16;
// How far a swiped row moves to reveal its delete button, the gap between row and
// button, and the movement that starts a swipe
const NH_SWIPE_OPEN = 112;
const NH_SWIPE_GAP = 8;
const NH_SWIPE_THRESHOLD = 10;

function nhEscape(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
function nhBool(v) {
  return v === true || v === 'true' || v === 'True' || v === 1 || v === '1';
}
function nhDay(d) {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
}
function nhAlarm(e) {
  return e.kind === 'alarm';
}
// Pinned on top: running alarm delays and critical notifications nobody confirmed
function nhOpen(e) {
  return nhAlarm(e) ? !e.status : !!e.id && e.status !== 'confirmed';
}
// Remaining time of an alarm delay: 0:23, 1:05
function nhRemaining(ms) {
  const s = Math.ceil(ms / 1000);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

class NotificationHubCard extends HTMLElement {
  setConfig(config) {
    this._cfg = nhConfig(config);
    if (!this.shadowRoot) {
      this._filter = 'all';
      this._expanded = new Set();
      this._showAll = false;
      this.attachShadow({ mode: 'open' });
      this.shadowRoot.innerHTML = `<style>${NH_STYLE}</style><ha-card>
        <div class="head"><div class="header"></div><span class="pill" hidden></span></div>
        <div class="filters" hidden></div><div class="pinned"></div><div class="list"></div>
        <button class="more" data-action="more" hidden></button></ha-card>`;
      this.shadowRoot.addEventListener('click', (ev) => this._click(ev));
      // Enter in the code field cancels the alarm delay
      this.shadowRoot.addEventListener('keydown', (ev) => {
        const input = ev.composedPath()[0];
        if (ev.key !== 'Enter' || !input.classList || !input.classList.contains('code')) return;
        ev.preventDefault();
        this._cancelAlarm(input.closest('.entry').querySelector('[data-action="cancel-alarm"]'), nhTexts(this._hass));
      });
      // Own, minimal video controls instead of the iOS overlays: tap = play/pause.
      const status = (ev) => {
        const v = ev.target;
        if (!v || v.tagName !== 'VIDEO') return;
        const box = v.parentNode;
        if (ev.type === 'loadedmetadata' || ev.type === 'durationchange') {
          const dur = box.querySelector('.dur');
          if (dur && isFinite(v.duration) && v.duration > 0) dur.innerHTML = `<ha-icon icon="mdi:play"></ha-icon>${nhDuration(v.duration)}`;
          return;
        }
        box.classList.toggle('playing', !v.paused && !v.ended);
        // Loading: from the tap until the first frame, and again while the clip buffers.
        if (ev.type === 'play' || ev.type === 'waiting') box.classList.toggle('loading', !v.paused && !v.ended);
        if (['playing', 'pause', 'ended', 'error'].includes(ev.type)) box.classList.remove('loading');
        // Hide the snapshot only once the video shows a frame (no black flash).
        if (ev.type === 'playing' || ev.type === 'seeked') box.classList.add('started');
        // At the end the snapshot comes back until the next tap starts the video again.
        if (ev.type === 'ended') box.classList.remove('started');
        const bar = box.querySelector('.progress');
        if (bar) bar.style.width = v.duration && !v.ended ? `${(v.currentTime / v.duration) * 100}%` : '0';
      };
      ['play', 'playing', 'waiting', 'pause', 'ended', 'error', 'seeked', 'timeupdate', 'loadedmetadata', 'durationchange']
        .forEach((t) => this.shadowRoot.addEventListener(t, status, true));
      // Tap anywhere on the video = play/pause (click event, see _click), horizontal
      // swipe = seek. Taps go through the click event because it tolerates a slightly
      // moving finger, while pointer events end in pointercancel as soon as the browser
      // starts to scroll. Only a clearly horizontal movement starts seeking.
      // A horizontal swipe on the row of an entry (touch only) reveals its delete button.
      const sr = this.shadowRoot;
      let drag = null;
      let rowDrag = null;
      const seek = (d, x) => {
        const r = d.box.getBoundingClientRect();
        const f = Math.min(1, Math.max(0, (x - r.left) / r.width));
        d.box.querySelector('.progress').style.width = `${f * 100}%`;
        if (d.v.duration) d.v.currentTime = f * d.v.duration;
      };
      const has = (el, cls) => el.classList && el.classList.contains(cls);
      sr.addEventListener('pointerdown', (ev) => {
        const path = ev.composedPath();
        if (path.some((el) => has(el, 'download'))) return;
        const box = path.find((el) => has(el, 'video'));
        if (box) {
          drag = { box, v: box.querySelector('video'), x: ev.clientX, y: ev.clientY, id: ev.pointerId, seeking: false, wasPlaying: false };
          return;
        }
        const swipe = path.find((el) => has(el, 'swipe'));
        if (!swipe || ev.pointerType === 'mouse' || !swipe.querySelector('.swipe-del') || path.some((el) => has(el, 'swipe-del'))) return;
        rowDrag = { swipe, row: swipe.querySelector('.row'), x: ev.clientX, y: ev.clientY, id: ev.pointerId,
          base: swipe.classList.contains('open') ? -NH_SWIPE_OPEN : 0, pos: 0, active: false };
      });
      sr.addEventListener('pointermove', (ev) => {
        if (rowDrag && ev.pointerId === rowDrag.id) {
          const d = rowDrag;
          const dx = ev.clientX - d.x;
          if (!d.active) {
            if (Math.abs(dx) < NH_SWIPE_THRESHOLD) return;
            if (Math.abs(ev.clientY - d.y) * 2 > Math.abs(dx)) { rowDrag = null; return; }
            d.active = true;
            d.swipe.classList.add('dragging');
            try { d.row.setPointerCapture(ev.pointerId); } catch (e) { /* ignore */ }
          }
          d.pos = Math.min(0, Math.max(-NH_SWIPE_OPEN * 1.25, d.base + dx));
          this._swipeTo(d.swipe, d.pos);
          return;
        }
        if (!drag || ev.pointerId !== drag.id) return;
        const dx = ev.clientX - drag.x;
        if (!drag.seeking) {
          if (Math.abs(dx) < NH_SEEK_THRESHOLD) return;
          if (Math.abs(ev.clientY - drag.y) * 2 > Math.abs(dx)) { drag = null; return; }
          drag.seeking = true;
          drag.wasPlaying = !drag.v.paused && !drag.v.ended;
          drag.v.pause();
          drag.box.classList.add('seeking');
          try { drag.box.setPointerCapture(ev.pointerId); } catch (e) { /* ignore */ }
          if (!drag.v.duration) { drag.v.preload = 'auto'; drag.v.load(); }
        }
        seek(drag, ev.clientX);
      });
      const end = (ev) => {
        if (rowDrag && ev.pointerId === rowDrag.id) {
          const d = rowDrag;
          rowDrag = null;
          if (d.active) {
            d.swipe.classList.remove('dragging');
            this._swipeEnded = Date.now();
            this._setSwipe(d.swipe, ev.type === 'pointerup' && d.pos < -NH_SWIPE_OPEN / 2);
          }
          return;
        }
        if (!drag || ev.pointerId !== drag.id) return;
        const d = drag;
        drag = null;
        if (d.seeking) {
          d.box.classList.remove('seeking');
          // The click that follows the end of a swipe must not toggle playback
          this._seekEnded = Date.now();
          if (d.wasPlaying) d.v.play().catch(() => {});
        }
      };
      sr.addEventListener('pointerup', end);
      sr.addEventListener('pointercancel', end);
    }
    this.shadowRoot.querySelector('.header').textContent = this._cfg.title || '';
    if (this._hass) this._mayDelete = this._deleteAllowed(this._hass);
    this._render();
  }

  // Whether this user may delete entries. The integration checks the
  // permission again on the server (option "Deleting only for administrators").
  _deleteAllowed(hass) {
    const mode = this._cfg ? this._cfg.allow_delete : 'admins';
    if (mode === 'none') return false;
    return mode === 'all' || !!(hass.user && hass.user.is_admin);
  }

  set hass(hass) {
    this._hass = hass;
    const mayDelete = this._deleteAllowed(hass);
    const locale = `${nhLanguage(hass)}|${nhHour12(hass)}`;
    if (mayDelete !== this._mayDelete || locale !== this._locale) {
      this._mayDelete = mayDelete;
      this._locale = locale;
      this._render();
    }
    this._subscribe();
  }

  // Subscribe to the history of the integration. The server sends the full list
  // right away and again after every change; the frontend connection restores the
  // subscription after a reconnect.
  _subscribe() {
    if (this._subscription || !this._hass || !this._hass.connection || !this.isConnected) return;
    // After a failed subscription (integration not set up) retry at most every 30 s.
    if (this._failedAt && Date.now() - this._failedAt < 30000) return;
    this._subscription = this._hass.connection.subscribeMessage((msg) => {
      this._failed = false;
      this._failedAt = 0;
      this._entries = msg.entries;
      this._render();
    }, { type: `${NH_DOMAIN}/subscribe` });
    this._subscription.catch(() => {
      this._subscription = null;
      this._failed = true;
      this._failedAt = Date.now();
      this._render();
    });
  }

  _unsubscribe() {
    const subscription = this._subscription;
    this._subscription = null;
    if (subscription) subscription.then((unsub) => unsub()).catch(() => {});
  }

  // Re-check once a minute: relative times, expired reminders and the day headings.
  connectedCallback() {
    this._clock = setInterval(() => this._render(), 60000);
    this._subscribe();
  }
  disconnectedCallback() {
    clearInterval(this._clock);
    clearInterval(this._tick);
    this._tick = null;
    this._unsubscribe();
  }

  static getConfigElement() { return document.createElement('notification-hub-card-editor'); }
  static getStubConfig(hass) { return { title: nhTexts(hass).stub_title }; }

  getCardSize() { return 8; }
  getGridOptions() { return { columns: 'full', rows: 'auto' }; }

  // Day heading: "Today", "Yesterday" or the date, in the user's language.
  _dayLabel(t, today) {
    const lang = nhLanguage(this._hass);
    const diff = Math.round((today - nhDay(t)) / 86400000);
    if (diff === 0 || diff === 1) {
      return nhCapitalize(new Intl.RelativeTimeFormat(lang, { numeric: 'auto' }).format(-diff, 'day'));
    }
    return t.toLocaleDateString(lang, { year: 'numeric', month: '2-digit', day: '2-digit' });
  }

  _clockLabel(t) {
    const lang = nhLanguage(this._hass);
    const hour12 = nhHour12(this._hass);
    // Two-digit hours on the 24 h clock (09:05), single digits on the 12 h clock (9:05 PM)
    const cycle = new Intl.DateTimeFormat(lang, { hour: 'numeric', hour12 }).resolvedOptions().hourCycle;
    const twelve = cycle === 'h11' || cycle === 'h12';
    return t.toLocaleTimeString(lang, { hour: twelve ? 'numeric' : '2-digit', minute: '2-digit', hour12 });
  }

  _fullLabel(t) {
    const lang = nhLanguage(this._hass);
    return `${t.toLocaleDateString(lang, { day: 'numeric', month: 'short' })} ${this._clockLabel(t)}`;
  }

  // Time of an entry: relative within the last hour ("5 min ago"), else the clock time
  // (the day heading gives the date); pinned entries without heading also show the date.
  _timeLabel(t, full, now) {
    const lang = nhLanguage(this._hass);
    const age = (now - t) / 60000;
    if (age >= 0 && age < 60) {
      const rtf = new Intl.RelativeTimeFormat(lang, { numeric: 'auto', style: 'short' });
      return age < 1 ? nhCapitalize(rtf.format(0, 'second')) : rtf.format(-Math.floor(age), 'minute');
    }
    return full && nhDay(t) !== nhDay(now) ? this._fullLabel(t) : this._clockLabel(t);
  }

  _icon(e) {
    if (nhAlarm(e)) {
      // Running delay pulses; afterwards green when disarmed, red when triggered
      const cls = !e.status ? 'i-critical i-alarm' : ({ disarmed: 'i-ok', triggered: 'i-critical' }[e.status] || 'i-system');
      return `<div class="icon ${cls}"><ha-icon icon="${nhEscape(e.icon || 'mdi:shield-alert')}"></ha-icon></div>`;
    }
    // Kept in step with auto_icon in sender.py, which sends the same symbol in the push
    const prio = e.priority || 'normal';
    let icon = 'mdi:bell-outline', iconClass = 'i-normal';
    if (prio === 'critical') {
      if (e.id && e.status === 'confirmed') { icon = 'mdi:check-circle-outline'; iconClass = 'i-ok'; }
      else { icon = 'mdi:alert-octagon'; iconClass = 'i-critical'; }
    }
    else if (e.image || e.video) { icon = 'mdi:cctv'; iconClass = 'i-camera'; }
    else if (prio === 'urgent') { icon = 'mdi:alert-circle-outline'; iconClass = 'i-urgent'; }
    else if (nhBool(e.system)) { icon = 'mdi:cog-outline'; iconClass = 'i-system'; }
    else if (prio === 'quiet') { icon = 'mdi:bell-sleep-outline'; iconClass = 'i-quiet'; }
    // An icon given when sending replaces the symbol; the colour stays by priority.
    if (e.icon) icon = e.icon;
    return `<div class="icon ${iconClass}"><ha-icon icon="${nhEscape(icon)}"></ha-icon></div>`;
  }

  _badges(e, tx, now) {
    // The text of an alarm delay tells how it ended
    if (nhAlarm(e)) return '';
    const prio = e.priority || 'normal';
    let badges = '';
    if (prio === 'critical') badges += `<span class="badge b-critical">${tx.critical}</span>`;
    else if (prio === 'urgent') badges += `<span class="badge b-urgent">${tx.urgent}</span>`;
    else if (prio === 'quiet') badges += `<span class="badge b-quiet">${tx.quiet}</span>`;
    if (nhBool(e.system)) badges += `<span class="badge b-system">${tx.system}</span>`;
    if (e.id) {
      if (e.status === 'confirmed') badges += `<span class="badge b-confirmed">${tx.confirmed}</span>`;
      // Unconfirmed stays confirmable after the repeat window; only the badge tells it ran out.
      else if (e.open_until && new Date(e.open_until) <= now) badges += `<span class="badge b-unconfirmed">${tx.unconfirmed}</span>`;
    }
    return badges;
  }

  // Full-size snapshot or clip with camera name, clip length and download button.
  _media(e, tx) {
    // Clip if there is one, otherwise the snapshot
    const file = nhBool(this._cfg.show_download_button) ? e.video || e.image : '';
    const download = file ? `<a class="download" data-action="download" href="${nhEscape(file)}" download="${nhEscape(nhFileName(e, file))}" title="${tx.download}" aria-label="${tx.download}"><ha-icon icon="mdi:download"></ha-icon></a>` : '';
    const state = e.camera && this._hass && this._hass.states && this._hass.states[e.camera];
    const camera = (state && state.attributes && state.attributes.friendly_name) || '';
    const cap = camera || e.video
      ? `<div class="shade"></div><div class="cap"><span>${camera ? `<ha-icon icon="mdi:cctv"></ha-icon>${nhEscape(camera)}` : ''}</span>${e.video ? '<span class="dur"></span>' : ''}</div>`
      : '';
    if (e.video) {
      return `<div class="media video" data-action="video"><video src="${nhEscape(e.video)}"${e.image ? ` poster="${nhEscape(e.image)}"` : ''} playsinline webkit-playsinline muted preload="metadata" disablepictureinpicture disableremoteplayback></video>${e.image ? `<img class="preview" src="${nhEscape(e.image)}" loading="lazy" alt="">` : ''}${cap}<div class="play"><span><ha-icon icon="mdi:play"></ha-icon></span></div><div class="loader"><i></i><i></i><i></i></div><div class="track"><div class="progress"></div></div>${download}</div>`;
    }
    if (e.image) {
      return `<div class="media image"><a class="open" href="${nhEscape(e.image)}" target="_blank"><img src="${nhEscape(e.image)}" loading="lazy"></a>${cap}${download}</div>`;
    }
    return '';
  }

  _text(e, badges) {
    return `<div class="headline"><span class="title">${nhEscape(e.title)}</span>${badges}</div><div class="message">${nhEscape(String(e.message == null ? '' : e.message).trim())}</div>`;
  }

  _pinnedPart(e, tx, now) {
    const until = e.open_until ? new Date(e.open_until) : null;
    const meta = until && !isNaN(until) && until > now
      ? nhFormat(tx.reminding_until, { t: this._clockLabel(until) })
      : tx.reminders_over;
    return { key: 'p:' + e.time, time: e.time, cls: 'entry alert', html: `<div class="row">${this._icon(e)}
        <div class="content">${this._text(e, this._badges(e, tx, now))}
          <div class="meta"><ha-icon icon="mdi:repeat"></ha-icon><span class="time" data-t="${nhEscape(e.time)}" data-full="1"></span>·<span>${nhEscape(meta)}</span></div></div></div>
      ${this._media(e, tx)}
      <button class="confirm" data-action="confirm" data-id="${nhEscape(e.id)}"><ha-icon icon="mdi:check"></ha-icon>${tx.confirm}</button>` };
  }

  // Running alarm delay: the server gives the end, the card counts down every second
  // (see _countdowns) without rebuilding the entry, so a typed code is kept.
  _alarmPart(e, tx) {
    const code = nhBool(e.code_needed)
      ? `<input class="code" type="password" inputmode="numeric" autocomplete="off" placeholder="${tx.code}" aria-label="${tx.code}">`
      : '';
    return { key: 'a:' + e.time, time: e.time, cls: 'entry alert alarm', html: `<div class="row">${this._icon(e)}
        <div class="content">${this._text(e, '')}</div></div>
      <div class="countdown" data-until="${nhEscape(e.open_until)}" data-start="${nhEscape(e.time)}"><div class="remain"><b></b><span>${tx.until_alarm}</span></div><div class="bar"><div class="fill"></div></div></div>
      <div class="cancel-row">${code}<button class="confirm" data-action="cancel-alarm" data-id="${nhEscape(e.id)}"><ha-icon icon="mdi:shield-off-outline"></ha-icon><span>${tx.cancel_alarm}</span></button></div>
      <div class="nh-error" hidden></div>` };
  }

  // Updates the remaining time and the bar of running alarm delays
  _countdowns(now) {
    const boxes = this.shadowRoot.querySelectorAll('.countdown[data-until]');
    const tx = nhTexts(this._hass);
    boxes.forEach((box) => {
      const until = new Date(box.dataset.until).getTime();
      const start = new Date(box.dataset.start).getTime();
      if (isNaN(until)) return;
      const left = Math.max(0, until - now);
      box.querySelector('b').textContent = left > 0 ? nhRemaining(left) : '0:00';
      box.querySelector('.remain span').textContent = left > 0 ? tx.until_alarm : tx.alarm_due;
      const total = until - start;
      box.querySelector('.fill').style.width = `${total > 0 ? Math.min(100, (left / total) * 100) : 0}%`;
    });
    if (boxes.length && !this._tick) this._tick = setInterval(() => this._countdowns(Date.now()), 1000);
    if (!boxes.length && this._tick) { clearInterval(this._tick); this._tick = null; }
  }

  _entryPart(e, tx, now, older) {
    const hasMedia = !!(e.image || e.video);
    const compact = older && hasMedia && nhBool(this._cfg.compact_older) && !this._expanded.has(e.time);
    const thumb = compact
      ? `<button class="thumb" data-action="expand" title="${tx.show_media}" aria-label="${tx.show_media}">${e.image ? `<img src="${nhEscape(e.image)}" loading="lazy" alt="">` : ''}${e.video ? '<span class="mini"><ha-icon icon="mdi:play"></ha-icon></span>' : ''}</button>`
      : '';
    const del = this._mayDelete;
    return { key: 'e:' + e.time, time: e.time, cls: 'entry', html: `<div class="swipe">
        ${del ? `<div class="swipe-del"><button class="swipe-btn" data-action="delete-now" aria-label="${tx.delete}"><ha-icon icon="mdi:delete-outline"></ha-icon><span>${tx.delete}</span></button></div>` : ''}
        <div class="row">${this._icon(e)}
          <div class="content">${this._text(e, this._badges(e, tx, now))}</div>
          <div class="side"><div class="when">${del ? `<button class="delete" data-action="delete" title="${tx.delete_title}"><span>${tx.delete_question}</span><ha-icon icon="mdi:delete-outline"></ha-icon></button>` : ''}<span class="time" data-t="${nhEscape(e.time)}"></span></div>${thumb}</div></div></div>
      ${compact ? '' : this._media(e, tx)}` };
  }

  // What to show: pinned open critical notifications, filter chips, the list
  // (day headings and entries, each with key and HTML) and the number of hidden ones.
  _model() {
    const tx = nhTexts(this._hass);
    // The integration decides how long entries are kept; the card can show fewer.
    const all = (Array.isArray(this._entries) ? this._entries : []).filter((e) => !isNaN(new Date(e.time)));
    const now = new Date();
    const today = nhDay(now);
    // Alarm delays first: they end within seconds
    const pinnedEntries = [...all.filter((e) => nhOpen(e) && nhAlarm(e)), ...all.filter((e) => nhOpen(e) && !nhAlarm(e))];
    const rest = all.filter((e) => !nhOpen(e));
    // Chips only for kinds that occur; an empty filter falls back to "All"
    const chips = NH_FILTERS.filter(([key, , test]) => rest.some(test));
    if (!chips.some(([key]) => key === this._filter)) this._filter = 'all';
    const active = NH_FILTERS.find(([key]) => key === this._filter);
    const shown = active ? rest.filter(active[2]) : rest;
    const limit = Math.floor(Number(this._cfg.max_entries)) || 0;
    const list = limit > 0 && !this._showAll ? shown.slice(0, limit) : shown;
    const parts = [];
    let lastDay = null;
    list.forEach((e) => {
      const t = new Date(e.time);
      const label = this._dayLabel(t, today);
      if (label !== lastDay) {
        parts.push({ key: 'day:' + label, html: label });
        lastDay = label;
      }
      parts.push(this._entryPart(e, tx, now, nhDay(t) !== today));
    });
    if (!parts.length && !pinnedEntries.length) parts.push({ key: 'empty', cls: 'empty', html: this._failed ? tx.error : tx.empty });
    const filters = nhBool(this._cfg.show_filters) && chips.length
      ? [['all', '', null], ...chips].map(([key, icon]) => `<button class="chip${key === this._filter ? ' on' : ''}" data-action="filter" data-filter="${key}">${icon ? `<ha-icon icon="${icon}"></ha-icon>` : ''}${tx['filter_' + key]}${key === 'all' ? ` <b>${rest.length}</b>` : ''}</button>`).join('')
      : '';
    return {
      tx, now, filters, parts, hidden: shown.length - list.length,
      pinned: pinnedEntries.map((e) => (nhAlarm(e) ? this._alarmPart(e, tx) : this._pinnedPart(e, tx, now))),
    };
  }

  // Reconciles the shown elements of a container with the wanted parts: unchanged
  // ones stay in place, only new or changed entries are rebuilt, deleted ones are removed.
  _reconcile(box, parts) {
    const old = new Map();
    Array.from(box.children).forEach((n) => old.set(n._nhKey, n));
    let pos = 0;
    parts.forEach((part) => {
      let n = old.get(part.key);
      if (n && n._nhHtml === part.html) {
        old.delete(part.key);
      } else {
        if (part.key.startsWith('day:')) {
          n = document.createElement('h3');
          n.textContent = part.html;
        } else {
          n = document.createElement('div');
          n.className = part.cls;
          if (part.time) n.dataset.time = part.time;
          n.innerHTML = part.html;
        }
        n._nhKey = part.key;
        n._nhHtml = part.html;
      }
      const current = box.children[pos];
      if (current !== n) box.insertBefore(n, current || null);
      pos += 1;
    });
    old.forEach((n) => { if (n.parentNode === box) n.remove(); });
    while (box.children.length > pos) box.lastElementChild.remove();
  }

  _render() {
    if (!this.shadowRoot || !this._cfg) return;
    const sr = this.shadowRoot;
    const m = this._model();
    const pill = sr.querySelector('.pill');
    pill.textContent = m.pinned.length ? nhFormat(m.tx.open_count, { n: m.pinned.length }) : '';
    pill.hidden = !m.pinned.length;
    sr.querySelector('.head').hidden = !this._cfg.title && !m.pinned.length;
    const filters = sr.querySelector('.filters');
    if (filters._nhHtml !== m.filters) {
      filters.innerHTML = m.filters;
      filters._nhHtml = m.filters;
    }
    filters.hidden = !m.filters;
    this._reconcile(sr.querySelector('.pinned'), m.pinned);
    this._reconcile(sr.querySelector('.list'), m.parts);
    if (this.isConnected) this._countdowns(m.now.getTime());
    const more = sr.querySelector('.more');
    more.textContent = m.hidden > 0 ? nhFormat(m.tx.more, { n: m.hidden }) : '';
    more.hidden = !(m.hidden > 0);
    // Times change every minute without rebuilding the entries (a playing clip keeps running)
    sr.querySelectorAll('.time[data-t]').forEach((el) => {
      const t = new Date(el.dataset.t);
      const label = this._timeLabel(t, !!el.dataset.full, m.now);
      if (el.textContent !== label) el.textContent = label;
      el.title = this._fullLabel(t);
    });
  }

  // Moves the row content and sizes the delete button that grows in from the right
  _swipeTo(swipe, pos) {
    swipe.querySelector('.row').style.transform = pos ? `translateX(${pos}px)` : '';
    swipe.style.setProperty('--nh-reveal', `${Math.max(0, -pos - NH_SWIPE_GAP)}px`);
    swipe.style.setProperty('--nh-p', String(Math.min(1, -pos / NH_SWIPE_OPEN)));
    // The label only once the button is (nearly) fully revealed
    swipe.classList.toggle('full', -pos >= NH_SWIPE_OPEN * 0.85);
  }

  _setSwipe(swipe, open) {
    if (open) this.shadowRoot.querySelectorAll('.swipe.open').forEach((s) => { if (s !== swipe) this._setSwipe(s, false); });
    swipe.classList.toggle('open', open);
    this._swipeTo(swipe, open ? -NH_SWIPE_OPEN : 0);
  }

  // Cancels an alarm delay; with a code field the code must be entered first
  _cancelAlarm(btn, tx) {
    if (!this._hass || btn.disabled) return;
    const box = btn.closest('.entry');
    const input = box.querySelector('input.code');
    const code = input ? input.value.trim() : '';
    if (input && !code) { input.focus(); return; }
    const error = box.querySelector('.nh-error');
    const label = btn.querySelector('span');
    error.hidden = true;
    btn.disabled = true;
    label.textContent = tx.cancelling;
    const data = { id: btn.dataset.id };
    if (code) data.code = code;
    this._hass.callService(NH_DOMAIN, 'cancel_alarm', data).catch((err) => {
      btn.disabled = false;
      label.textContent = tx.cancel_alarm;
      error.textContent = (err && err.message) || tx.cancel_failed;
      error.hidden = false;
      if (input) { input.value = ''; input.focus(); }
    });
  }

  _arm(btn) {
    // First click arms the button, a second click within 4 s deletes.
    if (btn.classList.contains('armed')) return true;
    this.shadowRoot.querySelectorAll('.armed').forEach((b) => b.classList.remove('armed'));
    btn.classList.add('armed');
    clearTimeout(this._timer);
    this._timer = setTimeout(() => btn.classList.remove('armed'), 4000);
    return false;
  }

  _click(ev) {
    const path = ev.composedPath();
    const btn = path.find((el) => el.dataset && el.dataset.action);
    const action = btn && btn.dataset.action;
    // A click right after swiping a row belongs to the swipe
    if (this._swipeEnded && Date.now() - this._swipeEnded < 400 && action !== 'delete-now') {
      ev.preventDefault();
      return;
    }
    // A tap anywhere else closes a row that shows its delete button
    const open = [...this.shadowRoot.querySelectorAll('.swipe.open')];
    if (action !== 'delete-now' && open.length) {
      open.forEach((s) => this._setSwipe(s, false));
      if (open.some((s) => path.includes(s))) { ev.preventDefault(); return; }
    }
    // The download link does its default action and must not toggle the clip
    if (!btn || action === 'download') return;
    ev.preventDefault();
    if (action === 'video') {
      if (this._seekEnded && Date.now() - this._seekEnded < 500) return;
      const v = btn.querySelector('video');
      if (v.paused || v.ended) v.play().catch(() => btn.classList.remove('loading')); else v.pause();
      return;
    }
    if (action === 'filter') {
      this._filter = btn.dataset.filter;
      this._render();
      return;
    }
    if (action === 'more') {
      this._showAll = true;
      this._render();
      return;
    }
    if (action === 'expand') {
      const entry = btn.closest('.entry');
      if (entry) this._expanded.add(entry.dataset.time);
      this._render();
      return;
    }
    const tx = nhTexts(this._hass);
    if (action === 'cancel-alarm') {
      this._cancelAlarm(btn, tx);
      return;
    }
    if (action === 'confirm') {
      if (!this._hass || btn.disabled) return;
      btn.disabled = true;
      btn.lastChild.textContent = tx.confirming;
      this._hass.callService(NH_DOMAIN, 'confirm', { id: btn.dataset.id }).catch(() => {
        btn.disabled = false;
        btn.lastChild.textContent = tx.confirm;
      });
      return;
    }
    if (!this._hass || !this._mayDelete) return;
    // The swipe already was the first step; the mouse button needs two clicks
    if (action === 'delete' && !this._arm(btn)) return;
    clearTimeout(this._timer);
    const entry = btn.closest('.entry');
    entry.classList.add('removing');
    this._hass.callService(NH_DOMAIN, 'delete', { time: entry.dataset.time }).catch(() => {
      entry.classList.remove('removing');
    });
  }
}

function nhEditorSchema(tx) {
  return [
    { name: 'title', selector: { text: {} } },
    { name: 'max_entries', selector: { number: { min: 1, max: 500, mode: 'box' } } },
    { name: 'show_filters', selector: { boolean: {} } },
    { name: 'compact_older', selector: { boolean: {} } },
    { name: 'show_download_button', selector: { boolean: {} } },
    { name: 'allow_delete', selector: { select: { mode: 'dropdown', options: NH_DELETE_OPTIONS.map((value) => ({ value, label: tx[`delete_${value}`] })) } } },
  ];
}

class NotificationHubCardEditor extends HTMLElement {
  setConfig(config) { this._cfg = nhConfig(config); this._build(); }
  set hass(hass) { this._hass = hass; this._build(); }
  _build() {
    if (!this._hass || !this._cfg) return;
    if (!this._form) {
      this._form = document.createElement('ha-form');
      this._form.computeLabel = (s) => nhTexts(this._hass)[s.name] || s.name;
      this._form.addEventListener('value-changed', (ev) => {
        const config = Object.assign({}, this._cfg, ev.detail.value);
        if (!config.title) delete config.title;
        if (!config.max_entries) delete config.max_entries;
        delete config.media_days; // option of 1.0, no longer used
        this._cfg = config;
        this.dispatchEvent(new CustomEvent('config-changed', { detail: { config }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.schema = nhEditorSchema(nhTexts(this._hass));
    this._form.data = this._cfg;
  }
}

// The card is loaded as an extra frontend module, which can run before the frontend has
// installed its scoped custom element registry polyfill. That polyfill replaces
// window.customElements with a fresh registry that does not know elements defined earlier,
// so Lovelace would report "Custom element not found". Every definition is therefore
// repeated against the current registry for a while after loading.
const nhDefinitions = [];
function nhEnsure(name, cls) {
  try {
    if (!customElements.get(name)) customElements.define(name, cls);
  } catch (e) { /* already defined under another constructor */ }
}
function nhDefine(name, cls) {
  nhDefinitions.push([name, cls]);
  nhEnsure(name, cls);
}
let nhChecks = 0;
const nhTimer = setInterval(() => {
  nhDefinitions.forEach(([name, cls]) => nhEnsure(name, cls));
  if (++nhChecks >= 120) clearInterval(nhTimer);
}, 250);
nhDefine('notification-hub-card-editor', NotificationHubCardEditor);
nhDefine('notification-hub-card', NotificationHubCard);
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === 'notification-hub-card')) {
  window.customCards.push({ type: 'notification-hub-card', name: 'Notification Hub', description: 'History of push notifications with deleting single entries, confirming critical ones and cancelling alarm delays', preview: false });
}
