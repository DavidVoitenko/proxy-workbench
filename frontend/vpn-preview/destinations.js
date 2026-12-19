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
