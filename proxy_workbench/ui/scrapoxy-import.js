(() => {
  'use strict';
  const anchor = document.getElementById('personal-proxies');
  if (!anchor) return;
  const root = document.createElement('section');
  root.id = 'scrapoxy-import';
  root.className = 'card';
  anchor.after(root);

  const text = key => uiLabel('scrapoxy.' + key);
  const personal = key => uiLabel('personal.' + key);
  const post = body => api('/api/scrapoxy-import', body, {timeoutMs:120000});
  const comparisonLabels = {
    en: ['Scrapoxy entries missing from the file (kept)', 'Matches under other labels (skipped)'],
    ru: ['Записей Scrapoxy нет в файле (сохранятся)', 'Совпадения с другими метками (пропустим)'],
    uk: ['Записів Scrapoxy немає у файлі (залишаться)', 'Збіги з іншими мітками (пропустимо)'],
    de: ['Scrapoxy-Einträge fehlen in der Datei (bleiben erhalten)', 'Treffer mit anderen Labels (übersprungen)'],
    es: ['Registros de Scrapoxy ausentes del archivo (se conservan)', 'Coincidencias con otras etiquetas (se omiten)'],
    fr: ['Entrées Scrapoxy absentes du fichier (conservées)', 'Correspondances avec d’autres libellés (ignorées)'],
    pt: ['Entradas do Scrapoxy ausentes do arquivo (mantidas)', 'Correspondências com outras etiquetas (ignoradas)'],
    it: ['Voci Scrapoxy assenti dal file (conservate)', 'Corrispondenze con altre etichette (ignorate)'],
    pl: ['Wpisy Scrapoxy nieobecne w pliku (zostaną zachowane)', 'Dopasowania z innymi etykietami (pomijane)'],
    tr: ['Dosyada olmayan Scrapoxy kayıtları (korunur)', 'Başka etiketlerle eşleşenler (atlanır)'],
    zh: ['文件中缺少的 Scrapoxy 条目（保留）', '匹配其他标签的条目（跳过）'],
    ja: ['ファイルにない Scrapoxy 項目（保持）', '別のラベルの一致項目（スキップ）']
  };
  function node(tag, name, ...children) {
    const item = document.createElement(tag);
    if (name) item.className = name;
    item.append(...children);
    return item;
  }
  function button(label, fn) {
    const control = node('button', 'button light', label);
    control.type = 'button';
    control.addEventListener('click', fn);
    return control;
  }
  const hint = value => node('p', 'hint', value);
  let current = 0, ticket, expiration, recompare;
  function discard(value) {
    if (value) post({action:'discard', ticket:value}).catch(() => {});
  }
  function cancel() {
    current++;
    clearTimeout(expiration);
    discard(ticket);
    ticket = null;
    recompare = null;
  }
  function reset() {
    cancel();
    root.replaceChildren(node('div', 'card-title', node('h2','',text('title')), button(text('open'), open)));
  }
  function open() {
    cancel();
    const file = node('input'), summary = node('div'), status = hint('');
    file.type = 'file';
    file.accept = '.txt,.list,.csv,.tsv,.json,text/plain,text/csv,text/tab-separated-values,application/json';
    file.autocomplete = 'off';
    status.setAttribute('role','status');
    const preview = button(text('preview'), review);
    preview.disabled = true;
    file.addEventListener('change', () => {
      cancel();
      summary.replaceChildren();
      status.textContent = '';
      preview.disabled = !file.files.length;
    });
    root.replaceChildren(node('div','card-title',node('h2','',text('title')), button(personal('close'), reset)),
      hint(text('help')), hint(text('proxyList')),
      node('label','',node('span','',text('file')),file), preview, status, summary);

    async function review() {
      const selected = file.files[0];
      if (!selected || preview.disabled) return;
      cancel();
      const request = current;
      preview.disabled = true;
      file.value = '';
      summary.replaceChildren();
      status.textContent = personal('working');
      try {
        if (!selected.size || selected.size > 2 * 1024 * 1024) throw new Error();
        const raw = await selected.arrayBuffer();
        if (request !== current) return;
        const contents = new TextDecoder('utf-8', {fatal:true}).decode(raw);
        const plan = await post({action:'preview', text:contents});
        if (request !== current) {
          discard(plan.ticket);
          return;
        }
        status.textContent = '';
        show(plan, request);
      } catch (error) {
        if (request !== current) return;
        status.textContent = error?.code === 'external_sources' ? text('sources')
          : error?.code === 'invalid_proxy_list' ? text('invalidList')
          : error?.code === 'too_many_rows' ? personal('importUpTo1000Lines')
          : text('invalid');
      }
    }

    function show(plan, request) {
      const counter = (label, n) => node('span','imp-counter',label,node('b','',String(n)));
      const count = (key, n) => counter(personal(key), n);
      summary.append(hint(plan.format + ' · ' + text('fields') + ' · ' + plan.columns.join(', ')),
        node('div', 'imp-counters', count('valid', plan.valid), count('withPassword', plan.authenticated),
          count('duplicates', plan.duplicates), count('rejected', plan.rejected)),
        hint(Object.entries(plan.protocols).map(([scheme,n]) => scheme.toUpperCase() + ' × ' + n).join(' · ')));
      if (plan.rejected || !plan.ticket) {
        const issues = node('ul');
        const messages = {invalid_address:'invalidAddress', invalid_credentials:'invalidLoginOrPasswordFormat',
          conflicting_password:'differentPasswordsForOneLogin', unsupported_scheme:'unsupportedProtocol',
          invalid_table:'invalidTable', too_long:'lineTooLong'};
        for (const {line, code} of plan.issues) {
          const message = code === 'key_mismatch' ? text('keyMismatch')
            : code === 'invalid_freeproxy' ? text('invalidRecord')
            : personal(Object.hasOwn(messages, code) ? messages[code] : 'invalidLine');
          issues.append(node('li','',personal('line') + ' ' + line + ' — ' + message));
        }
        summary.append(hint(text('fix')), issues);
        return;
      }
      ticket = plan.ticket;
      expiration = setTimeout(() => {
        if (request !== current) return;
        cancel();
        summary.replaceChildren();
        status.textContent = personal('previewExpiredPasteTheListOr');
      }, 120000);

      const storage = node('select'), approve = node('input');
      storage.autocomplete = approve.autocomplete = 'off';
      storage.append(new Option(personal('chooseStorage'), ''), new Option(personal('thisSessionOnly'), 'session'));
      if (plan.system_available) storage.append(new Option(personal('systemPasswordStore'), 'system'));
      if (plan.file_unlocked) storage.append(new Option(personal('encryptedFile'), 'file'));
      const differences = node('div', 'imp-counters'), conflicts = node('div');
      differences.setAttribute('role', 'status');
      let revision = 0, review;
      approve.type = 'checkbox';
      const save = button(text('import'), async () => {
        if (request !== current || !ticket || !approve.checked || !storage.value || save.disabled) return;
        if (!confirm(text('confirm') + '\n' + storage.selectedOptions[0].textContent + ' · ' +
            uiLabel('provider.new') + ' ' + review.new)) return;
        const receipt = ticket;
        ticket = null;
        clearTimeout(expiration);
        const destination = storage.value;
        file.disabled = save.disabled = approve.disabled = storage.disabled = true;
        status.textContent = personal('working');
        try {
          const result = await post({action:'import', ticket:receipt, storage:destination,
            comparison:review.comparison, confirm:true, include_batch:true});
          document.dispatchEvent(new Event('pwb:personal-change'));
          if (request !== current) return;
          status.textContent = personal('added') + ' ' + result.added + ' ' + personal('skipped') + ' ' + result.skipped;
          summary.replaceChildren(hint(text('next')));
          if (result.added && result.batch) {
            summary.append(button(text('reviewBatch'), () => {
              if (request === current) document.dispatchEvent(new CustomEvent('pwb:scrapoxy-batch', {
                detail:{batch:result.batch}
              }));
            }));
          }
        } catch (error) {
          discard(receipt);
          if (request !== current) return;
          summary.replaceChildren();
          status.textContent = failure(error);
        } finally {
          if (request === current) file.disabled = false;
        }
      });
      function failure(error) {
        return error?.code === 'preview_expired' ? uiLabel('provider.theListChangedOrThePreview')
          : personal('actionFailedCheckTheInputAnd');
      }
      function update() {
        approve.disabled = !review?.new || !review.comparison;
        save.disabled = approve.disabled || !approve.checked;
      }
      function showConflicts(lines, version) {
        const line = node('select');
        line.autocomplete = 'off';
        for (const number of lines) line.append(new Option(String(number), String(number)));
        const locate = button(text('locate'), async () => {
          if (request !== current || version !== revision || !ticket || !review || locate.disabled) return;
          const number = Number(line.value);
          line.disabled = locate.disabled = true;
          status.textContent = personal('working');
          try {
            const item = await api('/api/personal/scrapoxy-selection', {
              ticket, storage:storage.value, comparison:review.comparison, line:number
            }, {timeoutMs:120000});
            if (request !== current || version !== revision || !ticket) return;
            status.textContent = '';
            document.dispatchEvent(new CustomEvent('pwb:scrapoxy-open', {detail:{...item, line:number}}));
          } catch (error) {
            if (request !== current || version !== revision || !ticket) return;
            status.textContent = failure(error);
            if (error?.code === 'preview_expired') {
              review = null;
              approve.checked = false;
              update();
              conflicts.replaceChildren();
            }
          } finally {
            line.disabled = locate.disabled = false;
          }
        });
        conflicts.append(node('label','',node('span','',text('difference')),line), locate);
      }
      async function compare() {
        const version = ++revision;
        review = null;
        approve.checked = false;
        update();
        differences.replaceChildren();
        conflicts.replaceChildren();
        status.textContent = '';
        if (!storage.value) return;
        status.textContent = personal('working');
        try {
          const result = await post({action:'compare', ticket, storage:storage.value, include_lines:true});
          if (request !== current || version !== revision) return;
          const [missing, other] = comparisonLabels[lang] || comparisonLabels.en;
          differences.append(counter(uiLabel('provider.new'), result.new),
            counter(t('batchMarks.unchanged'), result.unchanged),
            count('differentPasswordsForOneLogin', result.changed),
            counter(missing, result.missing), counter(other, result.other));
          status.textContent = '';
          review = result;
          if (result.changed_lines?.length) showConflicts(result.changed_lines, version);
          update();
        } catch (error) {
          if (request === current && version === revision) status.textContent = failure(error);
        }
      }
      storage.addEventListener('change', compare);
      recompare = compare;
      approve.addEventListener('change', update);
      update();
      summary.append(node('label','',node('span','',text('destination')),storage), differences, conflicts, hint(text('existing')),
        hint(personal('sessionEntriesAndPasswordsAreLost')));
      if (!plan.system_available) summary.append(hint(personal('systemPasswordStoreUnavailable')));
      if (!plan.file_unlocked) summary.append(hint(personal('toSaveInAnEncryptedFile')));
      summary.append(node('label','check-label',approve,node('span','',text('own'))), save);
    }
  }

  document.addEventListener('pwb:language', reset);
  document.addEventListener('pwb:personal-change', () => { if (ticket) recompare?.(); });
  document.addEventListener('pwb:vault-change', reset);
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'sources') reset(); });
  window.addEventListener('pagehide', reset);
  reset();
})();
