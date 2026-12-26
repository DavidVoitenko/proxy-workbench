"""Opt-in Chromium and Firefox checks with disposable profiles and loopback proxies."""
from __future__ import annotations

import base64
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import io
import json
import os
from pathlib import Path
import queue
import select
import shutil
import socket
import ssl
import struct
import subprocess
import tempfile
import threading
import time
import unittest
from urllib.parse import unquote

from tests.gateway.test_browser_extension_live import marionette_message

CHECK_HOST = 'check.workbench.test'
SITE_HOST = 'site.workbench.test'
DIRECT_HOST = 'direct.workbench.test'
ROOT = Path(__file__).resolve().parents[2]


def _load_builder():
    spec = importlib.util.spec_from_file_location('build_extension', ROOT / 'packaging' / 'build_extension.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


builder = _load_builder()


def _find_chrome_executable() -> str | None:
    env_path = os.getenv('PWB_EXTENSION_CHROMIUM')
    if env_path and Path(env_path).is_file():
        return env_path
    cache_root = Path.home() / 'Library' / 'Caches' / 'ms-playwright'
    if cache_root.is_dir():
        candidates = sorted(cache_root.glob('chromium-*/chrome-mac-*/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing'), reverse=True)
        for item in candidates:
            if item.is_file():
                return str(item)
    return None


def _make_cert(root: Path):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, CHECK_HOST)])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .serial_number(x509.random_serial_number())
        .public_key(key.public_key())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(hours=1))
        .add_extension(x509.SubjectAlternativeName([
            x509.DNSName(host) for host in (CHECK_HOST, SITE_HOST, DIRECT_HOST)
        ]), critical=False)
        .sign(key, hashes.SHA256())
    )
    pem = serialization.Encoding.PEM
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    with tempfile.NamedTemporaryFile(dir=root) as fh:
        fh.write(cert.public_bytes(pem))
        fh.write(key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        fh.flush()
        ctx.load_cert_chain(fh.name)
    spki = key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    pin = base64.b64encode(hashlib.sha256(spki).digest()).decode('ascii')
    # Firefox 109 also expects the certificate database key (module, slot, serial, issuer).
    serial = cert.serial_number.to_bytes((cert.serial_number.bit_length() + 8) // 8, 'big')
    issuer = cert.issuer.public_bytes()
    db_key = struct.pack('>IIII', 0, 0, len(serial), len(issuer)) + serial + issuer
    override = f"OID.2.16.840.1.101.3.4.2.1\t{cert.fingerprint(hashes.SHA256()).hex(':').upper()}\tU"
    return ctx, pin, override + '\t' + base64.b64encode(db_key).decode('ascii')


def _unused_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class _CheckOriginHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith('/generate_204'):
            self.send_response(204)
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.server.hits.put((self.path, self.client_address[1]))
            return
        if self.path.startswith('/echo'):
            body = b'ok-via-proxy'
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            self.server.hits.put((self.path, self.client_address[1]))
            return
        self.send_error(404)

    def log_message(self, *args):
        pass


class _ConnectProxyHandler(BaseHTTPRequestHandler):
    """Fake HTTP proxy that forwards CONNECT only to our local HTTPS origin."""

    def do_CONNECT(self):
        target = self.path
        if self.server.killed.is_set():
            self.send_error(502)
            return
        gate = self.server.gate
        if gate is not None:
            gate.wait(timeout=10)
        if self.server.killed.is_set():
            self.send_error(502)
            return
        # A request for DIRECT_HOST can only succeed if it bypassed this proxy.
        if target not in (f'{CHECK_HOST}:443', f'{SITE_HOST}:{self.server.origin_port}'):
            self.send_error(403)
            return
        try:
            upstream = socket.create_connection(('127.0.0.1', self.server.origin_port), timeout=5)
        except OSError:
            self.send_error(502)
            return
        self.server.connects.put(self.server.server_port)
        self.server.targets.put(target)
        if self.server.via is not None:
            self.server.via[upstream.getsockname()[1]] = self.server.server_port
        self.send_response_only(200, 'Connection Established')
        self.end_headers()
        self._tunnel(self.connection, upstream)

    def _tunnel(self, client, upstream):
        sockets = [client, upstream]
        self.server.tunnels.add(client)
        self.server.tunnels.add(upstream)
        try:
            while True:
                if self.server.killed.is_set():
                    break
                readable, _, _ = select.select(sockets, [], [], 0.1)
                if not readable:
                    continue
                for sock in readable:
                    data = sock.recv(16384)
                    if not data:
                        return
                    other = upstream if sock is client else client
                    other.sendall(data)
        except OSError:
            pass
        finally:
            self.server.tunnels.discard(client)
            self.server.tunnels.discard(upstream)
            for s in (upstream,):
                try:
                    s.close()
                except OSError:
                    pass

    def do_GET(self):
        self.server.plain_http.put(self.path)
        self.send_error(403)

    def log_message(self, *args):
        pass


class _ListHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        # Test-only milestones from the disposable Firefox background page.
        if self.path.startswith('/stage/') and len(self.path) <= 1024:
            phase = self.path[len('/stage/'):]
            self.server.stages.put_nowait(phase)
            if phase in self.server.stop_at:
                self.server.stop_at[phase]()
            self.send_response(204)
            self.end_headers()
        else:
            self.send_error(404)

    def do_GET(self):
        if self.path == '/proxies.txt':
            data = self.server.proxies_txt.encode('utf-8')
            ctype = 'text/plain; charset=utf-8'
        elif self.path == '/fresh.json':
            data = json.dumps(self.server.fresh_json).encode('utf-8')
            ctype = 'application/json'
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class _TlsServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, addr, handler, tls_ctx):
        super().__init__(addr, handler)
        # A speculative browser connection must not block the next TLS accept.
        self.socket = tls_ctx.wrap_socket(self.socket, server_side=True, do_handshake_on_connect=False)
        self.hits = queue.Queue()

    def get_request(self):
        sock, address = super().get_request()
        sock.settimeout(10)
        return sock, address


@contextmanager
def _run_origin(tls_ctx):
    srv = _TlsServer(('127.0.0.1', 0), _CheckOriginHandler, tls_ctx)
    th = threading.Thread(target=srv.serve_forever, kwargs={'poll_interval': 0.1}, daemon=True)
    th.start()
    try:
        yield srv
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=2)


@contextmanager
def _run_proxy(origin_port, *, gate=None, via=None):
    srv = ThreadingHTTPServer(('127.0.0.1', 0), _ConnectProxyHandler)
    srv.daemon_threads = True
    srv.origin_port = origin_port
    srv.via = via
    srv.killed = threading.Event()
    srv.gate = gate
    srv.connects = queue.Queue()
    srv.targets = queue.Queue()
    srv.plain_http = queue.Queue()
    srv.tunnels = set()

    def kill():
        srv.killed.set()
        if srv.gate is not None:
            srv.gate.set()
        for sock in list(srv.tunnels):
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass

    srv.kill = kill
    th = threading.Thread(target=srv.serve_forever, kwargs={'poll_interval': 0.1}, daemon=True)
    th.start()
    try:
        yield srv
    finally:
        srv.kill()
        srv.shutdown()
        srv.server_close()
        th.join(timeout=2)


@contextmanager
def _run_list_server(proxies_txt, fresh_json):
    srv = ThreadingHTTPServer(('127.0.0.1', 0), _ListHandler)
    srv.daemon_threads = True
    srv.proxies_txt = proxies_txt
    srv.fresh_json = fresh_json
    srv.stages = queue.Queue(maxsize=16)
    srv.stop_at = {}
    th = threading.Thread(target=srv.serve_forever, kwargs={'poll_interval': 0.1}, daemon=True)
    th.start()
    try:
        yield srv
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=2)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class BrowserExtensionProxyLive(unittest.TestCase):
    def test_connect_failover_disconnect_and_screenshots(self):
        from playwright.sync_api import Error, expect, sync_playwright

        chrome_path = _find_chrome_executable()
        if not chrome_path:
            self.skipTest('No Chromium executable found')

        shots_dir_env = os.getenv('PWB_EXTENSION_SHOTS_DIR')
        shots_dir = Path(shots_dir_env) if shots_dir_env else None
        if shots_dir:
            shots_dir.mkdir(parents=True, exist_ok=True)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            out_dir = root / 'dist'
            stdout = io.StringIO()
            self.assertEqual(builder.main(['--target', 'chrome', '--out', str(out_dir), '--unpack'], stdout=stdout), 0)
            unpacked = Path(json.loads(stdout.getvalue())['artifacts'][0]['unpacked_dir'])

            tls_ctx, pin, _ = _make_cert(root)
            dead_port = _unused_port()
            gate = threading.Event()

            with _run_origin(tls_ctx) as origin, \
                 _run_proxy(origin.server_port, gate=gate) as proxy2, \
                 _run_proxy(origin.server_port) as proxy3:

                proxies_txt = (
                    f'http://127.0.0.1:{dead_port} # DE\n'
                    f'http://127.0.0.1:{proxy2.server_port} # NL\n'
                    f'http://127.0.0.1:{proxy3.server_port} # PL\n'
                )
                fresh_json = {
                    'proxies': {
                        'checked_at': '2026-12-23T12:00:00Z',
                        'published': 3,
                        'kinds': {'http': 3, 'socks5': 0},
                        'countries': {'DE': 1, 'NL': 1, 'PL': 1},
                    }
                }
                with _run_list_server(proxies_txt, fresh_json) as list_srv:
                    profile = root / 'profile'
                    profile.mkdir()
                    with sync_playwright() as pw:
                        context = pw.chromium.launch_persistent_context(
                            profile,
                            executable_path=chrome_path,
                            ignore_default_args=['--disable-extensions'],
                            chromium_sandbox=True,
                            viewport={'width': 360, 'height': 640},
                            args=[
                                '--headless=new',
                                f'--ignore-certificate-errors-spki-list={pin}',
                                '--host-resolver-rules=MAP *.workbench.test 127.0.0.1, MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1',
                                f'--disable-extensions-except={unpacked}',
                                f'--load-extension={unpacked}',
                                '--no-first-run',
                                '--no-default-browser-check',
                                '--disable-sync',
                            ],
                        )
                        try:
                            print('Chromium', context.browser.version, flush=True)
                            ext_page = context.new_page()
                            ext_page.goto('chrome://extensions/')
                            ext_id = ext_page.locator('extensions-item').filter(has_text='Proxy Workbench').get_attribute('id', timeout=15000)
                            popup_url = f'chrome-extension://{ext_id}/shared/popup.html'

                            popup = ext_page
                            popup.set_viewport_size({'width': 360, 'height': 640})
                            popup.goto(popup_url)
                            popup.wait_for_selector('#connect-btn')

                            # Configure local test override via extension storage.
                            list_url = f'http://127.0.0.1:{list_srv.server_port}/proxies.txt'
                            meta_url = f'http://127.0.0.1:{list_srv.server_port}/fresh.json'
                            test_url = f'https://{CHECK_HOST}/generate_204'
                            popup.evaluate(
                                """async ([listUrl, metaUrl, testUrl]) => {
                                    await chrome.storage.local.set({
                                        pwb_test_override: {
                                            listUrls: [listUrl],
                                            metaUrls: [metaUrl],
                                            testUrl,
                                            allowPrivate: true,
                                        },
                                    });
                                    await chrome.runtime.sendMessage({
                                        action: 'saveSettings',
                                        settings: {
                                            source: 'free',
                                            country: 'auto',
                                            mode: 'all',
                                            presets: [],
                                            customSites: [],
                                            bypass: [],
                                            consentAccepted: false,
                                            theme: 'dark',
                                            lang: 'ru',
                                        },
                                    });
                                    await chrome.runtime.sendMessage({ action: 'refreshList' });
                                }""",
                                [list_url, meta_url, test_url],
                            )
                            popup.reload()
                            popup.wait_for_selector('#connect-btn')
                            expect(popup.locator('#connect-label')).to_have_text('Подключить')
                            expect(popup.locator('html')).to_have_attribute('data-theme', 'dark')
                            if shots_dir:
                                popup.screenshot(path=str(shots_dir / 'popup-dark.png'), full_page=True)

                            # Light theme screenshot
                            popup.evaluate("""async () => {
                                await chrome.runtime.sendMessage({ action: 'saveSettings', settings: { theme: 'light' } });
                            }""")
                            popup.reload()
                            popup.wait_for_selector('#connect-btn')
                            expect(popup.locator('html')).to_have_attribute('data-theme', 'light')
                            if shots_dir:
                                popup.screenshot(path=str(shots_dir / 'popup-light.png'), full_page=True)

                            # Back to dark theme for remaining captures
                            popup.evaluate("""async () => {
                                await chrome.runtime.sendMessage({ action: 'saveSettings', settings: { theme: 'dark' } });
                            }""")
                            popup.reload()
                            popup.wait_for_selector('#connect-btn')

                            # 1. Consent modal shown before first free proxy
                            popup.locator('#connect-btn').click()
                            expect(popup.locator('#consent-modal')).to_be_visible()
                            expect(popup.locator('#consent-body')).to_contain_text('незнакомые люди')

                            # Accept consent -> skips dead proxy #1, pauses on proxy #2 gate for searching shot
                            popup.locator('#consent-accept').click()
                            expect(popup.locator('#status-detail')).to_contain_text('2 из 3', timeout=10000)
                            if shots_dir:
                                popup.screenshot(path=str(shots_dir / 'popup-searching.png'), full_page=True)

                            # Release gate -> connects via proxy #2
                            gate.set()
                            expect(popup.locator('#status-title')).to_have_text('Подключено', timeout=10000)
                            expect(popup.locator('#status-meta')).to_contain_text(str(proxy2.server_port))
                            expect(popup.locator('#stranger-banner')).to_be_visible()
                            badge = popup.evaluate('chrome.action.getBadgeText({})')
                            self.assertEqual(badge, 'ON')
                            if shots_dir:
                                popup.screenshot(path=str(shots_dir / 'popup-connected.png'), full_page=True)

                            # Plain HTTP request must never reach proxy #2
                            http_res = popup.evaluate("""async () => {
                                try {
                                    await fetch('http://check.workbench.test/plain');
                                    return 'unexpected_ok';
                                } catch (e) {
                                    return 'blocked';
                                }
                            }""")
                            self.assertEqual(http_res, 'blocked')
                            self.assertTrue(proxy2.plain_http.empty())

                            # HTTPS echo goes through proxy #2
                            page = context.new_page()
                            page.goto(f'https://{CHECK_HOST}/echo', timeout=10000)
                            expect(page.locator('body')).to_have_text('ok-via-proxy')
                            page.close()
                            seen_ports = []
                            while not proxy2.connects.empty():
                                seen_ports.append(proxy2.connects.get_nowait())
                            self.assertIn(proxy2.server_port, seen_ports)

                            # 2. Kill proxy #2 -> health check fails over to proxy #3
                            proxy2.kill()
                            popup.evaluate("chrome.runtime.sendMessage({ action: 'checkHealth' })")
                            expect(popup.locator('#status-meta')).to_contain_text(str(proxy3.server_port), timeout=10000)
                            expect(popup.locator('#status-title')).to_have_text('Подключено')

                            page = context.new_page()
                            page.goto(f'https://{CHECK_HOST}/echo', timeout=10000)
                            expect(page.locator('body')).to_have_text('ok-via-proxy')
                            page.close()
                            self.assertFalse(proxy3.connects.empty())

                            # A direct fallback would now reach our HTTPS origin.
                            site_url = f'https://{SITE_HOST}:{origin.server_port}/echo'
                            direct_url = f'https://{DIRECT_HOST}:{origin.server_port}/echo'
                            proxy3.kill()
                            popup.evaluate("chrome.runtime.sendMessage({ action: 'checkHealth' })")
                            expect(popup.locator('#app')).to_have_attribute('data-state', 'blocked', timeout=15000)
                            self.assertEqual(popup.evaluate('chrome.action.getBadgeText({})'), 'STOP')
                            ctrl = popup.evaluate('chrome.proxy.settings.get({ incognito: false })')
                            self.assertEqual(ctrl['levelOfControl'], 'controlled_by_this_extension')
                            self.assertTrue(ctrl['value']['pacScript']['mandatory'])
                            rtc = 'chrome.privacy.network.webRTCIPHandlingPolicy.get({incognito: false})'
                            self.assertEqual(popup.evaluate(rtc)['value'], 'disable_non_proxied_udp')
                            page = context.new_page()
                            with self.assertRaisesRegex(Error, 'ERR_PROXY_CONNECTION_FAILED|ERR_TUNNEL_CONNECTION_FAILED'):
                                page.goto(site_url, timeout=10000)
                            page.close()

                            # 3. Switch off cleanly and verify the direct path is reachable.
                            popup.locator('#connect-btn').click()
                            expect(popup.locator('#status-title')).to_have_text('Не подключено', timeout=5000)
                            self.assertEqual(popup.evaluate('chrome.action.getBadgeText({})'), '')
                            self.assertNotEqual(popup.evaluate(rtc)['levelOfControl'], 'controlled_by_this_extension')
                            page = context.new_page()
                            page.goto(site_url, timeout=10000)
                            expect(page.locator('body')).to_have_text('ok-via-proxy')
                            page.close()

                            # 4. Kill proxy #3 too -> Connect fails honestly and switches proxy off
                            proxy3.kill()
                            popup.locator('#connect-btn').click()
                            expect(popup.locator('#error-banner')).to_be_visible(timeout=15000)
                            expect(popup.locator('#app')).to_have_attribute('data-state', 'failed')
                            ctrl = popup.evaluate('chrome.proxy.settings.get({ incognito: false })')
                            self.assertNotEqual(ctrl.get('levelOfControl'), 'controlled_by_this_extension')
                            if shots_dir:
                                popup.screenshot(path=str(shots_dir / 'popup-failed.png'), full_page=True)

                            # 5. Main and site routes use different local proxies, with a direct exception.
                            with _run_proxy(origin.server_port) as main, _run_proxy(origin.server_port) as site:
                                def entry(server, ms):
                                    return dict(kind='http', address=f'127.0.0.1:{server.server_port}', ms=ms)

                                list_srv.fresh_json = {
                                    'schema': 1, 'checked_at': '2026-12-26T10:00:00Z',
                                    'countries': {'NL': [entry(main, 10)], 'PL': [entry(site, 30)]},
                                }
                                popup.locator('#settings-summary').click()
                                popup.locator('#site-countries').fill(f'{SITE_HOST} PL')
                                popup.locator('#bypass-sites').fill(DIRECT_HOST)
                                popup.locator('#save-btn').click()
                                expect(popup.locator('#saved-badge')).to_be_visible()
                                popup.locator('#connect-btn').click()
                                expect(popup.locator('#app')).to_have_attribute('data-state', 'connected', timeout=15000)
                                self.assertEqual(main.targets.get(timeout=5), f'{CHECK_HOST}:443')
                                page = context.new_page()
                                page.goto(site_url, timeout=10000)
                                expect(page.locator('body')).to_have_text('ok-via-proxy')
                                self.assertEqual(site.targets.get(timeout=5), f'{SITE_HOST}:{origin.server_port}')
                                page.goto(direct_url, timeout=10000)
                                expect(page.locator('body')).to_have_text('ok-via-proxy')
                                site.kill()
                                with self.assertRaisesRegex(Error, 'ERR_PROXY_CONNECTION_FAILED|ERR_TUNNEL_CONNECTION_FAILED'):
                                    page.goto(site_url + '?failed', timeout=10000)
                                # The error document can still be committing in the failed tab.
                                page.close()
                                page = context.new_page()
                                page.goto(f'https://{CHECK_HOST}/echo', timeout=10000)
                                expect(page.locator('body')).to_have_text('ok-via-proxy')
                                page.close()
                                popup.locator('#connect-btn').click()
                                expect(popup.locator('#app')).to_have_attribute('data-state', 'off')
                        finally:
                            context.close()


@unittest.skipUnless(os.getenv('PWB_EXTENSION_FIREFOX'), 'set PWB_EXTENSION_FIREFOX to a test executable')
class FirefoxExtensionProxyLive(unittest.TestCase):
    def test_upgrade_tab_countries_failover_and_disconnect(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        profile = root / 'profile'
        profile.mkdir()
        tls, _, override = _make_cert(root)
        origin = self.enterContext(_run_origin(tls))
        via = {}
        first, second = [self.enterContext(_run_proxy(origin.server_port, via=via)) for _ in range(2)]
        catalog = {
            'schema': 1, 'checked_at': '2026-12-26T10:00:00Z',
            'countries': {code: [dict(kind='http', address=f'127.0.0.1:{server.server_port}', ms=ms)]
                          for code, server, ms in [('NL', first, 10), ('PL', second, 20)]},
        }
        control = self.enterContext(_run_list_server('', catalog))
        control.stop_at = {'rotate': first.kill, 'block': second.kill}
        config = dict(control=f'http://127.0.0.1:{control.server_port}', site=f'https://{SITE_HOST}:{origin.server_port}',
                      check=f'https://{CHECK_HOST}/generate_204', first=first.server_port, second=second.server_port)
        source = builder.DEFAULT_SOURCE_DIR
        storage = json.loads((source / 'tests/firefox-storage-4.5.json').read_text(encoding='utf-8'))
        addon_id = 'browser-proxy@proxy-workbench.org'
        # Seed real storage.local in the same profile, then replace the add-on without uninstalling.
        old = root / 'previous'
        old.mkdir()
        (old / 'manifest.json').write_text(json.dumps({
            'manifest_version': 2, 'name': 'Storage fixture', 'version': '4.5.0',
            'browser_specific_settings': {'gecko': {'id': addon_id, 'strict_min_version': '109.0'}},
            'permissions': ['storage', 'http://127.0.0.1/*'], 'background': {'scripts': ['seed.js']},
        }), encoding='utf-8')
        (old / 'seed.js').write_text(
            f'browser.storage.local.set({json.dumps(storage)}).then(() => '
            f'fetch("{config["control"]}/stage/seeded", {{method:"POST"}}));', encoding='utf-8')

        # Load the exact source scripts with an extra driver in the disposable copy only.
        folder = root / 'firefox'
        for member, rel in builder.TARGET_SPECS['firefox'].items():
            dest = folder / member
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / rel, dest)
        shutil.copytree(source / '_locales', folder / '_locales')
        manifest_path = folder / 'manifest.json'
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        self.assertEqual(manifest['manifest_version'], 2)
        self.assertEqual(manifest['browser_specific_settings']['gecko']['strict_min_version'], '109.0')
        manifest['background']['scripts'].append('test.js')
        manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
        (folder / 'test.js').write_text(
            f'const testConfig = {json.dumps(config)}, previous = {json.dumps(storage["pwb_ext_settings_v1"])};\n'
            + (source / 'tests/firefox-live.js').read_text(encoding='utf-8'), encoding='utf-8')

        # Older Firefox uses host:port, newer versions append an origin attributes field.
        # Both entries pin the same disposable certificate to the same two destinations.
        (profile / 'cert_override.txt').write_text(''.join(
            f'{target}{suffix}\t{override}\n'
            for target in (f'{CHECK_HOST}:443', f'{SITE_HOST}:{origin.server_port}')
            for suffix in ('', ':')), encoding='ascii')
        port = _unused_port()
        prefs = {
            'marionette.port': port, 'network.dns.forceResolve': '127.0.0.1', 'network.trr.mode': 5,
            'network.dns.localDomains': SITE_HOST,
            'browser.aboutwelcome.enabled': False, 'browser.newtabpage.enabled': False,
            'network.captive-portal-service.enabled': False, 'network.connectivity-service.enabled': False,
            'network.http.speculative-parallel-limit': 0, 'network.prefetch-next': False,
            'network.dns.disablePrefetch': True, 'datareporting.healthreport.uploadEnabled': False,
        }
        (profile / 'user.js').write_text(''.join(
            f'user_pref("{name}", {json.dumps(value)});\n' for name, value in prefs.items()), encoding='utf-8')

        def stage(expected):
            try:
                actual = unquote(control.stages.get(timeout=35))
            except queue.Empty:
                self.fail(f'Firefox did not reach {expected}, origin requests: {list(origin.hits.queue)}')
            self.assertEqual(actual, expected, f'{actual} instead of {expected}, origin: {list(origin.hits.queue)}')
            print('Firefox', expected, flush=True)

        with subprocess.Popen([os.environ['PWB_EXTENSION_FIREFOX'], '-no-remote', '-headless',
                               '-marionette', '-profile', str(profile), 'about:blank']) as firefox:
            try:
                deadline = time.monotonic() + 30
                while True:
                    try:
                        conn = socket.create_connection(('127.0.0.1', port), timeout=30)
                        break
                    except ConnectionRefusedError:
                        if firefox.poll() is not None or time.monotonic() >= deadline:
                            self.fail('Firefox did not start Marionette')
                        time.sleep(0.1)
                with conn, conn.makefile('rb') as stream:
                    self.assertEqual(marionette_message(stream)['applicationType'], 'gecko')

                    def command(number, name, **params):
                        request = json.dumps([0, number, name, params]).encode()
                        conn.sendall(str(len(request)).encode() + b':' + request)
                        kind, reply, error, result = marionette_message(stream)
                        self.assertEqual((kind, reply, error), (1, number, None))
                        return result

                    caps = command(1, 'WebDriver:NewSession')['capabilities']
                    self.assertTrue(profile.samefile(caps['moz:profile']))
                    self.assertFalse(caps['acceptInsecureCerts'])
                    print('Firefox', caps['browserVersion'], flush=True)
                    self.assertEqual(command(2, 'Addon:Install', path=str(old), temporary=True)['value'], addon_id)
                    stage('seeded')
                    self.assertEqual(command(3, 'Addon:Install', path=str(folder), temporary=True)['value'], addon_id)
                    for expected in ('upgraded', 'popup', 'connected', 'tabs', 'rotate', 'block', 'off', 'restored'):
                        stage(expected)
                    command(4, 'Marionette:Quit', flags=['eForceQuit'])
                firefox.wait(timeout=15)
            finally:
                if firefox.poll() is None:
                    firefox.kill()

        # Match the origin's TCP peer to the outgoing socket of the actual proxy.
        hits = [(path, via.get(peer)) for path, peer in origin.hits.queue]
        self.assertEqual([(path, port) for path, port in hits if path.startswith('/echo')], [
            ('/echo?before', None),
            ('/echo?site', second.server_port), ('/echo?one', first.server_port),
            ('/echo?two', second.server_port), ('/echo?two-selected', second.server_port),
            ('/echo?one-again', first.server_port),
            ('/echo?after-off', None),
        ])
        probes = [port for path, port in hits if path.startswith('/generate_204')]
        self.assertIn(first.server_port, probes)
        self.assertIn(second.server_port, probes)
        self.assertNotIn(None, probes)


if __name__ == '__main__':
    unittest.main()
