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
      content: sr.querySelector('.content').innerHTML,
      icons: [...sr.querySelectorAll('.icon')].map((i) => i.className + ' ' + i.firstElementChild.getAttribute('icon')),
      badges: [...sr.querySelectorAll('.entry')].map((e) => [...e.querySelectorAll('.badge')].map((b) => b.textContent)),
      time: sr.querySelectorAll('.time')[3].textContent,
      dels: sr.querySelectorAll('.delete').length,
      grid: window.card.getGridOptions(),
    };
  }, list);
  assert.deepEqual(result.subscribed, { type: 'notification_hub/subscribe' });
  assert.equal(result.heading, 'Benachrichtigungen');
  assert.deepEqual(result.days, ['Heute', 'Gestern', '07.03.2025']);
  assert.equal(result.titles[0], '&lt;b&gt;Haustür&lt;/b&gt;');
  assert.match(result.content, /a &amp; "b"|a &amp; &quot;b&quot;/);
  assert.deepEqual(result.icons, [
    'icon i-urgent mdi:garage-open',
    'icon i-system mdi:cog-outline',
    'icon i-critical mdi:fire',
    'icon i-system mdi:cog-outline',
  ]);
  assert.deepEqual(result.badges, [['Dringend'], ['Leise', 'System'], ['Kritisch', 'Unbestätigt'], ['System']]);
  assert.equal(result.time, '7. März 09:05');
  assert.equal(result.dels, 4);
  assert.deepEqual(result.grid, { columns: 'full', rows: 'auto' });
});

test('line breaks in the message are shown', async () => {
  await openPage();
  const res = await shadow((l) => {
    window.mount({});
    window.push(l);
    const m = window.card.shadowRoot.querySelector('.message');
    const tops = new Set([...m.getClientRects()].map((r) => Math.round(r.top)));
    return { text: m.textContent, lines: tops.size, space: getComputedStyle(m).whiteSpace };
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
    const c = window.mount({ show_delete_button: 'none' }, { admin: true }); window.push(l);
    const before = c.shadowRoot.querySelectorAll('.delete').length;
    c.setConfig({ show_delete_button: 'admins' });
    const after = c.shadowRoot.querySelectorAll('.delete').length;
    return {
      default: row({}), admins: row({ show_delete_button: 'admins' }), all: row({ show_delete_button: 'all' }),
      none: row({ show_delete_button: 'none' }), unknown: row({ show_delete_button: 'x' }),
      // Option name up to 1.5
      oldTrue: row({ admin_only: true }), oldFalse: row({ admin_only: false }), changed: [before, after],
    };
  }, [e]);
  assert.deepEqual(counts, {
    default: [1, 0], admins: [1, 0], all: [1, 1], none: [0, 0], unknown: [1, 0],
    oldTrue: [1, 0], oldFalse: [1, 1], changed: [0, 1],
  });
});

test('card editor: delete button choice, old option name migrated', async () => {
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
      options: form.schema.find((f) => f.name === 'show_delete_button').selector.select.options,
      data: form.data.show_delete_button,
      sent,
    };
  });
  assert.deepEqual(res.names, ['title', 'max_entries', 'show_download_button', 'show_delete_button']);
  assert.deepEqual(res.labels, ['Titel', 'Angezeigte Einträge (leer: alle)', 'Download-Knopf anzeigen', 'Löschen-Knopf anzeigen für']);
  assert.deepEqual(res.options, [
    { value: 'admins', label: 'Administratoren' }, { value: 'all', label: 'Alle Benutzer' }, { value: 'none', label: 'Niemanden' },
  ]);
  assert.equal(res.data, 'all');
  assert.deepEqual(res.sent, { title: 'T', show_delete_button: 'all', show_download_button: true });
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
    muted: true, playsinline: true, preload: 'none', controls: false, pip: true, remote: true,
    preview: true, play: true, margin: '6px 10px 0px 42px',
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
    window.mount({});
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
  assert.deepEqual([res.top, res.right], [6, 6]);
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
  // Unconfirmed after the repeat window: badge plus a confirm button that still works
  assert.deepEqual(badges, [[['Kritisch', 'Bestätigt'], false], [['Kritisch', 'Unbestätigt'], true]]);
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
  assert.equal(res.enTime, 'Mar 7 9:05 PM');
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
    const oldImage = !!all.shadowRoot.querySelectorAll('.entry')[3].querySelector('.media img');
    const two = window.mount({ max_entries: 2 });
    window.push(l);
    return { allTitles, oldImage, twoTitles: titles(two), days: [...two.shadowRoot.querySelectorAll('h3')].length };
  }, list);
  assert.deepEqual(res.allTitles, ['n0', 'n1', 'n2', 'old']);
  assert.ok(res.oldImage);
  assert.deepEqual(res.twoTitles, ['n0', 'n1']);
  assert.equal(res.days, 1);
});
