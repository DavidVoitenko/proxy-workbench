"""The members of the shared server with their limits on a phone or tablet in the same home network.

The owner opens the page on the computer and scans its code. One device gets in, for a quarter of an hour at
most. It sees names, traffic, terms and limits, changes the limits of one member at a time and can take the
last change back. Keys, links, visited sites and network addresses never reach the page.
"""
from __future__ import annotations

from dataclasses import replace
import hmac
import json

from ..nodes.model import UnblockError
from ..service.jobs import blocking, job
from ..service.tools import Tool, agreed, stopper
from . import family_lan, share, share_page
from .family_words import WORDS

MINUTES = 15
RANGES = dict(mb=(50, 1_000_000), days=(1, 365), devices=(1, 100))


def _whole(text, low, high):
    if not text.isascii() or not text.isdigit() or len(text) > 7 or not low <= int(text) <= high:
        raise UnblockError('invalid_limits')
    return int(text)


class _Handler(share_page._Handler):
    def do_GET(self):
        if not self._known_host():
            return self._send(421)
        if self.path not in _ASSETS:
            return self._send(404)
        mime, body = _ASSETS[self.path]
        return self._send(200, body, mime)

    do_HEAD = do_GET

    def _reply(self, page, body, peer):
        if self.path == '/members' and body.keys() == {'token'}:
            return page.members(body['token'], peer)
        if self.path == '/limits' and body.keys() == {'token', 'guest', *RANGES}:
            return page.change(body, peer)
        if self.path == '/undo' and body.keys() == {'token', 'guest'}:
            return page.back(body['token'], body['guest'], peer)
        return super()._reply(page, body, peer)


class _Server(share_page._Server):
    def __init__(self, page, address):
        super().__init__(page, address)
        self.RequestHandlerClass = _Handler


class MembersPage(share_page.SharePage):
    """TLS, the code, one device, the wrong codes and the deadline come from `SharePage`."""

    _gives = False

    def __init__(self, sharing, **place):
        self._sharing = sharing
        super().__init__(minutes=MINUTES, **place)

    def _serve(self, place):
        return _Server(self, place)

    def _payload(self):
        return dict(token=self._token, guests=self._guests())

    def _guests(self):
        state = self._sharing.state()
        if not state['running']:
            raise UnblockError('not_running')
        return [dict(id=row['id'], name=row['name'], used=row['used_today'], expires=row['expires'],
                     status=row['status'], devices=row['devices'], undo=row['undo'],
                     limits=dict(mb=row['limits']['mb_per_day'], days=row['limits']['days'],
                                 devices=row['limits']['devices'])) for row in state['guests']]

    def _member(self, token, peer):
        with self._lock:
            if self._state != 'opened' or self._clock() >= self._deadline:
                raise UnblockError('expired')
            if peer != self._peer or not hmac.compare_digest(token.encode(), self._token.encode()):
                raise UnblockError('denied')

    def members(self, token, peer):
        self._member(token, peer)
        return dict(guests=self._guests())

    def change(self, body, peer):
        self._member(body['token'], peer)
        wanted = {name: _whole(body[name], *limits) for name, limits in RANGES.items()}
        row = self._sharing.guests.get(body['guest'])
        if row is None or not self._sharing.state()['running']:
            raise UnblockError('guest_not_found')
        # The speed and what the guest has used stay as they are.
        self._sharing.set_limits(row['id'], replace(row['limits'], mb_per_day=wanted['mb'], days=wanted['days'],
                                                    devices=wanted['devices']), undo=True)
        return dict(guests=self._guests())

    def back(self, token, guest, peer):
        self._member(token, peer)
        self._sharing.restore_limits(guest)
        return dict(guests=self._guests())


@job('family.members', key='members', wait=True, consent=(bool, False))
async def members(service, job, consent):
    agreed(consent)
    if 'sharing' not in service.tools:
        raise UnblockError('not_running')
    host, interface = await blocking(family_lan._place)
    page = MembersPage(service.friend(), host=host, network=interface.network)

    def view():
        status = page.status()
        return dict(running=status['state'] in ('waiting', 'opened'), opened=status['state'] == 'opened',
                    seconds=status['seconds'], device=status['device'])

    async def close():
        await blocking(page.close)

    async def retire():
        if service.tools.get('members') is tool:
            await service.drop('members')

    def refresh():
        if not view()['running'] or 'sharing' not in service.tools or family_lan.lan.interfaces().get(host) != interface:
            service.loop.soon(retire())

    tool = Tool(view, close, refresh=refresh)
    try:
        await blocking(page.start)
        job.answer = dict(url=page.url, qr_svg=page.qr_svg(), address=page.address, code=page.code)
        await service.hold('members', tool)
    except BaseException:
        await close()
        raise


stopper('members', 'family.members_stop')


_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="color-scheme" content="dark">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Proxy Workbench</title>
<link rel="stylesheet" href="/page.css">
</head>
<body>
<main>
<h1 id="title">Proxy Workbench</h1>
<form id="ask" hidden>
<label for="code" id="ask-label"></label>
<input id="code" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="16">
<button id="send"></button>
</form>
<div id="guests"></div>
<button type="button" id="done" hidden></button>
<p id="status" role="status"></p>
<noscript>JavaScript is required.</noscript>
</main>
<script src="/page.js"></script>
</body>
</html>
"""

_STYLE = share_page._STYLE + """#guests { display: grid; gap: 1rem; grid-template-columns: repeat(auto-fit, minmax(17rem, 1fr)); }
@media (min-width: 44rem) { main { max-width: 62rem; } }
section { border: 1px solid #8886; border-radius: 1rem; padding: .3rem 1rem 1rem; }
h2 { font-size: 1.15rem; margin: .8rem 0 .3rem; overflow-wrap: anywhere; }
label { display: block; margin-top: .6rem; }
"""

_SCRIPT = r"""'use strict';
const TEXT = WORDS;
const lang = (navigator.languages || [navigator.language || '']).map(item => item.slice(0, 2).toLowerCase())
  .find(item => TEXT[item]) || 'en';
const say = {...TEXT.en, ...TEXT[lang]};
document.documentElement.lang = lang;
document.documentElement.dir = ['ar', 'fa', 'ur'].includes(lang) ? 'rtl' : 'ltr';
const at = id => document.getElementById(id);
const status = text => { at('status').textContent = text; };
let token = '';

function element(tag, text) {
  const item = document.createElement(tag);
  item.textContent = text;
  return item;
}

function retryKey() {
  let key = null;
  try { key = sessionStorage.getItem('retry'); } catch (error) { /* storage is refused */ }
  if (!key) {
    key = Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join('');
    try { sessionStorage.setItem('retry', key); } catch (error) { /* a reload then needs a new code */ }
  }
  return key;
}

async function post(path, body) {
  const answer = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body), credentials: 'omit', cache: 'no-store'});
  const data = await answer.json().catch(() => ({}));
  if (!answer.ok) throw Object.assign(new Error('refused'), {code: data.code});
  return data;
}

function field(form, name, limits, low, high) {
  const label = element('label', say[name]), input = document.createElement('input');
  Object.assign(input, {type: 'number', name, required: true, min: low, max: high, value: limits[name] ?? '', inputMode: 'numeric'});
  label.append(input);
  form.append(label);
  return input;
}

async function act(path, body, done) {
  status('…');
  for (const item of document.querySelectorAll('button')) item.disabled = true;
  try {
    show((await post(path, {token, ...body})).guests);
    status(done);
  } catch (error) {
    status(say.failed);
  }
  for (const item of document.querySelectorAll('button')) item.disabled = false;
}

function show(guests) {
  at('guests').replaceChildren(...guests.map(guest => {
    const box = element('section', ''), form = element('form', ''), size = Math.round(guest.used / 1e6).toLocaleString(lang);
    const name = guest.name.replace(/^Guest (\d+)$/, (all, number) => say.guest.replace('{number}', number));
    box.append(element('h2', name), element('p', say.mb + ': ' + size + (guest.limits.mb ? ' / ' + guest.limits.mb.toLocaleString(lang) : '')));
    if (guest.status !== 'active') box.append(element('p', say.paused));
    else if (guest.expires) box.append(element('p', say.until.replace('{date}', new Date(guest.expires * 1000).toLocaleDateString(lang))));
    const mb = field(form, 'mb', guest.limits, 50, 1000000), days = field(form, 'days', guest.limits, 1, 365);
    const devices = field(form, 'devices', guest.limits, 1, 100);
    form.append(element('button', say.change));
    form.addEventListener('submit', event => {
      event.preventDefault();
      if (window.confirm(say.confirm.replace('{name}', name)))
        act('/limits', {guest: guest.id, mb: mb.value, days: days.value, devices: devices.value}, say.changed);
    });
    box.append(form);
    if (guest.undo) {
      const undo = element('button', say.undo);
      undo.type = 'button';
      undo.addEventListener('click', () => act('/undo', {guest: guest.id}, say.undone));
      box.append(undo);
    }
    return box;
  }));
}

async function enter(code) {
  at('ask').hidden = true;
  status('…');
  try {
    const data = await post('/open', {code, retry: retryKey()});
    token = data.token;
    show(data.guests);
    at('done').hidden = false;
    status('');
  } catch (error) {
    status(say.failed);
    at('ask').hidden = false;
  }
}

at('title').textContent = document.title = say.title;
at('ask-label').textContent = say.ask;
at('send').textContent = say.send;
at('done').textContent = say.done;
at('done').addEventListener('click', async () => {
  await post('/done', {token}).catch(() => {});
  token = '';
  at('guests').replaceChildren();
  at('done').hidden = true;
  status(say.closed);
});
at('ask').addEventListener('submit', event => {
  event.preventDefault();
  if (at('code').value.trim()) enter(at('code').value.trim());
});
const given = location.hash.slice(1);
// Keep the code out of the history and of a shared address.
history.replaceState(null, '', location.pathname);
if (given) enter(given); else at('ask').hidden = false;
""".replace('WORDS', json.dumps(WORDS, ensure_ascii=False).replace('<', '\\u003c'))

_ASSETS = {
    '/': ('text/html; charset=utf-8', _PAGE.encode()),
    '/page.css': ('text/css; charset=utf-8', _STYLE.encode()),
    '/page.js': ('text/javascript; charset=utf-8', _SCRIPT.encode()),
}
