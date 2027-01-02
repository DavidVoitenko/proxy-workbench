"""Short-lived, single-use local frame for the consenting tab only."""
from __future__ import annotations

import json
import re
import secrets
import threading

from proxy_workbench.vpn.observe import _REVIEW


_SCRIPT = """
async function observe({url, challenge}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 8000);
  try {
    const response = await fetch(url, {
      mode:'cors', credentials:'omit', cache:'no-store', redirect:'error',
      referrerPolicy:'no-referrer', signal:controller.signal
    });
    if (response.status !== 200 || response.headers.get('Content-Type') !== 'application/json')
      return null;
    const reader = response.body.getReader();
    const buffer = new Uint8Array(8192);
    let size = 0;
    while (true) {
      const {done, value} = await reader.read();
      if (done) break;
      if (size + value.length > buffer.length) {
        reader.cancel();
        return null;
      }
      buffer.set(value, size);
      size += value.length;
    }
    const doc = JSON.parse(new TextDecoder('utf-8', {fatal:true}).decode(buffer.subarray(0, size)));
    const digest = s => typeof s === 'string' && /^[a-f0-9]{64}$/.test(s);
    if (doc.challenge !== challenge || ![4,6].includes(doc.family) || !digest(doc.digest)) return null;
    const dns = Array.isArray(doc.dns) && doc.dns.length <= 64 && doc.dns.every(digest)
      ? [...new Set(doc.dns)] : [];
    return {family:doc.family, digest:doc.digest, dns};
  } catch { return null; } finally { clearTimeout(timer); }
}
Promise.all([targets.dns && observe(targets.dns), targets.ipv6 && observe(targets.ipv6)])
  .then(([dns, ipv6]) => parent.postMessage({dns, ipv6:ipv6?.family === 6 ? ipv6 : null}, desktop));
"""


def issue(app, origin, salt, dns, ipv6, verify):
    """Keep only one pending frame. All endpoint components are server-generated."""
    targets = {}
    if dns:
        challenge = secrets.token_hex(16)
        targets['dns'] = dict(challenge=challenge,
                              url=f'https://pwb-{challenge}.{origin[8:]}{_REVIEW}/{salt}/{challenge}')
    if ipv6:
        challenge = secrets.token_hex(16)
        targets['ipv6'] = dict(challenge=challenge,
                               url=f'https://v6.{origin[8:]}{_REVIEW}/{salt}/{challenge}')
    token = secrets.token_hex(32)
    lock = vars(app).setdefault('_review_frame_lock', threading.Lock())

    def expire():
        with lock:
            if app._review_frame and app._review_frame[0] == token:
                app._review_frame = None

    with lock:
        app._review_frame = (token, targets, verify)
    timer = threading.Timer(15, expire)
    timer.daemon = True
    timer.start()
    return token


def serve_frame(handler):
    """Called after the GUI Host and loopback checks. Never relax the main page CSP."""
    app = handler.app
    match = re.fullmatch(r'/connection-review-frame\?([a-f0-9]{64})', handler.path)
    lock = getattr(app, '_review_frame_lock', None)
    if (not match or not lock or handler.headers.get_all('Sec-Fetch-Dest') != ['iframe']
            or handler.headers.get_all('Sec-Fetch-Site') != ['same-origin']):
        return handler.respond(404, {})
    with lock:
        entry = getattr(app, '_review_frame', None)
        if entry and secrets.compare_digest(entry[0], match[1]):
            app._review_frame = None
        else:
            entry = None
    if not entry:
        return handler.respond(404, {})
    _, targets, verify = entry
    try:
        verify()
    except Exception:
        return handler.respond(409, {})
    desktop = f'http://127.0.0.1:{handler.server.server_port}'
    nonce = secrets.token_hex(16)
    allowed = ' '.join(target['url'] for target in targets.values())
    handler._review_csp = (
        f"default-src 'none'; script-src 'nonce-{nonce}'; connect-src {allowed}; "
        f"frame-ancestors {desktop}; base-uri 'none'; form-action 'none'; sandbox allow-scripts")
    content = (f'<!doctype html><meta charset="utf-8"><script nonce="{nonce}">'
               f'const targets = {json.dumps(targets)}, desktop = "{desktop}";'
               f'{_SCRIPT}</script>')
    return handler.respond(200, content.encode(), 'text/html; charset=utf-8')
