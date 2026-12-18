(() => {
  'use strict';
  const root = document.getElementById('corporate-pac');
  if (!root) return;
  const label = (key, values) => uiLabel('pacPort.' + key, values);
  const post = body => api('/api/personal/corporate-pac', body);
  const account = item => item.spn ? [label('kerberos'), item.proxy, item.spn].join(' · ') :
    [item.proxy, item.id, 'v' + item.revision].join(' · ');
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

  const lines = field => field.value.split(/\r?\n/).map(s => s.trim()).filter(Boolean);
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

  function choose(items, windows = false) {
    const select = node('select'), pin = node('input'), hosts = node('textarea'), seconds = node('input');
    const proxy = node('input'), spn = node('input'), mutual = node('input');
    const identity = node('div');
    if (windows) {
      mutual.type = 'checkbox';
      for (const field of [proxy, spn]) Object.assign(field, {type:'text', required:true,
        autocomplete:'off', spellcheck:false, maxLength:512});
      identity.append(node('h3', '', label('kerberos')), node('label', '', label('tlsProxy'), proxy),
        node('label', '', label('spn'), spn),
        node('label', '', mutual, ' ', label('requireMutual')), node('p', 'hint', label('mutualHint')));
    } else identity.append(node('label', '', label('proxy'), select));
    select.append(new Option(label('choose'), ''));
    items.forEach((item, index) => select.append(new Option(account(item), String(index))));
    select.required = pin.required = hosts.required = seconds.required = true;
    Object.assign(pin, {type:'text', autocomplete:'off', spellcheck:false, pattern:'[A-Fa-f0-9]{64}'});
    Object.assign(hosts, {rows:3, autocomplete:'off', spellcheck:false, maxLength:64 * 254});
    Object.assign(seconds, {type:'number', step:'1', min:'1', max:'900', value:'120'});
    const direct = node('input'), exceptions = node('div'), names = hosts.cloneNode();
    direct.type = 'checkbox';
    direct.addEventListener('change', () => {
      exceptions.replaceChildren();
      names.value = '';
      if (direct.checked) exceptions.append(node('p', 'hint', label('directRisk')),
        node('label', '', label('directHosts'), names));
    });
    const preview = button('preview', () => {
      const fields = windows ? [proxy, spn] : [select];
      if (![...fields, pin, hosts, seconds].every(field => field.reportValidity())) return;
      const owned = lines(hosts);
      const body = {action:'preview', confirm_sha256:pin.value, confirm_owned_host:owned,
        seconds:Number(seconds.value)};
      if (windows) Object.assign(body, {approved_proxy:proxy.value, confirm_kerberos_spn:spn.value,
        require_kerberos_mutual:mutual.checked});
      else {
        const item = items[select.value];
        Object.assign(body, {ids:[item.id], expected_accesses:[['file', item.revision]]});
      }
      if (direct.checked) {
        if (!names.reportValidity()) return;
        // Never silently drop a duplicate or unmatched exception.
        const positions = lines(names).map(name => owned.indexOf(name) + 1);
        if (!positions.length || positions.includes(0) || new Set(positions).size !== positions.length) {
          message.textContent = label('failed');
          return;
        }
        body.pac_direct_positions = positions.sort((a, b) => a - b);
      }
      run(body);
    });
    content.append(node('p', 'hint', label('files')),
      identity, node('label', '', label('hash'), pin),
      node('div', 'field-grid two', node('label', '', label('hosts'), hosts),
        node('label', '', label('seconds'), seconds)),
      node('label', '', direct, ' ', label('enableDirect')), exceptions, preview);
  }

  function rotation(restore) {
    content.replaceChildren(node('h3', '', label(restore ? 'restore' : 'rotate')),
      node('p', 'hint', label('rotationScope')));
    message.textContent = '';
    const field = (tag, props) => Object.assign(node(tag), {autocomplete:'off', spellcheck:false,
      required:true}, props);
    const proxy = () => field('input', {type:'url', maxLength:512,
      pattern:'https?://[a-z0-9.\\-]+:[0-9]+', placeholder:'https://proxy.corp.example:8443'});
    const pin = () => field('input', {pattern:'[A-Fa-f0-9]{64}'});
    const names = required => field('textarea', {required, rows:2, maxLength:64 * 254});
    const oldProxy = proxy(), nextProxy = proxy(), oldPin = pin(), nextPin = pin();
    const file = field('input', {type:'file', accept:'.pac'});
    const hosts = names(true), before = names(false), after = names(false);
    const pair = (left, first, right, second) => node('div', 'field-grid two',
      node('label', '', label(left), first), node('label', '', label(right), second));
    content.append(pair('oldProxy', oldProxy, 'oldPin', oldPin),
      pair('newProxy', nextProxy, restore ? 'backupPin' : 'newPin', nextPin));
    if (!restore) content.append(node('label', '', label('newFile'), file));
    content.append(node('label', '', label('hosts'), hosts), pair('oldDirect', before, 'newDirect', after));
    const preview = button('preview', async () => {
      if (![...content.querySelectorAll('input,textarea')].every(el => el.reportValidity())) return;
      const owned = lines(hosts);
      const positions = field => lines(field).map(name => owned.indexOf(name) + 1).sort((a, b) => a - b);
      const body = {action:'rotation-preview', restore, expect_proxy:oldProxy.value, approved_proxy:nextProxy.value,
        expect_pac_sha256:oldPin.value.toLowerCase(), confirm_sha256:nextPin.value.toLowerCase(),
        confirm_owned_host:owned, previous_direct_positions:positions(before), direct_positions:positions(after)};
      const id = generation;
      root.inert = true;
      try {
        if (!restore) {
          const source = file.files[0];
          if (!source.size || source.size > 65536) throw new Error();
          const bytes = new Uint8Array(await source.arrayBuffer());
          let binary = '';
          for (const byte of bytes) binary += String.fromCharCode(byte);
          body.pac_base64 = btoa(binary);
        }
      } catch {
        if (id === generation) message.textContent = label('rotationFailed');
        return;
      } finally {
        if (id === generation) root.inert = false;
      }
      if (id === generation) run(body);
    });
    content.append(node('div', 'button-row', preview, button('cancel', reset)));
  }

  function rotationResult(body, reply) {
    if (reply.pac_sha256 !== body.confirm_sha256) throw new Error();
    if (body.action === 'rotation-apply') {
      if (!reply.applied || reply.backup_sha256 !== body.expect_pac_sha256) throw new Error();
      message.textContent = label(body.restore ? 'restored' : 'updated');
      content.append(node('p', '', label('hash'), ' ', digest(reply.pac_sha256)),
        node('p', '', label('backupPin'), ' ', digest(reply.backup_sha256)),
        button('restore', () => rotation(true)));
      return;
    }
    if (!reply.review || reply.previous_pac_sha256 !== body.expect_pac_sha256 ||
        reply.rows.length !== body.confirm_owned_host.length) throw new Error();
    const endpoint = (key, address, pin) => node('div', '', node('h3', '', label(key)),
      node('code', '', address), node('p', 'hint', 'SHA-256 ', digest(pin)));
    content.append(node('div', 'field-grid two',
      endpoint('oldProxy', body.expect_proxy, reply.previous_pac_sha256),
      endpoint('newProxy', body.approved_proxy, reply.pac_sha256)));
    if ([body.expect_proxy, body.approved_proxy].some(url => url.startsWith('http://'))) {
      content.append(node('p', 'hint', label('insecure')));
    }
    if (body.previous_direct_positions.length || body.direct_positions.length) {
      content.append(node('p', 'hint', label('directRisk')));
    }
    const route = (address, line, direct) => !line ? '—' :
      [direct ? 'DIRECT' : address.startsWith('https://') ? 'HTTPS' : 'PROXY', label('line'), line].join(' ');
    const list = node('ol');
    reply.rows.forEach((row, i) => {
      if (row.position !== i + 1 || row.action !== 'allow') throw new Error();
      list.append(node('li', '', node('code', '', 'CONNECT ' + body.confirm_owned_host[i] + ':443'), ' · ',
        route(body.expect_proxy, row.previous_rule_line, row.previous_route === 'direct'), ' → ',
        route(body.approved_proxy, row.rule_line, row.route === 'direct')));
    });
    const check = node('input');
    check.type = 'checkbox';
    const apply = button('install', () => {
      if (check.checked) run({...body, action:'rotation-apply', review:reply.review, confirm:true});
    });
    apply.disabled = true;
    check.addEventListener('change', () => { apply.disabled = !check.checked; });
    content.append(list, node('label', '', check, ' ', label('rotateConsent')),
      node('div', 'button-row', apply, button('cancel', reset)));
    timer = setTimeout(reset, 120000);
  }

  function digest(hash) {
    const code = node('code');
    for (let i = 0; i < hash.length; i += 16) code.append(hash.slice(i, i + 16), node('wbr'));
    return code;
  }

  function details(item, hash) {
    content.append(node('p', '', account(item)), node('p', 'hint', label('hash'), ' ', digest(hash)));
    if (item.proxy.startsWith('http://')) content.append(node('p', 'hint', label('insecure')));
  }

  function sameService(body, reply) {
    return reply.account.proxy === body.approved_proxy && reply.account.spn === body.confirm_kerberos_spn &&
      reply.require_kerberos_mutual === body.require_kerberos_mutual;
  }

  function review({pac_direct_positions: positions = [], ...body}, reply) {
    const windows = 'approved_proxy' in body;
    if ((windows && !sameService(body, reply)) ||
        reply.rows.length !== body.confirm_owned_host.length ||
        reply.rows.some((row, i) => row.position !== i + 1 ||
          (row.route ?? 'proxy') !== (positions.includes(i + 1) ? 'direct' : 'proxy'))) {
      throw new Error('invalid PAC review');
    }
    details(reply.account, reply.pac_sha256);
    const proxyRoute = reply.account.proxy.startsWith('https://') ? 'HTTPS' : 'PROXY';
    const list = node('ol'), approvals = [];
    if (positions.length) content.append(node('p', 'hint', label('directRisk')));
    for (const row of reply.rows) {
      const host = body.confirm_owned_host[row.position - 1];
      const isDirect = row.route === 'direct';
      const entry = node('li', '', node('code', '', 'CONNECT ' + host + ':443'), ' · ',
        node('strong', '', isDirect ? 'DIRECT' : proxyRoute), ' · ', label('line'), ' ', row.rule_line);
      if (windows || isDirect) {
        const check = node('input');
        check.type = 'checkbox';
        approvals.push({check, position:row.position});
        entry.append(node('label', '', check, ' ', label(isDirect ? 'allowDirect' : 'allowProxy'), ' ', host));
      }
      list.append(entry);
    }
    const consent = node('input'), kerberos = node('input');
    consent.type = kerberos.type = 'checkbox';
    const checks = [consent, ...approvals.map(row => row.check)];
    if (windows) checks.push(kerberos);
    const ready = () => checks.every(field => field.checked);
    const start = button('start', () => {
      if (!ready()) return;
      const request = {...body, action:'start', review:reply.review, confirm:true, confirm_pac:true};
      if (positions.length) request.pac_confirm_direct_positions = positions;
      if (windows) {
        request.confirm_kerberos = true;
        request.pac_confirm_proxy_positions = approvals.map(row => row.position).filter(i => !positions.includes(i));
      }
      run(request);
    });
    start.disabled = true;
    for (const field of checks) {
      field.addEventListener('change', () => { start.disabled = !ready(); });
    }
    content.append(list, node('p', '', label('seconds'), ' · ', body.seconds),
      node('label', '', consent, ' ', label('confirm')));
    if (windows) content.append(node('label', '', kerberos, ' ', label('allowKerberos'), ' ', reply.account.spn,
      '. ', label(reply.require_kerberos_mutual ? 'mutualRequired' : 'mutualOptional')));
    content.append(node('div', 'button-row', start, button('cancel', reset)));
    timer = setTimeout(reset, 120000);
  }

  function active(item, id, key) {
    const remaining = node('p', 'hint', label('remaining'), ' · ', item.remaining);
    const checks = node('p', 'hint');
    checks.setAttribute('role', 'status');
    function showChecks({verified, failed}) {
      const text = verified || failed ? label('mutualResults', {verified, failed}) +
        (failed ? ' ' + label('mutualRefused') : '') : label('mutualPending');
      if (checks.textContent !== text) checks.textContent = text;
    }
    message.textContent = label('running');
    content.append(node('code', '', item.url), remaining,
      button('stop', () => run({action:'stop', listener:item.listener, confirm:true})));
    let keyField;
    if (item.account.spn) {
      content.append(node('p', '', label(item.require_kerberos_mutual ? 'mutualRequired' : 'mutualOptional')));
      if (item.require_kerberos_mutual) {
        showChecks(item.mutual_checks);
        content.append(checks);
      }
      if (key) {
        const secret = node('input');
        Object.assign(secret, {readOnly:true, autocomplete:'off', spellcheck:false, value:key});
        keyField = node('label', '', label('localKey'), secret);
        content.append(keyField);
      } else content.append(node('p', 'hint', label('keyHidden')));
    }
    if (item.direct_count) content.append(node('p', '', label('directCount'), ' · ', item.direct_count),
      node('p', 'hint', label('directRisk')));
    details(item.account, item.pac_sha256);
    // Keep the stop button and its focus stable. Never follow a replacement.
    async function update() {
      try {
        const reply = await post({action:'status'});
        if (id !== generation) return;
        if (reply.active?.listener !== item.listener ||
            reply.active.require_kerberos_mutual !== item.require_kerberos_mutual) {
          content.replaceChildren();
          message.textContent = label('ended');
          return;
        }
        remaining.textContent = label('remaining') + ' · ' + reply.active.remaining;
        if (item.require_kerberos_mutual) showChecks(reply.active.mutual_checks);
        timer = setTimeout(update, 1000);
      } catch {
        if (id === generation) {
          keyField?.replaceWith(node('p', 'hint', label('keyHidden')));
          message.textContent = label('failed');
        }
      }
    }
    timer = setTimeout(update, 1000);
  }

  async function run(body) {
    if (root.inert || currentTab !== 'gateway') return;
    const rotating = body.action.startsWith('rotation-');
    const id = ++generation;
    clearTimeout(timer);
    root.inert = true;
    message.textContent = '';
    if (body.action !== 'rotation-preview') content.replaceChildren();
    try {
      const reply = await post(body);
      if (id !== generation) return;
      if (rotating) {
        content.replaceChildren();
        rotationResult(body, reply);
      } else if (reply.active) {
        if ('approved_proxy' in body && !sameService(body, reply.active)) throw new Error();
        active(reply.active, id, reply.local_key);
      } else if (reply.review) review(body, reply);
      else if (reply.accounts) {
        content.append(node('div', 'button-row', button('rotate', () => rotation(false)),
          button('restore', () => rotation(true))));
        if (reply.kerberos) content.append(button('kerberos', () => {
          content.replaceChildren();
          choose([], true);
        }));
        if (reply.accounts.length) choose(reply.accounts);
        else content.append(node('p', 'hint', label('empty')));
      }
      else message.textContent = label(reply.occupied ? 'busy' : reply.stopped ? 'stopped' :
        reply.ended ? 'ended' : 'empty');
    } catch (error) {
      if (id === generation) message.textContent = label(error?.code === 'busy' ? 'busy' :
        rotating ? 'rotationFailed' : 'approved_proxy' in body ? 'kerberosFailed' : 'failed');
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
