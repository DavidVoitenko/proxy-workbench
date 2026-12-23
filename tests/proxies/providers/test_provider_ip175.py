"""Finite Webshare home plans through the public CLI with a synthetic wire and clock."""
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

import httpx

from proxy_workbench import __main__ as cli
from proxy_workbench.proxies.providers import allowlist as allow
from tests.proxies.providers import test_provider_allowlist139 as fixture
from tests.proxies.providers.test_provider_allowlist139 import AUTH, CREATED, KEY, NEW, NOW, OLD, OTHER, Terminal, row


UNTIL = '2026-12-19T10:00:00Z'
APPROVE = f'IPS {OLD} {NEW}\nMAINTAIN 71 42 2 {UNTIL} 60\n'
RESUME = APPROVE.replace('42 2', '77 1')
ADD = ('POST', AUTH)
REMOVE = ('DELETE', AUTH + '42/')


class HomeTests(unittest.TestCase):
    def setUp(self):
        fixture.AllowlistTests.setUp(self)
        self.snapshot.pop('new_ip')
        self.snapshot.pop('exclusive_ip')
        self.snapshot.update(schema='webshare-home/1', exclusive_ips={OLD: True, NEW: True},
                             plan_updated_at=CREATED, proxy_type='dedicated', max_moves=2, expires_at=UNTIL)
        self.write()
        self.now = allow.time.time()
        self.sleeps = []
        self.after = lambda: None
        self.enterContext(patch.object(allow, 'time', SimpleNamespace(
            time=lambda: self.now, monotonic=lambda: self.now, sleep=self.wait)))

    def write(self, **changes):
        self.path.write_text(json.dumps(dict(self.snapshot, **changes)))
        self.path.chmod(0o600)

    def wait(self, seconds):
        self.now += seconds
        self.sleeps.append(seconds)
        self.after()

    def respond(self, request):
        path = request.url.path
        if request.method == 'GET' and not path.endswith(('42/', '77/')):
            return fixture.AllowlistTests.respond(self, request)
        self.assertEqual(request.headers.get('authorization'), 'Token ' + KEY)
        self.assertEqual(request.url.params['plan_id'], '71')
        self.requests.append((request.method, path))
        if request.method != 'GET':
            self.writes.append((request.method, path))
        override = self.before(request)
        if override is not None:
            return override
        if request.method == 'POST':
            self.assertEqual(path, AUTH)
            self.assertEqual(json.loads(request.content), {'ip_address': self.current})
            added = dict(row(76 + self.writes.count(ADD), self.current), created_at=NOW)
            self.rows.append(added)
            return httpx.Response(201, json=added)
        self.assertEqual(path, AUTH + str(self.rows[1]['id']) + '/')
        if request.method == 'GET':
            return httpx.Response(200, json=self.rows[1])
        self.assertEqual(request.method, 'DELETE')
        self.rows.pop(1)
        return httpx.Response(204)

    def invoke(self, *extra, phrase=APPROVE, checks=2, mode='--maintain-ip', apply=True):
        args = ['provider-allowlist', '--snapshot', str(self.path), mode, *extra]
        if apply:
            args.extend(['--apply', '--interval', '60', '--checks', str(checks)])
        out, err = io.StringIO(), Terminal()
        with patch.object(allow.sys, 'stdin', Terminal(phrase)), redirect_stdout(out), redirect_stderr(err):
            code = cli.main(args)
        for marker in (KEY, OTHER, str(self.path.parent), 'vendor-secret'):
            self.assertNotIn(marker, out.getvalue() + err.getvalue())
        for marker in (OLD, NEW):
            self.assertNotIn(marker, out.getvalue())
        return code, json.loads(out.getvalue())

    def test_preview_and_two_explicit_approvals(self):
        self.assertEqual(self.invoke(apply=False), (0, {'state': 'preview'}))
        for phrase in (APPROVE.splitlines()[0] + '\n', APPROVE.replace(NEW, OTHER), RESUME,
                       APPROVE.replace(UNTIL, NOW), APPROVE.replace('2 ', '1 '), 'yes\n'):
            self.assertEqual(self.invoke(phrase=phrase)[1]['error'], 'cancelled')
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        self.assertFalse(self.writes)

    def test_two_moves_one_process_stop_at_limit(self):
        def switch():
            if len(self.sleeps) == 2:
                self.current = OLD

        self.after = switch
        self.assertEqual(self.invoke(checks=8), (0, dict(state='verified', remaining=0)))
        self.assertEqual(self.sleeps, [60, 60, 60])
        self.assertEqual(self.writes, [ADD, REMOVE, ADD, ('DELETE', AUTH + '77/')])
        self.assertEqual(self.rows, [row(3, OTHER), dict(row(78, OLD), created_at=NOW)])
        self.assertEqual(self.invoke()[1]['error'], 'move_limit')
        self.prompt.assert_called_once()

    def test_restart_requires_fresh_matches_same_record_and_remaining_consent(self):
        self.assertEqual(self.invoke(checks=1)[1]['state'], 'pending')
        self.assertEqual(self.invoke(checks=1)[1]['state'], 'pending')
        self.assertFalse(self.writes)
        self.assertEqual(self.invoke(), (0, dict(state='verified', remaining=1)))
        self.current = OLD
        self.now += 86400
        self.rows[1]['last_used_at'] = NOW
        for changes in (dict(id=81), dict(created_at=CREATED)):
            with patch.dict(self.rows[1], changes):
                self.assertEqual(self.invoke(phrase=RESUME)[0], 2)
        self.assertEqual(self.invoke()[1]['error'], 'cancelled')
        self.assertEqual(self.invoke(phrase=RESUME), (0, dict(state='verified', remaining=0)))
        self.assertEqual(self.writes, [ADD, REMOVE, ADD, ('DELETE', AUTH + '77/')])
        for file in self.path.parent.glob('webshare-*'):
            for marker in (KEY, OLD, NEW, OTHER, str(self.path)):
                self.assertNotIn(marker, file.read_text())

    def test_reject_invalid_plans_and_modes_before_prompt(self):
        for extra in ('--watch-ip', '--sync-ip', '--maintain-ip', '--revoke-ip'):
            self.assertEqual(self.invoke(extra)[1]['error'], 'invalid_arguments')
        for change in (dict(max_moves=True), dict(max_moves=17), dict(max_moves=0),
                       dict(expires_at='2027-01-01T10:00:00Z'), dict(expires_at=NOW),
                       dict(exclusive_ips={OLD: True}), dict(exclusive_ips={NEW: True, OTHER: True}),
                       dict(exclusive_ips={OLD: True, NEW: 1}), dict(exclusive_ips={OLD: True, '0/0': True}),
                       dict(additional_cost_usd=1), dict(schema='webshare-allowlist/1')):
            self.write(**change)
            self.assertEqual(self.invoke()[0], 2)
        self.write()
        with allow._watch_lock(self.path):
            self.assertEqual(self.invoke()[1]['error'], 'watch_busy')
        self.now += 700
        self.assertEqual(self.invoke()[1]['error'], 'stale_snapshot')
        self.prompt.assert_not_called()
        self.assertFalse(self.requests)

    def test_drift_in_price_capacity_revision_record_or_address_stops_before_post(self):
        for target, change in ((self.plan, dict(updated_at=NOW)), (self.plan, dict(monthly_price=11)),
                               (self.plan, dict(is_unlimited_ip_authorizations=False)),
                               (self.rows[1], dict(created_at=NOW)), (self.rows[0], dict(id=19))):
            with patch.dict(target):
                self.after = lambda: target.update(change)
                self.assertEqual(self.invoke()[0], 2)
        for address in (OTHER, OLD):
            self.current = NEW
            self.after = lambda: setattr(self, 'current', address)
            self.assertEqual(self.invoke()[0], 2)
        self.current = NEW
        self.rows.append(row(67, NEW))
        self.assertEqual(self.invoke()[1]['error'], 'state_changed')
        self.assertFalse(self.writes)

    def test_existing_destination_at_first_observation_is_never_adopted(self):
        self.rows.append(row(67, NEW))
        self.assertEqual(self.invoke()[1]['error'], 'already_authorized')
        self.assertFalse(self.writes)

    def test_revoke_while_running_is_local_permanent_and_checked_before_delete(self):
        def revoke(request):
            if request.method == 'POST':
                self.assertEqual(self.invoke(mode='--revoke-ip', apply=False), (0, {'state': 'revoked'}))

        self.before = revoke
        code, result = self.invoke()
        self.assertEqual((code, result['state'], result['error']), (3, 'added_no_delete', 'revoked'))
        self.assertEqual(self.invoke()[1]['error'], 'revoked')
        self.assertEqual(self.writes, [ADD])
        self.prompt.assert_called_once()

    def test_pause_and_revoke_while_asleep(self):
        self.after = lambda: self.invoke(mode='--revoke-ip', apply=False)
        self.assertEqual(self.invoke()[1]['error'], 'revoked')
        self.assertEqual(len(self.requests), 3)
        self.assertFalse(self.writes)

    def test_stale_approval_during_wait_or_mutated_snapshot_never_writes(self):
        self.after = lambda: self.write(max_moves=3)
        self.assertEqual(self.invoke()[0], 2)
        self.assertEqual(self.invoke()[1]['error'], 'snapshot_changed')
        self.write()
        self.after = lambda: setattr(self, 'now', allow._time(UNTIL))
        self.assertEqual(self.invoke()[1]['error'], 'stale_snapshot')
        self.assertFalse(self.writes)

    def test_lost_post_restart_and_renamed_input_never_retry(self):
        def interrupt(request):
            if request.method == 'POST':
                raise httpx.ReadError(KEY)

        self.before = interrupt
        self.assertEqual(self.invoke()[0], 3)
        self.path = self.path.rename(self.path.with_name('renamed.json'))
        self.assertEqual(self.invoke()[1]['error'], 'sync_already_claimed')
        self.assertEqual(self.writes, [ADD])
        self.prompt.assert_called_once()

    def test_lost_delete_never_retried(self):
        def interrupt(request):
            if request.method == 'DELETE':
                raise httpx.ReadTimeout('vendor-secret')

        self.before = interrupt
        self.assertEqual(self.invoke()[0], 3)
        self.assertEqual(self.invoke()[1]['error'], 'sync_already_claimed')
        self.assertEqual(self.writes, [ADD, REMOVE])

    def test_rate_limit_survives_restart_and_corrupt_state_blocks_before_prompt(self):
        self.before = lambda request: httpx.Response(429, headers={'Retry-After': '900'}) if self.sleeps else None
        self.assertEqual(self.invoke()[1]['wait_seconds'], 900)
        self.now += 60
        self.assertEqual(self.invoke()[1]['wait_seconds'], 840)
        state, = self.path.parent.glob('*.home.json')
        state.write_text(json.dumps(dict(json.loads(state.read_text()), ids=[42, 3])))
        self.assertEqual(self.invoke()[1]['error'], 'invalid_home_state')
        self.prompt.assert_called_once()
        self.assertFalse(self.writes)
