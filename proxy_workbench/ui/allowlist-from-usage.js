(() => {
  'use strict';
  const root = document.getElementById('group-ports');
  if (!root || document.getElementById('allowlist-from-usage')) return;

  const endpoint = '/api/allowlist-from-usage';
  const text = (ru, en) => lang === 'ru' ? ru : en;
  const panel = document.createElement('details');
  panel.className = 'card advanced-accordion';
  panel.id = 'allowlist-from-usage';
  root.after(panel);
  const visible = () => panel.open && currentTab === 'gateway' && !document.hidden;
  let generation = 0, tick, deadline;

  function node(tag, className = '', ...children) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    element.append(...children);
    return element;
  }
  function button(label, fn) {
    const item = node('button', 'button light compact', label);
    item.type = 'button';
    item.addEventListener('click', fn);
    return item;
  }
  function number(value, min) {
    const input = node('input');
    input.type = 'number';
    input.autocomplete = 'off';
    input.min = String(min);
    input.max = '300';
    input.value = String(value);
    return input;
  }
  function invalidate() {
    ++generation;
    clearTimeout(deadline);
    clearTimeout(tick);
  }

  function render() {
    invalidate();
    const counts = new Map(), selected = new Set();
    let groups = [], samples = 0, skipped = 0, excluded = 0, draft = null;
    const caption = node('summary', '', text('Правила CI по активным соединениям', 'CI rules from active connections'));
    const status = node('p', 'hint');
    status.setAttribute('role', 'status');
    const select = node('select');
    select.autocomplete = 'off';
    const duration = number(30, 3), threshold = number(1, 1);
    const consent = node('input');
    consent.type = 'checkbox';
    consent.autocomplete = 'off';
    const candidates = node('div');
    const details = node('div');
    const preview = node('pre');
    const selectedCount = node('span', 'hint');
    const outline = node('div', 'code-snippet-box', preview);
    const load = button(text('Показать работающие группы', 'List running groups'), list);
    const start = button(text('Начать наблюдение', 'Start observing'), observe);
    const stop = button(text('Завершить раньше', 'Finish early'), finish);
    const clear = button(text('Остановить и очистить', 'Stop and clear'), render);
    const review = button(text('Просмотреть правила', 'Preview rules'), showPreview);
    const save = button(text('Скачать правила', 'Download rules'), download);
    const field = (title, input) => node('label', '', node('span', '', title), input);

    details.hidden = true;
    select.disabled = start.disabled = stop.disabled = true;
    details.append(
      field(text('Минимум снимков с именем', 'Minimum snapshots containing a name'), threshold),
      node('p', 'hint', text('Отметьте нужные имена. Все остальные назначения будут заблокированы.',
                             'Select the names to permit. All other destinations will be blocked.')),
      candidates, node('div', 'button-row', review, selectedCount), outline, save,
      node('p', 'hint', text('Чтобы применить файл, остановите порт группы, откройте «Правила доступа», выберите файл, просмотрите решение и отдельно примените правила. Запустите порт вручную.',
                             'To apply the file, stop the group port, open Access rules, choose the file, preview the decision and apply the rules explicitly. Start the port manually.')));
    panel.replaceChildren(caption,
      node('p', 'hint', text('Выберите отдельный порт только для своего приложения. Наблюдение учитывает все программы на этом порту. Снимки раз в секунду могут пропустить короткие соединения. Частота показывает число снимков с именем.',
                             'Use a dedicated port for your own application. All clients on that port count. One-second samples can miss short connections. Frequency counts snapshots containing each name.')),
      node('div', 'button-row', load, field(text('Группа', 'Group'), select),
        field(text('Длительность, с (3–300)', 'Duration, seconds (3–300)'), duration)),
      node('label', 'check-label', consent,
        text('Разрешаю временно собрать имена назначений этой группы в текущей вкладке.',
             'I allow temporary collection of this group’s destination names in this tab.')),
      node('div', 'button-row', start, stop, clear), status, details);

    function allowStart() {
      start.disabled = !consent.checked || !groups[select.selectedIndex] ||
        !Number.isInteger(duration.valueAsNumber) || !duration.checkValidity() || !stop.disabled;
    }
    function resetDraft() {
      draft = null;
      preview.textContent = '';
      outline.hidden = save.hidden = true;
      review.disabled = !selected.size || selected.size > 256;
      selectedCount.textContent = text('Выбрано ', 'Selected ') + selected.size + ' / 256';
    }
    function discard() {
      counts.clear();
      selected.clear();
      candidates.replaceChildren();
      details.hidden = true;
      samples = skipped = excluded = 0;
      resetDraft();
    }
    function updateSummary() {
      status.textContent = text('Снимков ', 'Snapshots ') + samples +
        text(' · имён ', ' · names ') + counts.size +
        text(' · пропущено записей ', ' · omitted records ') + skipped +
        text(' · исключено имён ', ' · names removed ') + excluded;
    }
    async function list() {
      if (!visible() || load.disabled) return;
      invalidate();
      const seq = generation;
      discard();
      groups = [];
      consent.checked = false;
      select.replaceChildren();
      load.disabled = select.disabled = start.disabled = true;
      status.textContent = t('common.busy');
      try {
        const response = await api('/api/gateway/connections', {action: 'groups'});
        if (seq !== generation || !visible()) return;
        if (!Array.isArray(response?.groups)) throw new Error();
        groups = response.groups.map(({id, binding, port}) => {
          if (!/^[a-f0-9]{16}$/.test(id) || !/^[a-f0-9]{32}$/.test(binding) ||
              !Number.isInteger(port) || port < 1 || port > 65535) throw new Error();
          return {id, binding, port};
        });
        for (const group of groups) select.add(new Option(text('Порт ', 'Port ') + group.port));
        select.disabled = !groups.length;
        status.textContent = groups.length ? '' : text('Нет работающих групп.', 'No groups are running.');
      } catch {
        if (seq === generation) status.textContent = text('Не удалось получить группы.', 'Could not load groups.');
      } finally {
        if (seq === generation) load.disabled = false;
      }
    }
    function observe() {
      const current = groups[select.selectedIndex];
      if (!current || !visible() || start.disabled || !consent.checked) return;
      const seconds = duration.valueAsNumber;
      if (!Number.isInteger(seconds) || seconds < 3 || seconds > 300) return;
      invalidate();
      const seq = generation, until = performance.now() + seconds * 1000;
      discard();
      load.disabled = start.disabled = duration.disabled = select.disabled = true;
      stop.disabled = false;
      status.textContent = text('Наблюдение началось.', 'Observation started.');
      deadline = setTimeout(finish, seconds * 1000);
      async function sample() {
        if (generation !== seq || !visible() || !consent.checked) return;
        if (performance.now() >= until) return finish();
        try {
          const result = await api(endpoint, {action:'sample', group_id:current.id,
            binding:current.binding, confirm:true}, {timeoutMs:4000});
          if (generation !== seq || !visible() || !consent.checked) return;
          if (performance.now() >= until) return finish();
          if (!Array.isArray(result?.hosts) || !Number.isSafeInteger(result.skipped) || result.skipped < 0 ||
              result.hosts.some(host => typeof host !== 'string' || host.length > 253 ||
                !/^[a-z0-9.-]+$/.test(host))) throw new Error();
          for (const host of new Set(result.hosts)) counts.set(host, (counts.get(host) || 0) + 1);
          if (counts.size > 2048) throw new Error();
          ++samples;
          skipped += result.skipped;
          updateSummary();
          tick = setTimeout(sample, 1000);
        } catch {
          if (generation !== seq) return;
          invalidate();
          discard();
          groups = [];
          select.replaceChildren();
          select.disabled = stop.disabled = start.disabled = true;
          consent.checked = load.disabled = duration.disabled = false;
          status.textContent = text('Наблюдение прервано. Обновите список групп и начните заново.',
                                    'Observation interrupted. Refresh the groups and start again.');
        }
      }
      sample();
    }
    function finish() {
      invalidate();
      consent.checked = load.disabled = select.disabled = duration.disabled = false;
      stop.disabled = true;
      allowStart();
      updateSummary();
      if (counts.size) {
        details.hidden = false;
        showNames();
      } else {
        status.textContent += text(' · подходящих имён нет', ' · no eligible names');
      }
    }
    function showNames() {
      selected.clear();
      resetDraft();
      candidates.replaceChildren();
      const min = threshold.valueAsNumber;
      if (!Number.isInteger(min) || !threshold.checkValidity()) return;
      const rows = [...counts].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
      for (const [host, count] of rows) {
        if (count < min) continue;
        const check = node('input');
        check.type = 'checkbox';
        check.autocomplete = 'off';
        check.onchange = () => {
          if (check.checked) selected.add(host);
          else selected.delete(host);
          resetDraft();
        };
        const line = node('div', 'button-row', node('label', 'check-label', check, host + ' · ' + count),
          button(text('Исключить', 'Remove'), () => {
            counts.delete(host);
            selected.delete(host);
            ++excluded;
            line.remove();
            resetDraft();
            updateSummary();
          }));
        candidates.append(line);
      }
    }
    async function showPreview() {
      if (review.disabled || !visible()) return;
      resetDraft();
      const seq = generation;
      const hosts = [...selected].sort();
      review.disabled = true;
      try {
        const result = await api(endpoint, {action:'preview', hosts});
        if (seq !== generation || !visible() || hosts.length !== selected.size ||
            !hosts.every(host => selected.has(host))) return;
        if (result?.policy?.schema !== 1 || !Array.isArray(result.policy.rules) ||
            result.policy.rules.length !== hosts.length ||
            !result.policy.rules.every((rule, i) => rule?.action === 'allow' && rule.match === hosts[i])) {
          throw new Error();
        }
        draft = JSON.stringify({schema:1, rules:hosts.map(match => ({match, action:'allow'}))}, null, 2) + '\n';
        preview.textContent = draft;
        outline.hidden = save.hidden = false;
        updateSummary();
      } catch {
        if (seq === generation) status.textContent = text('Не удалось подготовить правила.', 'Could not prepare rules.');
      } finally {
        if (seq === generation) review.disabled = !selected.size || selected.size > 256;
      }
    }
    async function download() {
      if (!draft || !visible() || save.hidden) return;
      if (!window.confirm(text('Скачать показанные правила? После импорта разрешены только выбранные имена на всех портах. Остальные назначения будут заблокированы.',
                               'Download the reviewed rules? Once imported, only the selected names on all ports will be allowed. Other destinations will be blocked.'))) return;
      const seq = generation;
      try {
        await saveAsFallback(new Blob([draft], {type:'application/json'}), 'workbench-ci-rules.json');
        if (seq === generation) {
          status.textContent = text('Файл подготовлен. Действующие правила не изменены.', 'Download requested. Active rules are unchanged.');
        }
      } catch {
        if (seq === generation) status.textContent = text('Не удалось скачать файл.', 'Could not download file.');
      }
    }
    consent.addEventListener('change', () => {
      if (!consent.checked && !stop.disabled) return render();
      allowStart();
    });
    select.addEventListener('change', () => {
      invalidate();
      discard();
      consent.checked = false;
      status.textContent = '';
      allowStart();
    });
    duration.addEventListener('input', allowStart);
    threshold.addEventListener('input', showNames);
    resetDraft();
  }
  panel.addEventListener('toggle', () => { if (!panel.open) render(); });
  document.addEventListener('pwb:language', render);
  document.addEventListener('pwb:tab', render);
  document.addEventListener('visibilitychange', () => { if (document.hidden) render(); });
  window.addEventListener('pagehide', render);
  render();
})();
