// Everything the application can do, by what a person wants. The page "Tools" and the finder (Ctrl+K) read
// this one index. A tile names the control where the tool really works. Without that control on this system
// there is no tile. A panel that does the same better takes a tile over with data-tool-for="<name>".
// name: [icon, tone, controls in the order of their worth (" | " between them), what is needed first]
const TOOL_TILES = {
  check: {
    one: ['checkCircle', 'green', '#ob-text'],
    list: ['table', 'green', '#proxies'],
    site: ['search', 'amber', '#ob-host'],
    opens: ['globe', 'green', '#ob-site-doctor > summary'],
    pageCountries: ['globe', 'blue', '#page-address', 'proxies'],
    check: ['bolt', 'green', '#ob-check > summary | #speedtest-url'],
    bought: ['scale', 'rose', '#provider-comparison [data-tool="purchase"]'],
    nothing: ['help', 'blue', '#diag-losses-box > summary'],
  },
  connect: {
    computer: ['play', 'green', '#ob-connect', 'state'],
    whole: ['cpu', 'green', '#ob-reach-device input', 'device'],
    pause: ['clock', 'amber', '#ob-pause > summary'],
    phone: ['phone', 'blue', '#ob-phone > summary'],
    ownvpn: ['shield', 'green', '#ob-buy > summary'],
    devices: ['wifi', 'violet', '#ob-phone-os-tv'],
    sites: ['sliders', 'green', '#ob-routes > summary'],
    program: ['box', 'amber', '#ob-routes [name="ob-reach"][value="apps"]'],
    torrents: ['download', 'amber', '#ob-torrents > summary', 'device'],
    changeip: ['refresh', 'rose', '#ob-ip-run'],
    share: ['users', 'violet', '#ob-help > summary'],
    homeexit: ['compass', 'blue', '#ob-homeexit > summary'],
    volunteer: ['users', 'amber', '#ob-volunteer > summary'],
    handoff: ['send', 'green', '#ob-handoff > summary'],
    tripkit: ['box', 'blue', '#ob-tripkit > summary'],
    openfile: ['file', 'green', '#ob-receive-file'],
  },
  find: {
    country: ['globe', 'green', '#ob-countries > summary'],
    bycountry: ['target', 'blue', '#quick-countries'],
    bytype: ['filter', 'amber', '#protocol'],
    forsite: ['link', 'violet', '#quick-url'],
    ai: ['sparkles', 'violet', '#ob-ai > summary'],
    telegram: ['chat', 'blue', '#ob-telegram > summary'],
    games: ['radio', 'rose', '#ob-game > summary', 'game'],
    lists: ['layers', 'green', '#shell-source-groups .pw-switch | #catalog-q'],
  },
  safe: {
    kill: ['lock', 'violet', '#ob-kill'],
    chain: ['layers', 'violet', '#ob-guard-two'],
    blocklist: ['ban', 'rose', '#ob-ads | #blocklist-panel button'],
    vault: ['lock', 'violet', '#ob-vault > summary'],
  },
  here: {
    autostart: ['play', 'violet', '#desk-autostart', 'autostart'],
    tray: ['bell', 'blue', '#desk-tray-enabled', 'tray'],
    spare: ['download', 'blue', '#self-fallback-box > summary'],
    updates: ['download', 'green', '#version-settings input | #version-settings button | #version-settings'],
    move: ['copy', 'green', '#ob-move > summary'],
    homepc: ['link', 'blue', '#ob-homepc > summary'],
    backup: ['save', 'blue', '#backup-create'],
    undo: ['trash', 'rose', '#ob-undo > summary'],
  },
  auto: {
    schedule: ['clock', 'green', '#sched-name', 'pool'],
    rotate: ['refresh', 'blue', '#exit-rotation-refusal'],
    alerts: ['bell', 'amber', '#alerts-enabled'],
    renewal: ['star', 'rose', '#renewal-panel button'],
  },
  scripts: {
    address: ['link', 'green', '#copy-gateway', 'gateway'],
    api: ['code', 'blue', '#api-line:not(.hidden) #copy-api'],
    keys: ['key', 'amber', '#keys-bootstrap, #keys-create'],
    export: ['download', 'green', '#export', 'proxies'],
    browser: ['compass', 'blue', '[data-gw-tab="browser"]', 'gateway'],
    antidetect: ['users', 'violet', '#results-antidetect'],
    n8n: ['gitBranch', 'rose', '#keys-bootstrap, #keys-create'],
    clash: ['file', 'blue', '#page-mobile [data-copy-config="clash.yaml"]', 'proxies'],
    singbox: ['box', 'violet', '#page-mobile [data-copy-config="singbox.json"]', 'proxies'],
    dev: ['cpu', 'amber', '#developer-export-tool'],
    code: ['book', 'green', '#client-examples summary'],
  },
  net: {
    own: ['settings', 'green', '#ob-own > summary'],
    direct: ['bolt', 'amber', '#ob-desync > summary'],
    tor: ['target', 'violet', '#ob-tor > summary'],
    warp: ['cloud', 'amber', '#ob-warp > summary'],
    tunnels: ['lock', 'rose', '#ob-last > summary'],
    dns: ['shield', 'green', '#ob-dns > summary'],
    router: ['wifi', 'blue', '#vpn-preview button | #vpn-session-enable'],
    ports: ['layers', 'blue', '#group-ports button'],
    portcheck: ['search', 'rose', '#connection-review button'],
    providers: ['scale', 'green', '#personal-providers button'],
    appsec: ['flask', 'violet', '#appsec-tools summary'],
  },
};
const TOOL_EXPERT = ['scripts', 'net'];      // These need knowledge, so they stand together inside a border.
// What only the service knows. Until it has answered these tiles are not shown.
const toolFacts = {device: false, autostart: false, ads: false, tray: false, game: false};
let toolVisit = null;     // The place a tile has opened, for the way back.
let toolsShown = '';      // The tiles that are on the page now.
let toolLeft = null;      // Where the page with all tools stood when it was left.
let toolPress = 0;        // Only the last press counts.

function toolPage(node) {
  return node.closest('.page')?.id.slice(5);
}

// Only the desktop application can run a connection. Without it that page is not in the menu.
function toolPageHere(node) {
  return Boolean(document.querySelector(`.nav[data-tab="${toolPage(node)}"]:not([data-unavailable])`));
}

// The page may hold a control twice, for example before and after the first key. The one that is not put away
// counts. The parts of the Internet page are all put away until its service has answered.
function toolControl(name, selector) {
  const nodes = [...(name ? document.querySelectorAll(`[data-tool-for~="${name}"]`) : []),
    ...selector.split(' | ').flatMap(one => [...document.querySelectorAll(one)])].filter(toolPageHere)
    .filter(node => node.id !== 'ob-ads' || toolFacts.ads);      // Without the service of the computer the filter of the gateway does it.
  return nodes.find(node => { const away = node.closest('[hidden]'); return !away || away.hasAttribute('data-mode-hidden') || toolPage(node) === 'unblock'; }) || nodes[0];
}

function toolTiles() {
  const tiles = [];
  for (const [group, entries] of Object.entries(TOOL_TILES)) {
    for (const [name, [icon, tone, selector, needs]] of Object.entries(entries)) {
      if (needs in toolFacts && !toolFacts[needs]) continue;
      const target = toolControl(name, selector);
      if (!target) continue;
      tiles.push({name, group, icon, tone, tab: toolPage(target), target, needs, selector, title: t(`alltools.${name}.title`), line: t(`alltools.${name}.line`),
        page: t('alltools.g.' + group), aliases: [t(`alltools.${name}.line`), t(`alltools.${name}.words`)],
        // The link to GitHub comes first. The way without internet stands behind it, see github.js.
        ...(name === 'handoff' && {line: projectWords('shareHint'), open: () => aboutProject.open('share')})});
    }
  }
  return tiles;
}

// ---- One search for the page and for the finder ----

// The name of a country in the language of the page or in English, also with another ending.
function namesCountry(term) {
  return COUNTRIES_LIST.some(({code, nameEn, nameRu}) => `${getCountryName(code)} ${nameEn} ${lang === 'ru' ? nameRu : ''} ${code === 'US' ? 'USA' : ''}`.split(/[\s-]+/).some(part => {
    const name = toolSearchText(part), same = Math.max(4, name.length - 1);
    return name === term && term.length > 2 || term.length >= same && term.length <= name.length + 2 && name.slice(0, same) === term.slice(0, same);
  }));
}

function matchTools(entries, text) {
  const terms = toolSearchText(text).match(/[\p{L}\p{N}]+/gu) || [];
  if (!terms.length) return {exact: true, entries: []};
  const whole = terms.join(' ');
  const exactTitle = entries.filter(entry => toolSearchText(entry.title) === whole);
  if (exactTitle.length) return {exact: true, entries: exactTitle};
  if (terms.some(namesCountry)) {
    const there = entries.filter(entry => ['country', 'bycountry'].includes(entry.name));
    if (there.length) return {exact: true, entries: /прокс|prox/.test(terms.join(' ')) ? there.reverse() : there};
  }
  const best = entries.map(entry => ({entry, score: toolSearchScore(entry, terms)})).filter(match => match.score)
    .sort((a, b) => b.score - a.score).map(match => match.entry);
  if (best.length) return {exact: true, entries: best};
  // A whole sentence: what shares the most words with it, by the beginnings of the words.
  const stems = terms.filter(term => term.length > 3).map(term => term.slice(0, Math.max(4, term.length - 2)));
  const near = entries.filter(entry => entry.name).map(entry => {
    const words = toolSearchText([entry.title, ...entry.aliases].join(' ')).match(/[\p{L}\p{N}]+/gu) || [];
    return {entry, score: stems.filter(stem => words.some(word => word.startsWith(stem))).length};
  }).filter(match => match.score).sort((a, b) => b.score - a.score);
  return {exact: false, entries: near.filter(match => match.score === near[0].score).slice(0, 8).map(match => match.entry)};
}

// ---- The way there and back ----

// Some tools need something first. Then the way leads there, and says so.
async function toolPlace(entry) {
  const lead = (selector, hint, more) => ({find: () => toolControl('', selector), hint, ...more});
  const quick = {timeoutMs: 2500};      // A slow answer does not hold the person up.
  // A panel that has taken the tile over does not need what the old place needed.
  const needs = entry.name && toolControl(entry.name, entry.selector).closest('[data-tool-for]') ? '' : entry.needs;
  if (needs === 'gateway' && !state.gateway?.address) {
    const plain = document.documentElement.dataset.shellLayout !== 'advanced';
    return lead(plain ? '#shell-gateway-switch-row .pw-switch | #connect-disconnect' : '#connect-disconnect', t('alltools.first.gateway'), {waits: true});
  }
  if (needs === 'proxies' && !(state.export?.available > 0)) {
    return lead('#quick-run', t('alltools.first.proxies', {button: $('quick-run').textContent.trim()}));
  }
  if (needs === 'pool') {
    const plans = await api('/api/schedules', undefined, quick).catch(() => null);      // The page itself says what is wrong.
    if (plans && !plans.pools?.length) return lead('#pool-name', t('alltools.first.pool'));
  }
  const find = () => entry.name ? toolControl(entry.name, entry.selector) : entry.target;
  if (needs === 'servers' || needs === 'state') {
    const open = await api('/api/unblock', {action: 'state'}, quick).catch(() => null);
    if (needs === 'servers' && open && !(open.nodes?.length > 1)) return lead('#ob-text', t('alltools.first.servers'));
    // The same button disconnects then.
    if (needs === 'state' && open?.session?.running) return {find, hint: t('alltools.computer.then')};
  }
  const target = find(), words = target.textContent.trim();
  const own = !target.closest('[data-tool-for]') && {list: {sources: t('sources.use'), page: t('shell.scan'), button: t('shell.find')},
    alerts: {}, n8n: {}}[entry.name];
  // One of several answers counts only after the button of its form.
  const save = target.matches('[type="radio"], [type="checkbox"]') && target.form?.querySelector('[type="submit"]');
  if (save) return {find, hint: t('alltools.choose', {choice: (target.labels[0].querySelector('b') || target.labels[0]).firstChild.textContent.trim(), button: save.textContent.trim()})};
  return {find, hint: own ? t(`alltools.${entry.name}.then`, own)
    // The button of a tab is pressed for the person, so nobody has to be told.
    : target.matches('button:not([data-gw-tab])') && words && words.length < 40 ? t('alltools.press', {button: words}) : entry.line || ''};
}

async function openTool(entry) {
  if (entry.open) return entry.open();
  const from = currentTab, press = ++toolPress;
  if (from === 'tools') toolLeft = {name: entry.name, title: entry.title, y: window.scrollY};
  const place = await toolPlace(entry);
  if (press !== toolPress || currentTab !== from) return;      // The person has gone elsewhere in the meantime.
  const target = place.find(), tab = toolPage(target);
  // The simple view borrows the advanced one for a tool that lives there, and gets its own look back afterwards.
  document.dispatchEvent(new CustomEvent('pwb:tool', {detail: {tab, target, borrow: true}, cancelable: true}));
  if (currentTab !== tab) showTab(tab);
  leaveTool();
  toolVisit = {...place, tab, entry, folds: []};
  drawToolReturn();
  arriveAtTool(toolVisit, performance.now() + 6000);
}

// Pages fill themselves after they were opened: a control may come later, or once more.
function arriveAtTool(visit, until, seen) {
  if (toolVisit !== visit || visit.taken) return;
  const target = visit.find(), later = wait => performance.now() < until && setTimeout(arriveAtTool, wait, visit, until, seen);
  if (!target) return;
  // The panels of the Internet page open by themselves and show their own title.
  const panel = target.closest('dialog'), opened = Boolean(panel?.open), ready = !target.disabled;
  // Looking again: the place stays in sight while the page above it still grows.
  if (seen && seen.target === target && seen.ready === ready && seen.opened === opened) {
    const {top, bottom} = seen.place.getBoundingClientRect();
    if (!opened && (top < 0 || Math.min(bottom, top + 90) > window.innerHeight - 90)) seen.place.scrollIntoView({block: seen.block, behavior: 'instant'});
    // The first drawing of a page can take the focus away again.
    if (document.activeElement === document.body) seen.place.focus({preventScroll: true});
    return later(450);
  }
  if (!opened) {
    for (let fold = target.closest('details:not([open])'); fold; fold = fold.parentElement.closest('details:not([open])')) visit.folds.push(fold);
    revealToolTarget(target);
  }
  if (!target.checkVisibility()) {
    // The way back is there even when the place itself does not come.
    if (opened) drawToolReturn(panel);
    return opened && target.matches('summary') ? undefined : later(100);
  }
  if (!seen && target.matches('[data-gw-tab]')) target.click();
  const place = target.disabled ? target.closest('.card, section') : target;
  if (!place.matches('button, input, select, textarea, a[href], summary, [tabindex]')) place.tabIndex = -1;
  drawToolReturn(panel);
  const block = place.offsetHeight > window.innerHeight / 2 ? 'start' : 'center';
  for (const old of document.querySelectorAll('.tool-here')) old.classList.remove('tool-here');
  place.classList.add('tool-here');
  place.focus({preventScroll: true});
  place.scrollIntoView({block, behavior: 'instant'});
  seen = {target, place, ready, opened, block};
  later(450);
}

// A panel lies above the page, so the way back stands in it as long as it is open.
function drawToolReturn(panel) {
  const bar = $('tool-return'), head = panel?.open && panel.querySelector('.ob-bar, .shell-sheet-head');
  if (head) {
    if (head.nextElementSibling !== bar) head.after(bar);
    bar.style.top = head.offsetHeight + 8 + 'px';      // Below the head of the panel, however many lines its title has.
  } else if (bar.parentElement.tagName !== 'MAIN' && !bar.closest('dialog[open]')) {
    document.querySelector('main > header').after(bar);
    bar.style.top = '';
  }
  bar.hidden = !toolVisit;
  if (!toolVisit) return;
  $('tool-return-name').textContent = toolVisit.entry.title;
  $('tool-return-hint').textContent = toolVisit.hint;
}

// What the bar told to press goes away with its panel.
document.addEventListener('close', event => {
  // Whoever is quick closes the panel before the bar has moved into it.
  if (!event.target.contains($('tool-return')) && !event.target.contains(toolVisit?.find() || null)) return;
  if (toolVisit) toolVisit.hint = '';
  drawToolReturn();
}, true);

function leaveTool() {
  // What was unfolded for the visit is folded again: the simple pages stay short.
  for (const fold of toolVisit?.folds || []) fold.open = false;
  toolVisit = null;
  document.querySelector('.tool-here')?.classList.remove('tool-here');
  drawToolReturn();
}

// As soon as the person does something there, the page is theirs.
for (const name of ['pointerdown', 'wheel', 'keydown']) {
  document.addEventListener(name, () => { if (toolVisit) toolVisit.taken = true; }, {capture: true, passive: true});
}
// The gateway was switched on as the bar had asked: go on to the place itself.
document.addEventListener('pwb:state', () => {
  // A tile whose control has come or gone in the meantime.
  if (currentTab === 'tools' && !$('tools-query').value && toolTiles().map(tile => tile.name).join() !== toolsShown) drawTools();
  if (toolVisit?.waits && currentTab === toolVisit.tab && state.gateway?.address) openTool(toolVisit.entry);
});

// ---- The page ----

function toolButton(entry, kind = 'tool-tile') {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = kind;
  button.dataset.tool = entry.name || '';
  if (entry.name) {
    const icon = document.createElement('span');
    icon.className = 'shell-tile';
    icon.dataset.tone = entry.tone;
    icon.innerHTML = pwIcon(entry.icon, 24);
    button.append(icon);
  }
  const text = document.createElement('span'), title = document.createElement('b'), line = document.createElement('small');
  text.className = 'tool-tile-text';
  title.textContent = entry.title;
  line.textContent = entry.line ?? entry.page;
  text.append(title, line);
  button.append(text);
  button.onclick = () => openTool(entry);
  return button;
}

function toolGroup(title, entries, id = '', level = 'h2') {
  const section = document.createElement('section'), heading = document.createElement(level), grid = document.createElement('div');
  section.className = 'tools-group';
  if (id) section.id = id;
  heading.textContent = title;
  heading.tabIndex = -1;
  grid.className = 'tools-grid';
  grid.append(...entries.map(entry => toolButton(entry)));
  section.append(heading, grid);
  return section;
}

// One border around everything that asks for knowledge of networks or programs.
function toolExperts(groups) {
  const box = toolGroup(t('alltools.g.expert'), [], 'tools-group-expert'), line = document.createElement('p');
  box.classList.add('tools-experts');
  line.textContent = t('alltools.expert.line');
  box.lastElementChild.replaceWith(line, ...groups.map(([name, list]) => toolGroup(t('alltools.g.' + name), list, 'tools-group-' + name, 'h3')));
  return box;
}

function drawTools() {
  const field = $('tools-query'), text = field.value.trim(), tiles = toolTiles();
  const groups = Object.keys(TOOL_TILES).map(name => [name, tiles.filter(tile => tile.group === name)]).filter(([, list]) => list.length);
  toolsShown = tiles.map(tile => tile.name).join();
  $('tools-clear').hidden = !field.value;
  $('tools-jump').hidden = Boolean(text);
  let note = '';
  if (!text) {
    const plain = groups.filter(([name]) => !TOOL_EXPERT.includes(name)), expert = groups.filter(([name]) => TOOL_EXPERT.includes(name));
    $('tools-groups').replaceChildren(...plain.map(([name, list]) => toolGroup(t('alltools.g.' + name), list, 'tools-group-' + name)), ...(expert.length ? [toolExperts(expert)] : []));
    $('tools-jump').replaceChildren(...[...plain, ...(expert.length ? [['expert']] : [])].map(([name]) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = t('alltools.g.' + name);
      button.onclick = () => {
        const heading = $('tools-group-' + name).querySelector('h2');
        heading.focus({preventScroll: true});
        heading.scrollIntoView({block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth'});
      };
      return button;
    }));
  } else {
    const {exact, entries} = matchTools(findToolDestinations(), text);
    const found = entries.filter(entry => entry.name), seen = new Set();
    const others = entries.filter(({name, guide, tab, title}) => !name && !guide && tab !== 'tools' && !seen.has(tab + title) && seen.add(tab + title)).slice(0, 12);
    const parts = [];
    if (found.length) parts.push(toolGroup(t(exact ? 'alltools.found' : 'alltools.near'), found));
    if (others.length) parts.push(toolGroup(t('alltools.places'), others));
    if (!parts.length) note = t('alltools.none');
    $('tools-groups').replaceChildren(...parts);
  }
  $('tools-none').textContent = note;
}

// Two more things to try under each simple page.
function drawTryMore() {
  const tiles = toolTiles();
  for (const box of document.querySelectorAll('[data-try]')) {
    const chosen = box.dataset.try.split(' ').map(name => tiles.find(tile => tile.name === name)).filter(Boolean).slice(0, 2);
    box.hidden = !chosen.length;
    const title = document.createElement('span');
    title.className = 'try-more-title';
    title.textContent = t('alltools.try');
    box.replaceChildren(title, ...chosen.map(tile => toolButton(tile, 'try-more-tile')));
  }
}

async function readToolFacts() {
  const before = JSON.stringify(toolFacts);
  const [open, desktop, tray] = await Promise.all([
    document.querySelector('.nav[data-tab="unblock"]:not([data-unavailable])') ? api('/api/unblock', {action: 'state'}).catch(() => null) : null,
    api('/api/desktop', undefined, {timeoutMs: 8000}).catch(() => null),
    api('/api/tray-settings', {action: 'status'}, {timeoutMs: 8000}).catch(() => null)]);
  toolFacts.device = open?.capabilities?.device === true && 'device' in (open.options || {});
  toolFacts.autostart = desktop?.autostart?.supported === true;
  toolFacts.ads = Boolean(open?.saved?.rules);
  toolFacts.game = Boolean(open?.game);
  toolFacts.tray = tray?.supported === true;      // On macOS the item in the menu bar is always there.
  if (JSON.stringify(toolFacts) !== before && currentTab === 'tools') drawTools();
}

let toolFactsAsked = null;
/** Asked once: by the page with all tools or by the finder, whichever is opened first. */
function askToolFacts() {
  return toolFactsAsked ??= readToolFacts();
}
document.addEventListener('pwb:tab', () => {
  if (toolVisit && currentTab !== toolVisit.tab) leaveTool();
  if (currentTab !== 'tools') return;
  askToolFacts();
  drawTools();
  const from = toolLeft;
  toolLeft = null;
  // After the page itself has moved to its top.
  if (from) setTimeout(() => {
    if (currentTab !== 'tools') return;
    window.scrollTo({top: from.y, behavior: 'instant'});
    [...$('tools-groups').querySelectorAll('button')].find(button => button.dataset.tool === (from.name || '') &&
      button.querySelector('b').textContent === from.title)?.focus({preventScroll: true});
  });
});
for (const name of ['pwb:language', 'pwb:mode']) {
  document.addEventListener(name, () => {
    drawTryMore();
    if (currentTab === 'tools') drawTools();
    if (toolVisit && name === 'pwb:language') leaveTool();
  });
}
document.addEventListener('DOMContentLoaded', drawTryMore, {once: true});

if ($('page-tools')) {
  $('tool-return-back').onclick = () => {
    $('tool-return').closest('dialog')?.close();
    showTab('tools');
  };
  $('tool-return-close').onclick = () => {
    const target = toolVisit?.find();
    if (toolVisit) toolVisit.folds = [];
    leaveTool();
    target?.focus({preventScroll: true});
  };
  $('tools-query').addEventListener('input', drawTools);
  $('tools-query').addEventListener('keydown', event => {
    if (event.isComposing) return;
    if (event.key === 'Escape' && $('tools-query').value) {
      event.preventDefault();
      $('tools-clear').click();
    }
    if (event.key === 'Enter' && $('tools-query').value.trim()) $('tools-groups').querySelector('button')?.click();
  });
  $('tools-clear').onclick = () => {
    $('tools-query').value = '';
    drawTools();
    $('tools-query').focus();
  };
}
