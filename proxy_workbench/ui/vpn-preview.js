(() => {
  'use strict';
  const anchor = document.getElementById('personal-providers');
  if (!anchor) return;
  const root = document.createElement('section');
  root.id = 'vpn-preview';
  root.className = 'card';
  anchor.after(root);
  const title = key => uiLabel('vpn.' + key);
  const post = data => api('/api/personal/vpn-preview', data, {timeoutMs:30000});
  function node(tag, name, ...children) {
    const element = document.createElement(tag);
    if (name) element.className = name;
    element.append(...children);
    return element;
  }
  function button(label, fn) {
    const control = node('button', 'button light', label);
    control.type = 'button';
    control.addEventListener('click', fn);
    return control;
  }
  function checkbox(text) {
    const input = node('input');
    input.type = 'checkbox';
    input.autocomplete = 'off';
    return {input, label:node('label', 'check-label', input, node('span', '', text))};
  }
  const hint = text => node('p', 'hint', text);
  let generation = 0;
  function reset() {
    generation++;
    root.replaceChildren(button(title('open'), load));
  }
  async function load() {
    const current = ++generation;
    const message = hint(uiLabel('provider.loading'));
    message.setAttribute('role', 'status');
    const details = node('div');
    root.replaceChildren(node('div', 'card-title', node('h2', '', title('title')),
      node('div', 'button-row', button(uiLabel('traffic.refresh'), load),
        button(uiLabel('personal.close'), reset))), hint(title('off')), hint(title('use')), details, message);
    let status;
    try {
      status = await post({action:'status'});
    } catch {
      message.textContent = title('failed');
      return;
    }
    if (current !== generation) return;
    message.textContent = '';
    details.append(hint(title('core') + ' · ' + (status.core.ok ? status.core.version : title('notInstalled'))));
    const devices = node('div'), secretLink = node('div');
    let removing = false;
    async function revoke(id) {
      if (removing || current !== generation || !confirm(title('revokeConfirm'))) return;
      removing = true;
      secretLink.replaceChildren();
      try {
        const remaining = await post(id ? {action:'revoke',id,confirm:true} : {action:'revoke-all',confirm:true});
        if (current === generation) drawDevices(remaining);
      } catch {
        message.textContent = title('failed');
      } finally {
        removing = false;
      }
    }
    function drawDevices(data) {
      devices.replaceChildren(node('h3', '', title('devices')), hint(title('localNote')));
      const active = data.served.filter(item => item.grant.state === 'active');
      if (!active.length) devices.append(hint(title('noDevices')));
      for (const {grant, kind} of active) {
        const expires = new Date(grant.expires_at * 1000).toLocaleString(lang);
        const cut = grant.id.slice(-8);
        devices.append(node('div', 'button-row', node('code', '', cut),
          hint(kind + ' · ' + title('expires') + ' ' + expires),
          button(title('revoke') + ' · ' + cut, () => revoke(grant.id))));
      }
      if (data.listening) devices.append(button(title('revokeAll'), () => revoke(null)));
    }
    drawDevices(status.devices);
    details.append(devices, secretLink);
    if (!status.candidates.length) {
      details.append(hint(title('noEntries')));
      return;
    }
    const selected = new Map(), trust = checkbox(title('allow')), include = checkbox(uiLabel('personal.includePasswords'));
    const output = node('select'), count = hint(''), controls = node('div');
    output.append(new Option('sing-box JSON', 'sing-box'), new Option('Clash YAML', 'clash'),
      new Option(title('links'), 'links'), new Option(title('links') + ' · Base64', 'base64'));
    const check = button(title('check'), () => submit('check'));
    const download = button(title('download'), () => submit('export'));
    const issue = button(title('issue'), () => submit('issue'));
    const minutes = node('input');
    minutes.type = 'number';
    minutes.min = '1';
    minutes.max = '1440';
    minutes.value = '15';
    minutes.step = '1';
    const choices = node('div','imp-counters');
    function update() {
      const confirmed = trust.input.checked && selected.size && selected.size <= 30;
      download.disabled = issue.disabled = !confirmed;
      check.disabled = !confirmed || !status.core.ok;
      count.textContent = uiLabel('personal.selected') + ' ' + selected.size + ' / 30';
    }
    const boxes = [];
    for (const candidate of status.candidates) {
      const {id, revision, storage, country, provider, latency_ms} = candidate;
      const label = [provider, country, id.slice(-10),
        Number.isFinite(latency_ms) ? Math.round(latency_ms) + ' ' + t('unit.ms') : ''].filter(Boolean).join(' · ');
      const entry = checkbox(label);
      entry.input.addEventListener('change', () => {
        if (entry.input.checked) selected.set(id, {id, revision, storage});
        else selected.delete(id);
        trust.input.checked = include.input.checked = false;
        for (const box of boxes) box.disabled = selected.size >= 30 && !box.checked;
        message.textContent = '';
        update();
      });
      boxes.push(entry.input);
      choices.append(entry.label);
    }
    trust.input.addEventListener('change', update);
    output.addEventListener('change', () => { include.input.checked = false; });
    async function submit(action) {
      if (current !== generation || controls.inert || !trust.input.checked || !selected.size || selected.size > 30) return;
      const body = {action, selection:[...selected.values()], confirm:true};
      if (action === 'export' || action === 'issue') {
        if (action === 'issue') {
          if (!minutes.reportValidity() || !Number.isInteger(minutes.valueAsNumber)) return;
          body.minutes = minutes.valueAsNumber;
        }
        if (!confirm(title(action === 'issue' ? 'grantWarning' : 'note'))) return;
        const credentials = include.input.checked;
        if (credentials && !confirm(title('passwordWarning'))) return;
        Object.assign(body, {format:output.value, include_credentials:credentials, confirm_credentials:credentials});
      }
      controls.inert = true;
      secretLink.replaceChildren();
      message.textContent = uiLabel('personal.working');
      try {
        const result = await post(body);
        if (current !== generation) {
          if (action === 'issue') post({action:'revoke',id:result.grant.id,confirm:true}).catch(() => {});
          return;
        }
        if (action === 'check') {
          message.textContent = result.ok ? title('checked') : title('failed') + ' · ' + result.code;
        } else if (action === 'issue') {
          const field = node('input');
          field.readOnly = true;
          field.autocomplete = 'off';
          field.spellcheck = false;
          field.type = 'password';
          field.value = result.url;
          const copy = button(t('api.copy'), async () => {
            try {
              await navigator.clipboard.writeText(field.value);
              message.textContent = uiLabel('personal.copied');
            } catch {
              field.focus();
              field.select();
            }
          });
          secretLink.append(node('label', '', node('span', '', title('issued')), field), copy);
          setTimeout(() => {
            field.value = '';
            if (secretLink.contains(field)) secretLink.replaceChildren();
          }, 60000);
          message.textContent = '';
          const state = await post({action:'status'});
          if (current === generation) drawDevices(state.devices);
        } else {
          await saveAsFallback(new Blob([result.content], {type:'application/octet-stream'}), result.filename);
          message.textContent = '';
        }
      } catch {
        message.textContent = title('failed');
      } finally {
        controls.inert = false;
        trust.input.checked = include.input.checked = false;
        update();
      }
    }
    controls.append(hint(title('trust')), choices, count, trust.label, check, hint(title('note')),
      node('label', '', node('span', '', title('format')), output), include.label, download,
      node('label', '', node('span', '', title('duration')), minutes), issue);
    details.append(controls);
    update();
  }
  for (const event of ['pwb:language', 'pwb:vault-change', 'pwb:provider-change', 'pwb:personal-change']) {
    document.addEventListener(event, reset);
  }
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'sources') reset(); });
  window.addEventListener('pagehide', reset);
  reset();
})();
