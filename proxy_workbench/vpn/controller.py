"""Narrow client of the mihomo external controller for one supervised session.

Integration interface (stand and future supervisor)::

    from proxy_workbench.vpn_controller import Controller, ControllerError, Peer

    controller = Controller(bindings, provider_dir, confirm_owner, expected_version='v1.19.35')
    controller.verify()            # None, or raises ControllerError
    controller.provider_ids()      # tuple of Exit.id currently loaded in provider "Approved"
    controller.verify_provider(exits)  # True only for the exact approved file and live IDs
    controller.counters()          # Counters(upload_total, download_total, connections)
    rows = controller.connections()  # private, short-lived selection for the local UI
    controller.close_connection(rows[i], confirm=True)  # after explicit confirmation
    controller.replace(exits)      # UpdateStatus.APPLIED | UpdateStatus.ROLLED_BACK, or raises

- ``bindings`` is the ``vpn_core.Bindings`` of the running session. The host is
  always 127.0.0.1, the port is ``bindings.control_port`` and the Bearer token
  is ``bindings.secret``. There is no URL, host or proxy parameter.
- ``provider_dir`` is a private directory created by the supervisor inside
  ``tempfile.gettempdir()``: a real directory, mode 0700, owned by this user.
  The core configuration must declare ``proxy-providers: {Approved: {type: file,
  path: <provider_dir>/approved.json}}`` without any refresh URL or interval.
  The file must already hold the provider the core was started with.
- ``confirm_owner(peer: Peer) -> bool`` runs on every connected socket before a
  single byte is sent. It must prove that the remote end belongs to the core
  process this supervisor started (for example via the OS socket table and the
  child PID), not merely that the port accepts TCP. Anything but ``True``
  closes the connection with code ``not_owned``.

Error codes are a closed vocabulary. Response bodies, core messages, paths and
secrets never reach an exception, ``repr`` or ``public()``.
The client never selects a route, never changes a group, and never reacts to
site failures: the pool changes only on an explicit ``replace`` call.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
import hashlib
import hmac
import http.client
import json
import os
from pathlib import Path
import re
import socket
import stat
import tempfile
import threading
import time
from typing import Callable
from weakref import WeakKeyDictionary

from . import core as vpn_core
from .core import Bindings
from .exits import VpnError


PROVIDER = 'Approved'
PROVIDER_FILE = 'approved.json'
PINNED_VERSION = 'v1.19.35'
_LOOPBACK = '127.0.0.1'
_PROVIDER_PATH = '/providers/proxies/' + PROVIDER
_NAME = re.compile(r'exit-([0-9a-f]{64})')
_VERSION = re.compile(r'v?([0-9]+\.[0-9]+\.[0-9]+)')
_MAX_SMALL = 64 * 1024
_MAX_PROVIDER = 8 * 1024 * 1024
_MAX_CONNECTIONS = 16 * 1024 * 1024
_MAX_FILE = 16 * 1024 * 1024
_CONNECTION_ID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}')
_START = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}'
                    r'(?:\.[0-9]{1,9})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])')
_LABEL = re.compile(r'[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?')
_RULES = frozenset("""
    Domain DomainSuffix DomainKeyword DomainRegex DomainWildcard GeoSite GeoIP SrcGeoIP
    IPASN SrcIPASN IPCIDR SrcIPCIDR IPSuffix SrcIPSuffix SrcPort DstPort InPort InUser
    InName InType ProcessName ProcessPath ProcessNameRegex ProcessPathRegex ProcessNameWildcard
    ProcessPathWildcard RematchName Match RuleSet Network DSCP Uid SubRules AND OR NOT
""".split())
_MAX_ROWS = 4096
_SELECTION_SECONDS = 30


class ControllerError(VpnError):
    """Raised with a fixed code. Never carries controller output."""

    def public(self):
        return dict(operation='core_controller', ok=False, code=self.code)


@dataclass(frozen=True, slots=True)
class Peer:
    """The connected loopback socket, as seen before anything is sent."""
    local_port: int
    remote_port: int


@dataclass(frozen=True, slots=True)
class Counters:
    upload_total: int
    download_total: int
    connections: int

    def public(self):
        return dict(operation='core_counters', ok=True, upload_total=self.upload_total,
                    download_total=self.download_total, connections=self.connections)


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False, repr=False)
class LiveConnection:
    """Local display only. Selection is by object identity, never a caller's ID."""
    application: str | None
    domain: str | None
    rule: str | None
    exit_id: str | None
    network: str
    upload: int
    download: int

    def public(self):
        return dict(operation='live_connection', ok=True, network=self.network,
                    upload=self.upload, download=self.download)


class UpdateStatus(Enum):
    APPLIED = 'applied'
    ROLLED_BACK = 'rolled_back'

    @property
    def code(self):
        return self.value

    def public(self):
        return dict(operation='provider_update', ok=self is UpdateStatus.APPLIED, code=self.code)


def _normalize_version(value):
    match = _VERSION.fullmatch(value) if type(value) is str else None
    if not match:
        return None
    return match[1]


def _reject_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate key')
        result[key] = value
    return result


def _json(body):
    try:
        return json.loads(body.decode('utf-8'), object_pairs_hook=_reject_duplicates,
                          parse_constant=lambda name: (_ for _ in ()).throw(ValueError(name)))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise ControllerError('unexpected_response') from None


def _names_to_ids(names):
    """Exact composition: only our adapter's names, no duplicates."""
    ids = []
    for name in names:
        match = _NAME.fullmatch(name) if type(name) is str else None
        if not match:
            raise ControllerError('unexpected_provider')
        ids.append(match[1])
    if len(set(ids)) != len(ids):
        raise ControllerError('unexpected_provider')
    return tuple(sorted(ids))


def _json_file(content):
    try:
        return _json(content)
    except ControllerError:
        raise ControllerError('provider_file_invalid') from None


def _provider_ids(document, error):
    """Exit IDs of a provider document: our file or the controller's answer."""
    proxies = document.get('proxies') if type(document) is dict else None
    if type(proxies) is not list or not proxies or any(type(item) is not dict for item in proxies):
        raise ControllerError(error)
    try:
        return _names_to_ids(item.get('name') for item in proxies)
    except ControllerError:
        raise ControllerError(error) from None


def _counter(value):
    if type(value) is not int or value < 0:
        raise ControllerError('unexpected_response')
    return value


def _live_row(item):
    """Keep only display fields and a digest of stable attributes for revalidation."""
    if type(item) is not dict or type(item.get('metadata')) is not dict:
        raise ControllerError('unexpected_response')
    uid, start = item.get('id'), item.get('start')
    meta = item['metadata']
    if (type(uid) is not str or not _CONNECTION_ID.fullmatch(uid)
            or type(start) is not str or not _START.fullmatch(start)
            or meta.get('network') not in ('tcp', 'udp')):
        raise ControllerError('unexpected_response')
    try:
        datetime.fromisoformat(start)
        # Ignore traffic growth, but reject reuse of the ID with a different
        # start instant, application, endpoint, rule or chain.
        stable = {k: v for k, v in item.items() if k not in ('upload', 'download')}
        digest = hashlib.sha256(json.dumps(stable, sort_keys=True, allow_nan=False).encode()).digest()
    except (ValueError, RecursionError):
        raise ControllerError('unexpected_response') from None

    app, host, rule = meta.get('process'), meta.get('host'), item.get('rule')
    if type(app) is not str or not re.fullmatch(r'[\w][\w .+()-]{0,95}', app):
        app = None
    if (type(host) is not str or not 1 <= len(host) <= 253
            or not all(_LABEL.fullmatch(label) for label in host.split('.'))
            or host.replace('.', '').isdigit()):
        host = None
    if type(rule) is not str or rule not in _RULES:
        rule = None
    chain = item.get('chains')
    match = _NAME.fullmatch(chain[0]) if type(chain) is list and chain and type(chain[0]) is str else None
    row = LiveConnection(app, host.lower() if host else None, rule, match[1] if match else None,
                         meta['network'], _counter(item.get('upload')), _counter(item.get('download')))
    return uid, digest, row


class _Directory:
    """A trusted private directory, used only through its descriptor."""

    def __init__(self, path):
        if not isinstance(path, (str, Path)):
            raise ControllerError('untrusted_directory')
        path = Path(path)
        if os.name != 'posix' or not hasattr(os, 'O_NOFOLLOW') or not path.is_absolute():
            raise ControllerError('untrusted_directory')
        try:
            base = Path(tempfile.gettempdir()).resolve(strict=True)
            # lstat: the directory itself must never be a symbolic link.
            info = path.lstat()
            resolved = path.resolve(strict=True)
        except (OSError, RuntimeError):
            raise ControllerError('untrusted_directory') from None
        if (not stat.S_ISDIR(info.st_mode) or base not in resolved.parents
                or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700):
            raise ControllerError('untrusted_directory')
        self.path = path
        self.identity = info.st_dev, info.st_ino

    def _trusted(self, info):
        return ((info.st_dev, info.st_ino) == self.identity and stat.S_ISDIR(info.st_mode)
                and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700)

    def check_path(self):
        try:
            if not self._trusted(self.path.lstat()):
                raise ControllerError('untrusted_directory')
        except OSError:
            raise ControllerError('untrusted_directory') from None

    def open(self):
        try:
            fd = os.open(self.path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        except OSError:
            raise ControllerError('untrusted_directory') from None
        info = os.fstat(fd)
        if not self._trusted(info):
            os.close(fd)
            raise ControllerError('untrusted_directory')
        return fd


def _lock_provider(directory_fd, *, shared=False):
    # A renamed file would lose a file lock. Serialize all writers to the
    # same session directory, including across Controller instances.
    import fcntl
    try:
        mode = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
        fcntl.flock(directory_fd, mode | fcntl.LOCK_NB)
    except OSError:
        raise ControllerError('state_mismatch') from None


def _revision(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _current(directory_fd):
    try:
        return _revision(os.stat(PROVIDER_FILE, dir_fd=directory_fd, follow_symlinks=False))
    except OSError:
        raise ControllerError('provider_file_invalid') from None


def _read_provider(directory_fd):
    """The current private provider bytes. Credentials stay in memory only."""
    try:
        fd = os.open(PROVIDER_FILE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd)
    except OSError:
        raise ControllerError('provider_file_invalid') from None
    with os.fdopen(fd, 'rb') as handle:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) & 0o077 or not 0 < info.st_size <= _MAX_FILE):
            raise ControllerError('provider_file_invalid')
        try:
            content = handle.read(_MAX_FILE + 1)
        except OSError:
            raise ControllerError('provider_file_invalid') from None
    if len(content) != info.st_size or _current(directory_fd) != _revision(info):
        raise ControllerError('provider_file_invalid')
    return content, (_revision(info), hashlib.sha256(content).digest())


def _write_provider(directory_fd, content, previous):
    """Write a sibling 0600 file, flush it, then rename over the provider file."""
    temporary = f'.{PROVIDER_FILE}.{os.getpid()}.{threading.get_ident()}.tmp'
    try:
        fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600,
                     dir_fd=directory_fd)
    except OSError:
        raise ControllerError('provider_write_failed') from None
    published = False
    owned = None
    try:
        with os.fdopen(fd, 'wb') as handle:
            owned = os.fstat(fd)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
            staged = os.stat(temporary, dir_fd=directory_fd, follow_symlinks=False)
            if not os.path.samestat(owned, staged) or staged.st_nlink != 1:
                raise ControllerError('provider_write_failed')
            if _current(directory_fd) != previous[0]:
                raise ControllerError('state_mismatch')
            os.replace(temporary, PROVIDER_FILE, src_dir_fd=directory_fd, dst_dir_fd=directory_fd)
            published = True
            return _revision(os.fstat(handle.fileno())), hashlib.sha256(content).digest()
    except OSError:
        raise ControllerError('rollback_failed' if published else 'provider_write_failed') from None
    finally:
        if not published and owned is not None:
            try:
                if os.path.samestat(owned, os.stat(temporary, dir_fd=directory_fd, follow_symlinks=False)):
                    os.unlink(temporary, dir_fd=directory_fd)
            except OSError:
                pass


class _ControllerTransport:
    """Loopback ownership and version handshake, independent of provider files."""

    __slots__ = ('_bindings', '_confirm', '_expected', '_timeout')

    def __init__(self, bindings, confirm_owner, expected_version, timeout):
        if type(bindings) is not Bindings:
            raise ControllerError('invalid_bindings')
        if not callable(confirm_owner):
            raise ControllerError('owner_check_required')
        expected = _normalize_version(expected_version)
        if expected is None:
            raise ControllerError('invalid_version_pin')
        if type(timeout) not in (int, float) or not 0 < timeout <= 30:
            raise ControllerError('invalid_timeout')
        self._bindings = bindings
        self._confirm = confirm_owner
        self._expected = expected
        self._timeout = timeout

    # -- transport -----------------------------------------------------

    def _owned(self, sock):
        port = self._bindings.control_port
        try:
            remote, local = sock.getpeername(), sock.getsockname()
        except OSError:
            return False
        if remote[:2] != (_LOOPBACK, port) or local[0] != _LOOPBACK:
            return False
        try:
            return self._confirm(Peer(local[1], remote[1])) is True
        except Exception:
            return False

    def _request(self, method, path, *, auth=True, limit=_MAX_SMALL, expires=None):
        """Return (status, body). One fresh connection per call."""
        if method == 'DELETE' and (not auth or expires is None or not path.startswith('/connections/')
                                   or not _CONNECTION_ID.fullmatch(path[len('/connections/'):])):
            raise ControllerError('stale_connection')
        deadline = time.monotonic() + self._timeout
        connection = http.client.HTTPConnection(_LOOPBACK, self._bindings.control_port, timeout=self._timeout)
        watchdog = None
        try:
            try:
                connection.connect()
            except TimeoutError:
                raise ControllerError('timeout') from None
            except OSError:
                raise ControllerError('unavailable') from None
            sock = connection.sock
            if not self._owned(sock):
                raise ControllerError('not_owned')

            def expire():
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

            watchdog = threading.Timer(max(0.0, deadline - time.monotonic()), expire)
            watchdog.daemon = True
            watchdog.start()
            headers = {'Accept': 'application/json', 'Connection': 'close'}
            if auth:
                headers['Authorization'] = 'Bearer ' + self._bindings.secret
            if expires is not None and time.monotonic() >= expires:
                raise ControllerError('stale_connection')
            try:
                # A PUT with no body is sent with Content-Length: 0.
                connection.request(method, path, headers=headers)
                response = connection.getresponse()
                status = response.status
                body = response.read(limit + 1)
            except (OSError, http.client.HTTPException, ValueError):
                code = 'timeout' if time.monotonic() >= deadline else 'unavailable'
                raise ControllerError(code) from None
            if time.monotonic() >= deadline:
                raise ControllerError('timeout')
            if len(body) > limit:
                raise ControllerError('response_too_large')
            return status, body
        finally:
            if watchdog is not None:
                watchdog.cancel()
            connection.close()

    def _call(self, method, path, *, expect, limit=_MAX_SMALL, expires=None):
        status, body = self._request(method, path, limit=limit, expires=expires)
        if status in (401, 403):
            raise ControllerError('auth_rejected')
        if 300 <= status < 400:
            raise ControllerError('redirect_refused')
        if status != expect:
            raise ControllerError('unexpected_status')
        return body

    # -- operations ----------------------------------------------------

    def verify(self):
        """The controller refuses anonymous calls and runs the pinned version."""
        status, _ = self._request('GET', '/version', auth=False)
        if status != 401:
            raise ControllerError('auth_not_enforced')
        document = _json(self._call('GET', '/version', expect=200))
        version = document.get('version') if type(document) is dict else None
        if _normalize_version(version) != self._expected:
            raise ControllerError('wrong_version')


class Controller(_ControllerTransport):
    """One session's controller. No arbitrary URL, environment proxy or redirect."""

    __slots__ = ('_directory', '_lock', '_selection', '_expires', '_provider')

    def __init__(self, bindings: Bindings, provider_dir, confirm_owner: Callable[[Peer], bool], *,
                 expected_version: str = PINNED_VERSION, timeout: float = 5):
        super().__init__(bindings, confirm_owner, expected_version, timeout)
        self._directory = _Directory(provider_dir)
        # By contract this is the private file the supervised core started
        # with. Its public exit IDs alone cannot prove a password revision.
        directory_fd = self._directory.open()
        try:
            _lock_provider(directory_fd, shared=True)
            self._provider = _read_provider(directory_fd)[1]
        except ControllerError:
            # Connection-only clients need no provider. Never pin a file
            # while another supervisor's reload is still unconfirmed.
            self._provider = None
        finally:
            os.close(directory_fd)
        self._lock = threading.Lock()
        # Dropping the UI snapshot releases its labels and private handles.
        self._selection = WeakKeyDictionary()
        self._expires = 0.0

    def __repr__(self):
        return 'Controller(provider={!r})'.format(PROVIDER)

    def _loaded(self):
        body = self._call('GET', _PROVIDER_PATH, expect=200, limit=_MAX_PROVIDER)
        return _provider_ids(_json(body), 'unexpected_provider')

    def provider_ids(self):
        self.verify()
        return self._loaded()

    def verify_provider(self, exits) -> bool:
        """Confirm the pinned private bytes and the running provider without reloading."""
        try:
            expected = vpn_core.render_provider(exits).to_bytes()
        except VpnError as error:
            raise ControllerError(error.code) from None
        expected_ids = _provider_ids(_json(expected), 'invalid_pool')
        with self._lock:
            directory_fd = self._directory.open()
            try:
                _lock_provider(directory_fd, shared=True)
                # The public IDs deliberately survive password changes. A
                # mismatch here must stop startup, never trigger a replacement.
                if not hmac.compare_digest(self._checked_file(directory_fd, self._provider), expected):
                    raise ControllerError('state_mismatch')
                if self.provider_ids() != expected_ids:
                    raise ControllerError('state_mismatch')
                self._checked_file(directory_fd, self._provider)
                return True
            finally:
                os.close(directory_fd)

    def counters(self) -> Counters:
        """Totals only. Connection details (hosts, rules, chains) are discarded."""
        self.verify()
        document = _json(self._call('GET', '/connections', expect=200, limit=_MAX_CONNECTIONS))
        if type(document) is not dict:
            raise ControllerError('unexpected_response')
        connections = document.get('connections')
        if connections is None:
            connections = []
        if type(connections) is not list:
            raise ControllerError('unexpected_response')
        return Counters(_counter(document.get('uploadTotal')), _counter(document.get('downloadTotal')),
                        len(connections))

    def _live(self):
        self.verify()
        document = _json(self._call('GET', '/connections', expect=200, limit=_MAX_CONNECTIONS))
        if type(document) is not dict or 'connections' not in document:
            raise ControllerError('unexpected_response')
        _counter(document.get('uploadTotal'))
        _counter(document.get('downloadTotal'))
        items = document['connections']
        if items is None:
            return {}
        if type(items) is not list or len(items) > _MAX_ROWS:
            raise ControllerError('unexpected_response')
        rows = {}
        for item in items:
            uid, digest, row = _live_row(item)
            if uid in rows:
                raise ControllerError('unexpected_response')
            rows[uid] = (digest, row)
        return rows

    def connections(self) -> tuple[LiveConnection, ...]:
        """Replace the private selection, even if a refresh fails."""
        with self._lock:
            self._selection.clear()
            rows = self._live()
            for uid, (digest, row) in rows.items():
                self._selection[row] = (uid, digest)
            self._expires = time.monotonic() + _SELECTION_SECONDS
            return tuple(self._selection)

    def close_connection(self, row: LiveConnection, *, confirm=False) -> None:
        """Consume this snapshot and request one close. Never retry a DELETE."""
        if confirm is not True:
            raise ControllerError('confirmation_required')
        with self._lock:
            if type(row) is not LiveConnection or row not in self._selection:
                raise ControllerError('stale_connection')
            uid, digest = self._selection[row]
            self._selection.clear()
            if time.monotonic() >= self._expires:
                raise ControllerError('stale_connection')
            before = self._live()
            if uid not in before or before[uid][0] != digest or time.monotonic() >= self._expires:
                raise ControllerError('stale_connection')
            self._call('DELETE', '/connections/' + uid, expect=204, expires=self._expires)
            # The pinned core also returns 204 when the ID is already absent.
            after = self._live()
            if before.keys() - after.keys() != {uid}:
                raise ControllerError('close_unconfirmed')

    def _checked_file(self, directory_fd, revision):
        # The core opens a pathname while our writes use a directory FD.
        # Both must still identify the same private session directory.
        self._directory.check_path()
        content, actual = _read_provider(directory_fd)
        if actual != revision:
            raise ControllerError('state_mismatch')
        return content

    def _apply(self, directory_fd, content, expected, revision):
        """Confirm the published bytes on both sides of reload and readback."""
        try:
            os.fsync(directory_fd)
        except OSError:
            # The rename has already committed. A failed directory sync
            # requires rollback just like a refused reload.
            raise ControllerError('provider_write_failed') from None
        if self._checked_file(directory_fd, revision) != content:
            raise ControllerError('provider_mismatch')
        self._call('PUT', _PROVIDER_PATH, expect=204)
        if self._loaded() != expected or self._checked_file(directory_fd, revision) != content:
            raise ControllerError('provider_mismatch')

    def replace(self, exits) -> UpdateStatus:
        """Replace the approved pool, or restore and re-verify the previous one.

        Raises ``ControllerError('rollback_failed')`` if the previous
        composition could not be confirmed after a failed update. The caller
        must then stop the core (the kill switch keeps traffic blocked).
        """
        try:
            content = vpn_core.render_provider(exits).to_bytes()
        except VpnError as error:
            raise ControllerError(error.code) from None
        expected = _provider_ids(_json(content), 'invalid_pool')
        with self._lock:
            self._selection.clear()
            directory_fd = self._directory.open()
            try:
                _lock_provider(directory_fd)
                previous = self._checked_file(directory_fd, self._provider)
                previous_ids = _provider_ids(_json_file(previous), 'provider_file_invalid')
                self.verify()
                if self._loaded() != previous_ids or self._checked_file(directory_fd, self._provider) != previous:
                    raise ControllerError('state_mismatch')
                if previous == content:
                    return UpdateStatus.APPLIED

                # Invalidate the pin until a complete reload or rollback has
                # succeeded. Never let an interrupted PUT become a later no-op.
                revision = _write_provider(directory_fd, content, self._provider)
                self._provider = None
                try:
                    self._apply(directory_fd, content, expected, revision)
                except ControllerError:
                    try:
                        # A competing writer's replacement is not ours to undo.
                        self._checked_file(directory_fd, revision)
                        restored = _write_provider(directory_fd, previous, revision)
                        self._apply(directory_fd, previous, previous_ids, restored)
                    except ControllerError:
                        raise ControllerError('rollback_failed') from None
                    self._provider = restored
                    return UpdateStatus.ROLLED_BACK
                self._provider = revision
                return UpdateStatus.APPLIED
            finally:
                os.close(directory_fd)
