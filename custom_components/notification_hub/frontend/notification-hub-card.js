// Notification Hub card: shows the notification history of the Notification Hub integration
// and allows deleting single entries and confirming critical notifications.
// On changes only the affected entry is rebuilt, so a playing video keeps running.
const NH_DOMAIN = 'notification_hub';

// Texts of the card. Dates and times are formatted with Intl in the user's language;
// languages without texts here fall back to English.
const NH_TEXTS = {
  de: {
    critical: 'Kritisch', urgent: 'Dringend', quiet: 'Leise', system: 'System',
    confirmed: 'Bestätigt', unconfirmed: 'Unbestätigt',
    confirm: 'Bestätigen', confirming: 'Wird bestätigt …',
    delete_title: 'Eintrag löschen', delete_question: 'Löschen?', download: 'Herunterladen',
    empty: 'Noch keine Benachrichtigungen.', error: 'Die Benachrichtigungszentrale ist nicht eingerichtet.',
    title: 'Titel', max_entries: 'Angezeigte Einträge (leer: alle)',
    show_delete_button: 'Löschen-Knopf anzeigen für', delete_admins: 'Administratoren', delete_all: 'Alle Benutzer', delete_none: 'Niemanden',
    show_download_button: 'Download-Knopf anzeigen', stub_title: 'Benachrichtigungen',
  },
  en: {
    critical: 'Critical', urgent: 'Urgent', quiet: 'Quiet', system: 'System',
    confirmed: 'Confirmed', unconfirmed: 'Unconfirmed',
    confirm: 'Confirm', confirming: 'Confirming …',
    delete_title: 'Delete entry', delete_question: 'Delete?', download: 'Download',
    empty: 'No notifications yet.', error: 'Notification Hub is not set up.',
    title: 'Title', max_entries: 'Entries shown (empty: all)',
    show_delete_button: 'Show delete button to', delete_admins: 'Administrators', delete_all: 'All users', delete_none: 'Nobody',
    show_download_button: 'Show download button', stub_title: 'Notifications',
  },
};

// Values of show_delete_button
const NH_DELETE_OPTIONS = ['admins', 'all', 'none'];

function nhConfig(config) {
  const cfg = Object.assign({}, config || {});
  // Up to 1.5 the delete button was set with "admin_only: true/false"
  if (!('show_delete_button' in cfg) && 'admin_only' in cfg) {
    cfg.show_delete_button = nhBool(cfg.admin_only) ? 'admins' : 'all';
  }
  delete cfg.admin_only;
  if (!NH_DELETE_OPTIONS.includes(cfg.show_delete_button)) cfg.show_delete_button = 'admins';
  return Object.assign({ show_download_button: true }, cfg);
}
function nhLanguage(hass) {
  return String((hass && ((hass.locale && hass.locale.language) || hass.language)) || navigator.language || 'en');
}
function nhTexts(hass) {
  return NH_TEXTS[nhLanguage(hass).toLowerCase().split('-')[0]] || NH_TEXTS.en;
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
    .normalize('NFKD').replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40) || 'notification';
  const time = String(e.time || '').slice(0, 16).replace('T', '_').replace(':', '-');
  return time ? `${base}_${time}.${ext}` : `${base}.${ext}`;
}

function nhCapitalize(s) {
  return s ? s.charAt(0).toLocaleUpperCase() + s.slice(1) : s;
}

const NH_STYLE = `
:host { display: block; }
ha-card { border-radius: 12px; padding: 16px; }
.header { font-size: var(--ha-card-header-font-size, 24px); line-height: 32px; font-weight: 400; color: var(--ha-card-header-color, var(--primary-text-color)); margin: 0 0 16px; overflow-wrap: anywhere; }
.header:empty { display: none; }
h3 { font-size: 13px; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; color: var(--secondary-text-color); margin: 18px 0 10px; }
h3:first-child { margin-top: 0; }
.entry { margin: 0 0 22px; }
.entry.removing { opacity: 0.35; pointer-events: none; }
.row { display: flex; gap: 10px; align-items: flex-start; }
.icon { flex: 0 0 32px; width: 32px; height: 32px; border-radius: 50%; display: flex; align-items: center; justify-content: center; --mdc-icon-size: 18px; }
.i-camera { background: rgba(3, 169, 244, 0.15); color: var(--primary-color); }
.i-normal { background: rgba(255, 193, 7, 0.18); color: #b28704; }
.i-critical { background: rgba(219, 68, 55, 0.15); color: #c62828; }
.i-urgent { background: rgba(255, 152, 0, 0.18); color: #e65100; }
.i-system { background: rgba(120, 120, 120, 0.15); color: var(--secondary-text-color); }
.i-quiet { background: rgba(120, 120, 120, 0.12); color: var(--secondary-text-color); }
.content { flex: 1 1 auto; min-width: 0; font-size: 14px; line-height: 1.4; overflow-wrap: anywhere; }
/* Line breaks of the message are kept, runs of spaces still collapse. */
.message { white-space: pre-line; }
.title { font-size: 15px; font-weight: 700; }
.badge { display: inline-block; font-size: 11px; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; padding: 1px 6px; border-radius: 4px; margin-left: 6px; vertical-align: 2px; }
.b-critical { background: rgba(219, 68, 55, 0.15); color: #c62828; }
.b-urgent { background: rgba(255, 152, 0, 0.18); color: #e65100; }
.b-quiet, .b-system { background: rgba(120, 120, 120, 0.13); color: var(--secondary-text-color); }
.side { flex: 0 0 auto; margin-right: 10px; display: flex; flex-direction: column; align-items: flex-end; gap: 2px; }
.time { white-space: nowrap; color: var(--secondary-text-color); font-size: 13px; line-height: 1.4; }
.delete { font: inherit; font-size: 12px; font-weight: 700; display: flex; align-items: center; gap: 4px; background: none; border: 0; padding: 2px 4px; margin-right: -4px; border-radius: 6px; color: var(--secondary-text-color); cursor: pointer; --mdc-icon-size: 18px; opacity: 0.7; }
.delete span { display: none; }
.delete.armed { background: rgba(219, 68, 55, 0.15); color: #c62828; opacity: 1; }
.delete.armed span { display: inline; }
.media { display: block; position: relative; margin: 6px 10px 0 42px; border-radius: 8px; overflow: hidden; }
/* Download button in the top right corner of a snapshot or clip; hidden while a clip plays. */
.download { position: absolute; top: 6px; right: 6px; z-index: 2; width: 30px; height: 30px; border-radius: 50%; background: rgba(0, 0, 0, 0.38); color: #fff; display: flex; align-items: center; justify-content: center; --mdc-icon-size: 18px; -webkit-tap-highlight-color: transparent; }
.video.playing .download, .video.seeking .download { display: none; }
.media .open { display: block; }
.media img, .media video { width: 100%; aspect-ratio: 16 / 9; object-fit: cover; display: block; }
.media video { background: #000; }
.video { position: relative; cursor: pointer; -webkit-tap-highlight-color: transparent; touch-action: pan-y; user-select: none; -webkit-user-select: none; -webkit-touch-callout: none; }
.play { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; pointer-events: none; }
.play span { width: 52px; height: 52px; border-radius: 50%; background: rgba(0, 0, 0, 0.5); color: #fff; display: flex; align-items: center; justify-content: center; --mdc-icon-size: 32px; }
.video.playing .play, .video.seeking .play { display: none; }
.video .preview { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; pointer-events: none; }
.video.started .preview { display: none; }
.track { position: absolute; left: 0; right: 0; bottom: 0; height: 3px; background: rgba(255, 255, 255, 0.18); opacity: 0; transition: opacity 0.2s, height 0.15s; pointer-events: none; }
.progress { position: absolute; left: 0; top: 0; bottom: 0; width: 0; background: rgba(255, 255, 255, 0.6); }
.video.playing .track, .video.seeking .track { opacity: 1; }
.video.seeking .track { height: 6px; }
.empty { color: var(--secondary-text-color); }
.b-confirmed { background: rgba(67, 160, 71, 0.15); color: #2e7d32; }
.b-unconfirmed { background: rgba(120, 120, 120, 0.13); color: var(--secondary-text-color); }
.confirm { font: inherit; font-size: 13px; font-weight: 700; display: inline-flex; align-items: center; gap: 6px; margin-top: 8px; padding: 6px 12px; border: 0; border-radius: 8px; background: #c62828; color: #fff; cursor: pointer; --mdc-icon-size: 18px; }
.confirm[disabled] { opacity: 0.5; cursor: default; }
`;

// Horizontal movement in CSS pixels before a touch on the video counts as seeking
const NH_SEEK_THRESHOLD = 16;

function nhEscape(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
function nhBool(v) {
  return v === true || v === 'true' || v === 'True' || v === 1 || v === '1';
}
function nhDay(d) {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
}

class NotificationHubCard extends HTMLElement {
  setConfig(config) {
    this._cfg = nhConfig(config);
    if (!this.shadowRoot) {
      this.attachShadow({ mode: 'open' });
      this.shadowRoot.innerHTML = `<style>${NH_STYLE}</style><ha-card><div class="header"></div><div class="list"></div></ha-card>`;
      this.shadowRoot.addEventListener('click', (ev) => this._click(ev));
      // Own, minimal video controls instead of the iOS overlays: tap = play/pause.
      const status = (ev) => {
        const v = ev.target;
        if (!v || v.tagName !== 'VIDEO') return;
        const box = v.parentNode;
        box.classList.toggle('playing', !v.paused && !v.ended);
        // Hide the snapshot only once the video shows a frame (no black flash).
        if (ev.type === 'playing' || ev.type === 'seeked') box.classList.add('started');
        // At the end the snapshot comes back until the next tap starts the video again.
        if (ev.type === 'ended') box.classList.remove('started');
        const bar = box.querySelector('.progress');
        if (bar) bar.style.width = v.duration && !v.ended ? `${(v.currentTime / v.duration) * 100}%` : '0';
      };
      ['play', 'playing', 'pause', 'ended', 'seeked', 'timeupdate'].forEach((t) => this.shadowRoot.addEventListener(t, status, true));
      // Tap anywhere on the video = play/pause (click event, see _click), horizontal
      // swipe = seek. Taps go through the click event because it tolerates a slightly
      // moving finger, while pointer events end in pointercancel as soon as the browser
      // starts to scroll. Only a clearly horizontal movement starts seeking.
      const sr = this.shadowRoot;
      let drag = null;
      const seek = (d, x) => {
        const r = d.box.getBoundingClientRect();
        const f = Math.min(1, Math.max(0, (x - r.left) / r.width));
        d.box.querySelector('.progress').style.width = `${f * 100}%`;
        if (d.v.duration) d.v.currentTime = f * d.v.duration;
      };
      sr.addEventListener('pointerdown', (ev) => {
        const path = ev.composedPath();
        if (path.some((el) => el.classList && el.classList.contains('download'))) return;
        const box = path.find((el) => el.classList && el.classList.contains('video'));
        if (!box) return;
        drag = { box, v: box.querySelector('video'), x: ev.clientX, y: ev.clientY, id: ev.pointerId, seeking: false, wasPlaying: false };
      });
      sr.addEventListener('pointermove', (ev) => {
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

  // Whether this user gets the delete button. The integration checks the
  // permission again on the server (option "Deleting only for administrators").
  _deleteAllowed(hass) {
    const mode = this._cfg ? this._cfg.show_delete_button : 'admins';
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

  // Re-check once a minute so expired confirm buttons disappear.
  connectedCallback() {
    this._clock = setInterval(() => this._render(), 60000);
    this._subscribe();
  }
  disconnectedCallback() {
    clearInterval(this._clock);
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

  _timeLabel(t) {
    const lang = nhLanguage(this._hass);
    const date = t.toLocaleDateString(lang, { day: 'numeric', month: 'short' });
    const hour12 = nhHour12(this._hass);
    // Two-digit hours on the 24 h clock (09:05), single digits on the 12 h clock (9:05 PM)
    const cycle = new Intl.DateTimeFormat(lang, { hour: 'numeric', hour12 }).resolvedOptions().hourCycle;
    const twelve = cycle === 'h11' || cycle === 'h12';
    const time = t.toLocaleTimeString(lang, { hour: twelve ? 'numeric' : '2-digit', minute: '2-digit', hour12 });
    return `${date} ${time}`;
  }

  // List of the wanted elements (day headings and entries), each with key and HTML.
  _parts() {
    const tx = nhTexts(this._hass);
    // The integration decides how long entries are kept; the card can show fewer.
    const all = Array.isArray(this._entries) ? this._entries : [];
    const limit = Math.floor(Number(this._cfg.max_entries)) || 0;
    const list = limit > 0 ? all.slice(0, limit) : all;
    const now = new Date();
    const today = nhDay(now);
    const parts = [];
    let lastDay = null;
    list.forEach((e) => {
      const t = new Date(e.time);
      if (isNaN(t)) return;
      const label = this._dayLabel(t, today);
      if (label !== lastDay) {
        parts.push({ key: 'day:' + label, html: label });
        lastDay = label;
      }
      const prio = e.priority || 'normal';
      const sys = nhBool(e.system);
      let icon = 'mdi:bell-outline', iconClass = 'i-normal';
      if (prio === 'critical') { icon = 'mdi:alert-octagon'; iconClass = 'i-critical'; }
      else if (e.image) { icon = 'mdi:cctv'; iconClass = 'i-camera'; }
      else if (prio === 'urgent') { icon = 'mdi:alert-circle-outline'; iconClass = 'i-urgent'; }
      else if (sys) { icon = 'mdi:cog-outline'; iconClass = 'i-system'; }
      else if (prio === 'quiet') { icon = 'mdi:bell-sleep-outline'; iconClass = 'i-quiet'; }
      // An icon given when sending replaces the symbol; the colour stays by priority.
      if (e.icon) icon = e.icon;
      let badges = '';
      if (prio === 'critical') badges += `<span class="badge b-critical">${tx.critical}</span>`;
      else if (prio === 'urgent') badges += `<span class="badge b-urgent">${tx.urgent}</span>`;
      else if (prio === 'quiet') badges += `<span class="badge b-quiet">${tx.quiet}</span>`;
      if (sys) badges += `<span class="badge b-system">${tx.system}</span>`;
      let button = '';
      if (e.id) {
        if (e.status === 'confirmed') badges += `<span class="badge b-confirmed">${tx.confirmed}</span>`;
        else {
          // Unconfirmed stays confirmable after the repeat window; only the badge tells it ran out.
          if (e.open_until && new Date(e.open_until) <= now) badges += `<span class="badge b-unconfirmed">${tx.unconfirmed}</span>`;
          button = `<br><button class="confirm" data-action="confirm" data-id="${nhEscape(e.id)}"><ha-icon icon="mdi:check"></ha-icon>${tx.confirm}</button>`;
        }
      }
      let media = '';
      // Clip if there is one, otherwise the snapshot
      const file = nhBool(this._cfg.show_download_button) ? e.video || e.image : '';
      const download = file ? `<a class="download" data-action="download" href="${nhEscape(file)}" download="${nhEscape(nhFileName(e, file))}" title="${tx.download}" aria-label="${tx.download}"><ha-icon icon="mdi:download"></ha-icon></a>` : '';
      if (e.video) {
        media = `<div class="media video" data-action="video"><video src="${nhEscape(e.video)}"${e.image ? ` poster="${nhEscape(e.image)}"` : ''} playsinline webkit-playsinline muted preload="none" disablepictureinpicture disableremoteplayback></video>${e.image ? `<img class="preview" src="${nhEscape(e.image)}" loading="lazy" alt="">` : ''}<div class="play"><span><ha-icon icon="mdi:play"></ha-icon></span></div><div class="track"><div class="progress"></div></div>${download}</div>`;
      } else if (e.image) {
        media = `<div class="media image"><a class="open" href="${nhEscape(e.image)}" target="_blank"><img src="${nhEscape(e.image)}" loading="lazy"></a>${download}</div>`;
      }
      parts.push({ key: 'e:' + e.time, time: e.time, html: `<div class="row">
          <div class="icon ${iconClass}"><ha-icon icon="${nhEscape(icon)}"></ha-icon></div>
          <div class="content"><span class="title">${nhEscape(e.title)}</span>${badges}<br><span class="message">${nhEscape(String(e.message == null ? '' : e.message).trim())}</span>${button}</div>
          <div class="side">
            <div class="time">${nhEscape(this._timeLabel(t))}</div>
            ${this._mayDelete ? `<button class="delete" data-action="delete" title="${tx.delete_title}"><span>${tx.delete_question}</span><ha-icon icon="mdi:delete-outline"></ha-icon></button>` : ''}
          </div>
        </div>
        ${media}` });
    });
    if (!parts.length) parts.push({ key: 'empty', html: this._failed ? tx.error : tx.empty });
    return parts;
  }

  // Reconciles the shown elements with the list: unchanged ones stay in place,
  // only new or changed entries are rebuilt, deleted ones are removed.
  _render() {
    if (!this.shadowRoot || !this._cfg) return;
    const box = this.shadowRoot.querySelector('.list');
    const old = new Map();
    Array.from(box.children).forEach((n) => old.set(n._nhKey, n));
    let pos = 0;
    this._parts().forEach((part) => {
      let n = old.get(part.key);
      if (n && n._nhHtml === part.html) {
        old.delete(part.key);
      } else {
        if (part.key.startsWith('day:')) {
          n = document.createElement('h3');
          n.textContent = part.html;
        } else {
          n = document.createElement('div');
          n.className = part.key === 'empty' ? 'empty' : 'entry';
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

  _arm(btn) {
    // First tap arms the button, a second tap within 4 s deletes.
    if (btn.classList.contains('armed')) return true;
    this.shadowRoot.querySelectorAll('.armed').forEach((b) => b.classList.remove('armed'));
    btn.classList.add('armed');
    clearTimeout(this._timer);
    this._timer = setTimeout(() => btn.classList.remove('armed'), 4000);
    return false;
  }

  _click(ev) {
    const btn = ev.composedPath().find((el) => el.dataset && el.dataset.action);
    // The download link does its default action and must not toggle the clip
    if (!btn || btn.dataset.action === 'download') return;
    ev.preventDefault();
    if (btn.dataset.action === 'video') {
      if (this._seekEnded && Date.now() - this._seekEnded < 500) return;
      const v = btn.querySelector('video');
      if (v.paused || v.ended) v.play().catch(() => {}); else v.pause();
      return;
    }
    const tx = nhTexts(this._hass);
    if (btn.dataset.action === 'confirm') {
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
    if (!this._arm(btn)) return;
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
    { name: 'show_download_button', selector: { boolean: {} } },
    { name: 'show_delete_button', selector: { select: { mode: 'dropdown', options: NH_DELETE_OPTIONS.map((value) => ({ value, label: tx[`delete_${value}`] })) } } },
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
  window.customCards.push({ type: 'notification-hub-card', name: 'Notification Hub', description: 'History of push notifications with deleting single entries and confirming critical ones', preview: false });
}
