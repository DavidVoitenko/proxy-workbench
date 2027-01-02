// Controls for game mode, NAT/UDP check, before/after ping comparison and Minecraft direct rule.
function setupGameUi(refresh) {
  const page = $('page-unblock');
  const section = $('ob-game');
  if (!page || !section) return;
  const el = id => $('ob-game-' + id);
  const label = (key, values) => uiLabel('gameUi.' + key, values);
  const make = (tag, cls = '', text = '') => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    return node;
  };
  const write = (node, text) => {
    if (node && node.textContent !== text) node.textContent = text;
  };
  const list = value => Array.isArray(value) ? value : [];
  const fmtInt = value => new Intl.NumberFormat(lang, {maximumFractionDigits: 0}).format(Math.round(Number(value) || 0));
  const isTabVisible = () => currentTab === 'unblock';

  let gameView = null;
  let lastSession = null, canDevice = false, otherVpn = false;
  let lastOptions = null;
  let lastJobs = [];

  let natJob = '';
  let natBusy = false;
  let natCancelPending = false;
  let natResult = null;
  let natMsg = null; // {tone, key}

  let pingJob = '';
  let pingBusy = false;
  let pingCancelPending = false;
  let pingResult = null;
  let pingMsg = null; // {tone, key}

  let serverJob = '';
  let serverBusy = false;

  let mcMsg = null; // {tone, key}
  let mcLoadedServers = false;

  let inviteBusy = false, inviteUnfolded = false;
  let inviteMsg = null; // {tone, key}
  let createdInvite = null; // kept in memory only
  let factsSig = '';
  let peersSig = '';

  let pollTimer = null;
  let pollBusy = false;

  function hasActivePeers() {
    return list(gameView?.invite?.peers).length > 0;
  }
  function clearPoll() {
    if (pollTimer !== null) {
      clearTimeout(pollTimer);
      pollTimer = null;
    }
  }
  function schedulePoll() {
    const fast = Boolean(natJob || pingJob || serverJob);
    const live = hasActivePeers();
    if (!isTabVisible() || (!fast && !live)) return clearPoll();
    if (pollTimer !== null) return;
    pollTimer = setTimeout(async () => {
      pollTimer = null;
      if (pollBusy || !isTabVisible()) return;
      pollBusy = true;
      try {
        await refresh();
      } catch { /* Retry on next tick. */ }
      finally {
        pollBusy = false;
        schedulePoll();
      }
    }, fast ? 400 : 2000);
  }

  function addFactsRows(target, rows) {
    target.replaceChildren(...rows.filter(Boolean).flatMap(([name, value, tone]) => {
      const dd = make('dd', '', String(value));
      dd.dir = 'auto';
      if (tone) dd.dataset.tone = tone;
      return [make('dt', '', name), dd];
    }));
  }

  function protectedOn() {
    const opts = lastOptions || {};
    // The same three wishes as `closed_wish` of the service, which refuses a look past the server.
    return Boolean(opts.hide_address === true || opts.kill_switch === true || (opts.shield && opts.shield !== 'one'));
  }

  function formatMetrics(stats) {
    if (!stats || typeof stats !== 'object') return label('ping.none');
    if (!stats.ok) return label('ping.noReply');
    // `Number(null)` is 0: what nobody has measured must not become a number.
    const ms = value => Number.isFinite(value) ? label('ms', {value: fmtInt(value)}) : label('ping.none');
    const delay = ms(stats.delay_ms), spread = ms(stats.spread_ms);
    const loss = Number.isFinite(stats.loss_pct) ? `${fmtInt(stats.loss_pct)}%` : label('ping.none');
    return label('ping.metrics', {delay, spread, loss});
  }

  function renderModeAndSilent() {
    const toggle = el('mode');
    const modeNote = el('mode-note');
    const banner = el('silent');
    const silentText = el('silent-text');
    const supported = Boolean(gameView && typeof gameView === 'object');
    section.hidden = !supported;
    const tile = $('ob-ways-game');
    if (tile) tile.hidden = !supported;
    if (!supported) return;

    if (toggle) toggle.checked = Boolean(gameView.enabled);
    if (modeNote) {
      if (gameView.active) {
        write(modeNote, label('mode.active'));
        modeNote.hidden = false;
      } else if (gameView.enabled) {
        write(modeNote, label('mode.saved'));
        modeNote.hidden = false;
      } else {
        modeNote.hidden = true;
        write(modeNote, '');
      }
    }

    const silent = gameView.silent;
    if (banner && silentText) {
      if (silent && typeof silent === 'object') {
        const name = typeof silent.name === 'string' && silent.name ? silent.name : label('silent.unknownServer');
        write(silentText, label(silent.waiting ? 'silent.waiting' : 'silent.text', {name}));
        banner.hidden = false;
        // In the side sheet an open section is a shown one: there it must not stand over the section that a person opened.
        if (!section.closest('#ob-panel-body')) section.open = true;
      } else {
        banner.hidden = true;
        write(silentText, '');
      }
    }
  }

  function renderNat() {
    const run = el('nat-run'), cancel = el('nat-cancel'), pick = el('server-pick');
    const verdict = el('nat-verdict'), facts = el('nat-facts');
    if (!run || !verdict || !facts) return;
    const busy = Boolean(natBusy || natJob);
    const switching = Boolean(serverBusy || serverJob);
    run.disabled = busy || switching;
    cancel.hidden = !busy;
    if (pick) pick.disabled = busy || switching;

    const whole = el('nat-whole'), current = natResult || gameView?.nat || null;
    if (whole) whole.hidden = true;
    if (busy) {
      verdict.dataset.tone = '';
      write(verdict, label('running'));
      facts.hidden = true;
      facts.replaceChildren();
      if (pick) pick.hidden = true;
      return;
    }
    if (natMsg) {
      verdict.dataset.tone = natMsg.tone || '';
      write(verdict, label(natMsg.key));
      facts.hidden = true;
      facts.replaceChildren();
      if (pick) pick.hidden = true;
      return;
    }
    if (!current) {
      verdict.dataset.tone = '';
      write(verdict, '');
      facts.hidden = true;
      facts.replaceChildren();
      if (pick) pick.hidden = true;
      return;
    }
    const kind = current.nat_type;
    const keyMap = {
      cone: ['good', 'nat.cone'],
      unknown: ['warn', 'nat.unknown'],
      symmetric: ['bad', 'nat.symmetric'],
      blocked: ['bad', 'nat.blocked'],
    };
    const [tone, textKey] = keyMap[kind] || ['warn', 'nat.unknown'];
    // A server that suits games is no help while the games themselves go past it.
    const past = current.suitable !== false && lastSession?.phase === 'connected' && lastSession.device !== true;
    // The words about the server are those of the check. One press helps only where this system can do it.
    const press = past && canDevice && !otherVpn, both = press && kind === 'cone' && lastSession.sites !== 'direct';
    verdict.dataset.tone = past ? 'warn' : tone;
    write(verdict, both ? label('nat.pastServer') : [label(textKey), past && lastSession.sites !== 'direct' && uiLabel('unblock.reach.onSystem')].filter(Boolean).join(' '));
    const rows = [
      [label('nat.udp'), label(current.udp ? 'yes' : 'no'), current.udp ? 'good' : 'bad'],
      [label('nat.replies'), fmtInt(current.servers_replied || 0)],
    ];
    if (Number.isFinite(Number(current.elapsed_ms))) {
      rows.push([label('nat.elapsed'), label('ms', {value: fmtInt(current.elapsed_ms)})]);
    }
    addFactsRows(facts, rows);
    facts.hidden = false;
    if (pick) pick.hidden = current.suitable !== false;
    if (whole) whole.hidden = !press;
  }

  function renderPing() {
    const run = el('ping-run'), cancel = el('ping-cancel'), agree = el('ping-agree');
    const note = el('ping-note'), verdict = el('ping-verdict'), facts = el('ping-facts');
    if (!run || !verdict || !facts) return;
    const busy = Boolean(pingBusy || pingJob);
    run.disabled = busy;
    cancel.hidden = !busy;
    const hidden = protectedOn();
    if (el('ping-other')) el('ping-other').hidden = true;
    if (agree) {
      if (hidden) agree.checked = false;
      agree.disabled = hidden || busy;
    }
    if (note) {
      if (hidden) {
        write(note, label('ping.hiddenNote'));
        note.hidden = false;
      } else {
        note.hidden = true;
        write(note, '');
      }
    }
    if (busy) {
      verdict.dataset.tone = '';
      write(verdict, label('running'));
      facts.hidden = true;
      facts.replaceChildren();
      return;
    }
    if (pingMsg) {
      verdict.dataset.tone = pingMsg.tone || '';
      write(verdict, label(pingMsg.key));
      facts.hidden = true;
      facts.replaceChildren();
      return;
    }
    const res = pingResult || gameView?.ping || null;
    if (!res) {
      verdict.dataset.tone = '';
      write(verdict, '');
      facts.hidden = true;
      facts.replaceChildren();
      return;
    }
    const toneMap = {better: 'good', same: '', worse: 'bad', unknown: 'warn'};
    const keyMap = {
      better: 'ping.better',
      same: 'ping.same',
      worse: 'ping.worse',
      unknown: 'ping.unknown',
    };
    // The first half of the comparison is a result of its own, and not too little data.
    const first = res.before_source === 'live' && !res.after && !res.server && res.before?.ok === true;
    verdict.dataset.tone = first ? 'good' : toneMap[res.verdict] || '';
    write(verdict, label(first ? 'ping.saved' : keyMap[res.verdict] || 'ping.unknown'));
    if (el('ping-other')) el('ping-other').hidden = res.verdict !== 'worse';
    const sourceKey = res.before_source === 'live'
      ? 'ping.sourceLive'
      : res.before_source === 'previous'
        ? 'ping.sourcePrevious'
        : 'ping.sourceNone';
    const rows = [
      [label('ping.before'), `${formatMetrics(res.before)} (${label(sourceKey)})`],
    ];
    if (res.direct_note === 'device') {
      rows.push([label('ping.note'), label(res.before_source === 'none' ? 'ping.deviceEmpty' : 'ping.deviceNote')]);
    }
    if (res.after) {
      rows.push([label('ping.after'), formatMetrics(res.after)]);
    }
    if (Number.isFinite(res.delta_ms)) {
      rows.push([label('ping.delta'), label('ms', {value: (res.delta_ms > 0 ? '+' : '') + fmtInt(res.delta_ms)})]);
    }
    addFactsRows(facts, rows);
    facts.hidden = false;
  }

  function renderMinecraft() {
    const mc = gameView?.minecraft;
    const agree = el('mc-agree'), serversBox = el('mc-servers');
    const enable = el('mc-enable'), disable = el('mc-disable'), status = el('mc-status');
    if (!enable || !disable || !status) return;
    if (!mc) {
      status.hidden = true;
      return;
    }
    if (serversBox && !mcLoadedServers) {
      serversBox.value = list(mc.servers).join('\n');
      mcLoadedServers = true;
    }
    enable.hidden = Boolean(mc.enabled);
    disable.hidden = !mc.enabled;
    if (agree) agree.disabled = Boolean(mc.enabled);
    if (mcMsg) {
      status.dataset.tone = mcMsg.tone || '';
      write(status, label(mcMsg.key));
      status.hidden = false;
      return;
    }
    if (!mc.enabled) {
      status.dataset.tone = '';
      write(status, label('mc.off'));
      status.hidden = false;
      return;
    }
    if (mc.waits) {
      status.dataset.tone = 'warn';
      const waitKey = 'mc.wait.' + mc.waits;
      write(status, label(waitKey));
      status.hidden = false;
      return;
    }
    status.dataset.tone = 'good';
    write(status, label('mc.active'));
    status.hidden = false;
  }

  function parseServers() {
    const box = el('mc-servers');
    if (!box) return [];
    return box.value.split(/[\s,;]+/).map(item => item.trim()).filter(Boolean);        // More than the limit is refused with words, not cut in silence.
  }

  function syncInvitePortPlaceholder() {
    const preset = el('invite-preset')?.value || 'minecraft_java';
    const port = el('invite-port');
    if (port) port.placeholder = preset === 'minecraft_bedrock' ? '19132' : '25565';
  }

  function clearCreatedInvite() {
    createdInvite = null;
    factsSig = '';
    const box = el('invite-box'), qr = el('invite-qr');
    const facts = el('invite-facts'), hostWrap = el('invite-host-wrap');
    if (box) box.hidden = true;
    if (qr) {
      qr.hidden = true;
      qr.removeAttribute('src');
      qr.alt = '';
    }
    if (facts) facts.replaceChildren();
    if (hostWrap) hostWrap.open = false;
  }

  function formatPortList(ports) {
    return list(ports).map(rule => `${String(rule.protocol || '').toUpperCase()} ${rule.port}`).join(', ');
  }

  function inviteNatLabel(nat) {
    if (!nat || typeof nat !== 'object') return label('invite.natNeeded');
    if (nat.mode === 'direct') return label('invite.natDirect');
    if (nat.mode === 'own_relay') return label('invite.natRelay');
    return label('invite.natNeeded');
  }

  function renderInvite() {
    const card = el('invite-card');
    if (!card) return;
    syncInvitePortPlaceholder();
    const view = gameView?.invite || null;
    const blockedList = list(view?.blocked_by_protection);
    const blocked = blockedList.length > 0;
    const peers = list(view?.peers);
    const create = el('invite-create'), closeBtn = el('invite-close');
    const agree = el('invite-agree'), blockedNote = el('invite-blocked');
    const blockedWrap = el('invite-blocked-wrap'), openGuard = el('invite-open-guard');
    const status = el('invite-status'), peersBox = el('invite-peers');
    if (!inviteUnfolded && (peers.length || view?.running) && el('invite-files')) el('invite-files').open = inviteUnfolded = true;     // An open access is never hidden.
    const box = el('invite-box'), facts = el('invite-facts');
    const qrImg = el('invite-qr');
    const copyHost = el('invite-copy-host');

    if (create) {
      create.disabled = inviteBusy || blocked;
      write(create, label(inviteBusy ? 'invite.creating' : 'invite.create'));
    }
    if (agree) agree.disabled = inviteBusy || blocked;
    if (closeBtn) {
      closeBtn.hidden = peers.length === 0 && !view?.running;
      closeBtn.disabled = inviteBusy;
    }
    const showBlockedNote = blocked || Boolean(view?.stopped_by_protection);
    if (blockedWrap) blockedWrap.hidden = !showBlockedNote;
    if (openGuard) openGuard.hidden = !blocked;
    if (blockedNote) {
      if (blocked) {
        write(blockedNote, label('invite.blocked'));
        blockedNote.hidden = false;
      } else if (view?.stopped_by_protection) {
        write(blockedNote, label('invite.stoppedByProtection'));
        blockedNote.hidden = false;
      } else {
        blockedNote.hidden = true;
        write(blockedNote, '');
      }
    }
    if (createdInvite && view && (blocked || !peers.some(item => item.peer_id === createdInvite.peer_id))) {
      clearCreatedInvite();
    }
    if (status) {
      if (inviteMsg) {
        status.dataset.tone = inviteMsg.tone || '';
        write(status, label(inviteMsg.key));
        status.hidden = false;
      } else {
        status.dataset.tone = '';
        write(status, '');
        status.hidden = true;
      }
    }
    if (box && facts && qrImg) {
      if (createdInvite) {
        const rows = [];
        if (createdInvite.game_address) rows.push([label('invite.factAddress'), createdInvite.game_address]);
        if (list(createdInvite.ports).length) rows.push([label('invite.factPort'), formatPortList(createdInvite.ports)]);
        rows.push([label('invite.factScope'), label('invite.scopeValue')]);
        rows.push([label('invite.factNat'), inviteNatLabel(createdInvite.nat), createdInvite.nat?.mode === 'direct' ? 'good' : 'warn']);
        const nextFactsSig = JSON.stringify([wordsNow(), rows]);
        if (nextFactsSig !== factsSig) {
          addFactsRows(facts, rows);
          factsSig = nextFactsSig;
        }
        if (createdInvite.qr_svg) {
          const src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(createdInvite.qr_svg);
          if (qrImg.src !== src) qrImg.src = src;
          qrImg.alt = label('invite.qrAlt');
          qrImg.hidden = false;
        } else {
          qrImg.hidden = true;
          qrImg.removeAttribute('src');
        }
        if (copyHost) copyHost.disabled = !createdInvite.host_wg;
        box.hidden = false;
      } else {
        factsSig = '';
        box.hidden = true;
      }
    }
    if (peersBox) {
      if (!peers.length) {
        if (peersSig !== '') {
          peersBox.replaceChildren();
          peersSig = '';
        }
        peersBox.hidden = true;
      } else {
        const running = Boolean(view?.running);
        const nextPeersSig = JSON.stringify([
          lang,
          running,
          inviteBusy,
          peers.map(item => [item.peer_id, item.preset, item.state, item.game_address, item.ports, Boolean(item.connected), Number(item.connections) || 0]),
        ]);
        if (nextPeersSig !== peersSig) {
          peersBox.replaceChildren(...peers.map(item => {
            const li = make('li');
            const info = make('div', 'ob-game-peer-info');
            const edition = label(item.preset === 'minecraft_bedrock' ? 'invite.editionBedrock' : 'invite.editionJava');
            const address = item.game_address || formatPortList(item.ports);
            info.append(make('b', '', label('invite.peerTitle', {edition, address})));
            const stateText = item.connected
              ? label('invite.peerConnected')
              : !running && item.state === 'active'
                ? label('invite.peerStopped')
                : item.connections > 0
                  ? label('invite.peerSeen', {count: fmtInt(item.connections)})
                  : item.state === 'active'
                    ? label('invite.peerWaiting')
                    : label('invite.peerPending');
            const stateNode = make('span', 'ob-game-peer-state', stateText);
            stateNode.dataset.tone = item.connected
              ? 'good'
              : (!running && item.state === 'active')
                ? 'warn'
                : item.connections > 0
                  ? ''
                  : 'warn';
            info.append(stateNode);
            const actions = make('div', 'ob-game-peer-actions');
            const revokeBtn = make('button', 'button light compact', label('invite.revoke'));
            revokeBtn.type = 'button';
            revokeBtn.disabled = inviteBusy;
            revokeBtn.addEventListener('click', () => revokeInvite(item.peer_id));
            actions.append(revokeBtn);
            li.append(info, actions);
            return li;
          }));
          peersSig = nextPeersSig;
        }
        peersBox.hidden = false;
      }
    }
  }

  function errorKey(code, fallback) {
    const map = {
      consent_required: 'err.consent',
      shows_address: 'err.showsAddress',
      not_running: 'err.notRunning',
      no_calls_server: 'err.noServer',
      shield_on: 'err.shieldOn',
      invalid_domain: 'err.invalidDomain',
      too_many_domains: 'err.tooManyDomains',
      blocked_by_protection: 'err.blockedByProtection',
      invalid_port: 'err.invalidPort',
      invalid_endpoint: 'err.invalidEndpoint',
      invalid_relay: 'err.invalidRelay',
      too_many_peers: 'err.tooManyPeers',
      peer_not_found: 'err.peerNotFound',
      invalid_label: 'err.invalidLabel',
      cancelled: 'cancelled',
      busy: 'err.busy',
      job_running: 'err.busy',
    };
    return map[code] || fallback;
  }

  function handleJob(job) {
    if (!job || !job.id) return;
    if (job.id === natJob) {
      if (job.state === 'running') return renderNat();
      natJob = '';
      natCancelPending = false;
      if (job.state === 'done' && job.result && typeof job.result === 'object') {
        natResult = job.result;
        natMsg = null;
      } else {
        natResult = null;
        natMsg = {tone: job.state === 'cancelled' ? '' : 'warn', key: errorKey(job.state === 'cancelled' ? 'cancelled' : job.code, 'nat.failed')};
      }
      renderNat();
      schedulePoll();
    } else if (job.id === pingJob) {
      if (job.state === 'running') return renderPing();
      pingJob = '';
      pingCancelPending = false;
      if (job.state === 'done' && job.result && typeof job.result === 'object') {
        pingResult = job.result;
        pingMsg = null;
      } else {
        pingResult = null;
        pingMsg = {tone: job.state === 'cancelled' ? '' : 'warn', key: errorKey(job.state === 'cancelled' ? 'cancelled' : job.code, 'ping.failed')};
      }
      renderPing();
      schedulePoll();
    } else if (job.id === serverJob) {
      if (job.state === 'running') return renderNat();
      serverJob = '';
      if (job.state === 'done' && job.result?.nat) {
        natResult = job.result.nat;
        natMsg = null;
      } else if (job.state !== 'done') {
        natMsg = {tone: 'warn', key: errorKey(job.state === 'cancelled' ? 'cancelled' : job.code, 'err.noServer')};
      }
      renderNat();
      schedulePoll();
    }
  }

  async function toggleGameMode() {
    const toggle = el('mode');
    if (!toggle) return;
    const enabled = Boolean(toggle.checked);
    toggle.disabled = true;
    try {
      const reply = await api('/api/unblock', {action: 'save_options', game_mode: enabled}, {timeoutMs: 12000});
      if (reply?.ok !== true) {
        toggle.checked = !enabled;
      } else if (gameView) {
        gameView = {...gameView, enabled};
      }
    } catch {
      toggle.checked = !enabled;
    } finally {
      toggle.disabled = false;
      renderModeAndSilent();
    }
  }

  async function runNat() {
    if (natBusy || natJob) return;
    natBusy = true;
    natCancelPending = false;
    natMsg = null;
    natResult = null;
    renderNat();
    try {
      const reply = await api('/api/unblock', {action: 'game.nat'}, {timeoutMs: 15000});
      if (reply?.ok !== true) {
        natMsg = {tone: 'warn', key: errorKey(reply?.code, 'nat.failed')};
        return;
      }
      if (reply.job) {
        natJob = String(reply.job);
        if (natCancelPending) {
          natCancelPending = false;
          api('/api/unblock', {action: 'cancel', job: natJob}).catch(() => {});
        }
        const existing = lastJobs.find(item => item.id === natJob);
        if (existing) handleJob(existing);
        schedulePoll();
      } else if (reply.nat_type) {
        natResult = reply;
      }
    } catch (error) {
      natMsg = {tone: 'warn', key: errorKey(error?.code, 'nat.failed')};
    } finally {
      natBusy = false;
      renderNat();
    }
  }

  async function switchGameServer() {
    if (serverBusy || serverJob) return;
    serverBusy = true;
    natMsg = null;
    renderNat();
    try {
      const reply = await api('/api/unblock', {action: 'game.server'}, {timeoutMs: 25000});
      if (reply?.ok !== true) {
        natMsg = {tone: 'warn', key: errorKey(reply?.code, 'err.noServer')};
        return;
      }
      if (reply.job) {
        serverJob = String(reply.job);
        const existing = lastJobs.find(item => item.id === serverJob);
        if (existing) handleJob(existing);
        schedulePoll();
      } else if (reply.nat) {
        natResult = reply.nat;
      }
    } catch (error) {
      natMsg = {tone: 'warn', key: errorKey(error?.code, 'err.noServer')};
    } finally {
      serverBusy = false;
      renderNat();
    }
  }

  async function runPing() {
    if (pingBusy || pingJob) return;
    const agree = Boolean(el('ping-agree')?.checked) && !protectedOn();
    pingBusy = true;
    pingCancelPending = false;
    pingMsg = null;
    pingResult = null;
    renderPing();
    try {
      const reply = await api('/api/unblock', {action: 'game.ping', agree}, {timeoutMs: 20000});
      if (reply?.ok !== true) {
        pingMsg = {tone: 'warn', key: errorKey(reply?.code, 'ping.failed')};
        return;
      }
      if (reply.job) {
        pingJob = String(reply.job);
        if (pingCancelPending) {
          pingCancelPending = false;
          api('/api/unblock', {action: 'cancel', job: pingJob}).catch(() => {});
        }
        const existing = lastJobs.find(item => item.id === pingJob);
        if (existing) handleJob(existing);
        schedulePoll();
      } else if (reply.verdict) {
        pingResult = reply;
      }
    } catch (error) {
      pingMsg = {tone: 'warn', key: errorKey(error?.code, 'ping.failed')};
    } finally {
      pingBusy = false;
      renderPing();
    }
  }

  async function answerSilent(choice) {
    try {
      const reply = await api('/api/unblock', {action: 'game.answer', choice}, {timeoutMs: 12000});
      if (reply?.ok === true && gameView) {
        if (choice === 'wait' && gameView.silent) {
          gameView = {...gameView, silent: {...gameView.silent, waiting: true}, holds: true};
        } else if (choice === 'switch') {
          gameView = {...gameView, silent: null, holds: false};
        }
        renderModeAndSilent();
      }
    } catch { /* Keep current view until state refresh. */ }
  }

  async function setMinecraft(enabled) {
    const agree = Boolean(el('mc-agree')?.checked);
    mcMsg = null;
    if (enabled && !agree) {
      mcMsg = {tone: 'warn', key: 'err.consent'};
      renderMinecraft();
      el('mc-agree')?.focus();
      return;
    }
    const payload = {action: 'game.minecraft', enabled, agree: enabled ? true : false, servers: parseServers()};
    try {
      const reply = await api('/api/unblock', payload, {timeoutMs: 12000});
      if (reply?.ok !== true) {
        mcMsg = {tone: 'warn', key: errorKey(reply?.code, 'mc.failed')};
        renderMinecraft();
        return;
      }
      if (gameView) {
        gameView = {...gameView, minecraft: reply};
      }
      mcLoadedServers = true;
      renderMinecraft();
    } catch (error) {
      mcMsg = {tone: 'warn', key: errorKey(error?.code, 'mc.failed')};
      renderMinecraft();
    }
  }

  async function copyInviteText(text) {
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      inviteMsg = {tone: 'good', key: 'invite.copied'};
    } catch {
      inviteMsg = {tone: 'warn', key: 'invite.copyFailed'};
    }
    renderInvite();
  }

  async function createInvite() {
    if (inviteBusy) return;
    const agree = Boolean(el('invite-agree')?.checked);
    inviteMsg = null;
    if (!agree) {
      inviteMsg = {tone: 'warn', key: 'err.consent'};
      renderInvite();
      el('invite-agree')?.focus();
      return;
    }
    const preset = el('invite-preset')?.value || 'minecraft_java';
    const portEl = el('invite-port');
    const rawPort = (portEl?.value || '').trim();
    if (portEl?.validity?.badInput || (rawPort && !/^\d+$/.test(rawPort))) {
      inviteMsg = {tone: 'warn', key: 'err.invalidPort'};
      renderInvite();
      portEl?.focus();
      return;
    }
    let port = null;
    if (rawPort) {
      const parsed = Number(rawPort);
      if (!Number.isInteger(parsed) || parsed < 1 || parsed > 65535) {
        inviteMsg = {tone: 'warn', key: 'err.invalidPort'};
        renderInvite();
        portEl?.focus();
        return;
      }
      port = parsed;
    }
    const endpoint = (el('invite-endpoint')?.value || '').trim() || null;
    inviteBusy = true;
    renderInvite();
    try {
      const reply = await api('/api/unblock', {
        action: 'game.invite.create',
        preset,
        port,
        endpoint,
        agree: true,
      }, {timeoutMs: 20000});
      if (reply?.ok !== true) {
        inviteMsg = {tone: 'warn', key: errorKey(reply?.code, 'invite.failed')};
        return;
      }
      createdInvite = reply;
      if (gameView && reply.invite) gameView = {...gameView, invite: reply.invite};
      inviteMsg = {tone: 'good', key: 'invite.created'};
    } catch (error) {
      inviteMsg = {tone: 'warn', key: errorKey(error?.code, 'invite.failed')};
    } finally {
      inviteBusy = false;
      renderInvite();
      schedulePoll();
    }
  }

  async function revokeInvite(peerId) {
    if (inviteBusy || !peerId) return;
    inviteBusy = true;
    inviteMsg = null;
    renderInvite();
    try {
      const reply = await api('/api/unblock', {action: 'game.invite.revoke', peer_id: peerId}, {timeoutMs: 12000});
      if (reply?.ok !== true) {
        inviteMsg = {tone: 'warn', key: errorKey(reply?.code, 'invite.failed')};
        return;
      }
      if (createdInvite?.peer_id === peerId) clearCreatedInvite();
      if (gameView && reply.invite) gameView = {...gameView, invite: reply.invite};
      inviteMsg = {tone: '', key: 'invite.revoked'};
    } catch (error) {
      inviteMsg = {tone: 'warn', key: errorKey(error?.code, 'invite.failed')};
    } finally {
      inviteBusy = false;
      renderInvite();
      schedulePoll();
    }
  }

  async function closeInviteAccess() {
    if (inviteBusy) return;
    inviteBusy = true;
    inviteMsg = null;
    renderInvite();
    try {
      const reply = await api('/api/unblock', {action: 'game.invite.close'}, {timeoutMs: 12000});
      if (reply?.ok !== true) {
        inviteMsg = {tone: 'warn', key: errorKey(reply?.code, 'invite.failed')};
        return;
      }
      clearCreatedInvite();
      if (gameView && reply.invite) gameView = {...gameView, invite: reply.invite};
      inviteMsg = {tone: '', key: 'invite.closed'};
    } catch (error) {
      inviteMsg = {tone: 'warn', key: errorKey(error?.code, 'invite.failed')};
    } finally {
      inviteBusy = false;
      renderInvite();
      schedulePoll();
    }
  }

  function applyState(reply) {
    gameView = reply.game || null;
    lastSession = reply.session || null;
    canDevice = reply.capabilities?.device === true;
    otherVpn = reply.truth?.other_vpn === true;
    lastOptions = reply.options || null;
    lastJobs = list(reply.jobs);
    for (const job of lastJobs) handleJob(job);
    renderModeAndSilent();
    renderNat();
    renderPing();
    renderMinecraft();
    renderInvite();
    schedulePoll();
  }

  // One port by invitation comes first. The WireGuard files stay for those who use them, folded below.
  (function invitesByDoor() {
    const card = el('invite-card'), title = $('ob-game-invite-title');
    if (!card || !title || !$('ob-homepc')) return;
    const said = (node, key) => {
      node.dataset.i18n = key;
      node.textContent = t(key);
      return node;
    };
    const files = make('details'), actions = make('div', 'ob-actions');
    files.id = 'ob-game-invite-files';
    files.append(said(make('summary'), 'workspace.unblock.door.files'), ...[...card.childNodes].filter(node => node !== title));
    for (const [id, cls, key, detail] of [['friend', 'button primary', 'workspace.gameUi.invite.friend', {kind: 'minecraft_java'}],
      ['join', 'button light', 'workspace.unblock.door.have', {join: true}]]) {
      const open = said(make('button', cls + ' ob-net-btn'), key);
      open.type = 'button';
      open.id = 'ob-game-invite-' + id;
      open.dataset.obOpen = 'homepc';
      open.addEventListener('click', () => document.dispatchEvent(new CustomEvent('pwb:door', {detail})));
      actions.append(open);
    }
    card.append(said(make('p', 'hint'), 'workspace.gameUi.invite.lead'), actions, files);
  })();

  el('mode')?.addEventListener('change', toggleGameMode);
  el('nat-run')?.addEventListener('click', runNat);
  el('nat-cancel')?.addEventListener('click', () => {
    if (natJob) api('/api/unblock', {action: 'cancel', job: natJob}).catch(() => {});
    else if (natBusy) natCancelPending = true;
  });
  el('server-pick')?.addEventListener('click', switchGameServer);
  el('nat-whole')?.addEventListener('click', () => $('ob-device-switch')?.click());
  el('ping-run')?.addEventListener('click', runPing);
  el('ping-cancel')?.addEventListener('click', () => {
    if (pingJob) api('/api/unblock', {action: 'cancel', job: pingJob}).catch(() => {});
    else if (pingBusy) pingCancelPending = true;
  });
  el('silent-switch')?.addEventListener('click', () => answerSilent('switch'));
  el('silent-wait')?.addEventListener('click', () => answerSilent('wait'));
  el('silent-stop')?.addEventListener('click', () => {
    api('/api/unblock', {action: 'stop'}, {timeoutMs: 12000}).catch(() => {});
  });
  el('mc-enable')?.addEventListener('click', () => setMinecraft(true));
  el('mc-disable')?.addEventListener('click', () => setMinecraft(false));
  el('invite-preset')?.addEventListener('change', syncInvitePortPlaceholder);
  el('invite-create')?.addEventListener('click', createInvite);
  el('invite-close')?.addEventListener('click', closeInviteAccess);
  el('invite-copy-link')?.addEventListener('click', () => copyInviteText(createdInvite?.link || ''));
  el('invite-copy-wg')?.addEventListener('click', () => copyInviteText(createdInvite?.client_wg || ''));
  el('invite-copy-host')?.addEventListener('click', () => copyInviteText(createdInvite?.host_wg || ''));
  el('invite-hide')?.addEventListener('click', () => {
    clearCreatedInvite();
    inviteMsg = null;
    renderInvite();
  });

  document.addEventListener('pwb:language', () => {
    renderModeAndSilent();
    renderNat();
    renderPing();
    renderMinecraft();
    renderInvite();
  });
  section.addEventListener?.('toggle', () => {
    if (!section.open && createdInvite) {
      clearCreatedInvite();
      renderInvite();
    }
  });
  document.addEventListener('pwb:tab', () => {
    if (!isTabVisible()) {
      clearPoll();
      if (createdInvite) {
        clearCreatedInvite();
        renderInvite();
      }
    } else schedulePoll();
  });
  window.addEventListener('pagehide', clearPoll);
  return {applyState};
}
