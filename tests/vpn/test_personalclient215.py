"""Private node CLI, two native mixed listeners and a TLS origin, all on loopback."""
import base64
from contextlib import ExitStack, contextmanager, redirect_stdout
import hashlib
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn import core as vpn_core, distribution as vpn_distribution
from proxy_workbench.vpn.clients import nodes as vpn_nodes
from proxy_workbench.vpn.wireguard import port_runtime as wireguard_port_runtime
from tests.proxies.own.test_ca_integration import service_cert
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.vpn.clients.test_nodes201 import _KEY, _LIST, _USER

_ARCHIVE = 'PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'
_SING = 'PROXY_WORKBENCH_TEST_SING_BOX'
_HOST = '127.0.0.1'
_KINDS = ('vless', 'vmess', 'trojan')


def native_available():
    return (sys.platform == 'darwin' or sys.platform == 'linux' and os.environ.get(
        'PWB_TEST_LINUX_CLIENTS') == '1') and all(os.environ.get(key) for key in
                                                  (_ARCHIVE, _SING, _SING + '_SHA256'))


def _linux_listeners(pid):
    """Match every listening TCP socket held by the local test child to its own fd."""
    root = Path('/proc') / str(pid)
    held = set()
    for descriptor in (root / 'fd').iterdir():
        try:
            held.add(os.readlink(descriptor))
        except FileNotFoundError:
            continue
    result = []
    for family in ('tcp', 'tcp6'):
        table = root / 'net' / family
        if family == 'tcp6' and not table.exists():
            continue
        with table.open(encoding='ascii') as stream:
            for row in map(str.split, stream):
                if len(row) >= 10 and row[3] == '0A' and f'socket:[{row[9]}]' in held:
                    result.append(row[1])
    return sorted(result)


class Profiles(unittest.TestCase):
    def test_restricted_client_profiles(self):
        for node in vpn_nodes.parse(_LIST):
            for client in ('mihomo', 'sing-box'):
                profile = vpn_nodes.client_profile(node, 'site.test', 18200, client, 'private-login')
                for secret in (_KEY, _USER, 'private-login'):
                    self.assertNotIn(secret, repr(profile))
                data = json.loads(profile.to_bytes())
                self.assertNotIn('direct', str(data).lower())
                if client == 'mihomo':
                    self.assertFalse(data['tun']['enable'] or data['allow-lan'])
                    self.assertEqual(data['rules'][-1], 'MATCH,REJECT')
                else:
                    inbound, = data['inbounds']
                    self.assertEqual(inbound['listen'], _HOST)
                    outbound, = data['outbounds']
                    self.assertEqual(outbound['tls'], dict(enabled=True, server_name='exit.invalid', insecure=False))
                    self.assertEqual(data['route']['rules'], [
                        dict(domain=['site.test'], port=443, network='tcp', action='route', outbound='Personal'),
                        dict(action='reject')])


class Origin(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_HEAD(self):
        self.server.requests.append((self.headers['Host'], self.headers.get('Proxy-Authorization')))
        self.send_response(self.server.status)
        self.end_headers()


def free_port():
    with socket.socket() as sock:
        sock.bind((_HOST, 0))
        return sock.getsockname()[1]


@unittest.skipUnless(native_available(), 'native macOS or isolated Linux with pinned clients required')
class NativeClients(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        data = self.home / 'data'
        vpn_distribution.install(data, archive=Path(os.environ[_ARCHIVE]))
        self.core, _, version = vpn_distribution.resolve_pinned(data)
        self.assertEqual(version, 'v1.19.36')
        self.sing = Path(os.environ[_SING])
        self.assertEqual(hashlib.sha256(self.sing.read_bytes()).hexdigest(), os.environ[_SING + '_SHA256'])
        self.assertIn(b'sing-box version 1.14.11', subprocess.check_output([self.sing, 'version'], timeout=5))
        ca = issue('Disposable node test CA')
        leaf = service_cert(ca)
        self.roots = self.home / 'ca.pem'
        self.roots.write_bytes(pem(ca))
        self.enterContext(patch.dict(os.environ, SSL_CERT_FILE=str(self.roots)))
        cert, key = self.home / 'leaf.pem', self.home / 'leaf.key'
        cert.write_bytes(pem(leaf))
        key.write_bytes(private_key(leaf))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        origin = self.origin = self.enterContext(ThreadingHTTPServer((_HOST, 0), Origin))
        origin.status, origin.requests = 204, []
        origin.socket = context.wrap_socket(origin.socket, server_side=True)
        thread = threading.Thread(target=origin.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(origin.shutdown)
        tls = dict(enabled=True, certificate_path=str(cert), key_path=str(key))
        # Even the disallowed domain and port reach the same HTTPS fixture if
        # a client forwards them, so the server cannot hide a routing error.
        self.peer = dict(inbounds=[], outbounds=[dict(type='direct', tag='fixture')],
                         route=dict(rules=[dict(domain=['site.test', 'proxy.test'], network='tcp', port=[443, 444],
                                                action='route', outbound='fixture', override_address=_HOST,
                                                override_port=origin.server_port), dict(action='reject')]))
        links = []
        for kind in _KINDS:
            port = free_port()
            user = dict(password=_USER) if kind == 'trojan' else dict(uuid=_KEY)
            self.peer['inbounds'].append(dict(type=kind, tag=kind, listen=_HOST, listen_port=port,
                                              tls=tls, users=[user]))
            if kind == 'vmess':
                vm = dict(v='2', add=_HOST, port=str(port), id=_KEY, net='tcp', tls='tls', sni='proxy.test')
                links.append('vmess://' + base64.b64encode(json.dumps(vm).encode()).decode())
            else:
                auth = _USER if kind == 'trojan' else _KEY
                links.append(f'{kind}://{auth}@{_HOST}:{port}?security=tls&sni=proxy.test')
        self.conf = conf = self.home / 'nodes.conf'
        conf.write_text('\n'.join(links))
        conf.chmod(0o600)
        self.args = ['node-port', '--data', str(data), '--conf', str(conf), '--target', 'site.test']
        # Only the test fixture may address loopback and trust this disposable CA.
        # Keep hostname verification, real core supervision and both exports intact.
        def loopback(address):
            self.assertEqual(address, _HOST)
            return address

        encode = vpn_core._encode

        def trust_fixture(doc):
            if 'proxies' in doc:
                # The misspelling is the actual YAML key in pinned Mihomo.
                doc['tls'] = {'custom-certifactes': [pem(ca).decode()]}
            elif 'outbounds' in doc and 'tls' in doc['outbounds'][0]:
                doc['outbounds'][0]['tls']['certificate'] = [pem(ca).decode()]
            return encode(doc)

        self.enterContext(patch.object(vpn_nodes, 'public_ipv4', loopback))
        self.enterContext(patch.object(vpn_core, '_encode', trust_fixture))

    def cli(self, flags, expected=0):
        with redirect_stdout(io.StringIO()) as out:
            code = __main__.main(self.args + flags)
        self.assertEqual(code, expected, out.getvalue())
        for secret in (_KEY, _USER, str(self.home), 'CERTIFICATE'):
            self.assertNotIn(secret, out.getvalue())
        return json.loads(out.getvalue())

    @contextmanager
    def launch(self, path, ports):
        work = Path(self.enterContext(tempfile.TemporaryDirectory(dir=self.home)))
        cmd = ([self.sing, 'run', '-c', path] if path.suffix == '.json'
               else [self.core, '-d', work, '-f', path])
        with subprocess.Popen(cmd, cwd=work, env={'HOME': str(work)}, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as proc:
            try:
                end = time.monotonic() + 8
                while time.monotonic() < end:
                    if proc.poll() is not None:
                        self.fail(proc.stderr.read(700))
                    if sys.platform == 'linux':
                        if _linux_listeners(proc.pid) == sorted(f'0100007F:{port:04X}' for port in ports):
                            break
                    elif len(ports) == 1:
                        if wireguard_port_runtime._owns(proc.pid, ports[0]):
                            break
                    else:
                        output = subprocess.run(['/usr/sbin/lsof', '-nP', '-a', '-p', str(proc.pid), '-iTCP',
                                                 '-sTCP:LISTEN', '-Fn'], capture_output=True, timeout=2).stdout
                        if {line for line in output.splitlines() if line.startswith(b'n')} == {
                                f'n{_HOST}:{port}'.encode() for port in ports}:
                            break
                    time.sleep(.02)
                else:
                    self.fail('core did not bind the required local sockets')
                yield proc
            finally:
                proc.terminate()
                proc.wait(5)

    def denied(self, port, password, host='site.test', destination=443):
        headers = {}
        if password:
            login = base64.b64encode(('workbench:' + password).encode()).decode()
            headers['Proxy-Authorization'] = 'Basic ' + login
        conn = HTTPConnection(_HOST, port, timeout=4)
        conn.set_tunnel(host, destination, headers=headers)
        try:
            with self.assertRaises((OSError, HTTPException)):
                conn.connect()
                conn.auto_open = False
                context = ssl.create_default_context(cafile=self.roots)
                conn.sock = context.wrap_socket(conn.sock, server_hostname='site.test')
                conn.request('HEAD', '/', headers={'Host': 'site.test', 'Connection': 'close'})
                conn.getresponse().close()
        finally:
            conn.close()

    def test_cli_export_exchange_refusal_and_node_loss(self):
        import httpx

        peer = self.home / 'peer.json'
        peer.write_text(json.dumps(self.peer))
        clients = self.enterContext(ExitStack())
        profiles = []
        with self.launch(peer, [item['listen_port'] for item in self.peer['inbounds']]):
            for index, kind in enumerate(_KINDS, 1):
                for client in ('mihomo', 'sing-box'):
                    port = free_port()
                    dest = self.home / (kind + client)
                    flags = ['--export-port', str(index), '--client', client, '--port', str(port), '--output', str(dest)]
                    before = len(self.origin.requests)
                    plan = self.cli(flags)
                    self.assertEqual(plan['rows'], [dict(row=index, protocol=kind)])
                    self.assertEqual((plan['client'], plan['port']), (client, port))
                    self.assertFalse(dest.exists())
                    approval = ['--confirm', plan['confirm'], '--confirm-owner', '--confirm-credentials']
                    if not profiles:
                        self.assertEqual(self.cli(flags + approval[:-1], 2)['code'], 'confirmation_required')
                        changed = [x if x != client else 'sing-box' for x in flags]
                        self.assertEqual(self.cli(changed + approval, 2)['code'], 'review_changed')
                        self.assertEqual(self.cli(flags + ['--tun', '1'], 2)['code'], 'invalid_client_selection')
                        self.origin.status = 429
                        self.assertEqual(self.cli(flags + approval, 1)['rows'][0]['http_status'], 429)
                        self.assertFalse(dest.exists())
                        self.origin.status = 204
                        before += 1
                        approval[1] = self.cli(flags)['confirm']
                    self.assertEqual(before, len(self.origin.requests))
                    answer = self.cli(flags + approval)
                    self.assertEqual(answer['state'], 'exported')
                    self.assertEqual(answer['rows'][0]['http_status'], 204)
                    self.assertEqual(len(self.origin.requests), before + 1)
                    path = dest / answer['filename']
                    self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                    doc = json.loads(path.read_bytes())
                    password = (doc['authentication'][0].split(':')[1] if client == 'mihomo'
                                else doc['inbounds'][0]['users'][0]['password'])
                    self.assertNotIn(password, str(answer))
                    proc = clients.enter_context(self.launch(path, [port]))
                    profiles.append((proc, port, password))
                    for protocol in ('http', 'socks5'):
                        proxy = httpx.Proxy(f'{protocol}://{_HOST}:{port}', auth=('workbench', password))
                        with httpx.Client(proxy=proxy, trust_env=False, timeout=4,
                                          verify=ssl.create_default_context(cafile=self.roots)) as c:
                            self.assertEqual(c.head('https://site.test/').status_code, 204)
                    self.denied(port, password, host='proxy.test')
                    self.denied(port, password, destination=444)
                    self.denied(port, password, host=_HOST, destination=self.origin.server_port)
                    self.denied(port, None)
                    self.assertEqual(len(self.origin.requests), before + 3)
            # An unrelated name for a real, otherwise trusted TLS peer must fail.
            self.conf.write_text(self.conf.read_text().replace('proxy.test', 'wrong.test'))
            flags = ['--export-port', '1', '--client', 'mihomo', '--port', str(free_port()),
                     '--output', str(self.home / 'wrong-name')]
            approval = ['--confirm', self.cli(flags)['confirm'], '--confirm-owner', '--confirm-credentials']
            self.assertEqual(self.cli(flags + approval, 1)['rows'][0]['result'], 'path_unconfirmed')
            self.assertFalse((self.home / 'wrong-name').exists())
        # Only the node has stopped. The same six client processes and HTTPS
        # origin remain live through these attempts.
        for proc, port, password in profiles:
            self.denied(port, password)
            self.assertIsNone(proc.poll())
        self.assertEqual(self.origin.requests, [('site.test', None)] * 19)
