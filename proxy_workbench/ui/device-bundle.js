(() => {
  'use strict';
  const anchor = document.getElementById('mobile-archive-warning');
  if (!anchor || location.hostname !== '127.0.0.1') return;
  const text = key => uiLabel('deviceBundle.' + key);
  const compat = key => uiLabel('vpnCompat.' + key);
  const mib = 1024 * 1024;
  const allowed = /^(?:bundle\.json|server\.json|personal-device\.yaml|hiddify\.txt|sing-box-\d{1,3}(?:\.\d{1,3}){2}\.json)$/;
  const hex = /^[a-f0-9]{64}$/i;
  function node(tag, name, ...children) {
    const item = document.createElement(tag);
    if (name) item.className = name;
    item.append(...children);
    return item;
  }
  const hint = value => node('p', 'hint', value);
  const field = (name, input) => node('label', '', name, input);
  function row(...items) {
    const line = node('div', 'button-row', ...items);
    line.style.flexWrap = 'wrap';
    return line;
  }
  const input = (type, options = {}) => Object.assign(node('input'),
    {type, autocomplete:'off', spellcheck:false, ...options});
  const pin = () => input('text', {placeholder:'SHA-256', maxLength:64});
  const button = (label, action) => Object.assign(node('button', 'button light', label),
    {type:'button', onclick:action});
  const root = node('section', 'card');
  root.id = 'device-bundle-review';
  anchor.after(root);

  function reason(code) {
    if (code === 'ok') return uiLabel('ownerArchive.success');
    if (['within_limits', 'server_downgrade', 'unexpected_file', 'invalid', 'changed'].includes(code)) return text(code);
    if (['wrong_program', 'version_too_old', 'version_unverified', 'missing_server_minimum'].includes(code)) return compat(code);
    if (code === 'credential_confirmation_required') return text('credentials');
    if (code === 'missing_file' || code === 'missing_manifest') return uiLabel('replaceDesk.follow.missing');
    if (code === 'files_unverified') return uiLabel('personal.blocked');
    if (code === 'invalid_server_requirements') return compat('invalidPolicy');
    if (code === 'invalid_client_minimum') return text('minimum') + ' · ' + text('invalid');
    if (code === 'client_release_mismatch') return text('conflict');
    if (code === 'invalid_version') return compat('invalidVersion');
    if (code === 'client_mismatch' || code === 'server_mismatch') {
      return (code === 'client_mismatch' ? compat('program') : 'server.json') + ' · ' + text('mismatch');
    }
    if (code?.endsWith('_mismatch')) return text('mismatch');
    return text('invalid');
  }

  function show(report, output) {
    const view = document.createDocumentFragment();
    const release = report.client_platform
      ? [text('recognized'), report.declared_version, report.client_platform].join(' · ')
      : compat('saved') + ' ' + report.declared_version;
    view.append(node('h3', '', text('within_limits') + ' · ' + report.within_limits),
      hint([report.program + ' · SHA-256 ✓', release,
        text('minimum') + ' ' + report.approved_minimum, compat('server') + ' ' + report.server_version +
        ' · SHA-256 ✓ (≥ ' + (report.server_minimum || '—') + ')'].join(' · ')), hint(compat('scope')));
    for (const bundle of report.bundles) {
      const title = text('files') + ' ' + bundle.index;
      const box = node('fieldset', '', node('legend', '', title + ' · ' +
        (bundle.ok ? 'SHA-256 ✓' : reason(bundle.code))));
      if (bundle.snapshot) {
        const policy = ['server.json', reason(bundle.snapshot)];
        if (bundle.previous_server_version) policy.push(bundle.previous_server_version + ' → ' + report.server_version,
          'SHA-256 ' + (bundle.same_snapshot ? '=' : '≠'));
        box.append(hint(policy.join(' · ')));
      } else box.append(hint('bundle.json · ' + reason(bundle.code)));
      for (const c of bundle.clients) {
        box.append(node('p', '', node('strong', '', c.filename), ' · ',
          c.code === 'ok' ? 'SHA-256 ✓' : reason(c.code), ' · ', reason(c.status)));
        if (!c.minimum_version) continue;
        const limits = [compat('minimum') + ' ' + c.minimum_version, compat('pinned') + ' ' + c.previous_version,
          c.client + ' ≥ ' + c.profile_minimum_version, compat('server') + ' ≥ ' +
          (c.previous_server_minimum_version || '—') + ' → ≥ ' + report.server_minimum];
        if (c.maximum_verified_version) limits.push('≤ ' + c.maximum_verified_version);
        box.append(hint(limits.join(' · ')));
      }
      if (bundle.additional_checks) box.append(hint(text('additional')));
      view.append(box);
    }
    output.replaceChildren(view);
  }

  async function digest(file) {
    const bytes = await file.arrayBuffer();
    if (bytes.byteLength !== file.size) throw new Error();
    const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
    return Array.from(hash, b => b.toString(16).padStart(2, '0')).join('');
  }
  async function encode(file) {
    const bytes = new Uint8Array(await file.arrayBuffer());
    if (bytes.length !== file.size) throw new Error();
    let raw = '';
    for (let i = 0; i < bytes.length; i += 8192) raw += String.fromCharCode(...bytes.subarray(i, i + 8192));
    return btoa(raw);
  }

  function render() {
    const form = node('fieldset'), output = node('div'), sets = node('div');
    output.setAttribute('role', 'status');
    const server = input('file'), serverPin = pin(), binary = input('file'), binaryPin = pin();
    const program = node('select'), version = input('text', {placeholder:'X.Y.Z', maxLength:11});
    const minimum = input('text', {placeholder:'X.Y.Z', maxLength:11});
    for (const name of ['sing-box', 'mihomo', 'hiddify-core']) program.append(new Option(name, name));
    const owner = input('checkbox'), credentials = input('checkbox');
    const identity = hint('');
    identity.setAttribute('aria-live', 'polite');
    const bundles = [];
    let revision = 0, selectedCore, known, observed;
    let programChosen = false;
    program.addEventListener('change', () => { programChosen = true; });
    binary.addEventListener('change', identify);
    // Chromium also emits cancel when the same path is reselected after replacement.
    binary.addEventListener('cancel', () => {
      if (binary.files[0] !== selectedCore) identify();
    });
    function conflict() {
      if (!known) return '';
      if (program.value !== known.program || version.value !== known.version) return text('conflict');
      return binaryPin.value.toLowerCase() !== observed ? text('mismatch') : '';
    }
    function invalidate(event) {
      revision++;
      output.replaceChildren();
      if (![owner, credentials].includes(event?.target)) owner.checked = credentials.checked = false;
      const warning = conflict();
      if (known) identity.textContent = [text('recognized'), known.program, known.version, known.platform,
        warning].filter(Boolean).join(' · ');
      check.disabled = !owner.checked || !observed || !!warning;
    }
    const add = button(text('add'), () => {
      if (bundles.length >= 16) return;
      const files = input('file', {multiple:true}), hash = pin();
      const group = node('fieldset', '', node('legend', '', text('files') + ' ' + (bundles.length + 1)),
        row(field(text('files'), files), field('bundle.json · SHA-256', hash)));
      sets.append(group);
      bundles.push({files, hash});
      add.disabled = bundles.length === 16;
      remove.disabled = bundles.length === 1;
      invalidate();
    });
    const remove = button(uiLabel('redirectReview.removeRegion'), () => {
      if (bundles.length < 2) return;
      sets.lastChild.remove();
      bundles.pop();
      remove.disabled = bundles.length === 1;
      add.disabled = false;
      invalidate();
    });
    const check = button(uiLabel('assetReview.verify'), review);
    form.append(hint(text('help')), row(field(compat('policy'), server), field('server.json · SHA-256', serverPin)),
      hint(text('release')), row(field(compat('program'), binary), field('SHA-256', binaryPin)), identity,
      row(field(compat('program'), program), field(compat('version'), version), field(text('minimum'), minimum)),
      sets, row(add, remove), node('p', '', node('label', '', owner, text('owner'))),
      node('p', '', node('label', '', credentials, text('credentials'))), check);
    form.addEventListener('input', invalidate);
    form.addEventListener('change', invalidate);
    const panel = node('details', 'advanced-accordion', node('summary', '', text('title')), form,
      button(uiLabel('claim.close'), render), output);
    panel.addEventListener('toggle', () => { if (!panel.open && panel.isConnected) render(); });
    root.replaceChildren(panel);
    add.click();

    function resetClient(message = '') {
      if (selectedCore) {
        program.selectedIndex = -1;
        programChosen = false;
        version.value = binaryPin.value = minimum.value = '';
      }
      selectedCore = known = observed = null;
      identity.textContent = message;
      invalidate();
    }

    async function identify() {
      resetClient();
      const core = selectedCore = binary.files[0];
      if (!core) return;
      if (!core.size || core.size > 256 * mib) {
        identity.textContent = text('invalid');
        return;
      }
      identity.textContent = uiLabel('personal.working');
      try {
        // Fetch public pins only. No user digest or file is sent during identification.
        const [{releases}, hash] = await Promise.all([
          api('/api/device-bundle-review', {action:'client_releases'}), digest(core)
        ]);
        if (core !== selectedCore || !panel.isConnected) return;
        known = releases[hash];
        observed = hash;
        if (known) {
          if (!programChosen) program.value = known.program;
          version.value ||= known.version;
          binaryPin.value ||= hash;
        } else identity.textContent = text('manual');
        invalidate();
      } catch {
        if (core === selectedCore && panel.isConnected) identity.textContent = text('changed');
      }
    }

    async function selection() {
      const core = binary.files[0], policy = server.files[0];
      if (!core?.size || core.size > 256 * mib || !policy?.size || policy.size > 4096 ||
          !owner.checked || !hex.test(binaryPin.value) || !hex.test(serverPin.value)) throw new Error();
      const body = {confirm_owner:owner.checked, confirm_credentials:credentials.checked,
        client:{program:program.value, version:version.value, minimum:minimum.value, sha256:binaryPin.value},
        server:{sha256:serverPin.value}, bundles:[]};
      const selected = bundles.map(({files, hash}) => ({files:[...files.files], sha256:hash.value}));
      let budget = 20 * mib;
      for (const set of selected) {
        if (!set.files.length || set.files.length > 18 || !hex.test(set.sha256)) throw new Error();
        const files = Object.create(null);
        let unexpected = false;
        for (const file of set.files) {
          if (!allowed.test(file.name) || file.name in files) { unexpected = true; continue; }
          const limit = file.name === 'bundle.json' ? 32768 : file.name === 'server.json' ? 4096 : 8 * mib;
          budget -= file.size;
          if (budget < 0 || file.size > limit) throw new Error();
          files[file.name] = await encode(file);
        }
        body.bundles.push({sha256:set.sha256, files, unexpected});
      }
      body.server.content = await encode(policy);
      body.client.observed_sha256 = await digest(core).catch(() => null);
      if (core !== selectedCore) throw new Error();
      if (body.client.observed_sha256 !== observed) {
        binary.value = '';
        resetClient(text('changed'));
        throw new Error();
      }
      return JSON.stringify(body);
    }

    async function review() {
      if (form.disabled || check.disabled || !owner.checked) return;
      const ticket = ++revision;
      const live = () => ticket === revision && panel.open && panel.isConnected;
      form.disabled = true;
      output.textContent = uiLabel('personal.working');
      let verifying = false;
      const controller = new AbortController();
      let timer = null;
      try {
        const body = await selection();
        if (!live()) return;
        timer = setTimeout(() => controller.abort(), 60000);
        const response = await guiFetch('/api/device-bundle-review', {
          method:'POST', headers:{'Content-Type':'application/json'}, body, cache:'no-store',
          signal:controller.signal
        });
        if (!live()) return;
        const result = await response.json();
        if (!response.ok) throw Object.assign(new Error(), {code:result.code});
        verifying = true;
        if (result.client_platform !== (known?.platform ?? null) || body !== await selection()) throw new Error();
        if (live()) show(result, output);
      } catch (error) {
        if (live()) output.textContent = reason(verifying ? 'changed' : error.code);
      } finally {
        if (timer !== null) clearTimeout(timer);
        form.disabled = false;
      }
    }
  }
  document.addEventListener('pwb:language', render);
  document.addEventListener('pwb:tab', () => {
    if (currentTab !== 'mobile' && root.querySelector('details[open]')) render();
  });
  window.addEventListener('pagehide', render);
  render();
})();
