(() => {
  'use strict';
  const root = document.getElementById('workspace-panel');
  if (!root) return;
  const label = key => uiLabel('planDesk.' + key);
  const budget = key => uiLabel('planBudget.' + key);
  const post = body => api('/api/workspace-panel', body, {timeoutMs: 90000});
  const element = (tag, style = '', ...children) => {
    const item = document.createElement(tag);
    if (style) item.className = style;
    item.append(...children);
    return item;
  };
  const button = (key, fn, primary = false) => {
    const item = element('button', primary ? 'button primary compact' : 'button light compact', label(key));
    item.type = 'button';
    item.addEventListener('click', fn);
    return item;
  };
  const field = (key, item) => element('label', '', element('span', '', label(key)), item);
  const line = (key, n) => label(key) + ' · ' + n;
  const checksum = value => element('p', 'hint', 'SHA-256 · ', element('code', '', value));
  const status = () => {
    const output = element('p', 'hint');
    output.setAttribute('role', 'status');
    return output;
  };
  function failure(reply) {
    if (reply?.section === 'account_plans') {
      return budget('conflict') + (/^[a-z_]{1,60}$/.test(reply.reason || '') ? ' · ' + reply.reason : '');
    }
    const known = ['invalid_name', 'invalid_file', 'unsafe_parent', 'target_conflict', 'invalid_plan',
      'stale_plan', 'busy', 'not_portable', 'storage_failed'];
    const parts = [label(known.includes(reply?.code) ? reply.code : 'failed')];
    if (reply?.section && /^[a-z_]{1,32}$/.test(reply.section)) parts.push(reply.section);
    if (Number.isInteger(reply?.index) && reply.index >= 0) parts.push('#' + (reply.index + 1));
    if (reply?.field && /^[a-z_]{1,48}$/.test(reply.field)) parts.push(reply.field);
    if (reply?.reason && /^[a-z0-9_]{1,64}$/.test(reply.reason)) parts.push(reply.reason);
    return parts.join(' · ');
  }
  function formatSelect() {
    const select = element('select');
    select.append(new Option('JSON', 'json'), new Option('YAML', 'yaml'));
    return select;
  }
  function counts(data) {
    return ['sources', 'profiles', 'pools', 'schedules', 'groups'].map(k => line(k, data[k])).join(' · ');
  }
  function accountSettings(summary) {
    const box = element('div');
    if (!summary?.account_plans?.length) return box;
    box.append(element('strong', '', budget('templates') + ' · ' + summary.account_plans.length),
      element('p', 'hint', budget('inactive')));
    const list = element('ul');
    for (const item of summary.account_plans) {
      const local = summary.local_logins?.find(row => row.id === item.id);
      const window = item.limit_bytes === null ? budget('noPeriodic') :
        item.limit_bytes + ' ' + budget(item.period === 'month' ? 'monthly' : 'daily');
      const lifetime = item.limit_mb ? item.limit_mb + ' ' + budget('lifetime') : budget('noLifetime');
      const parts = [item.id, item.source, line('minutes', item.interval_minutes), lifetime, window];
      if (local) parts.push(budget('localCode') + ' ' + local.login_code);
      if (local?.automatic) parts.push(budget('automaticOff'));
      list.append(element('li', '', parts.join(' · ')));
    }
    box.append(list);
    return box;
  }
  function previewDetails(reply) {
    const s = reply.sections;
    const summary = element('div', '', element('p', '', label('destination') + ' · ',
      element('code', '', reply.folder)), element('p', '', counts({
        sources:s.sources.selected, profiles:s.profiles.length, pools:s.pools.length,
        schedules:s.schedules.length, groups:s.groups.length
      })), element('p', 'hint', line('activeSources', s.sources.active)), checksum(reply.sha256));
    const details = element('details', '', element('summary', '', label('details')));
    const list = element('ul');
    for (const p of s.profiles) list.append(element('li', '', label('profiles') + ' · ' + p.id + ' · ' + p.name));
    for (const p of s.pools) list.append(element('li', '', label('pools') + ' · ' + p.id + ' · ' + p.profile +
      ' · ' + line('desired', p.desired)));
    for (const task of s.schedules) {
      const when = task.kind === 'slots' ? task.slots.map(slot => slot.at).join(', ') : line('minutes', task.interval_minutes);
      list.append(element('li', '', label('schedules') + ' · ' + task.id + ' · ' + when + ' · ' + task.timezone));
    }
    for (const group of s.groups) {
      list.append(element('li', '', label('groups') + ' · ' + group.name + ' · ' + group.port));
      const rules = group.destinations_policy?.to;
      if (rules) summary.append(element('p', 'hint', group.name + ' · ' + line('allow', rules.allow) +
        ' · ' + line('block', rules.block)));
    }
    details.append(list);
    summary.append(details, accountSettings(s));
    if (s.runtime) summary.append(element('p', 'hint', label('runtime')));
    return summary;
  }
  async function encode(file) {
    if (!file || !file.size || file.size > 262144 || !/\.(json|ya?ml)$/i.test(file.name)) throw Error();
    const bytes = new Uint8Array(await file.arrayBuffer());
    if (bytes.length !== file.size) throw Error();
    let text = '';
    for (let i=0; i<bytes.length; i+=8192) text += String.fromCharCode(...bytes.subarray(i, i+8192));
    return btoa(text);
  }
  function restorePanel() {
    const file = element('input'), name = element('input'), fmt = formatSelect(), approved = element('input');
    file.type = 'file';
    file.accept = '.json,.yaml,.yml';
    name.type = 'text';
    name.maxLength = 48;
    name.autocomplete = 'off';
    name.placeholder = 'team-01';
    approved.type = 'checkbox';
    const consent = element('label', 'check-label', approved, label('policy'));
    const accept = element('input');
    accept.type = 'checkbox';
    const accountConsent = element('label', 'check-label', accept, budget('approve'));
    const message = status(), details = element('div');
    const preview = button('preview', () => send(false));
    const create = button('apply', () => send(true), true);
    const box = element('section', '', element('h3', '', label('restore')),
      element('p', 'hint', label('isolation')), element('div', 'field-grid two',
        field('file', file), field('inputFormat', fmt), field('name', name)),
      element('p', 'hint', label('nameHint')), preview, details, consent, accountConsent, create, message);
    let review = null, busy = false;
    function enable() {
      file.disabled = name.disabled = fmt.disabled = busy;
      preview.disabled = busy || !file.files.length || !name.value;
      create.disabled = busy || !review || (!!review.policy_id && !approved.checked) ||
        (!!review.sections?.account_plans?.length && !accept.checked);
      approved.disabled = accept.disabled = busy;
    }
    function reset() {
      review = null;
      consent.hidden = true;
      approved.checked = false;
      accountConsent.hidden = true;
      accept.checked = false;
      message.textContent = '';
      details.replaceChildren();
      enable();
    }
    async function send(apply) {
      if (busy || (apply ? create : preview).disabled) return;
      const prior = review;
      const approveAccounts = apply && !!prior?.sections?.account_plans?.length && accept.checked;
      if (apply && !confirm(label('confirm') + '\n' + prior.folder)) return;
      busy = true;
      reset();
      message.textContent = label('working');
      try {
        const content = await encode(file.files[0]).catch(() => null);
        if (!box.isConnected) return;
        if (!content) {
          message.textContent = label('invalid_file');
          return;
        }
        const body = {action:apply ? 'apply' : 'plan', name:name.value, format:fmt.value, content};
        if (apply) Object.assign(body, {ticket:prior.ticket, confirm:true, plan_id:prior.plan_id,
                                      approve_policy:prior.policy_id});
        if (approveAccounts) body.approve_accounts = true;
        const reply = await post(body);
        if (!box.isConnected) return;
        if (!reply.ok) message.textContent = failure(reply);
        else if (apply && reply.status === 'created') {
          message.textContent = label('created') + ' · ' + reply.folder + '. ' + label('next');
          if (approveAccounts) message.append(' ', budget('bind'));
        } else if (!apply && reply.status === 'create' && reply.ticket && reply.plan_id) {
          details.append(previewDetails(reply));
          consent.hidden = !reply.policy_id;
          accountConsent.hidden = !reply.sections.account_plans?.length;
          review = reply;
          message.textContent = label('review');
        } else message.textContent = label('failed');
      } catch {
        message.textContent = label(apply ? 'uncertain' : 'failed');
      } finally {
        busy = false;
        enable();
      }
    }
    file.addEventListener('change', () => {
      fmt.value = /\.ya?ml$/i.test(file.files[0]?.name || '') ? 'yaml' : 'json';
      reset();
    });
    name.addEventListener('input', reset);
    fmt.addEventListener('change', reset);
    approved.addEventListener('change', enable);
    accept.addEventListener('change', enable);
    reset();
    return box;
  }
  function exportPanel() {
    const fmt = formatSelect(), message = status(), details = element('div');
    const include = element('input');
    include.type = 'checkbox';
    const preview = button('exportPreview', () => send(false));
    const download = button('download', () => send(true), true);
    const box = element('section', '', element('h3', '', label('exportTitle')),
      element('p', 'hint', label('privacy')), field('outputFormat', fmt),
      element('label', 'check-label', include, budget('include')),
      element('p', 'hint', budget('scope')),
      element('div', 'button-row', preview, download), details, message);
    let review = null;
    function reset() {
      review = null;
      download.disabled = true;
      details.replaceChildren();
      message.textContent = '';
    }
    async function send(save) {
      if ((save ? download : preview).disabled || (save && !confirm(label('exportConfirm')))) return;
      const format = fmt.value, body = {action:save ? 'export' : 'export-preview', format};
      if (include.checked) body.include_accounts = true;
      if (save) Object.assign(body, {ticket:review.ticket, confirm:true});
      reset();
      preview.disabled = fmt.disabled = include.disabled = true;
      message.textContent = label('working');
      try {
        const reply = await post(body);
        if (!box.isConnected) return;
        if (!reply.ok) message.textContent = failure(reply);
        else if (!save && reply.status === 'preview' && reply.ticket) {
          const s = reply.summary;
          details.append(element('p', '', counts(s)), element('p', 'hint',
            [line('disabled', s.schedules_disabled), line('removed', s.notification_settings_removed),
             line('excluded', s.unnamed_profiles_excluded), line('rules', s.groups_with_rules)].join(' · ')),
            accountSettings(s), checksum(reply.sha256));
          message.textContent = label('review');
          review = reply;
          download.disabled = false;
        } else if (save && reply.status === 'exported' && typeof reply.content === 'string') {
          const link = element('a');
          link.href = URL.createObjectURL(new Blob([reply.content], {type:'application/octet-stream'}));
          link.download = 'workspace-plan.' + format;
          box.append(link);
          link.click();
          link.remove();
          setTimeout(() => URL.revokeObjectURL(link.href), 5000);
          message.textContent = label('saved');
        } else message.textContent = label('failed');
      } catch {
        message.textContent = label('failed');
      } finally {
        preview.disabled = fmt.disabled = include.disabled = false;
      }
    }
    fmt.addEventListener('change', reset);
    include.addEventListener('change', reset);
    reset();
    return box;
  }
  function render() {
    root.replaceChildren(element('div', 'card-title', element('h2', '', label('title'))),
      exportPanel(), restorePanel());
  }
  document.addEventListener('pwb:language', render);
  render();
})();
