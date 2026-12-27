// SPDX-License-Identifier: AGPL-3.0-only
(function (root) {
  'use strict';

  function address(value) {
    if (typeof value !== 'string' || value.length > 45) return '';
    if (root.PwbList.parseIPv4Octets(value)) return value;
    if (!value.includes(':') || !/^[a-f0-9:.]+$/i.test(value)) return '';
    try {
      return new URL('http://[' + value + ']/').hostname.slice(1, -1);
    } catch (_) {
      return '';
    }
  }

  async function publicIP(signal) {
    const response = await fetch('https://api64.ipify.org/', {
      signal, credentials: 'omit', cache: 'no-store', referrerPolicy: 'no-referrer', redirect: 'error',
    });
    if (!response.ok || !response.body) return '';
    const reader = response.body.getReader();
    try {
      let text = '';
      while (true) {
        const { done, value } = await reader.read();
        if (done) return address(text.trim());
        if (text.length + value.length > 64) return '';
        text += String.fromCharCode(...value);
      }
    } finally {
      await reader.cancel().catch(() => {});
      reader.releaseLock();
    }
  }

  async function localICE(signal) {
    if (signal.aborted) return [];
    // No external STUN or TURN server. The browser can mask host candidates with mDNS.
    const peer = new RTCPeerConnection({ iceServers: [] });
    const found = new Set();
    let settled = false;
    let finish;
    const done = new Promise((resolve) => { finish = resolve; });
    signal.addEventListener('abort', finish, { once: true });
    try {
      peer.onicecandidate = ({ candidate }) => {
        if (!candidate) return finish();
        let name = candidate.address;
        if (!name && typeof candidate.candidate === 'string') {
          name = candidate.candidate.trim().split(/\s+/)[4];
        }
        const ip = address(name);
        if (ip) found.add(ip);
        else if (typeof name === 'string' && /^[a-z0-9-]{1,63}\.local$/i.test(name)) found.add(name);
        if (found.size >= 32) finish();
      };
      peer.createDataChannel('check');
      await Promise.race([done, (async () => {
        try {
          const offer = await peer.createOffer();
          if (!signal.aborted && !settled) await peer.setLocalDescription(offer);
          await done;
        } catch (err) {
          if (!settled) throw err;
        }
      })()]);
      return [...found];
    } finally {
      settled = true;
      signal.removeEventListener('abort', finish);
      peer.onicecandidate = null;
      peer.close();
    }
  }

  async function check(controller) {
    const timer = setTimeout(() => controller.abort(), root.PwbConstants.PROBE_TIMEOUT_MS);
    try {
      const [ip, ice] = await Promise.all([
        publicIP(controller.signal).catch(() => ''),
        localICE(controller.signal).catch(() => null),
      ]);
      return { ip, ice };
    } finally {
      clearTimeout(timer);
    }
  }

  root.PwbVisibility = { check };
})(globalThis);
