"""Device grants on a real, private SQLite file. Synthetic accesses only."""
import contextlib
import io
import json
import os
from pathlib import Path
import pickle
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.sharing import grants as vpn_grants
from proxy_workbench.vpn.exits import VpnError
from tests.support.offline_guard import offline_network


T0 = 1_800_000_000.0
A = dict(id='acc_' + 'a' * 24, revision=1, storage='session')
B = dict(id='acc_' + 'b' * 24, revision=3, storage='file')
C = dict(id='acc_' + 'c' * 24, revision=1, storage='system')
# Candidate rows from PersonalPool.candidates() carry extra, harmless fields.
LIVE = [dict(A, provider='Synthetic', country='DE'), dict(B, provider=''), dict(C)]


class Clock:
    def __init__(self, value=T0):
        self.value = value
        self.lock = threading.Lock()

    def __call__(self):
        with self.lock:
            return self.value

    def advance(self, seconds):
        with self.lock:
            self.value += seconds

    def set(self, value):
        with self.lock:
            self.value = value


def code(test, call, *args, **kwargs):
    with test.assertRaises(VpnError) as caught:
        call(*args, **kwargs)
    return caught.exception.code


class GrantTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.clock = Clock()
        self.store = vpn_grants.GrantStore(self.data, clock=self.clock)

    def reopen(self):
        return vpn_grants.GrantStore(self.data, clock=self.clock)

    def issue(self, selection=(A, B), ttl=vpn_grants.DAY, store=None):
        issued = (store or self.store).issue(list(selection), available=LIVE, ttl=ttl, confirm=True)
        return issued.grant['id'], issued.take()

    def stored_bytes(self):
        root = self.data / 'vpn-grants'
        return b''.join(path.read_bytes() for path in root.iterdir())

    # -- issue and the one-time token --------------------------------------

    def test_token_is_256_bit_returned_once_and_only_a_verifier_is_written(self):
        issued = self.store.issue([A, B], available=LIVE, ttl=vpn_grants.DAY, confirm=True)
        self.assertNotIn('pwg_', repr(issued))
        with self.assertRaises(TypeError):
            pickle.dumps(issued)
        token = issued.take()
        self.assertEqual(code(self, issued.take), 'token_taken')
        self.assertRegex(token, r'^pwg_[A-Za-z0-9_-]{43}$')  # 43 * 6 bits >= 256 bits
        self.assertGreaterEqual((len(token) - 4) * 6, 256)
        raw = self.stored_bytes()
        self.assertNotIn(token.encode(), raw)
        self.assertNotIn(token[4:].encode(), raw)
        self.assertNotIn(token[4:24].encode(), raw)
        grant = issued.grant
        self.assertEqual(grant['state'], 'active')
        self.assertEqual(grant['expires_at'], int(T0) + vpn_grants.DAY)
        self.assertEqual(grant['selection'], sorted([A, B], key=lambda row: row['id']))
        self.assertNotIn(token, json.dumps(self.store.status()))
        tokens = {self.issue()[1] for _ in range(8)}
        self.assertEqual(len(tokens), 8)

    def test_private_file_modes_and_masked_reprs(self):
        root = self.data / 'vpn-grants'
        if os.name == 'nt':
            from tests.vpn.sharing.test_privatewin322 import assert_windows_private
            assert_windows_private(self, root / 'grants.sqlite3')
        else:
            self.assertEqual(os.stat(root).st_mode & 0o777, 0o700)
            self.assertEqual(os.stat(root / 'grants.sqlite3').st_mode & 0o777, 0o600)
        self.assertEqual(repr(self.store), 'GrantStore(<private>)')
        grant_id, token = self.issue()
        auth = self.store.authorize(token, available=LIVE)
        self.assertEqual(repr(auth), f'Authorization(grant_id={grant_id!r})')
        self.assertEqual(auth.rows(), sorted([A, B], key=lambda row: row['id']))

    def test_issue_requires_confirmation_bounded_ttl_and_live_selection(self):
        call = self.store.issue
        self.assertEqual(code(self, call, [A], available=LIVE), 'confirmation_required')
        self.assertEqual(code(self, call, [A], available=LIVE, confirm='yes'), 'confirmation_required')
        for ttl in (0, 59, vpn_grants.MAX_TTL + 1, float('inf'), float('nan'), True, '3600'):
            self.assertEqual(code(self, call, [A], available=LIVE, ttl=ttl, confirm=True), 'invalid_ttl')
        for selection in ([], [A, A], [dict(A, revision=0)], [dict(A, extra=1)], 'acc', [A] * 31):
            self.assertEqual(code(self, call, selection, available=LIVE, confirm=True), 'invalid_selection')
        moved = dict(A, revision=2)
        self.assertEqual(code(self, call, [moved], available=LIVE, confirm=True), 'invalid_selection')
        self.assertEqual(code(self, call, [A], available=[B], confirm=True), 'invalid_selection')
        self.assertEqual(code(self, call, [A], available=[A, dict(A, revision=2)], confirm=True),
                         'invalid_selection')
        self.assertEqual(code(self, call, [A], available='all', confirm=True), 'invalid_selection')
        self.assertEqual(self.store.status()['grants'], [])

    def test_active_grant_limit(self):
        with patch.object(vpn_grants, 'MAX_ACTIVE', 3):
            ids = [self.issue()[0] for _ in range(3)]
            self.assertEqual(code(self, self.issue), 'too_many_grants')
            self.store.revoke(ids[0])
            self.issue()

    # -- authorize ----------------------------------------------------------

    def test_every_refusal_is_uniform_and_counted_only_in_the_journal(self):
        grant_id, token = self.issue()
        for bad in (None, 42, '', token + 'x', token[:-1], 'pwg_' + '!' * 43, b'pwg_', token.upper()):
            self.assertEqual(code(self, self.store.authorize, bad, available=LIVE), 'denied')
        self.assertEqual(self.store.authorize(token, available=LIVE).grant_id, grant_id)
        self.assertEqual(self.store.authorize(token, available=LIVE).grant_id, grant_id)
        grant = self.store.status()['grants'][0]
        self.assertEqual((grant['uses'], grant['last_used_at']), (2, int(T0)))
        journal = self.store.journal()
        self.assertEqual(journal[0], dict(at=int(T0), grant=grant_id, event='used', count=2))
        self.assertEqual(journal[1], dict(at=int(T0), grant=None, event='denied_unknown', count=8))
        self.assertEqual(journal[2]['event'], 'issued')

    def test_revision_change_makes_the_grant_stale_forever(self):
        grant_id, token = self.issue()
        rotated = [dict(A, revision=2), B]
        self.assertEqual(code(self, self.store.authorize, token, available=rotated), 'denied')
        self.assertEqual(self.store.status()['grants'][0]['state'], 'stale')
        # The old revision coming back does not revive the token.
        self.assertEqual(code(self, self.store.authorize, token, available=LIVE), 'denied')
        self.assertEqual(code(self, self.store.renew, grant_id, available=LIVE), 'not_active')
        self.assertEqual([row['event'] for row in self.store.journal(3)], ['denied_stale', 'stale', 'issued'])
        moved = [dict(A, storage='file'), B]
        _, other = self.issue()
        self.assertEqual(code(self, self.store.authorize, other, available=moved), 'denied')

    def test_missing_access_is_a_temporary_refusal(self):
        grant_id, token = self.issue()
        self.assertEqual(code(self, self.store.authorize, token, available=[B, C]), 'denied')
        self.assertEqual(code(self, self.store.renew, grant_id, available=[B]), 'unavailable')
        self.assertEqual(self.store.status()['grants'][0]['state'], 'active')
        self.assertEqual(self.store.authorize(token, available=LIVE).grant_id, grant_id)
        self.assertEqual(code(self, self.store.authorize, token, available=None), 'invalid_selection')

    # -- expiry, renewal, clock --------------------------------------------

    def test_timeout_and_renewal(self):
        grant_id, token = self.issue(ttl=3600)
        self.clock.advance(3599)
        renewed = self.store.renew(grant_id, available=LIVE, ttl=7200)
        self.assertEqual((renewed['expires_at'], renewed['renewals']), (int(T0) + 3599 + 7200, 1))
        self.clock.advance(7199)
        self.store.authorize(token, available=LIVE)
        self.clock.advance(1)
        self.assertEqual(code(self, self.store.authorize, token, available=LIVE), 'denied')
        self.assertEqual(self.store.status()['grants'][0]['state'], 'expired')
        self.assertEqual(code(self, self.store.renew, grant_id, available=LIVE), 'expired')
        self.assertEqual(code(self, self.store.renew, grant_id, available=LIVE, ttl=1), 'invalid_ttl')
        self.assertEqual(code(self, self.store.renew, 'grt_' + '0' * 24, available=LIVE), 'unknown_grant')
        self.assertEqual(code(self, self.store.renew, '../x', available=LIVE), 'unknown_grant')
        self.assertEqual(self.store.journal(1)[0]['event'], 'denied_expired')

    def test_clock_rollback_cannot_revive_or_extend_even_after_restart(self):
        grant_id, token = self.issue(ttl=3600)
        self.clock.advance(4000)
        self.assertEqual(code(self, self.store.authorize, token, available=LIVE), 'denied')
        self.clock.set(T0 + 10)
        for store in (self.store, self.reopen()):
            self.assertEqual(code(self, store.authorize, token, available=LIVE), 'denied')
            self.assertEqual(code(self, store.renew, grant_id, available=LIVE), 'clock_rollback')
            self.assertEqual(code(self, self.issue, store=store), 'clock_rollback')
            status = store.status()
            self.assertTrue(status['clock_rollback'])
            self.assertEqual(status['grants'][0]['state'], 'expired')
        # A small backwards slew within the tolerance is not a rollback.
        self.clock.set(T0 + 4000 - vpn_grants.CLOCK_SKEW)
        self.assertFalse(self.store.status()['clock_rollback'])

    def test_rollback_in_the_active_window_uses_the_high_water_time(self):
        grant_id, token = self.issue(ttl=3600)
        self.clock.advance(3000)
        grant = self.store.authorize(token, available=LIVE)
        before = self.store.status()['grants'][0]
        self.assertEqual((before['uses'], before['last_used_at']), (1, int(T0) + 3000))
        self.clock.set(T0 - 86400)
        for store in (self.store, self.reopen()):
            self.assertFalse(store._still_active(grant))
            self.assertEqual(code(self, store.authorize, token, available=LIVE), 'denied')
            self.assertEqual(store.journal(1)[0], dict(at=int(T0) + 3000, grant=grant_id,
                                                       event='denied_unavailable', count=1))
            self.assertEqual(code(self, store.renew, grant_id, available=LIVE), 'clock_rollback')
            self.assertEqual(store.status()['grants'], [before])

        # Once the clock catches up, the original lifetime still applies.
        self.clock.set(T0 + 3000)
        self.assertEqual(self.store.authorize(token, available=LIVE).grant_id, grant_id)
        self.clock.set(T0 + 3600)
        self.assertEqual(code(self, self.store.authorize, token, available=LIVE), 'denied')
        self.assertEqual(self.store.journal(1)[0]['event'], 'denied_expired')

    def test_authorization_at_clock_skew_boundary_uses_saved_time(self):
        grant_id, token = self.issue()
        self.clock.advance(3000)
        self.store.authorize(token, available=LIVE)
        self.clock.advance(-vpn_grants.CLOCK_SKEW)
        store = self.reopen()
        self.assertEqual(store.authorize(token, available=LIVE).grant_id, grant_id)
        row = store.status()['grants'][0]
        self.assertEqual((row['uses'], row['last_used_at']), (2, int(T0) + 3000))
        self.clock.advance(-1)
        self.assertEqual(code(self, store.authorize, token, available=LIVE), 'denied')
        self.assertEqual(store.status()['grants'], [row])

    def test_revocation_during_rollback_survives_clock_recovery(self):
        grant_id, token = self.issue()
        self.clock.advance(3000)
        grant = self.store.authorize(token, available=LIVE)
        self.clock.set(T0)
        revoked = self.reopen().revoke(grant_id)
        self.assertEqual((revoked['state'], revoked['ended_at']), ('revoked', int(T0) + 3000))
        self.clock.set(T0 + 3001)
        self.assertFalse(self.store._still_active(grant))
        self.assertEqual(code(self, self.store.authorize, token, available=LIVE), 'denied')
        self.assertEqual(self.store.journal(1)[0]['event'], 'denied_revoked')

    def test_reset_clock_revokes_everything_and_resumes(self):
        _, token = self.issue()
        self.clock.advance(100_000)
        self.store.status()
        self.issue()
        self.clock.set(T0)
        self.assertEqual(code(self, self.store.reset_clock), 'confirmation_required')
        self.assertEqual(self.store.reset_clock(confirm=True), 2)
        self.assertEqual(code(self, self.store.authorize, token, available=LIVE), 'denied')
        self.assertFalse(self.store.status()['clock_rollback'])
        _, fresh = self.issue()
        self.store.authorize(fresh, available=LIVE)

    def test_bad_clock_fails_closed(self):
        _, token = self.issue()
        for value in (float('nan'), float('inf'), -1, None, '1'):
            self.clock.set(value)
            self.assertEqual(code(self, self.store.authorize, token, available=LIVE), 'clock_unavailable')

    # -- revocation, restart, files ----------------------------------------

    def test_real_write_reopen_and_revocation_across_instances(self):
        grant_id, token = self.issue()
        other = self.reopen()
        self.assertEqual(other.authorize(token, available=LIVE).grant_id, grant_id)
        revoked = other.revoke(grant_id)
        self.assertEqual(revoked['state'], 'revoked')
        self.assertEqual(revoked['ended_at'], int(T0))
        self.assertEqual(other.revoke(grant_id)['state'], 'revoked')
        self.assertEqual(code(self, self.store.authorize, token, available=LIVE), 'denied')
        del self.store, other
        restarted = self.reopen()
        self.assertEqual(code(self, restarted.authorize, token, available=LIVE), 'denied')
        self.assertEqual(code(self, restarted.revoke, 'grt_' + 'f' * 24), 'unknown_grant')
        status = restarted.status()
        self.assertEqual((status['active'], status['grants'][0]['uses']), (0, 1))
        self.assertEqual([row['event'] for row in restarted.journal(3)], ['denied_revoked', 'revoked', 'used'])

    def test_revoke_all_and_retention(self):
        for _ in range(3):
            self.issue()
        self.assertEqual(self.store.revoke_all(), 3)
        self.assertEqual(self.store.status()['active'], 0)
        self.clock.advance(vpn_grants.RETAIN + 1)
        self.issue()
        self.assertEqual(len(self.store.status()['grants']), 1)

    def test_journal_is_bounded_and_holds_no_private_values(self):
        grant_id, token = self.issue()
        with patch.object(vpn_grants, 'JOURNAL_MAX', 5):
            for index in range(12):
                self.store.authorize(token, available=LIVE)
                self.store.revoke(self.issue()[0])
            self.assertLessEqual(len(self.store.journal(5)), 5)
        rows = self.store.journal(vpn_grants.JOURNAL_MAX)
        self.assertLessEqual(len(rows), 6)
        text = json.dumps(rows)
        for value in (token, token[4:20], A['id'], B['id'], 'session', 'Synthetic', 'DE'):
            self.assertNotIn(value, text)
        self.assertTrue({row['event'] for row in rows} <= vpn_grants.EVENTS)
        self.assertTrue(all(set(row) == {'at', 'grant', 'event', 'count'} for row in rows))
        self.assertEqual(code(self, self.store.journal, 0), 'invalid_limit')

    def test_unsafe_files_are_refused(self):
        database = self.data / 'vpn-grants' / 'grants.sqlite3'
        if os.name == 'nt':
            from tests.vpn.sharing.test_privatewin322 import public_replacement
            for entry in (database, database.parent):
                with public_replacement(entry, directory=entry == database.parent):
                    self.assertEqual(code(self, self.store.status), 'unsafe_permissions')
                    self.assertEqual(code(self, self.reopen), 'unsafe_permissions')
        else:
            os.chmod(database, 0o644)
            self.assertEqual(code(self, self.store.status), 'unsafe_permissions')
            self.assertEqual(code(self, self.reopen), 'unsafe_permissions')
            os.chmod(database, 0o600)
            os.chmod(database.parent, 0o755)
            self.assertEqual(code(self, self.reopen), 'unsafe_permissions')
            os.chmod(database.parent, 0o700)
        moved = database.with_name('moved')
        database.rename(moved)
        database.hardlink_to(moved)
        self.assertEqual(code(self, self.store.status), 'unsafe_path')
        database.unlink()
        try:
            database.symlink_to(moved)
        except OSError as exc:
            if os.name != 'nt' or exc.winerror != 1314:  # no symlink privilege
                raise
        else:
            self.assertEqual(code(self, self.store.status), 'unsafe_path')
            database.unlink()
        moved.rename(database)
        self.store.status()
        with contextlib.closing(sqlite3.connect(database)) as conn, conn:
            conn.execute("UPDATE meta SET value=2 WHERE key='schema'")
        self.assertEqual(code(self, self.reopen), 'unsupported_store')
        database.write_bytes(b'not a database' * 100)
        self.assertEqual(code(self, self.store.status), 'store_unavailable')

    # -- concurrency --------------------------------------------------------

    def run_threads(self, count, target):
        barrier = threading.Barrier(count)
        results, errors = [], []

        def run(index):
            barrier.wait()
            try:
                results.append(target(index))
            except VpnError as error:
                errors.append(error.code)
        threads = [threading.Thread(target=run, args=(index,)) for index in range(count)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
            self.assertFalse(thread.is_alive())
        return results, errors

    def test_concurrent_authorizations_are_all_counted(self):
        grant_id, token = self.issue()
        stores = [self.reopen() for _ in range(4)]
        results, errors = self.run_threads(24, lambda i: stores[i % 4].authorize(token, available=LIVE))
        self.assertEqual((len(results), errors), (24, []))
        self.assertEqual(self.store.status()['grants'][0]['uses'], 24)
        self.assertEqual(self.store.journal(1)[0]['count'], 24)

    def test_concurrent_issue_respects_the_limit(self):
        with patch.object(vpn_grants, 'MAX_ACTIVE', 5):
            results, errors = self.run_threads(16, lambda i: self.reopen().issue(
                [A], available=LIVE, ttl=3600, confirm=True))
        self.assertEqual((len(results), errors), (5, ['too_many_grants'] * 11))
        tokens = {item.take() for item in results}
        self.assertEqual(len(tokens), 5)
        self.assertEqual(self.store.status()['active'], 5)

    def test_revocation_wins_over_concurrent_requests(self):
        grant_id, token = self.issue()
        revoked = threading.Event()
        late = []

        def worker(index):
            if index == 0:
                self.reopen().revoke(grant_id)
                revoked.set()
                return 'revoked'
            store = self.reopen()
            outcomes = []
            for _ in range(10):
                after = revoked.is_set()
                try:
                    store.authorize(token, available=LIVE)
                    outcomes.append('ok')
                    if after:
                        late.append(index)
                except VpnError as error:
                    outcomes.append(error.code)
            return outcomes
        results, errors = self.run_threads(9, worker)
        self.assertEqual((errors, late), ([], []))
        used = sum(item.count('ok') for item in results if isinstance(item, list))
        self.assertEqual(self.store.status()['grants'][0]['uses'], used)
        self.assertEqual(code(self, self.store.authorize, token, available=LIVE), 'denied')

    def test_concurrent_renew_and_revoke_leave_a_consistent_state(self):
        grant_id, token = self.issue()

        def worker(index):
            store = self.reopen()
            if index == 3:
                return store.revoke(grant_id)['state']
            return store.renew(grant_id, available=LIVE, ttl=7200)['renewals']
        results, errors = self.run_threads(8, worker)
        self.assertEqual(len(results) + len(errors), 8)
        self.assertTrue(set(errors) <= {'not_active'})
        grant = self.store.status()['grants'][0]
        self.assertEqual(grant['state'], 'revoked')
        self.assertEqual(grant['renewals'], 7 - len(errors))
        self.assertEqual(code(self, self.store.authorize, token, available=LIVE), 'denied')

    # -- CLI ----------------------------------------------------------------

    def cli(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            try:
                status = vpn_grants.main(['--data', str(self.data), *args])
            except SystemExit as exit:
                status = exit.code
        return status, output.getvalue()

    def test_cli_never_takes_or_prints_a_token(self):
        grant_id, token = self.issue()
        status, text = self.cli('status')
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(text)['grants'][0]['id'], grant_id)
        self.assertNotIn(token, text)
        self.assertEqual(self.cli('revoke', grant_id)[0], 0)
        self.assertEqual(code(self, self.store.authorize, token, available=LIVE), 'denied')
        status, text = self.cli('revoke', token)
        self.assertEqual((status, json.loads(text)), (1, dict(ok=False, code='unknown_grant')))
        self.assertNotIn(token, text)
        status, text = self.cli('issue', token)
        self.assertEqual((status, text), (2, '{"code":"invalid_arguments","ok":false}\n'))
        status, text = self.cli('journal')
        self.assertEqual(status, 0)
        self.assertNotIn(token, text)
        self.assertEqual(self.cli('revoke-all')[0], 0)


if __name__ == '__main__':
    unittest.main()
