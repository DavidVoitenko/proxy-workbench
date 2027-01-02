// ---------------------------------------------------------------------------
// Live feed: real measurement events
// ---------------------------------------------------------------------------
// The previous implementation searched the aggregated scan log for
// OK/PASS/FAIL.  That text is a progress summary: it does not say which proxy
// was measured, with which latency, and a line can contain "OK" for unrelated
// reasons.  The feed below shows one event per finished measurement, read
// from the measurement store through /api/events.
const LIVE_FEED_LIMIT = 40;
const liveFeed = {cursor: '', items: [], busy: false, lastKey: ''};

const CODE_TEXT = {
  'OK': {en: 'measured', ru: 'измерено'},
  'E_STATE_MEASUREMENT_FAILED': {en: 'measurement failed', ru: 'измерение неуспешно'},
  'E_STATE_NO_OBSERVATION': {en: 'no measurement', ru: 'нет измерения'},
  'E_TIME_TTL_EXPIRED': {en: 'evidence expired', ru: 'доказательство истекло'},
  'E_TIME_UNKNOWN': {en: 'check time unknown', ru: 'время проверки неизвестно'},
  'E_TIME_FUTURE': {en: 'check time in the future', ru: 'время проверки из будущего'},
  'UNREACHABLE': {en: 'unreachable', ru: 'недоступен'},
  'DNS_TIMEOUT': {en: 'DNS timeout', ru: 'таймаут DNS'},
  'DNS_ERROR': {en: 'DNS error', ru: 'ошибка DNS'},
  'HTTP_3XX': {en: 'redirect', ru: 'перенаправление'},
  'HTTP_4XX': {en: '4xx answer', ru: 'ответ 4xx'},
  'HTTP_5XX': {en: '5xx answer', ru: 'ответ 5xx'},
  'CONTENT_MISMATCH': {en: 'unexpected content', ru: 'неожиданное содержимое'},
  'CHECK_FAILED': {en: 'check failed', ru: 'проверка не пройдена'}
};

function codeLabel(code) {
  const entry = CODE_TEXT[String(code || '')];
  // The machine code stays visible next to the text: a missing translation
  // must never hide the code itself.
  return entry ? (lang === 'ru' ? entry.ru : entry.en) : String(code || '\u2014');
}

function eventTone(event) {
  if (event.type === 'job.state') return 'state';
  return event.code === 'OK' ? 'pass' : 'fail';
}

function eventLine(event) {
  const data = event.data || {};
  if (event.type === 'job.state') {
    const state = String(data.state || '');
    return `${esc(t('monitor.job'))} \u00b7 ${esc(state)}` + (data.exit_code !== undefined ? ` (${esc(data.exit_code)})` : '');
  }
  const proxy = String(data.proxy || event.item_id || '');
  const latency = data.latency_ms !== null && data.latency_ms !== undefined ? ` \u00b7 ${latencyBadge(data.latency_ms)}` : '';
  const reliability = typeof data.reliability === 'number' ? ` \u00b7 ${Math.round(data.reliability * 100)}%` : '';
  return `${esc(proxy)}${latency}${reliability}`;
}

let liveFeedErrors = 0;
async function pollEvents() {
  if (liveFeed.busy) return;
  liveFeed.busy = true;
  try {
    const query = new URLSearchParams({after: liveFeed.cursor, limit: '80'});
    const data = await api('/api/events?' + query);
    liveFeedErrors = 0;
    if (!data || !Array.isArray(data.events)) return;
    if (data.cursor) liveFeed.cursor = data.cursor;
    let added = 0;
    for (const event of data.events) {
      const key = event.stream + ':' + event.seq;
      if (key === liveFeed.lastKey) continue;
      liveFeed.lastKey = key;
      liveFeed.items.push(event);
      added += 1;
    }
    if (liveFeed.items.length > LIVE_FEED_LIMIT) {
      liveFeed.items = liveFeed.items.slice(-LIVE_FEED_LIMIT);
    }
    if (added) renderLiveFeedItems(); // nothing new: leave the painted ticker alone
  } catch {
    // A missing event stream must not break the page; the feed keeps the last
    // events it already had. A stale cursor (server restart) would fail forever,
    // so after several consecutive failures resync from the newest events.
    liveFeedErrors += 1;
    if (liveFeedErrors >= 5) {
      liveFeedErrors = 0;
      liveFeed.cursor = '';
      liveFeed.lastKey = '';
    }
  } finally {
    liveFeed.busy = false;
  }
}

function renderLiveFeedItems() {
  const container = $('live-ticker-list');
  if (!container) return;
  if (!liveFeed.items.length) {
    container.innerHTML = `<div class="ticker-empty">${esc(t('monitor.liveStreamIdle'))}</div>`;
    return;
  }
  container.innerHTML = liveFeed.items.map(event => {
    const tone = eventTone(event);
    const badge = tone === 'state' ? 'STATE' : (event.code === 'OK' ? 'OK' : 'FAIL');
    return `<div class="ticker-item ${tone}" data-code="${esc(event.code || '')}" title="${esc(t('code.title') + ': ' + (event.code || ''))}">` +
      `<span class="ticker-badge">${esc(badge)}</span>` +
      `<span class="ticker-text">${eventLine(event)}</span>` +
      `<span class="ticker-code">${esc(codeLabel(event.code))}</span></div>`;
  }).join('');
}

function renderLiveFeed(value) {
  const source = $('live-feed-source');
  if (source) source.textContent = t('monitor.liveStreamSource');
  pollEvents();
  // pollEvents() re-renders the ticker on every successful update; this sync
  // pass only refreshes the translated idle text, so skip it when items exist.
  if (!liveFeed.items.length) renderLiveFeedItems();
}

function snapshotView(report) {
  const rawGeneration = String(report.generation || '').replace(/^\.generation-/, '');
  const generation = rawGeneration ? rawGeneration.slice(0, 16) : '—';
  const validUntil = Number(report.freshness ? report.freshness.last_expiry : report.valid_until);
  const expiredAt = Number.isFinite(validUntil) && validUntil > 0
    ? (validUntil > 1e12 ? validUntil : validUntil * 1000)
    : null;
  const stale = report.stale === true || report.state === 'stale'
    || (!report.freshness && Boolean(expiredAt && expiredAt <= Date.now()));
  const stateName = ['complete', 'partial', 'stale', 'error'].includes(report.state) ? report.state
    : report.complete === false ? 'partial' : 'complete';
  const reasonKey = 'results.reason.' + String(report.stop_reason || (stateName === 'partial' ? 'stopped' : stateName));
  const reason = messages.en[reasonKey] ? t(reasonKey) : String(report.stop_reason || '—');
  return {generation, validUntil: expiredAt, stale, state:stateName, reason};
}

function snapshotNotes(report) {
  if (!report || !report.profile) return '';
  const snapshot = snapshotView(report);
  const notes = [];
  if (snapshot.state === 'error') {
    notes.push(t('results.snapshotError', {reason:snapshot.reason}));
  }
  if (snapshot.state === 'partial') {
    notes.push(t('results.snapshotPartial', {reason:snapshot.reason, checked:fmt(report.published_checked ?? report.checked), candidates:fmt(report.scope_candidates ?? report.candidates)}));
  }
  if (snapshot.stale) {
    notes.push(snapshot.validUntil
      ? t('results.snapshotStale', {generation:snapshot.generation, time:snapshotTime(snapshot.validUntil)})
      : t('results.noCurrentMeasurements'));
  } else if (snapshot.generation !== '—') {
    notes.push(snapshot.validUntil
      ? t('results.snapshotFresh', {generation:snapshot.generation, time:snapshotTime(snapshot.validUntil)})
      : t('results.snapshot', {generation:snapshot.generation}));
  }
  if (Number(report.selection_requested) > 0) {
    const missing = Array.isArray(report.selection_missing) ? report.selection_missing.length : Number(report.selection_missing) || 0;
    notes.push(t('results.selectionReport', {
      requested:fmt(report.selection_requested), exported:fmt(report.selection_exported), missing:fmt(missing)
    }));
  }
  return notes.join(' ');
}

function diagnosticNote(report, progress) {
  if (!report || !report.profile || !['stopped', 'interrupted', 'error'].includes(progress.phase)) return '';
  const snapshot = snapshotView(report);
  const status = t(snapshot.state === 'error' ? 'phase.error' : 'phase.partial');
  return t('results.diagnostic', {
    status, reason:snapshot.reason, checked:fmt(report.published_checked ?? report.checked), candidates:fmt(report.scope_candidates ?? report.candidates)
  });
}

function publicPauseText(snapshot) {
  const count = snapshot?.quarantined;
  const labels = [];
  if (Number.isSafeInteger(count) && count > 0) labels.push(t('workspace.pause.public') + ' ' + fmt(count));
  if (snapshot?.quarantine_state === 'unavailable') labels.push(t('workspace.pause.unknown'));
  return labels.join(' · ');
}

function renderState(value) {
  state = value;
  document.dispatchEvent?.(new Event('pwb:state'));
  renderCollectStatus(value);
  showPendingRechecks(value.pending_rechecks);
  const progress = value.progress || {};
  const job = value.job || {};
  // Keep the worker's recovery identity after a reload without changing
  // the format of exported settings or overwriting an edit on every poll.
  const overlap = $('check-as-collected');
  if (overlap && !overlap.dataset.initialized) {
    if (job.action === 'run' && typeof job.check_as_collected === 'boolean') {
      overlap.checked = job.check_as_collected;
    }
    overlap.dataset.initialized = '1';
  }
  const exportReport = value.export || {};
  const snapshot = snapshotView(exportReport);
  setBusy(value.running);
  renderScanMonitor(value, progress, job, exportReport, snapshot);
  if (exportReport.profile && $('export-note')) {
    const counts = exportReport.reputation?.counts || {};
    const reportText = t('results.exportReady', {exported:fmt(exportReport.exported), passed:exportReport.passed == null ? '—' : fmt(exportReport.passed), checked:exportReport.published_checked == null ? '—' : fmt(exportReport.published_checked), candidates:fmt(exportReport.scope_candidates ?? exportReport.candidates), clean:fmt(counts.clean || 0), listed:fmt((counts.listed || 0) + (counts.local_denied || 0)), unknown:fmt(counts.unknown || 0), local:(exportReport.local_filtered ? t('results.localFiltered', {count:fmt(exportReport.local_filtered)}) : '') + anonymityCounts(exportReport)});
    const snapshotText = snapshotNotes(exportReport);
    const diagnosticText = diagnosticNote(value.diagnostic, progress);
    $('export-note').textContent = reportText + (snapshotText ? ' ' + snapshotText : '') + (diagnosticText ? ' ' + diagnosticText : '');
  }
  else if ($('export-note')) $('export-note').textContent = '';
  const marksChanged = Array.isArray(value.history) && markHistoryKey(value.history) !== markHistoryKey(recentActions);
  if (Array.isArray(value.history)) renderActionHistory(value.history);
  updateTagSuggestions(value.tags);
  renderFreshFile(resultData, exportReport);
  renderPublicationExpiry(exportReport);
  renderBreakdown(exportReport.breakdown);
  renderConnectPath(value);
  if (Array.isArray(value.views)) renderSavedViews(value.views);
  if ($('api-line')) $('api-line').classList.toggle('hidden', !value.api);
  if ($('gateway-line')) $('gateway-line').classList.toggle('hidden', !value.gateway);

  // Gateway screen & Mobile Hub QR / Links
  const gwBadge = document.querySelector('.gateway-status-badge');
  const gwPulse = document.querySelector('.status-pulse-large');
  const gwPill = document.querySelector('.gw-live-status-pill');
  const isOnline = Boolean(value.gateway && value.gateway.address);

  if (gwBadge) {
    gwBadge.textContent = isOnline ? t('gateway.online') : t('gateway.offline');
    gwBadge.classList.toggle('online', isOnline);
    gwBadge.classList.toggle('offline', !isOnline);
  }
  if (gwPulse) gwPulse.style.display = isOnline ? 'inline-block' : 'none';
  if (gwPill) gwPill.classList.toggle('offline', !isOnline);

  if (isOnline) {
    ['copy-gateway', 'copy-gateway-hero'].forEach(id => { if ($(id)) $(id).disabled = false; });
    ['telegram-gateway', 'gw-tg-link', 'mobile-tg-btn-link'].forEach(id => {
      const link = $(id);
      if (link) link.setAttribute('aria-disabled', 'false');
    });
    if ($('gateway-address')) $('gateway-address').textContent = value.gateway.address;
    const rawAddress = String(value.gateway.address || '');
    const separator = rawAddress.lastIndexOf(':');
    let gatewayHost = separator > 0 ? rawAddress.slice(0, separator) : rawAddress;
    const gatewayPort = separator > 0 ? rawAddress.slice(separator + 1) : '';
    if (gatewayHost.startsWith('[') && gatewayHost.endsWith(']')) gatewayHost = gatewayHost.slice(1, -1);
    let tgUrl = `tg://socks?server=${encodeURIComponent(gatewayHost)}&port=${encodeURIComponent(gatewayPort)}`;
    // Telegram knows these two names. The port asks for the password on this computer too.
    if (value.gateway.username) {
      tgUrl += `&user=${encodeURIComponent(value.gateway.username)}&pass=${encodeURIComponent(value.gateway.password || '')}`;
    }
    if ($('telegram-gateway')) $('telegram-gateway').href = tgUrl;
    const gatewayStats = $('gateway-stats');
    if (gatewayStats) {
      const pause = publicPauseText(value.gateway);
      const summary = t('gateway.stats', {proxies:fmt(value.gateway.proxies), connections:fmt(value.gateway.connections)});
      gatewayStats.innerHTML = `<span class="pool-dot"></span>${esc([summary, pause].filter(Boolean).join(' · '))}`;
      gatewayStats.title = pause ? t('workspace.pause.note') : '';
    }

    const gwPool = $('gw-pool-size');
    if (gwPool) animateNumber(gwPool, value.gateway.proxies || 0);
    const gwConns = $('gw-conns-size');
    if (gwConns) animateNumber(gwConns, value.gateway.connections || 0);

    const gwTgLink = $('gw-tg-link');
    if (gwTgLink) gwTgLink.href = tgUrl;
    const mobileTgLink = $('mobile-tg-btn-link');
    if (mobileTgLink) mobileTgLink.href = tgUrl;

    const renderQr = node => {
      if (!node) return;
      if (!value.gateway.mobile_ready) {
        node.dataset.qrUnavailable = '1';
        delete node.dataset.qrValue;
        node.classList.remove('has-qr');
        node.innerHTML = `
          <div class="qr-placeholder-wrap" title="${esc(t('connect.lanOptIn'))}">
            <div class="qr-placeholder-icon">${typeof pwIcon === 'function' ? pwIcon('phone', 26) : ''}</div>
            <div class="qr-placeholder-title">${esc(t('gateway.lanModeTitle'))}</div>
            <div class="qr-placeholder-desc">${esc(t('connect.lanOptIn'))}</div>
          </div>
        `;
        return;
      }
      delete node.dataset.qrUnavailable;
      if (node.dataset.qrValue !== tgUrl) {
        const svg = makeQR(tgUrl);
        if (!svg) {
          delete node.dataset.qrValue;
          node.classList.remove('has-qr');
          node.innerHTML = `<p class="text-muted text-sm">${esc(t('gateway.qrTooLong'))}</p>`;
          return;
        }
        node.dataset.qrValue = tgUrl;
        node.classList.add('has-qr');
        node.innerHTML = svg;
      }
    };
    renderQr($('gw-tg-qr'));
    renderQr($('mobile-tg-qr-box'));
  } else {
    if ($('gateway-address')) $('gateway-address').textContent = '—';
    // These numbers belonged to the listener that is closed now.
    animateNumber($('gw-pool-size'), 0);
    animateNumber($('gw-conns-size'), 0);
    ['copy-gateway', 'copy-gateway-hero'].forEach(id => { if ($(id)) $(id).disabled = true; });
    ['telegram-gateway', 'gw-tg-link', 'mobile-tg-btn-link'].forEach(id => {
      const link = $(id);
      if (!link) return;
      link.removeAttribute('href');
      link.setAttribute('aria-disabled', 'true');
    });
    ['gw-tg-qr', 'mobile-tg-qr-box'].forEach(id => {
      const node = $(id);
      if (!node) return;
      delete node.dataset.qrValue;
      delete node.dataset.qrUnavailable;
      node.classList.remove('has-qr');
      node.innerHTML = `
        <div class="qr-placeholder-wrap">
          <div class="qr-placeholder-icon">${typeof pwIcon === 'function' ? pwIcon('bolt', 26) : ''}</div>
          <div class="qr-placeholder-title">${esc(t('gateway.offline'))}</div>
        </div>
      `;
    });
    if ($('gateway-stats')) {
      $('gateway-stats').textContent = t('gateway.offline');
      $('gateway-stats').removeAttribute('title');
    }
  }
  if ($('api-example')) $('api-example').textContent = value.api ? `${value.api}/random?protocol=socks5&format=txt` : '';
  const snapshotUnavailable = exportReport.reader_state === 'broken' ||
    Boolean(exportReport.profile && (snapshot.stale || snapshot.state === 'error'));
  document.querySelectorAll('[data-download]').forEach(node => { node.disabled = Boolean(node.dataset.downloadBusy) || snapshotUnavailable || !(value.downloads || []).includes(node.dataset.download) || (value.running && progress.phase === 'exporting'); });
  document.querySelectorAll('[data-copy-config]').forEach(node => {
    node.disabled = snapshotUnavailable || value.running || !(value.downloads || []).includes(node.dataset.copyConfig);
  });
  ['singbox.json', 'clash.yaml'].forEach(name => {
    const button = $(name === 'singbox.json' ? 'btn-copy-singbox' : 'btn-copy-clash');
    if (button) button.disabled = snapshotUnavailable || !(value.downloads || []).includes(name) || value.running;
  });
  // The other page asks for consent and connects. This button only leads there.
  if ($('results-connect')) $('results-connect').hidden = !canUnblock() || snapshotUnavailable || !(exportReport.available > 0);
  if ($('copy-page')) $('copy-page').disabled = snapshotUnavailable || value.running;
  if ($('action-copy-selected')) $('action-copy-selected').disabled = snapshotUnavailable || value.running;
  document.querySelectorAll('[data-copy-proxy]').forEach(node => {
    node.disabled = snapshotUnavailable || node.dataset.fresh !== 'true' || node.getAttribute('aria-busy') === 'true';
  });
  // A stale/error snapshot cannot be rebuilt into a useful export from the UI;
  // the user must re-check first. A partial snapshot remains explicitly labelled
  // and can still be exported as a partial result.
  if ($('export')) {
    const exportBtn = $('export');
    exportBtn.disabled = snapshotUnavailable || value.running;
    exportBtn.title = snapshotUnavailable ? t('results.exportStale') : (value.running ? t('results.exportRunning') : '');
  }
  if ($('action-export-selected')) $('action-export-selected').disabled = snapshotUnavailable || value.running;
  const report = progress.sources ? progress : value.sources || {};
  renderSources(report, value.source_urls || [], value.source_keys || [], (value.export || {}).source_quality || {});
  followPublishedResults(value, marksChanged);
}

function markHistoryKey(entries) {
  // Compare only public action metadata. An edit or undo from another
  // window can change the matching rows without changing the publication.
  return JSON.stringify(entries.filter(item => item.kind === 'annotations')
    .map(item => [item.id, Boolean(item.undone)]));
}

function followPublishedResults(value, marksChanged = false) {
  const report = value.export || {};
  const finished = value.job?.id && !value.running ? value.job.id : null;
  const completed = finished && finished !== lastFinished && (value.job.action !== 'collect' || value.pending_rechecks?.done > 0);
  if (finished) lastFinished = finished;
  // A forecast horizon may change without any rows expiring. Only refresh
  // the table for changes that actually affect its contents or status.
  const key = JSON.stringify([report.generation, report.generated_at, report.profile,
    report.reader_state, report.state, report.available, report.expired_count, report.rows_total]);
  const changed = lastResultPublication !== null && lastResultPublication !== key;
  lastResultPublication = key;
  if (currentTab !== 'results') return;
  const scanning = value.running && value.progress?.phase === 'scanning' && Date.now() - lastLiveReload > 5000;
  if (!changed && !completed && !scanning && !marksChanged) return;
  if (document.hidden) {
    resultsWhenVisible = true;
    return;
  }
  lastLiveReload = Date.now();
  loadResults();
}

document.addEventListener('visibilitychange', () => {
  if (document.hidden || !resultsWhenVisible) return;
  resultsWhenVisible = false;
  if (currentTab === 'results') loadResults();
});

const providerCell = row => row.provider ? `${esc(row.provider.org.length > 28 ? row.provider.org.slice(0, 27) + '…' : row.provider.org)}${row.provider.hosting ? ` <span class="badge subtle">${esc(t('provider.hosting'))}</span>` : ''}` : '—';
function renderPublicationExpiry(report) {
  const root = $('publication-expiry');
  if (!root) return;

  const f = report?.freshness;
  const total = report?.rows_total;
  const states = ['complete', 'partial', 'empty', 'stale'];
  const counts = [total, f?.current, f?.after_5m, f?.after_15m, f?.after_60m];
  const timestamp = n => Number.isFinite(n) && n > 0 && n < 253402300800;
  const valid = report?.published === true && states.includes(report.state) &&
    counts.every((n, i) => Number.isSafeInteger(n) && n >= 0 && (!i || n <= counts[i - 1])) &&
    total > 0 && report.available === f.current && (f.current === 0
      ? f.next_expiry === null && f.last_expiry === null
      : report.state !== 'stale' && report.state !== 'empty' &&
        timestamp(f.next_expiry) && timestamp(f.last_expiry) && f.next_expiry <= f.last_expiry);
  if (!valid) {
    if (!root.hidden) root.hidden = true;
    return;
  }
  if (root.hidden) root.hidden = false;
  const locale = lang === 'ru' || lang === 'uk' ? lang : 'en';
  const expired = !f.current && (report.state_detail === 'all_expired' ||
    (report.state === 'stale' && !report.state_detail));
  const signature = [locale, expired, ...counts, f.next_expiry, f.last_expiry].join('|');
  if (root.dataset.expiryView === signature) return;

  // Preserve the native disclosure's open state and keyboard focus across polls.
  if (!root.querySelector('details')) {
    root.innerHTML = `<details class="advanced-accordion">
      <summary></summary>
      <div class="accordion-content">
        <p class="expiry-forecast"></p>
        <p class="expiry-dates hint"></p>
        <p class="expiry-scope hint"></p>
      </div>
    </details>`;
  }
  const text = (en, ru, uk) => locale === 'ru' ? ru : locale === 'uk' ? uk : en;
  const heading = expired
    ? text('Snapshot expired', 'Срок действия снимка истёк', 'Строк дії знімка минув')
    : f.current
      ? text('Current measurements in the full snapshot', 'Актуальные замеры во всём снимке', 'Актуальні вимірювання в усьому знімку')
      : text('No current measurements in the snapshot', 'В снимке нет актуальных замеров', 'У знімку немає актуальних вимірювань');
  const of = text('of', 'из', 'із');
  root.querySelector('summary').textContent = `${heading} · ${fmt(f.current)} ${of} ${fmt(total)}`;
  const forecast = [[5, f.after_5m], [15, f.after_15m], [60, f.after_60m]].map(([minutes, n]) =>
    text(`In ${minutes} min`, `Через ${minutes} мин`, `Через ${minutes} хв`) + ' — ' + fmt(n));
  root.querySelector('.expiry-forecast').textContent =
    text('Still current', 'Останутся актуальными', 'Залишаться актуальними') + ' · ' + forecast.join(' · ');

  const dates = root.querySelector('.expiry-dates');
  dates.hidden = f.current === 0;
  if (f.current) {
    const time = new Intl.DateTimeFormat(locale, {dateStyle: 'medium', timeStyle: 'medium'});
    const next = text('Next expiry', 'Первый замер устареет', 'Перше вимірювання застаріє');
    const last = text('Last expiry', 'Последний', 'Останнє');
    dates.textContent = `${next} — ${time.format(f.next_expiry * 1000)} · ${last} — ${time.format(f.last_expiry * 1000)}`;
  } else {
    dates.textContent = '';
  }
  root.querySelector('.expiry-scope').textContent = text(
    'Local time. The forecast covers the entire published snapshot, regardless of table filters. It assumes no new checks and cannot guarantee network availability.',
    'Время местное. Прогноз охватывает весь опубликованный снимок независимо от фильтров таблицы. Он рассчитан без новых проверок и не гарантирует доступность сети.',
    'Час місцевий. Прогноз охоплює весь опублікований знімок незалежно від фільтрів таблиці. Він розрахований без нових перевірок і не гарантує доступності мережі.'
  );
  root.dataset.expiryView = signature;
}

function renderBreakdown(breakdown) {
  const node = $('breakdown');
  const groups = breakdown ? [['protocols', breakdown.protocols || {}], ['countries', breakdown.countries || {}]] : [];
  const html = groups.map(([name, counts]) => {
    const items = Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, 12);
    if (!items.length) return '';
    const label = key => key === '??' ? t('breakdown.unknown') : name === 'protocols' ? key.toUpperCase() : key;
    return `<div><b>${esc(t('breakdown.' + name))}</b>${items.map(([key, count]) => `<span class="pill">${esc(label(key))} <em>${esc(fmt(count))}</em></span>`).join('')}</div>`;
  }).join('');
  node.innerHTML = html;
  node.classList.toggle('hidden', !html);
}

let stateTag = null;
let stateRevision = 0;
let lastHiddenPoll = 0;

// The start has put a file aside that nobody could read. Without a word the person only sees that his settings are gone.
let damagedTold = false;
function tellDamagedFiles(names) {
  if (damagedTold || !names?.length) return;
  damagedTold = true;
  toast(t('toast.damagedFiles', {names: names.join(', ')}), true);
}

function receiveState(value, etag) {
  stateRevision++;
  stateTag = etag || null;
  try {
    tellDamagedFiles(value.damaged_files);
    renderState(value);
  } catch (error) {
    // A broken panel must not be reported as the whole app being offline.
    console.error(error);
  }
}

// The program was started again, most often by its own update. A page from before has no right to ask it any more, and its
// texts belong to the version before. It opens itself anew, unless somebody is in the middle of something here.
const WRITING_MS = 600000, AGAIN_MS = 60000;
let typedAt = -Infinity;
function noticeTyping(event) {
  if (event.isTrusted && event.target.matches?.('textarea, [contenteditable], input:not([type=checkbox], [type=radio], [type=range])')) typedAt = Date.now();
}

function openAnew() {
  if (Date.now() - typedAt < WRITING_MS || document.querySelector('dialog[open]')) return;
  try {
    if (Date.now() - Number(sessionStorage.getItem('pw-opened-anew')) < AGAIN_MS) return; // Something else is wrong. The words stay.
    sessionStorage.setItem('pw-opened-anew', String(Date.now()));
  } catch { return; }
  location.reload();
}

// Explicit refresh after an action and fallback for browsers without streams.
async function poll() {
  if (polling) return;
  if (document.hidden) {
    if ($('local-alerts')?.dataset?.enabled !== 'true' || Date.now() - lastHiddenPoll < 15000) return;
    lastHiddenPoll = Date.now();
  }
  polling = true;
  const revision = stateRevision;
  try {
    const answer = await api('/api/state', undefined, {etag: stateTag});
    if (answer !== UNCHANGED && revision === stateRevision) receiveState(answer.value, answer.etag);
  } catch (error) {
    if (revision !== stateRevision) return;
    stateTag = null;
    if (error?.code === 'session_required') openAnew();
    collectPollFailed(error);
    const gwBadge = document.querySelector('.gateway-status-badge');
    const gwPulse = document.querySelector('.status-pulse-large');
    if (gwBadge) {
      gwBadge.textContent = t('gateway.offline');
      gwBadge.classList.toggle('online', false);
      gwBadge.classList.toggle('offline', true);
    }
    if (gwPulse) gwPulse.style.display = 'none';

    const phaseEl = $('phase');
    if (phaseEl) {
      const message = t(error?.code === 'session_required' ? 'error.session' : 'phase.offline');
      if (phaseEl.textContent !== message) phaseEl.textContent = message;
      phaseEl.dataset.phase = 'offline';
    }
    const monitorCard = document.querySelector('.monitor');
    if (monitorCard) monitorCard.dataset.phase = 'offline';
  }
  finally { polling = false; }
}

async function readStateStream(controller, onState) {
  const {signal} = controller;
  let timeout;
  function heartbeat() {
    clearTimeout(timeout);
    timeout = setTimeout(() => controller.abort(), 25000);
  }
  heartbeat();
  try {
    const response = await guiFetch('/api/state/stream', {
      signal, cache: 'no-store', headers: {Accept: 'text/event-stream'}
    });
    if (!response.ok || !response.body?.getReader ||
        !response.headers.get('Content-Type')?.startsWith('text/event-stream')) return;
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    while (!signal.aborted) {
      const {value, done} = await reader.read();
      if (done || signal.aborted) break;
      heartbeat();
      buffer += decoder.decode(value, {stream:true});
      // This endpoint emits one JSON line per complete snapshot. Chunks can
      // split anywhere, including inside a UTF-8 character or the separator.
      let end;
      while ((end = buffer.indexOf('\n\n')) >= 0) {
        const frame = buffer.slice(0, end);
        buffer = buffer.slice(end + 2);
        if (frame.startsWith(':')) continue;
        const match = /^event: state\nid: ([0-9a-f]{24})\ndata: ([\s\S]+)$/.exec(frame);
        if (!match) return;
        onState(JSON.parse(match[2]), '"' + match[1] + '"');
      }
    }
  } finally {
    clearTimeout(timeout);
    controller.abort();
  }
}

function startStateUpdates() {
  const supported = typeof ReadableStream !== 'undefined' && typeof TextDecoder !== 'undefined'
    && typeof AbortController !== 'undefined';
  let generation = 0, stream, timer;
  function stop() {
    generation++;
    clearTimeout(timer);
    stream?.abort();
  }

  function start() {
    stop();
    const current = generation;
    if (document.hidden) {
      if ($('local-alerts')?.dataset?.enabled === 'true') {
        // Preserve the explicit background alerts preference without keeping
        // a streaming connection or an active scan timer open.
        const check = () => {
          poll();
          timer = setTimeout(check, 15000);
        };
        timer = setTimeout(check, 15000);
      }
      return;
    }
    let retryAt = 0, wait = 1000, delay = 2000;
    async function update() {
      if (current !== generation) return;
      if (supported && Date.now() >= retryAt) {
        stream = new AbortController();
        try {
          await readStateStream(stream, (value, tag) => {
            if (current !== generation) return;
            wait = 1000;
            if (tag !== stateTag) receiveState(value, tag);
          });
        } catch {
          // Transport failure, timeout or malformed frame: fetch a full
          // state, keep polling and retry the stream with capped backoff.
        }
        if (current !== generation) return;
        retryAt = Date.now() + wait;
        wait = Math.min(wait * 2, 30000);
      }
      const previous = stateTag;
      await poll();
      if (current !== generation) return;
      delay = state.running || stateTag !== previous ? 2000 : Math.min(delay * 2, 15000);
      const next = supported ? Math.min(delay, Math.max(0, retryAt - Date.now())) : delay;
      timer = setTimeout(update, next);
    }
    update();
  }

  document.addEventListener('input', noticeTyping, true);
  document.addEventListener('visibilitychange', start);
  window.addEventListener('pagehide', stop);
  window.addEventListener('pageshow', event => { if (event.persisted) start(); });
  start();
}
