"""Start the add-on with real Workbench storage, ephemeral TLS and a local Core event sink."""
from contextlib import ExitStack, contextmanager, redirect_stderr, redirect_stdout
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
import os
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from proxy_workbench.base import admission as core
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.gateway.rotation import pools
from tests.proxies.export import test_home_assistant135 as fixtures

panel, LOCAL, HOST = fixtures.panel, fixtures.LOCAL, fixtures.HOST


class Events(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        if (self.path != '/core/api/events/proxy_workbench_attention'
                or self.headers.get('Host') != 'supervisor'
                or self.headers.get('Authorization') != 'Bearer supervisor-marker'
                or self.headers.get_content_type() != 'application/json'):
            self.send_error(403)
            return
        self.server.events.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
        self.send_response(200)
        self.end_headers()


@contextmanager
def running(service):
    with service:
        thread = threading.Thread(target=service.serve_forever, args=(.02,), daemon=True)
        thread.start()
        try:
            yield service
        finally:
            service.shutdown()
            thread.join(3)


class Addon(unittest.TestCase):
    request = fixtures.HomeAssistantPanel.request

    def setUp(self):
        fixtures.HomeAssistantPanel.setUp(self)
        self.data = self.home / 'data'
        self.data.mkdir()
        self.options = self.data / 'options.json'
        self.state = self.data / 'workbench-watch.json'
        self.root = self.home / 'workbench'
        self.root.mkdir()
        self.enterContext(patch.object(panel, 'SUPERVISOR', LOCAL))

    def backend(self, port=0):
        service = api.make_api_server(self.root, host=LOCAL, port=port)
        service.socket = self.tls.wrap_socket(service.socket, server_side=True)
        return running(service)

    def publish(self, count):
        now = time.time()
        rows = [dict(proxy=f'http://192.0.2.{i + 1}:8080', checked_at=now - 60, valid_until=now + 600)
                for i in range(count)]
        artifact = exportsvc.write_snapshot(self.root / 'exports', rows, now=now,
                                            scope=exportsvc.ExportScope(core.Scope('fixture', 'fixture', 1)),
                                            options=exportsvc.ExportOptions(readonly=False))
        exportsvc.publish(artifact, self.root / 'exports', confirm=True)

    @contextmanager
    def addon(self):
        # Same startup and serve_forever as the image, with both mount points
        # under TemporaryDirectory and the Ingress listener bound to loopback.
        with panel.application(self.data, self.home, (LOCAL, 0)) as app, running(app):
            self.panel = app
            yield

    def wait_record(self, state, **metrics):
        # The atomic write follows both the background read and the event response.
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                record = json.loads(self.state.read_text())
            except (FileNotFoundError, PermissionError):  # Windows locks the file while it is being replaced.
                record = None
            if record:
                if (record['sent'] == state
                        and all(record['metrics'].get(k) == v for k, v in metrics.items())):
                    return record
            time.sleep(.02)
        self.fail(f'No completed poll for {state} with the expected counters')

    def test_live_refresh_outage_restart_and_recovery(self):
        conn, _ = db.open_db(self.root / db.DB_FILENAME)
        self.addCleanup(conn.close)
        collection = db.create_collection(conn, 'private-marker', kind='private')
        pool = 'personal-marker'
        store = pools.PoolStore(conn)
        store.create(pool, collection_id=collection, profile_id='private-marker', desired=2)
        queue = jobs.JobStore(conn)
        job = queue.submit('check', jobs.Scope(collection, 'private-marker', 1), [jobs.QueueItem('item-marker')])
        keys = api.key_manager(self.root)
        self.addCleanup(keys.conn.close)
        actor = keys.authenticate(keys.bootstrap_admin(local_trusted=True).secret)
        key = keys.create(actor=actor, name='panel', permissions=('read.status', 'jobs.read', 'pools.read'),
                          scope={'collections': [collection], 'pools': [pool]})
        (self.home / 'workbench.key').write_text(key.secret + '\n')
        (self.home / 'watch.json').write_text(json.dumps(dict(jobs=[job.id], pool=pool, events=True)))
        self.publish(1)
        sink = self.enterContext(running(HTTPServer((LOCAL, 0), Events)))
        sink.events = []
        self.enterContext(patch.dict(os.environ, WORKBENCH_CORE_EVENTS='1', SUPERVISOR_TOKEN='supervisor-marker'))
        self.enterContext(patch.multiple(panel, POLL_SECONDS=.1, SUPERVISOR_PORT=sink.server_port))
        tls_init = http.client.HTTPSConnection.__init__
        outage = threading.Event()

        def loopback(connection, host, *args, **kwargs):
            self.assertEqual(host, HOST)
            if outage.is_set():
                # Avoid ~2s per-connect loopback refusal delays on Windows during outage.
                kwargs['timeout'] = .25
            tls_init(connection, LOCAL, *args, **kwargs)

        self.enterContext(patch.object(http.client.HTTPSConnection, '__init__', loopback))
        logs = io.StringIO()
        self.enterContext(redirect_stderr(logs))
        self.enterContext(redirect_stdout(logs))
        active = self.enterContext(ExitStack())
        with self.backend() as service:
            port = service.server_port
            self.options.write_text(json.dumps(dict(workbench_ipv4=HOST, port=port, minimum=3)))
            active.enter_context(self.addon())
            self.wait_record('attention', shortfall=2, queued=1)
            first = self.request()
            self.assertIn('Доступно сейчас</dt><dd>1', first)
            self.assertIn('Нужно пополнить</dt><dd>2', first)
            self.assertIn('Ожидают запуска</dt><dd>1', first)
            queue.pause(job.id)
            store.set_target(pool, desired=3)
            self.publish(4)
            self.wait_record('attention', shortfall=3, paused=1)
            # A second background sample must be visible despite the overview cache.
            changed = self.request()
            self.assertIn('Нужно пополнить</dt><dd>3', changed)
            self.panel.refresh_at = 0
            fresh = self.request()
            self.assertIn('Доступно сейчас</dt><dd>4', fresh)
            self.assertIn('Минимум достигнут', fresh)
            self.assertEqual(fresh.count('На паузе</dt><dd>1'), 2)
            outage.set()
        saved = self.wait_record('unavailable')
        self.panel.refresh_at = 0
        down = self.request()
        self.assertIn('Сервис недоступен', down)
        self.assertIn('Нет новых данных', down)
        self.assertNotIn('Доступно сейчас', down)
        self.assertNotIn('Нужно пополнить', down)
        active.close()
        active.enter_context(self.addon())
        restored = self.request()
        stamp = time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime(saved['at']))
        self.assertIn('Последний полный запрос</dt><dd>' + stamp, restored)
        self.assertNotIn('Нужно пополнить', restored)
        queue.resume(job.id)
        store.set_target(pool, desired=0)
        self.enterContext(self.backend(port))
        outage.clear()
        self.wait_record('ok', queued=1, shortfall=0)
        self.panel.refresh_at = 0
        recovered = self.request()
        self.assertIn('Нехватки нет', recovered)
        self.assertIn('Нужно пополнить</dt><dd>0', recovered)
        self.assertIn('Доступно сейчас</dt><dd>4', recovered)
        active.close()
        self.assertEqual([e['state'] for e in sink.events], ['attention', 'unavailable', 'ok'])
        self.assertEqual(set(sink.events[1]), {'state', 'sampled_at'})
        for output in (first, changed, fresh, down, restored, recovered, logs.getvalue(), self.state.read_text(),
                       json.dumps(sink.events)):
            self.assertFalse(any(value in output for value in (key.secret, job.id, collection, 'marker', HOST)))

    def test_snapshot_replacement_expiry_and_no_https_fallback(self):
        self.options.write_text(json.dumps(dict(port=8765, minimum=3)))
        path = self.home / 'snapshot.json'
        snapshot = dict(status='snapshot', available=2, depth=1, capacity=8, sampled_at=int(time.time()))
        with self.addon():
            self.assertIn('Добавьте snapshot.json', self.request())
            path.write_text(json.dumps(snapshot))
            self.assertIn('Не хватало</dt><dd>1', self.request())
            path.write_text(json.dumps(dict(snapshot, sampled_at=snapshot['sampled_at'] - 3601)))
            expired = self.request()
            self.assertIn('Снимок устарел', expired)
            self.assertNotIn('Доступно на момент снимка', expired)
            path.write_text(json.dumps(dict(snapshot, available=4)))
            self.assertIn('Доступно на момент снимка</dt><dd>4', self.request())
        self.options.write_text(json.dumps(dict(workbench_ipv4=HOST, port=8765, minimum=3)))
        (self.home / 'workbench.key').unlink()
        with self.addon():
            html = self.request()
            self.assertIn('Проверьте настройки и файл ключа', html)
            self.assertNotIn('Доступно на момент снимка', html)
