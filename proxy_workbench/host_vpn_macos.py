"""Hold a non-lingering SystemConfiguration connection in the CLI or Desktop."""
from __future__ import annotations

from contextlib import contextmanager, ExitStack, nullcontext, suppress
import ctypes as c
import hashlib
import os
import socket
import stat
import sys
import threading
import time

from .host_vpn_linux import profile_uuid
from .vpn_exits import VpnError


_REF = c.c_void_p
_BOOL = c.c_ubyte
_CALLBACK = c.CFUNCTYPE(None, _REF, c.c_int, _REF)
_UTF8 = 0x08000100
_STATES = {0: 'inactive', 1: 'activating', 2: 'activated', 3: 'deactivating'}


class _System:
    """Bind only the public service, state and connection APIs used below."""

    def __init__(self):
        root = '/System/Library/Frameworks/'
        cf = c.CDLL(root + 'CoreFoundation.framework/CoreFoundation')
        sc = c.CDLL(root + 'SystemConfiguration.framework/SystemConfiguration')

        def bind(library, name, result, *args):
            fn = getattr(library, name)
            fn.argtypes, fn.restype = args, result
            setattr(self, name, fn)

        bind(cf, 'CFRelease', None, _REF)
        bind(cf, 'CFGetTypeID', c.c_ulong, _REF)
        for kind in ('String', 'Number', 'Dictionary'):
            bind(cf, 'CF' + kind + 'GetTypeID', c.c_ulong)
        bind(cf, 'CFStringCreateWithCString', _REF, _REF, c.c_char_p, c.c_uint32)
        bind(cf, 'CFStringGetCString', _BOOL, _REF, c.c_char_p, c.c_long, c.c_uint32)
        bind(cf, 'CFArrayGetCount', c.c_long, _REF)
        bind(cf, 'CFArrayGetValueAtIndex', _REF, _REF, c.c_long)
        bind(cf, 'CFDataGetLength', c.c_long, _REF)
        bind(cf, 'CFDataGetBytePtr', _REF, _REF)
        bind(cf, 'CFDictionaryGetValue', _REF, _REF, _REF)
        bind(cf, 'CFNumberGetValue', _BOOL, _REF, c.c_long, _REF)
        bind(cf, 'CFRunLoopGetCurrent', _REF)
        bind(cf, 'CFRunLoopRunInMode', c.c_int, _REF, c.c_double, _BOOL)
        self.mode = _REF.in_dll(cf, 'kCFRunLoopDefaultMode').value
        bind(sc, 'SCPreferencesCreate', _REF, _REF, _REF, _REF)
        bind(sc, 'SCPreferencesGetSignature', _REF, _REF)
        bind(sc, 'SCNetworkSetCopyCurrent', _REF, _REF)
        bind(sc, 'SCNetworkSetCopyServices', _REF, _REF)
        bind(sc, 'SCNetworkServiceGetEnabled', _BOOL, _REF)
        bind(sc, 'SCNetworkServiceGetServiceID', _REF, _REF)
        bind(sc, 'SCNetworkServiceGetInterface', _REF, _REF)
        bind(sc, 'SCNetworkInterfaceGetInterface', _REF, _REF)
        bind(sc, 'SCNetworkInterfaceGetInterfaceType', _REF, _REF)
        bind(sc, 'SCNetworkConnectionCreateWithServiceID', _REF, _REF, _REF, _REF, _REF)
        bind(sc, 'SCNetworkConnectionScheduleWithRunLoop', _BOOL, _REF, _REF, _REF)
        bind(sc, 'SCNetworkConnectionUnscheduleFromRunLoop', _BOOL, _REF, _REF, _REF)
        bind(sc, 'SCNetworkConnectionGetStatus', c.c_int, _REF)
        bind(sc, 'SCNetworkConnectionCopyExtendedStatus', _REF, _REF)
        bind(sc, 'SCNetworkConnectionStart', _BOOL, _REF, _REF, _BOOL)
        bind(sc, 'SCNetworkConnectionStop', _BOOL, _REF, _BOOL)
        bind(c.CDLL(None), 'getpeereid', c.c_int, c.c_int, c.POINTER(c.c_uint), c.POINTER(c.c_uint))

    def local_peer(self, sock):
        uid, gid = c.c_uint(), c.c_uint()
        return self.getpeereid(sock.fileno(), c.byref(uid), c.byref(gid)) == 0 and uid.value == os.geteuid()

    def retain_created(self, stack, value):
        if not value:
            raise VpnError('mac_unavailable')
        stack.callback(self.CFRelease, value)
        return value

    def symbol(self, stack, value):
        return self.retain_created(stack, self.CFStringCreateWithCString(None, value, _UTF8))

    def text(self, value):
        data = c.create_string_buffer(128)
        if (not value or self.CFGetTypeID(value) != self.CFStringGetTypeID()
                or not self.CFStringGetCString(value, data, len(data), _UTF8)):
            raise VpnError('mac_unavailable')
        return data.value.decode('utf-8')

    def vpn(self, service):
        interface = self.SCNetworkServiceGetInterface(service)
        if not interface:
            return False
        kind = self.text(self.SCNetworkInterfaceGetInterfaceType(interface))
        if kind == 'PPP':
            lower = self.SCNetworkInterfaceGetInterface(interface)
            return bool(lower and self.text(self.SCNetworkInterfaceGetInterfaceType(lower)) == 'L2TP')
        return kind in ('VPN', 'IPSec')

    def services(self, stack, watch, selected, *, desktop=False):
        name = self.symbol(stack, b'Proxy Workbench')
        prefs = self.retain_created(stack, self.SCPreferencesCreate(None, name, None))
        current = self.retain_created(stack, self.SCNetworkSetCopyCurrent(prefs))
        services = self.retain_created(stack, self.SCNetworkSetCopyServices(current))
        if desktop:
            signature = self.SCPreferencesGetSignature(prefs)
            length = self.CFDataGetLength(signature) if signature else 0
            data = self.CFDataGetBytePtr(signature) if 0 < length <= 4096 else None
            self.revision = hashlib.sha256(c.string_at(data, length)).digest() if data else None
        result = {}
        for index in range(self.CFArrayGetCount(services)):
            service = self.CFArrayGetValueAtIndex(services, index)
            if not service or not self.SCNetworkServiceGetEnabled(service) or not self.vpn(service):
                continue
            identifier = self.SCNetworkServiceGetServiceID(service)
            uuid = profile_uuid(self.text(identifier))
            if uuid in result:
                raise VpnError('mac_unavailable')
            callback = watch.callback if uuid == selected and watch is not None else None
            connection = self.SCNetworkConnectionCreateWithServiceID(None, identifier, callback, None)
            if connection:
                stack.callback(self.CFRelease, connection)
            result[uuid] = connection
        return result

    def state(self, connection):
        return _STATES.get(self.SCNetworkConnectionGetStatus(connection), 'unknown') if connection else 'unknown'

    def started(self, connection):
        """Read only a unique, integral ConnectTime. Never copy or serialize the dictionary into Python."""
        with ExitStack() as stack:
            status = self.SCNetworkConnectionCopyExtendedStatus(connection)
            if not status:
                return None
            stack.callback(self.CFRelease, status)
            if self.CFGetTypeID(status) != self.CFDictionaryGetTypeID():
                return None
            key = self.symbol(stack, b'ConnectTime')
            values = set()
            for group in (None, b'PPP', b'IPSec', b'VPN'):
                section = status if group is None else self.CFDictionaryGetValue(status, self.symbol(stack, group))
                if not section or self.CFGetTypeID(section) != self.CFDictionaryGetTypeID():
                    continue
                value = self.CFDictionaryGetValue(section, key)
                if not value:
                    continue
                stamp = c.c_int64()
                if (self.CFGetTypeID(value) != self.CFNumberGetTypeID()
                        or not self.CFNumberGetValue(value, 4, c.byref(stamp)) or stamp.value <= 0):
                    return None
                values.add(stamp.value)
            return values.pop() if len(values) == 1 else None


class _Watch:
    """Keep the original connection and latch discontinuity, even if the UUID reconnects."""

    def __init__(self, system):
        self.system = system
        self.connecting = self.connected = self.lost = False
        self.callback = _CALLBACK(self._event)

    def _event(self, connection, status, context):
        if status == 1 and not self.connected:
            self.connecting = True
        elif status == 2 and self.connecting:
            self.connected = True
        else:
            self.lost = True

    def attach(self, stack, connection):
        self.connection = connection
        loop = self.system.CFRunLoopGetCurrent()
        if not loop or not self.system.SCNetworkConnectionScheduleWithRunLoop(connection, loop, self.system.mode):
            raise VpnError('mac_unavailable')
        stack.callback(self.system.SCNetworkConnectionUnscheduleFromRunLoop, connection, loop, self.system.mode)

    def poll(self):
        self.system.CFRunLoopRunInMode(self.system.mode, 0.005, False)
        return self.system.state(self.connection)

    def start(self, timeout, *, guard=nullcontext, cancelled=None):
        if self.poll() != 'inactive':
            raise VpnError('already_active')
        previous = self.system.started(self.connection)
        self.connecting = self.connected = self.lost = False
        before = int(time.monotonic()), int(time.time())
        with guard():
            if not self.system.SCNetworkConnectionStart(self.connection, None, False):
                raise VpnError('mac_activation')
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if cancelled is not None and cancelled.is_set():
                raise VpnError('mac_interrupted')
            state = self.poll()
            if state == 'activating':
                self.connecting = True
            if self.lost or state in ('deactivating', 'unknown') or (self.connecting and state == 'inactive'):
                raise VpnError('mac_activation')
            if state == 'activated':
                stamp = self.system.started(self.connection)
                if not self.connecting:
                    raise VpnError('mac_identity')
                self.connected = True
                if stamp is not None:
                    if stamp == previous or not (before[0] <= stamp <= int(time.monotonic())
                                                 or before[1] <= stamp <= int(time.time())):
                        raise VpnError('mac_identity')
                    self.stamp = stamp
                    self.require_same()
                    return
            time.sleep(0.1)
        raise VpnError('mac_identity' if self.connected else 'mac_activation')

    def require_same(self):
        if (self.poll() != 'activated' or self.lost or not self.connected
                or self.system.started(self.connection) != self.stamp):
            raise VpnError('mac_identity')

    def request_stop(self):
        self.require_same()
        # False releases only this client's interest. Never escalate to a forced stop.
        if not self.system.SCNetworkConnectionStop(self.connection, False):
            raise VpnError('mac_shared')

    def stop(self, timeout):
        self.request_stop()
        self.wait_stopped(timeout)

    def wait_stopped(self, timeout, cancelled=None):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if cancelled is not None and cancelled.is_set():
                raise VpnError('mac_shared')
            state = self.poll()
            if state == 'inactive':
                return
            if state == 'unknown' or state == 'activating':
                break
            if state == 'activated' and self.system.started(self.connection) != self.stamp:
                break
            time.sleep(0.15)
        raise VpnError('mac_shared')


def _channel():
    return f'/private/tmp/proxy-workbench-vpn-{os.geteuid()}'


def _private(path):
    info = os.lstat(path)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise VpnError('mac_storage')


@contextmanager
def _owner_lock():
    import fcntl

    path = _channel()
    with suppress(FileExistsError):
        os.mkdir(path, 0o700)
    _private(path)
    endpoint = path + '/connection'
    flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(path + '/owner', flags, 0o600), 'r+b') as lock:
        info = os.fstat(lock.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_nlink != 1 or info.st_mode & 0o077):
            raise VpnError('mac_storage')
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise VpnError('busy') from None
        yield endpoint


@contextmanager
def _listener():
    with _owner_lock() as endpoint:
        with suppress(FileNotFoundError):
            info = os.lstat(endpoint)
            if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.geteuid():
                raise VpnError('mac_storage')
            os.unlink(endpoint)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(endpoint)
            try:
                listener.listen(4)
                listener.settimeout(0.2)
                yield listener
            finally:
                with suppress(FileNotFoundError):
                    os.unlink(endpoint)


def _read(sock):
    data = b''
    while len(data) < 96:
        part = sock.recv(96 - len(data))
        if not part:
            return data
        data += part
    return b''


def _serve(listener, watch, uuid):
    identity = f'{uuid} {watch.stamp}'.encode('ascii')
    while True:
        watch.require_same()
        try:
            client, _ = listener.accept()
        except TimeoutError:
            continue
        with client:
            client.settimeout(0.5)
            try:
                if not watch.system.local_peer(client):
                    continue
                message = _read(client)
                if message == b'STATUS ' + identity:
                    watch.require_same()
                    client.sendall(b'OWNED')
                    continue
                prefix = b'STOP ' + identity + b' '
                if not message.startswith(prefix):
                    continue
                seconds = message[len(prefix):]
                if not seconds.isdigit() or len(seconds) > 3 or not 1 <= int(seconds) <= 120:
                    continue
            except OSError:
                continue
            try:
                watch.stop(int(seconds))
            except VpnError as exc:
                with suppress(OSError):
                    client.sendall(b'SHARED' if exc.code == 'mac_shared' else b'CHANGED')
                raise
            with suppress(OSError):
                client.sendall(b'STOPPED')
            return


def _contact(system, uuid, connection, timeout=None):
    stopping = timeout is not None
    if system.state(connection) != 'activated':
        return False
    stamp = system.started(connection)
    if stamp is None:
        return False
    sent = False
    try:
        path = _channel()
        _private(path)
        endpoint = path + '/connection'
        info = os.lstat(endpoint)
        if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.geteuid():
            return False
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(1)
            sock.connect(endpoint)
            if not system.local_peer(sock):
                return False
            request = f'STOP {uuid} {stamp} {timeout}' if stopping else f'STATUS {uuid} {stamp}'
            sent = stopping
            sock.sendall(request.encode('ascii'))
            sock.shutdown(socket.SHUT_WR)
            if stopping:
                sock.settimeout(timeout + 2)
            reply = _read(sock)
    except OSError:
        if sent:
            raise VpnError('mac_shared') from None
        return False
    if not stopping:
        return reply == b'OWNED'
    if reply == b'SHARED':
        raise VpnError('mac_shared')
    if reply != b'STOPPED':
        return False
    if system.state(connection) != 'inactive':
        raise VpnError('mac_shared')
    return True


def _inspect(system, services, uuid, *, owner=_contact):
    rows = []
    active = 0
    for key, connection in sorted(services.items()):
        state = system.state(connection)
        active += int(state in ('activating', 'activated', 'deactivating'))
        if uuid is None or key == uuid:
            owned = state == 'activated' and owner(system, key, connection)
            rows.append(dict(uuid=key, type='vpn', state=state, managed_by_workbench=owned))
    return dict(profiles=rows, active_profiles=active, other_tunnels=None, ownership='ok')


def _system():
    if sys.platform != 'darwin':
        raise VpnError('unsupported_platform')
    if os.getuid() != os.geteuid() or os.geteuid() == 0 or os.getgid() != os.getegid():
        raise VpnError('ordinary_user_required')
    try:
        return _System()
    except (OSError, AttributeError, ValueError):
        raise VpnError('mac_unavailable') from None


def _can_start(system, services, uuid):
    if not services.get(uuid):
        raise VpnError('mac_profile')
    if system.state(services[uuid]) != 'inactive':
        raise VpnError('already_active')
    if any(system.state(other) != 'inactive' for key, other in services.items() if key != uuid):
        raise VpnError('tunnel_conflict')


def desktop_snapshot(holder, operation='list', uuid=None):
    """Take a fresh snapshot without contacting or adopting a CLI holder."""
    if holder and operation != 'connect':
        holder.refresh()
    system = _system()
    with ExitStack() as stack:
        services = system.services(stack, None, None, desktop=True)
        if operation == 'list':
            def owner(api, key, connection):
                return holder is not None and holder.matches(api, key, connection)

            result = _inspect(system, services, None, owner=owner)
            if holder and holder.stamp and not any(row['managed_by_workbench'] for row in result['profiles']):
                result['ownership'] = 'stale'
            return result
        if not system.revision:
            raise VpnError('mac_unavailable')
        if operation == 'connect':
            _can_start(system, services, uuid)
        elif (operation != 'disconnect' or holder is None
              or not holder.matches(system, uuid, services.get(uuid))):
            raise VpnError('not_owned')
        return system.revision


class DesktopSession:
    """All callbacks, connection changes and CF releases stay on the holder thread."""

    def __init__(self, uuid, revision, generation):
        self.uuid = uuid
        self.revision = revision
        self.generation = generation
        self.stamp = self.error = self.stop_guard = None
        self.checkpoint = None
        self.ready = threading.Event()
        self.cancel = threading.Event()
        self.ended = threading.Event()
        self.command = threading.Event()
        self.response = threading.Event()
        self.rejected = None
        self.stopped = False

    def matches(self, system, key, connection):
        return bool(key == self.uuid and connection and self.stamp and not self.cancel.is_set()
                    and not self.ended.is_set() and system.state(connection) == 'activated'
                    and system.started(connection) == self.stamp)

    def refresh(self):
        # A fresh service query alone cannot establish continuity after sleep.
        # First drain callbacks on the thread holding the original connection.
        if self.ended.is_set():
            return
        checkpoint = threading.Event()
        self.checkpoint = checkpoint
        if not self.ended.is_set() and not checkpoint.wait(2) and not self.ended.is_set():
            raise VpnError('busy')

    def start(self, guard):
        self.thread = threading.Thread(target=self._run, args=(guard,), name='mac-vpn-holder', daemon=True)
        try:
            self.thread.start()
        except RuntimeError:
            self.ended.set()
            raise VpnError('mac_unavailable') from None

    def wait_ready(self):
        if not self.ready.wait(35):
            self.cancel.set()
            raise VpnError('outcome_unknown')
        if not self.stamp or self.ended.is_set() or self.cancel.is_set():
            raise VpnError(self.error or 'mac_identity')

    def disconnect(self, guard):
        if self.ended.is_set() or self.cancel.is_set():
            raise VpnError('not_owned')
        if self.command.is_set():
            raise VpnError('busy')
        self.response.clear()
        self.rejected = None
        self.stop_guard = guard
        self.command.set()
        if not self.response.wait(35):
            raise VpnError('outcome_unknown')
        if not self.stopped:
            raise VpnError(self.rejected or self.error or 'mac_shared')

    def _run(self, guard):
        try:
            with _owner_lock(), ExitStack() as stack:
                system = _system()
                watch = _Watch(system)
                services = system.services(stack, watch, self.uuid, desktop=True)
                if not self.revision or system.revision != self.revision:
                    raise VpnError('stale_review')
                _can_start(system, services, self.uuid)
                watch.attach(stack, services[self.uuid])
                watch.start(30, guard=guard, cancelled=self.cancel)
                self.stamp = watch.stamp
                self.ready.set()
                while not self.cancel.is_set():
                    checkpoint = self.checkpoint
                    watch.require_same()
                    if checkpoint is not None:
                        checkpoint.set()
                    if self.command.wait(0.25):
                        approved = False
                        try:
                            with self.stop_guard():
                                approved = True
                                watch.request_stop()
                        except VpnError as exc:
                            if approved:
                                raise
                            # A stale review cannot even release the original reference.
                            self.rejected = exc.code
                            self.command.clear()
                            self.response.set()
                            continue
                        watch.wait_stopped(30, self.cancel)
                        self.stopped = True
                        break
                # On Desktop shutdown drop only our non-lingering reference.
                # A session replacement never triggers a service-level Stop.
        except VpnError as exc:
            self.error = exc.code
        except OSError:
            self.error = 'mac_storage'
        except Exception:
            self.error = 'mac_unavailable'
        finally:
            self.ended.set()
            self.ready.set()
            self.response.set()
            if self.checkpoint is not None:
                self.checkpoint.set()


def execute(operation, uuid, timeout, ready, *, confirmed=False):
    if operation in ('connect', 'disconnect') and confirmed is not True:
        raise VpnError('confirmation_required')
    system = _system()
    try:
        with ExitStack() as stack:
            watch = None
            if operation == 'connect':
                listener = stack.enter_context(_listener())
                watch = _Watch(system)
            services = system.services(stack, watch, uuid)
            if uuid is not None and uuid not in services:
                raise VpnError('mac_profile')
            if operation in ('list', 'status'):
                return _inspect(system, services, uuid)
            connection = services.get(uuid)
            if not connection:
                raise VpnError('mac_unavailable')
            if operation == 'disconnect':
                if not _contact(system, uuid, connection, timeout):
                    raise VpnError('not_owned')
                return dict(uuid=uuid, type='vpn', state='deactivated', managed_by_workbench=False)
            if operation != 'connect':
                raise VpnError('mac_profile')
            _can_start(system, services, uuid)
            watch.attach(stack, connection)
            watch.start(timeout)
            ready(dict(uuid=uuid, type='vpn', state='activated', managed_by_workbench=True))
            _serve(listener, watch, uuid)
    except OSError:
        raise VpnError('mac_storage') from None
