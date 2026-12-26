// 4.5.0 desktop controls for network checks, optional modes, pre-connect conflicts,
// click-only OONI links and antivirus inspection guidance.
const NET_MODE_KEYS = ['weak_link', 'strict_network', 'two_paths'];
const NET_SUGGEST_KEY = 'proxy-workbench-net-suggest-dismissed-v1';
const NET_VIDEO_MAX = 8000000;

let beforeUnblockApi = null;
let afterUnblockApi = null;

function setupNetworkUi() {
  const page = $('page-unblock');
  if (!page) return;
  const el = id => $('ob-' + id);
  const netLabel = (key, values) => uiLabel('netUi.' + key, values);
  const make = (tag, cls = '', text = '') => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    return node;
  };
  const write = (node, text) => {
    if (node && node.textContent !== text) node.textContent = text;
  };
  const cleanText = (value, maxLen = 400) => {
    if (typeof value !== 'string') return '';
    return value.replace(/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g, ' ').trim().slice(0, maxLen);
  };
  const list = value => Array.isArray(value) ? value : [];
  const fmtNum = (value, digits = 1) => new Intl.NumberFormat(lang, {maximumFractionDigits: digits}).format(Number(value) || 0);
  const fmtBytes = bytes => {
    const value = Math.max(0, Number(bytes) || 0);
    if (value >= 1000000) return new Intl.NumberFormat(lang, {style: 'unit', unit: 'megabyte', unitDisplay: 'short', maximumFractionDigits: 1}).format(value / 1000000);
    if (value >= 1000) return new Intl.NumberFormat(lang, {style: 'unit', unit: 'kilobyte', unitDisplay: 'short', maximumFractionDigits: 0}).format(value / 1000);
    return new Intl.NumberFormat(lang, {style: 'unit', unit: 'byte', unitDisplay: 'short', maximumFractionDigits: 0}).format(value);
  };
  const isTabVisible = () => currentTab === 'unblock';
  const hasModes = view => Boolean(view?.options && NET_MODE_KEYS.some(key => key in view.options));

  let netView = null;
  let heroPlaced = false;
  let modesDirty = false;
  let routesSubmitPending = false;
  let routesSubmitTimer = null;
  let internalSave = false;

  function placeInHero() {
    if (heroPlaced || !page.classList.contains('ob-ready')) return;
    const textCol = el('hero')?.querySelector('.ob-hero-text');
    const conflict = el('net-conflict');
    const suggest = el('net-suggest');
    const anchor = el('tile-country');
    if (!textCol || !conflict || !suggest) return;
    // Keep the left Connect button untouched; place calm notices inside the text column.
    if (anchor && anchor.parentNode === textCol) {
      anchor.after(conflict, suggest);
    } else {
      textCol.append(conflict, suggest);
    }
    heroPlaced = true;
  }

  // Poll timer shared across active network-ui jobs.
  let pollTimer = null;
  let pollBusy = false;

  // Video check state
  let videoJob = '';
  let videoStarting = false;
  let videoCancelPending = false;
  let videoState = null; // {tone, key, text, result}

  // VPN check state
  let vpnJob = '';
  let vpnStarting = false;
  let vpnCancelPending = false;
  let vpnState = null; // {tone, key, text, report, show}

  // Conflicts state
  let conflictSeq = 0;
  let conflictJob = '';
  let conflictBusy = false;
  let conflictChecked = false;
  let conflictResult = null;
  let lastIdle = false;

  // Suggestion state
  let suggestBusy = false;
  let suggestResult = null; // {mode, hourly, saved}
  let suggestLastConnectedAt = 0;
  let suggestLastFailureKey = '';

  // OONI & antivirus state
  let diagnoseJob = '';
  let lastOoni = null; // {url, domain}
  let repairJob = '';
  let lastAntivirus = null; // {advice, products}

  const readDismissed = () => {
    try {
      const raw = localStorage.getItem(NET_SUGGEST_KEY);
      if (!raw || raw.length > 256) return new Set();
      const parsed = JSON.parse(raw);
      if (!Array.isArray(parsed)) return new Set();
      return new Set(parsed.filter(item => item === 'weak_link' || item === 'strict_network'));
    } catch { return new Set(); }
  };
  const saveDismissed = mode => {
    const next = readDismissed();
    next.add(mode);
    try { localStorage.setItem(NET_SUGGEST_KEY, JSON.stringify([...next])); } catch { /* Storage unavailable. */ }
  };

  function clearPoll() {
    if (pollTimer !== null) {
      clearTimeout(pollTimer);
      pollTimer = null;
    }
  }
  function schedulePoll() {
    if (!isTabVisible() || !(videoJob || vpnJob || conflictJob || diagnoseJob || repairJob)) return clearPoll();
    if (pollTimer !== null) return;
    pollTimer = setTimeout(async () => {
      pollTimer = null;
      if (pollBusy || !isTabVisible()) return;
      pollBusy = true;
      try {
        await api('/api/unblock', {action: 'state'}, {timeoutMs: 12000});
      } catch { /* Retry on next poll if still waiting. */ }
      finally {
        pollBusy = false;
        schedulePoll();
      }
    }, 400);
  }
  function stopTimers() {
    clearPoll();
    if (routesSubmitTimer !== null) {
      clearTimeout(routesSubmitTimer);
      routesSubmitTimer = null;
    }
    routesSubmitPending = false;
  }

  function validateOoniUrl(raw) {
    if (typeof raw !== 'string' || raw.length > 512) return null;
    let parsed;
    try { parsed = new URL(raw); } catch { return null; }
    if (parsed.protocol !== 'https:' || parsed.origin !== 'https://explorer.ooni.org' || parsed.pathname !== '/search') return null;
    const domain = cleanText(parsed.searchParams.get('domain') || '', 253);
    if (!domain || !/^[a-z0-9.-]+$/i.test(domain) || !domain.includes('.')) return null;
    return {url: parsed.href, domain};
  }

  function addFactsRows(target, rows) {
    target.replaceChildren(...rows.filter(Boolean).flatMap(([name, value, tone]) => {
      const dd = make('dd', '', String(value));
      dd.dir = 'auto';
      if (tone) dd.dataset.tone = tone;
      return [make('dt', '', name), dd];
    }));
  }

  // ---- 1. Video check --------------------------------------------------------

  function renderVideo() {
    const run = el('video-run'), cancel = el('video-cancel'), prog = el('video-progress');
    const bar = el('video-bar'), bytes = el('video-bytes'), verdict = el('video-verdict');
    const details = el('video-details'), facts = el('video-facts');
    if (!run || !verdict) return;
    const busy = Boolean(videoStarting || videoJob);
    run.disabled = busy;
    cancel.hidden = !busy;
    prog.hidden = !videoJob;
    if (videoJob) {
      const job = list(netView?.jobs).find(item => item.id === videoJob);
      const done = Math.max(0, Number(job?.done) || 0);
      const total = Math.max(1, Number(job?.total) || NET_VIDEO_MAX);
      bar.max = total;
      bar.value = Math.min(done, total);
      write(bytes, netLabel('video.progress', {done: fmtBytes(done), total: fmtBytes(total)}));
      verdict.dataset.tone = '';
      write(verdict, netLabel('running'));
      details.hidden = true;
      return;
    }
    if (videoStarting) {
      verdict.dataset.tone = '';
      write(verdict, netLabel('running'));
      details.hidden = true;
      return;
    }
    if (!videoState) {
      verdict.dataset.tone = '';
      write(verdict, '');
      details.hidden = true;
      facts.replaceChildren();
      return;
    }
    verdict.dataset.tone = videoState.tone || '';
    write(verdict, videoState.key ? netLabel(videoState.key) : (videoState.text || ''));
    const res = videoState.result;
    if (res && typeof res === 'object' && Number.isFinite(Number(res.bytes))) {
      addFactsRows(facts, [
        [netLabel('video.speed'), netLabel('video.mbps', {value: fmtNum(res.mbps, Number(res.mbps) < 10 ? 2 : 1)})],
        [netLabel('video.pause'), netLabel('video.ms', {value: fmtNum(Math.round(Number(res.max_pause_ms) || 0), 0)})],
        [netLabel('video.loaded'), fmtBytes(res.bytes)],
      ]);
      details.hidden = false;
    } else {
      details.hidden = true;
      facts.replaceChildren();
    }
  }

  function finishVideoError(code) {
    const map = {
      not_running: 'video.notRunning',
      shield_on: 'video.shieldOn',
      busy: 'video.busy',
      job_running: 'video.busy',
      cancelled: 'cancelled',
    };
    videoState = {tone: code === 'cancelled' ? '' : 'warn', key: map[code] || 'video.failed', result: null};
    renderVideo();
  }

  function handleVideoJob(job) {
    if (!job || job.id !== videoJob) return;
    if (job.state === 'running') {
      renderVideo();
      return;
    }
    videoJob = '';
    videoCancelPending = false;
    if (job.state === 'done' && job.result && typeof job.result === 'object') {
      const status = job.result.status;
      if (status === 'ok' || status === 'slow' || status === 'stalls') {
        const tone = status === 'ok' ? 'good' : status === 'slow' ? 'warn' : 'bad';
        videoState = {tone, key: 'video.' + status, result: job.result};
      } else {
        videoState = {tone: 'warn', key: 'video.failed', result: null};
      }
      renderVideo();
    } else {
      finishVideoError(job.state === 'cancelled' ? 'cancelled' : job.code);
    }
    schedulePoll();
  }

  async function runVideoCheck() {
    if (videoStarting || videoJob) return;
    videoStarting = true;
    videoCancelPending = false;
    videoState = null;
    el('video-details').open = false;
    renderVideo();
    try {
      const reply = await api('/api/unblock', {action: 'check.video'}, {timeoutMs: 20000});
      if (reply?.ok !== true) {
        finishVideoError(reply?.code);
        return;
      }
      if (reply.job) {
        videoJob = String(reply.job);
        if (videoCancelPending) {
          videoCancelPending = false;
          api('/api/unblock', {action: 'cancel', job: videoJob}).catch(() => {});
        }
        renderVideo();
        schedulePoll();
        // Check immediately in case state already holds this job.
        const existing = list(netView?.jobs).find(item => item.id === videoJob);
        if (existing) handleVideoJob(existing);
      } else if (reply.status) {
        const tone = reply.status === 'ok' ? 'good' : reply.status === 'slow' ? 'warn' : 'bad';
        videoState = {tone, key: 'video.' + reply.status, result: reply};
      }
    } catch (error) {
      finishVideoError(error?.code);
    } finally {
      videoStarting = false;
      renderVideo();
    }
  }

  function cancelVideoCheck() {
    if (videoJob) {
      api('/api/unblock', {action: 'cancel', job: videoJob}).catch(() => {});
      return;
    }
    if (videoStarting) videoCancelPending = true;
  }

  // ---- 2. Network modes & one-time suggestion --------------------------------

  function modeCheckboxes() {
    return {
      weak_link: el('weak-link'),
      strict_network: el('strict-network'),
      two_paths: el('two-paths'),
    };
  }

  function renderModes() {
    const group = el('net-modes'), note = el('net-modes-note');
    if (!group || !note) return;
    const supported = hasModes(netView);
    group.hidden = !supported;
    if (!supported) return;
    const opts = netView.options || {};
    const boxes = modeCheckboxes();
    if (!modesDirty) {
      for (const key of NET_MODE_KEYS) {
        if (boxes[key]) boxes[key].checked = opts[key] === true;
      }
    }
    const session = netView.session || {};
    const activeNames = [];
    if (session.weak_link) activeNames.push(netLabel('modes.weakTitle'));
    if (session.strict_network) activeNames.push(netLabel('modes.strictTitle'));
    if (session.two_paths) activeNames.push(netLabel('modes.twoTitle'));
    const protectedOn = Boolean(opts.hide_address === true || (opts.shield && opts.shield !== 'one') ||
      (Array.isArray(opts.chain) && opts.chain.length > 0) ||
      ['double', 'sealed', 'tor', 'chain'].includes(session.way));
    const lines = [];
    if (activeNames.length) lines.push(netLabel('modes.activeNow', {modes: activeNames.join(', ')}));
    if (protectedOn) lines.push(netLabel('modes.protectedNote'));
    if (modesDirty && session.phase === 'connected') lines.push(netLabel('modes.nextConnect'));
    note.hidden = !lines.length;
    write(note, lines.join(' '));
  }

  function renderSuggest() {
    placeInHero();
    const box = el('net-suggest');
    if (!box) return;
    if (!suggestResult || !hasModes(netView)) {
      box.hidden = true;
      box.replaceChildren();
      return;
    }
    const {mode, hourly, saved} = suggestResult;
    if (saved) {
      box.replaceChildren(make('p', '', netLabel('suggest.saved')));
      box.hidden = false;
      return;
    }
    const title = mode === 'weak_link' ? netLabel('suggest.weakTitle') : netLabel('suggest.strictTitle');
    let detail;
    if (mode === 'weak_link') {
      const from = Number(hourly?.normal?.probes);
      const to = Number(hourly?.weak_link?.probes);
      detail = (Number.isFinite(from) && Number.isFinite(to) && from > 0 && to > 0)
        ? netLabel('suggest.weakDetail', {from: fmtNum(from, 0), to: fmtNum(to, 0)})
        : netLabel('suggest.weakDetailSimple');
    } else {
      detail = netLabel('suggest.strictDetail');
    }
    const actions = make('div', 'ob-actions');
    const accept = make('button', 'button primary compact', netLabel('suggest.accept'));
    accept.type = 'button';
    accept.id = 'ob-net-suggest-accept';
    accept.addEventListener('click', () => acceptSuggestion(mode));
    const dismiss = make('button', 'button light compact', netLabel('suggest.dismiss'));
    dismiss.type = 'button';
    dismiss.id = 'ob-net-suggest-dismiss';
    dismiss.addEventListener('click', () => {
      saveDismissed(mode);
      suggestResult = null;
      renderSuggest();
    });
    actions.append(accept, dismiss);
    box.replaceChildren(make('b', '', title), make('p', '', detail), actions);
    box.hidden = false;
  }

  async function acceptSuggestion(mode) {
    if (suggestBusy || (mode !== 'weak_link' && mode !== 'strict_network')) return;
    suggestBusy = true;
    internalSave = true;
    try {
      const reply = await api('/api/unblock', {action: 'save_options', [mode]: true}, {timeoutMs: 15000});
      if (reply?.ok === true) {
        const box = modeCheckboxes()[mode];
        if (box) box.checked = true;
        modesDirty = false;
        suggestResult = {mode, hourly: null, saved: true};
        renderSuggest();
        api('/api/unblock', {action: 'state'}, {timeoutMs: 10000}).catch(() => {});
      }
    } catch { /* Keep the offer visible if save failed. */ }
    finally {
      internalSave = false;
      suggestBusy = false;
    }
  }

  async function checkSuggestion() {
    if (!hasModes(netView) || !isTabVisible() || suggestBusy) return;
    if (suggestResult && !suggestResult.saved) return;
    const session = netView.session || {};
    const auto = netView.auto || {};
    const opts = netView.options || {};
    const dismissed = readDismissed();
    const connected = session.phase === 'connected';
    const failedIdle = session.phase === 'stopped' && !session.running && !auto.running && !netView.restoring && !netView.returning;
    let shouldAsk = false;
    if (connected && !opts.weak_link && !dismissed.has('weak_link')) {
      const now = Date.now();
      if (now - suggestLastConnectedAt >= 30000) {
        suggestLastConnectedAt = now;
        shouldAsk = true;
      }
    } else if (failedIdle && !opts.strict_network && !dismissed.has('strict_network')) {
      const failureKey = [session.code || '', auto.code || ''].join(':');
      if (failureKey !== ':' && failureKey !== suggestLastFailureKey) {
        suggestLastFailureKey = failureKey;
        shouldAsk = true;
      }
    }
    if (!shouldAsk) return;
    suggestBusy = true;
    try {
      const reply = await api('/api/unblock', {action: 'network.suggest'}, {timeoutMs: 8000});
      const mode = reply?.suggestion;
      if (reply?.ok === true && (mode === 'weak_link' || mode === 'strict_network') && !dismissed.has(mode) && !netView?.options?.[mode]) {
        suggestResult = {mode, hourly: reply.hourly || null, saved: false};
        renderSuggest();
      }
    } catch { /* Suggestion is optional and must never disturb the user. */ }
    finally { suggestBusy = false; }
  }

  // ---- 3. Pre-connect conflicts ----------------------------------------------

  function renderConflicts() {
    placeInHero();
    const box = el('net-conflict');
    if (!box) return;
    if (!conflictResult || !conflictResult.code) {
      box.hidden = true;
      box.replaceChildren();
      return;
    }
    const {code, name, proxy} = conflictResult;
    const cleanName = cleanText(name, 80);
    let text;
    if (code === 'other_vpn') {
      if (proxy && cleanName) text = netLabel('conflicts.otherVpnProxyNamed', {name: cleanName});
      else if (proxy) text = netLabel('conflicts.otherVpnProxy');
      else if (cleanName) text = netLabel('conflicts.otherVpnNamed', {name: cleanName});
      else text = netLabel('conflicts.otherVpn');
    } else if (code === 'other_proxy') {
      text = netLabel('conflicts.otherProxy');
    } else {
      text = netLabel('conflicts.unknown');
    }
    const actions = make('div', 'ob-actions');
    const retry = make('button', 'button light compact', netLabel('conflicts.checkAgain'));
    retry.type = 'button';
    retry.id = 'ob-net-conflict-retry';
    retry.addEventListener('click', () => runConflicts(true));
    actions.append(retry);
    if (code === 'other_vpn' || code === 'other_proxy') {
      const repair = make('button', 'button light compact', netLabel('conflicts.fixInternet'));
      repair.type = 'button';
      repair.dataset.obOpen = 'repair';
      actions.append(repair);
    }
    box.replaceChildren(make('p', '', text), actions);
    box.hidden = false;
  }

  function clearConflicts() {
    conflictSeq += 1;
    conflictJob = '';
    conflictBusy = false;
    conflictResult = null;
    renderConflicts();
  }

  async function runConflicts(force = false) {
    if (!hasModes(netView) || !isTabVisible()) return;
    const session = netView.session || {};
    const auto = netView.auto || {};
    if (session.phase !== 'stopped' || session.running || auto.running || netView.restoring || netView.returning) {
      clearConflicts();
      return;
    }
    if (conflictBusy || (conflictChecked && !force)) return;
    conflictChecked = true;
    conflictBusy = true;
    const seq = ++conflictSeq;
    try {
      const reply = await api('/api/unblock', {action: 'network.conflicts'}, {timeoutMs: 8000});
      if (seq !== conflictSeq) return;
      if (reply?.ok !== true) {
        if (reply?.code === 'already_running' || reply?.code === 'busy') clearConflicts();
        return;
      }
      if (reply.job) {
        conflictJob = String(reply.job);
        schedulePoll();
        return;
      }
      conflictResult = reply.code ? {code: reply.code, name: reply.name || null, proxy: reply.proxy} : null;
      renderConflicts();
    } catch { /* Never block or delay connecting if conflict check fails. */ }
    finally {
      if (seq === conflictSeq) conflictBusy = false;
    }
  }

  function handleConflictJob(job) {
    if (!job || job.id !== conflictJob) return;
    if (job.state === 'running') return;
    conflictJob = '';
    if (job.state === 'done' && job.result && typeof job.result === 'object') {
      conflictResult = job.result.code ? {code: job.result.code, name: job.result.name || null, proxy: job.result.proxy} : null;
      renderConflicts();
    }
    schedulePoll();
  }

  // ---- 4. Check any VPN ------------------------------------------------------

  function vpnValueText(channel, value) {
    if (channel === 'ipv6' && value === 'unknown') return netLabel('vpnCheck.val.ipv6Unknown');
    const known = ['different', 'same', 'observed', 'unknown'];
    return netLabel('vpnCheck.val.' + (known.includes(value) ? value : 'unknown'));
  }
  function vpnValueTone(value) {
    if (value === 'same') return 'bad';
    if (value === 'different') return 'good';
    return '';
  }

  function renderVpnCheck() {
    const run = el('vpn-check-run'), cancel = el('vpn-check-cancel');
    const verdict = el('vpn-check-verdict'), facts = el('vpn-check-facts');
    const advice = el('vpn-check-advice'), obsBox = el('vpn-check-observed'), obsList = el('vpn-check-observed-list');
    if (!run || !verdict) return;
    const busy = Boolean(vpnStarting || vpnJob);
    run.disabled = busy;
    cancel.hidden = !busy;
    if (busy) {
      verdict.dataset.tone = '';
      write(verdict, netLabel('running'));
      facts.hidden = true;
      advice.hidden = true;
      obsBox.hidden = true;
      return;
    }
    if (!vpnState) {
      verdict.dataset.tone = '';
      write(verdict, '');
      facts.hidden = true;
      advice.hidden = true;
      obsBox.hidden = true;
      facts.replaceChildren();
      obsList.replaceChildren();
      return;
    }
    const rep = vpnState.report;
    if (!rep) {
      verdict.dataset.tone = vpnState.tone || 'warn';
      write(verdict, vpnState.key ? netLabel(vpnState.key) : '');
      facts.hidden = true;
      advice.hidden = true;
      obsBox.hidden = true;
      return;
    }
    const cert = rep.certificate && typeof rep.certificate === 'object' ? rep.certificate : {};
    const certState = typeof cert.state === 'string' && ['verified', 'clock', 'dates', 'local_trust', 'mismatch', 'replacement', 'untrusted', 'unknown'].includes(cert.state)
      ? cert.state : 'unknown';
    const hasLeak = ['ipv4', 'ipv6', 'dns'].some(ch => rep[ch] === 'same');
    const badCert = ['mismatch', 'replacement'].includes(certState);
    const warnCert = ['clock', 'dates', 'local_trust', 'untrusted', 'unknown'].includes(certState);
    const summaryTone = hasLeak || badCert ? 'bad' : warnCert ? 'warn' : 'good';
    const summaryKey = summaryTone === 'bad' ? 'vpnCheck.summaryBad' : summaryTone === 'warn' ? 'vpnCheck.summaryWarn' : 'vpnCheck.summaryOk';
    verdict.dataset.tone = summaryTone;
    write(verdict, netLabel(summaryKey));
    const certTone = certState === 'verified' ? 'good' : badCert ? 'bad' : 'warn';
    addFactsRows(facts, [
      [netLabel('vpnCheck.route'), netLabel(rep.route === 'workbench' ? 'vpnCheck.routeWorkbench' : 'vpnCheck.routeSystem')],
      [netLabel('vpnCheck.ipv4'), vpnValueText('ipv4', rep.ipv4), vpnValueTone(rep.ipv4)],
      [netLabel('vpnCheck.ipv6'), vpnValueText('ipv6', rep.ipv6), vpnValueTone(rep.ipv6)],
      [netLabel('vpnCheck.dns'), vpnValueText('dns', rep.dns), vpnValueTone(rep.dns)],
      [netLabel('vpnCheck.cert'), netLabel('vpnCheck.cert.' + certState), certTone],
    ]);
    facts.hidden = false;
    const certAdvice = cleanText(cert.advice, 600);
    advice.hidden = !certAdvice;
    write(advice, certAdvice);
    if (vpnState.show && rep.observed && typeof rep.observed === 'object') {
      const obsRows = [];
      for (const [ch, key] of [['ipv4', 'vpnCheck.ipv4'], ['ipv6', 'vpnCheck.ipv6'], ['dns', 'vpnCheck.dns']]) {
        const vals = list(rep.observed[ch]).filter(v => typeof v === 'string').slice(0, 32).map(v => cleanText(v, 45)).filter(Boolean);
        obsRows.push([netLabel(key), vals.length ? vals.join(', ') : netLabel('vpnCheck.observedEmpty')]);
      }
      addFactsRows(obsList, obsRows);
      obsBox.hidden = false;
    } else {
      obsBox.hidden = true;
      obsList.replaceChildren();
    }
  }

  function finishVpnError(code) {
    const map = {
      address_visible: 'vpnCheck.addressVisible',
      busy: 'vpnCheck.busy',
      job_running: 'vpnCheck.busy',
      consent_required: 'vpnCheck.consent',
      cancelled: 'cancelled',
    };
    vpnState = {tone: code === 'cancelled' ? '' : 'warn', key: map[code] || 'vpnCheck.failed', report: null, show: false};
    renderVpnCheck();
  }

  function handleVpnJob(job) {
    if (!job || job.id !== vpnJob) return;
    if (job.state === 'running') return;
    const finishedId = vpnJob;
    vpnJob = '';
    vpnCancelPending = false;
    if (job.state === 'done') {
      if (job.more) {
        api('/api/unblock', {action: 'answer', job: finishedId}, {timeoutMs: 12000}).then(reply => {
          if (reply?.ok === true && reply.certificate) {
            vpnState = {report: reply, show: Boolean(el('vpn-check-show')?.checked)};
            renderVpnCheck();
          } else {
            finishVpnError(reply?.code);
          }
        }).catch(error => finishVpnError(error?.code));
      } else if (job.result && typeof job.result === 'object') {
        vpnState = {report: job.result, show: Boolean(el('vpn-check-show')?.checked)};
        renderVpnCheck();
      } else {
        finishVpnError('check_failed');
      }
    } else {
      finishVpnError(job.state === 'cancelled' ? 'cancelled' : job.code);
    }
    schedulePoll();
  }

  async function runVpnCheck() {
    if (vpnStarting || vpnJob) return;
    const show = Boolean(el('vpn-check-show')?.checked);
    vpnStarting = true;
    vpnCancelPending = false;
    vpnState = null;
    renderVpnCheck();
    try {
      const reply = await api('/api/unblock', {action: 'check.vpn', agree: true, show}, {timeoutMs: 30000});
      if (reply?.ok !== true) {
        finishVpnError(reply?.code);
        return;
      }
      if (reply.job) {
        vpnJob = String(reply.job);
        if (vpnCancelPending) {
          vpnCancelPending = false;
          api('/api/unblock', {action: 'cancel', job: vpnJob}).catch(() => {});
        }
        renderVpnCheck();
        schedulePoll();
        return;
      }
      vpnState = {report: reply, show};
    } catch (error) {
      finishVpnError(error?.code);
    } finally {
      vpnStarting = false;
      renderVpnCheck();
    }
  }

  function cancelVpnCheck() {
    if (vpnJob) {
      api('/api/unblock', {action: 'cancel', job: vpnJob}).catch(() => {});
      return;
    }
    if (vpnStarting) vpnCancelPending = true;
  }

  // ---- 5. OONI click-only link -----------------------------------------------

  function renderOoni() {
    const box = el('why-ooni');
    if (!box) return;
    if (!lastOoni) {
      box.hidden = true;
      box.replaceChildren();
      return;
    }
    const link = make('a', '', netLabel('ooni.link', {domain: lastOoni.domain}));
    link.href = lastOoni.url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    const caption = make('p', 'hint', netLabel('ooni.caption', {domain: lastOoni.domain}));
    box.replaceChildren(link, caption);
    box.hidden = false;
  }

  function setOoniFromResult(result) {
    if (!result || typeof result !== 'object' || result.code === 'ok') {
      lastOoni = null;
      return renderOoni();
    }
    lastOoni = validateOoniUrl(result.ooni_url);
    renderOoni();
  }

  // ---- 6. Antivirus steps in repair card -------------------------------------

  function renderAntivirus() {
    const box = el('repair-antivirus');
    if (!box) return;
    if (!lastAntivirus) {
      box.hidden = true;
      box.replaceChildren();
      return;
    }
    const products = list(lastAntivirus.products)
      .filter(item => item && typeof item === 'object')
      .slice(0, 32)
      .map(item => ({name: cleanText(item.name, 120), steps: cleanText(item.steps, 600)}))
      .filter(item => item.name || item.steps);
    const advice = cleanText(lastAntivirus.advice, 800);
    if (!products.length && !advice) {
      box.hidden = true;
      box.replaceChildren();
      return;
    }
    const title = make('h3', '', netLabel('antivirus.title'));
    title.id = 'ob-repair-av-title';
    const nodes = [title];
    if (products.length) {
      const ul = make('ul', 'ob-net-av-list');
      for (const item of products) {
        const li = make('li');
        if (item.name) li.append(make('b', '', item.name));
        if (item.steps) li.append(make('p', '', item.steps));
        ul.append(li);
      }
      nodes.push(ul);
    }
    if (advice) nodes.push(make('p', 'hint', advice));
    box.replaceChildren(...nodes);
    box.hidden = false;
  }

  function setAntivirusFromResult(result) {
    const av = result?.antivirus;
    lastAntivirus = (av && typeof av === 'object') ? av : null;
    renderAntivirus();
  }

  // ---- State & API hooks -----------------------------------------------------

  function applyState(reply) {
    netView = reply;
    appleHomeState(reply.tools || {});
    placeInHero();
    if (!heroPlaced) queueMicrotask(placeInHero);
    const session = reply.session || {};
    const auto = reply.auto || {};
    const idle = session.phase === 'stopped' && !session.running && !auto.running && !reply.restoring && !reply.returning;
    if (idle && !lastIdle) {
      conflictChecked = false;
    }
    if (!idle) {
      clearConflicts();
    }
    lastIdle = idle;

    for (const job of list(reply.jobs)) {
      if (job.id === videoJob) handleVideoJob(job);
      if (job.id === conflictJob) handleConflictJob(job);
      if (job.id === vpnJob) handleVpnJob(job);
      if (job.id === diagnoseJob && job.state !== 'running') {
        diagnoseJob = '';
        if (job.state === 'done') setOoniFromResult(job.result);
      }
      if (job.id === repairJob && job.state !== 'running') {
        const doneId = repairJob;
        repairJob = '';
        if (job.state === 'done' && job.result?.antivirus) {
          setAntivirusFromResult(job.result);
        } else if (job.state === 'done' && job.more) {
          api('/api/unblock', {action: 'answer', job: doneId}, {timeoutMs: 12000})
            .then(ans => setAntivirusFromResult(ans))
            .catch(() => {});
        }
      }
    }

    renderModes();
    if (hasModes(reply) && isTabVisible()) {
      if (idle) runConflicts(false);
      checkSuggestion();
    }
    if (suggestResult && !suggestResult.saved && reply.options?.[suggestResult.mode]) {
      suggestResult = null;
      renderSuggest();
    }
    schedulePoll();
  }

  beforeUnblockApi = body => {
    const action = body.action;
    if (action === 'diagnose') {
      diagnoseJob = '';
      lastOoni = null;
      renderOoni();
    }
    if (action === 'repair.inspect' || action === 'repair.change') {
      repairJob = '';
      lastAntivirus = null;
      renderAntivirus();
    }
    if (action === 'start' || action === 'auto.start') {
      clearConflicts();
    }
    if (!hasModes(netView) || body.without_server === true || internalSave) return body;
    if (routesSubmitPending && (action === 'save_options' || action === 'start')) {
      routesSubmitPending = false;
      if (routesSubmitTimer !== null) {
        clearTimeout(routesSubmitTimer);
        routesSubmitTimer = null;
      }
      const boxes = modeCheckboxes();
      return {
        ...body,
        weak_link: Boolean(boxes.weak_link?.checked),
        strict_network: Boolean(boxes.strict_network?.checked),
        two_paths: Boolean(boxes.two_paths?.checked),
      };
    }
    if (action === 'start' || action === 'auto.start') {
      const opts = netView.options || {};
      const next = {...body};
      for (const key of NET_MODE_KEYS) {
        if (!(key in next)) next[key] = opts[key] === true;
      }
      return next;
    }
    return body;
  };

  afterUnblockApi = (sent, reply) => {
    if (!reply || typeof reply !== 'object') return;
    const action = sent.action;
    if (action === 'state' && reply.ok === true) {
      applyState(reply);
      return;
    }
    if ((action === 'save_options' || action === 'start') && reply.ok === true) {
      modesDirty = false;
    }
    if (action === 'diagnose' && reply.ok === true) {
      if (reply.job) {
        diagnoseJob = String(reply.job);
        schedulePoll();
      } else {
        setOoniFromResult(reply);
      }
    }
    if (action === 'repair.inspect' && reply.ok === true) {
      if (reply.job) {
        repairJob = String(reply.job);
        schedulePoll();
      } else {
        setAntivirusFromResult(reply);
      }
    }
    if (action === 'answer' && reply.ok === true) {
      if (reply.antivirus) setAntivirusFromResult(reply);
      if (reply.ooni_url) setOoniFromResult(reply);
    }
  };

  // ---- Wiring ----------------------------------------------------------------

  el('video-run')?.addEventListener('click', runVideoCheck);
  el('video-cancel')?.addEventListener('click', cancelVideoCheck);
  el('vpn-check-run')?.addEventListener('click', runVpnCheck);
  el('vpn-check-cancel')?.addEventListener('click', cancelVpnCheck);

  for (const key of NET_MODE_KEYS) {
    modeCheckboxes()[key]?.addEventListener('change', () => {
      modesDirty = true;
      renderModes();
    });
  }
  el('routes-form')?.addEventListener('submit', () => {
    routesSubmitPending = true;
    if (routesSubmitTimer !== null) clearTimeout(routesSubmitTimer);
    // Use a macrotask: Chromium drains microtasks between capture and bubble listeners.
    routesSubmitTimer = setTimeout(() => {
      routesSubmitTimer = null;
      routesSubmitPending = false;
    }, 0);
  }, {capture: true});

  const whyResult = el('why-result');
  if (whyResult && typeof MutationObserver === 'function') {
    new MutationObserver(() => {
      if (!diagnoseJob && !whyResult.childNodes.length && lastOoni) {
        lastOoni = null;
        renderOoni();
      }
    }).observe(whyResult, {childList: true});
  }

  document.addEventListener('pwb:language', () => {
    renderVideo();
    renderModes();
    renderSuggest();
    renderConflicts();
    renderVpnCheck();
    renderOoni();
    renderAntivirus();
  });
  document.addEventListener('pwb:tab', () => {
    if (!isTabVisible()) {
      stopTimers();
    } else if (netView) {
      if (hasModes(netView) && lastIdle) runConflicts(false);
      checkSuggestion();
      schedulePoll();
    }
  });
  window.addEventListener('pagehide', stopTimers);
}
