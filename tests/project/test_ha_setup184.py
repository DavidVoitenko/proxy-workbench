"""Installation checks through the add-on HTTP listener and disposable TLS fixtures."""
from contextlib import closing
import http.client
from http.server import HTTPServer
import json
import os
import time
import unittest
from unittest.mock import patch

from tests.proxies.export import test_home_assistant135 as fixtures, test_home_assistant153 as addon

panel, LOCAL, HOST = fixtures.panel, fixtures.LOCAL, fixtures.HOST
JOB, POOL = 'job-0123456789abcdef', 'pool-marker'
JOBS_PATH, POOL_PATH = f'/v1/jobs/progress?ids={JOB}', f'/v1/pools/{POOL}/status'


class Setup(unittest.TestCase):
    request = fixtures.HomeAssistantPanel.request
    addon = addon.Addon.addon

    def setUp(self):
        addon.Addon.setUp(self)
        self.enterContext(patch.dict(os.environ, WORKBENCH_CORE_EVENTS='', SUPERVISOR_TOKEN=''))
        self.watch = self.home / 'watch.json'
        self.options.write_text(json.dumps(dict(port=8765, minimum=5)))

    def test_container_probe_uses_only_fixed_endpoint(self):
        docker = (fixtures.APP / 'Dockerfile').read_text()
        line = next(line for line in docker.splitlines() if line.startswith('HEALTHCHECK '))
        self.assertEqual(json.loads(line.split(' CMD ')[1]),
                         ['python3', '-I', '-B', '/opt/proxy_workbench/panel.py', '--healthcheck'])
        self.options.write_text('{bad-marker')
        with self.addon(), patch.object(panel, 'SUPERVISOR', '172.30.32.2'):
            self.enterContext(patch.object(panel, 'INGRESS_PORT', self.panel.server_address[1]))
            with patch.object(panel, '_read') as read, patch.object(panel, '_get') as get:
                self.assertTrue(panel.healthcheck())
                with closing(http.client.HTTPConnection(LOCAL, panel.INGRESS_PORT, timeout=3)) as client:
                    client.request('GET', '/healthz', headers={'Cookie': 'private-marker'})
                    with client.getresponse() as response:
                        self.assertEqual(response.status, 200)
                        self.assertEqual(response.getheader('Cache-Control'), 'no-store')
                        self.assertEqual(response.read(), b'ok\n')
                for path in ('/', '/healthz?id=marker', '//healthz', '/config/workbench.key'):
                    with self.subTest(path=path), self.assertRaises((ConnectionError, http.client.RemoteDisconnected)):
                        self.request(path)
                self.assertIsNone(self.panel.summary)
                read.assert_not_called()
                get.assert_not_called()
        self.assertFalse(panel.healthcheck())

    def test_invalid_source_still_serves_panel_no_network_or_fallback(self):
        self.enterContext(patch.object(panel, '_get', side_effect=AssertionError))
        (self.home / 'snapshot.json').write_text(json.dumps(dict(
            status='snapshot', available=41, depth=1, capacity=8, sampled_at=int(time.time()))))
        for port, key, ca, hint in (
                (False, fixtures.KEY, 'marker', 'Проверьте адрес, порт и минимум'),
                (8765, 'bad marker', 'marker', 'Проверьте workbench.key'),
                (8765, fixtures.KEY, 'marker', 'Проверьте workbench-ca.pem')):
            self.options.write_text(json.dumps(dict(workbench_ipv4=HOST, port=port, minimum=5)))
            (self.home / 'workbench.key').write_text(key)
            (self.home / 'workbench-ca.pem').write_text(ca)
            with self.subTest(hint=hint), self.addon():
                page = self.request()
                self.assertIn('Проверка установки', page)
                self.assertIn('Панель</dt><dd>Работает', page)
                self.assertIn(hint, page)
                self.assertIn('API</dt><dd>Не проверен', page)
                self.assertNotIn('Доступно на момент снимка', page)
                self.assertEqual(self.request('/healthz?probe=marker', 404), '')

    def test_snapshot_diagnostics_without_watch_or_network(self):
        self.watch.write_text(json.dumps(dict(jobs=[JOB], pool=POOL, events=True)))
        path = self.home / 'snapshot.json'
        with patch.object(panel, '_get') as get, patch.object(panel, '_event') as event, self.addon():
            self.assertIn('Снимок</dt><dd>Нет файла', self.request())
            for age, expected in ((-3600, 'Ошибка чтения'), (0, 'Актуален'), (3601, 'Устарел')):
                path.write_text(json.dumps(dict(status='snapshot', available=7, depth=1,
                                                capacity=8, sampled_at=int(time.time()) - age)))
                page = self.request()
                self.assertIn('Настройки снимка</dt><dd>Приняты', page)
                self.assertIn('Снимок</dt><dd>' + expected, page)
                self.assertIn('События</dt><dd>Выключены', page)
                self.assertEqual('Доступно на момент снимка' in page, age == 0)
            get.assert_not_called()
            event.assert_not_called()

    def test_https_independent_source_checks_and_event_authorization(self):
        backend = HTTPServer((LOCAL, 0), fixtures.Stub)
        backend.socket = self.tls.wrap_socket(backend.socket, server_side=True)
        backend.calls = []
        progress = dict(total=1, finished=1, unfinished=0)
        batch = dict(requested=1, visible=1, totals=progress,
                     items=[dict(id=JOB, state='succeeded', status=200, progress=progress)])
        pool = dict(pool_id=POOL, collection_kind='private', desired=1, minimum=1, served=1, shortfall=0)
        backend.answers = {
            '/v1/health': (200, b'{"state":"ok","reader_state":"ok","available":1}'),
            '/v1/queue': (200, b'{"depth":1,"capacity":8}'),
            JOBS_PATH: (200, json.dumps(batch).encode()),
            POOL_PATH: (200, json.dumps(pool).encode()),
        }
        self.enterContext(addon.running(backend))
        self.options.write_text(json.dumps(dict(workbench_ipv4=HOST, port=backend.server_port, minimum=5)))
        tls_init = http.client.HTTPSConnection.__init__

        def loopback(connection, host, *args, **kwargs):
            self.assertEqual(host, HOST)
            tls_init(connection, LOCAL, *args, **kwargs)

        self.enterContext(patch.object(http.client.HTTPSConnection, '__init__', loopback))
        self.watch.write_text('{"jobs":"bad-marker"}')
        with self.addon():
            self.assertIn('Проверьте watch.json', self.request())
        self.watch.write_text(json.dumps(dict(jobs=[JOB], pool=POOL, events=True)))
        with self.addon(), patch.object(panel, 'INGRESS_PORT', self.panel.server_address[1]):
            deadline = time.monotonic() + 5
            while not self.state.exists() and time.monotonic() < deadline:
                time.sleep(.02)
            self.assertTrue(self.state.exists())
            first = self.request()
            self.assertIn('Настройки HTTPS</dt><dd>Приняты', first)
            self.assertIn('API</dt><dd>Доступен', first)
            self.assertIn('Личный пул</dt><dd>Доступен', first)
            self.assertIn('События</dt><dd>Нет разрешения', first)
            os.environ.update(WORKBENCH_CORE_EVENTS='1', SUPERVISOR_TOKEN='token-marker')
            calls = list(backend.calls)
            with patch.object(panel, '_event', side_effect=PermissionError) as send:
                self.assertTrue(panel.healthcheck())
                self.assertIn('События</dt><dd>Разрешены приложением', self.request())
                self.assertEqual(calls, backend.calls)
                send.assert_not_called()
                backend.answers[POOL_PATH] = (403, b'private-marker')
                self.panel.watch.poll()
                failed = self.request()
                self.assertIn('Личный пул</dt><dd>Проверьте пул и pools.read', failed)
                self.assertIn('Задания</dt><dd>Доступны', failed)
                self.assertIn('Ошибка отправки в Core', failed)
                self.assertNotIn('Нужно пополнить', failed)
                backend.answers[JOBS_PATH] = (403, b'private-marker')
                backend.answers[POOL_PATH] = (200, json.dumps(pool).encode())
                backend.answers['/v1/health'] = (401, b'private-marker')
                self.panel.watch.poll()
                self.panel.refresh_at = 0
                denied = self.request()
                self.assertIn('API</dt><dd>Проверьте ключ и read.status', denied)
                self.assertIn('Задания</dt><dd>Проверьте задания и jobs.read', denied)
                self.assertIn('Личный пул</dt><dd>Доступен', denied)
                self.assertTrue(panel.healthcheck())
            for html in (first, failed, denied):
                self.assertNotIn(JOB, html)
            self.assertTrue(all(auth == 'Bearer ' + fixtures.KEY and cookie is None
                                for _, auth, cookie in backend.calls))
