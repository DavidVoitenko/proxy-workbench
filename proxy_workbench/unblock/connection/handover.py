"""Transferable core lifecycle and verified adoption for seamless VPN updates.

A transferable core runs under the same `port_guard.py` supervisor as before,
except its keepalive pipe write descriptor can be detached and passed via
SCM_RIGHTS to the successor process. Until the successor accepts and takes
ownership, the sender keeps its own copy of the descriptor open so the core
never stops or drops its kill switch.
"""
from __future__ import annotations

from contextlib import closing, contextmanager, suppress
from dataclasses import dataclass, fields
import hmac
import os
from pathlib import Path
import select
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time

from proxy_workbench.base.storage import db
from proxy_workbench.delivery import handover as delivery_handover
from proxy_workbench.delivery.handover import HandoverError
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.wireguard import port_runtime
from ..nodes import profile as node_profile
from ..nodes.model import Node, UnblockError
from . import controller


# Per-data opt-in registry. Default is always False (existing behavior).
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


# -- transferable staging and child guard ---------------------------------

class TransferableStage:
    """Verified staged core copy whose cleanup is skipped once handed over."""

    def __init__(self, root: Path, tool: Path):
        self.root = root
        self.tool = tool
        self.detached = False

    def cleanup(self) -> None:
        if self.detached:
            return
        with suppress(OSError):
            shutil.rmtree(self.root, ignore_errors=True)


def stage_transferable_core(binary, digest, version) -> TransferableStage:
    """Copy and verify the pinned core into a private 0700 directory for transferable use."""
    base = None
    if len(os.fsencode(tempfile.gettempdir())) + 55 >= 104:
        base = '/private/tmp' if sys.platform == 'darwin' else '/tmp'
    root = Path(tempfile.mkdtemp(prefix='pwb-wg-', dir=base))
    os.chmod(root, 0o700)
    tool = root / 'core'
    try:
        if (stat.S_IMODE(root.stat().st_mode) != 0o700
                or not vpn_core._stage(binary, tool)
                or not hmac.compare_digest(db.sha256_file(tool), digest)):
            raise VpnError('binary_mismatch')
        tool.chmod(0o500)
        try:
            if not vpn_core._invoke(tool, root, 5, expected=version):
                raise VpnError('wrong_version')
        except subprocess.TimeoutExpired:
            raise VpnError('core_timeout') from None
    except BaseException:
        with suppress(OSError):
            shutil.rmtree(root, ignore_errors=True)
        raise
    return TransferableStage(root, tool)


def _pid_alive(pid: int | None) -> bool:
    if type(pid) is not int or pid <= 1:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _pipe_alive(fd: int | None) -> bool:
    if fd is None:
        return False
    try:
        # A write-end pipe reports POLLERR/POLLHUP when the reader closed.
        poller = select.poll()
        poller.register(fd, select.POLLERR | select.POLLHUP)
        events = poller.poll(0)
        return not any(mask & (select.POLLERR | select.POLLHUP) for _f, mask in events)
    except OSError:
        return False


def _stop_pid_if_matching(pid: int | None, started: str, timeout: float = 5.0) -> None:
    if type(pid) is not int or pid <= 1:
        return
    ident = delivery_handover.process_identity(pid)
    if ident is None:
        return
    if started and ident['started'] != started:
        return
    if ident['uid'] != os.getuid():
        return
    with suppress(OSError):
        os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not _pid_alive(pid):
            return
        time.sleep(0.05)
    ident = delivery_handover.process_identity(pid)
    if ident is None or (started and ident['started'] != started):
        return
    with suppress(OSError):
        os.kill(pid, getattr(signal, 'SIGKILL', signal.SIGTERM))
    end = time.monotonic() + 2.0
    while time.monotonic() < end and _pid_alive(pid):
        time.sleep(0.05)


class TransferableChild:
    """Handle to a guarded core process whose keepalive pipe can be detached."""

    def __init__(self, guard, pid: int, directory: Path, keepalive_fd: int, core_started: str = ''):
        self.guard = guard
        self.pid = pid
        self.guard_pid = getattr(guard, 'pid', None)
        self.directory = directory
        self.keepalive_fd: int | None = keepalive_fd
        self.core_started = core_started
        self.detached = False

    def poll(self):
        if self.detached:
            return None if _pid_alive(self.pid) else 0
        return self.guard.poll()

    def detach(self) -> int | None:
        self.detached = True
        return self.keepalive_fd

    def close_keepalive(self) -> None:
        fd, self.keepalive_fd = self.keepalive_fd, None
        if fd is not None:
            with suppress(OSError):
                os.close(fd)


@contextmanager
def start_transferable(core, port, config, reservation=None):
    """Start a guarded core whose keepalive pipe can be detached across process updates."""
    directory = Path(tempfile.mkdtemp(prefix='member-', dir=core.parent))
    os.chmod(directory, 0o700)
    reader, writer = os.pipe()
    os.set_inheritable(writer, False)
    guard = None
    child = None
    try:
        try:
            if not vpn_core._invoke(core, directory, 5, config=config):
                raise VpnError('invalid_core_config')
        except subprocess.TimeoutExpired:
            raise VpnError('core_timeout') from None
        environment = {key: str(directory) for key in ('HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'TMPDIR')}
        if getattr(sys, 'frozen', False):
            environment['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
            if sys.platform == 'linux' and os.environ.get('APPDIR'):
                environment['APPDIR'] = os.environ['APPDIR']
        guard = subprocess.Popen(
            port_runtime._guard_command(reader),
            cwd=str(directory),
            env=environment,
            umask=0o077,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            pass_fds=(reader,),
        )
        if not select.select([guard.stdout], [], [], 12)[0]:
            raise VpnError('core_timeout')
        raw = guard.stdout.readline(32).strip()
        if not raw.isdigit() or not 1 < int(raw) < 2**31:
            raise VpnError('core_start_failed')
        pid = int(raw)
        with guard.stdin:
            payload = config.to_bytes()
            if reservation is not None:
                reservation.close()
            guard.stdin.write(payload)
        deadline = time.monotonic() + 8
        while guard.poll() is None:
            try:
                if port_runtime._owns(pid, port) and guard.poll() is None:
                    break
            except subprocess.TimeoutExpired:
                pass
            except (OSError, subprocess.SubprocessError):
                raise VpnError('listener_unverified') from None
            if time.monotonic() >= deadline:
                raise VpnError('listener_unverified')
            time.sleep(0.05)
        else:
            raise VpnError('core_start_failed')
        ident = delivery_handover.process_identity(pid)
        child = TransferableChild(guard, pid, directory, writer, ident['started'] if ident else '')
        yield child
    finally:
        if child is not None and child.detached:
            with suppress(OSError):
                os.close(reader)
            if guard is not None:
                with suppress(OSError):
                    guard.stdin.close()
                with suppress(OSError):
                    guard.stdout.close()
        else:
            # force_close may already have released this descriptor. Its number can be reused.
            if child is None or child.keepalive_fd is not None:
                with suppress(OSError):
                    os.write(writer, b'D')
            with suppress(OSError):
                if child is not None:
                    child.close_keepalive()
                else:
                    os.close(writer)
            with suppress(OSError):
                os.close(reader)
            if guard is not None:
                with suppress(OSError):
                    guard.stdin.close()
                with suppress(OSError):
                    guard.stdout.close()
                try:
                    if guard.wait(8) != 0:
                        raise VpnError('cleanup_unconfirmed')
                except subprocess.TimeoutExpired:
                    raise VpnError('cleanup_unconfirmed') from None
            with suppress(OSError):
                shutil.rmtree(directory, ignore_errors=True)


# -- serialization --------------------------------------------------------

def _serialize_options(options) -> dict:
    raw = {}
    for field in fields(node_profile.Options):
        value = getattr(options, field.name, field.default)
        if isinstance(value, tuple):
            raw[field.name] = list(value)
        elif isinstance(value, dict):
            raw[field.name] = dict(value)
        else:
            raw[field.name] = value
    return raw


def _deserialize_options(raw) -> node_profile.Options:
    if type(raw) is not dict:
        raise HandoverError('invalid_ticket')
    kwargs = {}
    for field in fields(node_profile.Options):
        if field.name not in raw:
            continue
        value = raw[field.name]
        default = field.default
        if isinstance(default, tuple):
            if type(value) is not list:
                raise HandoverError('invalid_ticket')
            kwargs[field.name] = tuple(value)
        elif isinstance(default, dict):
            if type(value) is not dict:
                raise HandoverError('invalid_ticket')
            kwargs[field.name] = dict(value)
        elif isinstance(default, bool):
            if type(value) is not bool:
                raise HandoverError('invalid_ticket')
            kwargs[field.name] = value
        else:
            kwargs[field.name] = value
    try:
        return node_profile.Options(**kwargs)
    except (TypeError, ValueError):
        raise HandoverError('invalid_ticket') from None


def _serialize_node(node) -> dict:
    return dict(name=node.name, options=dict(node.options), source=node.source)


def _deserialize_nodes(rows) -> tuple:
    if type(rows) is not list:
        raise HandoverError('invalid_ticket')
    result = []
    for row in rows:
        if type(row) is not dict or row.keys() != {'name', 'options', 'source'}:
            raise HandoverError('invalid_ticket')
        try:
            node = Node.build(row['options'], row['name'], row['source'])
        except (UnblockError, TypeError, ValueError):
            raise HandoverError('invalid_ticket') from None
        result.append(node)
    return tuple(result)


def serialize_session(session, *, update_token: str = '') -> dict:
    """Capture the minimal verified state required to adopt a running core."""
    core = session._core
    pid = core.pid
    started = getattr(core, 'core_started', '') or ''
    if not started and pid:
        ident = delivery_handover.process_identity(pid)
        started = ident['started'] if ident else ''
    options = session._options
    lan = bool(getattr(options, 'lan', False))
    return dict(
        update_token=str(update_token or ''),
        core=dict(
            pid=int(pid),
            uid=int(os.getuid()),
            started=str(started),
            guard_pid=getattr(core, 'guard_pid', None),
            control_port=int(core.controller.port),
            mixed_port=int(session.port),
            secret=str(core.secret),
            directory=str(core.directory),
            version=str(getattr(session._cores, 'version', None) or getattr(core, 'version', '') or ''),
            lan=lan,
        ),
        session=dict(
            port=int(session.port),
            password=session._password,
            kill_switch=bool(session.kill_switch),
            closes=bool(session.closes),
            state=str(session._state),
            current=session._current,
            chosen=session._chosen,
            game_locked=session._game_locked,
            target=session._target,
            instance=str(session._instance),
            started_at=session._started,
            pool=[_serialize_node(node) for node in session._pool],
            live=[_serialize_node(node) for node in session._live],
            options=_serialize_options(options),
        ),
    )


# -- adopted core & verification ------------------------------------------

class AdoptedCore(controller.Core):
    """Handle to a running core adopted from the previous application process."""

    def __init__(self, *, pid: int, control_port: int, secret: str, directory: Path,
                 keepalive_fd: int | None, guard_pid: int | None = None,
                 core_started: str = '', version: str = ''):
        self._pid = pid
        self._guard_pid = guard_pid
        self._core_started = core_started
        self._keepalive_fd = keepalive_fd
        self._detached = False
        self._closed = False
        self._lock = threading.Lock()
        self.secret = secret
        self.directory = directory
        self.version = version
        self.controller = controller.Controller(control_port, secret)
        self.started = time.monotonic()

    @property
    def pid(self) -> int:
        return self._pid

    @property
    def guard_pid(self) -> int | None:
        return self._guard_pid

    @property
    def core_started(self) -> str:
        return self._core_started

    @property
    def keepalive_fd(self) -> int | None:
        return self._keepalive_fd

    @property
    def transferable(self) -> bool:
        return self._keepalive_fd is not None and not self._closed

    def alive(self) -> bool:
        with self._lock:
            if self._closed:
                return False
            fd = self._keepalive_fd
        if fd is not None and not _pipe_alive(fd):
            return False
        return _pid_alive(self._pid)

    def detach(self) -> int | None:
        with self._lock:
            self._detached = True
            return self._keepalive_fd

    def close(self) -> bool:
        with self._lock:
            if self._detached or self._closed:
                return True
            self._closed = True
            self.controller.close()
            fd, self._keepalive_fd = self._keepalive_fd, None
        if fd is not None:
            with suppress(OSError):
                os.close(fd)
        # Wait for port_guard to stop the core on pipe EOF; fall back only if identity still matches.
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if not _pid_alive(self._pid):
                return True
            time.sleep(0.05)
        _stop_pid_if_matching(self._pid, self._core_started, timeout=3.0)
        return not _pid_alive(self._pid)

    def force_close(self) -> bool:
        with self._lock:
            self._detached = False
        return self.close()


@dataclass
class Adoption:
    core: AdoptedCore
    groups: dict
    snapshot: dict
    port: int
    password: str | None
    kill_switch: bool
    closes: bool
    state: str
    current: str | None
    chosen: str | None
    target: str | None
    instance: str
    started_at: float | None
    pool: tuple
    live: tuple
    options: object
    game_locked: str | None = None


def _valid_port(value) -> bool:
    return type(value) is int and 1 <= value <= 65535


def _validate_core_dir(raw_dir) -> Path:
    if type(raw_dir) is not str or not raw_dir or not os.path.isabs(raw_dir):
        raise HandoverError('core_unverified')
    path = Path(raw_dir)
    try:
        info = path.lstat()
    except OSError:
        raise HandoverError('core_unverified') from None
    if not stat.S_ISDIR(info.st_mode):
        raise HandoverError('core_unverified')
    if os.name == 'posix' and (info.st_uid != os.getuid() or (info.st_mode & 0o022) != 0):
        raise HandoverError('core_unverified')
    return path


def verify_and_adopt_core(offer: dict, keepalive_fd: int | None, *,
                          require_keepalive: bool = True,
                          require_closes: bool = False,
                          expected_version: str | None = None,
                          verify_process=None,
                          verify_ports=None) -> Adoption:
    """Verify process identity, port ownership, controller state and kill switch before adoption.

    On any failure this raises HandoverError and NEVER terminates or modifies the core.
    """
    if type(offer) is not dict:
        raise HandoverError('core_unverified')
    core_info = offer.get('core')
    sess_info = offer.get('session')
    if type(core_info) is not dict or type(sess_info) is not dict:
        raise HandoverError('core_unverified')

    pid = core_info.get('pid')
    uid = core_info.get('uid')
    started = core_info.get('started')
    guard_pid = core_info.get('guard_pid')
    control_port = core_info.get('control_port')
    mixed_port = core_info.get('mixed_port')
    secret = core_info.get('secret')
    lan = core_info.get('lan', False)
    version_hint = core_info.get('version', '')

    if (type(pid) is not int or pid <= 1
            or type(uid) is not int or (os.name == 'posix' and uid != os.getuid())
            or type(started) is not str
            or (guard_pid is not None and (type(guard_pid) is not int or guard_pid <= 1))
            or not _valid_port(control_port) or not _valid_port(mixed_port)
            or type(secret) is not str or not secret
            or type(lan) is not bool):
        raise HandoverError('core_unverified')

    directory = _validate_core_dir(core_info.get('directory'))

    if require_keepalive:
        if keepalive_fd is None:
            raise HandoverError('core_unverified')
        try:
            info = os.fstat(keepalive_fd)
        except OSError:
            raise HandoverError('core_unverified') from None
        if not stat.S_ISFIFO(info.st_mode):
            raise HandoverError('core_unverified')

    # 1. Verify live process identity (prevents PID reuse).
    ident = (verify_process or delivery_handover.process_identity)(pid)
    if not isinstance(ident, dict) or ident.get('uid') != os.getuid():
        raise HandoverError('process_unverified')
    if started and ident.get('started') != started:
        raise HandoverError('process_unverified')

    # 2. Verify OS port ownership BEFORE sending the controller secret.
    port_checker = verify_ports or delivery_handover.process_owns_ports
    if not port_checker(pid, (control_port, mixed_port), allow_lan=lan):
        raise HandoverError('core_unverified')

    # 3. Verify live controller responsiveness, settings, and groups.
    with closing(controller.Controller(control_port, secret)) as ctrl:
        try:
            actual_version = ctrl.version()
            settings = ctrl.settings()
            groups = ctrl.groups()
        except UnblockError:
            raise HandoverError('core_unverified') from None

        expected = expected_version if expected_version is not None else None
        if expected and actual_version != expected:
            raise HandoverError('core_unverified')
        if settings.get('mixed-port') != mixed_port:
            raise HandoverError('core_unverified')
        if bool(settings.get('allow-lan', False)) != lan:
            raise HandoverError('core_unverified')
        # An adapter belongs to the elevated process. It cannot be supervised by an adopted core.
        tun = settings.get('tun', {})
        if type(tun) is not dict or tun.get('enable', False) is not False:
            raise HandoverError('core_unverified')
        if 'Open' not in groups:
            raise HandoverError('core_unverified')

        # 4. Validate serialized session state and enforce kill-switch invariant.
        sess_port = sess_info.get('port')
        if not _valid_port(sess_port) or sess_port != mixed_port:
            raise HandoverError('core_unverified')
        password = sess_info.get('password')
        if password is not None and type(password) is not str:
            raise HandoverError('core_unverified')
        kill_switch = sess_info.get('kill_switch')
        closes = sess_info.get('closes')
        if type(kill_switch) is not bool or type(closes) is not bool:
            raise HandoverError('core_unverified')
        state = sess_info.get('state')
        if state not in ('on', 'no_node', 'restarting', 'offline', 'starting'):
            raise HandoverError('core_unverified')

        if require_closes or closes:
            open_group = groups['Open']
            if 'REJECT' not in open_group.members:
                raise HandoverError('kill_switch_broken')
            try:
                current_exit = ctrl.current('Open')
            except UnblockError:
                raise HandoverError('kill_switch_broken') from None
            if current_exit == 'DIRECT':
                raise HandoverError('kill_switch_broken')
            if state == 'no_node' and open_group.now != 'REJECT':
                raise HandoverError('kill_switch_broken')

    pool = _deserialize_nodes(sess_info.get('pool'))
    live = _deserialize_nodes(sess_info.get('live'))
    options = _deserialize_options(sess_info.get('options'))
    if options.tun:
        raise HandoverError('core_unverified')
    game_locked = sess_info.get('game_locked')
    if game_locked is not None and (
            not options.game_mode or type(game_locked) is not str
            or not any(node.key == game_locked and node.name in groups['Open'].members for node in live)):
        raise HandoverError('invalid_ticket')

    adopted = AdoptedCore(
        pid=pid,
        control_port=control_port,
        secret=secret,
        directory=directory,
        keepalive_fd=keepalive_fd,
        guard_pid=guard_pid,
        core_started=started or str(ident.get('started') or ''),
        version=actual_version or str(version_hint),
    )
    return Adoption(
        core=adopted,
        groups=groups,
        snapshot=offer,
        port=sess_port,
        password=password,
        kill_switch=kill_switch,
        closes=closes,
        state=state,
        current=sess_info.get('current'),
        chosen=sess_info.get('chosen'),
        game_locked=game_locked,
        target=sess_info.get('target'),
        instance=str(sess_info.get('instance') or ''),
        started_at=sess_info.get('started_at'),
        pool=pool,
        live=live,
        options=options,
    )


# -- lease (sender side) --------------------------------------------------

class HandoverLease:
    """Sender's ownership handle for a detached running core during an update."""

    def __init__(self, *, snapshot: dict, keepalive_fd: int | None, core):
        self.snapshot = snapshot
        self.keepalive_fd = keepalive_fd
        self.core = core
        core_info = snapshot.get('core') or {}
        self.core_pid = core_info.get('pid')
        self.core_started = core_info.get('started', '')
        self.committed = False
        self.aborted = False
        self._lock = threading.Lock()

    def offer(self) -> tuple[dict, list[int]]:
        with self._lock:
            if self.aborted or self.committed:
                raise HandoverError('handover_closed')
            fds = [self.keepalive_fd] if self.keepalive_fd is not None else []
            return self.snapshot, fds

    def set_update_token(self, update_token: str) -> None:
        with self._lock:
            self.snapshot = dict(self.snapshot, update_token=str(update_token or ''))

    def commit(self) -> None:
        """Successor accepted; drop sender's duplicate keepalive fd so successor solely owns the core."""
        with self._lock:
            if self.committed or self.aborted:
                return
            self.committed = True
            fd, self.keepalive_fd = self.keepalive_fd, None
        if fd is not None:
            with suppress(OSError):
                os.close(fd)

    def abort(self) -> None:
        """Neither successor nor rollback took the core; terminate it cleanly with no orphan."""
        with self._lock:
            if self.committed or self.aborted:
                return
            self.aborted = True
            fd, self.keepalive_fd = self.keepalive_fd, None
        # detach lends the same descriptor to the lease. The core closes it during force_close.
        if fd is not None and getattr(self.core, 'keepalive_fd', None) != fd:
            with suppress(OSError):
                os.close(fd)
        if self.core is not None:
            if hasattr(self.core, 'force_close'):
                with suppress(Exception):
                    self.core.force_close()
            else:
                with suppress(Exception):
                    self.core.close()
        _stop_pid_if_matching(self.core_pid, self.core_started, timeout=3.0)

    def reclaim(self, session) -> bool:
        """Re-attach this core back into `session` without dropping the connection."""
        with self._lock:
            if self.committed or self.aborted:
                return False
            self.aborted = True
            core = self.core
        if core is None or not core.alive():
            self.aborted = False
            self.abort()
            return False
        if hasattr(core, '_detached'):
            core._detached = False
        child = getattr(core, '_child', None)
        if child is not None and hasattr(child, 'detached'):
            child.detached = False
        session._reclaim_handover(core)
        return True
