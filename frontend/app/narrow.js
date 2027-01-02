// The same controls serve narrow screens, wide Simple mode, and wide Advanced mode.
// Moving them preserves form state, validation, event handlers, and the user's setup.
if (window.matchMedia && document.querySelector('aside.sidebar nav')) {
  const narrow = window.matchMedia('(width < 768px)');
  const compactFilters = matchMedia('(width < 960px)');
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const menu = $('shell-menu'), filters = $('shell-filters');
  const goal = $('quick-goal'), address = $('quick-url'), options = $('shell-check-options');
  const nav = document.querySelector('aside.sidebar nav');
  const primary = ['unblock', 'scan', 'results', 'gateway', 'sources'];
  const places = new Map();
  let activeMode = ''; // '', 'narrow', 'simple', 'advanced'
  let listEnteredOnce = false;
  let lastRowsSignature = '';
  let rowCopyTimers = new WeakMap();


  // Kit instances
  let focusRing = null;
  let workingCounter = null;
  let gatewaySwitch = null;
  let gatewayStateWord = null;
  let listSkeleton = null;
  let sourceSwitches = [];
  let sourceGroupBusy = false;

  function desiredMode() {
    if (narrow.matches) return 'narrow';
    const docMode = document.documentElement?.dataset?.shellMode;
    if (docMode === 'advanced') return 'advanced';
    if (docMode === 'simple') return 'simple';
    if ($('workspace-mode')?.getAttribute('aria-pressed') === 'true') return 'advanced';
    // The saved answer is known before the first reply of the application.
    try { if (localStorage.getItem('proxy-workbench-advanced-v1') === 'yes') return 'advanced'; } catch {}
    return 'simple';
  }

  function move(node, to, first = false) {
    if (!node || !to) return;
    if (!places.has(node)) {
      const place = document.createComment(node.id || 'desktop');
      node.before(place);
      places.set(node, place);
    }
    if (first) to.prepend(node);
    else to.append(node);
  }

  function restoreAll() {
    for (const [node, place] of places) {
      if (place.parentNode) place.replaceWith(node);
    }
    places.clear();
  }

  function setLabel(node, key) {
    if (!node) return;
    node.dataset.i18n = key;
    node.textContent = t(key);
  }

  function ensureFocusRing() {
    if (!focusRing && globalThis.PWKit?.createFocusRing) {
      focusRing = PWKit.createFocusRing(document);
    }
  }

  function wireFirstRunTiles() {
    if (!globalThis.PWKit?.createTile) return;
    for (const id of ['first-run-unblock', 'first-run-scan']) {
      const el = $(id);
      if (el && !el.dataset.pwTiled) {
        el.dataset.pwTiled = '1';
        PWKit.createTile(el, { spotlight: true });
      }
    }
  }

  function setupWorkingCounter() {
    const el = $('shell-number');
    if (!el || workingCounter || !globalThis.PWKit?.createRollingNumber) return;
    workingCounter = PWKit.createRollingNumber(el, { initial: 0 });
  }

  // Built when the first state is known: the card then shows one answer and no change of mind.
  let gatewayBusy = false;
  function setupGatewaySwitch() {
    const host = $('shell-gateway-switch-row');
    if (!host || gatewaySwitch || !globalThis.PWKit?.createSwitch) return;
    const online = Boolean(state.gateway?.address);
    const btn = document.createElement('button');
    btn.type = 'button';
    host.replaceChildren(btn);
    gatewaySwitch = PWKit.createSwitch(btn, {
      checked: online,
      onChange: async next => {
        if (gatewayBusy || next === Boolean(state.gateway?.address)) return;
        gatewayBusy = true;
        try {
          const answered = new Promise(done => {
            document.addEventListener('pwb:state', done, {once: true});
            setTimeout(done, 4000);
          });
          await (next ? startGateway() : stopGateway());
          await answered;
        } finally {
          gatewayBusy = false;
          syncGatewayShell();
        }
      }
    });
    const stateEl = $('shell-gateway-state');
    if (stateEl && !gatewayStateWord && globalThis.PWKit?.createStateText) {
      gatewayStateWord = PWKit.createStateText(stateEl, {
        initial: t(online ? 'shell.gatewayIsOn' : 'shell.gatewayIsOff')
      });
    }
  }

  function setupListSkeleton() {
    const host = $('shell-list-wrap');
    if (!host || listSkeleton || !globalThis.PWKit?.createSkeleton) return;
    const overlay = $('shell-list-skel');
    if (overlay && !overlay.children.length) {
      for (let i = 0; i < 4; i++) {
        const row = document.createElement('div');
        row.className = 'pw-skel-row';
        const sh = document.createElement('div');
        sh.className = 'pw-skel-shimmer';
        row.appendChild(sh);
        overlay.appendChild(row);
      }
    }
    listSkeleton = PWKit.createSkeleton(host, { delayMs: 300, rows: 4 });
  }

  // Mobile sheet drag-to-dismiss with backdrop scale coupling
  function attachSheetGestures(dialog) {
    if (!dialog || dialog.dataset.pwSheetWired) return;
    dialog.dataset.pwSheetWired = '1';
    const handle = dialog.querySelector('.pw-sheet-handle') || dialog.querySelector('.shell-sheet-head');
    if (!handle) return;
    let startY = 0, dy = 0, startTime = 0, dragging = false;
    handle.addEventListener('pointerdown', e => {
      if (!narrow.matches || !dialog.open || e.target.closest('button')) return;
      dragging = true;
      startY = e.clientY;
      dy = 0;
      startTime = performance.now();
      handle.setPointerCapture?.(e.pointerId);
      dialog.style.transition = 'none';
    });
    handle.addEventListener('pointermove', e => {
      if (!dragging) return;
      const raw = e.clientY - startY;
      dy = raw < 0 ? raw * 0.14 : raw;
      dialog.style.transform = `translate3d(0, ${dy.toFixed(1)}px, 0)`;
    });
    function endDrag() {
      if (!dragging) return;
      dragging = false;
      const dt = Math.max(16, performance.now() - startTime);
      const velocity = (dy / dt) * 1000;
      const h = dialog.getBoundingClientRect().height || 400;
      const shouldClose = dy > h * 0.32 || velocity > 550;
      dialog.style.transition = 'transform 220ms cubic-bezier(0.22, 1, 0.36, 1)';
      if (shouldClose) {
        dialog.style.transform = `translate3d(0, 100%, 0)`;
        setTimeout(() => {
          dialog.style.transform = '';
          dialog.style.transition = '';
          if (dialog.open) dialog.close();
        }, 200);
      } else {
        dialog.style.transform = 'translate3d(0, 0, 0)';
        setTimeout(() => { dialog.style.transform = ''; dialog.style.transition = ''; }, 240);
      }
    }
    handle.addEventListener('pointerup', endDrag);
    handle.addEventListener('pointercancel', endDrag);
  }

  function layout() {
    const mode = desiredMode();
    if (mode === activeMode && (places.size || mode === 'advanced')) return;
    if (mode === 'narrow' || activeMode === 'narrow') closeLangMenu();      // It moves only there. Elsewhere it may be open by now.
    activeMode = mode;
    for (const dialog of [menu, filters]) if (dialog?.open) dialog.close();
    restoreAll();

    const small = mode === 'narrow';
    const simpleWide = mode === 'simple';
    const useShell = small || simpleWide;

    document.documentElement.dataset.shellLayout = mode;
    ensureFocusRing();
    wireFirstRunTiles();

    for (const button of nav.querySelectorAll('.nav')) {
      const tab = button.dataset.tab;
      if (primary.includes(tab)) setLabel(button.querySelector('[data-i18n]'), (useShell ? 'shell.' : 'nav.') + tab);
      else if (small && tab === 'tools') {
        // An icon beside the gear: a sixth name does not fit into the bar.
        move(button, $('shell-gear').parentElement);
        $('shell-gear').before(button);
      }
      else if (small) move(button, $('shell-extra'));
    }
    for (const option of $('start-tab').options) setLabel(option, (useShell ? 'shell.' : 'nav.') + option.value);
    setLabel($('quick-results'), useShell ? 'shell.results' : 'nav.results');
    $('page-label').textContent = t((useShell && primary.includes(currentTab) ? 'shell.' : 'nav.') + currentTab);
    for (const [id, key, legacy] of [['result-search', 'recovery.search', 'filter.searchPlaceholder'],
        ['result-country-typeahead', 'geo.countries', 'geo.countries']]) {
      const field = $(id);
      field.dataset.i18nPlaceholder = useShell ? key : legacy;
      field.placeholder = t(field.dataset.i18nPlaceholder);
    }
    setLabel($('quick-run'), useShell ? 'shell.find' : 'monitor.start');
    setLabel($('collect'), useShell ? 'shell.collect' : 'own.collect');

    if (!useShell) {
      // Advanced desktop mode: restore everything cleanly
      renderConnectPath(state);
      previousTab = undefined;
      address.removeAttribute('placeholder');
      address.removeAttribute('aria-label');
      goal.dispatchEvent(new Event('change'));
      for (const fold of document.querySelectorAll('.shell-fold')) fold.open = false;
      detailFold.open = true;
      $('shell-detail').hidden = true;
      document.documentElement.dataset.pwSheetOpen = '';
      return;
    }

    // Relocate chrome only on narrow screens
    if (small) {
      move(document.querySelector('.brand'), document.querySelector('main > header'), true);
      move(document.querySelector('.header-actions'), $('shell-actions'));
      move($('lang-menu'), menu);
      move(document.querySelector('main > footer'), $('shell-preferences'));
      move($('start-guide'), $('shell-preferences'));
    }

    // Relocate all 4 primary page contents into the clean shell folds
    for (const tab of ['scan', 'results', 'gateway', 'sources']) {
      const page = $('page-' + tab), home = $('shell-' + tab);
      const group = tab === 'results'
        ? (small ? $('shell-tools') : $('shell-results-fold-body'))
        : home.querySelector('.shell-fold');
      for (const child of [...page.children]) {
        if (child !== home) move(child, group);
      }
      move(home, page, true);
    }

    // Check hero controls
    move($('quick-address'), $('shell-site'));
    move($('quick-run'), $('shell-submit'));
    move($('phase'), $('shell-phase'));
    move($('stop'), $('shell-submit'));
    move($('quick-status'), $('shell-feedback'));
    move($('open-network-scan'), $('shell-network'));
    move($('quick-output'), $('shell-feedback'));
    move($('pic-found'), $('shell-feedback'));
    move($('quick-form'), options);
    options.querySelector('summary').after($('quick-form'));
    if (!goal.value) goal.value = 'site';
    goal.dispatchEvent(new Event('change'));

    // The one tool that everybody can use with this list. It does not go into the folds and sheets.
    move($('page-countries'), $('shell-results-tool'));

    // Results: wide Simple puts Copy all in top bar & filters in one row
    const common = small ? $('shell-common') : $('shell-filter-inline');
    move(document.querySelector('.results-tb-search'), common);
    move(document.querySelector('.results-tb-country'), common);
    for (const id of ['result-protocol', 'result-sort']) {
      move($(id).closest('label'), compactFilters.matches ? $('shell-common') : common);
    }
    for (const label of document.querySelectorAll('.results-tb-row-2 .tb-mini-field')) {
      move(label.closest('.field-with-mark') || label, $('shell-secondary'));
    }
    move($('network-type-notice'), $('shell-secondary'));
    move($('result-stability-notice'), $('shell-secondary'));
    move($('result-filter-summary'), small ? $('shell-common') : $('shell-results-fold-body'), !small);
    move($('result-filter-help'), small ? $('shell-common') : $('shell-results-fold-body'), !small);
    move($('export'), $('shell-downloads'));
    for (const file of ['proxies.txt', 'ranked.csv', 'ranked.json']) {
      move(document.querySelector('.results-tb-downloads [data-download="' + file + '"]'), $('shell-downloads'));
    }
    move($('program-export'), $('shell-programs'));
    move($('result-pagination'), $('shell-pages'));
    move($('row-recheck-queue'), $('shell-pages'));
    move($('result-read-warning'), $('shell-pages'));
    if (simpleWide) {
      move($('shell-copy'), $('shell-results-primary'));
    } else {
      move($('shell-copy'), $('shell-copy-bar'));
    }

    // Gateway hero controls
    move($('connect-disconnect'), $('shell-gateway-action'));
    move(document.querySelector('.gateway-heading-row'), $('shell-endpoint'));
    const gwAccess = $('gateway-access');
    if (gwAccess) {
      move(gwAccess, $('shell-endpoint'));
      const hint = gwAccess.querySelector('.hint');
      move(hint, $('shell-gateway-more'));
      $('shell-gateway-more').querySelector('summary').after(hint);
    }
    renderConnectPath(state);

    // Sources hero controls
    move($('collect'), $('shell-source-action'));
    move($('collect-status'), $('shell-sources-summary-wrap'));

    setupWorkingCounter();
    setupListSkeleton();
    listEnteredOnce = false;
    refresh();
  }

  function renderSettingsRows() {
    const box = $('shell-settings-rows');
    if (!box) return;
    const isDark = document.documentElement.dataset.theme === 'dark';
    const isAdv = $('workspace-mode')?.getAttribute('aria-pressed') === 'true';
    const startVal = $('start-tab')?.selectedOptions[0]?.textContent;
    const langName = t('lang.currentName') || lang.toUpperCase();
    const chevron = typeof pwIcon === 'function' ? pwIcon('chevronRight', 16) : '';
    const rows = [
      { id: 'shell-row-lang', icon: 'globe', label: t('shell.langLabel'), val: langName, run: langBtn => {
        const langMenu = $('lang-menu');
        if (typeof openLangMenu === 'function' && langMenu) {
          if (langMenu.classList.contains('hidden')) openLangMenu(langBtn);
          else closeLangMenu();
        } else {
          $('lang-toggle')?.click();
        }
      } },
      { id: 'shell-row-theme', icon: isDark ? 'moon' : 'sun', label: t('shell.themeLabel'), val: t(isDark ? 'shell.themeDark' : 'shell.themeLight'), run: () => { $('theme-toggle')?.click(); renderSettingsRows(); } },
      { id: 'shell-row-mode', icon: 'sliders', label: t('shell.modeLabel'), val: t(isAdv ? 'shell.modeAdvanced' : 'shell.modeSimple'), run: () => { $('workspace-mode')?.click(); renderSettingsRows(); } },
    ];
    if (!$('start-tab-field')?.hidden) {
      rows.push({
        id: 'shell-row-start', icon: 'play', label: t('shell.startLabel'), val: startVal,
        run: () => {
          const sel = $('start-tab');
          if (!sel) return;
          sel.value = sel.value === 'unblock' ? 'scan' : 'unblock';
          sel.dispatchEvent(new Event('change'));
          renderSettingsRows();
        }
      });
    }
    const updates = globalThis.pwbSelfUpdate?.();
    if (updates) {
      rows.push({id: 'shell-row-update', icon: 'refresh', label: updates.label, val: updates.value, run: updates.toggle});
    }
    rows.push({id: 'shell-row-write', icon: 'help', label: uiLabel('github.writeUs'), val: '', run: () => { $('shell-menu')?.close(); reportProblem('help', {pressed: 'help'}); }});
    rows.push({id: 'shell-row-about', icon: 'star', label: uiLabel('github.about'), val: PRODUCT_VERSION, run: () => aboutProject.open()});
    const focused = box.contains(document.activeElement) && document.activeElement.id;
    box.replaceChildren(...rows.map(item => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'shell-setting-row';
      btn.id = item.id;
      if (item.id === 'shell-row-lang') {
        btn.setAttribute('aria-haspopup', 'menu');
        btn.setAttribute('aria-controls', 'lang-menu');
        btn.setAttribute('aria-expanded', 'false');
      }
      const ico = typeof pwIcon === 'function' ? pwIcon(item.icon, 18) : '';
      btn.innerHTML = `<span class="shell-setting-ico">${ico}</span>` +
        `<span class="shell-setting-label">${esc(item.label)}</span>` +
        `<span class="shell-setting-val">${esc(item.val)}</span>` +
        `<span class="shell-setting-chev">${chevron}</span>`;
      btn.onclick = event => {
        event.stopPropagation();      // The page closes the list of languages at any click it hears of.
        item.run(btn);
      };
      return btn;
    }));
    if (focused) $(focused)?.focus({preventScroll: true});
  }

  function openSheet(dialog) {
    if (!dialog) return;
    if (dialog === menu) renderSettingsRows();
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
    if (narrow.matches) document.documentElement.dataset.pwSheetOpen = 'bottom';
  }
  document.addEventListener('pwb:self-update', () => { if (menu?.open) renderSettingsRows(); });
  $('shell-gear').onclick = () => openSheet(menu);
  $('shell-filter').onclick = () => openSheet(filters);
  $('shell-save').onclick = () => { openSheet(filters); ($('export').disabled ? $('shell-downloads').querySelector('button:enabled') : $('export'))?.focus(); };
  for (const dialog of [menu, filters]) {
    if (!dialog) continue;
    attachSheetGestures(dialog);
    dialog.querySelector('.shell-sheet-head button').onclick = () => dialog.close();
    dialog.addEventListener('click', event => {
      const r = dialog.getBoundingClientRect();
      if (event.target === dialog && (event.clientY < r.top || event.clientX < r.left || event.clientX > r.right || event.clientY > r.bottom)) {
        dialog.close();
      }
    });
    dialog.addEventListener('close', () => {
      if (!document.querySelector('dialog.shell-sheet[open], #details-dialog[open]')) {
        document.documentElement.dataset.pwSheetOpen = '';
      }
    });
  }
  if ($('details-dialog')) attachSheetGestures($('details-dialog'));
  menu.addEventListener('close', closeLangMenu);
  menu.addEventListener('click', event => {
    if (event.target.closest('.nav, #open-tool-finder, #recent-errors, [data-guide="jump"]')) menu.close();
  }, true);
  document.addEventListener('invalid', event => {
    if (activeMode !== 'advanced' && options.contains(event.target)) options.open = true;
  }, true);
  $('shell-preset').onclick = () => {
    goal.value = 'site';
    goal.dispatchEvent(new Event('change'));
    address.focus();
  };
  function showGoal() {
    if (activeMode === 'advanced' || !activeMode) return;
    if (!goal.value) {
      goal.value = 'site';
      goal.dispatchEvent(new Event('change'));
      return;
    }
    const preset = $('shell-preset');
    preset.hidden = !['telegram', 'youtube'].includes(goal.value);
    preset.textContent = goal.selectedOptions[0].textContent;
    address.placeholder = t('shell.website');
    address.setAttribute('aria-label', address.placeholder);
    address.required = false;
  }
  goal.addEventListener('change', showGoal);

  // The country is asked before the search. The field with several codes under "More settings" keeps the same value.
  const countryCodes = $('quick-countries'), countrySelect = $('shell-country-select');
  function showCountries() {
    const value = countryCodes.value.trim().toUpperCase();
    // The words of a language can come after the page. Then the list is made once more.
    const known = lang + ' ' + t('shell.anyCountry');
    if (countrySelect.dataset.lang !== known) {
      countrySelect.dataset.lang = known;
      const rows = COUNTRIES_LIST.map(c => [getCountryName(c.code), c.code]).sort((a, b) => a[0].localeCompare(b[0], lang));
      countrySelect.replaceChildren(new Option(t('shell.anyCountry'), ''), ...rows.map(([name, code]) => new Option(name, code)));
    }
    countrySelect.querySelector('[data-several]')?.remove();
    if (value && ![...countrySelect.options].some(option => option.value === value)) {
      const several = new Option(value, value);
      several.dataset.several = '';
      countrySelect.add(several, 1);
    }
    countrySelect.value = value;
  }
  countrySelect.addEventListener('change', () => {
    countryCodes.value = countrySelect.value;
    countryCodes.dispatchEvent(new Event('change'));
  });
  countryCodes.addEventListener('change', showCountries);
  document.addEventListener('pwb:language', showCountries);
  showCountries();

  // The count is visible before the search and stays in sync with #quick-count under "More settings".
  const countInput = $('quick-count'), countSelect = $('shell-count-select');
  function showCount() {
    if (!countInput || !countSelect) return;
    const value = String(countInput.value || '20').trim();
    countSelect.querySelector('[data-custom]')?.remove();
    if (value && ![...countSelect.options].some(option => option.value === value)) {
      const custom = new Option(value, value);
      custom.dataset.custom = '';
      countSelect.add(custom);
    }
    countSelect.value = value || '20';
  }
  if (countInput && countSelect) {
    countSelect.addEventListener('change', () => {
      countInput.value = countSelect.value;
      countInput.dispatchEvent(new Event('input', {bubbles: true}));
      countInput.dispatchEvent(new Event('change', {bubbles: true}));
    });
    countInput.addEventListener('input', showCount);
    countInput.addEventListener('change', showCount);
    showCount();
  }

  function completeHost() {
    const value = address.value.trim();
    if (activeMode !== 'advanced' && /^[^\s/:?#]+(?::[0-9]+)?(?:[/?#]\S*)?$/.test(value)) {
      address.value = 'https://' + value;
    }
  }
  $('quick-run').addEventListener('click', completeHost);
  address.addEventListener('keydown', event => { if (event.key === 'Enter') completeHost(); });

  let run, samples = [0], shownPath = '';
  function progress() {
    if (activeMode === 'advanced' || !activeMode || document.hidden || currentTab !== 'scan') return;
    const job = state.job || {}, reading = state.progress || {};
    const current = state.export?.published && !state.export.stale;
    const count = state.running ? (reading.found ?? reading.passed ?? 0)
      : current ? (state.export.available ?? 0) : (reading.passed ?? 0);
    const visible = state.running || (job.action !== 'collect' && (count > 0 || job.id));
    $('shell-progress').hidden = !visible;
    $('shell-phase').hidden = !state.running && (count > 0 || !job.id || Boolean($('quick-status').textContent));
    // One button at a time: Find turns into Stop, and the keyboard stays on it.
    const focused = document.activeElement;
    $('shell-scan').classList.toggle('checking', Boolean(state.running));
    if (focused === $('quick-run') && state.running) $('stop').focus({preventScroll: true});
    if (!visible) return;
    const total = Number(reading.candidates) || 0, done = Math.min(Number(reading.checked) || 0, total);
    const known = state.running && total > 0;
    const caption = $('shell-caption');
    caption.textContent = known ? t('shell.checkedOf', {done: fmt(done), total: fmt(total)})
      : state.running ? $('phase').textContent : t('shell.openList');
    $('shell-bar').hidden = !state.running;
    $('shell-bar').classList.toggle('waiting', !known);
    $('shell-bar').firstElementChild.style.transform = known ? `scaleX(${Math.max(.02, done / total).toFixed(3)})` : '';
    if (run !== job.id) { run = job.id; samples = [0]; }
    $('shell-working').setAttribute('aria-label', t('shell.working') + ' ' + fmt(count) + ' · ' + t('shell.results'));
    if (samples.length > 1 && samples.at(-1) === count && shownPath) return;
    samples.push(count);
    samples = samples.slice(-20);
    const high = Math.max(...samples, 1);
    const points = samples.map((v, i) => [4 + 154 * i / Math.max(1, samples.length - 1), 41 - 35 * v / high]);
    let path = 'M' + points[0];
    for (let i = 1; i < points.length; i++) {
      const [x, y] = points[i], [previous, last] = points[i - 1];
      const mid = (previous + x) / 2;
      path += ' C' + [mid, last, mid, y, x, y];
    }
    const [x, y] = points.at(-1);
    $('shell-line').setAttribute('d', shownPath = path);
    if (!reduce.matches) {
      $('shell-line').animate([{strokeDashoffset:1}, {strokeDashoffset:0}], {duration:400, easing:'cubic-bezier(0.22, 1, 0.36, 1)'});
    }
    $('shell-area').setAttribute('d', path + ' V48 H4 Z');
    $('shell-tip').setAttribute('cx', x);
    $('shell-tip').setAttribute('cy', y);
    if (workingCounter) workingCounter.set(count);
    else animateNumber($('shell-number'), count);
  }

  function syncGatewayShell() {
    if (activeMode === 'advanced' || !activeMode || gatewayBusy) return;
    const known = typeof state?.running === 'boolean', card = $('shell-gateway-switch-card');
    $('shell-gateway').classList.toggle('waiting', !known);
    card.setAttribute('aria-busy', String(!known));
    if (!known) return;
    setupGatewaySwitch();
    const online = Boolean(state.gateway?.address);
    const conns = Number(state.gateway?.active || 0);      // `connections` counts all since the start.
    const empty = online && Number(state.gateway.available ?? state.gateway.proxies) === 0;
    if (gatewaySwitch) gatewaySwitch.set(online);
    const swBtn = $('shell-gateway-switch-row')?.querySelector('.pw-switch');
    if (swBtn) swBtn.setAttribute('aria-label', t('shell.gatewaySwitch'));
    if (gatewayStateWord) {
      gatewayStateWord.set(t(online ? 'shell.gatewayIsOn' : 'shell.gatewayIsOff'), online ? 1 : -1);
    } else if ($('shell-gateway-state')) {
      $('shell-gateway-state').textContent = t(online ? 'shell.gatewayIsOn' : 'shell.gatewayIsOff');
    }
    $('shell-gateway').classList.toggle('on', online);
    const hintEl = $('shell-gateway-hint');
    if (hintEl) hintEl.textContent = t(empty ? 'shell.gatewayEmptyHint' : online ? 'shell.gatewayOnHint' : 'shell.gatewayOffHint');
    $('shell-gateway').classList.toggle('empty', empty);
    $('shell-gateway-find').hidden = !empty;
    const usersText = $('shell-gateway-users-text');
    if (usersText) {
      usersText.textContent = conns > 0
        ? t('shell.gatewayUsersCount', { count: fmt(conns) })
        : t('shell.gatewayUsersNone');
    }
    const usersBtn = $('shell-gateway-users-open');
    if (usersBtn) usersBtn.disabled = !online;
  }

  $('shell-gateway-find').onclick = () => showTab('scan');
  if ($('shell-gateway-users-open')) {
    $('shell-gateway-users-open').onclick = () => {
      const more = $('shell-gateway-more');
      if (more) more.open = true;
      const target = $('gateway-connections');
      if (target) {
        target.scrollIntoView({ block: 'center', behavior: reduce.matches ? 'instant' : 'smooth' });
        target.querySelector('button')?.focus({ preventScroll: true });
      }
    };
  }

  // Sources grouping & switches
  function parseSourceLines() {
    const raw = ($('sources')?.value || '').split('\n').map(l => l.trim()).filter(Boolean);
    const groups = { http: [], socks5: [], socks4: [], other: [] };
    for (const line of raw) {
      const parts = line.split(/\s+/);
      const prefix = parts.length > 1 ? parts[0].toLowerCase() : 'http';
      const url = parts.at(-1);
      if (prefix === 'http' || prefix === 'https') groups.http.push({ line, url });
      else if (prefix === 'socks5' || prefix === 'socks5h') groups.socks5.push({ line, url });
      else if (prefix === 'socks4' || prefix === 'socks4a') groups.socks4.push({ line, url });
      else groups.other.push({ line, url });
    }
    return { total: raw.length, raw, groups };
  }

  // The table below shows the catalogue in pages of fifty. The groups need all of it.
  let shellCatalog = null, catalogRequest = 0;
  async function loadShellCatalog() {
    if (activeMode === 'advanced' || !activeMode || currentTab !== 'sources') return;
    const request = ++catalogRequest;
    try {
      const view = await api('/api/source-catalog?limit=500&state=collectable');
      if (request !== catalogRequest) return;
      shellCatalog = Array.isArray(view?.sources) ? view.sources : [];
    } catch {
      if (request !== catalogRequest) return;
      shellCatalog ??= [];     // The table below says what went wrong. The saved addresses still count.
    }
    sources();
  }

  // The number stays on one line with the word it belongs to.
  function listsOn(count) {
    return t('shell.sourcesOn.' + new Intl.PluralRules(lang).select(count), {count: fmt(count)})
      .replace(/ (?=\d)|(?<=\d) /g, '\u00a0');
  }

  // Every list belongs to exactly one group, so the groups add up to the whole.
  function sourceFamily(row) {
    const families = new Set((row.protocols || []).map(name => name.toLowerCase().replace(/^https$/, 'http').replace(/^(socks[45])[ah]$/, '$1')));
    const [only] = families;
    return families.size === 1 && ['http', 'socks4', 'socks5'].includes(only) ? only : 'other';
  }

  function sources() {
    if (activeMode === 'advanced' || !activeMode || currentTab !== 'sources') return;
    const list = $('shell-address'), selected = list.value;
    const parsed = parseSourceLines();
    const urls = [...new Set(parsed.raw.map(line => line.split(/\s+/).at(-1)).filter(Boolean))];
    list.replaceChildren(...urls.map(url => new Option(url, url)));
    if (urls.includes(selected)) list.value = selected;
    list.title = list.value;
    list.parentElement.hidden = !urls.length;

    $('shell-sources').classList.toggle('waiting', !shellCatalog);
    $('shell-sources-hero').setAttribute('aria-busy', String(!shellCatalog));
    if (!shellCatalog) return;
    const publicOn = Boolean($('use_sources')?.checked);
    const catRows = (shellCatalog || []).filter(row => row.collectable);
    const isOn = row => row.selected && !row.download_disabled;
    const activeCatCount = catRows.length ? catRows.filter(isOn).length : urls.length;
    $('shell-sources-summary').textContent = publicOn ? listsOn(activeCatCount) : t('shell.sourcesPaused');
    $('shell-source-status').textContent = t('sources.public') + ' · ' +
      (publicOn ? fmt(activeCatCount) : t('sources.off'));

    // Build group switch rows
    const host = $('shell-source-groups');
    if (!host || !globalThis.PWKit?.createSwitch) return;
    for (const sw of sourceSwitches) sw.destroy?.();
    sourceSwitches = [];
    const defs = [
      { key: 'public', label: t('shell.groupPublic'), desc: publicOn ? t('shell.groupSummary', { on: fmt(activeCatCount), total: fmt(catRows.length || urls.length) }) : t('shell.sourcesPaused'), checked: publicOn, toggle: async next => {
        // Only this field is saved. What else stands unsaved in the form below stays unsaved.
        try {
          settings = await api('/api/settings', {...await api('/api/settings'), use_sources: next});
          $('use_sources').checked = next;
          updateSourceCount();
        } catch (error) {
          toast(error.message, true);
        }
        sources();
      }},
      { key: 'http', label: t('shell.groupHttp') },
      { key: 'socks5', label: t('shell.groupSocks5') },
      { key: 'socks4', label: t('shell.groupSocks4') },
      { key: 'other', label: t('shell.groupOther') },
    ];
    const focused = host.contains(document.activeElement) && document.activeElement.closest('[data-group]')?.dataset.group;
    host.replaceChildren();
    for (const def of defs) {
      let checked = def.checked;
      let desc = def.desc;
      let members = [];
      let totalInGroup = 0;
      let onInGroup = 0;
      if (def.key !== 'public') {
        if (catRows.length) {
          members = catRows.filter(row => sourceFamily(row) === def.key);
          totalInGroup = members.length;
          onInGroup = members.filter(isOn).length;
        } else {
          const g = parsed.groups[def.key] || [];
          totalInGroup = g.length;
          onInGroup = publicOn ? g.length : 0;
        }
        if (!totalInGroup) continue;
        checked = publicOn && onInGroup > 0;
        desc = t('shell.groupSummary', { on: fmt(publicOn ? onInGroup : 0), total: fmt(totalInGroup) });
      }
      const row = document.createElement('div');
      row.className = 'shell-group-row';
      row.dataset.group = def.key;
      const copy = document.createElement('div');
      copy.className = 'shell-group-copy';
      copy.innerHTML = `<strong>${esc(def.label)}</strong><small>${esc(desc)}</small>`;
      const ctrl = document.createElement('div');
      const swBtnEl = document.createElement('button');
      swBtnEl.type = 'button';
      swBtnEl.setAttribute('aria-label', def.label);
      ctrl.append(swBtnEl);
      const tile = document.createElement('span');
      tile.className = 'shell-tile';
      tile.dataset.kind = def.key;
      tile.setAttribute('aria-hidden', 'true');
      tile.innerHTML = pwIcon({public: 'globe', http: 'link', socks5: 'bolt', socks4: 'clock', other: 'layers'}[def.key], 22);
      row.append(tile, copy, ctrl);
      host.append(row);
      const sw = PWKit.createSwitch(swBtnEl, {
        checked,
        onChange: async next => {
          if (def.toggle) return def.toggle(next);
          if (sourceGroupBusy) return sources();
          sourceGroupBusy = true;
          try {
            const ids = members.filter(row => isOn(row) !== next).map(row => row.id);
            if (ids.length) await catalogAction('/api/sources/toggle', {ids, disabled: !next});
            await loadShellCatalog();
            sources();
          } catch (err) {
            toast(err.message, true);
            sources();
          } finally {
            sourceGroupBusy = false;
          }
        }
      });
      const swBtn = ctrl.querySelector('.pw-switch');
      if (swBtn) {
        swBtn.setAttribute('aria-label', def.label);
        swBtn.querySelector('.pw-switch-label')?.setAttribute('hidden', '');
      }
      // Without the public lists a group has nothing to switch.
      if (swBtn && def.key !== 'public') swBtn.disabled = !publicOn;
      sourceSwitches.push(sw);
      if (focused === def.key) swBtn?.focus({preventScroll: true});
    }
  }
  $('shell-address').onchange = event => { event.target.title = event.target.value; };
  $('shell-copy-source').onclick = async () => {
    try {
      await navigator.clipboard.writeText($('shell-address').value);
      toast(t('results.copied'));
    } catch { toast(t('toast.copyFailed'), true); }
  };
  new MutationObserver(sources).observe($('source-count'), { childList: true });
  $('use_sources')?.addEventListener('change', sources);
  $('sources')?.addEventListener('input', sources);

  function updateCopy() {
    $('shell-copy').disabled = resultState.loading || !resultData?.total || !resultData?.rows?.length || !resultState.digest || state.running;
  }

  function speedMeta(latencyMs) {
    if (!Number.isFinite(latencyMs)) return { ratio: 0.16, band: 'slow', word: '' };
    const ratio = Math.max(0.16, Math.min(1, 1 - (latencyMs - 25) / 450));
    if (latencyMs <= 120) return { ratio, band: 'fast', word: t('shell.speedFast') };
    if (latencyMs <= 300) return { ratio, band: 'mid', word: t('shell.speedNormal') };
    return { ratio, band: 'slow', word: t('shell.speedSlow') };
  }

  function showCopyFeedback(btn) {
    btn.dataset.copied = 'true';
    const prev = rowCopyTimers.get(btn);
    if (prev) clearTimeout(prev);
    const id = setTimeout(() => { delete btn.dataset.copied; rowCopyTimers.delete(btn); }, 1800);
    rowCopyTimers.set(btn, id);
  }

  // The side panel starts with what everybody looks for: the country, the speed, Copy and four
  // plain lines. The measurements stay unchanged below, folded in the simple view.
  const detailFold = $('shell-detail-more');
  function countryText(code) {
    return /^[A-Z]{2}$/.test(code) ? getCountryName(code) : '';
  }

  function detailLines(row) {
    const checked = globalThis.pwbCheck?.of(row.proxy);
    const speed = checked?.tried && !checked.silent ? pwbCheck.speedText(checked) : row.speed && Number.isFinite(row.speed.mbps) && (!row.speed.state || row.speed.state === 'ok') && row.speed.partial !== true
      ? new Intl.NumberFormat(lang, {maximumFractionDigits: row.speed.mbps < 10 ? 1 : 0}).format(row.speed.mbps) + ' ' + t('col.mbps')
      : t('shell.notChecked');
    const hides = {elite: 'hidesYes', anonymous: 'hidesPartly', transparent: 'hidesNo'}[row.anonymity?.level] || 'notChecked';
    let sites = '…';
    const targets = row.detailContext?.targets;
    if (targets) {
      const passed = new Set((Array.isArray(row.samples) ? row.samples : []).filter(item => item?.ok === true).map(item => item.target));
      sites = targets.filter((_, index) => passed.has(index)).map(target => target.name || target.url).filter(Boolean).join(', ') || '—';
    }
    const age = Number.isFinite(row.checked_at) ? Date.now() / 1000 - row.checked_at : row.age_seconds;
    let last = t('shell.notChecked');
    if (Number.isFinite(age)) {
      const [unit, scale] = age >= 86400 ? ['day', 86400] : age >= 3600 ? ['hour', 3600] : ['minute', 60];
      last = new Intl.RelativeTimeFormat(lang, {numeric: 'auto'}).format(-Math.max(age >= 60 ? 1 : 0, Math.floor(age / scale)), age < 60 ? 'second' : unit);
    }
    const clean = globalThis.pwbCheck?.ready() ? [['lineClean', pwbCheck.cleanText(checked) + (checked?.lists?.length ? ': ' + checked.lists.join(', ') : ''),
      {clean: 'hidesYes', listed: 'hidesNo'}[checked?.clean] || '']] : [];
    return [['lineSpeed', speed, ''], ...clean, ['lineHides', t('shell.' + hides), hides], ['lineWorks', sites, ''], ['lineLast', last, '']];
  }

  function drawDetail(row) {
    const head = $('shell-detail');
    const own = String(row.country || '').toUpperCase(), exit = String(row.exit_country || '').toUpperCase();
    const code = countryText(own) ? own : exit;
    const country = countryText(code) || t('regions.unlocated');
    const differs = countryText(own) && countryText(exit) && own !== exit;
    const speed = speedMeta(row.latency_ms);
    const latency = Number.isFinite(row.latency_ms) ? ms(Math.round(row.latency_ms)) : '';
    head.hidden = false;
    head.innerHTML = '<div class="shell-detail-top">' +
      `${getCountryFlag(code)}` +
      `<span class="shell-detail-copy"><strong>${esc(country)}</strong>` +
      `<small>${esc([speed.word, latency].filter(Boolean).join(' · '))}</small>` +
      (differs ? `<small>${esc(t('shell.exitSees', {country: countryText(exit)}))}</small>` : '') + '</span>' +
      `<button type="button" class="pw-btn pw-btn-primary pw-copy-btn" id="shell-detail-copy"><span class="pw-copy-icons" aria-hidden="true">${pwIcon('copy', 20)}${pwIcon('check', 20)}</span><span>${esc(t('shell.copyProxy'))}</span></button></div>` +
      '<dl class="shell-detail-lines">' + detailLines(row).map(([key, value, mark]) =>
        `<div><dt>${esc(t('shell.' + key))}</dt><dd data-mark="${mark}">${esc(value)}</dd></div>`).join('') + '</dl>' +
      (globalThis.pwbCheck?.ready() && pwbCheck.can(String(row.proxy)) ? `<button type="button" class="pw-btn shell-detail-check" id="shell-detail-check" ${pwbCheck.busy() ? 'disabled' : ''}>${esc(t(pwbCheck.busy() ? 'shell.checking' : 'shell.checkRun'))}</button>` : '');
    if ($('shell-detail-check')) $('shell-detail-check').onclick = () => pwbCheck.measure([String(row.proxy)]);
    const button = $('shell-detail-copy');
    button.onclick = async () => {
      try {
        await navigator.clipboard.writeText(row.proxy.includes('://') ? row.proxy : `${row.protocol || 'http'}://${row.proxy}`);
        showCopyFeedback(button);
      } catch { toast(t('toast.copyFailed'), true); }
    };
  }

  // The body is filled in two steps: a spinner, then the full measurement or the reason why it is missing.
  function detailChanged() {
    if (activeMode === 'advanced' || !activeMode) return;
    const body = $('details-body'), waiting = Boolean(body.querySelector('.details-loading'));
    const name = $('details-title').textContent;
    const row = !waiting && detailRow || resultData?.rows?.find(item => item.proxy === name);
    if (waiting) detailFold.open = false;
    else if (body.querySelector('#detail-retry')) detailFold.open = true;
    if (row) drawDetail(row);
    else $('shell-detail').hidden = true;
  }
  new MutationObserver(records => {
    if (records.some(record => record.target.id === 'details-body')) detailChanged();
  }).observe($('details-body'), {childList: true});

  let displayedOffset = 0;
  function results() {
    if (activeMode === 'advanced' || !activeMode || currentTab !== 'results') return;
    const data = resultData, list = $('shell-list');
    const busy = resultState.loading;
    list.inert = busy;
    list.setAttribute('aria-busy', String(busy));
    if (listSkeleton) {
      if (busy) listSkeleton.start();
      else listSkeleton.stop();
    }
    updateCopy();
    if (busy) return;
    const view = document.querySelector('#results-view-tabs .active [data-i18n]');
    const totalStr = fmt(data?.total);
    $('shell-total').textContent = resultState.view === 'fresh' || !view ? totalStr : view.textContent + ' · ' + totalStr;
    if ($('shell-total-wide')) $('shell-total-wide').textContent = totalStr;
    $('shell-pages').classList.toggle('single-page', !data || data.total <= resultPageSize);
    $('shell-pages').classList.toggle('is-empty', !data || !data.total);
    const rows = data?.rows || [];
    // The bar goes away only when nothing was found yet. The counts follow the search and the filters,
    // so a search without a match looks the same in them.
    const query = resultQuery();
    const filtered = Object.keys(resultFilterDefaults).some(key => key !== 'min_success' && (query[key] ?? '') !== resultFilterDefaults[key]);
    $('shell-results').classList.toggle('untouched', !rows.length && Boolean(data) && data.counts?.all === 0 && !filtered && !state.export?.available);
    $('shell-results-primary').hidden = !rows.length;
    $('shell-copy-bar').hidden = !rows.length || activeMode !== 'narrow';

    if (!rows.length) {
      displayedOffset = 0;
      const retry = $('results-retry');
      const errText = $('result-rows').querySelector('.empty-table-title')?.textContent;
      const broken = data?.snapshot_state === 'broken';
      const countryCode = !retry && !broken && typeof singleCountryCode === 'function' ? singleCountryCode(query.country) : '';
      const otherFiltered = Boolean(query.collection) || Object.keys(resultFilterDefaults).some(
        key => key !== 'min_success' && key !== 'country' && (query[key] ?? '') !== resultFilterDefaults[key]
      );
      const countryEmpty = Boolean(countryCode) && !otherFiltered && resultState.view === 'fresh' && !(data?.counts?.fresh > 0);
      const countryLabel = countryEmpty ? (countryText(countryCode) || countryCode) : '';
      const fallbackDesc = filtered ? (errText || t('shell.emptyDesc')) : t('shell.emptyDesc');
      if (globalThis.PWKit?.createStateCard) {
        const cardHost = document.createElement('div');
        cardHost.className = 'shell-state-slot';
        list.replaceChildren(cardHost);
        PWKit.createStateCard(cardHost, {
          kind: retry ? 'error' : 'empty',
          title: retry ? t('shell.errorTitle') : countryEmpty ? t('shell.countryEmptyTitle', {country: countryLabel}) : t(filtered ? 'shell.noMatchTitle' : 'shell.emptyTitle'),
          description: retry ? (errText || t('error.app')) : countryEmpty ? t('shell.countryEmptyDesc', {country: countryLabel}) : fallbackDesc,
          actionLabel: retry ? t('results.retry') : countryEmpty ? t('shell.countrySearchStart', {country: countryLabel}) : t(filtered ? 'shell.resetFilters' : 'shell.title'),
          onAction: () => {
            if (retry) return loadResults();
            if (countryEmpty) return searchProxiesForCountry(countryCode);
            if (!filtered) return showTab('scan');
            changeResultFilter('reset');
            (narrow.matches ? $('shell-filter') : $('result-search')).focus({preventScroll: true});
          },
        });
        if (countryEmpty) {
          const resetBtn = document.createElement('button');
          resetBtn.type = 'button';
          resetBtn.className = 'pw-btn shell-country-reset';
          resetBtn.textContent = t('shell.resetFilters');
          resetBtn.onclick = () => {
            changeResultFilter('reset');
            (narrow.matches ? $('shell-filter') : $('result-search')).focus({preventScroll: true});
          };
          cardHost.append(resetBtn);
        }
      } else {
        const empty = document.createElement('p');
        empty.textContent = countryEmpty ? t('shell.countryEmptyDesc', {country: countryLabel}) : (errText || t('results.empty'));
        const action = document.createElement('button');
        action.type = 'button';
        action.className = 'pw-btn pw-btn-primary';
        action.textContent = t(retry ? 'results.retry' : countryEmpty ? 'shell.countrySearchStart' : 'shell.title', countryEmpty ? {country: countryLabel} : undefined);
        action.onclick = () => retry ? loadResults() : countryEmpty ? searchProxiesForCountry(countryCode) : showTab('scan');
        list.replaceChildren(empty, action);
      }
      return;
    }

    const fromPager = !filters.open && data.offset !== displayedOffset;
    displayedOffset = data.offset;
    const listed = globalThis.pwbCheck?.arrange(rows) || rows;      // Speed and cleanliness: order and filters.
    if (!listed.length) {
      const host = document.createElement('div');
      host.className = 'shell-state-slot';
      list.replaceChildren(host);
      PWKit.createStateCard(host, {kind: 'empty', title: t('shell.checkNone'), description: t('shell.checkNoneHint'),
        actionLabel: t('shell.resetFilters'), onAction: () => pwbCheck.reset()});
      return;
    }
    const signature = listed.map(r => r.proxy).join('|');
    const shouldStagger = !listEnteredOnce && !reduce.matches && signature !== lastRowsSignature;
    lastRowsSignature = signature;

    const copySvg = typeof pwIcon === 'function' ? pwIcon('copy', 17) : '';
    const checkSvg = typeof pwIcon === 'function' ? pwIcon('check', 17) : '';

    list.replaceChildren(...listed.map((row, idx) => {
      const item = document.createElement('div');
      item.className = 'shell-proxy';
      item.setAttribute('role', 'group');
      const proxy = String(row.proxy);
      const protocol = row.protocol || proxy.match(/^([\w+.-]+):\/\//)?.[1] || 'http';
      const displayAddr = proxy.replace(/^[\w+.-]+:\/\//, '');
      const fullAddr = proxy.includes('://') ? proxy : `${protocol}://${proxy}`;
      const valid = Number.isFinite(row.latency_ms);
      const latency = valid ? ms(Math.round(row.latency_ms)) : '—';
      const speed = speedMeta(row.latency_ms);
      const country = String(row.country || row.exit_country || '').toUpperCase();
      const countryLabel = countryText(country) || t('regions.unlocated');

      const mainBtn = document.createElement('button');
      mainBtn.type = 'button';
      mainBtn.className = 'shell-proxy-main';
      mainBtn.setAttribute('aria-haspopup', 'dialog');
      mainBtn.setAttribute('aria-label', [t('results.details'), displayAddr, speed.word, valid ? latency : '', protocol, countryLabel].filter(Boolean).join(' · '));
      mainBtn.innerHTML =
        getCountryFlag(country) +
          `<span class="shell-host pw-proxy-host">${esc(displayAddr)}</span>` +
          `<span class="pw-proxy-metric">` +
            `<span class="pw-proxy-track" aria-hidden="true" ${valid ? '' : 'hidden'}><span class="pw-proxy-bar" data-speed="${speed.band}"></span></span>` +
            `<span class="pw-proxy-ms">${speed.word ? esc(speed.word) + ' · ' : ''}${esc(latency)}</span>` +
          `</span>` +
        `<span class="shell-protocol pw-proto-pill">${esc(protocol.toUpperCase())}</span>` +
        `<span class="shell-country">${esc(countryLabel)}</span>`;
      // The page's own policy refuses style attributes in markup, so the length is set here.
      mainBtn.querySelector('.pw-proxy-bar').style.transform = `scaleX(${speed.ratio.toFixed(3)})`;
      mainBtn.onclick = () => details(row);

      const copyBtn = document.createElement('button');
      copyBtn.type = 'button';
      copyBtn.className = 'pw-btn pw-copy-btn pw-proxy-copy shell-row-copy';
      copyBtn.setAttribute('aria-label', t('shell.copyProxy') + ' · ' + displayAddr);
      copyBtn.title = t('shell.copyProxy');
      copyBtn.innerHTML = `<span class="pw-copy-icons" aria-hidden="true">${copySvg}${checkSvg}</span>`;
      copyBtn.onclick = async e => {
        e.stopPropagation();
        try {
          await navigator.clipboard.writeText(fullAddr);
          showCopyFeedback(copyBtn);
          toast(t('results.copied'));
        } catch {
          toast(t('toast.copyFailed'), true);
        }
      };

      item.append(mainBtn, copyBtn);
      const signs = globalThis.pwbCheck?.mark(item, row);
      if (signs) mainBtn.setAttribute('aria-label', mainBtn.getAttribute('aria-label') + ' · ' + signs);
      if (shouldStagger) {
        item.style.opacity = '0';
        item.style.transform = 'translate3d(0, 10px, 0)';
        item.style.transition = `opacity 220ms cubic-bezier(0.22, 1, 0.36, 1) ${Math.min(idx, 16) * 25}ms, transform 220ms cubic-bezier(0.22, 1, 0.36, 1) ${Math.min(idx, 16) * 25}ms`;
        requestAnimationFrame(() => requestAnimationFrame(() => {
          item.style.opacity = '1';
          item.style.transform = 'translate3d(0, 0, 0)';
        }));
      }
      return item;
    }));
    listEnteredOnce = true;

    if (fromPager) {
      list.firstElementChild?.querySelector('button')?.focus({ preventScroll: true });
      list.scrollIntoView({ block: 'start', behavior: 'instant' });
    }
  }

  $('shell-copy').onclick = () => {
    const btn = $('shell-copy');
    if (globalThis.pwbCheck?.narrowed()) {
      // Only the rows that passed the filters of the check, as they are shown.
      const lines = pwbCheck.arrange(resultData?.rows || []).map(row => row.proxy.includes('://') ? row.proxy : `${row.protocol || 'http'}://${row.proxy}`);
      navigator.clipboard.writeText(lines.join('\n')).then(() => { showCopyFeedback(btn); toast(t('results.copied')); pwbSafeCopied(); }, () => toast(t('toast.copyFailed'), true));
      return;
    }
    bulkAction('copy', { scope: 'all_matching', button: btn }).then(copied => {
      if (copied) showCopyFeedback(btn);
      if (copied) pwbSafeCopied();
      updateCopy();
    });
  };
  const resultObserver = new MutationObserver(results);
  document.addEventListener('DOMContentLoaded', () => globalThis.pwbCheck?.onChange(() => {
    // Signs arrive while the person is in the list, so the focus stays where it is.
    const focused = [...$('shell-list').querySelectorAll('button')].indexOf(document.activeElement);
    results();
    if (focused >= 0) $('shell-list').querySelectorAll('button')[focused]?.focus({preventScroll: true});
    if ($('details-body')?.closest('dialog')?.open) detailChanged();
  }), {once: true});
  resultObserver.observe($('result-rows'), { childList: true });
  resultObserver.observe($('result-table'), { attributes: true, attributeFilter: ['aria-busy'] });

  let previousTab;
  function highlight() {
    const tabs = [...nav.querySelectorAll('.nav:not([hidden])')];
    const index = tabs.findIndex(node => node.classList.contains('active'));
    if (narrow.matches && index >= 0 && tabs[previousTab] && index !== previousTab && !reduce.matches && !document.hidden) {
      const svg = tabs[index].querySelector('svg');
      if (svg) {
        for (const path of svg.querySelectorAll('path, circle, rect, ellipse, line, polyline')) {
          try {
            const len = Math.ceil(path.getTotalLength());
            path.style.transition = 'none';
            path.style.strokeDasharray = `${len}`;
            path.style.strokeDashoffset = `${len}`;
            void path.getBoundingClientRect();
            path.style.transition = 'stroke-dashoffset 400ms cubic-bezier(0.22, 1, 0.36, 1)';
            path.style.strokeDashoffset = '0';
          } catch {}
        }
      }
    }
    previousTab = index;
    nav.style.setProperty('--tab-count', tabs.length);
    nav.style.setProperty('--tab-offset', Math.max(0, index) * 100 + '%');
    nav.classList.toggle('has-current', index >= 0);
  }

  function refresh() {
    if (activeMode === 'advanced' || !activeMode) return;
    highlight();
    if (primary.includes(currentTab)) $('page-label').textContent = t('shell.' + currentTab);
    showGoal();
    if (shellCatalog) sources();
    else loadShellCatalog();
    progress();
    results();
    syncGatewayShell();
    if (menu?.open) renderSettingsRows();
  }
  document.addEventListener('pwb:tab', () => { highlight(); if (activeMode !== 'advanced') refresh(); });
  document.addEventListener('pwb:language', refresh);
  document.addEventListener('pwb:mode', layout);
  document.addEventListener('pwb:catalog', loadShellCatalog);
  document.addEventListener('pwb:state', () => {
    if (activeMode !== 'advanced' && activeMode) {
      updateCopy();
      progress();
      syncGatewayShell();
    }
  });
  function visibility() {
    document.documentElement.classList.toggle('shell-paused', document.hidden);
    if (document.hidden) {
      for (const element of [...nav.querySelectorAll('svg'), $('shell-line')]) {
        if (element) for (const animation of element.getAnimations()) animation.cancel();
      }
    } else progress();
  }
  document.addEventListener('visibilitychange', visibility);
  visibility();
  compactFilters.addEventListener('change', () => {
    if (activeMode !== 'simple') return;
    for (const id of ['result-protocol', 'result-sort']) {
      move($(id).closest('label'), $(compactFilters.matches ? 'shell-common' : 'shell-filter-inline'));
    }
  });
  narrow.addEventListener('change', layout);
  // A browser unfolds whatever holds the element an address names, and #sources is also a field.
  function keepFolded() {
    if (activeMode === 'advanced' || window.location.hash !== '#sources') return;
    requestAnimationFrame(() => {
      if (!$('shell-sources-more').open) return;
      $('shell-sources-more').open = false;
      window.scrollTo({top: 0, behavior: 'instant'});
    });
  }
  window.addEventListener('load', keepFolded);
  window.addEventListener('hashchange', keepFolded);
  document.addEventListener('DOMContentLoaded', layout, { once: true });
}
