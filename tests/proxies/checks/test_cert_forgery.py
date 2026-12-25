"""Loopback tests for TLS certificate-forgery detection on desktop checks."""
from __future__ import annotations

import asyncio
from contextlib import closing, redirect_stderr, redirect_stdout
import datetime
import io
import json
from pathlib import Path
import sqlite3
import ssl
import struct
import tempfile
import threading
import time
import unittest
from socketserver import StreamRequestHandler, ThreadingTCPServer
from types import SimpleNamespace
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from proxy_workbench import __main__
from proxy_workbench.base import diagnostics, file_vault
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool, probe_transport
from proxy_workbench.proxies.own import check as personal_check, desk as personal
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.support.offline_guard import offline_network
from tests.support.workbench_support import add_candidate
from tests.support import web_support as ws


TARGET_HOST = 'target.test'
EXTRA_HOSTS = set(probe_transport.CERT_FORGERY_HOSTS)


def _make_leaf(ca_cert, ca_key, cn, *, days_before=-1, days_after=1):
    key = rsa.generate_private_key(65537, 2048)
    now = datetime.datetime.now(datetime.timezone.utc)
    sub = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])
    cert = (
        x509.CertificateBuilder()
        .subject_name(sub)
        .issuer_name(ca_cert.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now + datetime.timedelta(days=days_before))
        .not_valid_after(now + datetime.timedelta(days=days_after))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(cn)]), critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
        .sign(ca_key, hashes.SHA256())
    )
    return cert, key


def _server_tls(folder: Path, name: str, cert, key) -> ssl.SSLContext:
    path = folder / f'{name}.pem'
    path.write_bytes(
        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        + cert.public_bytes(serialization.Encoding.PEM)
    )
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(path)
    return ctx


def _serve_target_http(secure_conn):
    try:
        head = b''
        while b'\r\n\r\n' not in head and len(head) < 8192:
            chunk = secure_conn.recv(4096)
            if not chunk:
                return
            head += chunk
        body = b'ok'
        secure_conn.sendall(
            b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\n' + body
        )
    except OSError:
        pass


def _handle_destination(conn, server, host):
    with server.lock:
        if host == TARGET_HOST:
            ctx = server.target_tls
            is_target = True
        else:
            count = server.extra_hits.get(host, 0)
            server.extra_hits[host] = count + 1
            mode = server.extra_mode
            is_target = False
            if mode == 'silent':
                return
            if mode == 'self_signed':
                ctx = server.self_signed_tls
            elif mode == 'wrong_name':
                ctx = server.wrong_name_tls
            elif mode == 'expired':
                ctx = server.expired_tls[host]
            elif mode == 'forge_once_then_honest':
                ctx = server.self_signed_tls if count == 0 else server.honest_tls[host]
            else:
                ctx = server.honest_tls[host]
    try:
        with ctx.wrap_socket(conn, server_side=True) as secure:
            if is_target:
                _serve_target_http(secure)
            else:
                # Extra probes must perform TLS handshake only and never send an HTTP request.
                secure.settimeout(0.3)
                try:
                    data = secure.recv(1024)
                except OSError:
                    data = b''
                if data:
                    with server.lock:
                        server.extra_bytes.append((host, data))
    except OSError:
        pass


class _ConnectProxyHandler(StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(5)
        try:
            line = self.rfile.readline(4096)
            if not line.startswith(b'CONNECT '):
                return
            headers = []
            while True:
                h = self.rfile.readline(4096)
                if not h or h in (b'\r\n', b'\n'):
                    break
                headers.append(h)
            target = line.split(b' ', 2)[1].decode('ascii')
            host, _, _ = target.rpartition(':')
            if self.server.require_auth and not any(h.lower().startswith(b'proxy-authorization:') for h in headers):
                self.wfile.write(b'HTTP/1.1 407 Auth Required\r\nContent-Length: 0\r\n\r\n')
                self.wfile.flush()
                return
            if self.server.extra_mode == 'silent' and host in EXTRA_HOSTS:
                with self.server.lock:
                    self.server.extra_hits[host] = self.server.extra_hits.get(host, 0) + 1
                self.wfile.write(b'HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n')
                self.wfile.flush()
                return
            self.wfile.write(b'HTTP/1.1 200 Connection Established\r\n\r\n')
            self.wfile.flush()
            _handle_destination(self.connection, self.server, host)
        except OSError:
            pass


class _Socks5ProxyHandler(StreamRequestHandler):
    def _exact(self, n):
        buf = b''
        while len(buf) < n:
            chunk = self.rfile.read(n - len(buf))
            if not chunk:
                return None
            buf += chunk
        return buf

    def handle(self):
        self.connection.settimeout(5)
        try:
            head = self._exact(2)
            if not head or head[0] != 5:
                return
            methods = self._exact(head[1])
            if methods is None:
                return
            if self.server.require_auth:
                if 2 not in methods:
                    self.wfile.write(b'\x05\xff')
                    self.wfile.flush()
                    return
                self.wfile.write(b'\x05\x02')
                self.wfile.flush()
                auth_head = self._exact(2)
                if not auth_head or auth_head[0] != 1:
                    return
                user = self._exact(auth_head[1])
                plen = self._exact(1)
                if user is None or plen is None:
                    return
                pw = self._exact(plen[0])
                if pw is None:
                    return
                self.wfile.write(b'\x01\x00')
                self.wfile.flush()
            else:
                self.wfile.write(b'\x05\x00')
                self.wfile.flush()
            req = self._exact(4)
            if not req or req[0] != 5 or req[1] != 1:
                return
            atyp = req[3]
            if atyp == 3:
                dlen = self._exact(1)
                if not dlen:
                    return
                host_bytes = self._exact(dlen[0])
                if not host_bytes:
                    return
                host = host_bytes.decode('ascii')
            elif atyp == 1:
                raw = self._exact(4)
                if not raw:
                    return
                host = '.'.join(str(b) for b in raw)
            else:
                return
            port_bytes = self._exact(2)
            if not port_bytes:
                return
            _ = struct.unpack('>H', port_bytes)[0]
            if self.server.extra_mode == 'silent' and host in EXTRA_HOSTS:
                with self.server.lock:
                    self.server.extra_hits[host] = self.server.extra_hits.get(host, 0) + 1
                self.wfile.write(b'\x05\x04\x00\x01' + b'\x00' * 6)
                self.wfile.flush()
                return
            self.wfile.write(b'\x05\x00\x00\x01' + b'\x00' * 6)
            self.wfile.flush()
            _handle_destination(self.connection, self.server, host)
        except OSError:
            pass


class CertForgeryTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        ca_cert, ca_key = issue('Loopback Test Root CA')
        stranger_cert, stranger_key = issue('Stranger Forging CA')
        self.trust = ssl.create_default_context(cadata=pem((ca_cert, ca_key)).decode())
        self.enterContext(patch.object(proxytool, 'TLS', self.trust))

        target_cert, target_key = _make_leaf(ca_cert, ca_key, TARGET_HOST)
        self.target_tls = _server_tls(self.home, 'target', target_cert, target_key)
        wrong_cert, wrong_key = _make_leaf(ca_cert, ca_key, 'wrong-site.example')
        self.wrong_name_tls = _server_tls(self.home, 'wrong', wrong_cert, wrong_key)
        self.self_signed_tls = _server_tls(self.home, 'stranger', stranger_cert, stranger_key)
        self.honest_tls = {}
        self.expired_tls = {}
        for idx, host in enumerate(probe_transport.CERT_FORGERY_HOSTS):
            cert, key = _make_leaf(ca_cert, ca_key, host)
            self.honest_tls[host] = _server_tls(self.home, f'honest-{idx}', cert, key)
            ecert, ekey = _make_leaf(ca_cert, ca_key, host, days_before=-10, days_after=-1)
            self.expired_tls[host] = _server_tls(self.home, f'expired-{idx}', ecert, ekey)

    def start_proxy(self, scheme='http', mode='honest', *, require_auth=False):
        handler = _Socks5ProxyHandler if scheme == 'socks5' else _ConnectProxyHandler
        server = ThreadingTCPServer(('127.0.0.1', 0), handler)
        server.allow_reuse_address = True
        server.lock = threading.Lock()
        server.target_tls = self.target_tls
        server.honest_tls = self.honest_tls
        server.expired_tls = self.expired_tls
        server.wrong_name_tls = self.wrong_name_tls
        server.self_signed_tls = self.self_signed_tls
        server.extra_mode = mode
        server.require_auth = require_auth
        server.extra_hits = {}
        server.extra_bytes = []
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)
        return server, f'{scheme}://127.0.0.1:{server.server_address[1]}'

    def _config(self, **extra):
        args = SimpleNamespace(attempts=1, timeout=4, connect_timeout=3, max_bytes=65536)
        cfg = proxytool.validate_targets([dict(url=f'https://{TARGET_HOST}/')], args)
        cfg.update(extra)
        return cfg

    def test_diagnostics_messages(self):
        ru = diagnostics.help_for('TLS_CERT_FORGED', lang='ru')
        en = diagnostics.help_for('TLS_CERT_FORGED', lang='en')
        self.assertEqual((ru.stage, en.stage), ('tls', 'tls'))
        self.assertEqual(ru.title, 'Подменяет сайты: показывает поддельный сертификат')
        self.assertEqual(en.title, 'Forges websites: shows a false certificate')

    def test_forging_http_and_socks5_proxies_are_dropped(self):
        for scheme in ('http', 'socks5'):
            for mode in ('self_signed', 'wrong_name'):
                with self.subTest(scheme=scheme, mode=mode):
                    server, proxy = self.start_proxy(scheme, mode)
                    row = asyncio.run(proxytool.check_proxy(proxy, self._config(), proxytool.Rate(0)))
                    self.assertFalse(row['is_working'])
                    self.assertEqual(row['error'], 'TLS_CERT_FORGED')
                    self.assertEqual(row['error_code'], 'TLS_CERT_FORGED')
                    self.assertEqual(row['error_stage'], 'tls')
                    self.assertFalse(proxytool.result_allowed(row, 1.0))
                    self.assertEqual(len(server.extra_hits), 2)
                    self.assertTrue(any(count == 2 for count in server.extra_hits.values()))
                    self.assertTrue(all(1 <= count <= 2 for count in server.extra_hits.values()))
                    self.assertEqual(server.extra_bytes, [])

    def test_honest_silent_expired_and_single_forge_are_listed(self):
        for scheme in ('http', 'socks5'):
            for mode in ('honest', 'silent', 'expired', 'forge_once_then_honest'):
                with self.subTest(scheme=scheme, mode=mode):
                    server, proxy = self.start_proxy(scheme, mode)
                    row = asyncio.run(proxytool.check_proxy(proxy, self._config(), proxytool.Rate(0)))
                    self.assertTrue(row['is_working'], row)
                    self.assertIsNone(row.get('error'))
                    self.assertTrue(proxytool.result_allowed(row, 1.0))
                    self.assertEqual(len(server.extra_hits), 2)
                    self.assertEqual(server.extra_bytes, [])

    def test_switch_off_skips_extra_sites(self):
        server, proxy = self.start_proxy('http', 'self_signed')
        row = asyncio.run(proxytool.check_proxy(proxy, self._config(check_certificates=False), proxytool.Rate(0)))
        self.assertTrue(row['is_working'])
        self.assertEqual(server.extra_hits, {})

        server2, proxy2 = self.start_proxy('http', 'self_signed')
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = __main__.main([
                'test', proxy2, '--allow-private-endpoints', '--no-check-certificates',
                '--url', f'https://{TARGET_HOST}/', '--attempts', '1', '--rate', '0',
                '--timeout', '4', '--connect-timeout', '3', '--data', str(self.home / 'cli-off'), '--json',
            ])
        report = json.loads(out.getvalue())
        self.assertEqual(code, 0)
        self.assertTrue(report['items'][0]['ok'])
        self.assertNotIn('warnings', report['items'][0])
        self.assertEqual(server2.extra_hits, {})

    def test_direct_test_warns_and_keeps_own_proxy(self):
        for scheme in ('http', 'socks5'):
            with self.subTest(scheme=scheme):
                server, proxy = self.start_proxy(scheme, 'self_signed')
                out = io.StringIO()
                with redirect_stdout(out), redirect_stderr(io.StringIO()):
                    code = __main__.main([
                        'test', proxy, '--allow-private-endpoints',
                        '--url', f'https://{TARGET_HOST}/', '--attempts', '1', '--rate', '0',
                        '--timeout', '4', '--connect-timeout', '3', '--data', str(self.home / f'cli-{scheme}'),
                        '--json',
                    ])
                report = json.loads(out.getvalue())
                self.assertEqual(code, 0)
                item = report['items'][0]
                self.assertTrue(item['ok'])
                self.assertEqual(item['warnings'], ['TLS_CERT_FORGED'])
                self.assertEqual(server.extra_bytes, [])

    def test_scan_and_results_page_drop_forging_public_proxy(self):
        bad_srv, bad_proxy = self.start_proxy('http', 'self_signed')
        good_srv, good_proxy = self.start_proxy('socks5', 'honest')
        data = self.home / 'scan-data'
        data.mkdir()
        conn = proxytool.open_db(data / db.DB_FILENAME)
        add_candidate(conn, bad_proxy)
        add_candidate(conn, good_proxy)
        conn.commit()
        cfg = self._config()
        profile_id = asyncio.run(proxytool.scan(
            conn, cfg, workers=2, rate=0, progress=False, min_success=1.0,
        ))
        proxytool.export(conn, profile_id, data / 'exports', min_success=1.0,
                         collection_id='public-base', active_profile_path=data / 'last-profile.txt')
        conn.close()
        self.assertEqual(len(bad_srv.extra_hits), 2)
        self.assertEqual(len(good_srv.extra_hits), 2)

        fixture = ws.ServerFixture(data)
        self.addCleanup(fixture.close)
        fresh = fixture.client.get('/api/results', params=dict(view='fresh')).json()
        failed = fixture.client.get('/api/results', params=dict(view='failed')).json()
        self.assertEqual([r['proxy'] for r in fresh['rows']], [good_proxy], (fresh, failed))
        self.assertEqual([(r['proxy'], r['error']) for r in failed['rows']], [(bad_proxy, 'TLS_CERT_FORGED')], failed)

    def test_policies_forbid_extra_certificate_checks(self):
        # 1. max_requests budget
        server, proxy = self.start_proxy('http', 'self_signed')
        with closing(sqlite3.connect(':memory:')) as conn:
            ctx = db._MigrationContext(now=time.time(), app_version='test', backup=None)
            for m in db.MIGRATIONS:
                m.apply(conn, ctx)
            add_candidate(conn, proxy)
            conn.commit()
            asyncio.run(proxytool.scan(conn, self._config(), workers=1, rate=0, progress=False, max_requests=2))
        self.assertEqual(server.extra_hits, {})

        # 2. non-public collection
        server2, proxy2 = self.start_proxy('http', 'self_signed')
        with closing(sqlite3.connect(':memory:')) as conn:
            ctx = db._MigrationContext(now=time.time(), app_version='test', backup=None)
            for m in db.MIGRATIONS:
                m.apply(conn, ctx)
            conn.execute('INSERT INTO collections(id, name, kind, created_at) VALUES (?, ?, ?, ?)',
                         ('private-col', 'Private', 'manual', time.time()))
            add_candidate(conn, proxy2, collection_id='private-col')
            conn.commit()
            asyncio.run(proxytool.scan(
                conn, self._config(), workers=1, rate=0, progress=False, collection_id='private-col',
            ))
        self.assertEqual(server2.extra_hits, {})

        # 3. site_guard (MCP robots consent policy)
        server3, proxy3 = self.start_proxy('http', 'self_signed')
        rate = proxytool.Rate(0)
        rate.site_guard = SimpleNamespace(before_request=lambda r: None, stop=lambda r, site=False: None)
        row = asyncio.run(proxytool.check_proxy(proxy3, self._config(), rate))
        self.assertTrue(row['is_working'])
        self.assertEqual(server3.extra_hits, {})

        # 4. --no-sources forbids in CLI test
        server4, proxy4 = self.start_proxy('http', 'self_signed')
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = __main__.main([
                'test', proxy4, '--allow-private-endpoints', '--no-sources',
                '--url', f'https://{TARGET_HOST}/', '--attempts', '1', '--rate', '0',
                '--data', str(self.home / 'cli-nosrc'), '--json',
            ])
        self.assertEqual(code, 0)
        self.assertEqual(server4.extra_hits, {})

    @unittest.skipUnless(file_vault.supported(), 'encrypted file support required')
    def test_personal_desk_warns_and_keeps_own_proxy(self):
        server, _ = self.start_proxy('http', 'self_signed', require_auth=True)
        data = self.home / 'personal'
        data.mkdir()
        desk = personal.PersonalDesk(data, system_vault_factory=lambda: None)
        self.addCleanup(desk.close)
        desk.handle('vault-create', {'password': 'test-vault-password-1234', 'confirm': True})
        uri = f'http://user:pass@proxy.test:{server.server_address[1]}'
        ticket = desk.handle('preview', {'text': uri})['ticket']
        item, = desk.handle('import', {'ticket': ticket, 'storage': 'file', 'provider': 'Own'})['items']
        with patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'):
            desk.handle('check', {'ids': [item['id']], 'target': f'https://{TARGET_HOST}/'})
            desk.worker.join(10)
        self.assertFalse(desk.running)
        updated, = desk._items(access_ids=(item['id'],))
        self.assertEqual(updated['status'], 'passed')
        self.assertEqual(updated['history']['cert_warning'], 'TLS_CERT_FORGED')
        self.assertEqual(updated['history']['sites'][0]['cert_warning'], 'TLS_CERT_FORGED')
        self.assertEqual(len(server.extra_hits), 2)
        self.assertEqual(server.extra_bytes, [])
