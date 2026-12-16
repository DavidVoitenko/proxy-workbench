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

    function live(view) {
      return view === epoch && root.isConnected && panel.open;
    }
    function reset(message='') {
      ++epoch;
      pending = false;
      clearTimeout(timer);
      rtc?.clear();
      if (session) post({action:'reset', ticket:session.ticket}).catch(() => {});
      session = rtc = report = null;
      phase = 'before';
      title.textContent = text('title');
      status.textContent = message;
      output.replaceChildren();
      origin = input('text');
      origin.maxLength = 224;
      policy = input('file');
      evidence = input('file');
      consent = input('checkbox');
      review = button('review', prepare);
      record = button('before', capture);
      download = button('export', save);
      for (const field of [origin, policy, consent]) field.addEventListener('change', update);
      origin.addEventListener('input', update);
      body.replaceChildren(hint(text('hint')), hint(text('privacy')),
        node('label', '', node('span', '', text('origin')), origin),
        node('label', '', node('span', '', text('policy')), policy),
        node('div', 'button-row', review),
        node('label', '', node('span', '', text('external')), evidence), hint(text('externalHint')),
        node('label', 'check-label', consent, node('span', '', text('consent'))),
        node('div', 'button-row', record, button('reset', () => reset()), download));
      update();
    }

    function update() {
      policy.disabled = origin.disabled = pending || !!session || !!report;
      review.disabled = origin.disabled || !origin.value || !policy.files.length;
      consent.disabled = evidence.disabled = !session || pending;
      record.disabled = consent.disabled || !consent.checked;
      record.textContent = text(phase);
      download.hidden = !report;
    }
    async function prepare() {
      if (pending || session || report || !panel.open) return;
      const view = epoch, selected = origin.value;
      pending = true;
      update();
      try {
        const raw = await read(policy.files[0]);
        if (!live(view)) return;
        const reply = await post({action:'review', origin:selected, policy:raw});
        if (!live(view)) {
          if (reply.ok) post({action:'reset', ticket:reply.ticket}).catch(() => {});
          return;
        }
        if (!reply.ok) throw reply;
        session = {ticket:reply.ticket, origin:selected, until:reply.until};
        rtc = window.pwbRtcPair();
        const until = new Date(reply.until * 1000);
        status.textContent = text('ready') + ' ' + text('until') + ' · ' +
          until.toLocaleString(document.documentElement.lang);
        timer = setTimeout(() => reset(text('expired')), Math.max(0, until.getTime() - Date.now()));
      } catch (error) {
        if (live(view)) reset(text(error?.code === 'expired' ? 'expired' : 'invalid'));
      } finally {
        if (live(view)) {
          pending = false;
          update();
        }
      }
    }

    function showTabReading(sample) {
      const counts = ['ipv4','ipv6'].map(family => 'IPv' + family.slice(-1) + ' · ' + sample[family]);
      if (sample.state !== 'visible') counts.push(text('missing'));
      output.append(hint(counts.join(' · ')));
    }
    function showReport() {
      status.textContent = verdict(report.verdict);
      output.replaceChildren();
      for (const [channel, caption] of [['ipv4','IPv4'], ['ipv6','IPv6'], ['dns','DNS'], ['webrtc',text('remote')]]) {
        const result = report.checks[channel];
        output.append(node('h3', '', caption), hint(verdict(result.verdict)),
          hint(text('counts') + ' · ' + result.before_count + ' → ' + result.after_count));
        if (result.outside_count > 0) output.append(hint(text('outside') + ' · ' + result.outside_count));
      }
      output.append(node('h3', '', text('browser')));
      const local = report.tab_webrtc;
      showTabReading(local.before);
      showTabReading(local.after);
      for (const key of ['ipv4','ipv6']) {
        output.append(hint('IPv' + key.slice(-1) + ' · ' + uiLabel('vpn.' + local.after.comparison[key])));
      }
    }

    async function capture() {
      if (pending || !session || !consent.checked || !panel.open || document.hidden) return;
      if (!window.confirm(text('confirm') + '\n' + session.origin)) return;
      if (Date.now() >= session.until * 1000) return reset(text('expired'));
      const view = epoch;
      pending = true;
      consent.checked = false;
      status.textContent = text('busy');
      update();
      try {
        const external = evidence.files.length ? await read(evidence.files[0]) : null;
        if (!live(view)) return;
        evidence.value = '';
        const tab = await rtc.capture(phase);
        if (!live(view) || !tab) return;
        const reply = await post({action:phase, ticket:session.ticket, confirm:true, tab, external});
        if (!live(view)) return;
        if (!reply.ok) throw reply;
        if (phase === 'before') {
          phase = 'after';
          output.replaceChildren();
          for (const [channel, caption] of [['ipv4','IPv4'], ['ipv6','IPv6'], ['dns','DNS'], ['webrtc',text('remote')]]) {
            if (!reply.measured.includes(channel)) output.append(hint(caption + ' · ' + text('missing')));
          }
          output.append(node('h3', '', text('browser')));
          showTabReading(reply.tab);
          status.textContent = text('switch') + ' ' + text('until') + ' · ' +
            new Date(session.until * 1000).toLocaleString(document.documentElement.lang);
        } else {
          clearTimeout(timer);
          session = null;
          rtc.clear();
          rtc = null;
          origin.value = policy.value = '';
          report = reply.report;
          showReport();
        }
      } catch (error) {
        const reason = error?.code === 'expired' ? 'expired' :
          error?.code === 'invalid' || error instanceof RangeError ? 'invalid' : 'failed';
        if (live(view)) reset(text(reason));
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
    panel.addEventListener('toggle', () => { if (!panel.open) reset(); });
    const close = () => { panel.open = false; reset(); };
    for (const name of ['pwb:language','pwb:tab','pwb:vault-change']) document.addEventListener(name, close);
    window.addEventListener('pagehide', close);
    reset();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount, {once:true});
  else mount();
})();
