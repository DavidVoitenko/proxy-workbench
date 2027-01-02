(() => {
  'use strict';
  const dialog = $('merge-views'), close = $('merge-close');
  const file = $('merge-file'), password = $('merge-password');
  const choices = $('merge-choices'), list = $('merge-list'), all = $('merge-all');
  const status = $('merge-status'), preview = $('merge-preview'), apply = $('merge-apply');
  const maxBytes = 8 * 1024 * 1024 + 56;
  let revision = 0, busy = '', token = '', rows = [];

  function update(message = '') {
    const source = file.files[0];
    const valid = source && /\.pwsettings$/i.test(source.name) && source.size > 0 && source.size <= maxBytes;
    // The server counts Unicode code points, not UTF-16 code units.
    const length = password.value.length <= 2048 ? Array.from(password.value).length : 0;
    const count = rows.filter(row => row.box.checked).length;
    choices.hidden = !rows.length;
    all.checked = count > 0 && count === rows.length;
    all.indeterminate = count > 0 && !all.checked;
    close.disabled = busy === 'saving';
    file.disabled = password.disabled = all.disabled = !!busy;
    for (const row of rows) row.box.disabled = !!busy;
    preview.disabled = !!busy || !valid || length < 12 || length > 1024 || !password.value.trim() ||
      (rows.length > 0 && !count);
    apply.disabled = preview.disabled || !token;
    status.textContent = source && !valid ? uiLabel('mergeViews.invalidFile') : message;
  }

  function reset() {
    ++revision;
    busy = token = '';
    rows = [];
    list.replaceChildren();
    update();
  }

  function clear() {
    file.value = password.value = '';
    reset();
  }

  function select() {
    token = '';
    for (const row of rows) row.action.textContent = '';
    update(rows.some(row => row.box.checked) ? uiLabel('mergeViews.changed') : uiLabel('mergeViews.choose'));
  }

  function showPlan(plan) {
    // Keep unchecked rows available when the server previews just a subset.
    if (!rows.length) {
      rows = plan.entries.map(({index, name}) => {
        const label = document.createElement('label');
        label.className = 'check-label';
        const box = document.createElement('input');
        box.type = 'checkbox';
        box.checked = true;
        const title = document.createElement('bdi');
        title.className = 'maint-name';
        title.textContent = name;
        const action = document.createElement('span');
        action.className = 'hint';
        label.append(box, title, action);
        list.append(label);
        return {index, box, action};
      });
    }
    const byIndex = new Map(plan.entries.map(entry => [entry.index, entry]));
    for (const row of rows) {
      const entry = byIndex.get(row.index);
      row.action.textContent = !row.box.checked || !entry ? '' :
        entry.action === 'skip' ? uiLabel('mergeViews.skip') :
        entry.name === entry.final_name ? uiLabel('mergeViews.add') :
        uiLabel('mergeViews.rename', {name:entry.final_name});
    }
    token = plan.added.length ? plan.preview_token : '';
    update(rows.length ? uiLabel('mergeViews.summary', counts(plan)) : t('views.importPreviewUnchanged'));
  }

  function counts(result) {
    return {added:fmt(result.added.length), skipped:fmt(result.skipped.length)};
  }

  function read(source) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result.split(',')[1]);
      reader.onerror = reader.onabort = reject;
      reader.readAsDataURL(source);
    });
  }

  async function submit(confirm) {
    if (!dialog.open || busy || (confirm ? apply : preview).disabled) return;
    const seq = ++revision;
    const selected = !rows.length || all.checked ? null : rows.filter(row => row.box.checked).map(row => row.index);
    const preview_token = token;
    token = '';
    busy = confirm ? 'saving' : 'checking';
    update(t(confirm ? 'views.importPreviewSaving' : 'settings.importPreviewLoading'));
    try {
      const encrypted = await read(file.files[0]);
      if (!dialog.open || revision !== seq) return;
      const body = {encrypted, password:password.value, selected};
      const response = confirm
        ? await api('/api/views/encrypted-import', {...body, confirm:true, preview_token})
        : await api('/api/views/encrypted-preview', body);
      if (!dialog.open || revision !== seq) return;
      busy = '';
      if (!confirm) return showPlan(response);
      clear();
      dialog.close();
      $('view-search').value = '';
      $('view-refresh').click();
      $('view-message').textContent = uiLabel('mergeViews.success', counts(response));
    } catch (error) {
      if (!dialog.open || revision !== seq) return;
      busy = token = '';
      for (const row of rows) row.action.textContent = '';
      update(error.status === 409 ? t('views.importPreviewStale') :
        confirm ? uiLabel('mergeViews.failed') : uiLabel('mergeViews.invalid'));
      return;
    }
    try {
      const {views} = await api('/api/views');
      renderSavedViews(views);
    } catch (error) {
      toast(error.message || t('error.unexpected'), true);           // The file is in already, only the list did not come again.
    }
  }

  $('view-merge').onclick = () => {
    clear();
    dialog.showModal();
    file.focus();
  };
  file.onchange = password.oninput = reset;
  all.onchange = () => {
    for (const row of rows) row.box.checked = all.checked;
    select();
  };
  list.onchange = select;
  preview.onclick = () => submit(false);
  apply.onclick = () => submit(true);
  close.onclick = () => dialog.close();
  dialog.addEventListener('cancel', event => { if (busy === 'saving') event.preventDefault(); });
  dialog.addEventListener('close', () => { if (!dialog.open) clear(); });
  window.addEventListener('pagehide', clear);
})();
