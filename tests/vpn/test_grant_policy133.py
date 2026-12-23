"""Private per-device destination policies on disposable v1 and v2 stores."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import sqlite3
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.base import route_policy
from proxy_workbench.vpn.sharing import grants as vpn_grants
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.sharing import test_vpn_grants as fixture


def policy():
    return route_policy.Policy(dict(schema=1, rules=[
        dict(match='private-site.invalid', action='allow'),
        dict(match='*.private-site.invalid', action='block'),
    ])).document()


class GrantPolicyTests(unittest.TestCase):
    setUp = fixture.GrantTests.setUp
    reopen = fixture.GrantTests.reopen

    def issue(self, document=None, ttl=3600):
        issued = self.store.issue([fixture.A], available=fixture.LIVE, ttl=ttl,
                                  confirm=True, destination_policy=document)
        return issued.grant, issued.take()

    def reader(self):
        return vpn_grants.GrantStore(self.data, clock=self.clock, read_only=True)

    def test_v1_upgrade_keeps_unrestricted_tokens_labels_and_existing_handles(self):
        old, token = self.issue()
        self.store.set_label(old['id'], 'Tablet', confirm=True)
        reader = self.reader()
        before = self.store._path.read_bytes()
        self.assertIsNone(reader.destination_policy(old['id']))
        self.assertEqual(self.store._path.read_bytes(), before)
        with closing(sqlite3.connect(self.store._path)) as conn:
            self.assertEqual(conn.execute("SELECT value FROM meta WHERE key='schema'").fetchone(), (1,))
        grant, restricted_token = self.issue(policy())
        with closing(sqlite3.connect(self.store._path)) as conn:
            self.assertEqual(conn.execute("SELECT value FROM meta WHERE key='schema'").fetchone(), (2,))
            # A v1 writer already running cannot find the restricted token.
            self.assertIsNone(conn.execute('SELECT id FROM grants WHERE verifier=?',
                                           (vpn_grants._verifier(restricted_token),)).fetchone())
        self.assertEqual(reader.destination_policy(grant['id']).document(), policy())
        self.assertEqual(reader.labels(), {old['id']: 'Tablet'})
        self.assertIn(old, reader.status()['grants'])
        writer = self.reopen()
        for item, secret in ((old, token), self.issue()):
            self.assertNotIn('destination_restricted', item)
            auth = writer.authorize(secret, available=fixture.LIVE)
            self.assertFalse(auth.destination_restricted)
            self.assertIsNone(auth.destination_policy())
            self.assertIsNone(reader.destination_policy(item['id']))
            self.assertNotIn('destination_restricted', writer.renew(item['id'], available=fixture.LIVE))

    def test_immutable_authorization_snapshot_renewal_and_private_reports(self):
        document = policy()
        grant, token = self.issue(document, ttl=60)
        key = grant['id']
        document['rules'].clear()
        auth = self.store.authorize(token, available=fixture.LIVE)
        self.assertTrue(auth.destination_restricted)
        self.assertTrue(auth.destination_policy().allows('private-site.invalid', 443))
        self.assertFalse(auth.destination_policy().allows('elsewhere.invalid', 443))
        auth.destination_policy().rules = ()
        self.assertEqual(auth.destination_policy().document(), policy())
        self.assertEqual(self.store.destination_policy(key).document(), policy())
        self.store.set_label(key, 'Phone', confirm=True)
        self.clock.advance(30)
        renewed = self.store.renew(key, ttl=120, available=fixture.LIVE)
        self.clock.advance(31)
        self.assertEqual(self.reopen().destination_policy(key).document(), policy())
        self.assertTrue(self.store._still_active(auth))
        status = self.store.status()
        revoked = self.store.revoke(key)
        for record in (grant, renewed, status['grants'][0], revoked):
            self.assertIs(record['destination_restricted'], True)
        self.assertFalse(self.store._still_active(auth))
        with self.assertRaises(VpnError):
            self.store.destination_policy(key)
        reports = (grant, renewed, status, revoked, self.store.journal(), self.store.activity(),
                   self.store.activity(deliveries=True), self.store.labels())
        public = json.dumps(reports) + repr(auth)
        for marker in ('private-site', 'destination_policy', 'destination_digest', token, 'rules'):
            self.assertNotIn(marker, public)

    def test_unknown_stale_expired_and_empty_block_all(self):
        with self.assertRaises(VpnError):
            self.store.destination_policy('grt_' + '0' * 24)
        grant, token = self.issue(dict(schema=1, rules=[]), ttl=60)
        key = grant['id']
        self.assertFalse(self.store.destination_policy(key).allows('private-site.invalid', 80))
        self.assertTrue(self.store.authorize(token, available=fixture.LIVE).destination_restricted)
        self.clock.advance(60)
        with self.assertRaises(VpnError):
            self.store.destination_policy(key)
        grant, token = self.issue(policy())
        with self.assertRaises(VpnError):
            self.store.authorize(token, available=[dict(fixture.A, revision=2)])
        with self.assertRaises(VpnError):
            self.reader().destination_policy(grant['id'])

    def test_invalid_input_never_issues_or_migrates(self):
        before = self.store._path.read_bytes()
        for value in (False, 0, {}, json.dumps(policy()), route_policy.Policy(policy()),
                      dict(schema=1, rules=[dict(match='private-site.invalid', action='direct')]),
                      dict(schema=1, rules=[dict(match='bad/99', action='allow')])):
            self.assertEqual(fixture.code(self, self.issue, value), 'invalid_policy')
        self.assertEqual(self.store._path.read_bytes(), before)
        self.assertEqual(self.store.journal(), [])

    def test_first_two_policy_writers_preserve_live_v1_authorization_and_reader_snapshot(self):
        original, token = self.issue()
        active = self.store.authorize(token, available=fixture.LIVE)
        reader, other = self.reader(), self.reopen()
        policies = (policy(), dict(schema=1, rules=[]))
        start = threading.Barrier(2, timeout=5)
        staged = threading.Event()
        upgrade = vpn_grants._upgrade_policies

        def migrate(conn):
            upgrade(conn)
            staged.set()

        def issue(store, document):
            start.wait()
            return store.issue([fixture.A], available=fixture.LIVE, confirm=True, destination_policy=document)

        with patch.object(vpn_grants, '_upgrade_policies', side_effect=migrate) as migration, \
                ThreadPoolExecutor(max_workers=2) as workers:
            # Hold a real read transaction across the first ALTER TABLE. It must
            # see only the original row, even after the writer staged schema v2.
            with reader._transaction(write=False) as snapshot:
                futures = [workers.submit(issue, store, doc)
                           for store, doc in zip((self.store, other), policies)]
                self.assertTrue(staged.wait(5))
                self.assertEqual(snapshot.execute("SELECT value FROM meta WHERE key='schema'").fetchone()[0], 1)
                self.assertEqual([row[0] for row in snapshot.execute('SELECT id FROM grants')], [original['id']])
            grants = [future.result(timeout=10) for future in futures]
            migration.assert_called_once()

        self.assertTrue(reader._still_active(active))
        self.assertIsNone(other.authorize(token, available=fixture.LIVE).destination_policy())
        self.assertEqual(reader.status()['active'], 3)
        for issued, document in zip(grants, policies):
            auth = other.authorize(issued.take(), available=fixture.LIVE)
            self.assertEqual(auth.destination_policy().document(), document)
            self.assertEqual(reader.destination_policy(auth.grant_id).document(), document)

    def test_rolled_back_upgrade_leaves_original_grant_usable(self):
        original, token = self.issue()
        active = self.store.authorize(token, available=fixture.LIVE)
        other = self.reopen()
        before = other.journal()
        # Fail the actual SQLite write after both schema and grant were staged.
        with closing(sqlite3.connect(self.store._path)) as conn, conn:
            conn.execute("""CREATE TRIGGER fail_issue BEFORE INSERT ON journal
                            WHEN NEW.event='issued' AND (SELECT value FROM meta WHERE key='schema')=2
                            BEGIN SELECT RAISE(ABORT, 'fixture write failure'); END""")
        self.assertEqual(fixture.code(self, self.issue, policy()), 'store_unavailable')
        with closing(sqlite3.connect(self.store._path)) as conn, conn:
            self.assertEqual(conn.execute("SELECT value FROM meta WHERE key='schema'").fetchone(), (1,))
            self.assertNotIn('destination_policy', {row[1] for row in conn.execute('PRAGMA table_info(grants)')})
            conn.execute('DROP TRIGGER fail_issue')
        self.assertEqual(other.journal(), before)
        self.assertTrue(other._still_active(active))
        retry = other.issue([fixture.A], available=fixture.LIVE, confirm=True, destination_policy=policy())
        self.assertEqual(self.store.destination_policy(retry.grant['id']).document(), policy())
        self.assertEqual(self.store.status()['active'], 2)
        self.assertEqual(self.reopen().authorize(token, available=fixture.LIVE).grant_id, original['id'])

    def test_missing_or_changed_document_never_falls_back_to_unrestricted(self):
        for replacement in (None, '', b'bad', '{"schema":1,"rules":[]}', 'not-json'):
            grant, token = self.issue(policy())
            key = grant['id']
            auth = self.store.authorize(token, available=fixture.LIVE)
            with closing(sqlite3.connect(self.store._path)) as conn, conn:
                conn.execute('UPDATE grants SET destination_policy=? WHERE id=?', (replacement, key))
            self.assertEqual(fixture.code(self, self.reader().destination_policy, key), 'invalid_policy')
            self.assertEqual(fixture.code(self, self.store.authorize, token, available=fixture.LIVE), 'denied')
            self.assertEqual(fixture.code(self, self.store.renew, key, available=fixture.LIVE), 'invalid_policy')
            self.assertFalse(self.store._still_active(auth))
            self.assertIs(self.store.revoke(key)['destination_restricted'], True)

    def test_policy_and_digest_copied_from_unrestricted_grant_are_invalid(self):
        restricted, _ = self.issue(policy())
        unrestricted, _ = self.issue()
        with closing(sqlite3.connect(self.store._path)) as conn, conn:
            conn.execute('UPDATE grants SET destination_policy=NULL, destination_digest='
                         '(SELECT destination_digest FROM grants WHERE id=?) WHERE id=?',
                         (unrestricted['id'], restricted['id']))
        self.assertEqual(fixture.code(self, self.reopen().destination_policy, restricted['id']), 'invalid_policy')

    def test_schema_version_must_match_policy_columns(self):
        grant, _ = self.issue(policy())
        with closing(sqlite3.connect(self.store._path)) as conn, conn:
            conn.execute("UPDATE meta SET value=1 WHERE key='schema'")
        self.assertEqual(fixture.code(self, self.reopen), 'unsupported_store')
        self.assertEqual(fixture.code(self, self.reader().destination_policy, grant['id']), 'unsupported_store')
