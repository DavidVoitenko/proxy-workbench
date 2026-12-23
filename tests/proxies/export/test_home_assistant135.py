"""Supervisor and Workbench fixtures, isolated loopback sockets and disposable TLS."""
from contextlib import closing, redirect_stderr, redirect_stdout
from dataclasses import replace
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import importlib.util
import io
import json
from pathlib import Path
import ssl
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from proxy_workbench.base import admission as core
from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.workspace import yaml as workspace_yaml
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import issue, pem, private_key


APP = Path(__file__).resolve().parents[3] / 'integrations/home-assistant/proxy_workbench'
SPEC = importlib.util.spec_from_file_location('panel', APP / 'panel.py')
panel = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(panel)
LOCAL = '127.0.0.1'
KEY = 'temporary-marker'
HOST = '192.168.10.8'


class Stub(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.calls.append((self.path, self.headers.get('Authorization'), self.headers.get('Cookie')))
        status, body = self.server.answers[self.path]
        self.send_response(status)
        self.send_header('Location', '/secret-marker')
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class HomeAssistantPanel(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.options = self.home / 'options.json'
        self.options.write_text(json.dumps(dict(workbench_ipv4=HOST, port=8765, minimum=5)))
        (self.home / 'workbench.key').write_text(KEY + '\n')
        ca = issue('Temporary panel issuer')
        service = issue('Fixture', ca, is_ca=False)
        (self.home / 'workbench-ca.pem').write_bytes(pem(ca))
        cert, key = self.home / 'test.pem', self.home / 'test.key'
        cert.write_bytes(pem(service))
        key.write_bytes(private_key(service))
        self.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.tls.load_cert_chain(cert, key)

    def serve(self, server):
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)
        return server

    def launch(self, backend):
        backend.socket = self.tls.wrap_socket(backend.socket, server_side=True)
        self.serve(backend)
        target = panel.configure(self.options, self.home)
        # Substitute only test sockets, keeping certificate and transport checks on.
        target = replace(target, host=LOCAL, port=backend.server_port)
        self.panel = self.serve(panel.server(target, (LOCAL, 0)))

    def request(self, path='/', expected=200):
        with closing(http.client.HTTPConnection(LOCAL, self.panel.server_address[1], timeout=5)) as client:
            client.request('GET', path, headers={'Cookie': 'private-cookie', 'X-Forwarded-For': panel.SUPERVISOR,
                                                'Authorization': 'Bearer private-marker'})
            with client.getresponse() as response:
                self.assertEqual(response.status, expected)
                if expected == 200:
                    self.assertEqual(response.getheader('Cache-Control'), 'no-store')
                    self.assertIn("default-src 'none'", response.getheader('Content-Security-Policy'))
                result = response.read().decode()
                for marker in ('marker', 'private-cookie', '192.0.2.', HOST, 'generation-', '127.0.0.1'):
                    self.assertNotIn(marker, result)
                return result

    def test_ingress_with_real_api_and_synthetic_fresh_and_expired_rows(self):
        home = self.home / 'workbench'
        now = time.time()
        rows = [dict(proxy=f'http://192.0.2.{i}:8080', checked_at=now - 60, valid_until=now + ttl)
                for i, ttl in enumerate((-5, 600, 600), 1)]
        artifact = exportsvc.write_snapshot(home / 'exports', rows, now=now,
                                            scope=exportsvc.ExportScope(core.Scope('fixture', 'fixture', 1)),
                                            options=exportsvc.ExportOptions(readonly=False))
        exportsvc.publish(artifact, home / 'exports', confirm=True)
        self.launch(api.make_api_server(home, host=LOCAL, port=0, token=KEY))
        with self.assertRaises((ConnectionError, http.client.RemoteDisconnected)):
            self.request()
        with patch.object(panel, 'SUPERVISOR', LOCAL):
            html = self.request()
            self.assertIn('Доступно сейчас</dt><dd>2', html)
            self.assertIn('Не хватает</dt><dd>3', html)
            self.assertIn('На паузе</dt><dd>0', html)
            self.assertNotIn('<script', html)

    def test_private_fields_cache_invalid_documents_and_redirects(self):
        health = dict(state='ok', reader_state='ok', available=0, generation='private-marker',
                      detail='secret-marker', proxy='192.0.2.1')
        backend = HTTPServer((LOCAL, 0), Stub)
        backend.calls = []
        backend.answers = {'/v1/health': (200, json.dumps(health).encode()),
                           '/v1/queue': (403, b'private-marker')}
        self.launch(backend)
        logs = io.StringIO()
        with patch.object(panel, 'SUPERVISOR', LOCAL), redirect_stderr(logs), redirect_stdout(logs):
            first = self.request()
            self.assertIn('Доступно сейчас</dt><dd>0', first)
            self.assertIn('Нет данных', first)
            self.assertEqual(first, self.request())
            for path in ('/config/workbench.key', '/v1/results', '/?address=private-marker'):
                self.assertEqual(self.request(path, 404), '')
            self.assertEqual(backend.calls, [(path, 'Bearer ' + KEY, None) for path in backend.answers])
            for status, body, expected in (
                (302, b'private-marker', 'Сервис недоступен'),
                (401, b'private-marker', 'Доступ к API отклонён'),
                (200, b'{"state":"ok","available":1,"available":2}', 'Некорректный ответ'),
                (200, json.dumps(dict(health, available=True)).encode(), 'Некорректный ответ'),
                (200, json.dumps(dict(health, reader_state='missing')).encode(), 'Публикации пока нет'),
                (200, json.dumps(dict(health, state='error', reader_state='broken')).encode(), 'Ошибка чтения'),
            ):
                backend.answers['/v1/health'] = status, body
                self.panel.refresh_at = 0
                html = self.request()
                self.assertIn(expected, html)
                self.assertNotIn('Доступно сейчас', html)
            self.assertEqual(len(backend.calls), 8)
            self.assertEqual(logs.getvalue(), '')

    def test_untrusted_certificate_stops_before_authorization(self):
        backend = HTTPServer((LOCAL, 0), Stub)
        backend.calls = []
        (self.home / 'workbench-ca.pem').write_bytes(pem(issue('Unrelated test issuer')))
        self.launch(backend)
        with patch.object(panel, 'SUPERVISOR', LOCAL):
            self.assertIn('Проверьте HTTPS и сертификат', self.request())
        self.assertEqual(backend.calls, [])

    def test_package_and_fixed_destination(self):
        config = workspace_yaml.loads_yaml((APP / 'config.yaml').read_text())
        self.assertTrue(config['ingress'] and config['panel_admin'])
        self.assertEqual(config['ingress_port'], 8099)
        self.assertFalse(set(config) & {'ports', 'host_network', 'privileged', 'hassio_api', 'homeassistant_api'})
        self.assertEqual(set(config['schema']), {'workbench_ipv4', 'port', 'minimum'})
        self.assertIn('/opt/proxy_workbench/panel.py', (APP / 'Dockerfile').read_text())
        for address in ('https://example.invalid', '127.0.0.1', 'localhost', '8.8.8.8', '169.254.169.254',
                        '172.30.32.2', '192.168.0.1:8765', '10.0.0.1/health', 12345):
            self.options.write_text(json.dumps(dict(workbench_ipv4=address, **config['options'])))
            with self.subTest(address=address), self.assertRaises(ValueError):
                panel.configure(self.options, self.home)
