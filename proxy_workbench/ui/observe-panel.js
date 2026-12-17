(() => {
  'use strict';
  const text = key => uiLabel('observeDesk.' + key);
  const post = data => api('/api/observe-panel', data, {timeoutMs:90000});
  const verdict = value => text(value === 'leak_signal' ? 'signal' :
    value === 'no_leak_observed' ? 'clean' : 'incomplete');
  function node(tag, name, ...children) {
    const element = document.createElement(tag);
    if (name) element.className = name;
    element.append(...children);
    return element;
  }
  const hint = value => node('p', 'hint', value);
  function input(type) {
    const field = node('input');
    field.type = type;
    field.autocomplete = 'off';
    field.spellcheck = false;
    if (type === 'file') field.accept = '.json,application/json';
    return field;
  }
  function button(key, action) {
    const element = node('button', 'button light', text(key));
    element.type = 'button';
    element.addEventListener('click', event => { if (event.isTrusted) action(); });
    return element;
  }
  async function read(file) {
    if (!file || !file.size || file.size > 65536) throw new RangeError();
    return new TextDecoder('utf-8', {fatal:true, ignoreBOM:true}).decode(await file.arrayBuffer());
  }

  function mount() {
    const anchor = document.getElementById('vpn-preview') || document.getElementById('personal-providers');
    if (!anchor || document.getElementById('observe-panel')) return;
    const root = node('section', 'card');
    root.id = 'observe-panel';
    anchor.after(root);
    const panel = node('details', 'advanced-accordion');
    const title = node('summary');
    const body = node('div');
    const status = hint('');
    status.setAttribute('role', 'status');
    const output = node('div');
    panel.append(title, body, status, output);
    root.append(panel);
    let epoch = 0, pending = false, session, rtc, timer, report;
    let origin, policy, evidence, consent, review, record, download;
    let phase = 'before';
    let reveal, hideTimer;
    const addresses = node('div');
    function hideAddresses() {
      clearTimeout(hideTimer);
      addresses.replaceChildren();
    }
    function showAddresses(value) {
      hideAddresses();
      if (!value || !reveal.checked || document.hidden) return;
      addresses.append(node('h3', '', text('addressesTitle')), button('hideAddresses', hideAddresses));
      for (const phase of ['before', 'after']) {
        addresses.append(node('strong', '', uiLabel('evidence.' + phase)));
        for (const [channel, label] of [['ipv4', 'IPv4'], ['ipv6', 'IPv6'], ['dns', 'DNS'], ['webrtc', text('remote')]]) {
          const values = value[phase][channel];
          addresses.append(hint(label + ' · ' + (values.length ? values.join(', ') : text('missing'))));
        }
      }
      hideTimer = setTimeout(hideAddresses, 60000);
    }
    const host = document.getElementById('host-vpn');
    const select = host?.dataset.hostVpnPlatform === 'win32' ? null : host?.querySelector('select');
    const home = node('span');
    home.hidden = true;
    let mode, instructions, independent, disclosure, delayed;
    const canPick = typeof window.showOpenFilePicker === 'function';
    let picker, fileHandle;
    async function chooseEvidence() {
      if (!mode.checked || pending || session || report || !panel.open) return;
      consent.checked = false;
      if (fileHandle) {
        fileHandle = null;
        return update();
      }
      const view = epoch;
      pending = true;
      update();
      try {
        const [handle] = await window.showOpenFilePicker({
          multiple:false, types:[{accept:{'application/json':['.json']}}], excludeAcceptAllOption:true
        });
        if (live(view) && mode.checked && !document.hidden) fileHandle = handle;
      } catch {
        // Cancellation grants no access. Keep the original local-only mode.
      } finally {
        if (live(view)) {
          pending = false;
          update();
        }
      }
    }

    async function takeEvidence(handle) {
      try {
        const raw = await read(await handle.getFile());
        // Reject unrelated contents locally. The server verifies the original
        // bytes, including duplicate keys, phase, time, identity and addresses.
        const doc = JSON.parse(raw);
        const ips = doc.channels?.webrtc;
        if (doc.phase === phase && doc.version === 1 && Object.keys(doc).length === 7 &&
            Object.keys(doc.channels || {}).length === 1 && Array.isArray(ips) &&
            ips.length && ips.length <= 64 &&
            ips.every(ip => typeof ip === 'string' && /^[a-f0-9:.]{1,45}$/i.test(ip))) return raw;
      } catch { /* Missing permission or a concurrent write leaves this phase unknown. */ }
      return null;
    }
    const selectedUuid = () => mode.checked && select?.dataset.inactiveUuid || '';

    // Keep both the connection confirmation and the cancel button in this
    // tab. Navigating away still revokes the outstanding measurement.
    function restoreHost() {
      if (!home.isConnected) return;
      host.inert = false;
      home.replaceWith(host);
    }
    function chooseMode() {
      if (mode.checked) {
        host.before(home);
        instructions.after(host);
        evidence.value = '';
      } else {
        fileHandle = null;
        restoreHost();
      }
      consent.checked = false;
      update();
    }

    function live(view) {
      return view === epoch && root.isConnected && panel.open;
    }
    function reset(message='') {
      ++epoch;
      pending = false;
      clearTimeout(timer);
      clearTimeout(delayed);
      hideAddresses();
      delayed = null;
      restoreHost();
      rtc?.clear();
      if (session) post({action:'reset', ticket:session.ticket}).catch(() => {});
      session = rtc = report = fileHandle = null;
      phase = 'before';
      title.textContent = text('title');
      status.textContent = message;
      output.replaceChildren();
      origin = input('text');
      origin.maxLength = 224;
      policy = input('file');
      evidence = input('file');
      consent = input('checkbox');
      mode = input('checkbox');
      reveal = input('checkbox');
      mode.addEventListener('change', chooseMode);
      instructions = hint(text(canPick ? 'pairEvidenceHint' : 'pairHint'));
      picker = button('pairEvidence', chooseEvidence);
      disclosure = node('span');
      independent = node('div', '',
        node('label', '', node('span', '', text('external')), evidence), hint(text('externalHint')));
      review = button('review', prepare);
      record = button('before', capture);
      download = button('export', save);
      for (const field of [origin, policy, consent]) field.addEventListener('change', update);
      origin.addEventListener('input', update);
      body.replaceChildren(hint(text('hint')), hint(text('privacy')),
        node('label', '', node('span', '', text('origin')), origin),
        node('label', '', node('span', '', text('policy')), policy),
        ...(select ? [node('label', 'check-label', mode, node('span', '', text('pairMode')))] : []),
        instructions, node('div', 'button-row', picker, review), independent,
        node('label', 'check-label', consent, disclosure),
        node('label', 'check-label', reveal, node('span', '', text('reveal'))),
        hint(text('revealHint')), addresses,
        node('div', 'button-row', record, button('reset', () => reset()), download));
      update();
    }

    function update() {
      const paired = mode.checked;
      reveal.disabled = mode.disabled = policy.disabled = origin.disabled = pending || !!session || !!report;
      instructions.hidden = !paired || !!report;
      independent.hidden = paired;
      picker.hidden = !canPick || !paired || !!report;
      picker.disabled = origin.disabled;
      picker.textContent = text(fileHandle ? 'pairEvidenceClear' : 'pairEvidence');
      disclosure.textContent = text(paired ? 'pairConsent' : 'consent') +
        (fileHandle ? ' ' + text('pairEvidenceConsent') : '');
      if (home.isConnected) host.inert = pending || (!!session && phase === 'before') || !!delayed;
      review.disabled = origin.disabled || !origin.value || !policy.files.length || (paired && !selectedUuid());
      evidence.disabled = !session || pending || paired;
      consent.disabled = !session || pending || (paired && phase === 'after');
      record.disabled = consent.disabled || !consent.checked;
      record.textContent = text(paired ? 'pairStart' : phase);
      download.hidden = !report;
    }
    async function prepare() {
      if (pending || session || report || !panel.open) return;
      const view = epoch, selected = origin.value, uuid = selectedUuid();
      if (mode.checked && (!uuid || document.hidden)) return;
      pending = true;
      update();
      try {
        const raw = await read(policy.files[0]);
        if (!live(view)) return;
        const request = uuid ? {action:'pair-review', uuid, origin:selected, policy:raw}
          : {action:'review', origin:selected, policy:raw};
        if (reveal.checked) request.display_addresses = true;
        if (uuid && fileHandle) request.external_file = true;
        const reply = await post(request);
        if (!live(view)) {
          if (reply.ok) post({action:'reset', ticket:reply.ticket}).catch(() => {});
          return;
        }
        if (!reply.ok) throw reply;
        session = {ticket:reply.ticket, origin:selected, until:reply.until, uuid};
        if (uuid && uuid !== selectedUuid()) return reset(text('pairStopped'));
        rtc = window.pwbRtcPair();
        const until = new Date(reply.until * 1000);
        status.textContent = text('ready') + ' ' + text('until') + ' · ' +
          until.toLocaleString(document.documentElement.lang);
        timer = setTimeout(() => reset(text('expired')), Math.max(0, until.getTime() - Date.now()));
      } catch (error) {
        if (live(view)) reset(text(uuid && error?.code !== 'invalid' ? 'pairStopped' :
          error?.code === 'expired' ? 'expired' : 'invalid'));
      } finally {
        if (live(view)) {
          pending = false;
          update();
        }
      }
    }

    function showTabReading(sample, phase) {
      const counts = ['ipv4','ipv6'].map(family => 'IPv' + family.slice(-1) + ' · ' + sample[family]);
      if (sample.state !== 'visible') counts.push(text('missing'));
      output.append(hint([uiLabel('evidence.' + phase), ...counts].join(' · ')));
    }
    function showReport() {
      status.textContent = verdict(report.verdict);
      const local = report.tab_webrtc;
      output.replaceChildren(hint(text(local.status || 'inconclusive')));
      for (const [channel, caption] of [['ipv4','IPv4'], ['ipv6','IPv6'], ['dns','DNS'], ['webrtc',text('remote')]]) {
        const result = report.checks[channel];
        const counts = ['before', 'after'].map(key =>
          result[key + '_state'] === 'unknown' ? text('missing') : result[key + '_count']);
        output.append(node('h3', '', caption), hint(verdict(result.verdict)),
          hint(text('counts') + ' · ' + counts.join(' → ')));
        if (result.outside_count > 0) output.append(hint(text('outside') + ' · ' + result.outside_count));
      }
      output.append(node('h3', '', text('browser')));
      showTabReading(local.before, 'before');
      showTabReading(local.after, 'after');
      for (const key of ['ipv4','ipv6']) {
        const line = ['IPv' + key.slice(-1), uiLabel('vpn.' + local.after.comparison[key])];
        const matches = local.after.baseline_matches?.[key];
        if (Number.isInteger(matches)) line.push(text('matches'), matches);
        output.append(hint(line.join(' · ')));
      }
    }

    async function capture(automatic=false) {
      if (pending || !session || !panel.open || document.hidden) return;
      const uuid = session.uuid;
      if (automatic) {
        if (!uuid || phase !== 'after' || !delayed) return;
      } else {
        if (!consent.checked || (uuid && (phase !== 'before' || uuid !== selectedUuid()))) return;
        const prompt = uuid ? [text('pairConfirm'), session.origin, uuid,
          new Date(session.until * 1000).toLocaleString(document.documentElement.lang)] :
          [text('confirm'), session.origin];
        if (fileHandle) prompt.push(text('pairEvidenceConsent'));
        if (!window.confirm(prompt.join('\n'))) return;
      }
      if (Date.now() >= session.until * 1000) return reset(text('expired'));
      const view = epoch;
      pending = true;
      consent.checked = false;
      status.textContent = text('busy');
      update();
      try {
        let external = evidence.files.length ? await read(evidence.files[0]) : null;
        if (!live(view)) return;
        evidence.value = '';
        if (automatic) {
          const ready = await post({action:'pair-ready', ticket:session.ticket});
          if (!live(view)) return;
          if (!ready.ok || document.hidden) return stopPair();
          if (fileHandle) {
            // Give the independent writer a whole second after verification.
            await new Promise(resolve => setTimeout(resolve, 1500));
            if (!live(view) || document.hidden) return;
          }
        }
        const tab = await rtc.capture(phase);
        if (!live(view) || !tab) return;
        if (fileHandle) {
          external = await takeEvidence(fileHandle);
          if (!live(view) || document.hidden) return;
        }
        const data = {action:uuid ? 'pair-' + phase : phase, ticket:session.ticket, tab};
        if (!uuid) Object.assign(data, {confirm:true, external});
        else if (phase === 'before') Object.assign(data, {confirm_pair:true, origin:session.origin, uuid});
        if (uuid && fileHandle) {
          data.external = external;
          if (phase === 'before') data.confirm_external = true;
        }
        const reply = await post(data);
        if (!live(view)) return;
        if (!reply.ok) throw reply;
        if (phase === 'before') {
          phase = 'after';
          output.replaceChildren();
          for (const [channel, caption] of [['ipv4','IPv4'], ['ipv6','IPv6'], ['dns','DNS'], ['webrtc',text('remote')]]) {
            if (!reply.measured.includes(channel)) output.append(hint(caption + ' · ' + text('missing')));
          }
          output.append(node('h3', '', text('browser')));
          showTabReading(reply.tab, 'before');
          status.textContent = text(uuid ? 'pairWait' : 'switch') + ' ' + text('until') + ' · ' +
            new Date(session.until * 1000).toLocaleString(document.documentElement.lang);
        } else {
          clearTimeout(timer);
          restoreHost();
          session = fileHandle = null;
          rtc.clear();
          rtc = null;
          origin.value = policy.value = '';
          report = reply.report;
          showReport();
          showAddresses(reply.display);
        }
      } catch (error) {
        const reason = error?.code === 'expired' ? 'expired' :
          error?.code === 'invalid' || error instanceof RangeError ? 'invalid' : 'failed';
        if (live(view)) reset(text(uuid ? 'pairStopped' : reason));
      } finally {
        if (live(view)) {
          pending = false;
          update();
        }
      }
    }
    async function save() {
      if (!report || pending) return;
      const payload = new Blob([JSON.stringify(report, null, 2) + '\n'], {type:'application/json'});
      try { await saveAsFallback(payload, 'vpn-leak-report.json'); }
      catch { status.textContent = text('failed'); }
    }
    function stopPair() {
      if (mode.checked && !report) reset(text('pairStopped'));
    }
    select?.addEventListener('pwb:host-selection', () => {
      if (!mode.checked || report || delayed) return;
      if (session && !select.disabled && selectedUuid() !== session.uuid) return stopPair();
      update();
    });
    document.addEventListener('pwb:host-vpn-applied', event => {
      if (!session?.uuid || delayed) return;
      const change = event.detail;
      if (!live(epoch) || document.hidden || pending || phase !== 'after' ||
          change?.operation !== 'connect' || change.uuid !== session.uuid ||
          change.state !== 'activated' || change.managed_by_workbench !== true) return stopPair();
      // The second tab timestamp must be strictly later than the baseline.
      delayed = setTimeout(() => capture(true), fileHandle ? 0 : 1100);
      update();
    });
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) return;
      hideAddresses();
      if (reveal.checked && !report) reset();
      else stopPair();
    });
    document.addEventListener('freeze', stopPair);
    window.addEventListener('offline', stopPair);
    document.addEventListener('pwb:state', () => { if (state?.gateway?.lan) stopPair(); });
    panel.addEventListener('toggle', () => { if (!panel.open) reset(); });
    const close = () => { panel.open = false; reset(); };
    for (const name of ['pwb:language','pwb:tab','pwb:vault-change']) document.addEventListener(name, close);
    window.addEventListener('pagehide', close);
    reset();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount, {once:true});
  else mount();
})();
