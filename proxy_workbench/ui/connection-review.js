(() => {
  'use strict';
  const anchor = document.getElementById('gateway-traffic');
  if (!anchor || document.getElementById('connection-review')) return;
  const label = (key, values) => uiLabel('connectionReview.' + key, values);
  const own = (key, values) => uiLabel('ownReview.' + key, values);
  const post = data => api('/api/connection-review', data, {timeoutMs:data.ipv6_consent ? 50000 : 30000});
  function node(tag, name, ...children) {
    const element = document.createElement(tag);
    if (name) element.className = name;
    element.append(...children);
    return element;
  }
  const hint = (...parts) => node('p', 'hint', ...parts);
  const field = (key, control) => node('label', '', node('span', '', label(key)), control);
  function button(key, action, style='light') {
    const control = node('button', 'button ' + style, label(key));
    control.type = 'button';
    control.addEventListener('click', event => { if (event.isTrusted) action(); });
    return control;
  }
  function input(type, limit) {
    const element = node('input');
    element.type = type;
    element.autocomplete = 'off';
    element.spellcheck = false;
    if (limit) element.maxLength = limit;
    if (type === 'file') element.accept = '.json,application/json';
    return element;
  }

  // Local host candidates only. Normalize the literals exactly as the echo
  // parser does, without resolving mDNS names or transmitting candidates.
  function publicHost(value) {
    if (typeof value !== 'string' || value.length > 45) return null;
    if (value.includes(':') && /^[0-9a-f:.]+$/i.test(value)) {
      let ip;
      try { ip = new URL('http://[' + value + ']/').hostname.slice(1, -1); }
      catch { return null; }
      const mapped = /^::ffff:([0-9a-f]+):([0-9a-f]+)$/.exec(ip);
      if (mapped) {
        const [h, l] = mapped.slice(1).map(word => parseInt(word, 16));
        return publicHost([h >> 8, h & 255, l >> 8, l & 255].join('.'));
      }
      const [a, b] = ip.split(':', 2).map(word => parseInt(word || '0', 16));
      return a >= 0x2000 && a <= 0x3fff && a !== 0x2002 &&
        !(a === 0x2001 && (b < 0x200 || b === 0xdb8)) &&
        !(a === 0x3fff && b < 0x1000) ? ip : null;
    }
    if (!/^\d{1,3}(?:\.\d{1,3}){3}$/.test(value)) return null;
    const bytes = value.split('.').map(Number);
    const [a, b, c] = bytes;
    if (bytes.join('.') !== value || bytes.some(byte => byte > 255) ||
        a === 0 || a === 10 || a === 127 || a >= 224 ||
        (a === 100 && b >= 64 && b < 128) || (a === 169 && b === 254) ||
        (a === 172 && b >= 16 && b < 32) ||
        (a === 192 && (b === 168 || (b === 0 && (c === 0 || c === 2)) || (b === 88 && c === 99))) ||
        (a === 198 && (b === 18 || b === 19 || (b === 51 && c === 100))) ||
        (a === 203 && b === 0 && c === 113) || value === '168.63.129.16' || value === '147.75.207.207') return null;
    return value;
  }

  function gather(signal) {
    return new Promise(resolve => {
      let peer, done = false, partial = false;
      const hosts = new Set();
      const timer = setTimeout(fail, 5000);
      function end(result) {
        if (done) return;
        done = true;
        clearTimeout(timer);
        signal.removeEventListener('abort', fail);
        if (peer) {
          peer.onicecandidate = peer.onicecandidateerror = peer.onicegatheringstatechange = null;
          peer.close();
        }
        resolve(result);
      }
      function fail() { end(null); }
      function finish() { end({hosts, partial}); }
      signal.addEventListener('abort', fail, {once:true});
      try {
        peer = new window.RTCPeerConnection({iceServers:[], iceCandidatePoolSize:0});
        peer.onicecandidateerror = fail;
        peer.onicecandidate = event => {
          const candidate = event.candidate;
          if (!candidate) return finish();
          if (candidate.candidate === '') return;
          const ip = candidate.type === 'host' && publicHost(candidate.address);
          if (!ip) partial = true;
          else hosts.add(ip);
          if (hosts.size > 64) fail();
        };
        peer.onicegatheringstatechange = () => {
          if (peer.iceGatheringState === 'complete') finish();
        };
        peer.createDataChannel('local');
        peer.createOffer().then(offer => {
          if (!done) return peer.setLocalDescription(offer);
        }).catch(fail);
      } catch { fail(); }
    });
  }

  async function compare(sample, exit) {
    if (!exit || !sample?.hosts.size || !window.crypto?.subtle) return hint(label('unknown'));
    try {
      const literals = [...sample.hosts];
      const hashes = await Promise.all(literals.map(async ip => {
        const input = new TextEncoder().encode(exit.salt + ':' + ip);
        const hash = await window.crypto.subtle.digest('SHA-256', input);
        return Array.from(new Uint8Array(hash), x => x.toString(16).padStart(2, '0')).join('');
      }));
      const same = hashes.includes(exit.digest);
      const ipv6 = literals.filter(ip => ip.includes(':')).length;
      // An opaque candidate could hide another public address. Keep positive
      // evidence of a difference, but require a complete sample for a match.
      const message = !same ? 'different' : literals.length > 1 ? 'additional' :
        sample.partial ? 'unknown' : 'same';
      return hint(label(message), ' · IPv4 ', String(literals.length - ipv6), ' · IPv6 ', String(ipv6),
        sample.partial ? ' · ' + label('partial') : '',
        message === 'same' ? '' : ' · ' + own('rtcAdvice'));
    } catch { return hint(label('unknown')); }
  }

  function counts({hostname, ipv4, ipv6}) {
    const total = ipv4 + ipv6;
    return node('div', 'imp-summary', node('h3', '', label('counts')),
      hint(label('literals', {count:fmt(total), all:fmt(total + hostname)}),
        ' · IPv4 ', fmt(ipv4), ' · IPv6 ', fmt(ipv6)),
      hint(label(total ? 'advice' : 'dnsLimit')));
  }

  function observeTab(ticket, signal) {
    return new Promise(resolve => {
      const frame = node('iframe');
      frame.hidden = true;
      frame.setAttribute('sandbox', 'allow-scripts');
      frame.referrerPolicy = 'no-referrer';
      const timer = setTimeout(clear, 10500);
      function finish(result) {
        clearTimeout(timer);
        window.removeEventListener('message', receive);
        signal.removeEventListener('abort', clear);
        frame.remove();
        resolve(result);
      }
      function clear() { finish({}); }
      function receive(event) {
        if (event.origin === 'null' && event.source === frame.contentWindow) finish(event.data || {});
      }
      window.addEventListener('message', receive);
      signal.addEventListener('abort', clear, {once:true});
      frame.src = '/connection-review-frame?' + ticket;
      root.append(frame);
    });
  }

  function observations(result, {dns, ipv6, direct}, browser, exit) {
    const note = (title, value) => result.append(hint(own(title), ' · ', value));
    const peer = sample => {
      if (!sample) return label('unknown');
      return 'IPv' + sample.family + ' · ' + (!exit ? own('noExit') :
        own(sample.digest === exit.digest ? 'sameExit' : 'differentExit'));
    };
    if (dns !== null) {
      result.append(node('h3', '', own('dns')));
      const sources = browser.dns?.dns || [];
      const count = list => list.length ? own('sources', {count:list.length}) : label('unknown');
      note('portDns', count(dns));
      note('tabDns', count(sources));
      note('tabPeer', peer(browser.dns));
      if (dns.length && sources.length) {
        const same = dns.length === sources.length && dns.every(hash => sources.includes(hash));
        result.append(hint(own(same ? 'sameDns' : 'differentDns')));
      } else result.append(hint(own('unknownDns')));
      result.append(hint(own('dnsLimit')));
    }
    if (ipv6) {
      result.append(node('h3', '', own('ipv6')));
      note('device', direct ? own('reached') : label('unknown'));
      note('tab6', peer(browser.ipv6));
      if (direct && browser.ipv6) {
        result.append(hint(own(direct === browser.ipv6.digest ? 'sameDirect' : 'differentDirect')));
      } else result.append(hint(own('unknown6')));
      result.append(hint(own('limit6')));
    }
  }

  function report({region, channels, exit, live}, tab, language, rtc, browser) {
    const result = node('div', 'imp-summary', node('h3', '', own('port') +
      (exit ? ' · IPv' + exit.family : '')),
      hint(!exit ? label('echo') : region.country ? region.country + ' · ' + label(region.source) : label('noCountry')));
    const reference = region?.locale;
    const code = language.split('-')[0].toLowerCase();
    const verdict = !reference || !/^[a-z]{2,3}$/.test(code) ? 'unknown' :
      code === reference.split('-')[0] ? 'match' : 'mismatch';
    result.append(hint(label('zone'), ' · ', tab.observed || '—', ' · ', label(region?.timezone || 'unknown')),
      hint(label('language'), ' · ', language || '—', reference ? ' / ' + reference : '', ' · ', label(verdict)),
      hint(label('regionLimit')), node('h3', '', own('rtc')), rtc, hint(label('rtcLimit')));
    if (live) observations(result, live, browser, exit);
    if (channels.state === 'missing' && live) return result;
    result.append(node('h3', '', label('independent')));
    const evidence = node('div');
    result.append(evidence);
    if (channels.state === 'paired') {
      // The file window can close while the tab is still measuring, or while
      // the result is visible. Keep the independent live observations intact.
      const remaining = channels.valid_until * 1000 - Date.now();
      const expire = () => evidence.replaceChildren(hint(label('unmatched')));
      if (!(remaining > 0)) {
        expire();
        return result;
      }
      evidenceExpiry = setTimeout(expire, remaining);
    }
    for (const [key, title] of [['dns', 'DNS'], ['ipv6', 'IPv6']]) {
      const row = channels[key];
      evidence.append(hint(title, ' · ', row ? label(row.verdict) + ' · ' +
        label('observed', {before:row.before_count, after:row.after_count}) : label('unknown')));
    }
    evidence.append(hint(label(channels.state)));
    return result;
  }

  const root = node('section', 'card');
  root.id = 'connection-review';
  anchor.before(root);
  let generation = 0, controller, expiry, evidenceExpiry;

  function close() {
    generation++;
    controller?.abort();
    controller = null;
    clearTimeout(expiry);
    clearTimeout(evidenceExpiry);
    const open = button('open', load);
    open.setAttribute('aria-expanded', 'false');
    root.replaceChildren(node('div', 'card-title', node('h2', '', label('title')), open));
  }

  async function load() {
    close();
    const view = generation;
    const live = () => generation === view && root.isConnected;
    const status = hint(uiLabel('provider.loading'));
    status.setAttribute('role', 'status');
    const cancel = button('close', close);
    cancel.setAttribute('aria-expanded', 'true');
    const body = node('div'), output = node('div');
    root.replaceChildren(node('div', 'card-title', node('h2', '', label('title')), cancel),
      hint(own('intro')), body, status, output);
    let list;
    try {
      const response = await post({action:'ports'});
      if (!live()) return;
      if (!response.ok) throw response;
      list = response.ports;
    } catch {
      if (live()) status.textContent = label('unavailable');
      return;
    }
    const select = node('select');
    select.append(new Option(label('choose'), ''));
    list.forEach((row, i) => select.add(new Option(
      (row.name || uiLabel('traffic.privateGateway')) + ' · 127.0.0.1:' + row.port, String(i))));
    body.append(node('div', 'button-row', field('port', select), button('refresh', load)));
    if (!list.length) {
      status.textContent = label('empty');
      return;
    }
    status.textContent = '';
    const stats = node('div');
    const url = input('url', 2048), owner = input('text', 253), consent = input('checkbox');
    const inputs = {before:input('file'), after:input('file'), policy:input('file')};
    const files = Object.values(inputs);
    const run = button('run', capture, 'primary');
    const dns = input('checkbox'), ipv6 = input('checkbox');
    const controls = [select, url, owner, consent, dns, ipv6, ...files];
    const optional = node('details', 'advanced-accordion', node('summary', '', label('optional')),
      hint(label('files')), ...Object.entries(inputs).map(([name, control]) => field(name, control)));
    body.append(stats, field('url', url), field('owner', owner),
      node('h3', '', own('title')), hint(own('setup')),
      node('label', 'check-label', dns, node('span', '', own('dnsConsent'))),
      node('label', 'check-label', ipv6, node('span', '', own('ipv6Consent'))),
      optional, hint(label('privacy')),
      node('label', 'check-label', consent, node('span', '', label('consent'))),
      node('div', 'button-row', run));
    function update() {
      const present = files.filter(f => f.files.length).length;
      run.disabled = !!controller || !select.value || !url.value || !owner.value || !consent.checked ||
        (present > 0 && present < files.length);
    }
    function edit(event) {
      if (event.target !== consent) consent.checked = false;
      if (![consent, dns, ipv6].includes(event.target)) dns.checked = ipv6.checked = false;
      status.textContent = '';
      clearTimeout(evidenceExpiry);
      output.replaceChildren();
      if (event.target === select) {
        stats.replaceChildren();
        if (select.value) stats.append(counts(list[select.value].counts));
      }
      update();
    }
    for (const control of controls) control.addEventListener(control === url || control === owner ? 'input' : 'change', edit);
    update();
    async function readEvidence() {
      if (!files[0].files.length) return null;
      const data = {};
      for (const [key, control] of Object.entries(inputs)) {
        const file = control.files[0];
        if (!file?.size || file.size > 65536) throw {code:'evidence'};
        try { data[key] = new TextDecoder('utf-8', {fatal:true, ignoreBOM:true}).decode(await file.arrayBuffer()); }
        catch { throw {code:'evidence'}; }
      }
      return data;
    }
    async function capture() {
      if (!live() || document.hidden || !consent.checked || run.disabled || controller) return;
      const row = list[select.value];
      controller = new AbortController();
      const dns_consent = dns.checked, ipv6_consent = ipv6.checked;
      consent.checked = dns.checked = ipv6.checked = false;
      for (const control of controls) control.disabled = true;
      run.disabled = true;
      clearTimeout(evidenceExpiry);
      output.replaceChildren();
      clearTimeout(expiry);
      status.textContent = label('busy');
      try {
        const evidence = await readEvidence();
        if (!live() || document.hidden) return;
        const now = new Date();
        const tab = {observed:Intl.DateTimeFormat().resolvedOptions().timeZone || '',
          captured_at:Math.floor(now.getTime() / 1000), offset_minutes:-now.getTimezoneOffset()};
        const language = navigator.language || '';
        const signal = controller.signal;
        const [reply, sample] = await Promise.all([
          post({action:'capture', group:row.group, binding:row.binding, consent:true,
            url:url.value, owner:owner.value, tab, evidence, dns_consent, ipv6_consent}), gather(signal)
        ]);
        if (!live()) return;
        if (!reply.ok) throw reply;
        const [rtc, browser] = await Promise.all([compare(sample, reply.exit),
          reply.live ? observeTab(reply.live.frame, signal) : {}]);
        if (!live()) return;
        row.counts = reply.counts;
        stats.replaceChildren(counts(row.counts));
        output.replaceChildren(report(reply, tab, language, rtc, browser));
        status.textContent = label('scope');
      } catch (error) {
        const key = ['changed','target','echo','evidence','busy'].includes(error?.code) ? error.code : 'unavailable';
        if (!live()) return;
        if (key === 'changed') {
          select.selectedOptions[0].remove();
          select.value = '';
          stats.replaceChildren();
        }
        status.textContent = error?.code === 'origin' ? own('origin') :
          label(key === 'busy' ? 'inProgress' : key);
      } finally {
        if (live()) {
          controller.abort();
          controller = null;
          for (const control of controls) control.disabled = false;
          for (const file of files) file.value = '';
          update();
          expiry = setTimeout(close, 300000);
        }
      }
    }
  }

  // Optional external lookups always require a separate user gesture.
  const risk = node('section', 'card');
  risk.id = 'exit-screen';
  root.after(risk);
  let riskGeneration = 0, riskTimer;
  function resetRisk() {
    clearTimeout(riskTimer);
    const current = ++riskGeneration;
    const active = () => risk.isConnected && current === riskGeneration && !document.hidden;
    const status = hint();
    status.setAttribute('role', 'status');
    const listing = node('div');
    const answers = {flagged:'riskFlagged', proxy:'riskProxy', compromised:'riskCompromised',
      clear:'riskClear', unknown:'riskUnknown'};
    const back = [];
    let busy = false;

    async function request(payload) {
      if (busy || !active()) return null;
      busy = true;
      status.textContent = uiLabel('provider.loading');
      risk.setAttribute('aria-busy', 'true');
      for (const control of risk.querySelectorAll('button,select')) control.disabled = true;
      try {
        const reply = await post(payload);
        if (!active()) return null;
        if (!reply.ok) throw reply;
        status.textContent = '';
        return reply;
      } catch (error) {
        if (active()) status.textContent = label(error?.code === 'quota' ? 'riskQuota' : 'riskRefused');
        return null;
      } finally {
        if (active()) {
          for (const control of risk.querySelectorAll('button,select')) control.disabled = false;
          risk.setAttribute('aria-busy', 'false');
        }
        busy = false;
      }
    }

    function localSignal(local) {
      const key = {RES:'localRes', PUB:'localPub', TOR:'localTor', WEB:'localWeb',
        none:'localNone', ipv6:'localV6'}[local.signal];
      if (!key) return label('localFailed');
      if (!('sample' in local)) return label('localRisk', {signal:label(key)});
      const parts = ['IP2Proxy PX10', label(key)];
      if (local.sample) parts.push(label('pxSample'));
      if (local.days) parts.push(label('pxAge', {days:local.days}));
      parts.push(label('pxUnknown'));
      if (local.botnet) parts.push(label('localBotnet'));
      return parts.join(' · ');
    }

    function reason(row) {
      return row.manual ? label('pxReason') : label('pxOnlineReason');
    }

    async function lookup(row, localOnly = false) {
      const question = row ? row.proxy + ' · IPv' + row.family + '\n' +
        (localOnly ? localSignal(row.local) + '\n' + label('pxAsk') : label('riskAsk')) : label('riskOwnAsk');
      if (!active() || busy || !window.confirm(question)) return;
      if (row) listing.replaceChildren();
      const reply = await request(row ? {action:localOnly ? 'risk-pause' : 'risk-exit', token:row.token, consent:true}
        : {action:'risk-self', consent:true});
      if (!reply || !active()) return;
      const title = row ? row.proxy : label('riskOwn');
      status.textContent = title + ' · IPv' + reply.family;
      if (!localOnly) status.append(' · proxycheck.io · ',
        label(reply.conflict ? 'pxConflict' : answers[reply.finding] || 'riskUnknown'));
      if (reply.finding === 'clear' && reply.seen_before === true) status.append(' ', label('riskSeenBefore'));
      if (reply.local) status.append(' · ', localSignal(reply.local));
      if (reply.paused) {
        if (reply.manual || reply.finding !== 'flagged') status.append(' · ', reason(reply));
        status.append(' · ', label('riskPaused'), '. ', label('riskExisting'));
      }
      clearTimeout(riskTimer);
      riskTimer = setTimeout(resetRisk, 60000);
    }

    function batchPreview({items, batch}) {
      const byPosition = new Map(items.map(item => [item.position, item]));
      const summary = label('pxBatchSummary', {
        rows:batch.groups.flat().length, exits:batch.groups.length, affected:batch.affected
      });
      const preview = node('details', '', node('summary', '', summary));
      const groups = node('ol');
      for (const positions of batch.groups) {
        const proxies = positions.map(i => '#' + i + ' · ' + byPosition.get(i).proxy);
        groups.append(node('li', '', proxies.join(' · '), hint(localSignal(byPosition.get(positions[0]).local))));
      }
      preview.append(groups, hint(label('riskExisting')), button('pxBatchPause', async () => {
        if (!active() || busy || !window.confirm(summary + '\n' + label('pxBatchAsk'))) return;
        listing.replaceChildren();
        const reply = await request({action:'risk-pause-page', token:batch.token, consent:true});
        if (!reply || !active()) return;
        status.textContent = [label('riskPaused'), label('pxReason'), summary, label('riskExisting')].join(' · ');
        clearTimeout(riskTimer);
        riskTimer = setTimeout(resetRisk, 60000);
      }));
      return preview;
    }

    async function list(page) {
      const result = await request({action:'risk-page', page});
      if (!active()) return;
      listing.replaceChildren();
      if (!result) return;
      const controls = node('div', 'button-row');
      if (result.items.length) {
        const options = node('select');
        options.autocomplete = 'off';
        for (const row of result.items) {
          options.add(new Option('#' + row.position + ' · ' + row.proxy + ' · IPv' + row.family +
            (row.paused ? ' · ' + label('riskPaused') : ''), row.token));
        }
        controls.append(node('label', '', node('span', '', label('riskChoose')), options),
          button('riskReview', () => lookup(result.items[options.selectedIndex])));
        if (result.items.some(row => row.local || row.paused)) {
          const note = hint();
          note.setAttribute('role', 'status');
          const pause = button('pxPause', () => lookup(result.items[options.selectedIndex], true));
          const show = () => {
            const row = result.items[options.selectedIndex];
            note.textContent = [row.local && localSignal(row.local), row.paused && reason(row)]
              .filter(Boolean).join(' · ');
            pause.hidden = !row.can_pause;
          };
          options.addEventListener('change', show);
          show();
          listing.append(note);
          controls.append(pause);
        }
      } else {
        controls.append(hint(label('riskEmpty')));
      }
      if (back.length) controls.append(button('riskPrev', () => list(back.pop())));
      if (result.next !== null) controls.append(button('riskNext', () => {
        back.push(page);
        list(result.next);
      }));
      listing.append(controls);
      if (result.batch) listing.append(batchPreview(result));
      clearTimeout(riskTimer);
      riskTimer = setTimeout(resetRisk, 60000);
    }

    risk.setAttribute('aria-busy', 'false');
    risk.replaceChildren(node('h2', '', label('riskTitle')), hint(label('riskInfo')),
      node('div', 'button-row', button('riskOwn', () => lookup(null)),
        button('riskLoad', () => { back.length = 0; list(0); })), listing, status);
  }
  for (const name of ['pwb:language', 'pwb:tab', 'pwb:vault-change']) document.addEventListener(name, resetRisk);
  document.addEventListener('visibilitychange', () => { if (document.hidden) resetRisk(); });
  window.addEventListener('pagehide', resetRisk);
  resetRisk();

  for (const name of ['pwb:language','pwb:tab','pwb:vault-change']) document.addEventListener(name, close);
  window.addEventListener('pagehide', close);
  document.addEventListener('visibilitychange', () => { if (document.hidden && controller) close(); });
  close();
})();
