// The way out through one's own home. The code of a device lives only in this window, never in the shared state.
function createHomeExitPage({el, label, node, button, write, picture, tools, task, look, work, notice, copy, openSection, moment, size}) {
  const part = id => el('homeexit-' + id), panel = el('homeexit');
  el('help').before(panel);
  const text = (key, values) => label('homeexit.' + key, values);
  const submit = (id, run) => part(id).addEventListener('submit', event => { event.preventDefault(); run(); });
  const click = (id, run) => part(id).addEventListener('click', run);
  // The switch itself found out what the check would have said, so the check explains it.
  const closed = new Set(['carrier_nat', 'port_map_failed', 'no_public_address']);
  const meeting = createMeetingBox({box: part('meeting'), action: 'homeexit.meeting', label, node, button, write, task,
    run: run => work('homeexit', run), ready: () => { forgetReview(); drawVerdict(); }});
  let found = null, saved = null, confirm = '', code = null, codeLang = '', codeFresh = false, drawn = '', listed = '', noted = '', wasOn = false,
    asked = false, questioned = '';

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
      node('p', 'hint', text(/^hysteria2\+realm:/.test(made.link || '') ? 'codeMet' : 'codeHow'))].filter(Boolean));
    const actions = node('div', 'ob-actions');
    actions.append(button('help.copy', () => copy('homeexit', made.invite)), button('phone.hide', hideCode));
    part('code').append(actions);
    part('code').hidden = false;
    if (scroll) part('code').scrollIntoView({block: 'nearest'});
  }

  /** A port can still be opened by hand there, on both of them. */
  const twoRouters = why => why === 'private' || why === 'behind';
  /** What to do about the answer of the check, the most promising first. */
  function advice({state, why, port, computer, address}) {
    if (['ready', 'vpn', 'offline'].includes(state)) return [];
    if (state === 'by_hand') return [text('do.meet'), text('do.upnp'), port && computer && text('do.forward', {port, computer}), address && text('do.compare', {address}), text('do.other')].filter(Boolean);
    if (twoRouters(why)) return [text('do.meet'), text(why === 'private' ? 'do.bridge' : 'do.behind'), port && computer && text('do.forward', {port, computer}), text('do.other')].filter(Boolean);
    return [text('do.meet'), text('do.provider'), text('do.other')];
  }
  const byHand = () => !meeting.usable && (found?.state === 'by_hand' || twoRouters(found?.why) || Boolean(saved?.forwarded));
  /** The port comes first: this is offered when it cannot be opened, and it stays for a home that has gone this way before. */
  const offered = () => found ? ['by_hand', 'ipv6', 'no'].includes(found.state) : Boolean(saved?.meeting?.on);
  /** Whether the review is about the meeting point: the person has checked it, or has used it the last time. */
  const met = () => offered() && (meeting.usable || !found && Boolean(saved?.meeting?.on));
  function drawVerdict() {
    const signature = lang + JSON.stringify([found, saved, meeting.usable]);
    if (signature === drawn) return;
    drawn = signature;
    const box = part('verdict'), known = saved?.devices || [], usable = found && (['ready', 'by_hand', 'ipv6'].includes(found.state) || twoRouters(found.why));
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
    part('meeting').hidden = !offered();
    meeting.draw();
    part('form').hidden = found ? !usable && !met() : !known.length;
    part('host-box').hidden = met();
    part('name-box').hidden = known.length > 0;
    part('name').required = !known.length;
    part('known').hidden = !known.length;
    // A code is for one of the two ways. After a change of the way every device needs the other one.
    write(part('known'), !known.length ? '' : met() === Boolean(saved?.meeting?.on) ? text('devices', {names: known.join(', ')}) :
      known.join(', ') + ': ' + label('help.outdated'));
    part('myself-box').hidden = !byHand();
    // Without this the switch would only fail: the router has just said that it does not open the port.
    part('myself').required = !met() && (found?.state === 'by_hand' || found?.state === 'no' && twoRouters(found.why)) && !found.ipv6;
  }
  const check = async () => {
    found = await task('homeexit.check');
    drawVerdict();
  };

  click('check', () => {
    forgetReview();
    meeting.forget();
    return work('homeexit', check);
  });
  submit('form', () => {
    forgetReview();
    return work('homeexit', async () => {
      const shown = await task('homeexit.preview', {name: part('name').value.trim() || label('devices.aPhone'), title: text('place'),
        forwarded: byHand() && part('myself').checked, autostart: part('auto').checked, host: met() ? '' : part('host').value.trim(),
        ...(met() && {meeting: true, ...meeting.fields()})});
      confirm = shown.confirm;
      asked = Boolean(shown.open);
      drawOpen(part('open'), shown.meeting || '');
      part('open').hidden = !asked;
      part('start').dataset.i18n = 'workspace.unblock.' + (asked ? 'homeexit.openAnyway' : 'turnOn');
      write(part('start'), asked ? text('openAnyway') : label('turnOn'));
      part('leave').hidden = !asked;
      write(part('ports'), shown.meeting ? text('meetingPorts', {ports: '\u2066' + shown.computer.join(', ') + '\u2069'}) : [shown.computer.length && label('help.computer', {ports: '\u2066' + shown.computer.join(', ') + '\u2069'}),
        shown.router.length && label('help.router', {ports: '\u2066' + shown.router.join(', ') + '\u2069'})].filter(Boolean).join(' '));
      part('review').hidden = false;
      part('start').focus({preventScroll: true});
      part('review').scrollIntoView({block: 'nearest'});
    });
  });
  part('form').addEventListener('input', forgetReview);
  click('leave', forgetReview);
  /** Who will see the address of the home, for somebody who has chosen to hide it. */
  function drawOpen(box, host) {
    const rows = node('ul');
    rows.append(...[text('openDevices'), text('openSites'), host ? text('openMeeting', {host}) : text('openStun')].map(line => node('li', '', line)));
    box.replaceChildren(node('p', '', text('openAsk')), rows, node('p', '', text('openRest')));
  }
  /** The same choice after the fact: the wish came later, or the computer has started again. */
  function drawQuestion(home) {
    const waits = !home.running && home.waiting && saved?.asks, kind = home.running && home.asks ? 'openLater' : waits ? 'openWaits' : '';
    const words = [kind, kind === 'openLater' && home.closes && 'openCloses'].filter(Boolean);
    if (questioned === lang + words) return;
    questioned = lang + words;
    part('question').hidden = !kind;
    if (!kind) return part('question').replaceChildren();
    const actions = node('div', 'ob-actions');
    actions.append(button(waits ? 'homeexit.openAnyway' : 'homeexit.leaveOpen', () => work('homeexit', async () => {
      await task('homeexit.answer', {open: true});
      await remember();
    })), button(waits ? 'homeexit.leaveClosed' : 'turnOff', turnOff));
    part('question').replaceChildren(node('p', '', words.map(key => text(key)).join(' ')), actions);
  }
  click('start', () => work('homeexit', async () => {
    const offer = confirm;
    forgetReview();
    try {
      const reply = await task('homeexit.start', {confirm: offer, ...(asked && {agree: true})});
      if (reply.code) showCode(reply.code);
    } catch (error) {
      if (closed.has(error.code)) {
        await check();
        // Some routers promise a port and only then turn out to have no public address. The check alone would say "ready" again.
        if (found.state === 'ready') {
          found = {...found, ...(error.code === 'carrier_nat' ? {state: 'no', why: 'behind'} : {state: 'by_hand', why: null})};
          drawVerdict();
        }
      }
      throw error;
    }
  }));
  const turnOff = () => work('homeexit', async () => {
    hideCode();
    await task('homeexit.stop');
    await remember();
  });
  click('stop', turnOff);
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
    meeting.fill(saved.meeting);
    drawVerdict();
    render();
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
    meeting.forget();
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
        const last = [text('confirmRemove', {name: device.name}), tools().homeexit?.meeting?.host && text(devices.length > 1 ? 'removeMet' : 'removeLast')];
        if (!window.confirm(last.filter(Boolean).join(' '))) return;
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
    write(part('now'), on ? home.phase === 'running' ? text('on', {count: home.online || 0}) : text('restoring') : home.waiting && !saved?.asks ? text('waiting') : '');
    const point = home.meeting?.host ? home.meeting : null, notes = !on ? [] : [home.vpn && text('vpnOn'),
      point && text(point.silent ? 'meetingSilent' : 'meetingOn', {host: point.host}), home.only_ipv6 && text('s.ipv6'),
      text(home.away ? 'away' : 'notAway'), point && !home.away && text('notMet'), home.hidden && !home.asks && text('openKnown')].filter(Boolean);
    drawQuestion(home);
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
    part('guide').href = typeof guideLink === 'function'
      ? guideLink('home-exit')
      : 'https://proxyworkbench.com/start/home-exit' + (lang === 'en' ? '' : lang === 'zh' ? '.zh-CN' : '.' + lang) + '.html';
  }
  return {render};
}
