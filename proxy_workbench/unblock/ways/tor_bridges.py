"""Tor bridges: pasted lines, the Tor Project's Circumvention Settings and transport programs.

A bridge line is personal: whoever reads it can block the bridge. It leaves
this module only through `Bridge.line`, never through errors, repr or `public()`.

The settings service answers over HTTPS at `MOAT`. Its own address is often
blocked, so `Front` reaches it the way Tor Browser does, through the meek
transport of a program that the person already has.
"""
from __future__ import annotations

import base64
from collections import deque
from dataclasses import dataclass, field
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import struct
import subprocess
import tempfile
import threading
import time
from urllib.parse import urlsplit

import httpx

from ..nodes.model import UnblockError, port


MOAT = 'https://bridges.torproject.org/moat'
#: The reflector and front names of Tor Browser 16 (`bridgedb_targets`).
FRONTS = (('https://1723079976.rsc.cdn77.org', 'www.cdn77.com'),
          ('https://1723079976.rsc.cdn77.org', 'cdn.zk.mk'))
VANILLA = 'vanilla'
TRANSPORTS = ('obfs4', 'webtunnel', 'snowflake', 'meek_lite')
MAX_BRIDGES = 100
MAX_REPLY = 1024 * 1024
MAX_PROGRAM = 256 * 1024 * 1024
#: macOS checks a new program before its first run, and Windows Defender may do the same.
#: The tor of Tor Browser 16.0.4 took 62 seconds to print its version on a busy Mac.
FIRST_RUN = 180

_FINGERPRINT = re.compile(r'[0-9A-Fa-f]{40}')
_KEY = re.compile(r'[A-Za-z0-9_-]{1,64}')
_COUNTRY = re.compile(r'[A-Za-z]{2}')
_MOAT_NAMES = {'meek_lite': ('meek', 'meek-azure')}
_MOAT_ERRORS = {400: 'moat_rejected', 404: 'moat_no_transport', 406: 'moat_country_unknown'}


# Bridge lines


@dataclass(frozen=True)
class Bridge:
    transport: str
    address: str = field(repr=False)
    port: int = field(repr=False)
    fingerprint: str | None = field(default=None, repr=False)
    arguments: tuple = field(default=(), repr=False)       # ordered (key, value) pairs

    @property
    def line(self):
        """The value of a torrc `Bridge` option. Secret."""
        place = f'[{self.address}]' if ':' in self.address else self.address
        parts = [] if self.transport == VANILLA else [self.transport]
        parts.append(f'{place}:{self.port}')
        if self.fingerprint:
            parts.append(self.fingerprint)
        return ' '.join(parts + [f'{key}={value}' for key, value in self.arguments])

    def public(self):
        """The kind of the bridge and a stable label. No address, fingerprint or keys."""
        digest = hashlib.sha256(b'pwb-tor-bridge-v1\0' + self.line.encode()).hexdigest()
        return dict(id=digest[:16], transport=self.transport)


def _place(text):
    """Tor takes literal addresses here and assumes port 443."""
    match = re.fullmatch(r'\[([0-9A-Fa-f:.]+)\](?::(\d{1,5}))?|([0-9.]+)(?::(\d{1,5}))?', text)
    if not match:
        raise UnblockError('invalid_bridge')
    try:
        address = ipaddress.IPv6Address(match[1]) if match[1] else ipaddress.IPv4Address(match[3])
    except ValueError:
        raise UnblockError('invalid_bridge') from None
    return str(address), port(match[2] or match[4] or 443)


def _web(value):
    try:
        parts = urlsplit(value)
        return parts.scheme == 'https' and bool(parts.hostname) and '@' not in parts.netloc and parts.port != 0
    except ValueError:
        return False


def _usable(transport, values):
    """What the transport program itself requires. A rejected line would fail much later."""
    if transport == 'obfs4':
        if values.get('iat-mode') not in ('0', '1', '2'):
            return False
        if 'cert' in values:
            text = values['cert']
            try:
                return len(base64.b64decode(text + '=' * (-len(text) % 4), validate=True)) == 52
            except ValueError:
                return False
        return bool(_FINGERPRINT.fullmatch(values.get('node-id', ''))
                    and re.fullmatch('[0-9A-Fa-f]{64}', values.get('public-key', '')))
    if transport == 'webtunnel':
        return _web(values.get('url', ''))
    if transport == 'snowflake':
        return _web(values.get('url', '')) or _web(values.get('sqsqueue', ''))
    return _web(values.get('url', '')) or bool(values.get('targets'))


def encode_arguments(arguments):
    """Transport arguments as SOCKS5 user name and password (pt-spec, per-connection arguments)."""
    text = ';'.join('='.join(re.sub(r'([\\=;])', r'\\\1', part) for part in pair) for pair in arguments)
    if len(text) > 510:
        raise UnblockError('invalid_bridge')
    return text[:255], text[255:] or '\0'


def parse(line):
    """One line as BridgeDB, the Telegram bot or a torrc file writes it."""
    try:
        if type(line) is not str or len(line) > 4096 or not line.isascii():
            raise UnblockError('invalid_bridge')
        words = line.split()
        if words and words[0].lower() == 'bridge':
            words.pop(0)
        if not words or any(not word.isprintable() for word in words):
            raise UnblockError('invalid_bridge')
        transport = VANILLA
        if re.fullmatch('[A-Za-z_][A-Za-z0-9_]*', words[0]):
            transport = words.pop(0).lower()
            if transport not in TRANSPORTS:
                raise UnblockError('unsupported_transport', transport[:32])
        address, number = _place(words.pop(0) if words else '')
        fingerprint = None
        if transport == VANILLA:
            # Tor joins the four-character groups of a printed fingerprint.
            fingerprint, words = ''.join(words) or None, []
        elif words and '=' not in words[0]:
            fingerprint = words.pop(0)
        if fingerprint is not None and not _FINGERPRINT.fullmatch(fingerprint):
            raise UnblockError('invalid_bridge')
        arguments = []
        for word in words:
            key, sign, value = word.partition('=')
            if not sign or not _KEY.fullmatch(key):
                raise UnblockError('invalid_bridge')
            arguments.append((key, value))
        if len(dict(arguments)) != len(arguments):
            raise UnblockError('invalid_bridge')
        if transport != VANILLA:
            encode_arguments(arguments)
            if not _usable(transport, dict(arguments)):
                raise UnblockError('invalid_bridge')
        return Bridge(transport, address, number, fingerprint and fingerprint.upper(), tuple(arguments))
    except UnblockError as exc:
        # The model reports a bad port in its own words.
        if exc.code == 'unsupported_transport':
            raise
        raise UnblockError('invalid_bridge') from None


def parse_many(text):
    """Every bridge in a pasted text. A bad line is reported by its number only."""
    if type(text) is not str or len(text) > 256 * 1024:
        raise UnblockError('invalid_bridge')
    # The BridgeDB QR code holds a printed list instead of plain lines.
    if text.strip().startswith('['):
        try:
            lines = json.loads(text.replace("'", '"'))
        except (ValueError, RecursionError):
            lines = None
        if type(lines) is not list or not all(type(line) is str for line in lines):
            lines = text.splitlines()
    else:
        lines = text.splitlines()
    result = []
    for number, line in enumerate(lines, 1):
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        try:
            bridge = parse(line)
        except UnblockError as exc:
            raise UnblockError(exc.code, f'line {number}') from None
        if bridge not in result:
            result.append(bridge)
        if len(result) > MAX_BRIDGES:
            raise UnblockError('too_many_bridges')
    if not result:
        raise UnblockError('no_bridges')
    return result


# Circumvention Settings (rdsys, doc/moat.md)


@dataclass(frozen=True)
class Offer:
    """One mechanism in the order of the service: the most useful one is first."""

    transport: str
    source: str                         # 'builtin' is public, 'bridgedb' is given to this address
    bridges: tuple = field(repr=False)


@dataclass(frozen=True)
class Advice:
    """An empty `offers` means that Tor should work in this country without bridges."""

    country: str | None
    offers: tuple

    @property
    def bridges(self):
        return [bridge for offer in self.offers for bridge in offer.bridges]


def country_code(value):
    if type(value) is not str or not _COUNTRY.fullmatch(value):
        raise UnblockError('invalid_country')
    return value.lower()


def _ask(fetch, method, request):
    body = json.dumps(request, separators=(',', ':')).encode('ascii')
    try:
        raw = fetch(f'{MOAT}/circumvention/{method}', body)
    except UnblockError:
        raise
    except Exception:
        # A transport error may quote the address of the person's proxy.
        raise UnblockError('moat_unavailable') from None
    try:
        if not isinstance(raw, (bytes, bytearray)) or len(raw) > MAX_REPLY:
            raise ValueError
        reply = json.loads(raw)
        if type(reply) is not dict:
            raise ValueError
        # The service reports its own errors with HTTP status 200.
        if errors := reply.get('errors'):
            raise UnblockError(_MOAT_ERRORS.get(errors[0]['code'], 'moat_failed'))
        return reply
    except (ValueError, KeyError, IndexError, TypeError, RecursionError):
        raise UnblockError('moat_invalid_reply') from None


def _bridges(lines):
    """A newer transport in the answer must not hide the ones that work here."""
    if type(lines) is not list:
        raise UnblockError('moat_invalid_reply')
    result = []
    for line in lines[:MAX_BRIDGES]:
        try:
            bridge = parse(line)
        except UnblockError:
            continue
        if bridge not in result:
            result.append(bridge)
    return tuple(result)


def _names(transports):
    names = []
    for name in transports:
        if name != VANILLA and name not in TRANSPORTS:
            raise UnblockError('unsupported_transport')
        names.extend(_MOAT_NAMES.get(name, (name,)))
    return names


def _advice(reply, country=None):
    settings = reply.get('settings', [])
    if type(settings) is not list:
        raise UnblockError('moat_invalid_reply')
    offers = []
    for item in settings:
        entry = item.get('bridges') if type(item) is dict else None
        if type(entry) is not dict:
            raise UnblockError('moat_invalid_reply')
        bridges = _bridges(entry.get('bridge_strings') or [])
        if bridges:
            source = 'builtin' if entry.get('source') == 'builtin' else 'bridgedb'
            offers.append(Offer(bridges[0].transport, source, bridges))
    if settings and not offers:
        raise UnblockError('moat_no_transport')
    place = reply.get('country') or country
    return Advice(place.lower() if type(place) is str and _COUNTRY.fullmatch(place) else None, tuple(offers))


def settings(fetch, country=None, transports=()):
    """What works in a country. Without `country` the service looks at the caller's address.

    `fetch(url, body)` posts JSON bytes and returns the response bytes. Use
    `fetcher()`, one that goes through a working node, or `Front.fetch`.
    """
    request = {'transports': _names(transports)} if transports else {}
    if country is not None:
        request['country'] = country_code(country)
    return _advice(_ask(fetch, 'settings', request), request.get('country'))


def defaults(fetch, transports=()):
    """What to try when Tor is blocked but the service knows nothing about the country."""
    return _advice(_ask(fetch, 'defaults', {'transports': _names(transports)} if transports else {}))


def builtin(fetch, transports=()):
    """The public bridges of Tor Browser by transport."""
    reply = _ask(fetch, 'builtin', {'transports': _names(transports)} if transports else {})
    result = {}
    for lines in reply.values():
        for bridge in _bridges(lines):
            known = result.setdefault(bridge.transport, [])
            if bridge not in known:
                known.append(bridge)
    return result


def recommend(fetch, country=None, transports=()):
    """The settings of the country, or the defaults when there are none for it."""
    try:
        advice = settings(fetch, country, transports)
    except UnblockError as exc:
        if exc.code not in ('moat_country_unknown', 'moat_no_transport'):
            raise
        advice = Advice(country and country_code(country), ())
    if advice.offers:
        return advice
    return Advice(advice.country, defaults(fetch, transports).offers)


def _limit(seconds):
    """httpcore 1.0.9 waits for a SOCKS reply without any limit, so the socket itself gets one.

    It also leaves the socket of a failed SOCKS request open.
    """
    count, streams = max(1, round(seconds * 1000)), []
    value = count if os.name == 'nt' else struct.pack('@ll', count // 1000, count % 1000 * 1000)

    def trace(event, info):
        if event == 'socks.setup_socks5_connection.started':
            streams.append(info['stream'])
            streams[-1].get_extra_info('socket').setsockopt(socket.SOL_SOCKET, socket.SO_RCVTIMEO, value)
        elif event == 'socks.setup_socks5_connection.failed':
            streams.pop().close()
    return trace


def _post(client, url, body, timeout):
    with client.stream('POST', url, content=body or b'', extensions={'trace': _limit(timeout)},
                       headers={'Content-Type': 'application/vnd.api+json'}) as response:
        if response.status_code != 200:
            raise UnblockError('moat_unavailable', response.status_code)
        raw = bytearray()
        for part in response.iter_bytes():
            raw += part
            if len(raw) > MAX_REPLY:
                raise UnblockError('moat_invalid_reply')
        return bytes(raw)


def fetcher(proxy=None, timeout=20):
    """A plain `fetch`, directly or through a local proxy that already works."""
    def fetch(url, body=None):
        try:
            with httpx.Client(proxy=proxy, trust_env=False, timeout=timeout) as client:
                return _post(client, url, body, timeout)
        except UnblockError:
            raise
        except Exception:
            # Not only httpx errors: socksio reports a connection lost in its handshake by itself,
            # and a rejected proxy address comes back in the text of a ValueError.
            raise UnblockError('moat_unavailable') from None
    return fetch


# Child processes, shared with `tor`


class Output:
    """Drain a child's standard output so it never blocks, and keep only the last lines in memory."""

    def __init__(self, stream, keep=200):
        self._lines, self._change, self.closed = deque(maxlen=keep), threading.Condition(), False
        threading.Thread(target=self._read, args=(stream,), name='tor-output', daemon=True).start()

    def _read(self, stream):
        try:
            with stream:
                while raw := stream.readline(8192):
                    with self._change:
                        self._lines.append(raw.decode('utf-8', 'replace').rstrip())
                        self._change.notify_all()
        except (OSError, ValueError):
            pass
        with self._change:
            self.closed = True
            self._change.notify_all()

    @property
    def lines(self):
        with self._change:
            return list(self._lines)

    def clear(self):
        with self._change:
            self._lines.clear()

    def wait(self, done, timeout, cancel=None):
        """True once `done(lines)` holds, False at the end of output or time."""
        end = time.monotonic() + timeout
        with self._change:
            while True:
                if done(self._lines):
                    return True
                left = end - time.monotonic()
                if self.closed or left <= 0:
                    return False
                if cancel is not None and cancel.is_set():
                    raise UnblockError('cancelled')
                self._change.wait(min(left, 0.1))


def spawn(command, folder, extra=(), stdin=subprocess.DEVNULL):
    """Start a program without a shell, a console window or this process's environment."""
    keep = ('SYSTEMROOT', 'WINDIR', 'SYSTEMDRIVE', 'PATHEXT')
    env = {name: os.environ[name] for name in keep if name in os.environ}
    env.update({'HOME': str(folder), 'TMPDIR': str(folder), 'TMP': str(folder), 'TEMP': str(folder),
                'LC_ALL': 'C'}, **dict(extra))
    if os.name == 'nt':
        options = {'creationflags': subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP}
    else:
        options = {'start_new_session': True, 'umask': 0o077}
    return subprocess.Popen(command, cwd=folder, env=env, stdin=stdin, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, close_fds=True, **options)


def finish(process, patience=3):
    """Wait for a program that was asked to stop, then insist."""
    if process.stdin:
        try:
            process.stdin.close()
        except OSError:
            pass
    for insist, seconds in ((None, patience), (process.terminate, 3), (process.kill, 3)):
        if insist:
            insist()
        try:
            return process.wait(seconds)
        except subprocess.TimeoutExpired:
            continue
    raise UnblockError('cleanup_unconfirmed')


def digest(path):
    try:
        with open(path, 'rb') as stream:
            if os.fstat(stream.fileno()).st_size > MAX_PROGRAM:
                raise UnblockError('program_too_large')
            return hashlib.file_digest(stream, 'sha256').hexdigest()
    except OSError:
        raise UnblockError('program_missing', Path(path).name) from None


def stage(source, target):
    """Copy a program into a private folder and return the SHA-256 of the copy.

    Tor splits a transport command at spaces and has no quoting for it, and
    `Tor Browser.app` has a space. The copy also cannot change after its check.
    """
    try:
        with open(source, 'rb') as stream, open(target, 'xb') as copy:
            size = 0
            while block := stream.read(1024 * 1024):
                size += len(block)
                if size > MAX_PROGRAM:
                    raise UnblockError('program_too_large')
                copy.write(block)
        os.chmod(target, 0o700)
    except OSError:
        raise UnblockError('program_missing', Path(source).name) from None
    return digest(target)


# Transport programs (pt-spec, managed client)


def _launch(path):
    return [str(path)]


class TransportProgram:
    """A running transport program and the local SOCKS ports it opened: `ports[transport]`."""

    def __init__(self, path, transports, folder, timeout=FIRST_RUN, cancel=None):
        self.ports = {}
        folder = Path(folder)
        extra = {'TOR_PT_MANAGED_TRANSPORT_VER': '1', 'TOR_PT_CLIENT_TRANSPORTS': ','.join(transports),
                 'TOR_PT_STATE_LOCATION': str(folder / 'pt_state'), 'TOR_PT_EXIT_ON_STDIN_CLOSE': '1'}
        try:
            self._process = spawn(_launch(Path(path).absolute()), folder, extra, stdin=subprocess.PIPE)
        except OSError:
            raise UnblockError('transport_failed') from None
        try:
            output = Output(self._process.stdout)
            if not output.wait(lambda lines: any(line.startswith('CMETHODS DONE') for line in lines),
                               timeout, cancel):
                raise UnblockError('transport_failed')
            for line in output.lines:
                match = re.fullmatch(r'CMETHOD (\w+) socks5 127\.0\.0\.1:(\d{1,5})', line)
                if match and match[1] in transports and 0 < int(match[2]) < 65536:
                    self.ports[match[1]] = int(match[2])
        except BaseException:
            self.close(0)
            raise

    @property
    def running(self):
        return self._process.poll() is None

    def close(self, patience=2):
        finish(self._process, patience)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def probe(path, timeout=FIRST_RUN, cancel=None):
    """Ask a transport program what it supports. Returns the SHA-256 and the transports.

    It runs where it is: many Linux systems forbid programs in the temporary folder.
    """
    checksum = digest(path)
    with tempfile.TemporaryDirectory(prefix='pwb-tor-', ignore_cleanup_errors=True) as folder:
        try:
            with TransportProgram(path, TRANSPORTS, folder, timeout, cancel) as program:
                return checksum, tuple(name for name in TRANSPORTS if name in program.ports)
        except UnblockError as exc:
            if exc.code != 'transport_failed':
                raise
            return checksum, ()


class Front:
    """Reach the settings service from a network that blocks it.

    An observer sees HTTPS to a large content network. The connection inside
    is ordinary HTTPS to the service, and its certificate is checked here.

        with Front(path, sha256) as front:
            advice = recommend(front.fetch, 'ru')
    """

    def __init__(self, path, sha256, targets=FRONTS, timeout=20, cancel=None):
        self._path, self._sha256, self._targets, self._timeout = path, sha256, targets, timeout
        self._cancel = cancel
        self._folder = self._program = None

    def __enter__(self):
        if digest(self._path) != self._sha256:
            raise UnblockError('tor_changed', Path(self._path).name)
        self._folder = tempfile.TemporaryDirectory(prefix='pwb-tor-', ignore_cleanup_errors=True)
        try:
            self._program = TransportProgram(self._path, ('meek_lite',), self._folder.name, cancel=self._cancel)
            if 'meek_lite' not in self._program.ports:
                raise UnblockError('tor_transport_missing', 'meek_lite')
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        try:
            if self._program:
                self._program.close()
        finally:
            self._program = None
            self._folder.cleanup()

    def fetch(self, url, body=None):
        """Try each front in turn. The last failure is the one that is reported."""
        if self._program is None:
            raise UnblockError('transport_failed')
        failure = ('moat_unavailable',)
        for reflector, front in self._targets:
            if self._cancel is not None and self._cancel.is_set():
                raise UnblockError('cancelled')
            account = encode_arguments((('url', reflector), ('front', front)))
            place = httpx.Proxy(f'socks5://127.0.0.1:{self._program.ports["meek_lite"]}', auth=account)
            try:
                return fetcher(place, self._timeout)(url, body)
            except UnblockError as exc:
                failure = (exc.code, exc.detail)
        raise UnblockError(*failure)
