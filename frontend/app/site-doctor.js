// Two-card site doctor: "What opens" (same list as Android OpensScreen + user's own sites)
// and "What is wrong with this site?" (sites.slow, sites.retry, site.pin/unpin/pins/pin.answer, media.check).
// All DOM updates use textContent / createElement only (no HTML sinks, no inline styles).
function setupSiteDoctor({el, node, openSection, state, nodes, refresh}) {
  const panel = el('site-doctor');
  if (!panel) return {applyState() {}, open() {}};
  const sdLabel = (key, values) => uiLabel('siteDoctor.' + key, values);
  const byId = suffix => el('sd-' + suffix);
  const write = (target, text) => {
    if (target && target.textContent !== text) target.textContent = text;
  };
  const cleanText = (value, maxLen = 260) => {
    if (typeof value !== 'string') return '';
    return value.replace(/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g, ' ').trim().slice(0, maxLen);
  };
  const make = (tag, cls = '', text = '') => {
    const item = document.createElement(tag);
    if (cls) item.className = cls;
    if (text) item.textContent = text;
    return item;
  };
  const fmtMs = value => uiLabel('netUi.video.ms', {value: new Intl.NumberFormat(lang).format(Math.max(0, Number(value) || 0))});
  const fmtBytes = bytes => {
    const value = Math.max(0, Number(bytes) || 0);
    if (value >= 1000000) return new Intl.NumberFormat(lang, {style: 'unit', unit: 'megabyte', unitDisplay: 'short', maximumFractionDigits: 1}).format(value / 1000000);
    if (value >= 1000) return new Intl.NumberFormat(lang, {style: 'unit', unit: 'kilobyte', unitDisplay: 'short', maximumFractionDigits: 0}).format(value / 1000);
    return new Intl.NumberFormat(lang, {style: 'unit', unit: 'byte', unitDisplay: 'short', maximumFractionDigits: 0}).format(value);
  };

  // Same list as Android OpensScreen.java (ServiceDesk.USUAL) + AI services.
  const USUAL_SITES = [
    ['youtube.com', 'YouTube', false],
    ['instagram.com', 'Instagram', false],
    ['tiktok.com', 'TikTok', false],
    ['facebook.com', 'Facebook', false],
    ['x.com', 'X', false],
    ['web.telegram.org', 'Telegram', false],
    ['web.whatsapp.com', 'WhatsApp', false],
    ['discord.com', 'Discord', false],
  ];
  const AI_SITES = [
    ['chatgpt.com', 'ChatGPT', true],
    ['claude.ai', 'Claude', true],
    ['gemini.google.com', 'Gemini', true],
    ['copilot.microsoft.com', 'Copilot', true],
  ];
  const READY_CHIPS = [
    ['www.youtube.com', 'YouTube'],
    ['web.telegram.org', 'Telegram'],
    ['www.instagram.com', 'Instagram'],
    ['chatgpt.com', 'ChatGPT'],
    ['www.capcut.com', 'CapCut'],
  ];
  const HOST_ALIASES = new Map([
    ['chatgpt', 'chatgpt.com'],
    ['claude', 'claude.ai'],
    ['gemini', 'gemini.google.com'],
    ['copilot', 'copilot.microsoft.com'],
    ['grok', 'grok.com'],
    ['perplexity', 'www.perplexity.ai'],
    ['deepseek', 'chat.deepseek.com'],
    ['midjourney', 'www.midjourney.com'],
    ['mistral', 'chat.mistral.ai'],
    ['capcut', 'www.capcut.com'],
    ['youtube', 'www.youtube.com'],
    ['netflix', 'www.netflix.com'],
    ['disney', 'www.disneyplus.com'],
    ['disneyplus', 'www.disneyplus.com'],
    ['prime', 'www.primevideo.com'],
    ['primevideo', 'www.primevideo.com'],
    ['twitch', 'www.twitch.tv'],
    ['vimeo', 'vimeo.com'],
    ['instagram', 'www.instagram.com'],
    ['reddit', 'www.reddit.com'],
    ['google_search', 'www.google.com'],
  ]);
  const VIDEO_HOSTS = [
    'www.youtube.com',
    'www.netflix.com',
    'www.disneyplus.com',
    'www.primevideo.com',
    'www.twitch.tv',
  ];
  const MEDIA_HOSTS = new Set([
    'capcut', 'video', 'youtube', 'netflix', 'disney', 'disneyplus', 'prime', 'primevideo', 'twitch', 'vimeo',
    'capcut.com', 'www.capcut.com', 'youtube.com', 'www.youtube.com', 'm.youtube.com',
    'netflix.com', 'www.netflix.com', 'disneyplus.com', 'www.disneyplus.com',
    'primevideo.com', 'www.primevideo.com', 'twitch.tv', 'www.twitch.tv',
    'vimeo.com', 'www.vimeo.com',
  ]);
  const MAX_SITE_BATCH = 8;

  // Mount panel before prepareHome() runs so it becomes a native sheet in #ob-panel.
  const anchorPanel = el('why');
  if (anchorPanel) anchorPanel.after(panel);

  function createSvg(paths) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');
    for (const d of paths) {
      const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      path.setAttribute('d', d);
      svg.append(path);
    }
    return svg;
  }

  function openDoctor() {
    if (currentTab !== 'unblock') {
      if (typeof showTab === 'function') showTab('unblock');
      else {
        const tabBtn = document.querySelector('.nav[data-tab="unblock"]');
        if (tabBtn) tabBtn.click();
      }
    }
    openSection('site-doctor');
  }

  // Mount entrance buttons dynamically without editing shared unblock.html.
  const heroCheckBtn = el('check-open');
  function buildHeroOpenBtn() {
    const btn = make('button', 'ob-check-open ob-sd-hero-open');
    btn.type = 'button';
    btn.id = 'ob-sd-hero-open';
    btn.dataset.obOpen = 'site-doctor';
    btn.hidden = true;
    const text = make('span', 'ob-check-text');
    const title = make('span', '', sdLabel('entry.hero'));
    const sub = make('small', '', sdLabel('entry.heroSub'));
    text.append(title, sub);
    btn.append(createSvg(['M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z', 'm9 12 2 2 4-4']), text);
    return {btn, title, sub};
  }
  const {btn: heroOpenBtn, title: heroOpenTitle, sub: heroOpenSub} = buildHeroOpenBtn();
  if (heroCheckBtn) heroCheckBtn.after(heroOpenBtn);

  const heroWaitBox = make('div', 'ob-risk ob-sd-hero-waiting');
  heroWaitBox.id = 'ob-sd-hero-waiting';
  heroWaitBox.setAttribute('role', 'alert');
  heroWaitBox.hidden = true;
  const heroTextCol = el('hero')?.querySelector('.ob-hero-text');
  if (heroTextCol) heroTextCol.append(heroWaitBox);

  const waysWhy = el('ways')?.querySelector('[data-ob-open="why"]');
  const waysTile = byId('ways-tile');
  const waysTitle = waysTile?.querySelector('[data-i18n="workspace.siteDoctor.entry.ways"]');
  if (waysWhy && waysTile) waysWhy.before(waysTile);

  const checkNetBox = el('net-checks');
  const checkOpenBtn = make('button', 'button light ob-net-btn ob-sd-check-open', sdLabel('entry.check'));
  checkOpenBtn.type = 'button';
  checkOpenBtn.id = 'ob-sd-check-open';
  checkOpenBtn.dataset.obOpen = 'site-doctor';
  if (checkNetBox) checkNetBox.before(checkOpenBtn);

  // Entrance from "Connected, but nothing opens" inside #help-tree (survives lazy fold creation and language redraws).
  function injectHelpButton() {
    const helpTree = $('help-tree');
    if (!helpTree) return;
    const target = helpTree.querySelector('details[data-help="nothing"]');
    if (!target) return;
    const row = target.querySelector('.button-row');
    if (!row) return;
    const existing = row.querySelector('.ob-sd-help-open');
    if (existing) {
      write(existing, sdLabel('entry.nothingOpens'));
      return;
    }
    const btn = make('button', 'button light ob-sd-help-open', sdLabel('entry.nothingOpens'));
    btn.type = 'button';
    btn.addEventListener('click', openDoctor);
    row.prepend(btn);
  }
  function attachHelpEntrance() {
    const helpTree = $('help-tree');
    if (!helpTree || helpTree.dataset.sdBound === '1') return;
    helpTree.dataset.sdBound = '1';
    const observer = new MutationObserver(injectHelpButton);
    observer.observe(helpTree, {childList: true, subtree: true});
    injectHelpButton();
  }
  attachHelpEntrance();

  let currentView = null;
  let lastLang = lang;
  let opensResults = new Map(); // site -> {ok, code, service}
  let opensContextKey = '';
  let opensThrough = null;
  let opensBusy = false;
  let opensJobId = '';
  let opensCancelRequested = false;
  let retrySite = '';
  let retryJobId = '';
  let retryBusy = false;
  let slowBusy = false;
  let slowJobId = '';
  let slowResult = null;
  let slowSite = '';
  let mediaBusy = false;
  let mediaJobId = '';
  let mediaResult = null;
  let pinBusy = false;
  let waitChoice = new Map(); // site -> selected server id
  let lastStatus = {key: '', values: null, tone: ''};
  let lastStepStatus = {key: '', values: null, tone: ''};
  let lastErrorKey = '';
  let opensSig = '';
  let pinsSig = '';
  let waitSig = '';
  let heroWaitSig = '';
  let mediaSig = '';
  let serverSelectSig = '';

  const isConnected = () => state()?.session?.phase === 'connected';
  const currentContextKey = () => isConnected() ? 'on:' + (state()?.session?.current?.id || '') : 'off';
  const canRetry = () => {
    const view = state() || {};
    const opts = view.options || {};
    return isConnected() && (opts.mode || 'all') === 'all' && !opts.without_server;
  };
  const isProtectedDirect = () => {
    const view = state() || {};
    const opts = view.options || {};
    return Boolean(
      opts.hide_address
      || (opts.shield && opts.shield !== 'one')
      || opts.kill_switch
      || (Array.isArray(opts.chain) && opts.chain.length > 0)
      || opts.only === 'tor'
      || opts.only === 'double'
      || opts.only === 'sealed'
    );
  };
  const enabledNodes = () => (nodes() || []).filter(item => item && item.enabled !== false && typeof item.id === 'string');

  function normHost(raw) {
    let text = String(raw || '').trim();
    if (!text) return '';
    const lower = text.toLowerCase();
    if (HOST_ALIASES.has(lower)) return HOST_ALIASES.get(lower);
    text = text.replace(/^[a-z][a-z0-9+.-]*:\/\//i, '').split(/[/?#]/)[0];
    const at = text.lastIndexOf('@');
    if (at >= 0) text = text.slice(at + 1);
    text = text.replace(/:\d{1,5}$/, '').replace(/\.+$/, '').toLowerCase();
    if (HOST_ALIASES.has(text)) return HOST_ALIASES.get(text);
    return text;
  }

  function mediaTargetsFor(raw) {
    const cleaned = String(raw || '').trim();
    if (!cleaned) return ['capcut', 'video'];
    if (/^https:\/\//i.test(cleaned)) return [cleaned];
    const lower = cleaned.toLowerCase();
    if (MEDIA_HOSTS.has(lower)) return [lower];
    const host = normHost(cleaned);
    if (MEDIA_HOSTS.has(host)) return [host];
    return ['capcut', 'video'];
  }

  function allOpensEntries() {
    const seen = new Set();
    const list = [];
    const push = (site, name, isAi, isCustom) => {
      const key = String(site || '').trim().toLowerCase().replace(/\.+$/, '');
      if (!key || seen.has(key)) return;
      seen.add(key);
      list.push({site: key, name, isAi: Boolean(isAi), isCustom: Boolean(isCustom)});
    };
    for (const [site, name, isAi] of USUAL_SITES) push(site, name, isAi, false);
    for (const [site, name, isAi] of AI_SITES) push(site, name, isAi, false);
    const own = state()?.options?.must_open;
    if (Array.isArray(own)) {
      for (const raw of own) {
        if (typeof raw !== 'string') continue;
        const trimmed = raw.trim().toLowerCase();
        if (!trimmed || trimmed === 'ai') continue;
        if (trimmed === 'video') {
          for (const host of VIDEO_HOSTS) push(host, host, false, true);
          continue;
        }
        const clean = normHost(raw);
        if (clean && clean.includes('.')) push(clean, clean, false, true);
      }
    }
    return list;
  }

  function splitCheckBatches(entries) {
    const aiSites = entries.filter(item => item.isAi).map(item => item.site);
    const normalSites = entries.filter(item => !item.isAi).map(item => item.site);
    const batches = [];
    if (!normalSites.length && aiSites.length) {
      batches.push(aiSites);
      return batches;
    }
    for (let i = 0; i < normalSites.length; i += MAX_SITE_BATCH) {
      const chunk = normalSites.slice(i, i + MAX_SITE_BATCH);
      if (i === 0) chunk.push(...aiSites);
      batches.push(chunk);
    }
    return batches;
  }

  function verdictKind(row) {
    if (!row) return 'idle';
    if (row.ok === true) return 'opens';
    if (row.code === 'site_captcha') return 'human';
    return 'closed';
  }

  function verdictWord(kind) {
    if (kind === 'opens') return sdLabel('answer.opens');
    if (kind === 'human') return sdLabel('answer.human');
    if (kind === 'closed') return sdLabel('answer.closed');
    return sdLabel('answer.idle');
  }

  function setStatus(target, obj, key, values = null, tone = '') {
    obj.key = key || '';
    obj.values = values;
    obj.tone = tone;
    const text = obj.key ? sdLabel(obj.key, obj.values || undefined) : '';
    write(target, text);
    target.hidden = !text;
    if (tone) target.dataset.tone = tone;
    else delete target.dataset.tone;
  }

  function renderStatus(target, obj) {
    const text = obj.key ? sdLabel(obj.key, obj.values || undefined) : '';
    write(target, text);
    target.hidden = !text;
    if (obj.tone) target.dataset.tone = obj.tone;
    else delete target.dataset.tone;
  }

  function showError(key) {
    lastErrorKey = key || '';
    const nodeEl = byId('message');
    const text = lastErrorKey ? sdLabel(lastErrorKey) : '';
    write(nodeEl, text);
    nodeEl.hidden = !text;
  }

  function errorKey(code) {
    if (!code) return 'error.generic';
    if (code === 'not_running') return 'error.notRunning';
    if (code === 'busy') return 'error.busy';
    if (code === 'shield_on') return 'error.shieldOn';
    if (code === 'invalid_domain') return 'error.invalidDomain';
    if (code === 'invalid_selection') return 'error.manual';
    if (code === 'cancelled') return 'error.cancelled';
    if (code === 'no_other_server') return 'error.noOther';
    if (code === 'shows_address') return 'error.showsAddress';
    if (code === 'too_many_sites') return 'error.tooMany';
    if (
      code === 'node_unavailable'
      || code === 'unknown_node'
      || code === 'server_forged'
      || code === 'public_nodes_need_consent'
      || code === 'address_visible'
      || code === 'address_unknown'
      || code === 'unverified'
    ) return 'error.nodeUnavailable';
    return 'error.generic';
  }

  function pausedReasonText(code) {
    if (code === 'shield_on') return sdLabel('pin.pausedReason.shield');
    if (code === 'manual') return sdLabel('pin.pausedReason.manual');
    if (code === 'without_server') return sdLabel('pin.pausedReason.withoutServer');
    return sdLabel('pin.pausedReason.shield');
  }

  async function waitJob(actionName, payload, onJobId) {
    const start = await api('/api/unblock', {action: actionName, ...payload, async: true}, {timeoutMs: 15000});
    if (!start?.ok) return start;
    if (!start.job) return start;
    const jobId = start.job;
    if (onJobId) onJobId(jobId);
    while (true) {
      await new Promise(resolve => setTimeout(resolve, 250));
      const st = await api('/api/unblock', {action: 'state'}, {timeoutMs: 10000});
      if (!st?.ok) return st;
      applyState(st);
      const job = Array.isArray(st.jobs) ? st.jobs.find(item => item.id === jobId) : null;
      if (!job) return {ok: false, code: 'cancelled'};
      if (job.state === 'done') return {ok: true, ...(job.result || {})};
      if (job.state !== 'running') return {ok: false, code: job.code || 'cancelled'};
    }
  }

  async function cancelJob(jobId) {
    if (!jobId) return;
    try {
      await api('/api/unblock', {action: 'cancel', job: jobId}, {timeoutMs: 8000});
    } catch {
      // Ignore transient cancel failure; poll loop will settle.
    }
  }

  function renderChips() {
    const box = byId('chips');
    if (!box) return;
    box.replaceChildren(...READY_CHIPS.map(([host, title]) => {
      const chip = make('button', 'button light compact ob-sd-chip');
      chip.type = 'button';
      if (globalThis.pwbServiceSign?.node) chip.append(globalThis.pwbServiceSign.node(host, title, 'mini'));
      chip.append(make('span', '', title));
      chip.addEventListener('click', () => {
        byId('host').value = host;
        if (host === 'www.capcut.com') {
          runMedia(host);
        } else {
          runSlow(host);
        }
      });
      return chip;
    }));
  }

  function renderOpens() {
    const entries = allOpensEntries();
    const throughNow = isConnected();
    const modeNote = throughNow ? sdLabel('opens.through') : sdLabel('opens.direct');
    write(byId('opens-mode'), modeNote);
    byId('opens-run').disabled = opensBusy || retryBusy;
    const runText = sdLabel(opensResults.size ? 'opens.again' : 'opens.run');
    write(byId('opens-run'), runText);
    byId('opens-cancel').hidden = !opensBusy;

    const retryAllowed = canRetry();
    const sig = JSON.stringify([
      lang, opensBusy, retryBusy, retrySite, retryAllowed,
      entries.map(item => [item.site, item.isCustom, opensResults.get(item.site) || null]),
    ]);
    if (sig === opensSig) return;
    opensSig = sig;
    const list = byId('opens-list');
    list.replaceChildren(...entries.map(entry => {
      const row = opensResults.get(entry.site) || null;
      const kind = verdictKind(row);
      const li = make('li', 'ob-sd-row');
      li.dataset.state = kind;
      li.dataset.site = entry.site;
      if (globalThis.pwbServiceSign?.node) li.append(globalThis.pwbServiceSign.node(entry.site, entry.name, 'mini'));
      const meta = make('div', 'ob-sd-row-meta');
      const title = make('b', 'ob-sd-row-name', entry.name);
      if (entry.isCustom) title.dir = 'ltr';
      meta.append(title);
      if (entry.isCustom) meta.append(make('small', 'ob-sd-row-tag', sdLabel('opens.yours')));
      const badge = make('span', 'ob-sd-badge', verdictWord(kind));
      badge.dataset.state = kind;
      li.append(meta, badge);
      if ((kind === 'closed' || kind === 'human') && retryAllowed) {
        const fix = make('button', 'button light compact ob-sd-row-fix',
          retryBusy && retrySite === entry.site ? sdLabel('opens.finding') : sdLabel('opens.findOther'));
        fix.type = 'button';
        fix.disabled = retryBusy || opensBusy;
        fix.setAttribute('aria-label', sdLabel('opens.findOther') + ': ' + entry.name);
        fix.addEventListener('click', () => runRetry(entry.site, true));
        li.append(fix);
      }
      return li;
    }));
  }

  function renderSlowResult() {
    const box = byId('slow-result');
    if (!slowResult) {
      box.hidden = true;
      return;
    }
    box.hidden = false;
    const code = ['site', 'server', 'network', 'ok', 'unknown'].includes(slowResult.code) ? slowResult.code : 'unknown';
    box.dataset.code = code;
    write(byId('slow-title'), sdLabel('cause.' + code + '.title', {site: slowSite}));
    write(byId('slow-text'), sdLabel('cause.' + code + '.text', {site: slowSite}));
    const facts = byId('slow-facts');
    const items = [];
    if (typeof slowResult.site_ms === 'number') items.push([sdLabel('fact.siteMs'), fmtMs(slowResult.site_ms)]);
    if (typeof slowResult.reference_ms === 'number') items.push([sdLabel('fact.refMs'), fmtMs(slowResult.reference_ms)]);
    if (typeof slowResult.status === 'number' && slowResult.status > 0) items.push([sdLabel('fact.status'), String(slowResult.status)]);
    if (typeof slowResult.bytes === 'number') items.push([sdLabel('fact.bytes'), fmtBytes(slowResult.bytes)]);
    facts.replaceChildren(...items.flatMap(([k, v]) => [make('dt', '', k), make('dd', '', v)]));
  }

  function renderMediaResult() {
    const box = byId('media-result');
    if (!mediaResult || !Array.isArray(mediaResult.checks)) {
      box.hidden = true;
      return;
    }
    box.hidden = false;
    const sig = JSON.stringify([lang, mediaResult.checks]);
    if (sig === mediaSig) return;
    mediaSig = sig;
    byId('media-list').replaceChildren(...mediaResult.checks.map(row => {
      const kind = verdictKind(row);
      const li = make('li', 'ob-sd-row');
      li.dataset.state = kind;
      if (globalThis.pwbServiceSign?.node) li.append(globalThis.pwbServiceSign.node(row.site, row.service || row.site, 'mini'));
      const meta = make('div', 'ob-sd-row-meta');
      const labelEl = make('b', 'ob-sd-row-name', cleanText((row.site || '') + (row.part && row.part !== '/' ? row.part : ''), 160));
      labelEl.dir = 'ltr';
      meta.append(labelEl);
      let badgeText = verdictWord(kind);
      if (row.code === 'site_country') badgeText = sdLabel('media.country');
      else if (row.code === 'site_refused') badgeText = sdLabel('media.refused');
      const badge = make('span', 'ob-sd-badge', badgeText);
      badge.dataset.state = kind;
      li.append(meta, badge);
      return li;
    }));
  }

  function renderPinServerSelect() {
    const box = byId('pin-pick-box');
    const select = byId('pin-server');
    const available = enabledNodes();
    const currentId = state()?.session?.current?.id || '';
    const sig = JSON.stringify([lang, currentId, available.map(item => [item.id, item.name])]);
    if (sig === serverSelectSig) return;
    serverSelectSig = sig;
    box.hidden = available.length === 0;
    const prev = select.value;
    select.replaceChildren(...[
      ...(currentId ? [(() => {
        const opt = document.createElement('option');
        opt.value = '';
        opt.textContent = sdLabel('pin.current');
        return opt;
      })()] : []),
      ...available.map(item => {
        const opt = document.createElement('option');
        opt.value = item.id;
        opt.textContent = cleanText(item.name || item.id, 80);
        return opt;
      }),
    ]);
    if ([...select.options].some(opt => opt.value === prev)) select.value = prev;
  }

  function waitingItems() {
    const raw = state()?.pins?.waiting;
    return Array.isArray(raw) ? raw.filter(item => item && typeof item.site === 'string') : [];
  }

  function buildWaitingList(listEl, items, compact) {
    const available = enabledNodes();
    const currentId = state()?.session?.current?.id || '';
    listEl.replaceChildren(...items.map(row => {
      const li = make('li', 'ob-sd-wait-item');
      li.dataset.site = row.site;
      const text = make('p', 'ob-sd-wait-text', sdLabel('waiting.text', {
        site: cleanText(row.site, 120),
        server: cleanText(row.name || row.server || '', 80),
      }));
      const actions = make('div', 'ob-actions');
      const alternatives = available.filter(item => item.id !== row.server);
      const canSwitch = alternatives.length > 0 || (isConnected() && Boolean(currentId) && currentId !== row.server);
      let chosenId = waitChoice.get(row.site) || alternatives[0]?.id || '';
      if (!compact && alternatives.length) {
        const pick = document.createElement('select');
        pick.className = 'ob-sd-wait-select';
        pick.setAttribute('aria-label', sdLabel('waiting.pickServer'));
        pick.replaceChildren(...alternatives.map(item => {
          const opt = document.createElement('option');
          opt.value = item.id;
          opt.textContent = cleanText(item.name || item.id, 80);
          return opt;
        }));
        if (alternatives.some(item => item.id === chosenId)) pick.value = chosenId;
        pick.addEventListener('change', () => waitChoice.set(row.site, pick.value));
        actions.append(pick);
      }
      const mkBtn = (textKey, choice, cls = 'button light compact', disabled = false) => {
        const btn = make('button', cls, sdLabel(textKey));
        btn.type = 'button';
        btn.disabled = pinBusy || disabled;
        btn.addEventListener('click', () => answerPin(row.site, choice, choice === 'switch' ? (waitChoice.get(row.site) || alternatives[0]?.id || null) : null));
        return btn;
      };
      const waitingNow = row.waiting === true;
      actions.append(
        mkBtn(waitingNow ? 'waiting.waitingNow' : 'waiting.wait', 'wait', 'button light compact', waitingNow),
        ...(canSwitch ? [mkBtn('waiting.switch', 'switch', 'button primary compact')] : []),
        mkBtn('waiting.unpin', 'unpin'),
      );
      if (compact) {
        const openBtn = make('button', 'button light compact', sdLabel('waiting.open'));
        openBtn.type = 'button';
        openBtn.addEventListener('click', openDoctor);
        actions.append(openBtn);
      }
      li.append(text, actions);
      return li;
    }));
  }

  function renderPins() {
    const pins = state()?.pins || {};
    const items = Array.isArray(pins.items) ? pins.items.filter(item => item && typeof item.site === 'string') : [];
    const waiting = waitingItems();
    const paused = typeof pins.paused === 'string' && pins.paused ? pins.paused : '';

    const pausedEl = byId('pins-paused');
    write(pausedEl, paused ? sdLabel('pin.paused', {reason: pausedReasonText(paused)}) : '');
    pausedEl.hidden = !paused;
    byId('pins-empty').hidden = items.length > 0;
    byId('pins-list').hidden = items.length === 0;

    const pSig = JSON.stringify([lang, pinBusy, items.map(item => [item.site, item.server, item.name, item.state])]);
    if (pSig !== pinsSig) {
      pinsSig = pSig;
      byId('pins-list').replaceChildren(...items.map(item => {
        const li = make('li', 'ob-sd-row ob-sd-pin-row');
        li.dataset.site = item.site;
        li.dataset.state = item.state || 'saved';
        if (globalThis.pwbServiceSign?.node) li.append(globalThis.pwbServiceSign.node(item.site, item.site, 'mini'));
        const meta = make('div', 'ob-sd-row-meta');
        const siteNameEl = make('b', 'ob-sd-row-name', cleanText(item.site, 120));
        siteNameEl.dir = 'ltr';
        meta.append(siteNameEl, make('small', '', cleanText(item.name || item.server || '', 80)));
        const badge = make('span', 'ob-sd-badge', sdLabel('pin.state.' + (['active', 'saved', 'waiting', 'paused'].includes(item.state) ? item.state : 'saved')));
        const rm = make('button', 'button light compact', sdLabel('pin.remove'));
        rm.type = 'button';
        rm.disabled = pinBusy;
        rm.setAttribute('aria-label', sdLabel('pin.remove') + ': ' + item.site);
        rm.addEventListener('click', () => removePin(item.site));
        li.append(meta, badge, rm);
        return li;
      }));
    }

    byId('waiting').hidden = waiting.length === 0;
    const currentId = state()?.session?.current?.id || '';
    const wSig = JSON.stringify([
      lang, pinBusy, currentId,
      waiting.map(item => [item.site, item.server, item.name, item.reason, Boolean(item.waiting)]),
      enabledNodes().map(n => [n.id, n.name]),
    ]);
    if (wSig !== waitSig) {
      waitSig = wSig;
      buildWaitingList(byId('waiting-list'), waiting, false);
    }

    heroWaitBox.hidden = waiting.length === 0;
    if (wSig !== heroWaitSig) {
      heroWaitSig = wSig;
      if (waiting.length) {
        const title = make('strong', '', sdLabel('waiting.title'));
        const ul = make('ul', 'ob-sd-waiting-list');
        buildWaitingList(ul, waiting, true);
        heroWaitBox.replaceChildren(title, ul);
      } else {
        heroWaitBox.replaceChildren();
      }
    }
  }

  function renderControls() {
    const anyBusy = opensBusy || slowBusy || mediaBusy || retryBusy;
    byId('slow-run').disabled = anyBusy;
    byId('why-cancel').hidden = !(slowBusy || mediaBusy || retryBusy);
    byId('retry-btn').disabled = anyBusy || !canRetry();
    byId('pin-btn').disabled = pinBusy || !enabledNodes().length;
    byId('media-btn').disabled = anyBusy;
    for (const chip of byId('chips')?.querySelectorAll('button') || []) {
      chip.disabled = anyBusy;
    }
    write(heroOpenTitle, sdLabel('entry.hero'));
    write(heroOpenSub, sdLabel('entry.heroSub'));
    if (waysTitle) write(waysTitle, sdLabel('entry.ways'));
    write(checkOpenBtn, sdLabel('entry.check'));
    heroOpenBtn.hidden = !isConnected();
  }

  function render() {
    if (lastLang !== lang) {
      lastLang = lang;
      opensSig = pinsSig = waitSig = heroWaitSig = mediaSig = serverSelectSig = '';
      renderChips();
    }
    attachHelpEntrance();
    injectHelpButton();
    renderControls();
    renderStatus(byId('opens-status'), lastStatus);
    renderStatus(byId('step-status'), lastStepStatus);
    const errEl = byId('message');
    const errText = lastErrorKey ? sdLabel(lastErrorKey) : '';
    write(errEl, errText);
    errEl.hidden = !errText;
    renderOpens();
    renderSlowResult();
    renderMediaResult();
    renderPinServerSelect();
    renderPins();
  }

  async function runOpens() {
    if (opensBusy || slowBusy || mediaBusy || retryBusy) return;
    showError('');
    const through = isConnected();
    const startKey = currentContextKey();
    let agree = false;
    if (!through && isProtectedDirect()) {
      if (!window.confirm(sdLabel('opens.directAsk'))) return;
      agree = true;
    }
    opensBusy = true;
    opensCancelRequested = false;
    opensThrough = through;
    opensContextKey = startKey;
    setStatus(byId('opens-status'), lastStatus, 'opens.checking', null, '');
    render();
    try {
      const batches = splitCheckBatches(allOpensEntries());
      const next = new Map();
      for (const batch of batches) {
        if (opensCancelRequested) break;
        let reply = await waitJob('sites.check', {sites: batch, agree}, id => { opensJobId = id; });
        opensJobId = '';
        if (!reply?.ok && reply?.code === 'shows_address' && !agree) {
          if (!window.confirm(sdLabel('opens.directAsk'))) {
            setStatus(byId('opens-status'), lastStatus, 'error.cancelled', null, '');
            return;
          }
          agree = true;
          reply = await waitJob('sites.check', {sites: batch, agree: true}, id => { opensJobId = id; });
          opensJobId = '';
        }
        if (!reply?.ok) {
          setStatus(byId('opens-status'), lastStatus, errorKey(reply?.code), null, 'bad');
          return;
        }
        for (const row of (reply.checks || [])) {
          if (row && typeof row.site === 'string') {
            next.set(row.site.toLowerCase(), row);
          }
        }
        opensResults = new Map(next);
        opensThrough = reply.through;
        opensContextKey = currentContextKey();
        opensSig = '';
        renderOpens();
      }
      if (opensCancelRequested) {
        setStatus(byId('opens-status'), lastStatus, 'error.cancelled', null, '');
      } else {
        setStatus(byId('opens-status'), lastStatus, opensThrough ? 'opens.doneThrough' : 'opens.doneDirect', null, 'good');
      }
    } catch {
      setStatus(byId('opens-status'), lastStatus, 'error.generic', null, 'bad');
    } finally {
      opensBusy = false;
      opensJobId = '';
      render();
    }
  }

  async function runRetry(site, fromOpens = false) {
    if (opensBusy || slowBusy || mediaBusy || retryBusy) return;
    const host = normHost(site);
    if (!host || !host.includes('.')) {
      showError('error.invalidDomain');
      return;
    }
    showError('');
    retryBusy = true;
    retrySite = host;
    const statusTarget = fromOpens ? byId('opens-status') : byId('step-status');
    const statusObj = fromOpens ? lastStatus : lastStepStatus;
    setStatus(statusTarget, statusObj, 'retry.running', {site: host}, '');
    render();
    try {
      const reply = await waitJob('sites.retry', {site: host}, id => { retryJobId = id; });
      retryJobId = '';
      if (!reply?.ok) {
        setStatus(statusTarget, statusObj, errorKey(reply?.code), null, 'bad');
        return;
      }
      if (reply.changed) {
        opensResults = new Map([[host, {site: host, ok: true, code: null}]]);
        opensContextKey = 'on:' + (reply.current || '');
        opensSig = '';
        setStatus(statusTarget, statusObj, 'retry.changed', {site: host}, 'good');
        await refresh();
      } else if (reply.before === null) {
        opensResults.set(host, {site: host, ok: true, code: null});
        opensSig = '';
        setStatus(statusTarget, statusObj, 'retry.alreadyOpen', {site: host}, 'good');
      } else {
        setStatus(statusTarget, statusObj, 'retry.none', {site: host}, 'warn');
      }
    } catch {
      setStatus(statusTarget, statusObj, 'error.generic', null, 'bad');
    } finally {
      retryBusy = false;
      retryJobId = '';
      retrySite = '';
      render();
    }
  }

  async function runSlow(explicit) {
    if (opensBusy || slowBusy || mediaBusy || retryBusy) return;
    const raw = explicit !== undefined ? explicit : byId('host').value;
    const host = normHost(raw);
    if (!host || !host.includes('.')) {
      showError('error.invalidDomain');
      return;
    }
    byId('host').value = host;
    showError('');
    slowBusy = true;
    slowSite = host;
    setStatus(byId('step-status'), lastStepStatus, 'why.checking', {site: host}, '');
    render();
    try {
      const reply = await waitJob('sites.slow', {site: host}, id => { slowJobId = id; });
      slowJobId = '';
      if (!reply?.ok) {
        setStatus(byId('step-status'), lastStepStatus, errorKey(reply?.code), null, 'bad');
        return;
      }
      slowResult = reply;
      setStatus(byId('step-status'), lastStepStatus, '', null, '');
    } catch {
      setStatus(byId('step-status'), lastStepStatus, 'error.generic', null, 'bad');
    } finally {
      slowBusy = false;
      slowJobId = '';
      render();
    }
  }

  async function runMedia(explicit) {
    if (opensBusy || slowBusy || mediaBusy || retryBusy) return;
    const targets = mediaTargetsFor(explicit !== undefined ? explicit : byId('host').value);
    showError('');
    let agree = false;
    if (!isConnected() && isProtectedDirect()) {
      if (!window.confirm(sdLabel('opens.directAsk'))) return;
      agree = true;
    }
    mediaBusy = true;
    setStatus(byId('step-status'), lastStepStatus, 'media.checking', null, '');
    render();
    try {
      let reply = await waitJob('media.check', {targets, agree}, id => { mediaJobId = id; });
      mediaJobId = '';
      if (!reply?.ok && reply?.code === 'shows_address' && !agree) {
        if (!window.confirm(sdLabel('opens.directAsk'))) {
          setStatus(byId('step-status'), lastStepStatus, 'error.cancelled', null, '');
          return;
        }
        reply = await waitJob('media.check', {targets, agree: true}, id => { mediaJobId = id; });
        mediaJobId = '';
      }
      if (!reply?.ok) {
        setStatus(byId('step-status'), lastStepStatus, errorKey(reply?.code), null, 'bad');
        return;
      }
      mediaResult = reply;
      mediaSig = '';
      setStatus(byId('step-status'), lastStepStatus, '', null, '');
    } catch {
      setStatus(byId('step-status'), lastStepStatus, 'error.generic', null, 'bad');
    } finally {
      mediaBusy = false;
      mediaJobId = '';
      render();
    }
  }

  async function runPin() {
    if (pinBusy) return;
    const host = normHost(byId('host').value);
    if (!host || !host.includes('.')) {
      showError('error.invalidDomain');
      return;
    }
    byId('host').value = host;
    showError('');
    pinBusy = true;
    render();
    try {
      const serverId = byId('pin-server').value || undefined;
      const payload = serverId ? {action: 'site.pin', site: host, id: serverId} : {action: 'site.pin', site: host};
      const reply = await api('/api/unblock', payload, {timeoutMs: 15000});
      if (!reply?.ok) {
        setStatus(byId('step-status'), lastStepStatus, errorKey(reply?.code), null, 'bad');
        return;
      }
      if (currentView) currentView = {...currentView, pins: reply};
      pinsSig = waitSig = heroWaitSig = '';
      setStatus(byId('step-status'), lastStepStatus, 'pin.saved', {site: host}, 'good');
      await refresh();
    } catch {
      setStatus(byId('step-status'), lastStepStatus, 'error.generic', null, 'bad');
    } finally {
      pinBusy = false;
      render();
    }
  }

  async function removePin(site) {
    if (pinBusy) return;
    showError('');
    pinBusy = true;
    render();
    try {
      const reply = await api('/api/unblock', {action: 'site.unpin', site}, {timeoutMs: 15000});
      if (!reply?.ok) {
        showError(errorKey(reply?.code));
        return;
      }
      if (currentView) currentView = {...currentView, pins: reply};
      pinsSig = waitSig = heroWaitSig = '';
      await refresh();
    } catch {
      showError('error.generic');
    } finally {
      pinBusy = false;
      render();
    }
  }

  async function answerPin(site, choice, serverId) {
    if (pinBusy) return;
    showError('');
    pinBusy = true;
    render();
    try {
      const payload = {action: 'site.pin.answer', site, choice};
      if (choice === 'switch' && serverId) payload.id = serverId;
      const reply = await api('/api/unblock', payload, {timeoutMs: 15000});
      if (!reply?.ok) {
        showError(errorKey(reply?.code));
        return;
      }
      if (currentView) currentView = {...currentView, pins: reply};
      pinsSig = waitSig = heroWaitSig = '';
      await refresh();
    } catch {
      showError('error.generic');
    } finally {
      pinBusy = false;
      render();
    }
  }

  byId('opens-run').addEventListener('click', runOpens);
  byId('opens-cancel').addEventListener('click', () => {
    opensCancelRequested = true;
    cancelJob(opensJobId);
  });
  byId('why-form').addEventListener('submit', event => {
    event.preventDefault();
    runSlow();
  });
  byId('why-cancel').addEventListener('click', () => {
    cancelJob(slowJobId || mediaJobId || retryJobId);
  });
  byId('retry-btn').addEventListener('click', () => runRetry(byId('host').value, false));
  byId('pin-btn').addEventListener('click', runPin);
  byId('media-btn').addEventListener('click', () => runMedia());
  document.addEventListener('pwb:language', render);

  renderChips();
  render();

  function applyState(view) {
    currentView = view && typeof view === 'object' ? view : currentView;
    const nextCtx = currentContextKey();
    if (opensResults.size && !opensBusy && !retryBusy && opensContextKey && nextCtx !== opensContextKey) {
      opensResults = new Map();
      opensContextKey = nextCtx;
      opensSig = '';
      setStatus(byId('opens-status'), lastStatus, '', null, '');
    }
    render();
  }

  const handle = {applyState, open: openDoctor};
  globalThis.pwbSiteDoctor = handle;
  return handle;
}
