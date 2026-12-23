"""Simulated Windows IP Helper events through Desktop and loopback HTTP."""
import ctypes as ct
import queue
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.desktop import host as desktop, windows_events as windows
from tests.project import test_portal178
from tests.vpn import test_vpn_wake as wake
from tests.desktop import test_windows_events171 as fixture


class WindowsPortalTests(unittest.TestCase):
    post = wake.DesktopDeliveryTests.post
    stopped = wake.DesktopDeliveryTests.stopped
    held = test_portal178.LinuxPortalTests.held
    await_event = fixture.WindowsDesktopTests.await_event

    def start(self, level, *, subscribe=True):
        wake.DesktopDeliveryTests.setUp(self)
        self.route = self.enterContext(patch.object(desktop, 'network_fingerprint', return_value=('192.0.2.9',)))
        self.events = queue.Queue()
        self.level, self.error = level, 0
        self.registered = threading.Event()
        self.os = fixture.FakeWindows(self)
        self.os.ip_api.GetNetworkConnectivityHint = Mock(side_effect=self.read)
        self.os.ip_api.NotifyNetworkConnectivityHintChange = Mock(
            side_effect=self.register if subscribe else None, return_value=0 if subscribe else 5)
        self.host = desktop.DesktopHost(self.observer.on_network.__self__.layout, platform='win32', tray=False)
        self.host.tick_after_wake = Mock(return_value={})
        self.addCleanup(self.host.release)
        self.host.start_platform()
        self.assertTrue(self.registered.wait(3))
        self.observer = self.host.observer
        self.host.adopt(SimpleNamespace(app=self.app, server_port=0))

        def journal(layout, name, **details):
            if name in ('platform.sleep', 'platform.wake', 'platform.network'):
                self.events.put((name, details))

        desktop.journal.side_effect = journal

    def register(self, callback, context, initial, handle):
        self.callback = callback
        handle._obj.value = 14
        return 0

    def read(self, pointer):
        pointer._obj.ConnectivityLevel = self.level
        if self.os.ip_api.NotifyNetworkConnectivityHintChange.called:
            self.registered.set()
        return self.error

    def signal(self, level, *, reported=None):
        self.level = level
        self.callback(None, windows._ConnectivityHint(level if reported is None else reported, 9, 1, 1, 1))

    def test_startup_portal_and_route_loss_require_confirmed_full_access(self):
        self.start(4)
        self.assertEqual(ct.sizeof(windows._ConnectivityHint), 12)
        args = self.os.ip_api.NotifyNetworkConnectivityHintChange.call_args.args
        self.assertEqual(args[1:3], (None, False))
        revision = self.held('captive_portal')
        for action in ('renew', 'invite', 'reach-issue', 'restore-issue'):
            request = dict(action=action, confirm=True, delivery_revision=revision)
            self.assertEqual(self.post(request, 400)['code'], 'captive_portal')
        self.signal(2)
        self.await_event('network')
        self.held('network_limited')
        self.signal(0, reported=3)  # A delayed callback alone cannot clear a pause.
        self.await_event('network')
        self.held('network_unsettled')
        self.route.return_value = ()
        self.observer._poll()
        self.await_event('network')
        self.signal(3)
        self.await_event('network')
        stale = self.held('network_unsettled')
        self.route.return_value = ('192.0.2.9',)
        self.os.route(None, 123, 1)
        self.await_event('network')
        status = self.post({'action': 'wake-status'})
        self.assertEqual(status['network_blockers'], [])
        self.assertEqual(self.post(dict(self.issue, delivery_revision=stale), 409)['code'], 'preview_expired')
        request = dict(self.issue, delivery_revision=status['delivery']['revision'])
        self.assertEqual(self.post(dict(request, confirm=False), 400)['code'], 'confirmation_required')
        self.assertEqual(self.reader.get(self.post(request)['url']).status_code, 200)
        self.observer.stop()
        self.assertCountEqual(self.os.cancelled, [11, 12, 13, 14])
        self.signal(4)
        self.assertTrue(self.events.empty())

    def test_portal_in_burst_and_read_error_do_not_revive_a_link(self):
        self.start(3)
        old = self.post(self.issue)['url']
        adapter = self.observer._windows_events
        with adapter._changed:
            self.signal(4)
            self.error = 5
            self.signal(3)
        self.assertEqual(self.await_event('network')['status'], 'captive_portal')
        self.assertEqual(self.await_event('network')['status'], 'network_unsettled')
        self.stopped(old, 'network')
        self.held('network_unsettled')
        self.os.power(None, 4, None)
        self.os.power(None, 18, None)
        self.await_event('sleep')
        self.await_event('wake')
        self.held('network_unsettled')
        self.error = 0
        self.os.interface(None, 456, 0)
        self.assertEqual(self.await_event('network')['source'], 'path')
        self.await_event('network')
        self.stopped(old, 'network')
        review = self.post({'action': 'restore-status'})
        entry, = review['entries']
        self.assertTrue(entry['can_resume'])
        request = dict(self.issue, action='restore-issue', selection=entry['resumable_selection'],
                       entry_id=entry['entry_id'], restore_revision=entry['restore_revision'],
                       delivery_revision=review['delivery']['revision'])
        replacement = self.post(request)
        self.assertFalse(replacement['reused_token'] or replacement['auto_activated'])
        self.assertNotEqual(old, replacement['url'])
        self.assertEqual(self.reader.get(replacement['url']).status_code, 200)

    def test_unknown_startup_and_missing_callback_registration_use_periodic_reads(self):
        self.enterContext(patch.object(windows, '_HINT_INTERVAL_S', .05))
        self.start(0, subscribe=False)
        self.held('network_unsettled')
        self.level = 2
        self.await_event('network')
        self.held('network_limited')
        self.level = 3
        self.await_event('network')
        self.assertFalse(self.post({'action': 'wake-status'})['network_blockers'])
        self.assertFalse(self.post({'action': 'status'})['devices']['listening'])
