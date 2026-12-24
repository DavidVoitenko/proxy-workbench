"""Synthetic TCP exchanges across two approved local executables."""
from __future__ import annotations

import json
import os
import secrets
import select
import signal
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from ipaddress import IPv4Address

from cryptography import x509
from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from . import bundle_check as device_bundle_check, bundle_linux as linux
from .. import core as vpn_core
from ..clients import devices as vpn_devices
from ..macos import app_routes as mac
from ..exits import Source, VpnError, parse_exit

_HOST = '127.0.0.1'
_TIMEOUT = 5


def _mihomo(inbound, password, destination, *, protocol='http', target='DIRECT'):
    return {
        ('socks-port' if protocol == 'socks5' else 'port'): inbound,
        'bind-address': _HOST, 'allow-lan': False,
        'authentication': ['workbench:' + password],
        'tun': {'enable': False}, 'dns': {'enable': False}, 'geo-auto-update': False,
        'find-process-mode': 'off', 'log-level': 'silent', 'mode': 'rule',
        'rules': ['NETWORK,UDP,REJECT', f'DST-PORT,{destination},{target}', 'MATCH,REJECT'],
    }


def _identity():
    """A fresh self-signed end certificate valid only for the loopback IP."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, _HOST)])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=1)).not_valid_after(now + timedelta(minutes=5))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(IPv4Address(_HOST))]), critical=False)
            .add_extension(x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(key, hashes.SHA256()))
    return cert, key


def _https(kind, server, client, password):
    cert, key = _identity()
    certificate = cert.public_bytes(serialization.Encoding.PEM).decode('ascii')
    # Use only the TLS listener. Never leave a second, plaintext port open.
    server['listeners'] = [{
        'name': 'workbench', 'type': 'http', 'listen': _HOST, 'port': server.pop('port'),
        'users': [{'username': 'workbench', 'password': password}],
        'certificate': certificate,
        'private-key': key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption()).decode('ascii'),
    }]
    if kind == 'clash':
        proxy = client['proxies'][0]
        if proxy.get('tls') is not True or proxy.get('skip-cert-verify') is not False:
            raise VpnError('loopback_failed')
        proxy['fingerprint'] = cert.fingerprint(hashes.SHA256()).hex()
    else:
        tls = client['outbounds'][1].get('tls')
        if (not isinstance(tls, dict) or tls.get('enabled') is not True
                or tls.get('insecure') is not False or tls.get('server_name') != _HOST):
            raise VpnError('loopback_failed')
        tls['certificate'] = certificate


def _client(kind, ports, destination, protocol, *, upstream_auth=True):
    # Exercise the actual selector and outbound renderer, with one synthetic
    # member so a successful default route cannot mask another protocol.
    login = f'workbench:{ports.secret}@' if upstream_auth else ''
    upstream = parse_exit(f'{protocol}://{login}{_HOST}:{ports.control_port}',
                          source=Source.OWNER_APPROVED)
    config = json.loads(vpn_devices.RENDERERS[kind]([upstream], include_credentials=True, confirm=True).to_bytes())
    if kind == 'clash':
        config.update(_mihomo(ports.mixed_port, ports.password, destination, target='Personal'))
    else:
        config['log'] = {'disabled': True}
        config['inbounds'] = [{'type': 'http', 'listen': _HOST, 'listen_port': ports.mixed_port,
                               'users': [{'username': 'workbench', 'password': ports.password}]}]
    return config


@contextmanager
def _run(work, kind, inbound, outbound, config, *, reservation, existing_network=False):
    directory = work.resolve()
    filename = 'config.json' if kind == 'sing-box' else 'config.yaml'
    with vpn_core._new_file(directory / filename) as stream:
        stream.write(vpn_core._encode(config).to_bytes())
    args = ['run', '-c', filename] if kind == 'sing-box' else ['-d', '.', '-f', filename]
    command = [directory / 'client', *args]
    if sys.platform == 'darwin':
        command = ['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(directory), '-p',
                   mac._SANDBOX.format(inbound=inbound, exit_port=outbound), *command]
    elif existing_network:
        command = [sys.executable, '-I', '-S', '-B', os.path.abspath(linux.__file__), '--running-client', *command]
    owns = linux._owns if sys.platform == 'linux' else mac._owns
    env = {key: str(directory) for key in ('HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'TMPDIR')}
    # Hold this listener's port while writing its config and, for the
    # client, throughout server startup. Still verify the actual owner.
    if reservation.getsockname() != (_HOST, inbound):
        raise VpnError('loopback_unavailable')
    reservation.close()
    with subprocess.Popen(command, env=env, cwd=directory, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          start_new_session=sys.platform == 'darwin', umask=0o077) as child:
        try:
            until = time.monotonic() + _TIMEOUT
            while not owns(child.pid, inbound):
                if child.poll() is not None:
                    raise VpnError('loopback_unavailable')
                if time.monotonic() >= until:
                    raise TimeoutError
                time.sleep(.04)
            if sys.platform == 'linux':
                linux.verify(child, directory / 'client')
            yield child
            if sys.platform == 'linux':
                linux.verify(child, directory / 'client')
        finally:
            if child.poll() is None:
                try:
                    if sys.platform == 'linux':
                        child.kill()
                    else:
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


def _mac_linked(client, server, port):
    """Match both owners of the established client-to-server socket."""
    result = subprocess.run(
        ['/usr/sbin/lsof', '-nP', '-a', '-p', str(client), f'-iTCP@{_HOST}:{port}', '-sTCP:ESTABLISHED', '-Fn'],
        env={'LC_ALL': 'C'}, stdin=subprocess.DEVNULL, capture_output=True, timeout=2)
    lines = result.stdout.splitlines()
    if (result.returncode or result.stderr or not result.stdout.endswith(b'\n')
            or len(lines) != 3 or lines[0] != f'p{client}'.encode()
            or not lines[1].startswith(b'f') or not lines[1][1:].isdigit()
            or not mac._connection_field(lines[2], port)):
        return False
    address, _, peer = lines[2].partition(b'->')
    if not address.startswith(f'n{_HOST}:'.encode()) or peer != f'{_HOST}:{port}'.encode():
        return False
    return mac._owns(server, port, int(address.split(b':')[1]), strict=True)


def _reached(tunnel, listener):
    """Whether the request came through to us. No: a program on the way closed the tunnel before."""
    ready, _, _ = select.select([listener, tunnel], [], [], _TIMEOUT)
    if not ready:
        raise TimeoutError
    if listener in ready:
        return True
    if tunnel.recv(1):
        raise VpnError('loopback_mismatch')
    return False


def _attempt(client, server_pid, ports, listener):
    destination = listener.getsockname()[1]
    with socket.socket() as sock:
        sock.settimeout(_TIMEOUT)
        sock.bind((_HOST, 0))
        if sys.platform == 'linux':
            linux.connect(client, sock, ports.mixed_port)
            owns = linux._owns
        else:
            mac._connect(client, sock, ports.mixed_port, mac._app(), os.getpid())
            owns = mac._owns
        with mac._tunnel(sock, ports, _HOST, destination) as tunnel:
            request = secrets.token_bytes(32)
            try:
                tunnel.sendall(request)
                if not _reached(tunnel, listener):
                    return False
            except ConnectionError:         # Closed at once. Each system has its own name for it.
                return False
            with listener.accept()[0] as origin:
                host, source = origin.getpeername()
                if host != _HOST or not owns(server_pid, source, destination):
                    raise VpnError('loopback_unverified_peer')
                linked = linux.linked if sys.platform == 'linux' else _mac_linked
                if not linked(client.pid, server_pid, ports.control_port):
                    raise VpnError('loopback_unverified_peer')
                _expect(origin, request)
                # A CONNECT success, reflected request or fixed reply cannot pass.
                response = secrets.token_bytes(32)
                origin.sendall(response)
                _expect(tunnel, response)
                if client.poll() is not None:
                    raise VpnError('loopback_unavailable')
    return True


def _exchange(client, server_pid, ports, listener):
    # Mihomo opens its ports a moment before it serves them. A CONNECT in between gets its 200 and is closed at once
    # (hub/executor/executor.go, ApplyConfig: updateListeners, later OnRunning), so ask again until the limit.
    until = time.monotonic() + _TIMEOUT
    while not _attempt(client, server_pid, ports, listener):
        if client.poll() is not None:
            raise VpnError('loopback_unavailable')
        if time.monotonic() >= until:
            raise TimeoutError
        time.sleep(.05)


def _probe(kind, client_pin, server, protocol, client_version):
    if protocol not in ('http', 'https', 'socks5'):
        raise VpnError('loopback_unsupported')
    if (sys.platform not in ('darwin', 'linux') or os.geteuid() == 0
            or client_pin is None or server is None or server.pin is None or client_version is None):
        raise VpnError('loopback_unavailable')
    # Fresh verified copies, separate from the offline profile parser. Neither
    # running process gets any user-supplied profile, address or credential.
    with (device_bundle_check._versioned_binary('clash', server.pin) as (server_dir, _, server_release),
          device_bundle_check._versioned_binary(kind, client_pin) as (client_dir, _, client_release)):
        # Only the releases that passed the installed-core and minClientVer
        # checks may start listeners, including on a later batch member.
        if (server_release != device_bundle_check.release(server.snapshot['serverVersion'])
                or client_release != device_bundle_check.release(client_version)):
            raise VpnError('loopback_version_mismatch')
        if sys.platform == 'linux':
            linux.probe(kind, protocol, server_dir, client_dir)
        else:
            _pair(kind, protocol, server_dir, client_dir)


def _pair(kind, protocol, server_dir, client_dir):
    with socket.socket() as listener, socket.socket() as mixed, socket.socket() as control:
        for stream in (listener, mixed, control):
            stream.settimeout(_TIMEOUT)
            stream.bind((_HOST, 0))
        listener.listen(1)
        destination = listener.getsockname()[1]
        ports = vpn_core.Bindings(mixed.getsockname()[1], control.getsockname()[1])
        server_config = _mihomo(ports.control_port, ports.secret, destination, protocol=protocol)
        client_config = _client(kind, ports, destination, protocol)
        if protocol == 'https':
            _https(kind, server_config, client_config, ports.secret)
        with (_run(server_dir, 'clash', ports.control_port, destination, server_config, reservation=control) as server,
              _run(client_dir, kind, ports.mixed_port, ports.control_port, client_config, reservation=mixed) as client):
            _exchange(client, server.pid, ports, listener)
            if server.poll() is not None:
                raise VpnError('loopback_unavailable')


def running_exchange(kind, pin, version, server, *, protocol='http'):
    """One TCP CONNECT through the verified mixed listener, with no server login."""
    if protocol not in ('http', 'socks5'):
        return 'running_exchange_unsupported'
    try:
        if sys.platform != 'linux' or socket.if_nameindex() != [(1, 'lo')]:
            raise VpnError('running_exchange_unsafe')
        linux._user()
        upstream = server.running.exchange_port
        with (device_bundle_check._versioned_binary(kind, pin) as (work, _, release),
              socket.socket() as listener, socket.socket() as mixed):
            if release != device_bundle_check.release(version):
                raise VpnError('plan_changed')
            listener.settimeout(_TIMEOUT)
            listener.bind((_HOST, 0))
            listener.listen(1)
            mixed.bind((_HOST, 0))
            ports = vpn_core.Bindings(mixed.getsockname()[1], upstream)
            config = _client(kind, ports, listener.getsockname()[1], protocol, upstream_auth=False)
            with _run(work, kind, ports.mixed_port, upstream, config,
                      reservation=mixed, existing_network=True) as client:
                server.recheck_running()
                _exchange(client, server.running.pid, ports, listener)
                server.recheck_running()
    except VpnError as exc:
        if exc.code in ('loopback_unverified_peer', 'loopback_mismatch', 'tunnel_failed', 'loopback_unavailable'):
            return 'running_exchange_failed'
        raise
    except (TimeoutError, subprocess.TimeoutExpired):
        return 'running_exchange_timeout'
    except (OSError, ValueError, subprocess.SubprocessError, NotImplementedError):
        return 'running_exchange_failed'
    return 'passed'


def check(kind, client_pin, server, protocol='http', *, client_version=None):
    try:
        _probe(kind, client_pin, server, protocol, client_version)
    except VpnError as exc:
        return exc.code if exc.code.startswith('loopback_') else 'loopback_failed'
    except (TimeoutError, subprocess.TimeoutExpired):
        return 'loopback_timeout'
    except (OSError, ValueError, subprocess.SubprocessError, NotImplementedError, UnsupportedAlgorithm):
        return 'loopback_unavailable'
    return 'passed'
