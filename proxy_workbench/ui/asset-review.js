(() => {
  'use strict';
  const gallery = document.getElementById('profile-gallery');
  if (!gallery || document.getElementById('asset-review')) return;
  const text = (key, values) => uiLabel('assetReview.' + key, values);
  const root = node('section', 'card');
  root.id = 'asset-review';
  gallery.after(root);
  let revision = 0;

  function node(tag, name = '', ...items) {
    const element = document.createElement(tag);
    if (name) element.className = name;
    element.append(...items);
    return element;
  }
  function button(label, action) {
    const item = node('button', 'button light', label);
    item.type = 'button';
    item.addEventListener('click', action);
    return item;
  }
  function input(type) {
    const item = node('input');
    item.type = type;
    item.autocomplete = 'off';
    item.spellcheck = false;
    return item;
  }
  const hint = value => node('p', 'hint', value);
  const field = (key, item) => node('label', '', node('span', '', text(key)), item);
  const header = control => node('div', 'card-title', node('h2', '', text('title')), control);
  function close() {
    ++revision;
    root.replaceChildren(header(button(text('open'), open)));
  }

  function digest(label, hex) {
    const code = node('code');
    for (const part of hex.match(/.{16}/g)) code.append(part, node('wbr'));
    return node('p', 'hint', label, ' · SHA-256 · ', code);
  }
  function report(data) {
    const output = node('div', '', digest(text('publisher'), data.publisher),
      digest('catalog.json', data.catalog_sha256));
    for (const [kind, pin] of Object.entries(data.assets)) {
      const row = data.preview[kind];
      const summary = kind === 'profile' ? text(row.entry_class) : text(kind, row);
      output.append(node('p', '', node('strong', '', kind + '.json'), ' · ', summary),
        digest(text('bytes', pin), pin.sha256));
    }
    return output;
  }

  const errors = {
    invalid_public_key:'badKey', invalid_version:'badVersion', invalid_digest:'badPin',
    invalid_files:'badFiles', release_too_large:'limit', invalid_catalog_signature:'badSignature',
    version_mismatch:'mismatch', catalog_mismatch:'mismatch', catalog_not_yet_valid:'lifetime',
    catalog_expired:'lifetime', invalid_asset:'damaged', asset_mismatch:'damaged',
    invalid_catalog:'damaged', invalid_catalog_lifetime:'damaged',
  };
  function fail(code) { throw Object.assign(new Error(), {code}); }
  async function encode(file) {
    const bytes = new Uint8Array(await file.arrayBuffer());
    if (bytes.length !== file.size) fail('invalid_files');
    let raw = '';
    for (let i=0; i<bytes.length; i+=8192) raw += String.fromCharCode(...bytes.subarray(i,i+8192));
    return btoa(raw);
  }
  function validate(files) {
    if (files.length < 3 || files.length > 7) fail('invalid_files');
    const names = new Set(), folder = files[0].webkitRelativePath.split('/')[0];
    for (const file of files) {
      if (!folder || file.webkitRelativePath !== folder + '/' + file.name || names.has(file.name) ||
          !/^(?:catalog\.sig|(?:catalog|geodata|filter|profile|source_bundle|check_bundle)\.json)$/.test(file.name) ||
          !file.size) fail('invalid_files');
      names.add(file.name);
    }
    if (!names.has('catalog.json') || !names.has('catalog.sig')) fail('invalid_files');
    if (files.reduce((sum, file) => sum + file.size, 0) > 23 * 1024 * 1024) fail('release_too_large');
  }

  function open() {
    const key = input('file'), folder = input('file'), version = input('text'), pin = input('text');
    const status = hint(''), output = node('div'), verify = button(text('verify'), review);
    folder.setAttribute('webkitdirectory', '');
    version.inputMode = 'numeric';
    status.setAttribute('role', 'status');
    function clear() {
      ++revision;
      status.textContent = '';
      output.replaceChildren();
      verify.disabled = !(key.files.length && folder.files.length && version.value && pin.value);
    }
    for (const field of [key, folder]) field.addEventListener('change', clear);
    for (const field of [version, pin]) field.addEventListener('input', clear);
    clear();
    root.replaceChildren(header(button(uiLabel('personal.close'), close)), hint(text('scope')),
      node('div', 'field-grid two', field('key', key), field('version', version)),
      field('pin', pin), field('folder', folder), hint(text('limit')),
      node('div', 'button-row', verify), status, output);

    async function review() {
      clear();
      const request = revision, selected = key.files[0], files = [...folder.files];
      const payload = {action:'preview', version:version.value.trim(), confirm_sha256:pin.value.trim(), files:{}};
      verify.disabled = true;
      status.textContent = uiLabel('personal.working');
      try {
        if (!selected || selected.size < 64 || selected.size > 66) fail('invalid_public_key');
        if (!/^[1-9][0-9]{0,14}$/.test(payload.version)) fail('invalid_version');
        if (!/^[a-f0-9]{64}$/.test(payload.confirm_sha256)) fail('invalid_digest');
        validate(files);
        payload.public_key = await encode(selected);
        for (const file of files) {
          if (revision !== request) return;
          payload.files[file.name] = await encode(file);
        }
        if (revision !== request) return;
        const data = await api('/api/asset-review', payload, {timeoutMs:90000});
        if (revision !== request) return;
        if (!data?.ok) fail(data?.code);
        output.replaceChildren(report(data));
        status.textContent = text('verified', {version:data.version, expiry:new Date(data.expires_at * 1000).toISOString()});
      } catch (error) {
        if (revision === request) status.textContent = text(Object.hasOwn(errors, error?.code) ? errors[error.code] : 'failed');
      } finally {
        if (revision === request) verify.disabled = false;
      }
    }
  }

  document.addEventListener('pwb:language', close);
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'sources') close(); });
  window.addEventListener('pagehide', close);
  close();
})();
