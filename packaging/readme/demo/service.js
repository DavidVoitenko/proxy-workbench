'use strict';
// The demo shows the real pages of the app. This file stands in for the program behind them:
// it answers every request of the pages from memory, with invented data, and nothing leaves the browser.
// packaging/readme/demo/build.py puts it before the scripts of the app. DEMO comes from there too.
(() => {
  const rawAsked = new URLSearchParams(location.search).get('lang');
  const asked = (rawAsked || '').toLowerCase().split('-')[0];
  const initialLang = rawAsked !== null && rawAsked.trim() !== ''
    ? (Object.prototype.hasOwnProperty.call(DEMO.note, asked) ? asked : 'en')
    : '';
  const light = matchMedia('(prefers-color-scheme: light)').matches;

  // The demo keeps nothing. In the app it has the same address as the app itself, so it must not touch what is saved there.
  const memory = new Map([['proxy-workbench-theme', light ? 'light' : 'dark'], ['proxy-workbench-start-guide-v1', '1'],
    ['proxy-workbench-advanced-v1', 'no'], ['proxy-workbench-start-tab-v1', 'unblock'], ...(initialLang ? [['proxy-workbench-lang', initialLang]] : [])]);
  const storage = {
    getItem: key => memory.get(String(key)) ?? null, setItem: (key, value) => { memory.set(String(key), String(value)); },
    removeItem: key => { memory.delete(String(key)); }, clear: () => memory.clear(), key: at => [...memory.keys()][at] ?? null,
    get length() { return memory.size; }
  };
  for (const name of ['localStorage', 'sessionStorage']) Object.defineProperty(window, name, {configurable: true, value: storage});

  const now = () => Date.now() / 1000, copy = value => JSON.parse(JSON.stringify(value));
  const place = code => PLACES.find(item => item.country === code);
  // Addresses from the ranges that are reserved for documentation: nobody owns them.
  const PLACES = [
    {country: 'NL', working: 4, latency_ms: 42}, {country: 'DE', working: 3, latency_ms: 58}, {country: 'PL', working: 2, latency_ms: 74},
    {country: 'FI', working: 2, latency_ms: 118}, {country: 'US', working: 3, latency_ms: 164}, {country: 'JP', working: 1, latency_ms: 236},
    {country: 'BR', working: 1, latency_ms: 341}
  ].map((item, at) => ({...item, own: 0, count: 90 - at * 11}));
  // The lists name servers in these countries too. Nobody has checked them yet.
  const NAMED = DEMO.places.filter(code => !place(code)).map((country, at) => ({country, own: 0, working: 0, latency_ms: null, count: 64 - at * 5}));
  const PAGE = {address: 'https://192.0.2.10:8443/', url: 'https://example.org/', code: '482913', qr_svg: DEMO.codes.example};
  const APP = {id: 'workbench-vpn', name: 'Workbench VPN', platform: 'android', kinds: [], install_url: DEMO.releases, install_qr: DEMO.codes.app};
  const PHONE = {id: 'happ@ios', name: 'Happ', platform: 'ios', kinds: ['vless'], count: 1, skipped: [], one_tap: true, qr: true, updates: true, url: null, install_url: DEMO.releases, install_qr: null};
  const HOMES = ['NL', 'DE', 'FI', 'PL', 'US', 'FR', 'JP', 'BR', 'IN', 'GB', 'SE', 'CA', 'IT', 'ES', 'CH', 'KR', 'SG', 'AU', 'ZA', 'MX'];
  const KINDS = [['http', 8080], ['https', 3128], ['socks5', 1080]], NETS = ['192.0.2', '198.51.100', '203.0.113'];
  const PROXIES = HOMES.map((country, at) => {
    const [kind, port] = KINDS[at % 3];
    return [kind, `${NETS[at % 3]}.${11 + at * 12}:${port}`, country, Math.round(42 + at * 9 + at * at * .7), +(48 - at * 2.1).toFixed(1)];
  });

  // ---- Open internet ----------------------------------------------------------

  const view = {
    ok: true, core: {installed: true, version: 'demo', download_bytes: 0, platform: 'demo'}, capabilities: {device: true},
    session: {running: false, phase: 'stopped', mode: 'all', strategy: 'auto', current: null, port: null, system_proxy: true, kill_switch: false,
      up: 0, down: 0, since: null, way: null, sites: 'direct', device: false, code: null, checks: [], address_hidden: null},
    nodes: [], subscriptions: [], jobs: [], events: [], without_server: null, reserve: {count: 180, approved: 24, checked_at: now() - 5400},
    auto: {asked: false, running: false, steps: [], code: null, network: 'open'}, saved: {address_link: false, cloud: [], programs: {}},
    tools: {desync: {running: false, port: null, strategy: null}, telegram: {running: false, port: null}, sharing: {running: false, guests: 0, used: 0},
      tor: {available: false, running: false, progress: 0}},
    options: {mode: 'all', strategy: 'auto', domains: [], direct_domains: [], chain: [], system_proxy: true, kill_switch: false, allow_public: false,
      use_desync: false, use_warp: false, must_open: [], device: false, hide_address: false, shield: 'one', entry_country: '', own_place: ''},
    shield: null, pause: {kind: null, until: null, can: false, asks: false}, previous: null, truth: {purpose: {purpose: 'everything'}}
  };
  const session = view.session, options = view.options, finish = new Map();
  let serial = 0, search = null, moved = 0, before = null, left = null, resting = null;

  function job(action, seconds, result = {}, effect = null) {
    const id = 'demo' + ++serial;
    view.jobs = [...view.jobs.slice(-8), {id, action, done: 0, total: null, state: 'running', code: null, result: null}];
    finish.set(id, {at: now() + seconds, result, effect});
    return {ok: true, job: id};
  }
  const end = (item, state, code = null, result = null) => { Object.assign(item, {state, code, result}); finish.delete(item.id); };

  /** The server that works now, before a search takes its place. */
  function remember() { if (session.phase === 'connected' && session.current) left = {...session.current}; }
  function connect(node, way) {
    const same = session.phase === 'connected' && session.current?.id === node.id;
    remember();
    if (left && left.id !== node.id) {
      before = left.id;
      view.previous = {country: left.country, own: left.source === 'personal', name: left.name};
    }
    left = null;
    view.pause = {kind: null, until: null, can: true, asks: false};
    Object.assign(session, {running: true, phase: 'connected', port: 17890, ...(!same && {since: now(), up: 0, down: 0}), way, sites: 'connection', address_hidden: true,
      current: {id: node.id, name: node.name, country: node.country, country_checked: node.country_checked === true, latency_ms: node.last.latency_ms, source: node.source}});
    moved = now();
    view.events = [...view.events, {at: now(), code: 'connected', name: node.name}];
  }
  function disconnect() {
    Object.assign(session, {running: false, phase: 'stopped', current: null, port: null, since: null, way: null, sites: 'direct', address_hidden: null});
    Object.assign(view.auto, {running: false, steps: [], code: null});
    Object.assign(view, {pause: {kind: null, until: null, can: false, asks: false}, previous: null});
    search = left = resting = null;
  }
  /** Back from a pause, through the server from before it. */
  function resume() {
    const node = view.nodes.find(item => item.id === resting);
    resting = null;
    if (node) connect(node, node.source === 'personal' ? 'key' : 'public');
  }
  const passed = ms => ({ok: true, latency_ms: ms, code: null, at: now()});
  function stranger(country) {
    const found = place(country) || {country, latency_ms: 190};
    const id = 'free-' + found.country;
    if (!view.nodes.some(item => item.id === id)) {
      view.nodes.push({id, name: found.country, kind: 'vless', server: '192.0.2.30', port: 443, transport: 'tcp', security: 'tls', sni: 'www.example.org',
        source: 'public', subscription: null, enabled: true, country: found.country, country_checked: true, group: null, last: passed(found.latency_ms)});
    }
    return view.nodes.find(item => item.id === id);
  }
  const own = () => view.nodes.filter(item => item.source === 'personal' && item.enabled);

  /** The protection: what was chosen, and what is on now. Two servers never stand in the same country. */
  function shield() {
    const on = session.phase === 'connected' && session.current, exit = on && session.current.country;
    const active = !on ? null : options.shield === 'sealed' ? 'sealed' : options.shield === 'two' ? 'two' : 'one';
    const entry = options.entry_country && options.entry_country !== exit ? options.entry_country : PLACES.find(item => item.country !== exit && item.country !== 'DE').country;
    const isPaired = active === 'two' || active === 'sealed';
    return {level: options.shield, now: active, pair: isPaired ? {id: active === 'sealed' ? 'pair:warp' : 'pair', latency_ms: session.current.latency_ms, met: false,
      entry: {country: entry, own: false, name: null}, exit: {country: exit, own: false, name: active === 'sealed' ? 'WARP' : null, warp: active === 'sealed'}} : null, proving: false, walled: false,
      spare: isPaired ? 3 : 0, stage: null, done: 0, total: 0, entry_country: options.entry_country, own_place: options.own_place, own: own().length, tor: false,
      warp: {consent: Boolean(options.use_warp), registered: Boolean(options.use_warp), via_server: Boolean(options.use_warp), direct: false}};
  }

  /** Three stages in about five seconds: the network, the servers with a count, the sites. */
  function look() {
    if (!search) return;
    const passedBy = now() - search.at, steps = [['own', own().length ? 'trying' : 'skipped'], ['without_server', 'waiting'], ['public', 'waiting']]
      .map(([way, state]) => ({way, state, code: state === 'skipped' ? 'no_nodes' : null}));
    if (passedBy > 1.2) Object.assign(steps[1], {state: 'failed', code: 'sites_not_open'});
    if (passedBy > 1.2) Object.assign(steps[2], {state: 'trying', total: 214, done: Math.min(214, Math.round((passedBy - 1.2) * 72))});
    view.auto.steps = steps;
    session.phase = passedBy > .3 ? 'checking' : 'starting';
    if (passedBy < 4.6) return;
    const mine = own().find(item => !options.country || item.country === options.country);
    const node = mine || (options.allow_public ? stranger(options.country || 'NL') : null);
    const item = view.jobs.find(row => row.id === search.job);
    search = null;
    view.auto.running = false;
    if (!node) {
      disconnect();
      session.code = view.auto.code = 'nothing_worked';
      return end(item, 'failed', 'nothing_worked');
    }
    Object.assign(steps[mine ? 0 : 2], {state: 'chosen', code: null});
    connect(node, mine ? 'key' : 'public');
    end(item, 'done', null, {way: mine ? 'own' : 'public'});
  }

  function tick() {
    look();
    if (view.pause.until && now() >= view.pause.until) view.pause.kind === 'pause' ? resume() : disconnect();
    for (const item of view.jobs) {
      const last = finish.get(item.id);
      if (item.state !== 'running' || !last || now() < last.at) continue;
      last.effect?.();
      end(item, 'done', null, typeof last.result === 'function' ? last.result() : last.result);
    }
    if (session.phase === 'connected') {
      const seconds = Math.max(0, now() - moved), wave = Math.sin(now() / 3) * .35 + Math.sin(now() / 1.3) * .15 + .75;
      session.down += Math.round(seconds * wave * 5.6e6);
      session.up += Math.round(seconds * wave * 1.3e6);
    }
    moved = now();
  }

  /** What the person pasted is only counted and never kept. */
  function add(text) {
    // A card of a seller, "IP: … Port: …", is one proxy on several lines.
    const card = !/:\/\//.test(text) && /\b(?:\d{1,3}\.){3}\d{1,3}\s*\n/.test(text) && /:\s/.test(text);
    const lines = card ? ['http://card'] : String(text || '').split('\n').map(line => line.trim()).filter(Boolean).slice(0, 20), rows = [], skipped = [];
    lines.forEach((line, at) => {
      if (!/^[a-z0-9]+:\/\/|^[\w.-]+:\d+|@/i.test(line)) return skipped.push({line: at + 1, code: 'invalid_link'});
      const id = 'own-' + ++serial;
      rows.push({id, name: 'Demo ' + (own().length + rows.length + 1), kind: /^[a-z0-9]+(?=:\/\/)/i.exec(line)?.[0].toLowerCase() || 'http', server: '198.51.100.7', port: 443,
        transport: 'tcp', security: 'tls', sni: null, source: 'personal', subscription: null, enabled: true, country: 'DE', last: passed(58)});
    });
    view.nodes.push(...rows);
    return {ok: true, added: rows.length, duplicates: 0, skipped, ids: rows.map(item => item.id)};
  }

  // ---- Speed, cleanliness and leaks ---------------------------------------------

  const stars = new Set(), tested = {}, mended = new Set();
  const CALLS = [['telegram', 'Telegram'], ['whatsapp', 'WhatsApp'], ['discord', 'Discord'], ['zoom', 'Zoom']];
  let gauge = null, line = null, signs = null;
  /** Three cards one after the other, and the signs of the found proxies row by row. */
  function measure() {
    if (gauge) {
      const age = now() - gauge.at, server = gauge.way === 'server', wave = 1 + Math.sin(age * 5) * .06, part = (begin, end, value, running = {}) =>
        age < begin ? {state: 'waiting'} : age < end ? {state: 'running', ...running} : {state: 'done', ...value};
      line = {job: gauge.job, running: age < 4.2, way: gauge.way, at: now(), moved: false,
        speed: part(0, 2.6, {down: 47.3, up: 11.8, delay_ms: 42, good: '4k'}, {part: age < 1.6 ? 'down' : 'up', now: Math.min(1, age / 1.1) * 47 * wave, delay_ms: 42}),
        address: part(2.6, 3.4, {address: server ? '192.0.2.30' : '198.51.100.61', country: server ? session.current?.country : null, provider: 'Example Hosting', kind: server ? 'hosting' : 'home',
          signs: [], known: true, lists: [], asked: 4, verdict: 'clean'}),
        leaks: part(3.4, 4.2, {rows: server ? {address: 'ok', dns: 'ok', ipv6: 'none', webrtc: 'ok'} : {address: 'open', dns: 'open', ipv6: 'none', webrtc: 'open'}, resolvers: ['Example'],
          verdict: server ? 'ok' : 'open', device: session.device})};
    }
    if (signs?.state === 'running') {
      const done = Math.min(signs.names.length, Math.floor((now() - signs.at) * 6));
      signs.names.slice(0, done).forEach(name => {
        const at = PROXIES.findIndex(([, address]) => name.endsWith(address)), silent = at % 7 === 5;
        signs.rows[name] ??= tested[name] = {tried: true, silent, mbps: silent ? null : PROXIES[at]?.[4] ?? 12, least: false, clean: silent ? 'unknown' : at % 5 === 3 ? 'listed' : 'clean',
          lists: !silent && at % 5 === 3 ? ['DroneBL'] : [], tor: false, country: PROXIES[at]?.[2]};
      });
      if (done === signs.names.length) signs.state = 'done';
    }
  }

  const known = {
    state: () => { tick(); view.shield = shield(); return copy(view); },
    'shield.places': () => ({ok: true, places: PLACES.map(item => ({country: item.country, behind: item.working}))}),
    'shield.other': () => ({ok: true}),
    add: body => add(body.text),
    'auto.start': body => {
      Object.assign(options, {allow_public: Boolean(body.allow_public), auto: true}, body.must_open && {must_open: body.must_open}, 'country' in body && {country: body.country});
      remember();
      Object.assign(view.auto, {asked: true, running: true, code: null});
      Object.assign(session, {running: true, phase: 'starting', code: null, current: null});
      const reply = job('auto.start', 3600);
      search = {at: now(), job: reply.job};
      return reply;
    },
    start: body => {
      for (const [key, value] of Object.entries(body)) if (key in options) options[key] = value;
      session.device = Boolean(options.device);
      const node = body.without_server ? null : own()[0] || view.nodes.find(item => item.id === session.selected) || (options.allow_public && stranger(options.country || 'NL'));
      if (!node) return {ok: false, code: 'no_nodes'};
      connect(node, node.source === 'personal' ? 'key' : 'public');
      return {ok: true};
    },
    stop: () => { disconnect(); return {ok: true}; },
    cancel: body => {
      const item = view.jobs.find(row => row.id === body.job);
      if (item?.state === 'running') { if (search?.job === item.id) disconnect(); end(item, 'cancelled', 'cancelled'); }
      return {ok: true};
    },
    save_options: body => {
      for (const [key, value] of Object.entries(body)) if (key !== 'action') options[key] = value;
      session.device = Boolean(options.device);
      session.mode = options.mode;
      return {ok: true};
    },
    select: body => {
      session.selected = body.id === 'auto' ? null : body.id;
      const node = view.nodes.find(item => item.id === body.id);
      if (node && session.running) connect(node, node.source === 'personal' ? 'key' : 'public');
      return {ok: true};
    },
    remove: body => {
      view.nodes = view.nodes.filter(item => !(body.ids || []).includes(item.id));
      if (session.current && !view.nodes.some(item => item.id === session.current.id)) disconnect();
      return {ok: true};
    },
    enable: body => { for (const item of view.nodes) if (body.ids.includes(item.id)) item.enabled = body.enabled; return {ok: true}; },
    rename: body => { view.nodes.find(item => item.id === body.id).name = String(body.name).slice(0, 60); return {ok: true}; },
    test: () => job('test', 1.5, {}, () => view.nodes.forEach(item => { item.last = passed(item.last?.latency_ms || 58); })),
    recheck: () => job('recheck', 1, () => ({checks: options.must_open.map(site => ({site, ok: true, code: null}))})),
    countries: () => job('countries', 0, {countries: [...PLACES, ...NAMED], usual: [], due: false, unnamed: 0}),
    'countries.servers': body => job('countries.servers', 0, {country: body.country, known: 0, left: 0, servers: [0, 1, 2].map(at => (
      {id: `free-${body.country}${at || ''}`, name: null, own: false, star: stars.has(`free-${body.country}${at || ''}`), ok: true, latency_ms: (place(body.country)?.latency_ms || 190) + at * 23, checked: true}))}),
    'countries.star': body => { stars[body.on ? 'add' : 'delete'](body.id); return {ok: true}; },
    'check.known': () => ({ok: true, rows: tested, fast: 5}),
    'check.now': () => { tick(); measure(); return {ok: true, line, proxies: signs && {job: signs.job, state: signs.state, done: Object.keys(signs.rows).length, total: signs.names.length, rows: signs.rows}}; },
    'check.line': () => {
      const reply = job('check.line', 4.4);
      gauge = {at: now(), job: reply.job, way: session.phase === 'connected' ? 'server' : 'none'};
      measure();
      return reply;
    },
    'check.proxies': body => {
      const reply = job('check.proxies', 4);
      signs = {job: reply.job, state: 'running', at: now(), names: body.proxies, rows: {}};
      return reply;
    },
    'ai.services': () => ({ok: true, ...DEMO.ai}),
    // One site stays closed at first, so that the button for another server has something to do.
    'sites.check': body => {
      const through = session.phase === 'connected', shut = (site, at) => through ? site === 'tiktok.com' && !mended.has(site) : at % 3 === 0;
      return job('sites.check', 1.2, () => ({through, country: session.current?.country || null, checks: (body.sites || []).map((wanted, at) => {
        const service = DEMO.ai.services.find(item => item.id === wanted || item.site === wanted), site = service?.site || wanted, closed = shut(site, at);
        return {site, service: service?.id || null, ok: !closed, code: closed ? (through ? 'site_refused' : 'site_country') : null};
      })}));
    },
    'sites.slow': body => job('sites.slow', 1.4, {code: 'ok', site: body.site, status: 200, site_ms: 182, reference_ms: 96}),
    'sites.retry': body => job('sites.retry', 1.8, () => ({changed: true, before: session.current?.id || 'demo', current: session.current?.id || 'demo'}), () => mended.add(body.site)),
    // A pause, an end that comes later and the server from before the last change.
    'pause.start': body => {
      resting = session.current?.id || null;
      Object.assign(session, {phase: 'paused', current: null, way: null, sites: 'direct', address_hidden: null});
      view.pause = {kind: 'pause', until: Math.round(now() + body.minutes * 60), can: true, asks: false};
      return {ok: true, pause: view.pause};
    },
    'pause.resume': () => { resume(); return {ok: true}; },
    'pause.later': body => { view.pause = {...view.pause, kind: 'off', until: Math.round(now() + (body.minutes || 60) * 60)}; return {ok: true, pause: view.pause}; },
    'pause.cancel': () => { view.pause = {...view.pause, kind: null, until: null}; return {ok: true}; },
    'countries.back': () => job('countries.back', 1, {}, () => { const node = view.nodes.find(item => item.id === before); if (node) connect(node, 'public'); }),
    // What the VPN is for, and a trial call.
    'purpose.set': body => { view.truth = {...view.truth, purpose: {purpose: body.purpose}}; return {ok: true}; },
    'purpose.apply': () => job('purpose.apply', 1.6, {changed: false}),
    'calls.trial': () => job('calls.trial', 3, {verdict: 'clean', loss_pct: .4, delay_ms: 64, jitter_ms: 7, spread_ms: 12, bytes_total: 162000, mode: 'one_server', real_call_tried: false}),
    'calls.check': body => job('calls.check', 1.6, () => ({ok: true, apps: CALLS.filter(([id]) => body.app === 'all' || body.app === id || !body.app).map(([app, name], at) => ({app, name, ok: true, udp_ms: 58 + at * 7}))})),
    // Phones, other people and the ways without a server. The codes lead to the download page or to example.org.
    'share.clients': () => ({ok: true, clients: [APP, PHONE]}),
    'share.advise': () => ({ok: true, clients: [PHONE]}),
    share: () => ({ok: true, links: [], codes: [DEMO.codes.example], qr_svg: DEMO.codes.example, deeplink: null, file: null, count: 1, skipped: []}),
    'share.page': body => {
      if (body.updates) view.tools.feed = {running: true, asked: 0, asked_at: null, count: 15};
      return {ok: true, client: 'happ', name: PHONE.name, count: 1, updates: Boolean(body.updates), strangers: Boolean(body.group), skipped: [], ...PAGE};
    },
    'share.page_stop': () => { delete view.tools.page; return {ok: true}; },
    'share.updates_stop': () => { delete view.tools.feed; return {ok: true}; },
    'share.find': () => job('share.find', 1.5, {count: 15}),
    'share.wifi': () => { view.tools.wifi = {running: true, state: 'waiting', seconds: 7200, device: null}; return {ok: true, minutes: 120, address: 'http://192.0.2.10:8080/', qr_svg: PAGE.qr_svg, url: PAGE.url}; },
    'share.wifi_stop': () => { delete view.tools.wifi; return {ok: true}; },
    'handoff.platforms': () => ({ok: true, platforms: [{id: 'demo', bytes: 14200000}]}),
    'handoff.download': body => job('handoff.download', 1, {path: body.name, mirror: 'github'}),
    'handoff.page': () => { view.tools.page = {running: true, state: 'waiting', people: 3, used: 0, seconds: 840}; return {ok: true, fingerprint: 'demo', warnings: [], skipped: [], ...PAGE}; },
    'sharing.preview': () => ({ok: true, ports: ['8443/tcp'], router: ['8443/tcp'], computer: ['8443/tcp'], warnings: [], confirm: 'demo'}),
    'sharing.start': () => {
      view.tools.sharing = {running: true, guests: 1, used: 0, list: [{id: 'guest', name: 'Guest 1', used: 0, expires: now() + 2592000, status: 'waiting'}]};
      return {ok: true, invite: 'demo', invites: [{id: 'guest', name: 'Guest 1', links: [], expires: now() + 2592000}]};
    },
    'sharing.invite': () => ({ok: true, invite: 'demo', expires: now() + 2592000}),
    'sharing.stop': () => { view.tools.sharing = {running: false, guests: 0, used: 0}; return {ok: true}; },
    // No link comes back: a real one would change the settings of the visitor's Telegram.
    'telegram.start': () => { view.tools.telegram = {running: true, port: 1443}; return {ok: true, link: ''}; },
    'telegram.stop': () => { view.tools.telegram = {running: false, port: null}; return {ok: true}; },
    'proxies.find': () => job('proxies.find', 2, {found: PROXIES.length}, () => { view.tools.proxies = {fresh: PROXIES.length, usable: PROXIES.length, checked_at: now(), used: 1, finding: null, low: false}; }),
    'proxies.use': () => job('proxies.use', 2, {added: PROXIES.length, tested: PROXIES.length, working: PROXIES.length, skipped: {}}, () => { options.allow_public = true; }),
    'proxies.own': () => ({ok: true, rows: []}),
    'whitelist.check': () => job('whitelist.check', 1.5, {active: false, passed: ['example.org', 'example.com'], blocked: []}),
    'desync.find': () => job('desync.find', 1.5, {strategy: 'demo', trials: 4, code: 'found'}),
    'desync.start': () => { view.tools.desync = {running: true, port: 18080, strategy: 'demo'}; return {ok: true, port: 18080, strategy: 'demo'}; },
    'desync.stop': () => { view.tools.desync = {running: false, port: null, strategy: null}; return {ok: true}; },
    'dns.status': () => ({ok: true, state: 'off', method: null, choice: null}),
    'entry.state': () => ({ok: true, entry: {step: null}}),
    'cloud.unfinished': () => ({ok: true, records: []}),
    diagnose: () => job('diagnose', 1.6, {code: 'sni_blocked', confidence: .9, evidence: [{probe: 'tls_real_name', outcome: 'reset'}], advice: [{action: 'use_node'}, {action: 'desync'}]})
  };

  // ---- Search, proxies and the gateway ----------------------------------------

  const program = {running: false, started: 0, id: 'demo-check', revision: 1, gateway: true};
  const TIME = 6, TOTAL = 240;
  function progress() {
    const part = program.running ? Math.min(1, (now() - program.started) / TIME) : 1;
    if (program.running && part === 1) { program.running = false; program.revision++; }
    return {part, passed: Math.round(part * PROXIES.length)};
  }
  function rows() {
    return PROXIES.slice(0, progress().passed).map(([protocol, address, country, ms, speed], at) => ({
      proxy: `${protocol}://${address}`, protocol, score: 95 - at * 4, latency_ms: ms, jitter_ms: 4 + at * 2, min_target_reliability: 1, country, exit_country: country,
      freshness: 'fresh', history: {checks: 20, passes: 20 - at, last_ok: now() - 30}, anonymity: {level: at % 4 === 3 ? 'anonymous' : 'elite', exit_ip: address.split(':')[0]},
      reputation: {status: 'clean', dnsbl: []}, speed: {mbps: speed, bytes: 5e6}, age_seconds: 30 + at * 9, checked_at: now() - 30 - at * 9, detail_token: 'demo-' + at,
      samples: [{target: 0, attempt: 1, ok: true, status: 200, ms, bytes: 512}], attempt_outcomes: ['passed']}));
  }
  function state() {
    const {part, passed: found} = progress(), checked = Math.round(part * TOTAL);
    return {
      line_check: true, running: program.running, job: {id: program.id, action: 'run', ...(!program.running && {exit_code: 0})},
      progress: {phase: program.running ? 'scanning' : 'done', generation: 'demo-' + program.revision, found, passed: found, checked, candidates: TOTAL},
      export: {published: true, stale: false, generation: 'demo-' + program.revision, available: found, exported: found, passed: found, published_checked: checked,
        scope_candidates: TOTAL, state: 'complete', profile: 'demo', reputation: {counts: {clean: found, listed: 0, unknown: 0}}},
      downloads: ['proxies.txt'], history: [], tags: [], api: 'http://127.0.0.1:8765', sources: {sources_total: 6, sources_ok: 6}, source_urls: [],
      gateway: program.gateway ? {address: '127.0.0.1:8899', listen_host: '127.0.0.1', proxies: found, connections: 0, lan: false, mobile_ready: false,
        username: 'workbench', password: 'demo', binding: {generation: 'demo-' + program.revision, state: 'ready', available: found}} : null
    };
  }
  let settings = {...DEMO.settings, use_sources: true, targets: [{name: 'Example', method: 'GET', url: 'https://example.org/', headers: {}, statuses: [200]}]};
  const list = () => ({rows: rows(), total: rows().length, offset: 0, targets: [{name: 'Example', url: 'https://example.org/'}], profile: 'demo', request_profile: 'workbench',
    scope_digest: 'demo-' + program.revision, published: true, counts: {fresh: rows().length, stale: 0, failed: 0, rejected: 0, unknown: 0, all: rows().length}});
  const answers = {
    '/api/unblock': body => known[body.action]?.(body),
    '/api/session': () => ({session: 'demo'}), '/api/defaults': () => DEMO.settings, '/api/state': state,
    '/api/settings': body => body ? settings = {...settings, ...body} : settings,
    '/api/collections': () => ({collections: []}), '/api/schedules': () => ({pools: [], schedules: []}), '/api/api-keys': () => ({bootstrapped: false, keys: []}),
    '/api/events': () => ({events: [], cursor: '0'}), '/api/geoip': () => ({installed: false}), '/api/geoip/status': () => ({installed: false}),
    '/api/sources/scope': () => ({sources: []}), '/api/jobs': () => ({items: [], jobs: []}), '/api/version-notice': () => ({ok: true}),
    '/api/results': list, '/api/results/query': list, '/api/source-catalog': () => DEMO.catalog,
    '/api/result-detail': body => ({...rows().find(item => item.proxy === body.proxy) || rows()[0], annotation_versions: {note: 1, favorite: 1, tags: 1}, note: '', favorite: false, tags: []}),
    '/api/start': () => { Object.assign(program, {running: true, started: now(), id: 'demo-check-' + ++serial}); return {ok: true, id: program.id, job: {id: program.id}}; },
    '/api/stop': () => { program.running = false; program.revision++; return {ok: true}; },
    '/api/gateway/start': () => { program.gateway = true; return {ok: true}; }, '/api/gateway/stop': () => { program.gateway = false; return {ok: true}; },
    '/api/desktop': () => ({ok: true, available: false, autostart: {supported: false, enabled: false}, instance: null, journal: []})
  };

  /** The page listens to a stream of states, as in the app: a new one after every change, a sign of life in between. */
  function stream(signal) {
    let timer, last = '', count = 0, quiet = 0;
    const encoder = new TextEncoder();
    const body = new ReadableStream({
      start(control) {
        const send = () => {
          const next = JSON.stringify(state());
          if (next !== last) control.enqueue(encoder.encode(`event: state\nid: ${(++count).toString(16).padStart(24, '0')}\ndata: ${last = next}\n\n`));
          else if (++quiet % 30 === 0) control.enqueue(encoder.encode(':\n\n'));
        };
        send();
        timer = setInterval(send, 400);
        signal?.addEventListener('abort', () => { clearInterval(timer); try { control.close(); } catch {} }, {once: true});
      },
      cancel() { clearInterval(timer); }
    });
    return new Response(body, {headers: {'Content-Type': 'text/event-stream'}});
  }

  const reply = (value, status = 200) => new Response(JSON.stringify(value), {status, headers: {'Content-Type': 'application/json'}});
  window.fetch = async (address, init = {}) => {
    const path = new URL(address?.url || address, location.href).pathname.replace(/^.*(?=\/api\/)/, '');
    await new Promise(done => setTimeout(done, 40));
    if (path === '/api/state/stream') return stream(init.signal);
    if (path === '/api/download/proxies.txt') return new Response(rows().map(item => item.proxy).join('\n'), {headers: {'Content-Type': 'text/plain'}});
    const body = init.body ? JSON.parse(init.body) : undefined, answer = answers[path]?.(body);
    if (answer) return reply(answer);
    if (path !== '/api/unblock') return reply({ok: true});
    remind();
    return reply({ok: false, code: 'cancelled'});
  };

  // ---- The line that says what this is ----------------------------------------

  let bar = null, noteEl = null, linksEl = null, downloadLink = null, siteLink = null;
  const framed = (() => { try { return window.self !== window.top; } catch { return true; } })();
  const isHttp = location.protocol === 'http:' || location.protocol === 'https:';
  const siteCode = code => code === 'zh' ? 'zh-CN' : code;
  function say() {
    const code = document.documentElement.lang.split('-')[0];
    const langKey = Object.prototype.hasOwnProperty.call(DEMO.note, code) ? code : 'en';
    noteEl.textContent = DEMO.note[langKey] || DEMO.note.en;
    downloadLink.textContent = DEMO.download[langKey] || DEMO.download.en;
    siteLink.textContent = DEMO.site[langKey] || DEMO.site.en;
    if (isHttp) {
      downloadLink.href = langKey === 'en' ? '/download.html' : '/download.' + siteCode(langKey) + '.html';
      downloadLink.target = '_top';
      downloadLink.removeAttribute('rel');
      siteLink.href = langKey === 'en' ? '/' : '/index.' + siteCode(langKey) + '.html';
      siteLink.target = '_top';
      siteLink.removeAttribute('rel');
    } else {
      downloadLink.href = DEMO.releases;
      downloadLink.target = '_blank';
      downloadLink.rel = 'noopener noreferrer';
      siteLink.href = DEMO.siteUrl + (langKey === 'en' ? '' : 'index.' + siteCode(langKey) + '.html');
      siteLink.target = '_blank';
      siteLink.rel = 'noopener noreferrer';
    }
  }
  function remind() {
    bar?.animate([{transform: 'none'}, {transform: 'translateY(4px)'}, {transform: 'none'}], {duration: 260, iterations: 2});
  }
  function build() {
    bar = document.createElement('div');
    bar.className = 'demo-bar';
    bar.setAttribute('role', 'note');
    noteEl = document.createElement('span');
    linksEl = document.createElement('span');
    linksEl.className = 'demo-bar-links';
    downloadLink = document.createElement('a');
    siteLink = document.createElement('a');
    siteLink.className = 'demo-bar-site';
    if (framed) {
      downloadLink.hidden = true;
      siteLink.hidden = true;
      linksEl.hidden = true;
    }
    linksEl.append(downloadLink, siteLink);
    bar.append(noteEl, linksEl);
    document.body.prepend(bar);
    say();
    new ResizeObserver(() => document.documentElement.style.setProperty('--demo-bar', bar.offsetHeight + 'px')).observe(bar);
    new MutationObserver(say).observe(document.documentElement, {attributes: true, attributeFilter: ['lang']});
  }
  if (document.body) build(); else document.addEventListener('DOMContentLoaded', build);
})();
