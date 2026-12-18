(() => {
  'use strict';
  const root = document.getElementById('profile-gallery');
  if (!root) return;
  const label = key => uiLabel('gallery.' + key);
  const signed = key => uiLabel('gallerySigned.' + key);
  const post = body => api('/api/profile-gallery', body, {timeoutMs:120000});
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
  function signedBundle(owner) {
    const publisher = node('input'), release = node('input'), key = node('input');
    publisher.maxLength = 48;
    publisher.spellcheck = false;
    key.type = release.type = 'file';
    const summary = node('p','hint'), entries = node('div');
    summary.setAttribute('role','status');
    const preview = button(signed('preview'), () => send(false));
    const install = button(signed('install'), () => send(true));
    const panel = node('details','advanced-accordion',node('summary','',signed('title')),
      node('div','accordion-content',node('p','hint',signed('trust')),
        node('label','',signed('publisher'),publisher),node('label','',signed('key'),key),
        node('label','',signed('release'),release),preview,summary,entries,install));
    let plan = null, serial = 0;
    const inputs = [publisher,key,release];
    function invalidate() {
      serial++;
      plan = null;
      entries.replaceChildren();
      summary.textContent = '';
      install.disabled = true;
      preview.disabled = !(publisher.value && key.files.length && release.files.length);
    }
    for (const input of inputs) {
      input.autocomplete = 'off';
      input.addEventListener(input === publisher ? 'input' : 'change', invalidate);
    }
    invalidate();
    async function read(file, limit) {
      if (!file?.size || file.size > limit) throw new Error();
      const bytes = new Uint8Array(await file.arrayBuffer());
      if (bytes.length !== file.size) throw new Error();
      let raw = '';
      for (let i=0; i<bytes.length; i+=8192) raw += String.fromCharCode(...bytes.subarray(i,i+8192));
      return raw;
    }
    async function send(apply) {
      if (owner !== revision || (apply ? install : preview).disabled) return;
      const reviewed = plan;
      if (apply && (!reviewed || !confirm(signed('confirm') + '\n' + reviewed.info))) return;
      invalidate();
      const ticket = serial;
      const current = () => ticket === serial && owner === revision && panel.isConnected;
      preview.disabled = true;
      for (const input of inputs) input.disabled = apply;
      summary.textContent = uiLabel('personal.working');
      try {
        const body = {action:apply ? 'install' : 'plan', publisher:publisher.value};
        const file = release.files[0];
        const rawKey = await read(key.files[0],66);
        if (!current()) return;
        if (!/^[a-fA-F0-9]{64}(?:\r?\n)?$/.test(rawKey)) throw {code:'invalid_public_key'};
        body.public_key = btoa(rawKey);
        body.content = btoa(await read(file,1048576 + 4096));
        if (!current()) return;
        if (apply) Object.assign(body,{confirm:true,confirm_sha256:reviewed.digest});
        const result = await api('/api/signed-gallery',body,{timeoutMs:120000});
        if (!current()) return;
        if (!result?.ok) throw {code:result?.code};
        if (apply && result.installed) {
          await browse(true);
          return;
        }
        const info = result.publisher + ' · r' + result.revision + ' · ' + result.count +
          ' · ' + new Date(result.issued_at*1000).toLocaleString() + ' – ' +
          new Date(result.expires_at*1000).toLocaleString();
        summary.textContent = info;
        entries.append(node('p','hint',signed('key') + ' SHA-256 · ',node('code','',result.key_sha256)),
          node('p','hint',signed('release') + ' SHA-256 · ',node('code','',result.sha256)));
        for (const entry of result.entries) {
          entries.append(node('details','',node('summary','',entry.profile.name + ' · ' + entry.title),
            node('p','hint',entry.summary), node('pre','',JSON.stringify(entry,null,2))));
        }
        if (/^[a-f0-9]{64}$/.test(result.confirm_sha256)) {
          plan = {info,digest:result.confirm_sha256};
          install.disabled = false;
        }
      } catch (error) {
        if (current()) {
          entries.replaceChildren();
          const known = ['invalid_public_key','publisher_mismatch','outside_validity_window',
            'revision_not_newer','confirmation_changed','invalid_signature','unavailable'];
          summary.textContent = signed(known.includes(error?.code) ? error.code : 'invalid');
        }
      } finally {
        if (current()) {
          for (const input of inputs) input.disabled = false;
          preview.disabled = false;
        }
      }
    }
    return panel;
  }
  function communityProfiles(channel, owner) {
    if (channel.unavailable) return node('p', 'hint', label('communityUnavailable'));
    const select = node('select'), details = node('div'), status = node('p', 'hint');
    status.setAttribute('role','status');
    select.append(new Option(label('communityChoose'), ''));
    for (const item of channel.items) select.append(new Option(item.title + ' · ' + item.name, item.id));
    select.addEventListener('change', () => {
      const current = channel.items.find(item => item.id === select.value);
      details.replaceChildren();
      status.replaceChildren();
      if (!current) return;
      const settings = node('details','',node('summary','',label('communitySettings')),
        node('pre','',JSON.stringify(current.config,null,2)));
      details.append(node('p','',current.summary),
        node('p','hint',label('targets') + ' · ' + current.config.targets.map(t => t.id).join(', ')),
        node('p','hint','main · ',node('code','',current.action === 'update'
          ? channel.previous + ' → ' + channel.approved : channel.approved)),
        node('p','hint','SHA-256 · ',node('code','',current.sha256)),settings);
      if (current.kind === 'demo') details.append(node('p','hint',label('demo')));
      if (current.action === 'conflict') {
        status.textContent = label('conflict');
        return;
      }
      if (current.existing) {
        details.append(node('p','hint',label('id') + ' · ',node('code','',current.existing)));
      }
      const key = {create:'install',update:'communityUpdate',reuse:'communityReuse'}[current.action];
      if (!key || !/^[a-f0-9]{64}$/.test(current.confirm_sha256)) return;
      const install = button(label(key), async () => {
        if (owner !== revision || install.disabled || current.id !== select.value) return;
        select.disabled = install.disabled = true;
        status.textContent = uiLabel('personal.working');
        try {
          const result = await post({action:'community',id:current.id,confirm:true,
            confirm_sha256:current.confirm_sha256});
          if (owner !== revision) return;
          const saved = {create:'created',update:'communityUpdated',reuse:'reused'}[result.action];
          status.replaceChildren(label(saved) + ' · ' + label('id') + ' ',
            node('code','',result.profile_id + '@' + result.revision), ' ',
            button(signed('use'), () => useProfile(result)));
        } catch (error) {
          if (owner === revision) status.textContent =
            label(['changed','conflict'].includes(error?.code) ? error.code : 'unavailable');
        } finally {
          select.disabled = false;
        }
      });
      details.append(install);
    });
    return node('div','',node('label','',node('strong','',label('community')),select),
      node('p','hint',label('communityHint')),details,status);
  }
  function useProfile(result) {
    const panel = document.getElementById('collection-find');
    if (!panel) return;
    showTab('scan');
    panel.open = true;
    panel.dispatchEvent(new CustomEvent('pwb:choose-saved-profile', {
      detail:{id:result.profile_id, revision:result.revision}
    }));
    panel.scrollIntoView({block:'start'});
  }
  async function browse(afterInstall = false) {
    const request = ++revision;
    const message = node('p', 'hint', uiLabel('provider.loading'));
    message.setAttribute('role','status');
    const area = node('div');
    root.replaceChildren(node('div', 'card-title', node('h2', '', label('title')),
      node('div','button-row',button(uiLabel('traffic.refresh'), browse),
        button(uiLabel('personal.close'), reset))), node('p','hint',label('hint')), area, message,
      signedBundle(request), localBundle(request));
    let items;
    try {
      const catalog = await post({action:'list'});
      if (request !== revision) return;
      items = catalog.items;
      if (catalog.community) message.after(communityProfiles(catalog.community, request));
      if (!items.length) throw new Error();
    } catch {
      if (request === revision) message.textContent = label('unavailable');
      return;
    }
    const select = node('select');
    for (const item of items) select.append(new Option(item.title, item.id));
    const firstSigned = items.findIndex(item => item.signed);
    if (afterInstall === true && firstSigned >= 0) select.selectedIndex = firstSigned;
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
            label('id') + ' ', node('code','',result.profile_id), ' ',
            button(signed('use'), () => useProfile(result)));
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
    if (afterInstall === true) {
      message.textContent = signed(firstSigned >= 0 ? 'installed' : 'unavailable');
      select.focus();
    }
  }
  document.addEventListener('pwb:language', reset);
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'sources') reset(); });
  reset();
})();
