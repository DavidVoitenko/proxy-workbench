// A TV or a console goes online through this computer. `kit` is described in `unblock.js`, where the cards are made.
{
  // Both parts belong among the ways for a television, and `home-devices.js` looks for them there.
  const find = id => document.getElementById('ob-' + id), screen = find('tv-screen'), other = find('tv-other');
  if (screen && other && find('tv-gateway')) {
    screen.before(find('tv-gateway'));
    other.after(find('tv-gateway-step'));
  }
}
function createHomeGateway(kit) {
  const {el, label, node, write, act, task, work, tools, list} = kit, printer = createHomePrinter(kit);
  const modes = [...document.querySelectorAll('[name="ob-homegw-mode"]')], picked = new Set();
  const WAITS = ['vpn_needed', 'protected', 'only_programs', 'home_closed', 'stranger_server', 'other_network', 'forwarding_on'], AGAIN = 5000;
  // Whoever comes back later sees at once that a device is connected, without looking for the way that was chosen then.
  kit.slot('home-gateway').append(el('homegw-now'));
  let now = null, found = [], issues = [], searched = false, chosen = false, after = '', drawn = '', asked = false, looking = false, next = 0;

  const mode = () => modes.find(item => item.checked)?.value || 'everything';
  const busy = () => kit.busy('homegw');
  const visible = () => el('tv-gateway-step').offsetParent !== null;
  const named = row => [row.address, row.label || (row.kind === 'screen' ? label('homegw.screen') : '')].filter(Boolean).join(' · ');
  const clearConsents = () => {
    el('homegw-ipv6').checked = false;
    el('homegw-agree').checked = false;
  };
  const guideHref = () => {
    const page = !now || now.everything || now.web ? 'tv-through-computer' : 'home-gateway';
    el('homegw-guide').href = 'https://proxyworkbench.com/start/' + page + (lang === 'ru' ? '.ru' : '') + '.html';
  };

  /** The first look at an open card also brings back what was chosen the last time. */
  async function look() {
    if (looking) return;
    asked = true;
    looking = true;
    try { now = await act('home_gateway.status'); } catch {
      asked = false;
      next = Date.now() + AGAIN;
      setTimeout(render, AGAIN);
    } finally {
      looking = false;
    }
    if (now && !chosen) {
      chosen = true;
      const last = now.saved || {}, possible = now.everything ? 'everything' : 'web';
      for (const item of modes) item.checked = item.value === (now[last.mode] ? last.mode : possible);
      for (const address of list(last.devices)) picked.add(address);
      found = [...picked].map(address => ({address}));
    }
    render();
  }

  function search() {
    return work('homegw', async () => {
      kit.notice('homegw', {key: 'homegw.finding'});
      const reply = await task('home_gateway.discover');
      const fresh = list(reply.devices), known = new Set(fresh.map(row => row.address));
      found = [...fresh, ...[...picked].filter(address => !known.has(address)).map(address => ({address}))];
      searched = true;
      issues = list(reply.issues);
      kit.notice('homegw', found.length ? null : {key: 'homegw.nobody'});
    });
  }
  function start() {
    return work('homegw', async () => {
      const typed = el('homegw-address').value.trim(), devices = [...picked, ...(typed ? [typed] : [])];
      if (!devices.length) return kit.notice('homegw', {key: 'homegw.nothing'});
      issues = [];
      after = '';
      const reply = await task('home_gateway.start', {devices, mode: mode(),
        ipv6_off: !el('homegw-ipv6-box').hidden && el('homegw-ipv6').checked,
        accept_strangers: !el('homegw-agree-box').hidden && el('homegw-agree').checked,
        ...(mode() === 'web' && el('homegw-server').value && {server: el('homegw-server').value})});
      issues = list(reply.issues);
      if (reply.started) {
        clearConsents();
        if (typed) {
          picked.add(typed);
          el('homegw-address').value = '';
          if (!found.some(row => row.address === typed)) found.push({address: typed});
        }
      }
      await look();
    });
  }
  function stop() {
    return work('homegw', async () => {
      const reply = await task('home_gateway.stop');
      after = reply?.passing ? 'homegw.afterPassing' : 'homegw.after';
      await look();
    });
  }

  function reason(row) {
    if (row.code === 'foreign_wifi') {
      return [label('homegw.issue.foreign_wifi'), ...list(row.reasons).map(code => label('handoff.why.' + code))].join(' ');
    }
    return label('homegw.issue.' + row.code, {ports: list(row.ports).join(', ')});
  }
  function drawFound() {
    const mark = JSON.stringify([found, [...picked], label('homegw.screen'), searched]);
    if (mark === drawn) return;
    drawn = mark;
    el('homegw-found').replaceChildren(...found.map(row => {
      const line = node('label'), box = document.createElement('input');
      box.type = 'checkbox';
      box.checked = picked.has(row.address);
      box.addEventListener('change', () => {
        picked[box.checked ? 'add' : 'delete'](row.address);
        clearConsents();
        drawn = JSON.stringify([found, [...picked], label('homegw.screen'), searched]);
      });
      const text = node('b', '', named(row));
      text.dir = 'auto';
      line.append(box, text);
      return line;
    }));
  }
  function drawServers() {
    const rows = list(now?.servers), select = el('homegw-server'), mark = JSON.stringify(rows);
    if (select.dataset.mark === mark) return;
    const before = select.value || now?.saved?.server;
    select.dataset.mark = mark;
    select.replaceChildren(...rows.map(row => new Option(row.name, row.id)));
    if (rows.some(row => row.id === before)) select.value = before;
  }
  function ago({seen: seconds, past}) {
    if (seconds == null) return label(past ? 'homegw.past' : 'homegw.notYet');
    const [unit, count] = seconds < 60 ? ['seconds', seconds] : seconds < 3600 ? ['minutes', Math.floor(seconds / 60)] : ['hours', Math.floor(seconds / 3600)];
    return label('homegw.seen.' + unit, {count});
  }

  function stateOf(rows) {
    const waits = now.reason || (now.open ? '' : 'vpn_needed');
    if (waits) return label('homegw.wait.' + (WAITS.includes(waits) ? waits : 'failed'));
    return rows.length < 2 ? ago(rows[0] || {}) : rows.map(row => kit.quoted(row.address) + ': ' + ago(row)).join('\n');
  }
  function render() {
    printer.render();
    const live = tools().home_gateway;
    if (live) now = {...now, ...live};
    else if (now?.on) {                         // It has ended without this page. The next look tells why.
      now = {...now, on: false};
      asked = false;
    }
    const state = now?.on ? stateOf(list(now.devices)) : '';
    el('homegw-now').hidden = !state || visible();
    if (state) write(el('homegw-now-state'), state);
    if (!visible()) {
      if (!now?.on) asked = false;
      return;
    }
    if (!asked && !looking && !live && Date.now() >= next) look();
    guideHref();
    if (!now) return;
    const on = now.on === true, able = now.everything || now.web, rows = list(now.devices), codes = issues.map(row => row.code);
    el('homegw-form').hidden = on || !able;
    el('homegw-on').hidden = !on;
    el('homegw-linux').hidden = able;
    el('homegw-after').hidden = on || !(after || now.reason);
    write(el('homegw-after'), label(after || 'homegw.after'));
    for (const item of modes) item.closest('label').hidden = !now[item.value];
    el('homegw-server-box').hidden = mode() !== 'web' || !list(now.servers).length;
    drawServers();
    drawFound();
    // A reason stays on the page until the next attempt, and the two that only the person can answer have a box of their own.
    const ended = !on && now.reason ? [{code: now.reason}] : [], rowsNow = issues.length ? issues : ended;
    el('homegw-issues').hidden = !rowsNow.length;
    const texts = [...new Set(rowsNow.map(reason))], why = el('homegw-why');
    if (why.dataset.mark !== JSON.stringify(texts)) {
      why.dataset.mark = JSON.stringify(texts);
      why.replaceChildren(...texts.map(text => node('p', '', text)));
    }
    el('homegw-ipv6-box').hidden = !codes.includes('ipv6_enabled');
    el('homegw-agree-box').hidden = !codes.includes('stranger_server');
    el('homegw-vpn').hidden = !codes.includes('vpn_needed');
    el('homegw-add').hidden = !codes.includes('no_server');
    for (const name of ['find', 'start', 'stop']) el('homegw-' + name).disabled = busy();
    if (on) {
      const first = rows[0] || {};
      write(el('homegw-state'), state);
      // Only here the devices knock at a program, and the firewall of this computer may ask about it.
      el('homegw-firewall').hidden = now.mode !== 'web' || rows.some(row => row.seen != null);
      el('homegw-state').classList.toggle('ob-homegw-waits', !now.open || Boolean(now.reason));
      el('homegw-ipv6-now').hidden = now.ipv6 !== true;
      write(el('homegw-n-address'), rows.map(row => row.address).join('\n'));
      for (const name of ['mask', 'gateway', 'dns']) write(el('homegw-n-' + name), first[name] || '');
    }
  }
  function language() {
    guideHref();
    drawn = '';
    render();
  }

  el('homegw-now').addEventListener('click', () => {
    el('phone-os-tv').click();
    el('tv-gateway').click();
  });
  el('homegw-find').addEventListener('click', search);
  el('homegw-start').addEventListener('click', start);
  el('homegw-stop').addEventListener('click', stop);
  el('homegw-add').addEventListener('click', () => kit.openAdd());
  el('homegw-vpn').addEventListener('click', () => kit.goTo('', true, false, 'device-switch'));
  el('homegw-address').addEventListener('input', clearConsents);
  for (const item of modes) item.addEventListener('change', () => { issues = []; clearConsents(); render(); });
  el('tv-gateway').addEventListener('click', () => {
    after = '';
    setTimeout(() => { if (visible() && !asked && !looking && Date.now() >= next) look(); });
  });
  language();
  return {render, language, leave() {
    after = '';
    issues = [];
    clearConsents();
  }};
}
