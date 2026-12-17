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
  function choose(items) {
    const select = node('select');
    select.append(new Option(label('choose'), ''));
    items.forEach((item, index) => select.append(new Option(account(item), String(index))));
    const pin = node('input');
    pin.type = 'text';
    pin.autocomplete = 'off';
    pin.spellcheck = false;
    pin.pattern = '[A-Fa-f0-9]{64}';
    select.required = pin.required = true;
    content.append(node('p', 'hint', label('files')),
      node('div', 'field-grid', node('label', '', label('account'), select), node('label', '', label('pin'), pin)),
      button('preview', () => {
        if (!select.reportValidity() || !pin.reportValidity()) return;
        const item = items[select.value];
        run({action:'preview', ids:[item.id], expected_accesses:[['file', item.revision]], binding_sha256:pin.value});
      }));
  }
  function details(item) {
    content.append(node('p', '', account(item.account)),
      node('p', '', item.transport === 'dot' ? 'DoT' : 'DoH', ' · ', node('code', '', item.server)));
    for (const [key, hash] of [['pin', item.binding_sha256], ['ca', item.ca_sha256]]) {
      const code = node('code');
      for (let i = 0; i < hash.length; i += 16) code.append(hash.slice(i, i + 16), node('wbr'));
      content.append(node('p', 'hint', label(key), ' ', code));
    }
  }
  function review(reply, body) {
    details(reply.candidate);
    const consent = node('input');
    consent.type = 'checkbox';
    consent.required = true;
    const start = button('start', () => {
      if (consent.reportValidity()) run({...body, action:'start', review:reply.review, confirm:true, confirm_dns:true});
    });
    start.disabled = true;
    consent.addEventListener('change', () => { start.disabled = !consent.checked; });
    content.append(node('label', '', consent, ' ', label('consent')),
      node('div', 'button-row', start, button('cancel', reset)));
    timer = setTimeout(reset, 120000);
  }
  async function run(body) {
    if (root.inert || currentTab !== 'gateway') return;
    const id = ++generation;
    clearTimeout(timer);
    root.inert = true;
    content.replaceChildren();
    message.textContent = label('busy');
    try {
      const reply = await api('/api/personal/dns-gateway', body);
      if (id !== generation) return;
      message.textContent = '';
      if (reply.active) {
        const item = reply.active;
        message.textContent = label(item.current ? 'running' : 'changed');
        if (item.current) content.append(node('code', '', item.url));
        details(item);
        content.append(button('stop', () => run({action:'stop', listener:item.listener, confirm:true})));
      } else if (reply.candidate) review(reply, body);
      else if (reply.accounts?.length) choose(reply.accounts);
      else message.textContent = label(reply.occupied ? 'occupied' : reply.stopped ? 'stopped' : 'empty');
    } catch (error) {
      if (id === generation) message.textContent = label(
        ['unsupported_dns_upstream', 'dns_upstream_mismatch'].includes(error?.code) ? 'mismatch' : 'failed');
    } finally {
      if (id === generation) root.inert = false;
    }
  }
  for (const event of ['pwb:tab', 'pwb:language', 'pwb:vault-change']) document.addEventListener(event, reset);
  window.addEventListener('pagehide', reset);
  reset();
})();
