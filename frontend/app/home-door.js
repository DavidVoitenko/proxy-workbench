// One port of this computer for one person, and the way in with such an invitation. The text of an invitation is a key:
// it lives only in this window and never in the shared state.
function createHomeDoor({el, label, node, button, tools, task, work, notice, copy, openSection}) {
  const part = id => el('door-' + id), panel = el('homepc');
  const text = (key, values) => label('door.' + key, values);
  const names = {desktop: 'homepc.s.desktop', screen: 'homepc.s.vnc', files: 'homepc.s.files', folders: 'homepc.s.smb', other: 'homepc.s.custom'};
  const brands = {minecraft_java: 'Minecraft Java', minecraft_bedrock: 'Minecraft Bedrock', moonlight: 'Moonlight'};
  const kindName = kind => brands[kind] || label(names[kind] || names.other);
  const usual = {minecraft_java: 25565, minecraft_bedrock: 19132, desktop: 3389, screen: 5900, files: 22, folders: 445};
  const moment = stamp => new Date(stamp * 1000).toLocaleString(lang, {dateStyle: 'short', timeStyle: 'short'});
  const ltr = value => '\u2066' + value + '\u2069', quoted = name => '\u2068' + name + '\u2069';
  const portList = rows => ltr((Array.isArray(rows) ? rows : []).map(row => row.protocol.toUpperCase() + ' ' + row.port).join(', '));
  /** For the guest. "Custom port" would say nothing to him, or that the port is his own. */
  const what = ({kind, ports}) => Object.hasOwn(brands, kind) || Object.hasOwn(names, kind) && kind !== 'other' ? kindName(kind) : portList(ports);
  const write = (item, value) => { if (item.textContent !== value) item.textContent = value; };
  const lines = (box, rows) => {
    const shown = rows.filter(Boolean);
    if (box.dataset.shown === shown.join('\n')) return;
    box.dataset.shown = shown.join('\n');
    box.replaceChildren(...shown.map(row => node('p', 'hint', row)));
  };
  const actions = (...items) => {
    const row = node('div', 'ob-actions');
    row.append(...items.filter(Boolean));
    return row;
  };
  const home = () => tools().homepc?.door || {}, visit = () => tools().homepc?.visit || {};
  // The router has refused. The check of the home network says why and what helps.
  const closed = new Set(['carrier_nat', 'port_map_failed', 'no_public_address']);
  const errors = {
    blocked_by_protection: 'homepc.err.protected', vpn_is_on: 'door.vpn', invalid_invite: 'door.err.bad', invite_expired: 'door.err.over',
    port_busy: 'door.err.portTaken', invalid_port: 'homepc.err.port', invalid_ttl: 'homepc.err.ttl', invalid_name: 'homepc.err.label',
    guest_not_found: 'homepc.err.notFound', storage_failed: 'homepc.err.storage',
  };
  let code = null, codeLang = '', listed = '', used = '', verdict = null, verdictLang = '', found = null, foundLang = '', wasOn = false, wasVisit = false, handKnown = false;

  const run = (area, action) => work(area, async () => {
    try { await action(); }
    catch (error) {
      if (!Object.hasOwn(errors, error.code)) throw error;
      notice(area, {key: errors[error.code], tone: 'bad',
        buttons: error.code === 'blocked_by_protection' ? [['shield.title', () => openSection('guard')]] : []});
    }
    if (!el(area + '-message').matches(':empty')) el(area + '-message').scrollIntoView({block: 'nearest'});
  });

  /** A fresh copy of the app gets its engine first, as with the button Connect. Its progress is shown below the form. */
  const ready = async start => {
    try { return await start(); }
    catch (error) {
      if (error.code !== 'core_missing') throw error;
      await task('core.install', {confirm: true});
      return start();
    }
  };

  // The owner ---------------------------------------------------------------------

  function hideCode() {
    code = null;
    codeLang = '';
    part('code').replaceChildren();
    part('code').hidden = true;
  }
  /** What the friend needs, in the language of the one who invites. */
  const message = made => [text('message', {what: what(made), time: moment(made.expires)}),
    text('messageHow', {title: [t('nav.unblock'), label('home.ways'), label('homepc.title')].join(document.documentElement.dir === 'rtl' ? ' ← ' : ' → '),
      have: text('have')}), 'https://proxyworkbench.com/', made.code].join('\n\n');
  function showCode(made, scroll = true) {
    code = made;
    codeLang = lang;
    const shown = node('code', '', made.code);
    shown.dir = 'ltr';
    shown.translate = false;
    part('code').replaceChildren(node('p', '', text('ready', {name: quoted(made.name), time: moment(made.expires)})), shown,
      actions(button('door.copy', () => copy('door', message(made)), 'button primary'), button('door.copyCode', () => copy('door', made.code)),
        button('phone.hide', hideCode)));
    part('code').hidden = false;
    if (scroll) part('code').scrollIntoView({block: 'nearest'});
  }

  function advice({state, why, port, computer, address}) {
    if (['ready', 'vpn', 'offline'].includes(state)) return [];
    const help = (key, values) => label('homeexit.do.' + key, values), forward = port && computer && help('forward', {port, computer});
    if (state === 'by_hand') return [help('upnp'), forward, address && help('compare', {address}), help('other')];
    if (why === 'private') return [help('bridge'), forward, help('other')];
    return [help('provider'), help('other')];
  }
  const byHand = () => verdict?.state === 'by_hand' || verdict?.why === 'private' || home().by_hand === true;
  function drawVerdict() {
    part('hand-box').hidden = !byHand();
    // The rule on the router stays, and asking for another port would spoil earlier invitations.
    if (home().by_hand === true && !handKnown) part('hand').checked = handKnown = true;
    if (verdictLang === lang + JSON.stringify(verdict)) return;
    verdictLang = lang + JSON.stringify(verdict);
    const box = part('verdict');
    box.hidden = !verdict;
    if (!verdict) return box.replaceChildren();
    const rows = node('ul');
    rows.append(...[verdict.why && label('homeexit.why.' + verdict.why), ...advice(verdict)].filter(Boolean).map(row => node('li', '', row)));
    box.replaceChildren(node('strong', '', label('homeexit.s.' + verdict.state)), rows);
  }

  const opened = async start => {
    verdict = null;
    drawVerdict();
    try { return await ready(start); }
    catch (error) {
      if (!closed.has(error.code)) throw error;
      verdict = await task('homeexit.check');
      drawVerdict();
      part('verdict').scrollIntoView({block: 'nearest'});
      if (['ready', 'offline'].includes(verdict.state)) throw error;
      return null;
    }
  };

  function syncKind() {
    const kind = part('kind').value, fixed = kind === 'moonlight', other = kind === 'other';
    part('port-box').hidden = fixed;
    part('protocol-box').hidden = !other;
    part('port').required = other;
    part('port').placeholder = usual[kind] || '';
    part('find').hidden = kind !== 'minecraft_java';
    part('port-hint').hidden = !kind.startsWith('minecraft');
  }
  part('kind').addEventListener('change', () => {
    part('port').value = '';
    syncKind();
    notice('door');
  });
  for (const item of panel.querySelectorAll('[data-door-hours]')) item.addEventListener('click', () => { part('hours').value = item.dataset.doorHours; });
  part('find').addEventListener('click', () => run('door', async () => {
    const reply = await task('door.find'), port = reply.ports?.[0];
    if (port) part('port').value = port;
    notice('door', port ? {key: 'door.found', values: {port}, tone: 'good'} : {key: 'door.notFound'});
  }));
  part('form').addEventListener('submit', event => {
    event.preventDefault();
    const kind = part('kind').value, port = kind === 'moonlight' ? null : Number(part('port').value) || null;
    const wish = {kind, ...(port && {port}), ...(kind === 'other' && {protocol: part('protocol').value}),
      name: part('name').value.trim() || text('friend'), hours: Number(part('hours').value), forwarded: byHand() && part('hand').checked, agree: true};
    run('door', async () => {
      const reply = await opened(() => task('door.open', wish));
      if (reply?.invite && panel.open) showCode(reply.invite);
    });
  });
  part('again').addEventListener('click', () => run('door', () => opened(() => task('door.again', {agree: true}))));
  part('stop').addEventListener('click', () => run('door', async () => {
    hideCode();
    await task('door.stop');
    notice('door', {key: 'door.closed', tone: 'good'});
  }));

  function guestRow(row, on) {
    const item = node('li', 'ob-guest'), name = node('strong', 'ob-name', row.name);
    const show = !row.over && on && button('door.show', () => run('door', async () => showCode((await task('door.code', {guest: row.id})).invite)), 'button light compact');
    const remove = button('devices.remove', () => {
      if (!window.confirm(text('confirmRemove', {name: quoted(row.name)}))) return;
      return run('door', async () => {
        await task('door.remove', {guest: row.id});
        if (code?.guest === row.id) hideCode();
      });
    }, 'button light compact');
    for (const key of [show, remove].filter(Boolean)) key.setAttribute('aria-label', key.textContent + ' · ' + row.name);
    const state = row.over ? text('over') : row.connected ? text('here') : row.seen ? text('seen', {time: moment(row.seen)}) : text('never');
    const keys = node('span', 'ob-actions');
    keys.append(...[show, remove].filter(Boolean));
    item.append(name, node('span', 'hint', [state, kindName(row.kind), portList(row.ports), label('homepc.until', {date: moment(row.expires)})].join(' · ')), keys);
    if (row.outdated && !row.over) item.append(node('p', 'hint', label('help.outdated')));
    for (const port of row.silent || []) item.append(node('p', 'hint', text('silent', {port})));
    return item;
  }
  function renderHome() {
    const view = home(), on = view.running === true, guests = Array.isArray(view.guests) ? view.guests : [];
    part('live').hidden = !on && !guests.length;
    part('stop').hidden = !on;
    part('again').hidden = on || view.again !== true;
    const good = guests.filter(row => !row.over), here = good.filter(row => row.connected).map(row => quoted(row.name));
    write(part('now'), on ? view.phase !== 'running' ? label('homeexit.restoring') : here.length ? text('open', {names: here.join(', ')}) : text('openEmpty')
      : view.stopped_by_protection ? label('homepc.stoppedByProtection') : view.waiting ? text('was') : text('shut'));
    lines(part('notes'), [on && view.vpn && text('vpn'), on && view.only_ipv6 && label('homeexit.s.ipv6'), view.storage_error && label('homepc.err.storage')]);
    const signature = lang + on + JSON.stringify(guests);
    if (signature !== listed) {
      listed = signature;
      part('list').replaceChildren(...guests.map(row => guestRow(row, on)));
    }
    if (code && codeLang !== lang) showCode(code, false);
    // What no longer opens anything must not be sent.
    if (code && wasOn && !on) hideCode();
    wasOn = on;
    drawVerdict();
    syncKind();
  }

  // The guest -----------------------------------------------------------------------

  function forgetFound() {
    found = null;
    part('visit-review').replaceChildren();
    part('visit-review').hidden = true;
  }
  function showFound() {
    foundLang = lang;
    part('visit-review').replaceChildren(node('p', '', text('joinWhat', {what: [...new Set([what(found), portList(found.ports)])].join(', '), time: moment(found.until)})),
      node('p', 'hint', text('joinSees')), actions(button('door.join', () => {
        const {typed} = found;
        run('door-visit', async () => {
          await ready(() => task('visit.open', {code: typed, agree: true}));
          part('visit-text').value = '';
          forgetFound();
        });
      }, 'button primary'), button('homepc.cancel', forgetFound)));
    part('visit-review').hidden = false;
  }
  part('visit-text').addEventListener('input', forgetFound);
  part('visit-form').addEventListener('submit', event => {
    event.preventDefault();
    const typed = part('visit-text').value.trim();
    forgetFound();
    notice('door-visit');
    if (typed) run('door-visit', async () => {
      found = {...await task('visit.read', {code: typed}), typed};
      showFound();
      part('visit-review').scrollIntoView({block: 'nearest'});
    });
  });
  part('visit-again').addEventListener('click', () => run('door-visit', () => ready(() => task('visit.open', {agree: true}))));
  part('visit-stop').addEventListener('click', () => run('door-visit', () => task('visit.stop')));
  part('visit-forget').addEventListener('click', () => run('door-visit', () => task('visit.stop', {forget: true})));

  function renderVisit() {
    const view = visit(), on = view.running === true;
    if (on && !wasVisit) part('visit').open = true;         // Whoever is a guest now looks for this part.
    wasVisit = on;
    part('visit-live').hidden = !on && view.again !== true;
    part('visit-form').hidden = on;
    part('visit-stop').hidden = !on;
    part('visit-again').hidden = part('visit-forget').hidden = on || view.again !== true;
    if (on || view.again) {
      write(part('visit-now'), on ? view.reached ? text('reached', {time: moment(view.until)}) : text('unreached')
        : view.stopped_by_protection ? label('homepc.stoppedByProtection') : text('visitAgain', {what: what(view), time: moment(view.until)}));
    }
    const rows = on ? view.ports || [] : [], first = rows[0];
    const signature = lang + JSON.stringify([on, view.kind, rows, view.silent, view.listed]);
    if (signature !== used) {
      used = signature;
      part('visit-use').replaceChildren(...!first ? [] : [
        node('p', '', text('use.' + (view.kind in usual || view.kind === 'moonlight' ? view.kind : 'other'), {address: ltr(first.address), port: ltr(first.here)})),
        ...rows.length > 1 && view.kind !== 'moonlight' ? [node('p', 'hint', ltr(rows.map(row => row.protocol.toUpperCase() + ' ' + row.address).join(', ')))] : [],
        ...view.listed === false ? [node('p', 'hint', text('unlisted'))] : [],
        ...(view.silent || []).map(port => node('p', 'hint', text('silent', {port})))]);
    }
    if (on && found) forgetFound();
    if (found && foundLang !== lang) showFound();
  }

  /** From the page of the games: the right choice is made already. */
  document.addEventListener('pwb:door', event => {
    const {kind, join} = event.detail || {};
    if (kind) {
      part('kind').value = kind;
      syncKind();
    }
    part('visit').open = Boolean(join);
    setTimeout(() => part(join ? 'visit-text' : 'name').focus(), 0);
  });

  function clear() {
    hideCode();
    forgetFound();
    part('visit-text').value = '';
    wasVisit = false;
    verdict = null;
    drawVerdict();
    notice('door');
    notice('door-visit');
  }
  function render() {
    renderHome();
    renderVisit();
    part('guide').href = typeof guideLink === 'function'
      ? guideLink('home-pc-remote')
      : 'https://proxyworkbench.com/start/home-pc-remote' + (lang === 'en' ? '' : lang === 'zh' ? '.zh-CN' : '.' + lang) + '.html';
  }
  return {render, clear};
}
