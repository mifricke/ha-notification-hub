// Browser tests for the Notification Hub card with a stub `hass` object.
// Run with: node --test tests/frontend/
const { test, before, after } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const CARD = fs.readFileSync(
  path.join(__dirname, '../../custom_components/notification_hub/frontend/notification-hub-card.js'),
  'utf8',
);
const ORIGIN = 'http://nh.test';

// Stub of the Home Assistant frontend: a websocket subscription the test can push
// lists into, and a recorder for service calls.
const STUB = `
window.calls = [];
window.failCalls = false;
window.makeHass = (opts = {}) => ({
  language: opts.language || 'de',
  locale: { language: opts.language || 'de' },
  user: { is_admin: opts.admin !== false },
  states: {},
  callService(domain, service, data) {
    window.calls.push({ domain, service, data });
    return window.failCalls ? Promise.reject(new Error('fail')) : Promise.resolve();
  },
  connection: {
    subscribeMessage(cb, msg) {
      window.subscribed = msg;
      if (opts.subscribeFails) return Promise.reject({ code: 'not_loaded' });
      window.push = (entries) => cb({ entries });
      return Promise.resolve(() => { window.unsubscribed = true; });
    },
  },
});
window.mount = (config, opts) => {
  const card = document.createElement(opts && opts.tag || 'notification-hub-card');
  card.setConfig(config || {});
  document.body.appendChild(card);
  card.hass = window.makeHass(opts);
  window.card = card;
  return card;
};
`;

let browser;
let page;

async function openPage(query = '') {
  if (page) await page.close();
  page = await browser.newPage();
  await page.route(`${ORIGIN}/**`, (route) => {
    const url = new URL(route.request().url());
    if (url.pathname === '/card.js') {
      return route.fulfill({ contentType: 'text/javascript', body: CARD });
    }
    return route.fulfill({
      contentType: 'text/html',
      body: `<!doctype html><html><body><script>${STUB}</script><script type="module" src="/card.js${query}"></script></body></html>`,
    });
  });
  await page.goto(`${ORIGIN}/`);
  await page.waitForFunction(() => customElements.get('notification-hub-card'));
}

const iso = (d) => {
  // Local ISO time with offset, like the integration writes it
  const pad = (n, l = 2) => String(n).padStart(l, '0');
  const off = -d.getTimezoneOffset();
  const sign = off >= 0 ? '+' : '-';
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}.${pad(d.getMilliseconds(), 3)}${sign}${pad(Math.floor(Math.abs(off) / 60))}:${pad(Math.abs(off) % 60)}`;
};

function entry(overrides) {
  return {
    time: iso(new Date()), title: 'Titel', message: 'Text', image: '', video: '', camera: '',
    system: false, priority: 'normal', id: '', open_until: '', status: '', status_time: '',
    ...overrides,
  };
}

const shadow = (fn, ...args) => page.evaluate(fn, ...args);

before(async () => {
  browser = await chromium.launch();
});
after(async () => {
  await browser.close();
});

test('subscribes and renders headings, time, icons, badges and escaping', async () => {
  await openPage();
  const now = new Date();
  const yesterday = new Date(now.getTime() - 86400000);
  const old = new Date(2025, 2, 7, 9, 5);
  const list = [
    entry({ time: iso(now), title: '<b>Haustür</b>', message: 'a & "b"', priority: 'urgent', icon: 'mdi:garage-open' }),
    entry({ time: iso(new Date(now.getTime() - 1000)), priority: 'quiet', system: true }),
    entry({ time: iso(yesterday), priority: 'critical', icon: 'mdi:fire', id: 'meldung_1', open_until: iso(new Date(now.getTime() - 1000)) }),
    entry({ time: iso(old), system: true }),
  ];
  const result = await shadow((l) => {
    window.mount({ title: 'Benachrichtigungen' });
    window.push(l);
    const sr = window.card.shadowRoot;
    return {
      subscribed: window.subscribed,
      heading: sr.querySelector('.header').textContent,
      days: [...sr.querySelectorAll('h3')].map((h) => h.textContent),
      titles: [...sr.querySelectorAll('.title')].map((t) => t.innerHTML),
      content: sr.querySelector('.list .content').innerHTML,
      icons: [...sr.querySelectorAll('.icon')].map((i) => i.className + ' ' + i.firstElementChild.getAttribute('icon')),
      badges: [...sr.querySelectorAll('.entry')].map((e) => [...e.querySelectorAll('.badge')].map((b) => b.textContent)),
      pinned: [...sr.querySelectorAll('.pinned .alert')].map((e) => e.querySelector('.title').textContent),
      pill: sr.querySelector('.pill').textContent,
      times: [...sr.querySelectorAll('.time')].map((t) => t.textContent),
      fullTime: sr.querySelectorAll('.list .time')[2].title,
      dels: sr.querySelectorAll('.delete').length,
      grid: window.card.getGridOptions(),
    };
  }, list);
  assert.deepEqual(result.subscribed, { type: 'notification_hub/subscribe' });
  assert.equal(result.heading, 'Benachrichtigungen');
  // The open critical notification of yesterday is pinned on top, without heading
  assert.deepEqual(result.days, ['Heute', '07.03.2025']);
  assert.deepEqual(result.pinned, ['Titel']);
  assert.equal(result.pill, '1 offen');
  assert.equal(result.titles[1], '&lt;b&gt;Haustür&lt;/b&gt;');
  assert.match(result.content, /a &amp; "b"|a &amp; &quot;b&quot;/);
  assert.deepEqual(result.icons, [
    'icon i-critical mdi:fire',
    'icon i-urgent mdi:garage-open',
    'icon i-system mdi:cog-outline',
    'icon i-system mdi:cog-outline',
  ]);
  assert.deepEqual(result.badges, [['Kritisch', 'Unbestätigt'], ['Dringend'], ['Leise', 'System'], ['System']]);
  // Relative within the hour, else the clock time; the pinned one also shows the date
  assert.match(result.times[0], /^\d+\. \S+ \d\d:\d\d$/);
  assert.deepEqual(result.times.slice(1), ['Jetzt', 'Jetzt', '09:05']);
  assert.equal(result.fullTime, '7. März 09:05');
  assert.equal(result.dels, 3);
  assert.deepEqual(result.grid, { columns: 'full', rows: 'auto' });
});

test('line breaks in the message are shown', async () => {
  await openPage();
  const res = await shadow((l) => {
    window.mount({});
    window.push(l);
    const m = window.card.shadowRoot.querySelector('.message');
    const lines = Math.round(m.getBoundingClientRect().height / parseFloat(getComputedStyle(m).lineHeight));
    return { text: m.textContent, lines, space: getComputedStyle(m).whiteSpace };
  }, [entry({ message: '\nZeile 1\nZeile 2\n\nZeile 4  mit   Leerzeichen\n' })]);
  assert.equal(res.text, 'Zeile 1\nZeile 2\n\nZeile 4  mit   Leerzeichen');
  assert.equal(res.space, 'pre-line');
  assert.equal(res.lines, 4);
});

test('empty list and subscription error', async () => {
  await openPage();
  const empty = await shadow(() => {
    window.mount({});
    window.push([]);
    return window.card.shadowRoot.querySelector('.empty').textContent;
  });
  assert.equal(empty, 'Noch keine Benachrichtigungen.');
  await openPage();
  await shadow(() => { window.mount({}, { subscribeFails: true }); });
  await page.waitForFunction(() => window.card.shadowRoot.querySelector('.empty')
    && window.card.shadowRoot.querySelector('.empty').textContent.includes('nicht eingerichtet'));
});

test('two-tap delete calls the integration action, admins only', async () => {
  await openPage();
  const e = entry({});
  const res = await shadow(async (l) => {
    window.mount({});
    window.push(l);
    const sr = window.card.shadowRoot;
    const del = sr.querySelector('.delete');
    del.click();
    const armed = del.classList.contains('armed') && window.calls.length === 0;
    del.click();
    return { armed, calls: window.calls, removing: sr.querySelector('.entry').classList.contains('removing') };
  }, [e]);
  assert.ok(res.armed);
  assert.deepEqual(res.calls, [{ domain: 'notification_hub', service: 'delete', data: { time: e.time } }]);
  assert.ok(res.removing);

  // Failed delete makes the entry visible again
  await openPage();
  await shadow((l) => { window.failCalls = true; window.mount({}); window.push(l); const d = window.card.shadowRoot.querySelector('.delete'); d.click(); d.click(); }, [e]);
  await page.waitForFunction(() => !window.card.shadowRoot.querySelector('.entry').classList.contains('removing'));

  await openPage();
  const counts = await shadow((l) => {
    const n = (cfg, admin) => { const c = window.mount(cfg, { admin }); window.push(l); const k = c.shadowRoot.querySelectorAll('.delete').length; c.remove(); return k; };
    const row = (cfg) => [n(cfg, true), n(cfg, false)];
    // Changing the option later (card editor) applies right away
    const c = window.mount({ allow_delete: 'none' }, { admin: true }); window.push(l);
    const before = c.shadowRoot.querySelectorAll('.delete').length;
    c.setConfig({ allow_delete: 'admins' });
    const after = c.shadowRoot.querySelectorAll('.delete').length;
    return {
      default: row({}), admins: row({ allow_delete: 'admins' }), all: row({ allow_delete: 'all' }),
      none: row({ allow_delete: 'none' }), unknown: row({ allow_delete: 'x' }),
      // Option names up to 1.5 and of 1.6
      oldTrue: row({ admin_only: true }), oldFalse: row({ admin_only: false }),
      v16: row({ show_delete_button: 'none' }), both: row({ allow_delete: 'all', show_delete_button: 'none' }), changed: [before, after],
    };
  }, [e]);
  assert.deepEqual(counts, {
    default: [1, 0], admins: [1, 0], all: [1, 1], none: [0, 0], unknown: [1, 0],
    oldTrue: [1, 0], oldFalse: [1, 1], v16: [0, 0], both: [1, 1], changed: [0, 1],
  });
});

test('card editor: options, old option names migrated', async () => {
  await openPage();
  const res = await shadow(() => {
    const ed = customElements.get('notification-hub-card').getConfigElement();
    document.body.appendChild(ed);
    ed.setConfig({ admin_only: false });
    ed.hass = window.makeHass();
    const form = ed.querySelector('ha-form');
    let sent = null;
    ed.addEventListener('config-changed', (ev) => { sent = ev.detail.config; });
    form.dispatchEvent(new CustomEvent('value-changed', { detail: { value: Object.assign({}, form.data, { title: 'T' }) } }));
    return {
      names: form.schema.map((f) => f.name),
      labels: form.schema.map((f) => form.computeLabel(f)),
      options: form.schema.find((f) => f.name === 'allow_delete').selector.select.options,
      data: form.data.allow_delete,
      sent,
    };
  });
  assert.deepEqual(res.names, ['title', 'max_entries', 'show_filters', 'compact_older', 'show_download_button', 'allow_delete']);
  assert.deepEqual(res.labels, [
    'Titel', 'Einträge vor „Ältere anzeigen“ (leer: alle)', 'Filter anzeigen', 'Bilder älterer Tage verkleinern',
    'Download-Knopf anzeigen', 'Löschen erlauben für',
  ]);
  assert.deepEqual(res.options, [
    { value: 'admins', label: 'Administratoren' }, { value: 'all', label: 'Alle Benutzer' }, { value: 'none', label: 'Niemanden' },
  ]);
  assert.equal(res.data, 'all');
  assert.deepEqual(res.sent, { title: 'T', allow_delete: 'all', show_filters: true, compact_older: true, show_download_button: true });
});

test('only changed entries are rebuilt', async () => {
  await openPage();
  const a = entry({ time: iso(new Date(Date.now() - 2000)), title: 'a', image: '/a.jpg' });
  const b = entry({ time: iso(new Date(Date.now() - 1000)), title: 'b' });
  const res = await shadow(([a, b]) => {
    window.mount({});
    window.push([b, a]);
    const sr = window.card.shadowRoot;
    const nodes = () => Object.fromEntries([...sr.querySelectorAll('.entry')].map((n) => [n.dataset.time, n]));
    const before = nodes();
    const c = { ...b, time: new Date().toISOString(), title: 'c' };
    window.push([c, b, { ...a, video: '/a.mp4' }]);
    const after1 = nodes();
    window.push([c, { ...a, video: '/a.mp4' }]);
    const after2 = nodes();
    return {
      keptB: before[b.time] === after1[b.time],
      replacedA: before[a.time] !== after1[a.time],
      hasVideo: !!after1[a.time].querySelector('video'),
      keptA: after1[a.time] === after2[a.time],
      titles: [...sr.querySelectorAll('.title')].map((t) => t.textContent),
    };
  }, [a, b]);
  assert.ok(res.keptB);
  assert.ok(res.replacedA);
  assert.ok(res.hasVideo);
  assert.ok(res.keptA);
  assert.deepEqual(res.titles, ['c', 'a']);
});

test('video player markup, tap and swipe', async () => {
  await openPage();
  const e = entry({ image: '/a.jpg', video: '/a.mp4' });
  const res = await shadow((l) => {
    // Stub media playback: headless has no real clip
    const state = new WeakMap();
    Object.defineProperty(HTMLMediaElement.prototype, 'paused', { configurable: true, get() { return !state.get(this); } });
    Object.defineProperty(HTMLMediaElement.prototype, 'duration', { configurable: true, get() { return 15; } });
    HTMLMediaElement.prototype.play = function () { state.set(this, true); window.played = (window.played || 0) + 1; return Promise.resolve(); };
    HTMLMediaElement.prototype.pause = function () { state.set(this, false); };
    window.mount({});
    window.push(l);
    const sr = window.card.shadowRoot;
    const box = sr.querySelector('.video');
    const v = box.querySelector('video');
    const r = box.getBoundingClientRect();
    const ev = (type, x, y) => box.dispatchEvent(new PointerEvent(type, { bubbles: true, composed: true, clientX: x, clientY: y, pointerId: 1 }));
    const markup = {
      muted: v.muted, playsinline: v.hasAttribute('playsinline'), preload: v.getAttribute('preload'),
      controls: v.hasAttribute('controls'), pip: v.hasAttribute('disablepictureinpicture'),
      remote: v.hasAttribute('disableremoteplayback'), preview: !!box.querySelector('img.preview'),
      play: !!box.querySelector('.play'), margin: getComputedStyle(box).margin,
    };
    // Tap with a slightly moving finger: pointer events plus the click of the browser
    ev('pointerdown', r.left + 10, r.top + 10); ev('pointermove', r.left + 20, r.top + 16); ev('pointerup', r.left + 20, r.top + 16);
    box.click();
    const afterTap = !v.paused;
    // The browser starts scrolling and cancels the pointer; its click still toggles
    ev('pointerdown', r.left + 10, r.top + 10); ev('pointercancel', r.left + 10, r.top + 30);
    box.click();
    const afterSecondTap = v.paused;
    // A tap on the play symbol in the middle works like anywhere else
    const center = sr.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    const playHitsBox = center === v;
    ev('pointerdown', r.left + 10, r.top + 10);
    ev('pointermove', r.left + r.width / 2, r.top + 12);
    const seek = v.currentTime;
    const seeking = box.classList.contains('seeking');
    ev('pointerup', r.left + r.width / 2, r.top + 12);
    // The click after a swipe does not toggle playback
    const playedBefore = window.played;
    box.click();
    const clickAfterSwipeIgnored = window.played === playedBefore && v.paused;
    return { markup, afterTap, afterSecondTap, seek, seeking, playHitsBox, clickAfterSwipeIgnored };
  }, [e]);
  assert.deepEqual(res.markup, {
    muted: true, playsinline: true, preload: 'metadata', controls: false, pip: true, remote: true,
    preview: true, play: true, margin: '0px 2px 12px 52px',
  });
  assert.ok(res.afterTap);
  assert.ok(res.afterSecondTap);
  assert.ok(res.seeking);
  assert.ok(Math.abs(res.seek - 7.5) < 0.1, `seek ${res.seek}`);
  assert.ok(res.playHitsBox);
  assert.ok(res.clickAfterSwipeIgnored);
});

test('download button: clip if there is one, otherwise the snapshot', async () => {
  await openPage();
  const t = new Date(2026, 11, 14, 18, 42, 5);
  const list = [
    entry({ time: iso(t), title: 'Haustür öffnet', image: '/api/notification_hub/media/a.jpg?authSig=x' }),
    entry({ time: iso(new Date(t - 60000)), title: 'Einfahrt', image: '/b.jpg', video: '/api/notification_hub/media/b.mp4?authSig=y' }),
    entry({ time: iso(new Date(t - 120000)), title: 'Nur Text' }),
  ];
  const res = await shadow((l) => {
    const state = new WeakMap();
    Object.defineProperty(HTMLMediaElement.prototype, 'paused', { configurable: true, get() { return !state.get(this); } });
    HTMLMediaElement.prototype.play = function () { state.set(this, true); window.played = (window.played || 0) + 1; return Promise.resolve(); };
    HTMLMediaElement.prototype.pause = function () { state.set(this, false); };
    // Fixed date for the file names: older days would only show small previews
    window.mount({ compact_older: false });
    window.push(l);
    const sr = window.card.shadowRoot;
    const links = [...sr.querySelectorAll('.entry')].map((e) => {
      const a = e.querySelector('.download');
      return a && { href: a.getAttribute('href'), name: a.getAttribute('download'), title: a.title };
    });
    // A click on the button keeps its default action and does not start the clip
    let prevented = null;
    window.addEventListener('click', (ev) => { prevented = ev.defaultPrevented; ev.preventDefault(); }, { once: true });
    const box = sr.querySelector('.video');
    const btn = box.querySelector('.download');
    const r = btn.getBoundingClientRect();
    const pe = (type, x) => btn.dispatchEvent(new PointerEvent(type, { bubbles: true, composed: true, clientX: x, clientY: r.top + 5, pointerId: 3 }));
    pe('pointerdown', r.left + 5); pe('pointermove', r.left - 60); pe('pointerup', r.left - 60);
    btn.click();
    const hidden = (cls) => { box.classList.add(cls); const d = getComputedStyle(btn).display; box.classList.remove(cls); return d; };
    return { links, prevented, played: window.played || 0, seeking: box.classList.contains('seeking'),
      top: Math.round(r.top - box.getBoundingClientRect().top), right: Math.round(box.getBoundingClientRect().right - r.right),
      playing: hidden('playing'), paused: getComputedStyle(btn).display };
  }, list);
  assert.deepEqual(res.links, [
    { href: '/api/notification_hub/media/a.jpg?authSig=x', name: 'haustuer-oeffnet_2026-12-14_18-42.jpg', title: 'Herunterladen' },
    { href: '/api/notification_hub/media/b.mp4?authSig=y', name: 'einfahrt_2026-12-14_18-41.mp4', title: 'Herunterladen' },
    null,
  ]);
  assert.equal(res.prevented, false);
  assert.equal(res.played, 0);
  assert.equal(res.seeking, false);
  assert.deepEqual([res.top, res.right], [8, 8]);
  assert.equal(res.playing, 'none');
  assert.equal(res.paused, 'flex');
});

test('download button can be turned off', async () => {
  await openPage();
  const res = await shadow((l) => {
    const count = (cfg) => { const c = window.mount(cfg); window.push(l); const n = c.shadowRoot.querySelectorAll('.download').length; c.remove(); return n; };
    return { default: count({}), on: count({ show_download_button: true }), off: count({ show_download_button: false }) };
  }, [entry({ image: '/a.jpg' }), entry({ time: iso(new Date(Date.now() - 1000)), image: '/b.jpg', video: '/b.mp4' })]);
  assert.deepEqual(res, { default: 2, on: 2, off: 0 });
});

test('video shows the snapshot again after the end', async () => {
  await openPage();
  const e = entry({ image: '/a.jpg', video: '/a.mp4' });
  const res = await shadow((l) => {
    const state = new WeakMap();
    let ended = false;
    Object.defineProperty(HTMLMediaElement.prototype, 'paused', { configurable: true, get() { return !state.get(this); } });
    Object.defineProperty(HTMLMediaElement.prototype, 'ended', { configurable: true, get() { return ended; } });
    Object.defineProperty(HTMLMediaElement.prototype, 'duration', { configurable: true, get() { return 15; } });
    HTMLMediaElement.prototype.play = function () { ended = false; state.set(this, true); window.played = (window.played || 0) + 1; return Promise.resolve(); };
    HTMLMediaElement.prototype.pause = function () { state.set(this, false); };
    window.mount({});
    window.push(l);
    const box = window.card.shadowRoot.querySelector('.video');
    const v = box.querySelector('video');
    const preview = box.querySelector('img.preview');
    const shown = () => getComputedStyle(preview).display !== 'none';
    box.click();
    v.dispatchEvent(new Event('playing'));
    const whilePlaying = shown();
    ended = true;
    state.set(v, false);
    v.dispatchEvent(new Event('pause'));
    v.dispatchEvent(new Event('ended'));
    const afterEnd = { preview: shown(), playing: box.classList.contains('playing'), bar: box.querySelector('.progress').style.width };
    box.click();
    v.dispatchEvent(new Event('playing'));
    return { whilePlaying, afterEnd, played: window.played, again: !shown() };
  }, [e]);
  assert.equal(res.whilePlaying, false);
  assert.deepEqual(res.afterEnd, { preview: true, playing: false, bar: '0px' });
  assert.equal(res.played, 2);
  assert.ok(res.again);
});

test('video shows loading dots until the first frame and while buffering', async () => {
  await openPage();
  const e = entry({ image: '/a.jpg', video: '/a.mp4' });
  const res = await shadow((l) => {
    const state = new WeakMap();
    Object.defineProperty(HTMLMediaElement.prototype, 'paused', { configurable: true, get() { return !state.get(this); } });
    Object.defineProperty(HTMLMediaElement.prototype, 'ended', { configurable: true, get() { return false; } });
    HTMLMediaElement.prototype.play = function () { state.set(this, true); this.dispatchEvent(new Event('play')); return Promise.resolve(); };
    HTMLMediaElement.prototype.pause = function () { state.set(this, false); this.dispatchEvent(new Event('pause')); };
    window.mount({});
    window.push(l);
    const box = window.card.shadowRoot.querySelector('.video');
    const v = box.querySelector('video');
    const loader = box.querySelector('.loader');
    const shown = () => getComputedStyle(loader).display !== 'none';
    const out = { before: shown() };
    box.click();
    out.afterTap = shown();
    v.dispatchEvent(new Event('playing'));
    out.afterFrame = shown();
    v.dispatchEvent(new Event('waiting'));
    out.buffering = shown();
    v.dispatchEvent(new Event('playing'));
    out.resumed = shown();
    v.dispatchEvent(new Event('waiting'));
    box.click();
    out.paused = shown();
    box.click();
    v.dispatchEvent(new Event('error'));
    out.error = shown();
    return out;
  }, [e]);
  assert.deepEqual(res, {
    before: false, afterTap: true, afterFrame: false, buffering: true, resumed: false, paused: false, error: false,
  });
});

test('confirm button: open, confirming, failure, confirmed, expired', async () => {
  await openPage();
  const now = Date.now();
  const open = entry({ priority: 'critical', id: 'meldung_x', open_until: iso(new Date(now + 600000)) });
  const res = await shadow(async (l) => {
    window.mount({}, { admin: false });
    window.push(l);
    const sr = window.card.shadowRoot;
    const btn = sr.querySelector('.confirm');
    const label = btn.textContent;
    btn.click();
    const during = { message: btn.textContent, disabled: btn.disabled };
    return { label, during, calls: window.calls };
  }, [open]);
  assert.equal(res.label, 'Bestätigen');
  assert.deepEqual(res.during, { message: 'Wird bestätigt …', disabled: true });
  assert.deepEqual(res.calls, [{ domain: 'notification_hub', service: 'confirm', data: { id: 'meldung_x' } }]);

  await openPage();
  await shadow((l) => { window.failCalls = true; window.mount({}); window.push(l); window.card.shadowRoot.querySelector('.confirm').click(); }, [open]);
  await page.waitForFunction(() => {
    const b = window.card.shadowRoot.querySelector('.confirm');
    return !b.disabled && b.textContent === 'Bestätigen';
  });

  const badges = await shadow((l) => {
    window.push(l);
    return [...window.card.shadowRoot.querySelectorAll('.entry')].map((e) => [
      [...e.querySelectorAll('.badge')].map((b) => b.textContent), !!e.querySelector('.confirm'),
    ]);
  }, [
    { ...open, status: 'confirmed', status_time: iso(new Date()) },
    { ...open, time: iso(new Date(now - 5000)), open_until: iso(new Date(now - 1000)) },
  ]);
  // Unconfirmed after the repeat window: pinned with badge and a confirm button that
  // still works; the confirmed one is a normal entry with a green tick
  assert.deepEqual(badges, [[['Kritisch', 'Unbestätigt'], true], [['Kritisch', 'Bestätigt'], false]]);
  const look = await shadow(() => {
    const sr = window.card.shadowRoot;
    return { meta: sr.querySelector('.alert .meta').textContent.trim().split('·')[1].trim(),
      icon: sr.querySelector('.list .icon').className + ' ' + sr.querySelector('.list .icon ha-icon').getAttribute('icon') };
  });
  assert.deepEqual(look, { meta: 'Keine weiteren Erinnerungen', icon: 'icon i-ok mdi:check-circle-outline' });
});

test('English UI for non-German users', async () => {
  await openPage();
  const res = await shadow((l) => {
    window.mount({}, { language: 'en' });
    window.push(l);
    const sr = window.card.shadowRoot;
    return { day: sr.querySelector('h3').textContent, badge: sr.querySelector('.badge').textContent };
  }, [entry({ priority: 'urgent' })]);
  assert.deepEqual(res, { day: 'Today', badge: 'Urgent' });
});

test('unsubscribes when removed', async () => {
  await openPage();
  const res = await shadow(async (l) => {
    window.mount({}); window.push(l);
    window.card.remove();
    await new Promise((r) => setTimeout(r, 0));
    return window.unsubscribed === true;
  }, []);
  assert.ok(res);
});

test('dates follow the user language and clock format', async () => {
  await openPage();
  const t = new Date(2025, 2, 7, 21, 5);
  const res = await shadow((l) => {
    const fr = window.mount({}, { language: 'fr' });
    window.push(l);
    const frDay = fr.shadowRoot.querySelector('h3').textContent;
    const frBadge = fr.shadowRoot.querySelector('.badge').textContent;
    const en = document.createElement('notification-hub-card');
    en.setConfig({});
    document.body.appendChild(en);
    const hass = window.makeHass({ language: 'en' });
    hass.locale.time_format = '12';
    en.hass = hass;
    window.push(l);
    const today = [...fr.shadowRoot.querySelectorAll('h3')].map((h) => h.textContent);
    return { frDay, frBadge, enTime: en.shadowRoot.querySelectorAll('.time')[1].textContent, today };
  }, [entry({ priority: 'urgent' }), entry({ time: iso(t) })]);
  assert.equal(res.frDay, "Aujourd’hui");
  assert.equal(res.frBadge, 'Urgent');
  assert.equal(res.enTime, '9:05 PM');
  assert.equal(res.today[1], '07/03/2025');
});

test('shows all entries or the configured number, media always when present', async () => {
  await openPage();
  const now = Date.now();
  const list = [0, 1, 2].map((i) => entry({ time: iso(new Date(now - i * 1000)), title: `n${i}`, image: i === 2 ? '/old.jpg' : '' }));
  list.push(entry({ time: iso(new Date(now - 90 * 86400000)), title: 'old', image: '/old.jpg' }));
  const res = await shadow((l) => {
    const titles = (c) => [...c.shadowRoot.querySelectorAll('.title')].map((t) => t.textContent);
    const all = window.mount({ media_days: 1 });
    window.push(l);
    const allTitles = titles(all);
    const old = () => all.shadowRoot.querySelectorAll('.entry')[3];
    // Older days show a small preview that opens the full image
    const compact = { thumb: !!old().querySelector('.thumb img'), media: !!old().querySelector('.media') };
    old().querySelector('.thumb').click();
    const expanded = { thumb: !!old().querySelector('.thumb'), media: !!old().querySelector('.media img') };
    const full = window.mount({ compact_older: false });
    window.push(l);
    const noCompact = !!full.shadowRoot.querySelectorAll('.entry')[3].querySelector('.media img');
    const two = window.mount({ max_entries: 2 });
    window.push(l);
    const more = two.shadowRoot.querySelector('.more');
    const before = { titles: titles(two), more: more.hidden ? null : more.textContent, days: two.shadowRoot.querySelectorAll('h3').length };
    more.click();
    return { allTitles, compact, expanded, noCompact, before, after: titles(two), moreHidden: more.hidden };
  }, list);
  assert.deepEqual(res.allTitles, ['n0', 'n1', 'n2', 'old']);
  assert.deepEqual(res.compact, { thumb: true, media: false });
  assert.deepEqual(res.expanded, { thumb: false, media: true });
  assert.ok(res.noCompact);
  assert.deepEqual(res.before, { titles: ['n0', 'n1'], more: 'Ältere anzeigen (2)', days: 1 });
  assert.deepEqual(res.after, ['n0', 'n1', 'n2', 'old']);
  assert.ok(res.moreHidden);
});

test('filter chips only for kinds that occur, with the count of all', async () => {
  await openPage();
  const now = Date.now();
  const list = [
    entry({ time: iso(new Date(now)), title: 'cam', image: '/a.jpg' }),
    entry({ time: iso(new Date(now - 1000)), title: 'sys', system: true }),
    entry({ time: iso(new Date(now - 2000)), title: 'plain' }),
    entry({ time: iso(new Date(now - 3000)), title: 'open', priority: 'critical', id: 'x', open_until: iso(new Date(now + 60000)) }),
  ];
  const res = await shadow((l) => {
    const c = window.mount({});
    window.push(l);
    const sr = c.shadowRoot;
    const chips = () => [...sr.querySelectorAll('.chip')].map((b) => (b.classList.contains('on') ? '*' : '') + b.textContent.trim());
    const titles = () => [...sr.querySelectorAll('.list .title')].map((t) => t.textContent);
    const start = { chips: chips(), titles: titles() };
    sr.querySelector('[data-filter="system"]').click();
    const system = { chips: chips(), titles: titles(), pinned: sr.querySelectorAll('.pinned .alert').length };
    // The filtered kind disappears: back to all
    window.push(l.filter((e) => !e.system));
    const gone = { chips: chips(), titles: titles() };
    const off = window.mount({ show_filters: false });
    window.push(l);
    return { start, system, gone, off: off.shadowRoot.querySelector('.filters').hidden };
  }, list);
  // The open critical one is pinned and not counted in the list
  assert.deepEqual(res.start, { chips: ['*Alle 3', 'Kamera', 'System'], titles: ['cam', 'sys', 'plain'] });
  assert.deepEqual(res.system, { chips: ['Alle 3', 'Kamera', '*System'], titles: ['sys'], pinned: 1 });
  assert.deepEqual(res.gone, { chips: ['*Alle 2', 'Kamera'], titles: ['cam', 'plain'] });
  assert.ok(res.off);
});

test('camera name and clip length on the media', async () => {
  await openPage();
  const res = await shadow((l) => {
    Object.defineProperty(HTMLMediaElement.prototype, 'duration', { configurable: true, get() { return 75.4; } });
    const c = window.mount({});
    const hass = window.makeHass();
    hass.states = { 'camera.door': { attributes: { friendly_name: 'Haustür <Kamera>' } } };
    c.hass = hass;
    window.push(l);
    const sr = c.shadowRoot;
    const v = sr.querySelector('video');
    const before = sr.querySelector('.dur').textContent;
    v.dispatchEvent(new Event('loadedmetadata'));
    return { caps: [...sr.querySelectorAll('.cap span:first-child')].map((x) => x.textContent), before, after: sr.querySelector('.dur').textContent,
      noCap: !sr.querySelectorAll('.entry')[2].querySelector('.cap') };
  }, [
    entry({ camera: 'camera.door', image: '/a.jpg', video: '/a.mp4' }),
    entry({ time: iso(new Date(Date.now() - 1000)), camera: 'camera.door', image: '/b.jpg' }),
    entry({ time: iso(new Date(Date.now() - 2000)), camera: 'camera.gone', image: '/c.jpg' }),
  ]);
  assert.deepEqual(res.caps, ['Haustür <Kamera>', 'Haustür <Kamera>']);
  assert.equal(res.before, '');
  assert.equal(res.after, '1:15');
  assert.ok(res.noCap);
});

test('touch: swipe a row to the left reveals the delete button', async () => {
  await openPage();
  const e = entry({});
  const res = await shadow(async (l) => {
    window.mount({});
    window.push(l);
    const sr = window.card.shadowRoot;
    const swipe = sr.querySelector('.swipe');
    const row = swipe.querySelector('.row');
    const r = row.getBoundingClientRect();
    const ev = (type, x, y, pointerType = 'touch') => row.dispatchEvent(new PointerEvent(type, { bubbles: true, composed: true, clientX: x, clientY: y, pointerId: 7, pointerType }));
    // Mostly vertical: scrolling, nothing happens
    ev('pointerdown', r.right - 10, r.top + 10); ev('pointermove', r.right - 25, r.top + 60); ev('pointerup', r.right - 25, r.top + 60);
    const vertical = swipe.classList.contains('open');
    // Mouse drags do not swipe
    ev('pointerdown', r.right - 10, r.top + 10, 'mouse'); ev('pointermove', r.right - 150, r.top + 10, 'mouse'); ev('pointerup', r.right - 150, r.top + 10, 'mouse');
    const mouse = swipe.classList.contains('open');
    // Short swipe snaps back
    ev('pointerdown', r.right - 10, r.top + 10); ev('pointermove', r.right - 40, r.top + 10); ev('pointerup', r.right - 40, r.top + 10);
    const short = swipe.classList.contains('open');
    ev('pointerdown', r.right - 10, r.top + 10); ev('pointermove', r.right - 60, r.top + 12);
    const btn = sr.querySelector('.swipe-del');
    const half = { transform: row.style.transform, width: btn.getBoundingClientRect().width, label: getComputedStyle(btn.querySelector('span')).display };
    ev('pointermove', r.right - 130, r.top + 12);
    const dragging = swipe.classList.contains('dragging') && row.style.transform;
    ev('pointerup', r.right - 130, r.top + 12);
    await new Promise((ok) => setTimeout(ok, 300));
    const open = { open: swipe.classList.contains('open'), transform: row.style.transform,
      width: Math.round(btn.getBoundingClientRect().width), label: getComputedStyle(btn.querySelector('span')).display };
    window.card._swipeEnded = 0;
    // A tap on the row closes it again
    row.click();
    const closed = !swipe.classList.contains('open');
    ev('pointerdown', r.right - 10, r.top + 10); ev('pointermove', r.right - 130, r.top + 12); ev('pointerup', r.right - 130, r.top + 12);
    window.card._swipeEnded = 0;
    // One tap on the revealed button deletes
    sr.querySelector('.swipe-btn').click();
    return { vertical, mouse, short, half, dragging, open, closed, calls: window.calls };
  }, [e]);
  assert.deepEqual([res.vertical, res.mouse, res.short], [false, false, false]);
  // Halfway: only the icon, the button as wide as the row moved minus the gap
  assert.equal(res.half.transform, 'translateX(-50px)');
  assert.equal(res.half.label, 'none');
  assert.ok(Math.abs(res.half.width - 42 * (0.9 + 0.1 * 50 / 112)) < 1, `width ${res.half.width}`);
  assert.equal(res.dragging, 'translateX(-120px)');
  assert.deepEqual(res.open, { open: true, transform: 'translateX(-112px)', width: 104, label: 'block' });
  assert.ok(res.closed);
  assert.deepEqual(res.calls, [{ domain: 'notification_hub', service: 'delete', data: { time: e.time } }]);
});

test('mouse: delete button shows on hover, touch screens hide it', async () => {
  await openPage();
  const list = [entry({})];
  await shadow((l) => { window.mount({}); window.push(l); }, list);
  const idle = await shadow(() => getComputedStyle(window.card.shadowRoot.querySelector('.delete')).opacity);
  const box = await shadow(() => { const r = window.card.shadowRoot.querySelector('.row').getBoundingClientRect(); return { x: r.left + 50, y: r.top + 10 }; });
  await page.mouse.move(box.x, box.y);
  await page.waitForTimeout(250);
  const hover = await shadow(() => getComputedStyle(window.card.shadowRoot.querySelector('.delete')).opacity);
  const touch = await browser.newContext({ hasTouch: true, isMobile: true });
  const tp = await touch.newPage();
  await tp.setContent(`<style>${await shadow(() => window.card.shadowRoot.querySelector('style').textContent)}</style><div class="entry"><button class="delete">x</button></div>`);
  const hidden = await tp.evaluate(() => getComputedStyle(document.querySelector('.delete')).display);
  await touch.close();
  assert.equal(idle, '0');
  assert.equal(hover, '0.8');
  assert.equal(hidden, 'none');
});

test('alarm delay: pinned countdown, code, cancel, failure, end', async () => {
  await openPage();
  const now = Date.now();
  const alarm = entry({
    kind: 'alarm', id: 'alarm_x', entity_id: 'alarm_control_panel.home', title: 'Alarm wird gleich ausgelöst',
    message: 'Haus: Alarm um 21:14:30, falls nicht abgebrochen.', priority: 'urgent', icon: 'mdi:shield-alert',
    time: iso(new Date(now - 10000)), open_until: iso(new Date(now + 20500)), code_needed: true,
  });
  const critical = entry({ priority: 'critical', id: 'meldung_x', time: iso(new Date(now - 1000)), open_until: iso(new Date(now + 600000)) });
  const res = await shadow((l) => {
    window.mount({}, { admin: false });
    window.push(l);
    const sr = window.card.shadowRoot;
    const pinned = [...sr.querySelectorAll('.pinned .entry')].map((e) => e.className);
    const box = sr.querySelector('.alarm');
    const btn = box.querySelector('[data-action="cancel-alarm"]');
    const fill = parseFloat(box.querySelector('.fill').style.width);
    // Without a code the field gets the focus and nothing is called
    btn.click();
    const focused = sr.activeElement === box.querySelector('input.code');
    box.querySelector('input.code').value = ' 1234 ';
    btn.click();
    return {
      pinned, pill: sr.querySelector('.pill').textContent,
      remain: box.querySelector('.remain b').textContent, label: box.querySelector('.remain span').textContent,
      fill, focused, during: { text: btn.textContent, disabled: btn.disabled },
      icon: box.querySelector('.icon').className, badges: box.querySelectorAll('.badge').length,
      calls: window.calls, tick: !!window.card._tick,
    };
  }, [critical, alarm]);
  assert.deepEqual(res.pinned, ['entry alert alarm', 'entry alert']);
  assert.equal(res.pill, '2 offen');
  assert.match(res.remain, /^0:2[01]$/);
  assert.equal(res.label, 'bis zum Alarm');
  assert.ok(res.fill > 55 && res.fill < 75, String(res.fill));
  assert.equal(res.focused, true);
  assert.deepEqual(res.during, { text: 'Wird abgebrochen …', disabled: true });
  assert.equal(res.icon, 'icon i-critical i-alarm');
  assert.equal(res.badges, 0);
  assert.equal(res.tick, true);
  assert.deepEqual(res.calls, [{ domain: 'notification_hub', service: 'cancel_alarm', data: { id: 'alarm_x', code: '1234' } }]);

  // A failed call shows the server's message; without a code field no code is sent
  await openPage();
  await shadow((l) => {
    window.mount({});
    window.callsBefore = 0;
    window.card._hass.callService = (domain, service, data) => {
      window.calls.push({ domain, service, data });
      return Promise.reject(new Error('Code falsch'));
    };
    window.push(l);
    window.card.shadowRoot.querySelector('[data-action="cancel-alarm"]').click();
  }, [{ ...alarm, code_needed: false }]);
  await page.waitForFunction(() => !window.card.shadowRoot.querySelector('.nh-error').hidden);
  const failed = await shadow(() => {
    const sr = window.card.shadowRoot;
    const btn = sr.querySelector('[data-action="cancel-alarm"]');
    return { error: sr.querySelector('.nh-error').textContent, text: btn.textContent, disabled: btn.disabled,
      calls: window.calls, code: !!sr.querySelector('input.code') };
  });
  assert.deepEqual(failed, { error: 'Code falsch', text: 'Alarm abbrechen', disabled: false,
    calls: [{ domain: 'notification_hub', service: 'cancel_alarm', data: { id: 'alarm_x' } }], code: false });

  // Enter in the code field cancels; the countdown keeps running in place
  await openPage();
  const enter = await shadow(async (l) => {
    window.mount({});
    window.push(l);
    const sr = window.card.shadowRoot;
    const box = sr.querySelector('.alarm');
    const input = box.querySelector('input.code');
    input.value = '42';
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, composed: true }));
    const before = box.querySelector('.remain b').textContent;
    await new Promise((r) => setTimeout(r, 1100));
    return { calls: window.calls, same: sr.querySelector('.alarm') === box, before, after: box.querySelector('.remain b').textContent };
  }, [alarm]);
  assert.deepEqual(enter.calls, [{ domain: 'notification_hub', service: 'cancel_alarm', data: { id: 'alarm_x', code: '42' } }]);
  assert.equal(enter.same, true);
  assert.notEqual(enter.before, enter.after);

  // Over: a normal entry, green when disarmed; due: "Alarm wird ausgelöst"; no ticking without delays
  const ended = await shadow((l) => {
    window.push(l);
    const sr = window.card.shadowRoot;
    const due = sr.querySelector('.alarm .remain span').textContent;
    const icons = [...sr.querySelectorAll('.list .icon')].map((i) => i.className);
    window.push([l[1]]);
    return { due, icons, pinned: sr.querySelectorAll('.pinned .entry').length, tick: !!window.card._tick };
  }, [
    { ...alarm, time: iso(new Date(now - 60000)), open_until: iso(new Date(now - 1000)) },
    { ...alarm, id: 'alarm_y', time: iso(new Date(now - 120000)), status: 'disarmed', icon: 'mdi:shield-off-outline', message: 'Unscharf geschaltet von Max' },
  ]);
  assert.deepEqual(ended, { due: 'Alarm wird ausgelöst', icons: ['icon i-ok'], pinned: 0, tick: false });
});
