// A bookmark of a closed program. The worker passes every opening of a page on to the program. Only when nobody
// answers, it shows the page "the program is closed" that frontend/app/program-closed.js has left here.
'use strict';
const STORE = 'program-closed', PAGE = '/program-closed', STYLE = '/program-closed.css', SCRIPT = '/program-closed-page.js';
const RULES = "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'";

self.addEventListener('install', event => {
  self.skipWaiting();
  // Everything else goes straight to the program and does not even wake the worker.
  const at = pathname => ({urlPattern: new URLPattern({pathname})});
  try {
    event.addRoutes?.([{condition: {requestMode: 'navigate'}, source: 'fetch-event'}, {condition: at(STYLE), source: 'fetch-event'},
      {condition: at(SCRIPT), source: 'fetch-event'}, {condition: at('/*'), source: 'network'}])?.catch?.(() => {});
  } catch { /* Older browsers ask the worker about every file. It lets them pass. */ }
});

self.addEventListener('message', event => event.waitUntil((async () => {
  const {page, style} = event.data || {};
  if (typeof page !== 'string' || typeof style !== 'string') return;
  const store = await caches.open(STORE), kept = (text, type) => new Response(text, {headers: {
    'Content-Type': type + '; charset=utf-8', 'Content-Security-Policy': RULES, 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'same-origin'}});
  await Promise.all([store.put(PAGE, kept(page, 'text/html')), store.put(STYLE, kept(style, 'text/css')),
    store.add(new Request(SCRIPT, {cache: 'reload'}))]);
})()));

self.addEventListener('fetch', event => {
  const {request} = event, path = new URL(request.url).pathname;
  const opened = request.mode === 'navigate' && request.method === 'GET';
  if (!opened && path !== STYLE && path !== SCRIPT) return;
  const ours = () => caches.match(opened ? PAGE : path, {cacheName: STORE});
  // The style of this page exists only here. The opening of the program is never answered from the store while it runs.
  event.respondWith(path === STYLE ? ours().then(found => found || fetch(request))
    : fetch(request).catch(async problem => await ours() || Promise.reject(problem)));
});
