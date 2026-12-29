// One registration per language. Never handle other pages or cache API replies.
'use strict';

const page = self.registration.scope;
const match = /\/my(?:\.([a-z]{2}|zh-CN))?\.html$/.exec(page);
const lang = match?.[1] || 'en';
const stem = lang === 'en' ? 'my' : 'my.' + lang;
const prefix = 'pw-my-' + lang + '-';
// Bump when changing the offline page or its assets.
const version = prefix + '10';
const files = [
  stem + '.html', 'my.js', 'my.css', 'assets/' + stem + '.webmanifest',
  'assets/apple-touch-icon.png', 'assets/icon.png', 'assets/icon-512.png',
  'art/aurora-light.webp', 'art/aurora-dark.webp',
].map(path => new URL(path, page).href);

const usable = (response, url) => response?.url === url && response.status === 200 &&
  response.type === 'basic' && !response.redirected;

self.addEventListener('install', event => {
  event.waitUntil((async () => {
    if (files[0] !== page) throw new Error('Unexpected scope');
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 15000);
    try {
      const cache = await caches.open(version);
      await cache.addAll(files.map(url => new Request(url, {
        credentials: 'omit', cache: 'reload', redirect: 'error', signal: controller.signal,
        referrerPolicy: 'no-referrer',
      })));
      // addAll also accepts empty 204 replies. Do not replace a working offline shell with one.
      for (const url of files) {
        if (!usable(await cache.match(url), url)) {
          await caches.delete(version);
          throw new Error('Incomplete offline copy');
        }
      }
      await self.skipWaiting();
    } finally {
      clearTimeout(timer);
      controller.abort();
    }
  })());
});

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    for (const name of await caches.keys()) {
      if (name.startsWith(prefix) && name !== version) await caches.delete(name);
    }
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (request.mode === 'navigate') {
    url.search = '';
    url.hash = '';
  }
  if (!files.includes(url.href)) return;
  event.respondWith(caches.match(url.href, { cacheName: version })
    .catch(() => null)
    .then(cached => usable(cached, url.href) ? cached : fetch(request)));
});
