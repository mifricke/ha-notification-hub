// Notification Hub card: shows the notification history of the Notification Hub integration
// and allows deleting single entries and confirming critical notifications.
// On changes only the affected entry is rebuilt, so a playing video keeps running.
// Based on the original benachrichtigungs-verlauf-card; look and behaviour are unchanged,
// only the data source (websocket subscription + integration actions) was replaced.
const NH_DOMAIN = 'notification_hub';
const BV_TEXTE = {
  de: {
    monate: ['Jan.', 'Feb.', 'März', 'Apr.', 'Mai', 'Juni', 'Juli', 'Aug.', 'Sep.', 'Okt.', 'Nov.', 'Dez.'],
    heute: 'Heute', gestern: 'Gestern',
    kritisch: 'Kritisch', dringend: 'Dringend', leise: 'Leise', system: 'System', bestaetigt: 'Bestätigt', unbestaetigt: 'Unbestätigt',
    bestaetigen: 'Bestätigen', wird_bestaetigt: 'Wird bestätigt …',
    loeschen_titel: 'Eintrag löschen', loeschen_frage: 'Löschen?',
    leer: 'Noch keine Benachrichtigungen.', fehler: 'Die Benachrichtigungszentrale ist nicht eingerichtet.',
    title: 'Titel', media_days: 'Bilder und Videos anzeigen für', tage: 'Tage', admin_only: 'Löschen nur für Administratoren',
    stub_titel: 'Benachrichtigungen',
  },
  en: {
    monate: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'],
    heute: 'Today', gestern: 'Yesterday',
    kritisch: 'Critical', dringend: 'Urgent', leise: 'Quiet', system: 'System', bestaetigt: 'Confirmed', unbestaetigt: 'Unconfirmed',
    bestaetigen: 'Confirm', wird_bestaetigt: 'Confirming …',
    loeschen_titel: 'Delete entry', loeschen_frage: 'Delete?',
    leer: 'No notifications yet.', fehler: 'Notification Hub is not set up.',
    title: 'Title', media_days: 'Show images and videos for', tage: 'days', admin_only: 'Deleting only for administrators',
    stub_titel: 'Notifications',
  },
};
// Card options; the German keys of the original card are still accepted.
const BV_ALTE_OPTIONEN = { titel: 'title', bild_tage: 'media_days', nur_admin: 'admin_only' };
function bvKonfig(config) {
  const cfg = Object.assign({ media_days: 30, admin_only: true }, config || {});
  Object.entries(BV_ALTE_OPTIONEN).forEach(([alt, neu]) => {
    if (alt in cfg) {
      if (!(neu in (config || {}))) cfg[neu] = cfg[alt];
      delete cfg[alt];
    }
  });
  return cfg;
}
function bvSprache(hass) {
  const l = (hass && ((hass.locale && hass.locale.language) || hass.language)) || navigator.language || 'en';
  return String(l).toLowerCase().startsWith('de') ? 'de' : 'en';
}
function bvTexte(hass) {
  return BV_TEXTE[bvSprache(hass)];
}
const BV_STIL = `
:host { display: block; }
ha-card { border-radius: 12px; padding: 16px; }
.ueberschrift { font-size: var(--ha-card-header-font-size, 24px); line-height: 32px; font-weight: 400; color: var(--ha-card-header-color, var(--primary-text-color)); margin: 0 0 16px; overflow-wrap: anywhere; }
.ueberschrift:empty { display: none; }
h3 { font-size: 13px; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; color: var(--secondary-text-color); margin: 18px 0 10px; }
h3:first-child { margin-top: 0; }
.eintrag { margin: 0 0 22px; }
.eintrag.weg { opacity: 0.35; pointer-events: none; }
.zeile { display: flex; gap: 10px; align-items: flex-start; }
.icon { flex: 0 0 32px; width: 32px; height: 32px; border-radius: 50%; display: flex; align-items: center; justify-content: center; --mdc-icon-size: 18px; }
.i-kamera { background: rgba(3, 169, 244, 0.15); color: var(--primary-color); }
.i-normal { background: rgba(255, 193, 7, 0.18); color: #b28704; }
.i-kritisch { background: rgba(219, 68, 55, 0.15); color: #c62828; }
.i-dringend { background: rgba(255, 152, 0, 0.18); color: #e65100; }
.i-system { background: rgba(120, 120, 120, 0.15); color: var(--secondary-text-color); }
.i-leise { background: rgba(120, 120, 120, 0.12); color: var(--secondary-text-color); }
.inhalt { flex: 1 1 auto; min-width: 0; font-size: 14px; line-height: 1.4; overflow-wrap: anywhere; }
.titel { font-size: 15px; font-weight: 700; }
.badge { display: inline-block; font-size: 11px; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; padding: 1px 6px; border-radius: 4px; margin-left: 6px; vertical-align: 2px; }
.b-kritisch { background: rgba(219, 68, 55, 0.15); color: #c62828; }
.b-dringend { background: rgba(255, 152, 0, 0.18); color: #e65100; }
.b-leise, .b-system { background: rgba(120, 120, 120, 0.13); color: var(--secondary-text-color); }
.rechts { flex: 0 0 auto; margin-right: 10px; display: flex; flex-direction: column; align-items: flex-end; gap: 2px; }
.zeit { white-space: nowrap; color: var(--secondary-text-color); font-size: 13px; line-height: 1.4; }
.del { font: inherit; font-size: 12px; font-weight: 700; display: flex; align-items: center; gap: 4px; background: none; border: 0; padding: 2px 4px; margin-right: -4px; border-radius: 6px; color: var(--secondary-text-color); cursor: pointer; --mdc-icon-size: 18px; opacity: 0.7; }
.del span { display: none; }
.del.scharf { background: rgba(219, 68, 55, 0.15); color: #c62828; opacity: 1; }
.del.scharf span { display: inline; }
.bild { display: block; margin: 6px 10px 0 42px; border-radius: 8px; overflow: hidden; }
.bild img, .bild video { width: 100%; aspect-ratio: 16 / 9; object-fit: cover; display: block; }
.bild video { background: #000; }
.video { position: relative; cursor: pointer; -webkit-tap-highlight-color: transparent; touch-action: pan-y; user-select: none; -webkit-user-select: none; -webkit-touch-callout: none; }
.play { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; pointer-events: none; }
.play span { width: 52px; height: 52px; border-radius: 50%; background: rgba(0, 0, 0, 0.5); color: #fff; display: flex; align-items: center; justify-content: center; --mdc-icon-size: 32px; }
.video.laeuft .play, .video.schiebt .play { display: none; }
.video .vorschau { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; pointer-events: none; }
.video.gestartet .vorschau { display: none; }
.spur { position: absolute; left: 0; right: 0; bottom: 0; height: 3px; background: rgba(255, 255, 255, 0.18); opacity: 0; transition: opacity 0.2s, height 0.15s; pointer-events: none; }
.fortschritt { position: absolute; left: 0; top: 0; bottom: 0; width: 0; background: rgba(255, 255, 255, 0.6); }
.video.laeuft .spur, .video.schiebt .spur { opacity: 1; }
.video.schiebt .spur { height: 6px; }
.leer { color: var(--secondary-text-color); }
.b-ok { background: rgba(67, 160, 71, 0.15); color: #2e7d32; }
.b-offen { background: rgba(120, 120, 120, 0.13); color: var(--secondary-text-color); }
.bestaetigen { font: inherit; font-size: 13px; font-weight: 700; display: inline-flex; align-items: center; gap: 6px; margin-top: 8px; padding: 6px 12px; border: 0; border-radius: 8px; background: #c62828; color: #fff; cursor: pointer; --mdc-icon-size: 18px; }
.bestaetigen[disabled] { opacity: 0.5; cursor: default; }
`;

function bvEsc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
function bvBool(v) {
  return v === true || v === 'true' || v === 'True' || v === 1 || v === '1';
}
function bvTag(d) {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
}

class NotificationHubCard extends HTMLElement {
  setConfig(config) {
    this._cfg = bvKonfig(config);
    if (!this.shadowRoot) {
      this.attachShadow({ mode: 'open' });
      this.shadowRoot.innerHTML = `<style>${BV_STIL}</style><ha-card><div class="ueberschrift"></div><div class="liste"></div></ha-card>`;
      this.shadowRoot.addEventListener('click', (ev) => this._klick(ev));
      // Own, minimal video controls instead of the iOS overlays: tap = play/pause.
      const status = (ev) => {
        const v = ev.target;
        if (!v || v.tagName !== 'VIDEO') return;
        const box = v.parentNode;
        box.classList.toggle('laeuft', !v.paused && !v.ended);
        // Hide the snapshot only once the video shows a frame (no black flash).
        if (ev.type === 'playing' || ev.type === 'seeked') box.classList.add('gestartet');
        const balken = box.querySelector('.fortschritt');
        if (balken) balken.style.width = v.duration ? `${(v.currentTime / v.duration) * 100}%` : '0';
      };
      ['play', 'playing', 'pause', 'ended', 'seeked', 'timeupdate'].forEach((t) => this.shadowRoot.addEventListener(t, status, true));
      // Tap = play/pause, horizontal swipe = seek.
      const sr = this.shadowRoot;
      let drag = null;
      const springe = (d, x) => {
        const r = d.box.getBoundingClientRect();
        const f = Math.min(1, Math.max(0, (x - r.left) / r.width));
        d.box.querySelector('.fortschritt').style.width = `${f * 100}%`;
        if (d.v.duration) d.v.currentTime = f * d.v.duration;
      };
      sr.addEventListener('pointerdown', (ev) => {
        const box = ev.composedPath().find((el) => el.classList && el.classList.contains('video'));
        if (!box) return;
        drag = { box, v: box.querySelector('video'), x: ev.clientX, y: ev.clientY, id: ev.pointerId, schiebt: false, warAn: false };
      });
      sr.addEventListener('pointermove', (ev) => {
        if (!drag || ev.pointerId !== drag.id) return;
        const dx = ev.clientX - drag.x;
        if (!drag.schiebt) {
          if (Math.abs(dx) < 8) return;
          if (Math.abs(ev.clientY - drag.y) > Math.abs(dx)) { drag = null; return; }
          drag.schiebt = true;
          drag.warAn = !drag.v.paused && !drag.v.ended;
          drag.v.pause();
          drag.box.classList.add('schiebt');
          try { drag.box.setPointerCapture(ev.pointerId); } catch (e) { /* ignore */ }
          if (!drag.v.duration) { drag.v.preload = 'auto'; drag.v.load(); }
        }
        springe(drag, ev.clientX);
      });
      const ende = (ev) => {
        if (!drag || ev.pointerId !== drag.id) return;
        const d = drag;
        drag = null;
        if (d.schiebt) {
          d.box.classList.remove('schiebt');
          if (d.warAn) d.v.play().catch(() => {});
        } else if (ev.type === 'pointerup') {
          if (d.v.paused || d.v.ended) d.v.play().catch(() => {}); else d.v.pause();
        }
      };
      sr.addEventListener('pointerup', ende);
      sr.addEventListener('pointercancel', ende);
    }
    this.shadowRoot.querySelector('.ueberschrift').textContent = this._cfg.title || '';
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    const darf = !this._cfg || !this._cfg.admin_only || !!(hass.user && hass.user.is_admin);
    const sprache = bvSprache(hass);
    if (darf !== this._darf || sprache !== this._sprache) {
      this._darf = darf;
      this._sprache = sprache;
      this._render();
    }
    this._abonniere();
  }

  // Subscribe to the history of the integration. The server sends the full list
  // right away and again after every change; the frontend connection restores the
  // subscription after a reconnect.
  _abonniere() {
    if (this._abo || !this._hass || !this._hass.connection || !this.isConnected) return;
    // After a failed subscription (integration not set up) retry at most every 30 s.
    if (this._fehlerSeit && Date.now() - this._fehlerSeit < 30000) return;
    this._abo = this._hass.connection.subscribeMessage((msg) => {
      this._fehler = false;
      this._fehlerSeit = 0;
      this._letzte = msg.entries;
      this._render();
    }, { type: `${NH_DOMAIN}/subscribe` });
    this._abo.catch(() => {
      this._abo = null;
      this._fehler = true;
      this._fehlerSeit = Date.now();
      this._render();
    });
  }

  _kuendige() {
    const abo = this._abo;
    this._abo = null;
    if (abo) abo.then((unsub) => unsub()).catch(() => {});
  }

  // Re-check once a minute so expired confirm buttons disappear.
  connectedCallback() {
    this._uhr = setInterval(() => this._render(), 60000);
    this._abonniere();
  }
  disconnectedCallback() {
    clearInterval(this._uhr);
    this._kuendige();
  }

  static getConfigElement() { return document.createElement('notification-hub-card-editor'); }
  static getStubConfig(hass) { return { title: bvTexte(hass).stub_titel }; }

  getCardSize() { return 8; }
  getGridOptions() { return { columns: 'full', rows: 'auto' }; }

  // List of the wanted elements (day headings and entries), each with key and HTML.
  _teile() {
    const tx = bvTexte(this._hass);
    const liste = Array.isArray(this._letzte) ? this._letzte : [];
    const jetzt = new Date();
    const heute = bvTag(jetzt);
    const teile = [];
    let letzterTag = null;
    liste.forEach((e) => {
      const t = new Date(e.time);
      if (isNaN(t)) return;
      const tag = bvTag(t);
      const diff = Math.round((heute - tag) / 86400000);
      const label = diff === 0 ? tx.heute : diff === 1 ? tx.gestern
        : this._sprache === 'de' ? `${String(t.getDate()).padStart(2, '0')}.${String(t.getMonth() + 1).padStart(2, '0')}.${t.getFullYear()}`
          : t.toLocaleDateString('en', { year: 'numeric', month: '2-digit', day: '2-digit' });
      if (label !== letzterTag) {
        teile.push({ key: 'tag:' + label, html: label });
        letzterTag = label;
      }
      const prio = e.priority || 'normal';
      const sys = bvBool(e.system);
      let ic = 'mdi:bell-outline', ik = 'i-normal';
      if (prio === 'critical') { ic = 'mdi:alert-octagon'; ik = 'i-kritisch'; }
      else if (e.image) { ic = 'mdi:cctv'; ik = 'i-kamera'; }
      else if (prio === 'urgent') { ic = 'mdi:alert-circle-outline'; ik = 'i-dringend'; }
      else if (sys) { ic = 'mdi:cog-outline'; ik = 'i-system'; }
      else if (prio === 'quiet') { ic = 'mdi:bell-sleep-outline'; ik = 'i-leise'; }
      let badges = '';
      if (prio === 'critical') badges += `<span class="badge b-kritisch">${tx.kritisch}</span>`;
      else if (prio === 'urgent') badges += `<span class="badge b-dringend">${tx.dringend}</span>`;
      else if (prio === 'quiet') badges += `<span class="badge b-leise">${tx.leise}</span>`;
      if (sys) badges += `<span class="badge b-system">${tx.system}</span>`;
      let knopf = '';
      if (e.id) {
        if (e.status === 'confirmed') badges += `<span class="badge b-ok">${tx.bestaetigt}</span>`;
        else if (e.open_until && new Date(e.open_until) > jetzt) knopf = `<br><button class="bestaetigen" data-aktion="bestaetigen" data-kennung="${bvEsc(e.id)}"><ha-icon icon="mdi:check"></ha-icon>${tx.bestaetigen}</button>`;
        else if (e.open_until) badges += `<span class="badge b-offen">${tx.unbestaetigt}</span>`;
      }
      const uhr = `${String(t.getHours()).padStart(2, '0')}:${String(t.getMinutes()).padStart(2, '0')}`;
      const zeit = this._sprache === 'de' ? `${t.getDate()}. ${tx.monate[t.getMonth()]} ${uhr}` : `${tx.monate[t.getMonth()]} ${t.getDate()}, ${uhr}`;
      const zeigeMedien = (e.image || e.video) && (jetzt - t) < this._cfg.media_days * 86400000;
      let medien = '';
      if (zeigeMedien && e.video) {
        medien = `<div class="bild video" data-aktion="video"><video src="${bvEsc(e.video)}"${e.image ? ` poster="${bvEsc(e.image)}"` : ''} playsinline webkit-playsinline muted preload="none" disablepictureinpicture disableremoteplayback></video>${e.image ? `<img class="vorschau" src="${bvEsc(e.image)}" loading="lazy" alt="">` : ''}<div class="play"><span><ha-icon icon="mdi:play"></ha-icon></span></div><div class="spur"><div class="fortschritt"></div></div></div>`;
      } else if (zeigeMedien) {
        medien = `<a class="bild" href="${bvEsc(e.image)}" target="_blank"><img src="${bvEsc(e.image)}" loading="lazy"></a>`;
      }
      teile.push({ key: 'e:' + e.time, zeit: e.time, html: `<div class="zeile">
          <div class="icon ${ik}"><ha-icon icon="${ic}"></ha-icon></div>
          <div class="inhalt"><span class="titel">${bvEsc(e.title)}</span>${badges}<br>${bvEsc(e.message)}${knopf}</div>
          <div class="rechts">
            <div class="zeit">${zeit}</div>
            ${this._darf ? `<button class="del" data-aktion="loeschen" title="${tx.loeschen_titel}"><span>${tx.loeschen_frage}</span><ha-icon icon="mdi:delete-outline"></ha-icon></button>` : ''}
          </div>
        </div>
        ${medien}` });
    });
    if (!teile.length) teile.push({ key: 'leer', html: this._fehler ? tx.fehler : tx.leer });
    return teile;
  }

  // Reconciles the shown elements with the list: unchanged ones stay in place,
  // only new or changed entries are rebuilt, deleted ones are removed.
  _render() {
    if (!this.shadowRoot || !this._cfg) return;
    const box = this.shadowRoot.querySelector('.liste');
    const alt = new Map();
    Array.from(box.children).forEach((n) => alt.set(n._bvKey, n));
    let pos = 0;
    this._teile().forEach((teil) => {
      let n = alt.get(teil.key);
      if (n && n._bvHtml === teil.html) {
        alt.delete(teil.key);
      } else {
        if (teil.key.startsWith('tag:')) {
          n = document.createElement('h3');
          n.textContent = teil.html;
        } else {
          n = document.createElement('div');
          n.className = teil.key === 'leer' ? 'leer' : 'eintrag';
          if (teil.zeit) n.dataset.zeit = teil.zeit;
          n.innerHTML = teil.html;
        }
        n._bvKey = teil.key;
        n._bvHtml = teil.html;
      }
      const ist = box.children[pos];
      if (ist !== n) box.insertBefore(n, ist || null);
      pos += 1;
    });
    alt.forEach((n) => { if (n.parentNode === box) n.remove(); });
    while (box.children.length > pos) box.lastElementChild.remove();
  }

  _scharf(btn) {
    // First tap arms the button, a second tap within 4 s deletes.
    if (btn.classList.contains('scharf')) return true;
    this.shadowRoot.querySelectorAll('.scharf').forEach((b) => b.classList.remove('scharf'));
    btn.classList.add('scharf');
    clearTimeout(this._timer);
    this._timer = setTimeout(() => btn.classList.remove('scharf'), 4000);
    return false;
  }

  _klick(ev) {
    const btn = ev.composedPath().find((el) => el.dataset && el.dataset.aktion);
    if (!btn) return;
    ev.preventDefault();
    if (btn.dataset.aktion === 'video') return; // handled by the pointer events
    const tx = bvTexte(this._hass);
    if (btn.dataset.aktion === 'bestaetigen') {
      if (!this._hass || btn.disabled) return;
      btn.disabled = true;
      btn.lastChild.textContent = tx.wird_bestaetigt;
      this._hass.callService(NH_DOMAIN, 'confirm', { id: btn.dataset.kennung }).catch(() => {
        btn.disabled = false;
        btn.lastChild.textContent = tx.bestaetigen;
      });
      return;
    }
    if (!this._hass || !this._darf) return;
    if (!this._scharf(btn)) return;
    clearTimeout(this._timer);
    const eintrag = btn.closest('.eintrag');
    eintrag.classList.add('weg');
    this._hass.callService(NH_DOMAIN, 'delete', { time: eintrag.dataset.zeit }).catch(() => {
      eintrag.classList.remove('weg');
    });
  }
}

function bvSchema(tx) {
  return [
    { name: 'title', selector: { text: {} } },
    { name: 'media_days', selector: { number: { min: 1, max: 365, mode: 'box', unit_of_measurement: tx.tage } } },
    { name: 'admin_only', selector: { boolean: {} } },
  ];
}

class NotificationHubCardEditor extends HTMLElement {
  setConfig(config) { this._cfg = bvKonfig(config); this._baue(); }
  set hass(hass) { this._hass = hass; this._baue(); }
  _baue() {
    if (!this._hass || !this._cfg) return;
    if (!this._form) {
      this._form = document.createElement('ha-form');
      this._form.computeLabel = (s) => bvTexte(this._hass)[s.name] || s.name;
      this._form.addEventListener('value-changed', (ev) => {
        const neu = Object.assign({}, this._cfg, ev.detail.value);
        if (!neu.title) delete neu.title;
        this._cfg = neu;
        this.dispatchEvent(new CustomEvent('config-changed', { detail: { config: neu }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.schema = bvSchema(bvTexte(this._hass));
    this._form.data = Object.assign({ media_days: 30, admin_only: true }, this._cfg);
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

// The legacy card name of the original inline card is only registered when enabled in the
// integration options (the integration then adds legacy=1 to the script URL). This keeps an
// existing inline card of the same name untouched during a test phase.
let nhLegacy = false;
try { nhLegacy = new URL(import.meta.url).searchParams.get('legacy') === '1'; } catch (e) { /* ignore */ }
if (nhLegacy) {
  nhDefine('benachrichtigungs-verlauf-card-editor', class extends NotificationHubCardEditor {});
  nhDefine('benachrichtigungs-verlauf-card', class extends NotificationHubCard {});
}
