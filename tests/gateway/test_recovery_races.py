"""A worker exits during close. Real lifecycle locks and loop, no listener or database."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import errno
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, Mock, patch

from proxy_workbench.gateway import server as gateway, recovery as gateway_recovery
from proxy_workbench.web import app as gui


class RecoveryRaceTests(unittest.TestCase):
    def setUp(self):
        self.background_close = gateway.Background.close
        busy = OSError(errno.EADDRINUSE, 'fixture')
        self.open_port = self.enterContext(patch.object(gateway, 'Background', side_effect=busy))
        app = self.app = gui.App.__new__(gui.App)
        app.mutex = threading.RLock()
        app.live_state = Mock()
        app.gateway_bind = dict(host='127.0.0.1', port=18898)
        app.gateway_token = 'fixture'
        app.data = MagicMock()
        app.gateway_binding = Mock()
        self.watch = app._gateway_watch = threading.Event()

        loop = asyncio.new_event_loop()
        ready = threading.Event()
        loop.call_soon(ready.set)
        worker = threading.Thread(target=loop.run_forever, daemon=True)
        self.runner = app.gateway = SimpleNamespace(
            loop=loop, thread=worker, server=Mock(), close=self.exit_worker, _closed=False,
            gateway=SimpleNamespace(shutdown=AsyncMock(return_value={'drained': 0})),
            port=app.gateway_bind['port'], lan=False, shutdown_report=None,
        )
        worker.start()
        self.addCleanup(self.cleanup_loop)
        self.assertTrue(ready.wait(3))

    def exit_worker(self):
        # The worker exits between close_runner's liveness check and the
        # normal close acknowledgement. Background.close leaves _closed false.
        self.runner.loop.call_soon_threadsafe(self.runner.loop.stop)
        self.runner.thread.join(3)
        self.assertFalse(self.runner.thread.is_alive())

    def cleanup_loop(self):
        if self.runner.thread.is_alive():
            self.exit_worker()
        if not self.runner.loop.is_closed():
            self.runner.loop.close()

    def assert_released(self):
        self.assertTrue(self.runner._closed)
        self.assertTrue(self.runner.loop.is_closed())
        self.runner.server.close.assert_called_once_with()
        self.runner.gateway.shutdown.assert_awaited_once_with()
        self.assertTrue(self.watch.is_set())
        self.assertIsNone(self.app._gateway_watch)
        self.assertIsNone(self.app.gateway)

    def test_owner_stop_retires_worker_before_concurrent_wake_and_network(self):
        ready = threading.Barrier(3, timeout=3)

        def notify(callback):
            expected = self.app.gateway
            ready.wait()
            gateway_recovery.recover_current(self.app, expected, callback)

        with ThreadPoolExecutor(max_workers=2) as pool:
            with self.app.mutex:
                wake = pool.submit(notify, self.app.gateway_woke)
                change = pool.submit(notify, self.app.gateway_network_changed)
                ready.wait()
                result = self.app.stop_gateway()
            wake.result(timeout=3)
            change.result(timeout=3)
        self.assertTrue(result['stopped'])
        self.assert_released()
        self.open_port.assert_not_called()
        self.assertIsNone(self.app._gateway_recovery)

    def test_shutdown_cleans_the_worker_even_when_close_loses_its_acknowledgement(self):
        app = self.app
        app._job_runner = app._key_manager = app._wait_thread = app.process = None
        app._publication_lock = threading.Lock()
        app.instance_lock = Mock()
        app.stop = Mock()
        # This fixture constructs the app without __init__. Give close()
        # a real pending queue, including one row waiting for the worker.
        queue = app._pending_rechecks = gui.gui_rechecks.PendingRechecks()
        queue.job = 'local-scan'
        queue.items['http://192.0.2.1:8080'] = b'fixture'
        app.close()
        self.assertEqual(queue.items, {})
        self.assertEqual(queue.summary()['skipped'], 1)
        self.assert_released()
        self.open_port.assert_not_called()
        app.instance_lock.close.assert_called_once_with()

    @patch.object(gateway_recovery, 'REBIND_SECONDS', 0)
    def test_lost_port_during_recovery_reports_occupied_once_instead_of_stalled(self):
        self.app.gateway_woke()
        self.assertEqual(self.app._gateway_recovery['code'], 'occupied')
        self.app.gateway_network_changed()
        self.assert_released()
        self.open_port.assert_called_once()
        self.assertEqual(self.open_port.call_args.args[1:], ('127.0.0.1', 18898))
        self.assertEqual(self.app._gateway_recovery['code'], 'occupied')

    def test_close_posted_just_after_worker_exit_does_not_leave_an_orphan_task(self):
        queued = []
        submit = asyncio.run_coroutine_threadsafe

        def lose_worker(coroutine, loop):
            self.exit_worker()
            queued.append(submit(coroutine, loop))
            # Model the normal bounded wait expiring without sleeping five seconds.
            return Mock(result=Mock(side_effect=TimeoutError))

        runner = self.runner
        runner.server.gateway = runner.gateway
        runner.close = lambda: self.background_close(runner)
        # Use the actual shutdown coroutine, never the constructor or a listener.
        with patch.object(asyncio, 'run_coroutine_threadsafe', lose_worker):
            self.app.stop_gateway()
        self.assert_released()
        self.assertEqual(len(queued), 1)
        self.assertTrue(queued[0].done())

    def test_completed_shutdown_is_not_replayed_when_only_the_join_was_late(self):
        def finish_during_join():
            self.runner.shutdown_report = {'drained': 3}
            self.exit_worker()

        self.runner.close = finish_during_join
        self.app.stop_gateway()
        self.assertEqual(self.runner.shutdown_report, {'drained': 3})
        self.runner.gateway.shutdown.assert_not_awaited()
        self.assertTrue(self.runner.loop.is_closed())
        self.assertTrue(self.watch.is_set())
        self.assertIsNone(self.app.gateway)

    def test_still_live_worker_keeps_ownership_and_blocks_replacement(self):
        self.runner.close = Mock()
        self.app.gateway_woke()
        self.assertIs(self.app.gateway, self.runner)
        self.assertFalse(self.watch.is_set())
        self.assertEqual(self.app._gateway_recovery['code'], 'stalled')
        self.runner.server.close.assert_not_called()
        self.runner.gateway.shutdown.assert_not_awaited()
        self.open_port.assert_not_called()
