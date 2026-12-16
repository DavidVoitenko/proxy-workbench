(() => {
  'use strict';
  const root = document.getElementById('profile-gallery');
  if (!root) return;
  const label = key => uiLabel('gallery.' + key);
  const post = body => api('/api/profile-gallery', body);
  let revision = 0;
  function node(tag, name, ...children) {
    const item = document.createElement(tag);
    if (name) item.className = name;
    item.append(...children);
    return item;
  }
  function button(text, fn) {
    const action = node('button', 'button light', text);
    action.type = 'button';
    action.addEventListener('click', fn);
    return action;
  }
  function reset() {
    revision++;
    root.replaceChildren(node('div', 'card-title', node('h2','',label('title')),
      button(label('browse'), browse)));
  }
  function localBundle(owner) {
    const file = node('input'), summary = node('p', 'hint'), entries = node('div');
    file.type = 'file';
    file.accept = '.json,application/json';
    file.autocomplete = 'off';
    summary.setAttribute('aria-live', 'polite');
    let serial = 0, reviewed = null;
    const preview = button(label('bundlePreview'), () => send(false));
    const install = button(label('bundleInstall'), () => send(true));
    function invalidate() {
      serial++;
      reviewed = null;
      entries.replaceChildren();
      summary.textContent = '';
      preview.disabled = !file.files?.length;
      install.disabled = true;
    }
    file.addEventListener('change', invalidate);
    invalidate();
    const panel = node('div', '', node('label','',node('strong','',label('bundleFile')),file),
      node('p', 'hint', label('bundleHint')), preview, summary, entries, install);

    function counts(result) {
      return label('bundleNew') + ' · ' + result.created + ' · ' + label('bundleExisting') + ' · ' + result.reused;
    }
    function show(result, selected) {
      summary.textContent = counts(result) + (result.can_apply ? '' : ' · ' + label('conflict'));
      entries.append(node('p','hint','SHA-256 · ',node('code','',result.sha256)));
      for (const {action, entry, targets} of result.items) {
        const status = action === 'refused' ? 'conflict' : action === 'reuse' ? 'reused' : 'bundleNew';
        const item = node('details', '', node('summary','',entry.profile.name + ' · ' + label(status)),
          node('p','',entry.title + ' · ' + entry.maintainer), node('p','hint',entry.summary),
          node('p','hint',label('targets') + ' · ' + targets.join(', ')));
        if (entry.class === 'demo') item.append(node('p','hint',label('demo')));
        // All community text, including the complete validated settings, is inert.
        item.append(node('pre','',JSON.stringify(entry, null, 2)));
        item.open = action === 'refused';
        entries.append(item);
      }
      if (result.can_apply && /^[a-f0-9]{64}$/.test(result.confirm_sha256)) {
        reviewed = {file:selected, digest:result.confirm_sha256, counts:counts(result)};
        install.disabled = false;
      }
    }
    async function send(apply) {
      const selected = file.files[0];
      if (!selected || owner !== revision || (apply ? install : preview).disabled) return;
      const plan = reviewed;
      if (apply && (!plan || plan.file !== selected ||
          !confirm(label('bundleConfirm') + '\n' + plan.counts))) return;
      invalidate();
      const request = serial;
      const current = () => owner === revision && request === serial && panel.isConnected;
      preview.disabled = true;
      file.disabled = apply;
      summary.textContent = uiLabel('personal.working');
      try {
        if (!selected.size || selected.size > 1048576 || !/\.json$/i.test(selected.name)) throw new Error();
        const bytes = new Uint8Array(await selected.arrayBuffer());
        if (!current()) return;
        if (bytes.length !== selected.size) throw new Error();
        let raw = '';
        for (let i=0; i<bytes.length; i+=8192) raw += String.fromCharCode(...bytes.subarray(i,i+8192));
        const body = {action:apply ? 'install' : 'plan', content:btoa(raw)};
        if (apply) Object.assign(body, {confirm:true, confirm_sha256:plan.digest});
        const result = await api('/api/gallery-bundle', body, {timeoutMs:120000});
        if (!current()) return;
        if (apply) {
          summary.textContent = '✓ ' + counts(result);
          for (const id of result.profile_ids) entries.append(node('p','hint',label('id') + ' · ',node('code','',id)));
        } else {
          show(result, selected);
        }
      } catch (error) {
        if (current()) {
          entries.replaceChildren();
          summary.textContent = label(['changed','conflict','unavailable'].includes(error?.code)
            ? error.code : 'bundleInvalid');
        }
      } finally {
        if (current()) file.disabled = preview.disabled = false;
      }
    }
    return panel;
  }
  async function browse() {
    const request = ++revision;
    const message = node('p', 'hint', uiLabel('provider.loading'));
    message.setAttribute('role','status');
    const area = node('div');
    root.replaceChildren(node('div', 'card-title', node('h2', '', label('title')),
      node('div','button-row',button(uiLabel('traffic.refresh'), browse),
        button(uiLabel('personal.close'), reset))), node('p','hint',label('hint')), area, message, localBundle(request));
    let items;
    try {
      items = (await post({action:'list'})).items;
      if (request !== revision) return;
      if (!items.length) throw new Error();
    } catch {
      if (request === revision) message.textContent = label('unavailable');
      return;
    }
    const select = node('select');
    for (const item of items) select.append(new Option(item.title, item.id));
    const details = node('div');
    const show = () => {
      const current = items[select.selectedIndex];
      message.textContent = '';
      details.replaceChildren(node('p','',current.summary),
        node('p','hint',label('targets') + ' · ' + current.targets.join(', ')),
        node('p','hint','SHA-256 · ',node('code','',current.sha256)));
      if (current.kind === 'demo') details.append(node('p','hint',label('demo')));
      const install = button(label('install'), async () => {
        if (revision !== request || install.disabled || !confirm(label('confirm') + '\n' + current.name)) return;
        install.disabled = select.disabled = true;
        message.textContent = uiLabel('personal.working');
        try {
          const result = await post({action:'install', id:current.id, sha256:current.sha256, confirm:true});
          if (revision !== request) return;
          message.replaceChildren(label(result.action === 'create' ? 'created' : 'reused') + ' · ' +
            label('id') + ' ', node('code','',result.profile_id));
        } catch (error) {
          if (revision === request) message.textContent =
            label(['changed','conflict'].includes(error?.code) ? error.code : 'unavailable');
        } finally {
          install.disabled = select.disabled = false;
        }
      });
      details.append(install);
    };
    select.addEventListener('change', show);
    area.append(node('label','',node('span','',label('select')),select), details);
    show();
  }
  document.addEventListener('pwb:language', reset);
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'sources') reset(); });
  reset();
})();
