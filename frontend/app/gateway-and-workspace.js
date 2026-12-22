// ---------------------------------------------------------------------------
// Connection path
// ---------------------------------------------------------------------------
function splitGatewayAddress(address) {
  // The listener may sit on an IPv6 literal, so the host is the part before the
  // last colon with the brackets removed, exactly like the Telegram link does.
  const raw = String(address || '');
  const separator = raw.lastIndexOf(':');
  if (separator <= 0) return {host: raw, port: ''};
  let host = raw.slice(0, separator);
  const port = raw.slice(separator + 1);
  if (host.startsWith('[') && host.endsWith(']')) host = host.slice(1, -1);
  return {host, port};
}

// A recipe that names 127.0.0.1:8899 is wrong the moment --gateway-port picks
// another port, and it is copied verbatim into a terminal.  Both recipes and
// their copy buttons are built from the live listener instead.
function renderGatewayRecipes(parts, access) {
  const placeholder = '127.0.0.1';
  const host = parts ? (parts.host.includes(':') ? `[${parts.host}]` : parts.host) : placeholder;
  const port = parts ? parts.port : '8899';
  // Without the login every recipe ends with HTTP 407. The page shows a word instead of the password,
  // the copy button takes the real one, like the address button above.
  const endpoint = `${access ? 'workbench:PASSWORD@' : ''}${host}:${port}`;
  const real = access ? `workbench:${encodeURIComponent(access)}@${host}:${port}` : endpoint;
  const curl = `# SOCKS5 rotation\ncurl -x socks5h://${endpoint} https://api.ipify.org\n\n`
    + `# HTTP rotation\ncurl -x http://${endpoint} https://api.ipify.org`;
  const python = 'import httpx\n\n'
    + `with httpx.Client(proxy="socks5://${endpoint}") as client:\n`
    + '    response = client.get("https://api.ipify.org")\n'
    + '    print("Rotated IP:", response.text)';
  const curlCode = $('gw-curl-code');
  setTextOnce(curlCode, curl);
  const pythonCode = $('gw-python-code');
  setTextOnce(pythonCode, python);
  const curlCopy = $('gw-copy-curl');
  if (curlCopy) curlCopy.dataset.copyText = `curl -x socks5h://${real} https://api.ipify.org`;
  const pythonCopy = $('gw-copy-python');
  if (pythonCopy) {
    pythonCopy.dataset.copyText = `import httpx\nwith httpx.Client(proxy="socks5://${real}") as client:\n`
      + '    print(client.get("https://api.ipify.org").text)';
  }
}

// The status poll runs every second, so the recipe is only written when the
// address actually changed; otherwise a text selection in the snippet would be
// wiped out under the user's cursor.
function setTextOnce(node, value) {
  if (node && node.textContent !== value) node.textContent = value;
}

// The listener asks for a login. An address alone is not enough to set an app up.
let gatewayPasswordShown = '';
function renderGatewayAccess(gateway) {
  const box = $('gateway-access');
  if (!box) return;
  const password = gateway?.password || '';
  box.hidden = !password;
  if ($('connect-access')) $('connect-access').hidden = !password;
  // A new password is hidden again.
  if (gatewayPasswordShown !== password) gatewayPasswordShown = '';
  const shown = Boolean(password) && gatewayPasswordShown === password;
  setTextOnce($('gateway-login'), gateway?.username || 'workbench');
  setTextOnce($('gateway-password'), shown ? password : '••••••••');
  const toggle = $('show-gateway-password');
  toggle.setAttribute('aria-pressed', String(shown));
  toggle.dataset.i18n = shown ? 'workspace.wireguardPort.hide' : 'gateway.showPassword';
  setTextOnce(toggle, t(toggle.dataset.i18n));
  $('new-gateway-password').hidden = Boolean(gateway?.lan);     // The network has a password of its own.
}

function setupGatewayAccess() {
  if (!$('gateway-access')) return;
  $('show-gateway-password').onclick = () => {
    gatewayPasswordShown = gatewayPasswordShown ? '' : state.gateway?.password || '';
    renderGatewayAccess(state.gateway);
  };
  for (const [id, field] of [['copy-gateway-login', 'username'], ['copy-gateway-password', 'password']]) {
    $(id).onclick = async () => {
      try {
        await navigator.clipboard.writeText(state.gateway[field]);
        toast(t('results.copied'));
      } catch {
        gatewayPasswordShown = state.gateway?.password || '';
        renderGatewayAccess(state.gateway);
      }
    };
  }
  $('new-gateway-password').onclick = async event => {
    if (!confirm(t('gateway.newPasswordConfirm'))) return;
    const button = event.currentTarget;
    button.disabled = true;
    try {
      await api('/api/gateway/password', {});
      toast(t('gateway.newPasswordDone'));
      poll();
    } catch (error) {
      toast(error.message, true);
    } finally {
      button.disabled = false;
    }
  };
  $('connect-access-link').onclick = event => {
    event.preventDefault();     // The address bar names the page, not a part of it.
    $('show-gateway-password').focus();
  };
}
setupGatewayAccess();

function renderConnectPath(value) {
  const gateway = value && value.gateway;
  const binding = (gateway && gateway.binding) || {};
  const online = Boolean(gateway && gateway.address);
  const poolBox = $('connect-pool');
  if (poolBox) {
    poolBox.textContent = online
      ? `${gateway.address} · ${fmt(gateway.proxies || 0)}`
      : (lang === 'ru' ? 'ротирующий прокси выключен' : 'rotating proxy is off');
  }
  // Step 3 states the fields this listener really has.  A hard-coded port is a
  // promise the run may not keep (--gateway-port can pick another one), and
  // F17 asks for exact fields, not a plausible example.
  const parts = online ? splitGatewayAddress(gateway.address) : {host: '', port: ''};
  const clientHint = $('connect-client-hint');
  if (clientHint) {
    clientHint.textContent = online
      ? t('connect.clientLine', {address: gateway.address})
      : t('connect.gatewayOff');
  }
  const hostBox = $('connect-host');
  if (hostBox) hostBox.textContent = parts.host || '—';
  const portBox = $('connect-port');
  if (portBox) portBox.textContent = parts.port || '—';
  const protocolBox = $('connect-protocol');
  if (protocolBox) protocolBox.textContent = online ? t('connect.protocols') : '—';
  // The browser tab repeats the same three fields, and the two script recipes
  // are only useful if they carry the address the listener really uses.
  const browserHost = $('gw-browser-host');
  if (browserHost) browserHost.textContent = parts.host || '—';
  const browserPort = $('gw-browser-port');
  if (browserPort) browserPort.textContent = parts.port || '—';
  const browserProtocol = $('gw-browser-protocol');
  if (browserProtocol) browserProtocol.textContent = online ? t('connect.protocols') : '—';
  renderGatewayRecipes(online ? parts : null, online ? gateway.password : null);
  renderGatewayAccess(online ? gateway : null);
  for (const kind of ['pac', 'clash']) {
    const button = $('gw-local-' + kind);
    if (!button) continue;
    const available = online && !gateway.lan && gateway.listen_host === '127.0.0.1' &&
      parts.host === '127.0.0.1' && Number(parts.port) > 0;
    button.disabled = !available;
    button.onclick = !available ? null : async () => {
      const expected = gateway.address;
      try {
        const profile = await api('/api/gateway/profile', {kind, port:Number(parts.port)});
        if (state.gateway?.address !== expected || state.gateway.lan ||
            typeof profile.text !== 'string') throw new Error();
        const pac = kind === 'pac';
        await saveAsFallback(new Blob([profile.text], {
          type:pac ? 'application/x-ns-proxy-autoconfig' : 'application/yaml'
        }), pac ? 'gateway.pac' : 'gateway.yaml');
      } catch {
        toast(t('error.fileNotReady'), true);
      }
    };
  }
  const generation = $('connect-generation');
  if (generation) {
    const shown = [];
    if (binding.generation) shown.push(String(binding.generation).replace(/^\.generation-/, '').slice(0, 12));
    if (binding.state) shown.push(binding.state);
    // ``state_detail`` is a machine value; the page says the reason in words
    // and keeps the code beside it.  Defect 3: "nothing
    // matched" and "everything expired" must not read the same.
    if (binding.state_detail) {
      const label = binding.state_detail_label;
      shown.push(label ? `${label} (${binding.state_detail})` : binding.state_detail);
    }
    if (binding.available !== undefined) shown.push(lang === 'ru' ? `доступно ${binding.available}` : `${binding.available} available`);
    generation.textContent = shown.length ? shown.join(' · ') : '—';
  }
  const lan = $('connect-lan');
  if (lan && gateway) {
    // The socket address and the published address are two different facts
    // under `--lan`: the listener takes the wildcard (or one chosen adapter)
    // while the printed address stays the one a phone should dial.  Showing
    // only the requested host made a LAN listener look local.
    const listen = gateway.listen_host || gateway.bind_host;
    lan.textContent = gateway.mobile_ready
      ? t('connect.lanOn', {host: listen, published: parts.host || gateway.address})
      : (gateway.lan ? t('connect.lanNoToken', {host: listen}) : t('connect.lanOptIn'));
    lan.classList.toggle('warn', Boolean(gateway.mobile_ready));
  }
  const note = $('connect-probe-note');
  if (note) note.textContent = (gateway && gateway.probe_note) || t('connect.probeNote');
  const hint = $('connect-disconnect-hint');
  const gwButton = $('connect-disconnect');
  if (gwButton) {
    gwButton.textContent = gwButton.parentElement?.id === 'shell-gateway-action'
      ? t(online ? 'sched.disable' : 'sched.enable')
      : t(online ? 'connect.stopGateway' : 'connect.startGateway');
    gwButton.classList.toggle('danger', online);
    gwButton.classList.toggle('primary', !online);
  }
  if (hint) hint.textContent = (gateway && gateway.disconnect_hint) || t('connect.disconnectText');
}

async function startGateway() {
  const button = $('connect-disconnect');
  if (button) {
    if (!button.dataset.busyLabel) button.dataset.busyLabel = button.textContent;
    button.textContent = t('common.busy');
    button.disabled = true;
  }
  try {
    await api('/api/gateway/start', {});
    toast(t('connect.gatewayStarted'));
    poll();
  } catch (error) {
    toast(error.message, true);
  } finally {
    if (button) {
      if (button.dataset.busyLabel) { button.textContent = button.dataset.busyLabel; delete button.dataset.busyLabel; }
      button.disabled = false;
    }
  }
}

async function stopGateway() {
  const button = $('connect-disconnect');
  if (button) button.disabled = true;
  try {
    if (!(state && state.gateway && state.gateway.address)) {
      toast(t('gateway.offline'), true);
      return;
    }
    await api('/api/gateway/stop', {});
    toast(t('connect.gatewayStopped'));
    poll();
  } catch (error) {
    toast(error.message, true);
  } finally {
    if (button) button.disabled = false;
  }
}

function setupResultList() {
  loadColumns();
  document.querySelectorAll('#results-view-tabs [data-view]').forEach(button => {
    button.onclick = () => {
      resultState.view = button.dataset.view;
      offset = 0;
      loadResults();
    };
  });
  const scope = $('results-scope-select');
  if (scope) {
    scope.onchange = () => { resultState.scope = scope.value; updateSelectionUI(); };
  }
  if ($('bulk-tag-input')) $('bulk-tag-input').onkeydown = event => {
    if (event.key === 'Enter') { event.preventDefault(); bulkAction('tag'); }
  };
  if ($('bulk-note-input')) $('bulk-note-input').onkeydown = event => {
    if (event.key === 'Enter') { event.preventDefault(); bulkAction('note'); }
  };
  const bulk = {copy: 'bulk-copy', export: 'bulk-export', recheck: 'bulk-recheck', tag: 'bulk-tag', note: 'bulk-note',
    favorite: 'bulk-favorite', unfavorite: 'bulk-unfavorite', untag: 'bulk-untag', exclude: 'bulk-exclude', include: 'bulk-include'};
  for (const [op, id] of Object.entries(bulk)) {
    const button = $(id);
    if (!button) continue;
    button.onclick = () => bulkAction(op, {button});
  }
  const allMatching = $('select-all-matching');
  if (allMatching) allMatching.onclick = () => {
    resultState.scope = 'all_matching';
    const scopeSelect = $('results-scope-select');
    if (scopeSelect) scopeSelect.value = 'all_matching';
    updateSelectionUI();
    toast(t('results.selectAllMatching') + ': ' + fmt((resultData && resultData.total) || 0));
  };
  const matrix = $('open-matrix');
  if (matrix) matrix.onclick = loadMatrix;
  if ($('matrix-issues')) $('matrix-issues').onchange = () => {
    if (!resultBusy && resultData?.matrix) renderMatrix(resultData);
  };
  const closeMatrix = $('matrix-close');
  if (closeMatrix) closeMatrix.onclick = () => {
    $('matrix-panel').classList.add('hidden');
    $('matrix-body').onclick = null;
    $('matrix-body').textContent = '';
  };
  if ($('ranking-open')) $('ranking-open').onclick = () => openRanking(resultData);
  setupViewManager();
  const columnsToggle = $('columns-toggle');
  const columnsMenu = $('columns-menu');
  if (columnsToggle && columnsMenu) {
    renderColumnsMenu();
    function showColumns(open) {
      columnsMenu.classList.toggle('hidden', !open);
      columnsToggle.setAttribute('aria-expanded', String(open));
    }
    columnsToggle.onclick = () => showColumns(columnsMenu.classList.contains('hidden'));
    const wrap = columnsToggle.closest('.columns-wrap');
    wrap.addEventListener('keydown', event => {
      if (event.key === 'Escape' && !columnsMenu.classList.contains('hidden')) {
        showColumns(false);
        columnsToggle.focus();
      }
    });
    document.addEventListener('click', event => {
      if (!columnsMenu.classList.contains('hidden') && !wrap.contains(event.target)) showColumns(false);
    });
  }
  const disconnect = $('connect-disconnect');
  if (disconnect) {
    disconnect.onclick = () => {
      if (state && state.gateway && state.gateway.address) stopGateway();
      else startGateway();
    };
  }
}

function renderTheme() {
  const dark = document.documentElement.dataset.theme === 'dark';
  const themeBtn = $('theme-toggle');
  if (themeBtn) {
    const isDark = document.documentElement.dataset.theme === 'dark';
    const labelText = isDark ? t('theme.light') : t('theme.dark');
    const iconSvg = typeof pwIcon === 'function' ? pwIcon(isDark ? 'sun' : 'moon', 15) : '';
    themeBtn.innerHTML = `${iconSvg}<span>${esc(labelText)}</span>`;
    themeBtn.setAttribute('aria-label', labelText);
    themeBtn.title = isDark ? t('theme.toLight') : t('theme.toDark');
  }
}
const themeBtn = $('theme-toggle');
if (themeBtn) {
  themeBtn.onclick = () => {
    const theme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    const rootEl = document.documentElement;
    rootEl.classList.add('theme-anim');
    clearTimeout(rootEl._themeAnimTimer);
    rootEl._themeAnimTimer = setTimeout(() => rootEl.classList.remove('theme-anim'), 360);
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem('proxy-workbench-theme', theme); } catch {}
    renderTheme();
  };
}

function renderLang() {
  document.documentElement.lang = lang;
  applyI18n();
  const shortcut = /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘K' : 'Ctrl+K';
  $('tool-finder-shortcut').textContent = shortcut;
  $('open-tool-finder').title = t('finder.shortcut', {shortcut});
  renderLocalBackups();
  const langBtn = $('lang-toggle');
  if (langBtn) {
    langBtn.textContent = String(lang).toUpperCase();
    langBtn.setAttribute('aria-label', langBtn.textContent + ' · ' + t('lang.currentName'));
    langBtn.title = t('lang.currentName');
  }
  const sidebarLabel = $('sidebar-lang-label');
  if (sidebarLabel) {
    sidebarLabel.textContent = t('lang.currentName');
  }
  const pageLabel = $('page-label');
  if (pageLabel) {
    pageLabel.textContent = t('nav.' + currentTab) || currentTab;
  }
  renderTheme();
  updateIdentity();
  updateSourceCount();
  updateCodeEditors();
  // The connection path fills its own fields from the live listener, so a
  // language switch has to repaint them after applyI18n() restored the keys.
  if (typeof renderConnectPath === 'function') renderConnectPath(state);
  if (catalogData && typeof renderCatalog === 'function') renderCatalog(catalogData);
  if (serviceCatalogState.view && typeof renderServiceCatalog === 'function') {
    renderServiceCatalog(serviceCatalogState.view);
  }
  if (collectionsState.items.length && typeof renderCollections === 'function') {
    renderCollections({collections: collectionsState.items, selected: collectionsState.selected});
  }
}
// Scenario presets with an explicit, complete field set.
//
// A scenario used to change only some fields, so the judge, the DNSBL zones,
// the strict flag and the anonymity minimum of the previous scenario survived
// the switch: the "Elite privacy" card could still measure YouTube.  Every
// scenario here declares every field it owns, and applying one first resets
// all of them to the application defaults.  Names state what is actually
// measured: a website response is a website response, not the whole service.
const SCENARIO_FIELDS = [
  ['protocol', 'all'], ['connect_timeout', 4], ['timeout', 8], ['prefilter', 512], ['workers', 128],
  ['watch', 0], ['min_anonymity', 'any'], ['request-profile', 'workbench'], ['fail_fast', true],
  ['speedtest-url', ''], ['judge-url', ''], ['dnsbl-zones', ''], ['dnsbl-enabled', false],
  ['strict-clean', false], ['min_success', 2/3], ['max_latency', 0], ['countries', '']
];

const SCENARIOS = [
  {
    id: 'telegram',
    version: 1,
    name: {en: 'Telegram web reachability', ru: 'Telegram: доступность веб-страницы'},
    note: {en: 'Checks the public web page, not calls or the app protocol.',
           ru: 'Проверяет публичную веб-страницу, а не звонки и не протокол приложения.'},
    targets: [{name: 'Telegram web', url: 'https://telegram.org/', method: 'GET', statuses: [200], contains: 'Telegram', headers: {}}],
    fields: {protocol: 'socks5', connect_timeout: 3, timeout: 6, 'speedtest-url': '', 'request-profile': 'workbench'}
  },
  {
    id: 'youtube',
    version: 1,
    name: {en: 'YouTube page load', ru: 'YouTube: загрузка страницы'},
    note: {en: 'Checks that the page answers, plus a separate download-size sample.',
           ru: 'Проверяет ответ страницы и отдельный замер скорости скачивания.'},
    targets: [{name: 'YouTube web', url: 'https://www.youtube.com/', method: 'GET', statuses: [200], contains: null, headers: {}}],
    fields: {protocol: 'all', connect_timeout: 4, timeout: 10, 'speedtest-url': 'https://speed.cloudflare.com/__down?bytes=5000000', 'request-profile': 'workbench'}
  },
  {
    id: 'anon',
    version: 1,
    name: {en: 'Anonymity screening', ru: 'Анонимность: отбор'},
    note: {en: 'Screens the exit address for a judge verdict and DNSBL listings.',
           ru: 'Проверяет внешний адрес на judge и списки DNSBL.'},
    targets: [{name: 'Anonymity check', url: 'https://www.wikipedia.org/', method: 'GET', statuses: [200], contains: null, headers: {}}],
    fields: {protocol: 'socks5', 'judge-url': 'http://azenv.net/', 'dnsbl-zones': 'zen.spamhaus.org\nbl.spamcop.net',
             'dnsbl-enabled': true, 'strict-clean': true, min_anonymity: 'elite', 'speedtest-url': '',
             'request-profile': 'workbench'}
  },
  {
    id: 'scrape',
    version: 1,
    name: {en: 'High-throughput sweep', ru: 'Массовый обход'},
    note: {en: 'Many workers and a short timeout for big lists; no anonymity or speed test.',
           ru: 'Много потоков и короткий таймаут для больших списков; без анонимности и скорости.'},
    targets: [{name: 'Website response', url: 'https://www.wikipedia.org/', method: 'GET', statuses: [200], contains: null, headers: {}}],
    fields: {workers: 256, connect_timeout: 2, timeout: 5, prefilter: 1024, watch: 60,
             'request-profile': 'minimal', 'speedtest-url': '', min_anonymity: 'any'}
  },
  {
    id: 'custom',
    version: 1,
    name: {en: 'Custom', ru: 'Свой сценарий'},
    note: {en: 'Keeps everything as it is.', ru: 'Оставляет всё как есть.'},
    targets: null,
    fields: {}
  }
];

function scenarioById(id) {
  return SCENARIOS.find(item => item.id === id) || SCENARIOS[SCENARIOS.length - 1];
}

function resetScenarioFields() {
  for (const [id, value] of SCENARIO_FIELDS) {
    const el = $(id);
    if (!el) continue;
    if (typeof value === 'boolean') el.checked = value;
    else el.value = String(value);
  }
  if ($('dnsbl-fields') && $('dnsbl-enabled')) $('dnsbl-fields').classList.toggle('hidden', !$('dnsbl-enabled').checked);
}

function setupEnhancedListeners() {
  if ($('speedtest-budget')) {
    for (const id of ['speedtest-url', 'speedtest-bytes', 'speedtest-timeout', 'use_sources', 'proxies', 'collection-scope', 'timeout']) {
      $(id)?.addEventListener('input', updateSpeedBudget);
    }
    document.addEventListener('pwb:language', updateSpeedBudget);
    document.addEventListener('pwb:collection', updateSpeedBudget);
    updateSpeedBudget();
  }
  // Select All Proxies
  const selectAll = $('select-all-proxies');
  if (selectAll) selectAll.onchange = () => selectMeasurements(resultData,selectAll.checked);

  // Floating Selection Bar Actions
  const btnCopySel = $('action-copy-selected');
  if (btnCopySel) {
    btnCopySel.onclick = async () => {
      if (!selectedProxies.size) return;
      try {
        await navigator.clipboard.writeText(Array.from(selectedProxies).join('\n') + '\n');
        const checkSvg = typeof pwIcon === 'function' ? pwIcon('check', 15) : '';
        markCopied(btnCopySel, '<span class="btn-icon">' + checkSvg + '</span> <span>' + esc(t('results.copied') || 'Copied!') + '</span>');
        toast(t('toast.copied', {count: fmt(selectedProxies.size)}));
      } catch {
        toast(t('toast.copyFailed'), true);
      }
    };
  }

  const btnExportSel = $('action-export-selected');
  if (btnExportSel) {
    btnExportSel.onclick = () => {
      if (!selectedProxies.size || state.running) return;
      // The same server-side action as the scope-aware bar, with the scope
      // digest check, so an export can never be applied to a stale selection.
      bulkAction('export', {scope: 'selected'});
    };
  }

  const btnBanSel = $('action-ban-selected');
  if (btnBanSel) {
    btnBanSel.onclick = async () => {
      if (!selectedProxies.size) return;
      if (!confirm(t('confirm.denylist', {count:fmt(selectedProxies.size)}))) return;
      btnBanSel.disabled = true;
      try {
        const res = await api('/api/denylist/add', {proxies:Array.from(selectedProxies)});
        const added = Array.isArray(res.added) ? res.added : [];
        toast(t('toast.banned', {count:fmt(res.count ?? added.length)}));
        selectedProxies.clear();
        updateSelectionUI();
        if ($('denylist') && added.length) {
          const cur = $('denylist').value.trim();
          $('denylist').value = cur ? cur + '\n' + added.join('\n') : added.join('\n');
          updateLineCounts();
        }
        loadResults();
      } catch (err) {
        toast(err.message, true);
      } finally {
        btnBanSel.disabled = false;
      }
    };
  }

  const btnClearSel = $('action-clear-selection');
  if (btnClearSel) {
    btnClearSel.onclick = () => {
      selectedProxies.clear();
      updateSelectionUI();
    };
  }

  // Filter Chips in Results
  document.querySelectorAll('#results-filter-chips .filter-chip').forEach(chip => {
    if (!chip) return;
    chip.onclick = () => {
      document.querySelectorAll('#results-filter-chips .filter-chip').forEach(c => c.classList.remove('active'));
      chip.classList.add('active');
      const f = chip.dataset.filter;
      if (isAttemptFilter(f)) {
        resultState.view = f === 'reference_matched' ? 'fresh' : 'all';
      } else if (f === 'all') {
        if ($('result-protocol')) $('result-protocol').value = 'all';
        if ($('result-anon')) $('result-anon').value = 'any';
        if ($('result-max-latency')) $('result-max-latency').value = 0;
        if ($('result-sort')) $('result-sort').value = 'recommended';
      } else if (f === 'fast') {
        if ($('result-max-latency')) $('result-max-latency').value = 300;
        if ($('result-sort')) $('result-sort').value = 'speed';
      } else if (f === 'socks5') {
        if ($('result-protocol')) $('result-protocol').value = 'socks5';
      } else if (f === 'http') {
        if ($('result-protocol')) $('result-protocol').value = 'all';
      } else if (f === 'elite') {
        if ($('result-anon')) $('result-anon').value = 'elite';
      } else if (f === 'clean') {
        if ($('result-sort')) $('result-sort').value = 'quality';
      } else if (f === 'speed') {
        if ($('result-sort')) $('result-sort').value = 'bandwidth';
      }
      offset = 0;
      loadResults();
    };
  });

  function setScenarioTargets(targets) {
    const container = $('targets');
    if (!container) return;
    container.replaceChildren();
    targets.forEach(addTarget);
    syncQuickServiceChips();
  }

  // Quick Scenarios in Scan tab
  function highlightChangedInputs(inputs) {
    inputs.forEach(el => {
      if (!el) return;
      el.classList.remove('field-changed-highlight');
      void el.offsetWidth;
      el.classList.add('field-changed-highlight');
      setTimeout(() => {
        if (el) el.classList.remove('field-changed-highlight');
      }, 1500);
    });
  }

  function setVal(id, val) {
    const el = $(id);
    if (!el) return;
    if (typeof val === 'boolean') {
      el.checked = val;
    } else {
      el.value = String(val);
    }
  }

  function setScenarioValues(fields, changed) {
    for (const [id, value] of Object.entries(fields || {})) {
      setVal(id, value);
      const el = $(id);
      if (!el) continue;
      if (el.tagName === 'SELECT' && el.selectedIndex < 0) {
        // An unknown value is never silently dropped: the closest option wins.
        const closest = Array.from(el.options).find(option => option.value !== '');
        if (closest) el.value = closest.value;
      }
      changed.push(el);
    }
  }

  document.querySelectorAll('.scenario-card').forEach(card => {
    card.onclick = () => {
      document.querySelectorAll('.scenario-card').forEach(c => c.classList.remove('active'));
      card.classList.add('active');
      const scenario = scenarioById(card.dataset.scenario);
      const changed = [];
      if (scenario.targets) {
        setScenarioTargets(scenario.targets);
      } else {
        // Custom keeps the user's own services and parameters untouched.
      }
      if (scenario.id !== 'custom') {
        // Reset first: a scenario must not inherit the previous one.
        resetScenarioFields();
        setScenarioValues(scenario.fields, changed);
        if (scenario.id === 'anon') {
          setVal('judge-url', 'http://azenv.net/');
          setVal('dnsbl-zones', 'zen.spamhaus.org\nbl.spamcop.net');
        }
      }
      highlightChangedInputs(changed);
      updateSpeedBudget();
      syncScanToResults();
      syncAllPresetChips();
      updateIdentity();
      const note = $('scenario-note');
      if (note) {
        const text = lang === 'ru' ? scenario.note.ru : scenario.note.en;
        // R17: a preset states which version of its definition is in effect.
        note.textContent = `${text} · ${t('scenario.version', {number: scenario.version || 1})}`;
      }
      const toastMsg = scenario.id === 'custom'
        ? t('scenario.customUnchanged')
        : t('scenario.applied');
      toast(toastMsg);
    };
    card.setAttribute('role', 'button');
    card.tabIndex = 0;
    card.onkeydown = event => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        card.click();
      }
    };
  });

  document.querySelectorAll('[data-copy-text]').forEach(button => {
    if (!button) return;
    button.onclick = async () => {
      try {
        await navigator.clipboard.writeText(button.dataset.copyText || '');
        markCopied(button);
        toast(t('toast.copied', {count:fmt(1)}));
      } catch {
        toast(t('toast.copyFailed'), true);
      }
    };
  });

  // Gateway screen tabs
  document.querySelectorAll('.gw-tab-btn').forEach(btn => {
    if (!btn) return;
    btn.onclick = () => {
      document.querySelectorAll('.gw-tab-btn').forEach(b => b.classList.remove('active'));
      document.querySelectorAll('.gw-tab-content').forEach(c => c.classList.remove('active'));
      btn.classList.add('active');
      const tab = btn.dataset.gwTab;
      const target = $('gw-tab-' + tab);
      if (target) target.classList.add('active');
    };
  });

  // Mobile Hub config copy
  async function copyConfigDownload(filename, button) {
    try {
      const res = await guiFetch('/api/download/' + filename);
      if (res.ok) {
        const text = await res.text();
        await navigator.clipboard.writeText(text);
        if (button) markCopied(button);
        toast(t('toast.copied', {count: 1}));
        return;
      }
      let detail = '';
      try { const err = await res.json(); if (err && err.error) detail = serverText(err.error, {api:true, code:err.code}); } catch {}
      toast(detail || t('error.fileNotReady'), true);
      return;
    } catch {}
    toast(t('error.fileNotReady'), true);
  }

  if ($('btn-copy-singbox')) $('btn-copy-singbox').onclick = () => copyConfigDownload('singbox.json', $('btn-copy-singbox'));
  if ($('btn-copy-clash')) $('btn-copy-clash').onclick = () => copyConfigDownload('clash.yaml', $('btn-copy-clash'));
  document.querySelectorAll('[data-copy-config]').forEach(node => {
    node.onclick = () => copyConfigDownload(node.dataset.copyConfig, node);
  });

  // Re-bind tabs & go buttons in case DOM was refreshed
  document.querySelectorAll('[data-tab]').forEach(node => {
    node.onclick = () => showTab(node.dataset.tab);
  });
  document.querySelectorAll('[data-go]').forEach(node => {
    node.onclick = () => showTab(node.dataset.go);
  });
}

bindLangMenu();
