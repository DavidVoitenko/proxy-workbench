"""The whole computer through the VPN: one confirmation of the system for one session.

`Device` starts the administrator's process of `elevated_host` with the question that the system itself asks:
the password window on macOS, UAC on Windows, polkit on Linux. Nothing is installed, and nothing of it
stays. A `Core` made by it looks to `runtime.Session` like any other, but the process belongs to the
administrator, and every request goes through a private channel that accepts a short list of them.

A new core after a crash or other settings need no second question. When the administrator's process is gone,
the session ends: a new question that nobody has asked for would teach people to confirm anything.

Whoever has agreed to it once has a lasting helper instead, see `elevated_helper`. It answers in place of the question,
and everything after the first word is the same.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager, suppress
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import queue
import re
import secrets
import shlex
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time

from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.base.i18n import tr
from . import controller, elevated_host as host
try:
    from . import elevated_helper
except ImportError:
    elevated_helper = None
from ..nodes.model import UnblockError


PLATFORM = host.PLATFORM
#: Seconds for the person, for the start after the answer, for the core on its way, and between two signs of life.
ASK, MEET, HAND, PULSE = 300.0, 30.0, 90.0, 10.0
_ADMINISTRATOR = 0
#: OpenSSL loads libraries that its variables name, and UAC passes on the variables of the person.
_START = ('import os, sys; [os.environ.pop(name) for name in [*os.environ] if name.upper().startswith("OPENSSL")]; '
          'sys.path.insert(0, sys.argv.pop(1)); from proxy_workbench.unblock.connection.elevated_host import run; '
          'run(sys.argv[1:])')
_TOOLS = ('/usr/bin', '/bin', '/usr/local/bin', '/run/wrappers/bin')
_PUBLIC = {socket.AF_INET: '8.8.8.8', socket.AF_INET6: '2001:4860:4860::8888'}
#: Addresses inside `profile.ROUTE_PROBES`, which no TUN of ours takes.
_OUTSIDE = {socket.AF_INET: ('192.0.2.1', 9), socket.AF_INET6: ('2001:db8::1', 9, 0, 0)}
_TUNNEL = re.compile(r'(?:utun|tun|tap|wg|wireguard|ppp|ipsec|tailscale|nordlynx|proton)', re.IGNORECASE)
_cards = {}


# -- what this computer can do ---------------------------------------------

def administrator():
    if os.name == 'nt':
        from . import elevated_windows
        return elevated_windows.administrator()
    return os.geteuid() == _ADMINISTRATOR


def _pkexec():
    return next((path for folder in _TOOLS if os.access(path := folder + '/pkexec', os.X_OK)), None)


def available():
    """How this system will ask, as `platform` and `how`. None when it cannot, see `problem`."""
    if administrator():
        how = 'direct'
    elif sys.platform == 'darwin':
        how = 'osascript' if os.access('/usr/bin/osascript', os.X_OK) else None
    elif sys.platform == 'win32':
        how = 'uac'
    else:
        how = 'pkexec' if sys.platform == 'linux' and _pkexec() else None
    return dict(platform=PLATFORM, how=how) if how else None


def problem():
    """Why the whole-computer mode is not offered here, as a code."""
    if available():
        return None
    return 'pkexec_missing' if sys.platform == 'linux' else 'device_unavailable'


def _source(family, target):
    """The address of this computer that the system would use. Nothing is sent."""
    with socket.socket(family, socket.SOCK_DGRAM) as probe:
        probe.connect(target)
        return probe.getsockname()[0].partition('%')[0]


def _linux_link(family, source):
    """The name of the network card with this address."""
    if family == socket.AF_INET6:
        wanted = ipaddress.ip_address(source).packed.hex()
        rows = map(str.split, Path('/proc/net/if_inet6').read_text(encoding='ascii').splitlines())
        return next((row[5] for row in rows if row[0] == wanted), None)
    import fcntl
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        for _, name in socket.if_nameindex():
            with suppress(OSError):             # SIOCGIFADDR. A card without an address answers with an error.
                row = fcntl.ioctl(sock, 0x8915, struct.pack('256s', name.encode()[:15]))
                if socket.inet_ntoa(row[20:24]) == source:
                    return name
    return None


def _default_links(family):
    """The cards with a default route, those behind the first one included."""
    six = family == socket.AF_INET6
    if sys.platform == 'darwin':
        rows = map(str.split, host._run(['/usr/sbin/netstat', '-rn', '-f', 'inet6' if six else 'inet'])[1].splitlines())
        return {row[3] for row in rows if len(row) > 3 and row[0] == 'default'}
    rows = map(str.split, Path('/proc/net/ipv6_route' if six else '/proc/net/route').read_text('ascii').splitlines())
    found = {row[9] for row in rows if row[:2] == ['0' * 32, '00'] and row[3] == '00'} if six else {
        row[0] for row in rows if row[1] == row[7] == '0' * 8}
    return found - {'lo', '*'}                  # These stand for a refusal.


def _line(name, links):
    """Whether PPP is the way to the internet itself: PPPoE or a modem.

    A VPN over PPP lies on such a way, and the card beneath it keeps a default route of its own.
    """
    return name.lower().startswith('ppp') and not [
        link for link in links if link != name and (link.lower().startswith('ppp') or not _TUNNEL.match(link))]


def _tunnel(name):
    """The tunnel interface or its known type, when its name says nothing."""
    card = Path('/sys/class/net') / name
    if _TUNNEL.match(name) or (card / 'tun_flags').exists():
        return name
    # sysfs uevent fits in a kernel page. Keep only the device type.
    if 'DEVTYPE=wireguard' in (card / 'uevent').read_text(encoding='ascii', errors='replace').splitlines():
        return 'wireguard'
    return None


def behind_tunnel(address):
    """Whether this address of a Linux computer is that of a VPN card."""
    address = ipaddress.ip_address(address)
    family = socket.AF_INET6 if address.version == 6 else socket.AF_INET
    with suppress(OSError):
        name = _linux_link(family, str(address))
        return name is not None and _tunnel(name) is not None and not _line(name, _default_links(family))
    return False


def _tunnel_link(family):
    address = _PUBLIC[family]
    if sys.platform == 'darwin':
        kind = '-inet6' if family == socket.AF_INET6 else '-inet'
        status, text = host._run(['/sbin/route', '-n', 'get', kind, address])
        found = re.search(r'^\s*interface: (\S{1,64})$', text[:65536], re.MULTILINE)
        if status or not found:
            raise OSError
        name = found[1]
        if not _TUNNEL.match(name):
            return None
    else:
        name = _linux_link(family, _source(family, (address, 9)))
        if not name:
            raise OSError
        name = _tunnel(name)
        if not name:
            return None
    if name.lower().startswith('ppp') and _line(name, _default_links(family)):
        return None
    return name


def tunnel_name():
    """A fixed family name, never the private label of an interface. Empty means the lookup failed."""
    if sys.platform == 'win32':
        from . import elevated_windows
        return elevated_windows.tunnel_name()
    seen = False
    for family in _PUBLIC:
        with suppress(OSError):                 # No route of this kind at all.
            name = _tunnel_link(family)
            seen = True
            if name:
                for prefix, label in (('wg', 'WireGuard'), ('wireguard', 'WireGuard'), ('tailscale', 'Tailscale'),
                                      ('nordlynx', 'NordLynx'), ('proton', 'Proton VPN'), ('ipsec', 'IPsec')):
                    if name.lower().startswith(prefix):
                        return label
                return 'VPN'
    return None if seen else ''


def other_vpn():
    """Whether another program already leads this computer through a tunnel. Two of them break each other."""
    return bool(tunnel_name())


def sees_programs():
    """Whether the core learns which program has opened a connection.

    macOS 27 shows everybody else only the sockets of the asking program. Whether an administrator sees more there
    is not known, so what this program cannot see counts as unseen.
    """
    if sys.platform != 'darwin':
        return True
    import ctypes
    ask, name, size = ctypes.CDLL(None).sysctlbyname, b'net.inet.tcp.pcblist_n', ctypes.c_size_t()
    if ask(name, None, ctypes.byref(size), None, ctypes.c_size_t(0)):
        return False
    size.value += 1 << 16                       # New connections may come before the second call.
    rows = ctypes.create_string_buffer(size.value)
    if ask(name, rows, ctypes.byref(size), None, ctypes.c_size_t(0)):
        return False
    # A header of 24 bytes, then records as the core expects them. The last program of a socket is at 172.
    record = 616 if int(os.uname().release.partition('.')[0]) >= 22 else 592
    return any(struct.unpack_from('=I', rows, place + 172)[0] not in (0, os.getpid())
               for place in range(24, size.value - record + 1, record))


def metered():
    """Whether Windows counts the traffic of this network. The adapter of a VPN hides that from programs."""
    if sys.platform != 'win32':
        return None
    from . import elevated_windows
    with suppress(OSError):
        return elevated_windows.metered()
    return None


# -- past the adapter ------------------------------------------------------

def _bind_card(sock, index):
    four = sock.family == socket.AF_INET
    level = socket.IPPROTO_IP if four else socket.IPPROTO_IPV6
    if sys.platform == 'darwin':                # IP_BOUND_IF, IPV6_BOUND_IF
        sock.setsockopt(level, 25 if four else 125, struct.pack('=I', index))
    else:                                       # IP_UNICAST_IF in network order, IPV6_UNICAST_IF in that of the host.
        sock.setsockopt(level, 31, struct.pack('!I' if four else '=I', index))


def _card(family, source):
    found = _cards.get(source)
    if found is None:
        for index, _ in socket.if_nameindex():
            with suppress(OSError), socket.socket(family, socket.SOCK_DGRAM) as probe:
                _bind_card(probe, index)
                probe.connect(_OUTSIDE[family])
                if probe.getsockname()[0].partition('%')[0] == source:
                    found = _cards[source] = index
                    break
        else:
            raise OSError('network card')
    return found


def outside(sock):
    """Send a connection of this application past our own adapter, over the real network card.

    For the helper that opens sites without a server: through the adapter its connections would come back to
    it for ever. Raises OSError when there is no network, so nothing goes another way in silence.
    """
    source = _source(sock.family, _OUTSIDE[sock.family])
    if sys.platform == 'linux':
        # The rules of the core send only what has no address yet, or its own one, into the adapter.
        sock.bind((source, 0))
    else:
        _bind_card(sock, _card(sock.family, source))


# -- the question of the system --------------------------------------------

def _image():
    """The AppImage that this very program is mounted from, or None.

    A terminal or an editor that is an AppImage itself passes its own name on to everything it starts, an
    unpacked copy of this program included. Only the file behind our own mount may get administrator's rights.
    """
    image, folder = os.environ.get('APPIMAGE'), os.environ.get('APPDIR')
    if sys.platform == 'linux' and image and folder and os.path.isabs(image) and os.path.isfile(image) and (
            os.path.ismount(folder)
            and os.path.realpath(sys.executable) == os.path.realpath(folder) + '/usr/bin/proxy-workbench'):
        return image
    return None


def _command(*rest):
    """This program once more, in its administrator's part. Nothing in the arguments is a secret."""
    if getattr(sys, 'frozen', False):
        # The mounted image belongs to the person, and the system shows it to nobody else, so the file starts again.
        return [_image() or sys.executable, '--wireguard-guard', 'device', *rest]
    # The interpreter behind a virtual environment, without the packages, variables and folders of the person.
    python = getattr(sys, '_base_executable', None) or sys.executable
    python = python if os.name == 'nt' else os.path.realpath(sys.executable)
    folder = str(Path(__file__).resolve().parents[3])
    return [python, '-I', '-S', '-B', '-c', _START, folder, *rest]


def _reason(command):
    """What the window of the system says about this start."""
    if elevated_helper is not None and elevated_helper.STAY in command:
        return tr('Proxy Workbench ставит помощника для VPN на весь компьютер. Дальше пароль для этого не нужен. '
                  'Помощник остаётся, пока вы его не уберёте.',
                  'Proxy Workbench installs a helper for the VPN of the whole computer. After this it needs no password. '
                  'The helper stays until you remove it.')
    if elevated_helper is not None and elevated_helper.LEAVE in command:
        return tr('Proxy Workbench убирает помощника для VPN на весь компьютер.',
                  'Proxy Workbench removes the helper for the VPN of the whole computer.')
    return tr('Proxy Workbench подключает к VPN весь компьютер. Подтверждение действует до отключения.',
              'Proxy Workbench connects the whole computer to the VPN. This lasts until you disconnect.')


def _applescript(command):
    def text(value):
        return '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'

    # In the background, so that the answer of the window arrives as the exit code at once. `env` would take a
    # program with `=` in its path for one more variable, so a shell stands between them.
    line = shlex.join(['/usr/bin/env', '-i', 'PATH=' + host.PATH, 'LC_ALL=C', '/bin/sh', '-c', 'exec "$@"', 'sh',
                       *command]) + ' </dev/null >/dev/null 2>&1 &'
    prompt = _reason(command)
    return ['/usr/bin/osascript', '-e',
            f'do shell script {text(line)} with prompt {text(prompt)} with administrator privileges']


class Question:
    """The window of macOS or Linux. `poll` gives an error code when nothing will come any more."""

    def __init__(self, how, command):
        self.passed, self._how, self._code, self.detail = False, how, None, None
        argv = {'osascript': _applescript, 'pkexec': lambda rest: [_pkexec(), *rest]}.get(how, list)(command)
        env = None if how != 'direct' else {'PATH': host.PATH, 'LC_ALL': 'C', 'PYINSTALLER_RESET_ENVIRONMENT': '1'}
        try:
            self._child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, env=env,
                                           stderr=subprocess.DEVNULL if how == 'direct' else subprocess.PIPE)
        except OSError:
            raise UnblockError('device_unavailable') from None

    def poll(self):
        code = self._child.poll()
        if code is not None and not self.passed and self._code is None:
            self._code = self._reason(code)
        return self._code

    def _reason(self, code):
        text = self._child.communicate()[1].decode('utf-8', 'replace') if self._child.stderr else ''
        self.detail = f'exit {code}'
        if self._how == 'osascript':
            if not code:
                self.passed = True
                return None
            # -128: cancelled. -60005 and -60007: not the password of an administrator.
            return 'device_refused' if re.search(r'\(-(?:128|60005|60007)\)', text) else 'device_unavailable'
        if self._how == 'pkexec' and code in (126, 127):
            return 'device_refused' if code == 126 or 'Not authorized' in text else 'device_unavailable'
        return 'device_failed'

    @staticmethod
    def owns(_peer):
        return True                             # The kernel has already named the administrator.

    def cancel(self):
        """Take the window away. What starts all the same finds nobody and leaves."""
        with suppress(OSError):
            self._child.terminate()

    def finish(self):
        """Nothing of it may stay in the list of processes."""
        with suppress(OSError, subprocess.TimeoutExpired):
            self._child.wait(5)
        if self._child.stderr:
            self._child.stderr.close()


class Listener:
    """A socket in a private folder for one connection of the administrator."""

    def __init__(self):
        with ExitStack() as stack:
            # The address of a socket has about a hundred bytes.
            base = None if len(os.fsencode(tempfile.gettempdir())) < 70 else '/tmp'
            folder = stack.enter_context(tempfile.TemporaryDirectory(prefix='pwb-device-', dir=base))
            self.endpoint = str(Path(folder).resolve() / 'channel')
            self._sock = stack.enter_context(socket.socket(socket.AF_UNIX))
            self._sock.bind(self.endpoint)
            self._sock.listen(1)
            self._client, self._stack = None, stack.pop_all()

    def accept(self, seconds):
        self._sock.settimeout(seconds)
        with suppress(OSError):
            client, _ = self._sock.accept()
            if host.peer(client) == _ADMINISTRATOR:
                self._client = client
                return True
            client.close()
        return None

    def channel(self, limit):
        client, self._client = self._client, None
        return host.unix_channel(client, limit)

    def close(self):
        if self._client is not None:
            self._client.close()
        self._stack.close()


def _parts():
    """The listener and the user of this system."""
    if os.name == 'nt':
        from . import elevated_windows
        return elevated_windows.Listener('proxy-workbench-' + secrets.token_hex(16)), elevated_windows.user()
    return Listener(), str(os.getuid())


def _ask(command, how):
    if os.name == 'nt':
        from . import elevated_windows
        return elevated_windows.Elevation(command, how == 'direct')
    return Question(how, command)


def _summon(ask, how, cancelled, *words):
    """The administrator's process after the question of the system: `(channel, question, token)`."""
    token = secrets.token_hex(32)
    try:
        listener, user = _parts()
    except OSError:
        raise UnblockError('device_unavailable') from None
    question = None
    try:
        question = ask(_command(*words, host.PROTOCOL, listener.endpoint, user,
                                hashlib.sha256(token.encode()).hexdigest()), how)
        _meet(question, listener, cancelled)
        return listener.channel(host.MAX_ANSWER), question, token
    except BaseException:
        if question is not None:
            question.finish()
        raise
    finally:
        listener.close()


def _meet(question, listener, cancelled):
    """Wait for the answer of the person and then for the process."""
    deadline, granted = time.monotonic() + ASK, False
    while not (peer := listener.accept(.2)):
        code = question.poll()
        if question.passed and not granted:     # The rest of the time is for the start of the program.
            granted, deadline = True, time.monotonic() + MEET
        if code is None and cancelled():
            code = 'interrupted'
        if code is None and time.monotonic() > deadline:
            code = 'device_timeout'
        if code:
            question.cancel()
            raise UnblockError(code, getattr(question, 'detail', None))
    if not question.owns(peer):
        raise UnblockError('device_failed', 'another process')


def errand(word, cancelled=lambda: False, ask=None):
    """Install or remove the lasting helper. The system asks the person, whatever was allowed before."""
    if elevated_helper is None:
        raise UnblockError('device_unavailable')
    found = available()
    if found is None:
        raise UnblockError(problem())
    channel, question, token = _summon(ask or _ask, found['how'], cancelled, word)
    try:
        channel.send(dict(token=token))
        for expected in ('open', 'done'):
            elevated_helper.heard(channel, expected, elevated_helper.COPY, 'helper_failed')
    except EOFError:
        raise UnblockError('helper_failed', 'greeting') from None
    finally:
        channel.close()
        question.finish()


class _Allowed:
    """In place of a question that nobody had to answer."""

    @staticmethod
    def finish():
        """The system ends and forgets the process of the helper itself."""


# -- the session -----------------------------------------------------------

class Device:
    """The administrator's process of one session. Leaving the block gives the network back."""

    #: Nobody sits in front of the computer: come back with what was allowed, and open no window.
    quiet = False

    def __init__(self, data, *, cancelled=lambda: False, ask=None):
        self._data, self._cancelled, self._ask = data, cancelled, ask or _ask
        self._lock, self._number, self._waiting, self._streams = threading.Lock(), 0, {}, {}
        self._channel = self._reader = self._question = None
        self._ended, self._closing, self._gone, self.version = threading.Event(), False, set(), None
        self.told = lambda: None                # Called at once when the process has ended, for whoever closes something then.

    def runs(self, run):
        """Whether this core still works."""
        return run not in self._gone and not self._ended.is_set()

    @property
    def lost(self):
        """Whether the administrator's process ended without being asked to."""
        return self._ended.is_set() and not self._closing

    def __enter__(self):
        if self._cancelled():
            raise UnblockError('interrupted')
        with controller._codes('core_missing'):
            binary, _, self.version = vpn_distribution.resolve_pinned(Path(self._data))
        found = available()
        if found is None:
            raise UnblockError(problem())
        if other_vpn():
            raise UnblockError('other_vpn')
        if found['how'] == 'direct' or not self._helped(binary):
            if self.quiet and found['how'] != 'direct':
                raise UnblockError('helper_silent')
            if self._cancelled():
                raise UnblockError('interrupted')
            self._channel, self._question, token = _summon(self._ask, found['how'], self._cancelled)
            self._deliver(binary, token)
            if self._cancelled():
                self.close()
                raise UnblockError('interrupted')
        self._reader = threading.Thread(target=self._read, name='unblock-device', daemon=True)
        self._reader.start()
        threading.Thread(target=self._pulse, name='unblock-device-pulse', daemon=True).start()
        return self

    def __exit__(self, *_):
        self.close()

    def _helped(self, binary):
        """Go through the lasting helper. False means that there is none that answers, and the system has to ask."""
        if elevated_helper is None or not elevated_helper._allowed():
            return False
        found = elevated_helper.state()
        if found['state'] in ('absent', 'other', 'broken', 'newer'):
            return False
        if found['state'] == 'old' and not (self.quiet and found['works']):
            if self.quiet:
                return False
            if self._cancelled():
                raise UnblockError('interrupted')
            try:                                # The program was updated. One question renews the helper with it.
                elevated_helper.allow(self._cancelled, self._ask)
            except UnblockError as exc:
                if exc.code in ('device_refused', 'device_timeout', 'interrupted', 'device_busy'):
                    raise
                return False
        if self._cancelled():
            raise UnblockError('interrupted')
        try:
            channel = elevated_helper.session(cancelled=self._cancelled)
        except UnblockError as exc:
            if exc.code in ('helper_silent', 'not_allowed'):       # The second one: it has just been taken away.
                return False
            raise
        if self._cancelled():
            channel.close()
            raise UnblockError('interrupted')
        self._channel, self._question = channel, _Allowed
        self._deliver(binary)
        if self._cancelled():
            self._channel.close()
            self._question.finish()
            self._channel = self._question = None
            raise UnblockError('interrupted')
        return True

    def _deliver(self, binary, token=None):
        try:
            self._introduce(token, binary)
        except BaseException:
            self._channel.close()
            self._question.finish()
            raise

    @contextmanager
    def _limited(self, step):
        """No step waits for ever: a message waits until the other side has room for it. Names the step that failed."""
        timer = threading.Timer(HAND, self._channel.end)
        timer.daemon = True
        timer.start()
        try:
            yield
        except (EOFError, TimeoutError, ValueError) as exc:
            raise UnblockError('device_failed', f'{step}: {type(exc).__name__}') from None
        finally:
            timer.cancel()

    def _introduce(self, token, binary):
        if token is not None:                   # The lasting helper has said its word already.
            with self._limited('greeting'):
                self._channel.send(dict(token=token))
                self._agreed('open')
        with (self._limited('core'), controller._codes('core_missing'),
              vpn_distribution._read(binary) as (stream, info),
              suppress(EOFError)):              # A refusal can come before the last byte. It is read below.
            self._channel.send(dict(size=info.st_size))
            while block := stream.read(host.CHUNK):
                self._channel.send(block)
        with self._limited('approval'):
            self._agreed('ready')

    def _agreed(self, word):
        message = self._channel.receive(60)
        if type(message) is not dict or message.get(word) != host.PROTOCOL:
            message = message if type(message) is dict else {}
            code = message.get('fatal')
            known = type(code) is str and re.fullmatch('[a-z_]{1,64}', code)
            raise UnblockError(code if known else 'device_failed', message.get('detail'))

    def _read(self):
        try:
            while True:
                message = self._channel.receive()
                if type(message) is dict:
                    self._heard(message)
        except (EOFError, ValueError, RecursionError):
            pass
        finally:
            self._channel.close()
            with self._lock:
                self._ended.set()
                waiting, self._waiting = self._waiting, {}
                streams, self._streams = self._streams, {}
            for box in (*waiting.values(), *streams.values()):
                with suppress(queue.Full):      # Nobody reads a full one any more, or `lines` notices the end itself.
                    box.put_nowait(None)
            self.told()

    def _heard(self, message):
        run = message.get('run')
        with self._lock:
            if message.get('event') == 'exit':
                self._gone.add(run)
                box, message = self._streams.pop(run, None), None
            elif message.get('event') == 'traffic':
                box = self._streams.get(run)
            else:
                box = self._waiting.pop(message.get('id'), None)
        if box is not None:
            with suppress(queue.Full):
                box.put_nowait(message)

    def _pulse(self):
        while not self._ended.wait(PULSE):
            with suppress(EOFError):
                self._channel.send(dict(op='ping'))

    def request(self, op, *, wait=30.0, **fields):
        """One answer of the administrator's process. Its end looks like a core that does not answer."""
        box = queue.Queue(2)
        with self._lock:
            if self._ended.is_set() or self._channel is None:
                raise UnblockError('controller_unavailable')
            self._number += 1
            number = self._number
            self._waiting[number] = box
        try:
            self._channel.send(dict(fields, op=op, id=number))
            answer = box.get(timeout=wait)
        except (EOFError, queue.Empty):
            answer = None
        finally:
            with self._lock:
                self._waiting.pop(number, None)
        if answer is None:
            raise UnblockError('controller_unavailable')
        if 'error' in answer:
            raise UnblockError(str(answer['error']), answer.get('detail'))
        return answer

    def core(self):
        return Core(self)

    def lines(self, run, stopped):
        """Traffic reports of one core until it ends."""
        box = queue.Queue(16)
        with self._lock:
            self._streams[run] = box
        self.request('watch', run=run)
        while not stopped():
            try:
                message = box.get(timeout=.5)
            except queue.Empty:
                if self.runs(run):
                    continue
                return
            if message is None:
                return
            yield message.get('line')

    def close(self):
        """Ask for the end and wait until the network is as it was. The channel closes after that."""
        self._closing = True
        if self._reader is None:
            return
        with suppress(EOFError):
            self._channel.send(dict(op='end'))
        self._reader.join(30)
        if self._reader.is_alive():
            self._channel.end()
        self._question.finish()


class Controller(controller.Controller):
    """The controller of a core that only the administrator can reach."""

    def __init__(self, device, run):
        super().__init__(9, '-')                # Of no use here. The real ones never leave the other process.
        self._device, self._run = device, run

    def _call(self, method, path, body=None, *, timeout=None):
        timeout = timeout or self.timeout
        answer = self._device.request('call', wait=timeout + 10, run=self._run, method=method, path=path, body=body,
                                      timeout=timeout)
        return _parsed(answer)

    def _lines(self, path, stop):
        if path == '/traffic':
            for line in self._device.lines(self._run, lambda: stop.stopped):
                with suppress(TypeError, ValueError):
                    row = json.loads(line)
                    if type(row) is dict:
                        yield row


def _parsed(answer):
    try:
        return answer.get('status'), json.loads(answer['body']) if answer.get('body') else None
    except (ValueError, TypeError, RecursionError):
        return answer.get('status'), None


class Core(controller.Core):
    """One core of the administrator. It takes nodes and options instead of a ready configuration."""

    directory = None

    def __init__(self, device):
        self.secret, self._device = '-', device
        self._run = device.request('start', wait=45)['run']
        self.controller, self.started = Controller(device, self._run), time.monotonic()

    def load(self, nodes, options, *, port, listen, password, kill_switch):
        """Like `Controller.load`. The other side builds the same document from the same parts."""
        answer = self._device.request(
            'load', wait=90, run=self._run, port=port, listen=listen, password=password, kill_switch=kill_switch,
            options={name: getattr(options, name) for name in options.__dataclass_fields__},
            nodes=[dict(name=node.name, options=node.options, source=node.source) for node in nodes])
        controller.loaded(*_parsed(answer))

    def alive(self):
        return self._device.runs(self._run)

    def provide_geoip(self, data):
        raise UnblockError('device_without_geoip')

    def close(self):
        with suppress(UnblockError):
            self._device.request('stop', wait=20, run=self._run)
        self._device._gone.add(self._run)
        return True
