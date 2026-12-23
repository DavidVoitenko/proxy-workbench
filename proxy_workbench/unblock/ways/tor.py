"""Tor as a source of exits: a private client process and local SOCKS nodes.

The application starts a tor that the person already has (a package, Tor
Browser or the Tor Expert Bundle), or the pinned bundle of `tor_bundle`.
`connect()` records the version and the SHA-256 of every program it will run. A
later start refuses files that have changed until the person connects them again.

    installation = connect(find()[0])
    tor = Tor(installation, folder, bridges=parse_many(text), countries=['de'])
    tor.start(); tor.wait_ready(); node = tor.to_node(); ...; tor.stop()

One instance owns its folder. `data` keeps the entry guards and the cached
directory between runs. Everything else lives in a folder of one run.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hmac
import math
import os
from os.path import isdir, isfile         # these answer no for a closed folder, Path raises before 3.14
from pathlib import Path
import re
import secrets
import shutil
import socket
import sys
import tempfile
import threading
import time

from ..nodes.model import Node, UnblockError
from .tor_bridges import (FIRST_RUN, TRANSPORTS, VANILLA, Bridge, Output, country_code, digest, finish, probe,
                          spawn, stage)


#: What the interface must say before the first use. Codes, not text.
WARNINGS = ('tor_exit_sees_plain_traffic',      # the exit relay reads everything that is not HTTPS
            'tor_sites_refuse',                 # many sites block Tor or ask for a captcha
            'tor_no_udp')                       # calls, games and QUIC do not work
VISIBLE = 'tor_visible_to_provider'             # added when no bridge hides the use of Tor
IDENTITY_PAUSE = 10                             # MAX_SIGNEWNYM_RATE of tor
MIN_VERSION = (0, 4)
MAX_NODES = 32
MAX_REPLY = 32 * 1024 * 1024
REPLY_TIMEOUT = 15              # a busy computer, not a slow network

_SUFFIX = '.exe' if os.name == 'nt' else ''
_EXE = 'tor' + _SUFFIX
_PROGRAMS = ('lyrebird', 'obfs4proxy', 'snowflake-client', 'webtunnel-client')
_VERSION = re.compile(r'^Tor version (\d+(?:\.\d+)+[\w-]*)', re.MULTILINE)
_SHA256 = re.compile('[0-9a-f]{64}')
_PAIR = re.compile(r'([A-Z]+)=("(?:[^"\\]|\\.)*"|\S*)')
_PORT = re.compile(r'127\.0\.0\.1:(\d{1,5})')

# Values of REASON in a bootstrap warning (tor, orconn_end_reason_to_control_string).
_REASONS = {'DONE': 'connection_closed', 'CONNECTREFUSED': 'connection_refused', 'IDENTITY': 'relay_identity',
            'CONNECTRESET': 'connection_reset', 'TIMEOUT': 'connection_timeout', 'NOROUTE': 'no_route',
            'IOERROR': 'connection_failed', 'RESOURCELIMIT': 'resource_limit', 'TLS_ERROR': 'tls_failed',
            'PT_MISSING': 'transport_failed', 'MISC': 'connection_failed'}

# Only the program's own log explains these, the most telling first. The text itself is never
# shown: it may name a bridge.
_LOG_REASONS = tuple((re.compile(pattern, re.IGNORECASE), code) for pattern, code in (
    (r'another Tor process is running', 'tor_already_running'),
    (r'clock is .*(behind|ahead)|skewed time', 'clock_skew'),
    (r'Could not bind to', 'port_unavailable'),
    (r'Failed to parse/validate config|Reading config failed', 'tor_config_rejected'),
    (r'Managed proxy .*(failed at launch|failed the configuration|terminated with status|any pluggable)',
     'transport_failed')))


# The person's own tor


def _remove(folder, patience=2.0):
    """Windows keeps the files of a process that has just ended open for a moment."""
    until = time.monotonic() + patience
    while True:
        shutil.rmtree(folder, ignore_errors=True)
        if not isdir(folder) or time.monotonic() >= until:
            return
        time.sleep(.05)


@dataclass(frozen=True)
class Plugin:
    """A transport program and what it said it can do."""

    path: str
    sha256: str
    transports: tuple


@dataclass(frozen=True)
class Installation:
    path: str
    version: str
    sha256: str
    libraries: tuple = field(default=(), repr=False)    # (path, SHA-256) of shared libraries beside tor
    plugins: tuple = ()
    geoip: str | None = None
    geoip6: str | None = None

    @property
    def transports(self):
        return tuple(name for name in TRANSPORTS if any(name in plugin.transports for plugin in self.plugins))

    def plugin(self, transport):
        return next((plugin for plugin in self.plugins if transport in plugin.transports), None)

    def to_dict(self):
        """For the application's settings. Paths and checksums, no secrets."""
        return dict(path=self.path, version=self.version, sha256=self.sha256,
                    libraries=[list(item) for item in self.libraries], geoip=self.geoip, geoip6=self.geoip6,
                    plugins=[dict(path=plugin.path, sha256=plugin.sha256, transports=list(plugin.transports))
                             for plugin in self.plugins])

    @classmethod
    def from_dict(cls, data):
        def text(value, pattern=None):
            if type(value) is not str or not value or pattern and not pattern.fullmatch(value):
                raise ValueError
            return value

        try:
            plugins = tuple(Plugin(text(item['path']), text(item['sha256'], _SHA256),
                                   tuple(name for name in TRANSPORTS if name in item['transports']))
                            for item in data['plugins'])
            libraries = tuple((text(path), text(checksum, _SHA256)) for path, checksum in data['libraries'])
            places = [data[name] if data[name] is None else text(data[name]) for name in ('geoip', 'geoip6')]
            return cls(text(data['path']), text(data['version']), text(data['sha256'], _SHA256),
                       libraries, plugins, *places)
        except (KeyError, TypeError, ValueError):
            raise UnblockError('invalid_tor_settings') from None

    def verify(self):
        """The programs are still the ones that were connected."""
        for path, checksum in ((self.path, self.sha256), *self.libraries):
            if not isfile(path):
                raise UnblockError('tor_missing', Path(path).name)
            if digest(path) != checksum:
                raise UnblockError('tor_changed', Path(path).name)
        # Windows and LD_LIBRARY_PATH take a library from this folder before the one of the system.
        known = {path for path, _ in self.libraries}
        for item in _libraries(self.path):
            if str(item) not in known:
                raise UnblockError('tor_changed', item.name)


def _which(name):
    """A program from PATH. `shutil.which` would also run one from the current folder on Windows."""
    for folder in os.get_exec_path():
        place = os.path.join(folder, name + _SUFFIX)
        if os.path.isabs(place) and isfile(place) and os.access(place, os.X_OK):
            return place
    return None


def find():
    """Existing tor programs in the usual places, best first. Starts nothing."""
    home = Path.home()
    browser = Path('Browser') / 'TorBrowser' / 'Tor' / _EXE
    places = [_which('tor')]
    if sys.platform == 'darwin':
        places += [root / 'Tor Browser.app' / 'Contents' / 'MacOS' / 'Tor' / _EXE
                   for root in (Path('/Applications'), home / 'Applications')]
        places += ['/opt/homebrew/bin/tor', '/usr/local/bin/tor', '/opt/local/bin/tor']
    elif os.name == 'nt':
        roots = [home / 'Desktop', home / 'OneDrive' / 'Desktop', home / 'Downloads']
        roots += [Path(os.environ[name]) for name in ('LOCALAPPDATA', 'PROGRAMFILES') if os.environ.get(name)]
        places += [root / 'Tor Browser' / browser for root in roots]
    else:
        places += ['/usr/bin/tor', '/usr/sbin/tor', '/usr/local/bin/tor']
        places += [root / 'tor-browser' / browser for root in (home, home / 'Desktop', home / 'Downloads')]
        places += sorted(home.glob(f'.local/share/torbrowser/tbb/*/tor-browser/{browser.as_posix()}'))
    result = []
    for place in places:
        if place and isfile(place) and str(place) not in result:
            result.append(str(place))
    return result


def _command(path):
    return [str(path)]


def _locate(path):
    """The program itself, or the one inside a chosen folder or application."""
    path = Path(path).expanduser().absolute()
    if isdir(path):
        for inner in ('', 'tor', 'Tor', 'Contents/MacOS/Tor', 'Browser/TorBrowser/Tor', 'TorBrowser/Tor'):
            if isfile(path / inner / _EXE):
                return path / inner / _EXE
    if not isfile(path):
        raise UnblockError('tor_missing')
    return path


def _version(path, timeout, cancel):
    with tempfile.TemporaryDirectory(prefix='pwb-tor-', ignore_cleanup_errors=True) as folder:
        try:
            process = spawn([*_command(path), '--version'], folder, _library_path(path))
        except OSError:
            raise UnblockError('tor_invalid') from None
        output = Output(process.stdout)
        try:
            output.wait(lambda lines: False, timeout, cancel)
        finally:
            ended = output.closed
            status = finish(process, 5 if ended else 0)
    if not ended:
        raise UnblockError('tor_invalid' if output.lines else 'tor_start_timeout')
    # Apple silicon kills a program whose signature does not match, before it runs.
    # The arm64 build of the Expert Bundle 16.0.4 is like that, the one in Tor Browser is not.
    if sys.platform == 'darwin' and status == -9 and not output.lines:
        raise UnblockError('tor_signature_invalid')
    match = _VERSION.search('\n'.join(output.lines))
    if status or not match:
        raise UnblockError('tor_invalid')
    if tuple(int(part) for part in re.findall(r'\d+', match[1])[:2]) < MIN_VERSION:
        raise UnblockError('tor_outdated', match[1])
    return match[1]


def _libraries(path):
    """Tor Browser and the Expert Bundle keep their libraries beside the program."""
    found = sorted(item for pattern in ('*.dll', '*.dylib', '*.so', '*.so.*')
                   for item in Path(path).resolve().parent.glob(pattern) if isfile(item))
    return found[:64]


def _library_path(path):
    if sys.platform.startswith('linux') and _libraries(path):
        return (('LD_LIBRARY_PATH', str(Path(path).resolve().parent)),)
    return ()


def _roots(path):
    return list(dict.fromkeys((path.parent, path.resolve().parent)))


def _programs(path):
    """Transport programs of this tor, then the ones installed as packages."""
    result = {}
    for name in _PROGRAMS:
        places = [root / inner / (name + _SUFFIX) for root in _roots(path)
                  for inner in ('PluggableTransports', 'pluggable_transports', '')]
        for place in (*places, _which(name)):
            if place and isfile(place):
                result.setdefault(Path(place).resolve(), str(place))
                break
    return list(result.values())


def _geoip(path, name):
    for root in _roots(path):
        for inner in ('.', '../data', '../Data/Tor', '../../Resources/TorBrowser/Tor', '../share/tor'):
            place = root / inner / name
            if isfile(place):
                return str(place.resolve())
    return None


def connect(path, plugins=(), timeout=FIRST_RUN, cancel=None):
    """Check a chosen tor and record what exactly will run. `plugins` adds transport programs.

    Usually a matter of seconds. `timeout` is for each program: the first run of a new one can be
    slow. `cancel` is a `threading.Event` that ends the wait.
    """
    path = _locate(path)
    # Checksums come first: a file replaced during the check fails at the start.
    checksum, libraries = digest(path), tuple((str(item), digest(item)) for item in _libraries(path))
    version = _version(path, timeout, cancel)
    found, chosen = [], [str(Path(item).expanduser().absolute()) for item in plugins]
    for program in dict.fromkeys((*chosen, *_programs(path))):
        known = {name for plugin in found for name in plugin.transports}
        program_sum, transports = probe(program, timeout, cancel)
        if program in chosen and not transports:
            raise UnblockError('transport_failed', Path(program).name)
        useful = tuple(name for name in transports if name not in known)
        if useful:
            found.append(Plugin(program, program_sum, useful))
    return Installation(str(path), version, checksum, libraries, tuple(found),
                        _geoip(path, 'geoip'), _geoip(path, 'geoip6'))


# Configuration


def _quote(value):
    text = str(value)
    if not text.isascii() or not text.isprintable():
        raise UnblockError('invalid_path')
    return '"' + text.replace('\\', '\\\\').replace('"', '\\"') + '"'


def torrc(bridges=(), plugins=(), countries=(), geoip=(), owner=None):
    """The configuration of one run. Paths are relative to the run's folder.

    `plugins` are (file name, transports), `geoip` the paths for IPv4 and IPv6.
    """
    lines = ['DataDirectory ../data', 'SocksPort 127.0.0.1:auto IsolateSOCKSAuth',
             'ControlPort 127.0.0.1:auto', 'ControlPortWriteToFile control.port',
             'CookieAuthentication 1', 'CookieAuthFile control.cookie',
             'ClientOnly 1', 'AvoidDiskWrites 1', 'SafeLogging 1', 'Log notice stdout',
             'DormantCanceledByStartup 1']
    if owner:
        lines.append(f'__OwningControllerProcess {int(owner)}')
    lines += [f'{name} {_quote(path)}' for name, path in zip(('GeoIPFile', 'GeoIPv6File'), geoip) if path]
    if countries:
        lines.append(f'ExitNodes {_exits(countries)}')
    if bridges:
        lines.append('UseBridges 1')
        lines += [f'ClientTransportPlugin {",".join(names)} exec {name}' for name, names in plugins]
        lines += [f'Bridge {_quote(bridge.line)}' for bridge in bridges]
    return ''.join(line + '\n' for line in lines)


def _countries(values):
    if isinstance(values, str):
        raise UnblockError('invalid_country')
    return tuple(dict.fromkeys(country_code(value) for value in values))


def _exits(countries):
    return ','.join('{%s}' % country for country in countries)


def _private(path, text=''):
    with open(path, 'x', encoding='ascii', newline='\n', opener=lambda name, flags: os.open(name, flags, 0o600)) as out:
        out.write(text)


# Control port (control-spec)


class _Lost(Exception):
    """The control connection ended. Tor exits with it."""


class _Control:
    def __init__(self, number):
        self._socket = socket.create_connection(('127.0.0.1', number), REPLY_TIMEOUT)
        self._file = self._socket.makefile('rb')
        self._turn, self.closed = threading.Lock(), False

    def close(self):
        self.closed = True
        for item in (self._file, self._socket):
            try:
                item.close()
            except OSError:
                pass

    def _line(self, room):
        line = self._file.readline(room + 1)
        if len(line) > room or not line.endswith(b'\n'):
            raise _Lost
        return line.rstrip(b'\r\n').decode('utf-8', 'replace'), room - len(line)

    def ask(self, command):
        """Reply lines without their status, with multi-line data attached to its line."""
        with self._turn:
            try:
                self._socket.sendall(command.encode('ascii') + b'\r\n')
                result, room = [], MAX_REPLY
                while True:
                    line, room = self._line(room)
                    status, sign, text = line[:3], line[3:4], line[4:]
                    if sign == '+':
                        data = []
                        while True:
                            part, room = self._line(room)
                            if part == '.':
                                break
                            data.append(part.removeprefix('.'))
                        text += '\n'.join(data)
                    if status == '650':         # an event, never subscribed to
                        continue
                    result.append(text)
                    if sign == ' ':
                        break
                    if sign not in ('-', '+'):
                        raise _Lost
            except (OSError, ValueError, _Lost):
                # After a timeout the next answer would belong to this question.
                self.close()
                raise _Lost from None
        if status != '250':
            raise UnblockError('tor_control_refused', status if status.isdigit() else None)
        return result

    def login(self, cookie):
        """SAFECOOKIE: tor proves that it knows the cookie first, so it never goes to a stranger."""
        nonce = secrets.token_bytes(32)
        match = re.fullmatch('AUTHCHALLENGE SERVERHASH=([0-9A-Fa-f]{64}) SERVERNONCE=([0-9A-Fa-f]{64})',
                             self.ask(f'AUTHCHALLENGE SAFECOOKIE {nonce.hex()}')[0])
        if not match:
            raise UnblockError('tor_control_refused')
        message = cookie + nonce + bytes.fromhex(match[2])

        def proof(name):
            return hmac.digest(f'Tor safe cookie authentication {name} hash'.encode(), message, 'sha256')

        if not hmac.compare_digest(proof('server-to-controller'), bytes.fromhex(match[1])):
            raise UnblockError('tor_control_refused')
        self.ask('AUTHENTICATE ' + proof('controller-to-server').hex())

    def info(self, *keys):
        reply = self.ask('GETINFO ' + ' '.join(keys))
        return dict(line.partition('=')[::2] for line in reply if '=' in line)


# The process


class Tor:
    """One private tor client. The methods may be called from different threads."""

    def __init__(self, installation, folder, bridges=(), countries=()):
        self.installation, self.folder = installation, Path(folder).absolute()
        self._countries = _countries(countries)
        bridges = tuple(bridges)
        if not all(isinstance(bridge, Bridge) for bridge in bridges):
            raise UnblockError('invalid_bridge')
        available = (VANILLA, *installation.transports)
        self._bridges = tuple(dict.fromkeys(item for item in bridges if item.transport in available))
        self._skipped = tuple(sorted({item.transport for item in bridges if item.transport not in available}))
        if bridges and not self._bridges:
            # Without this check tor would quietly connect with no bridge at all.
            raise UnblockError('tor_transport_missing', ', '.join(self._skipped))
        self._life, self._identity, self._cancel = threading.Lock(), threading.Lock(), threading.Event()
        self._process = self._output = self._control = self._run = self._socks = None
        self._failure = self._known_exits = None
        self._starting = False
        self._identity_at = -math.inf

    def __repr__(self):
        return f'Tor({self.installation.version}, bridges={len(self._bridges)}, countries={self._countries})'

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *_):
        self.stop()

    @property
    def running(self):
        process, control = self._process, self._control
        return bool(process and process.poll() is None and self._socks and control and not control.closed)

    # Start and stop

    def start(self, timeout=FIRST_RUN):
        """Return when the local port accepts connections. The network is ready later, see `wait_ready`."""
        with self._life:
            if self.running:
                raise UnblockError('tor_running')
            # Before the slow steps below, so that a `stop` during any of them is not forgotten.
            self._cancel.clear()
            self._starting, self._failure = True, None
            try:
                self._close()
                self._launch(time.monotonic() + timeout)
            except _Lost:
                self._failure = self._log_reason() or 'tor_exited'
                self._close()
                raise UnblockError(self._failure) from None
            except BaseException as exc:
                code = exc.code if isinstance(exc, UnblockError) else 'tor_failed'
                self._failure = None if code == 'cancelled' else code
                self._close()
                raise
            finally:
                self._starting = False

    def _launch(self, deadline):
        self.installation.verify()
        try:
            for folder in (self.folder, self.folder / 'data'):
                folder.mkdir(mode=0o700, parents=True, exist_ok=True)
                os.chmod(folder, 0o700)
            self._run = Path(tempfile.mkdtemp(prefix='run-', dir=self.folder))
            _private(self._run / 'torrc', torrc(self._bridges, self._stage_plugins(), self._countries,
                                               self._stage_geoip(), os.getpid()))
            _private(self._run / 'defaults')    # the system's own defaults must not apply
            self._process = spawn([*_command(self.installation.path), '--defaults-torrc', 'defaults',
                                   '-f', 'torrc'], self._run, _library_path(self.installation.path))
        except OSError:
            raise UnblockError('tor_start_failed') from None
        self._output = Output(self._process.stdout)
        number, cookie = self._handshake(deadline)
        try:
            control = _Control(number)
        except OSError:
            raise _Lost from None
        try:
            control.login(cookie)
            # From here tor ends with this connection, even if this process is killed.
            # The process check of the torrc stays on. The spec suggests to reset it now, but any
            # configuration change kills a transport program that is still starting, and a
            # signal between its fork and exec makes tor itself exit.
            control.ask('TAKEOWNERSHIP')
            listeners = control.info('net/listeners/socks').get('net/listeners/socks', '')
        except BaseException:
            control.close()
            raise
        self._control = control
        if self._countries:
            self._need_geoip()
        match = _PORT.search(listeners)
        if not match:
            raise UnblockError('port_unavailable')
        # Tor holds the lock of the data folder now, so other runs here are leftovers of a crash.
        for old in self.folder.glob('run-*'):
            if old != self._run:
                shutil.rmtree(old, ignore_errors=True)
        self._socks = int(match[1])

    def _stage_plugins(self):
        result = {}
        for transport in dict.fromkeys(bridge.transport for bridge in self._bridges):
            if transport != VANILLA:
                result.setdefault(self.installation.plugin(transport), []).append(transport)
        lines = []
        for number, (plugin, transports) in enumerate(result.items()):
            name = f'pt{number}' + ('.exe' if os.name == 'nt' else '')
            if stage(plugin.path, self._run / name) != plugin.sha256:
                raise UnblockError('tor_changed', Path(plugin.path).name)
            # A bare name would be searched for in PATH on Windows.
            lines.append((os.path.join('.', name), transports))
        return lines

    def _stage_geoip(self):
        result = []
        for number, path in enumerate((self.installation.geoip, self.installation.geoip6)):
            if path and not isfile(path):
                path = None
            elif path and not (path.isascii() and path.isprintable()):
                # Tor on Windows reads paths in the system code page.
                name = f'geoip{number}'
                shutil.copyfile(path, self._run / name)
                path = name
            result.append(path)
        return result

    def _handshake(self, deadline):
        """The control port and the cookie, as soon as tor has written both."""
        while True:
            if self._cancel.is_set():
                raise UnblockError('cancelled')
            if self._process.poll() is not None:
                raise _Lost
            try:
                match = _PORT.search((self._run / 'control.port').read_text('ascii'))
                cookie = (self._run / 'control.cookie').read_bytes()
                if match and len(cookie) == 32:
                    return int(match[1]), cookie
            except (OSError, ValueError):
                pass
            if time.monotonic() > deadline:
                raise UnblockError('tor_start_timeout')
            self._cancel.wait(0.05)

    def stop(self):
        """End the process and remove the files of this run. Safe to repeat and during a start."""
        self._cancel.set()
        with self._life:
            self._failure = None
            self._close()

    def _close(self):
        control, process, run = self._control, self._process, self._run
        self._control = self._socks = self._known_exits = None
        try:
            patient = control and not control.closed
            if patient:
                try:
                    control.ask('SIGNAL SHUTDOWN')
                except (_Lost, UnblockError):
                    pass
                control.close()
            if process:
                finish(process, 3 if patient else 0)
        finally:
            self._process = self._output = self._run = None
            if run:
                _remove(run)

    # State

    def _log_reason(self):
        process, output = self._process, self._output
        if process and output and process.poll() is not None:
            output.wait(lambda lines: False, 1)     # the last words may still be on their way
        text = '\n'.join(output.lines) if output else ''
        return next((code for pattern, code in _LOG_REASONS if pattern.search(text)), None)

    def _view(self, status, progress=0, phase=None, reason=None, serious=False):
        warnings = WARNINGS if self._bridges else (*WARNINGS, VISIBLE)
        return dict(status=status, progress=progress, phase=phase, reason=reason, serious=serious,
                    version=self.installation.version, bridges=len(self._bridges),
                    transports=sorted({bridge.transport for bridge in self._bridges}),
                    skipped=list(self._skipped), countries=list(self._countries), warnings=list(warnings))

    def state(self):
        """Where tor is now, safe for the interface.

        `status`: off, starting, bootstrapping, ready, interrupted (was ready,
        has no circuit now) or failed. `phase` is tor's own bootstrap tag,
        `reason` a closed code, `serious` means that tor itself gave up hope.
        """
        process, output, control, failure = self._process, self._output, self._control, self._failure
        info, stopped = None, self._cancel.is_set()
        if self._starting and not stopped:
            return self._view('starting')
        if not stopped and control is not None and process is not None and process.poll() is None:
            try:
                info = control.info('status/bootstrap-phase', 'status/circuit-established')
            except (_Lost, UnblockError):
                pass
        if info is None:
            if process is not None and not self._cancel.is_set():
                failure = self._log_reason() or 'tor_exited'
            return self._view('failed' if failure else 'off', reason=failure, serious=bool(failure))
        pairs = {key: value.strip('"') for key, value in _PAIR.findall(info.get('status/bootstrap-phase', ''))}
        progress = int(pairs['PROGRESS']) if pairs.get('PROGRESS', '').isdigit() else 0
        phase = pairs['TAG'] if re.fullmatch(r'\w{1,40}', pairs.get('TAG', '')) else None
        reason, serious = None, pairs.get('RECOMMENDATION') == 'warn'
        if progress >= 100 and info.get('status/circuit-established') == '1':
            if output:
                output.clear()      # a problem of the start does not explain a later one
            return self._view('ready', 100, phase)
        if self._countries and progress >= 45 and self._exit_missing():
            reason, serious = 'no_exit_in_country', True
        elif progress >= 100:
            return self._view('interrupted', 100, phase, self._log_reason() or 'no_circuit')
        elif 'REASON' in pairs:
            reason = _REASONS.get(pairs['REASON'], 'connection_failed')
        return self._view('bootstrapping', progress, phase, self._log_reason() if reason is None else reason, serious)

    def wait_ready(self, timeout=180, changed=None):
        """Wait for the network. `changed(state)` gets every new state. Tor keeps trying after a timeout."""
        end, last = time.monotonic() + timeout, None
        while True:
            state = self.state()
            if state != last and changed:
                changed(state)
            last = state
            if state['status'] == 'ready':
                return state
            if state['status'] in ('failed', 'off') or self._cancel.is_set():
                raise UnblockError('cancelled' if self._cancel.is_set() else state['reason'] or 'tor_not_running')
            if state['reason'] == 'no_exit_in_country':
                raise UnblockError('no_exit_in_country')        # waiting cannot help
            if time.monotonic() >= end:
                raise UnblockError('tor_bootstrap_timeout', state['reason'])
            self._cancel.wait(0.25)

    def answering(self):
        """The bridges that have answered in this run. One without a fingerprint cannot be told, so it counts too."""
        rows = self._ask('info', 'entry-guards').get('entry-guards', '')
        up = {match[1].upper() for match in re.finditer(r'(?m)^\$([0-9A-Fa-f]{40})\S* up\b', rows)}
        return tuple(item for item in self._bridges if item.fingerprint is None or item.fingerprint in up)

    # Exits

    def _ask(self, method, *arguments):
        control = self._control
        if control is None:
            raise UnblockError('tor_not_running')
        try:
            return getattr(control, method)(*arguments)
        except _Lost:
            raise UnblockError('tor_not_running') from None

    def new_identity(self, wait=False):
        """Use other circuits for new connections. Open connections keep the old ones.

        Tor honors this once in ten seconds. Earlier calls fail with the
        seconds left in `detail`, or sleep through the pause with `wait=True`.
        """
        if not self._identity.acquire(blocking=wait):
            raise UnblockError('tor_identity_pause', IDENTITY_PAUSE)
        try:
            left = self._identity_at + IDENTITY_PAUSE - time.monotonic()
            if left > 0 and not wait:
                raise UnblockError('tor_identity_pause', math.ceil(left))
            if left > 0 and self._cancel.wait(left):
                raise UnblockError('cancelled')
            status = self.state()['status']
            if status != 'ready':
                raise UnblockError('tor_not_running' if status in ('failed', 'off') else 'tor_not_ready')
            self._ask('ask', 'SIGNAL NEWNYM')
            self._identity_at = time.monotonic()
        finally:
            self._identity.release()

    def _need_geoip(self):
        """Without the database tor accepts a country and then never finds an exit."""
        key = 'ip-to-country/ipv4-available'
        if self._ask('info', key).get(key) != '1':
            raise UnblockError('tor_geoip_missing')

    def set_countries(self, countries):
        """Change the exit countries of a running tor. An empty list allows any.

        A new choice ends open connections: they leave through the old exits.
        """
        countries = _countries(countries)
        if self.state()['phase'] in (None, 'starting'):
            raise UnblockError('tor_not_ready')     # see TAKEOWNERSHIP in `_launch`
        if countries and not self.exit_countries().keys() & set(countries):
            raise UnblockError('no_exit_in_country')
        self._ask('ask', f'SETCONF ExitNodes="{_exits(countries)}"' if countries else 'RESETCONF ExitNodes')
        self._countries = countries
        if countries:
            self._drop_circuits()

    def _circuits(self):
        """Circuit numbers with the conflux set each belongs to, or None."""
        result = {}
        for line in self._ask('info', 'circuit-status').get('circuit-status', '').splitlines():
            match = re.match('[A-Za-z0-9]{1,16}(?= )', line)
            if match:
                joined = re.search(r' CONFLUX_ID=(\w+)', line)
                result[match[0]] = joined and joined[1]
        return result

    def _drop_circuits(self):
        """Close everything that was built before a new country applies.

        Tor would go on using these circuits. When one leg of a conflux set
        closes, tor also starts another leg to the same old exit, so the set is
        followed by its identifier until nothing of it is left.
        """
        old = self._circuits()
        sets = {name for name in old.values() if name}
        for _ in range(50):
            left = [number for number, name in self._circuits().items() if number in old or name in sets]
            if not left:
                return
            for number in left:
                try:
                    self._ask('ask', f'CLOSECIRCUIT {number}')
                except UnblockError as exc:
                    if exc.code != 'tor_control_refused':       # already closed with its set
                        raise
        raise UnblockError('tor_circuits_remain')

    def exit_countries(self):
        """Usable exits in each country, for a choice in the interface. Needs a loaded directory."""
        addresses, address = {}, None
        for line in self._ask('info', 'ns/all').get('ns/all', '').splitlines():
            words = line.split()
            if words[:1] == ['r'] and len(words) >= 6:
                address = words[-3]
            elif words[:1] == ['s'] and address and re.fullmatch('[0-9.]{7,15}', address):
                if {'Exit', 'Running', 'Valid'} <= set(words) and 'BadExit' not in words:
                    addresses[address] = addresses.get(address, 0) + 1
                address = None
        if not addresses:
            raise UnblockError('tor_not_ready')
        self._need_geoip()
        result, places = {}, list(addresses)
        for start in range(0, len(places), 200):
            keys = [f'ip-to-country/{place}' for place in places[start:start + 200]]
            for key, country in self._ask('info', *keys).items():
                if re.fullmatch('[a-z]{2}', country.lower()):
                    country = country.lower()
                    result[country] = result.get(country, 0) + addresses[key.removeprefix('ip-to-country/')]
        self._known_exits = dict(sorted(result.items(), key=lambda item: (-item[1], item[0])))
        return dict(self._known_exits)

    def _exit_missing(self):
        """The usual reason of a start that never ends when a country is chosen."""
        try:
            known = self._known_exits or self.exit_countries()
        except UnblockError:
            return False
        return not any(country in known for country in self._countries)

    @property
    def programs(self):
        """The files that run now: Tor and its transports."""
        run = self._run
        return (self.installation.path, *(sorted(map(str, run.glob('pt*'))) if run else ()))

    def to_node(self, name='Tor', stream=None):
        """A SOCKS5 node on this computer.

        Nodes with different `stream` labels use separate circuits, usually with
        different exits. Site names are resolved by the exit, not here.
        """
        if not self.running:
            raise UnblockError('tor_not_running')
        options = {'type': 'socks5', 'server': '127.0.0.1', 'port': self._socks, 'udp': False}
        if stream is not None:
            options.update(username='pwb', password=str(stream))
        return Node.build(options, name)

    def to_nodes(self, count, name='Tor'):
        """Several independent exits for a pool, for example one for each browser profile."""
        if type(count) is not int or not 1 <= count <= MAX_NODES:
            raise UnblockError('invalid_field')
        return [self.to_node(f'{name} {number}', stream=number) for number in range(1, count + 1)]
