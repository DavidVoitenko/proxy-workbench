"""Check a PROCESS-NAME rule or relay one verified Windows child through an approved exit."""
from __future__ import annotations

import base64
from contextlib import ExitStack, closing, contextmanager
import ctypes as c
import hashlib
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path, PureWindowsPath
import re
import secrets
import select
import socket
import subprocess
import sys
import tempfile
from threading import Timer
import time
import traceback

from proxy_workbench.base.storage import db
from ..clients import policy_review as device_policy_review, app_routes as vpn_app_routes
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.base import route_policy
from .. import core as vpn_core, distribution as vpn_distribution
from ..clients import app_routes_transport as transport, devices as vpn_devices
from . import port as win
from ..exits import VpnError


#: The user of the core whose only way leads back to this program. Windows allows no program with this name.
READY = 'workbench|ready'


def _identify(children, source, port):
    kernel = c.WinDLL('kernel32.dll', winmode=win._SYSTEM32)
    process_id = kernel.GetProcessId
    process_id.argtypes = [c.c_void_p]
    process_id.restype = win._DWORD
    image = kernel.QueryFullProcessImageNameW
    image.argtypes = [c.c_void_p, win._DWORD, c.c_wchar_p, c.POINTER(win._DWORD)]
    image.restype = c.c_int
    query = c.WinDLL('iphlpapi.dll', winmode=win._SYSTEM32).GetExtendedTcpTable
    query.argtypes = [c.c_void_p, c.POINTER(win._DWORD), c.c_int, win._DWORD, c.c_int, win._DWORD]
    query.restype = win._DWORD

    # Pin original process handles before the table snapshot. Never OpenProcess
    # on an observed PID, even if its image might have a familiar basename.
    allowed = {}
    for child in children:
        handle = int(child._handle)
        if not handle or process_id(handle) != child.pid or child.pid in allowed:
            raise VpnError('unverified_client')
        allowed[child.pid] = (child, handle)
    owners = {}
    for state, addr, raw_port, remote, raw_other, pid, created in win._rows(query, 2, 8, win._TCP4, 8):
        if addr != win._LOOPBACK or remote != win._LOOPBACK:
            continue
        endpoint = int.from_bytes(raw_port, 'big'), int.from_bytes(raw_other, 'big')
        if endpoint not in ((source, port), (port, source)):
            continue
        if state != win._ESTABLISHED or created <= 0 or endpoint in owners:
            raise VpnError('unverified_client')
        owners[endpoint] = pid
    pid = owners.get((source, port))
    if pid not in allowed or owners.get((port, source)) != os.getpid():
        raise VpnError('unverified_client')
    child, handle = allowed[pid]
    path = c.create_unicode_buffer(32768)
    length = win._DWORD(len(path))
    if (child.poll() is not None or not image(handle, 0, path, c.byref(length))
            or not 0 < length.value < len(path) or path[:length.value] != path.value
            or int(child._handle) != handle
            or process_id(handle) != pid or child.pid != pid):
        raise VpnError('unverified_client')
    executable = PureWindowsPath(path.value)
    if (str(executable) != path.value or len(executable.drive) != 2 or not executable.is_absolute()
            or any(':' in part or part.endswith((' ', '.')) for part in executable.parts[1:])):
        raise VpnError('unverified_client')
    return child, executable


def _rules(profile, expected):
    with vpn_distribution._read(profile, private=False) as (stream, info):
        if not 0 < info.st_size <= vpn_app_routes._MAX_BYTES:
            raise VpnError('invalid_profile')
        raw = stream.read(info.st_size + 1)
    if len(raw) != info.st_size or hashlib.sha256(raw).hexdigest() != expected.lower():
        raise VpnError('profile_mismatch')
    try:
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        tag, = device_policy_review._members(doc.pop('proxies'), clash=True)
        rules = doc.pop('rules')
        if (doc != {'mode': 'rule', 'allow-lan': False, 'ipv6': False, 'find-process-mode': 'always'}
                or doc['allow-lan'] is not False or doc['ipv6'] is not False
                or type(rules) is not list or not 3 <= len(rules) <= vpn_app_routes.MAX_APPS + 2):
            raise ValueError
        groups = {'REJECT': [], tag: [], 'DIRECT': []}
        for line in rules[1:-1]:
            kind, app, target = line.split(',')
            if kind != 'PROCESS-NAME':
                raise ValueError
            groups[target].append(app)
        vpn_app_routes.validate_apps(groups[tag], groups['DIRECT'], groups['REJECT'], bool(groups['DIRECT']))
        middle = [f'PROCESS-NAME,{app},{target}' for target, apps in groups.items() for app in apps]
        if rules != ['NETWORK,UDP,REJECT', *middle, 'MATCH,REJECT']:
            raise ValueError
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError, personal.PersonalError):
        raise VpnError('invalid_profile') from None
    if Path(sys.executable).name.lower() not in {app.lower() for app in groups[tag]}:
        raise VpnError('app_blocked')
    # Never supply the exported server, credentials or a direct route to the test process.
    return tag, [line.removesuffix(',DIRECT') + ',REJECT' if line.endswith(',DIRECT') else line
                 for line in rules]


def _header(stream):
    data = bytearray()
    while len(data) < 8192:
        block = stream.recv(8192 - len(data))
        if not block:
            break
        data.extend(block)
        if data.endswith(b'\r\n\r\n'):
            return data.split(b'\r\n', 1)[0]
    raise VpnError('route_unconfirmed')


def _wait_owner(child, ports):
    owner = win._Owner(child, ports)
    owner.ports.remove(ports.control_port)  # Neither application mode opens a controller.
    deadline = time.monotonic() + 8
    while not owner.check():
        if time.monotonic() >= deadline:
            raise VpnError('not_owned')
        time.sleep(.05)
    return owner


def _wait_ready(owner, ports, gate):
    """The core opens its port a moment before it routes, and until then it closes whatever it has accepted.

    Only the user of READY goes to `gate`, a loopback socket of ours, so nothing of the person is sent for this and no
    rule of the profile is asked. A core that never gets there ends in `core_timeout`.
    """
    token = base64.b64encode((READY + ':' + ports.password).encode()).decode('ascii')
    request = (f'CONNECT {win._LOCAL}:1 HTTP/1.1\r\nHost: {win._LOCAL}:1\r\n'
               f'Proxy-Authorization: Basic {token}\r\n\r\n').encode()
    deadline = time.monotonic() + 8
    while (left := deadline - time.monotonic()) > 0:
        with socket.create_connection((win._LOCAL, ports.mixed_port), timeout=5) as client:
            if not owner.owns(win.Peer(client.getsockname()[1], ports.mixed_port), ports.mixed_port):
                raise VpnError('not_owned')
            try:
                client.sendall(request)
                while gate not in (ready := select.select([gate, client], [], [], left)[0]):
                    if not ready or not client.recv(4096):
                        break                           # Closed by a core that does not route yet.
                    left = max(0, deadline - time.monotonic())
            except ConnectionError:
                ready = []
            if gate in ready:
                with gate.accept()[0] as upstream:      # Answered in full, or the core would dial again.
                    upstream.settimeout(5)
                    if _header(upstream) != f'CONNECT {win._LOCAL}:1 HTTP/1.1'.encode():
                        raise VpnError('route_unconfirmed')
                    upstream.sendall(b'HTTP/1.1 200 Connection Established\r\n\r\n')
                return
        time.sleep(.05)
    raise VpnError('core_timeout')


def _exchange(child, executable, ports, relay, trap):
    owner = _wait_owner(child, ports)
    _wait_ready(owner, ports, relay)
    target = f'{win._LOCAL}:{trap.getsockname()[1]}'
    path = '/' + secrets.token_hex(16)
    with closing(HTTPConnection(win._LOCAL, ports.mixed_port, timeout=5)) as client:
        client.connect()
        client.auto_open = False
        peer = win.Peer(client.sock.getsockname()[1], ports.mixed_port)
        if not owner.owns(peer, ports.mixed_port):
            raise VpnError('not_owned')
        token = base64.b64encode(('workbench:' + ports.password).encode()).decode('ascii')
        client.request('GET', f'http://{target}{path}', headers={
            'Host': target, 'Proxy-Authorization': 'Basic ' + token, 'Connection': 'close'})
        ready, _, _ = select.select([relay, trap, client.sock], [], [], 5)
        if ready != [relay]:
            raise VpnError('route_unconfirmed')
        with relay.accept()[0] as upstream:
            upstream.settimeout(5)

            def verify():
                if (not owner.owns(peer, ports.mixed_port)
                        or vpn_app_routes.verified_child(upstream, {child: executable}) != (child, executable.name)):
                    raise VpnError('unverified_client')

            verify()
            if _header(upstream) != f'CONNECT {target} HTTP/1.1'.encode():
                raise VpnError('route_unconfirmed')
            verify()
            upstream.sendall(b'HTTP/1.1 200 Connection Established\r\n\r\n')
            if _header(upstream) != f'GET {path} HTTP/1.1'.encode():
                raise VpnError('route_unconfirmed')
            verify()
            marker = secrets.token_bytes(32)
            upstream.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 32\r\nConnection: close\r\n\r\n' + marker)
        with client.getresponse() as response:
            if response.status != 200 or response.read(33) != marker:
                raise VpnError('route_unconfirmed')
        if select.select([relay, trap], [], [], 0)[0] or child.poll() is not None:
            raise VpnError('route_unconfirmed')


def _probe(executable, tag, rules):
    with socket.socket() as relay, socket.socket() as trap:
        for listener in (relay, trap):
            listener.bind((win._LOCAL, 0))
            listener.listen(1)
            listener.settimeout(5)
        with vpn_core.reserve_ports() as ports:
            payload = vpn_core._encode({
                'mode': 'rule', 'allow-lan': False, 'ipv6': False, 'find-process-mode': 'always',
                'bind-address': win._LOCAL, 'port': ports.mixed_port, 'log-level': 'silent',
                'authentication': ['workbench:' + ports.password, READY + ':' + ports.password],
                'tun': {'enable': False}, 'dns': {'enable': False}, 'geo-auto-update': False,
                'proxies': [dict(name=tag, server=win._LOCAL, port=relay.getsockname()[1], type='http', tls=False)],
                'rules': [f'IN-USER,{READY},{tag}', *rules],
            }).to_bytes()
        with _run_core(executable, payload) as child:
            _exchange(child, executable, ports, relay, trap)


@contextmanager
def _run_core(executable, payload):
    directory = executable.parent
    env = dict(SystemRoot=str(win.vpn_local_routes._windows_directory().parent),
               HOME=str(directory), TEMP=str(directory), TMP=str(directory))
    child = subprocess.Popen([executable, '-d', directory, '-f', '-'], cwd=directory, env=env,
                             stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        with child.stdin:
            child.stdin.write(payload)
        yield child
    finally:
        if child.poll() is None:
            child.kill()
        child.wait(timeout=5)


def check(data, profile, sha256):
    if sys.platform != 'win32' or sys.version_info < (3, 13):
        raise VpnError('check_unavailable')
    from proxy_workbench.desktop.updates.desktop_install import _pin
    from proxy_workbench.delivery.update_preflight import Refusal

    if '..' in profile.parts:
        raise VpnError('unsafe_path')
    profile = profile.absolute()
    try:
        with _pin(profile):
            tag, rules = _rules(profile, sha256)
            with _pinned_core(data) as (executable, version):
                _probe(executable, tag, rules)
    except Refusal:
        raise VpnError('unsafe_path') from None
    return dict(ok=True, version=version, rule='PROCESS-NAME', verified_owners=True, direct_requests=0, status=200)


@contextmanager
def _pinned_core(data):
    from proxy_workbench.desktop.updates.desktop_install import _pin

    binary, digest, version = vpn_distribution.resolve_pinned(data)
    with tempfile.TemporaryDirectory(prefix='pwb-app-', ignore_cleanup_errors=True) as name:
        executable = Path(name) / 'core.exe'
        try:
            with vpn_distribution._read(binary) as (source, info), executable.open('xb') as copy:
                if not 0 < info.st_size <= vpn_core._MAX_BINARY:
                    raise VpnError('binary_mismatch')
                vpn_distribution._verify(source, info.st_size, digest, 'binary_mismatch', copy)
            with _pin(executable):
                if db.sha256_file(executable) != digest:
                    raise VpnError('binary_mismatch')
                yield executable, version
        finally:
            _remove(executable)


def _remove(copy):
    """Windows can hold the file of a program for a moment after its end. That says nothing about the route."""
    deadline = time.monotonic() + 3
    while True:
        try:
            return copy.unlink(missing_ok=True)
        except OSError:
            if time.monotonic() >= deadline:
                return None
            time.sleep(.05)


@contextmanager
def _approved_profile(profile, sha256, exit_, confirm_credentials):
    from proxy_workbench.desktop.updates.desktop_install import _pin
    from proxy_workbench.delivery.update_preflight import Refusal

    if sys.platform != 'win32' or sys.version_info < (3, 13):
        raise VpnError('windows_required')
    if '..' in profile.parts:
        raise VpnError('unsafe_path')
    profile = profile.absolute()
    try:
        with _pin(profile):
            allowed, _ = transport._export_rules(profile, sha256, exit_)
            credentials = exit_.entry.username is not None
            vpn_devices._check_consent(credentials, confirm_credentials)
            yield {name.lower() for name in allowed}, credentials
    except VpnError:
        raise
    except Refusal:
        raise VpnError('unsafe_path') from None
    except (OSError, ValueError, TypeError, AttributeError, OverflowError, c.ArgumentError, RuntimeError,
            subprocess.SubprocessError, HTTPException):
        raise VpnError('client_failed') from None


def route_export(data, exit_, client, children, profile, host, port, *, sha256, confirm_credentials=False):
    """Relay one caller-owned loopback socket from the retained Popen -> absolute Path map.

    Pin a password-free Desktop export at approval and supply a currently approved
    local exit. The caller chooses the destination and closes the socket on return.
    """
    transport._check_target(host, port)
    with _approved_profile(profile, sha256, exit_, confirm_credentials) as (allowed, credentials):
        return _route(data, exit_, client, children, allowed, credentials, host, port)


def _route(data, exit_, client, children, allowed, credentials, host, port):
    if type(children) is not dict:
        raise VpnError('unverified_client')
    approved = children.copy()
    child, name = vpn_app_routes.verified_child(client, approved)
    local, remote = client.getsockname(), client.getpeername()
    if not name.isascii() or name.lower() not in allowed:
        raise VpnError('app_blocked')
    pid, handle = child.pid, int(child._handle)

    def verify():
        if (child.pid != pid or int(child._handle) != handle or client.getsockname() != local
                or client.getpeername() != remote
                or vpn_app_routes.verified_child(client, approved) != (child, name)):
            raise VpnError('unverified_client')

    # Only Workbench talks to this core. Authenticate just the reserved port
    # with a one-use password and select by the app proved on the first hop.
    with _pinned_core(data) as (binary, _), socket.socket() as sock, socket.socket() as gate:
        gate.bind((win._LOCAL, 0))
        gate.listen(1)
        gate.settimeout(5)
        sock.settimeout(8)
        sock.bind((win._LOCAL, 0))
        source = sock.getsockname()[1]
        with vpn_core.reserve_ports() as ports:
            if exit_.entry.endpoint.port in (source, ports.mixed_port, local[1], remote[1]):
                raise VpnError('invalid_ports')
            proxy, = vpn_core._proxies([exit_], include_credentials=credentials)
            payload = vpn_core._encode({
                'mode': 'rule', 'allow-lan': False, 'ipv6': False, 'find-process-mode': 'off',
                'bind-address': win._LOCAL, 'port': ports.mixed_port, 'log-level': 'silent',
                'authentication': [name + ':' + ports.password, READY + ':' + ports.password],
                'proxies': [proxy, dict(name=READY, server=win._LOCAL, port=gate.getsockname()[1], type='http', tls=False)],
                'tun': {'enable': False}, 'dns': {'enable': False}, 'geo-auto-update': False,
                'rules': ['NETWORK,UDP,REJECT', f'IN-USER,{READY},{READY}', f'NOT,((SRC-PORT,{source})),REJECT',
                          f'IN-USER,{name},{proxy["name"]}', 'MATCH,REJECT'],
            }).to_bytes()
        verify()
        with _run_core(binary, payload) as core:
            owner = _wait_owner(core, ports)
            _wait_ready(owner, ports, gate)
            sock.connect((win._LOCAL, ports.mixed_port))
            peer = win.Peer(source, ports.mixed_port)
            if (sock.getsockname() != (win._LOCAL, source) or sock.getpeername() != (win._LOCAL, ports.mixed_port)
                    or not owner.owns(peer, ports.mixed_port)):
                raise VpnError('not_owned')
            verify()
            with transport._tunnel(sock, ports, host, port, user=name) as tunnel:
                transport._exchange(client, tunnel, verify)
    return name


# No imports from the workspace, user site or exit configuration. The sole
# connect() is to our listener. Only a fixed-size summary leaves this process.
_HTTPS_CLIENT = r"""
import hashlib, http.client, socket, ssl, sys
inbound, host, port, path, ca = sys.argv[1:]
context = ssl.create_default_context(cafile=ca or None)
with socket.create_connection(('127.0.0.1', int(inbound)), 15) as sock:
    with context.wrap_socket(sock, server_hostname=host) as stream:
        stream.sendall(f'GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nConnection: close\r\n\r\n'.encode('ascii'))
        with http.client.HTTPResponse(stream) as reply:
            reply.begin()
            length = reply.length
            body = reply.read(1048577)
            if (not 200 <= reply.status < 300 or len(body) > 1048576
                    or length is not None and length != len(body)):
                sys.exit(1)
            print(reply.status, len(body), hashlib.sha256(body).hexdigest())
"""


def _python():
    # A venv's python.exe can be a redirector. Launch the running interpreter
    # itself by its OS path, never a command found on PATH or a venv launcher.
    query = c.WinDLL('kernel32.dll', winmode=win._SYSTEM32).GetModuleFileNameW
    query.argtypes = [c.c_void_p, c.c_wchar_p, win._DWORD]
    query.restype = win._DWORD
    image = c.create_unicode_buffer(32768)
    length = query(None, image, len(image))
    executable = Path(image.value)
    if (not 0 < length < len(image) or image[:length] != image.value
            or not executable.is_absolute() or executable.name.lower() != 'python.exe'
            or getattr(sys, 'frozen', False)):
        raise VpnError('unverified_client')
    return executable


def run_export(data, exit_, profile, host, port, path='/', *, sha256, ca_file=None, confirm_credentials=False):
    """Run a single isolated python.exe HTTPS GET. Return only status, byte count and digest."""
    from proxy_workbench.desktop.updates.desktop_install import _pin

    transport._check_target(host, port)
    transport._check_path(path)
    with _approved_profile(profile, sha256, exit_, confirm_credentials) as (allowed, credentials):
        if 'python.exe' not in allowed:
            raise VpnError('app_blocked')
        executable = _python()
        system = win.vpn_local_routes._windows_directory()
        with ExitStack() as stack, socket.socket() as listener:
            stack.enter_context(_pin(executable))
            ca = ''
            if ca_file is not None:
                if '..' in ca_file.parts:
                    raise VpnError('unsafe_path')
                ca = ca_file.absolute()
                stack.enter_context(_pin(ca))
                if not 0 < ca.stat().st_size <= 1048576:
                    raise VpnError('invalid_ca')
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            listener.bind((win._LOCAL, 0))
            listener.listen(1)
            listener.settimeout(8)
            command = [executable, '-I', '-S', '-B', '-c', _HTTPS_CLIENT,
                       str(listener.getsockname()[1]), host, str(port), path, ca]
            child = subprocess.Popen(command, cwd=system, env={'SystemRoot': str(system.parent)},
                                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            with child.stdout:
                deadline = Timer(25, child.kill)
                try:
                    deadline.start()
                    with listener.accept()[0] as client:
                        _route(data, exit_, client, {child: executable}, allowed, credentials, host, port)
                    if child.wait(timeout=3):
                        raise VpnError('client_failed')
                    status, size, digest = child.stdout.read(100).decode('ascii').split()
                    if (not 200 <= int(status) < 300 or not 0 <= int(size) <= 1048576
                            or not re.fullmatch('[a-f0-9]{64}', digest)):
                        raise VpnError('client_failed')
                    return int(status), int(size), digest
                finally:
                    deadline.cancel()
                    if child.poll() is None:
                        child.kill()
                        child.wait(timeout=5)


def _reason(exc):
    """The step and the number of the system error, without its text: that can hold a path of the person."""
    steps = [frame.f_code.co_name for frame, _ in traceback.walk_tb(exc.__traceback__)
             if frame.f_code.co_filename == main.__code__.co_filename]
    number = getattr(exc, 'winerror', None) or getattr(exc, 'errno', None)
    return ' '.join([steps[-1], type(exc).__name__, *([str(number)] if number else [])])


def main(argv=None):
    parser = vpn_distribution._Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--profile', type=Path, required=True)
    parser.add_argument('--sha256', required=True)
    args = parser.parse_args(argv)
    try:
        result = check(args.data, args.profile, args.sha256)
    except VpnError as exc:
        result = dict(ok=False, code=exc.code)
    except (OSError, ValueError, TypeError, AttributeError, OverflowError, c.ArgumentError, RuntimeError,
            subprocess.SubprocessError, HTTPException) as exc:
        result = dict(ok=False, code='check_unavailable', reason=_reason(exc))
    print(json.dumps(result, sort_keys=True))
    return 0 if result['ok'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
