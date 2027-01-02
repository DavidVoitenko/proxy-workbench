// Links, pairing codes and confirmations live only in this window.
function createFamilyPage({el, label, node, button, picture, nameOf, named, nodes, tools, task, work,
                           notice, copy, saveFile, openSection, day}) {
  const part = id => el('family-' + id), panel = el('family'), source = part('source');
  el('ways').querySelector('[data-ob-open="phone"]').after(part('open'));
  el('help').before(panel);
  el('help-review').after(el('help-met'), el('help-meeting'));     // The review stays right below the button that opens it.
  const text = (key, values) => label('family.' + key, values);
  const clear = box => { box.replaceChildren(); box.hidden = true; };
  const show = (box, ...items) => { box.replaceChildren(...items); box.hidden = false; };
  const line = (...items) => {
    const row = node('div', 'ob-actions');
    row.append(...items);
    return row;
  };
  const submit = (id, run) => part(id).addEventListener('submit', event => {
    event.preventDefault();
    run();
  });
  const click = (id, run) => part(id).addEventListener('click', run);
  const localErrors = {
    wrong_code: 'badCode', fingerprint_mismatch: 'badCode', connection_failed: 'badCode',
    public_network: 'badWifi', network_unclear: 'badWifi', port_map_failed: 'badWifi',
    nothing_to_share: 'noneFound', public_nodes_need_consent: 'needPublic', shield_on: 'protected',
    stop_first: 'stopFirst', in_use: 'changed', review_changed: 'changed', expired: 'expired',
    plan_outdated: 'moveOld', server_not_found: 'moveForeign', link_too_long: 'badLink', invalid_link: 'badLink', local_server: 'badLink', unsupported_link: 'badLink',
    not_encrypted: 'badLink', invalid_reply: 'badCode'
  };
  const run = fn => work('family', async () => {
    try { await fn(); }
    catch (error) {
      if (!Object.hasOwn(localErrors, error.code)) throw error;
      notice('family', {key: 'family.' + localErrors[error.code], tone: 'bad'});
    }
    if (!part('message').matches(':empty')) part('message').scrollIntoView({block: 'nearest'});
  });
  let undo = '', pairing = '', choices = '', revision = 0, preview = 0, onPhone = false, noteKind = '';
  const forget = () => {
    revision++;
    clear(part('output'));
    part('until').textContent = '';
    part('until').hidden = true;
    part('limits').hidden = true;
  };
  function showLimits(info) {
    const {mb_per_day, days, devices} = info.limits;
    part('mb').value = mb_per_day ?? '';
    part('days').value = days ?? '';
    part('devices').value = devices ?? '';
    part('until').textContent = info.expires ? text('until', {date: day(info.expires)}) : '';
    part('until').hidden = !info.expires;
    part('limits').hidden = false;
    part('restore').hidden = !info.undo;
  }
  function loadGuest() {
    const selected = guest();
    if (!selected || !panel.open || !part('send').open) return;
    const current = revision, id = source.value;
    run(async () => {
      const info = await task('family.guest', {guest: selected.id});
      if (current === revision && panel.open && source.value === id && part('send').open) showLimits(info);
    });
  }
  const cancel = () => {
    preview++;
    clear(part('review'));
  };
  const guest = () => tools().sharing?.list?.find(row => 'guest:' + row.id === source.value);
  const destination = row => row.kind.toUpperCase() + ' · ' + (row.server.includes(':') ? '[' + row.server + ']' : row.server) + ':' + row.port;
  click('share', () => openSection('help'));
  click('send-share', () => openSection('help'));
  click('keys', () => openSection('keys'));
  click('ask', () => run(async () => {
    const answer = await task('family.report');
    if (!panel.open) return;
    const phase = label('phase.' + (answer.phase === 'unknown' ? 'error' : answer.phase));
    const report = [text('request'), phase, text('issue.' + answer.issue), text('counts', answer)].join('\n');
    show(part('report'), ...report.split('\n').map(value => node('p', '', value)), node('p', 'hint', text('manual')),
      line(button('family.copyReport', () => copy('family', report)),
        button('phone.file', () => saveFile({name: 'help-report.txt', content: report})),
        button('phone.hide', () => clear(part('report')))));
  }));

  function review(answer, current) {
    if (!panel.open || current !== preview) return;
    const box = part('review'), rows = node('ul');
    rows.append(...answer.servers.map(row => node('li', '', destination(row))));
    const actions = line(button('family.cancel', cancel)), move = answer.move;
    if (answer.confirm) actions.prepend(button(move ? 'family.moveApply' : 'family.apply', () => run(async () => {
      if (current !== preview || !panel.open) return;
      const result = await task('family.apply', {confirm: answer.confirm});
      cancel();
      undo = result.undo;
      part('saved').hidden = Boolean(move);
      part('moved').hidden = !move;
      part(move ? 'moved' : 'saved').scrollIntoView({block: 'nearest'});
    }), 'button primary'));
    show(box, node('p', '', text(!answer.confirm ? 'known' : move ? 'moveReview' : answer.public ? 'newPublic' : 'newOwn', move)),
      rows, node('p', 'hint', answer.skipped ? text('skipped', {count: answer.skipped}) : ''), actions);
    box.scrollIntoView({block: 'nearest'});
  }
  part('text').addEventListener('input', cancel);
  submit('form', () => {
    cancel();
    const value = part('text').value.trim(), current = preview;
    part('text').value = '';
    run(async () => review(await task('family.preview', {text: value}), current));
  });
  part('file').addEventListener('change', () => {
    const file = part('file').files[0];
    part('file').value = '';
    if (!file) return;
    cancel();
    part('text').value = '';
    const current = preview;
    run(async () => {
      if (!file.size || file.size > 2048) return notice('family', {key: 'family.badLink', tone: 'bad'});
      const value = await file.text();
      if (current === preview) review(await task('family.preview', {text: value}), current);
    });
  });
  click('undo', () => run(async () => {
    try {
      await task('family.undo', {confirm: undo});
    } catch (error) {
      if (error.code === 'confirm_expired') {
        undo = '';
        part('saved').hidden = true;
      }
      throw error;
    }
    undo = '';
    part('saved').hidden = true;
    notice('family', {key: 'family.undone', tone: 'good'});
  }));
  click('move-undo', () => run(async () => {
    try {
      await task('family.undo', {confirm: undo});
    } catch (error) {
      if (error.code === 'confirm_expired') {
        undo = '';
        part('moved').hidden = true;
      }
      throw error;
    }
    undo = '';
    part('moved').hidden = true;
    notice('family', {key: 'family.moveUndone', tone: 'good'});
  }));

  source.addEventListener('change', () => { forget(); render(); loadGuest(); });
  click('make', () => {
    forget();
    const current = revision, selected = guest(), id = source.value;
    run(async () => {
      if (!id || current !== revision) return;
      const made = await task('family.link', {consent: true, ...(selected ? {guest: selected.id} : {id})});
      if (current !== revision || !panel.open || source.value !== id || !part('send').open) return;
      const output = part('output');
      show(output, node('p', '', destination(made)),
        line(button('copyLink', () => copy('family', made.link)),
          button('phone.file', () => saveFile({name: 'family.txt', content: made.link})),
          button('phone.hide', forget)));
      if (made.qr_svg) output.append(picture(made.qr_svg, text('qr')));
      else output.append(node('p', 'hint', text('noQr')));
      if (made.limits) showLimits(made);
    });
  });
  // Sharing without an open port. The form above stays the same, only its next review is about the meeting point.
  const meeting = createMeetingBox({box: el('help-meeting-box'), action: 'sharing.meeting', label, node, button,
    write: (item, value) => { if (item.textContent !== value) item.textContent = value; }, task, run: fn => work('help', fn), ready: showWay, titled: false});
  async function showWay() {
    const way = await task('sharing.way');
    meeting.fill(way);
    el('help-form').dispatchEvent(new Event('input'));      // A review of the other way is out of date.
    el('help-meeting-next').textContent = way.next ? label('meeting.next', {host: way.next.host}) : '';
    el('help-meeting-back').hidden = !way.next;
  }
  el('help-meeting').addEventListener('toggle', () => {
    if (el('help-meeting').open) work('help', showWay);
    else meeting.forget();
  });
  el('help-meeting-back').addEventListener('click', () => work('help', async () => {
    await task('sharing.router');
    meeting.forget();
    await showWay();
  }));
  function renderWay() {
    const {running, meeting, hidden} = tools().sharing || {};
    const point = meeting?.host ? meeting : null;
    const lines = !running ? [] : [point && label('homeexit.' + (point.silent ? 'meetingSilent' : 'meetingOn'), {host: point.host}),
      hidden && label('help.addressOpen')].filter(Boolean);
    el('help-meeting').hidden = Boolean(running);
    el('help-met').hidden = !lines.length;
    if (el('help-met').textContent !== lines.join(' ')) el('help-met').textContent = lines.join(' ');
    part('move').hidden = Boolean(point);       // The address is not in such a link, so there is nothing to tell.
    part('move-hint').hidden = Boolean(point);
  }

  // The other side: a home that is saved here and does not answer.
  let homes = [], homesDrawn = '';
  const readHomes = () => task('family.homes').then(found => { homes = found.homes || []; renderHomes(); }, () => {});
  function renderHomes() {
    const rows = nodes().filter(row => homes.includes(row.id)).map(row => [row.id, nameOf(row)]);
    part('homes').hidden = !rows.length;
    const signature = JSON.stringify([wordsNow(), rows]), select = part('home'), current = select.value;
    if (signature === homesDrawn) return;
    homesDrawn = signature;
    select.replaceChildren(...rows.map(([id, name]) => new Option(name, id)));
    if (rows.some(row => row[0] === current)) select.value = current;
    clear(part('because'));
  }
  part('home').addEventListener('change', () => clear(part('because')));
  submit('why', () => {
    const id = part('home').value;
    clear(part('because'));
    if (!id) return;
    run(async () => {
      const {state} = await task('family.why', {id});
      if (!panel.open || part('home').value !== id) return;
      part('because').textContent = ['ready', 'same_address'].includes(state) ? text(state === 'ready' ? 'whyReady' : 'whySame') :
        label('err.' + state.replace(/_(.)/g, (_, letter) => letter.toUpperCase()));
      part('because').hidden = false;
    });
  });

  submit('limits', () => {
    const selected = guest();
    if (!selected || !window.confirm(text('confirmLimits', {name: named(selected.name)}))) return;
    const change = {guest: selected.id, mb: +part('mb').value, days: +part('days').value, devices: +part('devices').value};
    const current = revision, id = 'guest:' + selected.id;
    run(async () => {
      await task('family.limits', {...change, consent: true});
      clear(part('output'));
      const info = await task('family.guest', {guest: selected.id});
      if (current === revision && panel.open && source.value === id && part('send').open) showLimits(info);
      notice('family', {key: 'family.changedLimits', tone: 'good'});
    });
  });

  click('restore', () => {
    const selected = guest(), current = revision;
    if (!selected) return;
    run(async () => {
      try {
        await task('family.restore', {guest: selected.id});
      } catch (error) {
        if (error.code === 'nothing_to_restore') {
          part('restore').hidden = true;
          throw Object.assign(error, {code: 'confirm_expired'});
        }
        throw error;
      }
      const info = await task('family.guest', {guest: selected.id});
      if (current === revision && panel.open && part('send').open) showLimits(info);
      notice('family', {key: 'family.limitsUndone', tone: 'good'});
    });
  });
  const note = part('note'), hide = () => { noteKind = ''; clear(note); };
  click('move', () => run(async () => {
    let made;
    try {
      made = await task('family.address', {consent: true});
    } catch (error) {
      if (error.code === 'nothing_to_share') {
        notice('family', {key: 'family.moveCount', values: {guests: 0, left: (tools().sharing?.list || []).length}, tone: 'bad'});
        return;
      }
      if (error.code === 'not_started_yet') throw Object.assign(error, {code: 'not_running'});
      throw error;
    }
    if (!panel.open || !part('send').open) return;
    noteKind = 'move';
    show(note, node('p', '', text('moveCount', made)), line(button('copy', () => copy('family', made.text)),
      button('phone.file', () => saveFile({name: 'new-address.txt', content: made.text})), button('phone.hide', hide)));
    if (made.qr_svg) note.append(picture(made.qr_svg, text('moveMake')));
  }));
  click('members', () => run(async () => {
    const page = await task('family.members', {consent: true});
    if (!panel.open || !part('send').open) return task('family.members_stop');
    onPhone = true;
    noteKind = 'members';
    show(note, node('p', '', text('onPhoneHint')), picture(page.qr_svg, text('onPhone')),
      Object.assign(node('p', 'hint', page.address + ' · ' + page.code), {dir: 'ltr'}));
    render();
  }));
  function closeMembers() {
    if (onPhone) run(() => task('family.members_stop'));
    onPhone = false;
    if (noteKind === 'members') hide();
  }
  click('members-stop', () => {
    onPhone = false;
    if (noteKind === 'members') hide();
    run(() => task('family.members_stop'));
  });

  click('offer', () => run(async () => {
    if (!panel.open || !part('lan').open) return;
    const result = await task('family.offer', {consent: true});
    if (!panel.open || !part('lan').open) return task('family.stop');
    pairing = result.pairing;
    part('code-qr').replaceChildren(picture(result.qr_svg, text('copyCode')));
    render();
  }));
  click('copy-code', () => { if (pairing) copy('family', pairing); });
  click('stop', () => run(() => task('family.stop')));
  submit('receive', () => {
    cancel();
    const code = part('code').value.trim(), current = preview;
    part('code').value = '';
    run(async () => {
      if (!panel.open || !part('lan').open || current !== preview) return;
      review(await task('family.receive', {code, consent: true}), current);
    });
  });
  function closeLan() {
    part('code').value = '';
    if (pairing) {
      pairing = '';
      run(() => task('family.stop'));
    }
  }
  part('lan').addEventListener('toggle', () => { if (!part('lan').open) closeLan(); });
  part('send').addEventListener('toggle', () => {
    if (part('send').open) return loadGuest();
    forget();
    closeMembers();
  });
  panel.addEventListener('toggle', () => {
    if (panel.open) {
      render();
      return readHomes();
    }
    closeLan();
    clear(part('because'));
    closeMembers();
    forget();
    cancel();
    clear(part('report'));
    part('text').value = '';
    notice('family');
  });
  function render() {
    renderWay();
    if (!panel.open) return;
    const guests = tools().sharing?.list || [];
    const items = [...guests.map(row => ['guest:' + row.id, named(row.name)]),
      ...nodes().filter(row => row.enabled && row.source === 'personal' &&
        ['ss', 'vless', 'trojan', 'hysteria2', 'tuic', 'vmess'].includes(row.kind))
        .map(row => [row.id, nameOf(row)])];
    const signature = JSON.stringify([wordsNow(), items]);
    if (signature !== choices) {
      const current = source.value;
      choices = signature;
      source.replaceChildren(new Option(text(items.length ? 'pick' : 'empty'), ''),
        ...items.map(([id, name]) => new Option(name, id)));
      source.value = items.some(row => row[0] === current) ? current : '';
      if (source.value !== current) forget();
    }
    part('make').disabled = !source.value;
    if (part('send-empty')) part('send-empty').hidden = items.length > 0;
    renderHomes();
    part('outdated').hidden = !guest()?.outdated;
    if (guest()?.outdated && !part('output').hidden) forget();
    part('guests').hidden = !guests.length;
    const page = tools().members;
    if (!page?.running && onPhone) {
      onPhone = false;
      if (noteKind === 'members') hide();
    }
    part('members').hidden = Boolean(page?.running);
    part('members-stop').hidden = !page?.running;
    const active = tools().family;
    if (!active?.running) {
      pairing = '';
      part('code-qr').replaceChildren();
    }
    part('wait').hidden = !pairing;
    part('offer').hidden = part('receive').hidden = Boolean(active?.running);
    part('stop').hidden = !active?.running;
    if (pairing) part('left').textContent = text('left', active);
  }
  return {render};
}
