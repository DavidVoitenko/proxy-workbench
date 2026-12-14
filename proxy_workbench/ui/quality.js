// The dashboard is local and opt-in. Language changes reuse the last response.
(() => {
  'use strict';
  const root = $('quality-dashboard');
  if (!root) return;

  const labels = {
    en: {
      title: 'Check quality over time', period: 'Period', unique: 'Unique addresses',
      scope: 'Saved checks for the current export profile and network. Latency uses successful checks only.',
      empty: 'No comparable checks in this period.', error: 'Could not load check history.',
      limited: 'Partial history. The size limit was reached while reading the newest records.',
      timeout: 'Timeout', connection: 'Connection', other: 'Other'
    },
    ru: {
      title: 'Динамика качества проверок', period: 'Период', unique: 'Уникальные адреса',
      scope: 'Сохранённые проверки для профиля и сети текущего экспорта. Задержка учитывается только для успешных проверок.',
      empty: 'За этот период нет сопоставимых проверок.', error: 'Не удалось прочитать историю проверок.',
      limited: 'История неполная. При чтении последних записей достигнут лимит объёма данных.',
      timeout: 'Таймаут', connection: 'Соединение', other: 'Прочее'
    },
    uk: {
      title: 'Динаміка якості перевірок', period: 'Період', unique: 'Унікальні адреси',
      scope: 'Збережені перевірки для профілю й мережі поточного експорту. Затримка лише для успішних перевірок.',
      empty: 'За цей період немає зіставних перевірок.', error: 'Не вдалося завантажити історію перевірок.',
      limited: 'Історія неповна. Під час читання останніх записів досягнуто обмеження обсягу даних.',
      timeout: 'Тайм-аут', connection: 'З’єднання', other: 'Інше'
    },
    de: {
      title: 'Prüfqualität im Zeitverlauf', period: 'Zeitraum', unique: 'Eindeutige Adressen',
      scope: 'Gespeicherte Prüfungen für Profil und Netzwerk des aktuellen Exports. Latenz nur für erfolgreiche Prüfungen.',
      empty: 'Keine vergleichbaren Prüfungen in diesem Zeitraum.', error: 'Prüfverlauf konnte nicht geladen werden.',
      limited: 'Unvollständiger Verlauf. Beim Lesen der neuesten Einträge wurde das Datenlimit erreicht.',
      timeout: 'Zeitüberschreitung', connection: 'Verbindung', other: 'Sonstige'
    },
    es: {
      title: 'Evolución de la calidad de las pruebas', period: 'Periodo', unique: 'Direcciones únicas',
      scope: 'Pruebas guardadas para el perfil y la red de la exportación actual. Solo se mide la latencia de las pruebas exitosas.',
      empty: 'No hay pruebas comparables en este periodo.', error: 'No se pudo cargar el historial.',
      limited: 'Historial parcial. Se alcanzó el límite de datos al leer los registros más recientes.',
      timeout: 'Tiempo agotado', connection: 'Conexión', other: 'Otros'
    },
    fr: {
      title: 'Évolution de la qualité des tests', period: 'Période', unique: 'Adresses uniques',
      scope: 'Tests enregistrés pour le profil et le réseau de l’export actuel. Latence des tests réussis uniquement.',
      empty: 'Aucun test comparable sur cette période.', error: 'Impossible de charger l’historique des tests.',
      limited: 'Historique partiel. La limite de données a été atteinte lors de la lecture des dernières entrées.',
      timeout: 'Délai dépassé', connection: 'Connexion', other: 'Autres'
    },
    pt: {
      title: 'Evolução da qualidade dos testes', period: 'Período', unique: 'Endereços únicos',
      scope: 'Testes salvos para o perfil e a rede da exportação atual. Latência apenas dos testes bem-sucedidos.',
      empty: 'Nenhum teste comparável neste período.', error: 'Não foi possível carregar o histórico.',
      limited: 'Histórico parcial. O limite de dados foi atingido ao ler os registros mais recentes.',
      timeout: 'Tempo esgotado', connection: 'Conexão', other: 'Outros'
    },
    it: {
      title: 'Andamento della qualità dei test', period: 'Periodo', unique: 'Indirizzi univoci',
      scope: 'Test salvati per il profilo e la rete dell’esportazione corrente. Latenza solo per i test riusciti.',
      empty: 'Nessun test comparabile in questo periodo.', error: 'Impossibile caricare la cronologia.',
      limited: 'Cronologia parziale. Limite di dati raggiunto durante la lettura delle voci più recenti.',
      timeout: 'Timeout', connection: 'Connessione', other: 'Altro'
    },
    pl: {
      title: 'Jakość testów w czasie', period: 'Okres', unique: 'Unikalne adresy',
      scope: 'Zapisane testy dla profilu i sieci bieżącego eksportu. Opóźnienie tylko dla udanych testów.',
      empty: 'Brak porównywalnych testów w tym okresie.', error: 'Nie udało się wczytać historii testów.',
      limited: 'Niepełna historia. Podczas odczytu najnowszych wpisów osiągnięto limit danych.',
      timeout: 'Limit czasu', connection: 'Połączenie', other: 'Inne'
    },
    tr: {
      title: 'Zaman içinde test kalitesi', period: 'Dönem', unique: 'Benzersiz adresler',
      scope: 'Geçerli dışa aktarma profili ve ağı için kayıtlı testler. Gecikme yalnızca başarılı testler içindir.',
      empty: 'Bu dönemde karşılaştırılabilir test yok.', error: 'Test geçmişi yüklenemedi.',
      limited: 'Geçmiş eksik. En yeni kayıtlar okunurken veri sınırına ulaşıldı.',
      timeout: 'Zaman aşımı', connection: 'Bağlantı', other: 'Diğer'
    },
    zh: {
      title: '检查质量趋势', period: '时间范围', unique: '唯一地址数',
      scope: '当前导出配置和网络下保存的检查。仅统计成功检查的延迟。',
      empty: '此期间没有可比较的检查。', error: '无法加载检查历史。',
      limited: '仅读取了部分历史。读取最新记录时已达到数据量上限。',
      timeout: '超时', connection: '连接', other: '其他'
    },
    ja: {
      title: 'チェック品質の推移', period: '期間', unique: '一意のアドレス数',
      scope: '現在のエクスポートのプロファイルとネットワークで保存されたチェック。遅延は成功したチェックのみを集計します。',
      empty: 'この期間に比較できるチェックはありません。', error: 'チェック履歴を読み込めませんでした。',
      limited: '最新の記録の読み込み中にデータ量の上限に達したため、履歴の一部のみを表示しています。',
      timeout: 'タイムアウト', connection: '接続', other: 'その他'
    }
  };

  root.innerHTML = `<details class="advanced-accordion">
    <summary></summary>
    <div class="accordion-content">
      <div class="button-row">
        <label class="tb-mini-field"><span></span><select></select></label>
        <button type="button" class="button light chip"></button>
      </div>
      <p class="hint" role="status"></p>
      <div class="quality-content"></div>
    </div>
  </details>`;
  const panel = root.querySelector('details');
  const period = root.querySelector('select');
  const refresh = root.querySelector('button');
  const status = root.querySelector('[role="status"]');
  const output = root.querySelector('.quality-content');
  const collection = $('result-collection');
  let result = null, loading = false, failed = false, sequence = 0;

  function render() {
    const l = labels[lang] || labels.en;
    refresh.disabled = loading;
    refresh.textContent = t(failed ? 'results.retry' : 'common.refresh');
    status.textContent = failed ? l.error : loading ? '…' : l.scope;
    output.innerHTML = '';
    if (!result) return;

    const {totals, failures, buckets, limited, interval} = result;
    if (limited) status.textContent += ' ' + l.limited;
    if (!totals.checks) {
      status.textContent += ' ' + l.empty;
      return;
    }
    const percent = new Intl.NumberFormat(lang, {style: 'percent', maximumFractionDigits: 1});
    const stamp = new Intl.DateTimeFormat(lang, {day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'});
    const time = at => stamp.format(at * 1000);
    const latency = n => Number.isFinite(n) ? ms(fmt(n)) : '—';
    const ratio = row => row.checks ? percent.format(row.passed / row.checks) : '—';
    const stat = (name, value) => `<div class="rep-stat-col">
      <span class="rep-stat-label">${esc(name)}</span><strong>${esc(value)}</strong></div>`;
    const errors = ['timeout', 'connection', 'http', 'other'].filter(key => failures[key])
      .map(key => esc(l[key] || 'HTTP') + ' ' + esc(fmt(failures[key]))).join(' · ');
    const rows = buckets.slice().reverse().map(row => `<tr>
      <td>${esc(time(row.start))} – ${esc(time(row.start + interval))}</td>
      <td>${row.checks ? `<progress aria-hidden="true" max="${row.checks}" value="${row.passed}"></progress> ` : ''}${esc(ratio(row))}</td>
      <td>${row.checks ? esc(t('details.passedRatio', {passed: fmt(row.passed), total: fmt(row.checks)})) : '—'}</td>
      <td>${esc(fmt(row.failed))}</td><td>${esc(fmt(row.unique))}</td>
      <td>${esc(latency(row.median_ms))}</td><td>${esc(latency(row.p95_ms))}</td>
    </tr>`).join('');
    output.innerHTML = `<div class="reputation-card-grid">
      ${stat(t('details.passedRatio', {passed: fmt(totals.passed), total: fmt(totals.checks)}), ratio(totals))}
      ${stat(l.unique, fmt(totals.unique))}
      ${stat(t('view.failed'), fmt(totals.failed))}
      ${stat(t('col.latency') + ' P50 / P95 (n=' + fmt(totals.latency_count) + ')',
            latency(totals.median_ms) + ' / ' + latency(totals.p95_ms))}
    </div>
    ${errors ? `<p class="hint">${errors}</p>` : ''}
    <div class="table-wrap" tabindex="0"><table class="matrix-table" aria-label="${esc(l.title)}">
      <thead><tr>${[t('col.time'), t('col.success'), t('col.result'),
        t('view.failed'), l.unique, 'P50', 'P95'].map(title => `<th scope="col">${esc(title)}</th>`).join('')}</tr></thead>
      <tbody>${rows}</tbody>
    </table></div>`;
  }

  function translate() {
    const l = labels[lang] || labels.en;
    root.querySelector('summary').textContent = l.title;
    root.querySelector('label span').textContent = l.period;
    const days = period.value || '7';
    period.innerHTML = [1, 7, 30].map(n => {
      const unit = n === 1 ? 'hour' : 'day';
      const text = new Intl.NumberFormat(lang, {style: 'unit', unit, unitDisplay: 'long'}).format(n === 1 ? 24 : n);
      return `<option value="${n}">${esc(text)}</option>`;
    }).join('');
    period.value = days;
    render();
  }

  async function load() {
    if (!panel.open) return;
    const request = ++sequence;
    const query = new URLSearchParams({days: period.value});
    if (collection?.value) query.set('collection', collection.value);
    result = null;
    failed = false;
    loading = true;
    render();
    try {
      const data = await api('/api/quality?' + query);
      if (request === sequence) result = data;
    } catch {
      if (request === sequence) failed = true;
    } finally {
      if (request === sequence) {
        loading = false;
        render();
      }
    }
  }

  panel.addEventListener('toggle', load);
  refresh.addEventListener('click', load);
  period.addEventListener('change', load);
  collection?.addEventListener('change', load);
  document.addEventListener('pwb:language', translate);
  translate();
})();
