"""Desktop startup and recovery using a fake bus and loopback HTTP only."""
import unittest
from unittest.mock import patch

from tests.desktop import test_linux_events170 as fixture


class LinuxPortalTests(unittest.TestCase):
    setUp = fixture.LinuxDesktopTests.setUp
    post = fixture.LinuxDesktopTests.post
    stopped = fixture.LinuxDesktopTests.stopped

    def start(self, connectivity):
        bus = fixture.Bus()
        bus.network.properties.update(Connectivity=fixture.variant('u', connectivity),
                                      Ssid=fixture.variant('s', 'PrivateHotel'))
        with patch.object(fixture, 'Bus', return_value=bus):
            fixture.LinuxDesktopTests.start(self)
        self.events = self.observer._linux_events

    def report(self, connectivity, primary=1):
        def change():
            self.bus.network.network(primary, connectivity)
            self.events._flush(urgent=True)
        self.bus.run(change)

    def held(self, reason):
        self.assertFalse(self.app.vpn_preview.delivery.permits_delivery())
        status = self.post({'action': 'status'})
        self.assertFalse(status['devices']['listening'])
        self.assertEqual(status['network_blockers'], [reason])
        wake = self.post({'action': 'wake-status'})
        self.assertEqual(wake['network_blockers'], [reason])
        self.assertEqual(wake['delivery']['network_state'], reason)
        self.assertIs(wake['delivery']['network_online'], False)
        review = self.post({'action': 'restore-status'})
        self.assertEqual(review['blockers'], [reason])
        for entry in review['entries']:
            self.assertFalse(entry['can_resume'])
            self.assertIsNone(entry['restore_revision'])
        for marker in ('PrivateHotel', 'ActiveConnection', 'pwg_'):
            self.assertNotIn(marker, str((status, wake, review)))
        revision = wake['delivery']['revision']
        request = dict(self.issue, delivery_revision=revision)
        self.assertEqual(self.post(request, 400)['code'], reason)
        return revision

    def test_portal_before_gui_and_unknown_after_sign_in(self):
        self.start(2)
        revision = self.held('captive_portal')
        for action in ('invite', 'reach-issue', 'renew', 'restore-issue'):
            body = dict(action=action, confirm=True, delivery_revision=revision)
            self.assertEqual(self.post(body, 400)['code'], 'captive_portal')
        self.report(0)
        self.held('network_unsettled')
        self.report(3)
        self.held('network_limited')
        self.report(4, primary=0)
        stale = self.held('network_unsettled')
        self.report(4)
        ready = self.post({'action': 'wake-status'})
        self.assertEqual(ready['network_blockers'], [])
        revision = ready['delivery']['revision']
        self.assertNotEqual(revision, stale)
        self.assertEqual(self.post(dict(self.issue, delivery_revision=stale), 409)['code'], 'preview_expired')
        request = dict(self.issue, delivery_revision=revision)
        self.assertEqual(self.post(dict(request, confirm=False), 400)['code'], 'confirmation_required')
        self.assertFalse(self.post({'action': 'status'})['devices']['listening'])
        self.assertEqual(self.reader.get(self.post(request)['url']).status_code, 200)

    def test_late_initial_limited_report_closes_an_existing_listener(self):
        self.host.app = self.app
        url = self.post(self.issue)['url']
        self.start(3)
        self.stopped(url, 'network')
        self.held('network_limited')

    def test_portal_in_a_burst_and_missing_service_require_manual_replacement(self):
        self.start(4)
        old = self.post(self.issue)['url']

        def burst():
            self.events._next_report = float('inf')
            self.bus.network.network(1, 2)
            self.bus.network.network(1, 0)
            self.events._flush(urgent=True)
        self.bus.run(burst)
        self.stopped(old, 'network')
        self.held('network_unsettled')
        self.bus.run(lambda: self.bus.login.signal(True))
        self.bus.run(lambda: self.bus.login.signal(False))
        self.host.on_network(current=())
        self.host.on_network(current=('192.0.2.9',))
        self.held('network_unsettled')
        self.bus.run(lambda: self.bus.network.change_owner(None))
        self.held('network_unsettled')
        self.bus.run(lambda: self.bus.network.change_owner(':1.21'))
        self.report(0, primary=2)
        self.held('network_unsettled')
        self.report(4, primary=2)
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

    def test_unknown_without_prior_hold_preserves_disabled_connectivity_checks(self):
        self.start(0)
        self.assertEqual(self.post({'action': 'wake-status'})['network_blockers'], [])
        self.assertEqual(self.reader.get(self.post(self.issue)['url']).status_code, 200)
