"""In-memory owner selections with a disposable loopback subscription."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.network.trusted import networks as trusted_networks
from proxy_workbench.vpn.preview import Preview
from proxy_workbench.vpn.wake import interrupt
from tests.support.offline_guard import offline_network
from tests.vpn.test_vpn_wake_restore import HOST_B, _FakeClock, _add_session_access, _selection


class ReviewedRestoreTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.clock = _FakeClock()
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(folder, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.preview = Preview(self.desk, clock=self.clock.time, uid_getter=lambda: 1000)
        self.addCleanup(self.preview.close)
        self.app = SimpleNamespace(vpn_preview=self.preview)
        self.rows = [_add_session_access(self.desk, now=self.clock.time()),
                     _add_session_access(self.desk, host=HOST_B, now=self.clock.time())]
        self.issue = dict(action='issue', confirm=True, selection=_selection(self.rows), format='links',
                          include_credentials=False, confirm_credentials=False, minutes=10)
        self.preview.action(self.issue)
        interrupt(self.app, 'sleep')
        interrupt(self.app, 'wake')

    def request(self):
        report = self.preview.action(dict(action='restore-status'))
        advisory = report['network']['advisory']
        if advisory is not None:
            self.assertNotIn('label', advisory)
            self.assertNotIn('ref', advisory)
        entry, = report['entries']
        self.assertTrue(entry['can_resume'])
        return dict(self.issue, action='restore-issue', selection=entry['resumable_selection'],
                    entry_id=entry['entry_id'], restore_revision=entry['restore_revision'],
                    delivery_revision=report['delivery']['revision'])

    def test_partial_review_cannot_expand_when_a_missing_entry_becomes_available(self):
        def state(value):
            self.desk._db['session'].execute('UPDATE personal SET status=? WHERE id=?', (value, self.rows[1]['id']))
        state('unchecked')
        reviewed = self.request()
        self.assertEqual(reviewed['selection'], _selection(self.rows[:1]))
        state('passed')
        with self.assertRaisesRegex(personal.PersonalError, 'selection_changed'):
            self.preview.action(dict(reviewed, selection=self.issue['selection']))
        with self.assertRaisesRegex(personal.PersonalError, 'confirmation_stale'):
            self.preview.action(reviewed)
        self.assertFalse(self.preview.action(dict(action='status'))['devices']['listening'])
        fresh = self.request()
        restored = self.preview.action(dict(fresh, selection=reviewed['selection']))
        self.assertEqual(restored['grant']['selection'], reviewed['selection'])

    def test_changed_tracker_network_invalidates_review_and_live_replacement(self):
        tracker = trusted_networks.NetworkTracker(trusted_networks.TrustPolicy.new(),
                                                 wall=self.clock.time, monotonic=self.clock.monotonic)
        self.preview.attach_network_tracker(tracker)

        def observe(seq, anchor):
            self.preview.observe_network(dict(type='snapshot', seq=seq, observed_at=self.clock.time(),
                                              medium='wifi', name='Private', anchors=[anchor], captive='no', online=True))
        observe(1, 'aa:bb:cc:dd:ee:02')
        old = self.request()
        observe(2, 'aa:bb:cc:dd:ee:04')
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.preview.action(old)
        fresh = self.request()
        observe(3, 'aa:bb:cc:dd:ee:04')
        observe(1, 'aa:bb:cc:dd:ee:02')
        self.preview.action(fresh)
        self.assertTrue(self.preview.action(dict(action='status'))['devices']['listening'])
        observe(4, 'aa:bb:cc:dd:ee:02')
        status = self.preview.action(dict(action='status'))
        self.assertFalse(status['devices']['listening'])
        self.assertEqual(status['devices']['served'], [])
        self.assertEqual(status['delivery']['reason'], 'network')
