(() => {
  'use strict';
  const panel = $('quick-start');
  if (!panel) return;

  // Short, local labels follow the same language event as the first-run guide.
  // Shared labels (including service descriptions) use the existing packs.
  const labels = {
    en: ['Quick start', 'Advanced mode', 'What do you need?', 'Web scraping', 'My website', 'All enabled sources', 'Found', 'Try more countries or sources, or keep these results.', 'Configure in Scan', 'Enable advanced mode?', 'Any country', 'Use only URLs you may test. Saved settings stay unchanged.', 'Service unavailable. Check the URL and try again later.', 'Replace unsaved form edits?'],
    ru: ['Быстрый старт', 'Расширенный режим', 'Для чего нужен прокси?', 'Сбор данных с сайта', 'Мой сайт', 'Все включённые источники', 'Найдено', 'Расширьте список стран или источников либо оставьте найденное.', 'Настроить подробнее', 'Включить расширенный режим?', 'Любая страна', 'Проверяйте только разрешённые URL. Сохранённые настройки не изменятся.', 'Сервис недоступен. Проверьте адрес и повторите попытку позже.', 'Заменить несохранённые изменения формы?'],
    uk: ['Швидкий старт', 'Розширений режим', 'Для чого потрібен проксі?', 'Збір даних із сайту', 'Мій сайт', 'Усі ввімкнені джерела', 'Знайдено', 'Додайте країни чи джерела або залиште знайдене.', 'Налаштувати докладніше', 'Увімкнути розширений режим?', 'Будь-яка країна', 'Перевіряйте лише дозволені URL. Збережені налаштування не зміняться.', 'Сервіс недоступний. Перевірте адресу й повторіть спробу пізніше.', 'Замінити незбережені зміни форми?'],
    de: ['Schnellstart', 'Erweiterter Modus', 'Wofür brauchen Sie den Proxy?', 'Webdaten erfassen', 'Meine Website', 'Alle aktiven Quellen', 'Gefunden', 'Länder oder Quellen hinzufügen oder Ergebnisse behalten.', 'Details einstellen', 'Erweiterten Modus aktivieren?', 'Alle Länder', 'Nur erlaubte URLs prüfen. Gespeicherte Einstellungen bleiben erhalten.', 'Dienst nicht verfügbar. Prüfen Sie die URL und versuchen Sie es später erneut.', 'Ungespeicherte Änderungen ersetzen?'],
    es: ['Inicio rápido', 'Modo avanzado', '¿Para qué necesitas el proxy?', 'Extracción de datos', 'Mi sitio web', 'Todas las fuentes activas', 'Encontrados', 'Añade países o fuentes, o conserva estos resultados.', 'Configurar detalles', '¿Activar el modo avanzado?', 'Cualquier país', 'Comprueba solo URL autorizadas. Se mantienen los ajustes guardados.', 'Servicio no disponible. Comprueba la URL y vuelve a intentarlo más tarde.', '¿Reemplazar los cambios sin guardar?'],
    fr: ['Démarrage rapide', 'Mode avancé', 'Quel usage du proxy ?', 'Extraction de données', 'Mon site web', 'Toutes les sources actives', 'Trouvés', 'Ajoutez des pays ou des sources, ou gardez ces résultats.', 'Régler les options', 'Activer le mode avancé ?', 'Tous les pays', 'Testez uniquement les URL autorisées. Les réglages enregistrés restent inchangés.', 'Service indisponible. Vérifiez l’URL et réessayez plus tard.', 'Remplacer les modifications non enregistrées ?'],
    pt: ['Início rápido', 'Modo avançado', 'Para que precisa do proxy?', 'Extração de dados', 'Meu site', 'Todas as fontes ativas', 'Encontrados', 'Adicione países ou fontes ou mantenha os resultados.', 'Configurar detalhes', 'Ativar modo avançado?', 'Qualquer país', 'Teste apenas URLs permitidos. Os ajustes salvos não mudam.', 'Serviço indisponível. Verifique a URL e tente novamente mais tarde.', 'Substituir alterações não salvas?'],
    it: ['Avvio rapido', 'Modalità avanzata', 'A cosa serve il proxy?', 'Estrazione di dati', 'Il mio sito', 'Tutte le fonti attive', 'Trovati', 'Aggiungi paesi o fonti oppure conserva i risultati.', 'Configura i dettagli', 'Attivare la modalità avanzata?', 'Qualsiasi paese', 'Verifica solo URL autorizzati. Le impostazioni salvate restano invariate.', 'Servizio non disponibile. Controlla l’URL e riprova più tardi.', 'Sostituire le modifiche non salvate?'],
    pl: ['Szybki start', 'Tryb zaawansowany', 'Do czego potrzebujesz proxy?', 'Pobieranie danych', 'Moja witryna', 'Wszystkie aktywne źródła', 'Znaleziono', 'Dodaj kraje lub źródła albo zachowaj wyniki.', 'Dostosuj ustawienia', 'Włączyć tryb zaawansowany?', 'Dowolny kraj', 'Sprawdzaj tylko dozwolone adresy URL. Zapisane ustawienia nie zmienią się.', 'Usługa niedostępna. Sprawdź adres i spróbuj ponownie później.', 'Zastąpić niezapisane zmiany?'],
    tr: ['Hızlı başlangıç', 'Gelişmiş mod', 'Proxy ne için gerekli?', 'Web verisi toplama', 'Web sitem', 'Etkin tüm kaynaklar', 'Bulunan', 'Daha fazla ülke veya kaynak ekleyin ya da sonuçları koruyun.', 'Ayrıntıları ayarla', 'Gelişmiş mod açılsın mı?', 'Herhangi bir ülke', 'Yalnızca izinli adresleri test edin. Kayıtlı ayarlar değişmez.', 'Hizmet kullanılamıyor. Adresi kontrol edip daha sonra tekrar deneyin.', 'Kaydedilmemiş değişiklikler silinsin mi?'],
    zh: ['快速开始', '高级模式', '代理用途', '采集网页数据', '我的网站', '所有已启用的来源', '已找到', '可添加国家或来源，也可保留已有结果。', '详细设置', '启用高级模式？', '不限国家', '仅测试获准访问的网址。已保存的设置不会更改。', '服务不可用。请检查网址，稍后再试。', '替换未保存的更改？'],
    ja: ['クイックスタート', '詳細モード', 'プロキシの用途', 'ウェブデータ収集', '自分のサイト', '有効なすべての取得元', '検出数', '国や取得元を追加するか、現在の結果を使ってください。', '詳細設定', '詳細モードに切り替えますか？', 'すべての国', '許可された URL のみ確認してください。保存済みの設定は変わりません。', 'サービスを利用できません。URL を確認して、しばらくしてからもう一度お試しください。', '未保存の変更を置き換えますか？']
  };
  const modeKey = 'proxy-workbench-advanced-v1';
  const basic = new Set(['scan', 'results', 'sources', 'gateway', 'unblock', 'tools']);
  const mode = $('workspace-mode'), goal = $('quick-goal'), form = $('quick-form');
  const status = $('quick-status'), address = $('quick-url'), count = $('quick-count');
  const country = $('quick-countries'), output = $('quick-output'), list = $('quick-list');
  const controls = ['check-advanced-accordion', 'open-target-health', 'matrix-health', 'report-comparison',
    'collection-comparison', 'result-read-backups', 'redirect-review-panel', 'activity-open'].map($).filter(Boolean);
  let preference = null, known = false, initialized = false, submitting = false, job = null;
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

  function words() {
    const [title, advanced, purpose, extract, site, all, found, partial, configure, enable, any,
      permission, unavailable, replace] = labels[lang] || labels.en;
    return {title, advanced, purpose, extract, site, all, found, partial, configure, enable, any,
      permission, unavailable, replace};
  }

  function target() {
    if (goal.value === 'telegram' || goal.value === 'youtube') {
      return TARGET_PRESETS.find(item => item.name.toLowerCase() === goal.value);
    }
    return null;
  }

  function describe() {
    const preset = target();
    const custom = Boolean(goal.value && !preset);
    $('quick-address').hidden = !custom;
    const isSimple = document.documentElement?.dataset?.shellMode === 'simple';
    address.required = custom && !isSimple;
    address.disabled = !custom;
    const hint = preset ? [preset.url, 'HTTP ' + preset.statuses.join(', ')] : [];
    if (goal.value === 'telegram') hint.push(t('scenario.telegramHint'));
    if (custom) hint.push('HTTP 200');
    if (country.value.trim()) hint.push(t('geo.hint'));
    hint.push(words().permission);
    $('quick-hint').textContent = hint.join(' · ');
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
    const text = words();
    for (const link of privacyLinks) {
      link.hreflang = lang === 'ru' ? 'ru' : 'en';
      link.href = lang === 'ru' ? '/privacy.ru.md' : '/privacy.md';
      link.textContent = lang === 'ru' ? 'Приватность и ответственное использование'
        : 'Privacy and responsible use' + (lang === 'en' ? '' : ' (EN)');
    }
    mode.textContent = mode.title = text.advanced;  // A narrow window shows an icon only.
    $('quick-heading').textContent = text.title;
    $('quick-purpose').textContent = text.purpose;
    $('quick-extract').textContent = text.extract;
    $('quick-site').textContent = text.site;
    $('quick-all-label').textContent = text.all;
    $('quick-customize').textContent = text.configure;
    country.placeholder = text.any + ' · DE, NL';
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
    } else if (window.confirm(words().enable)) changeMode(true);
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
      if (!raw && document.documentElement?.dataset?.shellMode === 'simple' && TARGET_PRESETS.length) {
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
  }

  function currentPublication(task, snapshot) {
    return snapshot.job?.id === task.id && !snapshot.running && snapshot.job.exit_code === 0 &&
      snapshot.progress?.generation && snapshot.progress.generation === snapshot.export?.generation &&
      snapshot.export.published && !snapshot.export.stale;
  }

  async function loadList(task) {
    try {
      const response = await api('/api/download/proxies.txt', undefined, {download:true});
      if (!response.ok || Number(response.headers.get('Content-Length')) > 512000) throw Error();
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
    } catch {
      if (task === job) toast(t('error.fileNotReady'), true);
    }
  }

  function update() {
    $('quick-run').disabled = $('quick-customize').disabled = !initialized || submitting || state.running;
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
    const text = words();
    let message = text.found + ' ' + found + ' / ' + job.want;
    if (progress.stop_reason === 'TARGET_UNAVAILABLE') message += ' · ' + text.unavailable;
    else if (!state.running && !valid) message += ' · ' + t(progress.phase === 'stopped' ? 'phase.stopped' : 'phase.error');
    else if (!state.running && found < job.want) message += ' · ' + text.partial;
    if (valid && job.message) message = job.message;
    if (message !== status.textContent) status.textContent = message;
    if (!valid || !found) { resetOutput(); return; }
    $('quick-connect').textContent = job.telegram ? t('gateway.telegram') : t('mobile.downloadConfig') + ' · Clash';
    if (!job.generation && state.downloads?.includes('proxies.txt')) {
      job.generation = state.export.generation;
      loadList(job);
    }
  }

  goal.addEventListener('change', describe);
  country.addEventListener('change', describe);
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (submitting || state.running || !form.reportValidity()) return;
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
      if (preference === null) changeMode(mode.getAttribute('aria-pressed') === 'true');
      await poll();
    } catch (error) {
      status.textContent = error.message || t('error.app');
    } finally { submitting = false; update(); }
  });
  $('quick-customize').addEventListener('click', () => {
    if (!form.reportValidity() || (settingsFormIsDirty() && !window.confirm(words().replace))) return;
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
      control?.focus();
      control?.scrollIntoView({block:'center'});
    } else downloadFile('clash.yaml', $('quick-connect'));
  });
  document.addEventListener('pwb:language', translate);
  document.addEventListener('pwb:state', () => { initialize(); update(); });
  translate();
  initialize();
})();
