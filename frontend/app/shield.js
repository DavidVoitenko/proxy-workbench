// The page "Protection" of the Internet tab: how much one stranger may learn. unblock.js brings its
// state and its commands, this file draws the choice, the pair and the way through the servers.

const SHIELD_LEVELS = ['one', 'sealed', 'two', 'tor'];

/** The way from this computer to a site: one glass sphere for each server, with a flag where the country is measured. */
function drawShieldRoute(box, stops) {
  const signature = JSON.stringify(stops);
  if (box.dataset.route === signature) return;
  box.dataset.route = signature;
  const end = path => {
    const icon = flagShape('svg', {viewBox: '0 0 24 24', class: 'ob-route-end'});
    icon.append(flagShape('path', {d: path}));
    return icon;
  };
  const spheres = stops.map(stop => {
    const code = typeof stop === 'string' ? stop : stop?.code || '';
    const isWarp = typeof stop === 'object' && stop?.warp === true;
    const sphere = document.createElement('span');
    sphere.className = 'ob-sphere' + (isWarp ? ' ob-sphere-warp' : '');
    if (code) sphere.append(drawFlag(code));
    else if (isWarp) {
      const icon = flagShape('svg', {viewBox: '0 0 24 24', class: 'ob-sphere-cloud', 'aria-hidden': 'true'});
      icon.append(flagShape('path', {d: 'M7 18h10a4 4 0 0 0 .5-7.97A5.5 5.5 0 0 0 6.8 9.2 3.5 3.5 0 0 0 7 18z'}));
      sphere.append(icon);
    }
    return sphere;
  });
  const line = document.createElement('span');
  line.className = 'ob-route-line';
  line.append(document.createElement('i'));
  box.replaceChildren(line, end('M4 5h16v11H4zM2 19.5h20'), ...spheres,
    end('M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3a13 13 0 0 1 0 18M12 3a13 13 0 0 0 0 18'));
}

function createShieldPage({el, label, state, options, act, work, notice, strangers, search, running, busy, open}) {
  const shield = () => state()?.shield || null;
  const known = () => Boolean(shield());
  const level = () => SHIELD_LEVELS.includes(shield()?.level) ? shield().level : 'one';
  const name = code => new Intl.DisplayNames([lang], {type: 'region'}).of(code);
  const country = side => /^[A-Z]{2}$/.test(side?.country || '') ? side.country : '';
  const write = (item, text) => { if (item.textContent !== text) item.textContent = text; };
  /** The pair in use. Both countries are measured, or the service does not call it a pair. */
  const pair = () => {
    const now = shield()?.now;
    const found = now === 'two' || now === 'sealed' ? shield().pair : null;
    return found && country(found.entry) && country(found.exit) ? found : null;
  };
  const lacking = () => level() !== 'one' && ['no_pair', 'no_first_server', 'second_server_seen', 'address_unknown', 'tor_missing', 'tor_failed', 'tor_bootstrap_timeout',
    'terms_required', 'warp_no_endpoint', 'warp_unreachable', 'warp_unavailable', 'warp_rejected', 'warp_rate_limited']
    .includes(state()?.auto?.code) && !state()?.auto?.running;
  /** This level turns "stay offline" on by itself, so a closed connection always needs its way out in sight. */
  const closed = () => running() && state()?.session?.phase === 'blocked';
  let places = null, wanted = null;

  /** The choice is saved first, so nothing can start with less than it in between. */
  function choose(next) {
    if (next === level() && (!running() || shield().now === next)) return;
    return work('guard', async () => {
      wanted = next;
      try { await act('save_options', {shield: next}); } finally { wanted = null; }
    }).then(() => {
      if (level() !== next) return;
      if (next === 'sealed') {
        // Cloudflare terms must be accepted on the WARP page first, never ticked by itself.
        if (options().use_warp !== true) return open('warp');
        if (!options().allow_public && (shield().own || 0) < 1) return strangers();
        if (running() || busy()) return search();
        return;
      }
      // Two servers of strangers need the same yes as one.
      if (next === 'two' && !options().allow_public && (shield().own || 0) < 2) return strangers();
      if (running() || busy()) return search();
    });
  }
  const another = () => work('guard', () => act('shield.other').then(async reply => {
    open('');
    try { await reply.done; } catch (error) {
      if (error?.code !== 'no_pair') throw error;
      notice('guard', {key: level() === 'sealed' ? 'seal.noneLeft' : 'shield.noneLeft'});
    }
  }));
  function change(values) {
    return work('guard', () => act('save_options', values)).then(() => { if (running() && ['two', 'sealed'].includes(level())) return search(); });
  }
  async function load() {
    if (places || !known()) return;
    places = [];
    try { places = (await act('shield.places')).places || []; } catch { places = null; }
    render();
  }

  /** The line under the round button. It says what is on now, and what was chosen when that is something else. */
  function home({on, searching, problem}) {
    const line = el('level'), found = on ? pair() : null, now = shield()?.now, proving = on && shield()?.proving === true;
    // A chain by hand is what the person has chosen, but at a stronger level it is not what that level promises.
    const less = on && now && now !== level() && (now !== 'chain' || level() !== 'one');
    // The usual protection needs no word. Another one, or less than was chosen, does.
    line.hidden = !known() || searching || !less && !proving && level() === 'one' && now !== 'chain';
    if (known()) {
      line.classList.toggle('ob-open', Boolean(less));
      const text = proving ? label(level() === 'sealed' ? 'seal.proving' : 'shield.proving')
        : on && now === 'chain' ? label('shield.now.chain')
        : less ? label(level() === 'sealed' ? 'seal.less' : now === 'sealed' ? 'seal.now' : 'shield.less.' + now)
        : found ? label(now === 'sealed' ? 'seal.route' : 'shield.route', {entry: name(country(found.entry)), exit: name(country(found.exit))})
        : on && now === 'sealed' ? label('seal.now')
        : !(on && now) && level() === 'sealed' ? label('seal.line')
        : label((on && now ? 'shield.now.' : 'shield.line.') + (on && now ? now : level()));
      write(el('level-text'), text);
    }
    el('route').hidden = !found;
    line.classList.toggle('ob-glass', Boolean(found));
    if (found) drawShieldRoute(el('route'), now === 'sealed' ? [country(found.entry), {code: country(found.exit), warp: true}] : [country(found.entry), country(found.exit)]);
    // One server is never taken in silence. Whoever always hides his address is not even asked.
    const code = state()?.auto?.code;
    el('level-one').hidden = !lacking() || searching || on || options().hide_address === true || code === 'terms_required';
    const why = level() === 'sealed' && code === 'terms_required' ? 'seal.needTerms'
      : level() === 'sealed' && code === 'public_nodes_need_consent' ? 'seal.consent'
      : level() === 'two' && code === 'public_nodes_need_consent' ? 'shield.consent'
      : !lacking() ? ''
      : level() === 'tor' ? 'shield.noTor'
      : level() === 'sealed' ? (running() ? shield().walled === true ? 'seal.closedWhole' : 'seal.closed' : options().hide_address === true ? 'seal.noneKept' : 'seal.none')
      // Inside a card for the whole computer a search would go into the closed connection itself. The service knows that.
      : running() ? shield().walled === true ? 'shield.closedWhole' : 'shield.closed' : options().hide_address === true ? 'shield.noneKept' : 'shield.none';
    return {routed: Boolean(found), note: problem && why ? label(why) : '', stuck: why === 'shield.closedWhole' || why === 'seal.closedWhole',
      proving, told: found?.met === true && now !== 'sealed' ? label('shield.met') : ''};
  }

  function fill(select, chosen, taken, behind = false) {
    const rows = (places || []).filter(row => row.country !== taken && (!behind || row.behind > 0)).map(row => [row.country, name(row.country)]);
    if (chosen && !rows.some(row => row[0] === chosen)) rows.push([chosen, name(chosen)]);
    rows.sort((a, b) => a[1].localeCompare(b[1], lang));
    const signature = JSON.stringify([wordsNow(), rows]);
    if (select.dataset.signature !== signature) {
      select.dataset.signature = signature;
      select.replaceChildren(new Option(label('shield.any'), ''), ...rows.map(([code, text]) => new Option(text, code)));
    }
    if (document.activeElement !== select) select.value = chosen || '';
  }
  function render() {
    for (const part of ['guard-levels', 'guard-route']) el(part).hidden = !known();       // An older service has no levels.
    if (!known()) return;
    const chosen = wanted || level(), found = pair(), now = shield(), warpState = now.warp || {};
    for (const item of SHIELD_LEVELS) {
      const card = el('guard-' + item);
      card.setAttribute('aria-checked', String(item === chosen));
      card.tabIndex = item === chosen ? 0 : -1;
    }
    el('guard-tor').disabled = now.tor !== true && chosen !== 'tor';
    write(el('guard-tor-text'), label(now.tor === true ? 'shield.tor.text' : 'shield.tor.missing'));
    el('guard-tor-open').hidden = now.tor === true;
    drawShieldRoute(el('guard-route'), found && chosen === 'two' ? [country(found.entry), country(found.exit)]
      : found && chosen === 'sealed' ? [country(found.entry), {code: country(found.exit), warp: true}]
      : chosen === 'one' ? [''] : chosen === 'sealed' ? ['', {code: '', warp: true}] : chosen === 'two' ? ['', ''] : ['', '', '']);
    el('guard-seal').hidden = chosen !== 'sealed';
    el('guard-seal-terms').hidden = chosen !== 'sealed' || options().use_warp === true;
    el('guard-seal-direct').hidden = chosen !== 'sealed' || warpState.direct !== true;
    el('guard-pair').hidden = chosen !== 'two' && chosen !== 'sealed';
    write(el('guard-other'), label(chosen === 'sealed' ? 'seal.other' : 'shield.other'));
    el('guard-now').hidden = !found;
    if (found) {
      const isSealed = now.now === 'sealed';
      write(el('guard-now-text'), label(isSealed ? 'seal.route' : 'shield.route', {entry: name(country(found.entry)), exit: name(country(found.exit))}));
      write(el('guard-spare'), [found.entry.own ? label('shield.ownIsFirst') : !isSealed && found.exit.own ? label('shield.ownIsLast') : '',
        !isSealed && found.met === true ? label('shield.met') : '',
        label(now.spare > 0 ? (isSealed ? 'seal.spare' : 'shield.spare') : (isSealed ? 'seal.noSpare' : 'shield.noSpare'), {count: now.spare})].filter(Boolean).join(' '));
    }
    fill(el('guard-entry'), now.entry_country, chosen === 'sealed' ? '' : options().country);
    fill(el('guard-exit'), options().country, chosen === 'sealed' ? '' : now.entry_country, chosen !== 'sealed');
    el('guard-own').hidden = chosen === 'sealed' || !(now.own > 0);
    el('guard-own-note').hidden = chosen === 'sealed' || !(now.own > 0) || now.own_place === 'exit';
    if (document.activeElement !== el('guard-own-place')) el('guard-own-place').value = now.own_place || '';
  }

  const group = el('guard-levels');
  group.addEventListener('click', event => {
    const card = event.target.closest('[role="radio"]');
    if (card && !card.disabled) choose(card.dataset.level);
  });
  group.addEventListener('keydown', event => {
    const step = {ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1}[event.key];
    if (!step) return;
    event.preventDefault();
    // The arrows only move the focus: a choice begins a search, so it takes a press of its own.
    const cards = [...group.querySelectorAll('[role="radio"]:not(:disabled)')], at = cards.indexOf(document.activeElement);
    cards[(at + step + cards.length) % cards.length].focus();
  });
  el('guard-other').addEventListener('click', another);
  el('guard-seal-rereg').addEventListener('click', () => work('guard', async () => {
    const reply = await act('warp.reregister', {accept_terms: true});
    if (reply?.done) await reply.done;
    notice('guard', {key: 'seal.reregistered', tone: 'good'});
  }));
  el('guard-entry').addEventListener('change', event => change({entry_country: event.target.value}));
  el('guard-exit').addEventListener('change', event => change({country: event.target.value}));
  el('guard-own-place').addEventListener('change', event => change({own_place: event.target.value}));
  el('level-one').addEventListener('click', () => work('main', () => act('save_options', {shield: 'one'})).then(() => search()));
  /** A single server is no answer at this level. The page with the choice says so, where the choice can be changed. */
  const refuse = () => { open('guard'); notice('guard', {key: 'err.shieldOn', tone: 'bad'}); };
  return {home, render, load, level, refuse, another, paired: () => Boolean(pair())};
}
