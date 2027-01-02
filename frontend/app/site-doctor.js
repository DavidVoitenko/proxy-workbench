// What opens now, and what is wrong with one site. The service does the work (sites.check, sites.slow, sites.retry,
// media.check and the pins). This page asks it, says its codes in words and offers the next step.
function createSiteDoctor(kit) {
  const {el, node, openSection, label, state, nodes, task, act, size, speed} = kit;
  const panel = el('site-doctor');
  const part = id => el('sd-' + id);
  const say = (key, values) => uiLabel('siteDoctor.' + key, values);
  const list = value => Array.isArray(value) ? value : [];
  const write = (target, text) => { if (target.textContent !== text) target.textContent = text; };
  const session = () => state()?.session || {};
  const options = () => state()?.options || {};
  // A name of a stranger must not turn our sentence around.
  const quoted = name => '\u2068' + String(name ?? '').replace(/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g, ' ').trim().slice(0, 120) + '\u2069';
  const press = (key, run, cls = 'button light compact') => {
    const item = node('button', cls, typeof key === 'function' ? key() : say(key));
    item.type = 'button';
    item.addEventListener('click', run);
    return item;
  };

  // The same as on Android, see USUAL in ServiceDesk.java. The service itself takes 8 sites at once and any AI services.
  const USUAL = [['youtube.com', 'YouTube'], ['instagram.com', 'Instagram'], ['tiktok.com', 'TikTok'], ['facebook.com', 'Facebook'],
    ['x.com', 'X'], ['web.telegram.org', 'Telegram'], ['web.whatsapp.com', 'WhatsApp'], ['discord.com', 'Discord']];
  const AI = [['chatgpt.com', 'ChatGPT'], ['claude.ai', 'Claude'], ['gemini.google.com', 'Gemini'], ['copilot.microsoft.com', 'Copilot']];
  const TOGETHER = 8;
  const VIDEO = {capcut: 'CapCut', youtube: 'YouTube', netflix: 'Netflix', disney: 'Disney+', primevideo: 'Prime Video', twitch: 'Twitch', vimeo: 'Vimeo'};
  const hasVideo = host => /^(?:(?:www\.|m\.)?(?:capcut|youtube|netflix|disneyplus|primevideo|vimeo)\.com|(?:www\.)?twitch\.tv|capcut|youtube|netflix|disney|primevideo|twitch|vimeo)$/.test(host);
  const SERVERS = 50;             // A public list can have thousands.
  // Words that the page has already: why a site does not open, and what has gone wrong with a request.
  const REASONS = {site_refused: 'must.refused', site_rate_limited: 'must.refused', block_page: 'must.blocked', tls_intercepted: 'must.blocked', throttled: 'must.cut'};
  const ERRORS = {busy: 'err.busy', cancelled: 'err.cancelled', not_running: 'err.notRunning', invalid_domain: 'err.badSite', too_many_sites: 'err.manySites',
    node_unavailable: 'err.noneWork', no_working_node: 'err.noneWork', unknown_node: 'err.noneWork', public_nodes_need_consent: 'err.consent'};

  /** The name in what was typed or copied. The rest of an address can hold a password and goes nowhere. */
  const hostOf = text => String(text || '').trim().replace(/^[a-z][a-z0-9+.-]*:\/\//i, '').split(/[/?#\s]/)[0]
    .replace(/^.*@/, '').replace(/:\d{1,5}$/, '').replace(/\.+$/, '').toLowerCase();

  // ---- What is known ----------------------------------------------------------------

  let busy = '', about = '', stopped = false;       // What runs now, and for which site.
  let opens = null, slow = null, media = null;      // The last answers, each with the connection to which it belongs.
  const notes = {opens: null, why: null, pins: null};           // A function for the text, so that another language can repeat it.
  const chosen = new Map();                         // The server picked for a site whose pinned one has gone.

  const connected = () => session().phase === 'connected';
  const place = () => JSON.stringify(session().running ? [session().current?.id || '', session().mode, session().way, session().since] : []);
  const way = () => !session().running ? 'direct' : session().way === 'without_server' ? 'without' : session().mode === 'all' ? 'through' : 'rules';
  /** Why no other server can be looked for, in the order in which a person can change it. */
  const hinder = () => !connected() ? 'opens.connect' : ['without', 'rules'].includes(way()) ? 'error.allSites' :
    session().selected || session().strategy === 'manual' ? 'error.manual' :
      ['double', 'sealed', 'chain'].includes(session().way) || session().current?.tool ? 'error.rules' : '';

  function entries() {
    const seen = new Set(), found = [];
    const add = (site, name, more = {}) => {
      const key = site.toLowerCase().replace(/^www\./, '');
      if (seen.has(key)) return;
      seen.add(key);
      found.push({site, name, ...more});
    };
    for (const [site, name] of USUAL) add(site, name);
    for (const [site, name] of AI) add(site, name, {ai: true});
    for (const site of list(options().must_open)) if (typeof site === 'string') add(site, site, {own: true});
    return found;
  }
  /** Own servers, and then those of others that answered last, the quickest first. A program on this computer is none. */
  function servers(without) {
    const rank = item => item.last?.ok === true ? Number(item.last.latency_ms) || 0 : 1e6;
    const mine = item => item.source !== 'public';
    return list(nodes()).filter(item => typeof item?.id === 'string' && item.enabled !== false && item.id !== without && !/^(127\.|localhost|::1)/.test(item.server || '') && (mine(item) || item.last?.ok === true))
      .sort((a, b) => mine(b) - mine(a) || rank(a) - rank(b)).slice(0, SERVERS).map(item => [item.id, quoted(item.name || item.id)]);
  }
  const nameOf = id => id ? quoted((session().current?.id === id ? session().current : list(nodes()).find(item => item?.id === id))?.name || id) : '';

  /** Whether the person has given this site a server or a country of its own. */
  const ruled = site => Boolean(site) && [...list(state()?.pins?.items).map(item => item.site), ...Object.keys(options().site_countries || {})]
    .some(name => site === name || site.endsWith('.' + name));

  function reason(error, site, byHand) {
    if (error?.code === 'shield_on') {
      if (ruled(site)) return say('error.ruled', {site});
      return say(['without', 'rules'].includes(way()) ? 'error.allSites' : 'error.rules');
    }
    if (error?.code === 'invalid_selection') return say('error.manual');
    if (error?.code === 'local_server') return say('error.local');
    if (error?.code === 'cancelled' && !byHand) return say('opens.moved');      // Nobody pressed "Cancel": the connection has changed.
    return label(ERRORS[error?.code] || 'err.generic');
  }
  function note(area, text, tone = '') {
    notes[area] = text && {text, tone};
  }

  // ---- Work: one thing at a time ----------------------------------------------------

  async function run(kind, area, site, work) {
    if (busy) return;
    busy = kind;
    about = site;
    stopped = false;
    note(area, null);
    render();
    try {
      await work();
    } catch (error) {
      const byHand = stopped;
      note(area, () => reason(error, site, byHand), error?.code === 'cancelled' ? 'warn' : 'bad');
    } finally {
      busy = about = '';
      render();
    }
  }
  function stop() {
    stopped = true;
    for (const job of list(state()?.jobs)) {
      if (job.state === 'running' && ['sites.check', 'sites.retry', 'sites.slow', 'media.check'].includes(job.action)) act('cancel', {job: job.id}).catch(() => {});
    }
  }
  const look = () => run('opens', 'opens', '', async () => {
    const wanted = entries(), others = wanted.filter(item => !item.ai).map(item => item.site);
    const here = place(), rows = new Map();
    let agree = false;
    opens = null;
    for (let at = 0; at < others.length && !stopped; at += TOGETHER) {
      const reply = await task('sites.check', {
        sites: [...others.slice(at, at + TOGETHER), ...(at ? [] : wanted.filter(item => item.ai).map(item => item.site))], ...(agree && {agree})});
      agree = agree || reply.agreed === true;       // The person is asked once and not for each part.
      if (place() !== here) return note('opens', () => say('opens.moved'), 'warn');
      for (const row of list(reply.checks)) rows.set(row.site, row);
      opens = {rows, place: here, at: Date.now()};
    }
    if (stopped) note('opens', () => label('err.cancelled'));
  });
  const retry = (site, area) => run('retry', area, site, async () => {
    const reply = await task('sites.retry', {site});
    if (reply.changed) {
      // What the other server opens is not known yet. This site was asked through it.
      opens = {rows: new Map([[site, {site, ok: true, code: null}]]), place: place(), at: Date.now()};
      slow = null;
      note(area, () => say('retry.changed', {site, server: nameOf(reply.current)}), 'good');
    } else if (reply.before === null) {
      opens?.rows.set(site, {site, ok: true, code: null});
      note(area, () => say('retry.already', {site}), 'good');
    } else note(area, () => say('retry.none', {site}), 'warn');
  });
  function why(text) {
    const site = hostOf(text);
    part('host').value = site;
    if (!site) return part('host').focus();
    return run('slow', 'why', site, async () => {
      slow = media = null;
      const reply = await task('sites.slow', {site});
      slow = {...reply, site, place: place()};
    });
  }
  const watch = targets => run('media', 'why', '', async () => {
    slow = media = null;
    media = {...await task('media.check', {targets}), place: place()};
  });
  const pin = (site, id) => run('pin', 'why', site, async () => {
    const {paused} = await act('site.pin', {site, ...(id && {id})});
    note('why', () => say(paused ? 'pin.kept' : 'pin.saved', {site}), paused ? 'warn' : 'good');
  });
  const unpin = site => run('pin', 'pins', site, () => act('site.unpin', {site}));
  async function answer(site, choice, id) {
    await run('pin', 'pins', site, () => act('site.pin.answer', {site, choice, ...(id && {id})}));
    if (notes.pins && !panel.getClientRects().length) openSection('site-doctor');        // The reason stands there.
  }

  // ---- What the page shows ----------------------------------------------------------

  const kindOf = row => !row ? '' : row.ok === true ? 'opens' : row.code === 'site_captcha' ? 'human' : 'closed';
  const because = row => ({site_country: () => say('reason.country'), site_error: () => say('reason.broken')}[row?.code]
    || (kindOf(row) === 'closed' && REASONS[row.code] ? () => label(REASONS[row.code]) : () => ''))();
  function line(site, name, row, more = '') {
    const item = node('li', 'ob-sd-row'), text = node('span', 'ob-sd-name'), kind = kindOf(row);
    item.dataset.site = site;
    item.dataset.state = kind;
    const title = node('b', '', name), small = [more, because(row)].filter(Boolean).join(' · ');
    title.dir = 'auto';
    text.append(title);
    if (small) text.append(node('small', '', small));
    item.append(globalThis.pwbServiceSign.node(site, name, 'sm'), text);
    if (kind) {
      const badge = node('span', 'ob-sd-badge', say('answer.' + kind));
      badge.dataset.state = kind;
      item.append(badge);
    }
    return item;
  }
  /** Lists are built again only when something in them has changed: a button must not vanish under the finger. */
  function fill(target, signature, rows) {
    const mark = JSON.stringify([lang, busy, about, ...signature]);
    if (target.dataset.signature === mark) return;
    target.dataset.signature = mark;
    target.replaceChildren(...rows());
  }
  function pick(target, choices, first) {
    const mark = JSON.stringify([lang, choices, first]);
    if (target.dataset.signature === mark) return;
    target.dataset.signature = mark;
    const before = target.value;
    target.replaceChildren(...(first ? [new Option(first, '')] : []), ...choices.map(([id, name]) => new Option(name, id)));
    if ([...target.options].some(item => item.value === before)) target.value = before;
  }
  function renderNote(area) {
    const box = part(area + '-note'), {text, tone} = notes[area] || {};
    write(box, text ? text() : '');
    box.hidden = !text;
    box.dataset.tone = tone || '';
  }

  function renderOpens() {
    const rows = entries(), found = opens?.rows || new Map(), job = list(state()?.jobs).find(item => item.action === 'sites.check' && item.state === 'running');
    // The check uses our connection. A browser that goes past it can get other answers.
    write(part('opens-way'), [say('opens.' + way(), {server: nameOf(session().current?.id)}), connected() && session().sites === 'direct' && say('opens.past')]
      .filter(Boolean).join(' '));
    part('opens-run').disabled = Boolean(busy);
    write(part('opens-run'), say(busy === 'opens' ? 'opens.checking' : opens ? 'opens.again' : 'opens.run'));
    part('opens-stop').hidden = !['opens', 'retry'].includes(busy);
    const done = rows.filter(item => found.get(item.site)?.ok === true).length, asked = rows.filter(item => found.has(item.site)).length;
    const text = busy === 'opens' ? job?.total ? say('opens.progress', {done: job.done, total: job.total}) : '' :
      busy === 'retry' ? say('retry.running', {site: about}) :
        asked > 1 ? say('opens.done', {count: done, total: asked, time: new Date(opens.at).toLocaleTimeString(lang, {timeStyle: 'short'})}) : '';
    write(part('opens-state'), text);
    part('opens-state').hidden = !text;
    const shut = rows.some(item => found.get(item.site)?.ok === false), why = hinder();
    write(part('opens-hint'), shut ? say(why || 'opens.note') : '');
    part('opens-hint').hidden = !shut;
    fill(part('opens-list'), [why, rows, [...found.values()]], () => {
      // Those that do not open come first: they are the reason to look here.
      const order = ['closed', 'human'];
      return [...rows].sort((a, b) => order.includes(kindOf(found.get(b.site))) - order.includes(kindOf(found.get(a.site)))).map(({site, name, own}) => {
        const row = found.get(site), item = line(site, name, row, own ? say('opens.yours') : '');
        if (own) item.dataset.own = '';
        if (order.includes(kindOf(row)) && !why) {
          const fix = press(busy === 'retry' && about === site ? 'opens.finding' : 'opens.other', () => retry(site, 'opens'));
          fix.disabled = Boolean(busy);
          fix.setAttribute('aria-label', say('opens.other') + ': ' + name);
          item.append(fix);
        }
        return item;
      });
    });
  }

  /** The sentence for the answer of `sites.slow`, and whether another server can help. */
  function verdict({code, status, site_ms: spent, reference_ms: control, site}) {
    // The reference address takes the general way then, so the two cannot be compared, however often it is repeated.
    if (code === 'unknown' && ruled(site)) return [say('cause.own.title'), say('cause.own.' + (status && status < 400 ? 'opens' : 'closed'), {site}), false];
    if (code !== 'site') {
      const known = ['server', 'network', 'ok'].includes(code) ? code : 'unknown';
      return [say(`cause.${known}.title`), say(`cause.${known}.text`, {site}), ['server', 'unknown'].includes(known)];
    }
    const kind = !status ? 'silent' : status >= 500 ? 'broken' : [401, 403, 407, 429, 451].includes(status) ? 'refused' :
      spent > Math.max(750, 2 * control) ? 'slow' : 'check';
    return [say('cause.site.title'), say('cause.site.' + kind, {site, status}), kind !== 'broken'];
  }
  function renderWhy() {
    const ready = connected() && way() === 'through', site = hostOf(part('host').value);
    part('ask').hidden = !ready;
    part('offline').hidden = ready;
    write(part('offline-text'), say(connected() ? 'error.allSites' : 'why.connect'));
    write(part('offline-other'), label('home.site'));
    for (const item of panel.querySelectorAll('#ob-sd-ask button:not(#ob-sd-why-stop)')) item.disabled = Boolean(busy);
    write(part('why-run'), say(busy === 'slow' ? 'why.checking' : 'why.run'));
    part('why-stop').hidden = !['slow', 'media', 'retry'].includes(busy);
    fill(part('chips'), [], () => [...[['youtube.com', 'YouTube'], ['web.telegram.org', 'Telegram'], ['instagram.com', 'Instagram'], ['chatgpt.com', 'ChatGPT']]
      .map(([host, name]) => [host, name, () => why(host)]), ['capcut.com', 'CapCut', () => { part('host').value = 'capcut.com'; watch(['capcut']); }],
    ['', say('why.videos'), () => { part('host').value = ''; watch(['video']); }]].map(([host, name, go]) => {
      const chip = press(() => '', go);
      if (host) chip.append(globalThis.pwbServiceSign.node(host, name, 'sm'));
      chip.append(node('span', '', name));
      chip.disabled = Boolean(busy);
      return chip;
    }));

    part('answer').hidden = !slow;
    const [title, text, other] = slow ? verdict(slow) : ['', '', false];
    write(part('answer-title'), title);
    write(part('answer-text'), text);
    const facts = slow ? [['fact.site', slow.status ? speed(slow.site_ms) : say('fact.silent')], ['fact.reference', speed(slow.reference_ms)],
      ...(slow.status ? [['fact.status', slow.status]] : []), ['fact.traffic', size(slow.bytes)]] : [];
    fill(part('facts'), [facts], () => facts.map(([key, value]) => {
      const item = node('span', '', say(key) + ' ');
      item.append(node('b', '', String(value)));
      return item;
    }));

    part('steps').hidden = !site;
    part('retry').className = 'button ob-net-btn ' + (slow && other ? 'primary' : 'light');
    write(part('retry'), say(busy === 'retry' ? 'opens.finding' : 'step.retry'));
    part('media').hidden = !hasVideo(site);
    if (site) pick(part('server'), servers(session().current?.id), say('pin.current', {server: nameOf(session().current?.id)}));
    write(part('pin-label'), say('pin.label', {site: quoted(site)}));

    part('videos').hidden = !media;
    fill(part('videos-list'), [media], () => list(media?.checks).map(row =>
      line(row.site, VIDEO[row.service] || row.site, row, row.service === 'capcut' ? say('media.templates') : '')));
  }

  function question(row) {
    const item = node('li', 'ob-sd-gone'), buttons = node('div', 'ob-actions');
    item.dataset.site = row.site;
    item.append(node('p', '', say('gone.text', {site: quoted(row.site), server: quoted(row.name || row.server)})));
    const add = (key, choice, id, cls) => {
      const one = press(key, () => answer(row.site, choice, typeof id === 'function' ? id() : id), cls);
      one.disabled = Boolean(busy);
      buttons.append(one);
      return one;
    };
    if (row.waiting) buttons.append(node('p', 'hint', say('gone.waiting')));
    else add('gone.wait', 'wait');
    return {item, buttons, add};
  }
  function renderPins() {
    const {items, waiting, paused} = state()?.pins || {}, rows = list(items), gone = list(waiting), now = session().current;
    part('pins').hidden = !rows.length;
    write(part('pins-paused'), paused ? say(paused === 'manual' ? 'pin.pausedManual' : paused === 'without_server' ? 'pin.pausedWithout' : 'pin.pausedShield') : '');
    part('pins-paused').hidden = !paused;
    fill(part('pins-list'), [rows], () => rows.map(row => {
      const item = line(row.site, row.site, null, quoted(row.name || row.server));
      const badge = node('span', 'ob-sd-badge', say('pin.state.' + (['active', 'waiting', 'paused'].includes(row.state) ? row.state : 'saved')));
      badge.dataset.state = {active: 'opens', waiting: 'human'}[row.state] || '';
      const remove = press('pin.remove', () => unpin(row.site));
      remove.disabled = Boolean(busy);
      remove.setAttribute('aria-label', say('pin.remove') + ': ' + row.site);
      item.append(badge, remove);
      return item;
    }));
    const others = gone.map(row => servers(row.server));
    part('gone').hidden = !gone.length;
    fill(part('gone-list'), [gone.map(row => [row.site, row.server, row.name, row.waiting]), others], () => gone.map((row, at) => {
      const {item, buttons, add} = question(row);
      if (others[at].length) {
        const select = node('select');
        select.setAttribute('aria-label', say('gone.pick'));
        select.append(...others[at].map(([id, name]) => new Option(name, id)));
        const wish = chosen.get(row.site) || now?.id;
        if (others[at].some(([id]) => id === wish)) select.value = wish;
        select.addEventListener('change', () => chosen.set(row.site, select.value));
        buttons.prepend(select, add('gone.switch', 'switch', () => select.value, 'button primary compact'));
      }
      add('gone.unpin', 'unpin');
      item.append(buttons);
      return item;
    }));

    // On the main screen the question stays until it has an answer. "Wait" is one.
    const open = gone.filter(row => !row.waiting);
    heroGone.hidden = !open.length;
    fill(heroGone, [open.map(row => [row.site, row.server, row.name]), now?.id, now?.name], () => !open.length ? [] : [node('strong', '', say('gone.title')), (() => {
      const box = node('ul', 'ob-sd-list');
      box.append(...open.slice(0, 3).map(row => {
        const {item, buttons, add} = question(row);
        // Only the present server is known to work at this moment, and its name stands on the button.
        if (connected() && now?.id && now.id !== row.server) add(() => say('gone.switchTo', {server: quoted(now.name)}), 'switch', now.id, 'button primary compact');
        add('gone.unpin', 'unpin');
        buttons.append(press('gone.other', () => openSection('site-doctor')));
        item.append(buttons);
        return item;
      }));
      return box;
    })()]);
  }

  // ---- Where a person finds it ------------------------------------------------------

  el('why')?.after(panel);        // It becomes a sheet of its own together with its neighbour.
  const entry = (id, key, more) => {
    const item = press(key, null, 'button light ob-net-btn');
    item.id = 'ob-sd-' + id;
    item.dataset.obOpen = 'site-doctor';
    Object.assign(item, more);
    return item;
  };
  const hero = entry('hero', () => '', {className: 'ob-check-open ob-sd-hero', hidden: true}), heroText = node('span', 'ob-check-text');
  heroText.append(node('span'), node('small'));
  hero.append(part('ways').querySelector('svg').cloneNode(true), heroText);
  el('check-open')?.after(hero);
  const heroGone = node('div', 'ob-risk ob-sd-hero-gone');
  heroGone.id = 'ob-sd-hero-gone';
  heroGone.setAttribute('role', 'alert');
  heroGone.hidden = true;
  el('hero')?.querySelector('.ob-hero-text')?.append(heroGone);
  el('ways')?.querySelector('[data-ob-open="why"]')?.before(part('ways'));
  const beside = entry('beside', 'title');
  el('net-checks')?.before(beside);
  /** "Connected, but nothing opens" is built by another part of the page, at the first look and in each language anew. */
  function besideHelp() {
    const row = $('help-tree')?.querySelector('details[data-help="nothing"] .button-row');
    if (!row) return;
    let item = row.querySelector('.ob-sd-help');
    if (!item) {
      item = press('entry.help', () => {
        showTab('unblock');
        openSection('site-doctor');
      }, 'button light ob-sd-help');
      row.prepend(item);
    }
    write(item, say('entry.help'));
  }
  if ($('help-tree')) new MutationObserver(besideHelp).observe($('help-tree'), {childList: true, subtree: true});

  function render() {
    write(heroText.firstChild, say('opens.title'));
    write(heroText.lastChild, say('entry.hint'));
    hero.hidden = !connected();
    write(beside, say('title'));
    besideHelp();
    // What was found out belongs to one connection. Through another server the answers are others.
    if (!busy) {
      const here = place();
      if (opens && opens.place !== here) { opens = null; if (notes.opens?.tone !== 'warn') note('opens', null); }
      if (slow && slow.place !== here) slow = null;
      if (media && media.place !== here) media = null;
    }
    renderOpens();
    renderWhy();
    renderPins();
    for (const area of Object.keys(notes)) renderNote(area);
  }

  part('opens-run').addEventListener('click', look);
  part('opens-stop').addEventListener('click', stop);
  part('why-stop').addEventListener('click', stop);
  part('why-form').addEventListener('submit', event => {
    event.preventDefault();
    why(part('host').value);
  });
  part('host').addEventListener('input', () => {
    slow = media = null;
    note('why', null);
    render();
  });
  part('offline-other').addEventListener('click', () => openSection('why', 'host'));
  part('retry').addEventListener('click', () => retry(hostOf(part('host').value), 'why'));
  part('media').addEventListener('click', () => watch([hostOf(part('host').value)]));
  part('pin').addEventListener('click', () => pin(hostOf(part('host').value), part('server').value));
  document.addEventListener('pwb:language', render);
  globalThis.pwbSiteDoctor = render;
  render();
  return {render, language: render};
}
