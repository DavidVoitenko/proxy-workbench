// Controls for game mode, NAT/UDP check, before/after ping comparison and Minecraft direct rule.
// Chains onto beforeUnblockApi / afterUnblockApi without touching network-ui.js.
function setupGameUi() {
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
  let lastSession = null;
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

  let pollTimer = null;
  let pollBusy = false;

  function clearPoll() {
    if (pollTimer !== null) {
      clearTimeout(pollTimer);
      pollTimer = null;
    }
  }
  function schedulePoll() {
    if (!isTabVisible() || !(natJob || pingJob || serverJob)) return clearPoll();
    if (pollTimer !== null) return;
    pollTimer = setTimeout(async () => {
      pollTimer = null;
      if (pollBusy || !isTabVisible()) return;
      pollBusy = true;
      try {
        await api('/api/unblock', {action: 'state'}, {timeoutMs: 12000});
      } catch { /* Retry on next tick. */ }
      finally {
        pollBusy = false;
        schedulePoll();
      }
    }, 400);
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
    return Boolean(opts.hide_address === true || (opts.shield && opts.shield !== 'one'));
  }

  function formatMetrics(stats) {
    if (!stats || typeof stats !== 'object') return label('ping.none');
    if (!stats.ok) return label('ping.noReply');
    const delay = Number.isFinite(Number(stats.delay_ms)) ? `${fmtInt(stats.delay_ms)} ms` : label('ping.none');
    const spread = Number.isFinite(Number(stats.spread_ms)) ? `${fmtInt(stats.spread_ms)} ms` : label('ping.none');
    const loss = Number.isFinite(Number(stats.loss_pct)) ? `${fmtInt(stats.loss_pct)}%` : label('ping.none');
    return label('ping.metrics', {delay, spread, loss});
  }

  function renderModeAndSilent() {
    const toggle = el('mode');
    const modeNote = el('mode-note');
    const banner = el('silent');
    const silentText = el('silent-text');
    const supported = Boolean(gameView && typeof gameView === 'object');
    section.hidden = !supported;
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
        section.open = true;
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

    const current = natResult || gameView?.nat || null;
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
    verdict.dataset.tone = tone;
    write(verdict, label(textKey));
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
  }

  function renderPing() {
    const run = el('ping-run'), cancel = el('ping-cancel'), agree = el('ping-agree');
    const note = el('ping-note'), verdict = el('ping-verdict'), facts = el('ping-facts');
    if (!run || !verdict || !facts) return;
    const busy = Boolean(pingBusy || pingJob);
    run.disabled = busy;
    cancel.hidden = !busy;
    const hidden = protectedOn();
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
    verdict.dataset.tone = toneMap[res.verdict] || '';
    write(verdict, label(keyMap[res.verdict] || 'ping.unknown'));
    const sourceKey = res.before_source === 'live'
      ? 'ping.sourceLive'
      : res.before_source === 'previous'
        ? 'ping.sourcePrevious'
        : 'ping.sourceNone';
    const rows = [
      [label('ping.before'), `${formatMetrics(res.before)} (${label(sourceKey)})`],
    ];
    if (res.direct_note === 'device') {
      rows.push([label('ping.note'), label('ping.deviceNote')]);
    }
    if (res.after) {
      rows.push([label('ping.after'), formatMetrics(res.after)]);
    }
    if (Number.isFinite(Number(res.delta_ms))) {
      const sign = Number(res.delta_ms) > 0 ? '+' : '';
      rows.push([label('ping.delta'), `${sign}${fmtInt(res.delta_ms)} ms`]);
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
    return box.value.split(/[\s,;]+/).map(item => item.trim()).filter(Boolean).slice(0, 20);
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

  function applyState(reply) {
    gameView = reply.game || null;
    lastSession = reply.session || null;
    lastOptions = reply.options || null;
    lastJobs = list(reply.jobs);
    for (const job of lastJobs) handleJob(job);
    renderModeAndSilent();
    renderNat();
    renderPing();
    renderMinecraft();
    schedulePoll();
  }

  const prevBefore = beforeUnblockApi;
  beforeUnblockApi = body => {
    const sent = typeof prevBefore === 'function' ? prevBefore(body) : body;
    if (!sent || typeof sent !== 'object' || !gameView || sent.without_server === true) return sent;
    if ((sent.action === 'start' || sent.action === 'auto.start') && !('game_mode' in sent)) {
      return {...sent, game_mode: Boolean(gameView.enabled)};
    }
    return sent;
  };

  const prevAfter = afterUnblockApi;
  afterUnblockApi = (sent, reply) => {
    if (typeof prevAfter === 'function') prevAfter(sent, reply);
    if (!reply || typeof reply !== 'object') return;
    if (sent?.action === 'state' && reply.ok === true) {
      applyState(reply);
    }
  };

  el('mode')?.addEventListener('change', toggleGameMode);
  el('nat-run')?.addEventListener('click', runNat);
  el('nat-cancel')?.addEventListener('click', () => {
    if (natJob) api('/api/unblock', {action: 'cancel', job: natJob}).catch(() => {});
    else if (natBusy) natCancelPending = true;
  });
  el('server-pick')?.addEventListener('click', switchGameServer);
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

  document.addEventListener('pwb:language', () => {
    renderModeAndSilent();
    renderNat();
    renderPing();
    renderMinecraft();
  });
  document.addEventListener('pwb:tab', () => {
    if (!isTabVisible()) clearPoll();
    else schedulePoll();
  });
  window.addEventListener('pagehide', clearPoll);
}
