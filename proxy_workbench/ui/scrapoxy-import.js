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
  const batchLabels = {
    en: ['Replace selected passwords from file', 'The selected accounts will need a new check.'],
    ru: ['Заменить выбранные пароли из файла', 'Выбранные записи нужно будет проверить заново.'],
    uk: ['Замінити вибрані паролі з файлу', 'Вибрані записи потрібно буде перевірити знову.'],
    de: ['Ausgewählte Passwörter aus Datei übernehmen', 'Die ausgewählten Konten müssen erneut geprüft werden.'],
    es: ['Reemplazar las contraseñas seleccionadas desde el archivo', 'Habrá que volver a comprobar las cuentas seleccionadas.'],
    fr: ['Remplacer les mots de passe sélectionnés depuis le fichier', 'Il faudra revérifier les comptes sélectionnés.'],
    pt: ['Substituir as senhas selecionadas pelo arquivo', 'Será preciso verificar novamente as contas selecionadas.'],
    it: ['Sostituisci le password selezionate dal file', 'Gli account selezionati andranno verificati di nuovo.'],
    pl: ['Zastąp wybrane hasła hasłami z pliku', 'Wybrane konta trzeba będzie sprawdzić ponownie.'],
    tr: ['Seçili parolaları dosyadan değiştir', 'Seçili hesapların yeniden kontrol edilmesi gerekecek.'],
    zh: ['用文件中的密码替换所选密码', '需要重新检查所选账户。'],
    ja: ['選択したパスワードをファイルの内容で置換', '選択したアカウントの再確認が必要です。']
  };
  const mergeLabels = {
    en: 'Add new accounts and replace selected passwords',
    ru: 'Добавить новые записи и заменить выбранные пароли',
    uk: 'Додати нові записи й замінити вибрані паролі',
    de: 'Neue Konten hinzufügen und ausgewählte Passwörter ersetzen',
    es: 'Añadir cuentas nuevas y reemplazar las contraseñas seleccionadas',
    fr: 'Ajouter les nouveaux comptes et remplacer les mots de passe sélectionnés',
    pt: 'Adicionar novas contas e substituir as senhas selecionadas',
    it: 'Aggiungi nuovi account e sostituisci le password selezionate',
    pl: 'Dodaj nowe konta i zastąp wybrane hasła',
    tr: 'Yeni hesapları ekle ve seçili parolaları değiştir',
    zh: '添加新账户并替换所选密码',
    ja: '新しいアカウントを追加して選択したパスワードを置換'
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
    file.multiple = true;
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
      button(text('savedOpen'), reopen), hint(text('help')), hint(text('proxyList')), hint(text('twoFiles')),
      node('label','',node('span','',text('file')),file), preview, status, summary);

    async function reopen() {
      if (file.disabled || summary.inert) return;
      cancel();
      const request = current;
      preview.disabled = true;
      file.value = '';
      summary.replaceChildren();
      status.textContent = personal('working');
      file.disabled = true;
      try {
        const plan = await post({action:'open-group'});
        if (request !== current) return;
        status.textContent = '';
        const group = node('div');
        summary.append(group);
        groupControls(request, group, personal('encryptedFile'))(null, plan);
      } catch (error) {
        if (request === current) status.textContent = failure(error);
      } finally {
        file.disabled = false;
      }
    }

    function failure(error) {
      const code = error?.code;
      if (code === 'scrapoxy_empty') return text('savedEmpty');
      if (code === 'scrapoxy_changed') return text('savedChanged');
      if (code === 'vault_unavailable') return text('savedLocked');
      if (['scrapoxy_stale','check_selection_changed','invalid_selection'].includes(code)) return text('groupStale');
      if (code === 'scrapoxy_port_busy') return text('portBusy');
      if (code === 'budget_exhausted') return personal('budgetExceeded');
      if (code === 'blocked') return personal('blocked');
      if (code === 'expired') return personal('expired');
      if (code === 'interval_active') return personal('skipCount');
      if (code === 'invalid_target') return personal('enterAnHttpOrHttpsAddress');
      if (code === 'invalid_denylist') return uiLabel('blocklist.failed');
      if (code === 'check_cooldown') return uiLabel('resumeOwn.cooldown');
      if (code === 'ambiguous_access') return (rotationLabels[lang] || rotationLabels.en)[2];
      if (code === 'busy') return personal('waitForTheCurrentCheckTo');
      if (code === 'disconnect_first') return personal('stopThePrivateGatewayFirst');
      if (code === 'provider_conflict') return personal('disconnectTheProviderBeforeChangingManaged');
      if (code === 'vault_changed') return personal('theFileChangedOnDiskReopen');
      if (code === 'vault_write') return personal('unableToSaveCheckDiskSpace');
      return code === 'preview_expired'
        ? uiLabel('provider.theListChangedOrThePreview') : personal('actionFailedCheckTheInputAnd');
    }

    function groupControls(request, group, store) {
      return function offerGroup(scope, opened) {
        const panel = node('div'), notice = hint('');
        const active = () => current === request && panel.isConnected;
        notice.setAttribute('aria-live','polite');
        const reviewButton = button(text('reviewGroup'), async () => {
          reviewButton.disabled = true;
          notice.textContent = personal('working');
          try {
            const plan = await post({action:'review-group', ...scope});
            if (!active()) return;
            notice.textContent = '';
            reviewButton.hidden = true;
            showGroup(plan);
          } catch (error) {
            notice.textContent = failure(error);
            reviewButton.disabled = false;
          }
        });
        group.replaceChildren(reviewButton, notice, panel);
        if (opened) {
          reviewButton.hidden = true;
          showGroup(opened);
        }

        function showGroup(plan) {
          const profiles = node('select'), url = node('input'), details = hint(''), report = node('div');
          const lines = personal('line') + ' ' + plan.lines.join(', ');
          const problem = error => opened && error?.code === 'scrapoxy_stale'
            ? text('savedExpired') : failure(error);
          if (plan.slot) {
            const forget = !!opened;
            if (plan.restore) {
              const {port, profiles, rotated, proof} = plan.restore;
              const details = [text('restoreChanged') + ' ' + rotated.join(', '), '127.0.0.1:' + port,
                ...profiles.map(p => 'workbench-' + p.line + ' · ' + p.country + ' · ' +
                  text('restoreSource') + ' ' + p.source), text('restoreHelp')];
              const restore = button(text('restoreClients'), async () => {
                if (!active() || file.disabled || !confirm([restore.textContent, store, lines,
                    ...details, text('own')].join('\n'))) return;
                summary.inert = file.disabled = true;
                try {
                  await post({action:'restore-clients', batch:plan.batch, slot:plan.slot,
                    approval:plan.approval, proof, confirm:true});
                  if (!active()) return;
                  ticket = null;
                } catch (error) {
                  if (active()) notice.textContent = problem(error);
                  return;
                } finally {
                  summary.inert = file.disabled = false;
                }
                await reopen();
              });
              panel.append(...details.map(hint), restore);
            }
            const change = button(text(forget ? 'savedForget' : 'savedSave'), async () => {
              if (!active() || file.disabled || !confirm([change.textContent, store, lines,
                  text(forget ? 'savedForgetConfirm' : 'savedHelp')].join('\n'))) return;
              summary.inert = file.disabled = true;
              try {
                await post({slot:plan.slot, confirm:true, ...(forget ? {action:'forget-group'} :
                  {action:'save-group', batch:plan.batch, approval:plan.approval})});
                if (!active()) return;
                if (forget) {
                  summary.replaceChildren();
                  status.textContent = text('savedForgotten');
                } else {
                  change.remove();
                  notice.textContent = text('savedDone');
                }
              } catch (error) {
                if (active()) notice.textContent = problem(error);
              } finally {
                summary.inert = file.disabled = false;
              }
            });
            if (!forget) panel.append(hint(text('savedHelp')));
            panel.append(change);
            if (plan.changed) {
              notice.textContent = text('savedChanged');
              panel.append(hint(store + ' · ' + lines), hint(text('restoreHint')));
              return;
            }
          }
          const label = (title, control) => node('label','',node('span','',title),control);
          url.type = 'url';
          url.required = true;
          url.maxLength = 2048;
          url.placeholder = 'https://example.org/';
          profiles.autocomplete = url.autocomplete = 'off';
          profiles.append(new Option('—', ''));
          for (const p of plan.profiles) {
            profiles.append(new Option(p.name + ' · ' + personal(p.storage === 'file' ?
              'encryptedFile' : 'thisSessionOnly'), p.token));
          }
          const chosen = () => plan.profiles.find(p => p.token === profiles.value);
          let clientCheck;
          function describe() {
            const spec = chosen()?.spec;
            if (clientCheck) clientCheck.disabled = spec?.exit_lookup !== true || profiles.disabled;
            url.disabled = !!spec;
            details.textContent = !spec ? '' : [spec.target, spec.expected_status && 'HTTP ' + spec.expected_status,
              spec.contains, spec.interval_min && personal('targetMinInterval') + ' ' + spec.interval_min,
              spec.exit_lookup && personal('exitCountry'), spec.reference && 'SHA-256 ' + spec.reference.sha256,
              spec.reference_pair?.text, spec.reference_pair?.js,
              spec.ipv6_pin && personal('pinConfirm') + ' ' + spec.ipv6_pin.address].filter(Boolean).join(' · ');
          }
          profiles.addEventListener('change', describe);
          let run, generation = 0;
          const start = button(text('groupStart'), () => launchCheck());
          async function launchCheck(saved) {
            if (!active() || start.disabled || profiles.disabled) return;
            const p = chosen();
            if (saved && (p?.spec.exit_lookup !== true || saved !== plan.clients || !plan.slot)) return;
            if (!p && !url.reportValidity()) return;
            if (!p) {
              const target = new URL(url.value);
              if (!['http:','https:'].includes(target.protocol) || target.username || target.password || target.hash) {
                notice.textContent = personal('enterAnHttpOrHttpsAddress');
                return;
              }
            }
            const scope = saved ? [text('recheckClients'), store, '127.0.0.1:' + saved.port,
              ...saved.profiles.map(row => 'workbench-' + row.line + ' · ' + personal('line') + ' ' +
                row.line + ' · ' + row.country), text('recheckClientsHelp')] :
              [text('groupStart'), store, t('results.selectedCount', {count:plan.lines.length}), lines];
            if (!confirm([...scope, ...(p ? [profiles.selectedOptions[0].text, details.textContent] : [url.value]),
                text('own')].join('\n'))) return;
            start.disabled = profiles.disabled = url.disabled = file.disabled = true;
            summary.inert = true;
            notice.textContent = personal('working');
            try {
              const result = await post({action:'check-group', batch:plan.batch, approval:plan.approval,
                confirm:true, ...(saved ? {resume:plan.slot} : {}),
                ...(p ? {profile:p.token} : {target:url.value})});
              if (!active()) return;
              clearTimeout(expiration);
              ticket = recompare = null;
              summary.replaceChildren(group);
              status.textContent = '';
              plan.approval = result.approval;
              run = result.run;
              gateway.replaceChildren();
              report.replaceChildren();
              stop.hidden = false;
              stop.focus();
              poll(++generation);
            } catch (error) {
              if (active()) {
                notice.textContent = problem(error);
                report.replaceChildren();
                release();
              }
            } finally {
              summary.inert = false;
            }
          }
          function release() {
            stop.hidden = true;
            file.disabled = profiles.disabled = start.disabled = false;
            describe();
          }
          const stop = button(personal('stopCheck'), () => poll(++generation, true));
          stop.hidden = true;
          const states = {passed:'working3', expired:'expired', skipped:'skipCount', blocked:'blocked',
            auth_failed:'wrongLoginOrPassword', auth_required:'loginRequired', dns_error:'domainNotResolved',
            timeout:'timedOut', unavailable:'unavailable', network_down:'networkDown',
            target_unavailable:'targetUnavailable', vault_locked:'passwordStoreLocked',
            geo_unavailable:'localCountryDatabaseUnavailableExitCountry'};
          const state = code => code === 'pending' ? text('groupPending') : code === 'network_uncertain' ?
            uiLabel('resumeOwn.uncertain') : personal(Object.hasOwn(states,code) ? states[code] : 'checkFailed');
          async function poll(version, stopping = false) {
            if (!active() || generation !== version) return;
            if (stopping) stop.disabled = true;
            try {
              const data = await post({action:stopping ? 'stop-group' : 'group-progress', batch:plan.batch, run});
              if (!active() || generation !== version) return;
              notice.textContent = [text('groupResults'), data.checked + ' / ' + data.rows.length,
                personal('working2') + ' ' + data.passed, personal('errors') + ' ' + (data.checked - data.passed),
                personal('skipped2') + ' ' + data.skipped, data.error && state(data.error),
                data.running ? personal('working') : data.stopped && text('groupStopped'),
                !data.running && data.expired && text(opened ? 'savedExpired' : 'groupStale')].filter(Boolean).join(' · ');
              const rows = node('ul');
              for (const row of data.rows) {
                const item = node('li','',[personal('line') + ' ' + row.line, state(row.status),
                  row.country, Number.isFinite(row.latency_ms) && row.latency_ms + ' ms'].filter(Boolean).join(' · '));
                rows.append(item);
              }
              report.replaceChildren(rows);
              if (data.running) setTimeout(() => poll(version), 600);
              else {
                document.dispatchEvent(new Event('pwb:personal-change'));
                if (!data.expired && (plan.clients || data.rows.some(row => row.country))) await refreshPorts();
                else if (!data.expired) ports([]);
                release();
                start.disabled = data.expired;
              }
            } catch (error) {
              if (!active() || generation !== version) return;
              notice.textContent = problem(error);
              release();
            } finally {
              if (generation === version) stop.disabled = false;
            }
          }
          panel.append(hint(text(opened ? 'savedScope' : 'groupScope')), hint(store + ' · ' + lines),
            hint(personal('useOnlyTrustedProxiesTheOperator')));
          if (plan.expired.length) panel.append(hint(personal('expired') + ' · ' + plan.expired.join(', ')));
          if (plan.profiles.length) panel.append(label(text('groupProfile'),profiles), details);
          const gateway = node('div'), port = node('input');
          port.type = 'number';
          port.min = '1024';
          port.max = '65535';
          port.required = true;
          port.autocomplete = 'off';
          let lastLine;
          async function refreshPorts() {
            const review = await post({action:'review-group', batch:plan.batch});
            if (!active()) return;
            plan.approval = review.approval;
            plan.slot = review.slot;
            plan.resume_blocked = review.resume_blocked;
            plan.clients = review.clients;
            ports(review.exits, review.no_login_exits);
          }
          function ports(exits, noLogin = []) {
            clientCheck = null;
            const members = opened ? exits.concat(noLogin).sort((a, b) => a.line - b.line) : exits;
            const unprotected = new Set(noLogin.map(e => e.line));
            const name = e => personal('line') + ' ' + e.line + ' · ' + e.country +
              (unprotected.has(e.line) ? ' · ' + text('noLogin') : '');
            gateway.replaceChildren(hint(text(noLogin.length ? 'mixedHelp' : 'portCheck')));
            const consent = node('input');
            consent.type = 'checkbox';
            consent.autocomplete = 'off';
            const allow = node('label', 'check-label', consent, node('span','',text('confirmNoLogin')));
            const needsConsent = entries => entries.some(e => e && unprotected.has(e.line));
            let resume, savedReady = [];
            const assignment = e => 'workbench-' + e.line + ' · ' + name(e);
            if (plan.clients) {
              const saved = plan.clients;
              const ready = savedReady = saved.profiles.map(p => members.find(e => e.line === p.line && e.country === p.country));
              resume = button(text('resumeClients'), () => {
                if (!resume.disabled) startPort(ready, saved.port, {resume:plan.slot});
              });
              resume.disabled = true;
              gateway.append(hint(text('resumeHelp')), node('code','','127.0.0.1:' + saved.port));
              saved.profiles.forEach((p, i) => gateway.append(hint(assignment(p) +
                (ready[i] ? '' : ' · ' + text('resumeBlocked')))));
              clientCheck = button(text('recheckClients'), () => launchCheck(saved));
              if (plan.resume_blocked) gateway.append(hint(text('restoreBlocked')));
              gateway.append(resume, hint(text('recheckClientsHelp')), clientCheck);
              describe();
            }
            if (!exits.length && members.length < 2) return;
            const account = node('select');
            account.autocomplete = 'off';
            for (const exit of exits) {
              account.append(new Option(name(exit), exit.line));
            }
            if (exits.some(exit => exit.line === lastLine)) account.value = String(lastLine);
            const multi = node('input'), checks = node('div'), single = node('div');
            multi.type = 'checkbox';
            multi.autocomplete = 'off';
            single.append(hint(text('portHelp')), label(text('portAccount'),account));
            const boxes = [], remember = node('input');
            remember.type = 'checkbox';
            remember.autocomplete = 'off';
            const chosen = () => members.filter((_, i) => boxes[i]?.checked);
            if (opened && members.length > 1) {
              if (!exits.length) multi.checked = true;
              else gateway.append(node('label','check-label',multi,node('span','',text('multi'))));
              checks.append(hint(text('multiHelp')));
              for (const member of members) {
                const box = node('input');
                box.type = 'checkbox';
                box.autocomplete = 'off';
                boxes.push(box);
                checks.append(node('label','check-label',box,node('span','',name(member))));
              }
              checks.append(node('label','check-label',remember,node('span','',text('saveClients'))),
                hint(text('saveClientsHelp')));
            }
            function updateSelection() {
              const selected = chosen(), count = selected.length;
              const needs = multi.checked && needsConsent(selected);
              const savedNeeds = needsConsent(savedReady);
              allow.hidden = !needs && !savedNeeds;
              if (resume) resume.disabled = !!plan.resume_blocked || !savedReady.every(Boolean) ||
                (savedNeeds && !consent.checked);
              single.hidden = multi.checked;
              checks.hidden = !multi.checked;
              launch.disabled = multi.checked && (count < 2 || count > 8 || (needs && !consent.checked));
              for (const box of boxes) box.disabled = count >= 8 && !box.checked;
            }
            function changed() {
              consent.checked = false;
              updateSelection();
            }
            multi.addEventListener('change', changed);
            checks.addEventListener('change', changed);
            consent.addEventListener('change', updateSelection);
            const launch = button(text('portStart'), () => {
              if (launch.disabled || !port.reportValidity()) return;
              const selected = multi.checked ? chosen() : [exits[account.selectedIndex]];
              startPort(selected, port.valueAsNumber, multi.checked && remember.checked ? {remember:plan.slot} : {});
            });
            updateSelection();
            gateway.append(single, checks);
            if (noLogin.length) gateway.append(allow);
            gateway.append(label(text('portNumber'),port), launch);

            async function startPort(selected, number, mode) {
              if (!active() || summary.inert) return;
              const multiple = selected.length > 1;
              const selection = multiple ? {profiles:selected, ...mode} : selected[0];
              const lines = selected.filter(e => unprotected.has(e.line)).map(e => e.line);
              if (lines.length) {
                if (!multiple || !consent.checked) return;
                selection.confirm_no_login = lines;
              }
              const names = selected.map(name);
              if (!confirm([text(mode.resume ? 'resumeClients' : 'portStart'), store,
                  ...selected.map(multiple ? assignment : name), '127.0.0.1:' + number,
                  text(multiple ? 'multiHelp' : 'portHelp'),
                  ...(lines.length ? [text('noLoginLines') + ' · ' + lines.join(', ')] : []),
                  ...(mode.remember ? [text('saveClientsHelp')] : mode.resume ? [text('resumeHelp')] : []),
                  text('own')].join('\n'))) return;
              summary.inert = file.disabled = true;
              notice.textContent = personal('working');
              try {
                const info = await post({action:'start-group-port', batch:plan.batch, ...selection,
                  port:number, confirm:true});
                document.dispatchEvent(new Event('pwb:private-port-changed'));
                if (!active()) return;
                clearTimeout(expiration);
                ticket = recompare = null;
                summary.replaceChildren(group);
                notice.textContent = mode.remember ? text('clientsSaved') : '';
                lastLine = selection.line;
                start.disabled = true;
                showPort(names, info, selected);
              } catch (error) {
                notice.textContent = problem(error);
              } finally {
                summary.inert = file.disabled = false;
              }
            }
          }
          function showPort(names, info, selected) {
            gateway.replaceChildren(hint(store), node('code','','127.0.0.1:' + info.port));
            const controls = [];
            let refreshTimer, version = 0;
            const canRecheck = plan.profiles.some(p => p.spec.exit_lookup);
            if (info.profiles) gateway.append(hint(text(canRecheck ? 'liveHelp' : 'multiActive')));
            function enableChecks() {
              const enabled = chosen()?.spec.exit_lookup === true && !controls.some(c => c.pending);
              for (const control of controls) control.button.disabled = !enabled;
            }
            async function observe(check) {
              const sequence = ++version;
              clearTimeout(refreshTimer);
              if (!active() || !close.isConnected) return;
              try {
                const data = await post({binding:info.binding, ...(check ?
                  {action:'recheck-group-port', confirm:true, ...check} : {action:'group-port-status'})});
                if (version !== sequence || !active() || !close.isConnected) return;
                const labels = {fresh:'liveFresh', stale:'liveStale', failed:'liveFailed',
                  pending:'livePending', changed:'liveChanged'};
                let delay = Infinity;
                data.rows.forEach((row, i) => {
                  const control = controls[i];
                  if (control.pending && row.state !== 'pending') {
                    document.dispatchEvent(new Event('pwb:personal-change'));
                  }
                  control.pending = row.state === 'pending';
                  control.status.textContent = [text(labels[row.state]), row.country,
                    row.until && new Date(row.until * 1000).toLocaleTimeString()].filter(Boolean).join(' ');
                  if (row.until) delay = Math.min(delay, Math.max(1000, row.until * 1000 - Date.now() + 100));
                  if (control.pending) delay = Math.min(delay, 600);
                });
                enableChecks();
                if (Number.isFinite(delay)) refreshTimer = setTimeout(() => observe(), delay);
              } catch (error) {
                if (version !== sequence || !active() || !close.isConnected) return;
                notice.textContent = failure(error);
                if (check) observe();
                else for (const control of controls) {
                  control.status.textContent = '—';
                  control.button.disabled = true;
                }
              }
            }
            (info.profiles || [info]).forEach((profile, i) => {
              const value = node('code');
              const reveal = button(uiLabel('privatePort.show'), () => {
                value.textContent = profile.password;
                profile.password = '';
                reveal.remove();
                setTimeout(() => { value.textContent = ''; }, 30000);
              });
              const field = node('fieldset','', node('legend','',names[i]),
                hint(text('portUser') + ' · ' + (profile.username || 'workbench')),
                hint(text('portPassword')), reveal, value);
              gateway.append(field);
              if (info.profiles) {
                const result = hint('');
                result.setAttribute('role','status');
                const recheck = button(text('liveCheck'), () => {
                  const p = chosen();
                  if (!p?.spec.exit_lookup || recheck.disabled || !confirm([text('liveCheck'), names[i],
                      profiles.selectedOptions[0].text, details.textContent, text('liveHelp'), text('own')].join('\n'))) return;
                  notice.textContent = '';
                  for (const c of controls) c.button.disabled = true;
                  const {line, country} = selected[i];
                  observe({line, country, profile:p.token});
                });
                recheck.disabled = true;
                controls.push({status:result, button:recheck});
                field.append(result);
                if (canRecheck) field.append(recheck);
              }
            });
            const close = button(personal('stopPrivateGateway'), async () => {
              if (!active() || !confirm(text('portStop'))) return;
              close.disabled = true;
              try {
                await post({action:'stop-group-port', binding:info.binding, confirm:true});
                document.dispatchEvent(new Event('pwb:private-port-changed'));
                if (!active()) return;
                clearTimeout(refreshTimer);
                profiles.removeEventListener('change', enableChecks);
                gateway.replaceChildren();
                notice.textContent = '';
                await refreshPorts();
                start.disabled = false;
              } catch (error) {
                notice.textContent = problem(error);
                close.disabled = false;
              }
            });
            gateway.append(hint(text('portActive')), close);
            if (info.profiles) {
              profiles.addEventListener('change', enableChecks);
              observe();
            }
          }
          panel.append(label(personal('siteToCheck'),url), start, stop, report, gateway);
          ports(plan.exits, plan.no_login_exits);
          start.disabled = plan.expired.length === plan.lines.length;
          (plan.profiles.length ? profiles : url).focus();
        }
      };
    }

    async function review() {
      const selected = [...file.files];
      if (!selected.length || preview.disabled) return;
      cancel();
      const request = current;
      preview.disabled = true;
      file.value = '';
      summary.replaceChildren();
      status.textContent = personal('working');
      try {
        if (selected.length > 2 || selected.some(f => !f.size) ||
            selected.reduce((n, f) => n + f.size, 0) > 2 * 1024 * 1024) {
          status.textContent = text('twoFiles');
          return;
        }
        const raw = await Promise.all(selected.map(f => f.arrayBuffer()));
        if (request !== current) return;
        const [contents, additional] = raw.map(data => new TextDecoder('utf-8', {fatal:true}).decode(data));
        const plan = await post({action:'preview', text:contents, additional});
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
      if (plan.sources) plan.sources.forEach(({format, offset}, i) =>
        summary.append(hint(uiLabel('scrapoxy.fileOffset', {number:i + 1, format, offset}))));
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
      const differences = node('div', 'imp-counters'), conflicts = node('div'), group = node('div');
      differences.setAttribute('role', 'status');
      const [replaceLabel, warning] = rotationLabels[lang] || rotationLabels.en;
      const changed = hint(''), existing = hint(text('existing'));
      changed.setAttribute('aria-live', 'polite');
      let revision = 0, review, rotating = false;
      approve.type = 'checkbox';
      const save = button(text('import'), async () => {
        if (request !== current || !ticket || !approve.checked || !storage.value || save.disabled) return;
        if (!confirm(text('confirm') + '\n' + storage.selectedOptions[0].textContent + ' · ' +
            uiLabel('provider.new') + ' ' + review.new)) return;
        await submit({action:'import', include_batch:true});
      });
      let selectedLines = () => [];
      const mergeLabel = mergeLabels[lang] || mergeLabels.en;
      const merge = button(mergeLabel, async () => {
        if (request !== current || !ticket || !review || !approve.checked || merge.disabled) return;
        const lines = selectedLines();
        if (!lines.length) return;
        const scope = {ticket, storage:storage.value, comparison:review.comparison, lines};
        const version = revision;
        // Freeze both import choices while verifying the exact set for confirmation.
        merge.disabled = save.disabled = true;
        conflicts.inert = true;
        status.textContent = personal('working');
        try {
          const plan = await post({action:'review-merge', ...scope});
          if (request !== current || version !== revision || !ticket || !review) return;
          status.textContent = '';
          if (!approve.checked || scope.storage !== storage.value || scope.comparison !== review.comparison ||
              lines.join() !== selectedLines().join() || lines.join() !== plan.lines.join() ||
              plan.new_lines.length !== review.new) return;
          const [label, warning] = batchLabels[lang] || batchLabels.en;
          if (!confirm([mergeLabel, storage.selectedOptions[0].textContent,
              uiLabel('provider.new') + ' ' + review.new + ' · ' + personal('line') + ' ' + plan.new_lines.join(', '),
              label + ' · ' + personal('line') + ' ' + lines.join(', '), warning, text('own')].join('\n'))) return;
          await submit({action:'merge', ...plan});
        } catch (error) {
          if (request !== current || version !== revision || !ticket) return;
          status.textContent = failure(error);
          review = null;
          approve.checked = false;
          conflicts.replaceChildren();
        } finally {
          conflicts.inert = false;
          if (request === current && ticket) update();
        }
      });
      async function submit(action) {
        group.replaceChildren();
        const receipt = ticket;
        ticket = null;
        clearTimeout(expiration);
        const destination = storage.value;
        file.disabled = merge.disabled = save.disabled = approve.disabled = storage.disabled = true;
        conflicts.replaceChildren();
        status.textContent = personal('working');
        try {
          const result = await post({...action, ticket:receipt, storage:destination,
            comparison:review.comparison, confirm:true});
          document.dispatchEvent(new Event(result.changed ? 'pwb:provider-change' : 'pwb:personal-change'));
          if (request !== current) return;
          status.textContent = personal('added') + ' ' + result.added + ' ' + personal('skipped') + ' ' + result.skipped;
          if (result.changed) status.textContent += ' · ' + personal('passwordsChanged') + ' ' + result.changed;
          summary.replaceChildren(hint(text('next')), group);
          group.replaceChildren();
          if (result.batch) groupControls(request, group, storage.selectedOptions[0].textContent)({batch:result.batch});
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
      }
      function update() {
        approve.disabled = !review?.new || !review.comparison;
        save.disabled = approve.disabled || !approve.checked || conflicts.inert;
        merge.hidden = !review?.new || !review.changed;
        merge.disabled = merge.hidden || save.disabled || !selectedLines().length;
      }
      function offerInventory(version) {
        const scope = {ticket, storage:storage.value, comparison:review.comparison};
        const active = () => current === request && version === revision && ticket === scope.ticket &&
          storage.value === scope.storage && review?.comparison === scope.comparison && panel.isConnected;
        const panel = node('div');
        const showMissing = button(text('reviewMissing'), async () => {
          if (!active() || showMissing.disabled) return;
          showMissing.disabled = true;
          status.textContent = personal('working');
          try {
            const result = await api('/api/personal/scrapoxy-selection', {...scope, inventory:true}, {timeoutMs:120000});
            if (!active()) return;
            status.textContent = '';
            const list = node('ul');
            for (const choice of result.choices) {
              const {action, approval, proxy, note, expires, target} = choice;
              const pause = action === 'pause-missing';
              const label = text(pause ? 'pause' : 'restore');
              const effect = text(pause ? 'pauseEffect' : 'restoreEffect');
              const identity = [proxy, note && personal('note') + ' · ' + note,
                personal('paidUntil') + ' ' + (expires || '—') + ' → ' + (target || '—')].filter(Boolean).join(' · ');
              const apply = button(label, async () => {
                if (!active() || rotating || conflicts.inert) return;
                if (!confirm([label, storage.selectedOptions[0].textContent, identity, effect, text('own')].join('\n'))) return;
                ticket = recompare = null;
                clearTimeout(expiration);
                file.disabled = true;
                summary.replaceChildren();
                status.textContent = personal('working');
                try {
                  await post({...scope, action, approval, confirm:true});
                  document.dispatchEvent(new Event('pwb:provider-change'));
                  if (request === current) status.textContent = text(pause ? 'paused' : 'restored');
                } catch (error) {
                  discard(scope.ticket);
                  if (request === current) status.textContent = failure(error);
                } finally {
                  if (request === current) file.disabled = false;
                }
              });
              list.append(node('li','',node('bdi','',identity),' ',apply));
            }
            panel.replaceChildren(hint(text('missingScope')), list.childElementCount ? list : hint(text('noChanges')),
              button(personal('close'), () => {
                panel.replaceChildren(showMissing);
                showMissing.disabled = false;
              }));
          } catch (error) {
            if (active()) {
              showMissing.disabled = false;
              status.textContent = failure(error);
            }
          }
        });
        panel.append(showMissing);
        conflicts.append(panel);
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
          await rotate({action:'rotate', line:number}, [number]);
        });
        async function rotate(payload, numbers) {
          const comparison = review.comparison;
          rotating = file.disabled = storage.disabled = true;
          group.replaceChildren();
          review = null;
          approve.checked = false;
          update();
          conflicts.replaceChildren();
          changed.textContent = '';
          status.textContent = personal('working');
          try {
            const result = await post({...payload, ticket, storage:storage.value, comparison, confirm:true});
            changed.textContent = personal('line') + ' ' + numbers.join(', ') + ' · ' +
              personal('passwordsChanged') + ' ' + result.changed;
          } catch (error) {
            if (request === current) status.textContent = failure(error);
            return;
          } finally {
            rotating = file.disabled = storage.disabled = false;
          }
          // Refresh an open My proxies list as well as this comparison.
          document.dispatchEvent(new Event('pwb:provider-change'));
        }
        locate.disabled = replace.disabled = true;
        line.addEventListener('change', () => { locate.disabled = replace.disabled = !line.value; });
        conflicts.append(node('label','',node('span','',text('difference')),line), locate, replace);
        if (lines.length < 2) {
          selectedLines = () => line.value ? [Number(line.value)] : [];
          line.addEventListener('change', update);
          return;
        }

        const [label, notice] = batchLabels[lang] || batchLabels.en;
        const boxes = node('div', 'imp-counters'), selection = hint('');
        selection.setAttribute('aria-live', 'polite');
        function checkbox(title) {
          const box = node('input');
          box.type = 'checkbox';
          box.autocomplete = 'off';
          boxes.append(node('label','check-label',box,node('span','',title)));
          return box;
        }
        const all = checkbox(personal('all'));
        const choices = lines.map(n => checkbox(personal('line') + ' ' + n));
        const checked = () => lines.filter((_, i) => choices[i].checked);
        selectedLines = checked;
        const batch = button(label, async () => {
          if (request !== current || version !== revision || !ticket || !review || batch.disabled) return;
          const numbers = checked();
          if (!numbers.length) return;
          const scope = {ticket, storage:storage.value, comparison:review.comparison, lines:numbers};
          batch.disabled = all.disabled = true;
          choices.forEach(box => { box.disabled = true; });
          status.textContent = personal('working');
          try {
            const plan = await post({action:'review-rotation', ...scope});
            if (request !== current || version !== revision || !ticket || !review) return;
            status.textContent = '';
            if (scope.storage !== storage.value || scope.comparison !== review.comparison ||
                numbers.join() !== checked().join() || numbers.join() !== plan.lines.join()) return;
            if (!confirm([label, storage.selectedOptions[0].textContent, t('results.selectedCount', {count:numbers.length}),
                personal('line') + ' ' + numbers.join(', '), notice, text('own')].join('\n'))) return;
            await rotate({action:'rotate-batch', lines:numbers, rotation:plan.rotation}, numbers);
          } catch (error) {
            if (request !== current || version !== revision || !ticket || !review) return;
            status.textContent = failure(error);
            review = null;
            approve.checked = false;
            update();
            conflicts.replaceChildren();
          } finally {
            choices.forEach(box => { box.disabled = false; });
            all.disabled = false;
            batch.disabled = !checked().length;
          }
        });
        boxes.addEventListener('change', event => {
          if (event.target === all) choices.forEach(box => { box.checked = all.checked; });
          const numbers = checked();
          all.checked = numbers.length === lines.length;
          all.indeterminate = !!numbers.length && !all.checked;
          selection.textContent = t('results.selectedCount', {count:numbers.length}) +
            (numbers.length ? ' · ' + numbers.join(', ') : '');
          batch.disabled = !numbers.length;
          update();
        });
        batch.disabled = true;
        conflicts.append(hint(notice), boxes, selection, batch);
      }
      async function compare() {
        if (rotating) return;
        const version = ++revision;
        review = null;
        approve.checked = false;
        update();
        differences.replaceChildren();
        group.replaceChildren();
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
          if (result.unchanged) groupControls(request, group, storage.selectedOptions[0].textContent)(
            {ticket, storage:storage.value, comparison:result.comparison});
          existing.hidden = !!result.changed_lines?.length;
          if (result.changed_lines?.length) showConflicts(result.changed_lines, version);
          if (result.missing || result.unchanged) offerInventory(version);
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
      summary.append(node('label','check-label',approve,node('span','',text('own'))), save, merge, group);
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
