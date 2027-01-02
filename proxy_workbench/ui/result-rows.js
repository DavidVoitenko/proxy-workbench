'use strict';

function reputationStatus(row) {
  const status = row && row.reputation && row.reputation.status;
  return ['clean', 'listed', 'unknown', 'local_denied'].includes(status) ? status : 'unknown';
}

function reputationLabel(status) {
  return messages.en['reputation.' + status] ? t('reputation.' + status) : status;
}

function anonymityBadge(row) {
  const level = row && row.anonymity && row.anonymity.level;
  if (!level) return `<span class="anonymity anonymity-off">${esc(t('anon.off'))}</span>`;
  const label = messages.en['anon.' + level] ? t('anon.' + level) : level;
  let iconName = 'lock';
  if (level === 'transparent') iconName = 'unlock';
  else if (level === 'unknown') iconName = 'help';
  const icon = typeof pwIcon === 'function' ? pwIcon(iconName, 13) : '';
  return `<span class="anonymity anonymity-${esc(level)}"><span class="badge-icon">${icon}</span><span>${esc(label)}</span></span>`;
}

function anonymityDetails(row) {
  const judged = row.anonymity;
  if (!judged) return '';
  const label = messages.en['anon.' + judged.level] ? t('anon.' + judged.level) : judged.level;
  const signals = (judged.signals || []).map(signal => signal === 'real_ip' ? t('anon.realIp') : signal).join(', ');
  return ` · <strong>${esc(t('anon.details'))}</strong> ${esc(label)}${signals ? ' (' + esc(t('anon.signals', {signals})) + ')' : ''}${judged.error ? ' · ' + esc(judged.error) : ''}`;
}

function referenceLabel(state) {
  if (state === 'changed') return uiLabel('integrityNow.changed');
  if (state === 'unverified') return uiLabel('verify.uncertain');
  return state === 'matched' ? t('filter.reference_matched') : '';
}

function referenceBadge(row) {
  const label = referenceLabel(row.reference_state);
  if (!label) return '';
  const style = row.reference_state === 'changed' ? 'badge warn' : 'badge subtle';
  return `<br><span class="reference-state ${style}" title="${esc(uiLabel('verify.info'))}">${esc(label)}</span>`;
}

function certCheckBadge(row) {
  if (!row || row.cert_check !== 'not_compared') return '';
  return `<br><span class="cert-check-state badge warn" title="${esc(t('results.certNotComparedHint'))}">${esc(t('results.certNotCompared'))}</span>`;
}

function reputationBadge(row) {
  const status = reputationStatus(row);
  let iconName = 'shield';
  if (status === 'listed' || status === 'local_denied') iconName = 'ban';
  else if (status === 'unknown') iconName = 'alert';
  const icon = typeof pwIcon === 'function' ? pwIcon(iconName, 13) : '';
  return `<span class="cleanliness cleanliness-${esc(status)}"><span class="badge-icon">${icon}</span><span>${esc(reputationLabel(status))}</span></span>`;
}

function ageCell(row) {
  if (row.age_seconds === null || row.age_seconds === undefined) return '—';
  return duration(Number(row.age_seconds));
}

function latencyBadge(valMs) {
  if (valMs == null || isNaN(valMs) || valMs === '') return '<span class="cell-dim">—</span>';
  const num = Number(valMs);
  const cls = num < 250 ? 'lat-fast' : num <= 700 ? 'lat-neutral' : 'lat-dim';
  return `<span class="latency-cell ${cls}"><span class="lat-dot"></span><span class="lat-val">${esc(ms(num.toFixed(0)))}</span></span>`;
}

function networkTypeCell(row) {
  if (!row.network_type) return '—';
  const key = row.network_type === 'unknown' ? 'unspecified' : row.network_type;
  return esc(uiLabel('comparison.' + key));
}
// "DE → NL" when the proxy sends traffic out from another country than its own address.
const countryLabel = row => row.exit_country && row.exit_country !== row.country ? `${row.country || '?'} → ${row.exit_country}` : (row.country || '—');

function renderResultRows(rowsContainer, data, page, start) {
  rowsContainer.innerHTML = page.length ? page.map((row, index) => {
    const scoreVal = Number(row.score);
    const scoreClass = scoreVal >= 75 ? 'high' : scoreVal >= 45 ? 'med' : 'low';
    const rawProxy = String(row.proxy || '');
    let proto = (row.protocol || '').toLowerCase();
    let addrText = rawProxy;
    if (rawProxy.includes('://')) {
      const parts = rawProxy.split('://');
      if (!proto) proto = parts[0].toLowerCase();
      addrText = parts[1];
    } else if (!proto) {
      proto = 'http';
    }
    const protoBadge = `<span class="proto-tag proto-${esc(proto)}">${esc(proto.toUpperCase())}</span>`;
    const copies = ['uri', 'hostport'].map(format => {
      const text = format === 'uri' ? 'URI' : 'host:port';
      const label = esc(t('results.copyProxy') + ' · ' + text);
      return `<button type="button" class="button text chip" data-row-action="copy" data-copy-proxy="${format}"
        data-fresh="${row.freshness === 'fresh'}" title="${label}" aria-label="${label} · ${esc(rawProxy)}"
        ${row.freshness === 'fresh' ? '' : 'disabled'}>${text}</button>`;
    }).join('');
    const formats = Object.keys(rowClientSettings(rawProxy)).map(client =>
      `<option value="${client}">${client}</option>`).join('');
    const chooser = `<select class="compact-select" data-row-action="copy" data-copy-proxy="client"
      data-client-select data-fresh="${row.freshness === 'fresh'}"
      title="${esc(t('results.copyProxy'))}" aria-label="${esc(t('results.copyProxy') + ' · ' + rawProxy)}" ${row.freshness === 'fresh' ? '' : 'disabled'}>
      <option value="">${esc(t('api.copy'))}…</option>${formats}</select>`;
    const proxyCell = `<div class="proxy-cell">${protoBadge}<span class="proxy-text">${esc(addrText)}</span>${copies}${chooser}</div>`;
    const detailsBtn = `<button class="button chip details-btn" data-details="${index}"><span class="details-icon">↗</span> <span>${esc(t('results.details'))}</span></button>`;
    const isChecked = selectedProxies.has(row.proxy) ? 'checked' : '';
    const flag = getCountryFlag(row.country);

    const telegram = telegramResultLink(rawProxy);
    const tgSign = typeof pwbServiceSign === 'object' ? pwbServiceSign.html('telegram', 'Telegram', 'xs') : 'TG';
    const tgBtn = telegram ? `<a href="${esc(telegram)}" class="button chip row-tg-btn" title="Telegram" aria-label="Telegram" target="_blank" rel="noopener">${tgSign}</a>` : '';

    const boltSvg = typeof pwIcon === 'function' ? pwIcon('bolt', 13) : '!';
    const starSvg = typeof pwIcon === 'function' ? pwIcon('star', 13) : '★';
    const testBtn = `<button type="button" class="button chip quick-test-btn" data-test-proxy="${esc(row.proxy)}" title="${esc(t('action.test') || 'Test')}" aria-label="${esc(t('action.test') || 'Test')} · ${esc(rawProxy)}">${boltSvg}</button>`;
    const favBtn = `<button type="button" class="button chip fav-btn${row.favorite ? ' is-favorite' : ''}" data-favorite="${esc(row.proxy)}" title="${esc(t(row.favorite ? 'results.unfavorite' : 'results.favorite'))}" aria-label="${esc(t(row.favorite ? 'results.unfavorite' : 'results.favorite'))} · ${esc(rawProxy)}" aria-pressed="${row.favorite ? 'true' : 'false'}">${starSvg}</button>`;

    return `<tr>
      <td class="td-check" data-col="col-check"><input type="checkbox" class="proxy-select-box" data-proxy="${esc(row.proxy)}" aria-label="${esc(t('results.selectProxy', {proxy:row.proxy}))}" ${isChecked}></td>
      <td class="td-num" data-col="col-num">${fmt(start + index + 1)}</td>
      <td data-col="col-proxy">${proxyCell}${renderRowMarks(row)}</td>
      <td data-col="col-score"><span class="score ${scoreClass}">${Number.isFinite(scoreVal) ? scoreVal.toFixed(1) : '—'}</span>${rankingScoreButton(row,index)}${renderFreshnessBadge(row)}</td>
      <td data-col="col-latency">${latencyBadge(row.latency_ms)}</td>
      <td data-col="col-jitter">${latencyBadge(row.jitter_ms)}</td>
      <td data-col="col-speed" title="${esc(speedReading(row.speed, true))}">${esc(speedReading(row.speed))}</td>
      <td data-col="col-success">${(Number(row.min_target_reliability) * 100).toFixed(0)}%</td>
      <td data-col="col-uptime">${esc(checkRatio(row.history))}</td>
      <td data-col="col-cleanliness">${reputationBadge(row)}${referenceBadge(row)}${certCheckBadge(row)}</td>
      <td data-col="col-anonymity">${anonymityBadge(row)}</td>
      <td class="country" data-col="col-country" title="${esc(row.anonymity && row.anonymity.exit_ip ? t('results.exitIp', {ip:row.anonymity.exit_ip}) : '')}"><span class="country-flag">${flag}</span> ${esc(countryLabel(row))}${countryMatchLabel(row)}</td>
      <td class="provider" data-col="col-provider" title="${esc(row.provider ? `AS${row.provider.asn} ${row.provider.org}` : '')}">${providerCell(row)}</td>
      <td data-col="col-network_type">${networkTypeCell(row)}</td>
      <td class="td-age" data-col="col-age">${ageCell(row)}</td>
      <td class="td-actions" data-col="col-actions">
        <div class="row-actions-group">
          ${favBtn}
          ${testBtn}
          <button type="button" class="button chip" data-row-action="recheck" data-recheck-proxy
            title="${esc(t('quick.recheckFull'))}" aria-label="${esc(t('quick.recheckFull'))} · ${esc(rawProxy)}">⟳</button>
          <button type="button" class="button chip" data-row-action="denylist"
            title="${esc(t('results.banSelected'))}" aria-label="${esc(t('results.banSelected'))} · ${esc(rawProxy)}">⊘</button>
          ${tgBtn}
          ${detailsBtn}
        </div>
      </td>
    </tr>`;
  }).join('') : `<tr><td colspan="16" class="empty"><div class="empty-table-state"><div class="empty-table-icon" aria-hidden="true">${typeof pwIcon === 'function' ? pwIcon('search', 22) : ''}</div><div class="empty-table-title">${esc(t(unreadableResultsOnly(data) ? 'recovery.unreadable' : data ? 'results.noneMatching' : 'results.noneYet'))}</div></div></td></tr>`;

  $('result-rows').querySelectorAll('[data-ranking]').forEach(node => {
    node.onclick = () => openRanking(data, node.dataset.ranking);
  });
  $('result-rows').querySelectorAll('[data-details]').forEach(node => node.onclick = () => details(page[Number(node.dataset.details)]));

  $('result-rows').querySelectorAll('[data-edit-marks]').forEach(button => {
    button.onclick = () => {
      const index = button.closest('tr')?.querySelector('[data-details]')?.dataset.details;
      if (index != null) details(page[Number(index)], true);
    };
  });

  // Selection checkboxes
  $('result-rows').querySelectorAll('.proxy-select-box').forEach((cb,index) => {
    cb.onchange = () => selectMeasurements(data,cb.checked,index);
  });

  // Favourite toggle: a marker on the row, never a way to skip freshness.
  $('result-rows').querySelectorAll('.fav-btn').forEach(btn => {
    btn.onclick = async event => {
      event.stopPropagation();
      const proxy = btn.dataset.favorite;
      const was = btn.classList.contains('is-favorite');
      btn.classList.toggle('is-favorite', !was);
      btn.setAttribute('aria-pressed', String(!was));
      try {
        btn.disabled = true;
        const response = await api('/api/results/bulk', {op: was ? 'unfavorite' : 'favorite',
          scope: 'selected', proxies: [proxy], query:resultQuery(), scope_digest:resultState.digest});
        if (response.history) pushHistory(response.history);
        loadResults();
      } catch (err) {
        btn.classList.toggle('is-favorite', was);
        btn.setAttribute('aria-pressed', String(was));
        toast(err.message, true);
      } finally {
        btn.disabled = false;
      }
    };
  });

  // Inline Quick Test handler
  $('result-rows').querySelectorAll('.quick-test-btn').forEach(btn => {
    btn.onclick = async e => {
      e.stopPropagation();
      if (rowCheckRunning || state.running) { toast(t('common.busy'), true); return; }
      rowCheckRunning = true;
      const proxy = btn.dataset.testProxy;
      btn.disabled = true;
      btn.innerHTML = typeof pwIcon === 'function' ? pwIcon('clock', 13) : '…';
      try {
        const res = await api('/api/test-proxy', {
          proxy,
          min_success: $('result-min') ? Number($('result-min').value) : 2/3
        });
        const volume = res.scope ? t('quick.volume', {targets: res.scope.targets ?? 0, attempts: res.scope.attempts ?? 0,
          requests: res.scope.planned_requests ?? 0, seconds: Math.round(res.scope.whole_deadline_s || 0)}) : '';
        const detail = [volume, res.scope ? t('quick.skipped') : '', res.scope ? t('quick.storedNo') : ''].filter(Boolean).join(' · ');
        if (res.ok) {
          const checkSvg = typeof pwIcon === 'function' ? pwIcon('check', 13) : '✓';
          btn.innerHTML = `${checkSvg} ${Math.round(res.latency_ms)}ms`;
          btn.className = 'button chip pass test-badge';
          toast(`${proxy} · ${Math.round(res.latency_ms)}ms · ${detail}`);
        } else {
          const xSvg = typeof pwIcon === 'function' ? pwIcon('x', 13) : '×';
          btn.innerHTML = `${xSvg} ${esc(uiLabel('personal.checkFailed'))}`;
          btn.className = 'button chip fail test-badge';
          const issue = serverText(res.error, {api:true, code:res.code || res.error});
          toast([issue, detail].filter(Boolean).join(' · '), true);
        }
        // Defect 23: the quick test changed nothing that is stored, so the way
        // to refresh the row is offered as its own action, next to the answer.
        offerFullRecheck(btn, proxy, res);
      } catch (err) {
        btn.innerHTML = typeof pwIcon === 'function' ? pwIcon('x', 13) : '×';
        toast(err.message, true);
      } finally {
        rowCheckRunning = false;
        setTimeout(() => {
          btn.disabled = false;
          if (!btn.classList.contains('pass') && !btn.classList.contains('fail')) {
            btn.innerHTML = typeof pwIcon === 'function' ? pwIcon('bolt', 13) : '!';
          }
        }, 5000);
      }
    };
  });

  updateSelectionUI();

  rowsContainer.querySelectorAll('[data-row-action]').forEach(button => {
    const index = button.closest('tr').querySelector('[data-details]').dataset.details;
    if (button.hasAttribute('data-client-select')) {
      button.onclick = event => event.stopPropagation();
      button.onchange = () => {
        if (!button.value) return;
        button.dataset.clientFormat = button.value;
        button.value = '';
        return runRowAction(data, page[Number(index)], button);
      };
      return;
    }
    button.onclick = event => {
      event.stopPropagation();
      return runRowAction(data, page[Number(index)], button);
    };
  });
}
