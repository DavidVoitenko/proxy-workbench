// SPDX-License-Identifier: AGPL-3.0-only
(function () {
  'use strict';

  const ext = typeof browser !== 'undefined' && browser.runtime ? browser : chrome;
  const firefox = Boolean(ext.proxy?.onRequest);
  const canChange = (setting) => ['get', 'set', 'clear'].every((name) => typeof setting?.[name] === 'function');
  const canLimitRTC = canChange(ext.privacy?.network?.webRTCIPHandlingPolicy);
  const canDisableRTC = firefox && canChange(ext.privacy?.network?.peerConnectionEnabled);
  const C = window.PwbConstants;
  const L = window.PwbList;

  const RING_CIRCUMFERENCE = 452.39;

  const FALLBACK_EN = {
    connect: 'Connect',
    disconnect: 'Disconnect',
    searching_short: 'Searching',
    status_off: 'Not connected',
    status_connected: 'Connected',
    status_searching: 'Checking proxy $1 of $2',
    status_searching_list: 'Reading proxy list...',
    status_failover: 'Proxy stopped, checking next ($1 of $2)',
    status_failed: 'No working proxy found. Proxy is turned off.',
    warning_stranger: "A stranger's proxy: only HTTPS goes through it. Do not enter passwords or open your bank.",
    country_label: 'Country',
    country_auto: 'Fastest',
    country_unverified_note: 'The plain text list has no country tag per line. Checking fastest checked entries.',
    source_free: 'Free checked',
    source_own: 'My proxy',
    source_gateway: 'Gateway',
    mode_label: 'Which sites go through the proxy',
    mode_all: 'All sites',
    mode_sites: 'Listed sites only',
    sites_presets_label: 'Quick buttons',
    sites_custom_label: 'Your sites (one domain per line)',
    bypass_label: 'Bypass proxy',
    bypass_hint: 'These sites and local addresses go directly without proxy protection.',
    own_paste_label: 'Paste proxy line (optional)',
    own_scheme: 'Protocol',
    own_host: 'Host',
    own_port: 'Port',
    own_user: 'Login (optional)',
    own_pass: 'Password (optional)',
    own_auth_perm: 'Allow proxy login',
    own_auth_granted: 'Proxy login permission is enabled.',
    gateway_hint: 'Uses Proxy Workbench running on this computer (default 127.0.0.1:8899).',
    save: 'Save',
    saved: 'Saved',
    refresh_list: 'Refresh list',
    list_meta: 'List: $1 proxies',
    consent_title: 'Before using free proxies',
    consent_body: 'Strangers run these servers. The owner sees which sites you open and can read unprotected pages. Do not enter passwords or open your bank through them.',
    consent_https_note: 'This extension sends only HTTPS through a free proxy. Plain http:// pages are stopped instead of sent in the clear.',
    consent_accept: 'Got it, connect',
    consent_cancel: 'Cancel',
    honest_browser_only: 'Changes this browser only, not the whole computer. It is not a system VPN.',
    honest_webrtc_on: 'WebRTC non-proxied UDP is limited while connected.',
    honest_webrtc_off: 'WebRTC can still show your real address if the browser blocks this setting.',
    honest_nothing_sent: 'Settings stay in this browser.',
    link_bot: 'Set up with the Telegram bot',
    link_channel: 'News in the Telegram channel',
    latency_ms: '$1 ms',
    details_toggle: 'Settings',
    only_site: 'Only this site',
    only_tab: 'Only this tab',
    direct_warning: 'Other traffic goes directly and is NOT protected by this proxy.',
    group_video: 'Video',
    group_ai: 'AI',
    group_social: 'Social media',
    import_rules: 'Import rules',
    domains_only: 'Domains and subdomains only. Check the changes before saving.',
    skipped: 'Skipped (profile / rule or line)',
    add_rules: 'Add to list',
    invalid_rules: 'Check the file and limits (1 MiB, 4096 rules).',
    err_invalid_scope: 'Choose a public site outside the bypass list.',
    err_auth_required: 'Allow proxy login and use HTTP.',
    rtc_limit: 'Limit WebRTC while connected',
    visibility: 'What sites can see',
    check_note: 'ipify sees this page’s IP. The request may go directly. WebRTC checks local addresses only.',
    check_ip: 'Check IP and WebRTC',
    unavailable: 'Not visible or unavailable',
  };

  let activeLang = 'en';
  let catalog = { ...FALLBACK_EN };
  const localeCache = {};
  let snapshot = null;
  let draftSettings = C.cloneDefaultSettings();
  let pollTimer = null;
  let connecting = false;
  let pendingConsentConnect = false;
  let target = null;
  let scope = null;
  let preview = null;
  let previewSeq = 0;
  let checking = null;

  const el = (id) => document.getElementById(id);

  function getBrowserLang() {
    try {
      if (ext.i18n && typeof ext.i18n.getUILanguage === 'function') {
        const ui = ext.i18n.getUILanguage();
        if (ui) return ui;
      }
    } catch (_) {
      // Fall back to navigator.language below.
    }
    if (typeof navigator !== 'undefined' && navigator.language) {
      return navigator.language;
    }
    return 'en';
  }

  function detectLang(pref) {
    return C.resolveLang(pref, getBrowserLang());
  }

  function fmtNum(value) {
    return C.formatNumber(value, activeLang);
  }

  async function loadCatalog(lang) {
    const code = C.normalizeLangPref(lang) === 'auto' ? 'en' : C.normalizeLangPref(lang);
    if (localeCache[code]) {
      catalog = localeCache[code];
      activeLang = code;
      return;
    }
    try {
      const url = ext.runtime.getURL(`_locales/${code}/messages.json`);
      const res = await fetch(url);
      if (res.ok) {
        const raw = await res.json();
        const flat = {};
        for (const [k, v] of Object.entries(raw)) {
          if (v && typeof v.message === 'string') flat[k] = v.message;
        }
        localeCache[code] = flat;
        catalog = flat;
        activeLang = code;
        return;
      }
    } catch (_) {
      // Fallback below.
    }
    catalog = { ...FALLBACK_EN };
    activeLang = code;
  }

  function t(key, subs) {
    if (key.startsWith('extplus_')) return (window.PwbCountryText[activeLang] || window.PwbCountryText.en)[key];
    let text = Object.prototype.hasOwnProperty.call(catalog, key) ? catalog[key] : (FALLBACK_EN[key] || key);
    if (Array.isArray(subs)) {
      subs.forEach((value, idx) => {
        text = text.replace(`$${idx + 1}`, () => String(value));
      });
    }
    return text;
  }

  function send(msg) {
    return ext.runtime.sendMessage(msg).catch(() => null);
  }

  async function currentTarget() {
    try {
      const [tab] = await ext.tabs.query({ active: true, currentWindow: true });
      const url = new URL(tab.url);
      const host = url.hostname.toLowerCase().replace(/\.$/, '');
      if (!['http:', 'https:'].includes(url.protocol) || L.normalizeDomain(host) !== host ||
          window.PwbPac.isLocalOrPrivateHost(host)) return null;
      return { host, id: tab.id };
    } catch (_) {
      return null;
    }
  }

  function renderScope(state) {
    const live = ['connected', 'searching', 'blocked'].includes(state?.status);
    const route = live ? (state.route || snapshot?.settings || draftSettings) : (scope || draftSettings);
    el('scope-actions').hidden = live || !target;
    el('only-tab').hidden = !firefox;
    el('only-site').textContent = t('only_site') + (target ? ' · ' + target.host : '');
    el('only-site').setAttribute('aria-pressed', String(Boolean(scope?.site)));
    el('only-tab').setAttribute('aria-pressed', String(scope?.tabId != null));
    const note = el('scope-note');
    let label = '';
    if (route.site) label = t('only_site') + ' · ' + route.site;
    else if (route.tabId != null) label = t('only_tab') + ' #' + route.tabId;
    else if (route.mode === 'sites') label = t('mode_sites');
    const exceptions = live ? route.bypass : L.parseDomainList(el('bypass-sites').value);
    if (label) label += '\n' + t('direct_warning');
    if (exceptions?.length) label += (label ? '\n' : '') + t('bypass_label') + ' · ' + exceptions.length +
      '\n' + t('bypass_hint');
    if (target && exceptions?.some((d) => window.PwbPac.hostMatchesDomain(target.host, d))) {
      label += '\n' + t('extplus_direct') + ' · ' + target.host;
    }
    note.hidden = !label;
    note.textContent = label;
  }

  function clearPreview() {
    previewSeq += 1;
    preview = null;
    el('import-btn').disabled = false;
    el('import-preview').hidden = true;
    el('rule-changes').textContent = '';
  }

  function showPreview() {
    const out = el('rule-changes');
    el('import-preview').hidden = false;
    el('import-note').textContent = preview ? t('domains_only') + ' ' +
      (preview.sites.length || draftSettings.mode === 'sites' ? t('direct_warning') : t('bypass_hint')) : '';
    el('import-note').hidden = !preview;
    el('add-rules').hidden = !preview || !(preview.sites.length + preview.bypass.length);
    out.textContent = preview ? [
      t(preview.sites.length || draftSettings.mode === 'sites' ? 'mode_sites' : 'mode_all') + ' +' + preview.sites.length, ...preview.sites,
      t('bypass_label') + ' +' + preview.bypass.length, ...preview.bypass,
      t('skipped') + ' (' + preview.skipped.length + ')', preview.skipped.join(', '),
    ].join('\n') : t('invalid_rules');
    out.scrollTop = 0;
  }

  async function previewFile() {
    const file = el('rules-file').files[0];
    if (!file) return;
    el('rules-file').value = '';
    clearPreview();
    const seq = previewSeq;
    el('import-btn').disabled = true;
    let nextPreview = null;
    try {
      const parsed = await window.PwbRules.read(file);
      if (seq !== previewSeq) return;
      const sites = C.expandSiteDomains(draftSettings.presets, L.parseDomainList(el('custom-sites').value));
      nextPreview = window.PwbRules.preview(parsed, sites, L.parseDomainList(el('bypass-sites').value));
    } catch (_) {
      nextPreview = null;
    } finally {
      if (seq === previewSeq) el('import-btn').disabled = false;
    }
    if (seq !== previewSeq) return;
    preview = nextPreview;
    showPreview();
  }

  function addRules() {
    if (!preview) return;
    if (!collectDraftFromInputs()) return;
    draftSettings.customSites.push(...preview.sites);
    draftSettings.bypass.push(...preview.bypass);
    if (preview.sites.length) draftSettings.mode = 'sites';
    scope = null;
    clearPreview();
    syncDraftInputs();
  }

  async function checkVisibility() {
    if (checking) return;
    const controller = new AbortController();
    checking = controller;
    el('check-ip').disabled = true;
    el('check-result').textContent = '…';
    try {
      const { ip, ice } = await window.PwbVisibility.check(controller);
      const missing = t('unavailable');
      el('check-result').textContent = 'IP · ' + (ip || missing) +
        '\nWebRTC · ' + (ice?.join(', ') || missing);
    } finally {
      checking = null;
      el('check-ip').disabled = false;
    }
  }

  function applyTheme(theme) {
    const root = document.documentElement;
    if (theme === 'dark' || theme === 'light') {
      root.setAttribute('data-theme', theme);
    } else {
      root.removeAttribute('data-theme');
    }
    const icon = el('theme-icon');
    if (icon) {
      if (theme === 'light') {
        icon.setAttribute('data-mode', 'light');
      } else if (theme === 'dark') {
        icon.setAttribute('data-mode', 'dark');
      } else {
        icon.setAttribute('data-mode', 'auto');
      }
    }
    const btn = el('theme-btn');
    if (btn) {
      const labelKey = theme === 'dark' ? 'theme_dark' : (theme === 'light' ? 'theme_light' : 'theme_auto');
      btn.title = `${t('theme_toggle_label')}: ${t(labelKey)}`;
      btn.setAttribute('aria-label', btn.title);
    }
  }

  function getLangPref() {
    return C.normalizeLangPref(draftSettings.lang);
  }

  function getCurrentLangOptionLabel() {
    const pref = getLangPref();
    if (pref === 'auto') {
      const detected = C.resolveLang('auto', getBrowserLang());
      return `${t('theme_auto')} (${C.getLangOption(detected).label})`;
    }
    return C.getLangOption(pref).label;
  }

  function renderLangMenu() {
    const menu = el('lang-menu');
    if (!menu) return;
    menu.textContent = '';
    menu.setAttribute('aria-label', t('lang_toggle_label'));

    const pref = getLangPref();
    const detected = C.resolveLang('auto', getBrowserLang());

    function makeItem(value, labelText, itemLang, itemDir) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'lang-menu-item';
      btn.setAttribute('role', 'menuitemradio');
      btn.setAttribute('aria-checked', pref === value ? 'true' : 'false');
      btn.dataset.lang = value;
      btn.tabIndex = -1;

      const labelSpan = document.createElement('span');
      labelSpan.className = 'lang-menu-item-label';
      if (itemLang) labelSpan.lang = itemLang;
      if (itemDir) labelSpan.dir = itemDir;
      labelSpan.textContent = labelText;

      const checkSpan = document.createElement('span');
      checkSpan.className = 'lang-menu-check';
      checkSpan.setAttribute('aria-hidden', 'true');
      checkSpan.textContent = '\u2713';

      btn.appendChild(labelSpan);
      btn.appendChild(checkSpan);
      btn.addEventListener('click', () => {
        selectLangPref(value);
      });
      return btn;
    }

    const autoLabel = `${t('theme_auto')} (${C.getLangOption(detected).label})`;
    menu.appendChild(makeItem('auto', autoLabel, C.toBcp47Lang(activeLang), C.isRtlLang(activeLang) ? 'rtl' : 'ltr'));

    const sep = document.createElement('div');
    sep.className = 'lang-menu-sep';
    sep.setAttribute('role', 'separator');
    menu.appendChild(sep);

    for (const opt of C.LANG_OPTIONS) {
      menu.appendChild(makeItem(
        opt.code,
        opt.label,
        C.toBcp47Lang(opt.code),
        C.isRtlLang(opt.code) ? 'rtl' : 'ltr'
      ));
    }
  }

  function getLangMenuItems() {
    const menu = el('lang-menu');
    if (!menu) return [];
    return Array.from(menu.querySelectorAll('[role="menuitemradio"]'));
  }

  function isLangMenuOpen() {
    const menu = el('lang-menu');
    return Boolean(menu && !menu.hidden);
  }

  function openLangMenu(focusMode) {
    const menu = el('lang-menu');
    const btn = el('lang-btn');
    if (!menu || !btn) return;
    renderLangMenu();
    menu.hidden = false;
    btn.setAttribute('aria-expanded', 'true');
    const items = getLangMenuItems();
    if (!items.length) return;
    let target = items.find((item) => item.getAttribute('aria-checked') === 'true') || items[0];
    if (focusMode === 'first') target = items[0];
    else if (focusMode === 'last') target = items[items.length - 1];
    target.focus();
    if (typeof target.scrollIntoView === 'function') {
      target.scrollIntoView({ block: 'nearest' });
    }
  }

  function closeLangMenu(restoreFocus) {
    const menu = el('lang-menu');
    const btn = el('lang-btn');
    if (!menu || !btn) return;
    if (menu.hidden) return;
    menu.hidden = true;
    btn.setAttribute('aria-expanded', 'false');
    if (restoreFocus) btn.focus();
  }

  async function selectLangPref(pref) {
    const normalized = C.normalizeLangPref(pref);
    draftSettings.lang = normalized;
    const nextLang = C.resolveLang(normalized, getBrowserLang());
    await loadCatalog(nextLang);
    renderStrings();
    if (snapshot && snapshot.state) renderState(snapshot.state);
    closeLangMenu(true);
    send({ action: 'saveSettings', settings: { lang: normalized } });
  }

  function renderStrings() {
    const bcp47 = C.toBcp47Lang(activeLang);
    const dir = C.isRtlLang(activeLang) ? 'rtl' : 'ltr';
    document.documentElement.lang = bcp47;
    document.documentElement.dir = dir;
    document.title = t('popup_title');

    const langText = el('lang-btn-text');
    if (langText) {
      langText.textContent = C.getLangOption(activeLang).shortLabel;
    }
    const langBtn = el('lang-btn');
    langBtn.setAttribute('aria-label', `${t('lang_toggle_label')}: ${getCurrentLangOptionLabel()}`);
    renderLangMenu();

    const sourceCard = el('source-card');
    if (sourceCard) sourceCard.setAttribute('aria-label', t('source_label'));
    el('source-group').setAttribute('aria-label', t('source_label'));
    el('src-free').textContent = t('source_free');
    el('src-own').textContent = t('source_own');
    el('src-gateway').textContent = t('source_gateway');
    el('country-label').textContent = t('country_label');
    el('site-countries-label').textContent = t('extplus_sites');
    el('site-countries-hint').textContent = t('extplus_hint');
    el('tab-country-label').textContent = t('extplus_tab');
    el('tab-country-hint').textContent = t('extplus_tab_hint');
    el('refresh-btn').textContent = t('refresh_list');

    el('own-paste-label').textContent = t('own_paste_label');
    el('own-paste').placeholder = t('own_paste_placeholder');
    el('own-scheme-label').textContent = t('own_scheme');
    el('own-port-label').textContent = t('own_port');
    el('own-host-label').textContent = t('own_host');
    el('own-user-label').textContent = t('own_user');
    el('own-pass-label').textContent = t('own_pass');
    el('auth-perm-btn').textContent = t('own_auth_perm');
    el('auth-perm-note').textContent = t('own_auth_granted');
    el('gw-host-label').textContent = t('own_host');
    el('gw-port-label').textContent = t('own_port');
    el('gw-user-label').textContent = t('own_user');
    el('gw-pass-label').textContent = t('own_pass');
    el('gw-auth-btn').textContent = t('own_auth_perm');
    el('gw-auth-note').textContent = t('own_auth_granted');
    el('gateway-hint').textContent = t('gateway_hint');

    el('only-tab').textContent = t('only_tab');
    el('rtc-label').textContent = t('rtc_limit');
    el('rtc-limited').hidden = !canLimitRTC;
    el('rtc-full').hidden = !canDisableRTC;
    el('rtc-full-label').textContent = t('extplus_rtc');
    const missing = [];
    if (!canLimitRTC) missing.push(t('extplus_rtc_limit_unavailable'));
    if (firefox && !canDisableRTC) missing.push(t('extplus_rtc_full_unavailable'));
    el('rtc-unavailable').hidden = !missing.length;
    el('rtc-unavailable').textContent = missing.join(' ');
    el('import-btn').textContent = t('import_rules') + ' · SwitchyOmega / ZeroOmega / AutoProxy';

    el('add-rules').textContent = t('add_rules');
    el('cancel-rules').textContent = t('consent_cancel');
    el('visibility-title').textContent = t('visibility');
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || t('unavailable');
    const langs = Array.isArray(navigator.languages) && navigator.languages.length
      ? navigator.languages.join(', ')
      : (navigator.language || t('unavailable'));
    el('browser-info').textContent = tz + ' · ' + langs;
    el('check-note').textContent = t('check_note');
    el('check-ip').textContent = t('check_ip');
    if (!el('import-preview').hidden) showPreview();
    renderPresets();
    el('settings-summary').textContent = t('details_toggle');
    el('mode-label').textContent = t('mode_label');
    el('mode-all').textContent = t('mode_all');
    el('mode-sites').textContent = t('mode_sites');
    el('presets-label').textContent = t('sites_presets_label');
    el('custom-sites-label').textContent = t('sites_custom_label');
    el('custom-sites').placeholder = t('sites_custom_placeholder');
    el('bypass-label').textContent = t('bypass_label');
    el('bypass-hint').textContent = t('bypass_hint');
    el('bypass-sites').placeholder = t('bypass_placeholder');
    el('save-btn').textContent = t('save');
    el('saved-badge').textContent = t('saved');

    el('honest-browser-only').textContent = t('honest_browser_only');
    el('honest-nothing').textContent = t('honest_nothing_sent');
    el('link-bot').textContent = t('link_bot');
    el('link-channel').textContent = t('link_channel');

    el('consent-title').textContent = t('consent_title');
    el('consent-body').textContent = t('consent_body');
    el('consent-https-note').textContent = t('consent_https_note');
    el('consent-accept').textContent = t('consent_accept');
    el('consent-cancel').textContent = t('consent_cancel');
    applyTheme(draftSettings.theme);
  }

  function renderPresets() {
    const grid = el('preset-grid');
    grid.textContent = '';
    const active = new Set(draftSettings.presets || []);
    for (const preset of C.SITE_PRESETS) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'preset-btn';
      btn.dir = 'auto';
      btn.textContent = preset.labelKey ? t(preset.labelKey) : preset.label;
      btn.dataset.preset = preset.id;
      btn.setAttribute('aria-pressed', active.has(preset.id) ? 'true' : 'false');
      btn.addEventListener('click', () => {
        clearPreview();
        const list = new Set(draftSettings.presets || []);
        if (list.has(preset.id)) list.delete(preset.id);
        else list.add(preset.id);
        draftSettings.presets = Array.from(list);
        renderPresets();
      });
      grid.appendChild(btn);
    }
  }

  function renderCountries(state) {
    const select = el('country-select');
    const currentValue = draftSettings.country || 'auto';
    select.textContent = '';
    const autoOpt = document.createElement('option');
    autoOpt.value = 'auto';
    autoOpt.textContent = t('country_auto');
    select.appendChild(autoOpt);

    const bcp47 = C.toBcp47Lang(activeLang);
    const countries = (state && state.countries) || {};
    const codes = Object.keys(countries).filter((code) => /^[A-Z]{2}$/.test(code)).sort((a, b) => {
      return C.getCountryName(a, activeLang).localeCompare(C.getCountryName(b, activeLang), bcp47);
    });
    const tab = el('tab-country');
    const tabValue = snapshot?.tabCountries?.find((row) => row.tabId === target?.id)?.country || 'auto';
    const showTab = firefox && target && state.status === 'connected' && state.source === 'free' &&
      state.route?.mode === 'all';
    el('tab-country-panel').hidden = !showTab;
    tab.textContent = '';
    const base = document.createElement('option');
    base.value = 'auto';
    base.textContent = t('extplus_default');
    tab.appendChild(base);
    for (const value of [currentValue, tabValue]) {
      if (value !== 'auto' && !codes.includes(value)) codes.push(value);
    }
    for (const code of codes) {
      for (const menu of [select, tab]) {
        const opt = document.createElement('option');
        opt.value = code;
        opt.textContent = `${code} · ${C.getCountryName(code, activeLang)} (${fmtNum(countries[code] || 0)})`;
        menu.appendChild(opt);
      }
    }
    select.value = currentValue;
    tab.value = tabValue;
  }

  function syncDraftInputs() {
    document.querySelectorAll('#source-group .seg-btn').forEach((btn) => {
      btn.setAttribute('aria-checked', btn.dataset.source === draftSettings.source ? 'true' : 'false');
    });
    el('panel-free').hidden = draftSettings.source !== 'free';
    el('panel-own').hidden = draftSettings.source !== 'own';
    el('panel-gateway').hidden = draftSettings.source !== 'gateway';
    el('site-countries-panel').hidden = draftSettings.source !== 'free';

    el('own-scheme').value = draftSettings.ownProxy.scheme || 'http';
    el('own-host').value = draftSettings.ownProxy.host || '';
    el('own-port').value = String(draftSettings.ownProxy.port || 8080);
    el('own-user').value = draftSettings.ownProxy.username || '';
    el('own-pass').value = draftSettings.ownProxy.password || '';

    el('gw-host').value = draftSettings.gateway.host || '127.0.0.1';
    el('gw-port').value = String(draftSettings.gateway.port || 8899);
    el('gw-user').value = draftSettings.gateway.username || '';
    el('gw-pass').value = draftSettings.gateway.password || '';

    document.querySelectorAll('#mode-group .seg-btn').forEach((btn) => {
      btn.setAttribute('aria-checked', btn.dataset.mode === draftSettings.mode ? 'true' : 'false');
    });
    el('sites-panel').hidden = draftSettings.mode !== 'sites';
    el('custom-sites').value = (draftSettings.customSites || []).join('\n');
    el('bypass-sites').value = (draftSettings.bypass || []).join('\n');
    el('site-countries').value = (draftSettings.siteCountries || []).map((r) => r.site + ' ' + r.country).join('\n');
    el('rtc-limit').checked = draftSettings.protectWebRTC;
    el('rtc-disable').checked = draftSettings.disableWebRTC;
    renderPresets();
    renderScope(snapshot?.state);
  }

  function collectDraftFromInputs() {
    const rules = window.PwbCountries.readLines(el('site-countries').value);
    if (!rules) {
      el('error-banner').textContent = t('extplus_invalid');
      el('error-banner').hidden = false;
      el('site-countries').focus();
      return null;
    }
    if ([t('extplus_invalid'), errorMessage('invalid_own_proxy'), errorMessage('invalid_gateway')]
      .includes(el('error-banner').textContent)) el('error-banner').hidden = true;
    draftSettings.siteCountries = rules;
    const pasted = el('own-paste').value.trim();
    if (pasted) {
      const parsed = L.parseOwnProxyLine(pasted);
      if (parsed) {
        el('own-scheme').value = parsed.scheme;
        el('own-host').value = parsed.host;
        el('own-port').value = String(parsed.port);
        el('own-user').value = parsed.username;
        el('own-pass').value = parsed.password;
        el('own-paste').value = '';
      }
    }
    draftSettings.country = el('country-select').value || 'auto';
    draftSettings.ownProxy = {
      scheme: el('own-scheme').value === 'socks5' ? 'socks5' : 'http',
      host: el('own-host').value.trim(),
      port: L.validPort(el('own-port').value) || 8080,
      username: el('own-user').value,
      password: el('own-pass').value,
    };
    draftSettings.gateway = {
      scheme: draftSettings.gateway.scheme,
      host: el('gw-host').value.trim() || '127.0.0.1',
      port: L.validPort(el('gw-port').value) || 8899,
      username: el('gw-user').value.trim(),
      password: el('gw-pass').value,
    };
    draftSettings.customSites = L.parseDomainList(el('custom-sites').value);
    draftSettings.bypass = L.parseDomainList(el('bypass-sites').value);
    return draftSettings;
  }

  // An unreadable line or port must not quietly become the old proxy or port 8080.
  function collectForUse() {
    const draft = collectDraftFromInputs();
    if (!draft || draft.source === 'free') return draft;
    const own = draft.source === 'own';
    const port = el(own ? 'own-port' : 'gw-port');
    const unread = own && el('own-paste').value.trim();
    if (!unread && (L.validPort(port.value) || (!own && !port.value))) return draft;
    el('error-banner').textContent = errorMessage(own ? 'invalid_own_proxy' : 'invalid_gateway');
    el('error-banner').hidden = false;
    (unread ? el('own-paste') : port).focus();
    return null;
  }

  function errorMessage(code) {
    if (code === 'host_permission') return t('extplus_hosts');
    if (code === 'invalid_countries') return t('extplus_invalid');
    if (code === 'proxy_control') return t('extplus_control');
    const key = code ? `err_${code}` : 'status_failed';
    if (Object.prototype.hasOwnProperty.call(catalog, key) || Object.prototype.hasOwnProperty.call(FALLBACK_EN, key)) {
      return t(key);
    }
    return t('status_failed');
  }

  function renderState(state) {
    if (!state) return;
    renderScope(state);
    const app = el('app');
    app.setAttribute('data-state', state.status);

    const connectBtn = el('connect-btn');
    const connectLabel = el('connect-label');
    const title = el('status-title');
    const detail = el('status-detail');
    const meta = el('status-meta');
    const arc = el('orb-arc');
    const stranger = el('stranger-banner');
    const err = el('error-banner');
    const countryNote = el('country-note');

    if (state.status === 'connected') {
      connectLabel.textContent = t('disconnect');
      connectBtn.setAttribute('aria-pressed', 'true');
      title.textContent = t('status_connected');
      const parts = [];
      if (state.currentProxy && state.currentProxy.country) {
        parts.push(C.getCountryName(state.currentProxy.country, activeLang));
      }
      if (state.latencyMs) {
        parts.push(t('latency_ms', [fmtNum(state.latencyMs)]));
      }
      detail.textContent = parts.join(' · ');
      if (state.currentProxy && state.currentProxy.address) {
        meta.textContent = `${state.currentProxy.kind.toUpperCase()} ${state.currentProxy.address}`;
        meta.hidden = false;
      } else {
        meta.hidden = true;
      }
      arc.style.strokeDashoffset = '0';
      stranger.textContent = t('warning_stranger');
      stranger.hidden = !state.isStranger;
      err.hidden = true;
    } else if (state.status === 'searching') {
      connectLabel.textContent = t('disconnect');
      connectBtn.setAttribute('aria-pressed', 'true');
      title.textContent = t('searching_short');
      if (state.total > 0 && state.attempt > 0) {
        detail.textContent = state.failover
          ? t('status_failover', [fmtNum(state.attempt), fmtNum(state.total)])
          : t('status_searching', [fmtNum(state.attempt), fmtNum(state.total)]);
        const frac = Math.min(1, Math.max(0.08, state.attempt / state.total));
        arc.style.strokeDashoffset = String((RING_CIRCUMFERENCE * (1 - frac)).toFixed(2));
      } else {
        detail.textContent = t('status_searching_list');
        arc.style.strokeDashoffset = String((RING_CIRCUMFERENCE * 0.72).toFixed(2));
      }
      if (state.currentProxy && state.currentProxy.address) {
        meta.textContent = state.currentProxy.address;
        meta.hidden = false;
      } else {
        meta.hidden = true;
      }
      stranger.hidden = true;
      err.hidden = true;
    } else if (state.status === 'blocked') {
      connectLabel.textContent = t('disconnect');
      connectBtn.setAttribute('aria-pressed', 'true');
      title.textContent = t('extplus_blocked');
      detail.textContent = t(state.errorCode === 'proxy_stopped' ? 'extplus_control' : 'extplus_retry');
      meta.hidden = true;
      stranger.hidden = true;
      err.hidden = true;
    } else if (state.status === 'failed') {
      connectLabel.textContent = t('connect');
      connectBtn.setAttribute('aria-pressed', 'false');
      title.textContent = t('status_off');
      detail.textContent = '';
      meta.hidden = true;
      arc.style.strokeDashoffset = String(RING_CIRCUMFERENCE);
      stranger.hidden = true;
      err.textContent = errorMessage(state.errorCode);
      err.hidden = false;
    } else {
      connectLabel.textContent = t('connect');
      connectBtn.setAttribute('aria-pressed', 'false');
      title.textContent = t('status_off');
      detail.textContent = '';
      meta.hidden = true;
      arc.style.strokeDashoffset = String(RING_CIRCUMFERENCE);
      stranger.hidden = true;
      if (state.errorCode === 'consent_required') {
        err.textContent = errorMessage(state.errorCode);
        err.hidden = false;
      } else {
        err.hidden = true;
      }
    }

    const notes = [];
    if (state.countryUnverified) notes.push(t('country_unverified_note'));
    const rules = state.countryRoutes || [];
    if (rules.length) {
      notes.push(t('extplus_sites') + ' · ' + rules.map((r) => r.site + ' ' + r.country).join(', '));
      const missing = rules.filter((r) => !r.proxies.length);
      if (missing.length) notes.push(t('extplus_missing') + ' · ' + missing.map((r) => r.site).join(', '));
    }
    countryNote.textContent = notes.join('\n');
    countryNote.hidden = !notes.length;

    const rtcError = firefox && state.route?.disableWebRTC && !state.webrtcDisabled &&
      ['connected', 'blocked'].includes(state.status);
    el('honest-webrtc').textContent = state.webrtcDisabled ? t('extplus_rtc_off') :
      rtcError ? t('extplus_rtc_error') : state.webrtcProtected ? t('honest_webrtc_on') : t('honest_webrtc_off');
    el('list-meta').textContent = state.listCount > 0 ? t('list_meta', [fmtNum(state.listCount)]) : '';
    renderCountries(state);

    if (state.status === 'searching') {
      startPolling();
    } else {
      stopPolling();
    }
  }

  function startPolling() {
    if (pollTimer !== null) return;
    pollTimer = setInterval(async () => {
      const next = await send({ action: 'getState' });
      if (next && next.state) {
        snapshot = next;
        renderState(next.state);
      }
    }, 250);
  }

  function stopPolling() {
    if (pollTimer !== null) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  function openConsentModal() {
    pendingConsentConnect = true;
    el('consent-modal').hidden = false;
    el('consent-accept').focus();
  }

  function closeConsentModal() {
    pendingConsentConnect = false;
    el('consent-modal').hidden = true;
    el('connect-btn').focus();
  }

  async function doConnect() {
    if (!collectForUse()) return;
    if (draftSettings.source === 'free' && !draftSettings.consentAccepted) {
      openConsentModal();
      return;
    }
    // The answer comes only after the whole search. Until then the same button has to stop it, and never begins a second one.
    connecting = true;
    if (snapshot && snapshot.state) {
      snapshot.state = { ...snapshot.state, route: scope || draftSettings, status: 'searching', attempt: 0, total: 0 };
      renderState(snapshot.state);
    }
    try {
      startPolling();
      const requestScope = scope;
      scope = null;
      const res = await send({ action: 'connect', settings: draftSettings, scope: requestScope });
      if (res && res.state) {
        snapshot = res;
        draftSettings = { ...draftSettings, ...res.settings };
        renderState(res.state);
        if (res.ok === false) {
          el('error-banner').textContent = errorMessage(res.error);
          el('error-banner').hidden = false;
        }
      }
    } finally {
      connecting = false;
    }
  }

  async function bindEvents() {
    el('only-site').addEventListener('click', () => {
      scope = scope?.site ? null : { site: target.host };
      renderScope(snapshot?.state);
    });
    el('only-tab').addEventListener('click', () => {
      scope = scope?.tabId != null ? null : { tabId: target.id };
      renderScope(snapshot?.state);
    });
    async function updateWebRTC() {
      const box = el('rtc-limit');
      const full = el('rtc-disable');
      full.disabled = box.disabled = true;
      const res = await send({ action: 'changeWebRTC', enable: box.checked, disable: full.checked });
      if (res?.settings) {
        snapshot = res;
        draftSettings.protectWebRTC = res.settings.protectWebRTC;
        draftSettings.disableWebRTC = res.settings.disableWebRTC;
        renderState(res.state);
      }
      box.checked = draftSettings.protectWebRTC;
      full.checked = draftSettings.disableWebRTC;
      full.disabled = box.disabled = false;
    }
    el('rtc-limit').addEventListener('change', updateWebRTC);
    el('rtc-disable').addEventListener('change', updateWebRTC);
    el('check-ip').addEventListener('click', checkVisibility);
    el('import-btn').addEventListener('click', () => el('rules-file').click());
    el('rules-file').addEventListener('change', previewFile);
    el('cancel-rules').addEventListener('click', clearPreview);
    el('add-rules').addEventListener('click', addRules);
    for (const id of ['custom-sites', 'bypass-sites']) {
      el(id).addEventListener('input', () => {
        clearPreview();
        renderScope(snapshot?.state);
      });
    }
    el('connect-btn').addEventListener('click', async () => {
      const status = snapshot && snapshot.state ? snapshot.state.status : 'off';
      if (connecting || ['connected', 'searching', 'blocked'].includes(status)) {
        const res = await send({ action: 'disconnect' });
        if (res && res.state) {
          snapshot = res;
          renderState(res.state);
        }
        return;
      }
      await doConnect();
    });

    el('consent-accept').addEventListener('click', async () => {
      const shouldConnect = pendingConsentConnect;
      el('consent-modal').hidden = true;
      pendingConsentConnect = false;
      const res = await send({ action: 'acceptConsent' });
      if (res && res.settings) {
        snapshot = res;
        draftSettings.consentAccepted = true;
      }
      if (shouldConnect) await doConnect();
    });

    el('consent-cancel').addEventListener('click', closeConsentModal);
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && !el('consent-modal').hidden) {
        closeConsentModal();
      }
    });

    document.querySelectorAll('#source-group .seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        if (!collectDraftFromInputs()) return;
        draftSettings.source = btn.dataset.source;
        syncDraftInputs();
        send({ action: 'saveSettings', settings: { source: draftSettings.source } });
      });
    });

    document.querySelectorAll('#mode-group .seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        if (!collectDraftFromInputs()) return;
        clearPreview();
        scope = null;
        draftSettings.mode = btn.dataset.mode;
        syncDraftInputs();
      });
    });

    el('country-select').addEventListener('change', () => {
      draftSettings.country = el('country-select').value || 'auto';
      send({ action: 'saveSettings', settings: { country: draftSettings.country } });
    });

    el('tab-country').addEventListener('change', async () => {
      const menu = el('tab-country');
      menu.disabled = true;
      const res = await send({ action: 'tabCountry', tabId: target.id, country: menu.value });
      if (res?.state) snapshot = res;
      renderState(snapshot.state);
      menu.disabled = false;
      if (!res?.ok) {
        el('error-banner').hidden = false;
        el('error-banner').textContent = t('extplus_tab_error');
      }
    });

    el('refresh-btn').addEventListener('click', async () => {
      const btn = el('refresh-btn');
      btn.disabled = true;
      try {
        const res = await send({ action: 'refreshList' });
        if (res && res.state) {
          snapshot = res;
          renderState(res.state);
        }
        if (!res?.ok) {
          el('error-banner').hidden = false;
          el('error-banner').textContent = t('extplus_refresh');
        }
      } finally {
        btn.disabled = false;
      }
    });

    el('save-btn').addEventListener('click', async () => {
      if (!collectForUse()) return;
      const res = await send({ action: 'saveSettings', settings: draftSettings });
      if (!res || res.ok === false) {
        el('error-banner').hidden = false;
        el('error-banner').textContent = t('invalid_rules');
        return;
      }
      if (res.settings) {
        snapshot = res;
        draftSettings = res.settings;
        syncDraftInputs();
      }
      const badge = el('saved-badge');
      badge.hidden = false;
      setTimeout(() => { badge.hidden = true; }, 1600);
    });

    for (const [button, note] of [['auth-perm-btn', 'auth-perm-note'], ['gw-auth-btn', 'gw-auth-note']]) {
      el(button).addEventListener('click', async () => {
        // Permission requests must run within the click's user gesture.
        const permissions = ['webRequest', firefox ? 'webRequestBlocking' : 'webRequestAuthProvider'];
        const request = firefox ? { permissions } : { permissions, origins: ['<all_urls>'] };
        const granted = await ext.permissions.request(request).catch(() => false);
        el(note).textContent = t(granted ? 'own_auth_granted' : 'err_auth_required');
        el(note).hidden = false;
      });
    }

    el('lang-btn').addEventListener('click', () => {
      if (isLangMenuOpen()) {
        closeLangMenu(false);
      } else {
        openLangMenu('selected');
      }
    });

    el('lang-btn').addEventListener('keydown', (e) => {
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        openLangMenu('selected');
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        openLangMenu('last');
      }
    });

    el('lang-menu').addEventListener('keydown', (e) => {
      const items = getLangMenuItems();
      if (!items.length) return;
      const idx = items.indexOf(document.activeElement);
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        const next = idx === -1 ? 0 : (idx + 1) % items.length;
        items[next].focus();
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        const prev = idx === -1 ? items.length - 1 : (idx - 1 + items.length) % items.length;
        items[prev].focus();
      } else if (e.key === 'Home') {
        e.preventDefault();
        items[0].focus();
      } else if (e.key === 'End') {
        e.preventDefault();
        items[items.length - 1].focus();
      } else if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        closeLangMenu(true);
      } else if (e.key === 'Tab') {
        closeLangMenu(false);
      }
    });

    document.addEventListener('click', (e) => {
      if (!isLangMenuOpen()) return;
      const picker = el('lang-picker');
      if (picker && !picker.contains(e.target)) {
        closeLangMenu(false);
      }
    });

    el('theme-btn').addEventListener('click', () => {
      const order = ['auto', 'dark', 'light'];
      const next = order[(order.indexOf(draftSettings.theme) + 1) % order.length];
      draftSettings.theme = next;
      applyTheme(next);
      send({ action: 'saveSettings', settings: { theme: next } });
    });
  }

  async function init() {
    target = await currentTarget();
    snapshot = await send({ action: 'getState' });
    if (snapshot && snapshot.settings) {
      draftSettings = snapshot.settings;
    }
    const lang = detectLang(draftSettings.lang);
    await loadCatalog(lang);
    renderStrings();
    syncDraftInputs();
    if (snapshot && snapshot.state) {
      renderState(snapshot.state);
    }
    await bindEvents();
    if (ext.storage && ext.storage.onChanged) {
      ext.storage.onChanged.addListener((changes, areaName) => {
        if (areaName !== 'local') return;
        const change = changes[C.STORAGE_KEYS.STATE];
        if (change && change.newValue) {
          snapshot = { ...(snapshot || {}), state: change.newValue };
          renderState(change.newValue);
        }
      });
    }
    window.addEventListener('pagehide', () => { stopPolling(); checking?.abort(); });
  }

  init();
})();
