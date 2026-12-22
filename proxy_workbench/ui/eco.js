(() => {
  'use strict';
  const root = document.getElementById('eco-mode');
  if (!root) return;

  const labels = {
    en: ['Eco mode', 'Suggested limit on this device: {n} parallel checks. Applies to new checks until you quit.'],
    ru: ['Экономный режим', 'На этом устройстве рекомендуем до {n} параллельных проверок. Режим действует для новых проверок до выхода из программы.'],
    uk: ['Економний режим', 'На цьому пристрої радимо до {n} одночасних перевірок. Режим діє для нових перевірок до виходу з програми.'],
    de: ['Energiesparmodus', 'Empfohlen sind bis zu {n} gleichzeitige Prüfungen. Gilt bis zum Beenden für neue Prüfungen.'],
    es: ['Modo de ahorro', 'Se recomiendan hasta {n} comprobaciones simultáneas. Se aplica a las nuevas comprobaciones hasta cerrar la aplicación.'],
    fr: ['Mode économie', 'Limite conseillée sur cet appareil : {n} vérifications simultanées. Ce mode concerne les nouvelles vérifications jusqu’à la fermeture de l’application.'],
    pt: ['Modo econômico', 'Recomendamos até {n} verificações simultâneas. O modo vale para novas verificações até sair do aplicativo.'],
    it: ['Risparmio energetico', 'Consigliamo fino a {n} controlli simultanei. La modalità vale per i nuovi controlli fino alla chiusura del programma.'],
    pl: ['Tryb oszczędny', 'Zalecany limit równoległych testów na tym urządzeniu to {n}. Tryb obejmuje nowe testy do zamknięcia programu.'],
    tr: ['Tasarruf modu', 'Bu cihazda en fazla {n} eşzamanlı kontrol önerilir. Mod, uygulamadan çıkana kadar yeni kontroller için geçerlidir.'],
    zh: ['节能模式', '建议此设备最多同时执行 {n} 项检测。仅对新检测生效，退出程序后失效。'],
    ja: ['省電力モード', 'この端末では同時チェックを {n} 件以下にすることを推奨します。終了するまで新しいチェックに適用されます。']
  };
  const label = document.createElement('label');
  label.className = 'check-label';
  const toggle = document.createElement('input');
  toggle.type = 'checkbox';
  toggle.id = 'eco-enabled';
  toggle.setAttribute('aria-describedby', 'eco-advice');
  const title = document.createElement('span');
  label.append(toggle, title);
  const hint = document.createElement('p');
  hint.id = 'eco-advice';
  hint.className = 'hint';
  hint.setAttribute('role', 'status');
  const retry = document.createElement('button');
  retry.type = 'button';
  retry.className = 'button light chip';
  root.append(label, hint, retry);

  let data, busy = false, failed = false;
  function render() {
    const [name, advice] = labels[lang] || labels.en;
    title.textContent = name;
    retry.textContent = t('results.retry');
    retry.hidden = !failed;
    retry.disabled = busy;
    // Keep the user's choice visible while the server acknowledges it.
    // A failed request restores the last confirmed state in finally.
    if (!busy) toggle.checked = data?.enabled === true;
    toggle.disabled = busy || !data || failed;
    const parts = [];
    if (failed) parts.push(t('error.app'));
    if (data) {
      if (Number.isFinite(data.recommended_workers)) {
        parts.push(advice.replace('{n}', String(data.recommended_workers)));
      }
      if (typeof data.on_battery === 'boolean') parts.push(t(data.on_battery ? 'desk.onBattery' : 'desk.onMains'));
    }
    const current = state.running && state.job?.eco;
    if (current) {
      parts.push(t('phase.scanning'), t('check.workers') + ' ≤ ' + current.workers,
        t('check.rate') + ' ≤ ' + current.rate, t('check.prefilter') + ' ≤ ' + current.prefilter);
    }
    const text = parts.join(' · ');
    if (text !== hint.textContent) hint.textContent = text;
  }

  async function update(payload = {}) {
    if (busy) return;
    busy = true;
    render();
    try {
      data = await api('/api/eco', payload);
      failed = false;
    } catch {
      failed = true;
    } finally {
      busy = false;
      render();
    }
  }

  toggle.addEventListener('change', () => update({enabled: toggle.checked}));
  retry.addEventListener('click', () => update());
  document.addEventListener('pwb:language', render);
  document.addEventListener('pwb:state', render);
  document.addEventListener('pwb:tab', () => { if (currentTab === 'scan') update(); });
  update();
})();
