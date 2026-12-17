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
  const rotationLabels = {
    en: ['Replace password from file', 'Only this password will change. The account will need a new check.',
      'Several saved accounts match one record. Review duplicates in My proxies.'],
    ru: ['Заменить пароль из файла', 'Изменится только этот пароль. Запись нужно будет проверить заново.',
      'Одной записи соответствуют несколько доступов. Сверьте повторы в «Моих прокси».'],
    uk: ['Замінити пароль із файлу', 'Зміниться лише цей пароль. Запис потрібно буде перевірити знову.',
      'Одному запису відповідають кілька доступів. Перегляньте дублікати в «Моїх проксі».'],
    de: ['Passwort aus Datei übernehmen', 'Nur dieses Passwort wird geändert. Das Konto muss erneut geprüft werden.',
      'Mehrere Konten passen zum selben Eintrag. Prüfen Sie die Duplikate unter „Meine Proxys“.'],
    es: ['Reemplazar contraseña desde el archivo', 'Solo cambiará esta contraseña. Habrá que volver a comprobar la cuenta.',
      'Varias cuentas coinciden con un registro. Revisa los duplicados en Mis proxies.'],
    fr: ['Remplacer le mot de passe depuis le fichier', 'Seul ce mot de passe changera. Il faudra revérifier ce compte.',
      'Plusieurs comptes correspondent à une entrée. Vérifiez les doublons dans Mes proxys.'],
    pt: ['Substituir senha pelo arquivo', 'Só esta senha mudará. Será preciso verificar a conta novamente.',
      'Várias contas correspondem a um registro. Confira as duplicatas em Meus proxies.'],
    it: ['Sostituisci password dal file', 'Cambierà solo questa password. Occorrerà verificare di nuovo l’account.',
      'Più account corrispondono a una voce. Controlla i duplicati in I miei proxy.'],
    pl: ['Zastąp hasłem z pliku', 'Zmieni się tylko to hasło. Konto trzeba będzie ponownie sprawdzić.',
      'Do jednego wpisu pasuje kilka kont. Sprawdź duplikaty w sekcji Moje proxy.'],
    tr: ['Parolayı dosyadan değiştir', 'Yalnızca bu parola değişecek. Hesabın yeniden kontrol edilmesi gerekecek.',
      'Bir kayıtla birden fazla hesap eşleşiyor. Proxylerim bölümünde yinelenen hesapları inceleyin.'],
    zh: ['用文件中的密码替换', '仅更改此密码。需重新检查该账户。', '一条记录匹配多个账户。请在“我的代理”中检查重复项。'],
    ja: ['ファイルのパスワードに変更', 'このパスワードのみ変更します。アカウントの再確認が必要です。',
      '1 件のレコードに複数のアカウントが一致します。「マイプロキシ」で重複を確認してください。']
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
      const [replaceLabel, warning, ambiguous] = rotationLabels[lang] || rotationLabels.en;
      const changed = hint(''), existing = hint(text('existing'));
      changed.setAttribute('aria-live', 'polite');
      let revision = 0, review, rotating = false;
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
        const code = error?.code;
        if (code === 'ambiguous_access') return ambiguous;
        if (code === 'busy') return personal('waitForTheCurrentCheckTo');
        if (code === 'disconnect_first') return personal('stopThePrivateGatewayFirst');
        if (code === 'provider_conflict') return personal('disconnectTheProviderBeforeChangingManaged');
        if (code === 'vault_changed') return personal('theFileChangedOnDiskReopen');
        if (code === 'vault_write') return personal('unableToSaveCheckDiskSpace');
        return ['preview_expired','check_selection_changed'].includes(code)
          ? uiLabel('provider.theListChangedOrThePreview') : personal('actionFailedCheckTheInputAnd');
      }
      function update() {
        approve.disabled = !review?.new || !review.comparison;
        save.disabled = approve.disabled || !approve.checked;
      }
      function showConflicts(lines, version) {
        const line = node('select');
        line.autocomplete = 'off';
        line.append(new Option('—', ''));
        for (const number of lines) line.append(new Option(String(number), String(number)));
        const locate = button(text('locate'), async () => {
          if (request !== current || version !== revision || !ticket || !review || locate.disabled) return;
          const number = Number(line.value);
          line.disabled = locate.disabled = replace.disabled = true;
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
            line.disabled = locate.disabled = replace.disabled = false;
          }
        });
        const replace = button(replaceLabel, async () => {
          if (request !== current || version !== revision || !ticket || !review || replace.disabled) return;
          const number = Number(line.value);
          if (!lines.includes(number) || !confirm([replaceLabel, storage.selectedOptions[0].textContent,
              text('difference') + ' ' + number, warning, text('own')].join('\n'))) return;
          const comparison = review.comparison;
          rotating = file.disabled = storage.disabled = true;
          review = null;
          approve.checked = false;
          update();
          conflicts.replaceChildren();
          changed.textContent = '';
          status.textContent = personal('working');
          try {
            await post({action:'rotate', ticket, storage:storage.value, comparison, line:number, confirm:true});
            changed.textContent = personal('line') + ' ' + number + ' · ' + personal('passwordsChanged') + ' 1';
          } catch (error) {
            if (request === current) status.textContent = failure(error);
            return;
          } finally {
            rotating = file.disabled = storage.disabled = false;
          }
          // Refresh an open My proxies list as well as this comparison.
          document.dispatchEvent(new Event('pwb:provider-change'));
        });
        locate.disabled = replace.disabled = true;
        line.addEventListener('change', () => { locate.disabled = replace.disabled = !line.value; });
        conflicts.append(node('label','',node('span','',text('difference')),line), locate, replace);
      }
      async function compare() {
        if (rotating) return;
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
          existing.hidden = !!result.changed_lines?.length;
          if (result.changed_lines?.length) showConflicts(result.changed_lines, version);
          update();
        } catch (error) {
          if (request === current && version === revision) status.textContent = failure(error);
        }
      }
      storage.addEventListener('change', () => {
        changed.textContent = '';
        compare();
      });
      recompare = compare;
      approve.addEventListener('change', update);
      update();
      summary.append(node('label','',node('span','',text('destination')),storage), differences, changed, conflicts, existing,
        hint(personal('sessionEntriesAndPasswordsAreLost')));
      if (!plan.system_available) summary.append(hint(personal('systemPasswordStoreUnavailable')));
      if (!plan.file_unlocked) summary.append(hint(personal('toSaveInAnEncryptedFile')));
      summary.append(node('label','check-label',approve,node('span','',text('own'))), save);
    }
  }

  document.addEventListener('pwb:language', reset);
  for (const name of ['pwb:personal-change', 'pwb:provider-change']) {
    document.addEventListener(name, () => { if (ticket) recompare?.(); });
  }
  document.addEventListener('pwb:vault-change', reset);
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'sources') reset(); });
  window.addEventListener('pagehide', reset);
  reset();
})();
