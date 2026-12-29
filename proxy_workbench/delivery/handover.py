"""Verified local handover channel for keeping a running VPN core alive across an update.

Uses an owner-only Unix domain socket (mode 0600 inside a mode 0700 directory),
a short-lived random-token ticket file (mode 0600, O_NOFOLLOW, owner-verified),
kernel peer credential checks (uid and pid), process/port ownership checks,
and SCM_RIGHTS file-descriptor passing for the guard keepalive pipe.

Windows lacks unprivileged kill-on-close job detachment and Unix SCM_RIGHTS,
so handover honestly reports unsupported there and callers keep the previous path.
"""
from __future__ import annotations

import array
from contextlib import suppress
import hmac
import json
import math
import os
from pathlib import Path
import re
import secrets
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time

from proxy_workbench.base.i18n import tr

PROTOCOL = 1
TICKET_NAME = 'update-handover.json'
MAX_TICKET_BYTES = 16 * 1024
MAX_MESSAGE_BYTES = 256 * 1024
DEFAULT_TTL = 120.0
DEFAULT_TIMEOUT = 15.0

_TOKEN_RE = re.compile(r'[0-9a-f]{64}')
_UPDATE_TOKEN_RE = re.compile(r'[A-Za-z0-9_-]{0,128}')
_TICKET_KEYS = frozenset((
    'protocol', 'token', 'socket', 'sender_pid', 'sender_uid',
    'core_pid', 'core_started', 'update_token', 'created_at', 'expires_at',
))


# Per-data opt-in registry. Default is always False (existing behavior).
# It stands here because the start of the application asks for it before anything of a connection is loaded.
_ENABLED_LOCK = threading.Lock()
_ENABLED_DATA: set[Path] = set()


def enable_for_data(data, enabled: bool) -> None:
    if data is None:
        return
    key = Path(data).resolve()
    with _ENABLED_LOCK:
        if enabled:
            _ENABLED_DATA.add(key)
        else:
            _ENABLED_DATA.discard(key)


def is_enabled_for_data(data) -> bool:
    if data is None:
        return False
    key = Path(data).resolve()
    with _ENABLED_LOCK:
        return key in _ENABLED_DATA


class HandoverError(Exception):
    """Closed-set failure code from the local handover protocol."""

    def __init__(self, code: str, detail: str = ''):
        super().__init__(code if not detail else f'{code}: {detail}')
        self.code = code
        self.detail = detail


def support_status(platform=None, *, elevated=False, system_proxy=False,
                   kill_switch=False, local_helper=False) -> dict:
    """Report whether seamless core handover is supported for this OS and session mode."""
    target = sys.platform if platform is None else platform
    if target not in ('darwin', 'linux') or not hasattr(socket, 'AF_UNIX') or not hasattr(socket, 'SCM_RIGHTS'):
        return dict(
            supported=False,
            code='platform_unsupported',
            reason=tr(
                'На этой системе передача работающего ядра без прав невозможна; используется обычный перезапуск.',
                'Handing over a running core without extra privileges is not supported on this system; using regular restart.',
            ),
        )
    if elevated:
        return dict(
            supported=False,
            code='elevated_device_unsupported',
            reason=tr(
                'Режим всего компьютера с правами администратора пока перезапускается по-прежнему.',
                'Whole-computer mode with administrator rights currently restarts the usual way.',
            ),
        )
    if local_helper:
        return dict(
            supported=False,
            code='local_helper_unsupported',
            reason=tr(
                'Соединение с местным помощником (Tor или обход без сервера) перезапускается по-прежнему.',
                'A connection with a local helper (Tor or serverless bypass) restarts the usual way.',
            ),
        )
    if system_proxy and kill_switch:
        return dict(
            supported=False,
            code='system_proxy_kill_switch_conflict',
            reason=tr(
                'При системном прокси и защите от обрыва безопасная передача пока не поддержана; используется обычный путь.',
                'With system proxy and kill switch active, seamless handover is not yet supported; using the regular path.',
            ),
        )
    return dict(supported=True, code='ready', reason='')


# -- kernel peer & process identity ---------------------------------------

def peer_credentials(sock) -> tuple[int, int]:
    """Return kernel-verified (uid, pid) for the remote end of a Unix socket."""
    try:
        if sys.platform == 'darwin':
            cred = sock.getsockopt(0, 1, 76)  # SOL_LOCAL, LOCAL_PEERCRED
            version, uid = struct.unpack_from('=II', cred, 0)
            if version != 0:
                raise HandoverError('peer_mismatch')
            pid_raw = sock.getsockopt(0, 2, 4)  # SOL_LOCAL, LOCAL_PEERPID
            pid = struct.unpack('=i', pid_raw)[0]
        elif sys.platform == 'linux':
            cred = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
            pid, uid, _gid = struct.unpack('=iII', cred)
        else:
            raise HandoverError('peer_mismatch')
    except HandoverError:
        raise
    except OSError:
        raise HandoverError('peer_mismatch') from None
    if pid <= 1:
        raise HandoverError('peer_mismatch')
    return int(uid), int(pid)


def process_identity(pid: int) -> dict | None:
    """Return {pid, uid, started, comm} for a live process, or None."""
    if type(pid) is not int or pid <= 1:
        return None
    if sys.platform == 'darwin':
        try:
            done = subprocess.run(
                ['/bin/ps', '-o', 'uid=,lstart=,comm=', '-p', str(pid)],
                env={'LC_ALL': 'C', 'PATH': '/bin:/usr/bin'},
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if done.returncode != 0:
            return None
        line = next((row.strip() for row in done.stdout.splitlines() if row.strip()), '')
        if not line:
            return None
        parts = line.split(None, 6)
        if len(parts) < 7 or not parts[0].isdigit():
            return None
        uid = int(parts[0])
        started = ' '.join(parts[1:6])
        comm = parts[6].strip()
        return dict(pid=pid, uid=uid, started=started, comm=comm)
    if sys.platform == 'linux':
        proc = Path('/proc') / str(pid)
        try:
            status_text = (proc / 'status').read_text(encoding='ascii', errors='replace')
            stat_text = (proc / 'stat').read_text(encoding='ascii', errors='replace')
        except OSError:
            return None
        uid_line = next((row for row in status_text.splitlines() if row.startswith('Uid:')), '')
        uid_parts = uid_line.split()
        if len(uid_parts) < 2 or not uid_parts[1].isdigit():
            return None
        uid = int(uid_parts[1])
        first_paren = stat_text.find('(')
        last_paren = stat_text.rfind(')')
        if first_paren < 0 or last_paren <= first_paren:
            return None
        comm = stat_text[first_paren + 1:last_paren]
        rest = stat_text[last_paren + 2:].split()
        if len(rest) <= 19:
            return None
        return dict(pid=pid, uid=uid, started=rest[19], comm=comm)
    return None


def _valid_port(port) -> bool:
    return type(port) is int and 1 <= port <= 65535


def process_owns_ports(pid: int, ports, *, allow_lan: bool = False) -> bool:
    """Confirm via the OS that `pid` holds TCP LISTEN sockets on every requested port."""
    if type(pid) is not int or pid <= 1:
        return False
    port_list = list(ports)
    if not port_list or not all(_valid_port(p) for p in port_list):
        return False
    if sys.platform == 'darwin':
        try:
            done = subprocess.run(
                ['/usr/sbin/lsof', '-nP', '-a', '-p', str(pid), '-iTCP', '-sTCP:LISTEN', '-Fn'],
                env={'LC_ALL': 'C'},
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=2,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return False
        if done.returncode != 0:
            return False
        found_pid = False
        names = set()
        for raw in done.stdout.splitlines():
            line = raw.decode('utf-8', 'replace')
            if line.startswith('p'):
                found_pid = (line == f'p{pid}')
            elif found_pid and line.startswith('n'):
                names.add(line[1:])
        if not found_pid:
            return False
        for port in port_list:
            allowed = {f'127.0.0.1:{port}'}
            if allow_lan:
                allowed.update((f'*:{port}', f'0.0.0.0:{port}', f'[::]:{port}', f'[::1]:{port}'))
            if not (names & allowed):
                return False
        return True
    if sys.platform == 'linux':
        proc = Path('/proc') / str(pid)
        try:
            tables = [(proc / 'net/tcp').read_text(encoding='ascii').splitlines()]
            if allow_lan and (proc / 'net/tcp6').is_file():
                tables.append((proc / 'net/tcp6').read_text(encoding='ascii').splitlines())
            fd_targets = set()
            for entry in (proc / 'fd').iterdir():
                with suppress(OSError):
                    fd_targets.add(os.readlink(entry))
        except OSError:
            return False
        for port in port_list:
            suffix = f':{port:04X}'
            prefixes = {'0100007F'}
            if allow_lan:
                prefixes.update(('00000000', '00000000000000000000000000000000', '00000000000000000000000001000000'))
            inodes = set()
            for lines in tables:
                for row in lines[1:]:
                    cols = row.split()
                    if len(cols) >= 10 and cols[3] == '0A' and cols[1].endswith(suffix):
                        host = cols[1][:-len(suffix)]
                        if host in prefixes:
                            inodes.add(f'socket:[{cols[9]}]')
            if not (inodes & fd_targets):
                return False
        return True
    return False


# -- ticket file (0600, O_NOFOLLOW, owner-only) ---------------------------

def _check_dir(path: Path, error: str) -> None:
    try:
        info = path.lstat()
    except OSError:
        raise HandoverError(error) from None
    if not stat.S_ISDIR(info.st_mode):
        raise HandoverError(error)
    if os.name == 'posix' and info.st_uid != os.getuid():
        raise HandoverError(error)


def _check_private_dir(path: Path, error: str) -> None:
    _check_dir(path, error)
    if os.name == 'posix' and (path.lstat().st_mode & 0o077):
        raise HandoverError(error)


def _ticket_path(data) -> Path:
    return Path(data) / TICKET_NAME


def write_ticket(data, payload: dict) -> Path:
    """Atomically write the handover ticket with mode 0600 into an owner-owned directory."""
    folder = Path(data)
    _check_dir(folder, 'unsafe_ticket')
    raw = json.dumps(payload, separators=(',', ':'), sort_keys=True, allow_nan=False).encode('utf-8')
    if not 0 < len(raw) <= MAX_TICKET_BYTES:
        raise HandoverError('invalid_ticket')
    target = folder / TICKET_NAME
    tmp = folder / f'.{TICKET_NAME}.{secrets.token_hex(8)}.tmp'
    fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, target)
    except BaseException:
        with suppress(OSError):
            tmp.unlink()
        raise
    with suppress(OSError):
        dir_fd = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    return target


def read_ticket(data, *, now: float | None = None) -> dict:
    """Read and strictly validate the handover ticket without following symlinks."""
    folder = Path(data)
    _check_dir(folder, 'unsafe_ticket')
    target = _ticket_path(folder)
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    try:
        fd = os.open(target, flags)
    except FileNotFoundError:
        raise HandoverError('ticket_missing') from None
    except OSError:
        raise HandoverError('unsafe_ticket') from None
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or (os.name == 'posix' and info.st_uid != os.getuid())
                or (os.name == 'posix' and (info.st_mode & 0o077) != 0)
                or not 0 < info.st_size <= MAX_TICKET_BYTES):
            raise HandoverError('unsafe_ticket')
        with os.fdopen(fd, 'rb') as stream:
            fd = -1
            raw = stream.read(MAX_TICKET_BYTES + 1)
    finally:
        if fd >= 0:
            os.close(fd)
    if len(raw) != info.st_size:
        raise HandoverError('unsafe_ticket')
    try:
        payload = json.loads(raw.decode('utf-8'), parse_constant=_reject_constant)
    except (ValueError, UnicodeError, RecursionError):
        raise HandoverError('invalid_ticket') from None
    return _validate_ticket(payload, now=time.time() if now is None else now)


def _reject_constant(_value):
    raise ValueError('invalid JSON constant')


def _finite_number(value) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _validate_ticket(payload, *, now: float) -> dict:
    if type(payload) is not dict or payload.keys() != _TICKET_KEYS:
        raise HandoverError('invalid_ticket')
    if type(payload['protocol']) is not int or payload['protocol'] != PROTOCOL:
        raise HandoverError('invalid_ticket')
    if type(payload['token']) is not str or not _TOKEN_RE.fullmatch(payload['token']):
        raise HandoverError('invalid_ticket')
    sock = payload['socket']
    if type(sock) is not str or not sock or len(sock.encode('utf-8')) > 512 or not os.path.isabs(sock):
        raise HandoverError('invalid_ticket')
    if type(payload['sender_pid']) is not int or payload['sender_pid'] <= 1:
        raise HandoverError('invalid_ticket')
    if type(payload['sender_uid']) is not int or (os.name == 'posix' and payload['sender_uid'] != os.getuid()):
        raise HandoverError('unsafe_ticket')
    if type(payload['core_pid']) is not int or payload['core_pid'] <= 1:
        raise HandoverError('invalid_ticket')
    if type(payload['core_started']) is not str or len(payload['core_started']) > 256:
        raise HandoverError('invalid_ticket')
    if type(payload['update_token']) is not str or not _UPDATE_TOKEN_RE.fullmatch(payload['update_token']):
        raise HandoverError('invalid_ticket')
    created, expires = payload['created_at'], payload['expires_at']
    if not _finite_number(created) or not _finite_number(expires):
        raise HandoverError('invalid_ticket')
    if expires < created or expires - created > 600 or created > now + 5:
        raise HandoverError('invalid_ticket')
    if expires < now:
        raise HandoverError('ticket_expired')
    return payload


def remove_ticket(data) -> None:
    with suppress(OSError):
        _ticket_path(data).unlink()


# -- framing with SCM_RIGHTS ----------------------------------------------

def _close_fds(fds) -> None:
    for fd in fds:
        with suppress(OSError):
            os.close(fd)


def send_packet(sock, payload: dict, fds=()) -> None:
    """Send one length-prefixed JSON object, optionally carrying file descriptors."""
    try:
        body = json.dumps(payload, separators=(',', ':'), allow_nan=False).encode('utf-8')
    except (ValueError, TypeError):
        raise HandoverError('protocol_error') from None
    if not 0 < len(body) <= MAX_MESSAGE_BYTES:
        raise HandoverError('protocol_error')
    header = struct.pack('!I', len(body))
    fd_list = list(fds)
    try:
        if fd_list:
            ancdata = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array('i', fd_list))]
            sent = sock.sendmsg([header], ancdata)
            if sent == 0:
                raise HandoverError('handover_aborted')
            if sent < len(header):
                sock.sendall(header[sent:])
        else:
            sock.sendall(header)
        sock.sendall(body)
    except HandoverError:
        raise
    except OSError:
        raise HandoverError('handover_aborted') from None


def recv_packet(sock, *, max_fds: int = 1) -> tuple[dict, list[int]]:
    """Receive one length-prefixed JSON object and any attached SCM_RIGHTS fds."""
    cmsg_space = socket.CMSG_SPACE(array.array('i').itemsize * max(1, max_fds + 1))
    header = bytearray()
    received_fds: list[int] = []
    try:
        while len(header) < 4:
            chunk, ancdata, _flags, _addr = sock.recvmsg(4 - len(header), cmsg_space)
            if not chunk:
                raise HandoverError('handover_aborted')
            header.extend(chunk)
            for level, kind, data in ancdata:
                if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                    arr = array.array('i')
                    usable = len(data) - (len(data) % arr.itemsize)
                    arr.frombytes(data[:usable])
                    for fd in arr:
                        with suppress(OSError):
                            os.set_inheritable(fd, False)
                        received_fds.append(fd)
        if len(received_fds) > max_fds:
            raise HandoverError('protocol_error')
        length = struct.unpack('!I', header)[0]
        if not 0 < length <= MAX_MESSAGE_BYTES:
            raise HandoverError('protocol_error')
        body = bytearray()
        while len(body) < length:
            chunk = sock.recv(min(65536, length - len(body)))
            if not chunk:
                raise HandoverError('handover_aborted')
            body.extend(chunk)
        try:
            payload = json.loads(body.decode('utf-8'), parse_constant=_reject_constant)
        except (ValueError, UnicodeError, RecursionError):
            raise HandoverError('protocol_error') from None
        if type(payload) is not dict:
            raise HandoverError('protocol_error')
        return payload, received_fds
    except socket.timeout:
        _close_fds(received_fds)
        raise HandoverError('handover_timeout') from None
    except HandoverError:
        _close_fds(received_fds)
        raise
    except OSError:
        _close_fds(received_fds)
        raise HandoverError('handover_aborted') from None


# -- server (old process) -------------------------------------------------

def _socket_base() -> str | None:
    if len(os.fsencode(tempfile.gettempdir())) >= 70 and Path('/tmp').is_dir():
        return '/tmp'
    return None


class HandoverServer:
    """Owner-only Unix socket server that hands a single core lease to the verified successor."""

    def __init__(self):
        status = support_status()
        if not status['supported']:
            raise HandoverError(status['code'])
        self._lock = threading.Lock()
        self._dir = Path(tempfile.mkdtemp(prefix='pwb-ho-', dir=_socket_base()))
        os.chmod(self._dir, 0o700)
        self.socket_path = self._dir / 'handover.sock'
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            self._sock.bind(str(self.socket_path))
            os.chmod(self.socket_path, 0o600)
            self._sock.listen(4)
            self._sock.settimeout(0.2)
        except BaseException:
            self.close()
            raise
        self._token = ''
        self._update_token = ''
        self._closed = False
        self._ticket_data: Path | None = None

    def publish(self, data, *, core_pid: int, core_started: str,
                update_token: str = '', ttl: float = DEFAULT_TTL) -> Path:
        """Create or rotate the 0600 ticket file while keeping the listening socket open."""
        if not _UPDATE_TOKEN_RE.fullmatch(update_token):
            raise HandoverError('invalid_ticket')
        now = time.time()
        token = secrets.token_hex(32)
        payload = dict(
            protocol=PROTOCOL,
            token=token,
            socket=str(self.socket_path),
            sender_pid=os.getpid(),
            sender_uid=os.getuid(),
            core_pid=int(core_pid),
            core_started=str(core_started or ''),
            update_token=update_token,
            created_at=now,
            expires_at=now + float(ttl),
        )
        with self._lock:
            if self._closed:
                raise HandoverError('handover_closed')
            self._token = token
            self._update_token = update_token
            self._ticket_data = Path(data)
        return write_ticket(data, payload)

    def serve_once(self, offer_factory, *, timeout: float = DEFAULT_TIMEOUT,
                   expected_pid: int | None = None, peer_check=None,
                   stop_event: threading.Event | None = None) -> dict:
        """Accept clients until the verified successor completes or rejects, or until timeout."""
        deadline = time.monotonic() + float(timeout)
        while True:
            if self._closed or (stop_event is not None and stop_event.is_set()):
                return dict(accepted=False, code='handover_aborted', peer_pid=None)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return dict(accepted=False, code='handover_timeout', peer_pid=None)
            try:
                self._sock.settimeout(min(0.2, remaining))
                client, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return dict(accepted=False, code='handover_aborted', peer_pid=None)
            with client:
                result = self._handle_client(client, offer_factory, deadline, expected_pid, peer_check)
            if result is not None:
                return result

    def _reject_peer(self, client, code: str) -> None:
        with suppress(HandoverError, OSError):
            send_packet(client, dict(type='error', protocol=PROTOCOL, code=code))

    def _handle_client(self, client, offer_factory, deadline: float,
                       expected_pid: int | None, peer_check):
        left = max(0.5, min(5.0, deadline - time.monotonic()))
        client.settimeout(left)
        try:
            peer_uid, peer_pid = peer_credentials(client)
        except HandoverError:
            self._reject_peer(client, 'peer_mismatch')
            return None
        if peer_uid != os.getuid() or peer_pid <= 1 or peer_pid == os.getpid():
            if peer_check is None or not peer_check(peer_uid, peer_pid):
                self._reject_peer(client, 'peer_mismatch')
                return None
        if expected_pid is not None and peer_pid != expected_pid:
            self._reject_peer(client, 'pid_mismatch')
            return None
        try:
            hello, _ = recv_packet(client, max_fds=0)
        except HandoverError:
            return None
        if (hello.get('type') != 'hello' or hello.get('protocol') != PROTOCOL
                or type(hello.get('pid')) is not int):
            self._reject_peer(client, 'protocol_error')
            return None
        if hello['pid'] != peer_pid:
            self._reject_peer(client, 'pid_mismatch')
            return None
        with self._lock:
            expected_token = self._token
            expected_update = self._update_token
        presented = hello.get('token')
        if type(presented) is not str or not hmac.compare_digest(presented, expected_token):
            self._reject_peer(client, 'wrong_token')
            return None
        presented_update = hello.get('update_token')
        if type(presented_update) is not str or not hmac.compare_digest(presented_update, expected_update):
            self._reject_peer(client, 'wrong_token')
            return None
        # Authenticated successor reached; deliver offer and keepalive fd.
        try:
            offer_payload, fds = offer_factory()
            send_packet(client, dict(type='offer', protocol=PROTOCOL, offer=offer_payload), fds=fds)
        except HandoverError as exc:
            return dict(accepted=False, code=exc.code, peer_pid=peer_pid)
        except Exception:
            return dict(accepted=False, code='handover_aborted', peer_pid=peer_pid)
        wait_left = max(0.5, deadline - time.monotonic())
        client.settimeout(wait_left)
        try:
            reply, _ = recv_packet(client, max_fds=0)
        except HandoverError as exc:
            return dict(accepted=False, code=exc.code, peer_pid=peer_pid)
        if reply.get('protocol') != PROTOCOL:
            return dict(accepted=False, code='protocol_error', peer_pid=peer_pid)
        if reply.get('type') == 'accept' and reply.get('pid') == peer_pid:
            version = reply.get('version')
            return dict(accepted=True, peer_pid=peer_pid, version=version if type(version) is str else '')
        if reply.get('type') == 'reject':
            code = reply.get('code')
            return dict(accepted=False, code=code if type(code) is str and code else 'handover_rejected',
                        peer_pid=peer_pid)
        return dict(accepted=False, code='protocol_error', peer_pid=peer_pid)

    def close(self, data=None) -> None:
        with self._lock:
            self._closed = True
            ticket_data = data if data is not None else self._ticket_data
            self._ticket_data = None
            sock, self._sock = self._sock, None
        if ticket_data is not None:
            remove_ticket(ticket_data)
        if sock is not None:
            with suppress(OSError):
                sock.close()
        with suppress(OSError):
            self.socket_path.unlink()
        with suppress(OSError):
            self._dir.rmdir()


# -- client (new / rolled-back process) -----------------------------------

class ReceivedHandover:
    """Active client-side handover awaiting verify/adopt decision."""

    def __init__(self, sock, ticket: dict, offer: dict, keepalive_fd: int | None, version: str):
        self._sock = sock
        self.ticket = ticket
        self.offer = offer
        self.keepalive_fd = keepalive_fd
        self._version = version
        self._keepalive_taken = False
        self._done = False

    def take_keepalive(self) -> int | None:
        """Transfer ownership of the received keepalive fd to the adopted core."""
        self._keepalive_taken = True
        return self.keepalive_fd

    def accept(self) -> None:
        if self._done:
            return
        self._done = True
        self._keepalive_taken = True
        try:
            send_packet(self._sock, dict(
                type='accept',
                protocol=PROTOCOL,
                pid=os.getpid(),
                version=self._version,
            ))
        finally:
            self._close_socket()

    def reject(self, code: str = 'handover_rejected') -> None:
        if self._done:
            return
        self._done = True
        with suppress(HandoverError, OSError):
            send_packet(self._sock, dict(type='reject', protocol=PROTOCOL, code=str(code)))
        self._close_keepalive()
        self._close_socket()

    def _close_keepalive(self) -> None:
        fd, self.keepalive_fd = self.keepalive_fd, None
        if fd is not None and not self._keepalive_taken:
            with suppress(OSError):
                os.close(fd)

    def _close_socket(self) -> None:
        sock, self._sock = self._sock, None
        if sock is not None:
            with suppress(OSError):
                sock.close()

    def close(self) -> None:
        if not self._done:
            self._done = True
        self._close_keepalive()
        self._close_socket()


def _verify_socket_path(path: Path) -> None:
    _check_private_dir(path.parent, 'unsafe_socket')
    try:
        info = path.lstat()
    except OSError:
        raise HandoverError('unsafe_socket') from None
    if not stat.S_ISSOCK(info.st_mode):
        raise HandoverError('unsafe_socket')
    if os.name == 'posix' and (info.st_uid != os.getuid() or (info.st_mode & 0o077) != 0):
        raise HandoverError('unsafe_socket')


def open_handover(data, *, version: str = '', update_token: str | None = None,
                  timeout: float = DEFAULT_TIMEOUT, peer_check=None) -> ReceivedHandover:
    """Validate ticket and socket, authenticate sender via kernel credentials, and fetch offer."""
    status = support_status()
    if not status['supported']:
        raise HandoverError(status['code'])
    ticket = read_ticket(data)
    if update_token is not None and not hmac.compare_digest(ticket['update_token'], update_token):
        raise HandoverError('wrong_token')
    sock_path = Path(ticket['socket'])
    _verify_socket_path(sock_path)
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    keepalive_fd: int | None = None
    try:
        sock.settimeout(float(timeout))
        sock.connect(str(sock_path))
        peer_uid, peer_pid = peer_credentials(sock)
        if peer_uid != os.getuid() or peer_pid != ticket['sender_pid']:
            if peer_check is None or not peer_check(peer_uid, peer_pid):
                raise HandoverError('peer_mismatch')
        send_packet(sock, dict(
            type='hello',
            protocol=PROTOCOL,
            token=ticket['token'],
            pid=os.getpid(),
            version=str(version),
            update_token=ticket['update_token'],
        ))
        reply, fds = recv_packet(sock, max_fds=1)
        keepalive_fd = fds[0] if fds else None
        if reply.get('type') == 'error':
            code = reply.get('code')
            raise HandoverError(code if type(code) is str and code else 'handover_rejected')
        if (reply.get('type') != 'offer' or reply.get('protocol') != PROTOCOL
                or type(reply.get('offer')) is not dict):
            raise HandoverError('protocol_error')
        return ReceivedHandover(sock, ticket, reply['offer'], keepalive_fd, str(version))
    except BaseException:
        if keepalive_fd is not None:
            with suppress(OSError):
                os.close(keepalive_fd)
        with suppress(OSError):
            sock.close()
        raise
