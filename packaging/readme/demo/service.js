'use strict';
// The demo shows the real pages of the app. This file stands in for the program behind them:
// it answers every request of the pages from memory, with invented data, and nothing leaves the browser.
// packaging/readme/demo/build.py puts it before the scripts of the app. DEMO comes from there too.
(() => {
  const asked = (new URLSearchParams(location.search).get('lang') || '').toLowerCase().split('-')[0];
  const light = matchMedia('(prefers-color-scheme: light)').matches;

  // The demo keeps nothing. In the app it has the same address as the app itself, so it must not touch what is saved there.
  const memory = new Map([['proxy-workbench-theme', light ? 'light' : 'dark'], ['proxy-workbench-start-guide-v1', '1'],
    ['proxy-workbench-advanced-v1', 'no'], ['proxy-workbench-start-tab-v1', 'unblock'], ...(asked ? [['proxy-workbench-lang', asked]] : [])]);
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
  ].map(item => ({...item, own: 0}));
  const PROXIES = [
    ['http', '192.0.2.11:8080', 'NL', 42, 48.2], ['https', '198.51.100.24:3128', 'DE', 64, 31], ['socks5', '203.0.113.8:1080', 'FI', 85, 26.4],
    ['http', '192.0.2.95:3128', 'PL', 97, 18.9], ['socks5', '198.51.100.77:1080', 'US', 148, 22.7], ['https', '203.0.113.39:8443', 'FR', 170, 14.1],
    ['socks5', '192.0.2.140:1080', 'JP', 215, 9.8], ['http', '198.51.100.17:8080', 'BR', 262, 7.3], ['socks4', '203.0.113.126:1080', 'IN', 340, 4.6]
  ];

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
      use_desync: false, must_open: [], device: false, hide_address: false}
  };
  const session = view.session, options = view.options, finish = new Map();
  let serial = 0, search = null, moved = 0;

  function job(action, seconds, result = {}, effect = null) {
    const id = 'demo' + ++serial;
    view.jobs = [...view.jobs.slice(-8), {id, action, done: 0, total: null, state: 'running', code: null, result: null}];
    finish.set(id, {at: now() + seconds, result, effect});
    return {ok: true, job: id};
  }
  const end = (item, state, code = null, result = null) => { Object.assign(item, {state, code, result}); finish.delete(item.id); };

  function connect(node, way) {
    Object.assign(session, {running: true, phase: 'connected', port: 17890, since: now(), up: 0, down: 0, way, sites: 'connection', address_hidden: true,
      current: {id: node.id, name: node.name, country: node.country, latency_ms: node.last.latency_ms, source: node.source}});
    moved = now();
    view.events = [...view.events, {at: now(), code: 'connected', name: node.name}];
  }
  function disconnect() {
    Object.assign(session, {running: false, phase: 'stopped', current: null, port: null, since: null, way: null, sites: 'direct', address_hidden: null});
    Object.assign(view.auto, {running: false, steps: [], code: null});
    search = null;
  }
  const passed = ms => ({ok: true, latency_ms: ms, code: null, at: now()});
  function stranger(country) {
    const found = place(country) || {country, latency_ms: 190};
    const id = 'free-' + found.country;
    if (!view.nodes.some(item => item.id === id)) {
      view.nodes.push({id, name: found.country, kind: 'vless', server: '192.0.2.30', port: 443, transport: 'tcp', security: 'tls', sni: 'www.example.org',
        source: 'public', subscription: null, enabled: true, country: found.country, group: null, last: passed(found.latency_ms)});
    }
    return view.nodes.find(item => item.id === id);
  }
  const own = () => view.nodes.filter(item => item.source === 'personal' && item.enabled);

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
    const lines = String(text || '').split('\n').map(line => line.trim()).filter(Boolean).slice(0, 20), rows = [], skipped = [];
    lines.forEach((line, at) => {
      if (!/^[a-z0-9]+:\/\/|^[\w.-]+:\d+|@/i.test(line)) return skipped.push({line: at + 1, code: 'invalid_link'});
      const id = 'own-' + ++serial;
      rows.push({id, name: 'Demo ' + (own().length + rows.length + 1), kind: /^[a-z0-9]+(?=:\/\/)/i.exec(line)?.[0].toLowerCase() || 'http', server: '198.51.100.7', port: 443,
        transport: 'tcp', security: 'tls', sni: null, source: 'personal', subscription: null, enabled: true, country: 'DE', last: passed(58)});
    });
    view.nodes.push(...rows);
    return {ok: true, added: rows.length, duplicates: 0, skipped, ids: rows.map(item => item.id)};
  }

  const known = {
    state: () => { tick(); return copy(view); },
    add: body => add(body.text),
    'auto.start': body => {
      Object.assign(options, {allow_public: Boolean(body.allow_public), auto: true}, body.must_open && {must_open: body.must_open});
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
    countries: () => job('countries', 0, {countries: PLACES, usual: DEMO.places.filter(code => !place(code))}),
    'ai.services': () => DEMO.ai,
    'sites.check': body => job('sites.check', 1.2, () => ({through: session.phase === 'connected', country: session.current?.country || null,
      checks: DEMO.ai.services.filter(item => (body.sites || []).includes(item.id)).map((item, at) => (
        {site: item.site, service: item.id, ok: session.phase === 'connected' || at % 3 !== 0, code: session.phase === 'connected' || at % 3 !== 0 ? null : 'site_country'}))})),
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
      running: program.running, job: {id: program.id, action: 'run', ...(!program.running && {exit_code: 0})},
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

  let bar = null;
  const text = table => table[document.documentElement.lang.split('-')[0]] || table.en;
  function say() {
    bar.firstChild.textContent = text(DEMO.note);
    bar.lastChild.textContent = text(DEMO.download);
  }
  function remind() {
    bar?.animate([{transform: 'none'}, {transform: 'translateY(4px)'}, {transform: 'none'}], {duration: 260, iterations: 2});
  }
  function build() {
    bar = document.createElement('div');
    bar.className = 'demo-bar';
    bar.setAttribute('role', 'note');
    const link = document.createElement('a');
    link.href = 'https://github.com/DavidVoitenko/proxy-workbench/releases/latest';
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    bar.append(document.createElement('span'), link);
    document.body.prepend(bar);
    say();
    new ResizeObserver(() => document.documentElement.style.setProperty('--demo-bar', bar.offsetHeight + 'px')).observe(bar);
    new MutationObserver(say).observe(document.documentElement, {attributes: true, attributeFilter: ['lang']});
  }
  if (document.body) build(); else document.addEventListener('DOMContentLoaded', build);
})();
