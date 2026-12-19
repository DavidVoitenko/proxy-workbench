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
  // Keep the entire retry surface here. No caller-supplied payloads, URLs,
  // confirmations or client downloads can enter this loop.
  let visibility = 0;
  document.addEventListener('visibilitychange', () => ++visibility);
  async function readDeviceStatus(kind, current) {
    const vpn = kind === 'vpn';
    if (!vpn && !['status', 'refresh-status', 'hours-status'].includes(kind)) throw new Error();
    const view = visibility;
    const visible = () => view === visibility && !document.hidden && current();
    const delays = [150, 350, 800];
    for (let attempt = 0; visible(); attempt++) {
      try {
        const state = vpn ? await post({action:'status'}) :
          await api('/api/grants-panel', {action:kind}, {timeoutMs:30000});
        if (!visible() || !state || state.ok === false) throw new Error();
        if (vpn) {
          if (!state.core || !Array.isArray(state.candidates) || !Array.isArray(state.devices?.served))
            throw new Error();
        } else if (state.ok !== true || !Array.isArray(state.rows)) throw new Error();
        return state;
      } catch (error) {
        if (error?.status !== 409 || error.code !== 'busy' || !visible() || attempt >= delays.length) throw error;
        await new Promise(resolve => setTimeout(resolve, delays[attempt]));
      }
    }
    throw new Error();
  }
  window.pwbReadDeviceStatus = readDeviceStatus;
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
  function checkbox(text, tag = 'span') {
    const input = node('input');
    input.type = 'checkbox';
    input.autocomplete = 'off';
    return {input, label:node('label', 'check-label', input, node(tag, '', text))};
  }
  const hint = text => node('p', 'hint', text);
  const release = text => typeof text === 'string' &&
    /^(?:0|[1-9][0-9]{0,2})(?:\.(?:0|[1-9][0-9]{0,2})){2}$/.test(text);
  async function serverPolicy(file) {
    if (!file?.size || file.size > 4096) throw new Error();
    const raw = new TextDecoder('utf-8', {fatal:true, ignoreBOM:true}).decode(await file.arrayBuffer());
    const doc = JSON.parse(raw), limits = doc.minClientVer;
    // Keep unrelated files and overwritten duplicate values out of the request.
    // No accepted key or value contains a colon. Python checks the original JSON again.
    if (Object.keys(doc).length !== 3 || doc.schema !== 1 || !release(doc.serverVersion) ||
        !limits || typeof limits !== 'object' || Array.isArray(limits) ||
        raw.split(':').length !== 4 + Object.keys(limits).length ||
        Object.entries(limits).some(([key, value]) =>
          !['mihomo', 'sing-box', 'hiddify-core'].includes(key) || !release(value))) throw new Error();
    return raw;
  }
  // The owner reads an in-memory snapshot. Never fetch the subscription itself.
  window.pwbRegionalReceipts = function(review, devices) {
    const {release} = review;
    const label = (key, values) => uiLabel('regionDelivery.' + key, values);
    const refresh = (key, values) => uiLabel('deviceRefresh.' + key, values);
    const ids = devices.map(d => d.grant.id);
    const check = button(label('receipts'), read);
    const result = node('div');
    const panel = node('div', '', check, result);
    const valid = event => event && Number.isSafeInteger(event.number) && event.number > 0 &&
      (event.at === null || Number.isSafeInteger(event.at) && event.at > 0);
    const when = event => event.at === null ? '' : ' · ' + new Date(event.at * 1000).toLocaleString(lang);
    function details(row, i) {
      const ended = ['revoked', 'expired'].includes(row.status);
      if (row.id_suffix !== ids[i].slice(-8) || row.format !== devices[i].kind ||
          !ended && (!['ready', 'current', 'paused'].includes(row.status) ||
            !Number.isSafeInteger(row.revision) || row.revision < 1 || row.revision > release.revision) ||
          !['waiting', 'started', 'sent', 'refused', 'not_modified', 'write_failed'].includes(row.result) ||
          (row.result === 'waiting' ? row.attempt !== null : !valid(row.attempt)) ||
          row.full !== null && (row.status !== 'current' || row.revision !== release.revision ||
            !valid(row.full) || !row.attempt || row.full.number > row.attempt.number ||
            (row.full.number === row.attempt.number) !== (row.result === 'sent'))) throw new Error();
      const line = node('li', '', node('strong', '', row.id_suffix + ' · ' + row.format));
      if (ended) {
        line.append(hint(uiLabel('vpn.grant_' + row.status)));
        return line;
      }
      if (row.status === 'paused') {
        line.append(hint(row.reason.startsWith('core_') ? refresh(row.reason) : label('impact.' + row.reason)));
      } else {
        line.append(hint(row.full ? refresh('lastFile') + ' #' + row.full.number + when(row.full) : refresh('noFile')));
      }
      if (row.attempt) {
        const outcome = refresh(row.result === 'not_modified' ? 'noBody' : row.result);
        line.append(hint(refresh('request', row.attempt) + when(row.attempt) + ' · ' + outcome));
      } else line.append(hint(refresh('waitNone')));
      return line;
    }
    async function read() {
      if (!panel.isConnected || check.disabled) return;
      check.disabled = true;
      result.replaceChildren(hint(uiLabel('personal.working')));
      try {
        const reply = await post({action:'subscription-region-receipts', ids, country:release.country,
          revision:release.revision, digest:release.digest, public_key:review.key, delivery_revision:review.delivery});
        if (!panel.isConnected) return;
        const rows = reply.devices;
        if (reply.country !== release.country || reply.revision !== release.revision ||
            reply.digest !== release.digest || reply.publisher_sha256 !== release.publisher ||
            !Array.isArray(rows) || rows.length !== ids.length) throw new Error();
        const lines = rows.map(details);
        result.replaceChildren(node('strong', '', label('receiptCount', {country:release.country,
          revision:release.revision, count:rows.filter(r => r.full).length, total:rows.length,
          requested:rows.filter(r => r.attempt).length})),
          hint(label('receiptScope')), node('ul', '', ...lines));
      } catch {
        result.replaceChildren(hint(label('impact.stale')));
      } finally {
        check.disabled = false;
      }
    }
    return panel;
  };
  // Called from the installed country review, separate from first-time opt-in.
  window.pwbRegionalAdvance = function(review, deviceLabel, fullText, restrictions, ports, protocols) {
    const {release, following} = review;
    const label = (key, values) => uiLabel('regionDelivery.' + key, values);
    const panel = node('fieldset', '', node('legend', '', label('compare')), hint(label('impact.scope')));
    const result = node('div');
    const compare = button(label('compare'), () => request());
    const selected = new Set();
    const boxes = [];
    const receipts = node('div');
    function updateReceipts() {
      const rules = following.filter(d => selected.has(d.grant.id) && d.grant.region_updates === 'rules' &&
        d.grant.region_country === release.country);
      receipts.replaceChildren();
      if (rules.length) receipts.append(window.pwbRegionalReceipts(review, rules));
    }
    for (const device of following) {
      const grant = device.grant;
      const check = checkbox([deviceLabel(device), grant.region_country,
        uiLabel('deviceRefresh.activeRevision', {revision:grant.region_revision})].join(' · '));
      check.input.addEventListener('change', () => {
        if (check.input.checked) selected.add(grant.id);
        else selected.delete(grant.id);
        compare.disabled = !selected.size;
        result.replaceChildren();
        updateReceipts();
      });
      boxes.push(check.input);
      panel.append(check.label);
    }
    compare.disabled = true;
    panel.append(compare, result, receipts);
    function describe(row) {
      const reason = row.reason;
      if (row.status !== 'paused') return label(row.status, {revision:release.revision});
      if (reason.startsWith('core_')) return uiLabel('deviceRefresh.' + reason);
      if (reason === 'group') return label('group');
      return label('impact.' + reason, {transport:row.dns_lab?.transport.toUpperCase()});
    }
    function details(row, device) {
      const line = node('li', '', node('strong', '', deviceLabel(device), ' · ', row.country, ' · r' + row.revision));
      line.append(node('p', row.status === 'paused' ? 'text-muted-warn' : '', describe(row)));
      if (row.mode === 'rules') {
        line.append(hint(label('accepted', {positions:row.accepted.join(', ') || '—'})));
        if (row.accepted_ports !== undefined || row.rules?.allowed_ports !== undefined) {
          line.append(hint(uiLabel('regionOptions.current') + ' · ' + ports(row.accepted_ports)));
        }
        if (row.exit_protocols) {
          line.append(hint(protocols(row.exit_protocols, true)),
            hint(uiLabel('regionOptions.current') + ' · ' + protocols(row.accepted_protocols)));
          if (row.rules && row.rules.allowed_protocols === undefined)
            line.append(hint(uiLabel('regionOptions.proposed') + ' · ' + protocols()));
        }
        if (row.rules) line.append(hint(restrictions(row.rules)));
        if (row.added && (row.added.length || row.allowed_ports === undefined && row.allowed_protocols === undefined))
          line.append(hint(label('impact.' + (row.added.length ? 'restrict' : 'unchanged'),
          {positions:row.added.join(', ')})));
      } else if (row.profile) {
        const dns = value => value ? value.profile + ' · ' + value.transport.toUpperCase() : '—';
        line.append(hint([dns(row) + ' → ' + dns(row.dns_lab), row.client_version].filter(Boolean).join(' · ')),
          node('p', 'hint', uiLabel('dnsGateway.ca'), ' ', fullText(row.ca_sha256)));
        if (row.binding_sha256) line.append(node('p', 'hint', uiLabel('dnsGateway.pin'), ' ', fullText(row.binding_sha256)));
      }
      return line;
    }
    async function request(plan) {
      if (!panel.isConnected || !selected.size || compare.disabled) return;
      const devices = following.filter(d => selected.has(d.grant.id));
      const ids = devices.map(d => d.grant.id);
      const body = {action:plan ? 'subscription-region-advance' : 'subscription-region-compare', ids,
        country:release.country, revision:release.revision, digest:release.digest, public_key:review.key,
        delivery_revision:review.delivery};
      if (plan) {
        if (!window.confirm([label('advance', release), label('impact.scope'),
          ...new Set(plan.devices.filter(d => d.mode === 'rules').map(d => restrictions(d.rules))),
          ...devices.map(deviceLabel),
          release.digest].join('\n'))) return;
        body.confirm = true;
        body.preview_sha256 = plan.preview_sha256;
      }
      for (const control of [...boxes, compare]) control.disabled = true;
      receipts.replaceChildren();
      result.replaceChildren(hint(uiLabel('personal.working')));
      try {
        const reply = await post(body);
        if (!panel.isConnected) return;
        if (reply.country !== release.country || reply.revision !== release.revision) throw new Error();
        if (plan) {
          if (JSON.stringify(reply.ids) !== JSON.stringify(ids) ||
              JSON.stringify(reply.advanced) !== JSON.stringify(plan.devices.filter(r => r.status === 'ready')
                .map(r => r.id))) throw new Error();
          for (const d of devices) d.grant.region_revision = release.revision;
          updateReceipts();
          panel.replaceChildren(node('strong', '', label('advanced', release)), ...devices.map(d => hint(deviceLabel(d))),
            receipts);
          return;
        }
        if (reply.digest !== release.digest || reply.publisher_sha256 !== release.publisher ||
            !Array.isArray(reply.devices) || reply.devices.length !== devices.length ||
            !reply.devices.every((row, i) => row.id === ids[i] && row.format === devices[i].kind &&
              row.credentials === devices[i].credentials && row.mode === devices[i].grant.region_updates &&
              row.country === devices[i].grant.region_country && ['ready', 'current', 'paused'].includes(row.status) &&
              Number.isSafeInteger(row.revision) && row.revision > 0 && row.revision <= release.revision)) throw new Error();
        result.replaceChildren(node('ul', '', ...reply.devices.map((row, i) => details(row, devices[i]))));
        if (reply.can_advance === true && /^[a-f0-9]{64}$/.test(reply.preview_sha256) &&
            reply.devices.some(r => r.status === 'ready') && reply.devices.every(r => r.status !== 'paused')) {
          result.append(button(label('advance', release), () => request(reply)));
        }
        updateReceipts();
        for (const control of [...boxes, compare]) control.disabled = false;
      } catch {
        panel.replaceChildren(hint(label('impact.stale')));
      }
    }
    return panel;
  };
  window.pwbDeviceHandoff = function(cut, {revision, files}) {
    const label = (key, values) => uiLabel('deviceRefresh.' + key, values);
    const when = item => 'r' + item.revision + ' · ' +
      (Number.isSafeInteger(item.at) ? new Date(item.at * 1000).toLocaleString(lang) : '—');
    const summary = node('div', '', node('strong', '', cut + ' · ' + label('activeRevision', {revision})));
    const variants = [
      ['profile', label('profileRequest')],
      ['page_profile', label('pageRequest')],
      ['startup', label('startupRequest')],
      ['page_startup', label('pageRequest') + ' · ' + label('startupRequest')]
    ];
    for (const [key, name] of variants) {
      const attempt = files[key];
      if (!attempt && key !== 'profile') continue;
      const parts = [name];
      if (attempt && attempt.result !== 'sent') {
        parts.push(label(attempt.result === 'not_modified' ? 'noBody' : attempt.result), when(attempt));
      }
      const full = attempt?.full;
      if (full) {
        parts.push(label(full.current ? 'currentFile' : 'olderFile'), when(full));
        if (full.members?.length) parts.push(full.members.join(', '));
      } else parts.push(label('noFile'));
      summary.append(hint(parts.join(' · ')));
    }
    return summary;
  };
  function macAppCheck(status, active) {
    const core = status.core;
    const label = key => uiLabel('appRules.' + key);
    const result = hint('');
    result.setAttribute('role', 'status');
    const run = button(label('macCheck'), async () => {
      if (!active() || run.disabled || !confirm(label('macAsk'))) return;
      run.disabled = true;
      result.textContent = uiLabel('personal.working');
      try {
        const reply = await api('/api/personal/vpn-preview', {
          action:'check-mac-apps', confirm:true, platform:core.platform, version:core.version,
          cpu:core.cpu ?? null, delivery_revision:status.delivery?.revision ?? null
        }, {timeoutMs:90000});
        if (!active()) return;
        if (reply.version !== core.version || typeof reply.process_name !== 'boolean' || reply.launcher !== true)
          throw new Error();
        result.textContent = core.version + ' · ' + label(reply.process_name ? 'macPass' : 'macMissing');
      } catch {
        if (active()) result.textContent = label('macUnknown');
      } finally {
        if (active()) run.disabled = false;
      }
    });
    return node('div', '', hint(label('macScope')), run, result);
  }

  function appEditor(changed, save) {
    const presets = [
      [uiLabel('appRules.games'), ['steam.exe', 'cs2.exe', 'dota2.exe', 'Discord.exe']],
      [uiLabel('appRules.browsers'), ['firefox.exe', 'chrome.exe', 'msedge.exe']],
      [uiLabel('appRules.calls'), ['Telegram.exe', 'Zoom.exe', 'ms-teams.exe']],
      [uiLabel('appRules.linux'), ['firefox', 'chromium', 'brave']],
      [uiLabel('appRules.macGames'), ['steam_osx', 'Discord']],
      [uiLabel('appRules.torrentsWindows'), ['qbittorrent.exe', 'transmission-qt.exe']],
      [uiLabel('appRules.torrentsMac'), ['qbittorrent', 'Transmission']],
      [uiLabel('appRules.torrentsLinux'), ['qbittorrent', 'transmission-gtk', 'transmission-qt', 'transmission-daemon']]
    ];
    const preset = node('select'), route = node('select');
    preset.autocomplete = route.autocomplete = 'off';
    preset.append(new Option(uiLabel('appRules.choose'), ''));
    presets.forEach(([label], i) => preset.append(new Option(label, String(i))));
    const targets = [uiLabel('appRules.exit'), uiLabel('appRules.direct'), uiLabel('appRules.block')];
    route.append(new Option(uiLabel('appRules.choose'), ''));
    targets.forEach((text, i) => route.append(new Option(text, String(i))));
    const fields = targets.map(() => {
      const field = node('textarea');
      Object.assign(field, {rows:3, spellcheck:false, autocomplete:'off'});
      field.addEventListener('input', () => {
        showPreset();
        changed();
      });
      return field;
    });
    fields[0].placeholder = 'firefox\nexample-client';
    const active = () => fields.some(field => field.value !== '');
    const readNames = field => field.value.split(/\r?\n/).filter(Boolean);
    function plan() {
      // A textarea maxlength can silently drop a pasted 65th name or cut one in half.
      if (fields.some(field => field.value.length > 64 * (128 + 1))) return null;
      const [apps, direct_apps, blocked_apps] = fields.map(readNames);
      const names = [...apps, ...direct_apps, ...blocked_apps];
      if (names.length > 64 || new Set(names.map(x => x.toLowerCase())).size !== names.length ||
          names.some(x => !/^[A-Za-z0-9][A-Za-z0-9_.+ -]{0,127}$/.test(x) || /[ .]$/.test(x))) return null;
      return {apps, direct_apps, blocked_apps};
    }
    const sample = hint(''), preview = node('div');
    preview.id = 'vpn-app-preview';
    preview.setAttribute('role', 'status');
    const add = button(uiLabel('appRules.add'), () => {
      if (preset.value === '' || route.value === '') return;
      const field = fields[Number(route.value)], previous = field.value;
      field.value = [...readNames(field), ...presets[Number(preset.value)][1]].join('\n');
      if (!plan()) {
        field.value = previous;
        sample.textContent = uiLabel('appRules.invalid');
        return;
      }
      preset.value = route.value = '';
      showPreset();
      changed();
    });
    function showPreset() {
      sample.textContent = preset.value === '' ? '' : presets[Number(preset.value)][1].join(', ');
      add.disabled = preset.value === '' || route.value === '';
    }
    preset.addEventListener('change', showPreset);
    route.addEventListener('change', showPreset);
    showPreset();
    function update(exit, compatible, trusted) {
      const data = plan();
      save.disabled = !trusted || !compatible || !exit || !data?.apps.length;
      preview.replaceChildren();
      if (!active()) return;
      if (!data) {
        preview.append(hint(uiLabel('appRules.invalid')));
        return;
      }
      preview.append(node('strong', '', uiLabel('appRules.preview')));
      const names = [data.apps, data.direct_apps, data.blocked_apps];
      targets.forEach((text, i) => {
        const label = i === 0 && exit ? text + ' · ' + candidateLabel(exit) : text;
        preview.append(node('strong', '', label), hint(names[i].join(', ') || '—'));
      });
      preview.append(hint(uiLabel('appRules.defaultBlock')));
      if (data.direct_apps.length) preview.append(node('strong', '', uiLabel('appRules.exposure')));
      if (!compatible || !exit || !data.apps.length) preview.append(hint(uiLabel('appRules.requirements')));
      else if (!trusted) preview.append(hint(uiLabel('appRules.trust')));
    }
    const panel = node('details', 'advanced-accordion',
      node('summary', '', title('appList')), hint(uiLabel('appRules.requirements')),
      hint(uiLabel('appRules.scope')), hint(uiLabel('appRules.defaultBlock')),
      node('label', '', uiLabel('appRules.preset'), preset), sample,
      node('label', '', uiLabel('appRules.target'), route), add,
      hint(uiLabel('appRules.names')), node('strong', '', targets[0]),
      node('label', '', title('appList'), fields[0]),
      node('label', '', targets[1], fields[1]), node('label', '', targets[2], fields[2]), preview, save);
    return {panel, active, plan, update};
  }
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
            ' · ' + title('sentCount') + ' ' + item.sent + ' · ' + title('refusals') + ' ' + item.denied));
          row.append(hint(title('sentTime') + ' · ' + time(item.last_sent_at)));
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
      hint(title('logNote')), show, output);
  }
  function windowsRoutes(owner, panel) {
    const label = (key, values) => uiLabel('windowsRoutes.' + key, values);
    const targets = node('textarea');
    Object.assign(targets, {rows:3, autocomplete:'off', spellcheck:false});
    const output = node('div');
    output.setAttribute('role', 'status');
    const both = button(label('both'), () => check(false));
    const split = button(label('split'), () => check(true));
    split.disabled = true;
    targets.addEventListener('input', () => {
      output.replaceChildren();
      split.disabled = !targets.value.trim();
    });
    async function check(selected) {
      if (owner !== generation || both.disabled || (selected && split.disabled)) return;
      const body = {action:'windows-status', confirm:true};
      if (selected) {
        const lines = targets.value.trim().split(/\r?\n/, 257).map(line => line.trim());
        if (targets.value.length > 8192 || lines.length > 256 || new Set(lines).size !== lines.length ||
            lines.some(line => !/^(?:\d{1,3}\.){3}\d{1,3}$/.test(line))) {
          output.replaceChildren(hint(label('targets')));
          return;
        }
        body.targets = lines;
      }
      if (!confirm(label(selected ? 'split' : 'both') + '\n\n' + label('ask') + '\n' + label('scope'))) return;
      both.disabled = split.disabled = targets.readOnly = true;
      output.replaceChildren(hint(uiLabel('personal.working')));
      try {
        const report = await post(body);
        if (owner !== generation) return;
        if (report.ownership_verified !== false || report.protection_verified !== false ||
            typeof report.local_checks_match !== 'boolean' || (selected &&
            (report.checked !== body.targets.length || !Number.isInteger(report.matched) ||
             report.matched < 0 || report.matched > report.checked))) throw new Error();
        const routes = selected ? label('count', {matched:fmt(report.matched), checked:fmt(report.checked)}) :
          'IPv4 · ' + label(report.ipv4) + ' · IPv6 · ' + label(report.ipv6);
        output.replaceChildren(hint('pwbtun0 · ' + label(report.interface) + ' · DNS · ' + label(report.dns)),
          hint(routes), hint(label(report.hint)), hint(label('scope')));
      } catch (error) {
        if (owner === generation) output.replaceChildren(hint(error?.code === 'invalid_targets' ?
          label('targets') : title('localRoutesFailed')));
      } finally {
        both.disabled = targets.readOnly = false;
        split.disabled = !targets.value.trim();
      }
    }
    panel.append(both, node('label', '', label('targets'), targets), split, output);
  }
  function localRoutesPanel(owner, windows) {
    const output = node('div');
    output.setAttribute('role', 'status');
    const check = button(title('localRoutes'), async () => {
      if (owner !== generation || check.disabled || !confirm(title('localRoutesConfirm') + ' ' + uiLabel('routes.windows'))) return;
      check.disabled = true;
      output.replaceChildren(hint(uiLabel('personal.working')));
      try {
        const report = await post({action:'local-routes', confirm:true});
        if (owner !== generation) return;
        const status = {conflict_signal:evidence('conflict'), review_needed:title('localRoutesReview'),
          incomplete:evidence('unknown')};
        if (report.version !== 1 || report.can_enable_tunnel !== false || report.complete !== false ||
            !Object.hasOwn(status, report.verdict)) {
          output.replaceChildren(hint(title('localRoutesFailed')));
          return;
        }
        const counts = report.counts;
        output.replaceChildren(node('strong', '', status[report.verdict]),
          hint('IPv4 · ' + fmt(counts.ipv4_routes) + ' · IPv6 · ' + fmt(counts.ipv6_routes)));
        for (const finding of report.findings) {
          const info = finding.help?.[lang] || finding.help.en;
          const steps = node('ol');
          for (const step of info.steps) steps.append(node('li', '', step));
          const suffix = finding.count == null ? '' : ' × ' + fmt(finding.count);
          output.append(node('details', '', node('summary', '', info.title + suffix), hint(info.cause), steps));
        }
      } catch {
        if (owner === generation) output.replaceChildren(hint(title('localRoutesFailed')));
      } finally {
        check.disabled = false;
      }
    });
    check.id = 'vpn-local-routes';
    const panel = node('div', '', check, hint(title('localRoutesScope')), output);
    if (windows) windowsRoutes(owner, panel);
    return panel;
  }
  function zoneVerdict(report) {
    if (report?.verdict === 'match') return title('zoneMatch');
    if (report?.verdict === 'mismatch') return title('zoneMismatch');
    if (report?.reason === 'invalid_expected') return title('zoneInvalid');
    return evidence('unknown');
  }
  function timeZonePanel(owner) {
    const expected = node('input');
    expected.type = 'text';
    expected.autocomplete = 'off';
    expected.spellcheck = false;
    expected.placeholder = 'Europe/Berlin';
    expected.maxLength = 128;
    const message = hint('');
    message.setAttribute('role','status');
    let revision = 0;
    expected.addEventListener('input', () => {
      revision++;
      message.textContent = '';
    });
    const check = button(title('zoneCheck'), async () => {
      if (owner !== generation || check.disabled) return;
      const name = expected.value.trim();
      message.textContent = '';
      if (!name) {
        message.textContent = title('zoneInvalid');
        return;
      }
      if (!confirm(title('zoneConsent'))) return;
      const seq = ++revision;
      check.disabled = true;
      try {
        const date = new Date();
        const reading = {
          consent:true, expected:name, observed:Intl.DateTimeFormat().resolvedOptions().timeZone,
          captured_at:Math.floor(date.getTime()/1000), offset_minutes:-date.getTimezoneOffset()
        };
        const report = await post({action:'timezone', reading});
        if (owner === generation && seq === revision) message.textContent = zoneVerdict(report);
      } catch {
        if (owner === generation && seq === revision) message.textContent = evidence('unknown');
      } finally { check.disabled = false; }
    });
    const section = node('div', 'vpn-timezone', node('label', '', title('zoneExpected'), expected), check, message);
    return section;
  }
  function phaseLabel(state, count) {
    if (state === 'addresses') return t('batchMarks.addresses') + ' · ' + count;
    if (state === 'blocked') return uiLabel('personal.blocked');
    if (state === 'unavailable') return uiLabel('personal.unavailable');
    return uiLabel('observeDesk.missing');
  }
  function evidencePanel(owner, paired = false) {
    const box = node('details', 'advanced-accordion', node('summary', '', evidence(paired ? 'pair' : 'title')),
      hint(evidence(paired ? 'bound' : 'description')));
    const output = node('div');
    output.setAttribute('role','status');
    const messages = {incomplete:'unknown', review_needed:'unknown', not_supplied:'unknown',
      invalid_input:'invalid', no_leak_observed:'success', leak_signal:'failure',
      conflict_signal:'conflict', no_conflict_observed:'consistent'};
    let revision = 0;
    function file(key, accept, browser = false) {
      const input = node('input');
      input.type = 'file';
      input.accept = accept;
      input.addEventListener('change', () => {
        revision++;
        output.replaceChildren();
        analyze.disabled = paired ? !parts.every(part => part.files.length) :
          !(leaks.files.length || conflicts.files.length);
      });
      const caption = browser ? evidence(key) + ' · ' + uiLabel('observeDesk.external') : evidence(key);
      box.append(node('label', '', node('span', '', caption), input));
      return input;
    }
    const parts = paired ? ['before','after','policy'].map(key => file(key,'.json')) : [];
    const browser = paired ? ['before','after'].map(key => file(key,'.json',true)) : [];
    const leaks = paired ? null : file('leaks', '.json');
    const conflicts = paired ? null : file('conflicts', '.txt,.json,.log');
    const analyze = button(evidence('read'), async () => {
      const ticket = ++revision;
      analyze.disabled = true;
      output.replaceChildren(hint(uiLabel('personal.working')));
      try {
        const [left, right, policy, rtcBefore, rtcAfter] = await Promise.all(paired ?
          [...parts, ...browser].map(part => read(part,65536)) :
          [read(leaks,65536),read(conflicts,524288)]);
        if (owner !== generation || ticket !== revision) return;
        const request = paired ? {action:'paired-evidence',before:left,after:right,policy} :
          {action:'evidence',leaks:left,conflicts:right};
        if (rtcBefore) request.webrtc_before = rtcBefore;
        if (rtcAfter) request.webrtc_after = rtcAfter;
        const report = await post(request);
        if (ticket !== revision || owner !== generation) return;
        const checks = report.checks;
        output.replaceChildren();
        for (const [key, supplied] of [['leaks', left], ['conflicts', !paired && right]]) {
          if (!supplied) continue;
          const item = checks[key];
          output.append(node('strong','',evidence(key)));
          if (item.address_kind === 'documentation_only') output.append(hint(evidence('demo')));
          output.append(hint(evidence(messages[item.code] || 'unknown')));
          if (item.reason) output.append(hint(item.reason));
          if (item.timezone) output.append(hint(zoneVerdict(item.timezone)));
          for (const [name, check] of Object.entries(item.channels || {})) {
            const label = {ipv4:'IPv4',ipv6:'IPv6',dns:'DNS',webrtc:'WebRTC'}[name];
            const state = {passed:'success',failed:'failure',unknown:'unknown'}[check.state];
            output.append(hint(label + ' · ' + evidence(state) + ' · ' + check.code));
            if (paired && check.before_state && check.after_state) {
              output.append(hint(evidence('before') + ' · ' + phaseLabel(check.before_state, check.before_count) +
                ' → ' + evidence('after') + ' · ' + phaseLabel(check.after_state, check.after_count)));
            }
          }
          for (const finding of item.findings || []) {
            const info = finding.help?.[lang];
            const count = finding.code + ' × ' + finding.count;
            if (!info) {
              output.append(hint(count));
              continue;
            }
            const steps = node('ol');
            for (const step of info.steps) steps.append(node('li','',step));
            output.append(node('details','',node('summary','',info.title + ' · ' + count),hint(info.cause),steps));
          }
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
  function candidateLabel({id, country, provider, latency_ms, exit_quality:quality, verified_country:verified}) {
    const parts = [provider, country, id.slice(-10),
      Number.isFinite(latency_ms) ? Math.round(latency_ms) + ' ' + t('unit.ms') : ''];
    if (verified) parts.push(title('countryVerified') + ' · ' + verified);
    if (quality) {
      const kind = ['mobile', 'hosting', 'residential', 'isp'].includes(quality.network)
        ? quality.network : 'unspecified';
      parts.push(uiLabel('comparison.networkType') + ' · ' + uiLabel('comparison.' + kind));
      parts.push(quality.denylist === 'listed' ? uiLabel('trial.exitListed') :
        quality.denylist === 'not_listed' ? uiLabel('purchase.notListed') :
          uiLabel('purchase.denyTitle') + ' · ' + uiLabel('comparison.unspecified'));
    }
    return parts.filter(Boolean).join(' · ');
  }
  function candidateFor(status, {id, revision, storage}) {
    return status.candidates.find(item => item.id === id && item.revision === revision && item.storage === storage);
  }
  function losesSocks5h(format, snapshot, selection) {
    return (format === 'sing-box' || format === 'clash') &&
      selection.some(key => candidateFor(snapshot, key)?.scheme === 'socks5h');
  }
  function udpWarning(format, snapshot, transport) {
    const policy = transport?.udp_policy?.[format] ?? snapshot.udp_policy?.[format];
    return title(policy === 'blocked' ? 'udpBlocked' : 'udpUnknown');
  }
  function directConsent(names, subscription) {
    if (!names.length) return {};
    const warning = title('directExposure') + (subscription ? '\n\n' + title('directSubscription') : '');
    const approval = title('homeConfirm');
    // Keep every name visible even when the native dialog truncates long messages.
    const space = 960 - warning.length - approval.length - 4;
    for (let i = 0; i < names.length;) {
      const block = [names[i++]];
      while (i < names.length && block.length < 12 && block.join('\n').length + names[i].length < space) {
        block.push(names[i++]);
      }
      if (!confirm(warning + '\n\n' + block.join('\n') + '\n\n' + approval)) return null;
    }
    return {approved_direct:names, confirm_direct:true, ...(subscription ? {confirm_direct_subscription:true} : {})};
  }
  // The destination list stays in this editor. Only individually chosen
  // names become ordinary, editable DIRECT rules in the existing contract.
  function countryPresets({valid, append, changed, saveDraft, openDraft}) {
    const sites = node('textarea'), country = node('select'), choices = node('div', 'imp-counters');
    const message = hint(''), file = node('input');
    message.setAttribute('role', 'status');
    Object.assign(sites, {rows:4, autocomplete:'off', spellcheck:false,
      placeholder:'RU bank.invalid\nservice.example.ru\nDE own.invalid'});
    Object.assign(file, {type:'file', accept:'.txt', autocomplete:'off'});
    country.autocomplete = 'off';
    const panel = node('details', 'advanced-accordion', node('summary', '', title('directCountry')));
    panel.id = 'vpn-country-presets';
    let revision = 0;
    function catalog(text) {
      if (text.length > 256 * 264 || /[^\x00-\x7f]/.test(text)) return null;
      const entries = new Map();
      for (const raw of text.split(/\r?\n/)) {
        if (!raw.trim()) continue;
        const row = /^(?:([a-z]{2})[ \t]+)?(\S+)$/i.exec(raw.trim());
        if (!row) return null;
        const name = row[2].toLowerCase().replace(/\.$/, '');
        if (!valid(name) || entries.has(name) || entries.size >= 256) return null;
        // A zone is a grouping hint only. Never infer server location or
        // emit a suffix rule. An explicit local label takes precedence.
        const zone = name.split('.').pop().toUpperCase();
        const code = row[1]?.toUpperCase() || (zone === 'UK' ? 'GB' : zone === 'XN--P1AI' ? 'RU' : zone);
        if (!COUNTRIES_BY_CODE.has(code)) return null;
        entries.set(name, code);
      }
      return entries;
    }
    const apply = button(title('addDirectSites'), () => {
      const names = [...choices.querySelectorAll('input:checked')].map(input => input.value);
      if (names.length && append(names)) resetChoices();
    });
    function resetChoices() {
      choices.replaceChildren();
      apply.disabled = true;
      if (!country.value) return;
      for (const [name, code] of catalog(sites.value) || []) {
        if (code !== country.value) continue;
        const entry = checkbox(name, 'code');
        entry.label.style.overflowWrap = 'anywhere';
        entry.input.value = name;
        choices.append(entry.label);
      }
    }
    function resetCountries() {
      const entries = catalog(sites.value);
      message.textContent = entries ? '' : title('invalidSiteList');
      country.replaceChildren(new Option(uiLabel('appRules.choose'), ''));
      const counts = new Map();
      for (const code of entries?.values() || []) counts.set(code, (counts.get(code) || 0) + 1);
      for (const [code, count] of counts) {
        country.append(new Option(code + ' · ' + getCountryName(code) + ' (' + count + ')', code));
      }
      country.disabled = !counts.size;
      resetChoices();
    }
    sites.addEventListener('input', () => { resetCountries(); changed(); });
    country.addEventListener('change', () => { resetChoices(); changed(); });
    choices.addEventListener('change', () => {
      apply.disabled = !choices.querySelector('input:checked');
      changed();
    });
    const save = button(title('saveRouteDraft'), async () => {
      const rules = saveDraft(), entries = catalog(sites.value);
      if (!rules || !entries || (!rules.length && !entries.size)) {
        message.textContent = title('invalidRouteDraft');
        return;
      }
      const lines = ['[routes]', ...rules.map(r => r.country + ' ' + r.domain), '[sites]'];
      for (const [name, code] of entries) lines.push(code + ' ' + name);
      if (!confirm(title('routeDraftNote'))) return;
      try {
        await saveAsFallback(new Blob([lines.join('\n') + '\n'], {type:'text/plain'}), 'vpn-routes.txt');
      } catch { message.textContent = uiLabel('comparison.saveFailed'); }
    });
    file.addEventListener('change', async () => {
      const selected = file.files[0];
      file.value = '';
      if (!selected) return;
      message.textContent = '';
      changed();
      const ticket = ++revision;
      const current = () => revision === ticket && panel.isConnected && !panel.closest('[inert]');
      try {
        if (!selected.size || selected.size > 140000) throw new Error();
        const text = new TextDecoder('utf-8', {fatal:true}).decode(await selected.arrayBuffer());
        if (!current()) return;
        const lines = text.replace(/\r\n/g, '\n').split('\n');
        const split = lines.indexOf('[sites]');
        if (lines[0] !== '[routes]' || split < 1 || /[^\x00-\x7f]/.test(text)) throw new Error();
        const rules = lines.slice(1, split).join('\n'), list = lines.slice(split + 1).join('\n');
        if ((!rules.trim() && !list.trim()) || !catalog(list)) throw new Error();
        if (!openDraft(rules, sites.value)) return;
        sites.value = list.trim();
        resetCountries();
      } catch {
        if (current()) message.textContent = title('invalidRouteDraft');
      }
    });
    panel.append(hint(title('siteListHint')), node('label', '', title('localSiteList'), sites),
      node('label', '', title('siteCountry'), country), message, hint(title('directExposure')),
      choices, apply, hint(title('routeDraftNote')), save, node('label', '', title('openRouteDraft'), file));
    function clear() {
      revision++;
      sites.value = file.value = '';
      panel.open = false;
      resetCountries();
    }
    clear();
    return {panel, clear, cancelRead:() => revision++};
  }
  function siteList(restoring, changed, byCountry = false, selection = null) {
    const field = node('textarea');
    field.rows = 3;
    if (!byCountry) field.maxLength = 65536;
    field.autocomplete = 'off';
    field.spellcheck = false;
    field.placeholder = byCountry ? 'DE shop.example.test\nNL news.example.test' : 'service.example.test';
    const feedback = hint('');
    feedback.setAttribute('role','status');
    const note = byCountry ? (restoring ? 'countryRestore' : 'countryNote') :
      (restoring ? 'domainRestore' : 'domainNote');
    const box = node('div', 'vpn-sites', node('label', '',
      node('span', '', title(byCountry ? 'countryInput' : 'domainInput')), field),
      hint(title(note)), feedback);
    if (!byCountry) box.append(hint(title('domainScope')));
    const label = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/;
    function valid(name) {
      if (name.length > 253 || !name.includes('.') || !name.split('.').every(part => label.test(part)) ||
          /\.(?:[0-9]+|0x[\da-f]+)$/.test(name)) return false;
      if (!byCountry || !name.includes('xn--')) return true;
      // An IDNA dot triggers the browser's IDNA validation even for an
      // all-ASCII paste. Some URL parsers otherwise keep malformed A-labels.
      try { return new URL('http://' + name + '\u3002').hostname === name + '.'; } catch { return false; }
    }
    function policy(quiet = false, text = field.value) {
      // Do not truncate a pasted rule in the middle of a domain.
      const rows = text.length > 256 * 264 ? [] :
        text.split(/\r?\n/).map(x => x.trim()).filter(Boolean);
      const codes = [];
      const names = rows.map(row => {
        if (byCountry) {
          const pair = /^([a-z]{2}|DIRECT)\s+(\S+)$/i.exec(row);
          if (!pair || pair[1].toUpperCase() === 'ZZ' || /[^\x00-\x7f]/.test(pair[2])) return '';
          codes.push(pair[1].toUpperCase());
          row = pair[2];
        }
        return row.toLowerCase().replace(/\.$/, '');
      });
      if (!names.length || names.length > 256 || new Set(names).size !== names.length ||
          !names.every(valid)) {
        if (quiet) return null;
        feedback.textContent = title(byCountry ? 'countryMismatch' : 'domainInvalid');
        field.focus();
        return null;
      }
      if (byCountry) return names.map((domain, i) => ({domain, country:codes[i]}));
      return {schema:1, rules:names.map(match => ({match, action:'allow'}))};
    }
    field.addEventListener('input', () => {
      feedback.textContent = '';
      changed();
    });
    if (!byCountry || restoring) return {box, field, policy};

    const base = node('input'), sample = hint(''), preview = node('div');
    Object.assign(base, {autocomplete:'off', spellcheck:false, placeholder:'site.invalid, second.invalid'});
    sample.style.overflowWrap = preview.style.overflowWrap = 'anywhere';
    preview.id = 'vpn-country-preview';
    preview.setAttribute('role', 'status');
    function preset() {
      // Check the whole paste before adding any names. A truncated entry may
      // still be a valid domain but no longer the one the user approved.
      if (base.value.length > 128 * 264 || /[^\x00-\x7f]/.test(base.value)) return [];
      const domains = base.value.split(',');
      if (domains.length > 128) return [];
      const names = new Set();
      for (const part of domains) {
        const domain = part.trim().toLowerCase().replace(/\.$/, '');
        if (domain.startsWith('www.') || !valid(domain) || !valid('www.' + domain) ||
            names.has(domain)) return [];
        names.add(domain);
        names.add('www.' + domain);
      }
      return [...names];
    }
    function append(names) {
      const next = [field.value.trimEnd(), ...names.map(name => 'DIRECT ' + name)].filter(Boolean).join('\n');
      if (!policy(false, next)) return false;
      field.value = next;
      field.dispatchEvent(new Event('input'));
      return true;
    }
    const add = button(title('directAdd'), () => {
      const names = preset();
      if (!names.length || !append(names)) return;
      base.value = '';
      resetPreset();
    });
    function resetPreset() {
      const names = preset();
      add.disabled = !names.length;
      sample.textContent = names.join(' · ') || (base.value ? title('domainInvalid') : '');
    }
    resetPreset();
    base.addEventListener('input', () => {
      resetPreset();
      changed();
    });
    const presets = countryPresets({valid, append, changed,
      saveDraft:() => field.value.trim() ? policy(true) : [],
      openDraft(text, prior) {
        if (text.trim() && !policy(true, text)) throw new Error();
        if ((field.value || prior || base.value) && !confirm(title('replaceRouteDraft'))) return false;
        field.value = text.trim();
        base.value = '';
        resetPreset();
        field.dispatchEvent(new Event('input'));
        return true;
      }});
    box.addEventListener('input', presets.cancelRead, true);
    box.append(hint(title('directHint')), node('label', '', title('directDomain'), base), sample, add,
      presets.panel, preview);
    function review() {
      preview.replaceChildren();
      const plan = policy(true);
      if (!plan) return;
      preview.append(node('strong', '', title('directPreview')));
      const exits = [...selection.keys()];
      for (const row of plan) {
        const matches = exits.filter(exit => exit.verified_country === row.country);
        const exit = row.country === 'DIRECT' ? '' :
          ' · ' + (matches.length === 1 ? candidateLabel(matches[0]) : title('countryMismatch'));
        preview.append(node('div', '', row.domain + ' → ' + row.country + exit));
      }
      if (plan.some(row => row.country === 'DIRECT')) preview.append(node('strong', '', title('directExposure')));
    }
    field.addEventListener('input', review);
    function clear() {
      field.value = base.value = feedback.textContent = '';
      presets.clear();
      resetPreset();
      review();
    }
    return {box, field, policy, clear, review, direct:() => /^\s*DIRECT\s/im.test(field.value)};
  }
  function networkPause(state) {
    switch (state) {
      case 'captive_portal': return title('portalSignIn');
      case 'network_limited': return title('portalLimited');
      case 'network_unsettled': return title('portalWaiting');
      default: return '';
    }
  }
  function restoreHint(code) {
    switch (code) {
      case 'country_unverified': case 'country_minimum': return title('countryMismatch');
      case 'invalid_policy': return title('domainMismatch');
      case 'sleeping': return title('sleeping');
      case 'network_limited': return title('portalLimited');
      case 'network_offline': case 'captive_portal': case 'network_unsettled': return title('restoreOffline');
      case 'vault_locked': case 'vault_unavailable': return title('restoreUnlock');
      case 'clock_rollback': case 'clock_unavailable': return title('restoreClock');
      case 'too_many_grants': return title('restoreLimit');
      case 'preview_expired': case 'confirmation_stale': case 'busy': return title('restoreExpired');
      case 'owner_changed': case 'record_expired': case 'unknown_restore': case 'format_incompatible':
        return title('restoreUnavailable');
      case 'store_unavailable': return title('storageProblem');
      case 'not_checked': return uiLabel('personal.unchecked');
      case 'check_failed': return uiLabel('personal.checkFailed');
      case 'access_expired': case 'check_expired': return uiLabel('personal.expired');
      case 'quarantined': return uiLabel('personal.quarantined');
      case 'over_limit': return uiLabel('personal.limitReached');
      case 'denylisted': return uiLabel('personal.blocked');
      case 'access_missing': case 'deleting': return uiLabel('personal.unavailable');
      default: return title('restoreCheck');
    }
  }

  let generation = 0, cancelMac;
  document.addEventListener('visibilitychange', () => { if (document.hidden) cancelMac?.(); });
  let wakeTimer, wakeSoon;
  function stopWake() {
    cancelMac?.();
    cancelMac = null;
    clearTimeout(wakeTimer);
    wakeSoon = null;
  }
  window.addEventListener('online', () => wakeSoon?.());
  window.addEventListener('offline', () => wakeSoon?.());
  document.addEventListener('visibilitychange', () => wakeSoon?.());
  let udpExpiryTimer;
  let routerExpiryTimer, routerToken;
  function cancelRouterReview(token = routerToken) {
    if (!token) return;
    if (routerToken === token) routerToken = null;
    // The local review disappears immediately. The server also expires tokens independently.
    post({action:'router-revoke', preview_token:token}).catch(() => {});
  }
  let activeLink, disposeInvite;
  function clearLink() {
    disposeInvite?.();
    disposeInvite = null;
    if (!activeLink) return;
    clearTimeout(activeLink.timer);
    activeLink.field.value = '';
    activeLink.container.replaceChildren();
    activeLink = null;
  }
  function reset() {
    stopWake();
    clearLink();
    clearTimeout(udpExpiryTimer);
    clearTimeout(routerExpiryTimer);
    cancelRouterReview();
    generation++;
    root.replaceChildren(button(title('open'), load));
  }
  function macosTunPanel(current) {
    const label = key => uiLabel('macStatus.' + key);
    const service = key => uiLabel('windowsTun.' + key);
    const route = key => uiLabel('windowsRoutes.' + key);
    const names = {once:service('status'), after_start:label('after_start'), after_stop:label('after_stop')};
    const message = hint('');
    message.setAttribute('role', 'status');
    const choices = Object.keys(names).map(mode => button(names[mode], () => run(mode)));
    const cancel = button(uiLabel('pacPort.cancel'), () => stop(uiLabel('sshPort.batchCancelled')));
    cancel.hidden = true;
    const panel = node('details', 'advanced-accordion', node('summary', '', label('title')),
      hint(label('scope')), node('div', 'button-row', ...choices, cancel), message);
    panel.id = 'vpn-macos-tun';
    const visible = () => current === generation && panel.open && panel.isConnected &&
      !document.hidden && panel.getClientRects().length > 0;
    const request = (body, timeoutMs) => api('/api/macos-tun', body, {timeoutMs});
    const revoke = token => request({action:'cancel', token}, 2000).catch(() => {});
    let active;
    function stop(text) {
      const job = active;
      active = null;
      if (job?.token) revoke(job.token);
      cancel.hidden = true;
      for (const control of choices) control.disabled = false;
      message.textContent = text;
    }
    function describe(state, mode) {
      const routes = {utun:'utun', other:route('other'), no_route:route('no_route'),
        unknown:route('unknown'), blocked:uiLabel('personal.blocked')};
      const jobs = {running:service('running'), stopped:uiLabel('traffic.stopped'), missing:route('missing'),
        transition:service('transition'), changed:route('changed'), unknown:route('unknown'), unexpected:label('changed')};
      const cores = {matched:label('matched'), not_checked:route('not_checked'), changed:route('changed'),
        unexpected:label('changed'), unknown:route('unknown')};
      const dns = {same_utun:label('shared'), other:route('other'), scoped:label('scoped'),
        unscoped:label('unscoped'), no_server:route('no_server'), unknown:route('unknown')};
      const lines = [label('signed'), 'launchd · ' + jobs[state.service], 'Mihomo · ' + cores[state.core],
        'IPv4 · ' + routes[state.ipv4], 'IPv6 · ' + routes[state.ipv6], 'DNS · ' + dns[state.dns]];
      if (state.signatures_verified !== true || state.protection_verified !== false ||
          state.ownership_verified !== false || state.installed_profile_verified !== false ||
          [state.done,state.matched_twice,state.shared_utun,state.desktop_approval_present,
           state.local_checks_match].some(value => typeof value !== 'boolean') ||
          !Object.hasOwn(jobs, state.service) || !Object.hasOwn(cores, state.core) ||
          !Object.hasOwn(routes, state.ipv4) || !Object.hasOwn(routes, state.ipv6) || !Object.hasOwn(dns, state.dns))
        throw new Error();
      const both = state.ipv4 === 'utun' && state.ipv6 === 'utun';
      const running = state.service === 'running' && state.core === 'matched' && state.shared_utun;
      const stopped = state.service === 'stopped' && state.core === 'not_checked' &&
        [state.ipv4,state.ipv6].every(value => ['other','no_route'].includes(value));
      if ((state.shared_utun && !both) || state.local_checks_match !== running ||
          (state.matched_twice && (!state.done || mode === 'once' ||
            !(mode === 'after_start' ? running : stopped)))) throw new Error();
      if (!state.desktop_approval_present) lines.push(label('standalone'));
      if (both) lines.push(label(state.shared_utun ? 'shared' : 'different'));
      if (state.hint === 'check_local_tools') lines.push(label('access'));
      else if (state.service === 'missing') lines.push(label('installation'));
      else if (state.service === 'running' && !state.shared_utun) lines.push(route('review_both_routes'));
      if (state.matched_twice) lines.push(label('stable'));
      return lines.join(' · ');
    }
    async function run(mode) {
      if (active || !visible() || !confirm([names[mode], label('ask'), label('scope')].join('\n\n'))) return;
      const job = active = {};
      const live = () => active === job && visible();
      const start = performance.now(), until = Date.now() + 30000;
      const left = () => Math.ceil(Math.min(until - Date.now(), 30000 - (performance.now() - start)));
      for (const control of choices) control.disabled = true;
      cancel.hidden = false;
      let last = '';
      message.textContent = uiLabel('personal.working');
      try {
        const {token} = await request({action:'begin', mode, confirm:true}, 30000);
        if (typeof token !== 'string' || !/^[0-9a-f]{32}$/.test(token)) throw new Error();
        job.token = token;
        if (!live()) {
          job.token = null;
          return revoke(token);
        }
        while (live() && left() > 0) {
          const state = await request({action:'read', token}, Math.max(1, left()));
          if (!live()) return;
          if (left() <= 0) break;
          last = describe(state, mode);
          if (state.done) {
            job.token = null;
            return stop(last);
          }
          message.textContent = last + ' ' + service('watching');
          await new Promise(resolve => setTimeout(resolve, Math.min(1000, left())));
        }
        if (live()) stop(last + ' ' + service('timedOut'));
      } catch (error) {
        if (!live()) return;
        if (error.status) job.token = null;
        if (left() <= 0 || error.code === 'timed_out') stop(last + ' ' + service('timedOut'));
        else if (['ordinary_user_required','access_denied'].includes(error.code)) stop(label('access'));
        else if (['changed_file','unsafe_path','unsafe_installation'].includes(error.code)) stop(label('changed'));
        else if (['signature_unverified','desktop_signature_unverified','missing_installation'].includes(error.code))
          stop(label('installation'));
        else stop(service('unknown'));
      } finally {
        if (active === job) stop('');
      }
    }
    cancelMac = () => stop('');
    panel.addEventListener('toggle', () => { if (!panel.open) stop(''); });
    return panel;
  }
  function windowsTunPanel(current) {
    const label = key => uiLabel('windowsTun.' + key);
    const route = key => uiLabel('windowsRoutes.' + key);
    const postService = (data, timeoutMs = 35000) => api('/api/windows-tun', data, {timeoutMs});
    const message = hint('');
    message.setAttribute('role','status');
    const actions = node('div', 'button-row');
    const refresh = button(label('status'), () => run());
    const panel = node('details', 'advanced-accordion',
      node('summary', '', label('title')), hint(label('scope')), refresh, message, actions);
    panel.id = 'vpn-windows-tun';
    let sequence = 0;
    const visible = () => current === generation && panel.open && panel.isConnected &&
      !document.hidden && panel.getClientRects().length > 0;

    function describe(state) {
      const lines = [label(state.state)];
      if (state.failed) {
        const code = state.service_code;
        if (Number.isInteger(code) && code >= 1 && code <= 10) {
          const key = [null, 'unavailable', 'unavailable', 'adapterError', 'coreError', 'coreError',
            'coreError', 'guardError', 'guardError', 'guardError', 'gatewayError'][code];
          lines.push(label(key) + ' (SCM ' + code + ')');
        } else lines.push(label(state.crashed ? 'crash' : 'unavailable'));
      }
      if (state.resume) lines.push(label('resume'));
      if (state.state === 'stopped' && !state.actions.includes('start')) lines.push(label('held'));
      return lines;
    }

    async function run(action, review) {
      if (refresh.disabled || !visible()) return;
      if (action) {
        const warning = label(action === 'start' ? 'confirmStart' : 'confirmStop');
        if (!confirm([warning, review.resume ? label('resume') : '', label('observe'), route('scope')]
            .filter(Boolean).join('\n\n'))) return;
      }
      const job = ++sequence, view = visibility;
      const live = () => job === sequence && view === visibility && visible();
      refresh.disabled = true;
      actions.replaceChildren();
      message.textContent = uiLabel('personal.working');
      let until, started, lastCheck = '';
      const remaining = () => Math.min(until - Date.now(), 30000 - (performance.now() - started));
      try {
        if (action) {
          const result = await postService({action, token:review.token, confirm:true});
          if (!live()) return;
          if (result.queued !== action) throw new Error();
          started = performance.now();
          until = Date.now() + 30000;
        }
        let previous = '', state;
        for (let attempt = 0; live(); attempt++) {
          let report;
          if (action) {
            // Only confirmed, local reads repeat. A manual status check replaces the watch.
            refresh.disabled = false;
            await new Promise(resolve => setTimeout(resolve, Math.min(attempt ? 1000 : 350, remaining())));
            if (!live()) return;
            if (remaining() <= 0) throw new Error();
            refresh.disabled = true;
            try {
              report = await api('/api/personal/vpn-preview', {action:'windows-status', confirm:true},
                {timeoutMs:Math.max(1, Math.ceil(remaining()))});
            } catch (error) {
              if (error.status !== 409 || error.code !== 'busy') throw error;
              previous = '';
              continue;
            }
            if (!live()) return;
            if (remaining() <= 0 || report.ownership_verified !== false || report.protection_verified !== false ||
                typeof report.local_checks_match !== 'boolean') throw new Error();
          }
          state = await postService({action:'status'}, action ? Math.max(1, Math.ceil(remaining())) : 35000);
          if (!live()) return;
          if ((action && remaining() <= 0) || !['active','stopped','transition'].includes(state.state) ||
              state.protection_verified !== false || !Array.isArray(state.actions)) throw new Error();
          const lines = describe(state);
          if (!action) {
            message.textContent = lines.join(' ');
            break;
          }
          const {interface:link, ipv4, ipv6} = report;
          const ready = state.state === 'active' && report.local_checks_match && link === 'up' &&
            ipv4 === 'adapter' && ipv6 === 'adapter';
          const stopped = state.state === 'stopped';
          const adapterGone = ['inactive','missing'].includes(link) &&
            [ipv4, ipv6].every(value => ['other','no_route','uncompared'].includes(value));
          const sample = JSON.stringify([state.state, link, ipv4, ipv6]);
          const stable = state.unchanged === true && sample === previous;
          previous = sample;
          const done = stable && (stopped ? state.failed || action === 'start' || adapterGone :
            action === 'start' && ready);
          if (state.state === 'active') lines[0] = label('running');
          if (state.state === 'transition') lines[0] = uiLabel('personal.working');
          lines.push('pwbtun0 · ' + route(link), 'IPv4 · ' + route(ipv4) + ' · IPv6 · ' + route(ipv6));
          if (ready && done) lines.push(route('verify_ownership_and_traffic_separately'), route('scope'));
          else if (report.hint === 'check_ip_helper') lines.push(route('check_ip_helper'));
          else if (state.state === 'active' && action === 'start' && !ready) lines.push(label('reconnecting'));
          if (done && stopped && action === 'start' && !state.failed) lines.push(label('unavailable'));
          lastCheck = lines.join(' ');
          if (!done) lines.push(label('watching'));
          message.textContent = lines.join(' ');
          if (done) break;
        }
        if (live() && /^[0-9a-f]{64}$/.test(state.token)) {
          for (const op of ['start','stop']) {
            if (state.actions.includes(op)) actions.append(button(label(op), () => run(op, state)));
          }
        }
      } catch (error) {
        if (live()) {
          if (error.code === 'preview_expired') message.textContent = title('restoreExpired');
          else if (until && remaining() <= 0) message.textContent = [lastCheck, label('timedOut')].join(' ');
          else message.textContent = label('unknown') + ' ' + label('unavailable');
        }
      } finally {
        if (job === sequence) {
          refresh.disabled = false;
          if (view !== visibility || !visible()) message.textContent = label('unknown');
        }
      }
    }
    panel.addEventListener('toggle', () => {
      sequence++;
      refresh.disabled = false;
      actions.replaceChildren();
      message.textContent = '';
      if (panel.open) run();
    });
    return panel;
  }
  function linuxTunPanel(current) {
    const label = key => uiLabel('linuxTun.' + key);
    const postLinux = data => api('/api/linux-tun', data, {timeoutMs:30000});
    const message = hint('');
    message.setAttribute('role','status');
    const actions = node('div', 'button-row');
    const refresh = button(label('status'), () => run());
    const panel = node('details', 'advanced-accordion',
      node('summary', '', label('title')), hint(label('scope')), refresh, message, actions);
    panel.id = 'vpn-linux-tun';
    const prompts = {start:'confirmStart', stop:'confirmStop', release:'confirmRelease',
      homeStart:'confirmHomeStart', homeStop:'confirmHomeStop'};
    const visible = () => current === generation && panel.open && panel.isConnected;
    const complete = (action, state) => {
      const home = state.home_unit;
      if (action === 'start') return state.core === 'failed' ||
        (state.ready && (!home || home === 'active' || home === 'failed'));
      if (action === 'stop') return state.core === 'stopped' && state.interface === 'missing' &&
        (!home || home === 'stopped' || home === 'failed');
      if (action === 'homeStart') return home === 'active' || home === 'failed';
      if (action === 'homeStop') return home === 'stopped' || home === 'failed';
      if (action === 'release') return state.guard_unit === 'stopped';
      return true;
    };
    async function run(action, token, sharing) {
      if (refresh.disabled || !visible()) return;
      const prompt = action === 'start' && sharing ? 'confirmHomeTunnel' : prompts[action];
      if (action && !confirm(label(prompt))) return;
      refresh.disabled = true;
      actions.replaceChildren();
      message.textContent = uiLabel('personal.working');
      try {
        if (action) {
          const result = await postLinux({action, token, confirm:true});
          if (result.queued !== action) throw new Error();
        }
        let state;
        for (let attempt = 0; visible() && attempt < 12; attempt++) {
          if (action) await new Promise(resolve => setTimeout(resolve, attempt === 0 ? 300 : 1000));
          if (!visible()) return;
          state = await postLinux({action:'status'});
          if (complete(action, state)) break;
        }
        if (!visible()) return;
        const idle = state.core === 'stopped' && state.guard_unit === 'stopped';
        message.textContent = label(state.ready ? 'active' : state.guard_unit === 'active' ? 'held' :
          idle ? 'idle' : 'missing');
        if (state.home_unit) {
          const key = state.home_unit === 'active' && state.ready ? 'homeActive' :
            state.home_unit === 'stopped' ? 'homeOff' : 'homeError';
          message.textContent += ' ' + label(key);
        }
        if (state.release_managed === true) message.textContent += ' ' + label('managed');
        if (action && (!complete(action, state) || state.core === 'failed')) {
          message.textContent += ' ' + label('failed');
        }
        if (/^[0-9a-f]{64}$/.test(state.token) && Array.isArray(state.actions)) {
          for (const op of ['start','stop','homeStart','homeStop','release']) {
            if (state.actions.includes(op)) actions.append(button(label(op), () => run(op, state.token, state.home_unit)));
          }
        }
      } catch {
        if (visible()) message.textContent = label('failed');
      } finally {
        refresh.disabled = false;
      }
    }
    panel.addEventListener('toggle', () => {
      actions.replaceChildren();
      if (panel.open) run();
    });
    return panel;
  }
  function offerInstalledTunnel(current) {
    const label = key => uiLabel('tunSession.' + key);
    const status = hint(label('scope'));
    status.setAttribute('role', 'status');
    const controls = node('div', 'button-row');
    const active = () => current === generation && controls.isConnected;
    const show = button(label('show'), async () => {
      if (!active() || show.disabled || document.hidden || !confirm(label('confirm'))) return;
      show.disabled = true;
      status.textContent = uiLabel('personal.working');
      try {
        const answer = await api('/api/tun-session', {action:'enable', confirm:true}, {timeoutMs:65000});
        if (!active()) return;
        if (answer.enabled === false) {
          status.textContent = label('cancelled');
          return;
        }
        const choices = {linux:['linuxTun', linuxTunPanel], win32:['windowsTun', windowsTunPanel],
          darwin:['macosTun', macosTunPanel]};
        if (answer.enabled !== true || !Object.hasOwn(choices, answer.platform)) throw new Error();
        const [key, makePanel] = choices[answer.platform];
        delete anchor.dataset.tunSession;
        anchor.dataset[key] = '1';
        const panel = makePanel(current);
        controls.replaceWith(panel);
        panel.querySelector('summary')?.focus();
      } catch {
        if (active()) status.textContent = label('failed');
      } finally {
        if (active()) show.disabled = false;
      }
    });
    controls.append(show, status);
    return controls;
  }
  async function load() {
    stopWake();
    clearLink();
    clearTimeout(udpExpiryTimer);
    clearTimeout(routerExpiryTimer);
    cancelRouterReview();
    const current = ++generation;
    const message = hint(uiLabel('provider.loading'));
    message.setAttribute('role', 'status');
    const details = node('div');
    const linux = anchor.dataset?.linuxTun === '1';
    const macos = anchor.dataset?.macosTun === '1';
    const off = hint('');
    root.replaceChildren(node('div', 'card-title', node('h2', '', title('title')),
      node('div', 'button-row', button(uiLabel('traffic.refresh'), load),
        button(uiLabel('personal.close'), reset))), ...(linux || macos ? [] : [off]), hint(title('use')), details, message);
    const active = () => current === generation && root.isConnected;
    let status;
    try {
      status = await readDeviceStatus('vpn', active);
    } catch (error) {
      if (active()) message.textContent = error?.code === 'busy' ? uiLabel('grantDesk.busy') : title('failed');
      return;
    }
    if (!active()) return;
    async function deviceSnapshot(control) {
      const latest = await readDeviceStatus('vpn', () => active() && control.isConnected);
      if (!active() || !control.isConnected) throw new Error();
      if (latest.delivery?.revision !== status.delivery?.revision || latest.delivery?.sleeping) {
        reset();
        throw new Error();
      }
      if (!['ok', 'not_created'].includes(latest.devices.store)) throw new Error();
      return latest;
    }
    message.textContent = '';
    const windows = ['windows-amd64', 'windows-arm64'].includes(status.core.platform);
    off.textContent = windows ? uiLabel('windowsRoutes.scope') : title('off');
    const pause = networkPause(status.delivery?.network_state);
    if (status.delivery?.reason && (status.delivery.sleeping || (!pause && !status.restore?.has_pending))) {
      details.append(hint(title(status.delivery.sleeping ? 'sleeping' : 'interrupted')));
    }
    function confirmed(body) {
      if (status.delivery?.revision) body.delivery_revision = status.delivery.revision;
      return body;
    }
    details.append(hint(title('core') + ' · ' + (status.core.ok ? status.core.version : title('notInstalled'))));
    const inventory = node('div');
    inventory.setAttribute('role','status');
    const review = button(title('reviewCore'), async () => {
      review.disabled = true;
      inventory.replaceChildren(hint(uiLabel('personal.working')));
      try {
        const report = await post({action:'inventory', cpu_info:true});
        if (current !== generation) return;
        inventory.replaceChildren();
        for (const [label, item] of [['activeVersion',report.active], ['previousVersion',report.previous]]) {
          inventory.append(hint(title(label) + ' · ' + (item.version || '—') + ' · ' +
            (item.verified ? title('verified') : item.code)));
        }
        const cpu = report.cpu_info;
        if (cpu?.selected === 'compatible') inventory.append(hint(title('baselineBuild')));
        if (cpu?.selected === 'standard') inventory.append(hint(title('standardBuild')));
        if (cpu?.suggestion === 'arm64') inventory.append(hint(title('armCore')));
        if (cpu?.suggestion === 'compatible') inventory.append(hint(title('baselineSuggested')));
        if (cpu?.avx2 === 'reported') inventory.append(hint(title('avxReported')));
        if (cpu?.avx2 === 'unknown' && report.platform?.endsWith('-amd64')) inventory.append(hint(title('avxUnknown')));
        if (report.repair_available) inventory.append(hint(title('repair')));
        if (report.rollback_available) inventory.append(hint(title('rollback')));
        if (!report.ok && !report.repair_available && !report.rollback_available) {
          inventory.append(hint(title(report.code === 'not_installed' ? 'notInstalled' : 'storageProblem')));
        }
      } catch {
        if (current === generation) inventory.replaceChildren(hint(title('storageProblem')));
      } finally {
        review.disabled = false;
      }
    });
    details.append(review, inventory, localRoutesPanel(current, windows));
    if (status.core.ok && ['darwin-amd64', 'darwin-arm64'].includes(status.core.platform))
      details.append(macAppCheck(status, active));
    if (anchor.dataset?.tunSession === '1') details.append(offerInstalledTunnel(current));
    if (anchor.dataset?.windowsTun === '1') details.append(windowsTunPanel(current));
    if (macos) details.append(macosTunPanel(current));
    if (linux) details.append(linuxTunPanel(current));
    const devices = node('div'), secretLink = node('div'), restores = node('div');
    let removing = false;
    async function revoke(id) {
      if (removing || current !== generation || !confirm(title('revokeConfirm'))) return;
      removing = true;
      clearLink();
      try {
        const remaining = await post(id ? {action:'revoke',id,confirm:true} : {action:'revoke-all',confirm:true});
        if (current === generation) drawDevices(remaining);
      } catch {
        message.textContent = title('failed');
      } finally {
        removing = false;
      }
    }
    async function renew(grant, field, directField) {
      if (removing || current !== generation || !field.reportValidity() ||
          !Number.isInteger(field.valueAsNumber)) return;
      let direct = {};
      if (directField) {
        const names = directField.value.split(/\r?\n/).map(x => x.trim()).filter(Boolean);
        if (!names.length || names.length > 256 || names.some(name => !/^[a-zA-Z0-9.-]{1,254}$/.test(name))) {
          message.textContent = title('directMismatch');
          directField.focus();
          return;
        }
        direct = directConsent(names.map(name => name.toLowerCase().replace(/\.$/, '')), true);
        if (!direct) return;
      }
      if (!confirm(title('renewConsent'))) return;
      removing = true;
      message.textContent = uiLabel('personal.working');
      try {
        const remaining = await post(confirmed({action:'renew', id:grant.id,
          minutes:field.valueAsNumber, confirm:true, ...direct}));
        if (current !== generation) return;
        drawDevices(remaining);
        message.textContent = title('updated');
      } catch (error) {
        if (current === generation) {
          clearLink();
          message.textContent = title(error?.code === 'preview_expired' ? 'interrupted' :
            directField && error?.code === 'invalid_policy' ? 'directMismatch' : 'failed');
        }
      } finally {
        removing = false;
      }
    }
    async function rename(grant, field) {
      if (removing || current !== generation || !field.reportValidity()) return;
      removing = true;
      message.textContent = uiLabel('personal.working');
      try {
        const remaining = await post(confirmed({action:'label', id:grant.id, name:field.value.trim(), confirm:true}));
        if (current !== generation) return;
        drawDevices(remaining, grant.id);
        message.textContent = title('nameSaved');
      } catch (error) {
        if (current === generation) message.textContent =
          title(error?.code === 'invalid_label' ? 'invalidName' : error?.code === 'preview_expired' ? 'interrupted' : 'failed');
      } finally {
        removing = false;
      }
    }
    function profileStates(dns) {
      const text = key => uiLabel('deviceRefresh.' + key);
      return {waiting:text('waitNone'), started:text('started'), sent:text('sent'),
        not_modified:text('noBody'), write_failed:text('write_failed'), refused:text('refused'),
        superseded:dns ? title('dnsSuperseded') : text('previous'), revoked:title('grant_revoked'),
        expired:title('grant_expired'), access_conflict:title('grant_access_changed')};
    }
    function showProfileUpdates(output, result, chosen, dns = false) {
      const text = (key, values) => uiLabel('deviceRefresh.' + key, values);
      const rows = result.devices;
      if (!Array.isArray(rows) || rows.length !== chosen.length ||
          rows.some((row, i) => row.id !== chosen[i].point.id ||
            (dns && row.revision !== chosen[i].point.revision) ||
            (row.full && (row.full.revision !== chosen[i].point.revision ||
             !(row.full.number > chosen[i].point.after))))) throw new Error();
      const states = profileStates(dns);
      const count = rows.filter(r => r.full).length;
      if (dns && (result.counts.full !== count || result.counts.total !== rows.length)) throw new Error();
      output.replaceChildren(node('strong', '', text('waitCount', {count, total:rows.length})));
      rows.forEach((row, i) => {
        const status = Object.hasOwn(states, row.result) ? states[row.result] : title('grant_unavailable');
        const previous = row.full && row.result !== 'sent' ? text('currentFile') : '';
        output.append(hint([chosen[i].label, status, previous].filter(Boolean).join(' · ')));
      });
    }
    function profileUpdates(active) {
      const text = (key, values) => uiLabel('deviceRefresh.' + key, values);
      const candidates = active.filter(d => d.invitation === 'claimed' && d.profile_refresh);
      if (candidates.length < 2) return;
      const box = node('fieldset', '', node('legend', '', text('waitBatch')), hint(text('waitHint')));
      const output = node('div');
      output.setAttribute('role', 'status');
      const choices = candidates.map(({grant, device_name, profile_refresh:sample}) => {
        const label = [device_name, grant.id.slice(-8), 'r' + sample.revision].filter(Boolean).join(' · ');
        const control = checkbox(label);
        box.append(control.label);
        return {input:control.input, label, point:{id:grant.id, revision:sample.revision, after:sample.number}};
      });
      const selection = () => choices.filter(choice => choice.input.checked);
      const counter = hint('');
      function update() {
        const count = selection().length;
        counter.textContent = uiLabel('grantDesk.selected', {count, total:choices.length});
        check.disabled = count < 2 || count > 32;
        output.replaceChildren();
      }
      const check = button(text('waitBatch'), async () => {
        const chosen = selection();
        if (check.disabled || !box.isConnected || current !== generation || chosen.length < 2) return;
        check.disabled = true;
        choices.forEach(choice => { choice.input.disabled = true; });
        output.textContent = uiLabel('personal.working');
        try {
          const result = await post({action:'wait-profiles', devices:chosen.map(c => c.point), timeout:3});
          if (current !== generation || !box.isConnected) return;
          showProfileUpdates(output, result, chosen);
        } catch {
          if (current === generation && box.isConnected) output.textContent = title('failed');
        } finally {
          choices.forEach(choice => { choice.input.disabled = false; });
          check.disabled = false;
        }
      });
      box.addEventListener('change', update);
      box.append(counter, check, output);
      devices.append(box);
      update();
    }
    function regionalDns(active) {
      const local = active.filter(d => !d.invitation && !d.grant.country_routed &&
        ['clash', 'sing-box'].includes(d.kind) && d.grant.selection?.length === 1);
      if (!status.delivery || pause || status.delivery.sleeping) return;
      const panel = node('div'), receipts = node('div');
      const live = () => current === generation && panel.isConnected;
      const delivery_revision = status.delivery.revision;
      const view = button(title('dnsReceipts'), async () => {
        if (!live() || view.disabled || removing) return;
        view.disabled = true;
        receipts.replaceChildren(hint(uiLabel('personal.working')));
        try {
          const result = await post({action:'subscription-dns-receipts', delivery_revision});
          if (!live()) return;
          receipts.replaceChildren();
          for (const {country, transport, wait} of result.receipts) {
            const summary = [country, 'v' + wait.dns_revision, transport === 'dot' ? 'DoT' : 'DoH'].join(' · ');
            // Preserve ended links and the exact order even if this tab's
            // active device list has since changed.
            delivery(summary, wait, wait.devices.map(point => {
              const item = local.find(d => d.grant.id === point.id);
              return {point, label:[item?.device_name, point.id.slice(-8), item?.kind].filter(Boolean).join(' · ')};
            }));
          }
          if (!result.receipts.length) receipts.append(hint(title('dnsEmpty')));
        } catch {
          if (live()) receipts.replaceChildren(hint(title('dnsWaitFailed')));
        } finally {
          view.disabled = false;
        }
      });
      const review = button(title('dnsReview'), async () => {
        if (!live() || review.disabled) return;
        review.disabled = true;
        panel.replaceChildren(hint(uiLabel('personal.working')));
        try {
          const info = await post({action:'subscription-dns-review', delivery_revision});
          if (!live()) return;
          const eligible = local.filter(item => info.ids.includes(item.grant.id));
          if (eligible.length < 2) panel.replaceChildren(hint(title('dnsTooFew')));
          else choose(info, eligible);
        } catch {
          if (live()) panel.replaceChildren(hint(title('dnsUnavailable')));
        } finally {
          review.disabled = false;
        }
      });
      if (local.length >= 2) devices.append(review);
      devices.append(panel, view, receipts);

      function choose({approval, transport, ca_sha256, sing_box:limits}, eligible) {
        const summary = [approval.country, 'v' + approval.revision, transport === 'dot' ? 'DoT' : 'DoH'].join(' · ');
        const box = node('fieldset', '', node('legend', '', summary), hint(title('dnsScope')));
        for (const [name, hash] of [['regionPublisher',approval.publisher_sha256],
          ['regionRelease',approval.release_sha256], ['pin',approval.binding_sha256], ['ca',ca_sha256]]) {
          const code = node('code');
          for (let i = 0; i < hash.length; i += 16) code.append(hash.slice(i, i + 16), node('wbr'));
          box.append(node('p', 'hint', uiLabel('dnsGateway.' + name), ' ', code));
        }
        const choices = eligible.map(({grant, kind, credentials, device_name}) => {
          const id = grant.id.slice(-8);
          const label = [device_name, id, kind, uiLabel('deviceRefresh.' + (credentials ? 'credentials' : 'pinPublic')),
            grant.destination_restricted ? title('domainRestricted') : ''].filter(Boolean).join(' · ');
          const version = kind === 'sing-box' ? node('input') : null;
          const consent = checkbox(label + ' · ' + title(version ? 'dnsEmbed' : 'dnsTrust'));
          if (version) {
            Object.assign(version, {type:'text', maxLength:11, autocomplete:'off', placeholder:'X.Y.Z'});
            box.append(node('label', '', uiLabel('vpn.dnsVersion', {id, min:limits.profile_minimum_version,
              max:limits.maximum_verified_version}), version));
            version.addEventListener('input', () => { consent.input.checked = false; update(); });
          }
          box.append(consent.label);
          return {label, input:consent.input, version, device:{id:grant.id, format:kind, credentials}};
        });
        const selected = () => choices.filter(c => c.input.checked);
        const counter = hint('');
        const number = v => v.split('.').reduce((total, part) => total * 1000 + Number(part), 0);
        function update() {
          for (const {input, version} of choices) {
            if (version) input.disabled = !/^(?:0|[1-9][0-9]{0,2})(?:\.(?:0|[1-9][0-9]{0,2})){2}$/.test(version.value) ||
              number(version.value) < number(limits.profile_minimum_version) ||
              number(version.value) > number(limits.maximum_verified_version);
          }
          const count = selected().length;
          counter.textContent = uiLabel('grantDesk.selected', {count, total:choices.length});
          apply.disabled = count < 2 || count > 32;
        }
        const apply = button(title('dnsApply'), async () => {
          if (!live() || !box.isConnected || apply.disabled || removing || view.disabled) return;
          const chosen = selected();
          const items = chosen.map(({device, version}) => ({...device, confirm:true,
            ...(version ? {client_version:version.value, ca_sha256} : {})}));
          const names = chosen.map(c => c.label + (c.version ? ' · ' + c.version.value : ''));
          if (!confirm([title('dnsConfirm'), summary, ...names].join('\n'))) return;
          removing = view.disabled = review.disabled = box.disabled = true;
          // A new assignment can supersede results already on screen, even
          // when its HTTP response never reaches this tab.
          receipts.replaceChildren();
          counter.textContent = uiLabel('personal.working');
          try {
            const response = await post({action:'subscription-dns-batch', observe:true, confirm:true,
              devices:items, approval, delivery_revision});
            if (!live()) return;
            const wait = response.wait;
            if (response.dns_revision !== approval.revision || response.transport !== transport ||
                wait.action !== 'wait-profiles' || wait.dns_revision !== approval.revision ||
                wait.devices.length !== items.length || response.ids.length !== items.length ||
                items.some(({id}, i) => response.ids[i] !== id || wait.devices[i].id !== id)) throw new Error();
            panel.replaceChildren();
            delivery(summary, wait, chosen.map((c, i) => ({label:c.label, point:wait.devices[i]})), true);
          } catch {
            if (live()) panel.replaceChildren(hint(title('dnsFailed')));
          } finally {
            removing = view.disabled = review.disabled = false;
          }
        });
        box.addEventListener('change', update);
        box.append(counter, apply);
        update();
        panel.replaceChildren(box);
      }

      function delivery(summary, wait, chosen, fresh = false) {
        if (wait.action !== 'wait-profiles' || !/^[0-9a-f]{64}$/.test(wait.dns_batch) ||
            !Number.isSafeInteger(wait.dns_revision) || wait.dns_revision < 1 ||
            chosen.length < 2 || chosen.length > 32) throw new Error();
        const output = node('div');
        output.setAttribute('role', 'status');
        if (fresh) output.append(hint(title('dnsSent')));
        output.append(...chosen.map(c => hint(c.label)));
        function showRemaining({devices, counts}) {
          const states = profileStates(true);
          const {full, total, excluded} = counts;
          if (!Array.isArray(devices) || total !== chosen.length || !Number.isInteger(full) || full < 0 ||
              !excluded || Array.isArray(excluded)) throw new Error();
          let accounted = full + devices.length;
          const lines = [];
          for (const [reason, count] of Object.entries(excluded)) {
            if (!['superseded', 'revoked', 'expired', 'access_conflict'].includes(reason) ||
                !Number.isInteger(count) || count < 1) throw new Error();
            lines.push(hint(count + ' · ' + states[reason]));
            accounted += count;
          }
          if (accounted !== total) throw new Error();
          let previous = -1;
          for (const {id, format, result, next} of devices) {
            const index = chosen.findIndex(c => c.point.id === id);
            if (index <= previous || !['clash', 'sing-box'].includes(format) ||
                !['waiting', 'started', 'not_modified', 'write_failed', 'refused'].includes(result) ||
                next !== (result === 'started' ? 'wait' : result === 'refused' ? 'review' : 'refresh')) throw new Error();
            previous = index;
            const item = local.find(d => d.grant.id === id);
            const instruction = next === 'review' ? uiLabel('nodePort.subscriptionReview') :
              next === 'refresh' && result !== 'write_failed' ? uiLabel('inviteDelivery.waiting') : '';
            lines.push(hint([item?.device_name, id.slice(-8), format, states[result], instruction].filter(Boolean).join(' · ')));
          }
          output.replaceChildren(node('strong', '', uiLabel('deviceRefresh.waitCount', {count:full, total})), ...lines);
        }
        const check = button(title('dnsCheck'), () => read(false));
        const remaining = button(uiLabel('nodePort.retry'), () => read(true));
        async function read(onlyRemaining) {
          if (!live() || !box.isConnected || box.disabled || check.disabled) return;
          check.disabled = remaining.disabled = true;
          output.textContent = uiLabel('personal.working');
          try {
            const result = await post(onlyRemaining ?
              {action:'subscription-dns-remaining', delivery_revision, dns_batch:wait.dns_batch} :
              {action:'wait-profiles', devices:wait.devices, timeout:3,
                dns_revision:wait.dns_revision, dns_batch:wait.dns_batch});
            if (!live() || !box.isConnected) return;
            if (result.dns_revision !== wait.dns_revision) throw new Error();
            if (onlyRemaining) showRemaining(result);
            else showProfileUpdates(output, result, chosen, true);
          } catch {
            if (live()) output.textContent = title('dnsWaitFailed');
          } finally {
            check.disabled = remaining.disabled = false;
          }
        }
        const forget = button(title('dnsForget'), async () => {
          if (!live() || !box.isConnected || removing || view.disabled ||
              !confirm([title('dnsForgetConfirm'), summary, ...chosen.map(c => c.label)].join('\n'))) return;
          removing = view.disabled = box.disabled = true;
          try {
            const result = await post({action:'subscription-dns-forget', delivery_revision,
              dns_batch:wait.dns_batch, confirm:true});
            if (!result.forgotten) throw new Error();
            if (live()) box.replaceWith(hint(title('dnsForgotten')));
          } catch {
            if (live()) output.textContent = title('dnsWaitFailed');
          } finally {
            removing = view.disabled = box.disabled = false;
          }
        });
        const box = node('fieldset', '', node('legend', '', summary), check, remaining, forget, output);
        receipts.append(box);
      }
    }
    let checkClients;
    function compatibility(data) {
      const label = key => uiLabel('vpnCompat.' + key);
      const file = node('input'), result = hint('');
      Object.assign(file, {type:'file', accept:'.json,application/json', autocomplete:'off'});
      result.setAttribute('role', 'status');
      const form = node('fieldset', '', node('legend', '', label('policy')), file, hint(label('help')));
      file.setAttribute('aria-label', label('policy'));
      file.addEventListener('cancel', clear);
      const panel = node('details', 'advanced-accordion', node('summary', '', label('title')), form);
      const binding = {delivery_revision:status.delivery.revision, requirements_revision:data.requirements_revision};
      const rows = data.client_requirements.devices.map(item => {
        const cut = item.id.slice(-8), feedback = hint('');
        const box = node('div', '', node('strong', '', cut + ' · ' + item.format));
        form.append(box);
        if (!item.client) {
          box.append(hint(label('unversioned_format')));
          return {item, feedback};
        }
        const program = node('select'), version = node('input'), core = node('input');
        Object.assign(core, {type:'file', autocomplete:'off'});
        const manual = button(label('manual') + ' · ' + cut, () => {
          core.value = '';
          switchInput();
          version.focus();
        });
        manual.hidden = true;
        function switchInput() {
          clear();
          const selected = !!core.files.length;
          manual.hidden = !selected;
          program.disabled = version.disabled = selected;
          version.value = '';
          program.value = selected ? '' : item.client.program;
        }
        core.addEventListener('change', switchInput);
        core.addEventListener('cancel', clear);
        program.append(new Option('Mihomo', 'mihomo'), new Option('sing-box', 'sing-box'));
        Object.assign(program, {autocomplete:'off', value:item.client.program});
        Object.assign(version, {autocomplete:'off', spellcheck:false, placeholder:'X.Y.Z'});
        const policy = [item.client.program, '≥ ' + item.client.minimum];
        if (item.client.maximum_verified_version) policy.push('≤ ' + item.client.maximum_verified_version);
        if (item.client.version) policy.push(label('saved') + ' ' + item.client.version);
        if (item.pinned_version) policy.push(label('pinned') + ' ' + item.pinned_version);
        if (item.dns_client_version) policy.push('DNS · ' + item.dns_client_version);
        box.append(hint(policy.join(' · ')), node('div', 'button-row',
          node('label', '', label('program') + ' · ' + cut, program),
          node('label', '', label('version') + ' · ' + cut, version)),
          node('div', 'button-row', node('label', '', label('coreFile') + ' · ' + cut, core), manual), feedback);
        return {item, program, version, core, feedback};
      });
      const visible = () => current === generation && panel.open && form.isConnected;
      let edit = 0;
      function clear() {
        edit++;
        result.textContent = '';
        for (const row of rows) row.feedback.textContent = '';
      }
      function stale() {
        clear();
        panel.replaceChildren(node('summary', '', label('title')), hint(label('stale')),
          button(uiLabel('traffic.refresh'), load));
        checkClients = null;
      }
      checkClients = async () => {
        if (!visible() || form.disabled) return;
        try {
          await post({action:'subscription-compat-current', ...binding});
        } catch (error) {
          if (!visible() || form.disabled) return;
          if (error.code === 'preview_expired') stale();
          else if (result.textContent) {
            clear();
            result.textContent = label('retry');
          }
        }
      };
      form.addEventListener('input', clear);
      form.addEventListener('change', clear);
      panel.addEventListener('toggle', () => { if (!panel.open) clear(); });
      async function identify(core, releases) {
        if (!core.size || core.size > 256 * 1024 * 1024) return null;
        const bytes = await core.arrayBuffer();
        if (bytes.byteLength !== core.size) throw new Error();
        const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
        const digest = Array.from(hash, b => b.toString(16).padStart(2, '0')).join('');
        if (!Object.hasOwn(releases, digest)) return null;
        const known = releases[digest];
        return known.file_kind === 'binary' || (known.file_kind === 'archive' && known.size === core.size)
          ? digest : null;
      }
      const compare = button(label('check'), async () => {
        if (!visible() || form.disabled) return;
        clear();
        const revision = edit;
        const active = () => visible() && revision === edit;
        const cores = rows.map(row => row.core?.files[0]);
        const clients = rows.map(({program, version}, i) => !cores[i] && version?.value.trim() ?
          {program:program.value, version:version.value.trim()} : null);
        const invalid = clients.findIndex(client => client && !release(client.version));
        if (invalid >= 0) {
          rows[invalid].feedback.textContent = label('invalidVersion');
          rows[invalid].version.focus();
          return;
        }
        form.disabled = true;
        let server_json, releases;
        // Bound memory to one core at a time. Only public, recognized digests can leave the browser.
        async function verifyCores(report) {
          for (const [i, core] of cores.entries()) {
            if (!core) continue;
            if (!active()) return false;
            const digest = await identify(core, releases).catch(() => undefined);
            if (!active()) return false;
            const row = rows[i], known = releases[digest], device = report?.devices[i];
            const field = known?.file_kind === 'archive' ? 'observed_archive_sha256' : 'observed_sha256';
            if (row.core.files[0] !== core || !digest || (report && (
                clients[i][field] !== digest || device.proposed_file_kind !== known.file_kind ||
                device.proposed_program !== known.program ||
                device.proposed_version !== known.version || device.proposed_platform !== known.platform))) {
              row.feedback.textContent = digest === null && !report ? label('unknownFile') :
                uiLabel('deviceBundle.changed');
              result.textContent = label('review_required');
              return false;
            }
            if (!report) clients[i] = {[field]:digest};
          }
          return active();
        }
        try {
          server_json = await serverPolicy(file.files[0]);
          if (!active()) return;
          if (cores.some(Boolean)) {
            result.textContent = uiLabel('personal.working');
            ({releases} = await post({action:'subscription-compat-releases', ...binding}));
            if (!await verifyCores()) return;
          }
          const report = await post({action:'subscription-compat', ...binding, server_json, clients});
          if (!active()) return;
          if (report.devices.length !== rows.length ||
              report.devices.some((device, i) => device.id !== rows[i].item.id)) return stale();
          if (releases) {
            if (!await verifyCores(report)) return;
            const policy = await serverPolicy(file.files[0]).catch(() => null);
            if (!active()) return;
            if (policy !== server_json) {
              result.textContent = uiLabel('deviceBundle.changed');
              return;
            }
          }
          // The response may have waited in transit while another owner revoked a link.
          await post({action:'subscription-compat-current', ...binding});
          if (!active()) return;
          report.devices.forEach((device, i) => {
            if (!device.client) return;
            const reasons = device.reasons.length ? device.reasons.map(label) : [label('match')];
            const identity = cores[i] ? [label(device.proposed_file_kind), uiLabel('deviceBundle.recognized'),
              device.proposed_program, device.proposed_version, device.proposed_platform] : [];
            rows[i].feedback.textContent = [...identity, label('minimum') + ' ' + (device.minimum_version || '—'),
              ...reasons].join(' · ');
          });
          result.textContent = [label('server') + ' ' + report.server_version, label(report.code),
            label('scope')].join(' · ');
        } catch (error) {
          if (!active()) return;
          if (error.code === 'preview_expired') return stale();
          result.textContent = label(!server_json || error.code === 'invalid_server_requirements' ?
            'invalidPolicy' : 'retry');
        } finally {
          form.disabled = false;
        }
      });
      form.append(compare, result);
      return panel;
    }
    let watched;
    function checkWindow(total, {unavailable, earliest_expiry}) {
      return unavailable ? uiLabel('vpn.exitCheckUnavailable', {count:unavailable, total}) :
        uiLabel('vpn.exitCheckWindow', {time:new Date(earliest_expiry * 1000).toLocaleString(lang)});
    }
    function exitSchedules(grant, cut, summary) {
      const {id, expires_at, renewals, selection} = grant;
      const scope = {id, expires_at, renewals, selection, delivery_revision:status.delivery?.revision ?? null};
      const review = () => post({action:'exit-schedules', ...scope});
      const output = node('div');
      const panel = node('details', 'advanced-accordion',
        node('summary', '', title('watchExits') + ' · ' + cut), hint(title('watchNote')), output);
      const visible = () => current === generation && panel.open && panel.isConnected &&
        !document.hidden && !removing && watched?.panel === panel;
      const setup = button(title('watchSetup'), async () => {
        if (!visible() || setup.disabled) return;
        setup.disabled = true;
        try {
          const report = await review();
          if (!visible()) return;
          show(report);
          if (report.exits.every(exit => exit.expires_at))
            document.dispatchEvent(new CustomEvent('pwb:schedule-vpn-exits', {detail:scope}));
        } catch (error) {
          if (!visible()) return;
          if (error?.code === 'busy') output.replaceChildren(hint(uiLabel('grantDesk.busy')));
          else stale();
        } finally { setup.disabled = false; }
      });
      setup.hidden = true;
      panel.append(setup);
      const time = stamp => new Date(stamp * 1000).toLocaleString(lang);
      const results = {before:title('watchBefore'), late:title('watchLate'), skipped:t('sched.skipped'),
        paused:t('sched.paused'), network:uiLabel('scheduleOwn.network'), stale:t('pickedList.stale'),
        busy:uiLabel('personal.waitForTheCurrentCheckTo'), running:uiLabel('personal.working')};
      function show({exits, at}) {
        const count = exits.filter(exit => exit.plans.some(p => p.result === 'before')).length;
        const list = node('ol');
        exits.forEach(({expires_at, plans}, i) => {
          const key = selection[i];
          const expiry = expires_at ? title('expires') + ' ' + time(expires_at) : uiLabel('personal.unavailable');
          const line = node('li', '', node('code', '', key.id.slice(-10) + ' · r' + key.revision),
            ' · ' + expiry);
          if (key.storage === 'system') line.append(hint(title('watchManual')));
          else if (!plans.length) line.append(hint(t('sched.empty')));
          for (const plan of plans) line.append(hint([plan.id, t('sched.interval') + ' ' + plan.interval_min,
            plan.next_at && t('pool.nextAttempt') + ' ' + time(plan.next_at), results[plan.result]].filter(Boolean).join(' · ')));
          list.append(line);
        });
        output.replaceChildren(node('strong', '', uiLabel('vpn.watchCount', {count, total:exits.length})),
          ' · ' + time(at), list);
        const unavailable = exits.filter(exit => !exit.expires_at).length;
        summary.textContent = checkWindow(exits.length, {unavailable,
          earliest_expiry:Math.floor(Math.min(...exits.map(exit => exit.expires_at)))});
        setup.hidden = unavailable > 0 || selection.every(row => row.storage === 'system');
        if (unavailable) output.append(hint(title('reviewExits')));
      }
      function stale() {
        summary.textContent = '';
        output.replaceChildren(hint(title('exitsChanged')));
        setup.hidden = true;
      }
      let pending = false;
      async function refresh() {
        if (pending || !visible() || setup.disabled) return;
        pending = true;
        try {
          const report = await review();
          if (visible() && !setup.disabled) show(report);
        } catch (error) {
          if (visible()) {
            if (error?.code === 'busy') output.replaceChildren(hint(uiLabel('personal.working')));
            else { stale(); watched = null; }
          }
        } finally { pending = false; }
      }
      panel.addEventListener('toggle', () => {
        output.replaceChildren();
        setup.hidden = true;
        if (!panel.open) {
          if (watched?.panel === panel) watched = null;
          return;
        }
        if (watched) watched.panel.open = false;
        watched = {panel, refresh};
        output.append(hint(uiLabel('personal.working')));
        refresh();
      });
      return panel;
    }
    function reviewExits(grant, cut) {
      const review = button(title('reviewExits') + ' · ' + cut, async () => {
        if (removing || current !== generation || !review.isConnected || review.disabled) return;
        review.disabled = true;
        try {
          const latest = await deviceSnapshot(review);
          if (current !== generation || !review.isConnected || document.hidden) return;
          const original = latest.devices.served.find(row => row.grant.id === grant.id)?.grant;
          const same = original?.state === 'active' && original.expires_at === grant.expires_at &&
            original.selection.length === grant.selection.length && original.selection.every((row, i) => {
              const key = grant.selection[i];
              return row.id === key.id && row.revision === key.revision && row.storage === key.storage;
            });
          if (!same) {
            drawDevices(latest.devices);
            message.textContent = title('exitsChanged');
            return;
          }
          // The handoff only preselects personal entries. The user reviews
          // the destination and starts a normal private check separately.
          document.dispatchEvent(new CustomEvent('pwb:review-vpn-exits', {detail:original.selection}));
        } catch {
          if (current === generation && review.isConnected) message.textContent = title('failed');
        } finally {
          review.disabled = false;
        }
      });
      return review;
    }
    function compareSavedProfile({grant, kind, profile_refresh:sample}) {
      const label = key => uiLabel('profileCopy.' + key);
      const id = grant.id, cut = id.slice(-8), {full, revision} = sample;
      const panel = node('details', 'advanced-accordion',
        node('summary', '', [label('title'), cut, kind].join(' · ')));
      if (!full || full.revision !== revision || !Number.isSafeInteger(full.number) || full.number < 1) {
        panel.append(hint(label('waiting')));
        return panel;
      }
      const number = full.number;
      const point = [cut, 'r' + revision, '#' + number].join(' · ');
      const file = node('input'), result = node('p');
      Object.assign(file, {type:'file', hidden:true, autocomplete:'off'});
      result.setAttribute('role', 'status');
      const choose = button(uiLabel('integrityNow.choose') + ' · ' + cut, () => {
        result.replaceChildren();
        file.click();
      });
      let attempt = 0;
      panel.addEventListener('toggle', () => {
        if (!panel.open) {
          attempt++;
          result.replaceChildren();
          choose.disabled = false;
        }
      });
      file.addEventListener('change', async () => {
        const selected = file.files[0];
        file.value = '';
        const token = ++attempt;
        const live = () => token === attempt && current === generation && panel.open && panel.isConnected;
        if (!live()) return;
        result.textContent = uiLabel('personal.working');
        choose.disabled = true;
        let sent = false;
        try {
          if (!selected?.size || selected.size > 1024 * 1024 || !window.isSecureContext ||
              location.hostname !== '127.0.0.1' || !window.crypto?.subtle) throw new Error();
          // Hash the unmodified bytes. Never put the name, contents or hash in the DOM.
          const bytes = new Uint8Array(await selected.arrayBuffer());
          let sha256;
          try {
            if (bytes.length !== selected.size) throw new Error();
            const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
            sha256 = Array.from(hash, b => b.toString(16).padStart(2, '0')).join('');
          } finally {
            bytes.fill(0);
          }
          if (!live()) return;
          sent = true;
          const answer = await post({action:'subscription-file-check', id, revision, number,
            delivery_revision:status.delivery.revision, sha256});
          if (!live()) return;
          if (answer.id !== id || answer.revision !== revision || answer.number !== number ||
              typeof answer.matches !== 'boolean') throw new Error();
          result.replaceChildren(node('strong', '', label(answer.matches ? 'match' : 'different')), ' · ', point);
        } catch (error) {
          if (!live()) return;
          const stale = ['plan_changed', 'preview_expired', 'not_active', 'selection_changed', 'denied']
            .includes(error?.code);
          result.textContent = label(!sent ? 'read' : stale ? 'changed' : 'failed');
        } finally {
          if (live()) choose.disabled = false;
        }
      });
      panel.append(hint(uiLabel('deviceRefresh.lastFile') + ' · ' + point),
        hint(label('local')), hint(label('scope')), choose, file, result);
      return panel;
    }
    function invitationProgress(device) {
      const id = device.grant.id, cut = id.slice(-8);
      const text = key => uiLabel('inviteProgress.' + key);
      const refresh = key => uiLabel('deviceRefresh.' + key);
      const output = node('div');
      output.setAttribute('role', 'status');
      function show(row) {
        output.replaceChildren();
        if (row?.invitation === 'pending') {
          output.append(hint(cut + ' · ' + title('invitePending')));
          return;
        }
        if (row?.invitation !== 'claimed' || !row.activation || !row.handoff || !row.profile_refresh) {
          output.append(hint(text('unavailable')));
          return;
        }
        const {activation:a, handoff, profile_refresh:app} = row;
        const when = at => new Date(at * 1000).toLocaleString(lang);
        output.append(node('strong', '', [cut, title('inviteClaimed'), 'r' + a.revision, when(a.at)].join(' · ')));
        const attention = window.pwbInviteAttention?.(row);
        if (attention) output.append(node('p', '', node('strong', '', attention)));
        if (a.verified_at != null) output.append(hint(text('verified') + ' · ' + when(a.verified_at)));
        if (a.revision !== handoff.revision || a.revision !== app.revision) {
          output.append(hint(text('changed')));
        } else if (a.verified_at == null) {
          output.append(hint(text(!a.page_window ? 'closed' :
            handoff.files.page_profile?.full ? 'unconfirmed' : 'verify')));
        } else if (app.number <= a.after || app.result === 'waiting') {
          output.append(hint(text('waiting')));
        } else {
          const reason = ['core_old','core_unknown','core_unverified','core_profile','limited','incomparable',
            'selection_conflict','stale_checks','traffic_limit','access_conflict','no_format'].includes(app.reason)
            ? refresh(app.reason) : '';
          output.append(hint([text('followup'), 'r' + a.revision, profileStates()[app.result], reason]
            .filter(Boolean).join(' · ')), hint(text('scope')));
        }
        output.append(window.pwbDeviceHandoff(cut, handoff));
        if (window.pwbInviteDelivery) output.append(hint(cut + ' · ' + window.pwbInviteDelivery(row.delivery)));
        output.append(compareSavedProfile(row));
      }
      const check = button(text('check') + ' · ' + cut, async () => {
        const live = () => current === generation && output.isConnected;
        if (check.disabled || !live()) return;
        check.disabled = true;
        output.textContent = uiLabel('personal.working');
        try {
          const latest = await deviceSnapshot(check);
          if (!live()) return;
          const row = latest.devices.served.find(d => d.grant.id === id && d.grant.state === 'active');
          if (!row) {
            drawDevices(latest.devices);
            message.textContent = refresh('ended');
          } else if (device.profile_refresh?.revision !== row.profile_refresh?.revision) {
            drawDevices(latest.devices);
          } else show(row);
        } catch {
          if (live()) output.textContent = text('unavailable');
        } finally {
          check.disabled = false;
        }
      });
      show(device);
      return node('div', '', output, check);
    }
    // Keep unsaved owner input only inside this open panel. Status reads can
    // replace every row on a claim, profile edit or revocation of another link.
    let deviceEdits = new Map();
    function drawDevices(data, savedNameId = null) {
      const previousEdits = deviceEdits;
      deviceEdits = new Map();
      watched = null;
      checkClients = null;
      devices.replaceChildren(node('h3', '', title('devices')), hint(title('localNote')));
      const active = data.served.filter(item => item.grant.state === 'active');
      if (!active.length) devices.append(hint(title('noDevices')));
      if (active.length) devices.append(hint(title('nameHint')));
      if (data.client_requirements?.count > 0) {
        if (data.requirements_revision) devices.append(compatibility(data));
        const save = button(title('compatSave'), async () => {
          if (current !== generation || !save.isConnected || save.disabled) return;
          save.disabled = true;
          try {
            const latest = await deviceSnapshot(save);
            if (current !== generation || !save.isConnected) return;
            const report = latest.devices?.client_requirements;
            if (JSON.stringify(report) !== JSON.stringify(data.client_requirements)) {
              drawDevices(latest.devices);
              devices.prepend(hint(title('restoreExpired')));
              return;
            }
            const blob = new Blob([JSON.stringify(report, null, 2)], {type:'application/json'});
            await saveAsFallback(blob, 'client-requirements.json');
          } catch {
            if (current === generation && save.isConnected) devices.append(hint(uiLabel('comparison.saveFailed')));
          } finally {
            save.disabled = false;
          }
        });
        devices.append(hint(title('compatHint')), save);
      }
      profileUpdates(active);
      regionalDns(active);
      for (const device of active) {
        const {grant, kind, device_name, invitation, needs_attention, exit_checks} = device;
        const expires = new Date(grant.expires_at * 1000).toLocaleString(lang);
        const cut = grant.id.slice(-8);
        const ttl = node('input');
        Object.assign(ttl, {type:'number', min:'1', max:'1440', step:'1', required:true});
        ttl.value = String(Math.max(1, Math.min(1440, Math.ceil((grant.expires_at-Date.now()/1000)/60))));
        ttl.setAttribute('aria-label', title('renewMinutes') + ' · ' + cut);
        const name = node('input');
        name.maxLength = 40;
        name.autocomplete = 'off';
        name.value = device_name || '';
        name.setAttribute('aria-label', title('deviceName') + ' · ' + cut);
        const prior = previousEdits.get(grant.id);
        const saved = name.value, minutes = ttl.value;
        if (prior && grant.id !== savedNameId && prior.saved === saved && prior.name.value !== prior.saved) {
          name.value = prior.name.value;
        }
        if (prior && prior.expiry === grant.expires_at && prior.renewals === grant.renewals &&
            prior.ttl.value !== prior.minutes) {
          ttl.value = prior.ttl.value;
        }
        // Never carry over direct destinations or approval controls.
        deviceEdits.set(grant.id, {name, saved, ttl, minutes, expiry:grant.expires_at, renewals:grant.renewals});
        const directField = grant.direct_routed ? node('textarea') : null;
        if (directField) Object.assign(directField, {rows:2, autocomplete:'off', spellcheck:false});
        devices.append(node('div', 'button-row', node('code', '', cut),
          node('label', '', node('span', '', title('deviceName')), name),
          button(title('saveName') + ' · ' + cut, () => rename(grant, name)),
          hint(kind + ' · ' + title('expires') + ' ' + expires +
            (invitation ? ' · ' + title('inviteShare') : '') +
            (needs_attention ? ' · ' + title('quietDevice') : '') +
            (grant.country_routed ? ' · ' + title('countrySaved') :
              grant.destination_restricted ? ' · ' + title('domainRestricted') : '')),
          node('label', '', node('span', '', title('renewMinutes')), ttl),
          ...(directField ? [node('label', '', title('directRenew') + ' · ' + cut, directField)] : []),
          button(title('renew') + ' · ' + cut, () => renew(grant, ttl, directField)),
          button(title('revoke') + ' · ' + cut, () => revoke(grant.id))));
        if (grant.selection?.length) {
          const summary = hint(exit_checks ? checkWindow(grant.selection.length, exit_checks) : '');
          const actions = node('div', 'button-row', reviewExits(grant, cut), summary);
          devices.append(actions, exitSchedules(grant, cut, summary));
        }
        if (invitation) devices.append(invitationProgress(device));
      }
      if (data.listening) devices.append(button(title('revokeAll'), () => revoke(null)));
      devices.append(activityPanel(current));
    }
    function showLink(url) {
      clearLink();
      const field = node('input');
      field.readOnly = true;
      field.autocomplete = 'off';
      field.spellcheck = false;
      field.type = 'password';
      field.value = url;
      activeLink = {field, container:secretLink, timer:setTimeout(clearLink, 60000)};
      const copy = button(t('api.copy'), async () => {
        if (activeLink?.field !== field) return;
        try {
          await navigator.clipboard.writeText(field.value);
          if (activeLink?.field === field) message.textContent = uiLabel('personal.copied');
        } catch {
          field.focus();
          field.select();
        }
      });
      secretLink.append(node('label', '', node('span', '', title('issued')), field), copy);
    }

    // A grant can be issued while a tab, vault or delivery revision is changing.
    // Check it again before revealing its URL, including after the status request.
    async function publish(result, body) {
      let shown = false;
      try {
        if (current !== generation) return;
        const state = await readDeviceStatus('vpn', active);
        if (current !== generation) return;
        const live = state.devices.served.find(item => item.grant.id === result.grant.id);
        if ((state.delivery?.revision ?? null) !== (body.delivery_revision ?? null) || state.delivery?.sleeping ||
            live?.grant.state !== 'active' || !body.selection.every(key => candidateFor(state, key)) ||
            Boolean(live.grant.destination_restricted) !== Boolean(body.destination_policy || body.country_routes) ||
            Boolean(live.grant.country_routed) !== Boolean(body.country_routes) ||
            Boolean(live.grant.direct_routed) !== Boolean(body.confirm_direct_subscription) ||
            (body.entry_id && (result.restored_from !== body.entry_id || result.reused_token !== false ||
              live.credentials !== body.include_credentials || live.kind !== body.format))) {
          throw {code:'preview_expired'};
        }
        drawDevices(state.devices);
        drawRestore(state.restore);
        if (body.action === 'invite') {
          if (live.invitation !== 'pending' || live.kind !== body.format ||
              live.credentials !== body.include_credentials || !result.invitation) throw new Error();
          clearLink();
          disposeInvite = window.pwbDeviceInvite(secretLink, result.invitation, result.minutes,
            {format:live.kind, issuedAt:result.grant.created_at, expiresAt:result.grant.expires_at,
             credentials:live.credentials, grantId:result.grant.id});
        } else showLink(result.url);
        shown = true;
        message.textContent = body.entry_id ? title('restoreIssued') : '';
      } finally {
        if (!shown) await post({action:'revoke', id:result.grant.id, confirm:true}).catch(() => {});
      }
    }

    let lastRestore;
    function drawRestore(summary) {
      lastRestore = summary;
      restores.replaceChildren();
      const network = hint(pause);
      network.setAttribute('role', 'status');
      if (!summary?.has_pending) {
        if (pause) restores.append(network);
        return;
      }
      const panel = node('div'), output = node('div');
      panel.id = 'vpn-restore';
      const review = button(title('restoreReview'), () =>
        run({action:'restore-status', delivery_revision:status.delivery.revision}));
      if (!pause && !status.delivery?.sleeping) {
        network.textContent = status.network_blockers?.length
          ? restoreHint(status.network_blockers[0]) : title('restoreNetworkReady');
      }
      panel.append(node('h3', '', title('restoreTitle') + ' · ' + summary.pending_count),
        hint(title('restoreScope')), network, review, output);
      restores.append(panel);

      async function run(body) {
        if (current !== generation || !panel.isConnected || details.inert || restores.inert || removing) return;
        if (checking) changed = true;
        details.inert = true;
        output.replaceChildren();
        clearLink();
        message.textContent = uiLabel('personal.working');
        try {
          const snapshot = body.action === 'restore-status' ?
            await readDeviceStatus('vpn', () => active() && panel.isConnected) : null;
          if (current !== generation) return;
          if (snapshot && snapshot.delivery?.revision !== status.delivery?.revision) {
            load();
            return;
          }
          const result = await post(body);
          if (body.action === 'restore-issue') {
            await publish(result, body);
            return;
          }
          if (current !== generation) return;
          message.textContent = '';
          if (!result.pending_count) {
            drawRestore(null);
            message.textContent = title('restoreNone');
          } else if (body.action === 'restore-discard') {
            drawRestore({has_pending:true, pending_count:result.pending_count});
          } else if (!result.delivery?.revision || result.delivery.revision !== snapshot.delivery?.revision) {
            output.append(hint(title('restoreExpired')));
          } else {
            const fresh = await post({action:'wake-status'});
            if (current !== generation) return;
            if (fresh.delivery.revision !== result.delivery.revision ||
                fresh.network_blockers.join() !== status.network_blockers?.join()) {
              load();
              return;
            }
            for (const entry of result.entries) output.append(setup(entry, result, snapshot));
          }
        } catch (error) {
          if (current !== generation) return;
          message.textContent = '';
          output.replaceChildren(hint(restoreHint(error?.code)));
        } finally {
          details.inert = false;
        }
      }

      function setup(entry, report, snapshot) {
        const {entry_id, format, minutes, restore_revision} = entry;
        const discard = button(title('restoreForget'), () => {
          if (confirm(title('restoreConfirmForget'))) run({action:'restore-discard', entry_id, confirm:true});
        });
        const row = node('div', '', node('strong', '', [entry.device_name, entry.grant_label].filter(Boolean).join(' · ')),
          hint(title('format') + ' · ' + format + ' · ' + title('duration') + ' · ' + minutes +
            ' · ' + title('expires') + ' ' + new Date(entry.expires_at * 1000).toLocaleString(lang)));
        const blockers = new Set([...report.blockers, ...entry.blockers].map(code =>
          pause && code === status.delivery.network_state ? pause : restoreHint(code)));
        const missing = [...entry.missing];
        const available = [];
        for (const key of entry.resumable_selection) {
          const candidate = candidateFor(snapshot, key);
          if (candidate) available.push(candidate);
          else missing.push({...key, reason:'selection_changed'});
        }
        for (const reason of blockers) {
          if (reason !== network.textContent) row.append(hint(reason));
        }
        if (missing.length) {
          row.append(hint(title('restorePartial')));
          for (const item of missing) row.append(hint(item.id.slice(-10) + ' · ' + restoreHint(item.reason)));
        }
        if (!entry.can_resume || blockers.size || !restore_revision || !available.length) {
          if (!blockers.size) row.append(hint(title('restoreCheck')));
          row.append(discard);
          return row;
        }
        const info = entry.format_info;
        if (info?.skipped) row.append(hint(title('supported') + ' ' + info.included +
          ' · ' + title('skipped') + ' ' + info.skipped));
        const trust = checkbox(title('allow'));
        const include = entry.include_credentials === true && entry.requires.includes('confirm_credentials')
          ? checkbox(uiLabel('personal.includePasswords')) : null;
        const choices = node('div', 'imp-counters');
        const options = available.map(candidate => {
          const {id, revision, storage} = candidate;
          const box = checkbox(candidateLabel(candidate));
          choices.append(box.label);
          box.input.addEventListener('change', () => {
            trust.input.checked = false;
            if (include) include.input.checked = false;
            update();
          });
          return {input:box.input, key:{id, revision, storage}};
        });
        const sites = entry.destination_restricted ? siteList(true, () => {
          trust.input.checked = false;
          if (include) include.input.checked = false;
          update();
        }, Boolean(entry.country_routed)) : null;
        const issue = button(title('restoreIssue'), () => {
          const policy = sites?.policy();
          if (sites && !policy) return;
          const selection = options.filter(item => item.input.checked).map(item => item.key);
          const notice = losesSocks5h(format, snapshot, selection) ? title('socks5hLost') + '\n\n' : '';
          if (!trust.input.checked || !selection.length ||
              !confirm(notice + udpWarning(format, snapshot) + '\n\n' + title('grantWarning'))) return;
          const credentials = include?.input.checked === true;
          if (credentials && !confirm(title('restoreSecret'))) return;
          const direct = entry.country_routed
            ? directConsent(policy.filter(row => row.country === 'DIRECT').map(row => row.domain), true) : {};
          if (!direct) {
            trust.input.checked = false;
            if (include) include.input.checked = false;
            update();
            return;
          }
          run({action:'restore-issue', entry_id, format, minutes, restore_revision, ...direct,
            ...(entry.country_routed ? {country_routes:policy} : policy ? {destination_policy:policy} : {}),
            delivery_revision:report.delivery.revision, selection, confirm:true,
            include_credentials:credentials, confirm_credentials:credentials});
        });
        function update() {
          issue.disabled = !trust.input.checked || !options.some(item => item.input.checked) ||
            (entry.country_routed && (missing.length > 0 || !options.every(item => item.input.checked)));
        }
        trust.input.addEventListener('change', update);
        update();
        row.append(hint(title('restoreChoose')), choices, hint(udpWarning(format, snapshot)));
        if (sites) row.append(sites.box);
        row.append(trust.label);
        if (include) row.append(include.label);
        row.append(node('div', 'button-row', issue, discard));
        return row;
      }
    }

    // Observe the visible panel only. A browser event is a hint to read the
    // desktop state, never evidence of connectivity or consent to issue.
    let checking = false, changed = false;
    function scheduleWake(delay) {
      if (current !== generation) return;
      clearTimeout(wakeTimer);
      if (!document.hidden) wakeTimer = setTimeout(checkWake, delay);
    }
    wakeSoon = () => {
      if (checking) changed = true;
      else scheduleWake(250);
    };
    async function checkWake() {
      const idle = () => current === generation && !document.hidden &&
        !details.inert && !restores.inert && !removing;
      try {
        if (!idle()) return;
        checking = true;
        const next = await post({action:'wake-status'});
        if (!idle() || changed || !next.delivery || !Array.isArray(next.network_blockers)) return;
        if (next.delivery.revision !== status.delivery.revision) {
          load();
        } else if (lastRestore?.has_pending &&
                   next.network_blockers.join() !== status.network_blockers?.join()) {
          // A baseline observation or expiry can change a blocker without
          // rotating the revision. Leave unrelated devices and links alone.
          status.network_blockers = next.network_blockers;
          drawRestore(lastRestore);
        }
        if (idle()) await checkClients?.();
        if (idle()) await watched?.refresh();
      } catch {
        // A busy or unreachable host is not a transition. Retry only this read.
      } finally {
        checking = false;
        scheduleWake(changed ? 250 : 2500);
        changed = false;
      }
    }
    if (status.delivery) scheduleWake(2500);
    drawDevices(status.devices);
    drawRestore(status.restore);
    details.append(restores, timeZonePanel(current));
    if (window.pwbRtcReview) details.append(window.pwbRtcReview());
    if (window.pwbReachHistory) details.append(window.pwbReachHistory());
    details.append(evidencePanel(current), evidencePanel(current, true), platformPanel(current), devices, secretLink);
    if (status.delivery?.sleeping) return;
    if (!pause && status.share === 'ready' && window.pwbReachability) {
      details.append(window.pwbReachability(status.delivery?.revision));
    }
    const portText = key => uiLabel('privatePort.' + key);
    const portBox = node('div');
    portBox.id = 'vpn-local-port';
    function displayPort(info) {
      const {port, binding, password} = info;
      if (!Number.isInteger(port) || port < 1 || port > 65535 ||
          !/^[a-f0-9]{32}$/.test(binding) || (password !== undefined && !/^[a-zA-Z0-9_-]{32}$/.test(password))) {
        throw new Error();
      }
      const value = node('code');
      let timer;
      function hide() {
        clearTimeout(timer);
        value.textContent = '';
        reveal.textContent = portText('show');
      }
      const reveal = button(portText('show'), () => {
        if (value.textContent) return hide();
        value.textContent = password;
        reveal.textContent = portText('hide');
        timer = setTimeout(hide, 30000);
      });
      const stop = button(portText('stop'), async () => {
        hide();
        if (current !== generation || stop.disabled) return;
        stop.disabled = true;
        try {
          const result = await post({action:'private-port-close', binding, confirm:true});
          if (current !== generation) return;
          if (!result.closed) throw new Error();
          document.dispatchEvent(new Event('pwb:private-port-changed'));
          await load();
        } catch {
          if (current === generation) message.textContent = portText('failed');
          stop.disabled = false;
        }
      });
      portBox.replaceChildren(hint(portText('started')), node('code', '', '127.0.0.1:' + port),
        ...(password ? [reveal, value] : [hint(portText('forgotten'))]), stop);
    }
    details.append(portBox);
    if (status.private_port) displayPort(status.private_port);
    if (!status.candidates.length) {
      details.append(hint(title('noEntries')));
      return;
    }
    const selected = new Map(), trust = checkbox(title('allow')), include = checkbox(uiLabel('personal.includePasswords'));
    const output = node('select'), count = hint(''), controls = node('div');
    output.append(new Option('sing-box JSON', 'sing-box'), new Option('Clash YAML', 'clash'),
      new Option(title('links'), 'links'), new Option(title('links') + ' · Base64', 'base64'));
    const startPort = button(portText('open'), async () => {
      if (current !== generation || controls.inert || startPort.disabled || !trust.input.checked ||
          !confirm(portText('approve'))) return;
      const body = confirmed({action:'private-port-open', confirm:true, confirm_port:true, selection:[...selected.values()]});
      if (status.replace_port != null) {
        if (!/^[0-9a-f]{32}$/.test(status.replace_port) || !confirm(portText('replace'))) {
          resetConsents();
          return;
        }
        body.replace_port = status.replace_port;
      }
      message.textContent = uiLabel('personal.working');
      controls.inert = true;
      try {
        const response = await post(body);
        if (current !== generation) return;
        if (!response.password) throw new Error();
        document.dispatchEvent(new Event('pwb:private-port-changed'));
        delete status.replace_port;
        status.private_port = {port:response.port, binding:response.binding};
        displayPort(response);
        portBox.scrollIntoView({block:'nearest'});
        message.textContent = '';
      } catch {
        if (current === generation) message.textContent = portText('failed');
      } finally {
        controls.inert = false;
        if (current === generation) resetConsents();
      }
    });
    const check = button(title('check'), () => submit('check'));
    const download = button(title('download'), () => submit('export'));
    const formats = button(title('checkFormats'), () => submit('formats'));
    const report = node('div'), transportReport = node('div', 'vpn-transport');
    report.setAttribute('role','status');
    transportReport.setAttribute('role','status');
    const udpReport = node('div', 'vpn-udp');
    udpReport.setAttribute('role','status');
    const udpFile = node('input'), udpRows = node('div');
    Object.assign(udpFile, {type:'file', accept:'.json,application/json'});
    const udpTemplate = button(title('udpTemplate'), () => udpAction('udp-template'));
    const udpImport = button(title('udpImport'), () => udpAction('udp-import'));
    const udpProbe = button(title('udpProbe'), () => udpAction('udp-probe'));
    const udpSave = button(title('udpSave'), () => udpAction('udp-export', 'links'));
    const udpClash = button(title('udpClashSave'), () => udpAction('udp-export', 'clash'));
    const udpTarget = node('input');
    Object.assign(udpTarget, {type:'text', maxLength:21, autocomplete:'off', spellcheck:false});
    const udpService = button(title('udpServiceSave'), () => udpAction('udp-export', 'service'));
    udpTarget.addEventListener('input', update);
    const udpLocal = node('input');
    Object.assign(udpLocal, {type:'number', min:'49152', max:'65535', step:'1', autocomplete:'off'});
    udpLocal.addEventListener('input', update);
    const udpPasswords = checkbox(uiLabel('personal.includePasswords'));
    const udpPanel = node('details', 'advanced-accordion',
      node('summary', '', title('udpImportTitle')), hint(title('udpImportHint')),
      node('div', 'button-row', udpTemplate, node('label', '', title('udpFile'), udpFile), udpImport),
      hint(title('udpFields')), udpProbe, udpRows, hint(title('udpOnly')), udpPasswords.label,
      node('div', 'button-row', udpSave, udpClash),
      node('label', '', title('udpServiceAddress'), udpTarget), hint(title('udpLocalHint')),
      node('label', '', title('udpLocalPort'), udpLocal), udpService);
    udpPanel.id = 'vpn-udp-measurements';
    udpPanel.insertBefore(node('code', '', 'python -m proxy_workbench.vpn_udp --serve-once'), udpProbe);
    if (!status.udp_probe_ready) udpPanel.insertBefore(hint(title('udpSetup')), udpProbe);
    udpFile.addEventListener('change', update);
    const freshUdp = item => item && item.measured_at <= Date.now()/1000 && Date.now()/1000 < item.expires_at;
    function updateUdp(confirmed) {
      const entries = [...selected.keys()];
      const single = confirmed && entries.length === 1 && ['socks5','socks5h'].includes(entries[0].scheme);
      const measured = confirmed && entries.every(row => freshUdp(row.udp_measured) &&
        row.udp_measured.source === 'probe' && row.udp_measured.result === 'passed');
      const limited = byCountry.input.checked || application.active();
      udpTemplate.disabled = !single;
      udpImport.disabled = !single || !udpFile.files.length;
      udpProbe.disabled = !!pause || !single || !status.udp_probe_ready || limited || restrict.input.checked;
      udpSave.disabled = !measured || limited || restrict.input.checked;
      udpClash.disabled = !measured || limited || !restrict.input.checked;
      udpService.disabled = !single || udpSave.disabled || !udpTarget.value?.trim();
      udpRows.replaceChildren();
      clearTimeout(udpExpiryTimer);
      let expiry = Infinity;
      for (const row of entries) {
        for (const [result, label] of [[row.udp_manual,'udpRecorded'], [row.udp_measured,'udpLive']]) {
          if (!freshUdp(result)) continue;
          expiry = Math.min(expiry, result.expires_at * 1000);
          udpRows.append(hint(candidateLabel(row) + ' · ' +
            title(result.result === 'passed' ? 'udpPassed' : 'udpFailed') + ' · ' + title(label) +
            ' ' + new Date(result.expires_at * 1000).toLocaleString(lang)));
        }
      }
      if (Number.isFinite(expiry)) udpExpiryTimer = setTimeout(() => {
        if (current !== generation) return;
        report.replaceChildren();
        showTransport(null);
        update();
      }, Math.max(1, expiry - Date.now() + 10));
    }

    async function udpAction(action, kind) {
      if (current !== generation || controls.inert || !trust.input.checked || !selected.size) return;
      const body = {action, selection:[...selected.values()], confirm:true};
      const row = selected.keys().next().value;
      const live = action === 'udp-probe';
      const importing = action === 'udp-import';
      const exporting = action === 'udp-export';
      if (exporting) {
        const restricted = kind === 'clash', service = kind === 'service';
        if (service ? udpService.disabled : restricted ? udpClash.disabled : udpSave.disabled) return;
        if (service) {
          const address = udpTarget.value.trim();
          if (!/^(?:[0-9]{1,3}\.){3}[0-9]{1,3}:[1-9][0-9]{3,4}$/.test(address)) {
            message.textContent = title('udpServiceError');
            return;
          }
          if (!udpLocal.reportValidity() || (udpLocal.value && !/^[0-9]{5}$/.test(udpLocal.value))) {
            message.textContent = title('udpLocalError');
            return;
          }
          if (!confirm(address + '\n\n' + title('udpServiceConfirm'))) return;
          if (udpLocal.value) {
            const route = '127.0.0.1:' + udpLocal.value + ' → ' + address;
            if (!confirm(route + '\n\n' + title('udpLocalConfirm'))) return;
            body.udp_local_port = udpLocal.valueAsNumber;
            body.confirm_local = true;
          }
          body.udp_target = address;
          body.confirm_service = true;
          kind = 'clash';
        } else if (restricted) {
          const policy = sites.policy();
          if (!policy) return;
          body.destination_policy = policy;
        }
        if (!service && !confirm(title(restricted ? 'udpClashConfirm' : 'udpOnly'))) return;
        const credentials = udpPasswords.input.checked;
        if (credentials && !confirm(title('passwordWarning'))) return;
        Object.assign(body, {format:kind, include_credentials:credentials, confirm_credentials:credentials});
      } else if (live) {
        if (udpProbe.disabled || !confirm(candidateLabel(row) + '\n\n' + title('udpProbeConsent'))) return;
        body.confirm_probe = true;
        row.udp_measured = null;
      } else if (importing) {
        if (udpImport.disabled || !confirm(candidateLabel(row) + '\n\n' + title('udpConfirm'))) return;
        body.confirm_measurement = true;
      } else if (udpTemplate.disabled) return;
      clearLink();
      controls.inert = restores.inert = true;
      message.textContent = uiLabel('personal.working');
      report.replaceChildren();
      showTransport(null);
      updateUdp(false);
      try {
        if (importing) body.document = await read(udpFile, 4096);
        if (current !== generation) return;
        const result = await post(confirmed(body));
        if (current !== generation) return;
        if (live || importing) {
          if (result.source !== (live ? 'probe' : 'owner') ||
              !['passed','failed'].includes(result.result) || !freshUdp(result)) throw new Error();
          row[live ? 'udp_measured' : 'udp_manual'] = result;
          showTransport(null);
        } else {
          if (body.udp_target) {
            const doc = JSON.parse(result.content);
            const listener = doc.listeners?.[0];
            if (body.confirm_local ? (doc.listeners?.length !== 1 || listener?.type !== 'tunnel' ||
                listener.listen !== '127.0.0.1' || listener.port !== body.udp_local_port ||
                listener.target !== body.udp_target || JSON.stringify(listener.network) !== '["udp"]' ||
                doc['allow-lan'] !== false) : 'listeners' in doc) throw new Error();
          }
          await saveAsFallback(new Blob([result.content], {type:'application/octet-stream'}), result.filename);
        }
        message.textContent = '';
      } catch (error) {
        message.textContent = title(error?.code === 'preview_expired' ? 'interrupted' :
          error?.code === 'invalid_target' ? (body.udp_target ? 'udpServiceError' : 'udpSetup') :
          live || exporting ? 'udpUnavailable' : 'udpInvalid');
      } finally {
        controls.inert = restores.inert = false;
        udpFile.value = '';
        trust.input.checked = include.input.checked = routerSecrets.input.checked = udpPasswords.input.checked = false;
        if (current === generation) update();
      }
    }
    let transport;
    function showUdp() {
      udpReport.replaceChildren();
      if (!selected.size) return;
      const tests = transport?.udp_checks;
      const results = [...selected.keys()].map((row, i) => {
        if (row.udp_measured !== undefined) return freshUdp(row.udp_measured) ? row.udp_measured.result : 'untested';
        return Array.isArray(tests) && tests.length === selected.size && ['passed', 'failed'].includes(tests[i])
          ? tests[i] : 'untested';
      });
      const counts = [];
      for (const [result, key] of [['untested','udpUntested'], ['failed','udpFailed'], ['passed','udpPassed']]) {
        const n = results.filter(value => value === result).length;
        if (n) counts.push(title(key) + ' · ' + n);
      }
      udpReport.append(node('strong', '', udpWarning(output.value, status, transport)), hint(counts.join(' · ')));
    }
    function dropsScheme() {
      return transport?.socks5h_marker?.[output.value] === 'not_encoded' ||
        losesSocks5h(output.value, status, [...selected.values()]);
    }
    function showTransport(summary) {
      transport = summary;
      showUdp();
      transportReport.replaceChildren();
      const lost = dropsScheme();
      if (lost || transport?.socks5h_marker?.[output.value] === 'retained') {
        transportReport.append(node('strong', '', output.selectedOptions[0].textContent + ' · ' +
          title(lost ? 'socks5hLost' : 'socks5hKept')));
      }
      if (!transport) return;
      if (transport.proxy_hostnames?.length) {
        transportReport.append(hint(title('proxyHostnames') + ' · ' + transport.proxy_hostnames.length));
      }
      transportReport.append(hint(title('transportUnknown')));
    }
    const issue = button(title('issue'), () => submit('issue'));
    const invite = button(title('inviteCreate'), () => submit('invite'));
    const budget = node('input');
    Object.assign(budget, {type:'number', min:'1', max:'1000000', step:'1', autocomplete:'off'});
    const exportApps = button(title('appSave'), () => submit('app-export'));
    const application = appEditor(policyChanged, exportApps);
    const routerCount = node('input'), routerSize = node('input');
    Object.assign(routerCount, {type:'number', min:'1', max:'30', step:'1', value:'8', required:true});
    Object.assign(routerSize, {type:'number', min:'1', max:'262144', step:'1', value:'65536', required:true});
    const routerTarget = node('select');
    routerTarget.id = 'vpn-router-target';
    routerTarget.autocomplete = 'off';
    routerTarget.append(new Option('OpenClash', 'openclash'), new Option('HomeProxy', 'homeproxy'),
      new Option('Passwall2', 'passwall2'), new Option('Podkop · Outbound Config', 'podkop'));
    const nodeTarget = () => ['homeproxy', 'passwall2', 'podkop'].includes(routerTarget.value);
    const passwall = () => routerTarget.value === 'passwall2';
    const podkop = () => routerTarget.value === 'podkop';
    const countField = node('label', '', title('routerMaxExits'), routerCount);
    const maxExits = () => podkop() ? 1 : routerCount.valueAsNumber;
    const importHint = () => podkop() ? uiLabel('podkop.import') :
      passwall() ? uiLabel('passwall.import') : uiLabel('homeRouter.import');
    const policyHint = () => podkop() ? uiLabel('podkop.policy') :
      passwall() ? uiLabel('passwall.policy') : uiLabel('homeRouter.policy');
    const policyLoss = () => podkop() ? uiLabel('podkop.single') : uiLabel('homeRouter.loss');
    const homeConsent = checkbox(uiLabel('homeRouter.consent'));
    const homeChecks = checkbox(uiLabel('homeRouter.checks'));
    const homeReview = node('div'), routerExplanation = node('div');
    homeReview.setAttribute('role', 'status');
    let routerTicket = 0;
    const routerSecrets = checkbox(uiLabel('personal.includePasswords'));
    const routerSave = button(title('routerSave'), () => {
      if (nodeTarget()) return previewNodes();
      if (routerTarget.value === 'openclash') return submit('router-export');
    });
    const routerNote = hint('');
    routerSave.id = 'vpn-router-export';
    const minutes = node('input');
    minutes.type = 'number';
    minutes.min = '1';
    minutes.max = '1440';
    minutes.value = '15';
    minutes.step = '1';
    const restrict = checkbox(title('domainLimit')), byCountry = checkbox(title('countryRouting'));
    const directSubscription = checkbox(title('directSubscription'));
    directSubscription.input.addEventListener('change', update);
    const ruleArea = node('div'), modeNote = hint('');
    const sites = siteList(false, policyChanged), routes = siteList(false, policyChanged, true, selected);
    const portableRules = () => output.value === 'clash' || output.value === 'sing-box';
    function forgetHomeReview() {
      if (current !== generation) return;
      routerTicket++;
      cancelRouterReview();
      clearTimeout(routerExpiryTimer);
      homeReview.replaceChildren();
    }
    function routerMode() {
      countField.hidden = routerCount.disabled = podkop();
      homeChecks.input.id = passwall() ? 'vpn-passwall2-checks' : 'vpn-homeproxy-checks';
      homeReview.id = 'vpn-' + routerTarget.value + '-review';
      routerSave.textContent = podkop() ? uiLabel('podkop.preview') : passwall() ? uiLabel('passwall.preview') :
        nodeTarget() ? uiLabel('homeRouter.preview') : title('routerSave');
      if (nodeTarget()) {
        routerExplanation.replaceChildren(hint(policyLoss()), homeConsent.label);
        if (!podkop()) routerExplanation.append(homeChecks.label);
      } else routerExplanation.replaceChildren(hint(title('routerHint')));
    }
    function homeBlocker() {
      if (restrict.input.checked || byCountry.input.checked || application.active() || budget.value !== '') {
        return policyHint();
      }
      const unsupported = [...selected.keys()].filter(row => !['http','https','socks5'].includes(row.scheme));
      if (unsupported.length) {
        return uiLabel('homeRouter.unsupported') + ' ' + unsupported.map(candidateLabel).join(' · ');
      }
      if (routerSecrets.input.checked && typeof window.showSaveFilePicker !== 'function') {
        return uiLabel('homeRouter.privatePicker');
      }
      return '';
    }
    const routeLabel = key => uiLabel('twoHop.' + key);
    const routeHost = node('input'), routeOrder = node('div');
    Object.assign(routeHost, {type:'text', maxLength:253, autocomplete:'off', spellcheck:false, required:true});
    let reversed = false;
    const routeSwap = button(routeLabel('swap'), () => {
      reversed = !reversed;
      policyChanged();
    });
    const ordered = values => reversed ? values.reverse() : values;
    function compatibleRoute() {
      return selected.size === 2 && [...selected.keys()].every(row => row.scheme === 'https') &&
        !restrict.input.checked && !byCountry.input.checked && !application.active() && budget.value === '';
    }
    function routeSummary() {
      const [first, last] = ordered([...selected.keys()]);
      return [routeLabel('first') + ' · ' + candidateLabel(first),
        routeLabel('last') + ' · ' + candidateLabel(last)];
    }
    const routeReview = button(routeLabel('review'), async () => {
      if (current !== generation || controls.inert || routeReview.disabled || !routeHost.reportValidity()) return;
      const body = confirmed({action:'two-hop-export', step:'review', selection:ordered([...selected.values()]),
        host:routeHost.value.trim().toLowerCase(), confirm:true});
      const active = () => current === generation && routeReview.isConnected && trust.input.checked &&
        compatibleRoute() && body.host === routeHost.value.trim().toLowerCase() &&
        JSON.stringify(body.selection) === JSON.stringify(ordered([...selected.values()]));
      message.textContent = uiLabel('personal.working');
      controls.inert = restores.inert = true;
      report.replaceChildren();
      try {
        const review = await post(body);
        if (!active()) return;
        if (typeof review.credentials !== 'boolean' || !/^[0-9a-f]{64}$/.test(review.token) ||
            review.expires_in !== 120 || 'content' in review) throw new Error();
        message.textContent = '';
        const prompt = [...routeSummary(), body.host + ':443', routeLabel('authorize')];
        if (!confirm(prompt.join('\n\n')) || !active()) return;
        if (review.credentials && (!confirm(routeLabel('passwords') + '\n\n' + title('passwordWarning')) ||
            !active())) return;
        const result = await post({...body, step:'save', token:review.token, confirm_service:true,
          confirm_credentials:review.credentials});
        if (!active()) return;
        if (result.filename !== 'private-route.yaml' || typeof result.content !== 'string') throw new Error();
        const doc = JSON.parse(result.content), [entry, exit] = doc.proxies;
        const rules = ['NETWORK,UDP,REJECT', 'IP-CIDR6,::/0,REJECT,no-resolve',
          'AND,((NETWORK,TCP),(DOMAIN,' + body.host + '),(DST-PORT,443)),' + exit.name, 'MATCH,REJECT'];
        if (doc.proxies.length !== 2 || doc.mode !== 'rule' || doc['allow-lan'] !== false ||
            entry.server === exit.server || 'dialer-proxy' in entry || exit['dialer-proxy'] !== entry.name ||
            !doc.proxies.every(p => p.type === 'http' && p.tls === true && p['skip-cert-verify'] === false) ||
            doc.proxies.some(p => 'username' in p || 'password' in p) !== review.credentials ||
            JSON.stringify(doc.rules) !== JSON.stringify(rules)) throw new Error();
        await saveAsFallback(new Blob([result.content], {type:'application/octet-stream'}), result.filename);
      } catch (error) {
        if (current === generation) message.textContent = error?.code === 'preview_expired' ? title('interrupted') :
          routeLabel(error?.code === 'two_hop_service' ? 'siteError' : 'failed');
      } finally {
        controls.inert = restores.inert = false;
        if (current === generation) resetConsents();
      }
    });
    const pairPanel = node('details', 'advanced-accordion',
      node('summary', '', routeLabel('title')), hint(routeLabel('scope')), routeOrder,
      node('label', '', routeLabel('service'), routeHost), node('div', 'button-row', routeSwap, routeReview));
    pairPanel.id = 'vpn-two-hop';
    routeHost.addEventListener('input', policyChanged);
    function updatePair(confirmed) {
      const ready = compatibleRoute();
      routeOrder.replaceChildren(...(ready ? routeSummary().map(hint) : []));
      routeSwap.disabled = !ready;
      routeReview.disabled = !ready || !confirmed || !routeHost.value?.trim();
    }
    const splitText = key => uiLabel('splitTun.' + key);
    function tunPanel(useDefault) {
      const label = key => useDefault ? uiLabel('defaultTun.' + key) : splitText(key);
      const platform = node('select');
      platform.autocomplete = 'off';
      platform.append(new Option('Linux', 'linux'), new Option('macOS', 'macos'), new Option('Windows', 'windows'));
      if (windows) platform.value = 'windows';
      const platformNote = hint('');
      const ipv6 = useDefault ? checkbox(label('ipv6')) : null;
      const ipv6Note = useDefault ? hint(label('ipv6Required')) : null;
      const scopeNote = hint(label('scope'));
      let ipv6Owner;
      if (ipv6) ipv6.input.addEventListener('change', policyChanged);
      function platformLabel(key) {
        return uiLabel((platform.value === 'windows' ? 'windowsTun.' : 'macTun.') + key);
      }
      function describePlatform() {
        platformNote.hidden = platform.value === 'linux';
        platformNote.textContent = platformNote.hidden ? '' : platformLabel(useDefault ? 'dns' : 'split');
      }
      describePlatform();
      platform.addEventListener('change', () => {
        if (ipv6) ipv6.input.checked = false;
        describePlatform();
        policyChanged();
      });
      const resolver = node('input');
      const dnsTarget = useDefault ? null : node('input');
      const destinations = useDefault ? null : node('textarea');
      for (const field of [resolver, dnsTarget, destinations].filter(Boolean)) {
        Object.assign(field, {required:true, autocomplete:'off', spellcheck:false});
        field.addEventListener('input', policyChanged);
      }
      if (destinations) destinations.rows = 3;
      function ready() {
        return !!status.core.ok && selected.size === 1 && !application.active() &&
          !byCountry.input.checked && !restrict.input.checked && budget.value === '' &&
          !!resolver.value.trim() && (useDefault ? [...selected.keys()][0].scheme === 'https' :
            !!dnsTarget.value.trim() && !!destinations.value.trim());
      }
      function selection() {
        const request = {action:useDefault ? 'default-tun-export' : 'split-tun-export',
          step:'review', selection:[...selected.values()], confirm:true, upstream_ip:resolver.value.trim(),
          target:platform.value};
        if (ipv6?.input.checked && !ipv6.input.disabled) request.ipv6_tcp = true;
        if (!useDefault) {
          request.dns_ip = dnsTarget.value.trim();
          request.targets = destinations.value.trim().split(/\r?\n/).map(x => x.trim());
        }
        return confirmed(request);
      }
      function validate(doc, body, credentials) {
        const equal = (left, right) => JSON.stringify(left) === JSON.stringify(right);
        const rules = body.ipv6_tcp ? ['NETWORK,UDP,REJECT', 'DST-PORT,53,REJECT',
          'AND,((NETWORK,TCP),(IP-CIDR6,2000::/3,no-resolve)),Personal',
          'IP-CIDR6,::/0,REJECT,no-resolve', 'NETWORK,TCP,Personal', 'MATCH,REJECT'] :
          useDefault ? ['NETWORK,UDP,REJECT', 'IP-CIDR6,::/0,REJECT,no-resolve',
          'DST-PORT,53,REJECT', 'NETWORK,TCP,Personal', 'MATCH,REJECT'] :
          ['NETWORK,UDP,REJECT', 'DST-PORT,53,REJECT',
            ...body.targets.map(ip => 'IP-CIDR,' + ip + '/32,Personal,no-resolve'), 'MATCH,REJECT'];
        if (!doc.tun.enable || doc['allow-lan'] !== false || doc.proxies.length !== 1 ||
            ['external-controller', 'secret', 'mixed-port', 'authentication', 'proxy-providers'].some(key => key in doc) ||
            doc.proxies.some(p => 'username' in p || 'password' in p) !== credentials ||
            !doc.dns.enable || !equal(doc.dns.fallback, []) || !equal(doc.rules, rules)) throw new Error();
        if (body.target === 'macos') {
          if ('device' in doc.tun || doc.tun['dns-mode'] !== (useDefault ? 'native' : 'disabled')) throw new Error();
        } else if (body.target === 'windows') {
          if (doc.tun.device !== 'pwbtun0' || doc.tun['strict-route'] !== useDefault ||
              doc.tun['dns-mode'] !== (useDefault ? 'hijack' : 'disabled')) throw new Error();
        } else if (body.target !== 'linux' || doc.tun.device !== 'pwbtun0' || 'dns-mode' in doc.tun) {
          throw new Error();
        }
        const upstream = useDefault ? 'https://' + body.upstream_ip + '/dns-query#Personal' :
          'tls://' + body.upstream_ip + ':853';
        for (const key of ['nameserver', 'default-nameserver', 'direct-nameserver', 'proxy-server-nameserver']) {
          if (!equal(doc.dns[key], [upstream])) throw new Error();
        }
        if (useDefault) {
          const proxy = doc.proxies[0];
          if (doc.ipv6 !== true || doc.dns.ipv6 !== !!body.ipv6_tcp ||
              (body.ipv6_tcp ? doc.dns['fake-ip-range6'] !== 'fdfe:dcba:9876::1/64' :
                'fake-ip-range6' in doc.dns) ||
              proxy.type !== 'http' || proxy.tls !== true || proxy['skip-cert-verify'] !== false ||
              !doc.tun['auto-route'] || !doc.tun['strict-route'] || 'route-address' in doc.tun ||
              !equal(doc.tun['dns-hijack'], ['any:53', 'tcp://any:53'])) throw new Error();
        } else {
          const dns = body.dns_ip.includes(':') ? '[' + body.dns_ip + ']' : body.dns_ip;
          const routes = [body.dns_ip + (dns === body.dns_ip ? '/32' : '/128'), ...body.targets.map(ip => ip + '/32')];
          if (!equal(doc.tun['route-address'], routes) ||
              !equal(doc.tun['dns-hijack'], ['udp://' + dns + ':53'])) throw new Error();
        }
      }
      const save = button(label('review'), async () => {
        if (current !== generation || controls.inert || save.disabled || !ready() || !trust.input.checked) return;
        const body = selection();
        const active = () => current === generation && save.isConnected && trust.input.checked && ready() &&
          JSON.stringify(selection()) === JSON.stringify(body);
        controls.inert = restores.inert = true;
        report.replaceChildren();
        message.textContent = uiLabel('personal.working');
        try {
          const review = await post(body);
          if (!active()) return;
          if (!/^[0-9a-f]{64}$/.test(review.token) || typeof review.credentials !== 'boolean' ||
              review.expires_in !== 120 || 'content' in review) throw new Error();
          message.textContent = '';
          const prompt = [label('title'), candidateLabel([...selected.keys()][0]), label('resolver') + ' · ' + body.upstream_ip];
          if (body.ipv6_tcp) prompt.push(label('ipv6Scope'));
          if (body.target !== 'linux') prompt.push(platformNote.textContent, platformLabel('confirm'));
          if (!useDefault) prompt.push(label('dns') + ' · ' + body.dns_ip, ...body.targets);
          prompt.push(label('confirm'));
          if (!confirm(prompt.join('\n')) || !active()) return;
          if (review.credentials && (!confirm(routeLabel('passwords') + '\n\n' + title('passwordWarning')) ||
              !active())) return;
          const result = await post({...body, step:'save', token:review.token,
            ...(body.ipv6_tcp ? {confirm_ipv6:true} : {}),
            [useDefault ? 'confirm_default_route' : 'confirm_routes']:true, confirm_credentials:review.credentials});
          if (!active()) return;
          const name = (body.target === 'linux' ? '' : body.target + '-') +
            (useDefault ? 'personal-default-tun.yaml' : 'personal-split-tun.yaml');
          if (result.filename !== name || typeof result.content !== 'string') throw new Error();
          validate(JSON.parse(result.content), body, review.credentials);
          await saveAsFallback(new Blob([result.content], {type:'application/octet-stream'}), name);
          if (active()) message.textContent = splitText('ready');
        } catch (error) {
          if (current === generation) message.textContent = error?.code === 'preview_expired' ?
            title('interrupted') : body.target === 'linux' ? label('invalid') : platformLabel('invalid');
        } finally {
          controls.inert = restores.inert = false;
          if (current === generation) resetConsents();
        }
      });
      const panel = node('details', 'advanced-accordion', node('summary', '', label('title')), scopeNote);
      panel.id = useDefault ? 'vpn-default-tun' : 'vpn-split-tun';
      panel.append(node('label', '', uiLabel('macTun.platform'), platform), platformNote);
      if (ipv6) panel.append(ipv6.label, ipv6Note);
      if (dnsTarget) panel.append(node('label', '', label('dns'), dnsTarget));
      panel.append(node('label', '', label('resolver'), resolver));
      if (destinations) panel.append(node('label', '', label('targets'), destinations));
      panel.append(node('div', 'button-row', save));
      if (!status.core.ok) panel.append(hint(splitText('requires')));
      return {panel, update(confirmed) {
        if (ipv6) {
          const item = selected.size === 1 ? selected.keys().next().value : null;
          const enabled = item?.scheme === 'https' && item.verified_ipv6 === true;
          if (!enabled || item !== ipv6Owner) ipv6.input.checked = false;
          ipv6Owner = item;
          ipv6.input.disabled = !enabled;
          ipv6Note.hidden = enabled;
          scopeNote.textContent = label(ipv6.input.checked ? 'ipv6Scope' : 'scope');
        }
        save.disabled = !confirmed || !ready();
      }};
    }
    const splitTun = tunPanel(false), defaultTun = tunPanel(true);
    function policyChanged() {
      forgetHomeReview();
      homeConsent.input.checked = false;
      clearLink();
      showTransport(null);
      trust.input.checked = include.input.checked = false;
      routerSecrets.input.checked = false;
      udpPasswords.input.checked = false;
      udpFile.value = '';
      message.textContent = '';
      report.replaceChildren();
      update();
    }
    function chooseRules(current, other, editor) {
      current.input.addEventListener('change', () => {
        other.input.checked = false;
        sites.field.value = '';
        routes.clear();
        ruleArea.replaceChildren();
        if (current.input.checked) ruleArea.append(editor.box);
        policyChanged();
      });
    }
    routerCount.addEventListener('input', policyChanged);
    routerSize.addEventListener('input', policyChanged);
    routerTarget.addEventListener('change', () => {
      routerMode();
      policyChanged();
    });
    for (const box of [routerSecrets, homeConsent, homeChecks]) box.input.addEventListener('change', () => {
      forgetHomeReview();
      report.replaceChildren();
      update();
    });
    budget.addEventListener('input', policyChanged);
    chooseRules(restrict, byCountry, sites);
    chooseRules(byCountry, restrict, routes);
    const choices = node('div','imp-counters');
    const keep = node('input');
    Object.assign(keep, {type:'number', min:'1', max:'30', step:'1', required:true, value:'1'});
    const rank = button(title('rankApply'), async () => {
      if (current !== generation || controls.inert || rank.disabled || !keep.reportValidity()) return;
      const selection = [...selected.values()], limit = keep.valueAsNumber;
      controls.inert = restores.inert = true;
      policyChanged();
      try {
        const result = await post({action:'rank', selection, limit});
        if (current !== generation) return;
        const chosen = result.selection.map(key => candidateFor(status, key));
        if (chosen.length !== Math.min(limit, selection.length) || new Set(chosen).size !== chosen.length ||
            !chosen.every(item => selected.has(item))) throw new Error();
        selected.clear();
        for (const item of chosen) {
          const {id, revision, storage} = item;
          selected.set(item,{id, revision, storage});
        }
        boxes.forEach((box, i) => {
          box.checked = selected.has(status.candidates[i]);
          box.disabled = selected.size >= 30 && !box.checked;
        });
        policyChanged();
        message.textContent = title('rankReview');
      } catch {
        if (current === generation) message.textContent = title('rankUnavailable');
      } finally {
        controls.inert = restores.inert = false;
      }
    });
    if (status.candidates.some(item => item.exit_quality)) details.append(hint(title('exitQualityScope')));
    function update() {
      const confirmed = trust.input.checked && selected.size && selected.size <= 30;
      updateUdp(confirmed);
      updatePair(confirmed);
      splitTun.update(confirmed);
      defaultTun.update(confirmed);
      startPort.disabled = !confirmed || selected.size !== 1 || !!status.private_port || !!pause ||
        application.active() || restrict.input.checked || byCountry.input.checked || budget.value !== '';
      if (!confirmed) udpPasswords.input.checked = false;
      const incompatible = (restrict.input.checked || byCountry.input.checked) && !portableRules();
      const single = byCountry.input.checked && selected.size < 2;
      const direct = byCountry.input.checked && routes.direct();
      rank.disabled = keep.disabled = byCountry.input.checked || selected.size < 2;
      const hasApps = application.active();
      modeNote.textContent = hasApps ? uiLabel('appRules.separate') :
        incompatible ? title('domainFormats') : single ? title('countryMinimum') : direct ? title('directFileOnly') : '';
      download.disabled = !confirmed || incompatible || hasApps;
      directSubscription.label.hidden = !direct || incompatible || single;
      directSubscription.input.disabled = !confirmed;
      if (!confirmed || directSubscription.label.hidden) directSubscription.input.checked = false;
      issue.disabled = !!pause || download.disabled || single || (direct && !directSubscription.input.checked);
      invite.disabled = status.share !== 'ready' || issue.disabled || direct;
      application.update(selected.size === 1 ? selected.keys().next().value : null,
        !restrict.input.checked && !byCountry.input.checked && output.value === 'clash' && budget.value === '', confirmed);
      const nodesOnly = nodeTarget();
      const blocked = nodesOnly ? homeBlocker() : hasApps ? title('routerNoApps') : direct ? title('directFileOnly') : '';
      homeConsent.input.disabled = !confirmed || !!blocked;
      homeChecks.input.disabled = podkop() || !confirmed || !!blocked;
      routerSecrets.input.disabled = nodesOnly && !confirmed;
      routerSave.disabled = !confirmed || !!blocked || (nodesOnly && !homeConsent.input.checked);
      routerNote.textContent = blocked;
      if (!confirmed) {
        forgetHomeReview();
        homeConsent.input.checked = homeChecks.input.checked = false;
      }
      formats.disabled = !confirmed || hasApps;
      check.disabled = !confirmed || !status.core.ok || hasApps;
      count.textContent = uiLabel('personal.selected') + ' ' + selected.size + ' / 30';
    }
    const boxes = [];
    for (const candidate of status.candidates) {
      const {id, revision, storage} = candidate;
      const entry = checkbox(candidateLabel(candidate));
      entry.input.addEventListener('change', () => {
        udpFile.value = '';
        report.replaceChildren();
        reversed = false;
        if (entry.input.checked) selected.set(candidate, {id, revision, storage});
        else selected.delete(candidate);
        if (byCountry.input.checked) routes.review();
        showTransport(null);
        trust.input.checked = include.input.checked = false;
        routerSecrets.input.checked = false;
        for (const box of boxes) box.disabled = selected.size >= 30 && !box.checked;
        message.textContent = '';
        update();
      });
      boxes.push(entry.input);
      choices.append(entry.label);
    }
    trust.input.addEventListener('change', () => {
      forgetHomeReview();
      if (!trust.input.checked) include.input.checked = routerSecrets.input.checked = false;
      update();
    });
    include.input.addEventListener('change', () => report.replaceChildren());
    output.addEventListener('change', () => {
      forgetHomeReview();
      homeConsent.input.checked = false;
      include.input.checked = false;
      routerSecrets.input.checked = false;
      report.replaceChildren();
      showTransport(transport);
      if (restrict.input.checked || byCountry.input.checked || application.active()) policyChanged();
      else update();
    });
    function homeFailure(error) {
      switch (error?.code) {
        case 'passwall2_address_unsupported': return uiLabel('passwall.address');
        case 'podkop_policy_not_representable':
        case 'passwall2_policy_not_representable':
        case 'homeproxy_policy_not_representable': return policyHint();
        case 'podkop_remote_dns_unsupported':
        case 'podkop_scheme_unsupported':
        case 'passwall2_remote_dns_unsupported':
        case 'passwall2_scheme_unsupported':
        case 'homeproxy_remote_dns_unsupported':
        case 'homeproxy_scheme_unsupported': return uiLabel('homeRouter.unsupported');
        case 'podkop_duplicate_node':
        case 'passwall2_duplicate_node':
        case 'homeproxy_duplicate_node': return uiLabel('homeRouter.duplicate');
        case 'checks_expired':
        case 'incomparable_checks': return homeChecks.input.checked ? uiLabel('homeRouter.noChecks') : title('rankUnavailable');
        case 'invalid_limit':
        case 'profile_too_large': return podkop() ? uiLabel('podkop.tooLarge') : title('routerLimits');
        case 'invalid_selection':
        case 'selection_changed':
        case 'approval_expired':
        case 'preview_expired': return uiLabel('homeRouter.expired');
        case 'file_exists': return podkop() ? uiLabel('podkop.newFile') : uiLabel('homeRouter.newFile');
        default: return title('routerFailed');
      }
    }

    function offerChecks(file) {
      // Keep only the password-free companion blob after the links are saved.
      const save = button(uiLabel('homeRouter.saveChecks'), async () => {
        if (controls.inert || save.disabled || !save.isConnected || current !== generation) return;
        save.disabled = true;
        controls.inert = restores.inert = true;
        let writable;
        try {
          if (typeof window.showSaveFilePicker === 'function') {
            const handle = await window.showSaveFilePicker({suggestedName:'checks.json',
              types:[{description:'JSON', accept:{'application/json':['.json']}}]});
            if (!handle || !/\.json$/i.test(handle.name) || (await handle.getFile()).size !== 0) {
              throw {code:'file_exists'};
            }
            writable = await handle.createWritable();
            if (!save.isConnected || current !== generation) throw {code:'preview_expired'};
            await writable.write(file);
            if (!save.isConnected || current !== generation) throw {code:'preview_expired'};
            await writable.close();
            writable = null;
          } else {
            if (!confirm(uiLabel('homeRouter.checksFallback'))) return;
            await saveAsFallback(file, 'checks.json');
          }
          if (current === generation) {
            forgetHomeReview();
            message.textContent = importHint();
          }
        } catch (error) {
          if (writable) { try { await writable.abort(); } catch {} }
          if (current === generation && !isPickerCancel(error)) message.textContent = uiLabel('homeRouter.checksRetry');
        } finally {
          controls.inert = restores.inert = save.disabled = false;
        }
      });
      save.id = passwall() ? 'vpn-passwall2-save-checks' : 'vpn-homeproxy-save-checks';
      homeReview.append(hint(uiLabel('homeRouter.checksPrivate')), save);
    }

    function validPodkop(content, scheme, credentials) {
      // Check the single outbound, including TLS and credentials, before writing it.
      const doc = JSON.parse(content);
      if (typeof doc?.server !== 'string' || !doc.server || !Number.isInteger(doc.server_port) ||
          doc.server_port < 1 || doc.server_port > 65535) return false;
      const fields = ['type', 'server', 'server_port'];
      if (credentials) {
        if (typeof doc.username !== 'string' || typeof doc.password !== 'string') return false;
        fields.push('username', 'password');
      }
      if (scheme === 'socks5') {
        if (doc.type !== 'socks' || doc.version !== '5' || doc.network !== 'tcp') return false;
        fields.push('version', 'network');
      } else {
        if (doc.type !== 'http') return false;
        if (scheme === 'https') {
          if (doc.tls?.enabled !== true || doc.tls.insecure !== false ||
              doc.tls.server_name !== doc.server || Object.keys(doc.tls).length !== 3) return false;
          fields.push('tls');
        }
      }
      return Object.keys(doc).every(key => fields.includes(key));
    }

    async function previewNodes() {
      if (current !== generation || controls.inert || routerSave.disabled || homeBlocker() ||
          !nodeTarget() || !trust.input.checked || !homeConsent.input.checked ||
          !selected.size || selected.size > 30 || !routerSize.reportValidity() || !routerCount.reportValidity()) return;
      forgetHomeReview();
      const ticket = routerTicket, target = routerTarget.value, outbound = podkop();
      const credentials = routerSecrets.input.checked;
      if (credentials && !confirm(title('passwordWarning'))) return;
      const body = confirmed({action:'router-export', target, step:'preview', confirm:true,
        selection:[...selected.values()], max_exits:maxExits(), max_bytes:routerSize.valueAsNumber,
        confirm_nodes_only:true, include_credentials:credentials, confirm_credentials:credentials});
      if (homeChecks.input.checked) body.include_measurements = true;
      const active = () => current === generation && ticket === routerTicket && homeReview.isConnected &&
        routerTarget.value === target && trust.input.checked && homeConsent.input.checked && !homeBlocker() &&
        body.max_exits === maxExits() && body.max_bytes === routerSize.valueAsNumber &&
        !!body.include_measurements === homeChecks.input.checked &&
        credentials === routerSecrets.input.checked && JSON.stringify(body.selection) === JSON.stringify([...selected.values()]);
      controls.inert = restores.inert = true;
      clearLink();
      report.replaceChildren();
      message.textContent = uiLabel('personal.working');
      const started = performance.now();
      try {
        const preview = await post(body);
        if (!active()) return cancelRouterReview(preview.preview_token);
        routerToken = preview.preview_token;
        const info = preview.report;
        if ('content' in preview || 'filename' in preview || 'measurements' in preview || typeof preview.preview_token !== 'string' ||
            !/^[0-9a-f]{64}$/.test(preview.preview_token) || preview.expires_in !== 120 ||
            info.target !== target || info.nodes_only !== true || info.rules_exported !== false ||
            JSON.stringify(info.policy_omissions) !== '["routing","dns","udp_rejection","lan","ipv6"]' ||
            info.source_exits !== body.selection.length || !Number.isInteger(info.exits) ||
            info.exits < 1 || info.exits > body.max_exits || !Number.isInteger(info.bytes) ||
            info.bytes < 1 || info.bytes > body.max_bytes ||
            !Array.isArray(info.included_positions) || info.included_positions.length !== info.exits ||
            !Array.isArray(info.omitted_positions) || info.omitted_positions.length !== info.omitted ||
            info.omitted !== info.source_exits - info.exits ||
            (info.omitted ? !['count','bytes'].includes(info.limit_reason) : info.limit_reason !== null) ||
            !Number.isInteger(info.credentials_included) || !Number.isInteger(info.credentials_omitted) ||
            info.credentials_included < 0 || info.credentials_omitted < 0 ||
            info.credentials_included + info.credentials_omitted > info.exits ||
            info.credentials !== (info.credentials_included > 0) ||
            (credentials ? info.credentials_omitted !== 0 : info.credentials_included !== 0)) throw new Error();
        const positions = [...info.included_positions, ...info.omitted_positions];
        if (new Set(positions).size !== body.selection.length ||
            positions.some(i => !Number.isInteger(i) || i < 0 || i >= body.selection.length)) throw new Error();
        const labels = body.selection.map(key => candidateLabel(candidateFor(status, key)));
        const included = node('ol');
        for (const i of info.included_positions) included.append(node('li', '', labels[i]));
        homeReview.append(node('strong', '', title('routerIncluded') + ' · ' + info.exits + ' / ' + info.source_exits),
          hint(title('routerBytes') + ' · ' + info.bytes), included);
        if (info.omitted) {
          const omitted = node('ul');
          for (const i of info.omitted_positions) omitted.append(node('li', '', labels[i]));
          homeReview.append(node('strong', '', title('routerOmitted') + ' · ' + info.omitted),
            hint(info.limit_reason === 'count' ? uiLabel('homeRouter.byCount') : uiLabel('homeRouter.byBytes')), omitted);
        }
        homeReview.append(hint(policyLoss()), hint(uiLabel('homeRouter.includedAuth') +
          ' · ' + info.credentials_included), hint(uiLabel('homeRouter.omittedAuth') + ' · ' + info.credentials_omitted));
        if (info.credentials) homeReview.append(node('strong', '',
          outbound ? uiLabel('podkop.login') : uiLabel('homeRouter.plaintext')));
        if (body.include_measurements) homeReview.append(hint(uiLabel('homeRouter.checksPrivate')));
        const reviewed = checkbox(uiLabel('homeRouter.reviewed'));
        const save = button(outbound ? uiLabel('podkop.save') :
          passwall() ? uiLabel('passwall.save') : uiLabel('homeRouter.save'), saveNodes);
        save.id = 'vpn-' + target + '-save';
        save.disabled = true;
        reviewed.input.addEventListener('change', () => { save.disabled = !reviewed.input.checked || !active(); });
        const deadline = started + preview.expires_in * 1000;
        homeReview.append(hint(uiLabel('homeRouter.time')), reviewed.label, save,
          button(uiLabel('passwall.cancel'), policyChanged));
        routerExpiryTimer = setTimeout(() => {
          if (!active()) return;
          forgetHomeReview();
          message.textContent = uiLabel('homeRouter.expired');
        }, Math.max(0, deadline - performance.now()));
        message.textContent = '';

        async function saveNodes() {
          if (controls.inert || save.disabled || !reviewed.input.checked || !active()) return;
          save.disabled = true;
          controls.inert = restores.inert = true;
          const filename = outbound ? 'podkop.json' : target + '-links.txt';
          let writable, checksFile;
          try {
            let handle;
            if (typeof window.showSaveFilePicker === 'function') {
              // Ask during the click, before the second POST exposes the file.
              const type = outbound ? {description:'Podkop Outbound Config', accept:{'application/json':['.json']}} :
                {description:passwall() ? uiLabel('passwall.file') : uiLabel('homeRouter.file'), accept:{'text/plain':['.txt']}};
              handle = await window.showSaveFilePicker({suggestedName:filename, types:[type]});
              if (!handle || !handle.name.toLowerCase().endsWith(outbound ? '.json' : '.txt') ||
                  (await handle.getFile()).size !== 0) {
                throw {code:'file_exists'};
              }
            } else {
              if (credentials) throw new Error();
              if (!confirm(outbound ? uiLabel('podkop.fallback') : uiLabel('homeRouter.fallback'))) return;
            }
            if (!active() || performance.now() >= deadline) throw {code:'preview_expired'};
            message.textContent = uiLabel('personal.working');
            const result = await post({...body, step:'save', preview_token:preview.preview_token, confirm_export:true});
            if (routerToken === preview.preview_token) routerToken = null;
            if (!active() || performance.now() >= deadline) throw {code:'preview_expired'};
            if (result.filename !== filename || typeof result.content !== 'string' ||
                JSON.stringify(result.report) !== JSON.stringify(info)) throw new Error();
            if (outbound) {
              const scheme = candidateFor(status, body.selection[info.included_positions[0]]).scheme;
              if ('measurements' in result || !validPodkop(result.content, scheme, info.credentials)) throw new Error();
            } else {
              const lines = result.content.split('\n');
              if (lines.pop() !== '' || lines.length !== info.exits ||
                  lines.some((line, i) => {
                    const scheme = candidateFor(status, body.selection[info.included_positions[i]]).scheme;
                    const tls = target === 'passwall2' && scheme === 'https' ? '?allowinsecure=0' : '';
                    const suffix = tls + '#PWB%20' + String(i+1).padStart(2, '0');
                    return !line.startsWith(scheme + '://') || !line.endsWith(suffix) ||
                      !/^(?:https?|socks5):\/\/[^\s#?]+:[0-9]{1,5}$/.test(line.slice(0, -suffix.length));
                  }) ||
                  lines.filter(line => line.includes('@')).length !== info.credentials_included) throw new Error();
            }
            const file = new Blob([result.content], {type:'application/octet-stream'});
            if (file.size !== info.bytes) throw new Error();
            if (body.include_measurements) {
              const doc = JSON.parse(result.measurements);
              const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', await file.arrayBuffer()));
              if (doc.schema !== 'homeproxy-checks/1' || !Array.isArray(doc.results) || doc.results.length !== info.exits ||
                  doc.source_sha256 !== Array.from(hash, b => b.toString(16).padStart(2, '0')).join('')) throw new Error();
              if (!active() || performance.now() >= deadline) throw {code:'preview_expired'};
            }
            if (handle) {
              if ((await handle.getFile()).size !== 0) throw {code:'file_exists'};
              writable = await handle.createWritable();
              if (!active() || performance.now() >= deadline) throw {code:'preview_expired'};
              await writable.write(file);
              if (!active() || performance.now() >= deadline) throw {code:'preview_expired'};
              await writable.close();
              writable = null;
            } else {
              await saveAsFallback(file, filename);
            }
            if (current === generation) {
              message.textContent = importHint();
              if (body.include_measurements && active()) checksFile = new Blob([result.measurements], {type:'application/json'});
            }
          } catch (error) {
            if (writable) { try { await writable.abort(); } catch {} }
            if (current === generation) message.textContent = isPickerCancel(error) ? '' : homeFailure(error);
          } finally {
            controls.inert = restores.inert = false;
            if (current === generation) {
              forgetHomeReview();
              trust.input.checked = routerSecrets.input.checked = homeConsent.input.checked = false;
              include.input.checked = false;
              update();
              if (checksFile) offerChecks(checksFile);
            }
          }
        }
      } catch (error) {
        if (current === generation) {
          forgetHomeReview();
          message.textContent = homeFailure(error);
          trust.input.checked = homeConsent.input.checked = routerSecrets.input.checked = false;
        }
      } finally {
        controls.inert = restores.inert = false;
        if (current === generation) update();
      }
    }

    function resetConsents() {
      trust.input.checked = include.input.checked = routerSecrets.input.checked = false;
      update();
    }
    async function submit(action) {
      if (current !== generation || controls.inert || !trust.input.checked || !selected.size || selected.size > 30) return;
      if (application.active() && action !== 'app-export') return;
      const body = {action, selection:[...selected.values()], confirm:true};
      const router = action === 'router-export';
      if (router) {
        if (routerTarget.value !== 'openclash' || routerSave.disabled ||
            !routerCount.reportValidity() || !routerSize.reportValidity()) return;
        body.max_exits = routerCount.valueAsNumber;
        body.max_bytes = routerSize.valueAsNumber;
        if (restrict.input.checked) {
          const policy = sites.policy();
          if (!policy) return;
          body.destination_policy = policy;
        }
      }
      if (action === 'app-export') {
        const plan = application.plan();
        if (exportApps.disabled || !plan?.apps.length || selected.size !== 1 || output.value !== 'clash' ||
            restrict.input.checked || byCountry.input.checked || budget.value !== '') return;
        const notice = dropsScheme() ? title('socks5hLost') + '\n\n' : '';
        const direct = plan.direct_apps.length > 0;
        const credentials = include.input.checked;
        if (!confirm(notice + uiLabel('appRules.scope') + '\n\n' + uiLabel('appRules.defaultBlock')) ||
            (direct && !confirm(uiLabel('appRules.exposure') + '\n\n' + plan.direct_apps.join('\n') +
              '\n\n' + uiLabel('appRules.confirm'))) ||
            (credentials && !confirm(title('passwordWarning')))) {
          resetConsents();
          return;
        }
        Object.assign(body, plan, {format:'clash', confirm_direct:direct,
          include_credentials:credentials, confirm_credentials:credentials});
      }
      if (byCountry.input.checked && action !== 'check') {
        if (!router && action !== 'formats' && !portableRules()) return;
        const rules = routes.policy();
        if (!rules) return;
        const countries = new Set(rules.map(row => row.country));
        countries.delete('DIRECT');
        const codes = new Set([...selected.keys()].map(row => row.verified_country));
        if (codes.size !== selected.size || countries.size !== codes.size ||
            [...countries].some(code => !codes.has(code))) {
          message.textContent = title('countryMismatch');
          return;
        }
        const direct = rules.filter(row => row.country === 'DIRECT').map(row => row.domain);
        if (direct.length) {
          if (!['export', 'formats', 'issue'].includes(action) || (action === 'issue' && issue.disabled)) return;
          const consent = directConsent(direct, action === 'issue');
          if (!consent) {
            resetConsents();
            return;
          }
          Object.assign(body, consent);
        }
        body.country_routes = rules;
        if (action === 'export') body.action = 'country-export';
      }
      if (router) {
        const credentials = routerSecrets.input.checked;
        if (credentials && !confirm(title('passwordWarning'))) return;
        body.include_credentials = body.confirm_credentials = credentials;
      }
      if (action === 'formats') {
        if (restrict.input.checked) {
          const policy = sites.policy();
          if (!policy) return;
          body.destination_policy = policy;
        }
        const credentials = include.input.checked;
        if (credentials && !confirm(title('passwordWarning'))) return;
        Object.assign(body, {include_credentials:credentials, confirm_credentials:credentials});
      }
      if (action === 'export' || action === 'issue' || action === 'invite') {
        if (action === 'invite') {
          if (invite.disabled || !budget.reportValidity()) return;
          if (budget.value !== '') {
            if (selected.size !== 1) {
              message.textContent = title('inviteSize');
              return;
            }
            body.device_limit_mb = budget.valueAsNumber;
          }
          body.confirm_share = true;
        }
        if (restrict.input.checked) {
          if (!portableRules()) return;
          const policy = sites.policy();
          if (!policy) return;
          body.destination_policy = policy;
        }
        if (action === 'issue' || action === 'invite') {
          if (!minutes.reportValidity() || !Number.isInteger(minutes.valueAsNumber)) return;
          body.minutes = minutes.valueAsNumber;
        }
        const notice = dropsScheme() ? title('socks5hLost') + '\n\n' : '';
        if (!confirm(notice + udpWarning(output.value, status, transport) + '\n\n' +
                     title(action === 'invite' ? 'inviteConfirm' : action === 'issue' ? 'grantWarning' : 'note'))) return;
        const credentials = include.input.checked;
        if (credentials && !confirm(title('passwordWarning'))) return;
        Object.assign(body, {format:output.value, include_credentials:credentials, confirm_credentials:credentials});
      }
      controls.inert = restores.inert = true;
      if (action !== 'formats') clearLink();
      else showTransport(null);
      report.replaceChildren();
      message.textContent = uiLabel('personal.working');
      try {
        const result = await post(confirmed(body));
        if (current !== generation) {
          if (action === 'issue' || action === 'invite') post({action:'revoke',id:result.grant.id,confirm:true}).catch(() => {});
          return;
        }
        if (router) {
          const info = result.report;
          const file = new Blob([result.content], {type:'application/octet-stream'});
          if (result.filename !== 'openclash.yaml' || typeof result.content !== 'string' ||
              info.source_exits !== body.selection.length || !Number.isInteger(info.exits) ||
              info.exits < 1 || info.exits > body.max_exits || info.bytes !== file.size || file.size > body.max_bytes ||
              typeof info.credentials !== 'boolean' || (info.credentials && !body.include_credentials) ||
              !Array.isArray(info.omitted_positions) || new Set(info.omitted_positions).size !== info.source_exits - info.exits ||
              info.omitted_positions.length !== info.source_exits - info.exits ||
              (body.country_routes && info.omitted_positions.length)) throw new Error();
          const summary = [
            title('routerIncluded') + ' · ' + info.exits + ' / ' + info.source_exits,
            title('routerBytes') + ' · ' + info.bytes,
            udpWarning('clash', status, transport)
          ];
          const omitted = info.omitted_positions.map(i => {
            if (!Number.isInteger(i) || i < 0 || i >= body.selection.length) throw new Error();
            return candidateLabel(candidateFor(status, body.selection[i]));
          });
          if (omitted.length) summary.push(title('routerOmitted') + ' · ' + omitted.length, ...omitted);
          if (!info.credentials) summary.push(title('routerNoPasswords'));
          if (losesSocks5h('clash', status, body.selection)) summary.push(title('socks5hLost'));
          report.append(node('strong', '', title('routerTitle')), ...summary.map(hint));
          message.textContent = '';
          if (!confirm(summary.join('\n') + '\n\n' + title('routerConfirm')) || current !== generation) return;
          await saveAsFallback(file, result.filename);
        } else if (action === 'app-export') {
          if (result.filename !== 'workbench-apps.yaml' || typeof result.content !== 'string') throw new Error();
          const profile = JSON.parse(result.content), tag = profile.proxies[0].name;
          const rules = ['NETWORK,UDP,REJECT',
            ...body.blocked_apps.map(name => 'PROCESS-NAME,' + name + ',REJECT'),
            ...body.apps.map(name => 'PROCESS-NAME,' + name + ',' + tag),
            ...body.direct_apps.map(name => 'PROCESS-NAME,' + name + ',DIRECT'), 'MATCH,REJECT'];
          if (!/^exit-[a-f0-9]{64}$/.test(tag) || profile.proxies.length !== 1 || profile.mode !== 'rule' ||
              profile['find-process-mode'] !== 'always' || JSON.stringify(profile.rules) !== JSON.stringify(rules)) {
            throw new Error();
          }
          await saveAsFallback(new Blob([result.content], {type:'application/octet-stream'}), result.filename);
          message.textContent = uiLabel('appRules.import');
        } else if (action === 'formats') {
          showTransport(result.transport);
          report.append(hint(title('formatNote')));
          for (const option of output.options) {
            const info = result.formats[option.value];
            if (info.refusal === 'unsupported_policy') {
              report.append(node('strong','',option.textContent), hint(title('domainFormats')));
              continue;
            }
            report.append(node('strong','',option.textContent), hint(title('supported') + ' ' + info.included +
              ' · ' + title('skipped') + ' ' + info.skipped + (info.refusal ? ' · ' + info.refusal : '')));
            if (info.credentials_omitted) report.append(hint(uiLabel('personal.includePasswords') +
              ' · ' + info.credentials_omitted + ' (credentials_omitted)'));
            for (const [reason,n] of Object.entries(info.reasons)) report.append(hint(reason + ' × ' + n));
          }
          message.textContent = '';
        } else if (action === 'check') {
          message.textContent = result.ok ? title('checked') : title('failed') + ' · ' + result.code;
        } else if (action === 'issue' || action === 'invite') {
          await publish(result, body);
        } else {
          await saveAsFallback(new Blob([result.content], {type:'application/octet-stream'}), result.filename);
          message.textContent = '';
        }
      } catch (error) {
        message.textContent = error?.code === 'https_exit_required' ? uiLabel('deviceRefresh.httpsOnly') :
          title(error?.code === 'preview_expired' ? 'interrupted' :
          action === 'app-export' ? 'appError' :
          ['invalid_share_settings', 'share_unavailable'].includes(error?.code) ? 'inviteInvalidConfig' :
          error?.code === 'country_unverified' ? 'countryMismatch' :
          error?.code === 'country_minimum' ? 'countryMinimum' :
          error?.code === 'invalid_policy' ? 'domainInvalid' :
          router && error?.code === 'incomparable_checks' ? 'rankUnavailable' :
          router && ['invalid_limit', 'profile_too_large', 'pinned_routes_exceed_limit'].includes(error?.code) ?
            'routerLimits' : router ? 'routerFailed' : 'failed');
      } finally {
        controls.inert = restores.inert = false;
        resetConsents();
      }
    }
    const ranking = node('div', 'vpn-rank', hint(title('rankNote')),
      node('label', '', title('rankLimit'), keep), rank);
    controls.append(hint(title('trust')), choices, count, ranking, trust.label, check, hint(title('note')),
      hint(portText('scope')), startPort,
      node('label', '', node('span', '', title('format')), output), udpReport, udpPanel, restrict.label, byCountry.label,
      ruleArea, modeNote, include.label, formats, transportReport, report, download,
      node('label', '', node('span', '', title('duration')), minutes), directSubscription.label, issue);
    routerMode();
    controls.append(node('details', 'advanced-accordion',
      node('summary', '', uiLabel('podkop.title')),
      node('label', '', uiLabel('homeRouter.format'), routerTarget), routerExplanation,
      countField,
      node('label', '', title('routerMaxBytes'), routerSize), routerSecrets.label, routerNote, routerSave, homeReview));
    controls.append(application.panel, pairPanel, splitTun.panel, defaultTun.panel);
    if (status.share === 'ready') {
      controls.append(node('strong', '', uiLabel('familyHelp.invite')), hint(title('inviteReady')), node('label', '', title('inviteBudget'), budget),
        hint(title('inviteBudgetHint')), invite);
    } else {
      controls.append(hint(title(status.share === 'invalid' ? 'inviteInvalidConfig' : 'inviteUnavailable')));
    }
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
