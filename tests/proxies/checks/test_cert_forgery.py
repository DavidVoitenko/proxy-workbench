"""Loopback tests for TLS certificate-forgery detection on desktop checks."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, closing, redirect_stderr, redirect_stdout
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


def _server_tls(folder: Path, name: str, cert, key, *, seclevel0=False) -> ssl.SSLContext:
    path = folder / f'{name}.pem'
    path.write_bytes(
        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        + cert.public_bytes(serialization.Encoding.PEM)
    )
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    if seclevel0:
        ctx.set_ciphers('DEFAULT:@SECLEVEL=0')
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
            if mode == 'hang':
                server.stop_event.wait(2.5)
                return
            if mode == 'silent':
                return
            if mode == 'self_signed':
                ctx = server.self_signed_tls
            elif mode == 'weak_key':
                ctx = server.weak_key_tls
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
                if server.target_routes is not None:
                    _serve_routed_http(secure, server.target_routes, target_delay=server.target_delay)
                else:
                    if server.target_delay:
                        time.sleep(server.target_delay)
                    _serve_target_http(secure)
            elif server.ignore_close_notify:
                secure.settimeout(3.0)
                try:
                    data = secure.recv(1024)
                    if data == b'':
                        server.peer_closed_at = time.monotonic()
                except OSError:
                    server.peer_closed_at = time.monotonic()
                finally:
                    server.close_event.set()
            else:
                # Extra probes must perform TLS handshake only and never send an HTTP request.
                secure.settimeout(0.05)
                try:
                    data = secure.recv(1024)
                except OSError:
                    data = b''
                if data:
                    with server.lock:
                        server.extra_bytes.append((host, data))
    except OSError:
        # Windows drops what has arrived when the peer closes at once, so the handshake itself can end here.
        if server.ignore_close_notify and not is_target:
            server.peer_closed_at = time.monotonic()
            server.close_event.set()


def _serve_routed_http(secure_conn, routes, *, target_delay=0.0):
    try:
        head = b''
        while b'\r\n\r\n' not in head and len(head) < 8192:
            chunk = secure_conn.recv(4096)
            if not chunk:
                return
            head += chunk
        first = head.split(b'\r\n', 1)[0].decode('ascii', 'ignore')
        path = first.split(' ', 2)[1] if len(first.split(' ', 2)) >= 2 else '/'
        if target_delay and path == '/':
            time.sleep(target_delay)
        body = routes.get(path, b'ok')
        secure_conn.sendall(
            f'HTTP/1.1 200 OK\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n'.encode('ascii') + body
        )
    except OSError:
        pass


def _serve_plain_http(conn):
    try:
        head = b''
        while b'\r\n\r\n' not in head and len(head) < 8192:
            chunk = conn.recv(4096)
            if not chunk:
                return
            head += chunk
        conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok')
    except OSError:
        pass


class _ConnectProxyHandler(StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(5)
        try:
            line = self.rfile.readline(4096)
            if line.startswith(b'GET '):
                while True:
                    h = self.rfile.readline(4096)
                    if not h or h in (b'\r\n', b'\n'):
                        break
                self.wfile.write(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok')
                self.wfile.flush()
                return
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
            is_witness = host in EXTRA_HOSTS
            if is_witness:
                with self.server.lock:
                    self.server.inflight_witness += 1
                    self.server.max_inflight_witness = max(self.server.max_inflight_witness,
                                                           self.server.inflight_witness)
                    self.server.conn_times.append(time.monotonic())
            try:
                if self.server.connect_delay:
                    time.sleep(self.server.connect_delay)
                if self.server.extra_mode == 'silent' and is_witness:
                    with self.server.lock:
                        self.server.extra_hits[host] = self.server.extra_hits.get(host, 0) + 1
                    self.wfile.write(b'HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n')
                    self.wfile.flush()
                    return
                if self.server.extra_mode == 'hang' and is_witness:
                    with self.server.lock:
                        self.server.extra_hits[host] = self.server.extra_hits.get(host, 0) + 1
                    self.server.stop_event.wait(3.5)
                    return
                self.wfile.write(b'HTTP/1.1 200 Connection Established\r\n\r\n')
                self.wfile.flush()
                _handle_destination(self.connection, self.server, host)
            finally:
                if is_witness:
                    with self.server.lock:
                        self.server.inflight_witness -= 1
        except OSError:
            pass


class _Socks4ProxyHandler(StreamRequestHandler):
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
            head = self._exact(8)
            if not head or head[0] != 4 or head[1] != 1:
                return
            dstip = head[4:8]
            while True:
                b = self._exact(1)
                if not b or b == b'\x00':
                    break
            if dstip[:3] == b'\x00\x00\x00' and dstip[3] != 0:
                name = bytearray()
                while True:
                    b = self._exact(1)
                    if not b or b == b'\x00':
                        break
                    name.extend(b)
                host = name.decode('ascii', 'ignore')
                with self.server.lock:
                    self.server.extra_hits[host] = self.server.extra_hits.get(host, 0) + 1
                self.wfile.write(b'\x00\x5b\x00\x00\x00\x00\x00\x00')
                self.wfile.flush()
                return
            self.wfile.write(b'\x00\x5a\x00\x00\x00\x00\x00\x00')
            self.wfile.flush()
            _handle_destination(self.connection, self.server, TARGET_HOST)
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
    @classmethod
    def setUpClass(cls):
        cls._cert_dir = Path(cls.enterClassContext(tempfile.TemporaryDirectory())).resolve()
        ca_cert, ca_key = issue('Loopback Test Root CA')
        stranger_cert, stranger_key = issue('Stranger Forging CA')
        cls.trust = ssl.create_default_context(cadata=pem((ca_cert, ca_key)).decode())

        target_cert, target_key = _make_leaf(ca_cert, ca_key, TARGET_HOST)
        cls.target_tls = _server_tls(cls._cert_dir, 'target', target_cert, target_key)
        wrong_cert, wrong_key = _make_leaf(ca_cert, ca_key, 'wrong-site.example')
        cls.wrong_name_tls = _server_tls(cls._cert_dir, 'wrong', wrong_cert, wrong_key)
        cls.self_signed_tls = _server_tls(cls._cert_dir, 'stranger', stranger_cert, stranger_key)
        weak_key = rsa.generate_private_key(65537, 1024)
        now = datetime.datetime.now(datetime.timezone.utc)
        weak_sub = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'Weak Forging CA')])
        weak_cert = (
            x509.CertificateBuilder()
            .subject_name(weak_sub)
            .issuer_name(weak_sub)
            .public_key(weak_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.DNSName('www.wikipedia.org')]), critical=False)
            .sign(weak_key, hashes.SHA256())
        )
        cls.weak_key_tls = _server_tls(cls._cert_dir, 'weak-key', weak_cert, weak_key, seclevel0=True)
        cls.honest_tls = {}
        cls.expired_tls = {}
        for idx, host in enumerate(probe_transport.CERT_FORGERY_HOSTS):
            cert, key = _make_leaf(ca_cert, ca_key, host)
            cls.honest_tls[host] = _server_tls(cls._cert_dir, f'honest-{idx}', cert, key)
            ecert, ekey = _make_leaf(ca_cert, ca_key, host, days_before=-10, days_after=-1)
            cls.expired_tls[host] = _server_tls(cls._cert_dir, f'expired-{idx}', ecert, ekey)

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(proxytool, 'TLS', self.trust))

    def start_proxy(self, scheme='http', mode='honest', *, require_auth=False,
                    connect_delay=0.0, target_delay=0.0, target_routes=None, ignore_close_notify=False):
        if scheme == 'socks5':
            handler = _Socks5ProxyHandler
        elif scheme == 'socks4':
            handler = _Socks4ProxyHandler
        else:
            handler = _ConnectProxyHandler
        server = ThreadingTCPServer(('127.0.0.1', 0), handler)
        server.allow_reuse_address = True
        server.lock = threading.Lock()
        server.stop_event = threading.Event()
        server.target_tls = self.target_tls
        server.honest_tls = self.honest_tls
        server.expired_tls = self.expired_tls
        server.wrong_name_tls = self.wrong_name_tls
        server.self_signed_tls = self.self_signed_tls
        server.weak_key_tls = self.weak_key_tls
        server.extra_mode = mode
        server.require_auth = require_auth
        server.connect_delay = connect_delay
        server.target_delay = target_delay
        server.target_routes = target_routes
        server.ignore_close_notify = ignore_close_notify
        server.peer_closed_at = None
        server.close_event = threading.Event()
        server.inflight_witness = 0
        server.max_inflight_witness = 0
        server.conn_times = []
        server.extra_hits = {}
        server.extra_bytes = []
        thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.stop_event.set)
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
                    self.assertEqual(len(server.extra_hits), 1)
                    self.assertEqual(list(server.extra_hits.values()), [2])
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
        self.assertEqual(len(bad_srv.extra_hits), 1)
        self.assertEqual(list(bad_srv.extra_hits.values()), [2])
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

    def test_no_sources_runs_cert_check_and_keeps_profile_id(self):
        server, proxy = self.start_proxy('http', 'self_signed')
        mine = self.home / 'mine.txt'
        mine.write_text(proxy + '\n', encoding='utf-8')
        data_nosrc = self.home / 'run-nosrc'
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            code = __main__.main([
                'run', '--no-sources', '--input', str(mine), '--allow-private-endpoints',
                '--url', f'https://{TARGET_HOST}/', '--attempts', '1', '--rate', '0',
                '--timeout', '4', '--connect-timeout', '3', '--data', str(data_nosrc),
            ])
        self.assertEqual(code, 0)
        self.assertEqual(list(server.extra_hits.values()), [2])
        with closing(sqlite3.connect(data_nosrc / db.DB_FILENAME)) as conn:
            profile_id, payload = conn.execute('SELECT profile, payload FROM results').fetchone()
            stored_cfg = json.loads(conn.execute('SELECT config FROM profiles WHERE id=?', (profile_id,)).fetchone()[0])
        saved = json.loads(payload)
        self.assertEqual(saved['error'], 'TLS_CERT_FORGED')
        # Profile id must not gain check_certificates=True under --no-sources.
        self.assertNotIn('check_certificates', stored_cfg)

        # scan --no-sources --recheck also checks certificates and keeps the same profile id
        server2, proxy2 = self.start_proxy('http', 'self_signed')
        data_scan = self.home / 'scan-nosrc'
        data_scan.mkdir()
        conn = proxytool.open_db(data_scan / db.DB_FILENAME)
        add_candidate(conn, proxy2)
        conn.commit()
        conn.close()
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            code = __main__.main([
                'scan', '--no-sources', '--recheck', '--allow-private-endpoints',
                '--url', f'https://{TARGET_HOST}/', '--attempts', '1', '--rate', '0',
                '--timeout', '4', '--connect-timeout', '3', '--data', str(data_scan),
            ])
        self.assertEqual(code, 0)
        self.assertEqual(list(server2.extra_hits.values()), [2])
        with closing(sqlite3.connect(data_scan / db.DB_FILENAME)) as conn:
            scan_profile, scan_payload = conn.execute('SELECT profile, payload FROM results').fetchone()
        self.assertEqual(json.loads(scan_payload)['error'], 'TLS_CERT_FORGED')
        self.assertEqual(scan_profile, profile_id)

        # test --no-sources warns instead of silently skipping
        server3, proxy3 = self.start_proxy('http', 'self_signed')
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = __main__.main([
                'test', proxy3, '--allow-private-endpoints', '--no-sources',
                '--url', f'https://{TARGET_HOST}/', '--attempts', '1', '--rate', '0',
                '--timeout', '4', '--connect-timeout', '3', '--data', str(self.home / 'cli-nosrc-warn'), '--json',
            ])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())['items'][0]['warnings'], ['TLS_CERT_FORGED'])
        self.assertEqual(list(server3.extra_hits.values()), [2])

        # --no-check-certificates still turns it off under --no-sources
        server4, proxy4 = self.start_proxy('http', 'self_signed')
        mine4 = self.home / 'mine4.txt'
        mine4.write_text(proxy4 + '\n', encoding='utf-8')
        data_off = self.home / 'run-nosrc-off'
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            code = __main__.main([
                'run', '--no-sources', '--no-check-certificates', '--input', str(mine4),
                '--allow-private-endpoints', '--url', f'https://{TARGET_HOST}/',
                '--attempts', '1', '--rate', '0', '--timeout', '4', '--connect-timeout', '3',
                '--data', str(data_off),
            ])
        self.assertEqual(code, 0)
        self.assertEqual(server4.extra_hits, {})
        with closing(sqlite3.connect(data_off / db.DB_FILENAME)) as conn:
            saved4 = json.loads(conn.execute('SELECT payload FROM results').fetchone()[0])
        self.assertIsNone(saved4.get('error'))

    def test_skipped_cert_run_preserves_forged_and_unmarked_row_rechecked(self):
        # 1. Stored TLS_CERT_FORGED must survive a subsequent max_requests run.
        srv1, proxy1 = self.start_proxy('http', 'self_signed')
        data = self.home / 'sticky-forged'
        data.mkdir()
        conn = proxytool.open_db(data / db.DB_FILENAME)
        add_candidate(conn, proxy1)
        conn.commit()
        cfg = self._config()
        asyncio.run(proxytool.scan(conn, cfg, workers=1, rate=0, progress=False, min_success=1.0))
        row1 = json.loads(conn.execute('SELECT payload FROM results WHERE proxy=?', (proxy1,)).fetchone()[0])
        self.assertEqual(row1['error'], 'TLS_CERT_FORGED')
        hits_after_first = dict(srv1.extra_hits)

        asyncio.run(proxytool.scan(conn, cfg, workers=1, rate=0, progress=False, min_success=1.0, max_requests=50))
        row2 = json.loads(conn.execute('SELECT payload FROM results WHERE proxy=?', (proxy1,)).fetchone()[0])
        self.assertEqual(row2['error'], 'TLS_CERT_FORGED')
        self.assertFalse(row2.get('is_working'))
        self.assertEqual(srv1.extra_hits, hits_after_first)

        # 2. A passing public HTTPS row saved without cert_check is rechecked on next normal scan.
        srv2, proxy2 = self.start_proxy('http', 'self_signed')
        add_candidate(conn, proxy2)
        conn.commit()
        asyncio.run(proxytool.scan(conn, cfg, workers=1, rate=0, progress=False, min_success=1.0, max_requests=50))
        unmarked = json.loads(conn.execute('SELECT payload FROM results WHERE proxy=?', (proxy2,)).fetchone()[0])
        self.assertTrue(unmarked['is_working'])
        self.assertNotIn('cert_check', unmarked)
        self.assertEqual(srv2.extra_hits, {})

        asyncio.run(proxytool.scan(conn, cfg, workers=1, rate=0, progress=False, min_success=1.0))
        rechecked = json.loads(conn.execute('SELECT payload FROM results WHERE proxy=?', (proxy2,)).fetchone()[0])
        self.assertEqual(rechecked['error'], 'TLS_CERT_FORGED')
        self.assertEqual(list(srv2.extra_hits.values()), [2])
        conn.close()

        # 3. HTTP-only target row without cert_check stays fresh without re-probing.
        srv3, proxy3 = self.start_proxy('http', 'honest')
        data_http = self.home / 'http-fresh'
        data_http.mkdir()
        conn_h = proxytool.open_db(data_http / db.DB_FILENAME)
        add_candidate(conn_h, proxy3)
        conn_h.commit()
        args = SimpleNamespace(attempts=1, timeout=4, connect_timeout=3, max_bytes=65536)
        http_cfg = proxytool.validate_targets([dict(url=f'http://{TARGET_HOST}/')], args)
        asyncio.run(proxytool.scan(conn_h, http_cfg, workers=1, rate=0, progress=False, min_success=1.0))
        state = {}
        asyncio.run(proxytool.scan(conn_h, http_cfg, workers=1, rate=0, progress=False, min_success=1.0,
                                   run_state=state))
        self.assertEqual(state['requests'], 0)
        self.assertEqual(srv3.extra_hits, {})
        conn_h.close()

    def test_slow_connect_forging_proxy_is_still_refused(self):
        server, proxy = self.start_proxy('http', 'self_signed', connect_delay=0.35)
        args = SimpleNamespace(attempts=1, timeout=1.5, connect_timeout=0.15, max_bytes=65536)
        cfg = proxytool.validate_targets([dict(url=f'https://{TARGET_HOST}/')], args)
        row = asyncio.run(proxytool.check_proxy(proxy, cfg, proxytool.Rate(0)))
        self.assertFalse(row['is_working'], row)
        self.assertEqual(row['error'], 'TLS_CERT_FORGED')
        self.assertEqual(list(server.extra_hits.values()), [2])

    def test_witness_respects_rate_host_limit_pace_and_byte_budget(self):
        from proxy_workbench.network import pace
        from proxy_workbench.proxies.checks import pipeline as chain

        srv1, p1 = self.start_proxy('http', 'honest')
        srv2, p2 = self.start_proxy('http', 'honest')
        data = self.home / 'paced-scan'
        data.mkdir()
        conn = proxytool.open_db(data / db.DB_FILENAME)
        add_candidate(conn, p1)
        add_candidate(conn, p2)
        conn.commit()
        state = {}
        turns = []
        begins = []
        orig_turn = pace.CURRENT.turn
        orig_begin = pace.CURRENT.begin

        async def record_turn(*args, **kwargs):
            turns.append((args, kwargs))
            return await orig_turn(*args, **kwargs)

        def record_begin(own=False):
            begins.append(own)
            return orig_begin(own=own)

        with (patch.object(pace, 'outside', return_value=True),
              patch.object(pace.CURRENT, 'turn', side_effect=record_turn),
              patch.object(pace.CURRENT, 'begin', side_effect=record_begin)):
            asyncio.run(proxytool.scan(conn, self._config(), workers=2, rate=20, max_per_host=1,
                                       progress=False, min_success=1.0, run_state=state))
        self.assertEqual(srv1.max_inflight_witness, 1)
        self.assertEqual(srv2.max_inflight_witness, 1)
        self.assertGreaterEqual(state['requests'], 6)
        self.assertGreater(state['bytes'], 1000)
        self.assertGreaterEqual(len(turns), 4)
        self.assertGreaterEqual(len(begins), 4)
        self.assertTrue(all(own is False for own in begins), begins)

        # Byte budget exhaustion during witness check must leave proxy unfinished.
        srv3, p3 = self.start_proxy('http', 'honest')
        data_b = self.home / 'byte-budget'
        data_b.mkdir()
        conn_b = proxytool.open_db(data_b / db.DB_FILENAME)
        add_candidate(conn_b, p3)
        conn_b.commit()
        state_b = {}
        asyncio.run(proxytool.scan(conn_b, self._config(), workers=1, rate=0, max_bytes=600,
                                   progress=False, min_success=1.0, run_state=state_b))
        self.assertEqual(state_b['passed'], 0, state_b)
        self.assertEqual(conn_b.execute('SELECT count(*) FROM results').fetchone()[0], 0)
        conn_b.close()
        conn.close()

    def test_weak_1024_bit_forged_cert_is_refused(self):
        server, proxy = self.start_proxy('http', 'weak_key')
        verdict = asyncio.run(probe_transport.check_cert_forgery_status(
            proxy, self._config(), proxytool.Rate(0), sites=('www.wikipedia.org',)))
        self.assertEqual(verdict, 'forged')
        self.assertEqual(server.extra_hits, {'www.wikipedia.org': 2})

    def test_witness_aborts_socket_without_waiting_for_close_notify(self):
        server, proxy = self.start_proxy('http', 'honest', ignore_close_notify=True)
        started = time.monotonic()
        verdict = asyncio.run(probe_transport._witness_cert(
            proxy, 'www.wikipedia.org', 2.0, ssl_context=self.trust))
        returned = time.monotonic()
        self.assertEqual(verdict, 'ok')
        self.assertTrue(server.close_event.wait(1.0), 'server socket stayed open waiting for close_notify')
        self.assertLess(server.peer_closed_at - started, 1.5)
        self.assertLess(returned - started, 1.0)

    def test_plain_socks4_records_not_compared_and_exposes_it(self):
        from proxy_workbench.proxies.checks import socks4

        server, proxy = self.start_proxy('socks4', 'self_signed')
        data = self.home / 'socks4-data'
        data.mkdir()
        conn = proxytool.open_db(data / db.DB_FILENAME)
        self.addCleanup(conn.close)
        add_candidate(conn, proxy)
        conn.commit()
        cfg = self._config()
        with patch.object(socks4, 'resolve_ipv4', return_value=b'\x7f\x00\x00\x01'):
            profile_id = asyncio.run(proxytool.scan(conn, cfg, workers=1, rate=0, progress=False, min_success=1.0))
            row = json.loads(conn.execute('SELECT payload FROM results WHERE proxy=?', (proxy,)).fetchone()[0])
            self.assertTrue(row['is_working'], row)
            self.assertEqual(row.get('cert_check'), 'not_compared')
            proxytool.export(conn, profile_id, data / 'exports', min_success=1.0,
                             collection_id='public-base', active_profile_path=data / 'last-profile.txt')
            # Next normal scan treats not_compared as fresh (no repeat probe).
            state = {}
            asyncio.run(proxytool.scan(conn, cfg, workers=1, rate=0, progress=False, min_success=1.0, run_state=state))
            self.assertEqual(state['requests'], 0)

        fixture = ws.ServerFixture(data)
        self.addCleanup(fixture.close)
        fresh = fixture.client.get('/api/results', params=dict(view='fresh')).json()
        self.assertEqual([r['proxy'] for r in fresh['rows']], [proxy])
        self.assertEqual(fresh['rows'][0].get('cert_check'), 'not_compared')

    def test_private_check_one_defaults_to_no_witness_calls(self):
        secrets_mod = __import__('proxy_workbench.base.secrets', fromlist=['SessionVault', 'AccessStore', 'parse_endpoint'])
        server, _ = self.start_proxy('http', 'self_signed')
        store_db = self.home / 'own-default.sqlite3'
        conn = personal._connect(store_db)
        self.addCleanup(conn.close)
        store = secrets_mod.AccessStore(conn, secrets_mod.SessionVault())
        endpoint = secrets_mod.parse_endpoint(
            f'http://127.0.0.1:{server.server_address[1]}', normalizer=proxytool.normalize_custom)
        ep_id = db.endpoint_id(endpoint.canonical)
        conn.execute('INSERT INTO endpoints VALUES(?,?)', (ep_id, endpoint.canonical))
        access = store.create(ep_id, endpoint.scheme, mode='none')
        cfg = personal_check.check_config(f'https://{TARGET_HOST}/', status=200)
        rules = proxytool.Denylist.empty()
        with patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'):
            result = asyncio.run(personal_check.check_one(
                store, access, endpoint, cfg, proxytool.Rate(0), rules))
        self.assertEqual(result[0], 'passed')
        self.assertFalse(result.cert_forged)
        self.assertEqual(server.extra_hits, {})

    def test_personal_pair_check_runs_witness_once_outside_deadline(self):
        import hashlib
        from proxy_workbench.proxies.own import pair
        routes = {'/': b'ok', '/a.txt': b'hello', '/b.js': b'var x=1;'}
        secrets_mod = __import__('proxy_workbench.base.secrets', fromlist=['SessionVault', 'AccessStore', 'parse_endpoint'])
        origin = f'https://{TARGET_HOST}'
        pair_cfg = {
            'text': f'{origin}/a.txt',
            'js': f'{origin}/b.js',
            'confirm_owner': origin,
            'references': {
                'text': {'sha256': hashlib.sha256(routes['/a.txt']).hexdigest(), 'bytes': len(routes['/a.txt'])},
                'js': {'sha256': hashlib.sha256(routes['/b.js']).hexdigest(), 'bytes': len(routes['/b.js'])},
            },
        }
        rules = proxytool.Denylist.empty()

        # Observe the actual deadline scopes instead of spending part of the budget on a sleep.
        completed = []

        @asynccontextmanager
        async def measured(deadline):
            async with asyncio.timeout_at(deadline):
                yield
            completed.append(deadline)

        witness = personal_check._check_cert_forgery

        async def after_pair(*args, **kwargs):
            self.assertEqual(len(completed), 3)
            self.assertEqual(len(set(completed)), 1)
            return await witness(*args, **kwargs)

        slow_srv, _ = self.start_proxy('http', 'hang', target_routes=routes)
        conn_a = personal._connect(self.home / 'pair-a.sqlite3')
        self.addCleanup(conn_a.close)
        store_a = secrets_mod.AccessStore(conn_a, secrets_mod.SessionVault())
        ep_a = secrets_mod.parse_endpoint(f'http://127.0.0.1:{slow_srv.server_address[1]}',
                                          normalizer=proxytool.normalize_custom)
        ep_a_id = db.endpoint_id(ep_a.canonical)
        conn_a.execute('INSERT INTO endpoints VALUES(?,?)', (ep_a_id, ep_a.canonical))
        acc_a = store_a.create(ep_a_id, ep_a.scheme, mode='none')
        cfg_a = personal_check.check_config(f'{origin}/', status=200)
        cfg_a['timeout'] = 0.6
        cfg_a['connect_timeout'] = 0.3
        cfg_a['targets'][0]['reference_pair'] = pair_cfg
        clock = SimpleNamespace(get_running_loop=asyncio.get_running_loop, timeout_at=measured)
        with (patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'),
              patch.object(pair, 'asyncio', clock),
              patch.object(personal_check, '_check_cert_forgery', side_effect=after_pair) as check):
            res_a = asyncio.run(personal_check.check_one(
                store_a, acc_a, ep_a, cfg_a, proxytool.Rate(0), rules, check_certificates=True))
        check.assert_awaited_once()
        self.assertEqual(res_a[0], 'passed', res_a)
        self.assertEqual(res_a.reference_status, 'matched')
        self.assertFalse(res_a.cert_forged)

        # Case B: forging proxy -> cert_forged=True and witness called only once (2 hits).
        bad_srv, _ = self.start_proxy('http', 'self_signed', target_routes=routes)
        conn_b = personal._connect(self.home / 'pair-b.sqlite3')
        self.addCleanup(conn_b.close)
        store_b = secrets_mod.AccessStore(conn_b, secrets_mod.SessionVault())
        ep_b = secrets_mod.parse_endpoint(f'http://127.0.0.1:{bad_srv.server_address[1]}',
                                          normalizer=proxytool.normalize_custom)
        ep_b_id = db.endpoint_id(ep_b.canonical)
        conn_b.execute('INSERT INTO endpoints VALUES(?,?)', (ep_b_id, ep_b.canonical))
        acc_b = store_b.create(ep_b_id, ep_b.scheme, mode='none')
        cfg_b = personal_check.check_config(f'{origin}/', status=200)
        cfg_b['targets'][0]['reference_pair'] = pair_cfg
        with patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'):
            res_b = asyncio.run(personal_check.check_one(
                store_b, acc_b, ep_b, cfg_b, proxytool.Rate(0), rules, check_certificates=True))
        self.assertEqual(res_b[0], 'passed')
        self.assertTrue(res_b.cert_forged)
        self.assertEqual(sum(bad_srv.extra_hits.values()), 2)

    @unittest.skipUnless(file_vault.supported(), 'encrypted file support required')
    def test_an_own_proxy_is_asked_for_certificates_only_on_a_wish(self):
        server, _ = self.start_proxy('http', 'self_signed', require_auth=True)
        data = self.home / 'personal-off'
        data.mkdir()
        desk = personal.PersonalDesk(data, system_vault_factory=lambda: None)
        self.addCleanup(desk.close)
        desk.handle('vault-create', {'password': 'test-vault-password-1234', 'confirm': True})
        uri = f'http://user:pass@proxy.test:{server.server_address[1]}'
        ticket = desk.handle('preview', {'text': uri})['ticket']
        item, = desk.handle('import', {'ticket': ticket, 'storage': 'file', 'provider': 'Own'})['items']

        # An old profile may say no.
        saved = desk.handle('profile-save', {
            'storage': 'file', 'name': 'NoCert', 'target': f'https://{TARGET_HOST}/', 'check_certificates': False,
        })
        prof = next(p for p in saved['profiles'] if p['name'] == 'NoCert')
        self.assertNotIn('check_certificates', prof['spec'])
        with patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'):
            desk.handle('check', dict(prof['spec'], ids=[item['id']]))
            desk.worker.join(10)
        self.assertEqual(server.extra_hits, {})

        # Without a word about it nothing is asked either: somebody pays for every connection of an own proxy.
        with patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'):
            desk.handle('check', {'ids': [item['id']], 'target': f'https://{TARGET_HOST}/'})
            desk.worker.join(10)
        self.assertEqual(server.extra_hits, {})

        # The wish is saved with the profile.
        saved2 = desk.handle('profile-save', {
            'storage': 'file', 'name': 'Default', 'target': f'https://{TARGET_HOST}/', 'check_certificates': True,
        })
        prof2 = next(p for p in saved2['profiles'] if p['name'] == 'Default')
        self.assertIs(prof2['spec']['check_certificates'], True)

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
            desk.handle('check', {'ids': [item['id']], 'target': f'https://{TARGET_HOST}/', 'check_certificates': True})
            desk.worker.join(10)
        self.assertFalse(desk.running)
        updated, = desk._items(access_ids=(item['id'],))
        self.assertEqual(updated['status'], 'passed')
        self.assertEqual(updated['history']['cert_warning'], 'TLS_CERT_FORGED')
        self.assertEqual(updated['history']['sites'][0]['cert_warning'], 'TLS_CERT_FORGED')
        self.assertEqual(len(server.extra_hits), 1)
        self.assertEqual(list(server.extra_hits.values()), [2])
        self.assertEqual(server.extra_bytes, [])
