"""One TCP tunnel for this macOS application or one verified child."""
from __future__ import annotations

import base64
from contextlib import contextmanager, closing
import ctypes
import hashlib
from http.client import HTTPConnection, HTTPException
from ipaddress import IPv4Address
import json
import os
from pathlib import Path
import re
import select
import socket
import subprocess
import sys
import tempfile
import time

from . import route_policy, vpn_app_routes, vpn_core, vpn_devices, vpn_distribution
from .vpn_exits import VpnError


_HOST = '127.0.0.1'
_SANDBOX = """(version 1)
(allow default)
(deny network*)
(allow network-bind (local ip "localhost:{inbound}"))
(allow network-inbound (local ip "localhost:{inbound}"))
(allow network-outbound (remote ip "localhost:{exit_port}"))
(deny file-write*)
(allow file-write* (subpath (param "LAB")) (literal "/dev/null"))
"""


def _process_path(pid):
    path = ctypes.create_string_buffer(4096)
    if ctypes.CDLL(None).proc_pidpath(pid, path, len(path)) <= 0:
        raise VpnError('unknown_client')
    return Path(os.fsdecode(path.value))


def _app():
    return _process_path(os.getpid()).name


def _owns(pid, port, peer=None, *, strict=False):
    state = 'LISTEN' if peer is None else 'ESTABLISHED'
    result = subprocess.run(
        ['/usr/sbin/lsof', '-nP', '-a', '-p', str(pid), f'-iTCP@{_HOST}:{port}', '-sTCP:' + state, '-Fn'],
        env={'LC_ALL': 'C'}, stdin=subprocess.DEVNULL, capture_output=True, timeout=2)
    lines = result.stdout.splitlines()
    expected = f'n{_HOST}:{port}' + ('' if peer is None else f'->{_HOST}:{peer}')
    # No selected files is normal for another child. A failed query must
    # never silently remove a possible owner from a multiple-child check.
    if result.returncode == 1 and not lines and not result.stderr:
        return False
    matches = lines.count(expected.encode())
    if (result.returncode or result.stderr or lines[:1] != [f'p{pid}'.encode()]
            or len(lines) < 3 or len(lines) % 2 != 1 or matches > 1
            or any(not re.fullmatch(rb'f[0-9]+', field) for field in lines[1::2])
            or any(not field.startswith(b'n') for field in lines[2::2])):
        if strict:
            raise VpnError('unverified_client')
        return False
    return matches == 1


def _connect(child, sock, port, app, pid):
    # Don't retry connect() on a failed socket or replace the reserved source port.
    until = time.monotonic() + 8
    while not _owns(child.pid, port):
        if child.poll() is not None or time.monotonic() >= until:
            raise VpnError('core_unavailable')
        time.sleep(.04)
    source = sock.getsockname()[1]
    sock.connect((_HOST, port))
    if (sock.getsockname() != (_HOST, source) or sock.getpeername() != (_HOST, port)
            or not _owns(pid, source, port) or not _owns(child.pid, port, source)
            or os.getpid() != pid or _app() != app or child.poll() is not None):
        raise VpnError('unverified_connection')


@contextmanager
def _bound(data, exit_, app, include_credentials, confirm, *, log=subprocess.DEVNULL, routed_app=None):
    if sys.platform != 'darwin' or os.geteuid() == 0:
        raise VpnError('macos_user_required')
    pid = os.getpid()
    vpn_app_routes.validate_apps([app], [], [], False)
    if _app() != app:
        raise VpnError('unknown_client')
    # The launcher owns the hop to Mihomo, but the client can be a different app.
    user = 'workbench' if routed_app is None else routed_app
    profile = vpn_app_routes.render([exit_], [app if routed_app is None else routed_app],
                                    include_credentials=include_credentials, confirm=confirm)
    config = json.loads(profile.to_bytes())
    proxy, = config['proxies']
    if proxy['server'] != _HOST or proxy['port'] < 1024:
        raise VpnError('local_exit_required')
    binary, _, _ = vpn_distribution.resolve_pinned(data)
    with tempfile.TemporaryDirectory(prefix='pwb-app-') as name, socket.socket() as sock:
        directory = Path(name).resolve()
        sock.settimeout(8)
        sock.bind((_HOST, 0))
        source = sock.getsockname()[1]
        with vpn_core.reserve_ports() as ports:
            port = ports.mixed_port
            if proxy['port'] in (source, port):
                raise VpnError('invalid_ports')
            # Only this socket can use the rule. Keep it open until the child
            # has exited and require a fresh password even on this loopback port.
            if routed_app is None:
                config['rules'][1] = f'SRC-PORT,{source},{proxy["name"]}'
            else:
                # The ephemeral port is only a deny guard on the separate core hop.
                # Select the exit using the app identified on the incoming socket.
                config['rules'][1] = config['rules'][1].replace('PROCESS-NAME,', 'IN-USER,', 1)
                config['rules'].insert(1, f'NOT,((SRC-PORT,{source})),REJECT')
            config.update({'bind-address': _HOST, 'port': port, 'authentication': [user + ':' + ports.password],
                           'find-process-mode': 'off',
                           'tun': {'enable': False}, 'dns': {'enable': False}, 'geo-auto-update': False,
                           'log-level': 'silent' if log == subprocess.DEVNULL else 'info'})
        restrictions = _SANDBOX.format(inbound=port, exit_port=proxy['port'])
        command = ['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(directory), '-p', restrictions,
                   binary, '-d', directory, '-f', '-']
        env = {key: str(directory) for key in ('HOME', 'TMPDIR', 'XDG_CONFIG_HOME')}
        child = subprocess.Popen(command, env=env, cwd=directory, umask=0o077, stdin=subprocess.PIPE,
                                 stdout=log, stderr=log)
        try:
            with child.stdin:
                child.stdin.write(json.dumps(config).encode())
            _connect(child, sock, port, app, pid)
            yield sock, ports, child
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=2)


def _check_target(host, port):
    if type(host) is not str or type(port) is not int or not 1 <= port <= 65535:
        raise VpnError('invalid_target')
    try:
        IPv4Address(host)
    except ValueError:
        raise VpnError('invalid_target') from None


@contextmanager
def open_tunnel(data, exit_, app, host, port, *, include_credentials=False, confirm=False):
    """Yield one connected socket. The caller must supply a currently approved exit and explicit IPv4 target."""
    _check_target(host, port)
    with _bound(data, exit_, app, include_credentials, confirm) as (sock, ports, _):
        with _tunnel(sock, ports, host, port) as stream:
            yield stream


@contextmanager
def _tunnel(sock, ports, host, port, *, user='workbench'):
    # HTTPConnection's standard CONNECT exchange must use the exact socket
    # we just proved. No automatic reconnect on a new local port.
    with closing(HTTPConnection(_HOST, ports.mixed_port, timeout=8)) as client:
        client.auto_open = False
        token = base64.b64encode((user + ':' + ports.password).encode()).decode('ascii')
        client.set_tunnel(host, port, headers={'Proxy-Authorization': 'Basic ' + token})
        client.sock = sock.dup()
        try:
            client._tunnel()
        except (OSError, HTTPException):
            raise VpnError('tunnel_failed') from None
        yield client.sock


_CURL = Path('/usr/bin/curl')
_MAX_BODY = 1024 * 1024
_CLIENT_SANDBOX = """(version 1)
(allow default)
(deny network*)
(allow network-outbound (remote ip "localhost:{port}"))
(deny file-write*)
(allow file-write* (subpath (param "LAB")) (literal "/dev/null"))
"""


def _identify(children, source, port, *, include_self=False):
    # Restrict lsof and proc_pidpath to the launcher and its named children.
    matches = [child for child in children if _owns(child.pid, source, port, strict=True)]
    if include_self and _owns(os.getpid(), source, port, strict=True):
        matches.append(None)
    if len(matches) != 1 or not _owns(os.getpid(), port, source):
        raise VpnError('unverified_client')
    child, = matches
    if child is None:
        return None, _process_path(os.getpid())
    if child.poll() is not None:
        raise VpnError('unverified_client')
    return child, _process_path(child.pid)


def _verify_client(child, client, port):
    # Check only our child and our own socket. Never look up the PID of a
    # stranger connecting first, and never replace the accepted socket.
    address, source = client.getpeername()
    if (address != _HOST or client.getsockname() != (_HOST, port) or child.poll() is not None
            or _identify([child], source, port) != (child, _CURL) or child.poll() is not None):
        raise VpnError('unverified_client')


def _exchange(client, tunnel, verify):
    client.settimeout(8)
    while True:
        ready, _, _ = select.select([client, tunnel], [], [], 8)
        if not ready:
            raise VpnError('client_timeout')
        for stream in ready:
            block = stream.recv(65536)
            if not block:
                return
            # The client may have exited or exec'd while the other endpoint
            # was idle. Recheck before releasing bytes in either direction.
            verify()
            (tunnel if stream is client else client).sendall(block)


def _forward_child(client, sock, ports, host, port, verify, *, user='workbench'):
    verify()
    with _tunnel(sock, ports, host, port, user=user) as tunnel:
        _exchange(client, tunnel, verify)


def _export_rules(profile, sha256, exit_):
    """Read one pinned, password-free Desktop export. Never run imported config."""
    try:
        with vpn_distribution._read(vpn_distribution._local(profile)) as (stream, info):
            if not 0 < info.st_size <= vpn_app_routes._MAX_BYTES:
                raise VpnError('invalid_profile')
            raw = stream.read(info.st_size + 1)
    except VpnError:
        raise
    except (OSError, TypeError, ValueError):
        raise VpnError('invalid_profile') from None
    if (len(raw) != info.st_size or type(sha256) is not str or not re.fullmatch('[a-fA-F0-9]{64}', sha256)
            or hashlib.sha256(raw).hexdigest() != sha256.lower()):
        raise VpnError('profile_mismatch')
    try:
        rules = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)['rules']
        if type(rules) is not list or not 3 <= len(rules) <= vpn_app_routes.MAX_APPS + 2:
            raise ValueError
        allowed, blocked = [], []
        for rule in rules[1:-1]:
            _, name, target = rule.split(',')
            if target == 'DIRECT':
                raise VpnError('direct_unsupported')
            (blocked if target == 'REJECT' else allowed).append(name)
    except VpnError:
        raise
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        raise VpnError('invalid_profile') from None
    # The independent verifier checks every selector, action, fallback, exit
    # field and ordering, including when a new digest accompanies a bad file.
    if not vpn_app_routes.verify(raw, [exit_], allowed, blocked_apps=blocked):
        raise VpnError('invalid_profile')
    endpoint = exit_.entry.endpoint
    if endpoint.host != _HOST or endpoint.port < 1024:
        raise VpnError('local_exit_required')
    return allowed, blocked


def route_export(data, exit_, client, children, profile, host, port, *, sha256,
                 include_credentials=False, confirm=False):
    """Apply a reviewed Desktop profile to one accepted child TCP stream.

    Pin sha256 at approval time. The caller supplies the currently approved
    local exit (including any credentials), child paths and fixed destination.
    The caller closes client on both success and refusal.
    """
    if sys.platform != 'darwin' or os.geteuid() == 0:
        raise VpnError('macos_user_required')
    vpn_devices._check_consent(include_credentials, confirm)
    allowed, blocked = _export_rules(profile, sha256, exit_)
    return route_child(data, exit_, client, children, allowed, host, port, blocked_apps=blocked,
                       include_credentials=include_credentials, confirm=confirm)


def route_child(data, exit_, client, children, apps, host, port, *, blocked_apps=None,
                include_credentials=False, confirm=False):
    """Relay one accepted loopback connection to a fixed target, returning its verified app name.

    The caller owns the socket and the approved Popen -> absolute Path map.
    No routing decision, target or proxy credential comes from client bytes.
    """
    return _route(data, exit_, client, children, apps, host, port, blocked_apps,
                  include_credentials, confirm, include_self=False)


def route_application(data, exit_, client, apps, host, port, *, children=None, blocked_apps=None,
                      include_credentials=False, confirm=False):
    """Identify the launcher or one of its named children on a shared loopback listener.

    The caller closes the accepted socket on return or refusal. No app, source
    port or destination is taken from the client protocol.
    """
    return _route(data, exit_, client, {} if children is None else children, apps, host, port, blocked_apps,
                  include_credentials, confirm, include_self=True)


def _route(data, exit_, client, children, apps, host, port, blocked_apps, include_credentials, confirm, *, include_self):
    if sys.platform != 'darwin' or os.geteuid() == 0:
        raise VpnError('macos_user_required')
    _check_target(host, port)
    if type(children) is not dict:
        raise VpnError('unverified_client')
    approved = children.copy()
    if type(apps) is not list:
        raise VpnError('invalid_apps')
    allowed = apps.copy()
    vpn_app_routes.validate_apps(allowed, [], [] if blocked_apps is None else blocked_apps, False)
    launcher = os.getpid()
    try:
        own_path = _process_path(launcher) if include_self else None
        child, name = vpn_app_routes._verified_client(client, approved, own_path=own_path)
        if name not in allowed:
            raise VpnError('app_blocked')
        pid = child.pid if child is not None else launcher

        def verify():
            if (os.getpid() != launcher or (child is not None and child.pid != pid)
                    or vpn_app_routes._verified_client(client, approved, own_path=own_path) != (child, name)):
                raise VpnError('unverified_client')

        # Repeat ownership checks after core startup and before each send.
        with _bound(data, exit_, _app(), include_credentials, confirm,
                    routed_app=name if include_self else None) as (sock, ports, _):
            _forward_child(client, sock, ports, host, port, verify, user=name if include_self else 'workbench')
    except (OSError, subprocess.SubprocessError):
        raise VpnError('client_failed') from None
    return name


def curl_get(data, exit_, host, port, path='/', *, https=True, include_credentials=False, confirm=False):
    """Run one verified system curl GET. Return a 2xx body up to 1 MiB."""
    if sys.platform != 'darwin' or os.geteuid() == 0:
        raise VpnError('macos_user_required')
    _check_target(host, port)
    if (type(https) is not bool or type(path) is not str or len(path) > 2048
            or not re.fullmatch(r'/[A-Za-z0-9._~/-]*', path)):
        raise VpnError('invalid_target')
    # No user-supplied flags, redirects, curlrc, proxy environment or URL in argv.
    url = f'{"https" if https else "http"}://{host}:{port}{path}'
    try:
        with (_bound(data, exit_, _app(), include_credentials, confirm) as (sock, ports, _),
              tempfile.TemporaryDirectory(prefix='pwb-curl-') as name, socket.socket() as listener,
              tempfile.TemporaryFile(dir=name) as output):
            directory = Path(name).resolve()
            listener.bind((_HOST, 0))
            listener.listen(1)
            listener.settimeout(8)
            inbound = listener.getsockname()[1]
            command = ['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(directory), '-p',
                       _CLIENT_SANDBOX.format(port=inbound), _CURL, '--disable', '--silent', '--http1.1',
                       '--max-time', '20', '--max-filesize', str(_MAX_BODY), '--write-out', '%{http_code}',
                       '--connect-to', f'::{_HOST}:{inbound}', '--config', '-']
            child = subprocess.Popen(command, env={'HOME': str(directory), 'TMPDIR': str(directory)},
                                     cwd=directory, umask=0o077, stdin=subprocess.PIPE, stdout=output,
                                     stderr=subprocess.DEVNULL)
            try:
                with child.stdin:
                    child.stdin.write(f'url = "{url}"\n'.encode('ascii'))
                with listener.accept()[0] as client:
                    _forward_child(client, sock, ports, host, port,
                                   lambda: _verify_client(child, client, inbound))
                if child.wait(timeout=3):
                    raise VpnError('client_failed')
                output.seek(0)
                reply = output.read(_MAX_BODY + 4)
                if len(reply) > _MAX_BODY + 3 or not re.fullmatch(rb'2[0-9]{2}', reply[-3:]):
                    raise VpnError('client_failed')
                return reply[:-3]
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait(timeout=2)
    except (OSError, subprocess.SubprocessError):
        raise VpnError('client_failed') from None
