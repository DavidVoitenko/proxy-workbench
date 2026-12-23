"""Wake and network-change local VPN-preview recovery tests (loopback + synthetic)."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import pickle
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.desktop import host as desktop
from proxy_workbench.proxies.own import desk as personal, history as personal_history
from proxy_workbench.network.trusted import networks as trusted_networks
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.preview import Preview
from proxy_workbench.vpn.wake import interrupt
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


URL = '/api/personal/vpn-preview'
HOST = 'approved.invalid'
HOST_B = 'backup.invalid'
USER = 'owner-user'
SECRET = 'owner-secret-password'
VAULT_PASS = 'correct horse battery staple'
OTHER_VAULT_PASS = 'another distinct vault pass'


class _FakeClock:
    def __init__(self, start=1_800_000_000.0):
        self.wall = float(start)
        self.mono = 100.0

    def time(self):
        return self.wall

    def monotonic(self):
        return self.mono

    def advance(self, seconds):
        self.wall += seconds
        self.mono += seconds


def _add_session_access(desk, *, host=HOST, user=USER, secret=SECRET, now=None, provider='TestProvider'):
    now = time.time() if now is None else now
    before = {item['id'] for item in desk.handle('list', {})['items']}
    plan = desk.handle('preview', dict(text=f'http://{user}:{secret}@{host}:8080'))
    items = desk.handle('import', dict(ticket=plan['ticket'], storage='session', provider=provider))['items']
    row = next(item for item in items if item['id'] not in before)
    conn = desk._db['session']
    assert personal_history.record(
        conn, row['id'], row['revision'], 'https://service.invalid/ready', 'passed', 12.0, now
    )
    conn.execute("UPDATE personal SET checked_at=?, status='passed', latency_ms=12 WHERE id=?", (now, row['id']))
    return row


def _selection(rows):
    return [{k: r[k] for k in ('id', 'storage', 'revision')} for r in rows]


class LoopbackRestoreTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with patch.dict(os.environ, PROXY_WORKBENCH_VPN_PREVIEW='1'):
            server = ServerFixture(self.home)
        self.addCleanup(server.close)
        self.client, self.app = server.client, server.app
        self.reader = self.enterContext(httpx.Client(timeout=3, trust_env=False))
        self.desk = self.app.personal
        self.desk._factory = lambda: None
        self.row = _add_session_access(self.desk)
        self.selected = _selection([self.row])
        self.enterContext(patch.object(desktop, 'journal'))
        self.enterContext(patch.object(desktop, 'network_fingerprint', return_value=()))
        self.enterContext(patch.object(desktop, 'mark_jobs_suspended', return_value=dict(jobs=[], errors=[])))
        self.enterContext(patch.object(desktop, 'close_job_sleeps', return_value={}))
        layout = desktop.Layout(self.home, self.home / 'cache', self.home / 'logs', 'checkout', self.home, 'test')
        host = desktop.DesktopHost(layout, platform='darwin', tray=False)
        host.app = self.app
        host.tick_after_wake = lambda: {}
        self.observer = desktop.PlatformObserver(host.on_sleep, host.on_wake, host.on_network)

    def post(self, body, expected=200):
        reply = self.client.post(URL, json=body)
        self.assertEqual(reply.status_code, expected, reply.text[:200])
        return reply

    def _issue(self, *, selection=None, delivery_revision=None, include_credentials=True, confirm_credentials=True):
        body = dict(
            action='issue',
            selection=selection or self.selected,
            confirm=True,
            format='links',
            minutes=15,
            include_credentials=include_credentials,
            confirm_credentials=confirm_credentials,
        )
        if delivery_revision is not None:
            body['delivery_revision'] = delivery_revision
        return self.post(body).json()

    def test_sleep_wake_recovery_redacts_secrets_and_issues_brand_new_subscription(self):
        issued = self._issue()
        old_url = issued['url']
        old_grant_id = issued['grant']['id']
        self.assertEqual(self.reader.get(old_url).status_code, 200)
        self.post(dict(action='label', id=old_grant_id, name='My Laptop', confirm=True))

        # Sleep stops delivery and stores an in-memory secret-free description.
        self.observer.native_event('sleep')
        with self.assertRaises(httpx.ConnectError):
            self.reader.get(old_url)

        status_sleep = self.post(dict(action='status')).json()
        self.assertTrue(status_sleep['delivery']['sleeping'])
        self.assertFalse(status_sleep['devices']['listening'])
        self.assertTrue(status_sleep['restore']['has_pending'])
        self.assertEqual(status_sleep['restore']['pending_count'], 1)
        self.assertFalse(status_sleep['restore']['can_enable_tunnel'])
        self.assertFalse(status_sleep['restore']['auto_activated'])

        report_sleep = self.post(dict(action='restore-status')).json()
        self.assertEqual(report_sleep['entries'][0]['state'], 'blocked')
        self.assertFalse(report_sleep['entries'][0]['can_resume'])
        self.assertIn('sleeping', report_sleep['entries'][0]['blockers'])
        self.assertIsNone(report_sleep['entries'][0]['restore_revision'])
        self.assertFalse(report_sleep['entries'][0]['old_subscription_revivable'])

        # Cannot resume while sleeping.
        self.post(dict(
            action='restore-issue',
            entry_id=report_sleep['entries'][0]['entry_id'],
            delivery_revision=report_sleep['delivery']['revision'],
            restore_revision='rsv_' + '0' * 32,
            selection=self.selected,
            format='links',
            minutes=15,
            confirm=True,
            include_credentials=True,
            confirm_credentials=True,
        ), expected=409)

        # Wake keeps listener off (no auto-tunnel / no auto-issue).
        self.observer.native_event('wake')
        status_wake = self.post(dict(action='status')).json()
        self.assertFalse(status_wake['delivery']['sleeping'])
        self.assertFalse(status_wake['devices']['listening'])
        self.assertEqual(status_wake['devices']['served'], [])

        report_resp = self.post(dict(action='restore-status'))
        self.assertIn('no-store', report_resp.headers['cache-control'])
        report = report_resp.json()
        for marker in (SECRET, USER, HOST, old_url, 'pwg_', 'sec_', str(self.home), 'service.invalid'):
            self.assertNotIn(marker, report_resp.text)
        self.assertNotIn(SECRET, repr(self.app.vpn_preview.restore))
        with self.assertRaises(TypeError):
            pickle.dumps(self.app.vpn_preview.restore)

        entry = report['entries'][0]
        self.assertEqual(entry['state'], 'resumable')
        self.assertTrue(entry['can_resume'])
        self.assertEqual(entry['device_name'], 'My Laptop')
        self.assertEqual(entry['resumable_selection'], self.selected)
        self.assertEqual(entry['missing'], [])
        self.assertEqual(entry['blockers'], [])
        self.assertIsNotNone(entry['restore_revision'])
        self.assertIn('confirm_credentials', entry['requires'])

        # Missing confirmation or missing credential confirmation must fail.
        base_restore = dict(
            action='restore-issue',
            entry_id=entry['entry_id'],
            delivery_revision=report['delivery']['revision'],
            restore_revision=entry['restore_revision'],
            selection=self.selected,
            format='links',
            minutes=15,
            confirm=True,
            include_credentials=True,
            confirm_credentials=False,
        )
        self.post(dict(base_restore, confirm=False), expected=400)
        self.post(base_restore, expected=400)

        # Explicit confirmation succeeds with a brand-new token and URL.
        restored_resp = self.post(dict(base_restore, confirm_credentials=True))
        self.assertIn('no-store', restored_resp.headers['cache-control'])
        restored = restored_resp.json()
        self.assertNotEqual(restored['url'], old_url)
        self.assertNotEqual(restored['grant']['id'], old_grant_id)
        self.assertFalse(restored['reused_token'])
        self.assertFalse(restored['can_enable_tunnel'])
        self.assertFalse(restored['tunnel'])
        self.assertFalse(restored['routes_changed'])
        self.assertFalse(restored['auto_activated'])
        self.assertEqual(restored['restored_from'], entry['entry_id'])

        new_sub = self.reader.get(restored['url'])
        self.assertEqual(new_sub.status_code, 200)
        self.assertIn(SECRET, new_sub.text)
        with self.assertRaises(httpx.ConnectError):
            self.reader.get(old_url)

        # Label was preserved and no pending restore remains.
        final_status = self.post(dict(action='status')).json()
        self.assertFalse(final_status['restore']['has_pending'])
        self.assertEqual(final_status['devices']['served'][0]['device_name'], 'My Laptop')

        # Replaying the one-time restore_revision fails.
        self.post(dict(base_restore, confirm_credentials=True), expected=400)

    def test_native_network_event_blocks_restore_until_reconnected(self):
        self._issue(include_credentials=False, confirm_credentials=False)
        self.observer.native_event('network', dict(status='satisfied'))
        self.observer.native_event('network', dict(status='unsatisfied'))
        report = self.post(dict(action='restore-status')).json()
        self.assertIn('network_offline', report['blockers'])
        self.assertFalse(report['entries'][0]['can_resume'])
        self.assertIsNone(report['entries'][0]['restore_revision'])
        self.observer.native_event('network', dict(status='satisfied'))
        report = self.post(dict(action='restore-status')).json()
        self.assertTrue(report['entries'][0]['can_resume'])

    def test_wake_status_is_passive_and_late_review_preserves_the_new_window(self):
        self._issue(include_credentials=False, confirm_credentials=False)
        self.observer.native_event('network', dict(status='satisfied'))
        self.observer.native_event('network', dict(status='unsatisfied'))
        before = self.post(dict(action='wake-status')).json()
        self.assertEqual(before['network_blockers'], ['network_offline'])
        self.observer.native_event('network', dict(status='satisfied'))
        review = self.post(dict(action='restore-status')).json()
        entry, = review['entries']
        revision = review['delivery']['revision']
        for _ in range(3):
            reply = self.post(dict(action='wake-status'))
            self.assertIn('no-store', reply.headers['cache-control'])
            self.assertEqual(reply.json(), dict(delivery=review['delivery'], network_blockers=[]))
        self.post(dict(action='wake-status', confirm=True), expected=400)
        late = self.post(dict(action='restore-status', delivery_revision=before['delivery']['revision']),
                         expected=409)
        self.assertEqual(late.json()['code'], 'preview_expired')
        self.assertFalse(self.post(dict(action='status')).json()['devices']['listening'])
        issued = self.post(dict(action='restore-issue', entry_id=entry['entry_id'],
                                delivery_revision=revision, restore_revision=entry['restore_revision'],
                                selection=self.selected, format='links', minutes=15, confirm=True,
                                include_credentials=False, confirm_credentials=False)).json()
        self.assertEqual(self.reader.get(issued['url']).status_code, 200)

    def test_failed_tracker_clock_does_not_hide_status_or_report_ready(self):
        self._issue(include_credentials=False, confirm_credentials=False)
        self.observer.native_event('wake')
        tracker = trusted_networks.NetworkTracker(trusted_networks.TrustPolicy.new())
        self.app.vpn_preview.attach_network_tracker(tracker)
        with patch.object(tracker, '_wall', return_value=float('nan')):
            for action in ('status', 'wake-status'):
                self.assertEqual(self.post(dict(action=action)).json()['network_blockers'],
                                 ['clock_unavailable'])

    def test_restore_cannot_expand_credentials_format_or_lifetime(self):
        self._issue(include_credentials=False, confirm_credentials=False)
        self.observer.native_event('sleep')
        self.observer.native_event('wake')
        for change in (dict(include_credentials=True, confirm_credentials=True),
                       dict(format='base64'), dict(minutes=16)):
            report = self.post(dict(action='restore-status')).json()
            entry, = report['entries']
            request = dict(action='restore-issue', entry_id=entry['entry_id'],
                           delivery_revision=report['delivery']['revision'],
                           restore_revision=entry['restore_revision'], selection=self.selected,
                           format='links', minutes=15, confirm=True,
                           include_credentials=False, confirm_credentials=False)
            self.post(dict(request, **change), expected=400)
            self.post(request, expected=400)
            self.assertFalse(self.post(dict(action='status')).json()['devices']['listening'])

    def test_external_revocation_is_not_a_recoverable_interruption(self):
        from proxy_workbench.vpn.sharing.grants import GrantStore
        issued = self._issue(include_credentials=False, confirm_credentials=False)
        GrantStore(self.home).revoke(issued['grant']['id'])
        self.observer.native_event('sleep')
        self.observer.native_event('wake')
        self.assertEqual(self.post(dict(action='restore-status')).json()['pending_count'], 0)

    def test_explicit_revoke_does_not_queue_restore_and_discard_works_during_sleep(self):
        issued = self._issue(include_credentials=False, confirm_credentials=False)
        self.post(dict(action='revoke', id=issued['grant']['id'], confirm=True))
        self.observer.native_event('sleep')
        self.observer.native_event('wake')
        self.assertEqual(self.post(dict(action='restore-status')).json()['pending_count'], 0)

        rev = self.post(dict(action='status')).json()['delivery']['revision']
        self._issue(delivery_revision=rev, include_credentials=False, confirm_credentials=False)
        self.observer.native_event('sleep')
        self.post(dict(action='restore-discard', confirm=False), expected=400)
        discarded = self.post(dict(action='restore-discard', confirm=True)).json()
        self.assertEqual(discarded['removed'], 1)
        self.assertEqual(discarded['pending_count'], 0)
        self.assertFalse(self.post(dict(action='status')).json()['restore']['has_pending'])

    def test_interrupt_during_restore_issue_cancels_new_subscription_and_keeps_listener_closed(self):
        self._issue(include_credentials=False, confirm_credentials=False)
        self.observer.native_event('sleep')
        self.observer.native_event('wake')
        report = self.post(dict(action='restore-status')).json()
        entry = report['entries'][0]

        subs = self.app.vpn_preview.subscriptions
        preview = self.app.vpn_preview
        entered, closing, release = threading.Event(), threading.Event(), threading.Event()
        original_issue = subs.issue
        original_close = preview.close

        def pause_issue(*args, **kwargs):
            result = original_issue(*args, **kwargs)
            entered.set()
            if not release.wait(8):
                raise AssertionError('barrier timed out')
            return result

        def tracked_close(*, permanent=True):
            closing.set()
            original_close(permanent=permanent)

        req = dict(
            action='restore-issue',
            entry_id=entry['entry_id'],
            delivery_revision=report['delivery']['revision'],
            restore_revision=entry['restore_revision'],
            selection=self.selected,
            format='links',
            minutes=15,
            confirm=True,
            include_credentials=False,
            confirm_credentials=False,
        )
        with patch.object(subs, 'issue', pause_issue), patch.object(preview, 'close', tracked_close), \
                ThreadPoolExecutor(max_workers=2) as pool:
            pending = pool.submit(lambda: self.client.post(URL, json=req))
            try:
                self.assertTrue(entered.wait(3))
                sig = pool.submit(self.observer.on_network, current=('192.0.2.1',))
                self.assertTrue(closing.wait(3))
                self.assertFalse(sig.done())
            finally:
                release.set()
            sig.result(timeout=3)
            response = pending.result(timeout=3)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()['code'], 'preview_expired')
        self.assertNotIn('pwg_', response.text)
        state = self.post(dict(action='status')).json()
        self.assertFalse(state['devices']['listening'])
        self.assertEqual(state['devices']['served'], [])


class RestorePolicyAndVaultTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.clock = _FakeClock()
        self.uid = 1000
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.preview = Preview(
            self.desk,
            clock=self.clock.time,
            uid_getter=lambda: self.uid,
            record_ttl=600.0,
            confirmation_ttl=60.0,
        )
        self.addCleanup(self.preview.close)
        self.app = type('App', (), {'vpn_preview': self.preview})()

    def _issue(self, rows, *, fmt='links', minutes=15, include_credentials=True):
        rev = self.preview.action({'action': 'status'})['delivery']['revision']
        body = dict(
            action='issue',
            selection=_selection(rows),
            confirm=True,
            format=fmt,
            minutes=minutes,
            include_credentials=include_credentials,
            confirm_credentials=include_credentials,
        )
        if rev is not None:
            body['delivery_revision'] = rev
        return self.preview.action(body)

    def test_partial_recovery_diagnoses_rotated_and_missing_accesses(self):
        row_a = _add_session_access(self.desk, host=HOST, now=self.clock.time())
        row_b = _add_session_access(self.desk, host=HOST_B, now=self.clock.time())
        self._issue([row_a, row_b])

        interrupt(self.app, 'sleep')
        # Rotate row_b while asleep so its revision bumps and status becomes unchecked.
        self.desk.handle('rotate', dict(ids=[row_b['id']], password='rotated-password'))
        interrupt(self.app, 'wake')

        report = self.preview.action(dict(action='restore-status'))
        entry = report['entries'][0]
        self.assertEqual(entry['state'], 'partial')
        self.assertTrue(entry['can_resume'])
        self.assertEqual(entry['resumable_selection'], _selection([row_a]))
        self.assertEqual(len(entry['missing']), 1)
        self.assertEqual(entry['missing'][0]['id'], row_b['id'])
        self.assertEqual(entry['missing'][0]['reason'], 'revision_changed')
        self.assertEqual(entry['missing'][0]['current_revision'], 2)

        # Attempting to restore with the stale row_b fails with selection_changed.
        with self.assertRaisesRegex(personal.PersonalError, 'selection_changed'):
            self.preview.action(dict(
                action='restore-issue',
                entry_id=entry['entry_id'],
                delivery_revision=report['delivery']['revision'],
                restore_revision=entry['restore_revision'],
                selection=_selection([row_a, row_b]),
                format='links',
                minutes=15,
                confirm=True,
                include_credentials=True,
                confirm_credentials=True,
            ))

        # Fresh restore-status gives a fresh one-time confirmation; resuming row_a succeeds.
        report2 = self.preview.action(dict(action='restore-status'))
        entry2 = report2['entries'][0]
        resumed = self.preview.action(dict(
            action='restore-issue',
            entry_id=entry2['entry_id'],
            delivery_revision=report2['delivery']['revision'],
            restore_revision=entry2['restore_revision'],
            selection=entry2['resumable_selection'],
            format='links',
            minutes=15,
            confirm=True,
            include_credentials=True,
            confirm_credentials=True,
        ))
        self.assertEqual(len(resumed['grant']['selection']), 1)
        self.assertEqual(resumed['grant']['selection'][0]['id'], row_a['id'])

    def test_file_vault_lock_blocks_restore_and_different_vault_fails_owner_check(self):
        self.desk.handle('vault-create', dict(password=VAULT_PASS, confirm=True))
        plan = self.desk.handle('preview', dict(text=f'http://{USER}:{SECRET}@{HOST}:8080'))
        row = self.desk.handle('import', dict(ticket=plan['ticket'], storage='file', provider='Vaulted'))['items'][0]
        now = self.clock.time()
        conn = self.desk._db['file']
        self.assertTrue(personal_history.record(conn, row['id'], row['revision'],
                                                'https://service.invalid/ready', 'passed', 9.0, now))
        conn.execute("UPDATE personal SET checked_at=?, status='passed', latency_ms=9 WHERE id=?", (now, row['id']))
        self.desk._save_file()

        self._issue([row])
        self.desk.handle('vault-lock', {})
        interrupt(self.app, 'vault-lock')

        locked_report = self.preview.action(dict(action='restore-status'))
        locked_entry = locked_report['entries'][0]
        self.assertEqual(locked_entry['state'], 'blocked')
        self.assertFalse(locked_entry['can_resume'])
        self.assertIn('vault_locked', locked_entry['blockers'])
        self.assertIsNone(locked_entry['restore_revision'])

        # Unlocking the same vault allows explicit confirmation & reissue.
        self.desk.handle('vault-unlock', dict(password=VAULT_PASS))
        unlocked_report = self.preview.action(dict(action='restore-status'))
        unlocked_entry = unlocked_report['entries'][0]
        self.assertEqual(unlocked_entry['state'], 'resumable')
        self.assertTrue(unlocked_entry['can_resume'])
        self.assertTrue(unlocked_entry['owner_verified'])

        # Lock and replace personal.pwv with a brand-new FileVault -> owner_changed!
        self.desk.handle('vault-lock', {})
        interrupt(self.app, 'vault-lock')
        vault_file = self.home / 'personal.pwv'
        vault_file.unlink()
        self.desk.handle('vault-create', dict(password=OTHER_VAULT_PASS, confirm=True))
        changed_report = self.preview.action(dict(action='restore-status'))
        self.assertFalse(changed_report['entries'][0]['can_resume'])
        self.assertFalse(changed_report['entries'][0]['owner_verified'])
        self.assertIn('owner_changed', changed_report['entries'][0]['blockers'])

    def test_uid_change_blocks_resume(self):
        row = _add_session_access(self.desk, now=self.clock.time())
        self._issue([row])
        interrupt(self.app, 'sleep')
        interrupt(self.app, 'wake')
        report = self.preview.action(dict(action='restore-status'))
        entry = report['entries'][0]
        self.assertTrue(entry['can_resume'])

        self.uid = 2000
        blocked = self.preview.action(dict(action='restore-status'))
        self.assertFalse(blocked['entries'][0]['can_resume'])
        self.assertIn('owner_changed', blocked['entries'][0]['blockers'])
        # Restoring UID back still fails with the previously captured restore_revision? No, restore_status cleared it.
        with self.assertRaisesRegex(personal.PersonalError, 'owner_changed'):
            self.preview.action(dict(
                action='restore-issue',
                entry_id=entry['entry_id'],
                delivery_revision=report['delivery']['revision'],
                restore_revision=entry['restore_revision'],
                selection=_selection([row]),
                format='links',
                minutes=15,
                confirm=True,
                include_credentials=True,
                confirm_credentials=True,
            ))

    def test_network_loss_and_trusted_network_tracker_rules(self):
        policy = trusted_networks.TrustPolicy.new()
        home_snap = trusted_networks.parse_event({
            'type': 'snapshot', 'seq': 1, 'observed_at': self.clock.time(),
            'medium': 'wifi', 'name': 'HomeNet-Private', 'anchors': ['aa:bb:cc:dd:ee:02'],
            'captive': 'no', 'online': True,
        })
        policy = policy.with_network(home_snap, label='home-net', vpn='optional')
        tracker = trusted_networks.NetworkTracker(policy, wall=self.clock.time, monotonic=self.clock.monotonic)
        self.preview.attach_network_tracker(tracker)

        row = _add_session_access(self.desk, now=self.clock.time())
        self._issue([row])

        # Network loss blocks resume.
        interrupt(self.app, 'network', online=False, network_state='unsatisfied')
        offline_report = self.preview.action(dict(action='restore-status'))
        self.assertIn('network_offline', offline_report['blockers'])
        self.assertFalse(offline_report['entries'][0]['can_resume'])

        # Host regains link, but tracker has no fresh settled snapshot yet -> network_unsettled.
        self.preview.delivery.set_network_state(online=True, network_state='satisfied')
        unsettled = self.preview.action(dict(action='restore-status'))
        self.assertIn('network_unsettled', unsettled['blockers'])
        self.assertFalse(unsettled['entries'][0]['can_resume'])

        # Captive portal blocks resume with captive_portal.
        self.preview.observe_network({
            'type': 'snapshot', 'seq': 2, 'observed_at': self.clock.time(),
            'medium': 'wifi', 'name': 'HotelWifi', 'anchors': ['aa:bb:cc:dd:ee:04'],
            'captive': 'yes', 'online': True,
        })
        captive = self.preview.action(dict(action='restore-status'))
        self.assertIn('captive_portal', captive['blockers'])
        self.assertNotIn('HotelWifi', str(captive))

        # Trusted network snapshot clears network blockers, NEVER auto-activates, and requires explicit confirm.
        self.clock.advance(5)
        self.preview.observe_network({
            'type': 'snapshot', 'seq': 3, 'observed_at': self.clock.time(),
            'medium': 'wifi', 'name': 'HomeNet-Private', 'anchors': ['aa:bb:cc:dd:ee:02'],
            'captive': 'no', 'online': True,
        })
        ready = self.preview.action(dict(action='restore-status'))
        self.assertNotIn('HomeNet-Private', str(ready))
        self.assertFalse(ready['auto_activated'])
        self.assertFalse(self.preview.action(dict(action='status'))['devices']['listening'])
        entry = ready['entries'][0]
        self.assertTrue(entry['can_resume'])

        resumed = self.preview.action(dict(
            action='restore-issue',
            entry_id=entry['entry_id'],
            delivery_revision=ready['delivery']['revision'],
            restore_revision=entry['restore_revision'],
            selection=_selection([row]),
            format='links',
            minutes=15,
            confirm=True,
            include_credentials=True,
            confirm_credentials=True,
        ))
        self.assertFalse(resumed['auto_activated'])
        self.assertFalse(resumed['can_enable_tunnel'])

    def test_expired_confirmation_expired_record_and_clock_rollback(self):
        row = _add_session_access(self.desk, now=self.clock.time())
        self._issue([row])
        interrupt(self.app, 'sleep')
        interrupt(self.app, 'wake')

        report = self.preview.action(dict(action='restore-status'))
        entry = report['entries'][0]
        req = dict(
            action='restore-issue',
            entry_id=entry['entry_id'],
            delivery_revision=report['delivery']['revision'],
            restore_revision=entry['restore_revision'],
            selection=_selection([row]),
            format='links',
            minutes=15,
            confirm=True,
            include_credentials=True,
            confirm_credentials=True,
        )

        # Confirmation expires after 60s -> confirmation_stale.
        self.clock.advance(61)
        with self.assertRaisesRegex(personal.PersonalError, 'confirmation_stale'):
            self.preview.action(req)

        # Calling restore-status twice invalidates the first restore_revision.
        r1 = self.preview.action(dict(action='restore-status'))
        r2 = self.preview.action(dict(action='restore-status'))
        with self.assertRaisesRegex(personal.PersonalError, 'confirmation_stale'):
            self.preview.action(dict(req, restore_revision=r1['entries'][0]['restore_revision']))

        # Clock rollback fails with clock_rollback.
        self.clock.advance(-100)
        with self.assertRaisesRegex(personal.PersonalError, 'clock_rollback'):
            self.preview.action(dict(req, restore_revision=r2['entries'][0]['restore_revision']))

        # Advance past record_ttl (600s) -> record_expired.
        self.clock.advance(700)
        expired_report = self.preview.action(dict(action='restore-status'))
        self.assertEqual(expired_report['entries'][0]['state'], 'expired')
        self.assertIn('record_expired', expired_report['entries'][0]['blockers'])
        with self.assertRaisesRegex(personal.PersonalError, 'record_expired'):
            self.preview.action(dict(req, restore_revision=r2['entries'][0]['restore_revision']))
