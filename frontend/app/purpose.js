// Purpose selection ('What for'), faster-server one-line offer, 10-second trial call,
// and call apps check UI (calls.apps, calls.check, calls.server).
(() => {
  const PURPOSES = ['everything', 'video', 'calls', 'games', 'ai'];
  const DEFAULT_APPS = [
    {id: 'telegram', name: 'Telegram'},
    {id: 'whatsapp', name: 'WhatsApp'},
    {id: 'discord', name: 'Discord'},
    {id: 'zoom', name: 'Zoom'},
  ];

  let mounted = false;
  let lastView = null;
  let lastRefresh = null;
  let pollTimer = null;
  let pollBusy = false;

  let purposeBusy = false;
  let purposeJob = '';
  let purposeError = '';
  let fasterBusy = false;
  let fasterJob = '';

  let trialJob = '';
  let trialOtherJob = '';
  let trialStarting = false;
  let trialResult = null;
  let trialError = '';
  let lastServerId = '';

  let selectedApp = 'all';
  let appsLoaded = false;
  let appsCatalog = DEFAULT_APPS.slice();
  let appsJob = '';
  let appsStarting = false;
  let appsResult = null;
  let appsError = '';
  let appsSwitching = false;
  const missedJobs = new Map();

  const byId = id => $('ob-' + id);
  const label = (key, values) => t('purpose.' + key, values);
  const write = (node, text) => {
    if (node && node.textContent !== text) node.textContent = text;
  };
  const make = (tag, cls = '', text = '') => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    return node;
  };
  const fmtNum = (value, digits = 1) => {
    const num = Number(value);
    if (!Number.isFinite(num)) return '-';
    return new Intl.NumberFormat(lang, {maximumFractionDigits: digits}).format(num);
  };
  const fmtMs = value => {
    const num = Number(value);
    if (!Number.isFinite(num)) return '-';
    const formatted = fmtNum(num, Math.abs(num) >= 10 ? 0 : 1);
    const localized = t('workspace.netUi.video.ms', {value: formatted});
    return localized && localized !== 'workspace.netUi.video.ms' ? localized : `${formatted} ms`;
  };
  const fmtSec = (value, digits = 1) => {
    const num = Number(value);
    if (!Number.isFinite(num)) return '-';
    try {
      return new Intl.NumberFormat(lang, {style: 'unit', unit: 'second', unitDisplay: 'short', maximumFractionDigits: digits}).format(num);
    } catch {
      return `${fmtNum(num, digits)} s`;
    }
  };
  const fmtBytes = bytes => {
    const value = Math.max(0, Number(bytes) || 0);
    try {
      if (value >= 1000) return new Intl.NumberFormat(lang, {style: 'unit', unit: 'kilobyte', unitDisplay: 'short', maximumFractionDigits: 0}).format(value / 1000);
      return new Intl.NumberFormat(lang, {style: 'unit', unit: 'byte', unitDisplay: 'short', maximumFractionDigits: 0}).format(value);
    } catch {
      return value >= 1000 ? `${fmtNum(value / 1000, 0)} KB` : `${fmtNum(value, 0)} B`;
    }
  };
  const keepUnitsTogether = text => String(text).replace(/(\S)\s+(Мбит|Mbit)\/(с|s)(?![A-Za-zА-Яа-яЁё0-9_])/g, '$1\u00a0$2\u2060/\u2060$3');
  const isTabVisible = () => typeof currentTab === 'undefined' || currentTab === 'unblock';
  const jobsList = () => Array.isArray(lastView?.jobs) ? lastView.jobs : [];
  const findJob = id => id ? jobsList().find(item => item.id === id) : null;
  const truthData = () => (lastView?.truth && typeof lastView.truth === 'object') ? lastView.truth : {};
  const purposeData = () => (truthData().purpose && typeof truthData().purpose === 'object') ? truthData().purpose : null;

  function placeHeroBars() {
    const bar = byId('purpose-bar');
    const faster = byId('faster-bar');
    const textCol = byId('hero')?.querySelector('.ob-hero-text');
    const page = $('page-unblock');
    if (!bar || !faster || !textCol || !page?.classList.contains('ob-ready')) return false;
    const place = byId('place');
    const tile = byId('tile-country');
    const target = (place && place.parentNode === textCol && !place.hidden)
      ? place
      : (tile && tile.parentNode === textCol ? tile : null);
    if (target) {
      if (bar.previousElementSibling !== target || faster.previousElementSibling !== bar) {
        target.after(bar, faster);
      }
    } else if (bar.parentNode !== textCol || faster.previousElementSibling !== bar) {
      textCol.append(bar, faster);
    }
    return true;
  }

  function mount() {
    if (mounted) return true;
    const bar = byId('purpose-bar');
    const faster = byId('faster-bar');
    const trialCard = byId('trial-call-card');
    const appsCard = byId('call-apps-card');
    const autoCard = byId('faster-auto-card');
    const page = $('page-unblock');
    if (!bar || !faster || !trialCard || !appsCard || !autoCard || !page) return false;

    const placed = placeHeroBars();
    const netChecks = byId('net-checks');
    if (netChecks) {
      netChecks.append(trialCard, appsCard, autoCard);
    }
    if (placed && netChecks) {
      bindEvents();
      mounted = true;
      return true;
    }
    return false;
  }

  function clearPoll() {
    if (pollTimer !== null) {
      clearTimeout(pollTimer);
      pollTimer = null;
    }
  }

  function schedulePoll() {
    if (!isTabVisible() || !(purposeJob || fasterJob || trialJob || trialOtherJob || appsJob)) return clearPoll();
    if (pollTimer !== null || pollBusy) return;
    pollTimer = setTimeout(async () => {
      pollTimer = null;
      if (!isTabVisible() || typeof lastRefresh !== 'function') return;
      pollBusy = true;
      try {
        await lastRefresh();
      } finally {
        pollBusy = false;
        schedulePoll();
      }
    }, 400);
  }

  async function sendAction(fields, timeoutMs = 20000) {
    return api('/api/unblock', fields, {timeoutMs});
  }

  function addFacts(target, rows) {
    target.replaceChildren(...rows.filter(Boolean).flatMap(([name, value]) => {
      const dd = make('dd');
      dd.append(make('bdi', '', String(value)));
      return [make('dt', '', name), dd];
    }));
  }

  function renderPurpose() {
    const bar = byId('purpose-bar');
    const group = byId('purpose-group');
    const note = byId('purpose-note');
    if (!bar || !group || !note) return;
    const data = purposeData();
    const active = PURPOSES.includes(data?.purpose) ? data.purpose : 'everything';
    for (const btn of group.querySelectorAll('.ob-purpose-btn')) {
      btn.setAttribute('aria-checked', btn.dataset.purpose === active ? 'true' : 'false');
      btn.disabled = purposeBusy;
    }
    let noteText = '';
    if (purposeBusy || purposeJob) {
      noteText = label('applying');
    } else if (purposeError) {
      noteText = label(purposeError);
    } else if (data?.metered_skipped && active === 'video') {
      noteText = label('note.metered');
    } else if (data?.note === 'fallback' && active !== 'everything') {
      noteText = label('note.fallback');
    } else if (data?.note === 'held' && active !== 'everything') {
      noteText = label('note.held');
    }
    write(note, noteText);
    note.hidden = !noteText;

    const autoBox = byId('faster-auto');
    if (autoBox) {
      autoBox.checked = data?.faster_auto === true;
    }
  }

  function renderFaster() {
    const bar = byId('faster-bar');
    const text = byId('faster-text');
    const sw = byId('faster-switch');
    const dismiss = byId('faster-dismiss');
    if (!bar || !text || !sw || !dismiss) return;
    const offer = truthData().faster;
    if (!offer || typeof offer !== 'object' || !offer.id) {
      bar.hidden = true;
      return;
    }
    const mbps = fmtNum((Number(offer.spare_kbps) || 0) / 1000, 1);
    write(text, keepUnitsTogether(label('faster.offer', {name: offer.name || offer.id, mbps})));
    sw.disabled = fasterBusy || Boolean(fasterJob);
    dismiss.disabled = fasterBusy || Boolean(fasterJob);
    bar.hidden = false;
  }

  function renderTrial() {
    const runBtn = byId('trial-call-run');
    const cancelBtn = byId('trial-call-cancel');
    const otherBtn = byId('trial-call-other');
    const prog = byId('trial-call-progress');
    const progBar = byId('trial-call-bar');
    const progText = byId('trial-call-progress-text');
    const verdict = byId('trial-call-verdict');
    const note = byId('trial-call-note');
    const details = byId('trial-call-details');
    const facts = byId('trial-call-facts');
    if (!runBtn || !verdict) return;

    const busy = Boolean(trialStarting || trialJob || trialOtherJob);
    runBtn.disabled = busy;
    cancelBtn.hidden = !trialStarting && !trialJob;
    prog.hidden = !trialJob;

    if (trialJob) {
      const job = findJob(trialJob);
      const done = Math.max(0, Number(job?.done) || 0);
      const total = Math.max(1, Number(job?.total) || 1000);
      progBar.max = total;
      progBar.value = Math.min(done, total);
      write(progText, `${fmtNum(done / 100, 1)} / ${fmtSec(total / 100, 0)}`);
      verdict.dataset.tone = '';
      write(verdict, label('trial.running'));
      note.hidden = true;
      otherBtn.hidden = true;
      details.hidden = true;
      return;
    }
    if (trialStarting) {
      verdict.dataset.tone = '';
      write(verdict, label('trial.running'));
      note.hidden = true;
      otherBtn.hidden = true;
      details.hidden = true;
      return;
    }

    const res = trialResult || truthData().test_call || null;
    if (trialError) {
      verdict.dataset.tone = 'warn';
      write(verdict, label(trialError));
      note.hidden = true;
      otherBtn.hidden = true;
      details.hidden = true;
      return;
    }
    if (!res || typeof res !== 'object') {
      verdict.dataset.tone = '';
      write(verdict, '');
      note.hidden = true;
      otherBtn.hidden = true;
      details.hidden = true;
      facts.replaceChildren();
      return;
    }

    const wordKey = ['clean', 'rough', 'broken'].includes(res.verdict) ? res.verdict : 'broken';
    verdict.dataset.tone = wordKey === 'clean' ? 'good' : wordKey === 'rough' ? 'warn' : 'bad';
    write(verdict, label('trial.verdict.' + wordKey));

    const notes = [];
    if (res.inbound_blocked) notes.push(label('trial.inboundBlocked'));
    if (res.honest_note === 'no_real_call' || res.real_call_tried === false) notes.push(label('trial.honest'));
    write(note, notes.join(' '));
    note.hidden = !notes.length;

    otherBtn.hidden = !res.offer_other;
    otherBtn.disabled = busy;

    const modeKey = res.mode === 'two_servers' ? 'twoServers' : res.mode === 'fallback_short' ? 'fallbackShort' : 'oneServer';
    const rows = [
      [label('trial.loss'), res.loss_pct != null ? `${fmtNum(res.loss_pct, 1)}%` : '-'],
      [label('trial.delay'), res.delay_ms != null ? fmtMs(res.delay_ms) : '-'],
      [label('trial.jitter'), res.jitter_ms != null ? fmtMs(res.jitter_ms) : '-'],
      [label('trial.spread'), res.spread_ms != null ? fmtMs(res.spread_ms) : '-'],
      [label('trial.traffic'), fmtBytes(res.bytes_total)],
      [label('trial.mode'), label('trial.mode.' + modeKey)],
    ];
    addFacts(facts, rows);
    details.hidden = false;
  }

  function renderApps() {
    const pick = byId('call-apps-pick');
    const runBtn = byId('call-apps-run');
    const cancelBtn = byId('call-apps-cancel');
    const swBtn = byId('call-apps-switch');
    const status = byId('call-apps-status');
    const deviceHint = byId('call-apps-device');
    const listEl = byId('call-apps-list');
    if (!pick || !runBtn || !status || !listEl) return;

    const busy = Boolean(appsStarting || appsJob || appsSwitching);
    for (const btn of pick.querySelectorAll('.ob-purpose-btn')) {
      btn.setAttribute('aria-checked', btn.dataset.app === selectedApp ? 'true' : 'false');
      btn.disabled = busy;
    }
    runBtn.disabled = busy;
    cancelBtn.hidden = !appsJob;

    if (appsStarting || appsJob) {
      status.dataset.tone = '';
      write(status, label('apps.checking'));
      swBtn.hidden = true;
      return;
    }
    if (appsError) {
      status.dataset.tone = 'warn';
      write(status, label(appsError));
      swBtn.hidden = true;
      listEl.hidden = true;
      deviceHint.hidden = true;
      return;
    }
    if (!appsResult || typeof appsResult !== 'object') {
      status.dataset.tone = '';
      write(status, '');
      swBtn.hidden = true;
      listEl.hidden = true;
      deviceHint.hidden = true;
      return;
    }

    status.dataset.tone = appsResult.ok ? 'good' : 'warn';
    write(status, label(appsResult.ok ? 'apps.ok' : 'apps.failed'));
    deviceHint.hidden = !appsResult.needs_device;

    const rows = Array.isArray(appsResult.apps) ? appsResult.apps : [];
    listEl.replaceChildren(...rows.map(row => {
      const li = make('li');
      li.dataset.state = row.ok ? 'ok' : 'fail';
      const name = make('b', '', row.name || row.app || '');
      const stateText = row.ok
        ? label('apps.rowOk', {ms: row.udp_ms != null ? fmtNum(row.udp_ms, 0) : '-'})
        : label(row.code === 'udp_blocked' ? 'apps.rowUdpBlocked' : 'apps.rowFail');
      const stateEl = make('small', '', stateText);
      li.append(name, stateEl);
      return li;
    }));
    listEl.hidden = !rows.length;

    const suggested = appsResult.suggested;
    if (!appsResult.ok && suggested && typeof suggested === 'object' && suggested.id) {
      write(swBtn, label('apps.switchTo', {name: suggested.name || suggested.id}));
      swBtn.hidden = false;
      swBtn.disabled = busy;
    } else {
      swBtn.hidden = true;
    }
  }

  function resolveJob(id) {
    if (!id) return null;
    const found = findJob(id);
    if (found) {
      missedJobs.delete(id);
      return found;
    }
    const count = (missedJobs.get(id) || 0) + 1;
    if (count >= 3) {
      missedJobs.delete(id);
      return {id, state: 'failed'};
    }
    missedJobs.set(id, count);
    return null;
  }

  function handleJobs() {
    if (purposeJob) {
      const job = resolveJob(purposeJob);
      if (job && job.state !== 'running') {
        purposeJob = '';
        purposeBusy = false;
        purposeError = job.state === 'cancelled' ? 'cancelled' : job.state === 'done' ? '' : 'note.fallback';
        renderPurpose();
      }
    }
    if (fasterJob) {
      const job = resolveJob(fasterJob);
      if (job && job.state !== 'running') {
        fasterJob = '';
        fasterBusy = false;
        renderFaster();
      }
    }
    if (trialOtherJob) {
      const job = resolveJob(trialOtherJob);
      if (job && job.state !== 'running') {
        trialOtherJob = '';
        if (job.state === 'done') {
          trialResult = null;
          trialError = '';
        } else {
          trialError = job.state === 'cancelled' ? 'cancelled' : 'trial.failed';
        }
        renderTrial();
      }
    }
    if (trialJob) {
      const job = resolveJob(trialJob);
      if (job && job.state !== 'running') {
        trialJob = '';
        if (job.state === 'done' && job.result && typeof job.result === 'object') {
          trialResult = job.result;
          trialError = '';
        } else {
          trialError = job.state === 'cancelled' ? 'cancelled' : job.code === 'not_running' ? 'trial.notRunning' : 'trial.failed';
        }
        renderTrial();
      }
    }
    if (appsJob) {
      const job = resolveJob(appsJob);
      if (job && job.state !== 'running') {
        appsJob = '';
        appsSwitching = false;
        if (job.state === 'done' && job.result && typeof job.result === 'object') {
          appsResult = job.result;
          appsError = '';
        } else {
          appsError = job.state === 'cancelled' ? 'cancelled' : job.code === 'not_running' ? 'apps.notRunning' : 'apps.error';
        }
        renderApps();
      }
    }
  }

  async function loadAppsCatalog() {
    if (appsLoaded) return;
    appsLoaded = true;
    try {
      const reply = await sendAction({action: 'calls.apps'}, 10000);
      if (reply?.ok && Array.isArray(reply.services) && reply.services.length) {
        appsCatalog = reply.services;
        const pick = byId('call-apps-pick');
        if (pick) {
          for (const svc of appsCatalog) {
            const btn = pick.querySelector(`[data-app="${svc.id}"]`);
            if (btn && svc.name) btn.textContent = svc.name;
          }
        }
      }
    } catch {
      appsLoaded = false;
    }
  }

  async function choosePurpose(value) {
    if (purposeBusy || !PURPOSES.includes(value)) return;
    purposeBusy = true;
    purposeError = '';
    renderPurpose();
    try {
      const setReply = await sendAction({action: 'purpose.set', purpose: value});
      if (setReply?.ok !== true) {
        purposeError = 'note.fallback';
        return;
      }
      if (lastView?.session?.phase === 'connected' && value !== 'everything') {
        const applyReply = await sendAction({action: 'purpose.apply', purpose: value});
        if (applyReply?.ok && applyReply.job) {
          purposeJob = String(applyReply.job);
          schedulePoll();
          return;
        }
        if (applyReply?.ok !== true) purposeError = 'note.fallback';
      }
      if (typeof lastRefresh === 'function') await lastRefresh();
    } catch {
      purposeError = 'note.fallback';
    } finally {
      if (!purposeJob) purposeBusy = false;
      renderPurpose();
    }
  }

  async function runTrial() {
    if (trialStarting || trialJob) return;
    trialStarting = true;
    trialError = '';
    trialResult = null;
    renderTrial();
    try {
      const reply = await sendAction({action: 'calls.trial', duration: 10, two_servers: true});
      if (reply?.ok !== true) {
        trialError = reply?.code === 'not_running' ? 'trial.notRunning' : 'trial.failed';
        return;
      }
      if (reply.job) {
        trialJob = String(reply.job);
        schedulePoll();
      } else if (reply.result) {
        trialResult = reply.result;
      }
    } catch {
      trialError = 'trial.failed';
    } finally {
      trialStarting = false;
      renderTrial();
    }
  }

  async function runAppsCheck(switchServer = false) {
    if (appsStarting || appsJob) return;
    if (switchServer) appsSwitching = true;
    else {
      appsStarting = true;
      appsResult = null;
    }
    appsError = '';
    renderApps();
    try {
      const reply = await sendAction({action: 'calls.check', app: selectedApp, switch: Boolean(switchServer)});
      if (reply?.ok !== true) {
        appsError = reply?.code === 'not_running' ? 'apps.notRunning' : 'apps.error';
        return;
      }
      if (reply.job) {
        appsJob = String(reply.job);
        schedulePoll();
      } else if (reply.result) {
        appsResult = reply.result;
      }
    } catch {
      appsError = 'apps.error';
    } finally {
      appsStarting = false;
      if (!appsJob) appsSwitching = false;
      renderApps();
    }
  }

  async function switchFaster() {
    if (fasterBusy || fasterJob) return;
    fasterBusy = true;
    renderFaster();
    try {
      const reply = await sendAction({action: 'faster.switch'});
      if (reply?.ok && reply.job) {
        fasterJob = String(reply.job);
        schedulePoll();
        return;
      }
      if (typeof lastRefresh === 'function') await lastRefresh();
    } finally {
      if (!fasterJob) fasterBusy = false;
      renderFaster();
    }
  }

  async function dismissFaster() {
    if (fasterBusy) return;
    fasterBusy = true;
    renderFaster();
    try {
      await sendAction({action: 'faster.dismiss'});
      if (typeof lastRefresh === 'function') await lastRefresh();
    } finally {
      fasterBusy = false;
      renderFaster();
    }
  }

  async function toggleFasterAuto(enabled) {
    try {
      await sendAction({action: 'faster.auto', enabled: Boolean(enabled)});
      if (typeof lastRefresh === 'function') await lastRefresh();
    } catch {
      /* Leave checkbox state reconciled on next refresh. */
    }
  }

  function cancelJob(id) {
    if (!id) return;
    sendAction({action: 'cancel', job: id}).catch(() => {});
  }

  function bindEvents() {
    const group = byId('purpose-group');
    if (group) {
      group.addEventListener('click', event => {
        const btn = event.target.closest('.ob-purpose-btn');
        if (btn && btn.dataset.purpose) choosePurpose(btn.dataset.purpose);
      });
    }
    const sw = byId('faster-switch');
    if (sw) sw.addEventListener('click', switchFaster);
    const dismiss = byId('faster-dismiss');
    if (dismiss) dismiss.addEventListener('click', dismissFaster);
    const autoBox = byId('faster-auto');
    if (autoBox) autoBox.addEventListener('change', () => toggleFasterAuto(autoBox.checked));

    const trialRun = byId('trial-call-run');
    if (trialRun) trialRun.addEventListener('click', runTrial);
    const trialCancel = byId('trial-call-cancel');
    if (trialCancel) trialCancel.addEventListener('click', () => cancelJob(trialJob));
    const trialOther = byId('trial-call-other');
    if (trialOther) {
      trialOther.addEventListener('click', async () => {
        if (trialStarting || trialJob || trialOtherJob) return;
        trialStarting = true;
        trialError = '';
        renderTrial();
        try {
          const reply = await sendAction({action: 'calls.server'});
          if (reply?.ok && reply.job) {
            trialOtherJob = String(reply.job);
            schedulePoll();
          } else if (reply?.ok !== true) {
            trialError = reply?.code === 'not_running' ? 'trial.notRunning' : 'trial.failed';
          } else if (typeof lastRefresh === 'function') {
            await lastRefresh();
          }
        } catch {
          trialError = 'trial.failed';
        } finally {
          trialStarting = false;
          renderTrial();
        }
      });
    }

    const appsPick = byId('call-apps-pick');
    if (appsPick) {
      appsPick.addEventListener('click', event => {
        const btn = event.target.closest('.ob-purpose-btn');
        if (btn && btn.dataset.app) {
          selectedApp = btn.dataset.app;
          renderApps();
        }
      });
    }
    const appsRun = byId('call-apps-run');
    if (appsRun) appsRun.addEventListener('click', () => runAppsCheck(false));
    const appsCancel = byId('call-apps-cancel');
    if (appsCancel) appsCancel.addEventListener('click', () => cancelJob(appsJob));
    const appsSwitch = byId('call-apps-switch');
    if (appsSwitch) appsSwitch.addEventListener('click', () => runAppsCheck(true));

    const checkOpen = byId('check-open');
    if (checkOpen) checkOpen.addEventListener('click', loadAppsCatalog);
    document.addEventListener('pwb:language', () => {
      renderPurpose();
      renderFaster();
      renderTrial();
      renderApps();
    });
  }

  window.applyPurposeState = (view, refresh) => {
    lastView = view || null;
    if (typeof refresh === 'function') lastRefresh = refresh;
    if (!mount()) return;
    placeHeroBars();
    queueMicrotask(placeHeroBars);
    const serverId = String(lastView?.session?.current?.id || '');
    if (lastServerId && serverId !== lastServerId) {
      trialResult = null;
      trialError = '';
      appsResult = null;
      appsError = '';
    }
    lastServerId = serverId;
    handleJobs();
    renderPurpose();
    renderFaster();
    renderTrial();
    renderApps();
    schedulePoll();
  };
})();
