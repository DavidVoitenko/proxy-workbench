(() => {
  'use strict';
  const root = document.getElementById('corporate-pac');
  if (!root) return;
  const label = key => uiLabel('pacPort.' + key);
  const post = body => api('/api/personal/corporate-pac', body);
  const account = item => [item.proxy, item.id, 'v' + item.revision].join(' · ');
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

  const content = node('div'), message = node('p', 'hint');
  message.setAttribute('role', 'status');
  let generation = 0, timer;
  function reset() {
    ++generation;
    clearTimeout(timer);
    root.inert = false;
    message.textContent = '';
    content.replaceChildren();
    root.replaceChildren(node('div', 'card-title', node('h2', '', label('title')),
      button('open', () => run({action:'status'}))), node('p', 'hint', label('scope')), message, content);
  }

  function choose(items) {
    const select = node('select'), pin = node('input'), hosts = node('textarea'), seconds = node('input');
    select.append(new Option(label('choose'), ''));
    items.forEach((item, index) => select.append(new Option(account(item), String(index))));
    select.required = pin.required = hosts.required = seconds.required = true;
    Object.assign(pin, {type:'text', autocomplete:'off', spellcheck:false, pattern:'[A-Fa-f0-9]{64}'});
    Object.assign(hosts, {rows:3, autocomplete:'off', spellcheck:false, maxLength:64 * 254});
    Object.assign(seconds, {type:'number', step:'1', min:'1', max:'900', value:'120'});
    const preview = button('preview', () => {
      if (![select, pin, hosts, seconds].every(field => field.reportValidity())) return;
      const item = items[select.value];
      const names = hosts.value.split(/\r?\n/).map(s => s.trim()).filter(Boolean);
      run({action:'preview', ids:[item.id], expected_accesses:[['file', item.revision]],
        confirm_sha256:pin.value, confirm_owned_host:names, seconds:Number(seconds.value)});
    });
    content.append(node('p', 'hint', label('files')),
      node('label', '', label('proxy'), select), node('label', '', label('hash'), pin),
      node('div', 'field-grid two', node('label', '', label('hosts'), hosts),
        node('label', '', label('seconds'), seconds)), preview);
  }

  function details(item, hash) {
    const code = node('code');
    for (let i = 0; i < hash.length; i += 16) code.append(hash.slice(i, i + 16), node('wbr'));
    content.append(node('p', '', account(item)), node('p', 'hint', label('hash'), ' ', code));
    if (item.proxy.startsWith('http://')) content.append(node('p', 'hint', label('insecure')));
  }

  function review(body, reply) {
    details(reply.account, reply.pac_sha256);
    const list = node('ol');
    for (const row of reply.rows) list.append(node('li', '', node('code', '',
      'CONNECT ' + body.confirm_owned_host[row.position - 1] + ':443'), ' · ', label('line'), ' ', row.rule_line));
    const consent = node('input');
    consent.type = 'checkbox';
    const start = button('start', () => {
      if (consent.checked) run({...body, action:'start', review:reply.review, confirm:true, confirm_pac:true});
    });
    start.disabled = true;
    consent.addEventListener('change', () => { start.disabled = !consent.checked; });
    content.append(list, node('p', '', label('seconds'), ' · ', body.seconds),
      node('label', '', consent, ' ', label('confirm')), node('div', 'button-row', start, button('cancel', reset)));
    timer = setTimeout(reset, 120000);
  }

  function active(item, id) {
    const remaining = node('p', 'hint', label('remaining'), ' · ', item.remaining);
    message.textContent = label('running');
    content.append(node('code', '', item.url), remaining,
      button('stop', () => run({action:'stop', listener:item.listener, confirm:true})));
    details(item.account, item.pac_sha256);
    // Keep the stop button and its focus stable. Never follow a replacement.
    async function update() {
      try {
        const reply = await post({action:'status'});
        if (id !== generation) return;
        if (reply.active?.listener !== item.listener) {
          content.replaceChildren();
          message.textContent = label('ended');
          return;
        }
        remaining.textContent = label('remaining') + ' · ' + reply.active.remaining;
        timer = setTimeout(update, 1000);
      } catch {
        if (id === generation) message.textContent = label('failed');
      }
    }
    timer = setTimeout(update, 1000);
  }

  async function run(body) {
    if (root.inert || currentTab !== 'gateway') return;
    const id = ++generation;
    clearTimeout(timer);
    root.inert = true;
    message.textContent = '';
    content.replaceChildren();
    try {
      const reply = await post(body);
      if (id !== generation) return;
      if (reply.active) active(reply.active, id);
      else if (reply.review) review(body, reply);
      else if (reply.accounts?.length) choose(reply.accounts);
      else message.textContent = label(reply.occupied ? 'busy' : reply.stopped ? 'stopped' :
        reply.ended ? 'ended' : 'empty');
    } catch (error) {
      if (id === generation) message.textContent = label(error?.code === 'busy' ? 'busy' : 'failed');
    } finally {
      if (id === generation) root.inert = false;
    }
  }

  for (const event of ['pwb:tab', 'pwb:language', 'pwb:vault-change', 'pwb:personal-change']) {
    document.addEventListener(event, reset);
  }
  window.addEventListener('pagehide', reset);
  reset();
})();
