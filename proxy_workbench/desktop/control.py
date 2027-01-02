"""Coordinate desktop launches through a per-profile lock and an authenticated local socket.

The desktop host owns the GUI, journal and command-line output. This module
publishes the running instance, transports control messages and verifies the
standalone GUI used as a fallback when the control channel is unavailable.
"""
from __future__ import annotations

import contextlib
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import secrets
import socket
import sys
import tempfile
import threading
import time

from proxy_workbench.base.held import patiently

INSTANCE_LOCK_NAME = 'desktop-instance.lock'
CONTROL_SOCKET_NAME = 'desktop-control.sock'
CONTROL_MAX_LINE = 64 * 1024
CONTROL_TIMEOUT_S = 5.0
#: How long ``--quit`` waits for the instance to let go: the interface gives a
#: running worker up to 45 seconds to stop before it exits.
QUIT_WAIT_S = 60.0


def _load_json(path, fallback):
    """Read JSON that a previous build wrote, tolerating damage."""
    try:
        return json.loads(patiently(lambda: Path(path).read_text(encoding='utf-8')))
    except (OSError, ValueError, UnicodeError):
        return fallback


# -- the running instance ---------------------------------------------------

@dataclass(frozen=True)
class Instance:
    """Everything a second launch needs to reach the application that is up.

    The control token is in here, in a record only the owner of the data folder
    can read, and it has to be: the second launch is a separate process, and the
    control socket is the only way it can ask the first one to show the page.
    """

    pid: int
    control: str
    token: str
    url: str = ''
    started_at: float = 0.0
    tray_pid: int = 0
    version: str = ''
    platform: str = ''

    def as_dict(self):
        return dict(pid=self.pid, control=self.control, token=self.token, url=self.url,
                    started_at=self.started_at, tray_pid=self.tray_pid,
                    version=self.version, platform=self.platform)

    @classmethod
    def from_payload(cls, payload):
        if not isinstance(payload, dict) or not payload.get('control'):
            return None
        try:
            return cls(pid=int(payload.get('pid') or 0), control=str(payload['control']),
                       token=str(payload.get('token') or ''), url=str(payload.get('url') or ''),
                       started_at=float(payload.get('started_at') or 0.0),
                       tray_pid=int(payload.get('tray_pid') or 0),
                       version=str(payload.get('version') or ''),
                       platform=str(payload.get('platform') or ''))
        except (TypeError, ValueError):
            return None


def instance_lock_path(layout):
    return layout.data / INSTANCE_LOCK_NAME


def read_instance(layout):
    """The instance record of a running application, or None."""
    return Instance.from_payload(_load_json(instance_lock_path(layout), None))


class InstanceLock:
    """Exclusive claim on one data folder, released by the kernel on exit.

    The lock is what makes a second launch a second *launch* instead of a second
    application: it is held for the whole life of the process, so a crash cannot
    leave a claim behind and a clean exit cannot lose it.
    """

    def __init__(self, layout):
        self.path = instance_lock_path(layout)
        self.handle, self.denied = None, False

    def acquire(self) -> bool:
        self.denied = False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            # Not "a+b": an append handle would put every published record at
            # the end of the file and the record a second launch reads would be
            # two JSON objects glued together.
            # O_CREAT without O_TRUNC also avoids two simultaneous first
            # launches truncating each other's published record.
            handle = os.fdopen(os.open(self.path, os.O_RDWR | os.O_CREAT | getattr(os, 'O_BINARY', 0), 0o600), 'r+b')
        except OSError as exc:
            # Windows also says this for a moment while another program looks into the file.
            self.denied = os.name == 'posix' and isinstance(exc, PermissionError)
            return False
        try:
            if os.name == 'nt':
                import msvcrt
                # Windows byte locks forbid other processes from *reading*
                # those bytes. Lock beyond the JSON record so second launches
                # can still read the control address while the owner is alive.
                handle.seek(0x7FFFFFFF)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return False
        self.handle = handle
        return True

    def publish(self, instance):
        """Write the record a second launch reads, inside the lock we hold."""
        if self.handle is None:
            return None
        payload = json.dumps(instance.as_dict(), ensure_ascii=False).encode('utf-8')
        try:
            self.handle.seek(0)
            self.handle.write(payload)
            self.handle.truncate()
            self.handle.flush()
            os.fsync(self.handle.fileno())
        except OSError:
            return None
        return instance

    def release(self):
        """Empty the record first: a stale address is worse than no address."""
        handle, self.handle = self.handle, None
        if handle is None:
            return
        try:
            handle.seek(0)
            handle.truncate()
            handle.flush()
        except OSError:
            pass
        try:
            if os.name == 'nt':
                import msvcrt
                handle.seek(0x7FFFFFFF)
                with contextlib.suppress(OSError):
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_UN)
        finally:
            with contextlib.suppress(OSError):
                handle.close()


class ControlServer:
    """The one local socket the tray helper and a second launch both speak to.

    One line of JSON in, exactly one line of JSON out, for every line received -
    an event line is answered like a command so a client can keep a single
    request/reply pairing.  A handler that raises answers with an error instead
    of taking the channel (and with it the background work) down.

    The owner-only socket lives inside the data folder or a private temporary
    directory for long paths and portable Linux profiles. On
    Windows, where a named pipe needs privileges this product does not ask for,
    it is a loopback listener guarded by a token instead.
    """

    def __init__(self, layout, handler, *, platform=None, token=None):
        self.layout = layout
        self.handler = handler
        self.platform = sys.platform if platform is None else platform
        self.token = token or secrets.token_hex(16)
        self.address = ''
        self.socket_path = layout.data / CONTROL_SOCKET_NAME
        self._socket_dir = None
        self._socket = None
        self._thread = None
        self._stop = threading.Event()
        self._menu_lock = threading.Lock()
        self._menu_socket = None

    def start(self) -> str:
        """Bind and start serving.  Returns the address to publish, or ''."""
        try:
            if self.platform == 'win32':
                self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
                    self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                self._socket.bind(('127.0.0.1', 0))
                self.address = f'tcp://127.0.0.1:{self._socket.getsockname()[1]}'
            else:
                # macOS permits only 104 bytes for a UNIX socket address.
                # A normal Unicode home/data path can exceed that limit.
                # A portable Linux profile may be on FAT, which cannot
                # host a UNIX socket. Keep the ephemeral endpoint on this
                # machine, in the same private directory used for long paths.
                if (self.platform == 'linux' and self.layout.portable
                        or len(os.fsencode(self.socket_path)) > 100):
                    self._socket_dir = Path(tempfile.mkdtemp(
                        prefix='pw-control-', dir='/tmp' if Path('/tmp').is_dir() else None))
                    self.socket_path = self._socket_dir / 'control.sock'
                self.socket_path.parent.mkdir(parents=True, exist_ok=True)
                with contextlib.suppress(OSError):
                    self.socket_path.unlink()
                self._socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self._socket.bind(str(self.socket_path))
                _restrict(self.socket_path)
                self.address = f'unix://{self.socket_path}'
        except OSError:
            self.stop()
            return ''
        self._socket.listen(8)
        if self.platform != 'darwin':
            self._socket.settimeout(1.0)
        self._thread = threading.Thread(target=self._serve, name='desktop-control', daemon=True)
        self._thread.start()
        return self.address

    def _serve(self):
        listener = self._socket
        while not self._stop.is_set():
            try:
                connection, _ = listener.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            if self._stop.is_set():
                connection.close()
                return
            threading.Thread(target=self._session, args=(connection,), daemon=True).start()

    def _session(self, connection):
        try:
            with connection, contextlib.suppress(OSError):
                self._requests(connection)
        finally:
            with self._menu_lock:
                if self._menu_socket is connection:
                    self._menu_socket = None

    def _requests(self, connection):
        buffer = b''
        while not self._stop.is_set():
            # Only the authenticated menu can be idle. Partial lines and writes always have a deadline.
            connection.settimeout(None if not buffer and connection is self._menu_socket else CONTROL_TIMEOUT_S)
            chunk = connection.recv(4096)
            if not chunk:
                return
            buffer += chunk
            if len(buffer) > CONTROL_MAX_LINE:
                return
            while b'\n' in buffer:
                line, buffer = buffer.split(b'\n', 1)
                reply = self.answer(line)
                if self.platform == 'darwin' and reply.get('menu_bar') is True:
                    with self._menu_lock:
                        if self._menu_socket is None and not self._stop.is_set():
                            self._menu_socket = connection
                connection.settimeout(CONTROL_TIMEOUT_S)
                connection.sendall(json.dumps(reply, ensure_ascii=False, default=str).encode('utf-8') + b'\n')

    def answer(self, line: bytes) -> dict:
        """One request line to one answer, whatever the line was."""
        try:
            request = json.loads(line.decode('utf-8'))
        except (ValueError, UnicodeError):
            return dict(ok=False, error='the request is not valid JSON')
        if not isinstance(request, dict):
            return dict(ok=False, error='the request is not a JSON object')
        presented = str(request.get('token') or '')
        if not presented.isascii() or not secrets.compare_digest(presented, self.token):
            return dict(ok=False, error='the control token does not match')
        try:
            reply = self.handler(request)
        except Exception as exc:  # a broken control action must not stop the background work
            return dict(ok=False, error=f'{type(exc).__name__}: {exc}')
        return reply if isinstance(reply, dict) else dict(ok=True)

    def stop(self):
        self._stop.set()
        with self._menu_lock:
            if self._menu_socket is not None:
                with contextlib.suppress(OSError):
                    self._menu_socket.shutdown(socket.SHUT_RDWR)
        connection, self._socket = self._socket, None
        if connection is not None and self.platform == 'darwin' and self.address:
            # Wake the blocking accept before closing the listener.
            with contextlib.suppress(OSError), socket.socket(socket.AF_UNIX) as wake:
                wake.settimeout(.25)
                wake.connect(str(self.socket_path))
        if connection is not None:
            with contextlib.suppress(OSError):
                connection.close()
        with contextlib.suppress(OSError, ValueError):
            if self._thread is not None:
                self._thread.join(timeout=2.0)
        if self.platform != 'win32':
            with contextlib.suppress(OSError):
                self.socket_path.unlink()
            if self._socket_dir is not None:
                with contextlib.suppress(OSError):
                    self._socket_dir.rmdir()


def _restrict(path):
    """Owner-only permissions for a socket that grants control of the process."""
    with contextlib.suppress(OSError, AttributeError):
        os.chmod(path, 0o600)


def _parse_control_address(address):
    """``unix:///path`` or ``tcp://127.0.0.1:port`` into connect() arguments."""
    text = str(address or '')
    if text.startswith('unix://'):
        return 'unix', text[len('unix://'):], 0
    if text.startswith('tcp://'):
        host, _, port = text[len('tcp://'):].rpartition(':')
        return 'tcp', (host or '127.0.0.1', int(port or 0)), 0
    raise ValueError(f'unknown control address: {address!r}')


def control_request(address, token, request, *, timeout=CONTROL_TIMEOUT_S):
    """Send one command to a running instance and return its answer.

    Used by the second launch and by anything else that has to reach the
    process that is already up.  A failure is a value, not an exception: the
    caller has to be able to say "the instance that answered is not there
    anymore" without a traceback.
    """
    try:
        kind, target, _ = _parse_control_address(address)
    except (TypeError, ValueError):
        return dict(ok=False, error='the running instance published no usable address')
    connection = None
    try:
        if kind == 'unix':
            connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            connection.settimeout(timeout)
            connection.connect(target)
        else:
            connection = socket.create_connection(target, timeout=timeout)
        connection.settimeout(timeout)
        connection.sendall(json.dumps({**request, 'token': token}).encode('utf-8') + b'\n')
        buffer = b''
        while b'\n' not in buffer and len(buffer) <= CONTROL_MAX_LINE:
            chunk = connection.recv(4096)
            if not chunk:
                break
            buffer += chunk
        line, _, _ = buffer.partition(b'\n')
        if not line:
            return dict(ok=False, error='the running instance closed the connection')
        answer = json.loads(line.decode('utf-8'))
        return answer if isinstance(answer, dict) else dict(ok=False, error='the answer is not an object')
    except (OSError, ValueError, UnicodeError) as exc:
        return dict(ok=False, error=f'{type(exc).__name__}: {exc}')
    finally:
        if connection is not None:
            with contextlib.suppress(OSError):
                connection.close()


def activate_instance(running, argv, *, background, send):
    """Return the acknowledged URL, even if empty, None to try the standalone GUI, or False when the owner is closing."""
    answer = send(running.control, running.token,
                  dict(action='activate', source='second-launch', argv=argv,
                       open_browser=not background and '--no-browser' not in argv))
    if answer.get('ok'):
        return running.url or str(answer.get('url') or '')
    return False if answer.get('error') == 'closing' else None


def will_quit(answer):
    """Whether the owner has taken a request to quit. One that is busy, or has just started, ends first and answers too late."""
    return bool(answer.get('bye')) or str(answer.get('error')).startswith('TimeoutError')


def wait_for_release(layout, *, timeout, read):
    """Wait for the owner to clear the published record after accepting a quit request."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if read(layout) is None:
            return True
        time.sleep(0.2)
    return False


# -- standalone GUI ---------------------------------------------------------

def interface_holder(layout):
    """True when something else already serves this data folder.

    ``gui.App`` holds ``gui-instance.lock`` for its whole life, so a held lock
    means the interface is up - including when it was started the old way,
    straight from ``gui.py``, which knows nothing about this host and writes no
    instance record of its own.  A free lock is a fact, not a guess, which is
    why this is a lock and not a port probe.

    A folder that cannot be locked at all answers False: the interface will
    report the real problem itself, in a better sentence than this one.
    """
    path = layout.data / 'gui-instance.lock'
    try:
        handle = path.open('r+b') if path.exists() else path.open('w+b')
    except OSError:
        return False
    try:
        if os.name == 'nt':
            import msvcrt
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b'\0')
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return True
    try:
        if os.name == 'nt':
            import msvcrt
            handle.seek(0)
            with contextlib.suppress(OSError):
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_UN)
    finally:
        with contextlib.suppress(OSError):
            handle.close()
    return False


def published_url(layout, *, interface_holder):
    """Reuse a running GUI only while its lock and public launch identifier match."""
    import httpx
    path = layout.data / 'gui-address.json'
    address = _load_json(path, {})
    if not isinstance(address, dict):
        return ''
    port, instance = address.get('port'), address.get('instance')
    if (type(port) is not int or not 1 <= port <= 65535 or not isinstance(instance, str)
            or not re.fullmatch('[0-9a-f]{32}', instance) or not interface_holder(layout)):
        return ''
    url = f'http://127.0.0.1:{port}/'
    try:
        # Never send the expected identifier, any credentials or a probe to
        # an arbitrary hostname. The active listener identifies itself.
        reply = httpx.head(url, timeout=2, trust_env=False, follow_redirects=False)
    except httpx.HTTPError:
        return ''
    if (reply.status_code == 200 and reply.headers.get('X-Workbench-Instance') == instance
            and _load_json(path, {}) == address and interface_holder(layout)):
        return url
    return ''
