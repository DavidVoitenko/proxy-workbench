"""One approved Webshare IP change, through the public CLI and a synthetic transport."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__ as cli
from proxy_workbench.proxies.providers import allowlist as allow
from tests.proxies.providers import test_provider_allowlist139 as fixture
from tests.proxies.providers.test_provider_allowlist139 import AUTH, KEY, NEW, NOW, OLD, OTHER, PHRASE, Terminal


SYNC = f'SYNC 71 42 {NEW} 3 60\n'
ADD = ('POST', AUTH)
REMOVE = ('DELETE', AUTH + '42/')


class ScheduledMoveTests(unittest.TestCase):
    respond = fixture.AllowlistTests.respond

    def setUp(self):
        fixture.AllowlistTests.setUp(self)
        self.path.write_text(json.dumps(self.snapshot))
        self.path.chmod(0o600)
        self.now = allow.time.time()
        self.sleeps = []
        self.after = lambda: None
        self.enterContext(patch.object(allow, 'time', SimpleNamespace(
            time=lambda: self.now, monotonic=lambda: self.now, sleep=self.wait)))

    def wait(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds
        self.after()

    def invoke(self, *extra, phrase=SYNC, apply=True, sync=True):
        args = ['provider-allowlist', '--snapshot', str(self.path)]
        if apply:
            args.append('--apply')
        if sync:
            args.append('--sync-ip')
        out, err = io.StringIO(), Terminal()
        with patch.object(allow.sys, 'stdin', Terminal(phrase)), redirect_stdout(out), redirect_stderr(err):
            code = cli.main([*args, *extra])
        for marker in (KEY, OTHER, str(self.path.parent), 'vendor-secret'):
            self.assertNotIn(marker, out.getvalue() + err.getvalue())
        for marker in (OLD, NEW):
            self.assertNotIn(marker, out.getvalue())
        self.review = err.getvalue()
        return code, json.loads(out.getvalue())

    def test_wait_for_exact_change_twice_and_move_once(self):
        self.current = OLD
        self.after = lambda: setattr(self, 'current', NEW)
        self.assertEqual(self.invoke('--checks', '3', '--interval', '60'), (0, {'state': 'verified'}))
        self.assertIn(SYNC.strip(), self.review)
        self.assertIn(OLD, self.review)
        self.assertEqual(self.sleeps, [60, 60])
        self.prompt.assert_called_once()
        self.transport.assert_called_once_with(trust_env=False, retries=0)
        self.assertEqual(self.writes, [ADD, REMOVE])
        self.assertEqual(self.requests[:self.requests.index(ADD)].count(('GET', AUTH + 'whatsmyip/')), 4)
        self.assertEqual(self.requests[self.requests.index(REMOVE) - 1], ('GET', AUTH + '42/'))
        self.assertEqual([r['id'] for r in self.rows], [3, 77])
        claim, = self.path.parent.glob('webshare-*.sync.json')
        self.assertEqual(json.loads(claim.read_text()), {'schema': 'webshare-sync-claim/1'})
        if os.name == 'posix':
            self.assertEqual(claim.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.invoke(), (2, {'state': 'no_write', 'error': 'sync_already_claimed'}))
        self.prompt.assert_called_once()

    def test_limits_and_conflicts_are_checked_before_prompt(self):
        for extra in (['--sync-ip'], ['--watch-ip'], ['--watch-state', 'x'], ['--draft', 'x'],
                      ['--interval', '59'], ['--interval', '301'], ['--checks', '1'], ['--checks', '11'],
                      ['--checks', '4', '--interval', '250'], ['--interval', '60', '--interval', '90'],
                      ['--checks', '4', '--checks', '3']):
            with self.subTest(extra=extra):
                self.assertEqual(self.invoke(*extra), (2, {'state': 'no_write', 'error': 'invalid_arguments'}))
        self.assertEqual(self.invoke(apply=False)[1]['error'], 'invalid_arguments')
        with allow._watch_lock(self.path):
            self.assertEqual(self.invoke()[1]['error'], 'watch_busy')
        for change in (dict(approved_at=fixture.CREATED), dict(schema='webshare-allowlist-draft/1'),
                       dict(schema='webshare-watch/1'), dict(exclusive_ip=False), dict(additional_cost_usd=1)):
            self.path.write_text(json.dumps(dict(self.snapshot, **change)))
            self.assertEqual(self.invoke()[0], 2)
        self.prompt.assert_not_called()
        self.assertFalse(self.requests)

    def test_consent_is_bound_to_mode_plan_record_ip_and_schedule(self):
        for phrase in (PHRASE, 'yes\n', SYNC.replace('71', '72'), SYNC.replace('42', '43'),
                       SYNC.replace(NEW, OTHER), SYNC.replace('3 60', '4 60'), SYNC.replace('60', '61')):
            self.assertEqual(self.invoke(phrase=phrase), (2, {'error': 'cancelled', 'state': 'no_write'}))
        self.assertFalse(self.sleeps)
        self.assertFalse(self.writes)

    def test_unchanged_or_only_one_match_never_moves(self):
        self.current = OLD
        self.assertEqual(self.invoke()[1]['error'], 'change_unconfirmed')
        self.after = lambda: setattr(self, 'current', NEW)
        self.assertEqual(self.invoke('--checks', '2', phrase=SYNC.replace('3 60', '2 60'))[1]['error'],
                         'change_unconfirmed')
        self.assertFalse(self.writes)

    def test_reversion_another_ip_or_changed_plan_list_and_cost_abort(self):
        for address in (OLD, OTHER):
            self.current = NEW
            self.after = lambda: setattr(self, 'current', address)
            self.assertEqual(self.invoke()[1]['error'], 'ip_changed')
        self.current = NEW
        for target, change, reason in ((self.plan, dict(updated_at=NOW), 'state_changed'),
                                       (self.plan, dict(monthly_price=10.99), 'cost_unconfirmed'),
                                       (self.rows[1], dict(last_used_at=NOW), 'state_changed'),
                                       (self.rows[0], dict(id=19), 'state_changed')):
            with patch.dict(target):
                self.after = lambda: target.update(change)
                self.assertEqual(self.invoke()[1]['error'], reason)
        self.assertFalse(self.writes)

    def test_stale_or_edited_snapshot_and_late_drift_stop_before_post(self):
        def intervene(request):
            if request.url.path == AUTH + '42/':
                self.current = OLD
        self.before = intervene
        self.assertEqual(self.invoke()[1]['error'], 'ip_changed')
        self.current = NEW
        self.after = lambda: self.path.write_text(json.dumps(dict(self.snapshot, new_ip=OTHER)))
        self.assertEqual(self.invoke()[1]['error'], 'snapshot_changed')
        self.path.write_text(json.dumps(self.snapshot))
        self.now = allow._time(NOW) + 580
        self.assertEqual(self.invoke()[1]['error'], 'stale_snapshot')
        self.assertFalse(self.writes)

    def test_rate_limit_stops_polling_and_reports_wait(self):
        self.before = lambda request: httpx.Response(429, headers={'Retry-After': '900'}) if self.sleeps else None
        self.assertEqual(self.invoke(), (2, {'error': 'rate_limited', 'state': 'no_write', 'wait_seconds': 900}))
        self.assertEqual(self.sleeps, [60])
        self.assertFalse(self.writes)

    def test_lost_post_response_cannot_replay_even_with_renamed_input_or_manual_apply(self):
        def interrupt(request):
            if request.method == 'POST':
                self.assertTrue(list(self.path.parent.glob('webshare-*.sync.json')))
                raise httpx.ReadTimeout('vendor-secret')
        self.before = interrupt
        self.assertEqual(self.invoke(), (3, {'state': 'add_unconfirmed', 'error': 'unavailable'}))
        self.path = self.path.rename(self.path.with_name('renamed.json'))
        self.assertEqual(self.invoke()[1]['error'], 'sync_already_claimed')
        self.assertEqual(self.invoke(sync=False, phrase=PHRASE)[1]['error'], 'sync_already_claimed')
        self.prompt.assert_called_once()
        self.assertEqual(self.writes, [ADD])

    def test_unwritable_or_concurrently_claimed_marker_prevents_post(self):
        with patch.object(allow, 'publish_private_file', side_effect=OSError('vendor-secret')):
            self.assertEqual(self.invoke(), (2, {'state': 'no_write', 'error': 'unavailable'}))
        marker = allow._sync_marker(str(self.path), self.snapshot)
        self.after = lambda: marker.write_text('other process')
        self.assertEqual(self.invoke()[1]['error'], 'sync_already_claimed')
        self.assertEqual(marker.read_text(), 'other process')
        self.assertFalse(self.writes)

    def test_loss_after_add_leaves_original_authorization_in_place(self):
        def interrupt(request):
            if self.writes and request.method == 'GET':
                raise httpx.ConnectError('vendor-secret')
        self.before = interrupt
        self.assertEqual(self.invoke(), (3, {'state': 'add_unconfirmed', 'error': 'unavailable'}))
        self.assertEqual([r['id'] for r in self.rows], [3, 42, 77])
        self.assertEqual(self.invoke()[1]['error'], 'sync_already_claimed')
        self.assertEqual(self.writes, [ADD])

    def test_changed_individual_record_after_add_never_deleted(self):
        def drift(request):
            if self.writes and request.url.path == AUTH + '42/':
                return httpx.Response(200, json=fixture.row(42, OTHER))
        self.before = drift
        self.assertEqual(self.invoke(), (3, {'state': 'added_no_delete', 'error': 'authorization_changed'}))
        self.assertEqual(self.writes, [ADD])

    def test_uncertain_delete_never_retried(self):
        def interrupt(request):
            if request.method == 'DELETE':
                raise httpx.ReadError(KEY)
        self.before = interrupt
        self.assertEqual(self.invoke(), (3, {'state': 'removal_unconfirmed', 'error': 'unavailable'}))
        self.assertEqual(self.invoke()[1]['error'], 'sync_already_claimed')
        self.assertEqual(self.writes, [ADD, REMOVE])
