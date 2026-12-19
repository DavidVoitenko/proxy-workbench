(() => {
  'use strict';
  const anchor = document.getElementById('check-advanced-accordion');
  const fields = ['timeout', 'rate', 'workers', 'max_bytes', 'request_profile'];
  const inputs = fields.map(key => document.getElementById(key === 'request_profile' ? 'request-profile' : key));
  if (!anchor || inputs.some(input => !input)) return;
  const label = (key, values) => uiLabel('regionOptions.' + key, values);
  const local = (key, values) => uiLabel('presetLocal.' + key, values);
  const mirrors = (key, values) => uiLabel('regionMirrors.' + key, values);
  const delivery = (key, values) => uiLabel('regionDelivery.' + key, values);
  const language = () => lang === 'ru' ? 'ru' : 'en';
  const read = () => inputs.map(input => input.value);
  const same = (a, b) => a.length === b.length && a.every((value, i) => value === b[i]);

  function node(tag, name, ...children) {
    const item = document.createElement(tag);
    if (name) item.className = name;
    item.append(...children);
    return item;
  }
  function control(tag, id, type, name) {
    const item = node(tag, name);
    item.id = 'region-options-' + id;
    item.type = type;
    return item;
  }
  const panel = node('details', 'advanced-accordion');
  panel.id = 'region-options';
  const title = node('summary', 'advanced-accordion-summary');
  const hint = node('p', 'hint');
  const country = control('input', 'country', 'text');
  const key = control('input', 'key', 'text');
  for (const input of [country, key]) {
    input.autocomplete = 'off';
    input.spellcheck = false;
  }
  const available = node('datalist');
  available.id = 'region-options-available';
  country.setAttribute('list', available.id);
  country.placeholder = 'DE';
  country.maxLength = 3;
  key.maxLength = 65; // Never silently truncate a longer pasted value to a valid key.
  const countryLabel = node('span'), keyLabel = node('span');
  const form = node('div', 'field-grid', node('label', '', countryLabel, country), node('label', '', keyLabel, key));
  const show = control('button', 'show', 'button', 'button light');
  const file = control('input', 'file', 'file');
  file.accept = '.json,application/json';
  const fileLabel = node('span');
  const install = control('button', 'install', 'button', 'button primary');
  const clear = control('button', 'clear', 'button', 'button light');
  const apply = control('button', 'apply', 'button', 'button primary');
  const undo = control('button', 'undo', 'button', 'button light');
  const compare = control('button', 'preview-mirrors', 'button', 'button light');
  const replace = control('button', 'apply-mirrors', 'button', 'button primary');
  const mirrorPanel = node('section');
  mirrorPanel.id = 'region-options-mirrors';
  mirrorPanel.setAttribute('aria-live', 'polite');
  const subscriptions = node('section');
  subscriptions.id = 'region-options-subscriptions';
  subscriptions.setAttribute('aria-live', 'polite');
  const preview = node('div'), message = node('p', 'hint');
  preview.id = 'region-options-preview';
  message.setAttribute('role', 'status');
  panel.append(title, node('div', 'accordion-content', hint, form, available, preview,
    node('label', '', fileLabel, file), node('div', 'button-row', clear, show, install, apply, undo),
    message, mirrorPanel, subscriptions));
  anchor.after(panel);

  let review, previous, busy = false, writing = false, sequence = 0, notice = '';
  function display(field, value) {
    if (value === '') return '—';
    return settingsImportValue(field, 'value', field === 'request_profile' ? value : Number(value));
  }
  function ports(values) {
    if (values === undefined) return delivery('sitePorts');
    if (!Array.isArray(values) || values.length > 32 ||
        !values.every((n, i) => Number.isInteger(n) && n > 0 && n <= 65535 && (!i || n > values[i - 1]))) {
      throw new Error('invalid_subscription_rules');
    }
    return values.length ? delivery('ports', {ports:values.join(', ')}) : delivery('noPorts');
  }
  function protocols(values, selected = false) {
    if (values === undefined && !selected) return delivery('anyProtocols');
    if (!Array.isArray(values) || (selected && !values.length) || !values.every((p, i) =>
        ['http', 'https', 'socks5', 'socks5h'].includes(p) && (!i || p > values[i - 1]))) {
      throw new Error('invalid_subscription_rules');
    }
    return values.length ? delivery(selected ? 'exitProtocols' : 'protocols',
      {protocols:values.join(', ').toUpperCase()}) : delivery('noProtocols');
  }
  function changedLimits(change) {
    const limits = change.subscription_rules;
    const differences = [];
    for (const [field, format] of [['allowed_ports', ports], ['allowed_protocols', protocols]]) {
      if (limits?.before?.[field] === undefined && limits?.after?.[field] === undefined) continue;
      differences.push([limits.before ? format(limits.before[field]) : '—',
        limits.after ? format(limits.after[field]) : '—'].join(' → '));
    }
    return differences.join(' · ');
  }
  function changes(release) {
    const revision = release.previous_revision ?? '—';
    preview.append(node('p', '', local('versions', {revision, next:release.revision})));
    for (const group of ['added', 'removed', 'changed']) {
      preview.append(node('p', 'hint', local(group), ' ', release[group].join(', ') || '—'));
    }
    const details = node('details', '', node('summary', '', local('differences')));
    for (const [code, change] of Object.entries(release.changes)) {
      const list = node('ul');
      for (const field of fields) {
        const from = change.before?.[field] ?? '', to = change.after?.[field] ?? '';
        if (from !== to) list.append(node('li', '', settingsImportField(field), ' · ',
          display(field, from), ' → ', display(field, to)));
      }
      if (change.warning_changed) list.append(node('li', '', local('warningChanged')));
      if (change.dns_lab_changed) list.append(node('li', '', local('dnsChanged')));
      if (change.asset_mirrors_changed) list.append(node('li', '', mirrors('changed')));
      if (change.subscription_rules_changed) {
        const difference = changedLimits(change);
        list.append(node('li', '', [delivery('changed'), difference].filter(Boolean).join(' ')));
      }
      details.append(node('strong', '', code), list);
    }
    if (Object.keys(release.changes).length) preview.append(details);
    const rows = release.subscription_impact;
    if (rows.length) {
      const list = node('ul');
      for (const row of rows) {
        const description = row.status === 'restrict' && !row.added.length ? '' : delivery('impact.' + (row.reason || row.status), {
          positions:row.added?.join(', '), transport:row.transport?.toUpperCase()
        });
        list.append(node('li', '', node('strong', '', [row.id_suffix, row.country, row.format,
          row.mode === 'dns' ? 'DNS Lab' : row.local ? delivery('local') : 'HTTPS', 'r' + row.revision].join(' · ')),
          node('p', row.status === 'paused' ? 'text-muted-warn' : '',
            [description, row.allowed_ports === undefined ? '' : ports(row.allowed_ports),
              row.allowed_protocols === undefined ? '' : protocols(row.allowed_protocols),
              row.exit_protocols ? protocols(row.exit_protocols, true) : ''].filter(Boolean).join(' '))));
      }
      preview.append(node('h3', '', impactSummary(rows)), node('p', 'hint', delivery('impact.scope')), list);
    }
  }
  function impactSummary(rows) {
    return delivery('impact.summary', {total:rows.length, paused:rows.filter(r => r.status === 'paused').length,
      dns:rows.filter(r => r.status === 'measure').length});
  }
  function validImpact(rows) {
    return Array.isArray(rows) && rows.length <= 32 && rows.every(row => {
      if (!/^[a-f0-9]{8}$/.test(row?.id_suffix) || !/^[A-Z]{2}$/.test(row.country) ||
          !['clash', 'sing-box'].includes(row.format) || !['rules', 'dns'].includes(row.mode) ||
          !Number.isSafeInteger(row.revision) || row.revision < 1) return false;
      if (row.local !== undefined && (row.local !== true || !row.exit_protocols)) return false;
      if (row.exit_protocols !== undefined) {
        if (row.mode !== 'rules') return false;
        protocols(row.exit_protocols, true);
      }
      if (row.status === 'paused') return ['access', 'publisher', 'country', 'profile', 'relaxed',
        'incompatible', 'protocols', 'port_https'].includes(row.reason);
      if (row.reason !== undefined) return false;
      if (row.allowed_ports !== undefined) {
        if (row.mode !== 'rules' || row.status !== 'restrict') return false;
        ports(row.allowed_ports);
      }
      if (row.allowed_protocols !== undefined) {
        if (row.mode !== 'rules' || row.status !== 'restrict') return false;
        protocols(row.allowed_protocols);
      }
      if (row.mode === 'dns') return row.status === 'measure' && ['dot', 'doh'].includes(row.transport);
      return row.status === 'unchanged' || (row.status === 'restrict' && Array.isArray(row.added) &&
        (row.added.length > 0 || row.allowed_ports !== undefined || row.allowed_protocols !== undefined) &&
        row.added.every((n, i) => Number.isInteger(n) && n > 0 && n <= 256 &&
          (!i || n > row.added[i - 1])));
    });
  }
  function fullText(value) {
    const code = node('code');
    for (const part of value.match(/.{1,16}/g)) code.append(part, node('wbr'));
    return code;
  }
  const restrictions = rules => [delivery('rules', {count:rules.count, positions:rules.block.join(', ') || '—'}),
    ports(rules.allowed_ports), rules.allowed_protocols === undefined ? '' :
      protocols(rules.allowed_protocols)].filter(Boolean).join(' ');
  const mode = device => device.grant.dns_revision ? 'dns' : 'rules';
  const deviceLabel = device => [device.device_name, device.grant.id.slice(-8), device.kind,
    device.invitation ? 'HTTPS' : mode(device) === 'dns' ? 'DNS Lab' : delivery('local'),
    uiLabel('deviceRefresh.' + (device.credentials ? 'credentials' : 'pinPublic'))].filter(Boolean).join(' · ');
  function renderSubscriptions() {
    subscriptions.replaceChildren();
    if (!review || review.encoded || !document.getElementById('vpn-preview')) return;
    const {release, group} = review;
    const button = (action, disabled = false) => {
      const item = control('button', action, 'button', 'button light');
      item.textContent = delivery(action);
      item.disabled = busy || disabled;
      item.addEventListener('click', () => subscriptionRequest(action));
      return item;
    };
    subscriptions.append(button('list'));
    if (review.deliveryNotice) subscriptions.append(node('p', 'hint', delivery(review.deliveryNotice)));
    if (!busy && review.approvedRules?.length) {
      subscriptions.append(window.pwbRegionalReceipts(review, review.approvedRules));
    }
    if (!busy && review.following?.length) {
      subscriptions.append(window.pwbRegionalAdvance(review, deviceLabel, fullText, restrictions, ports, protocols));
    }
    if (!group) return;
    const fieldset = node('fieldset', '', node('legend', '', delivery('review')), node('p', 'hint', delivery('scope')));
    const choose = button('review', !group.selected.size);
    const details = node('div');
    for (const device of group.devices) {
      const input = node('input');
      const id = device.grant.id;
      Object.assign(input, {type:'checkbox', autocomplete:'off', checked:group.selected.has(id), disabled:busy});
      input.addEventListener('change', () => {
        if (input.checked) group.selected.add(id);
        else group.selected.delete(id);
        group.plan = null;
        choose.disabled = !group.selected.size;
        details.replaceChildren();
      });
      fieldset.append(node('label', 'check-label', input, node('span', '', deviceLabel(device))));
    }
    if (group.plan) {
      for (const row of group.plan.devices) {
        const name = deviceLabel(group.devices.find(d => d.grant.id === row.id));
        details.append(node('strong', '', name));
        if (row.mode === 'rules') {
          if (row.exit_protocols) details.append(node('p', 'hint', protocols(row.exit_protocols, true)));
          details.append(node('p', '', restrictions(row.rules)));
          if (row.reason) details.append(node('p', 'text-muted-warn', delivery('impact.' + row.reason)));
        } else details.append(node('p', '', [row.profile, row.transport.toUpperCase(), row.client_version].filter(Boolean).join(' · ')),
          node('p', 'hint', uiLabel('dnsGateway.ca'), ' ', fullText(row.ca_sha256)),
          node('p', 'hint', uiLabel('dnsGateway.pin'), ' ', fullText(row.binding_sha256)));
      }
      if (group.plan.preview_sha256) {
        if (group.plan.devices.some(row => row.local)) details.append(node('p', 'hint', delivery('localRecovery')));
        details.append(button('follow'));
      }
    }
    fieldset.append(choose, details);
    subscriptions.append(fieldset);
  }
  async function subscriptionRequest(step) {
    if (busy || !review || review.encoded) return;
    const {release, group, before} = review;
    const matches = () => same(before, read()) && !file.files.length && review.key === key.value.trim() &&
      release.country === country.value.trim().toUpperCase();
    if (!matches()) return invalidate('changed');
    const ids = group ? [...group.selected] : [];
    let payload = {action:'status'};
    if (step !== 'list') {
      if (!ids.length) return;
      payload = {action:'subscription-region-' + step, country:release.country, public_key:review.key,
        revision:release.revision, digest:release.digest, delivery_revision:group.delivery, ids};
      if (step === 'follow') {
        if (!group.plan?.preview_sha256 || !window.confirm([delivery('confirm', release), delivery('scope'),
          ...(group.plan.devices.some(row => row.local) ? [delivery('localRecovery')] : []),
          ...new Set(group.plan.devices.filter(d => d.mode === 'rules').map(d => restrictions(d.rules))),
          ...ids.map(id => deviceLabel(group.devices.find(d => d.grant.id === id))), release.digest].join('\n'))) return;
        payload.confirm = true;
        payload.preview_sha256 = group.plan.preview_sha256;
      }
    }
    const ticket = ++sequence;
    busy = true;
    review.deliveryNotice = null;
    if (step === 'list') review.group = review.following = review.approvedRules = null;
    else group.plan = null;
    render();
    try {
      const result = await api('/api/personal/vpn-preview', payload, {timeoutMs:30000});
      if (ticket !== sequence) return;
      if (!matches()) return invalidate('changed');
      if (step === 'list') {
        review.delivery = result.delivery.revision;
        review.following = result.devices.served.filter(d => d.grant.region_updates &&
          (d.grant.region_country === release.country || !release.countries.includes(d.grant.region_country)));
        const devices = result.devices.served.filter(d => !d.grant.region_updates && !d.grant.country_routed &&
          ['sing-box', 'clash'].includes(d.kind) && (d.invitation ?
            d.invitation === 'claimed' && d.grant.destination_restricted && release.subscription_rules &&
              !d.profile_refresh?.pinned && !d.handoff?.files?.startup?.full && !d.handoff?.files?.page_startup?.full :
            mode(d) === 'dns' ? release.dns_lab && d.grant.dns_revision === release.revision :
              d.grant.destination_restricted && release.subscription_rules?.allowed_protocols !== undefined));
        if (devices.length) review.group = {devices, selected:new Set(), delivery:result.delivery.revision};
        else if (!review.following.length) review.deliveryNotice = 'unavailable';
      } else if (result.country !== release.country || result.revision !== release.revision) {
        return invalidate('changed');
      } else if (step === 'review') {
        const paused = result.devices.some(row => row.status === 'paused');
        if (result.digest !== release.digest || result.publisher_sha256 !== release.publisher ||
            !same(ids, result.devices.map(d => d.id)) || (paused ?
              result.can_follow !== false || result.preview_sha256 !== undefined :
              !/^[0-9a-f]{64}$/.test(result.preview_sha256)) ||
            !result.devices.every(row => group.devices.some(d => row.id === d.grant.id && row.format === d.kind &&
              row.credentials === d.credentials && row.mode === mode(d) &&
              (row.mode !== 'rules' || (row.local === true) === !d.invitation)))) return invalidate('changed');
        group.plan = result;
      } else {
        if (!same(ids, result.ids)) return invalidate('changed');
        review.approvedRules = ids.map(id => group.devices.find(d => d.grant.id === id)).filter(d => mode(d) === 'rules');
        review.group = review.following = null;
        review.deliveryNotice = 'done';
      }
    } catch {
      if (ticket === sequence) {
        review.group = null;
        review.deliveryNotice = 'unavailable';
      }
    } finally {
      if (ticket === sequence) {
        busy = false;
        render();
      }
    }
  }
  function renderMirrors() {
    mirrorPanel.replaceChildren();
    if (!review?.release.asset_mirrors) return;
    const {release, comparison, encoded, mirrorNotice} = review;
    const list = values => node('ol', '', ...values.map(value => node('li', '', fullText(value))));
    mirrorPanel.append(node('h3', '', mirrors('title')), node('p', 'hint', mirrors(encoded ? 'install' : 'hint')));
    if (comparison) {
      mirrorPanel.append(node('p', '', mirrors('version', comparison.plan)),
        node('p', 'hint', mirrors('publisher'), ' ', fullText(comparison.asset_publisher_sha256)),
        node('p', 'hint', 'catalog.json · SHA-256 ', fullText(comparison.plan.catalog_sha256)),
        node('p', 'hint', 'asset-mirrors.json · SHA-256 ', fullText(comparison.previous_sha256)),
        node('strong', '', mirrors('current')), list(comparison.previous_mirrors));
    }
    mirrorPanel.append(node('strong', '', mirrors('proposed')), list(release.asset_mirrors));
    if (encoded) return;
    compare.textContent = mirrors('preview');
    replace.textContent = mirrors('apply');
    compare.disabled = replace.disabled = busy;
    replace.hidden = !comparison?.changed;
    mirrorPanel.append(node('div', 'button-row', compare, replace));
    if (mirrorNotice) mirrorPanel.append(node('p', 'hint', mirrors(mirrorNotice)));
  }
  function render() {
    title.textContent = label('title');
    hint.textContent = local('trust');
    countryLabel.textContent = label('country');
    keyLabel.textContent = label('key');
    fileLabel.textContent = local('file');
    clear.textContent = local('clear');
    clear.hidden = !file.files.length;
    show.textContent = file.files.length ? local('preview') : label('show');
    install.textContent = local('install');
    apply.textContent = label('apply');
    undo.textContent = label('undo');
    file.disabled = country.disabled = key.disabled = clear.disabled = install.disabled =
      show.disabled = apply.disabled = undo.disabled = busy;
    install.hidden = !review?.encoded;
    apply.hidden = !review || !!review.encoded;
    undo.hidden = !previous;
    message.textContent = busy ? uiLabel('personal.working') :
      notice.includes('.') ? uiLabel(notice) : notice ? label(notice) : '';
    preview.replaceChildren();
    renderMirrors();
    renderSubscriptions();
    if (!review) return;
    const {release, before} = review;
    const expires = new Date(release.expires_at * 1000).toLocaleString(lang);
    const heading = label('release', {country:release.country, revision:release.revision, expires});
    const body = node('tbody');
    fields.forEach((field, i) => {
      body.append(node('tr', '', node('th', '', settingsImportField(field)),
        node('td', '', display(field, before[i])), node('td', '', display(field, release.options[field]))));
    });
    const header = node('tr', '', node('th'), node('th', '', label('current')), node('th', '', label('proposed')));
    // Signed messages are still text. Never interpret markup or follow a link.
    preview.append(node('h3', '', heading),
      node('p', 'hint', local('publisher'), ' ', node('code', '', release.publisher.match(/.{1,8}/g).join(' '))),
      node('p', 'hint', local('digest'), ' ', node('code', '', release.digest.match(/.{1,8}/g).join(' '))),
      node('p', 'hint', local('countries'), ' ', release.countries.join(', ')));
    if (review.encoded) changes(release);
    preview.append(node('p', 'text-muted-warn', release.warning[language()]),
      node('div', 'table-wrap', node('table', '', node('thead', '', header), body)));
    if (release.dns_lab) preview.append(node('p', 'hint', 'DNS Lab · ', release.dns_lab.profile,
      ' · ', release.dns_lab.transport.toUpperCase()));
    if (release.subscription_rules) preview.append(node('p', 'hint', restrictions(release.subscription_rules)));
  }

  async function mirrorRequest(applying) {
    if (busy || !review?.release.asset_mirrors || review.encoded) return;
    const {release, comparison, before} = review;
    const matches = () => same(before, read()) && !file.files.length && review.key === key.value.trim() &&
      release.country === country.value.trim().toUpperCase();
    if (!matches()) return invalidate('changed');
    const payload = {action:applying ? 'apply_mirrors' : 'preview_mirrors', country:release.country,
      public_key:review.key, language:language(), revision:release.revision, digest:release.digest};
    if (applying) {
      if (!comparison?.changed) return;
      const prompt = [mirrors('confirm', release), mirrors('version', comparison.plan),
        'catalog.json · SHA-256 ' + comparison.plan.catalog_sha256, mirrors('current'),
        ...comparison.previous_mirrors, mirrors('proposed'), ...comparison.plan.mirrors];
      if (!window.confirm(prompt.join('\n'))) return;
      payload.confirm = true;
      payload.preview_sha256 = comparison.preview_sha256;
    }
    const ticket = ++sequence;
    busy = true;
    review.comparison = review.mirrorNotice = null;
    render();
    try {
      const result = await api('/api/region-options', payload);
      if (ticket !== sequence) return;
      if (!matches() || payload.language !== language() || result.country !== release.country ||
          result.revision !== release.revision || result.release_sha256 !== release.digest ||
          result.publisher_sha256 !== release.publisher || result.expires_at !== release.expires_at ||
          result.warning !== release.warning[payload.language]) return invalidate('changed');
      if (applying) {
        if (result.status !== 'applied' || result.previous_sha256 !== comparison.previous_sha256 ||
            result.asset_publisher_sha256 !== comparison.asset_publisher_sha256 ||
            result.plan.version !== comparison.plan.version || result.plan.catalog_sha256 !== comparison.plan.catalog_sha256 ||
            !same(result.plan.mirrors, comparison.plan.mirrors)) return invalidate('changed');
        review.mirrorNotice = result.storage_warning ? 'durability' : 'saved';
        return;
      }
      const hash = value => typeof value === 'string' && /^[0-9a-f]{64}$/.test(value);
      const prior = result.previous_mirrors, proposed = result.plan?.mirrors;
      if (result.status !== 'preview' || ![result.preview_sha256, result.previous_sha256,
          result.asset_publisher_sha256, result.plan?.catalog_sha256].every(hash) ||
          !Number.isSafeInteger(result.plan.version) || result.plan.version < 1 ||
          !Array.isArray(prior) || prior.length < 1 || prior.length > 3 ||
          !prior.every(value => typeof value === 'string' && /^[!-~]{1,512}$/.test(value)) ||
          !Array.isArray(proposed) || !same(proposed, release.asset_mirrors) ||
          result.changed !== !same(prior, proposed)) return invalidate('changed');
      review.comparison = result;
      if (!result.changed) review.mirrorNotice = 'unchanged';
    } catch (error) {
      if (ticket !== sequence) return;
      if (['revision_changed', 'release_digest_mismatch', 'invalid_signature', 'not_installed',
          'invalid_store', 'expired', 'not_yet_valid'].includes(error?.code)) return invalidate('changed');
      review.mirrorNotice = ['plan_changed', 'changed_file'].includes(error?.code) ? 'stale' : 'unavailable';
    } finally {
      if (ticket === sequence) {
        busy = false;
        render();
      }
    }
  }

  function invalidate(reason = '') {
    ++sequence;
    busy = false;
    review = null;
    notice = reason;
    render();
  }
  function write(values) {
    // Update all five controls before notifying the existing form listeners.
    writing = true;
    try {
      inputs.forEach((input, i) => { input.value = values[i]; });
      for (const input of inputs) {
        input.dispatchEvent(new Event('input', {bubbles:true}));
        input.dispatchEvent(new Event('change', {bubbles:true}));
      }
    } finally {
      writing = false;
    }
  }
  async function submit(action) {
    if (busy) return;
    const selected = country.value.trim().toUpperCase();
    const publicKey = key.value.trim();
    if (!/^[A-Z]{2}$/.test(selected) || (publicKey && !/^[a-fA-F0-9]{64}$/.test(publicKey))) return invalidate('invalid');
    const payload = {action, country:selected, public_key:publicKey};
    const before = read();
    const installing = action === 'install';
    const approved = action === 'apply' || installing ? review : null;
    if (action === 'apply' || installing) {
      if (!approved || !same(before, approved.before) || approved.release.country !== selected ||
          approved.key !== publicKey || installing !== !!approved.encoded) return invalidate('changed');
      if (installing) {
        const {release} = approved;
        const prompt = [local('confirm', release)];
        if (release.subscription_impact.length) prompt.push(impactSummary(release.subscription_impact));
        for (const [code, change] of Object.entries(release.changes)) {
          const difference = changedLimits(change);
          if (difference) prompt.push(code + ' · ' + difference);
        }
        prompt.push('SHA-256 ' + release.digest);
        if (!window.confirm(prompt.join('\n'))) return;
        payload.preview_sha256 = approved.release.preview_sha256;
      } else {
        if (!window.confirm(label('confirm', approved.release))) return;
      }
      payload.revision = approved.release.revision;
      payload.digest = approved.release.digest;
      payload.confirm = true;
    }
    const ticket = ++sequence;
    busy = true;
    notice = '';
    if (!approved) review = null;
    render();
    try {
      if (action === 'preview' || installing) {
        const source = file.files[0];
        if (!source || !source.size || source.size > 262144) return invalidate('presetLocal.size');
        const bytes = new Uint8Array(await source.arrayBuffer());
        if (ticket !== sequence) return;
        let binary = '';
        for (let i = 0; i < bytes.length; i += 8192) {
          binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
        }
        payload.package = btoa(binary);
        if (installing && payload.package !== approved.encoded) return invalidate('changed');
      }
      const release = await api('/api/region-options', payload);
      if (ticket !== sequence) return;
      if (!same(before, read()) || selected !== country.value.trim().toUpperCase() ||
          publicKey !== key.value.trim()) return invalidate('changed');
      const options = release?.options;
      const roots = release?.asset_mirrors;
      if (!options || release.country !== selected || !Number.isSafeInteger(release.revision) ||
          (roots !== undefined && (!Array.isArray(roots) || roots.length < 1 || roots.length > 3 ||
            !roots.every(value => typeof value === 'string' && /^(gcs|s3):[a-z0-9-]{3,63}$/.test(value)))) ||
          !/^[0-9a-f]{64}$/.test(release.publisher) || !/^[0-9a-f]{64}$/.test(release.digest) ||
          !Array.isArray(release.countries) || !release.countries.includes(selected) ||
          (action === 'preview' && (!/^[0-9a-f]{64}$/.test(release.preview_sha256) ||
            !validImpact(release.subscription_impact))) ||
          release.revision < 1 || !Number.isSafeInteger(release.expires_at) ||
          typeof release.warning?.en !== 'string' || typeof release.warning?.ru !== 'string' ||
          !fields.slice(0, 4).every(field => Number.isSafeInteger(options[field])) ||
          ![...inputs[4].options].some(option => option.value === options.request_profile)) {
        return invalidate('invalid');
      }
      if (action === 'show' || installing) {
        available.replaceChildren(...release.countries.map(code => new Option(code, code)));
      }
      if (!approved) {
        review = {release, before, key:publicKey, encoded:payload.package};
        return;
      }
      const shown = approved.release;
      if (release.digest !== shown.digest || release.publisher !== shown.publisher ||
          release.revision !== shown.revision || release.expires_at !== shown.expires_at ||
          release.warning.en !== shown.warning.en || release.warning.ru !== shown.warning.ru ||
          fields.some(field => options[field] !== shown.options[field])) return invalidate('changed');
      if (installing) {
        if (release.status !== 'installed') return invalidate('changed');
        file.value = '';
        review = {release, before, key:publicKey};
        notice = release.storage_warning ? 'presetLocal.durability' : 'presetLocal.installed';
        return;
      }
      const applied = fields.map(field => String(options[field]));
      write(applied);
      previous = {before, applied};
      review = null;
      key.value = '';
      notice = 'applied';
    } catch (error) {
      if (ticket !== sequence) return;
      review = null;
      notice = error?.code === 'revision_not_newer' ? 'presetLocal.older' :
        error?.code === 'country_unavailable' ? 'presetLocal.country' :
        ['publisher_required', 'invalid_publisher'].includes(error?.code) ? 'presetLocal.keyError' :
        error?.code === 'plan_changed' ? 'regionDelivery.impact.stale' :
        ['revision_changed', 'release_digest_mismatch'].includes(error?.code) ? 'changed' :
        ['expired', 'not_yet_valid'].includes(error?.code) ? 'presetLocal.validity' :
        ['unsafe_storage', 'storage_error', 'invalid_store'].includes(error?.code) ? 'presetLocal.storage' :
        error?.code === 'not_installed' ? 'missing' : 'invalid';
    } finally {
      if (ticket === sequence) {
        busy = false;
        render();
      }
    }
  }
  file.addEventListener('change', () => invalidate());
  clear.addEventListener('click', () => { file.value = ''; invalidate(); });
  show.addEventListener('click', () => submit(file.files.length ? 'preview' : 'show'));
  install.addEventListener('click', () => submit('install'));
  compare.addEventListener('click', () => mirrorRequest(false));
  replace.addEventListener('click', () => mirrorRequest(true));
  apply.addEventListener('click', () => submit('apply'));
  undo.addEventListener('click', () => {
    if (busy || !previous) return;
    const {before, applied} = previous;
    previous = null;
    if (!same(read(), applied)) return invalidate('changed');
    write(before);
    invalidate('undone');
  });
  country.addEventListener('input', () => invalidate());
  key.addEventListener('input', () => { available.replaceChildren(); invalidate(); });
  for (const input of inputs) {
    const edited = () => {
      if (writing || (!review && !busy && !previous)) return;
      if (previous && !same(read(), previous.applied)) previous = null;
      invalidate('changed');
    };
    input.addEventListener('input', edited);
    input.addEventListener('change', edited);
  }
  function closePreview() {
    available.replaceChildren();
    file.value = '';
    key.value = '';
    invalidate();
  }
  panel.addEventListener('toggle', () => { if (!panel.open) closePreview(); });
  document.addEventListener('pwb:language', () => {
    if (review?.comparison) review.comparison = review.mirrorNotice = null;
    render();
  });
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'scan') closePreview(); });
  window.addEventListener('pagehide', closePreview);
  render();
})();
