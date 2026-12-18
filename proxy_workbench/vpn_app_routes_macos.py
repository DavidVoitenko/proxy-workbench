"""One TCP tunnel for this macOS application or one verified child."""
from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, closing
import ctypes
import hashlib
from http.client import HTTPConnection, HTTPException, HTTPResponse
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
from threading import Timer
import time

from . import route_policy, tls, vpn_app_routes, vpn_core, vpn_devices, vpn_distribution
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


def _connection_field(field, port):
    """A different connection is negative evidence only if lsof reported it in full."""
    try:
        endpoints = field[1:].decode('ascii').split('->')
        if len(endpoints) != 2 or f'{_HOST}:{port}' not in endpoints:
            return False
        for endpoint in endpoints:
            address, number = endpoint.split(':')
            IPv4Address(address)
            if not re.fullmatch(r'[1-9][0-9]{0,4}', number) or int(number) > 65535:
                return False
    except ValueError:
        return False
    return True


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
            or any(not field.startswith(b'n') for field in lines[2::2])
            or (strict and not result.stdout.endswith(b'\n'))
            or (strict and peer is not None and any(not _connection_field(field, port) for field in lines[2::2]))):
        if strict:
            raise VpnError('unverified_client')
        return False
    return matches == 1


def _wait_listener(child, port):
    until = time.monotonic() + 8
    while not _owns(child.pid, port):
        if child.poll() is not None or time.monotonic() >= until:
            raise VpnError('core_unavailable')
        time.sleep(.04)
    if child.poll() is not None:
        raise VpnError('core_exited')


def _connect(child, sock, port, app, pid):
    # Don't retry connect() on a failed socket or replace the reserved source port.
    _wait_listener(child, port)
    source = sock.getsockname()[1]
    sock.connect((_HOST, port))
    if (sock.getsockname() != (_HOST, source) or sock.getpeername() != (_HOST, port)
            or not _owns(pid, source, port) or not _owns(child.pid, port, source)
            or os.getpid() != pid or _app() != app or child.poll() is not None):
        raise VpnError('unverified_connection')


@contextmanager
def _bound(data, exit_, app, include_credentials, confirm, *, log=subprocess.DEVNULL, routed_app=None,
           direct_port=None):
    if sys.platform != 'darwin' or os.geteuid() == 0:
        raise VpnError('macos_user_required')
    pid = os.getpid()
    vpn_app_routes.validate_apps([app], [], [], False)
    if _app() != app:
        raise VpnError('unknown_client')
    # The launcher owns the hop to Mihomo, but the client can be a different app.
    user = 'workbench' if routed_app is None else routed_app
    profile = vpn_app_routes.render([exit_], [app if routed_app is None else routed_app],
                                    include_credentials=include_credentials if direct_port is None else False,
                                    confirm=confirm)
    config = json.loads(profile.to_bytes())
    proxy, = config['proxies']
    if proxy['server'] != _HOST or proxy['port'] < 1024:
        raise VpnError('local_exit_required')
    if direct_port is not None:
        if (type(direct_port) is not int or not 1024 <= direct_port <= 65535
                or direct_port == proxy['port'] or routed_app is not None):
            raise VpnError('invalid_target')
        # A reviewed exception has only its local destination. Never give the
        # direct core a proxy, proxy credentials or access to the exit.
        config['proxies'] = []
    binary, _, _ = vpn_distribution.resolve_pinned(data)
    with tempfile.TemporaryDirectory(prefix='pwb-app-') as name, socket.socket() as sock:
        directory = Path(name).resolve()
        sock.settimeout(8)
        sock.bind((_HOST, 0))
        source = sock.getsockname()[1]
        with vpn_core.reserve_ports() as ports:
            port = ports.mixed_port
            if proxy['port'] in (source, port) or direct_port in (source, port):
                raise VpnError('invalid_ports')
            # Only this socket can use the rule. Keep it open until the child
            # has exited and require a fresh password even on this loopback port.
            if routed_app is None:
                action = proxy['name'] if direct_port is None else 'DIRECT'
                config['rules'][1] = f'SRC-PORT,{source},{action}'
            else:
                # The ephemeral port is only a deny guard on the separate core hop.
                # Select the exit using the app identified on the incoming socket.
                config['rules'][1] = config['rules'][1].replace('PROCESS-NAME,', 'IN-USER,', 1)
                config['rules'].insert(1, f'NOT,((SRC-PORT,{source})),REJECT')
            config.update({'bind-address': _HOST, 'port': port, 'authentication': [user + ':' + ports.password],
                           'find-process-mode': 'off',
                           'tun': {'enable': False}, 'dns': {'enable': False}, 'geo-auto-update': False,
                           'log-level': 'silent' if log == subprocess.DEVNULL else 'info'})
        with _sandboxed_core(binary, directory, config, log, direct_port=direct_port) as child:
            _connect(child, sock, port, app, pid)
            yield sock, ports, child


@contextmanager
def _sandboxed_core(binary, directory, config, log, *, direct_port=None):
    """Run a generated profile with access to one loopback port only."""
    if direct_port is None:
        proxy, = config['proxies']
        if proxy['server'] != _HOST or proxy['port'] < 1024:
            raise VpnError('local_exit_required')
        outbound = proxy['port']
    else:
        if type(direct_port) is not int or not 1024 <= direct_port <= 65535 or config['proxies']:
            raise VpnError('invalid_target')
        outbound = direct_port
    restrictions = _SANDBOX.format(inbound=config['port'], exit_port=outbound)
    command = ['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(directory), '-p', restrictions,
               binary, '-d', directory, '-f', '-']
    env = {key: str(directory) for key in ('HOME', 'TMPDIR', 'XDG_CONFIG_HOME')}
    child = subprocess.Popen(command, env=env, cwd=directory, umask=0o077, stdin=subprocess.PIPE,
                             stdout=log, stderr=log)
    try:
        with child.stdin:
            child.stdin.write(json.dumps(config).encode())
        yield child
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


def _export_rules(profile, sha256, exit_, *, approved_direct=None):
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
        allowed, blocked, direct = [], [], []
        for rule in rules[1:-1]:
            _, name, target = rule.split(',')
            if target == 'DIRECT':
                direct.append(name)
            else:
                (blocked if target == 'REJECT' else allowed).append(name)
    except VpnError:
        raise
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        raise VpnError('invalid_profile') from None
    # The independent verifier checks every selector, action, fallback, exit
    # field and ordering, including when a new digest accompanies a bad file.
    if direct and approved_direct is None:
        raise VpnError('direct_unsupported')
    if approved_direct is not None and (type(approved_direct) is not list or direct != approved_direct):
        raise VpnError('confirmation_required')
    if not vpn_app_routes.verify(raw, [exit_], allowed, blocked_apps=blocked,
                                 direct_apps=direct, confirm_direct=bool(direct)):
        raise VpnError('invalid_profile')
    endpoint = exit_.entry.endpoint
    if endpoint.host != _HOST or endpoint.port < 1024:
        raise VpnError('local_exit_required')
    return allowed, blocked


def route_export(data, exit_, client, children, profile, host, port, *, sha256,
                 include_credentials=False, confirm=False, approved_direct=None):
    """Apply a reviewed Desktop profile to one accepted child TCP stream.

    Pin sha256 at approval time. The caller supplies the currently approved
    local exit (including any credentials), child paths and fixed destination.
    For local DIRECT exceptions supply the separately reviewed exact name
    list. The caller closes client on both success and refusal.
    """
    if sys.platform != 'darwin' or os.geteuid() == 0:
        raise VpnError('macos_user_required')
    vpn_devices._check_consent(include_credentials, confirm)
    if approved_direct is not None:
        if type(approved_direct) is not list:
            raise VpnError('confirmation_required')
        approved_direct = approved_direct.copy()
    allowed, blocked = _export_rules(profile, sha256, exit_, approved_direct=approved_direct)
    return _route(data, exit_, client, children, allowed, host, port, blocked,
                  include_credentials, confirm, include_self=False, approved_direct=approved_direct)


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


def _route(data, exit_, client, children, apps, host, port, blocked_apps, include_credentials, confirm, *,
           include_self, approved_direct=None):
    if sys.platform != 'darwin' or os.geteuid() == 0:
        raise VpnError('macos_user_required')
    _check_target(host, port)
    if type(children) is not dict:
        raise VpnError('unverified_client')
    approved = children.copy()
    if type(apps) is not list:
        raise VpnError('invalid_apps')
    allowed = apps.copy()
    direct = [] if approved_direct is None else approved_direct
    vpn_app_routes.validate_apps(allowed, direct, [] if blocked_apps is None else blocked_apps, bool(direct))
    launcher = os.getpid()
    try:
        own_path = _process_path(launcher) if include_self else None
        child, name = vpn_app_routes._verified_client(client, approved, own_path=own_path)
        if name not in allowed and name not in direct:
            raise VpnError('app_blocked')
        if name in direct and (host != _HOST or port < 1024 or port == client.getsockname()[1]):
            raise VpnError('invalid_target')
        pid = child.pid if child is not None else launcher

        def verify():
            if (os.getpid() != launcher or (child is not None and child.pid != pid)
                    or vpn_app_routes._verified_client(client, approved, own_path=own_path) != (child, name)):
                raise VpnError('unverified_client')

        # Repeat ownership checks after core startup and before each send.
        with _bound(data, exit_, _app(), include_credentials, confirm,
                    routed_app=name if include_self else None,
                    direct_port=port if name in direct else None) as (sock, ports, _):
            _forward_child(client, sock, ports, host, port, verify, user=name if include_self else 'workbench')
    except (OSError, subprocess.SubprocessError):
        raise VpnError('client_failed') from None
    return name


def _check_path(path):
    if (type(path) is not str or len(path) > 2048
            or not re.fullmatch(r'/[A-Za-z0-9._~/-]*', path)):
        raise VpnError('invalid_target')


@contextmanager
def _system_client(directory, listener, executable, args, stdin, stdout):
    port = listener.getsockname()[1]
    command = ['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(directory), '-p',
               _CLIENT_SANDBOX.format(port=port), executable, *args]
    child = subprocess.Popen(command, env={'HOME': str(directory), 'TMPDIR': str(directory)},
                             cwd=directory, umask=0o077, stdin=stdin, stdout=stdout, stderr=subprocess.DEVNULL)
    try:
        yield child
        if child.wait(timeout=3):
            raise VpnError('client_failed')
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=2)
        if child.stdin is not None:
            child.stdin.close()


def _curl(directory, listener, url, route, ca_file=None):
    inbound = listener.getsockname()[1]
    args = ['--disable', '--silent', '--http1.1', '--max-time', '20', '--max-filesize', str(_MAX_BODY),
            '--write-out', '%{http_code}', '--connect-to', f'::{_HOST}:{inbound}', '--config', '-']
    if ca_file:
        args.extend(['--cacert', ca_file])
    with tempfile.TemporaryFile(dir=directory) as output:
        with _system_client(directory, listener, _CURL, args, subprocess.PIPE, output) as child:
            with child.stdin:
                child.stdin.write(f'url = "{url}"\n'.encode('ascii'))
            with listener.accept()[0] as client:
                route(client, child, _CURL)
        output.seek(0)
        reply = output.read(_MAX_BODY + 4)
        if len(reply) > _MAX_BODY + 3 or not re.fullmatch(rb'2[0-9]{2}', reply[-3:]):
            raise VpnError('client_failed')
        return int(reply[-3:]), reply[:-3]


def _nc_https(stream, context, host, port, path):
    # macOS nc transports TLS records between its stdio socket and its TCP
    # socket. Workbench supplies TLS and HTTP, with no second TCP connection.
    stream.settimeout(15)
    with context.wrap_socket(stream, server_hostname=host) as secure:
        secure.sendall(f'GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nConnection: close\r\n\r\n'.encode('ascii'))
        with HTTPResponse(secure) as reply:
            reply.begin()
            length = reply.length
            body = reply.read(_MAX_BODY + 1)
            if (not 200 <= reply.status < 300 or len(body) > _MAX_BODY
                    or length is not None and length != len(body)):
                raise VpnError('client_failed')
            return reply.status, body


def _nc(directory, listener, host, port, path, route, ca_file):
    context = tls.default_context(cafile=ca_file)
    args = ['-n', '-w', '20', _HOST, str(listener.getsockname()[1])]
    binary = Path('/usr/bin/nc')
    local, remote = socket.socketpair()
    with local, remote, ThreadPoolExecutor(max_workers=1) as pool:
        with _system_client(directory, listener, binary, args, remote, remote) as child:
            remote.close()
            # nc's -w bounds idle time only. Bound the total transfer too.
            deadline = Timer(20, child.kill)
            deadline.start()
            try:
                with listener.accept()[0] as client:
                    result = pool.submit(_nc_https, local, context, host, port, path)
                    route(client, child, binary)
            finally:
                deadline.cancel()
        return result.result()


@contextmanager
def _listener():
    with tempfile.TemporaryDirectory(prefix='pwb-client-') as name, socket.socket() as listener:
        listener.bind((_HOST, 0))
        listener.listen(1)
        listener.settimeout(8)
        yield Path(name).resolve(), listener


def run_export(data, exit_, profile, app, host, port, path='/', *, sha256, ca_file=None,
               confirm_credentials=False):
    """Run one fixed system client for one HTTPS GET through a reviewed Desktop profile."""
    if sys.platform != 'darwin' or os.geteuid() == 0:
        raise VpnError('macos_user_required')
    _check_target(host, port)
    _check_path(path)
    if type(app) is not str or app not in ('curl', 'nc'):
        raise VpnError('invalid_apps')
    allowed, _ = _export_rules(profile, sha256, exit_)
    if app not in allowed:
        raise VpnError('app_blocked')
    credentials = exit_.entry.username is not None
    vpn_devices._check_consent(credentials, confirm_credentials)

    def route(client, child, binary):
        # Re-read the pinned file after launch. Do not select by the CLI name
        # alone: route_export verifies both socket endpoints and the actual path.
        route_export(data, exit_, client, {child: binary}, profile, host, port, sha256=sha256,
                     include_credentials=credentials, confirm=confirm_credentials)

    try:
        with _listener() as (directory, listener):
            ca = None
            if ca_file is not None:
                with vpn_distribution._read(vpn_distribution._local(ca_file), private=False) as (stream, info):
                    if not 0 < info.st_size <= _MAX_BODY:
                        raise VpnError('invalid_ca')
                    ca = directory / 'ca.pem'
                    ca.write_bytes(stream.read(info.st_size))
            if app == 'curl':
                return _curl(directory, listener, f'https://{host}:{port}{path}', route, ca)
            return _nc(directory, listener, host, port, path, route, ca)
    except (OSError, HTTPException, subprocess.SubprocessError):
        raise VpnError('client_failed') from None


def curl_get(data, exit_, host, port, path='/', *, https=True, include_credentials=False, confirm=False):
    """Run one verified system curl GET. Return a 2xx body up to 1 MiB."""
    if sys.platform != 'darwin' or os.geteuid() == 0:
        raise VpnError('macos_user_required')
    _check_target(host, port)
    _check_path(path)
    if type(https) is not bool:
        raise VpnError('invalid_target')
    # No user-supplied flags, redirects, curlrc, proxy environment or URL in argv.
    url = f'{"https" if https else "http"}://{host}:{port}{path}'
    try:
        with (_bound(data, exit_, _app(), include_credentials, confirm) as (sock, ports, _),
              _listener() as (directory, listener)):
            def route(client, child, binary):
                _forward_child(client, sock, ports, host, port,
                               lambda: _verify_client(child, client, listener.getsockname()[1]))

            return _curl(directory, listener, url, route)[1]
    except (OSError, subprocess.SubprocessError):
        raise VpnError('client_failed') from None
