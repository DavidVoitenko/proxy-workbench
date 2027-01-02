(() => {
  'use strict';
  const panel = $('quick-start');
  if (!panel) return;

  const word = name => t('quickStart.' + name);
  const modeKey = 'proxy-workbench-advanced-v1';
  const basic = new Set(['scan', 'results', 'sources', 'gateway', 'unblock', 'tools']);
  const mode = $('workspace-mode'), goal = $('quick-goal'), form = $('quick-form');
  const status = $('quick-status'), address = $('quick-url'), count = $('quick-count');
  const country = $('quick-countries'), output = $('quick-output'), list = $('quick-list');
  const controls = ['check-advanced-accordion', 'open-target-health', 'matrix-health', 'report-comparison',
    'collection-comparison', 'result-read-backups', 'redirect-review-panel', 'activity-open'].map($).filter(Boolean);
  let preference = null, known = false, initialized = false, submitting = false, job = null, nextAction = null;
  let borrowed = '';     // The advanced page that a tool has opened from the simple view.
  try {
    preference = localStorage.getItem(modeKey);
    known = Boolean(localStorage.getItem('proxy-workbench-start-guide-v1'));
  } catch {}

  function changeMode(advanced, remember = true) {
    if (remember) {
      preference = advanced ? 'yes' : 'no';
      try { localStorage.setItem(modeKey, preference); } catch {}
    }
    mode.setAttribute('aria-pressed', String(advanced));
    if (document.documentElement) {
      document.documentElement.dataset.shellMode = advanced ? 'advanced' : 'simple';
    }
    for (const nav of document.querySelectorAll('.nav[data-tab]')) {
      if (!basic.has(nav.dataset.tab)) nav.hidden = !advanced;
    }
    for (const node of controls) {
      if (advanced) {
        if (node.hasAttribute('data-mode-hidden')) node.hidden = false;
        node.removeAttribute('data-mode-hidden');
      } else if (!node.hidden) {
        node.setAttribute('data-mode-hidden', '');
        node.hidden = true;
      }
    }
    if (!advanced && !basic.has(currentTab)) showTab('scan');
    if (typeof Event === 'function') document.dispatchEvent?.(new Event('pwb:mode'));
  }

  function target() {
    if (goal.value === 'telegram' || goal.value === 'youtube') {
      return TARGET_PRESETS.find(item => item.name.toLowerCase() === goal.value);
    }
    return null;
  }

  const isSimpleLayout = () => {
    const layout = document.documentElement?.dataset?.shellLayout;
    return layout ? layout !== 'advanced' : document.documentElement?.dataset?.shellMode === 'simple';
  };

  function syncNextAction() {
    if (nextAction && !nextAction.hidden) {
      nextAction.textContent = word(country.value.trim() ? 'tryAnyCountry' : 'openSources');
    }
  }

  function describe() {
    const preset = target();
    const custom = Boolean(goal.value && !preset);
    $('quick-address').hidden = !custom;
    address.required = custom && !isSimpleLayout();
    address.disabled = !custom;
    const hint = preset ? [preset.url, 'HTTP ' + preset.statuses.join(', ')] : [];
    if (goal.value === 'telegram') hint.push(t('scenario.telegramHint'));
    if (custom) hint.push('HTTP 200');
    if (country.value.trim()) hint.push(t('geo.hint'));
    hint.push(word('permission'));
    $('quick-hint').textContent = hint.join(' · ');
    syncNextAction();
  }

  // Both documents ship with the application. A link never preloads a
  // remote page, and the user can read it before starting a check.
  const privacyLinks = ['#quick-form .button-row', '#page-help .help-hero-actions']
    .map(selector => document.querySelector?.(selector)).filter(Boolean).map(container => {
      const link = document.createElement('a');
      link.className = 'button light';
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      container.append(link);
      return link;
    });

  function translate() {
    for (const link of privacyLinks) {
      link.hreflang = lang === 'ru' ? 'ru' : 'en';
      link.href = lang === 'ru' ? '/privacy.ru.md' : '/privacy.md';
      // The document has two languages, and the link says when it is not that of the page.
      link.textContent = word('privacy') + (lang === link.hreflang ? '' : ' (EN)');
    }
    mode.textContent = mode.title = word('advanced');  // A narrow window shows an icon only.
    $('quick-heading').textContent = word('title');
    $('quick-purpose').textContent = word('purpose');
    $('quick-extract').textContent = word('extract');
    $('quick-site').textContent = word('site');
    $('quick-all-label').textContent = word('all');
    $('quick-customize').textContent = word('configure');
    country.placeholder = word('anyCountry') + ' · DE, NL';
    describe();
    update();
  }

  async function initialize() {
    if (initialized || !settings || typeof state.running !== 'boolean') return;
    initialized = true;
    const existing = known || state.running || state.job?.id || state.export?.profile || state.sources?.sources_total;
    if (preference === null && !existing) {
      // Schedules also lists pool IDs. Read only once, on an otherwise empty
      // workspace. A failed local read must not hide an existing user's tools.
      try {
        const [plans, keys] = await Promise.all([api('/api/schedules'), api('/api/api-keys')]);
        known = Boolean(plans.pools?.length || plans.schedules?.length || keys.bootstrapped || keys.keys?.length);
      } catch { known = true; }
    }
    const advanced = preference === 'yes' || !basic.has(currentTab) || (preference === null && (existing || known));
    changeMode(Boolean(advanced), false);
    if (!advanced && preference === null && !state.running) panel.open = true;
    mode.hidden = panel.hidden = false;
    update();
  }

  panel.addEventListener('toggle', () => {
    if (!panel.open && preference === null && !panel.hidden) {
      changeMode(mode.getAttribute('aria-pressed') === 'true');
    }
  });
  mode.addEventListener('click', () => {
    borrowed = '';
    changeMode(mode.getAttribute('aria-pressed') !== 'true');
  });
  document.addEventListener('pwb:tool', event => {
    const {tab, target, borrow} = event.detail;
    if (mode.getAttribute('aria-pressed') === 'true' || (basic.has(tab) && !target.closest('[data-mode-hidden]'))) return;
    if (borrow) {
      changeMode(true, false);
      borrowed = tab;
    } else if (window.confirm(word('enable'))) changeMode(true);
    else event.preventDefault();
  });
  document.addEventListener('pwb:tab', () => {
    const advanced = mode.getAttribute('aria-pressed') === 'true';
    if (!basic.has(currentTab)) {
      if (initialized && !advanced) borrowed = currentTab;
      if (!advanced) changeMode(true, false);
    } else if (borrowed && borrowed !== currentTab) {
      borrowed = '';
      if (advanced) changeMode(false, false);
    }
  });

  function configure() {
    let service = target();
    if (!service) {
      const raw = address.value.trim();
      if (!raw && isSimpleLayout() && TARGET_PRESETS.length) {
        service = TARGET_PRESETS[0];
      } else {
        let url;
        try { url = new URL(raw); } catch { throw Error(t('error.urlRequired')); }
        if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password) throw Error(t('error.urlRequired'));
        service = {name: url.hostname, url: url.href, statuses: [200]};
      }
    }
    const current = getSettings();
    return {...current, ...presets.quick, targets: [{method:'GET', headers:{}, ...service}],
      protocol: goal.value === 'telegram' ? 'socks5' : 'all', countries: country.value.trim(),
      want: Number(count.value), top: Number(count.value), watch: 0, min_anonymity: 'any',
      anonymity: {judge_url:''}, speedtest: {url:''}, source_timeout: Math.min(15, current.source_timeout)};
  }

  function resetOutput() {
    if (output.contains?.(document.activeElement)) status.focus();
    output.hidden = true;
    list.value = '';
    if (nextAction) nextAction.hidden = true;
  }

  function ensureNextAction() {
    if (nextAction) return nextAction;
    if (typeof document.createElement !== 'function' || !status.after) return null;
    nextAction = document.createElement('button');
    nextAction.type = 'button';
    nextAction.id = 'quick-next-action';
    nextAction.className = 'button light compact';
    nextAction.hidden = true;
    nextAction.addEventListener('click', () => {
      if (country.value.trim()) {
        country.value = '';
        nextAction.hidden = true;
        country.dispatchEvent(new Event('change'));
        $('quick-run')?.focus?.();
      } else {
        showTab('sources');
      }
    });
    status.after(nextAction);
    return nextAction;
  }

  function currentPublication(task, snapshot) {
    return snapshot.job?.id === task.id && !snapshot.running && snapshot.job.exit_code === 0 &&
      snapshot.progress?.generation && snapshot.progress.generation === snapshot.export?.generation &&
      snapshot.export.published && !snapshot.export.stale;
  }

  async function loadList(task) {
    try {
      const response = await api('/api/download/proxies.txt', undefined, {download:true});
      if (!response.ok) throw Error();
      // A list this long is for a file: the button beside it saves the whole one.
      if (Number(response.headers.get('Content-Length')) > 512000) throw Object.assign(Error(), {large: true});
      const text = await response.text();
      const latest = await api('/api/state');
      if (task !== job || !currentPublication(task, latest) || task.generation !== latest.export.generation) return;
      let lines = text.trim().split(/\r?\n/).slice(0, task.want);
      if (task.need && lines[0]) {
        // "Only fast" and "only clean": what was found is measured before it is offered.
        const fits = await globalThis.pwbCheck.sift(lines, task.need, task.wanted, message => {
          if (task === job) { task.message = message; update(); }
        });
        if (task !== job) return;
        task.message = !fits ? t('shell.siftFailed') : t(fits.length ? 'shell.sifted' : 'shell.siftedNone', {count: fits.length, total: lines.length});
        lines = fits || lines;
        update();
      }
      list.value = lines.join('\n');
      output.hidden = !list.value;
      // Only follow the operation while the user is still waiting here.
      if (!output.hidden && panel.open && currentTab === 'scan' && document.activeElement === status) {
        $('quick-copy').focus();
      }
    } catch (error) {
      if (task === job) toast(t(error.large ? 'error.listTooLong' : 'error.fileNotReady'), true);
    }
  }

  function update() {
    // The settings come first. Whether something runs is known a moment later, and the service refuses a second start.
    $('quick-run').disabled = $('quick-customize').disabled = !settings || submitting || Boolean(state.running);
    const hideStop = !job || state.job?.id !== job.id || !state.running;
    if (hideStop && document.activeElement === $('quick-stop')) status.focus();
    $('quick-stop').hidden = hideStop;
    if (!job) return;
    if (state.job?.id !== job.id) {
      if (job.seen) { resetOutput(); job = null; status.textContent = ''; }
      return;
    }
    job.seen = true;
    const progress = state.progress || {};
    const valid = currentPublication(job, state);
    const found = valid ? state.export.available : (progress.found ?? progress.passed ?? 0);
    let message = word('found') + ' ' + found + ' / ' + job.want;
    if (progress.stop_reason === 'TARGET_UNAVAILABLE') message += ' · ' + word('unavailable');
    else if (!state.running && !valid) message += ' · ' + t(progress.phase === 'stopped' ? 'phase.stopped' : 'phase.error');
    else if (!state.running && found < job.want) message += ' · ' + word('partial');
    if (valid && job.message) message = job.message;
    if (message !== status.textContent) status.textContent = message;
    if (!valid || !found) {
      resetOutput();
      if (!state.running && job.seen) {
        const btn = ensureNextAction();
        if (btn) {
          btn.textContent = word(country.value.trim() ? 'tryAnyCountry' : 'openSources');
          btn.hidden = false;
        }
      }
      return;
    }
    if (nextAction) nextAction.hidden = true;
    $('quick-connect').textContent = job.telegram ? t('gateway.telegram') : t('mobile.downloadConfig') + ' · Clash';
    if (!job.generation && state.downloads?.includes('proxies.txt')) {
      job.generation = state.export.generation;
      loadList(job);
    }
  }

  goal.addEventListener('change', describe);
  country.addEventListener('change', describe);
  country.addEventListener('input', syncNextAction);
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (!settings || submitting || state.running || !form.reportValidity()) return;
    submitting = true;
    resetOutput();
    job = null;
    status.textContent = t('phase.starting');
    if (document.activeElement === $('quick-run')) status.focus();
    update();
    try {
      const profile = configure(), need = globalThis.pwbCheck?.need?.(), wanted = profile.want;
      // Many of them will not pass, so more are looked for.
      if (need) profile.want = profile.top = Math.max(wanted, Math.min(200, wanted * 3));
      if (profile.denylist !== settings.denylist) throw Error(t('common.saveSettings'));
      const submitted = await api('/api/start', {action:'run', settings:profile, quick_start:true,
        quick_all_sources:$('quick-all').checked});
      job = {id:submitted.id, want:profile.want, telegram:profile.protocol === 'socks5', need, wanted};
      if (initialized && preference === null) changeMode(mode.getAttribute('aria-pressed') === 'true');
      await poll();
    } catch (error) {
      status.textContent = error.message || t('error.app');
    } finally { submitting = false; update(); }
  });
  $('quick-customize').addEventListener('click', () => {
    if (!form.reportValidity() || (settingsFormIsDirty() && !window.confirm(word('replace')))) return;
    try {
      fill(configure(), false);
      changeMode(true);
      panel.open = false;
      $('target-preset').focus();
    } catch (error) { status.textContent = error.message; }
  });
  $('quick-stop').addEventListener('click', () => {
    if (job?.id === state.job?.id && state.running) $('stop').click();
  });
  $('quick-results').addEventListener('click', () => showTab('results'));
  $('quick-copy').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(list.value); toast(t('results.copied')); }
    catch { list.select(); toast(t('toast.copyFailed'), true); }
  });
  $('quick-connect').addEventListener('click', () => {
    if (job?.telegram) {
      showTab('gateway');
      const tab = document.querySelector('[data-gw-tab="tg"]');
      tab?.click();
      const link = $('gw-tg-link');
      const control = link.hasAttribute('href') ? link : tab;
      // In the simple view the button lies under "More settings", and nothing that is folded takes the focus.
      for (let fold = control?.closest('details'); fold; fold = fold.parentElement.closest('details')) fold.open = true;
      control?.focus();
      control?.scrollIntoView({block:'center'});
    } else downloadFile('clash.yaml', $('quick-connect'));
  });
  document.addEventListener('pwb:language', translate);
  document.addEventListener('pwb:settings', update);
  document.addEventListener('pwb:state', () => { initialize(); update(); });
  translate();
  initialize();
})();
