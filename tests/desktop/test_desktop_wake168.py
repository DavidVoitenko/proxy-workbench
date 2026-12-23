"""Desktop signals reach the loopback preview without a browser or host network."""
import os
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.vpn import wake as vpn_wake
from tests.vpn import test_vpn_wake as wake


class DesktopWakeTests(unittest.TestCase):
    # Reuse the offline socket guard, session-only access and real HTTP fixture.
    post = wake.DesktopDeliveryTests.post
    stopped = wake.DesktopDeliveryTests.stopped

    def setUp(self):
        wake.DesktopDeliveryTests.setUp(self)
        self.route = self.enterContext(patch.object(desktop, 'network_fingerprint', return_value=('192.0.2.9',)))
        self.host = desktop.DesktopHost(self.observer.on_network.__self__.layout, platform='darwin', tray=False)
        self.host.tick_after_wake = Mock(return_value={})
        self.host.status = Mock(return_value={'ok': True})
        # Drive only the timer ourselves. Keep the actual startup order.
        with patch.object(desktop.PlatformObserver, 'start'):
            self.host.start_platform()
        self.observer = self.host.observer
        self.server = SimpleNamespace(app=self.app, server_port=0)

    def poll(self, *addresses):
        self.route.return_value = addresses
        self.observer._poll()

    def status(self):
        return self.post({'action': 'wake-status'})

    def test_route_loss_and_return_without_any_native_helper(self):
        self.host.adopt(self.server)
        url = self.post(self.issue)['url']
        self.poll()
        offline = self.stopped(url, 'network')
        self.assertEqual(self.status()['network_blockers'], ['network_offline'])
        self.assertIsNone(self.post({'action': 'restore-status'})['entries'][0]['restore_revision'])
        self.poll()
        self.assertEqual(self.status()['delivery']['revision'], offline)

        self.poll('192.0.2.9')
        recovered = self.status()
        self.assertFalse(recovered['network_blockers'])
        self.assertNotEqual(recovered['delivery']['revision'], offline)
        self.assertFalse(self.post({'action': 'status'})['devices']['listening'])
        self.assertEqual(self.post(dict(self.issue, delivery_revision=offline), 409)['code'], 'preview_expired')
        review = self.post({'action': 'restore-status'})
        entry, = review['entries']
        self.assertTrue(entry['can_resume'])
        request = dict(self.issue, action='restore-issue', entry_id=entry['entry_id'],
                       restore_revision=entry['restore_revision'], delivery_revision=review['delivery']['revision'])
        self.poll('192.0.2.10')
        self.assertEqual(self.post(request, 409)['code'], 'preview_expired')
        self.assertFalse(self.post({'action': 'status'})['devices']['listening'])

    def test_startup_baseline_and_independent_native_and_route_holds(self):
        self.observer.native_event('network', {'status': 'requires_connection'})
        self.host.adopt(self.server)
        self.assertIsNone(self.status()['delivery']['revision'])
        self.assertEqual(self.status()['network_blockers'], ['network_offline'])
        self.poll()
        self.poll('192.0.2.7')
        self.assertEqual(self.status()['network_blockers'], ['network_offline'])
        self.poll()
        self.observer.native_event('network', {'status': 'satisfied'})
        self.assertEqual(self.status()['network_blockers'], ['network_offline'])
        self.poll('192.0.2.7')
        self.assertFalse(self.status()['network_blockers'])
        self.assertNotIn('192.0.2.', str(self.status()))

    def test_native_helper_protocol_short_sleep_and_path_switch(self):
        source = desktop.TRAY_HELPER_SOURCE
        self.assertIn('NSWorkspace.willSleepNotification', source)
        self.assertNotIn('NSWorkspace.screensDidSleepNotification', source)
        self.assertIn('path.usesInterfaceType', source)
        self.assertIn('path.status == .requiresConnection ? "requires_connection"', source)
        self.host.adopt(self.server)
        control = desktop.ControlServer(self.host.layout, self.host.handle,
                                        platform='win32' if os.name == 'nt' else 'darwin')
        self.addCleanup(control.stop)
        address = control.start()
        self.assertTrue(address)

        def send(name, **fields):
            self.assertIn(f'channel.emit(["event": "{name}",', source)
            answer = desktop.control_request(address, control.token, dict(event=name, **fields))
            self.assertTrue(answer.get('ok'), answer)

        self.poll('192.0.2.8')
        before = self.status()['delivery']['revision']
        url = self.post(dict(self.issue, delivery_revision=before))['url']
        send('network', status='satisfied')  # Baseline even after an address report.
        self.assertEqual(self.reader.get(url).status_code, 200)
        send('network', status='satisfied')  # A different interface with the same status.
        switched = self.stopped(url, 'network')
        url = self.post(dict(self.issue, delivery_revision=switched))['url']
        send('sleep')
        asleep = self.stopped(url, 'sleep')
        send('network', status='offline')
        send('network', status='satisfied')
        self.assertTrue(self.status()['delivery']['sleeping'])
        send('wake', slept_s=0.25)
        self.assertNotEqual(self.stopped(url, 'wake'), asleep)
        self.assertFalse(self.status()['delivery']['sleeping'])
        self.host.tick_after_wake.assert_called_once_with()
        self.assertEqual(self.post(self.issue, 409)['code'], 'preview_expired')

    def test_native_wake_consumes_gap_before_next_poll(self):
        self.host.adopt(self.server)
        self.observer._origin_wall -= 120
        self.observer.native_event('wake')
        revision = self.status()['delivery']['revision']
        url = self.post(dict(self.issue, delivery_revision=revision))['url']
        self.poll('192.0.2.9')
        self.assertEqual(self.reader.get(url).status_code, 200)
        self.host.tick_after_wake.assert_called_once_with()
        self.observer.native_event('wake')
        self.stopped(url, 'wake')

    def test_failing_runtime_cannot_delay_the_hold_or_skip_other_stops(self):
        self.host.adopt(self.server)
        url = self.post(self.issue)['url']
        delivery = self.app.vpn_preview.delivery

        def failed_stop():
            self.assertFalse(delivery.permits_delivery())
            self.assertEqual(self.reader.get(url).status_code, 404)
            raise OSError('synthetic failure')

        self.host.app = SimpleNamespace(vpn_preview=self.app.vpn_preview, vpn_lab=SimpleNamespace(stop=failed_stop),
                                        system_proxy=Mock(), gateway_network_changed=Mock())
        with self.assertRaisesRegex(OSError, 'synthetic failure'):
            self.poll()
        self.host.app.system_proxy.stop.assert_called_once_with()
        self.host.app.gateway_network_changed.assert_called_once_with()
        self.assertFalse(delivery.permits_delivery())
        vpn_wake.interrupt(self.app, 'wake')
        self.stopped(url, 'wake')
