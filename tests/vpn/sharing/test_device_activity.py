"""Per-grant activity report over a real, private SQLite file. Synthetic accesses only."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.sharing import grants as vpn_grants
from proxy_workbench.vpn.exits import VpnError
from tests.support.offline_guard import offline_network


T0 = 1_800_000_000.0
A = dict(id='acc_' + 'a' * 24, revision=1, storage='session')
B = dict(id='acc_' + 'b' * 24, revision=3, storage='file')
LIVE = [dict(A, provider='Synthetic', country='DE', server='198.51.100.7'), dict(B, provider='')]
PRIVATE = (A['id'], B['id'], 'session', 'Synthetic', 'DE', '198.51.100.7', 'selection', 'revision', 'storage')


class Clock:
    def __init__(self):
        self.value = T0

    def __call__(self):
        return self.value

    def advance(self, seconds):
        self.value += seconds


def denied(test, store, token, available=LIVE):
    with test.assertRaises(VpnError) as caught:
        store.authorize(token, available=available)
    test.assertEqual(caught.exception.code, 'denied')


class DeviceActivityTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.clock = Clock()
        self.store = vpn_grants.GrantStore(self.data, clock=self.clock)
        self.tokens = []

    def issue(self, selection=(A,), ttl=10 * vpn_grants.DAY, store=None):
        issued = (store or self.store).issue(list(selection), available=LIVE, ttl=ttl, confirm=True)
        token = issued.take()
        self.tokens.append(token)
        return issued.grant['id'], token

    def report(self, store=None, **kwargs):
        result = (store or self.store).activity(**kwargs)
        text = json.dumps(result)
        for value in PRIVATE + tuple(self.tokens) + tuple(token[4:20] for token in self.tokens):
            self.assertNotIn(value, text)
        return result

    @staticmethod
    def grant(report, grant_id):
        (row,) = [row for row in report['grants'] if row['id'] == grant_id]
        return row

    def test_issue_request_refusal_revocation_and_restart(self):
        mom, mom_token = self.issue()
        phone, phone_token = self.issue((A, B))
        fresh = self.grant(self.report(), mom)
        self.assertEqual((fresh['state'], fresh['uses'], fresh['last_success_at'], fresh['denied']),
                         ('active', 0, None, 0))
        self.assertTrue(fresh['history_complete'])

        self.clock.advance(60)
        self.store.authorize(mom_token, available=LIVE)
        self.clock.advance(60)
        denied(self, self.store, 'pwg_' + 'x' * 43)                 # unknown token: not tied to a grant
        denied(self, self.store, 'not a token at all')
        denied(self, self.store, phone_token, available=LIVE[:1])     # access B is temporarily missing
        self.clock.advance(60)
        self.store.revoke(mom)
        self.clock.advance(60)
        denied(self, self.store, mom_token)
        denied(self, self.store, mom_token)

        del self.store
        restarted = vpn_grants.GrantStore(self.data, clock=self.clock)
        report = self.report(restarted)
        self.assertEqual(report['at'], int(T0) + 240)
        self.assertEqual((report['unknown_denials'], report['last_unknown_denial_at']), (2, int(T0) + 120))
        self.assertEqual(report['window'], dict(since=int(T0), entries=len(restarted.journal(vpn_grants.JOURNAL_MAX)),
                                                limit=vpn_grants.JOURNAL_MAX, truncated=False))
        self.assertFalse(report['clock_rollback'])

        row = self.grant(report, mom)
        self.assertEqual(row, dict(
            id=mom, state='revoked', created_at=int(T0), expires_at=int(T0 + 10 * vpn_grants.DAY),
            ended_at=int(T0) + 180, expired=False, renewals=0, uses=1, last_success_at=int(T0) + 60,
            idle_for=180, quiet=False, denials={'revoked': 2}, denied=2, last_denied_at=int(T0) + 240,
            last_denial='revoked', history_complete=True))
        row = self.grant(report, phone)
        self.assertEqual((row['state'], row['uses'], row['last_success_at'], row['idle_for']),
                         ('active', 0, None, 240))
        self.assertEqual((row['denials'], row['last_denial'], row['last_denied_at']),
                         ({'unavailable': 1}, 'unavailable', int(T0) + 120))

        # The report is read-only: nothing is logged and no grant changes.
        before = (restarted.journal(vpn_grants.JOURNAL_MAX), restarted.status())
        self.report(restarted)
        self.assertEqual((restarted.journal(vpn_grants.JOURNAL_MAX), restarted.status()), before)
        self.assertEqual(restarted.authorize(phone_token, available=LIVE).grant_id, phone)

    def test_quiet_device_and_expiry(self):
        grant_id, token = self.issue(ttl=5 * vpn_grants.DAY)
        self.store.authorize(token, available=LIVE)
        self.clock.advance(vpn_grants.QUIET_AFTER - 1)
        self.assertFalse(self.grant(self.report(), grant_id)['quiet'])
        self.clock.advance(1)
        row = self.grant(self.report(), grant_id)
        self.assertEqual((row['quiet'], row['idle_for']), (True, vpn_grants.QUIET_AFTER))
        self.assertTrue(self.grant(self.report(quiet_after=vpn_grants.DAY), grant_id)['quiet'])
        self.assertFalse(self.grant(self.report(quiet_after=5 * vpn_grants.DAY), grant_id)['quiet'])
        self.store.authorize(token, available=LIVE)
        row = self.grant(self.report(), grant_id)
        self.assertEqual((row['quiet'], row['uses'], row['last_success_at']),
                         (False, 2, int(T0 + vpn_grants.QUIET_AFTER)))

        self.clock.advance(5 * vpn_grants.DAY)
        denied(self, self.store, token)
        row = self.grant(self.report(), grant_id)
        self.assertEqual((row['state'], row['expired'], row['quiet'], row['ended_at']), ('expired', True, False, None))
        self.assertEqual((row['denials'], row['last_denial']), ({'expired': 1}, 'expired'))
        report = self.report(quiet_after=vpn_grants.MIN_TTL)
        self.assertEqual(report['quiet_after'], vpn_grants.MIN_TTL)
        for bad in (0, vpn_grants.MIN_TTL - 1, vpn_grants.MAX_TTL + 1, True, '3', float('nan')):
            with self.assertRaises(VpnError) as caught:
                self.store.activity(quiet_after=bad)
            self.assertEqual(caught.exception.code, 'invalid_threshold')

    def test_changed_access_is_reported_once_then_as_stale(self):
        grant_id, token = self.issue((A, B))
        changed = [dict(A, revision=2), dict(B)]
        denied(self, self.store, token, available=changed)
        denied(self, self.store, token, available=LIVE)
        row = self.grant(self.report(), grant_id)
        self.assertEqual((row['state'], row['expired']), ('stale', False))
        self.assertEqual((row['denials'], row['denied'], row['last_denial']),
                         ({'access_changed': 1, 'stale': 1}, 2, 'stale'))

    def test_bounded_journal_marks_incomplete_history(self):
        old, old_token = self.issue()
        self.store.authorize(old_token, available=LIVE)
        with patch.object(vpn_grants, 'JOURNAL_MAX', 6):
            spare, spare_token = self.issue()
            self.store.revoke(spare)
            for _ in range(4):
                self.store.authorize(old_token, available=LIVE)
                denied(self, self.store, spare_token)              # alternating codes are never coalesced
            new, _ = self.issue()
            report = self.report()
        row = self.grant(report, old)
        self.assertEqual((row['uses'], row['history_complete']), (5, False))  # counters survive truncation
        self.assertTrue(self.grant(report, new)['history_complete'])
        self.assertFalse(self.grant(report, spare)['history_complete'])
        self.assertEqual(self.grant(report, spare)['denials'], {'revoked': 3})  # only what the window holds
        self.assertEqual((report['window']['truncated'], report['window']['entries'], report['window']['limit']),
                         (True, 6, 6))

    def test_clock_rollback_is_flagged_without_writing(self):
        self.issue()
        self.clock.advance(-60)
        report = self.report()
        self.assertTrue(report['clock_rollback'])
        self.assertEqual(report['at'], int(T0))

    def cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                status = vpn_grants.main(['--data', str(self.data), *args])
            except SystemExit as exit:
                status = exit.code
        return status, out.getvalue()

    def test_cli_activity_prints_the_report_without_secrets(self):
        grant_id, token = self.issue()
        self.store.authorize(token, available=LIVE)
        status, text = self.cli('activity')
        self.assertEqual(status, 0)
        result = json.loads(text)
        self.assertTrue(result['ok'])
        self.assertEqual([row['id'] for row in result['grants']], [grant_id])
        for value in PRIVATE + (token, token[4:20]):
            self.assertNotIn(value, text)
        self.assertEqual(self.cli('activity', token), (2, '{"code":"invalid_arguments","ok":false}\n'))
        self.assertEqual(json.loads(self.cli('status')[1])['grants'][0]['id'], grant_id)


if __name__ == '__main__':
    unittest.main()
