// The dashboard is local and opt-in. Language changes reuse the last response.
(() => {
  'use strict';
  const root = $('quality-dashboard');
  if (!root) return;

  const labels = {
    en: {
      live: 'Auto-refresh', updated: 'Updated', changed: 'New data available',
      report: 'Preview quality report',
      auth: 'Authentication', failures: 'Failure analysis', checks: 'Checks', mismatch: 'Unexpected response', content: 'Response size',
      failureHint: 'One recorded reason per failed check. Percentages use all checks in each period. Expand a reason to see when it occurred.',
      networks: 'Compare networks (ASN)',
      networksHint: 'One latest check per address. The ASN identifies the network at check time, which may differ from the seller.',
      missingAsn: 'Without a recorded ASN',
      needAsn: 'Only new checks with a local ASN database can record the network.',
      sameNetwork: 'Changes count only addresses on the same network in both periods.',
      compare: 'Compare with previous period', lastCheck: 'Last check per address in each period',
      matched: 'Addresses in both periods', recovered: 'Recovered', regressed: 'New failures',
      unmatched: 'No addresses were checked in both periods.', paired: 'Latency uses matching successful measurements only.', points: 'pp',
      title: 'Check quality over time', period: 'Period', unique: 'Unique addresses',
      scope: 'Saved checks for the current export profile and network. Latency uses successful checks only.',
      empty: 'No comparable checks in this period.', error: 'Could not load check history.',
      limited: 'Partial history. The size limit was reached while reading the newest records.',
      timeout: 'Timeout', connection: 'Connection', other: 'Other'
    },
    ru: {
      live: 'Автообновление', updated: 'Обновлено', changed: 'Есть новые данные',
      report: 'Открыть отчёт о качестве',
      auth: 'Аутентификация', failures: 'Разбор сбоев', checks: 'Проверки', mismatch: 'Ответ не совпал', content: 'Размер ответа',
      failureHint: 'Каждый сбой учтён один раз. Доля рассчитана от всех проверок за период. Раскройте причину, чтобы увидеть интервалы со сбоями.',
      networks: 'Сравнить сети (ASN)',
      networksHint: 'Для каждого адреса взята последняя проверка. ASN обозначает сеть на момент проверки. Продавец прокси может отличаться от владельца сети.',
      missingAsn: 'Без записанного ASN',
      needAsn: 'Для записи сети нужна локальная база ASN и новые проверки.',
      sameNetwork: 'Изменения учитывают только адреса из одной и той же сети в обоих периодах.',
      compare: 'Сравнить с предыдущим периодом', lastCheck: 'Последняя проверка каждого адреса за период',
      matched: 'Адреса в обоих периодах', recovered: 'Восстановились', regressed: 'Перестали работать',
      unmatched: 'Нет адресов, проверенных в обоих периодах.', paired: 'Задержка рассчитана по адресам с успешными замерами в обоих периодах.', points: 'п. п.',
      title: 'Динамика качества проверок', period: 'Период', unique: 'Уникальные адреса',
      scope: 'Сохранённые проверки для профиля и сети текущего экспорта. Задержка учитывается только для успешных проверок.',
      empty: 'За этот период нет сопоставимых проверок.', error: 'Не удалось прочитать историю проверок.',
      limited: 'История неполная. При чтении последних записей достигнут лимит объёма данных.',
      timeout: 'Таймаут', connection: 'Соединение', other: 'Прочее'
    },
    uk: {
      live: 'Автооновлення', updated: 'Оновлено', changed: 'Є нові дані',
      report: 'Відкрити звіт про якість',
      auth: 'Автентифікація', failures: 'Аналіз збоїв', checks: 'Перевірки', mismatch: 'Невідповідність відповіді', content: 'Розмір відповіді',
      failureHint: 'Кожен збій враховано один раз. Частку обчислено від усіх перевірок за період. Розгорніть причину, щоб побачити час збоїв.',
      networks: 'Порівняти мережі (ASN)',
      networksHint: 'Для кожної адреси взято останню перевірку. ASN позначає мережу на час перевірки. Продавець може відрізнятися від власника мережі.',
      missingAsn: 'Без записаного ASN',
      needAsn: 'Для запису мережі потрібні локальна база ASN і нові перевірки.',
      sameNetwork: 'Зміни враховують лише адреси з тієї самої мережі в обох періодах.',
      compare: 'Порівняти з попереднім періодом', lastCheck: 'Остання перевірка кожної адреси за період',
      matched: 'Адреси в обох періодах', recovered: 'Відновилися', regressed: 'Перестали працювати',
      unmatched: 'Немає адрес, перевірених в обох періодах.', paired: 'Затримка лише для адрес з успішними вимірюваннями в обох періодах.', points: 'в. п.',
      title: 'Динаміка якості перевірок', period: 'Період', unique: 'Унікальні адреси',
      scope: 'Збережені перевірки для профілю й мережі поточного експорту. Затримка лише для успішних перевірок.',
      empty: 'За цей період немає зіставних перевірок.', error: 'Не вдалося завантажити історію перевірок.',
      limited: 'Історія неповна. Під час читання останніх записів досягнуто обмеження обсягу даних.',
      timeout: 'Тайм-аут', connection: 'З’єднання', other: 'Інше'
    },
    de: {
      live: 'Automatisch aktualisieren', updated: 'Aktualisiert', changed: 'Neue Daten verfügbar',
      report: 'Qualitätsbericht öffnen',
      auth: 'Authentifizierung', failures: 'Fehleranalyse', checks: 'Prüfungen', mismatch: 'Unerwartete Antwort', content: 'Antwortgröße',
      failureHint: 'Ein Grund pro fehlgeschlagener Prüfung. Die Anteile beziehen sich auf alle Prüfungen des Zeitraums. Grund für Zeitangaben aufklappen.',
      networks: 'Netzwerke vergleichen (ASN)',
      networksHint: 'Letzte Prüfung pro Adresse. Die ASN bezeichnet das damalige Netz. Der Anbieter kann abweichen.',
      missingAsn: 'Ohne gespeicherte ASN',
      needAsn: 'Neue Prüfungen können die ASN mit einer lokalen ASN-Datenbank speichern.',
      sameNetwork: 'Änderungen gelten nur für Adressen im selben Netz in beiden Zeiträumen.',
      compare: 'Mit vorherigem Zeitraum vergleichen', lastCheck: 'Letzte Prüfung je Adresse und Zeitraum',
      matched: 'Adressen in beiden Zeiträumen', recovered: 'Wieder erreichbar', regressed: 'Neue Ausfälle',
      unmatched: 'Keine Adresse wurde in beiden Zeiträumen geprüft.', paired: 'Latenz nur für beidseitig erfolgreiche Messungen.', points: 'Prozentpunkte',
      title: 'Prüfqualität im Zeitverlauf', period: 'Zeitraum', unique: 'Eindeutige Adressen',
      scope: 'Gespeicherte Prüfungen für Profil und Netzwerk des aktuellen Exports. Latenz nur für erfolgreiche Prüfungen.',
      empty: 'Keine vergleichbaren Prüfungen in diesem Zeitraum.', error: 'Prüfverlauf konnte nicht geladen werden.',
      limited: 'Unvollständiger Verlauf. Beim Lesen der neuesten Einträge wurde das Datenlimit erreicht.',
      timeout: 'Zeitüberschreitung', connection: 'Verbindung', other: 'Sonstige'
    },
    es: {
      live: 'Actualización automática', updated: 'Actualizado', changed: 'Hay datos nuevos',
      report: 'Ver informe de calidad',
      auth: 'Autenticación', failures: 'Análisis de fallos', checks: 'Pruebas', mismatch: 'Respuesta inesperada', content: 'Tamaño de respuesta',
      failureHint: 'Un motivo por fallo. Porcentajes sobre todas las pruebas del periodo. Despliega un motivo para ver los intervalos afectados.',
      networks: 'Comparar redes (ASN)',
      networksHint: 'Última prueba por dirección. El ASN identifica la red en ese momento. El vendedor puede ser distinto.',
      missingAsn: 'Sin ASN registrado',
      needAsn: 'Se necesitan nuevas pruebas con una base de datos ASN local.',
      sameNetwork: 'Solo se comparan las direcciones de la misma red en ambos periodos.',
      compare: 'Comparar con el periodo anterior', lastCheck: 'Última prueba por dirección y periodo',
      matched: 'Direcciones en ambos periodos', recovered: 'Recuperadas', regressed: 'Nuevos fallos',
      unmatched: 'No se comprobó ninguna dirección en ambos periodos.', paired: 'Latencia de los pares con éxito en ambos periodos.', points: 'p. p.',
      title: 'Evolución de la calidad de las pruebas', period: 'Periodo', unique: 'Direcciones únicas',
      scope: 'Pruebas guardadas para el perfil y la red de la exportación actual. Solo se mide la latencia de las pruebas exitosas.',
      empty: 'No hay pruebas comparables en este periodo.', error: 'No se pudo cargar el historial.',
      limited: 'Historial parcial. Se alcanzó el límite de datos al leer los registros más recientes.',
      timeout: 'Tiempo agotado', connection: 'Conexión', other: 'Otros'
    },
    fr: {
      live: 'Actualisation automatique', updated: 'Mis à jour', changed: 'Nouvelles données disponibles',
      report: 'Aperçu du rapport qualité',
      auth: 'Authentification', failures: 'Analyse des échecs', checks: 'Tests', mismatch: 'Réponse inattendue', content: 'Taille de la réponse',
      failureHint: 'Une cause par échec. Les taux portent sur tous les tests de la période. Dépliez une cause pour voir les intervalles concernés.',
      networks: 'Comparer les réseaux (ASN)',
      networksHint: 'Dernier test par adresse. L’ASN indique le réseau lors du test. Le vendeur peut être différent.',
      missingAsn: 'Sans ASN enregistré',
      needAsn: 'Il faut une base ASN locale et de nouveaux tests pour enregistrer le réseau.',
      sameNetwork: 'Les changements concernent les adresses du même réseau aux deux périodes.',
      compare: 'Comparer avec la période précédente', lastCheck: 'Dernier test par adresse et par période',
      matched: 'Adresses dans les deux périodes', recovered: 'Rétablies', regressed: 'Nouveaux échecs',
      unmatched: 'Aucune adresse testée sur les deux périodes.', paired: 'Latence des mesures réussies sur les deux périodes uniquement.', points: 'points',
      title: 'Évolution de la qualité des tests', period: 'Période', unique: 'Adresses uniques',
      scope: 'Tests enregistrés pour le profil et le réseau de l’export actuel. Latence des tests réussis uniquement.',
      empty: 'Aucun test comparable sur cette période.', error: 'Impossible de charger l’historique des tests.',
      limited: 'Historique partiel. La limite de données a été atteinte lors de la lecture des dernières entrées.',
      timeout: 'Délai dépassé', connection: 'Connexion', other: 'Autres'
    },
    pt: {
      live: 'Atualização automática', updated: 'Atualizado', changed: 'Há novos dados',
      report: 'Ver relatório de qualidade',
      auth: 'Autenticação', failures: 'Análise de falhas', checks: 'Verificações', mismatch: 'Resposta inesperada', content: 'Tamanho da resposta',
      failureHint: 'Uma causa por falha. Percentagens sobre todas as verificações do período. Expanda uma causa para ver os intervalos afetados.',
      networks: 'Comparar redes (ASN)',
      networksHint: 'Última verificação de cada endereço. O ASN identifica a rede na ocasião. O vendedor pode ser outro.',
      missingAsn: 'Sem ASN registrado',
      needAsn: 'Novas verificações precisam de uma base ASN local para registrar a rede.',
      sameNetwork: 'As mudanças consideram apenas os endereços na mesma rede nos dois períodos.',
      compare: 'Comparar com o período anterior', lastCheck: 'Última verificação por endereço em cada período',
      matched: 'Endereços em ambos os períodos', recovered: 'Recuperados', regressed: 'Novas falhas',
      unmatched: 'Nenhum endereço verificado nos dois períodos.', paired: 'Latência apenas das medições bem-sucedidas nos dois períodos.', points: 'p.p.',
      title: 'Evolução da qualidade dos testes', period: 'Período', unique: 'Endereços únicos',
      scope: 'Testes salvos para o perfil e a rede da exportação atual. Latência apenas dos testes bem-sucedidos.',
      empty: 'Nenhum teste comparável neste período.', error: 'Não foi possível carregar o histórico.',
      limited: 'Histórico parcial. O limite de dados foi atingido ao ler os registros mais recentes.',
      timeout: 'Tempo esgotado', connection: 'Conexão', other: 'Outros'
    },
    it: {
      live: 'Aggiornamento automatico', updated: 'Aggiornato', changed: 'Nuovi dati disponibili',
      report: 'Apri rapporto sulla qualità',
      auth: 'Autenticazione', failures: 'Analisi degli errori', checks: 'Verifiche', mismatch: 'Risposta inattesa', content: 'Dimensione della risposta',
      failureHint: 'Una causa per errore. Percentuali su tutte le verifiche del periodo. Espandi una causa per vedere gli intervalli interessati.',
      networks: 'Confronta reti (ASN)',
      networksHint: 'Ultima verifica per indirizzo. L’ASN identifica la rete al momento della verifica. Il venditore può essere diverso.',
      missingAsn: 'Senza ASN registrato',
      needAsn: 'Servono nuove verifiche con un database ASN locale.',
      sameNetwork: 'Le variazioni riguardano solo gli indirizzi nella stessa rete in entrambi i periodi.',
      compare: 'Confronta con il periodo precedente', lastCheck: 'Ultimo test per indirizzo in ciascun periodo',
      matched: 'Indirizzi in entrambi i periodi', recovered: 'Ripristinati', regressed: 'Nuovi errori',
      unmatched: 'Nessun indirizzo verificato in entrambi i periodi.', paired: 'Latenza calcolata sui test riusciti in entrambi i periodi.', points: 'p.p.',
      title: 'Andamento della qualità dei test', period: 'Periodo', unique: 'Indirizzi univoci',
      scope: 'Test salvati per il profilo e la rete dell’esportazione corrente. Latenza solo per i test riusciti.',
      empty: 'Nessun test comparabile in questo periodo.', error: 'Impossibile caricare la cronologia.',
      limited: 'Cronologia parziale. Limite di dati raggiunto durante la lettura delle voci più recenti.',
      timeout: 'Timeout', connection: 'Connessione', other: 'Altro'
    },
    pl: {
      live: 'Odświeżaj automatycznie', updated: 'Zaktualizowano', changed: 'Dostępne nowe dane',
      report: 'Podgląd raportu jakości',
      auth: 'Uwierzytelnianie', failures: 'Analiza błędów', checks: 'Testy', mismatch: 'Nieoczekiwana odpowiedź', content: 'Rozmiar odpowiedzi',
      failureHint: 'Jedna przyczyna na nieudany test. Procenty dotyczą wszystkich testów w okresie. Rozwiń przyczynę, aby zobaczyć przedziały czasowe.',
      networks: 'Porównaj sieci (ASN)',
      networksHint: 'Ostatni test każdego adresu. ASN wskazuje sieć w chwili testu. Sprzedawca może być inny.',
      missingAsn: 'Bez zapisanego ASN',
      needAsn: 'Rejestrowanie sieci wymaga lokalnej bazy ASN i nowych testów.',
      sameNetwork: 'Zmiany dotyczą tylko adresów w tej samej sieci w obu okresach.',
      compare: 'Porównaj z poprzednim okresem', lastCheck: 'Ostatni test każdego adresu w danym okresie',
      matched: 'Adresy w obu okresach', recovered: 'Odzyskały sprawność', regressed: 'Nowe awarie',
      unmatched: 'Brak adresów sprawdzonych w obu okresach.', paired: 'Opóźnienie tylko dla udanych pomiarów w obu okresach.', points: 'p.p.',
      title: 'Jakość testów w czasie', period: 'Okres', unique: 'Unikalne adresy',
      scope: 'Zapisane testy dla profilu i sieci bieżącego eksportu. Opóźnienie tylko dla udanych testów.',
      empty: 'Brak porównywalnych testów w tym okresie.', error: 'Nie udało się wczytać historii testów.',
      limited: 'Niepełna historia. Podczas odczytu najnowszych wpisów osiągnięto limit danych.',
      timeout: 'Limit czasu', connection: 'Połączenie', other: 'Inne'
    },
    tr: {
      live: 'Otomatik yenile', updated: 'Güncellendi', changed: 'Yeni veriler var',
      report: 'Kalite raporunu aç',
      auth: 'Kimlik doğrulama', failures: 'Hata analizi', checks: 'Kontroller', mismatch: 'Beklenmeyen yanıt', content: 'Yanıt boyutu',
      failureHint: 'Her başarısız kontrol için bir neden. Oranlar dönemin tüm kontrollerine göredir. Zaman aralıkları için nedeni genişletin.',
      networks: 'Ağları karşılaştır (ASN)',
      networksHint: 'Her adresin son kontrolü. ASN o andaki ağı tanımlar. Satıcı farklı olabilir.',
      missingAsn: 'ASN kaydı yok',
      needAsn: 'Ağı kaydetmek için yerel ASN veritabanı ve yeni kontroller gerekir.',
      sameNetwork: 'Yalnızca iki dönemde de aynı ağda olan adresler karşılaştırılır.',
      compare: 'Önceki dönemle karşılaştır', lastCheck: 'Her dönemde adres başına son kontrol',
      matched: 'İki dönemde de olan adresler', recovered: 'Düzelenler', regressed: 'Yeni hatalar',
      unmatched: 'Her iki dönemde de kontrol edilen adres yok.', paired: 'Gecikme yalnızca iki dönemde de başarılı olan ölçümleri kapsar.', points: 'yüzde puan',
      title: 'Zaman içinde test kalitesi', period: 'Dönem', unique: 'Benzersiz adresler',
      scope: 'Geçerli dışa aktarma profili ve ağı için kayıtlı testler. Gecikme yalnızca başarılı testler içindir.',
      empty: 'Bu dönemde karşılaştırılabilir test yok.', error: 'Test geçmişi yüklenemedi.',
      limited: 'Geçmiş eksik. En yeni kayıtlar okunurken veri sınırına ulaşıldı.',
      timeout: 'Zaman aşımı', connection: 'Bağlantı', other: 'Diğer'
    },
    zh: {
      live: '自动刷新', updated: '更新于', changed: '有新数据',
      report: '预览质量报告',
      auth: '身份验证', failures: '故障分析', checks: '检查次数', mismatch: '响应内容不符', content: '响应大小',
      failureHint: '每次失败仅统计一个原因。百分比以各时段内的所有检查为基数。展开原因即可查看发生故障的时间段。',
      networks: '比较网络 (ASN)',
      networksHint: '每个地址仅采用最近一次检查。ASN 表示检查时的网络，网络运营商可能与销售商不同。',
      missingAsn: '未记录 ASN 的地址',
      needAsn: '需要本地 ASN 数据库和新的检查才能记录网络。',
      sameNetwork: '仅计算两个时段内属于同一网络的地址变化。',
      compare: '与上一时段比较', lastCheck: '每个时段每个地址的最后一次检查',
      matched: '两个时段共有的地址', recovered: '已恢复', regressed: '新增失败',
      unmatched: '两个时段没有共同检查的地址。', paired: '仅计算两个时段均成功测得的延迟。', points: '个百分点',
      title: '检查质量趋势', period: '时间范围', unique: '唯一地址数',
      scope: '当前导出配置和网络下保存的检查。仅统计成功检查的延迟。',
      empty: '此期间没有可比较的检查。', error: '无法加载检查历史。',
      limited: '仅读取了部分历史。读取最新记录时已达到数据量上限。',
      timeout: '超时', connection: '连接', other: '其他'
    },
    ja: {
      live: '自動更新', updated: '更新日時', changed: '新しいデータがあります',
      report: '品質レポートを表示',
      auth: '認証', failures: '失敗の分析', checks: 'チェック数', mismatch: '応答の不一致', content: '応答サイズ',
      failureHint: '失敗ごとに原因を1つ集計。割合は期間内の全チェック数が基準です。原因を開くと発生時間帯を確認できます。',
      networks: 'ネットワーク比較 (ASN)',
      networksHint: '各アドレスの最新チェックを使用します。ASN は測定時のネットワークを示し、販売者と異なる場合があります。',
      missingAsn: 'ASN 記録なし',
      needAsn: 'ネットワークを記録するにはローカル ASN データベースと新しいチェックが必要です。',
      sameNetwork: '両期間で同じネットワークに属するアドレスのみを比較します。',
      compare: '前の期間と比較', lastCheck: '各期間でのアドレスごとの最終チェック',
      matched: '両期間で確認したアドレス', recovered: '復旧', regressed: '新たな失敗',
      unmatched: '両期間で確認されたアドレスはありません。', paired: '遅延は両期間で測定に成功したアドレスのみを集計します。', points: 'ポイント',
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
        <button type="button" id="quality-report-preview" class="button light chip" disabled
                aria-haspopup="dialog" aria-controls="share-report-dialog"></button>
        <button type="button" id="quality-changes-open" class="button light chip"
                aria-haspopup="dialog" aria-controls="quality-changes"></button>
        <label class="check-label"><input type="checkbox" id="quality-compare"><span></span></label>
        <label class="check-label"><input type="checkbox" id="quality-networks"><span id="quality-networks-label"></span></label>
        <label class="check-label"><input type="checkbox" id="quality-live" checked><span id="quality-live-label"></span></label>
      </div>
      <p class="hint" id="quality-stamp"></p>
      <p class="hint" role="status"></p>
      <div class="quality-content"></div>
    </div>
  </details>`;
  const panel = root.querySelector('details');
  const period = root.querySelector('select');
  const refresh = root.querySelector('button');
  const preview = root.querySelector('#quality-report-preview');
  const changes = root.querySelector('#quality-changes-open');
  const compare = root.querySelector('#quality-compare');
  const networks = root.querySelector('#quality-networks');
  const status = root.querySelector('[role="status"]');
  const output = root.querySelector('.quality-content');
  const collection = $('result-collection');
  let result = null, loading = false, failed = false, sequence = 0;

  const advice = {
    en: {
      timeout: 'Compare response times with the configured deadline. Check whether the service was slow during the same interval.',
      dns: 'Verify the service name and check the local DNS resolver.',
      tcp: 'Check the address and port in the original list. A connection failure alone does not identify which side failed.',
      handshake: 'Confirm the protocol in the saved list matches the service configuration.',
      tls: 'Check the system clock and certificate chain. Keep certificate verification enabled.',
      auth: 'Check which service requested authentication. Keep credentials out of support reports.',
      rate_limit: 'Pause requests and respect the service’s retry interval.',
      http3: 'Review the redirect destination and the expected status codes.',
      http4: 'Check the requested path and the expected response codes for your service.',
      http5: 'Compare with service incidents at that time. A server error alone does not prove an address is faulty.',
      assertion: 'Compare the expected text or checksum with a known good response.',
      content: 'Check for truncated responses or a response size above the configured limit.',
      budget: 'Review the job limits and the recorded stop reason.',
      scope: 'Review local exclusions and the configured reputation policy.',
      device_network: 'Check whether the device lost its network connection.',
      other: 'Open the last check details. The saved record does not identify a specific failure.'
    },
    ru: {
      timeout: 'Сопоставьте время ответа с заданным таймаутом. Проверьте, не замедлился ли сам сервис в этом интервале.',
      dns: 'Проверьте имя сервиса и работу локального DNS.',
      tcp: 'Сверьте адрес и порт с исходным списком. По одному сбою соединения нельзя определить, на чьей стороне проблема.',
      handshake: 'Сверьте протокол в списке с настройками сервиса.',
      tls: 'Проверьте системное время и цепочку сертификатов. Оставьте проверку сертификатов включённой.',
      auth: 'Уточните, какой сервис запросил вход. Пароли в отчёт для поддержки не включайте.',
      rate_limit: 'Приостановите запросы и соблюдайте интервал повторной попытки, указанный сервисом.',
      http3: 'Проверьте, куда ведёт перенаправление и какие коды ответа ожидаются.',
      http4: 'Сверьте путь страницы и ожидаемые коды ответа вашего сервиса.',
      http5: 'Проверьте, были ли в это время сбои у сервиса. Ошибка сервера сама по себе не доказывает неисправность адреса.',
      assertion: 'Сравните ожидаемый текст или контрольную сумму с заведомо корректным ответом.',
      content: 'Проверьте, не прерывалась ли передача и помещается ли ответ в заданный лимит.',
      budget: 'Сверьте ограничения задания с сохранённой причиной остановки.',
      scope: 'Проверьте локальные исключения и правила проверки репутации.',
      device_network: 'Проверьте, не прерывалось ли подключение устройства к сети.',
      other: 'Откройте детали последней проверки. В сохранённых данных нет однозначной причины сбоя.'
    },
    uk: {
      timeout: 'Порівняйте час відповіді з таймаутом і перевірте, чи не сповільнився сервіс.',
      dns: 'Перевірте ім’я сервісу та роботу локального DNS.',
      tcp: 'Звірте адресу й порт із початковим списком. Один збій з’єднання не визначає, де проблема.',
      handshake: 'Звірте протокол у списку з налаштуваннями сервісу.',
      tls: 'Перевірте час на пристрої та ланцюжок сертифікатів. Залиште перевірку сертифікатів увімкненою.',
      auth: 'Уточніть, який сервіс запитав вхід. Не додавайте паролі до звіту.',
      rate_limit: 'Призупиніть запити та дотримуйтеся інтервалу повторної спроби, вказаного сервісом.',
      http3: 'Перевірте адресу переспрямування й очікувані коди відповіді.',
      http4: 'Звірте шлях сторінки та очікувані коди відповіді сервісу.',
      http5: 'Звірте час із періодами недоступності сервісу. Помилка сервера не доводить несправність адреси.',
      assertion: 'Звірте очікуваний текст або контрольну суму зі справною відповіддю.',
      content: 'Перевірте, чи не перервано передачу й чи вміщується відповідь у ліміт.',
      budget: 'Звірте обмеження завдання із записаною причиною зупинки.',
      scope: 'Перевірте локальні винятки та правила перевірки репутації.',
      device_network: 'Перевірте, чи не переривалося підключення пристрою до мережі.',
      other: 'Відкрийте деталі останньої перевірки. Збережені дані не вказують на конкретну причину.'
    }
  };

  function renderFailures(l, time, percent) {
    const {failure_reasons: reasons = {}, comparison, totals, buckets, interval} = result;
    const past = comparison?.previous_failures || {};
    const keys = [...new Set([...Object.keys(reasons), ...Object.keys(past)])]
      .filter(key => Object.hasOwn(advice.en, key))
      .sort((a, b) => (reasons[b]?.count || 0) - (reasons[a]?.count || 0)
          || (past[b] || 0) - (past[a] || 0) || a.localeCompare(b));
    if (!keys.length) return '';
    const names = {http3: 'HTTP 3xx', http4: 'HTTP 4xx', http5: 'HTTP 5xx',
      timeout: l.timeout, auth: l.auth, assertion: l.mismatch, content: l.content, other: l.other};
    const helpLang = Object.hasOwn(advice, lang) ? lang : 'en';
    const signed = new Intl.NumberFormat(lang, {maximumFractionDigits: 1, signDisplay: 'exceptZero'});
    const share = (n, count) => count ? percent.format(n / count) : '—';
    const items = keys.map(key => {
      const row = reasons[key];
      const name = names[key] || t('diag.stage.' + key);
      const n = row?.count || 0;
      const prior = past[key] || 0;
      const before = comparison?.previous_checks;
      const change = before && totals.checks && !comparison.limited && !result.limited
        ? signed.format(100 * (n / totals.checks - prior / before)) + ' ' + l.points : '—';
      const trend = comparison
        ? `${share(prior, before)} → ${share(n, totals.checks)} · ${change}`
        : share(n, totals.checks);
      const slots = (row?.buckets || []).map((count, i) => {
        if (!count) return '';
        const slot = buckets[i];
        return `<tr><td>${esc(time(slot.start))} – ${esc(time(slot.start + interval))}</td>
          <td>${fmt(count)} / ${fmt(slot.checks)}</td><td>${esc(share(count, slot.checks))}</td></tr>`;
      }).reverse().join('');
      return `<details class="diag-loss" data-reason="${esc(key)}">
        <summary><strong>${esc(name)}</strong> · ${totals.checks ? fmt(n) : '—'} · ${esc(trend)}</summary>
        <p class="hint">${esc(l.unique)} · ${totals.checks ? fmt(row?.unique || 0) : '—'}${comparison
          ? ' · ' + esc(t('results.compareBefore')) + ' ' + (before ? fmt(prior) + ' / ' + fmt(before) : '—')
          + ' · ' + esc(t('results.compareAfter')) + ' ' + (totals.checks ? fmt(n) + ' / ' + fmt(totals.checks) : '—') : ''}</p>
        <p class="diag-action" lang="${esc(helpLang)}">${esc(advice[helpLang][key])}</p>
        ${slots ? `<div class="table-wrap" tabindex="0" data-scroll="failure-${esc(key)}"><table class="matrix-table" aria-label="${esc(name)}">
          <thead><tr><th scope="col">${esc(t('col.time'))}</th><th scope="col">${esc(t('view.failed'))} / ${esc(l.checks)}</th>
            <th scope="col">%</th></tr></thead><tbody>${slots}</tbody>
        </table></div>` : ''}
      </details>`;
    });
    return `<details class="advanced-accordion" id="quality-failures">
      <summary>${esc(l.failures)}${totals.checks ? ' · ' + fmt(totals.failed) + ' / ' + fmt(totals.checks) : ''}</summary>
      <p class="hint">${esc(l.failureHint)}</p>
      <div class="maint-list">${items.join('')}</div>
    </details>`;
  }

  function renderNetworks(l, ratio, latency) {
    const data = result.networks;
    if (!data) return '';
    const headings = ['ASN', l.unique, t('col.success'), t('view.failed'), 'P50', 'P95'];
    if (result.comparison) headings.push(l.matched, l.recovered, l.regressed);
    const rows = data.rows.map(row => {
      const cells = [fmt(row.unique), ratio(row), fmt(row.failed), latency(row.median_ms), latency(row.p95_ms)];
      if (result.comparison) {
        cells.push(fmt(row.matched), row.matched ? fmt(row.recovered) : '—', row.matched ? fmt(row.regressed) : '—');
      }
      return `<tr><th scope="row">AS${esc(row.asn)}</th>${cells.map(value => `<td>${esc(value)}</td>`).join('')}</tr>`;
    });
    const size = data.rows.length < data.total ? `${fmt(data.rows.length)}/${fmt(data.total)}` : fmt(data.total);
    return `<section aria-label="${esc(l.networks)}">
      <h3>${esc(l.networks)} · ${esc(size)}</h3>
      <p class="hint">${esc(l.networksHint)} ${result.comparison ? esc(l.sameNetwork) : ''}</p>
      ${data.unknown ? `<p class="hint">${esc(l.missingAsn)} · ${fmt(data.unknown)}. ${esc(l.needAsn)}</p>` : ''}
      ${rows.length ? `<div class="table-wrap" tabindex="0" data-scroll="networks"><table class="matrix-table" aria-label="${esc(l.networks)}">
        <thead><tr>${headings.map(label => `<th scope="col">${esc(label)}</th>`).join('')}</tr></thead>
        <tbody>${rows.join('')}</tbody>
      </table></div>` : ''}
    </section>`;
  }

  function renderComparison(l, time, ratio, latency, stat) {
    const c = result.comparison;
    if (!c) return '';
    const {before, after, matched} = c;
    const dates = [c.start, result.start, result.end].map(time);
    const headings = [t('results.compareMetric'), dates[0] + ' – ' + dates[1],
                      dates[1] + ' – ' + dates[2], t('results.compareDelta')];
    const signed = new Intl.NumberFormat(lang, {maximumFractionDigits: 1, signDisplay: 'exceptZero'});
    const metric = (name, old, current, delta) =>
      `<tr><th scope="row">${esc(name)}</th><td>${esc(old)}</td><td>${esc(current)}</td><td>${esc(delta)}</td></tr>`;
    const rows = [metric(l.unique, fmt(c.previous_unique), fmt(c.current_unique),
                         c.previous_unique && c.current_unique ? signed.format(c.current_unique - c.previous_unique) : '—')];
    if (matched) {
      const diff = after.passed - before.passed;
      rows.push(metric(t('details.success'), fmt(before.passed), fmt(after.passed), signed.format(diff)));
      rows.push(metric(t('col.success'), ratio(before), ratio(after),
                       signed.format(100 * diff / matched) + ' ' + l.points));
      for (const [key, name] of [['median_ms', 'P50'], ['p95_ms', 'P95']]) {
        const change = before.latency_count ? ms(signed.format(after[key] - before[key])) : '—';
        rows.push(metric(t('col.latency') + ' ' + name, latency(before[key]), latency(after[key]), change));
      }
    }
    return `<section aria-label="${esc(l.compare)}">
      <div class="reputation-card-grid">
        ${stat(l.matched, fmt(matched))}
        ${matched ? stat(l.recovered, fmt(c.recovered)) + stat(l.regressed, fmt(c.regressed)) : ''}
      </div>
      <p class="hint">${esc(matched ? l.lastCheck : l.unmatched)}</p>
      <div class="table-wrap" tabindex="0" data-scroll="comparison"><table class="matrix-table" aria-label="${esc(l.compare)}">
        <thead><tr>${headings.map(label => `<th scope="col">${esc(label)}</th>`).join('')}</tr></thead>
        <tbody>${rows.join('')}</tbody>
      </table></div>
      ${matched ? `<p class="hint">${esc(l.paired)} (n=${fmt(before.latency_count)})</p>` : ''}
    </section>`;
  }

  function render() {
    updateStamp();
    const l = labels[lang] || labels.en;
    preview.textContent = l.report;
    changes.textContent = t('movement.title');
    preview.disabled = loading || failed || typeof previewQualityHistory !== 'function'
      || !(result?.totals.checks || result?.comparison?.previous_checks);
    refresh.disabled = loading;
    refresh.textContent = t(failed ? 'results.retry' : 'common.refresh');
    status.textContent = failed ? l.error : loading ? '…' : l.scope;
    if (!result) {
      output.innerHTML = '';
      return;
    }
    const expanded = new Set(Array.from(output.querySelectorAll?.('details[open]') || [],
      node => node.id || node.dataset.reason));
    const scroll = new Map(Array.from(output.querySelectorAll?.('[data-scroll]') || [],
      node => [node.dataset.scroll, [node.scrollTop, node.scrollLeft]]));
    const focused = document.activeElement?.closest?.('details');
    const focusedKey = focused && output.contains?.(focused) ? focused.id || focused.dataset.reason : null;
    const restore = () => {
      for (const node of output.querySelectorAll?.('details') || []) {
        const key = node.id || node.dataset.reason;
        if (expanded.has(key)) node.open = true;
        if (focusedKey === key) node.querySelector('summary')?.focus({preventScroll: true});
      }
      for (const node of output.querySelectorAll?.('[data-scroll]') || []) {
        const position = scroll.get(node.dataset.scroll);
        if (position) [node.scrollTop, node.scrollLeft] = position;
      }
    };

    const {totals, failures, buckets, limited, interval} = result;
    if (limited || result.comparison?.limited) status.textContent += ' ' + l.limited;
    const percent = new Intl.NumberFormat(lang, {style: 'percent', maximumFractionDigits: 1});
    const stamp = new Intl.DateTimeFormat(lang, {day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'});
    const time = at => stamp.format(at * 1000);
    const latency = n => Number.isFinite(n) ? ms(fmt(n)) : '—';
    const ratio = row => row.checks ? percent.format(row.passed / row.checks) : '—';
    const stat = (name, value) => `<div class="rep-stat-col">
      <span class="rep-stat-label">${esc(name)}</span><strong>${esc(value)}</strong></div>`;
    const comparison = renderComparison(l, time, ratio, latency, stat);
    const breakdown = renderFailures(l, time, percent);
    if (!totals.checks) {
      status.textContent += ' ' + l.empty;
      output.innerHTML = breakdown + comparison;
      restore();
      return;
    }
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
    ${breakdown}
    ${comparison}
    ${renderNetworks(l, ratio, latency)}
    <div class="table-wrap" tabindex="0" data-scroll="history"><table class="matrix-table" aria-label="${esc(l.title)}">
      <thead><tr>${[t('col.time'), t('col.success'), t('col.result'),
        t('view.failed'), l.unique, 'P50', 'P95'].map(title => `<th scope="col">${esc(title)}</th>`).join('')}</tr></thead>
      <tbody>${rows}</tbody>
    </table></div>`;
    restore();
  }

  function translate() {
    const l = labels[lang] || labels.en;
    root.querySelector('summary').textContent = l.title;
    root.querySelector('label span').textContent = l.period;
    root.querySelector('.check-label span').textContent = l.compare;
    root.querySelector('#quality-networks-label').textContent = l.networks;
    root.querySelector('#quality-live-label').textContent = l.live;
    const days = period.value || '7';
    period.innerHTML = [1, 7, 30].map(n => {
      const unit = n === 1 ? 'hour' : 'day';
      const text = new Intl.NumberFormat(lang, {style: 'unit', unit, unitDisplay: 'long'}).format(n === 1 ? 24 : n);
      return `<option value="${n}">${esc(text)}</option>`;
    }).join('');
    period.value = days;
    render();
  }

  // Follow the workbench's existing state notifications. No second poller.
  // An active scan can change every two seconds, while the history read may
  // span many thousands of observations. Coalesce only intermediate updates.
  const live = root.querySelector('#quality-live');
  const stamp = root.querySelector('#quality-stamp');
  const periodQuery = () => {
    const query = new URLSearchParams({days: period.value});
    if (collection?.value) query.set('collection', collection.value);
    if (compare.checked) query.set('compare', 'previous');
    if (networks.checked) query.set('networks', '1');
    return query.toString();
  };
  const publication = () => {
    const report = typeof state === 'undefined' ? null : state?.export;
    return JSON.stringify([report?.generation, report?.generated_at, report?.profile,
      report?.profile_revision, report?.collection_id, report?.network_id, report?.published]);
  };
  const signal = () => {
    if (typeof state === 'undefined') return '';
    const job = state?.job, progress = state?.progress;
    return JSON.stringify([job?.id, job?.finished_at, progress?.generation, progress?.checked,
      progress?.phase, state?.running]);
  };
  let loadedQuery = '', loadedPublication = '', loadedSignal = '';
  let lastRead = 0, pendingTimer = null;

  function updateStamp() {
    const l = labels[lang] || labels.en;
    const date = result?.end;
    const parts = [];
    if (Number.isFinite(date) && date > 0) parts.push(l.updated + ' ' + new Date(date * 1000).toLocaleString(lang));
    if (result && (loadedPublication !== publication() || loadedSignal !== signal())) parts.push(l.changed);
    stamp.textContent = parts.join(' · ');
  }

  function cancelTimer() {
    if (pendingTimer !== null) clearTimeout(pendingTimer);
    pendingTimer = null;
  }

  function follow() {
    cancelTimer();
    if (!panel.open || document.hidden || (typeof currentTab !== 'undefined' && currentTab !== 'results')) return;
    if (periodQuery() !== loadedQuery) return load();
    updateStamp();
    if (!live.checked || loading) return;
    const published = loadedPublication !== publication();
    if (!published && (failed || loadedSignal === signal())) return;
    const scanning = typeof state !== 'undefined' && state?.running && state?.progress?.phase === 'scanning';
    const wait = 15000 - (Date.now() - lastRead);
    if (!published && scanning && wait > 0) {
      pendingTimer = setTimeout(follow, wait);
      return;
    }
    return load(true);
  }

  async function load(automatic = false) {
    cancelTimer();
    if (!panel.open) return;
    const request = ++sequence;
    const query = periodQuery();
    const refreshing = automatic === true && loadedQuery === query && result;
    const samePublication = loadedPublication === publication();
    if (!refreshing) result = null;
    loadedQuery = query;
    loadedPublication = publication();
    loadedSignal = signal();
    lastRead = Date.now();
    failed = false;
    loading = true;
    if (refreshing) {
      refresh.disabled = preview.disabled = true;
      status.textContent = '…';
    } else render();
    try {
      const data = await api('/api/quality?' + query);
      if (request === sequence) result = data;
    } catch {
      if (request === sequence) {
        failed = true;
        if (!samePublication) result = null;
      }
    } finally {
      if (request === sequence) {
        loading = false;
        render();
        follow();
      }
    }
  }

  panel.addEventListener('toggle', load);
  refresh.addEventListener('click', load);
  changes.addEventListener('click', () => openQualityChanges(Number(period.value)));
  preview.addEventListener('click', () => {
    if (preview.disabled || !result) return;
    if (loadedQuery !== periodQuery()) return load();
    previewQualityHistory(result);
  });
  period.addEventListener('change', load);
  compare.addEventListener('change', load);
  networks.addEventListener('change', load);
  collection?.addEventListener('change', load);
  live.addEventListener('change', follow);
  document.addEventListener('pwb:language', translate);
  document.addEventListener('pwb:state', follow);
  document.addEventListener('pwb:tab', follow);
  document.addEventListener('pwb:collection', follow);
  document.addEventListener('visibilitychange', follow);
  translate();
})();
