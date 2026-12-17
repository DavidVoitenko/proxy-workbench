"""One TCP tunnel for the calling macOS application through an approved local exit."""
from __future__ import annotations

import base64
from contextlib import contextmanager, closing
import ctypes
from http.client import HTTPConnection, HTTPException
from ipaddress import IPv4Address
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

from . import vpn_app_routes, vpn_core, vpn_distribution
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


def _app():
    path = ctypes.create_string_buffer(4096)
    if ctypes.CDLL(None).proc_pidpath(os.getpid(), path, len(path)) <= 0:
        raise VpnError('unknown_client')
    return Path(os.fsdecode(path.value)).name


def _owns(pid, port, peer=None):
    state = 'LISTEN' if peer is None else 'ESTABLISHED'
    result = subprocess.run(
        ['/usr/sbin/lsof', '-nP', '-a', '-p', str(pid), f'-iTCP@{_HOST}:{port}', '-sTCP:' + state, '-Fn'],
        env={'LC_ALL': 'C'}, stdin=subprocess.DEVNULL, capture_output=True, timeout=2)
    lines = result.stdout.splitlines()
    expected = f'n{_HOST}:{port}' + ('' if peer is None else f'->{_HOST}:{peer}')
    return (result.returncode == 0 and not result.stderr and lines[:1] == [f'p{pid}'.encode()]
            and lines.count(expected.encode()) == 1)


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
def _bound(data, exit_, app, include_credentials, confirm, *, log=subprocess.DEVNULL):
    if sys.platform != 'darwin' or os.geteuid() == 0:
        raise VpnError('macos_user_required')
    pid = os.getpid()
    vpn_app_routes.validate_apps([app], [], [], False)
    if _app() != app:
        raise VpnError('unknown_client')
    profile = vpn_app_routes.render([exit_], [app], include_credentials=include_credentials, confirm=confirm)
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
            config.update({'bind-address': _HOST, 'port': port, 'authentication': ['workbench:' + ports.password],
                           'tun': {'enable': False}, 'dns': {'enable': False}, 'geo-auto-update': False,
                           'log-level': 'silent' if log == subprocess.DEVNULL else 'info',
                           'rules': ['NETWORK,UDP,REJECT', f'SRC-PORT,{source},{proxy["name"]}', 'MATCH,REJECT']})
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


@contextmanager
def open_tunnel(data, exit_, app, host, port, *, include_credentials=False, confirm=False):
    """Yield one connected socket. The caller must supply a currently approved exit and explicit IPv4 target."""
    if type(host) is not str or type(port) is not int or not 1 <= port <= 65535:
        raise VpnError('invalid_target')
    try:
        IPv4Address(host)
    except ValueError:
        raise VpnError('invalid_target') from None
    with _bound(data, exit_, app, include_credentials, confirm) as (sock, ports, _):
        with _tunnel(sock, ports, host, port) as stream:
            yield stream


@contextmanager
def _tunnel(sock, ports, host, port):
    # HTTPConnection's standard CONNECT exchange must use the exact socket
    # we just proved. No automatic reconnect on a new local port.
    with closing(HTTPConnection(_HOST, ports.mixed_port, timeout=8)) as client:
        client.auto_open = False
        token = base64.b64encode(('workbench:' + ports.password).encode()).decode('ascii')
        client.set_tunnel(host, port, headers={'Proxy-Authorization': 'Basic ' + token})
        client.sock = sock.dup()
        try:
            client._tunnel()
        except (OSError, HTTPException):
            raise VpnError('tunnel_failed') from None
        yield client.sock
