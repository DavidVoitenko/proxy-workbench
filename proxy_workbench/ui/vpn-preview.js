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
  const evidence = key => uiLabel('evidence.' + key);
  async function read(input, maximum) {
    const selected = input.files[0];
    if (!selected) return null;
    if (selected.size === 0 || selected.size > maximum) throw new RangeError();
    const data = new Uint8Array(await selected.arrayBuffer());
    let raw = '';
    for (let i=0; i<data.length; i+=8192) raw += String.fromCharCode(...data.subarray(i,i+8192));
    return btoa(raw);
  }
  function platformPanel(owner) {
    const input = node('input'), output = node('div');
    input.type = 'file';
    input.accept = '.json';
    output.setAttribute('role','status');
    let revision = 0;
    const analyze = button(evidence('read'), async () => {
      const ticket = ++revision;
      const current = () => owner === generation && ticket === revision;
      analyze.disabled = true;
      output.replaceChildren(hint(uiLabel('personal.working')));
      try {
        const document = await read(input, 1024 * 1024);
        if (!current()) return;
        const report = await post({action:'platform-evidence', document});
        if (!current()) return;
        if (report.verdict === 'invalid_input') {
          output.replaceChildren(hint(evidence('invalid')));
          return;
        }
        const result = {failure_signal:'platformProblem', baseline_closed:'platformOK', gaps:'platformGaps'};
        output.replaceChildren(node('strong','',title(result[report.verdict])), hint(title('testTotals')));
        for (const [platform, name] of [['windows','Windows'],['macos','macOS'],['linux','Linux']]) {
          const row = report.baseline[platform];
          output.append(hint(name + ' · ' + row.closed + ' / ' + row.total));
        }
        if (report.gaps.length) {
          const gaps = node('details', '', node('summary', '', title('missingTests') + ' · ' + report.gaps.length));
          for (const row of report.gaps) gaps.append(hint(row.os + ' · ' + row.condition + ' · ' + row.reason));
          output.append(gaps);
        }
        output.append(hint(evidence('noTunnel')), button(evidence('download'), async () => {
          if (!current()) return;
          try {
            const file = new Blob([JSON.stringify(report, null, 2)], {type:'application/json'});
            await saveAsFallback(file, 'vpn-platform-checks.json');
          } catch {
            if (current()) output.append(hint(uiLabel('comparison.saveFailed')));
          }
        }));
      } catch {
        if (current()) output.replaceChildren(hint(evidence('invalid')));
      } finally {
        if (current()) analyze.disabled = false;
      }
    });
    analyze.disabled = true;
    input.addEventListener('change', () => {
      revision++;
      output.replaceChildren();
      analyze.disabled = !input.files.length;
    });
    return node('details', 'advanced-accordion', node('summary','',title('platformReview')),
      hint(title('platformHint')), node('label','',node('span','',title('platformFile')), input), analyze, output);
  }
  function activityPanel(owner) {
    const output = node('div');
    output.setAttribute('role','status');
    const time = stamp => stamp === null ? '—' : new Date(1000 * stamp).toLocaleString(lang);
    const show = button(title('showActivity'), async () => {
      show.disabled = true;
      output.replaceChildren(hint(uiLabel('personal.working')));
      try {
        const data = await post({action:'activity'});
        if (owner !== generation || !output.isConnected) return;
        output.replaceChildren();
        if (data.clock_rollback) output.append(hint(title('clockWarning')));
        if (data.truncated) output.append(hint(title('logTruncated')));
        if (data.unknown_denials) output.append(hint(title('otherRefusals') + ' · ' + data.unknown_denials));
        if (!data.entries.length) output.append(hint(title('noActivity')));
        for (const item of data.entries) {
          const state = title('grant_' + item.state);
          const row = node('details', '', node('summary','',item.label + ' · ' + state +
            ' · ' + title('downloads') + ' ' + item.sent + ' · ' + title('refusals') + ' ' + item.denied));
          row.append(hint(title('lastDownload') + ' · ' + time(item.last_sent_at)));
          if (item.last_denial) row.append(hint(title('lastRefusal') + ' · ' +
            time(item.last_denied_at) + ' · ' + title('grant_' + item.last_denial)));
          if (!item.history_complete && !data.truncated) row.append(hint(title('logTruncated')));
          output.append(row);
        }
      } catch {
        if (owner === generation) output.replaceChildren(hint(title('failed')));
      } finally {
        show.disabled = false;
      }
    });
    return node('details', 'advanced-accordion', node('summary','',title('activity')),
      hint(title('activityNote')), show, output);
  }
  function evidencePanel(owner) {
    const box = node('details', 'advanced-accordion', node('summary', '', evidence('title')),
      hint(evidence('description')));
    const output = node('div');
    output.setAttribute('role','status');
    const messages = {incomplete:'unknown', review_needed:'unknown', not_supplied:'unknown',
      invalid_input:'invalid', no_leak_observed:'success', leak_signal:'failure',
      conflict_signal:'conflict', no_conflict_observed:'consistent'};
    let revision = 0;
    function file(key, accept) {
      const input = node('input');
      input.type = 'file';
      input.accept = accept;
      input.addEventListener('change', () => {
        revision++;
        output.replaceChildren();
        analyze.disabled = !(leaks.files.length || conflicts.files.length);
      });
      box.append(node('label', '', node('span', '', evidence(key)), input));
      return input;
    }
    const leaks = file('leaks', '.json'), conflicts = file('conflicts', '.txt,.json,.log');
    const analyze = button(evidence('read'), async () => {
      const ticket = ++revision;
      analyze.disabled = true;
      output.replaceChildren(hint(uiLabel('personal.working')));
      try {
        const [left,right] = await Promise.all([read(leaks,65536),read(conflicts,524288)]);
        if (owner !== generation || ticket !== revision) return;
        const report = await post({action:'evidence',leaks:left,conflicts:right});
        if (ticket !== revision || owner !== generation) return;
        const checks = report.checks;
        output.replaceChildren();
        for (const [key, supplied] of [['leaks', left], ['conflicts', right]]) {
          if (!supplied) continue;
          const item = checks[key];
          output.append(node('strong','',evidence(key)));
          if (item.address_kind === 'documentation_only') output.append(hint(evidence('demo')));
          output.append(hint(evidence(messages[item.code] || 'unknown')));
          for (const [name, check] of Object.entries(item.channels || {})) {
            const label = {ipv4:'IPv4',ipv6:'IPv6',dns:'DNS',webrtc:'WebRTC'}[name];
            const state = {passed:'success',failed:'failure',unknown:'unknown'}[check.state];
            output.append(hint(label + ' · ' + evidence(state) + ' · ' + check.code));
          }
          for (const finding of item.findings || []) output.append(hint(finding.code + ' × ' + finding.count));
        }
        output.append(hint(evidence('noTunnel')),button(evidence('download'), async () => {
          if (owner !== generation || ticket !== revision) return;
          try {
            const file = new Blob([JSON.stringify(report,null,2)],{type:'application/json'});
            await saveAsFallback(file,'vpn-evidence.json');
          } catch { output.append(hint(uiLabel('comparison.saveFailed'))); }
        }));
      } catch {
        if (owner === generation && ticket === revision) output.replaceChildren(hint(evidence('invalid')));
      } finally {
        if (ticket === revision) analyze.disabled = false;
      }
    });
    analyze.disabled = true;
    box.append(analyze,output);
    return box;
  }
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
      devices.append(activityPanel(current));
    }
    drawDevices(status.devices);
    details.append(evidencePanel(current), platformPanel(current), devices, secretLink);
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
