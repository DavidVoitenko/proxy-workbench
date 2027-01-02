"""The administrator's half of the whole-computer mode. One process for one session.

`elevated` starts it after the system has asked the person. It connects to the application
that asked, and nobody can connect to it: it listens nowhere. The kernel names the user at the
other end, and only the application knows the text whose hash is in the arguments.

What it accepts is narrow on purpose. The core arrives as bytes, is written to a folder of the
administrator and runs only with a pinned SHA-256. A configuration never arrives: the nodes and
the options do, and the document is built here by `profile`. The controller of the core stays
here too, and only the listed requests pass.

It ends with the channel, with a silent application or on a signal. Then the core stops, the
kill switch opens and the folder disappears. On macOS and Linux a second process does the same
when this one is killed. On Windows the kernel does it: a job, a dynamic filter session and an
adapter that belong to a process end with it.

Standard library and pure modules of this package only: from a source checkout it runs without
the packages of the user.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager, suppress
from dataclasses import replace
import hashlib
import hmac
from http.client import HTTPConnection, HTTPException
from importlib import import_module
import json
from multiprocessing.connection import Connection
import os
from pathlib import Path
import re
import secrets
import selectors
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import threading
import time

from proxy_workbench.network.dns import guard, guard_check
from ..nodes import options as limits, profile
from ..nodes.model import Node, UnblockError


PROTOCOL = '1'
CHUNK = 1 << 20
MAX_REQUEST, MAX_ANSWER = 24 << 20, 24 << 20     # One message of a Windows pipe has a limit near 32 MiB.
MAX_NODES = 256                         # `runtime.LIVE_MAX` and a little more.
SILENCE = 120.0                         # Seconds without a word from the application, which speaks every ten.
HAND = 120.0                            # Seconds for the whole core on its way.
WORKERS, MAX_WAITING = 80, 512
PLATFORM = {'darwin': 'macos', 'win32': 'windows'}.get(sys.platform, 'linux')
FOLDER = 'proxy-workbench-device'
PATH = '/usr/sbin:/usr/bin:/sbin:/bin'
#: Mark the connections of the core itself, so that the kill switch lets only them out.
MARK, GROUP = 0x5057, 0x505742
TUN_ADDRESS = re.compile(r'\binet 198\.18\.')
#: Modules beside this one that bring more requests, each with a class `Part`. One name per module, see `Part`.
PARTS = ('elevated_home',)

#: The refusals that belong to the work. Everything else that ends a session is a fault of this process or of the computer.
_REFUSALS = frozenset(('not_allowed', 'device_busy', 'binary_mismatch', 'administrator_required'))


def report(where):
    """Write a fault of this process down. Only the lasting helper does, see `elevated_helper.Place.complain`: after a question
    the application is told, and nothing stays on the computer."""


@contextmanager
def noted():
    """Go on after a fault, but not in silence."""
    try:
        yield
    except Exception as exc:
        report(_place_of(exc))


_PINS = Path(__file__).resolve().parents[2] / 'vpn-cores.json'
_SECTIONS = frozenset((
    'mixed-port allow-lan bind-address lan-allowed-ips authentication skip-auth-prefixes mode log-level '
    'tcp-concurrent ipv6 find-process-mode geo-auto-update profile hosts sniffer dns tun proxies proxy-groups '
    'rule-providers rules').split())
_NAME = '(?:%[0-9A-F]{2}){1,1024}'
_ANY = {'GET': rf'/version|/configs|/group|/connections|{guard_check.QUERY}|/proxies/{_NAME}(?:/delay\?[\w%.~+=&*-]{{1,8192}})?',
        'PUT': f'/proxies/{_NAME}', 'PATCH': '/configs', 'POST': '/cache/dns/flush',
        'DELETE': rf'/connections(?:/[0-9a-f-]{{36}})?|/proxies/{_NAME}'}
_CALLS = {method: re.compile(form, re.A) for method, form in _ANY.items()}


class Channel:
    """Whole messages both ways. One thread reads, any thread sends. `abort` frees a thread that hangs in either."""

    def __init__(self, connection, limit, abort=lambda: None, handle=None):
        self._connection, self._limit, self._abort, self._handle = connection, limit, abort, handle
        self._sending, self._over = threading.Lock(), threading.Event()

    def send(self, message):
        """A dictionary or bytes. Raises EOFError when nobody is there."""
        raw = b'\0' + message if type(message) is bytes else json.dumps(message, separators=(',', ':')).encode()
        try:
            with self._sending:
                if self._over.is_set():
                    raise EOFError
                self._connection.send_bytes(raw)
        except (OSError, ValueError, TypeError):
            raise EOFError from None

    def receive(self, timeout=None):
        """The next message. Raises TimeoutError, EOFError at the end, ValueError for anything unexpected."""
        deadline = None if timeout is None else time.monotonic() + timeout
        while not self._over.is_set():
            left = .5 if deadline is None else min(.5, deadline - time.monotonic())
            if left <= 0:
                raise TimeoutError
            try:
                if not self._connection.poll(left):
                    continue
                raw = self._connection.recv_bytes(self._limit)
            except (OSError, ValueError, TypeError):
                raise EOFError from None
            if raw[:1] == b'\0':
                return raw[1:]
            message = json.loads(raw)
            if type(message) is not dict:
                raise ValueError
            return message
        raise EOFError

    def end(self):
        """The conversation is over for both sides. Safe from any thread."""
        self._over.set()
        with suppress(OSError, ValueError):
            self._abort()

    def close(self):
        """The same, and give the handles back. Only when nobody reads any more."""
        self.end()
        self.forget()

    def forget(self):
        """Close the copies of this process. A copy in another process goes on working."""
        with self._sending, suppress(OSError, ValueError):
            self._connection.close()
            if self._handle is not None:
                self._handle.close()


def peer(sock):
    """The user at the other end of a Unix socket, told by the kernel."""
    if sys.platform == 'darwin':
        version, user = struct.unpack('=II', sock.getsockopt(0, 1, 76)[:8])     # SOL_LOCAL, LOCAL_PEERCRED: xucred
        if version:
            raise OSError('credentials')
        return user
    return struct.unpack('=iII', sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1]


def unix_channel(sock, limit):
    sock.setblocking(True)
    handle = sock.dup()
    return Channel(Connection(sock.detach()), limit, lambda: handle.shutdown(socket.SHUT_RDWR), handle)


@contextmanager
def limited(channel, seconds):
    """An end for both sides after this time. A message that stops in its middle would hold a reader for ever."""
    timer = threading.Timer(seconds, channel.end)
    timer.daemon = True
    timer.start()
    try:
        yield
    finally:
        timer.cancel()
        timer.join(1)                       # The next step may fork, and a fork takes no threads with it.


# -- what may arrive -------------------------------------------------------

def _known(value, schema):
    """Whether every nested key is one that `options` lists. The keys of the core that name a file are not there."""
    if isinstance(schema, dict):
        return type(value) is dict and all(key in schema and _known(item, schema[key]) for key, item in value.items())
    return True


def _node(row):
    if type(row) is not dict or row.keys() != {'name', 'options', 'source'} or type(row['name']) is not str:
        raise UnblockError('invalid_request')
    raw = Node.build(row['options'], row['name'], row['source'])
    for key, value in raw.options.items():
        schema = limits.OPTIONS.get(key)
        if key == 'plugin-opts':
            schema = limits._PLUGINS.get(raw.options.get('plugin'), {})
        elif key == 'obfs-opts':
            schema = dict(kind for part in limits._PLUGINS.values() for kind in part.items())
        if schema is None or not _known(value, schema):
            raise UnblockError('unsupported_field', key)
    node = limits.make(raw.options, raw.name, raw.source)  # Only the canonicalized Node reaches the core.
    for key, value in node.options.items():
        schema = limits.OPTIONS.get(key)
        if key == 'plugin-opts':
            schema = limits._PLUGINS.get(node.options.get('plugin'), {})
        elif key == 'obfs-opts':
            schema = dict(kind for part in limits._PLUGINS.values() for kind in part.items())
        if schema is None or not _known(value, schema):
            raise UnblockError('unsupported_field', key)
    # The core takes a key without these words for the name of a file.
    if node.kind == 'ssh' and not re.match('-----BEGIN [A-Z ]*PRIVATE KEY-----\n',
                                           node.options.get('private-key', '-----BEGIN PRIVATE KEY-----\n')):
        raise UnblockError('unsupported_key_file')
    return node


def _ipv6_off():
    """Whether Windows keeps IPv6 away from every adapter. The address ::1 works even then."""
    import winreg
    with suppress(OSError), winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                           r'SYSTEM\CurrentControlSet\Services\Tcpip6\Parameters') as key:
        value, _ = winreg.QueryValueEx(key, 'DisabledComponents')
        return type(value) is int and bool(value & 0x10)
    return False


def has_ipv6():
    """Whether this system has IPv6 at all. A TUN with an IPv6 address cannot start without it."""
    if sys.platform == 'win32' and _ipv6_off():
        return False
    if sys.platform == 'linux':
        with suppress(OSError):
            return bool(Path('/proc/net/if_inet6').read_bytes().strip())
        return False
    with suppress(OSError), socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as probe:
        probe.bind(('::1', 0))
        return True
    return False


def _place_of(error):
    """Where something unexpected happened. Never its text, which may quote a node."""
    trace = error.__traceback__
    while trace is not None and trace.tb_next is not None:
        trace = trace.tb_next
    line = f' {Path(trace.tb_frame.f_code.co_filename).stem}:{trace.tb_lineno}' if trace else ''
    return f'{type(error).__name__}{line} {getattr(error, "errno", None) or ""}'.strip()


def _port(value):
    if type(value) is not int or not 1024 <= value <= 65535:
        raise UnblockError('invalid_port')
    return value


def _remap_key(value, full_map):
    prefix, key = ('!', value[1:]) if value.startswith('!') else ('', value)
    return prefix + full_map.get(key, key)


def _remap_options(options, full_map, short_map):
    """Remap full and short node keys across every Option field after canonicalization."""
    updates = {}
    if options.chain:
        updates['chain'] = tuple(full_map.get(item, short_map.get(item, item)) for item in options.chain)
    if options.pairs:
        updates['pairs'] = tuple(
            ':'.join(full_map.get(part, short_map.get(part, part)) for part in item.split(':'))
            for item in options.pairs)
    if options.strangers:
        updates['strangers'] = tuple(full_map.get(item, item) for item in options.strangers)
    if options.guests:
        updates['guests'] = tuple(
            '>'.join((parts[0], *(_remap_key(part, full_map) for part in parts[1:])))
            for item in options.guests if (parts := item.split('>')))
    if options.country_exits:
        updates['country_exits'] = tuple(
            f'{code}>{_remap_key(key, full_map)}'
            for item in options.country_exits for code, _, key in (item.partition('>'),))
    if options.site_pins:
        updates['site_pins'] = {site: short_map.get(ident, ident) for site, ident in options.site_pins.items()}
    if options.pin_exits:
        updates['pin_exits'] = tuple(
            f'{short_map.get(ident, ident)}>{_remap_key(key, full_map)}'
            for item in options.pin_exits for ident, _, key in (item.partition('>'),))
    if options.site_paths:
        updates['site_paths'] = tuple(
            f'{site}>{short_map.get(ident, ident)}'
            for item in options.site_paths for site, _, ident in (item.partition('>'),))
    if options.trial:
        updates['trial'] = (short_map.get(options.trial[0], options.trial[0]), options.trial[1])
    return replace(options, **updates) if updates else options


def configuration(message):
    """The document for the core and the options behind it. Every part is checked again here."""
    rows, chosen, password = message.get('nodes'), message.get('options'), message.get('password')
    if type(rows) is not list or len(rows) > MAX_NODES or type(chosen) is not dict:
        raise UnblockError('invalid_request')
    try:
        options = profile.Options(**chosen)
    except TypeError:
        raise UnblockError('invalid_request') from None
    if not options.tun or options.platform != PLATFORM:
        raise UnblockError('invalid_option')
    if options.gateway:
        raise UnblockError('invalid_option', 'gateway')
    if options.geoip:
        raise UnblockError('device_without_geoip')      # The database would be a file from the user.
    if options.lan:
        profile.lan_password(password)
    elif password is not None and (type(password) is not str or not 0 < len(password) <= 256):
        raise UnblockError('invalid_secret')
    port = _port(message.get('port'))
    nodes, full_map, short_map = [], {}, {}
    for place, row in enumerate(rows):
        try:
            raw_key = (Node.build(row['options'], row['name'], row['source']).key
                       if type(row) is dict and row.keys() == {'name', 'options', 'source'} else None)
            node = _node(row)
        except (UnblockError, *limits.BROKEN):
            raise UnblockError('invalid_node', place) from None
        nodes.append(node)
        if raw_key is not None and raw_key != node.key:
            full_map[raw_key] = node.key
            short_map[raw_key[:16]] = node.key[:16]
    if full_map:
        options = _remap_options(options, full_map, short_map)
    document = profile.build(nodes, options, mixed_port=port, password=password)
    config = profile.captured(profile.sealed(document, hold=options.dns_guard), ipv6=has_ipv6())
    if config.keys() - _SECTIONS or any(item['type'] != 'inline' for item in config['rule-providers'].values()):
        raise UnblockError('invalid_core_config')
    if type(message.get('listen')) is not int or message['listen'] not in (0, port):
        raise UnblockError('invalid_port')
    config['mixed-port'] = message['listen']
    profile.encode(config)                  # Its real size, before anything is changed for it.
    return config, options


def _allowed(method, path, body, port):
    """The body to send, or a refusal. Nothing here can load a file, change a rule or open another listener."""
    form = _CALLS.get(method)
    if form is None or type(path) is not str or not form.fullmatch(path):
        raise UnblockError('not_allowed')
    if method == 'PUT':
        if type(body) is not dict or body.keys() != {'name'} or type(body['name']) is not str:
            raise UnblockError('not_allowed')
    elif method == 'PATCH':
        if type(body) is not dict or body.keys() != {'mixed-port'} or type(body['mixed-port']) is not int or (
                body['mixed-port'] not in (0, port)):
            raise UnblockError('not_allowed')
    elif body is not None:
        raise UnblockError('not_allowed')
    return body


def pins():
    """Size and SHA-256 of every pinned core for this system."""
    manifest = json.loads(_PINS.read_bytes())
    return {(row['size'], row['sha256']) for entry in (manifest, manifest.get('previous') or {})
            for part in ('targets', 'compatible') for name, row in entry.get(part, {}).items()
            if name.startswith(sys.platform.replace('win32', 'windows') + '-')}


# -- the core --------------------------------------------------------------

class _UnixHTTP(HTTPConnection):
    def __init__(self, path, timeout):
        super().__init__('localhost', timeout=timeout)
        self._path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self._path)


class Core:
    """One process of the pinned core with a controller that only this process can reach."""

    def __init__(self, host, folder, number):
        self.number, self.secret, self.announced = number, secrets.token_urlsafe(32), False
        self.folder = folder / f'run-{number}'
        self.folder.mkdir(mode=0o700)
        self._host, self._control = host, host.control(self.folder)
        idle = {'mode': 'rule', 'rules': ['MATCH,REJECT'], 'log-level': 'silent', 'ipv6': False, 'allow-lan': False,
                'bind-address': profile.LOOPBACK, 'find-process-mode': 'off', 'geo-auto-update': False,
                'profile': {'store-selected': False, 'store-fake-ip': False}, 'tun': {'enable': False},
                'dns': {'enable': False}, 'secret': self.secret, **self._control}
        self._idle = json.dumps(idle).encode()
        self.child = host.spawn(self.folder, self._idle)
        try:
            self._wait()
        except BaseException:
            self.stop()
            raise

    def _wait(self):
        deadline = time.monotonic() + 20
        while True:
            if self.child.poll() is not None:
                raise UnblockError('core_start_failed')
            if self._host.owns(self.child.pid, self._control):      # Before the secret goes anywhere.
                with suppress(UnblockError):
                    if self.call('GET', '/version', timeout=2)[0] == 200:
                        return
            if time.monotonic() > deadline:
                raise UnblockError('listener_unverified')
            time.sleep(.05)

    def _open(self, method, path, body, timeout):
        where = self._control.get('external-controller-unix')
        connection = _UnixHTTP(where, timeout) if where else HTTPConnection(
            profile.LOOPBACK, int(self._control['external-controller'].partition(':')[2]), timeout=timeout)
        try:
            connection.connect()
            # Another program could take the port of a core that has just crashed and receive the keys of the person.
            # The core opens it once, so when it still listens now, it is at the other end of this connection.
            if not self._host.owns(self.child.pid, self._control):
                raise OSError('controller')
            connection.request(method, path, None if body is None else json.dumps(body).encode(),
                               {'Authorization': 'Bearer ' + self.secret, 'Content-Type': 'application/json'})
        except BaseException:
            connection.close()
            raise
        return connection

    def call(self, method, path, body=None, *, timeout=5.0):
        """Status and body of one request."""
        try:
            with closing(self._open(method, path, body, timeout)) as connection:
                answer = connection.getresponse()
                raw = answer.read(MAX_ANSWER // 2)      # Text in text can become twice as long.
                if answer.length:
                    raise HTTPException
                return answer.status, raw
        except (OSError, HTTPException):
            raise UnblockError('controller_unavailable') from None

    def lines(self, path):
        with suppress(OSError, HTTPException, ValueError), closing(self._open('GET', path, None, 5)) as connection:
            connection.sock.settimeout(None)
            answer = connection.getresponse()
            while answer.status == 200 and (line := answer.readline(65536)):
                yield line

    def stop(self):
        """First politely: the core removes its adapter, routes and DNS itself."""
        child = self.child
        if child.poll() is None:
            if os.name == 'nt':                 # No signal can ask it, but an empty configuration closes the adapter.
                with suppress(UnblockError):
                    self.call('PUT', '/configs?force=true', dict(path='', payload=self._idle.decode()), timeout=6)
            if isinstance(self._host, Posix):
                self._host.interrupt()
            else:
                child.terminate()
            with suppress(subprocess.TimeoutExpired):
                child.wait(6)
            if child.poll() is None:
                child.kill()
                child.wait(5)
        self._host.stopped(child.pid)
        shutil.rmtree(self.folder, ignore_errors=True)


# -- macOS and Linux -------------------------------------------------------

def _read_tool(child, limit):
    """Bound a system dump while it is being produced, including the time to exit."""
    deadline, data = time.monotonic() + 10, bytearray()
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(child.stdout, selectors.EVENT_READ)
            while time.monotonic() < deadline and selector.select(deadline - time.monotonic()):
                block = os.read(child.stdout.fileno(), 65536)
                if not block:
                    return child.wait(max(0, deadline - time.monotonic())), data.decode('utf-8', 'replace')
                if len(data) + len(block) > limit:
                    break
                data.extend(block)
        return -1, ''
    finally:
        if child.poll() is None:
            child.kill()


def _run(argv, text=None, *, limit=None):
    """A system tool by its full path. Returns its exit code and output."""
    try:
        if limit is not None:
            with subprocess.Popen(argv, cwd='/', stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, env={'PATH': PATH, 'LC_ALL': 'C'}) as child:
                return _read_tool(child, limit)
        done = subprocess.run(argv, input=None if text is None else text.encode(), timeout=10, cwd='/',
                              stdin=subprocess.DEVNULL if text is None else None, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, env={'PATH': PATH, 'LC_ALL': 'C'})
        return done.returncode, done.stdout.decode('utf-8', 'replace')
    except (OSError, subprocess.SubprocessError):
        return -1, ''


class MacWall:
    """A PF anchor below Apple's own hook. The core has a group of its own, and only that group gets out."""

    _TOOL, _ANCHOR = '/sbin/pfctl', 'com.apple/proxy-workbench-device'

    def __init__(self, tell=lambda **_: None):
        self._now = self._token = self._link = None
        self._tell = tell
        self.dns_guard = False

    def rules(self, outside, lan, link=None, *, everything=True, dns_only=False):
        everything = everything and not dns_only
        dns_only = not everything and not self.dns_guard
        four = [item for item in outside if ':' not in item]
        six = [item for item in outside if ':' in item]
        scope = 'to any port 53' if dns_only else 'all'
        rows = [f'pass out quick proto {{ tcp, udp }} {scope} user root group {GROUP} keep state']
        if link:
            traffic = 'proto { tcp, udp } to any port 53' if dns_only else 'all'
            rows.append(f'pass out quick on {link} {traffic} no state')
        if self.dns_guard:
            rows.extend(f'block return out quick on ! lo0 proto {{ tcp, udp }} to any port {port}'
                        for port in guard.PORTS)
            rows.extend(f'block return out quick on ! lo0 proto {{ tcp, udp }} to {ip} port 443'
                        for ip in guard.BROWSER_IPS)
        else:
            # Even a resolver on the LAN must wait for the adapter.
            rows.append('block return out quick on ! lo0 proto { tcp, udp } to any port 53')
        if not everything:
            return '\n'.join([*rows, ''])
        rows += ['pass out quick inet proto udp from any port 68 to any port 67 no state',
                 'pass out quick inet6 proto icmp6 all icmp6-type { routersol, neighbrsol, neighbradv } no state']
        rows += [f'pass out quick {family} to {{ {", ".join(items)} }} no state' for family, items in (
            ('inet', four), ('inet6', six)) if items]
        if lan:
            rows += [f'pass out quick {family} to {{ {", ".join(items)} }} no state' for family, items in (
                ('inet', [item for item in profile.PRIVATE_NETWORKS if ':' not in item]),
                ('inet6', [item for item in profile.PRIVATE_NETWORKS if ':' in item]))]
        return '\n'.join([*rows, 'block return out quick on ! lo0 all', ''])

    def _load(self):
        # Filter rules only, in this very order.
        return _run([self._TOOL, '-a', self._ANCHOR, '-R', '-o', 'none', '-f', '-'],
                    self.rules(*self._now[:2], self._link, everything=self._now[2]))[0] == 0

    def build(self, outside, lan, core, everything=True):
        wanted = tuple(outside), lan, everything, self.dns_guard
        if wanted == self._now:
            return
        # Without Apple's hook in the main rules nobody would read this anchor.
        if not re.search(r'^anchor "com\.apple/\*" all', _run([self._TOOL, '-s', 'rules'])[1], re.M):
            raise UnblockError('kill_switch_unavailable', 'pf without the hook')
        previous, self._now = self._now, wanted
        if not self._load():
            self._now = previous
            raise UnblockError('kill_switch_unavailable', 'pf refused the rules')
        if self._token is None:
            token = re.search(r'Token : (\d{1,30})', _run([self._TOOL, '-E'])[1])
            if token is None:
                self.clear()
                raise UnblockError('kill_switch_unavailable', 'pf was not enabled')
            self._token = token[1]
            self._tell(wall=self._token)

    def opened(self):
        """Let traffic into the adapter of the core. The system chose its name."""
        if self._now is None:
            return
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            for _, name in socket.if_nameindex():
                if name.startswith('utun') and TUN_ADDRESS.search(_run(['/sbin/ifconfig', name])[1]):
                    if name != self._link:
                        previous, self._link = self._link, name
                        if not self._load():
                            self._link = previous
                            raise UnblockError('kill_switch_unavailable')
                    return
            time.sleep(.1)
        raise UnblockError('tun_failed')

    def open(self, _outside):
        # The local bypass can send its own traffic. mDNSResponder must still wait for the adapter.
        self.build((), False, None, everything=False)
        return True

    def drop(self):
        self.clear()

    def clear(self, receipt=None):
        receipt = receipt or self._token
        _run([self._TOOL, '-a', self._ANCHOR, '-F', 'rules'])
        if receipt:
            _run([self._TOOL, '-X', receipt])
        self._now = self._token = self._link = None


class Posix:
    """The administrator's process on macOS and Linux, with a second one that cleans up after a kill."""

    bases = ('/private/var/root', '/private/var/db') if sys.platform == 'darwin' else ('/var/lib', '/opt', '/root')
    patience = 12.0                     # Seconds for a session that was killed: its second process is still cleaning.

    def __init__(self):
        self.folder = self.wall = self._lock = self._bell = self._watcher = self._child = None
        self._telling = threading.Lock()

    def prepare(self, owner):
        if os.geteuid():
            raise UnblockError('administrator_required')
        # pkexec names the person who was asked. Nobody else may be served.
        if os.environ.get('PKEXEC_UID', owner) != owner:
            raise UnblockError('not_allowed')
        os.setgroups([0])
        os.setregid(0, 0)
        os.setreuid(0, 0)
        with suppress(OSError):
            os.setsid()
        os.chdir('/')
        os.umask(0o077)
        os.environ.clear()
        os.environ.update(PATH=PATH, LC_ALL='C')
        nothing = os.open(os.devnull, os.O_RDWR)
        for number in range(3):
            os.dup2(nothing, number)
        import resource
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))        # A dump would hold the keys of the person.

    def connect(self, endpoint, owner):
        path, user = Path(endpoint), int(owner)
        if not path.is_absolute() or '..' in path.parts:
            raise UnblockError('not_allowed')
        folder = path.parent.lstat()
        if not stat.S_ISDIR(folder.st_mode) or folder.st_uid != user or folder.st_mode & 0o077:
            raise UnblockError('not_allowed')
        sock = socket.socket(socket.AF_UNIX)
        sock.settimeout(10)
        sock.connect(str(path))
        if peer(sock) != user:
            raise UnblockError('not_allowed')
        return unix_channel(sock, MAX_REQUEST)

    def _place(self):
        """A parent that only the administrator can write to, on a disk that may run programs."""
        for name in self.bases:
            with suppress(OSError):
                info = os.lstat(name)
                if (stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid() and not info.st_mode & 0o022
                        and not os.statvfs(name).f_flag & getattr(os, 'ST_NOEXEC', 8)):
                    return Path(name) / FOLDER
        raise UnblockError('device_folder_unavailable')

    def open(self, channel):
        """Take the only place, remove what an earlier process has left and start the second process."""
        import fcntl
        folder, deadline = self._place(), time.monotonic() + self.patience
        while True:
            folder.mkdir(mode=0o700, exist_ok=True)
            descriptor = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                info = os.fstat(descriptor)
                if info.st_uid != os.geteuid() or info.st_mode & 0o077:
                    raise UnblockError('device_folder_unavailable')
                if os.path.samestat(info, os.lstat(folder)):
                    break
            except BlockingIOError:
                if time.monotonic() > deadline:
                    os.close(descriptor)
                    raise UnblockError('device_busy') from None
                time.sleep(.1)
            except FileNotFoundError:           # Its last owner has just removed it.
                pass
            os.close(descriptor)
        self.folder, self._lock = folder, descriptor
        self.wall = self._wall()
        if hasattr(self.wall, 'recover'):
            self.wall.recover()
        recover_parts(folder)
        self.wall.clear()
        self._empty()
        reader, writer = os.pipe()
        self._watcher = os.fork()
        if not self._watcher:
            with suppress(BaseException), noted():
                os.close(writer)
                channel.forget()
                self._stand_by(reader)
            os._exit(0)
        os.close(reader)
        self._bell = os.fdopen(writer, 'w')

    def _wall(self):
        if sys.platform == 'darwin':
            return MacWall(self._tell)
        from .elevated_linux import Wall
        return Wall(self.folder)

    def _empty(self):
        for item in self.folder.iterdir():
            if item.is_dir() and not item.is_symlink():
                shutil.rmtree(item, ignore_errors=True)
            else:
                item.unlink()

    def _tell(self, **news):
        with self._telling:
            self._bell.write(json.dumps(news) + '\n')
            self._bell.flush()

    def _stand_by(self, reader):
        """The second process. It reads until the first one ends, and acts only when that was not in order."""
        for number in (signal.SIGINT, signal.SIGHUP, signal.SIGTERM):
            signal.signal(number, signal.SIG_IGN)
        known = {}
        with os.fdopen(reader) as lines:
            for line in lines:
                news = json.loads(line)
                if news.get('gone') == known.get('core'):       # Its number may soon belong to another program.
                    known['core'] = None
                known.update(news)
        if known.get('end'):
            return
        restored = not hasattr(self.wall, 'recover') or self.wall.recover()
        core = known.get('core')
        first = signal.SIGTERM if restored and self._safe_to_stop() else signal.SIGKILL
        for step in range(60 if core else 0):
            try:
                os.kill(core, first if step == 0 else signal.SIGKILL if step == 50 else 0)
            except ProcessLookupError:
                break
            time.sleep(.1)
        recover_parts(self.folder)
        self.wall.clear(known.get('wall'))
        shutil.rmtree(self.folder, ignore_errors=True)

    def store(self, size):
        """A new file for the core. Nobody else can name, open or replace it."""
        descriptor = os.open(self.folder / 'core', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        return os.fdopen(descriptor, 'wb')

    def stored(self):
        os.chmod(self.folder / 'core', 0o500)

    @staticmethod
    def control(folder):
        # The folder admits only the administrator, and the core does not ask for the secret here.
        return {'external-controller-unix': str(folder / 'control')}

    @staticmethod
    def owns(pid, control):
        return Path(control['external-controller-unix']).exists()

    def spawn(self, folder, payload):
        # The core starts programs that it finds in PATH and in variables of its own, so it gets a new environment.
        env = dict.fromkeys(('HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'TMPDIR'), str(folder))
        child = subprocess.Popen(
            [str(self.folder / 'core'), '-d', str(folder), '-f', '-'], cwd=folder, env=dict(env, PATH=PATH, LC_ALL='C'),
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
            umask=0o077, **self.identity())
        try:
            # The second process learns about it first. Without its configuration the core does nothing and ends.
            self._tell(core=child.pid)
            with child.stdin:
                child.stdin.write(payload)
        except OSError:
            child.kill()
            child.wait(5)
            raise UnblockError('core_start_failed') from None
        self._child = child
        return child

    def interrupt(self):
        if self._child is not None:
            if self._safe_to_stop():
                self._child.terminate()
            else:
                self._child.kill()   # sing-tun's normal close would delete another program's rules.

    def _safe_to_stop(self):
        return not hasattr(self.wall, 'safe_to_stop') or self.wall.safe_to_stop()

    @staticmethod
    def identity():
        return {'group': GROUP} if sys.platform == 'darwin' else {}

    def stopped(self, pid):
        with suppress(OSError, ValueError):
            self._tell(gone=pid)

    def guarded(self):
        """Whether the second process still stands by."""
        with suppress(ChildProcessError):
            return os.waitpid(self._watcher, os.WNOHANG)[0] == 0
        return False

    def close(self):
        if self.wall is not None:
            self.wall.clear()
        if self.folder is not None:
            shutil.rmtree(self.folder, ignore_errors=True)
        if self._bell is not None:
            with suppress(OSError, ValueError):
                self._tell(end=True)
                self._bell.close()


# -- more requests ---------------------------------------------------------

class Part:
    """More work for the administrator's process. A module named in `PARTS` has one class `Part` based on this one.

    `operations` is the whole list of its requests: the name that the application sends, with the name of the package in
    front of it (`home.open`), and the method that answers. The method gets the message and returns a dictionary, or raises
    `UnblockError`. It runs in a thread of its own and checks every field itself. Nothing here may take a path, a command
    or a free text from the message: whoever speaks may be any program of this account. The application asks with
    `Device.request('home.open', ...)`. It works the same way after a question of the system and through the lasting helper.
    """

    operations = {}

    def __init__(self, folder, running):
        self.folder = folder            # Closed for everybody else and empty at the start. It disappears with the session.
        self.running = running          # Whether the core works at this moment.

    def core_ended(self):
        """The core crashed or was stopped. What leads through the VPN has to be closed until another one works."""

    def close(self):
        """The end of the session in order, before the core stops. Also called when no request has come."""

    @staticmethod
    def recover(folder):
        """Put back what a killed process has left, from a journal that `Part` keeps in `folder`.

        Called at every start before the folder is emptied, and on macOS and Linux by the second process right after a kill.
        """


def _parts():
    return [import_module('.' + name, __package__).Part for name in PARTS]


def recover_parts(folder):
    for part in _parts():
        with noted():                           # One of them must not keep the others from their work.
            part.recover(folder)


# -- the session -----------------------------------------------------------

class Server:
    """Answers one application until it leaves."""

    def __init__(self, host, channel):
        self._host, self._channel = host, channel
        self._pool = ThreadPoolExecutor(WORKERS, thread_name_prefix='device')
        self._waiting, self._order = threading.BoundedSemaphore(MAX_WAITING), threading.RLock()
        self._over, self._heard = threading.Event(), time.monotonic()
        self._core, self._runs, self._port, self._streaming, self._closed = None, 0, 0, None, False
        self._more = [part(host.folder, self._works) for part in _parts()]
        self._work = {name: getattr(part, method) for part in self._more for name, method in part.operations.items()}
        self._work.update(start=self._start, load=self._load, call=self._call, watch=self._watch, stop=self._stop)

    def _works(self):
        core = self._core
        return core is not None and bool(self._port) and core.child.poll() is None

    def _each(self, name):
        for part in self._more:
            with noted():
                getattr(part, name)()

    def receive_core(self):
        """The bytes of the core. Only a pinned copy gets the right to run."""
        head = self._channel.receive(30)
        size, wanted = head.get('size') if type(head) is dict else None, pins()
        if type(size) is not int or size not in {item for item, _ in wanted}:
            raise UnblockError('binary_mismatch')
        digest, left = hashlib.sha256(), size
        with self._host.store(size) as stream:
            while left:
                block = self._channel.receive(30)
                if type(block) is not bytes or not 0 < len(block) <= left:
                    raise UnblockError('binary_mismatch')
                digest.update(block)
                stream.write(block)
                left -= len(block)
            stream.flush()
            os.fsync(stream.fileno())
        if (size, digest.hexdigest()) not in wanted:
            raise UnblockError('binary_mismatch')
        self._host.stored()

    def run(self):
        """Watch the core, the application and the second process. Returns when the session is over."""
        threading.Thread(target=self._read, daemon=True).start()
        before = time.monotonic()
        while not self._over.wait(.2):
            now = time.monotonic()
            if now - before > 5:                # The computer was asleep, and so was the application.
                self._heard = now
            before = now
            if now - self._heard > SILENCE or not self._host.guarded():
                return
            core = self._core
            if core is not None and not core.announced and core.child.poll() is not None:
                core.announced = True
                self._host.stopped(core.child.pid)
                self._pool.submit(self._crashed, core)

    def _crashed(self, core):
        self._say(dict(event='exit', run=core.number))
        self._each('core_ended')
        with self._order:
            if core is self._core:
                self._unless_closed()

    def _unless_closed(self):
        """Without the kill switch the network belongs to the person again as soon as there is no core."""
        if not self._closed:
            self._host.wall.drop()

    def finish(self, *_):
        self._over.set()

    def close(self):
        """The end of the session. A request that still waits for the core must not delay it."""
        if not self._order.acquire(timeout=3):
            self._host.interrupt()
            self._order.acquire()
        try:
            self._each('close')
            self._end_core()
        finally:
            self._order.release()

    def _end_core(self):
        core, self._core = self._core, None
        if core is not None:
            self._each('core_ended')
            core.stop()
            self._unless_closed()

    def _read(self):
        try:
            while not self._over.is_set():
                message = self._channel.receive()
                self._heard = time.monotonic()
                if type(message) is not dict or message.get('op') == 'end':
                    return
                if message.get('op') == 'ping':
                    continue
                if not self._waiting.acquire(blocking=False):
                    return                      # An honest application never asks so much at once.
                self._pool.submit(self._answer, message)
        except (EOFError, ValueError, RecursionError):
            pass
        finally:
            self._over.set()

    def _say(self, message):
        with suppress(EOFError):
            self._channel.send(message)

    def _answer(self, message):
        reply = dict(id=message.get('id'))
        try:
            work = self._work.get(message.get('op')) if type(message.get('op')) is str else None
            if work is None:
                raise UnblockError('invalid_request')
            reply.update(work(message))
        except UnblockError as exc:
            reply.update(error=exc.code, detail=exc.detail if type(exc.detail) in (int, str) else None)
        except Exception as exc:
            reply.update(error='device_failed', detail=_place_of(exc))
            report(reply['detail'])
        finally:
            self._waiting.release()
        self._say(reply)

    def _running(self, message):
        core = self._core
        if core is None or core.number != message.get('run') or core.child.poll() is not None:
            raise UnblockError('controller_unavailable')
        return core

    def _start(self, message):
        with self._order:
            if self._over.is_set():
                raise UnblockError('controller_unavailable')
            self._end_core()
            self._runs, self._port, self._streaming = self._runs + 1, 0, None
            self._core = Core(self._host, self._host.folder, self._runs)
            return dict(run=self._core.number)

    def _stop(self, message):
        with self._order:
            if self._core is not None and self._core.number == message.get('run'):
                self._end_core()                # The kill switch stays closed until the end of the session.
            return {}

    def _load(self, message):
        with self._order:
            core = self._running(message)
            config, options = configuration(message)
            wall = self._host.wall
            # The local bypass needs a way out, but system DNS still belongs to the adapter.
            past = options.desync_port is not None and (options.mode == 'blocked' or options.fragment)
            closed = message.get('kill_switch') is True and not past
            outside = (*profile.ROUTE_PROBES, *profile.targets(options.bypass_addresses)[1])
            if PLATFORM == 'linux':
                wall.answers = tuple(map(int, options.answer_ports))
                wall.multicast = bool(options.nearby and options.direct_private)
                wall.prepare(config['tun'])
                config['routing-mark'] = MARK
            payload = profile.encode(config).decode()
            self._closed = closed or options.dns_guard
            wall.dns_guard = options.dns_guard
            needs_link = closed
            if closed:
                wall.build(outside, options.direct_private, self._host.folder)
            else:
                needs_link = wall.open(outside)
            if PLATFORM == 'linux':
                wall.core_loading()
            try:
                status, raw = core.call('PUT', '/configs?force=true',
                                        dict(path='', payload=payload), timeout=60)
            finally:
                if PLATFORM == 'linux':
                    wall.core_loaded()
            if status == 204:
                self._port = message['port']
                if needs_link:
                    wall.opened()
            return dict(status=status, body=raw.decode('utf-8', 'replace'))

    def _call(self, message):
        method, path, timeout = message.get('method'), message.get('path'), message.get('timeout')
        body = _allowed(method, path, message.get('body'), self._port)
        core = self._running(message)
        timeout = timeout if type(timeout) in (int, float) and 0 < timeout <= 60 else 5
        status, raw = core.call(method, path, body, timeout=timeout)
        return dict(status=status, body=raw.decode('utf-8', 'replace'))

    def _watch(self, message):
        """One traffic report per second until this core ends."""
        with self._order:
            core = self._running(message)
            if self._streaming != core.number:
                self._streaming = core.number
                threading.Thread(target=self._meter, args=(core,), daemon=True).start()
        return {}

    def _meter(self, core):
        for line in core.lines('/traffic'):
            if self._over.is_set():
                return
            self._say(dict(event='traffic', run=core.number, line=line.decode('utf-8', 'replace')))


def _host():
    if os.name == 'nt':
        from .elevated_windows import Host
        return Host()
    return Posix()


def meet(argv, host):
    """The channel to the application that has asked, or an exit code. `PROTOCOL CHANNEL USER PROOF`.

    Nothing of the words is a secret, and a wrong one ends it at once.

    Before there is a channel only the exit code can tell the reason: 2 wrong words, 3 a refusal, 6 no answer of the
    application, and 1000 with the error number of the system.
    """
    if len(argv) != 4 or argv[0] != PROTOCOL or not re.fullmatch('[0-9a-f]{64}', argv[3]):
        return 2
    _, endpoint, owner, proof = argv
    if not re.fullmatch(r'\d{1,10}' if os.name == 'posix' else r'S(?:-\d{1,20}){2,16}', owner, re.A):
        return 2
    try:
        host.prepare(owner)
        channel = host.connect(endpoint, owner)
        with limited(channel, 10):
            first = channel.receive(10)
        token = first.get('token') if type(first) is dict else None
        if type(token) is not str or not hmac.compare_digest(hashlib.sha256(token.encode()).hexdigest(), proof):
            return 3
        return channel
    except (EOFError, TimeoutError, ValueError):
        return 6
    except OSError as exc:
        return 1000 + (getattr(exc, 'winerror', None) or exc.errno or 0)
    except UnblockError:
        return 3


def main(argv, host=None):
    """One session for the application that has asked, after a question of the system."""
    host = host or _host()
    met = meet(argv, host)
    if type(met) is int:
        return met
    from . import elevated_helper
    elevated_helper.clear_away()            # Somebody has given these rights just now. A helper with a known fault goes first.
    return converse(host, met)


def converse(host, channel, allowed=lambda: True):
    """One session: the core arrives, works and stops, and the network is as it was. Returns the exit code.

    `allowed` is asked once more when nobody can take the place of the session any more, see `elevated_helper`.
    """
    code, server = 0, None
    try:
        for name in ('SIGTERM', 'SIGINT', 'SIGHUP', 'SIGBREAK'):
            if hasattr(signal, name) and threading.current_thread() is threading.main_thread():
                signal.signal(getattr(signal, name), lambda *_: server and server.finish())
        host.open(channel)
        if not allowed():
            raise UnblockError('not_allowed')
        channel.send(dict(open=PROTOCOL))
        server = Server(host, channel)
        host.finish = server.finish             # The service manager of Windows sends no signal.
        with limited(channel, HAND):
            server.receive_core()
        channel.send(dict(ready=PROTOCOL))
        server.run()
    except UnblockError as exc:
        code = 4
        if exc.code not in _REFUSALS:
            report(exc.code)
        with suppress(EOFError):
            channel.send(dict(fatal=exc.code))
    except Exception as exc:
        code = 4
        if not isinstance(exc, (EOFError, TimeoutError)):       # Else the application has gone or says nothing.
            report(_place_of(exc))
        with suppress(EOFError):
            channel.send(dict(fatal='device_failed', detail=_place_of(exc)))
    finally:
        # The application waits for the end of the channel, so everything is back before that.
        if server is not None:
            with noted():
                server.close()
        with noted():
            host.close()
        channel.end()
    return code


def run(argv):
    """The whole process. It does not wait for threads that still talk to somebody who left."""
    try:
        try:
            from . import elevated_helper
        except ImportError:
            elevated_helper = None
        code = elevated_helper.main(argv) if elevated_helper is not None and argv[:1] and argv[0] in elevated_helper.WORDS else main(argv)
    except BaseException:                       # No text: it could quote a node, and nobody would read it.
        code = 5
    # Nobody reads the number of the lasting helper. systemd would list a failed one until the next restart, also when
    # the helper itself has been taken away meanwhile.
    os._exit(0 if argv[:1] == ['helper'] else code)
