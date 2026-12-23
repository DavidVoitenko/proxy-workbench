"""Offline macOS capability check. Only pinned Mihomo and disposable loopback fixtures."""
from __future__ import annotations

import base64
from contextlib import ExitStack, contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler
import json
import os
from pathlib import Path
import secrets
import select
import socket
import ssl
import subprocess
import sys
import tempfile
from threading import Thread

from . import app_routes as vpn_app_routes
from .. import core as vpn_core, distribution as vpn_distribution
from ..macos import app_routes as mac
from proxy_workbench.base.local_network import LocalHTTPServer
from ..exits import Source, VpnError, parse_exit


HOST = mac._HOST
_PAIRS = (('curl', 'nc'), ('nc', 'curl'))


def _auth(user, password):
    return 'Basic ' + base64.b64encode(f'{user}:{password}'.encode()).decode('ascii')


def _stop(child):
    if child.poll() is None:
        child.kill()
        child.wait(timeout=2)


def _native_runtime(raw, ports):
    runtime = json.loads(raw)
    runtime.update({'port': ports.mixed_port, 'bind-address': HOST, 'log-level': 'debug',
                    'authentication': ['workbench:' + ports.password], 'tun': {'enable': False},
                    'dns': {'enable': False}, 'geo-auto-update': False})
    return runtime


def _native_request(directory, core, ports, target, app):
    # Connect directly. A Python relay would turn *both* requests into
    # connections owned by Python. Send the one-use credential via stdin.
    port = ports.mixed_port
    mac._wait_listener(core, port)
    with socket.socket() as reserve:
        reserve.bind((HOST, 0))
        source = reserve.getsockname()[1]
    auth = _auth('workbench', ports.password)
    if app == 'curl':
        args = ['/usr/bin/curl', '--disable', '--silent', '--include', '--http1.1', '--max-time', '7',
                '--interface', HOST, '--local-port', str(source), '--header', 'Connection: close',
                '--header', 'Proxy-Connection:',
                '--proxy', f'http://{HOST}:{port}', '--config', '-', f'http://{target}/fixture']
        data = f'proxy-header = "Proxy-Authorization: {auth}"\n'.encode()
    else:
        args = ['/usr/bin/nc', '-n', '-w', '7', '-s', HOST, '-p', str(source), HOST, str(port)]
        data = (f'GET http://{target}/fixture HTTP/1.1\r\nHost: {target}\r\nConnection: close\r\n'
                f'Proxy-Authorization: {auth}\r\n\r\n').encode()
    sandbox = mac._CLIENT_SANDBOX.format(port=port)
    sandbox += f'(allow network-bind (local ip "localhost:{source}"))\n'
    command = ['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(directory), '-p', sandbox, *args]
    with ExitStack() as stack:
        child = subprocess.Popen(command, cwd=directory, env={'HOME': str(directory), 'TMPDIR': str(directory)},
                                 umask=0o077, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        stack.callback(child.stdin.close)
        stack.callback(child.stdout.close)
        stack.callback(_stop, child)
        child.stdin.write(data)
        child.stdin.flush()
        # curl needs EOF on its config. nc needs stdin open until the reply.
        if app == 'curl':
            child.stdin.close()
        if child.wait(timeout=9):
            raise VpnError('client_failed')
        payload = child.stdout.read(4097)
        if len(payload) > 4096:
            raise VpnError('unexpected_core_response')
        return source, payload


def _check_decisions(log, target, owner, server, allowed, blocked, requests):
    verdicts = [line for line in log.splitlines() if b'[TCP]' in line]
    if len(verdicts) != 2 or set(requests) != {allowed, blocked}:
        raise VpnError('native_check_failed')
    results = {}
    for app, line in zip((allowed, blocked), verdicts, strict=True):
        source, payload = requests[app]
        prefix = f'[TCP] {HOST}:{source}'
        via = 'exit-' + owner.id if app == allowed else 'REJECT'
        match = f'{prefix}({app}) --> {target} match ProcessName({app}) using {via}"'
        reject = f'{prefix} --> {target} match Match using REJECT"'
        if line.endswith(match.encode()):
            if app == allowed:
                if (not payload.startswith(b'HTTP/1.1 200 ') or payload.partition(b'\r\n\r\n')[2] != server.marker
                        or server.seen != 1):
                    raise VpnError('native_delivery_failed')
                results[app] = dict(rule='PROCESS-NAME', status=200)
                continue
            rule = 'PROCESS-NAME'
        elif line.endswith(reject.encode()):
            rule = 'MATCH'
        else:
            raise VpnError('native_rule_mismatch')
        if not payload.startswith(b'HTTP/1.1 502 ') or server.marker in payload:
            raise VpnError('native_rejection_failed')
        if app == allowed and (server.seen or server.tunnel):
            raise VpnError('unexpected_fixture_traffic')
        results[app] = dict(rule=rule, status=502)
    errors = log.count(b'[Process] find process error')
    missing = log.count(b'[Process] find process error for 127.0.0.1: process not found"')
    if errors != missing or missing != sum(row['rule'] == 'MATCH' for row in results.values()):
        raise VpnError('native_lookup_inconsistent')
    return dict(allowed=allowed, blocked=blocked, results=results, missing=missing, exit_requests=server.seen,
                direct_requests=0)


class _Reply(BaseHTTPRequestHandler):
    """Terminate CONNECT locally. Never open a socket on behalf of a client."""
    timeout = 5
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def send_error(self, *args, **kwargs):
        self.server.invalid = True
        self.close_connection = True

    def do_CONNECT(self):
        server = self.server
        if (self.path != server.target or server.tunnel
                or self.headers.get_all('Proxy-Authorization') != [server.auth]):
            return self.send_error(403)
        server.tunnel = True
        self.send_response_only(200)
        self.end_headers()
        if server.tls is not None:
            self.close_connection = True
            with server.tls.wrap_socket(self.connection, server_side=True) as secure:
                _Reply(secure, self.client_address, server)

    def do_GET(self):
        server = self.server
        if (server.tls is not None and not isinstance(self.connection, ssl.SSLSocket)
                or self.path != ('/fixture' if server.tunnel else f'http://{server.target}/fixture')
                or self.headers.get_all('Proxy-Authorization') != (None if server.tunnel else [server.auth])
                or self.headers.get_all('Host') != [server.target] or 'Authorization' in self.headers
                or server.seen):
            return self.send_error(403)
        server.seen += 1
        self.send_response_only(200)
        self.send_header('Content-Length', str(len(server.marker)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(server.marker)


class _Exit(LocalHTTPServer):
    # A stalled local peer cannot delay shutdown or start more workers.
    allow_reuse_address = False
    allow_reuse_port = False
    invalid = tunnel = False
    connections = seen = 0

    def verify_request(self, request, client_address):
        self.connections += 1
        return self.connections == 1

    def handle_error(self, request, client_address):
        self.invalid = True


@contextmanager
def _fixture(tls=None):
    with socket.socket() as trap, _Exit((HOST, 0), _Reply) as server:
        trap.bind((HOST, 0))
        trap.listen(1)
        port = trap.getsockname()[1]
        server.target = f'{HOST}:{port}'
        server.tls = tls
        server.marker = secrets.token_bytes(32)
        secret = secrets.token_hex(24)
        server.auth = _auth('fixture', secret)
        owner = parse_exit(f'http://fixture:{secret}@{HOST}:{server.server_address[1]}',
                           source=Source.OWNER_APPROVED)
        worker = Thread(target=server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        try:
            yield server, owner, port
        finally:
            server.shutdown()
            worker.join()
        # Even a connection without an HTTP request is unexpected.
        if (select.select([trap, server.socket], [], [], 0)[0] or server.invalid
                or server.connections != server.seen or server.seen > 1):
            raise VpnError('unexpected_fixture_traffic')


def _native(data, allowed, blocked):
    with (tempfile.TemporaryDirectory(prefix='pwb-native-') as name, _fixture() as (server, owner, _),
          tempfile.TemporaryFile(dir=name) as log):
        directory = Path(name).resolve()
        raw = vpn_app_routes.render([owner], [allowed], blocked_apps=[blocked],
                                    include_credentials=True, confirm=True).to_bytes()
        binary, _, _ = vpn_distribution.resolve_pinned(data)
        with vpn_core.reserve_ports() as ports:
            config = _native_runtime(raw, ports)
        with mac._sandboxed_core(binary, directory, config, log) as core:
            requests = {app: _native_request(directory, core, ports, server.target, app)
                        for app in (allowed, blocked)}
            if core.poll() is not None:
                raise VpnError('core_exited')
        log.seek(0)
        records = log.read(65537)
        if len(records) > 65536:
            raise VpnError('native_check_failed')
        return _check_decisions(records, server.target, owner, server, allowed, blocked, requests)


def _identity(directory):
    from cryptography.hazmat.primitives import serialization
    from ..devices.bundle_loopback import _identity as loopback_identity

    cert, key = loopback_identity()
    ca, chain = directory / 'cert.pem', directory / 'server.pem'
    pem = cert.public_bytes(serialization.Encoding.PEM)
    with vpn_core._new_file(ca) as stream:
        stream.write(pem)
    with vpn_core._new_file(chain) as stream:
        stream.write(pem)
        stream.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(chain)
    return context, ca


def _launcher(data, allowed, other):
    with tempfile.TemporaryDirectory(prefix='pwb-https-') as name:
        directory = Path(name).resolve()
        tls, ca = _identity(directory)
        with _fixture(tls) as (server, owner, port):
            # Exercise both explicit and default refusal in the real launcher.
            blocked = [other] if allowed == 'curl' else []
            raw = vpn_app_routes.render([owner], [allowed], blocked_apps=blocked).to_bytes()
            profile = directory / 'workbench-apps.yaml'
            with vpn_core._new_file(profile) as stream:
                stream.write(raw)

            def request(app):
                return mac.run_export(data, owner, profile, app, HOST, port, '/fixture',
                                      sha256=hashlib.sha256(raw).hexdigest(), ca_file=ca, confirm_credentials=True)

            try:
                request(other)
            except VpnError as exc:
                if exc.code != 'app_blocked':
                    raise
            else:
                raise VpnError('unexpected_client_access')
            if server.connections:
                raise VpnError('unexpected_fixture_traffic')
            if request(allowed) != (200, server.marker) or not server.tunnel or server.seen != 1:
                raise VpnError('macos_delivery_failed')
            return dict(allowed=allowed, results={allowed: 200, other: 'app_blocked'},
                        exit_requests=server.seen, direct_requests=0)


def check_macos(data):
    """Prove each recommendation separately. A verified launcher cannot pass PROCESS-NAME."""
    if sys.platform != 'darwin' or os.geteuid() == 0:
        raise VpnError('macos_user_required')
    if not Path('/usr/bin/sandbox-exec').exists():
        raise VpnError('sandbox_unavailable')
    pinned = vpn_distribution.resolve_pinned(data)
    try:
        native = [_native(data, *pair) for pair in _PAIRS]
        supported = not any(row['missing'] for row in native)
        report = dict(ok=supported, version=pinned[2], native=dict(supported=supported, checks=native))
        if not supported:
            report['code'] = 'macos_process_not_found'
        launcher = [_launcher(data, *pair) for pair in _PAIRS]
        if vpn_distribution.resolve_pinned(data) != pinned:
            raise VpnError('changed_file')
        report['run_mac'] = dict(supported=True, checks=launcher)
        report['recommended'] = 'PROCESS-NAME' if supported else 'run-mac'
        return report
    except VpnError:
        raise
    except (OSError, ValueError, subprocess.SubprocessError):
        raise VpnError('macos_probe_failed') from None
