  function vault(area, status, run) {
    function render(data) {
      area.replaceChildren();
      if (!data.supported) {
        area.append(hint(uiLabel('personal.encryptedStorageRequiresThePackagedCryptography')));
        return;
      }
      if (data.unlocked) {
        area.append(hint(uiLabel('personal.unlockedForThisAppUntilLocked')),
          button(uiLabel('personal.lockFile'), () => run(() => post('vault-lock', {}), done)));
        return;
      }
      const password = input('password'), repeat = input('password');
      password.required = true;
      password.minLength = 12;
      password.maxLength = repeat.maxLength = 1024;
      area.append(hint(uiLabel('personal.personalPwvHoldsTheAddressesNotes')),
        label(uiLabel('personal.passphrase'), password));
      if (!data.exists) area.append(label(uiLabel('personal.repeatPassphrase'), repeat));
      area.append(button(data.exists ? uiLabel('personal.unlockFile') : uiLabel('personal.createEncryptedFile'), () => {
        if (!password.reportValidity()) return;
        if (!data.exists && password.value !== repeat.value) {
          status.textContent = uiLabel('personal.passphrasesDiffer');
          repeat.value = '';
          return;
        }
        const value = password.value;
        password.value = repeat.value = '';
        run(() => post(data.exists ? 'vault-unlock' : 'vault-create', {password:value, confirm:true}), done);
      }, 'primary'));
      password.focus();
    }
    function done(data) {
      document.dispatchEvent(new CustomEvent('pwb:vault-change'));
      render(data);
    }
    run(() => post('vault-status', {}), render);
  }

  function telegramFiles(area, status, run, active) {
    const fresh = input('text'), filter = input('text'), source = input('text'), checks = input('text');
    const links = input('checkbox'), allow = input('checkbox'), edit = node('div');
    const show = button(uiLabel('telegramFiles.show'), () => {
      if (show.disabled) return;
      const files = {fresh:fresh.value, socks_links:filter.value, source:source.value,
        checks:checks.value, links:links.checked};
      clearTimeout(telegramTimer);
      edit.replaceChildren();
      allow.checked = false;
      update();
      run(() => post('telegram-preview', {files, confirm:true}), plan =>
        telegramChoices(edit, status, run, active, plan));
    });
    function update() {
      show.disabled = !allow.checked || !(fresh.value || source.value) || (filter.value && !fresh.value) ||
        Boolean(source.value) !== Boolean(checks.value) || (links.checked && !source.value);
    }
    function changed() {
      clearTimeout(telegramTimer);
      edit.replaceChildren();
      status.textContent = '';
      allow.checked = false;
      update();
    }
    for (const path of [fresh, filter, source, checks]) {
      path.spellcheck = false;
      path.oninput = changed;
    }
    links.onchange = changed;
    allow.onchange = update;
    update();
    area.append(hint(uiLabel('telegramFiles.help')),
      node('div', 'field-grid two', label(uiLabel('telegramFiles.fresh'), fresh),
        label(uiLabel('telegramFiles.filter'), filter), label(uiLabel('telegramDesk.source'), source),
        label(uiLabel('telegramDesk.checks'), checks)),
      label(uiLabel('telegramDesk.links'), links), label(uiLabel('telegramFiles.allow'), allow), show, edit);
  }

  function telegramChoices(edit, status, run, active, {rows, mtproto, limit, seconds}, vault) {
    const preview = node('div'), owned = input('checkbox'), credentials = input('checkbox');
    const positions = new Map(vault?.items.map((item, i) => [item.id, i + 1]));
    if (vault) {
      preview.append(hint(uiLabel('telegramDesk.preview', {count:rows.length, total:vault.picked.length, limit, seconds})));
      if (mtproto.length) preview.append(hint(uiLabel('telegramDesk.mixed', {limit})));
      else preview.append(button(uiLabel('telegramDesk.add'), vault.addMTProto));
    } else {
      preview.append(hint(uiLabel('telegramFiles.choose', {limit, seconds})));
    }
    const all = input('checkbox');
    if (!vault && rows.length + mtproto.length <= limit) preview.append(label(uiLabel('personal.all'), all));
    const choices = [...rows, ...mtproto].map((row, i) => {
      const mt = i >= rows.length;
      const item = row.position ? vault.picked[row.position - 1] : null, box = input('checkbox');
      const until = new Date(row.valid_until * 1000).toLocaleTimeString(lang);
      const title = uiLabel('telegramDesk.row', {number:item ? positions.get(item.id) : row.file_row, delay:row.latency_ms, until});
      const protocol = mt ? 'MTProto' : 'SOCKS5';
      preview.append(label(item ? title + ' · ' + item.proxy : protocol + ' · ' + title, box));
      box.onchange = resetApproval;
      return {box, address:item ? item.proxy : protocol + row.file_row, token:row.token, mt};
    });
    all.onchange = () => {
      for (const choice of choices) choice.box.checked = all.checked;
      resetApproval();
    };
    function resetApproval() {
      owned.checked = credentials.checked = false;
      update();
    }
    const chosen = () => choices.filter(choice => choice.box.checked);
    const count = hint('');
    count.setAttribute('role', 'status');
    const save = button(uiLabel('telegramDesk.download'), () => {
      update();
      if (save.disabled) return;
      const select = chosen().map(choice => choice.token);
      clearTimeout(telegramTimer);
      edit.replaceChildren();
      run(() => post('telegram-export', {select, confirm:true, confirm_credentials:true}), result => {
        saveText(result.content, result.filename);
        status.textContent = uiLabel('telegramDesk.done', {count:result.count});
      });
    }, 'primary');
    function update() {
      const list = chosen(), unique = new Set(list.map(choice => choice.address)).size === list.length;
      all.checked = list.length === choices.length;
      all.indeterminate = list.length > 0 && !all.checked;
      count.textContent = unique ? uiLabel('family.exportCount', {count:list.length, total:choices.length}) :
        uiLabel('telegramDesk.duplicate');
      const complete = vault ? list.some(c => !c.mt) && (!mtproto.length || list.some(c => c.mt)) : list.length > 0;
      owned.disabled = credentials.disabled = !unique || !complete || list.length > limit;
      save.disabled = owned.disabled || !owned.checked || !credentials.checked;
    }
    owned.onchange = credentials.onchange = update;
    const ownership = !vault ? uiLabel('telegramFiles.own') :
      mtproto.length ? uiLabel('telegramDesk.mixedOwned') : uiLabel('telegramDesk.owned');
    const plaintext = !vault ? uiLabel('telegramFiles.plain') :
      mtproto.length ? uiLabel('telegramDesk.mixedCredentials') : uiLabel('telegramDesk.credentials');
    preview.append(count, label(ownership, owned), label(plaintext, credentials),
      hint(uiLabel('telegramDesk.privacy')), save);
    edit.append(preview);
    update();
    telegramTimer = setTimeout(() => {
      if (active() && edit.contains(preview)) edit.replaceChildren(hint(uiLabel('telegramDesk.stale')));
    }, seconds * 1000);
  }

  function telegramReceive(area, status, run, active) {
    const file = input('file'), preview = node('div');
    file.accept = '.html,text/html';
    area.append(hint(uiLabel('telegramReceive.help')), label(uiLabel('telegramReceive.file'), file), preview);
    file.addEventListener('change', () => {
      clearTimeout(telegramTimer);
      preview.replaceChildren();
      const selected = file.files[0];
      file.value = '';
      if (!selected) return;

      async function read() {
        try {
          if (!selected.size || selected.size > 65536) throw new Error();
          const page = new TextDecoder('utf-8', {fatal:true, ignoreBOM:true}).decode(await selected.arrayBuffer());
          if (active()) return page;
        } catch {
          throw {code:'telegram_page'};
        }
        throw new Error();
      }
      run(async () => post('telegram-read', {page:await read()}), plan => {
        preview.append(hint(uiLabel('telegramReceive.verified', {seconds:plan.seconds})));
        const choices = plan.rows.map((row, index) => {
          const box = input('checkbox');
          const name = row.protocol === 'socks5' ? 'SOCKS5' : 'MTProto';
          const auth = row.authenticated ? ' · ' + uiLabel('personal.withPassword') : '';
          preview.append(label((index + 1) + '. ' + name + ' · ' + row.address + auth, box));
          box.addEventListener('change', changed);
          return {row, box};
        });
        const storage = node('select');
        storage.append(new Option(sessionTitle(), 'session'));
        if (plan.file_unlocked) storage.append(new Option(fileTitle(), 'file'));
        storage.addEventListener('change', changed);
        const owned = input('checkbox'), allow = input('checkbox'), download = input('checkbox');
        const socks = node('div', '', hint(uiLabel('telegramReceive.socks')),
          label('SOCKS5 · ' + uiLabel('personal.passwordStorage'), storage),
          label(uiLabel('telegramReceive.allow'), allow));
        const mt = node('div', '', hint(uiLabel('telegramReceive.mt')), label(uiLabel('telegramReceive.download'), download));
        const submit = button(uiLabel('telegramReceive.import'), () => {
          if (submit.disabled) return;
          const select = choices.filter(c => c.box.checked).map(c => c.row.token);
          const body = {select, storage:socks.hidden ? null : storage.value,
            confirm:owned.checked, confirm_credentials:(socks.hidden || allow.checked) && (mt.hidden || download.checked)};
          clearTimeout(telegramTimer);
          preview.replaceChildren();
          run(async () => post('telegram-import', {...body, page:await read()}), result => {
            if (result.mtproto) saveText(result.content, 'telegram-mtproto.json');
            status.textContent = uiLabel('telegramReceive.done', result);
          });
        }, 'primary');
        function changed() {
          owned.checked = allow.checked = download.checked = false;
          socks.hidden = !choices.some(c => c.box.checked && c.row.protocol === 'socks5');
          mt.hidden = !choices.some(c => c.box.checked && c.row.protocol === 'mtproto');
          update();
        }
        function update() {
          submit.disabled = (socks.hidden && mt.hidden) || !owned.checked ||
            (!socks.hidden && !allow.checked) || (!mt.hidden && !download.checked);
        }
        for (const box of [owned, allow, download]) box.addEventListener('change', update);
        preview.append(label(uiLabel('telegramReceive.owned'), owned), socks, mt, submit);
        changed();
        telegramTimer = setTimeout(() => {
          if (active()) preview.replaceChildren(hint(uiLabel('telegramReceive.stale')));
        }, plan.seconds * 1000);
      });
    });
  }

  function add(area, status, run, active) {
    const file = input('file'), preview = node('div'), paste = node('textarea', 'mono-textarea');
    file.accept = '.txt,.list,.csv,.tsv,.json,text/plain,text/csv,text/tab-separated-values,application/json';
    let order;
    paste.rows = 2;
    paste.autocomplete = 'off';
    paste.spellcheck = false;
    paste.addEventListener('beforeinput', event => event.preventDefault());
    paste.addEventListener('drop', event => event.preventDefault());
    paste.addEventListener('input', () => { paste.value = ''; });
    paste.placeholder = uiLabel('personal.pasteHereTheOriginalLinesStay');
    const details = metadata();
    area.append(hint(warning()), hint(uiLabel('personal.mixedImportHint') + ' · JSON (Proxy-Seller, Proxy-Cheap)'), label(uiLabel('personal.pasteAList'), paste),
      label(uiLabel('personal.orChooseATextFile'), file), preview);
    function inspect(read, providerJson = false) {
      if (area.inert) return;
      const selectedOrder = order?.value;
      order = null;
      preview.replaceChildren();
      discard(ticket);
      ticket = null;
      run(async () => {
        const text = await read();
        if (active() && text.trim()) return post('preview', providerJson ? {text, format:'provider-json'} :
          selectedOrder ? {text, order:selectedOrder} : {text});
        throw new Error();
      }, showPreview);
    }
    paste.addEventListener('paste', event => {
      event.preventDefault();
      const text = event.clipboardData.getData('text/plain');
      inspect(() => text);
    });
    file.addEventListener('change', () => {
      const chosen = file.files[0];
      file.value = '';
      if (!chosen) return;
      if (chosen.size > 2 * 1024 * 1024) {
        order = null;
        preview.replaceChildren();
        discard(ticket);
        ticket = null;
        status.textContent = uiLabel(errors.invalid_size);
      } else inspect(() => chosen.text(), /\.json$/i.test(chosen.name));
    });
    function showPreview(plan) {
      ticket = plan.ticket;
      if (plan.provider) {
        preview.append(hint(uiLabel('personal.provider') + ' · ' + plan.provider));
      }
      preview.append(node('div', 'imp-counters',
        counter(uiLabel('personal.valid'), plan.valid), counter(uiLabel('personal.withPassword'), plan.authenticated),
        counter(uiLabel('personal.duplicates'), plan.duplicates), counter(uiLabel('personal.rejected'), plan.rejected)));
      if (plan.issues.length) {
        const problems = node('ul');
        for (const {line, code} of plan.issues) {
          const message = Object.hasOwn(reasons, code) ? uiLabel(reasons[code]) : uiLabel('personal.invalidLine');
          problems.append(node('li', '', (uiLabel('personal.line') + ' ') + Number(line) + ' — ' + message));
        }
        const issues = node('details', 'advanced-accordion',
          node('summary', '', node('span', 'badge warn', uiLabel('personal.reviewLines') + ' (' + plan.issues.length + ')')), problems);
        issues.open = true;
        preview.append(issues);
      }
      if (plan.ambiguous) {
        order = node('select');
        order.append(new Option(uiLabel('personal.autoDetect'), ''));
        for (const columns of ['host,port,user,password', 'host,port,password,user',
          'user,password,host,port', 'password,user,host,port', 'host,user,password', 'host,password,user']) {
          order.append(new Option(columns.replace('host,', columns.includes('port') ? 'host,' : 'host:port,'), columns));
        }
        preview.append(hint(uiLabel('personal.ambiguousColumns')), label(uiLabel('personal.columnOrder'), order));
      }
      if (!plan.valid || !plan.ticket) return;
      const storage = node('select');
      if (plan.system_available) storage.append(new Option(systemTitle(), 'system'));
      else {
        storage.append(new Option(uiLabel('personal.chooseStorage'), ''));
        preview.append(hint(uiLabel('personal.systemPasswordStoreUnavailable')));
      }
      storage.append(new Option(sessionTitle(), 'session'));
      if (plan.file_unlocked) storage.append(new Option(fileTitle(), 'file'));
      else preview.append(hint(uiLabel('personal.toSaveInAnEncryptedFile')));
      const save = button(uiLabel('personal.importValidLines'), () => {
        const fields = details.values();
        if (!fields || !storage.value) return;
        if (!fields.provider && plan.provider) fields.provider = plan.provider;
        run(() => post('import', {ticket:plan.ticket, storage:storage.value, ...fields}), result => {
          ticket = null;
          preview.replaceChildren();
          status.textContent = (uiLabel('personal.added') + ' ') + result.added + (' ' + uiLabel('personal.skipped') + ' ') + result.skipped;
        });
      }, 'primary');
      save.disabled = !storage.value;
      storage.addEventListener('change', () => { save.disabled = !storage.value; });
      preview.append(label(uiLabel('personal.passwordStorage'), storage),
        hint(uiLabel('personal.sessionEntriesAndPasswordsAreLost')),
        details.fields, save);
    }
    paste.focus();
  }
