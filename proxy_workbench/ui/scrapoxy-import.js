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
  let current = 0, ticket, expiration;
  function discard(value) {
    if (value) post({action:'discard', ticket:value}).catch(() => {});
  }
  function cancel() {
    current++;
    clearTimeout(expiration);
    discard(ticket);
    ticket = null;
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
      hint(text('help')), node('label','',node('span','',text('file')),file), preview, status, summary);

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
      } catch {
        if (request === current) status.textContent = text('invalid');
      }
    }

    function show(plan, request) {
      const count = (key, n) => node('span','imp-counter',personal(key),node('b','',String(n)));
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
          const message = Object.hasOwn(messages, code) ? messages[code] : 'invalidLine';
          issues.append(node('li','',personal('line') + ' ' + line + ' — ' + personal(message)));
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
      approve.type = 'checkbox';
      const save = button(text('import'), async () => {
        if (request !== current || !ticket || !approve.checked || !storage.value || save.disabled) return;
        if (!confirm(text('confirm') + '\n' + storage.selectedOptions[0].textContent + ' · ' + plan.valid)) return;
        const receipt = ticket;
        ticket = null;
        clearTimeout(expiration);
        const destination = storage.value;
        file.disabled = save.disabled = approve.disabled = storage.disabled = true;
        status.textContent = personal('working');
        try {
          const result = await post({action:'import', ticket:receipt, storage:destination, confirm:true});
          document.dispatchEvent(new Event('pwb:personal-change'));
          if (request !== current) return;
          status.textContent = personal('added') + ' ' + result.added + ' ' + personal('skipped') + ' ' + result.skipped;
          summary.replaceChildren(hint(text('next')));
        } catch (error) {
          discard(receipt);
          if (request !== current) return;
          summary.replaceChildren();
          status.textContent = personal(error?.code === 'preview_expired'
            ? 'previewExpiredPasteTheListOr' : 'actionFailedCheckTheInputAnd');
        } finally {
          if (request === current) file.disabled = false;
        }
      });
      function update() {
        save.disabled = !approve.checked || !storage.value;
      }
      storage.addEventListener('change', () => {
        approve.checked = false;
        update();
      });
      approve.addEventListener('change', update);
      update();
      summary.append(node('label','',node('span','',text('destination')),storage), hint(text('existing')),
        hint(personal('sessionEntriesAndPasswordsAreLost')));
      if (!plan.system_available) summary.append(hint(personal('systemPasswordStoreUnavailable')));
      if (!plan.file_unlocked) summary.append(hint(personal('toSaveInAnEncryptedFile')));
      summary.append(node('label','check-label',approve,node('span','',text('own'))), save);
    }
  }

  document.addEventListener('pwb:language', reset);
  document.addEventListener('pwb:vault-change', reset);
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'sources') reset(); });
  window.addEventListener('pagehide', reset);
  reset();
})();
