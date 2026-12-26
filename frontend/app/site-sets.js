// Only the names below are supplied by the app. The service still gets ordinary site rules.
const siteSets = [
  {id: 'video', only: true, vpn: ['youtube.com', 'youtu.be', 'googlevideo.com', 'ytimg.com', 'vimeo.com']},
  {id: 'social', only: true, vpn: ['instagram.com', 'cdninstagram.com', 'facebook.com', 'fbcdn.net', 'reddit.com', 'redd.it']},
  {id: 'ai', only: true, vpn: ['chatgpt.com', 'openai.com', 'oaistatic.com', 'claude.ai', 'gemini.google.com']},
  {id: 'work', only: true, vpn: ['slack.com', 'zoom.us', 'teams.microsoft.com', 'meet.google.com']},
  {id: 'games', vpn: ['store.steampowered.com', 'store.epicgames.com'],
    direct: ['steamcontent.com', 'download.epicgames.com', 'download2.epicgames.com', 'download3.epicgames.com', 'download4.epicgames.com']},
  {id: 'refuse', direct: ['soundcloud.com', 'sndcdn.com', 'imgur.com']}
];

function siteSetPlan(base, ids) {
  const chosen = siteSets.filter(item => ids.includes(item.id));
  if (!chosen.length) return base;
  const domains = [...base.domains], direct_domains = [...base.direct_domains];
  // A suffix includes its children. Never add a broader, conflicting rule over a personal one.
  const own = [...domains, ...direct_domains].map(name => name.toLowerCase().replace(/\.$/, ''));
  const matches = (name, other) => name === other || name.endsWith('.' + other);
  const free = name => !own.some(other => matches(name, other) || matches(other, name));
  for (const item of chosen) {
    domains.push(...(item.vpn || []).filter(free));
    direct_domains.push(...(item.direct || []).filter(free));
  }
  // Preserve the precedence of the person's two lists when they already set the default.
  const mode = base.mode !== 'all' ? base.mode : chosen.some(item => item.only) ? 'blocked' : 'except';
  return {mode, domains, direct_domains};
}

// Remember only the switches and the boundary of each list, never the user's site names.
// If another window changed the rules, keep every site as a personal rule.
const SITE_SETS_KEY = 'proxy-workbench-site-sets-v1';
function personalSites(saved) {
  const base = {mode: saved.mode, domains: saved.domains, direct_domains: saved.direct_domains};
  try {
    const raw = localStorage.getItem(SITE_SETS_KEY);
    if (raw && raw.length <= 512) {
      const {ids, mode, vpn, direct} = JSON.parse(raw);
      if (Array.isArray(ids) && ids.length && ids.length <= siteSets.length &&
          ids.every(id => siteSets.some(item => item.id === id)) && ['all', 'blocked', 'except'].includes(mode) &&
          Number.isInteger(vpn) && vpn >= 0 && vpn <= base.domains.length &&
          Number.isInteger(direct) && direct >= 0 && direct <= base.direct_domains.length) {
        const personal = {mode, domains: base.domains.slice(0, vpn), direct_domains: base.direct_domains.slice(0, direct)};
        if (JSON.stringify(siteSetPlan(personal, ids)) === JSON.stringify(base)) return {base: personal, ids};
      }
    }
  } catch { /* Private browsing or a damaged preference. */ }
  return {base, ids: []};
}

function rememberSiteSets(base, ids) {
  try {
    if (!ids.length) localStorage.removeItem(SITE_SETS_KEY);
    else localStorage.setItem(SITE_SETS_KEY, JSON.stringify({ids, mode: base.mode,
      vpn: base.domains.length, direct: base.direct_domains.length}));
    return true;
  } catch { return false; }
}

function createSiteSets({el, node, write, siteName, mode, protectedRoute}) {
  const text = (key, values) => uiLabel('siteSets.' + key, values);
  const checks = siteSets.map(item => {
    const row = node('label'), check = node('input'), copy = node('span');
    check.type = 'checkbox';
    check.value = item.id;
    row.append(check, copy);
    el('set-list').append(row);
    return {check, copy, item};
  });
  const selected = () => checks.filter(row => row.check.checked).map(row => row.item.id);
  let prior, language;
  function load(saved) {
    const previousIds = prior?.ids;
    prior = personalSites(saved);
    const {base, ids} = prior;
    el('routes-form').elements['ob-mode'].value = base.mode;
    el('domains').value = base.domains.join('\n');
    el('direct').value = base.direct_domains.join('\n');
    for (const {check} of checks) check.checked = ids.includes(check.value);
    if (ids.length && !previousIds?.length) el('sets').open = true;
    el('set-agree').checked = false;
  }
  function read() {
    const ids = selected(), base = {mode: mode()};
    for (const [field, box] of [['domains', 'domains'], ['direct_domains', 'direct']]) {
      const value = el(box).value;
      // Leave untouched entries (including older network rules) byte for byte as saved.
      if (prior && value === prior.base[field].join('\n')) {
        base[field] = prior.base[field];
        continue;
      }
      if (value.length > 256 * 1024) return {box, wrong: value.slice(0, 80)};
      const lines = value.split(/[\s,;]+/).filter(Boolean);
      // Editing a neighbour must not strip an existing network prefix or broaden a www rule.
      const saved = new Set(prior?.base[field]);
      const names = lines.map(line => saved.has(line) ? line : siteName(line).replace(/^www\./, ''));
      const bad = names.indexOf('');
      if (bad >= 0) return {box, wrong: lines[bad].slice(0, 80)};
      base[field] = [...new Set(names)];
    }
    return {base, ids, plan: siteSetPlan(base, ids)};
  }
  function show() {
    const ids = selected(), locked = protectedRoute();
    for (const {check, item, copy} of checks) {
      check.disabled = locked && !check.checked;
      if (lang === language) continue;
      copy.replaceChildren(node('b', '', text(item.id)));
      if (item.vpn) copy.append(node('small', '', text('vpn', {sites: item.vpn.join(', ')})));
      if (item.direct) copy.append(node('small', '', text('direct', {sites: item.direct.join(', ')})));
      if (item.only) copy.append(node('small', '', text('only')));
    }
    language = lang;
    el('domains-box').hidden = !ids.length && mode() !== 'blocked';
    el('direct-box').hidden = !ids.length && mode() !== 'except';
    const {plan} = read();
    el('set-plan').hidden = !ids.length || !plan;
    if (ids.length && plan) {
      write(el('set-rest'), text(plan.mode === 'blocked' ? 'restDirect' : 'restVpn'));
      for (const [key, names] of [['vpn', plan.domains], ['direct', plan.direct_domains]]) {
        el('set-' + key).hidden = !names.length;
        write(el('set-' + key), text(key, {sites: names.join(', ')}));
      }
    }
    el('set-warning').hidden = !locked || !(ids.length || el('sets').open);
    write(el('set-warning'), locked ? text('locked') : '');
    const bypass = Boolean(plan) && (plan.mode === 'blocked' || (plan.mode === 'except' && plan.direct_domains.length > 0));
    const unchanged = prior?.ids.length > 0 && JSON.stringify(plan) === JSON.stringify(siteSetPlan(prior.base, prior.ids));
    el('set-approval').hidden = locked || !ids.length || !bypass || unchanged;
    if (locked || el('set-approval').hidden) el('set-agree').checked = false;
  }
  el('sets').addEventListener('toggle', show);
  function ready(ids) {
    if (ids.length && protectedRoute()) {
      show();
      el('sets').open = true;
      el('set-warning').scrollIntoView({block: 'center'});
      return false;
    }
    if (!el('set-approval').hidden && !el('set-agree').checked) {
      el('set-agree').focus();
      write(el('set-warning'), text('confirm'));
      el('set-warning').hidden = false;
      return false;
    }
    return true;
  }
  return {load, read, show, ready};
}
