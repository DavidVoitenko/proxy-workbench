"""Real desktop listener and port ownership, without a proxy or a network change."""
from concurrent.futures import ThreadPoolExecutor
import asyncio
import base64
from contextlib import closing
from pathlib import Path
import socket
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import httpx

from proxy_workbench.desktop import host as desktop
from proxy_workbench.gateway import server as gateway, recovery as gateway_recovery
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


HOST = '127.0.0.1'


class LiveGatewayRecovery(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.enterContext(patch.object(gateway_recovery, 'CHECK_INTERVAL', .04))
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        fixture = self.enterContext(closing(ServerFixture(home)))
        self.app, self.client = fixture.app, fixture.client
        self.app.personal._factory = lambda: None
        self.app.gateway_bind = dict(host=HOST, port=0)
        self.app.gateway_token = 'synthetic-local-gateway'
        self.local = self.enterContext(httpx.Client(trust_env=False, timeout=3))
        self.start()
        self.first = self.app.gateway
        self.port = self.first.port
        self.watch = self.app._gateway_watch

    def start(self):
        self.client.post('/api/gateway/start', json={}).raise_for_status()

    def stop(self):
        reply = self.client.post('/api/gateway/stop', json={})
        self.assertEqual(reply.status_code, 200)
        self.assertTrue(reply.json()['stopped'])

    def wait(self, condition):
        until = time.monotonic() + 6
        while time.monotonic() < until:
            if condition():
                return
            time.sleep(.01)
        self.fail('expected lifecycle transition did not complete')

    def notice(self, code):
        def received():
            with self.app.mutex:
                return (getattr(self.app, '_gateway_recovery', None) or {}).get('code') == code

        self.wait(received)
        notice = self.client.get('/api/state').json()['gateway_recovery']
        self.assertEqual((notice['code'], notice['port']), (code, self.port))
        self.assertNotIn(self.app.gateway_token, str(notice))

    def assert_replaced(self):
        current = self.app.gateway
        self.assertIsNot(current, self.first)
        self.assertTrue(self.watch.is_set())
        self.assertTrue(self.first.loop.is_closed())
        self.assertFalse(self.first.thread.is_alive())
        self.assertFalse(self.first.server.is_serving())
        self.assertEqual([s.getsockname() for s in current.server.sockets], [(HOST, self.port)])
        self.assertTrue(current.thread.is_alive())
        self.assertFalse(current.lan)
        address = f'http://{HOST}:{self.port}/status'
        self.assertEqual(self.local.get(address).status_code, 407)
        credentials = base64.b64encode(('workbench:' + self.first.token).encode()).decode()
        headers = {'Proxy-Authorization': 'Basic ' + credentials}
        self.assertEqual(self.local.get(address, headers=headers).status_code, 200)
        # A stale health report and another Start must not create another listener.
        self.app._restart_gateway('failure', self.watch)
        self.start()
        self.assertIs(self.app.gateway, current)

    def test_dead_loop_is_replaced_on_the_original_port(self):
        self.first.loop.call_soon_threadsafe(self.first.loop.stop)
        self.notice('failure')
        self.assert_replaced()

    def test_desktop_wake_and_network_change_share_one_replacement(self):
        host = SimpleNamespace(app=self.app, layout=object(), platform_state={}, _network_reports=1,
                               _wake_lock=threading.Lock(), tick_after_wake=Mock(return_value={}))
        with patch.object(desktop, 'journal'), patch.object(desktop, 'close_job_sleeps', return_value={}):
            desktop.DesktopHost.on_wake(host, slept_s=180)
            replacement = self.app.gateway
            desktop.DesktopHost.on_network(host, current=['synthetic-change'])
        host.tick_after_wake.assert_called_once_with()
        self.assertIs(self.app.gateway, replacement)
        self.notice('wake')
        self.assert_replaced()

    def test_one_desktop_resume_recovers_the_port_and_runs_only_one_overdue_check(self):
        from proxy_workbench.base.storage import db
        from proxy_workbench.proxies.jobs import runner as jobrunner, schedule as scheduler
        from proxy_workbench.proxies.checks import engine as proxytool
        from tests.proxies.checks.test_workbench import config
        from tests.support.workbench_support import add_candidate, store_profile

        home = self.app.data
        layout = desktop.resolve_layout({desktop.DATA_ENV: str(home)})
        host = desktop.DesktopHost(layout, tray=False)
        host.app = self.app
        bench = self.enterContext(proxytool.Workbench(home))
        store_profile(bench.conn, 'local-wake', dict(config(), attempts=1))
        (home / 'last-profile.txt').write_text('local-wake', encoding='utf-8')
        add_candidate(bench.conn, 'http://11.0.0.15:8080')
        timer = scheduler.Scheduler(bench.schedules(), power_reader=scheduler.PowerSignal.unknown)
        timer.add(dict(id='missed', interval_minutes=1, action='check', catch_up=True))
        now = time.time()
        bench.schedules().save_state('missed', scheduler.ScheduleState(
            activated_at=now - 1800, last_run_at=now - 610))
        bench.conn.commit()
        calls = []

        def client(proxy, settings):
            def answer(request):
                calls.append(proxy)
                return httpx.Response(200, content=b'healthy')
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        with patch.object(scheduler, 'read_system_signal', scheduler.PowerSignal.unknown), \
                patch.object(proxytool, 'proxy_client', client):
            report = host.on_wake(slept_s=610)
            key, = report['schedules']['submitted']
            replacement = self.app.gateway
            host.on_network(current=['synthetic-change'])
            self.assertIs(self.app.gateway, replacement)
            self.assertEqual(host.schedule_tick()['submitted'], [])
            result, = jobrunner.JobRunner(home).run_pending()
            self.assertEqual(result['job_id'], key)
            self.assertEqual(result['state'], 'succeeded', result)
            self.assertEqual(result['result']['passed'], 1)
            self.assertEqual(jobrunner.JobRunner(home).run_pending(), [])
            self.assertEqual(calls, ['http://11.0.0.15:8080'])
            run, = bench.schedules().recent_runs('missed')
            self.assertEqual(run['reason'], scheduler.REASON_COALESCED_SLEEP)
            self.assertEqual(bench.jobs().job(key).collection_id, db.PUBLIC_COLLECTION_ID)
        self.notice('wake')
        self.assert_replaced()

    def test_lost_listener_yields_to_another_owner_until_explicit_retry(self):
        closed = threading.Event()

        def release():
            self.first.server.close()
            closed.set()

        with socket.socket() as other:
            # The other application gets this address before recovery can bind.
            with self.app.mutex:
                self.first.loop.call_soon_threadsafe(release)
                self.assertTrue(closed.wait(3))
                other.bind((HOST, self.port))
                other.listen()
            self.notice('occupied')
            self.assertIsNone(self.app.gateway)
            retry = dict(port=self.port, free_port=False)
            self.assertEqual(self.client.post('/api/gateway/recover', json=retry).status_code, 400)
            self.assertIsNone(self.app.gateway)
            self.assertEqual(other.getsockname(), (HOST, self.port))
            other.setblocking(False)
            with self.assertRaises(BlockingIOError):
                other.accept()  # health checks never send credentials to a foreign server

        self.app.gateway_woke()
        self.assertIsNone(self.app.gateway)
        reply = self.client.post('/api/gateway/recover', json=retry)
        self.assertEqual(reply.json(), dict(port=self.port, address=f'{HOST}:{self.port}'))
        self.assert_replaced()
        self.assertEqual(self.client.post('/api/gateway/recover', json=retry).status_code, 400)

    def test_late_acknowledgment_after_stop_timeout_must_not_restore_gateway(self):
        entered, release = threading.Event(), threading.Event()

        def block():
            entered.set()
            release.wait(5)

        self.addCleanup(release.set)
        self.first.loop.call_soon_threadsafe(block)
        self.assertTrue(entered.wait(2))
        self.notice('stalled')
        with patch.object(gateway, 'BACKGROUND_CLOSE_TIMEOUT', .05):
            refused = self.client.post('/api/gateway/stop', json={})
            self.assertEqual(refused.status_code, 400)
            self.assertIs(self.app.gateway, self.first)
            release.set()
            self.wait(self.watch.is_set)
        self.assertTrue(self.client.get('/api/state').json()['gateway'] is None)
        self.app.gateway_woke()
        self.assertIsNone(self.app.gateway)
        self.start()
        self.assert_replaced()

    def test_owner_stop_during_wake_prevents_even_a_transient_rebind(self):
        closing, release = threading.Event(), threading.Event()
        close = self.first.close

        def delayed_close():
            closing.set()
            release.wait(5)
            close()

        with patch.object(self.first, 'close', delayed_close), \
                patch.object(self.app, '_open_gateway', wraps=self.app._open_gateway) as rebind, \
                ThreadPoolExecutor(max_workers=2) as pool:
            recovering = pool.submit(self.app.gateway_woke)
            self.assertTrue(closing.wait(2))
            stopping = pool.submit(self.stop)
            try:
                self.wait(lambda: getattr(self.first, '_owner_stopping', False))
            finally:
                release.set()
            recovering.result(timeout=3)
            stopping.result(timeout=3)
            rebind.assert_not_called()
        self.assertIsNone(self.app.gateway)
        self.app._restart_gateway('failure', self.watch)
        self.assertIsNone(self.app.gateway)
        self.start()
        self.assert_replaced()

    def test_failed_worker_launch_releases_its_already_bound_port_for_retry(self):
        created = []
        original_start = threading.Thread.start
        original_listen = gateway.Background._listen

        def listen(listener, *args, **kwargs):
            created.append(listener)
            return original_listen(listener, *args, **kwargs)

        def start(thread):
            if created and thread is getattr(created[0], 'thread', None):
                raise RuntimeError('synthetic thread creation failure')
            return original_start(thread)

        with patch.object(gateway.Background, '_listen', listen), patch.object(threading.Thread, 'start', start):
            self.app.gateway_woke()
        failed, = created
        try:
            self.notice('failed')
            self.assertIsNone(self.app.gateway)
            self.assertFalse(failed.server.is_serving())
            self.assertFalse(asyncio.all_tasks(failed.loop))
            self.assertTrue(failed.loop.is_closed())
            self.client.post('/api/gateway/recover', json=dict(port=self.port, free_port=False)).raise_for_status()
            self.assert_replaced()
        finally:
            if not failed.loop.is_closed():
                gateway_recovery.close_runner(failed)
