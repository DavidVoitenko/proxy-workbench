"""Desktop recovery callbacks delayed across owner actions, with no listeners."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import errno
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.gateway import server as gateway, recovery as gateway_recovery
from proxy_workbench.web import app as gui


PORT, FREE = 18898, 18899
LOCAL, LAN = '127.0.0.1', '192.168.11.8'


class GatewayRecoveryRaces(unittest.TestCase):
    def setUp(self):
        self.opened, self.busy = [], set()
        self.app = app = gui.App.__new__(gui.App)
        app.mutex = threading.RLock()
        app.data = Path(self.enterContext(tempfile.TemporaryDirectory()))     # no saved rotation in it
        app.live_state = Mock()
        app.gateway = None
        app.gateway_bind = {'host': LOCAL, 'port': PORT}
        app.gateway_token = 'fixture-local'
        app.gateway_binding = Mock(return_value='original')
        app.gateway_state = lambda: {'address': f'{LOCAL}:{app.gateway.port}'}
        app._gateway_addresses = lambda: (LAN,)
        self.host = SimpleNamespace(app=app, layout=object(), platform_state={}, _network_reports=1,
                                    _wake_lock=threading.Lock(), tick_after_wake=Mock(return_value={}))
        self.enterContext(patch.object(desktop, 'journal'))
        self.enterContext(patch.object(desktop, 'close_job_sleeps', return_value={}))
        self.enterContext(patch.object(gateway, 'Background', self.listen))
        self.enterContext(patch.object(gateway, 'new_gateway_token', return_value='fixture-lan'))
        self.enterContext(patch.object(gui, 'secrets', SimpleNamespace(token_urlsafe=lambda n: 'fixture-preview')))
        self.enterContext(patch.object(gui, 'threading', SimpleNamespace(Event=threading.Event, Thread=Mock())))

    def listen(self, data, host, port, *, token, binding, lan, interface):
        self.opened.append((interface or host, port, binding))
        if port in self.busy:
            raise OSError(errno.EADDRINUSE, 'fixture')
        runner = SimpleNamespace(port=port or FREE, lan=lan, token=token, _closed=False)
        runner.close = lambda: setattr(runner, '_closed', True)
        return runner

    def wake(self):
        desktop.DesktopHost.on_wake(self.host, slept_s=180)

    def network(self):
        desktop.DesktopHost.on_network(self.host, current=[LAN])

    @contextmanager
    def delay(self, event):
        # Hold a real lifecycle lock until the worker reaches it. The owner
        # can still change a listener under the GUI's reentrant lock.
        obj, field = (self.host, '_wake_lock') if event == self.wake else (self.app, 'mutex')
        lock = getattr(obj, field)
        waiting = threading.Event()

        @contextmanager
        def observed():
            waiting.set()
            with lock:
                yield

        with ThreadPoolExecutor(max_workers=1) as pool:
            with lock:
                with patch.object(obj, field, observed()):
                    future = pool.submit(event)
                    self.assertTrue(waiting.wait(3))
                yield
            future.result(timeout=3)

    def test_old_wake_cannot_close_a_manually_replaced_listener(self):
        self.app.start_gateway()
        with self.delay(self.wake):
            self.app.stop_gateway()
            self.app.gateway_binding.return_value = 'new'
            self.app.start_gateway()
            replacement = self.app.gateway
        self.assertIs(self.app.gateway, replacement)
        self.assertFalse(replacement._closed)
        self.assertEqual(self.opened, [(LOCAL, PORT, 'original'), (LOCAL, PORT, 'new')])
        self.host.tick_after_wake.assert_called_once_with()

    def test_waiting_network_event_cannot_restart_a_new_listener(self):
        self.app.start_gateway()
        with self.delay(self.network):
            self.app.stop_gateway()
            self.app.start_gateway()
            replacement = self.app.gateway
        self.assertIs(self.app.gateway, replacement)
        self.assertEqual(len(self.opened), 2)
        self.assertEqual(self.host.platform_state['network'], [LAN])

    def test_owner_stop_and_obsolete_watch_cannot_be_undone(self):
        self.app.start_gateway()
        watch = self.app._gateway_watch
        with self.delay(self.wake):
            self.app.stop_gateway()
        self.app._restart_gateway('failure', watch)
        self.assertIsNone(self.app.gateway)
        self.assertEqual(len(self.opened), 1)

    def test_old_wake_does_not_drop_the_port_chosen_after_a_failed_start(self):
        self.busy.add(PORT)
        with self.assertRaises(ValueError):
            self.app.start_gateway()
        with self.delay(self.wake):
            self.app.recover_gateway(dict(port=PORT, free_port=True))
            replacement = self.app.gateway
            self.busy.add(FREE)
        self.assertIs(self.app.gateway, replacement)
        self.assertEqual(self.opened, [(LOCAL, PORT, 'original'), (LOCAL, 0, 'original')])
        self.assertIsNone(self.app._gateway_recovery)

    def test_waiting_network_event_still_revokes_a_lan_grant(self):
        self.app.start_gateway()
        with self.delay(self.network):
            confirmation = self.app.preview_gateway_lan()['confirmation']
            self.app.toggle_gateway_lan(dict(enabled=True, confirmation=confirmation))
            lan = self.app.gateway
        self.assertTrue(lan._closed)
        self.assertFalse(self.app.gateway.lan)
        self.assertEqual(self.app.gateway.token, 'fixture-local')
        self.assertEqual([host for host, _, _ in self.opened], [LOCAL, LAN, LOCAL])

    @patch.object(gateway_recovery, 'REBIND_SECONDS', 0)
    def test_repeated_wake_and_failed_lan_recovery_never_restore_sharing(self):
        self.app.start_gateway()
        self.wake()
        self.wake()
        self.assertEqual(len(self.opened), 2)
        confirmation = self.app.preview_gateway_lan()['confirmation']
        self.app.toggle_gateway_lan(dict(enabled=True, confirmation=confirmation))
        lan = self.app.gateway
        self.busy.add(PORT)
        self.network()
        self.wake()
        self.assertTrue(lan._closed)
        self.assertIsNone(self.app.gateway)
        self.assertEqual(self.app._gateway_recovery['code'], 'occupied')
        self.busy.clear()
        self.app.recover_gateway(dict(port=PORT, free_port=False))
        self.assertFalse(self.app.gateway.lan)
        self.assertEqual(self.app.gateway.token, 'fixture-local')
        self.assertEqual([host for host, _, _ in self.opened], [LOCAL, LOCAL, LAN, LOCAL, LOCAL])
