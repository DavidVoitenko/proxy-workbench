"""Resume approved CLI observations over the guarded synthetic Webshare transport."""
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

import httpx

from tests.proxies.providers import test_provider_ip175 as home


RESUME = '--resume-polls'
STABLE = '--stable-polls'
OPTIONS = (STABLE, '3', RESUME)


class ResumePollTests(unittest.TestCase):
    setUp = home.HomeTests.setUp
    respond = home.HomeTests.respond
    write = home.HomeTests.write
    wait = home.HomeTests.wait
    invoke = home.HomeTests.invoke

    def run_polls(self, saved=0, *, checks=1, verify=False, base=home.APPROVE):
        phrase = base.rstrip() + f' STABLE 3 RESUME {saved}'
        options = list(OPTIONS)
        if verify:
            options.append('--verify-on-poll')
            phrase += ' VERIFY'
        return self.invoke(*options, checks=checks, phrase=phrase + '\n')

    @property
    def state(self):
        file, = self.path.parent.glob('*.home.json')
        return file

    def test_opt_in_only_on_confirmed_stable_maintenance(self):
        for extra in ((RESUME,), OPTIONS + (RESUME,)):
            self.assertEqual(self.invoke(*extra)[1]['error'], 'invalid_arguments')
        for mode in ('--maintain-ip', '--reconcile-ip', '--recover-add-ip', '--watch-ip', '--revoke-ip'):
            self.assertEqual(self.invoke(*OPTIONS, mode=mode, apply=False)[1]['error'], 'invalid_arguments')
        self.prompt.assert_not_called()
        self.assertFalse(self.requests)
        phrase = home.APPROVE.rstrip() + ' STABLE 3\n'
        self.assertEqual(self.invoke(*OPTIONS, phrase=phrase)[1]['error'], 'cancelled')
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_pause_then_resume_exact_count_wait_and_fresh_review(self):
        def interrupt():
            if len(self.sleeps) == 2:
                self.now -= 43
                raise KeyboardInterrupt

        self.after = interrupt
        self.assertEqual(self.run_polls(checks=4)[1]['error'], 'cancelled')
        saved = self.state.read_bytes()
        self.assertEqual(json.loads(saved)['polls']['matches'], 2)
        if os.name == 'posix':
            self.assertEqual(self.state.stat().st_mode & 0o777, 0o600)
        for marker in (home.KEY, home.NEW, home.OLD, home.OTHER, str(self.path), 'IPS', 'MAINTAIN'):
            self.assertNotIn(marker.encode(), saved)
        self.assertEqual(self.invoke(apply=False), (0, dict(state='preview')))
        self.assertEqual(self.state.read_bytes(), saved)
        self.assertEqual(self.run_polls(1)[1]['error'], 'cancelled')
        self.assertEqual(self.sleeps, [60, 60, 43])
        self.assertEqual(self.state.read_bytes(), saved)
        self.assertFalse(self.writes)
        self.requests.clear()
        self.assertEqual(self.run_polls(2), (0, dict(state='verified', remaining=1)))
        reads = [('GET', p) for p in (home.fixture.PLAN, home.AUTH, home.AUTH + 'whatsmyip/')]
        self.assertEqual(self.requests[:8], reads + [('GET', home.AUTH + '42/')] + reads + [home.ADD])
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])
        self.assertNotIn('polls', json.loads(self.state.read_bytes()))
        self.current = home.OLD
        self.assertEqual(self.run_polls(base=home.RESUME)[1], dict(state='pending', remaining=1, matches=1, required=3))
        self.assertEqual(self.prompt.call_count, 5)

    def test_plan_policy_clock_expiry_and_lock_fail_before_key(self):
        self.assertEqual(self.run_polls()[1]['matches'], 1)
        self.write(max_moves=3)
        self.assertEqual(self.run_polls()[1]['error'], 'snapshot_changed')
        self.write()
        for args in ((STABLE, '4', RESUME), OPTIONS + ('--verify-on-poll',)):
            self.assertEqual(self.invoke(*args)[1]['error'], 'poll_settings_changed')
        self.assertEqual(self.invoke(*OPTIONS, '--apply', apply=False)[1]['error'], 'poll_settings_changed')
        with home.allow._watch_lock(self.path):
            self.assertEqual(self.run_polls()[1]['error'], 'watch_busy')
        self.now -= 1
        self.assertEqual(self.run_polls()[1]['error'], 'clock_changed')
        self.now = home.allow._time(home.UNTIL)
        self.assertEqual(self.run_polls()[1]['error'], 'stale_snapshot')
        self.prompt.assert_called_once()
        self.assertFalse(self.writes)

    def test_concurrent_cli_process_cannot_reuse_count(self):
        self.run_polls()
        saved = self.state.read_bytes()

        def concurrent():
            command = [sys.executable, '-B', '-m', 'proxy_workbench', 'provider-allowlist',
                       '--snapshot', str(self.path), '--maintain-ip', '--apply', '--interval', '60',
                       '--checks', '1', *OPTIONS]
            child = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
            self.assertEqual(child.returncode, 2)
            self.assertEqual(json.loads(child.stdout), dict(state='no_write', error='watch_busy'))
            self.assertEqual(self.state.read_bytes(), saved)

        self.after = concurrent
        self.assertEqual(self.run_polls(1)[1]['matches'], 2)
        self.assertFalse(self.writes)

    def test_expired_review_or_clock_rollback_during_final_check_block_move(self):
        self.run_polls(checks=2)
        original = home.allow._HomePlan.confirm

        def slow(plan, *args):
            original(plan, *args)
            self.now += 120

        with patch.object(home.allow._HomePlan, 'confirm', slow):
            self.assertEqual(self.run_polls(2)[1]['error'], 'review_expired')
        self.assertEqual(self.run_polls(checks=2)[1]['matches'], 2)

        def rollback(request):
            if request.url.path == home.AUTH + '42/':
                self.now -= 1

        self.before = rollback
        self.assertEqual(self.run_polls(2)[1]['error'], 'clock_changed')
        self.assertFalse(self.writes)
        self.assertNotIn('polls', json.loads(self.state.read_bytes()))

    def test_long_gap_and_unrelated_monotonic_origin_restart_at_one(self):
        self.assertEqual(self.run_polls(checks=2)[1]['matches'], 2)
        self.now += 121
        self.assertEqual(self.run_polls()[1]['matches'], 1)
        self.now += 60
        with patch.object(home.allow.time, 'monotonic', return_value=4):
            self.assertEqual(self.run_polls()[1]['matches'], 1)
        self.assertFalse(self.writes)

    def test_other_destination_resets_return_clears_and_plain_run_forgets(self):
        third = '192.0.2.4'
        ips = dict.fromkeys((home.OLD, home.NEW, third), True)
        base = home.APPROVE.replace(home.NEW, home.NEW + ' ' + third)
        self.write(exclusive_ips=ips)
        with patch.object(home.allow, '_ip', side_effect=lambda ip: ip in ips or ip == home.OTHER):
            self.assertEqual(self.run_polls(checks=2, base=base)[1]['matches'], 2)
            self.current = third
            self.assertEqual(self.run_polls(base=base)[1]['matches'], 1)
            self.current = home.OLD
            self.assertEqual(self.run_polls(base=base)[1]['state'], 'monitoring')
            self.assertNotIn('polls', json.loads(self.state.read_bytes()))
            self.current = home.NEW
            self.assertEqual(self.run_polls(checks=2, base=base)[1]['matches'], 2)
            self.assertEqual(self.invoke(STABLE, '3', checks=1, phrase=base.rstrip() + ' STABLE 3\n')[1]['matches'], 1)
            self.assertEqual(self.run_polls(base=base)[1]['matches'], 1)
        self.assertFalse(self.writes)

    def test_usage_drift_and_failed_observation_discard_count(self):
        self.run_polls(checks=2)
        with patch.dict(self.rows[0], last_used_at=home.NOW):
            self.assertEqual(self.run_polls(2)[1]['error'], 'state_changed')
        self.assertEqual(self.run_polls()[1]['matches'], 1)

        def drop(request):
            raise httpx.ReadError(home.KEY)

        self.before = drop
        self.assertEqual(self.run_polls(1)[1]['error'], 'unavailable')
        self.before = lambda request: None
        self.assertEqual(self.run_polls()[1]['matches'], 1)
        self.before = lambda request: httpx.Response(429, headers={'Retry-After': '300'})
        self.assertEqual(self.run_polls(1)[1]['wait_seconds'], 300)
        self.now += 30
        self.assertEqual(self.run_polls()[1]['wait_seconds'], 270)
        self.assertNotIn('polls', json.loads(self.state.read_bytes()))
        self.assertFalse(self.writes)

    def test_review_and_before_write_rechecks(self):
        self.run_polls(checks=2)

        def drift(request):
            if request.url.path == home.AUTH + '42/':
                self.current = home.OLD

        self.before = drift
        self.assertEqual(self.run_polls(2)[1]['error'], 'ip_changed')
        self.current = home.NEW
        self.assertEqual(self.run_polls()[1]['matches'], 1)
        self.after = lambda: self.invoke(mode='--revoke-ip', apply=False)
        self.assertEqual(self.run_polls(1)[1]['error'], 'revoked')
        self.assertFalse(self.writes)

    def test_partial_or_forged_progress_and_failed_save_never_write(self):
        self.run_polls(checks=2)
        before = self.state.read_bytes()
        with patch.object(home.allow.os, 'replace', side_effect=OSError(home.KEY)):
            self.assertEqual(self.run_polls(2)[1]['error'], 'unavailable')
        self.assertEqual(self.state.read_bytes(), before)
        for change in (dict(matches=3), dict(matches=True), dict(interval=0), dict(target='bad'), dict(extra=0)):
            data = json.loads(before)
            data.pop('checksum')
            data['polls'].update(change)
            data['checksum'] = home.allow._digest(home.allow._encode(data))
            self.state.write_bytes(home.allow._encode(data))
            self.assertEqual(self.run_polls(2)[1]['error'], 'invalid_home_state')
        self.state.write_bytes(before[:-5])
        self.assertEqual(self.run_polls(2)[1]['error'], 'invalid_home_state')
        self.assertFalse(self.writes)

    def test_lost_add_never_resubmitted(self):
        self.run_polls(checks=2)

        def drop(request):
            if request.method == 'POST':
                raise httpx.ReadTimeout(home.KEY)

        self.before = drop
        self.assertEqual(self.run_polls(2)[1]['state'], 'add_unconfirmed')
        self.assertEqual(self.run_polls(2)[1]['error'], 'sync_already_claimed')
        self.assertEqual(self.writes, [home.ADD])
        self.assertNotIn('polls', json.loads(self.state.read_bytes()))

    def test_lost_delete_only_get_and_count_once(self):
        self.run_polls(checks=2, verify=True)

        def drop(request):
            if request.method == 'DELETE':
                self.rows.pop(1)
                raise httpx.ReadTimeout(home.KEY)

        self.before = drop
        self.assertEqual(self.run_polls(2, verify=True)[1]['state'], 'removal_unconfirmed')
        self.requests.clear()
        self.assertEqual(self.run_polls(verify=True), (0, dict(state='verified', remaining=1, reconciled=1)))
        self.assertEqual([method for method, _ in self.requests], ['GET'] * 7)
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])
        self.assertNotIn('polls', json.loads(self.state.read_bytes()))
