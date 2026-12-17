"""One synthetic HTTP CONNECT exchange across two approved local executables."""
from __future__ import annotations

from contextlib import contextmanager
import os
import secrets
import signal
import socket
import subprocess
import sys
import time

from . import device_bundle_check, vpn_app_routes_macos as mac, vpn_core
from .vpn_exits import VpnError


_HOST = '127.0.0.1'
_TIMEOUT = 5


def _mihomo(inbound, password, destination, upstream=None):
    target = 'upstream' if upstream else 'DIRECT'
    return {
        'port': inbound, 'bind-address': _HOST, 'allow-lan': False,
        'authentication': ['workbench:' + password],
        'tun': {'enable': False}, 'dns': {'enable': False}, 'geo-auto-update': False,
        'find-process-mode': 'off', 'log-level': 'silent', 'mode': 'rule',
        'proxies': [dict(name=target, **upstream)] if upstream else [],
        'rules': ['NETWORK,UDP,REJECT', f'DST-PORT,{destination},{target}', 'MATCH,REJECT'],
    }


def _client(kind, ports, destination):
    upstream = dict(type='http', server=_HOST, port=ports.control_port,
                    username='workbench', password=ports.secret)
    if kind == 'clash':
        return _mihomo(ports.mixed_port, ports.password, destination, upstream)
    return {
        'log': {'disabled': True},
        'inbounds': [dict(type='http', listen=_HOST, listen_port=ports.mixed_port,
                          users=[dict(username='workbench', password=ports.password)])],
        'outbounds': [dict(tag='upstream', server_port=upstream.pop('port'), **upstream)],
        'route': {'final': 'upstream'},
    }


@contextmanager
def _run(work, kind, inbound, outbound, config):
    directory = work.resolve()
    filename = 'config.json' if kind == 'sing-box' else 'config.yaml'
    with vpn_core._new_file(directory / filename) as stream:
        stream.write(vpn_core._encode(config).to_bytes())
    args = ['run', '-c', filename] if kind == 'sing-box' else ['-d', '.', '-f', filename]
    # The OS enforces the only allowed next hop independently of the config.
    command = ['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(directory), '-p',
               mac._SANDBOX.format(inbound=inbound, exit_port=outbound), directory / 'client', *args]
    env = {key: str(directory) for key in ('HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'TMPDIR')}
    with subprocess.Popen(command, env=env, cwd=directory, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          start_new_session=True, umask=0o077) as child:
        try:
            until = time.monotonic() + _TIMEOUT
            while not mac._owns(child.pid, inbound):
                if child.poll() is not None:
                    raise VpnError('loopback_unavailable')
                if time.monotonic() >= until:
                    raise TimeoutError
                time.sleep(.04)
            yield child
        finally:
            if child.poll() is None:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass


def _expect(stream, payload):
    deadline = time.monotonic() + _TIMEOUT
    while payload:
        stream.settimeout(max(0, deadline - time.monotonic()))
        block = stream.recv(len(payload))
        if not block or not payload.startswith(block):
            raise VpnError('loopback_mismatch')
        payload = payload[len(block):]


def _exchange(client, server, ports, listener, sock):
    destination = listener.getsockname()[1]
    mac._connect(client, sock, ports.mixed_port, mac._app(), os.getpid())
    with mac._tunnel(sock, ports, _HOST, destination) as tunnel:
        request = secrets.token_bytes(32)
        tunnel.sendall(request)
        with listener.accept()[0] as origin:
            host, source = origin.getpeername()
            if host != _HOST or not mac._owns(server.pid, source, destination):
                raise VpnError('loopback_unverified_peer')
            _expect(origin, request)
            # A CONNECT success, reflected request or fixed reply cannot pass.
            response = secrets.token_bytes(32)
            origin.sendall(response)
            _expect(tunnel, response)
            if client.poll() is not None or server.poll() is not None:
                raise VpnError('loopback_unavailable')


def _probe(kind, client_pin, server_pin):
    if sys.platform != 'darwin' or os.geteuid() == 0:
        raise VpnError('loopback_unavailable')
    # Fresh verified copies, separate from the offline profile parser. Neither
    # running process gets any user-supplied profile, address or credential.
    with (device_bundle_check._versioned_binary('clash', server_pin) as (server_dir, _, _),
          device_bundle_check._versioned_binary(kind, client_pin) as (client_dir, _, _),
          socket.socket() as listener, socket.socket() as sock):
        for stream in (listener, sock):
            stream.settimeout(_TIMEOUT)
            stream.bind((_HOST, 0))
        listener.listen(1)
        destination = listener.getsockname()[1]
        with vpn_core.reserve_ports() as ports:
            server_config = _mihomo(ports.control_port, ports.secret, destination)
            client_config = _client(kind, ports, destination)
        with (_run(server_dir, 'clash', ports.control_port, destination, server_config) as server,
              _run(client_dir, kind, ports.mixed_port, ports.control_port, client_config) as client):
            _exchange(client, server, ports, listener, sock)


def check(kind, client_pin, server_pin):
    try:
        _probe(kind, client_pin, server_pin)
    except VpnError as exc:
        return exc.code if exc.code.startswith('loopback_') else 'loopback_failed'
    except (TimeoutError, subprocess.TimeoutExpired):
        return 'loopback_timeout'
    except (OSError, ValueError, subprocess.SubprocessError, NotImplementedError):
        return 'loopback_unavailable'
    return 'passed'
