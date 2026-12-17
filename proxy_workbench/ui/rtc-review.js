(() => {
  'use strict';
  const label = key => uiLabel('vpn.' + key);
  const families = ['IPv4', 'IPv6'];

  // Only global unicast literals count. Exclude private, shared, documentation,
  // transition and reserved ranges, including the VPN policy's special cases.
  function addV4(sample, bytes) {
    const [a, b, c] = bytes;
    const ip = bytes.join('.');
    if (a === 0 || a === 10 || a === 127 || a >= 224 ||
        (a === 100 && b >= 64 && b < 128) || (a === 169 && b === 254) ||
        (a === 172 && b >= 16 && b < 32) ||
        (a === 192 && (b === 168 || (b === 0 && (c === 0 || c === 2)) || (b === 88 && c === 99))) ||
        (a === 198 && (b === 18 || b === 19 || (b === 51 && c === 100))) ||
        (a === 203 && b === 0 && c === 113) || ip === '168.63.129.16' || ip === '147.75.207.207') return;
    sample.IPv4.add(ip);
  }

  function observe(sample, candidate) {
    if (candidate.candidate === '') return; // End of one candidate generation.
    if (candidate.type !== 'host') {
      if (!['srflx', 'prflx', 'relay'].includes(candidate.type)) sample.unknown = true;
      return;
    }
    const value = candidate.address;
    if (typeof value !== 'string' || value.length > 254) {
      sample.unknown = true;
    } else if (/\.local\.?$/i.test(value)) {
      sample.hidden = true; // Never resolve or compare opaque mDNS names.
    } else if (/^\d{1,3}(?:\.\d{1,3}){3}$/.test(value)) {
      const bytes = value.split('.').map(Number);
      if (bytes.join('.') !== value || bytes.some(byte => byte > 255)) sample.unknown = true;
      else addV4(sample, bytes);
    } else if (value.includes(':') && /^[0-9a-f:.]+$/i.test(value)) {
      // The URL parser canonicalizes IPv6 text in memory. No navigation.
      let address;
      try {
        address = new URL('http://[' + value + ']/').hostname.slice(1, -1);
      } catch {
        sample.unknown = true;
        return;
      }
      const mapped = /^::ffff:([0-9a-f]+):([0-9a-f]+)$/.exec(address);
      if (mapped) {
        const [hi, lo] = mapped.slice(1).map(word => parseInt(word, 16));
        addV4(sample, [hi >> 8, hi & 255, lo >> 8, lo & 255]);
        return;
      }
      const [a, b] = address.split(':', 2).map(word => parseInt(word || '0', 16));
      if (a >= 0x2000 && a <= 0x3fff && a !== 0x2002 &&
          !(a === 0x2001 && (b < 0x200 || b === 0xdb8)) &&
          !(a === 0x3fff && b < 0x1000)) sample.IPv6.add(address);
    } else sample.unknown = true;
  }

  function compare(first, last, family) {
    const a = first[family], b = last[family];
    if (!a.size || !b.size || first.hidden || last.hidden || first.unknown || last.unknown) return 'rtcUnknown';
    return a.size === b.size && [...a].every(ip => b.has(ip)) ? 'rtcSame' : 'rtcChanged';
  }

  // Both panels use the same local-only ICE collection and address filters.
  function gather(peer, sample, live, finish, fail) {
    let ready = false, complete = false;
    function done() {
      if (live() && ready && complete) finish();
    }
    peer.onicecandidateerror = fail;
    peer.onicecandidate = event => {
      if (!live()) return;
      if (event.candidate === null) {
        complete = true;
        done();
      } else observe(sample, event.candidate);
    };
    peer.onicegatheringstatechange = () => {
      if (live() && peer.iceGatheringState === 'complete') {
        complete = true;
        done();
      }
    };
    peer.createDataChannel('local');
    peer.createOffer().then(offer => {
      if (live()) return peer.setLocalDescription(offer);
    }).then(() => {
      ready = true;
      done();
    }).catch(fail);
  }

  // A pair lives in one tab. Its consumer sees only bounded counts and
  // comparison codes. Never serialize a host candidate or session offer.
  window.pwbRtcPair = () => {
    let baseline, pending, closed = false;
    function clear() {
      closed = true;
      pending?.();
      baseline = null;
    }
    function capture(phase) {
      if (closed || pending || phase !== (baseline ? 'after' : 'before')) return Promise.resolve(null);
      return new Promise(resolve => {
        const sample = {IPv4:new Set(), IPv6:new Set(), hidden:false, unknown:false};
        let peer, timer;
        const live = () => pending === fail;
        function settle(success) {
          if (!live()) return;
          pending = null;
          clearTimeout(timer);
          if (peer) {
            peer.onicecandidate = peer.onicecandidateerror = peer.onicegatheringstatechange = null;
            peer.close();
          }
          if (closed) return resolve(null);
          if (!success || families.some(family => sample[family].size > 64)) {
            for (const family of families) sample[family].clear();
            sample.unknown = true;
            success = false;
          }
          const visible = !sample.hidden && !sample.unknown && (sample.IPv4.size || sample.IPv6.size);
          const summary = {captured_at:Math.floor(Date.now()/1000), comparison:{},
            state:!success ? 'unavailable' : visible ? 'visible' : 'partial'};
          if (baseline) summary.baseline_matches = {};
          for (const family of families) {
            const key = family.toLowerCase();
            summary[key] = sample[family].size;
            summary.comparison[key] = baseline ? compare(baseline, sample, family) : 'rtcUnknown';
            if (baseline) {
              summary.baseline_matches[key] = summary.comparison[key] === 'rtcUnknown' ? null :
                [...baseline[family]].filter(ip => sample[family].has(ip)).length;
            }
          }
          if (phase === 'before') baseline = sample;
          else clear();
          resolve(summary);
        }
        function fail() { settle(false); }
        pending = fail;
        try {
          timer = setTimeout(fail, 5000);
          peer = new window.RTCPeerConnection({iceServers:[], iceCandidatePoolSize:0});
          gather(peer, sample, live, () => settle(true), fail);
        } catch { fail(); }
      });
    }
    return {capture, clear};
  };

  function node(tag, className, ...children) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    element.append(...children);
    return element;
  }

  window.pwbRtcReview = () => {
    const consent = node('input');
    consent.type = 'checkbox';
    consent.autocomplete = 'off';
    const before = node('button', 'button light', label('rtcBefore'));
    const after = node('button', 'button light', label('rtcAfter'));
    const clear = node('button', 'button light', label('rtcReset'));
    before.type = after.type = clear.type = 'button';
    const output = node('div');
    output.setAttribute('role', 'status');
    const panel = node('details', 'advanced-accordion', node('summary', '', label('rtcTitle')),
      node('p', 'hint', label('rtcHint')),
      node('label', 'check-label', consent, node('span', '', label('rtcConsent'))),
      node('div', 'button-row', before, after, clear), output);
    let baseline, pending, expiry, observer;

    function update() {
      before.disabled = !consent.checked || !!pending || !!baseline;
      after.disabled = !consent.checked || !!pending || !baseline;
    }
    function reset() {
      pending?.();
      baseline = pending = null;
      clearTimeout(expiry);
      observer?.disconnect();
      window.removeEventListener('pagehide', reset);
      consent.checked = false;
      output.replaceChildren();
      update();
    }
    function summary(title, sample) {
      const line = [label(title), label('rtcPublic'), ...families.map(f => f + ' ' + sample[f].size)];
      if (sample.hidden) line.push(label('rtcHidden'));
      if (sample.unknown || (!sample.IPv4.size && !sample.IPv6.size)) line.push(label('rtcUnknown'));
      return node('p', 'hint', line.join(' · '));
    }
    function capture(second) {
      if (!panel.isConnected || !panel.open || !consent.checked || pending || second !== !!baseline) return;
      if (typeof window.RTCPeerConnection !== 'function') {
        reset();
        output.append(label('rtcUnavailable'));
        return;
      }
      let peer, timer;
      const sample = {IPv4:new Set(), IPv6:new Set(), hidden:false, unknown:false};
      function cancel() {
        clearTimeout(timer);
        pending = null;
        if (peer) {
          peer.onicecandidate = peer.onicecandidateerror = peer.onicegatheringstatechange = null;
          peer.close();
        }
      }
      function fail() {
        if (pending !== cancel) return;
        reset();
        output.append(label('rtcFailed'));
      }
      function finish() {
        if (pending !== cancel) return;
        if (!panel.isConnected || !panel.open || !consent.checked) return reset();
        cancel();
        if (!second) {
          baseline = sample;
          output.replaceChildren(summary('rtcBefore', sample));
          expiry = setTimeout(reset, 300000);
          update();
          return;
        }
        const lines = [summary('rtcBefore', baseline), summary('rtcAfter', sample),
          ...families.map(f => node('p', 'hint', f + ' · ' + label(compare(baseline, sample, f))))];
        reset();
        output.append(...lines);
      }

      pending = cancel;
      update();
      output.replaceChildren(uiLabel('personal.working'));
      try {
        if (!second) {
          window.addEventListener('pagehide', reset);
          observer = new MutationObserver(() => { if (!panel.isConnected) reset(); });
          observer.observe(document, {childList:true, subtree:true});
        }
        timer = setTimeout(fail, 5000);
        peer = new window.RTCPeerConnection({iceServers:[], iceCandidatePoolSize:0});
        gather(peer, sample, () => pending === cancel, finish, fail);
      } catch {
        fail();
      }
    }

    before.addEventListener('click', () => capture(false));
    after.addEventListener('click', () => capture(true));
    clear.addEventListener('click', reset);
    consent.addEventListener('change', () => consent.checked ? update() : reset());
    panel.addEventListener('toggle', () => { if (!panel.open) reset(); });
    reset();
    return panel;
  };
})();
