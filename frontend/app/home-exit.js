// The way out through one's own home. The code of a device lives only in this window, never in the shared state.
function createHomeExitPage({el, label, node, button, write, picture, tools, task, look, work, notice, copy, openSection, moment, size}) {
  const part = id => el('homeexit-' + id), panel = el('homeexit');
  el('help').before(panel);
  const text = (key, values) => label('homeexit.' + key, values);
  const submit = (id, run) => part(id).addEventListener('submit', event => { event.preventDefault(); run(); });
  const click = (id, run) => part(id).addEventListener('click', run);
  // The switch itself found out what the check would have said, so the check explains it.
  const closed = new Set(['carrier_nat', 'port_map_failed', 'no_public_address']);
  let found = null, saved = null, confirm = '', code = null, codeLang = '', codeFresh = false, drawn = '', listed = '', noted = '', wasOn = false;

  function forgetReview() {
    confirm = '';
    part('review').hidden = true;
  }
  function hideCode() {
    code = null;
    codeLang = '';
    codeFresh = false;
    part('code').replaceChildren();
    part('code').hidden = true;
  }
  function showCode(made, {scroll = true, fresh = true} = {}) {
    code = made;
    codeLang = lang;
    codeFresh = fresh;
    part('code').replaceChildren(...[node('strong', '', made.name), made.qr_svg && picture(made.qr_svg, label('family.qr')),
      node('p', 'hint', text('codeHow'))].filter(Boolean));
    const actions = node('div', 'ob-actions');
    actions.append(button('help.copy', () => copy('homeexit', made.invite)), button('phone.hide', hideCode));
    part('code').append(actions);
    part('code').hidden = false;
    if (scroll) part('code').scrollIntoView({block: 'nearest'});
  }

  /** What to do about the answer of the check, the most promising first. */
  function advice({state, why, port, computer, address}) {
    if (['ready', 'vpn', 'offline'].includes(state)) return [];
    if (state === 'by_hand') return [text('do.upnp'), port && computer && text('do.forward', {port, computer}), address && text('do.compare', {address}), text('do.other')].filter(Boolean);
    if (why === 'private') return [text('do.bridge'), port && computer && text('do.forward', {port, computer}), text('do.other')].filter(Boolean);
    return [text('do.provider'), text('do.other')];
  }
  const byHand = () => found?.state === 'by_hand' || found?.why === 'private' || Boolean(saved?.forwarded);
  function drawVerdict() {
    const signature = lang + JSON.stringify([found, saved]);
    if (signature === drawn) return;
    drawn = signature;
    const box = part('verdict'), known = saved?.devices || [], usable = found && (['ready', 'by_hand', 'ipv6'].includes(found.state) || found.why === 'private');
    box.hidden = !found;
    if (found) {
      const rows = node('ul');
      rows.append(...[found.why && text('why.' + found.why), ...advice(found)].filter(Boolean).map(line => node('li', '', line)));
      box.replaceChildren(node('strong', '', text('s.' + found.state)), rows);
      if (['by_hand', 'ipv6', 'no'].includes(found.state)) {
        const actions = node('div', 'ob-actions');
        actions.append(button('ways.w.own', () => openSection('buy')));
        box.append(actions);
      }
    }
    part('form').hidden = found ? !usable : !known.length;
    part('name-box').hidden = known.length > 0;
    part('name').required = !known.length;
    part('known').hidden = !known.length;
    write(part('known'), known.length ? text('devices', {names: known.join(', ')}) : '');
    part('myself-box').hidden = !byHand();
    // Without this the switch would only fail: the router has just said that it does not open the port.
    part('myself').required = (found?.state === 'by_hand' || found?.state === 'no' && found.why === 'private') && !found.ipv6;
  }
  const check = async () => {
    found = await task('homeexit.check');
    drawVerdict();
  };

  click('check', () => {
    forgetReview();
    return work('homeexit', check);
  });
  submit('form', () => {
    forgetReview();
    return work('homeexit', async () => {
      const shown = await task('homeexit.preview', {name: part('name').value.trim() || label('devices.aPhone'), title: text('place'),
        forwarded: byHand() && part('myself').checked, autostart: part('auto').checked, host: part('host').value.trim()});
      confirm = shown.confirm;
      write(part('ports'), [shown.computer.length && label('help.computer', {ports: '\u2066' + shown.computer.join(', ') + '\u2069'}),
        shown.router.length && label('help.router', {ports: '\u2066' + shown.router.join(', ') + '\u2069'})].filter(Boolean).join(' '));
      part('review').hidden = false;
      part('start').focus({preventScroll: true});
    });
  });
  part('form').addEventListener('input', forgetReview);
  click('start', () => work('homeexit', async () => {
    const offer = confirm;
    forgetReview();
    try {
      const reply = await task('homeexit.start', {confirm: offer});
      if (reply.code) showCode(reply.code);
    } catch (error) {
      if (closed.has(error.code)) await check();
      throw error;
    }
  }));
  click('stop', () => work('homeexit', async () => {
    hideCode();
    await task('homeexit.stop');
    await remember();
  }));
  submit('add', () => work('homeexit', async () => {
    const name = part('more').value.trim();
    if (!name) return;
    const made = await task('homeexit.add', {name});
    part('more').value = '';
    showCode(made);
  }));

  async function remember() {
    saved = await task('homeexit.saved');
    part('auto').checked = saved.autostart;
    part('myself').checked = saved.forwarded;
    part('host').value = saved.host || '';
    drawVerdict();
  }
  panel.addEventListener('toggle', () => {
    if (panel.open) {
      part('name').value ||= label('devices.aPhone');
      render();
      return look('homeexit', remember);
    }
    hideCode();
    forgetReview();
    found = null;
    drawVerdict();
    notice('homeexit');
  });

  function drawDevices(devices) {
    const signature = lang + JSON.stringify(devices);
    if (signature === listed) return;
    listed = signature;
    part('list').replaceChildren(...devices.map(device => {
      const line = node('li', 'ob-guest'), name = node('strong', 'ob-name', device.name);
      const show = button('phone.show', () => work('homeexit', async () => showCode(await task('homeexit.code', {device: device.id}))), 'button light compact');
      const remove = button('devices.remove', () => {
        if (!window.confirm(text('confirmRemove', {name: device.name}))) return;
        return work('homeexit', async () => {
          await task('homeexit.remove', {device: device.id});
          if (code?.device === device.id) hideCode();
        });
      }, 'button light compact');
      for (const item of [show, remove]) item.setAttribute('aria-label', item.textContent + ' · ' + device.name);
      const last = device.online ? text('online') : device.seen ? text('seen', {time: moment(device.seen)}) : text('never');
      const actions = node('span', 'ob-actions');
      actions.append(show, remove);
      line.append(name, node('span', 'hint', [last, device.used && size(device.used)].filter(Boolean).join(' · ')), actions);
      if (device.outdated) line.append(node('p', 'hint', label('help.outdated')));
      return line;
    }));
  }
  function render() {
    if (!panel.open) return;
    const home = tools().homeexit || {}, on = home.running === true, devices = on ? home.devices || [] : [];
    part('setup').hidden = on || home.waiting === true;
    part('live').hidden = !part('setup').hidden;
    part('add').hidden = !on;
    write(part('now'), on ? home.phase === 'running' ? text('on', {count: home.online || 0}) : text('restoring') : home.waiting ? text('waiting') : '');
    const notes = !on ? [] : [home.vpn && text('vpnOn'), home.only_ipv6 && text('s.ipv6'), text(home.away ? 'away' : 'notAway')].filter(Boolean);
    if (noted !== notes.join('\n')) {
      noted = notes.join('\n');
      part('notes').replaceChildren(...notes.map(line => node('p', 'hint', line)));
    }
    drawDevices(devices);
    if (code && codeLang !== lang) showCode(code, {scroll: false, fresh: codeFresh});
    const shown = code && devices.find(device => device.id === code.device);
    if (codeFresh && shown && !shown.outdated) codeFresh = false;
    // A code that no longer opens anything must not be scanned. Right after the start or showing a fresh code the state may still be an old one.
    if (code && (wasOn && !on || shown && shown.outdated && !codeFresh)) hideCode();
    wasOn = on;
    drawVerdict();
    part('guide').href = 'https://proxyworkbench.com/start/home-exit' + (lang === 'en' ? '' : lang === 'zh' ? '.zh-CN' : '.' + lang) + '.html';
  }
  return {render};
}
