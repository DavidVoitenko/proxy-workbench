// The page "Protection" of the Internet tab: how much one stranger may learn. unblock.js brings its
// state and its commands, this file draws the choice, the pair and the way through the servers.

const SHIELD_LEVELS = ['one', 'two', 'tor'];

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
  const spheres = stops.map(code => {
    const sphere = document.createElement('span');
    sphere.className = 'ob-sphere';
    if (code) sphere.append(drawFlag(code));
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
    const found = shield()?.now === 'two' ? shield().pair : null;
    return found && country(found.entry) && country(found.exit) ? found : null;
  };
  const lacking = () => level() !== 'one' && ['no_pair', 'no_first_server', 'second_server_seen', 'address_unknown', 'tor_missing', 'tor_failed', 'tor_bootstrap_timeout']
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
      // Two servers of strangers need the same yes as one.
      if (next === 'two' && !options().allow_public && (shield().own || 0) < 2) return strangers();
      if (running() || busy()) return search();
    });
  }
  const another = () => work('guard', () => act('shield.other').then(async reply => {
    open('');
    try { await reply.done; } catch (error) {
      if (error?.code !== 'no_pair') throw error;
      notice('guard', {key: 'shield.noneLeft'});
    }
  }));
  function change(values) {
    return work('guard', () => act('save_options', values)).then(() => { if (running() && level() === 'two') return search(); });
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
      write(el('level-text'), proving ? label('shield.proving') : on && now === 'chain' ? label('shield.now.chain') : less ? label('shield.less.' + now) : found ? label('shield.route', {entry: name(country(found.entry)), exit: name(country(found.exit))}) :
        label((on && now ? 'shield.now.' : 'shield.line.') + (on && now ? now : level())));
    }
    el('route').hidden = !found;
    line.classList.toggle('ob-glass', Boolean(found));
    if (found) drawShieldRoute(el('route'), [country(found.entry), country(found.exit)]);
    // One server is never taken in silence. Whoever always hides his address is not even asked.
    el('level-one').hidden = !lacking() || searching || on || options().hide_address === true;
    const why = level() === 'two' && state()?.auto?.code === 'public_nodes_need_consent' ? 'shield.consent' : !lacking() ? '' : level() === 'tor' ? 'shield.noTor' :
      // Inside a card for the whole computer a search would go into the closed connection itself. The service knows that.
      running() ? shield().walled === true ? 'shield.closedWhole' : 'shield.closed' : options().hide_address === true ? 'shield.noneKept' : 'shield.none';
    return {routed: Boolean(found), note: problem && why ? label(why) : '', stuck: why === 'shield.closedWhole',
      proving, told: found?.met === true ? label('shield.met') : ''};
  }

  function fill(select, chosen, taken, behind = false) {
    const rows = (places || []).filter(row => row.country !== taken && (!behind || row.behind > 0)).map(row => [row.country, name(row.country)]);
    if (chosen && !rows.some(row => row[0] === chosen)) rows.push([chosen, name(chosen)]);
    rows.sort((a, b) => a[1].localeCompare(b[1], lang));
    const signature = JSON.stringify([lang, rows]);
    if (select.dataset.signature !== signature) {
      select.dataset.signature = signature;
      select.replaceChildren(new Option(label('shield.any'), ''), ...rows.map(([code, text]) => new Option(text, code)));
    }
    if (document.activeElement !== select) select.value = chosen || '';
  }
  function render() {
    for (const part of ['guard-levels', 'guard-route']) el(part).hidden = !known();       // An older service has no levels.
    if (!known()) return;
    const chosen = wanted || level(), found = pair(), now = shield();
    for (const item of SHIELD_LEVELS) {
      const card = el('guard-' + item);
      card.setAttribute('aria-checked', String(item === chosen));
      card.tabIndex = item === chosen ? 0 : -1;
    }
    el('guard-tor').disabled = now.tor !== true && chosen !== 'tor';
    write(el('guard-tor-text'), label(now.tor === true ? 'shield.tor.text' : 'shield.tor.missing'));
    el('guard-tor-open').hidden = now.tor === true;
    drawShieldRoute(el('guard-route'), found && chosen === 'two' ? [country(found.entry), country(found.exit)] : chosen === 'one' ? [''] : chosen === 'two' ? ['', ''] : ['', '', '']);
    el('guard-pair').hidden = chosen !== 'two';
    el('guard-now').hidden = !found;
    if (found) {
      write(el('guard-now-text'), label('shield.route', {entry: name(country(found.entry)), exit: name(country(found.exit))}));
      write(el('guard-spare'), [found.entry.own ? label('shield.ownIsFirst') : found.exit.own ? label('shield.ownIsLast') : '',
        found.met === true ? label('shield.met') : '', label(now.spare > 0 ? 'shield.spare' : 'shield.noSpare', {count: now.spare})].filter(Boolean).join(' '));
    }
    fill(el('guard-entry'), now.entry_country, options().country);
    fill(el('guard-exit'), options().country, now.entry_country, true);
    el('guard-own').hidden = !(now.own > 0);
    el('guard-own-note').hidden = !(now.own > 0) || now.own_place === 'exit';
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
  el('guard-entry').addEventListener('change', event => change({entry_country: event.target.value}));
  el('guard-exit').addEventListener('change', event => change({country: event.target.value}));
  el('guard-own-place').addEventListener('change', event => change({own_place: event.target.value}));
  el('level-one').addEventListener('click', () => work('main', () => act('save_options', {shield: 'one'})).then(() => search()));
  /** A single server is no answer at this level. The page with the choice says so, where the choice can be changed. */
  const refuse = () => { open('guard'); notice('guard', {key: 'err.shieldOn', tone: 'bad'}); };
  return {home, render, load, level, refuse, another, paired: () => Boolean(pair())};
}
