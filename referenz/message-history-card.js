// Benachrichtigungsverlauf-Karte: zeigt sensor.benachrichtigungsverlauf und erlaubt das Löschen einzelner Einträge.
// Bei Änderungen wird nur der betroffene Eintrag neu aufgebaut, damit ein laufendes Video weiterläuft.
const BV_MONATE = ['Jan.', 'Feb.', 'März', 'Apr.', 'Mai', 'Juni', 'Juli', 'Aug.', 'Sep.', 'Okt.', 'Nov.', 'Dez.'];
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

class BenachrichtigungsVerlaufCard extends HTMLElement {
  setConfig(config) {
    this._cfg = Object.assign({ entity: 'sensor.benachrichtigungsverlauf', script: 'script.benachrichtigung_loeschen', bild_tage: 30, nur_admin: true, script_bestaetigen: 'script.benachrichtigung_bestaetigen' }, config || {});
    if (!this.shadowRoot) {
      this.attachShadow({ mode: 'open' });
      this.shadowRoot.innerHTML = `<style>${BV_STIL}</style><ha-card><div class="ueberschrift"></div><div class="liste"></div></ha-card>`;
      this.shadowRoot.addEventListener('click', (ev) => this._klick(ev));
      // Eigene, schlichte Videosteuerung statt der iOS-Einblendungen: Tippen = Abspielen/Pause.
      const status = (ev) => {
        const v = ev.target;
        if (!v || v.tagName !== 'VIDEO') return;
        const box = v.parentNode;
        box.classList.toggle('laeuft', !v.paused && !v.ended);
        // Snapshot erst ausblenden, wenn das Video ein Bild zeigt (kein schwarzer Blitz).
        if (ev.type === 'playing' || ev.type === 'seeked') box.classList.add('gestartet');
        const balken = box.querySelector('.fortschritt');
        if (balken) balken.style.width = v.duration ? `${(v.currentTime / v.duration) * 100}%` : '0';
      };
      ['play', 'playing', 'pause', 'ended', 'seeked', 'timeupdate'].forEach((t) => this.shadowRoot.addEventListener(t, status, true));
      // Tippen = Abspielen/Pause, waagerecht wischen = Position verschieben.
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
          try { drag.box.setPointerCapture(ev.pointerId); } catch (e) { /* egal */ }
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
    this.shadowRoot.querySelector('.ueberschrift').textContent = this._cfg.titel || '';
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    const st = hass.states[this._cfg.entity];
    const eintraege = st ? st.attributes.eintraege : undefined;
    const darf = !this._cfg.nur_admin || !!(hass.user && hass.user.is_admin);
    if (eintraege !== this._letzte || darf !== this._darf) {
      this._letzte = eintraege;
      this._darf = darf;
      this._render();
    }
  }

  // Einmal pro Minute neu abgleichen, damit abgelaufene Bestätigen-Knöpfe verschwinden.
  connectedCallback() { this._uhr = setInterval(() => this._render(), 60000); }
  disconnectedCallback() { clearInterval(this._uhr); }

  static getConfigElement() { return document.createElement('benachrichtigungs-verlauf-card-editor'); }
  static getStubConfig() { return { titel: 'Benachrichtigungen' }; }

  getCardSize() { return 8; }
  getGridOptions() { return { columns: 'full', rows: 'auto' }; }

  // Liste der gewünschten Elemente (Tagesüberschriften und Einträge), je mit Schlüssel und HTML.
  _teile() {
    const liste = Array.isArray(this._letzte) ? this._letzte : [];
    const jetzt = new Date();
    const heute = bvTag(jetzt);
    const teile = [];
    let letzterTag = null;
    liste.forEach((e) => {
      const t = new Date(e.zeit);
      if (isNaN(t)) return;
      const tag = bvTag(t);
      const diff = Math.round((heute - tag) / 86400000);
      const label = diff === 0 ? 'Heute' : diff === 1 ? 'Gestern'
        : `${String(t.getDate()).padStart(2, '0')}.${String(t.getMonth() + 1).padStart(2, '0')}.${t.getFullYear()}`;
      if (label !== letzterTag) {
        teile.push({ key: 'tag:' + label, html: label });
        letzterTag = label;
      }
      const prio = e.prioritaet || (bvBool(e.kritisch) ? 'kritisch' : 'normal');
      const sys = bvBool(e.system);
      let ic = 'mdi:bell-outline', ik = 'i-normal';
      if (prio === 'kritisch') { ic = 'mdi:alert-octagon'; ik = 'i-kritisch'; }
      else if (e.bild) { ic = 'mdi:cctv'; ik = 'i-kamera'; }
      else if (prio === 'dringend') { ic = 'mdi:alert-circle-outline'; ik = 'i-dringend'; }
      else if (sys) { ic = 'mdi:cog-outline'; ik = 'i-system'; }
      else if (prio === 'leise') { ic = 'mdi:bell-sleep-outline'; ik = 'i-leise'; }
      let badges = '';
      if (prio === 'kritisch') badges += '<span class="badge b-kritisch">Kritisch</span>';
      else if (prio === 'dringend') badges += '<span class="badge b-dringend">Dringend</span>';
      else if (prio === 'leise') badges += '<span class="badge b-leise">Leise</span>';
      if (sys) badges += '<span class="badge b-system">System</span>';
      let knopf = '';
      if (e.kennung) {
        if (e.status === 'bestaetigt') badges += '<span class="badge b-ok">Bestätigt</span>';
        else if (e.offen_bis && new Date(e.offen_bis) > jetzt) knopf = `<br><button class="bestaetigen" data-aktion="bestaetigen" data-kennung="${bvEsc(e.kennung)}"><ha-icon icon="mdi:check"></ha-icon>Bestätigen</button>`;
        else if (e.offen_bis) badges += '<span class="badge b-offen">Unbestätigt</span>';
      }
      const zeit = `${t.getDate()}. ${BV_MONATE[t.getMonth()]} ${String(t.getHours()).padStart(2, '0')}:${String(t.getMinutes()).padStart(2, '0')}`;
      const zeigeMedien = (e.bild || e.video) && (jetzt - t) < this._cfg.bild_tage * 86400000;
      let medien = '';
      if (zeigeMedien && e.video) {
        medien = `<div class="bild video" data-aktion="video"><video src="${bvEsc(e.video)}"${e.bild ? ` poster="${bvEsc(e.bild)}"` : ''} playsinline webkit-playsinline muted preload="none" disablepictureinpicture disableremoteplayback></video>${e.bild ? `<img class="vorschau" src="${bvEsc(e.bild)}" loading="lazy" alt="">` : ''}<div class="play"><span><ha-icon icon="mdi:play"></ha-icon></span></div><div class="spur"><div class="fortschritt"></div></div></div>`;
      } else if (zeigeMedien) {
        medien = `<a class="bild" href="${bvEsc(e.bild)}" target="_blank"><img src="${bvEsc(e.bild)}" loading="lazy"></a>`;
      }
      teile.push({ key: 'e:' + e.zeit, zeit: e.zeit, html: `<div class="zeile">
          <div class="icon ${ik}"><ha-icon icon="${ic}"></ha-icon></div>
          <div class="inhalt"><span class="titel">${bvEsc(e.titel)}</span>${badges}<br>${bvEsc(e.text)}${knopf}</div>
          <div class="rechts">
            <div class="zeit">${zeit}</div>
            ${this._darf ? '<button class="del" data-aktion="loeschen" title="Eintrag löschen"><span>Löschen?</span><ha-icon icon="mdi:delete-outline"></ha-icon></button>' : ''}
          </div>
        </div>
        ${medien}` });
    });
    if (!teile.length) teile.push({ key: 'leer', html: 'Noch keine Benachrichtigungen.' });
    return teile;
  }

  // Gleicht die angezeigten Elemente mit der Liste ab: Unveränderte bleiben stehen,
  // nur neue oder geänderte Einträge werden neu gebaut, gelöschte entfernt.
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
    // Erster Tipp macht den Knopf „scharf“, zweiter Tipp innerhalb von 4 s löscht.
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
    if (btn.dataset.aktion === 'video') return; // läuft über die Zeiger-Ereignisse
    if (btn.dataset.aktion === 'bestaetigen') {
      if (!this._hass || btn.disabled) return;
      btn.disabled = true;
      btn.lastChild.textContent = 'Wird bestätigt …';
      const [d, s] = this._cfg.script_bestaetigen.split('.');
      this._hass.callService(d, s, { kennung: btn.dataset.kennung }).catch(() => {
        btn.disabled = false;
        btn.lastChild.textContent = 'Bestätigen';
      });
      return;
    }
    if (!this._hass || !this._darf) return;
    if (!this._scharf(btn)) return;
    clearTimeout(this._timer);
    const [domain, service] = this._cfg.script.split('.');
    const eintrag = btn.closest('.eintrag');
    eintrag.classList.add('weg');
    this._hass.callService(domain, service, { zeit: eintrag.dataset.zeit });
  }
}

const BV_SCHEMA = [
  { name: 'titel', selector: { text: {} } },
  { name: 'bild_tage', selector: { number: { min: 1, max: 365, mode: 'box', unit_of_measurement: 'Tage' } } },
  { name: 'nur_admin', selector: { boolean: {} } },
];
const BV_LABELS = { titel: 'Titel', bild_tage: 'Bilder und Videos anzeigen für', nur_admin: 'Löschen nur für Administratoren' };

class BenachrichtigungsVerlaufCardEditor extends HTMLElement {
  setConfig(config) { this._cfg = config || {}; this._baue(); }
  set hass(hass) { this._hass = hass; this._baue(); }
  _baue() {
    if (!this._hass || !this._cfg) return;
    if (!this._form) {
      this._form = document.createElement('ha-form');
      this._form.computeLabel = (s) => BV_LABELS[s.name] || s.name;
      this._form.addEventListener('value-changed', (ev) => {
        const neu = Object.assign({}, this._cfg, ev.detail.value);
        if (!neu.titel) delete neu.titel;
        this._cfg = neu;
        this.dispatchEvent(new CustomEvent('config-changed', { detail: { config: neu }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.schema = BV_SCHEMA;
    this._form.data = Object.assign({ bild_tage: 30, nur_admin: true }, this._cfg);
  }
}
if (!customElements.get('benachrichtigungs-verlauf-card-editor')) {
  customElements.define('benachrichtigungs-verlauf-card-editor', BenachrichtigungsVerlaufCardEditor);
}

if (!customElements.get('benachrichtigungs-verlauf-card')) {
  customElements.define('benachrichtigungs-verlauf-card', BenachrichtigungsVerlaufCard);
  window.customCards = window.customCards || [];
  window.customCards.push({ type: 'benachrichtigungs-verlauf-card', name: 'Benachrichtigungsverlauf', description: 'Verlauf der Push-Nachrichten mit Löschen einzelner Einträge' });
}
