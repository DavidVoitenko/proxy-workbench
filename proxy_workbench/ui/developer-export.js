(() => {
  'use strict';
  const page = document.getElementById('page-gateway');
  if (!page || document.getElementById('developer-export')) return;

  const label = key => uiLabel('devExport.' + key);
  function node(tag, className, id) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (id) element.id = 'developer-export-' + id;
    return element;
  }
  function button(id) {
    const element = node('button', 'button light', id);
    element.type = 'button';
    return element;
  }
  function choice(key) {
    const wrapper = node('label');
    const caption = node('span');
    const select = node('select', '', key);
    select.autocomplete = 'off';
    wrapper.append(caption, select);
    return {wrapper, caption, select};
  }

  const tools = {
    git: ['Git', 'pwb-git.conf'], curl: ['curl', 'pwb-curl.conf'],
    npm: ['npm', 'pwb-npmrc'], pip: ['pip', 'pwb-pip.conf'],
    gradle: ['Gradle', 'gradle.properties'], apt: ['APT', 'pwb-apt.conf'],
    zeroomega: ['ZeroOmega', 'workbench-zeroomega.bak'],
    'playwright-mcp': ['Playwright MCP', 'workbench-playwright-mcp.json'],
    'browser-use': ['Browser Use 0.11.9', 'workbench-browser-use.json']
  };
  const panel = node('section', 'card');
  panel.id = 'developer-export';
  const title = node('h2', '', 'title');
  panel.setAttribute('aria-labelledby', title.id);
  const hint = node('p', 'hint');
  const controls = node('div', 'button-row');
  const tool = choice('tool'), gateway = choice('gateway');
  for (const [value, [name]] of Object.entries(tools)) {
    tool.select.add(new Option(name, value));
  }
  gateway.select.add(new Option('', 'personal', true, true));
  gateway.select.add(new Option('', 'public'));
  const copy = button('copy'), download = button('download');
  const warning = node('p', 'hint'), fileHint = node('p', 'hint'), undo = node('p', 'hint');
  const status = node('p', 'hint', 'status');
  status.setAttribute('role', 'status');
  const box = node('div', 'code-snippet-box');
  const pre = node('pre'), command = node('code', '', 'command');
  pre.append(command);
  box.append(pre);
  controls.append(gateway.wrapper, tool.wrapper, copy, download);
  panel.append(title, hint, controls, warning, fileHint, status, box, undo);
  const anchor = page.querySelector('#connect-card');
  if (anchor) anchor.after(panel);
  else page.append(panel);

  const preserve = node('input', '', 'omega-merge'), preserveLabel = node('label', 'check-label');
  const preserveText = node('span'), inputs = node('div', '', 'omega-inputs');
  const file = node('input', '', 'omega-file'), profileName = node('input', '', 'omega-name');
  const fileLabel = node('label'), nameLabel = node('label'), fileText = node('span'), nameText = node('span');
  const preview = button('omega-preview'), clear = button('omega-clear'), merged = button('omega-download');
  const actions = node('div', 'button-row'), summary = node('p', 'hint', 'omega-summary');
  summary.setAttribute('role', 'status');
  preserve.type = 'checkbox';
  preserveLabel.append(preserve, preserveText);
  file.type = 'file';
  file.accept = '.bak';
  profileName.type = 'text';
  profileName.value = 'Workbench';
  profileName.spellcheck = false;
  preserve.autocomplete = file.autocomplete = profileName.autocomplete = 'off';
  fileLabel.append(fileText, file);
  nameLabel.append(nameText, profileName);
  actions.append(preview, clear);
  inputs.append(fileLabel, nameLabel, actions, summary, merged);
  controls.after(preserveLabel);
  fileHint.after(inputs);
  let proposal;
  let generation = 0;
  let busy = false;
  const forBrowser = () => ['playwright-mcp', 'browser-use'].includes(tool.select.value);
  function refresh() {
    const browser = forBrowser(), omega = tool.select.value === 'zeroomega';
    if (browser || omega) gateway.select.value = 'personal';
    gateway.select.disabled = browser || omega || busy;
    tool.select.disabled = busy;
    title.textContent = label('title');
    hint.textContent = label('hint');
    gateway.caption.textContent = label('gateway');
    gateway.select.options[0].textContent = label('personal');
    gateway.select.options[1].textContent = label('public');
    tool.caption.textContent = label('tool');
    copy.textContent = browser ? t('gateway.copyCode') : label('copy');
    copy.hidden = omega;
    download.textContent = label(omega ? 'omegaFile' : 'download');
    warning.hidden = gateway.select.value !== 'public';
    warning.textContent = label('publicWarning');
    fileHint.textContent = (tool.select.value === 'gradle' ? label('gradleFile') + ' ' : '') + label('fileHint');
    undo.textContent = browser ? uiLabel('personal.grantLink') + ' · ' + uiLabel('vpn.domainNote') : label('undo');
    const merge = omega && preserve.checked;
    preserveLabel.hidden = !omega;
    inputs.hidden = !merge;
    download.hidden = merge;
    if (omega) {
      preserve.disabled = file.disabled = profileName.disabled = clear.disabled = busy;
      preserveText.textContent = label('omegaKeep');
      fileText.textContent = 'ZeroOmega · .bak · ≤ 1 MiB';
      nameText.textContent = uiLabel('personal.profileName');
      preview.textContent = uiLabel('grantDesk.preview');
      preview.disabled = busy || !file.files.length || !profileName.value;
      clear.textContent = uiLabel('exitTrust.clear');
      merged.textContent = label('omegaFile');
      merged.hidden = !proposal;
      merged.disabled = busy;
      fileHint.textContent = label(merge ? 'omegaSource' : 'omegaHint');
      undo.textContent = label(merge ? 'omegaRollback' : 'omegaRestore');
    }
    copy.disabled = busy || omega;
    download.disabled = busy;
    panel.setAttribute('aria-busy', String(busy));
  }
  function reset() {
    ++generation;
    proposal = undefined;
    summary.textContent = '';
    busy = false;
    command.textContent = '';
    box.hidden = true;
    status.textContent = '';
    refresh();
  }
  function visible() {
    return currentTab === 'gateway' && !document.hidden;
  }
  async function downloadOmega(ticket) {
    const plan = await api('/api/developer-export', {action:'omega-plan'});
    if (ticket !== generation || !visible()) return;
    if (!Number.isInteger(plan.port) || plan.port < 1 || plan.port > 65535 ||
        !/^[a-f0-9]{64}$/.test(plan.revision)) throw new Error();
    const prompt = label('omegaHint') + '\n\nHTTP 127.0.0.1:' + plan.port + '\n' + label('omegaConfirm');
    if (!window.confirm(prompt) || ticket !== generation || !visible()) return;
    const result = await api('/api/developer-export', {
      action:'omega-download', confirm:true, revision:plan.revision
    });
    if (ticket !== generation || !visible()) return;
    const name = tools.zeroomega[1];
    if (result.filename !== name || result.port !== plan.port ||
        typeof result.content !== 'string' || result.content.length > 2048) throw new Error();
    const profile = JSON.parse(result.content);
    const proxy = profile['+Workbench']?.fallbackProxy;
    if (profile.schemaVersion !== 2 || proxy?.scheme !== 'http' ||
        proxy.host !== '127.0.0.1' || proxy.port !== plan.port) throw new Error();
    await saveAsFallback(new Blob([result.content], {type:'application/octet-stream'}), name);
    if (ticket === generation) status.textContent = name + ' · 127.0.0.1:' + plan.port;
  }
  async function mergeOmega(save) {
    if (busy || !visible() || tool.select.value !== 'zeroomega' || !preserve.checked) return;
    const source = file.files[0], name = profileName.value;
    if (!source || !name || (save && !proposal)) return;
    const approved = proposal;
    if (save && !window.confirm(summary.textContent + '\n\n' + label('omegaApprove'))) return;
    reset();
    const ticket = generation;
    busy = true;
    refresh();
    try {
      if (!/\.bak$/i.test(source.name) || !source.size || source.size > 1048576) {
        status.textContent = label('omegaInvalid');
        return;
      }
      // Send bytes only to the local owner API. Re-read on confirmation so a
      // changed source cannot silently replace the reviewed settings.
      const bytes = new Uint8Array(await source.arrayBuffer());
      if (ticket !== generation || !visible()) return;
      let binary = '';
      for (let i = 0; i < bytes.length; i += 8192) {
        binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
      }
      const payload = {name, backup:btoa(binary), action:save ? 'omega-merge-download' : 'omega-merge-plan'};
      if (save) Object.assign(payload, {confirm:true, revision:approved.revision, suffix:approved.suffix});
      const result = await api('/api/developer-export', payload);
      if (ticket !== generation || !visible()) return;
      if (!save) {
        const {suffix, preserved, port, sha256, revision} = result;
        if (!Number.isInteger(port) || port < 1 || port > 65535 ||
            !Number.isInteger(preserved) || preserved < 0 || preserved >= 256 ||
            (suffix !== null && (!Number.isInteger(suffix) || suffix < 2 || suffix > preserved + 1)) ||
            !/^[a-f0-9]{64}$/.test(sha256) || !/^[a-f0-9]{64}$/.test(revision)) throw new Error();
        const profile = suffix === null ? name : name + ' ' + suffix;
        proposal = {profile, port, sha256, revision, suffix};
        summary.textContent = (suffix === null ? '' : label('omegaConflict') + ' ') +
          uiLabel('devExport.omegaReview', {count:preserved}) + ' ' + profile + ' · HTTP 127.0.0.1:' + port;
        return;
      }
      const filename = 'workbench-zeroomega-merged.bak';
      if (result.filename !== filename || result.port !== approved.port ||
          typeof result.content !== 'string' || result.content.length > 1048576) throw new Error();
      const raw = new TextEncoder().encode(result.content);
      if (raw.length > 1048576) throw new Error();
      const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', raw));
      if (ticket !== generation || !visible()) return;
      if (Array.from(hash, byte => byte.toString(16).padStart(2, '0')).join('') !== approved.sha256) throw new Error();
      const options = JSON.parse(result.content), profile = options['+' + approved.profile];
      const proxy = profile?.fallbackProxy;
      if (options.schemaVersion !== 2 || profile?.profileType !== 'FixedProfile' ||
          profile.name !== approved.profile || proxy?.scheme !== 'http' ||
          proxy.host !== '127.0.0.1' || proxy.port !== approved.port) throw new Error();
      const target = source.name.toLowerCase() === filename ? 'workbench-zeroomega-new.bak' : filename;
      await saveAsFallback(new Blob([raw], {type:'application/octet-stream'}), target);
      if (ticket === generation) {
        file.value = '';
        profileName.value = 'Workbench';
        status.textContent = target + ' · ' + approved.profile + ' · 127.0.0.1:' + approved.port;
      }
    } catch (error) {
      if (ticket !== generation) return;
      const code = error?.code;
      status.textContent = code === 'revision_changed' ? uiLabel('hostVpn.changed')
        : code === 'gateway_unavailable' ? label('unavailable')
        : code === 'invalid_profile_name' ? label('omegaName')
        : ['invalid_or_unsupported_backup', 'result_too_large'].includes(code) || error?.name === 'NotReadableError'
          ? label('omegaInvalid') : label('error');
    } finally {
      if (ticket === generation) {
        busy = false;
        refresh();
      }
    }
  }
  async function prepare(save) {
    if (busy || !visible()) return;
    reset();
    const ticket = generation;
    const selected = tool.select.value, route = gateway.select.value;
    if (!Object.hasOwn(tools, selected) || !['personal', 'public'].includes(route)) return;
    busy = true;
    refresh();
    try {
      if (selected === 'zeroomega') {
        if (save && route === 'personal' && !preserve.checked) await downloadOmega(ticket);
        return;
      }
      const result = await api('/api/developer-export', {tool: selected, gateway: route});
      if (ticket !== generation || !visible()) return;
      const filename = tools[selected][1];
      if (result?.tool !== selected || result.gateway !== route || result.filename !== filename ||
          !Number.isInteger(result.port) || result.port < 1 || result.port > 65535 ||
          ![result.command, result.usage, result.content].every(value =>
            typeof value === 'string' && value.length > 0 && value.length <= 2048 &&
            !/[\x00-\x08\x0b-\x1f\x7f@]/.test(value)) ||
          /[\r\n]/.test(result.command + result.usage) ||
          !result.command.includes('127.0.0.1') || !result.content.includes('127.0.0.1')) {
        throw new Error();
      }
      if (forBrowser()) {
        if (route !== 'personal' || !Array.isArray(result.approved) || !result.approved.length ||
            !result.approved.every(name => typeof name === 'string' && /^[a-z0-9.-]{1,253}$/.test(name))) throw new Error();
        const review = tools[selected][0] + ' · 127.0.0.1:' + result.port + '\n' +
          uiLabel('redirectReview.domainsLabel') + '\n' + result.approved.join('\n') +
          '\n\n' + (save ? label('download') : t('gateway.copyCode')) + '?';
        if (!window.confirm(review) || ticket !== generation || !visible()) return;
      }
      command.textContent = forBrowser() ? result.content : save ? result.usage : result.command;
      box.hidden = false;
      if (save) {
        const blob = new Blob([result.content], {type: forBrowser() ? 'application/json' : 'text/plain;charset=utf-8'});
        await saveAsFallback(blob, filename);
        if (ticket === generation) status.textContent = forBrowser() ? filename : label('saved');
      } else {
        try {
          await navigator.clipboard.writeText(result.command);
          if (ticket === generation) status.textContent = forBrowser() ? t('results.copied') : label('copied');
        } catch {
          if (ticket === generation) status.textContent = label('copyFailed');
        }
      }
    } catch (error) {
      if (ticket === generation) {
        command.textContent = '';
        box.hidden = true;
        status.textContent = error?.code === 'device_denied' ? uiLabel('personal.grantUnavailable')
          : label(error?.code === 'gateway_unavailable' ? 'unavailable' : 'error');
      }
    } finally {
      if (ticket === generation) {
        busy = false;
        refresh();
      }
    }
  }

  copy.addEventListener('click', () => prepare(false));
  download.addEventListener('click', () => prepare(true));
  function clearBackup() {
    file.value = '';
    profileName.value = 'Workbench';
    reset();
  }
  preview.addEventListener('click', () => mergeOmega(false));
  merged.addEventListener('click', () => mergeOmega(true));
  clear.addEventListener('click', clearBackup);
  preserve.addEventListener('change', clearBackup);
  file.addEventListener('change', reset);
  profileName.addEventListener('input', reset);
  tool.select.addEventListener('change', clearBackup);
  gateway.select.addEventListener('change', reset);
  document.addEventListener('pwb:language', clearBackup);
  function leave() {
    gateway.select.value = 'personal';
    clearBackup();
  }
  document.addEventListener('pwb:tab', leave);
  document.addEventListener('visibilitychange', () => { if (document.hidden) leave(); });
  window.addEventListener('pagehide', leave);
  reset();

  // User defaults always use the personal gateway, independently of single-command exports.
  const saved = node('details', 'card advanced-accordion', 'user');
  panel.after(saved);
  const translate = key => uiLabel('devSave.' + key);
  let version = 0;
  function userTools() {
    const current = ++version;
    const summary = node('summary'), description = node('p', 'hint');
    summary.textContent = translate('title');
    description.textContent = translate('note');
    const choices = node('div', 'button-row');
    const fields = new Map();
    for (const name of ['git', 'pip', 'npm', 'gradle', 'apt']) {
      const field = node('input', '', 'user-' + name);
      field.type = 'checkbox';
      field.autocomplete = 'off';
      fields.set(name, field);
      const wrapper = node('label', 'check-label');
      wrapper.append(field, tools[name][0]);
      choices.append(wrapper);
    }
    const actions = node('div', 'button-row'), decisions = node('div', 'button-row');
    const output = node('pre', '', 'user-preview'), message = node('p', 'hint', 'user-status');
    message.setAttribute('role', 'status');
    const help = node('p', 'hint');
    help.textContent = translate('limits');
    const buttons = new Map();
    for (const key of ['plan', 'status', 'apply', 'check', 'restore']) {
      const control = button('user-' + key);
      control.textContent = translate(key);
      control.addEventListener('click', () => perform(key));
      buttons.set(key, control);
      (key === 'plan' || key === 'status' ? actions : decisions).append(control);
    }
    saved.replaceChildren(summary, description, choices, actions, help, output, message, decisions);
    let active = false, profile;
    const selected = () => [...fields].filter(([, field]) => field.checked).map(([name]) => name);
    function sync() {
      const planned = profile?.state === 'planned';
      const applied = ['verified', 'applied', 'checked', 'failed'].includes(profile?.state);
      for (const field of fields.values()) field.disabled = active;
      for (const control of buttons.values()) control.disabled = active;
      buttons.get('plan').disabled = active || selected().length === 0;
      buttons.get('apply').hidden = !planned;
      buttons.get('restore').hidden = buttons.get('check').hidden = !applied;
      output.hidden = !output.textContent;
      decisions.hidden = !planned && !applied;
    }
    choices.addEventListener('change', () => {
      profile = undefined;
      output.textContent = message.textContent = '';
      sync();
    });
    async function perform(key) {
      if (active || !visible() || !saved.open || buttons.get(key).disabled || buttons.get(key).hidden) return;
      const payload = {action: 'user-' + key};
      if (key === 'plan') payload.tools = selected();
      else if (key !== 'status') {
        if (!profile?.revision) return;
        Object.assign(payload, {confirm: true, revision: profile.revision});
      }
      active = true;
      message.textContent = t('common.busy');
      sync();
      try {
        const reply = await api('/api/developer-export', payload, {timeoutMs: 65000});
        if (current !== version || !visible()) return;
        if (!['planned', 'absent', 'verified', 'applied', 'restored', 'checked', 'failed'].includes(reply?.state)) {
          throw new Error();
        }
        const lines = [];
        if (!['absent', 'restored'].includes(reply.state)) {
          for (const item of reply.preview) {
            if (!fields.has(item.tool)) throw new Error();
            const check = reply.checks?.find(row => row.tool === item.tool);
            lines.push(tools[item.tool][0] + ' · ' + item.file + ' · ' +
              translate(item.existing ? 'update' : 'create'), item.settings.trim());
            if (item.activation) lines.push(translate('once'), item.activation);
            if (check) lines.push(translate(check.result));
            lines.push('');
          }
        }
        output.textContent = lines.join('\n');
        profile = reply;
        message.textContent = translate(reply.state);
      } catch (error) {
        if (current !== version) return;
        profile = undefined;
        output.textContent = '';
        message.textContent = error?.code === 'gateway_unavailable' ? label('unavailable')
          : translate(error?.code === 'revision_changed' ? 'conflict' : 'error');
      } finally {
        active = false;
        sync();
      }
    }
    sync();
  }
  document.addEventListener('pwb:language', userTools);
  document.addEventListener('pwb:tab', userTools);
  document.addEventListener('visibilitychange', () => { if (document.hidden) userTools(); });
  window.addEventListener('pagehide', userTools);
  userTools();
})();
