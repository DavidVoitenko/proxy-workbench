(() => {
  'use strict';
  const personal = document.getElementById('personal-proxies');
  if (!personal || document.getElementById('personal-ca-panel')) return;

  const label = key => uiLabel('caDesk.' + key);
  const post = payload => api('/api/personal-ca-panel', payload, {timeoutMs:15000});
  function node(tag, name, ...children) {
    const element = document.createElement(tag);
    if (name) element.className = name;
    element.append(...children);
    return element;
  }
  function button(key, click) {
    const el = node('button', 'button light compact', label(key));
    el.type = 'button';
    el.addEventListener('click', click);
    return el;
  }
  function field(key, type = 'text') {
    const input = node('input');
    input.type = type;
    input.autocomplete = 'off';
    input.spellcheck = false;
    input.required = true;
    input.maxLength = 2048;
    input.autocapitalize = 'none';
    return {input, row:node('label', '', label(key), input)};
  }

  // Reject other file types and combined key/certificate exports before POST.
  // Check DER framing too, so relabelling a key as CERTIFICATE is insufficient.
  // The backend verifies the full X.509 object and its signature independently.
  async function publicFile(file) {
    if (!file || file.size < 1 || file.size > 16384) throw {code:'certificates_only'};
    try {
      const bytes = new Uint8Array(await file.arrayBuffer());
      if (bytes.length !== file.size || bytes.some(byte => byte > 127)) throw new Error();
      const text = new TextDecoder().decode(bytes);
      const block = /^-----BEGIN CERTIFICATE-----\r?\n([A-Za-z0-9+/=\r\n]+)\r?\n-----END CERTIFICATE-----(?:\r?\n)?$/.exec(text);
      if (!block) throw new Error();
      const data = block[1].replace(/[\r\n]/g, '');
      const der = atob(data);
      if (btoa(der) !== data) throw new Error();
      let pos = 0;
      function part(tag) {
        if (der.charCodeAt(pos++) !== tag) throw new Error();
        let size = der.charCodeAt(pos++);
        if (size > 127) {
          const count = size - 128;
          if (!count || count > 2) throw new Error();
          size = 0;
          for (let i = 0; i < count; ++i) size = 256 * size + der.charCodeAt(pos++);
        }
        if (!size || pos + size > der.length) throw new Error();
        return pos + size;
      }
      if (part(0x30) !== der.length) throw new Error();
      pos = part(0x30); // TBSCertificate
      pos = part(0x30); // signatureAlgorithm
      if (part(0x03) !== der.length) throw new Error();
      return text;
    } catch {
      throw {code:'certificates_only'};
    }
  }

  const root = node('section', 'card');
  root.id = 'personal-ca-panel';
  const title = node('h2');
  const toggle = button('open', () => opened ? reset() : open());
  const message = node('p', 'hint');
  message.setAttribute('role', 'status');
  const content = node('div');
  root.append(node('div', 'card-title', title, toggle), message, content);
  personal.before(root);
  let generation = 0, opened = false, review = '', timer;

  function forget() {
    clearTimeout(timer);
    const old = review;
    review = '';
    if (old) post({action:'cancel', review:old}).catch(() => {});
  }
  function reset() {
    ++generation;
    forget();
    opened = false;
    content.replaceChildren();
    content.inert = false;
    title.textContent = label('title');
    message.textContent = label('hint');
    toggle.textContent = label('open');
    toggle.setAttribute('aria-expanded', 'false');
  }
  function open() {
    forget();
    opened = true;
    toggle.textContent = label('close');
    toggle.setAttribute('aria-expanded', 'true');
    run(() => ({action:'status'}));
  }
  function errorKey(code) {
    if (['approval_changed','stale_review'].includes(code)) return 'stale';
    if (['origin_mismatch','pem_pin_mismatch','confirmation_required'].includes(code)) return 'mismatch';
    if (code === 'invalid_origin') return 'badSite';
    if (code === 'ca_unavailable') return 'unavailable';
    if (code === 'certificate_outside_validity') return 'dates';
    if (['certificates_only','invalid_ca_chain','ca_required','invalid_certificate',
         'ca_signing_not_allowed','ca_load_failed'].includes(code)) return 'badFile';
    return 'failed';
  }
  async function run(make, feedback) {
    if (content.inert || !opened || currentTab !== 'sources') return;
    const seq = ++generation;
    content.inert = true;
    message.textContent = label('busy');
    try {
      const body = await make();
      if (seq !== generation) return;
      const reply = await post(body);
      if (seq !== generation) {
        if (reply?.review) post({action:'cancel', review:reply.review}).catch(() => {});
        return;
      }
      if (reply?.ok !== true) throw (reply || {});
      content.replaceChildren();
      message.textContent = label(feedback || 'hint');
      current(reply.current);
      if (reply.candidate) confirmCandidate(reply);
      else choose();
    } catch (error) {
      if (seq !== generation) return;
      forget();
      content.replaceChildren(button('refresh', open));
      message.textContent = label(errorKey(error?.code));
    } finally {
      if (seq === generation) content.inert = false;
    }
  }

  function details(item) {
    const list = node('dl');
    function entry(key, value) {
      if (!value) return;
      const code = node('code');
      for (let start = 0; start < value.length; start += 24) {
        if (start) code.append(node('wbr'));
        code.append(value.slice(start, start + 24));
      }
      list.append(node('dt', '', label(key)), node('dd', '', code));
    }
    entry('site', item.origin);
    if (!item.origin) entry('scope', item.origin_sha256);
    entry('pemHash', item.pem_sha256);
    entry('certHash', item.ca_sha256);
    entry('from', item.not_before);
    entry('until', item.not_after);
    return list;
  }
  function current(item) {
    if (!item) {
      content.append(node('p', '', label('off')));
      return;
    }
    content.append(node('h3', '', label(item.valid ? 'active' : 'invalid')),
      node('p', 'hint', label(item.source === 'import' ? 'snapshot' : 'legacy')), details(item));
    if (item.valid) {
      content.append(node('p', 'hint', label('how')),
        button('go', () => personal.scrollIntoView({block:'start'})));
    }
    content.append(button('revoke', () => {
      if (!window.confirm(label('revokeNotice') + '\n' + (item.origin || item.origin_sha256) +
                          '\n' + item.pem_sha256)) return;
      forget();
      run(() => ({action:'revoke', approval:item.approval, confirm:true}), 'revoked');
    }));
  }
  function choose() {
    const site = field('site');
    site.input.placeholder = 'https://service.example:8443';
    const pem = field('file', 'file');
    pem.input.accept = '.pem,.crt,.cer';
    content.append(node('h3', '', label('new')), node('p', 'hint', label('fileHint')),
      node('div', 'field-grid', site.row, pem.row),
      node('div', 'button-row', button('preview', () => {
        if (!site.input.reportValidity() || !pem.input.reportValidity()) return;
        const origin = site.input.value, file = pem.input.files[0];
        pem.input.value = '';
        run(async () => {
          if (!/^https:\/\/(?:[a-z0-9.-]+|\[[0-9a-f:]+\])(?::\d{1,5})?\/?$/i.test(origin)) {
            throw {code:'invalid_origin'};
          }
          return {action:'preview', origin, pem:await publicFile(file)};
        });
      }), button('refresh', open)));
  }
  function confirmCandidate(reply) {
    review = reply.review;
    const site = field('again');
    const pin = field('pin');
    pin.input.pattern = '[A-Fa-f0-9]{64}';
    const consent = field('consent', 'checkbox');
    const action = reply.operation;
    const confirmButton = button(action, () => {
      if (!site.input.reportValidity() || !pin.input.reportValidity() ||
          !consent.input.reportValidity()) return;
      if (site.input.value !== reply.candidate.origin ||
          pin.input.value.toLowerCase() !== reply.candidate.pem_sha256) {
        forget();
        content.replaceChildren(button('refresh', open));
        message.textContent = label('mismatch');
        return;
      }
      if (action === 'replace' && !window.confirm(label('replaceNotice') + '\n' + reply.candidate.origin +
                                                 '\n' + reply.candidate.pem_sha256)) return;
      const body = {action, review, confirm:true, confirm_origin:site.input.value,
                    confirm_sha256:pin.input.value};
      clearTimeout(timer);
      review = '';
      run(() => body, 'saved');
    });
    timer = setTimeout(() => {
      if (review !== reply.review) return;
      forget();
      content.replaceChildren(button('refresh', open));
      message.textContent = label('stale');
    }, reply.seconds * 1000);
    content.append(node('h3', '', label('proposed')), details(reply.candidate),
      node('p', 'hint', label('verify')), node('div', 'field-grid', site.row, pin.row),
      consent.row, node('div', 'button-row', confirmButton, button('cancel', open)));
    queueMicrotask(() => { if (site.input.isConnected) site.input.focus(); });
  }
  for (const event of ['pwb:tab','pwb:language','pwb:vault-change']) document.addEventListener(event, reset);
  window.addEventListener('pagehide', reset);
  reset();
})();
