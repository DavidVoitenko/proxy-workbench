"""Give installers and keys to devices in the same Wi-Fi or behind a phone's hotspot.

`share_page.SharePage` delivers keys to one phone. This page adds what a whole
installer needs: files are streamed from the disk, a broken download continues, each
file shows its size, checksum and origin, and a chosen number of people can use the
code. After that, or when the time is over, the listener closes.

`network_state` tells whether strangers may share the network. A page never starts in
a public one until the person has seen the warning. "Unknown" is an answer too: the
password of a cafe is on its wall, and no system can tell that.

The certificate belongs to the page itself, so browsers warn about it. It hides the
keys from people who only listen. Someone who controls the network could still answer
instead of this computer: `fingerprint` is there to compare, and an encrypted
`.pwopen` or `pool.pwb` stays closed to everyone without the password.
"""
from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass, field, replace
import hmac
import ipaddress
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from urllib.parse import quote

from . import handoff, share, share_page
from ..nodes.model import UnblockError


MINUTES = 15
MAX_PEOPLE = 20
TRIES = 4                               # each person may receive every file this many times
LONGEST = 30 * 60                       # seconds a running download may outlive the page
_STALL = 120                            # a phone stops reading while it asks "Download this file?"
_BLOCK = 64 << 10
_SLOTS = 24
_PIECES = 64                            # a phone asks for a handful of parts, more are not remembered
_IPHONE = ipaddress.ip_network('172.20.10.0/28')
#: Lists of checksums. Nobody starts them, so they need no origin.
_NOTES = re.compile(r'sha256sums.*|.+\.(?:sha256|manifest\.json)|updates\.json', re.I)
_MIME = {'.apk': 'application/vnd.android.package-archive', '.dmg': 'application/x-apple-diskimage',
         '.zip': 'application/zip', '.mobileconfig': 'application/x-apple-aspen-config'}


# --- The network ---------------------------------------------------------------

def _run(command):
    """Output of a system tool that only reads. None when it is absent, slow or fails."""
    flags = {'creationflags': 0x08000000} if sys.platform == 'win32' else {}        # CREATE_NO_WINDOW
    try:
        done = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              timeout=6, env=dict(os.environ, LC_ALL='C'), check=True, **flags)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout[:1 << 20].decode('utf-8', 'replace')


def _wifi_macos(interface):
    """CoreWLAN's `security` of the current network. It needs no location permission."""
    from contextlib import ExitStack
    import ctypes

    from proxy_workbench.network.trusted.networks_macos import _Reader
    from proxy_workbench.vpn.exits import VpnError

    try:
        with ExitStack() as resources:
            reader = _Reader(resources)
            wifi = reader._send(reader.client, b'interfaceWithName:', reader._cf(interface))
            if not wifi or not reader._send(wifi, b'powerOn', returns=ctypes.c_bool):
                return None
            value = reader._send(wifi, b'security', returns=ctypes.c_long)
    except (VpnError, OSError, ValueError, TypeError, AttributeError, ctypes.ArgumentError):
        return None
    # CWSecurity: 0 none, 14 and 15 OWE (encrypted, but open to everyone), 6 to 10 and 12 enterprise.
    return 'open_wifi' if value in (0, 14, 15) else 'managed_network' if value in (6, 7, 8, 9, 10, 12) else None


def _wifi_linux(interface):
    tool = shutil.which('nmcli')
    text = tool and _run([tool, '--terse', '--fields', 'IN-USE,SECURITY', 'device', 'wifi', 'list',
                          'ifname', interface, '--rescan', 'no'])
    for line in (text or '').splitlines():
        used, _, security = line.partition(':')
        if used == '*':
            words = security.split()
            return ('open_wifi' if not words or set(words) <= {'--', 'OWE', 'OWE-TM'} else
                    'managed_network' if '802.1X' in words else None)
    return None


def _category_windows(address):
    """Windows keeps `Public` or `Private` for every network. In a public one it also blocks the page."""
    tool = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'WindowsPowerShell', 'v1.0',
                        'powershell.exe')
    address = str(ipaddress.IPv4Address(address))           # the only outside text in the command
    # The name and not the number: the hotspot of this computer has no category, and [int]$null is 0, "Public".
    text = _run([tool, '-NoProfile', '-NonInteractive', '-Command',
                 f"(Get-NetConnectionProfile -InterfaceIndex (Get-NetIPAddress -IPAddress '{address}')"
                 '.InterfaceIndex).NetworkCategory'])
    return 'marked_public' if (text or '').strip() == 'Public' else None


def _signal(address, interface):
    if sys.platform == 'win32':
        return _category_windows(address)
    if not interface:
        return None
    return {'darwin': _wifi_macos, 'linux': _wifi_linux}.get(sys.platform, lambda _: None)(interface)


def network_state(address, network, interface='', *, signal=_signal) -> dict:
    """`kind` is `public`, `hotspot` (an iPhone's), `unknown` or `local`, `reasons` are codes for the text.

    open_wifi        no password: anyone nearby is in this network
    managed_network  accounts of a company or a university: not a home network
    large_network    more than 1022 addresses: a hotel, an airport, a campus
    marked_public    Windows treats it as public and its firewall may stop the phone
    """
    if ipaddress.ip_address(address).is_loopback:
        return dict(kind='local', reasons=[])
    network = ipaddress.ip_network(network, strict=False)
    reasons = [signal(address, interface)] + ['large_network' if network.prefixlen < 22 else None]
    reasons = [reason for reason in reasons if reason]
    kind = 'public' if reasons else 'hotspot' if network == _IPHONE else 'unknown'
    return dict(kind=kind, reasons=reasons)


def networks() -> list:
    """The places a page can be opened at, the main one first, each with `network_state`."""
    return [dict(row, **network_state(row['host'], row['network'], row['name'])) for row in share_page.addresses()]


def wifi_qr(name, password=None) -> str:
    """The text of the QR code that joins a hotspot, understood by Android 10 and iOS 11 cameras."""
    def escape(value):
        return re.sub(r'([\\;,":])', r'\\\1', value)

    for value, low, high in ((name, 1, 32), (password, 8, 63)):
        if value is None and low == 8:
            continue
        if type(value) is not str or not low <= len(value.encode()) <= high or not value.isprintable():
            raise UnblockError('invalid_wifi')
    return (f'WIFI:T:WPA;S:{escape(name)};P:{escape(password)};;' if password is not None
            else f'WIFI:T:nopass;S:{escape(name)};;')


# --- The server ----------------------------------------------------------------

def system_of(name) -> str:
    """Whom a file is for: a system, `keys` or `other`."""
    text = name.lower()
    if _NOTES.fullmatch(text):
        return 'other'
    if text.endswith(('.pwopen', '.pwb', '.conf', '.yaml', '.txt', '.json', '.mobileconfig')):
        return 'keys'
    for system, marks in (('android', ('.apk', 'android')), ('windows', ('.exe', '.msi', 'windows')),
                          ('macos', ('.dmg', '.pkg', 'macos', 'darwin')), ('linux', ('.appimage', '.deb', 'linux'))):
        if any(mark in text if mark[0] != '.' else text.endswith(mark) for mark in marks):
            return system
    return 'other'


def _mime(name):
    return _MIME.get(os.path.splitext(name.lower())[1], handoff.MIME)


@dataclass
class _Guest:
    """One person: the device that gave the code and what it may still receive."""

    peer: str
    retry: bytes = field(repr=False)
    token: str = field(repr=False)
    left: list                          # bytes for each file
    parts: list                         # for each file: what has left, see `_joined`
    taken: set = field(default_factory=set)
    done: bool = False


def _joined(parts):
    """The parts of a file that have left, with neighbours put together. Each is its start, the end of what has
    left and the end of the block that broke on the way: only the phone knows how much of that block came, and
    it continues from there."""
    result = []
    for start, sent, tried in sorted(parts):
        if result and start <= max(result[-1]):
            first, done, broken = result[-1]
            result[-1] = first, max(done, sent), max(broken, tried)
        else:
            result.append((start, sent, tried))
    return result


class _Server(share_page._Server):
    def __init__(self, page, address):
        super().__init__(page, address)
        self.RequestHandlerClass = _Handler
        self._slots = threading.BoundedSemaphore(_SLOTS)

    def drain(self, seconds=2):
        deadline = time.monotonic() + seconds
        for _ in range(_SLOTS):
            self._slots.acquire(timeout=max(0, deadline - time.monotonic()))


class _Handler(share_page._Handler):
    """`do_POST` with its checks of size, type, Host and Origin comes from `share_page`."""

    protocol_version = 'HTTP/1.1'       # Chrome and Firefox never continue a download from an HTTP/1.0 server

    def do_GET(self):
        page = self.server.page
        if not self._known_host():
            return self._send(421)
        if self.path in _ASSETS:
            mime, body = _ASSETS[self.path]
            return self._send(200, body, mime)
        found = page._find(self.path, self.client_address[0])
        if found is None:
            return self._send(404)
        guest, index, item = found
        start, stop = self._range(item)
        if start is None:
            return self._send(416, extra=[('Content-Range', f'bytes */{item.size}')])
        if self.command == 'HEAD':
            return self._head(item, start, stop)
        if not page._begin(guest, index, stop - start):
            return self._send(429)
        sent = tried = start
        try:
            sent, tried = self._stream(item, start, stop)
        finally:
            page._finish(guest, index, start, sent, tried, stop)

    do_HEAD = do_GET

    def _range(self, item):
        """One range, so that a phone continues a broken download. Anything else gets the whole file."""
        match = re.fullmatch(r'bytes=(\d{1,15})-(\d{0,15})', self.headers.get('Range', ''), re.ASCII)
        if not match or self.headers.get('If-Range', _tag(item)) != _tag(item):
            return 0, item.size
        start, stop = int(match[1]), int(match[2]) + 1 if match[2] else item.size
        return (start, min(stop, item.size)) if start < min(stop, item.size) else (None, None)

    def _head(self, item, start, stop):
        part = stop - start != item.size
        self.send_response(206 if part else 200)
        headers = [('Content-Type', _mime(item.name)), ('Content-Length', str(stop - start)), ('ETag', _tag(item)),
                   ('Accept-Ranges', 'bytes'), ('Cache-Control', 'no-store'), ('Referrer-Policy', 'no-referrer'),
                   ('X-Content-Type-Options', 'nosniff'), ('Content-Security-Policy', share_page._POLICY),
                   ('Connection', 'close')]
        if part:
            headers.append(('Content-Range', f'bytes {start}-{stop - 1}/{item.size}'))
        if not item.name.endswith('.mobileconfig'):         # Safari installs a profile only from a page
            headers.append(('Content-Disposition', f'attachment; filename="{item.name}"'))
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()

    def _stream(self, item, start, stop):
        """Where the last block that has left ends, and the last one that was tried.

        A file that changes meanwhile is cut short, never completed."""
        sent = tried = start
        with suppress(OSError):         # the phone went away, it may come back for the rest
            try:
                stream = item.open()
            except UnblockError:
                self._send(410)
                return sent, tried
            with stream:
                self.connection.settimeout(_STALL)
                self._head(item, start, stop)
                stream.seek(start)
                while sent < stop:
                    block = stream.read(min(_BLOCK, stop - sent))
                    if (not block or self.server.page._cut.is_set()
                            or sent + len(block) == stop and not item.unchanged(stream)):
                        break
                    tried = sent + len(block)
                    self.wfile.write(block)
                    sent = tried
        return sent, tried


def _tag(item):
    return f'"{item.sha256}"'


class HandoffPage(share_page.SharePage):
    """Serve files, keys as a `share.Export`, or both, to `people` devices.

    `files` are paths, `share.File` or `handoff.Item`. Read `warnings` before `start()`:
    codes to show, `public_network` among them stops the start until `accept_public`.
    """

    def __init__(self, files=(), *, export=None, title=share.TITLE, host=None, network=None, port=0,
                 minutes=MINUTES, people=1, accept_public=False, clock=time.monotonic, look=network_state):
        if type(people) is not int or not 1 <= people <= MAX_PEOPLE:
            raise UnblockError('invalid_limit')
        files, interface = tuple(files), ''
        if len(files) + bool(export and export.file and not export.links) > 8:
            raise UnblockError('too_many_files')
        # The interface is needed even when the caller names the address: it says whether the Wi-Fi is open.
        rows = [row for row in share_page.addresses() if host in (None, row['host'])]
        if rows:
            host, network, interface = rows[0]['host'], network or rows[0]['network'], rows[0]['name']
        super().__init__(export, files=files, title=title, host=host, network=network, port=port, minutes=minutes,
                         clock=clock)
        self._files = list(handoff.inspect_files(self._files))
        handoff._refuse_altered(self._files)
        self._people, self._accept_public = people, accept_public
        self._guests, self._active, self._resume, self._cut = [], 0, 0.0, threading.Event()
        self.network = look(self._host, str(self._network), interface)
        self.warnings = [{'public': 'public_network', 'unknown': 'network_unknown'}[self.network['kind']]
                         ] if self.network['kind'] in ('public', 'unknown') else []
        if any(not item.verdict.verified and system_of(item.name) != 'keys' and not _NOTES.fullmatch(item.name)
               for item in self._files):
            self.warnings.append('unverified_file')

    def __repr__(self):
        return f'HandoffPage({self._state})'

    # --- The owner's side ---

    def start(self):
        if self.network['kind'] == 'public' and not self._accept_public:
            raise UnblockError('public_network', ', '.join(self.network['reasons']))
        with self._lock:
            if self._state != 'ready':
                raise UnblockError('already_started')
            self._tls, self.fingerprint = share_page._own_certificate(self._host)
            try:
                server = self._server = _Server(self, (self._host, self._port))
            except OSError:
                raise UnblockError('port_unavailable') from None
            self._port = server.server_port
            self._state, self._deadline = 'waiting', self._clock() + 60 * self._minutes
        for target, arguments in ((server.serve_forever, (.05,)), (self._watch, ())):
            threading.Thread(target=target, args=arguments, name='pwb-handoff-page', daemon=True).start()
        return self

    def status(self) -> dict:
        """Safe for the interface: no code, keys or links."""
        result = super().status()
        with self._lock:
            result.update(people=self._people, used=len(self._guests), downloading=self._active,
                          guests=[dict(device=guest.peer, files=len(guest.taken), done=guest.done)
                                  for guest in self._guests], warnings=list(self.warnings), network=self.network)
        return result

    # --- The other side ---

    def _open(self, code, retry, peer):
        with self._lock:
            if self._state not in ('waiting', 'opened') or self._clock() >= self._deadline:
                raise UnblockError('expired')
            if self._wrong.get(peer, 0) >= share_page._WRONG_PER_DEVICE:
                raise UnblockError('too_many_attempts')
            given, wanted = (share_page._normal(text).encode() for text in (code, self._code))
            if len(retry) < 16 or not hmac.compare_digest(given, wanted):
                self._wrong[peer] = self._wrong.get(peer, 0) + 1
                raise UnblockError('wrong_code')
            # The same page asks again after a lost answer or a reload. That is not a new person.
            guest = next((item for item in self._guests if item.peer == peer
                          and hmac.compare_digest(item.retry, retry.encode())), None)
            if guest is None:
                if len(self._guests) >= self._people:
                    raise UnblockError('limit_reached')
                guest = _Guest(peer, retry.encode(), secrets.token_urlsafe(24),
                               [TRIES * item.size for item in self._files], [[] for _ in self._files])
                self._guests.append(guest)
                self._state, self._peer = 'opened', peer
                self._deadline = max(self._deadline, self._clock() + share_page.HOLD)
            return self._payload(guest)

    def _payload(self, guest):
        result = super()._payload()
        files = [dict(item.public(), system=system_of(item.name), url=f'/f/{guest.token}/{index}/{quote(item.name)}')
                 for index, item in enumerate(self._files)]
        return dict(result, token=guest.token, files=files, last=not files)

    def _guest(self, token, peer):
        return next((guest for guest in self._guests if guest.peer == peer
                     and hmac.compare_digest(guest.token.encode(), token.encode())), None)

    def _find(self, path, peer):
        parts = path.split('/')
        if len(parts) != 5 or parts[1] != 'f' or not re.fullmatch('[0-9]', parts[3], re.ASCII):
            return None
        with self._lock:
            guest, index = self._guest(parts[2], peer), int(parts[3])
            over = self._clock() >= max(self._deadline, self._resume)
            if self._state != 'opened' or guest is None or over or index >= len(self._files):
                return None
            return guest, index, self._files[index]

    def _begin(self, guest, index, size):
        """Reserve the bytes before they are sent, so parallel requests cannot pass the limit."""
        with self._lock:
            if guest.left[index] < size:
                return False
            guest.left[index] -= size
            self._active += 1
            return True

    def _finish(self, guest, index, start, sent, tried, stop):
        """Give back what was reserved and never tried, so that a weak signal does not use up the limit."""
        with self._lock:
            self._active -= 1
            guest.left[index] += stop - tried
            if self._state != 'opened' or tried == start:
                return
            parts = guest.parts[index] = _joined([*guest.parts[index], (start, sent, tried)])[:_PIECES]
            if parts[0][:2] == (0, self._files[index].size):
                guest.taken.add(index)
                self._received |= len(guest.taken) == len(self._files)
                self._settle(share_page.GRACE)
            elif sent < stop and not guest.done:    # time to continue, but not for new people and not for ever
                self._resume = min(self._clock() + share_page.HOLD, self._deadline + LONGEST)

    def _done(self, token, peer):
        with self._lock:
            guest = self._guest(token, peer) if self._state == 'opened' else None
            if guest is None:
                raise UnblockError('denied')
            guest.done = self._received = True
            self._settle(0)
        return {'closed': True}

    def _settle(self, pause):
        """Nobody else may come and everybody has everything: close soon."""
        if len(self._guests) >= self._people and all(
                guest.done or self._files and len(guest.taken) == len(self._files) for guest in self._guests):
            self._deadline, self._resume = min(self._deadline, self._clock() + pause), 0.0

    def _watch(self):
        while not self._stop.wait(.1):
            with self._lock:
                now, locked = self._clock(), sum(self._wrong.values()) >= share_page._WRONG_TOTAL
                # New requests stop at the deadline. A download that already runs may end.
                over = now >= max(self._resume, self._deadline + (LONGEST if self._active else 0))
            if locked or over:
                self._end('locked' if locked else 'expired')

    def _end(self, state):
        self._cut.set()
        with self._lock:                # the counts stay for the report, the access does not
            self._guests = [replace(guest, retry=b'', token=secrets.token_urlsafe(24)) for guest in self._guests]
        super()._end(state)


# --- The page ------------------------------------------------------------------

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
<p id="status" role="status"></p>
<form id="ask" hidden>
<label for="code" id="ask-label"></label>
<input id="code" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="16">
<button id="send" class="main"></button>
</form>
<section id="result" hidden></section>
<noscript>JavaScript is required to receive the files.</noscript>
</main>
<script src="/page.js"></script>
</body>
</html>
"""

_STYLE = share_page._STYLE + """.note { font-size: .9rem; opacity: .85; }
.warn { border-left: .25rem solid #d08a00; padding-left: .7rem; }
code { font: 12px/1.4 ui-monospace, monospace; overflow-wrap: anywhere; }
summary { cursor: pointer; padding: .5rem 0; }
"""

_SCRIPT = r"""'use strict';
const TEXT = {
  en: {ask: 'Enter the code from the other device', send: 'Continue', wait: 'Connecting…',
    ready: 'Choose what to download.',
    expired: 'The time is over. Ask for a new code.', wrong_code: 'Wrong code. Try again.',
    too_many_attempts: 'Too many wrong codes. Ask for a new page.',
    limit_reached: 'This code has already been used by as many people as allowed. Ask for a new one.',
    failed: 'The other device does not answer. Check that both are on the same Wi-Fi or hotspot.',
    app: '1. The application', keys: '2. Your keys', only_keys: 'Your keys', other: 'Other files',
    download: 'Download', none: 'There is no application for this device here.',
    ios: 'An iPhone installs applications only from the App Store. Take the keys and use an application from there.',
    android: 'Open the downloaded file. Android asks whether this browser may install applications: '
      + 'allow it for this file, then turn the permission off again.',
    windows: 'Open the downloaded file. If Windows warns about it, stop and compare the checksum below '
      + 'with the sender.',
    macos: 'Open the downloaded file. If macOS warns about it, stop and compare the checksum below '
      + 'with the sender.',
    linux: 'Allow the downloaded file to run in its properties, then open it.',
    good: 'Matches the official release {v}, as checked by the sending device.',
    core: 'Matches the official Mihomo {v}, as checked by the sending device.',
    bad: 'Nobody has confirmed that this file is official. Ask the sender where it comes from.',
    locked: 'The file with the keys is encrypted. Ask for the password in person or by phone, '
      + 'not in the chat the file came from.',
    sums: 'Checksums (SHA-256)', copy: 'Copy the keys', copied: 'Copied. Open the application and paste.',
    manual: 'Select the text and copy it yourself.', add: 'Open in', install: 'Install',
    keep: 'The keys open your access. Do not send a screenshot of this page to anyone.',
    done: 'I have everything', closed: 'Finished. You can close this page.'},
  ru: {ask: 'Введите код с другого устройства', send: 'Продолжить', wait: 'Подключаемся…',
    ready: 'Выберите, что скачать.',
    expired: 'Время вышло. Попросите новый код.', wrong_code: 'Код не подошёл. Попробуйте ещё раз.',
    too_many_attempts: 'Слишком много неверных кодов. Попросите открыть новую страницу.',
    limit_reached: 'Этим кодом уже воспользовалось столько людей, сколько разрешено. Попросите новый.',
    failed: 'Другое устройство не отвечает. Проверьте, что оба в одной сети Wi-Fi или точке доступа.',
    app: '1. Приложение', keys: '2. Ваши ключи', only_keys: 'Ваши ключи', other: 'Другие файлы',
    download: 'Скачать', none: 'Здесь нет приложения для этого устройства.',
    ios: 'На iPhone приложения ставятся только из App Store. Возьмите ключи и приложение оттуда.',
    android: 'Откройте скачанный файл. Android спросит, можно ли этому браузеру устанавливать приложения: '
      + 'разрешите для этого файла, а потом снова выключите разрешение.',
    windows: 'Откройте скачанный файл. Если Windows предупреждает о нём, остановитесь и сверьте сумму ниже '
      + 'с тем, кто прислал файл.',
    macos: 'Откройте скачанный файл. Если macOS предупреждает о нём, остановитесь и сверьте сумму ниже '
      + 'с тем, кто прислал файл.',
    linux: 'В свойствах скачанного файла разрешите запуск, затем откройте его.',
    good: 'Совпадает с официальным выпуском {v}: это проверило устройство отправителя.',
    core: 'Совпадает с официальным Mihomo {v}: это проверило устройство отправителя.',
    bad: 'Никто не подтвердил, что этот файл официальный. Спросите у отправителя, откуда он.',
    locked: 'Файл с ключами зашифрован. Пароль спросите лично или по телефону, а не в чате, откуда пришёл файл.',
    sums: 'Контрольные суммы (SHA-256)', copy: 'Скопировать ключи',
    copied: 'Скопировано. Откройте приложение и вставьте.', manual: 'Выделите текст и скопируйте его вручную.',
    add: 'Открыть в', install: 'Установить',
    keep: 'Ключи открывают ваш доступ. Никому не отправляйте снимок этой страницы.',
    done: 'Всё скачано', closed: 'Готово. Страницу можно закрыть.'}
};
const lang = /^(ru|be)/i.test(navigator.language || '') ? 'ru' : 'en';
const say = TEXT[lang];
document.documentElement.lang = lang;
const at = id => document.getElementById(id);
const agent = navigator.userAgent;
const system = /iPhone|iPad|iPod/.test(agent) || (/Macintosh/.test(agent) && navigator.maxTouchPoints > 1) ? 'ios'
  : /Android/.test(agent) ? 'android' : /Windows/.test(agent) ? 'windows' : /Macintosh/.test(agent) ? 'macos'
  : /Linux/.test(agent) ? 'linux' : 'other';
const status = text => { at('status').textContent = text; };

// This tab only, so that a reload while the page is open does not need a new code.
const memory = {
  get(name) { try { return sessionStorage.getItem(name); } catch (error) { return null; } },
  set(name, value) { try { sessionStorage.setItem(name, value); } catch (error) { /* storage is refused */ } }
};

function retryKey() {
  let key = memory.get('retry');
  if (!key) {
    key = Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join('');
    memory.set('retry', key);
  }
  return key;
}

async function post(path, body) {
  const answer = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body), credentials: 'omit', cache: 'no-store'});
  const data = await answer.json().catch(() => ({}));
  if (!answer.ok) throw Object.assign(new Error('refused'), {code: data.code || 'failed'});
  return data;
}

function element(tag, text, kind) {
  const item = document.createElement(tag);
  item.textContent = text;
  if (kind) item.className = kind;
  return item;
}

function link(text, url, kind) {
  const item = element('a', text, 'button' + (kind ? ' ' + kind : ''));
  item.href = url;
  item.rel = 'noreferrer';
  return item;
}

function button(text, action, kind) {
  const item = element('button', text, kind);
  item.type = 'button';
  item.addEventListener('click', () => action(item));
  return item;
}

// Where the application comes from. The other side sends this only while its owner leaves the sign on.
function sign(project) {
  const item = element('footer', ''), place = element('a', project.url.replace('https://', ''));
  place.href = project.url;
  place.target = '_blank';
  place.rel = 'noopener noreferrer';
  item.append(element('p', project.text[lang] || project.text.en), place);
  return item;
}

const size = bytes => bytes < 1024 ? bytes + ' B' : bytes < 1048576 ? Math.ceil(bytes / 1024) + ' KB'
  : (bytes / 1048576).toFixed(bytes < 10485760 ? 1 : 0) + ' MB';

function row(box, file, kind) {
  box.append(link(say.download + ' ' + file.name + ' · ' + size(file.size), file.url, kind));
  if (file.system === 'keys') return;
  const text = file.status === 'core' ? say.core : file.verified ? say.good : say.bad;
  box.append(element('p', text.replace('{v}', file.version || ''), file.verified ? 'note' : 'note warn'));
}

async function copy(area) {
  try {
    await navigator.clipboard.writeText(area.value);
    return true;
  } catch (error) {
    area.focus();
    area.select();
    try { return document.execCommand('copy'); } catch (failure) { return false; }
  }
}

function showKeys(box, data, files) {
  const store = data.install.find(item => item[0] === (['ios', 'android'].includes(system) ? system : 'desktop'));
  if (data.client && store) box.append(link(say.install + ' ' + data.client, store[1]));
  if (data.deeplink && (!data.deeplink.systems || data.deeplink.systems.includes(system)))
    box.append(link(say.add + ' ' + data.client, data.deeplink.url, 'main'));
  if (data.links.length) {
    const area = element('textarea', data.links.join('\n'));
    area.readOnly = true;
    box.append(button(say.copy, async () => status(await copy(area) ? say.copied : say.manual)), area);
  }
  for (const file of files) row(box, file);
  if (files.some(file => /\.(pwopen|pwb)$/.test(file.name))) box.append(element('p', say.locked, 'note'));
  box.append(element('p', say.keep, 'note'));
}

// The Android application opens .pwb, the one for computers .pwopen. An iPhone needs the text.
function forThisDevice(file, data) {
  const kind = (/\.(pwb|pwopen)$/.exec(file.name) || [])[1];
  if (!kind) return true;
  if (system === 'ios') return !data.links.length;
  const other = kind === 'pwb' ? '.pwopen' : '.pwb';
  return (kind === 'pwb') === (system === 'android') || !data.files.some(item => item.name.endsWith(other));
}

function show(data) {
  const box = at('result');
  at('title').textContent = data.client || data.title;
  box.replaceChildren();
  const keys = data.files.filter(file => file.system === 'keys' && forThisDevice(file, data));
  const mine = data.files.filter(file => file.system === system && system !== 'other');
  const rest = data.files.filter(file => !keys.includes(file) && !mine.includes(file));
  const programs = data.files.some(file => !['keys', 'other'].includes(file.system));
  if (programs) {
    box.append(element('h2', say.app));
    for (const file of mine) row(box, file, 'main');
    box.append(element('p', mine.length || system === 'ios' ? say[system] : say.none, 'note'));
  }
  if (keys.length || data.links.length || data.deeplink) {
    box.append(element('h2', programs ? say.keys : say.only_keys));
    showKeys(box, data, keys);
  }
  if (rest.length) {
    const more = element('details', '');
    more.open = !box.children.length;       // nothing else to choose from
    more.append(element('summary', say.other));
    for (const file of rest) row(more, file);
    box.append(more);
  }
  if (data.files.length) {
    const sums = element('details', '');
    sums.append(element('summary', say.sums));
    for (const file of data.files) sums.append(element('p', file.name, 'note'), element('code', file.sha256));
    box.append(sums);
  }
  const finish = () => post('/done', {token: data.token}).then(() => true, () => false);
  if (data.last) {
    finish();
  } else {
    box.append(button(say.done, async item => {
      item.disabled = true;
      await finish();
      item.remove();
      status(say.closed);
    }));
  }
  if (data.sign) box.append(sign(data.sign));
  box.hidden = false;
  status(say.ready);
}

async function receive(code) {
  at('ask').hidden = true;
  status(say.wait);
  try {
    const data = await post('/open', {code, retry: retryKey()});
    memory.set('code', code);
    show(data);
  } catch (error) {
    status(say[error.code] || say.failed);
    if (!error.code || error.code === 'wrong_code') at('ask').hidden = false;
  }
}

at('ask-label').textContent = say.ask;
at('send').textContent = say.send;
at('ask').addEventListener('submit', event => {
  event.preventDefault();
  if (at('code').value.trim()) receive(at('code').value.trim());
});
const given = location.hash.slice(1) || memory.get('code');
// Keep the code out of the history and of a shared address.
history.replaceState(null, '', location.pathname);
if (given) receive(given); else at('ask').hidden = false;
"""

_ASSETS = {
    '/': ('text/html; charset=utf-8', _PAGE.encode()),
    '/page.css': ('text/css; charset=utf-8', _STYLE.encode()),
    '/page.js': ('text/javascript; charset=utf-8', _SCRIPT.encode()),
}
