// ---------------------------------------------------------------------------
// The program is closed
// ---------------------------------------------------------------------------
// The page lives only while the program runs. When nobody answers any more, it says so, waits and comes back by itself.
// A small worker shows the same picture to a bookmark or a restored tab, where a browser would only say that
// 127.0.0.1 refused to connect. The worker keeps three files: this picture, its style and its script. Nothing of the person.
const programClosed = (() => {
  const own = location.protocol === 'http:' && location.hostname === '127.0.0.1' && location.pathname === '/';
  const platform = String(navigator.userAgentData?.platform || navigator.platform || '');
  const system = /win/i.test(platform) ? 'windows' : /mac/i.test(platform) ? 'mac' : 'linux';
  const say = key => t('programClosed.' + key);
  const typed = new Set();
  let screen = null, looking = false, quiet = !own, title = '', wake = null;

  const make = (tag, kind, text) => {
    const node = document.createElement(tag);
    if (kind) node.className = kind;
    if (text) node.textContent = text;
    return node;
  };
  const press = (kind, text, run) => {
    const button = make('button', kind, text);
    button.type = 'button';
    if (run) button.onclick = run;
    return button;
  };

  function card(bookmark) {
    const box = make('div', 'gone-card'), head = make('h1', '', say('title')), state = make('p', 'gone-wait');
    const more = make('details'), sign = make('span', 'gone-sign');
    sign.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.5v8"/><path d="M6.8 6.6a7.5 7.5 0 1 0 10.4 0"/></svg>';
    head.tabIndex = -1;
    state.setAttribute('role', 'status');
    state.append(make('i'), make('span', '', say('wait')));
    more.append(make('summary', '', say('sites')), make('p', '', say('sites.again')), make('p', '', say('sites.' + system)));
    box.append(sign, head, make('p', 'gone-lead', say('lead')), make('p', 'gone-where', say('where.' + system)), state,
      press('gone-look', say('look'), () => wake?.()), more);
    if (bookmark) {
      const bye = press('gone-forget', say('forget'));
      bye.dataset.done = say('forgotten');
      box.append(bye);
    }
    return box;
  }

  // Our program, an older or a newer start of it. Another program on this port is not meant.
  async function answers() {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 4000);
    try {
      const reply = await fetch('/bootstrap.js', {cache: 'no-store', credentials: 'omit', signal: controller.signal});
      return String(reply.headers.get('Server')).startsWith('ProxyWorkbench/');
    } catch { return false; } finally { clearTimeout(timer); }
  }
  const rest = time => new Promise(resolve => { wake = resolve; setTimeout(resolve, time); });

  // One request without an answer can be a closed lid or a busy second. Only three of them mean that nobody is there.
  async function suspect() {
    if (quiet || looking || screen) return;
    looking = true;
    try {
      for (const pause of [400, 1200]) {
        await new Promise(resolve => setTimeout(resolve, pause));
        if (await answers()) return;
      }
      if (!quiet) show();
    } finally { looking = false; }
  }

  function show() {
    screen = make('dialog', 'gone');
    screen.append(card(false));
    screen.oncancel = event => event.preventDefault();
    screen.setAttribute('aria-label', say('title'));
    document.body.append(screen);
    screen.showModal();
    screen.querySelector('h1').focus();
    title = document.title;
    document.title = say('title');
    waiting(screen);
  }
  async function waiting(mine) {
    for (let turn = 0; screen === mine; turn++) {
      await rest(turn < 60 ? 1500 : 5000);
      if (screen === mine && await answers()) return back();
    }
  }
  function hide() {
    screen?.remove();
    screen = null;
    if (title) document.title = title;
  }
  async function back() {
    // The same run was only slow: the page goes on where it was. A new run does not know this page any more.
    const same = await guiFetch('/api/defaults').then(reply => reply.ok, () => false);
    if (same) return hide();
    const draft = [...typed].some(field => field.isConnected && field.value?.trim());
    if (!draft) return location.reload();
    const box = screen.querySelector('.gone-card'), head = make('h1', '', say('back'));
    head.tabIndex = -1;
    box.replaceChildren(head, make('p', 'gone-lead', say('back.text')), press('gone-look', say('back.reload'), () => location.reload()),
      press('gone-forget', say('back.copy'), hide));
    head.focus();
  }

  // ---- For a bookmark -----------------------------------------------------------

  // The rules of the page itself, so that there is one style and not two.
  function style() {
    const found = [], walk = rules => {
      for (const rule of rules) if (/\.gone\b|@keyframes gone-/.test(rule.cssText)) (typeof CSSLayerBlockRule === 'function' && rule instanceof CSSLayerBlockRule) ? walk(rule.cssRules) : found.push(rule.cssText);
    };
    for (const sheet of document.styleSheets) try { walk(sheet.cssRules); } catch { /* Not a sheet of ours. */ }
    return found.join('\n');
  }
  function picture() {
    const page = document.implementation.createHTMLDocument(say('title')), root = page.documentElement, from = document.documentElement;
    root.lang = from.lang;
    root.dir = from.dir || 'ltr';
    root.dataset.theme = from.dataset.theme || 'dark';
    page.head.insertAdjacentHTML('beforeend', '<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
      + '<link rel="stylesheet" href="/program-closed.css"><script src="/program-closed-page.js" defer></' + 'script>');
    page.body.className = 'gone';
    page.body.append(page.importNode(card(true), true));
    return '<!doctype html>' + root.outerHTML;
  }
  async function keep() {
    if (quiet || screen || !navigator.serviceWorker) return;
    try {
      await navigator.serviceWorker.register('/program-closed-worker.js', {updateViaCache: 'none'});
      (await navigator.serviceWorker.ready).active.postMessage({page: picture(), style: style()});
    } catch { /* A private window has no workers. The open page still says that the program is closed. */ }
  }
  async function forget() {
    quiet = true;
    try {
      for (const one of await navigator.serviceWorker.getRegistrations()) await one.unregister();
      await caches.delete('program-closed');
    } catch { /* There was nothing. */ }
  }

  if (own) {
    let timer;
    const later = time => { clearTimeout(timer); timer = setTimeout(keep, time); };
    document.addEventListener('input', event => { if (event.isTrusted && event.target.matches?.('textarea, input:not([type]), input[type=text], input[type=url]')) typed.add(event.target); });
    document.addEventListener('visibilitychange', () => { if (!document.hidden) wake?.(); });
    document.addEventListener('pwb:language', () => later(1500));
    new MutationObserver(() => later(1500)).observe(document.documentElement, {attributeFilter: ['data-theme']});
    addEventListener('load', () => later(3000));
  }
  return {suspect, forget, expected: () => { quiet = true; }};
})();
