// Home computer: one port by invitation (`home-door.js`) and, as another way, WireGuard files. Secrets stay only in memory.
function createHomePcPage({el, label, node, button, picture, tools, task, work, notice, copy, saveFile, openSection, day}) {
  const part = id => el('homepc-' + id), panel = el('homepc');
  const nearby = el('ways')?.querySelector('[data-ob-open="nearby"]');
  if (nearby) nearby.after(part('open'));
  const nearbySection = el('nearby');
  if (nearbySection) nearbySection.after(panel);
  else el('help').before(panel);

  const text = (key, values) => label('homepc.' + key, values);
  const door = createHomeDoor({el, label, node, button, tools, task, work, notice, copy, openSection});
  const clearBox = box => { box.replaceChildren(); box.hidden = true; };
  const hide = box => { box.hidden = true; };
  const line = (...items) => {
    const row = node('div', 'ob-actions');
    row.append(...items);
    return row;
  };
  const scopeIds = ['desktop', 'vnc', 'files', 'smb', 'moonlight', 'steam', 'custom'];
  const scopeBoxes = () => scopeIds.map(id => part('s-' + id));
  const localErrors = {
    blocked_by_protection: 'err.protected',
    invalid_ports: 'err.ports',
    invalid_port: 'err.port',
    invalid_protocol: 'err.ports',
    invalid_preset: 'err.ports',
    invalid_ttl: 'err.ttl',
    invalid_invite_ttl: 'err.ttl',
    invalid_label: 'err.label',
    invalid_endpoint: 'err.address',
    invalid_relay: 'err.address',
    confirmation_required: 'err.expiredPreview',
    invalid_invite: 'err.badCode',
    invite_expired: 'err.codeExpired',
    invite_already_used: 'err.codeUsed',
    revoked: 'err.badCode',
    too_many_peers: 'err.full',
    no_address: 'err.full',
    peer_not_found: 'err.notFound',
    invalid_peer_id: 'err.notFound',
    storage_failed: 'err.storage',
    clock_unavailable: 'err.storage',
    invalid_wg_config: 'err.storage',
  };

  let previewConfirm = '', previewToken = 0, lastPreviewAnswer = null, lastPreviewLang = '';
  let issuedTicket = '', clientWg = '', hostWg = '';
  let cachedStatus = null, lastToolSig = '', listSignature = '', unfolded = false;

  const statusOf = () => {
    const polled = tools().homepc;
    if (polled) {
      const sig = JSON.stringify(polled);
      if (sig !== lastToolSig) {
        lastToolSig = sig;
        cachedStatus = polled;
      }
    }
    return cachedStatus || {
      enabled: false,
      running: false,
      stopped_by_protection: false,
      counts: {pending: 0, active: 0, revoked: 0, expired: 0, connected: 0},
      peers: [],
      protection_conflicts: [],
    };
  };

  const run = fn => work('homepc', async () => {
    try { await fn(); }
    catch (error) {
      if (!Object.hasOwn(localErrors, error.code)) throw error;
      notice('homepc', {key: 'homepc.' + localErrors[error.code], tone: 'bad'});
    }
    if (!part('message').matches(':empty')) part('message').scrollIntoView({block: 'nearest'});
  });

  const clearHostProfile = () => {
    hostWg = '';
    part('host-code').textContent = '';
    hide(part('host-box'));
  };

  const wipeSecrets = () => {
    issuedTicket = '';
    clientWg = '';
    part('ticket-code').textContent = '';
    part('client-code').textContent = '';
    part('qr').replaceChildren();
    hide(part('no-qr'));
    part('claim-input').value = '';
    hide(part('invite'));
    hide(part('client'));
    clearHostProfile();
  };

  const cancelPreview = () => {
    previewToken++;
    previewConfirm = '';
    lastPreviewAnswer = null;
    lastPreviewLang = '';
    clearBox(part('review'));
  };

  const clear = () => {
    door.clear();
    unfolded = false;
    cancelPreview();
    wipeSecrets();
    notice('homepc');
  };

  const syncCustom = () => {
    const customOn = part('s-custom').checked;
    part('custom-fields').hidden = !customOn;
    part('port').disabled = !customOn;
    part('protocol').disabled = !customOn;
  };

  const selectedScope = () => scopeBoxes().filter(box => box.checked).map(box => box.value);

  const formatPorts = ports => {
    if (!Array.isArray(ports) || !ports.length) return '—';
    return ports.map(item => item.protocol.toUpperCase() + ' ' + item.port).join(', ');
  };

  const renderPreview = answer => {
    const box = part('review');
    const items = [];
    items.push(node('p', '', text('reviewPorts', {ports: formatPorts(answer.ports)})));
    items.push(node('p', 'hint', text('reviewClosed')));
    const hours = Math.round((Number(answer.ttl_seconds) || 0) / 3600);
    items.push(node('p', 'hint', text('reviewTtl', {hours})));
    const natKey = answer.nat?.mode === 'direct' ? 'nat.direct'
      : answer.nat?.mode === 'own_relay' ? 'nat.relay' : 'nat.needed';
    items.push(node('p', 'hint', text(natKey)));
    items.push(node('div', 'ob-risk', text('reviewRisk')));
    const conflicts = Array.isArray(answer.protection_conflicts) ? answer.protection_conflicts : [];
    const enableBtn = button('homepc.enable', () => {
      if (!previewConfirm || conflicts.length) return;
      const confirm = previewConfirm;
      cancelPreview();
      run(async () => {
        const result = await task('homepc.enable', {confirm});
        if (!panel.open) return;
        cachedStatus = result.status || cachedStatus;
        issuedTicket = result.ticket || '';
        part('ticket-code').textContent = issuedTicket;
        part('invite').hidden = !issuedTicket;
        hide(part('client'));
        render();
        part('invite').scrollIntoView({block: 'nearest'});
      });
    }, 'button primary');
    enableBtn.disabled = !previewConfirm || conflicts.length > 0;
    enableBtn.id = 'ob-homepc-enable';
    const cancelBtn = button('homepc.cancel', cancelPreview, 'button light');
    cancelBtn.id = 'ob-homepc-cancel';
    if (conflicts.length) items.push(node('div', 'ob-risk', text('err.protected')));
    items.push(line(enableBtn, cancelBtn));
    box.replaceChildren(...items);
    box.hidden = false;
    lastPreviewAnswer = answer;
    lastPreviewLang = lang;
  };

  const showPreview = (answer, current) => {
    if (!panel.open || current !== previewToken) return;
    previewConfirm = answer.confirm || '';
    renderPreview(answer);
    part('review').scrollIntoView({block: 'nearest'});
  };

  const showClient = result => {
    if (!panel.open) return;
    clientWg = result.client_wg || '';
    if (result.status) cachedStatus = result.status;
    clearHostProfile();
    part('client-code').textContent = clientWg;
    if (result.qr_svg) {
      part('qr').replaceChildren(picture(result.qr_svg, text('qrAlt')));
      part('qr').hidden = false;
      hide(part('no-qr'));
    } else {
      part('qr').replaceChildren();
      part('qr').hidden = true;
      part('no-qr').hidden = false;
    }
    issuedTicket = '';
    part('ticket-code').textContent = '';
    hide(part('invite'));
    part('client').hidden = !clientWg;
    render();
    part('client').scrollIntoView({block: 'nearest'});
  };

  for (const box of scopeBoxes()) {
    box.addEventListener('change', () => {
      syncCustom();
      cancelPreview();
    });
  }
  for (const btn of panel.querySelectorAll('[data-homepc-hours]')) {
    btn.addEventListener('click', () => {
      part('hours').value = btn.dataset.homepcHours;
      cancelPreview();
    });
  }
  for (const id of ['port', 'protocol', 'label', 'hours', 'endpoint', 'relay']) {
    part(id).addEventListener('input', cancelPreview);
  }

  part('guard-btn')?.addEventListener('click', () => {
    openSection?.('guard');
  });

  part('form').addEventListener('submit', event => {
    event.preventDefault();
    cancelPreview();
    notice('homepc');
    const scope = selectedScope();
    if (!scope.length) return notice('homepc', {key: 'homepc.err.ports', tone: 'bad'});
    const hours = Number(part('hours').value);
    if (!Number.isInteger(hours) || hours < 1 || hours > 720) {
      return notice('homepc', {key: 'homepc.err.ttl', tone: 'bad'});
    }
    const payload = {
      scope,
      label: part('label').value.trim() || text('labelDefault'),
      ttl_seconds: hours * 3600,
    };
    if (scope.includes('custom')) {
      const port = Number(part('port').value);
      if (!Number.isInteger(port) || port < 1 || port > 65535) {
        return notice('homepc', {key: 'homepc.err.port', tone: 'bad'});
      }
      payload.port = port;
      payload.protocol = part('protocol').value;
    }
    const ep = part('endpoint').value.trim();
    const relay = part('relay').value.trim();
    if (ep) payload.endpoint = ep;
    if (relay) payload.relay = relay;
    const current = previewToken;
    run(async () => showPreview(await task('homepc.preview', payload), current));
  });

  part('ticket-copy').addEventListener('click', () => {
    if (issuedTicket) copy('homepc', issuedTicket);
  });
  part('claim-now').addEventListener('click', () => {
    if (!issuedTicket) return;
    const ticket = issuedTicket;
    run(async () => showClient(await task('homepc.claim', {ticket})));
  });
  part('hide').addEventListener('click', () => {
    issuedTicket = '';
    part('ticket-code').textContent = '';
    hide(part('invite'));
  });
  part('client-copy').addEventListener('click', () => {
    if (clientWg) copy('homepc', clientWg);
  });
  part('client-save').addEventListener('click', () => {
    if (clientWg) saveFile({name: 'home-pc-client.conf', content: clientWg});
  });
  part('client-hide').addEventListener('click', () => {
    clientWg = '';
    part('client-code').textContent = '';
    part('qr').replaceChildren();
    hide(part('no-qr'));
    hide(part('client'));
  });
  part('claim-form').addEventListener('submit', event => {
    event.preventDefault();
    const ticket = part('claim-input').value.trim();
    part('claim-input').value = '';
    if (!ticket) return;
    run(async () => showClient(await task('homepc.claim', {ticket})));
  });

  part('host-btn').addEventListener('click', () => run(async () => {
    const result = await task('homepc.wg_host');
    if (!panel.open) return;
    hostWg = result.config || '';
    part('host-code').textContent = hostWg;
    part('host-box').hidden = !hostWg;
  }));
  part('host-copy').addEventListener('click', () => {
    if (hostWg) copy('homepc', hostWg);
  });
  part('host-save').addEventListener('click', () => {
    if (hostWg) saveFile({name: 'home-pc-host.conf', content: hostWg});
  });
  part('host-hide').addEventListener('click', clearHostProfile);
  part('stop').addEventListener('click', () => run(async () => {
    const result = await task('homepc.stop');
    cachedStatus = result.status || null;
    wipeSecrets();
    cancelPreview();
    render();
    notice('homepc', {key: 'homepc.stopped', tone: 'good'});
  }));

  panel.addEventListener('toggle', () => {
    if (!panel.open) return clear();
    syncCustom();
    render();
    run(async () => {
      const result = await task('homepc.status');
      if (!panel.open) return;
      cachedStatus = result;
      render();
    });
  });

  const peerRow = item => {
    const row = node('li', 'ob-guest');
    const title = node('strong', 'ob-name', item.label || item.peer_id);
    const stateText = item.connected
      ? text('stateConnected', {count: item.live_connections || 1})
      : item.state === 'active' ? text('stateActive') : text('statePending');
    const details = [stateText, formatPorts(item.ports), item.peer_ip, text('until', {date: day(item.expires_at)})].join(' · ');
    const revokeBtn = button('homepc.disconnect', () => run(async () => {
      const result = await task('homepc.revoke', {peer_id: item.peer_id});
      cachedStatus = result.status || cachedStatus;
      clearHostProfile();
      render();
      notice('homepc', {key: 'homepc.disconnected', tone: 'good'});
    }), 'button light compact');
    revokeBtn.setAttribute('aria-label', revokeBtn.textContent + ' · ' + title.textContent);
    row.append(title, node('span', 'hint', details), revokeBtn);
    return row;
  };

  function render() {
    if (!panel.open) return;
    door.render();
    const state = statusOf();
    const livePeers = Array.isArray(state.peers)
      ? state.peers.filter(item => item.state === 'pending' || item.state === 'active')
      : [];
    const conflicts = Array.isArray(state.protection_conflicts) ? state.protection_conflicts : [];
    const showProtected = conflicts.length > 0 || Boolean(state.stopped_by_protection);
    part('protected').hidden = !showProtected;
    const protectedMsg = state.stopped_by_protection
      ? text('stoppedByProtection')
      : conflicts.length ? text('err.protected') : '';
    const protectedText = part('protected-text');
    if (protectedText) protectedText.textContent = protectedMsg;
    else part('protected').textContent = protectedMsg;
    if (part('guard-btn')) part('guard-btn').hidden = !showProtected || !openSection;

    if (state.storage_error) {
      notice('homepc', {key: 'homepc.err.storage', tone: 'bad'});
    }

    const counts = state.counts || {};
    part('status').hidden = showProtected;
    part('status').textContent = showProtected
      ? ''
      : (state.files ?? state.running) && livePeers.length
        ? text('statusOpen', {active: counts.active || 0, connected: counts.connected || 0, pending: counts.pending || 0})
        : text('statusClosed');
    part('label').placeholder = text('labelDefault');

    const working = Boolean(state.files ?? state.running);      // `running` is also true for an invitation.
    const hasActiveSection = livePeers.length > 0 || working;
    part('active').hidden = !hasActiveSection;
    // An access that is open must not hide in the folded part. Whoever folds it again has seen it.
    if (hasActiveSection && !unfolded) part('files').open = unfolded = true;
    if (!hasActiveSection || state.stopped_by_protection) clearHostProfile();
    // While access is open, the line above already says how many devices there are.
    const told = !showProtected && working && livePeers.length > 0;
    part('summary').hidden = told || !livePeers.length;
    part('summary').textContent = livePeers.length && !told
      ? text('devicesSummary', {count: livePeers.length, connected: counts.connected || 0})
      : '';
    if (lastPreviewAnswer && previewConfirm && lastPreviewLang !== lang) {
      renderPreview(lastPreviewAnswer);
    }
    const sig = JSON.stringify([wordsNow(), livePeers]);
    if (sig !== listSignature) {
      listSignature = sig;
      part('list').replaceChildren(...livePeers.map(peerRow));
    }
    syncCustom();
  }

  return {render, clear};
}
