"""A small page of the home gateway on its own address: does this device go through the VPN, and if not, why?

It shows and changes nothing, brings nothing from outside and has no script. That a browser has opened it proves only that
both are in the same home. So the page carries two tiny pictures. The first one is on the address of the network adapter
inside the gateway (`profile.INSIDE`), and a device gets there only when the gateway is its router. The second one is there
too, but under a name that only the resolver of the gateway knows. Their arrival is the answer.

A site in the browser of a device must learn nothing here. The page answers only under its own addresses, so a name that a
site has pointed at them gets nothing, and a picture comes only for the word that stands in the page.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
from contextlib import suppress
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import secrets
import socketserver
import threading
import time

from proxy_workbench.base.i18n import tr
from proxy_workbench.unblock.nodes import profile
from .home_devices import country_name, delay_of, within


#: Seconds that an arrived picture counts, and that a browser gets to fetch it.
PROOF, PATIENCE = 60.0, 3.0
ROUTER, NAMES = '/router.gif', '/names.gif'
MOST, AT_ONCE = 256, 16
_PICTURE = base64.b64decode('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7')
_COLOURS = dict(good='#17803d', bad='#b42318', wait='#8a6100')


def answer(view, settings, address, gateway, *, router, names, waiting):
    """(tone, headline, further sentences) for this device. `router` and `names`: whether the pictures have arrived."""
    direct = within(address, settings['direct_devices'])
    kid = within(address, settings['kid_devices'])
    spare = within(address, profile.without(settings['direct_when_down'], settings['devices']))
    enter = tr(f'Впишите в настройках сети этого устройства шлюз {gateway} и DNS {gateway}.',
               f'Enter the gateway {gateway} and the DNS {gateway} in the network settings of this device.')
    past = tr('Это устройство идёт напрямую, мимо VPN. Так выбрано в настройке PW_VPN_DIRECT_DEVICES.',
              'This device goes directly, past the VPN. The setting PW_VPN_DIRECT_DEVICES says so.')
    listless = kid and not view['kids']         # Everything of this device is closed, whichever way it would go.
    closed = 'bad', tr('Интернет этого устройства пока закрыт.', 'The internet of this device is closed for now.'), [tr(
        'Включён детский режим, а список сайтов для взрослых ещё не загрузился. Программа пробует снова каждую минуту.',
        'Kids mode is on, and the list of sites for adults is not here yet. The program tries again every minute.')]
    if view['phase'] != 'connected':
        if listless and (direct or spare or settings['when_down'] == 'direct'):
            return closed
        last = tr('Программа сама ищет рабочий сервер. Здесь ничего нажимать не нужно.',
                  'The program looks for a working server by itself. There is nothing to press here.')
        if direct and view['spared']:
            return 'bad', past, []
        if direct and view['card'] and settings['when_down'] == 'closed':
            return 'bad', past, [tr(
                'Рабочего сервера сейчас нет, и до его появления шлюз не отвечает на вопросы об именах сайтов. Поэтому большинство '
                'сайтов не откроется, но то, что обходится без этого DNS, идёт напрямую.',
                'No server works now, and until one does the gateway answers no questions for names of sites. So most sites do not '
                'open, but whatever does without this DNS goes directly.')]
        if settings['when_down'] == 'direct' or spare and view['spared']:
            return 'bad', tr('Рабочего сервера сейчас нет. Это устройство идёт в интернет напрямую, без VPN.',
                             'No server works now. This device goes online directly, without the VPN.'), [last]
        if spare:
            return 'wait', tr('Рабочего сервера сейчас нет. Через несколько секунд это устройство пойдёт напрямую, без VPN.',
                              'No server works now. In a few seconds this device goes directly, without the VPN.'), [last]
        return 'bad', tr('Рабочего сервера сейчас нет. Интернет через этот шлюз закрыт, мимо VPN ничего не идёт.',
                         'No server works now. The internet through this gateway is closed, and nothing goes past the VPN.'), [last]
    if not router:
        if waiting:
            return 'wait', tr('Проверяю это устройство…', 'Checking this device…'), []
        return 'bad', tr('Это устройство не идёт через VPN: его шлюз другой.',
                         'This device does not go through the VPN: its gateway is another one.'), [enter]
    if listless:
        return closed
    notes = []
    if direct:
        tone, headline = 'bad', past
    else:
        tone, headline = 'good', tr('Это устройство идёт через VPN.', 'This device goes through the VPN.')
        if view['country']:
            headline = tr(f'Это устройство идёт через VPN, страна: {country_name(view["country"])}.',
                          f'This device goes through the VPN, country: {country_name(view["country"])}.')
        if delay_of(view):
            notes.append(tr(f'Задержка: {delay_of(view)} мс.', f'Delay: {delay_of(view)} ms.'))
        if settings['banks']:
            notes.append(tr('Банки, платёжные сервисы, кабинеты продавцов и госсервисы из нашего списка идут напрямую и видят '
                            'ваш настоящий адрес.',
                            'Banks, payment services, seller accounts and state services from our list go directly and see your '
                            'real address.'))
    if not names and not waiting:
        notes.append(tr(f'Но имена сайтов оно спрашивает не здесь. Впишите DNS {gateway} и выключите в браузере «Безопасный DNS».',
                        f'But it asks for the names of sites somewhere else. Enter the DNS {gateway} and switch off "Secure DNS" '
                        'in the browser.'))
    if kid:
        notes.append(tr('Детский режим включён: сайты для взрослых из списка закрыты.',
                        'Kids mode is on: the sites for adults on the list are closed.'))
    if view['ads']:
        notes.append(tr('Реклама и слежка из списка закрыты.', 'Ads and trackers on the list are closed.'))
    return tone, headline, notes


def _success():
    title = html.escape(tr('VPN работает', 'VPN is working'))
    steps = tr(('Устройство нашло шлюз', 'Шлюз ответил на запрос DNS', 'Шлюз подключён к VPN'),
               ('Device reached the gateway', 'Gateway answered the DNS query', 'Gateway connected to the VPN'))
    icon = ('<svg class="tv-ok" viewBox="0 0 64 48" width="64" height="48" aria-hidden="true">'
            '<rect x="3" y="5" width="48" height="32" rx="4" fill="none" stroke="currentColor" stroke-width="3"/>'
            '<path d="M19 42h16M27 37v5" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"/>'
            '<circle cx="46" cy="24" r="14" fill="#17803d"/>'
            '<path d="M39 24l5 5 9-10" fill="none" stroke="#fff" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>'
            '</svg>')
    return (f'<figure>{icon}<figcaption>{title}</figcaption><ol>'
            + ''.join(f'<li>{html.escape(step)}</li>' for step in steps) + '</ol></figure>')


def render(tone, headline, notes, address, word='', *, confirmed=False):
    """The whole page. The refresh is that of the browser, so it also works on an old TV."""
    title = tr('VPN на весь дом', 'VPN for the whole home')
    device = tr(f'Адрес этого устройства: {address}', f'The address of this device: {address}')
    rows = ''.join(f'<p>{html.escape(note)}</p>' for note in notes)
    pictures = ''.join(f'<img src="http://{place}?{word}" alt="" width="1" height="1">' for place in (
        profile.INSIDE + ROUTER, profile.INSIDE_NAME + NAMES))
    return (f'<!doctype html><html lang="{tr("ru", "en")}"><head><meta charset="utf-8">'
            f'<meta http-equiv="refresh" content="{4 if tone == "wait" else 15}">'
            '<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark">'
            f'<title>{html.escape(title)}</title><style>body{{font:1.25rem/1.5 system-ui,sans-serif;max-width:38rem;'
            'margin:8vh auto;padding:0 1.25rem}h1{font-size:1.1rem;font-weight:600;opacity:.75}'
            f'h2{{font-size:1.9rem;line-height:1.25;border-left:.4rem solid {_COLOURS[tone]};padding-left:1rem}}'
            'figure{margin:1rem 0;padding:1rem;border:2px solid #17803d;border-radius:1rem}'
            'svg.tv-ok{display:block;float:left;width:4rem;height:3rem;margin:0 1rem .5rem 0}'
            'figcaption{font-size:1.35rem;font-weight:700}ol{clear:both;margin:.5rem 0 0;padding-left:1.5rem}'
            'small{opacity:.75}img{position:absolute}</style></head>'
            f'<body><h1>{html.escape(title)}</h1>{_success() if confirmed and tone == "good" else ""}'
            f'<h2>{html.escape(headline)}</h2>{rows}'
            f'<p><small>{html.escape(device)}</small></p>{pictures}</body></html>').encode()


class Page(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows a second program could take the same port unnoticed.
    allow_reuse_address = os.name != 'nt'
    # That of HTTPServer asks the network for the name of this computer.
    server_bind = socketserver.TCPServer.server_bind

    def __init__(self, view, settings, allowed, gateway, port, *, host='0.0.0.0', inside=profile.INSIDE, clock=time.monotonic):
        self._view, self.settings, self.allowed, self.gateway = view, settings, allowed, gateway
        self.inside, self._clock = inside, clock
        self._lock, self._asking, self._came, self._cached = threading.Lock(), threading.Lock(), {}, (-1e9, None)
        self._room, self._secret = threading.BoundedSemaphore(AT_ONCE), secrets.token_bytes(16)
        self.names = frozenset({gateway, inside, profile.INSIDE_NAME})
        super().__init__((host, port), _Handler)

    def came(self, address, what):
        """Remember that this device has fetched `what`. Returns since when it is known, for the first page."""
        with self._lock:
            now = self._clock()
            for key in [key for key, (_, last) in self._came.items() if now - last > PROOF]:
                del self._came[key]
            if len(self._came) >= MOST and (address, what) not in self._came:
                return now
            first, _ = self._came.get((address, what), (now, now))
            self._came[address, what] = first, now
            return first

    def has(self, address, what):
        with self._lock:
            return self._clock() - self._came.get((address, what), (0, -1e9))[1] <= PROOF

    def view(self):
        """What the gateway knows, asked at most once a second however many devices look."""
        with self._asking:
            at, found = self._cached
            if self._clock() - at > 1:
                found = self._view()
                self._cached = self._clock(), found
            return found

    def text(self, address):
        waiting = self._clock() - self.came(address, 'page') < PATIENCE
        router, names = self.has(address, ROUTER), self.has(address, NAMES)
        tone, headline, notes = answer(self.view(), self.settings, address, self.gateway, waiting=waiting,
                                       router=router, names=names)
        return render(tone, headline, notes, address, self.word(address), confirmed=router and names)

    def word(self, address):
        """What only the page of this device knows, for as long as the gateway runs."""
        return hmac.new(self._secret, address.encode(), hashlib.sha256).hexdigest()[:24]

    def verify_request(self, request, client_address):
        """The wall of the gateway refuses the others already. Where it could not be built this still does."""
        return within(client_address[0], self.allowed) and self._room.acquire(blocking=False)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._room.release()

    def handle_error(self, request, client_address):
        """A browser that has gone away is no news, and the log names no device."""

    def close(self):
        self.shutdown()
        self.server_close()


class _Handler(BaseHTTPRequestHandler):
    timeout = 10
    server_version, sys_version = 'gateway', ''

    def log_message(self, *_):
        pass

    def do_GET(self):
        device, (path, _, word) = self.client_address[0], self.path.partition('?')
        host = self.headers.get('Host', '').lower().removesuffix(':80')
        if path in (ROUTER, NAMES):
            # The name counts only with the right question, and both only on the inner address.
            if self.connection.getsockname()[0] == self.server.inside and host == (
                    self.server.inside if path == ROUTER else profile.INSIDE_NAME) and hmac.compare_digest(
                    word.encode(), self.server.word(device).encode()):
                self.server.came(device, path)
                return self._send(200, 'image/gif', _PICTURE)
        elif path == '/' and host in self.server.names:
            try:
                return self._send(200, 'text/html; charset=utf-8', self.server.text(device))
            except Exception:                   # The connection is being replaced at this very moment.
                return self._send(503, 'text/plain; charset=utf-8', tr(
                    'Подождите минуту и обновите страницу.', 'Wait a minute and load the page again.').encode())
        self._send(404, 'text/plain; charset=utf-8', b'404')

    do_HEAD = do_GET

    def _send(self, status, kind, body):
        with suppress(OSError):
            self.send_response(status)
            for name, value in (('Content-Type', kind), ('Content-Length', str(len(body))), ('Cache-Control', 'no-store'),
                                ('X-Content-Type-Options', 'nosniff'), ('Referrer-Policy', 'no-referrer'),
                                ('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; img-src "
                                                            f"http://{profile.INSIDE} http://{profile.INSIDE_NAME}; "
                                                            "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")):
                self.send_header(name, value)
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(body)


def serve(view, settings, allowed, gateway, port):
    """Start the page in a thread of its own. None when the port is taken or not allowed."""
    try:
        page = Page(view, settings, allowed, gateway, port)
    except OSError:
        return None
    threading.Thread(target=page.serve_forever, name='gateway-page', daemon=True).start()
    return page
