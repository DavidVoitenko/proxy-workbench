(() => {
  'use strict';
  const root = document.getElementById('dns-gateway');
  if (!root) return;
  const label = key => uiLabel('dnsGateway.' + key);
  function node(tag, name, ...children) {
    const el = document.createElement(tag);
    if (name) el.className = name;
    el.append(...children);
    return el;
  }
  function button(key, click) {
    const el = node('button', 'button light compact', label(key));
    el.type = 'button';
    el.addEventListener('click', click);
    return el;
  }

  const content = node('div');
  const message = node('p', 'hint');
  message.setAttribute('role', 'status');
  const account = item => [item.proxy, item.id, 'v' + item.revision].join(' · ');
  const refresh = () => run({action:'status'});
  let generation = 0, timer;
  function reset() {
    ++generation;
    clearTimeout(timer);
    root.inert = false;
    message.textContent = '';
    content.replaceChildren();
    root.replaceChildren(node('div', 'card-title', node('h2', '', label('title')), button('open', refresh)),
      node('p', 'hint', label('scope')), message, content);
  }
  async function encode(file, key, limit) {
    // Check common selection mistakes before sending anything to Desktop.
    // Preserve all bytes including CRLF for the server's binding check.
    try {
      if (!file || !file.size || file.size > limit) throw new Error();
      const bytes = new Uint8Array(await file.arrayBuffer());
      const text = new TextDecoder('utf-8', {fatal:true}).decode(bytes);
      if (key === 'pem') {
        const blocks = /-----BEGIN CERTIFICATE-----\r?\n[A-Za-z0-9+/=\r\n]+-----END CERTIFICATE-----/g;
        if (!text.trim() || text.replace(blocks, '').trim()) throw new Error();
      } else {
        const doc = JSON.parse(text, (name, value) => {
          if (name === 'username' || name === 'password') throw new Error();
          return value;
        });
        if (key === 'source' ? !Array.isArray(doc.proxies) :
            Object.keys(doc).sort().join() !== 'binding_sha256,schema,server,transport') throw new Error();
      }
      let binary = '';
      for (let i = 0; i < bytes.length; i += 16384) {
        binary += String.fromCharCode(...bytes.subarray(i, i + 16384));
      }
      return btoa(binary);
    } catch {
      throw {code:'invalid_dns_files'};
    }
  }
  function choose(items, importing) {
    const select = node('select');
    select.append(new Option(label('choose'), ''));
    items.forEach((item, index) => select.append(new Option(account(item), String(index))));
    const pin = node('input');
    pin.type = 'text';
    pin.autocomplete = 'off';
    pin.spellcheck = false;
    pin.pattern = '[A-Fa-f0-9]{64}';
    select.required = pin.required = true;
    content.append(node('label', '', label('account'), select),
      node('p', 'hint', label('regionHint')), button('regionPreview', () => {
        if (!select.reportValidity()) return;
        const item = items[select.value];
        run({action:'region-preview', ids:[item.id], expected_accesses:[['file', item.revision]]});
      }), node('hr'), node('p', 'hint', label(importing ? 'importHint' : 'existing')),
      node('label', '', label('pin'), pin));
    const uploads = [];
    if (importing) {
      const fields = node('div', 'field-grid');
      for (const [key, limit, accept] of [['source', 8388608, '.yaml,.yml,.json'],
        ['selection', 1024, '.json'], ['pem', 262144, '.pem,.crt,.cer']]) {
        const input = node('input');
        input.type = 'file';
        input.required = true;
        input.accept = accept;
        fields.append(node('label', '', label(key), input));
        uploads.push({key, limit, input});
      }
      content.append(fields);
    }
    content.append(button('preview', () => {
      if (!select.reportValidity() || !pin.reportValidity() || uploads.some(u => !u.input.reportValidity())) return;
      const item = items[select.value];
      const body = {action:importing ? 'import-preview' : 'preview', ids:[item.id],
        expected_accesses:[['file', item.revision]], binding_sha256:pin.value};
      run(body, uploads.map(({key, limit, input}) => ({key, limit, file:input.files[0]})));
    }));
  }
  function details(item) {
    content.append(node('p', '', account(item.account)),
      node('p', '', item.transport === 'dot' ? 'DoT' : 'DoH', ' · ', node('code', '', item.server)));
    const hashes = [['pin', item.binding_sha256], ['ca', item.ca_sha256]];
    if (item.release_sha256) hashes.push(['regionRelease', item.release_sha256], ['regionPublisher', item.publisher_sha256]);
    for (const [key, hash] of hashes) {
      const code = node('code');
      for (let i = 0; i < hash.length; i += 16) code.append(hash.slice(i, i + 16), node('wbr'));
      content.append(node('p', 'hint', label(key), ' ', code));
    }
  }
  function regionReview(reply, body) {
    const {region:item, report} = reply;
    const previous = item.previous_revision ? 'v' + item.previous_revision + ' → ' : '';
    content.append(node('h3', '', item.country, ' · ', item.profile, ' · ', previous, 'v' + item.revision),
      node('p', '', item.warning[document.documentElement.lang] || item.warning.en));
    details(item);
    content.append(node('p', '', label('regionCases'), ' ', String(item.cases), ' × ', String(item.rounds)));
    if (report) {
      const {matched, queries, timeouts, latency_ms:latency, outcomes} = report.summary;
      message.textContent = label(report.profile.status === 'refused' ? 'regionRefused' : 'regionSaved');
      content.append(node('p', '', label('regionMatched'), ' ', matched + '/' + queries,
        ' · ', label('regionTimeouts'), ' ', String(timeouts), ' · p95 ', latency.p95 == null ? '—' : latency.p95 + ' ms'),
        node('code', '', Object.entries(outcomes).map(([outcome, count]) => outcome + ' ' + count).join(' · ')));
      if (report.profile.warnings?.length) content.append(node('p', '', label('regionWarning')));
      return;
    }
    const consent = node('input');
    consent.type = 'checkbox';
    const apply = button('regionApply', () => {
      if (consent.checked) run({...body, action:'region-apply', review:reply.review, confirm:true});
    });
    apply.disabled = true;
    consent.addEventListener('change', () => { apply.disabled = !consent.checked; });
    content.append(node('label', '', consent, ' ', label('regionConsent')),
      node('div', 'button-row', apply, button('cancel', reset)));
    timer = setTimeout(reset, 120000);
  }
  function review(reply, body) {
    const importing = !!reply.import_candidate;
    details(reply.import_candidate || reply.candidate);
    const {ids, expected_accesses, binding_sha256} = body;
    const request = importing ? {...body, action:'import-save'} :
      {action:'start', ids, expected_accesses, binding_sha256, confirm_dns:true};
    const consent = node('input');
    consent.type = 'checkbox';
    consent.required = true;
    const start = button(importing ? 'save' : 'start', () => {
      if (consent.reportValidity()) run({...request, review:reply.review, confirm:true});
    });
    start.disabled = true;
    consent.addEventListener('change', () => { start.disabled = !consent.checked; });
    content.append(node('label', '', consent, ' ', label(importing ? 'saveConsent' : 'consent')),
      node('div', 'button-row', start, button('cancel', reset)));
    timer = setTimeout(reset, 120000);
  }
  async function run(body, uploads = []) {
    if (root.inert || currentTab !== 'gateway') return;
    const id = ++generation;
    clearTimeout(timer);
    root.inert = true;
    content.replaceChildren();
    message.textContent = label('busy');
    try {
      for (const {key, file, limit} of uploads) {
        body[key] = await encode(file, key, limit);
        if (id !== generation) return;
      }
      const reply = await api('/api/personal/dns-gateway', body,
        body.action === 'region-apply' ? {timeoutMs:80000} : undefined);
      if (id !== generation) return;
      message.textContent = reply.saved ? label('saved') : '';
      if (reply.region) regionReview(reply, body);
      else if (reply.active) {
        const item = reply.active;
        message.textContent = label(item.current ? 'running' : 'changed');
        if (item.current) content.append(node('code', '', item.url));
        details(item);
        content.append(button('stop', () => run({action:'stop', listener:item.listener, confirm:true})));
      } else if (reply.import_candidate || reply.candidate) review(reply, body);
      else if (reply.accounts?.length) choose(reply.accounts, reply.import_available);
      else message.textContent = label(reply.occupied ? 'occupied' : reply.stopped ? 'stopped' : 'empty');
    } catch (error) {
      if (id !== generation) return;
      const code = error?.code;
      if (body.action.startsWith('region-')) {
        message.textContent = label(body.action === 'region-apply' && !code ? 'uncertain' : 'regionFailed');
      } else if (code === 'dns_folder_exists') message.textContent = label('existing');
      else if (body.action === 'import-save') message.textContent = label('uncertain');
      else if (code === 'invalid_dns_files') message.textContent = label('invalidFiles');
      else message.textContent = label(
        ['unsupported_dns_upstream', 'dns_upstream_mismatch'].includes(code) ? 'mismatch' : 'failed');
    } finally {
      if (id === generation) root.inert = false;
    }
  }
  for (const event of ['pwb:tab', 'pwb:language', 'pwb:vault-change']) document.addEventListener(event, reset);
  window.addEventListener('pagehide', reset);
  reset();
})();
