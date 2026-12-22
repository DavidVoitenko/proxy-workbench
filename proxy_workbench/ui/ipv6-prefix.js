// Files for a personal proxy on the owner's IPv6 prefix. This page never connects to the server.
(() => {
  'use strict';
  const root = document.getElementById('ipv6-prefix');
  if (!root) return;
  const path = '/api/ipv6-prefix';
  const own = key => 'workspace.ipv6Prefix.' + key;
  const text = (key, values) => t(own(key), values);
  const WARNINGS = {open_firewall_port: 'wFirewall', cleartext_password: 'wPassword', own_link_prefix_only: 'wNeighbours'};
  const ERRORS = {invalid_prefix: 'ePrefix', invalid_prefix_length: 'ePrefix', prefix_not_public: 'ePrefix',
    invalid_interface: 'eInterface', invalid_gateway: 'eGateway', no_free_block: 'ePrefix', plan_changed: 'eChanged',
    invalid_session: 'eSession', invalid_server: 'eServer'};
  let plan = null, busy = false;

  function node(tag, className = '', ...children) {
    const item = document.createElement(tag);
    if (className) item.className = className;
    item.append(...children);
    return item;
  }
  function said(tag, key, className = '') {
    const item = node(tag, className);
    item.dataset.i18n = key;
    item.textContent = t(key);
    return item;
  }
  function button(key, run, kind = 'light') {
    const item = said('button', key, 'button ' + kind);
    item.type = 'button';
    item.addEventListener('click', run);
    return item;
  }
  function field(name, placeholder = '', value = '') {
    const item = node('input');
    item.id = 'ipv6-prefix-' + name;
    item.type = 'text';
    item.autocomplete = 'off';
    item.spellcheck = false;
    item.placeholder = placeholder;
    item.value = value;
    return item;
  }
  function choice(name, values) {
    const item = node('select');
    item.id = 'ipv6-prefix-' + name;
    item.append(...values.map(([value, key]) => {
      const option = said('option', own(key));
      option.value = value;
      return option;
    }));
    return item;
  }
  const labelled = (key, item) => node('label', '', said('span', own(key)), item);

  const prefix = field('prefix', '2001:db8:1:2::/64'), card = field('interface', 'eth0', 'eth0');
  const router = field('gateway', 'fe80::1'), reach = choice('reach', [['ssh', 'ssh'], ['open', 'open']]);
  const mode = choice('mode', [['random', 'random'], ['rotate', 'rotate'], ['session', 'session']]);
  const show = button(own('show'), () => act({action: 'plan', prefix: prefix.value, interface: card.value,
    gateway: router.value, reach: reach.value, mode: mode.value}, drawPlan), 'primary');
  const notice = node('p', 'hint'), box = node('div');
  notice.setAttribute('role', 'status');
  notice.id = 'ipv6-prefix-notice';
  box.id = 'ipv6-prefix-plan';
  show.id = 'ipv6-prefix-show';
  root.replaceChildren(node('details', 'advanced-accordion', said('summary', own('title')), said('p', own('intro'), 'hint'),
    node('div', 'field-grid two', labelled('prefix', prefix), labelled('interface', card), labelled('gateway', router),
      labelled('reach', reach), labelled('mode', mode)), node('div', 'button-row', show), notice, box));

  async function act(payload, done) {
    if (busy) return;
    busy = show.disabled = true;
    notice.textContent = t('common.busy');
    try {
      const reply = await api(path, payload);
      notice.textContent = '';
      await done(reply);
    } catch (error) {
      notice.textContent = ERRORS[error.code] ? text(ERRORS[error.code]) : uiLabel('exitRotate.failed');
    } finally { busy = show.disabled = false; }
  }
  function drawPlan(reply) {
    plan = reply.plan;
    const tunnel = 'ssh -N -L 1080:127.0.0.1:1080 root@SERVER', run = "ssh root@SERVER 'sh -s' < install.sh";
    const address = field('address', '', reply.listen[0] === '127.0.0.1' ? '127.0.0.1' : ''), session = field('session');
    const line = node('code', 'catalog-sample');
    line.id = 'ipv6-prefix-entry';
    const save = button(own('save'), () => act({action: 'files', plan}, async ({files}) => {
      for (const [name, content] of Object.entries(files)) {
        await saveAsFallback(new Blob([content], {type: 'application/octet-stream'}), name);
      }
    }), 'primary');
    save.id = 'ipv6-prefix-save';
    const entry = button(own('entry'), () => act({action: 'entry', plan, address: address.value, session: session.value},
      reply => { line.textContent = reply.entry; }));
    entry.id = 'ipv6-prefix-line';
    box.replaceChildren(said('strong', own('changes')), node('p', 'hint', reply.pool),
      ...reply.network.map(command => node('code', 'catalog-sample', command)),
      ...reply.files.map(name => node('code', 'catalog-sample', name)),
      ...reply.warnings.filter(code => WARNINGS[code]).map(code => said('p', own(WARNINGS[code]), 'hint')),
      node('div', 'button-row', save), said('p', own('filesHint'), 'hint'), node('code', 'catalog-sample', run),
      said('strong', own('entryTitle')), said('p', own('entryHint'), 'hint'),
      ...(reply.listen[0] === '127.0.0.1' ? [said('p', own('tunnel'), 'hint'), node('code', 'catalog-sample', tunnel)] : []),
      node('div', 'field-grid two', labelled('address', address), labelled('sessionName', session)),
      node('div', 'button-row', entry), line);
  }
  for (const item of [prefix, card, router, reach, mode]) item.addEventListener('change', () => {
    plan = null;
    box.replaceChildren();
  });
})();
